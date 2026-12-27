"""Local visual preview server for the DASOS Stitch Engine.

Zero extra dependencies: Python standard library HTTP server, serving the static UI and
one JSON API. Every stitch shown in the browser comes from
`dasos_engine.pipeline.line_art_to_running_pattern`; nothing is sample data.

Run:   python webapp/server.py            (then open http://127.0.0.1:8765)
Local only: the server binds to 127.0.0.1 and has no authentication.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import re
import sys
import tempfile
import traceback
import webbrowser
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
SRC = ROOT.parent / "src"
if SRC.exists() and str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PIL import Image, UnidentifiedImageError  # noqa: E402

from dasos_engine import __version__  # noqa: E402
from dasos_engine.core.geometry import polyline_length  # noqa: E402
from dasos_engine.core.profiles import BUILTIN_PROFILES  # noqa: E402
from dasos_engine.core.serialize import pattern_to_dict  # noqa: E402
from dasos_engine.core.types import StitchCommand  # noqa: E402
from dasos_engine.core.units import units_to_mm  # noqa: E402
from dasos_engine.pipeline import line_art_to_running_pattern  # noqa: E402

from analysis_api import (ApiError as AnalysisApiError, ai_status_payload,  # noqa: E402
                          analyze_payload, apply_payload, directions_payload, palette_payload)

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg"}
ALLOWED_FORMATS = {"PNG", "JPEG"}
STATIC_DIR = ROOT / "static"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def list_profiles() -> list[dict]:
    return [p.to_dict() for p in BUILTIN_PROFILES.values()]


def _safe_filename(name: str) -> str:
    base = Path(str(name)).name
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:120] or "upload.png"
    return base


def parse_request(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ApiError("request body must be a JSON object")
    filename = _safe_filename(payload.get("filename", ""))
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ApiError("only PNG and JPG files are supported", 415)

    encoded = payload.get("image_base64")
    if not isinstance(encoded, str) or not encoded:
        raise ApiError("image_base64 is required")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise ApiError("image_base64 is not valid base64") from None
    if len(data) > MAX_IMAGE_BYTES:
        raise ApiError("image is larger than 8 MB", 413)

    try:
        width_mm = float(payload.get("target_width_mm", 60.0))
        threshold = int(payload.get("threshold", 128))
    except (TypeError, ValueError):
        raise ApiError("target_width_mm and threshold must be numbers") from None
    if not 1.0 <= width_mm <= 300.0:
        raise ApiError("target_width_mm must be between 1 and 300")
    if not 0 <= threshold <= 255:
        raise ApiError("threshold must be between 0 and 255")

    profile_name = payload.get("profile", "cotton_stable")
    if profile_name not in BUILTIN_PROFILES:
        raise ApiError(f"unknown profile {profile_name!r}")

    stitch_mm = payload.get("stitch_mm")
    if stitch_mm in (None, ""):
        stitch_mm = None
    else:
        try:
            stitch_mm = float(stitch_mm)
        except (TypeError, ValueError):
            raise ApiError("stitch_mm must be a number") from None

    return {
        "filename": filename,
        "ext": ext,
        "data": data,
        "width_mm": width_mm,
        "threshold": threshold,
        "profile": BUILTIN_PROFILES[profile_name],
        "stitch_mm": stitch_mm,
    }


def generate_preview(payload: dict) -> dict:
    req = parse_request(payload)
    with tempfile.TemporaryDirectory(prefix="dasos_preview_") as tmp:
        path = Path(tmp) / req["filename"]
        path.write_bytes(req["data"])
        try:
            with Image.open(path) as probe:
                fmt = probe.format
                width_px, height_px = probe.size
        except (UnidentifiedImageError, OSError):
            raise ApiError("file is not a readable PNG or JPEG image", 415) from None
        if fmt not in ALLOWED_FORMATS:
            raise ApiError("file content is not PNG or JPEG", 415)

        try:
            result = line_art_to_running_pattern(
                path,
                profile=req["profile"],
                target_width_mm=req["width_mm"],
                threshold=req["threshold"],
                stitch_length_mm=req["stitch_mm"],
            )
        except ValueError as exc:
            raise ApiError(str(exc)) from None

    pattern = result.pattern
    normal = [s for s in pattern.stitches if s.cmd is StitchCommand.NORMAL]
    if normal:
        xs = [s.x for s in normal]
        ys = [s.y for s in normal]
        design_w = units_to_mm(max(xs) - min(xs))
        design_h = units_to_mm(max(ys) - min(ys))
    else:
        design_w = design_h = 0.0

    ppm = pattern.metadata.get("px_per_mm", 1.0)
    dx, dy = result.offset_units
    frame = {
        "x": dx,
        "y": dy,
        "w": round(width_px / ppm * 10, 3),
        "h": round(height_px / ppm * 10, 3),
    }

    return {
        "engine_version": __version__,
        "pattern": pattern_to_dict(pattern),
        "stats": {
            "stitch_count": pattern.stitch_count(),
            "sewn_length_mm": round(units_to_mm(pattern.sewn_length_units()), 2),
            "jump_count": sum(1 for s in pattern.stitches if s.cmd is StitchCommand.JUMP),
            "trim_count": sum(1 for s in pattern.stitches if s.cmd is StitchCommand.TRIM),
            "design_width_mm": round(design_w, 2),
            "design_height_mm": round(design_h, 2),
            "object_count": len(result.objects),
            "stitch_types": dict(Counter(o.stitch_type.value for o in result.objects)),
        },
        "objects": [
            {
                "id": o.object_id,
                "type": o.stitch_type.value,
                "reason": o.classification_reason,
                "length_mm": round(polyline_length(o.geometry[0]), 2),
            }
            for o in result.objects
        ],
        "violations": [{"severity": v.severity, "code": v.code, "message": v.message}
                       for v in result.violations],
        "skipped": list(result.skipped),
        "image": {
            "filename": req["filename"],
            "width_px": width_px,
            "height_px": height_px,
            "px_per_mm": ppm,
            "frame_units": frame,
        },
        "profile": req["profile"].to_dict(),
        "hoop_mm": pattern.metadata.get("hoop_mm", [100.0, 100.0]),
        "stitch_length_mm": pattern.metadata.get("stitch_length_mm"),
        "empty": not normal,
    }


class PreviewHandler(BaseHTTPRequestHandler):
    server_version = "DASOSPreview/0.1"

    def log_message(self, format: str, *args) -> None:  # keep the console quiet
        return

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._static("index.html")
        if path in ("/classic", "/classic/"):
            return self._static("classic/index.html")
        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        if path == "/api/profiles":
            return self._json(200, {"profiles": list_profiles()})
        if path == "/api/health":
            return self._json(200, {"ok": True, "engine_version": __version__})
        if path == "/api/ai/status":
            return self._json(200, ai_status_payload())
        if path == "/api/palette":
            return self._json(200, palette_payload())
        return self._json(404, {"error": "not found"})

    ANALYSIS_ROUTES = {
        "/api/analyze": analyze_payload,
        "/api/apply": apply_payload,
        "/api/directions": directions_payload,
    }

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path != "/api/generate" and path not in self.ANALYSIS_ROUTES:
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self._json(400, {"error": "bad Content-Length"})
        if length <= 0:
            return self._json(400, {"error": "empty request body"})
        if length > MAX_IMAGE_BYTES * 2:  # base64 overhead plus JSON
            return self._json(413, {"error": "request too large"})
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._json(400, {"error": "request body is not valid JSON"})
        try:
            if path == "/api/generate":
                body = generate_preview(payload)
            else:
                body = self.ANALYSIS_ROUTES[path](payload)
            return self._json(200, body)
        except (ApiError, AnalysisApiError) as exc:
            return self._json(exc.status, {"error": str(exc), **getattr(exc, "extra", {})})
        except Exception as exc:  # report engine failures to the UI, keep the server alive
            traceback.print_exc()
            return self._json(500, {"error": f"engine error: {exc}"})

    def _static(self, relative: str) -> None:
        target = (STATIC_DIR / relative).resolve()
        try:
            target.relative_to(STATIC_DIR.resolve())
        except ValueError:
            return self._json(404, {"error": "not found"})
        if not target.is_file():
            return self._json(404, {"error": "not found"})
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(target.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, obj: dict) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def make_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), PreviewHandler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DASOS Stitch Engine visual preview")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="open the page in the default browser")
    args = parser.parse_args(argv)
    if args.host not in ("127.0.0.1", "localhost"):
        print("warning: binding beyond localhost exposes an unauthenticated server", file=sys.stderr)
    server = make_server(args.host, args.port)
    url = f"http://{args.host}:{server.server_address[1]}/"
    print(f"DASOS Stitch Engine preview running at {url}  (Ctrl+C to stop)")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
