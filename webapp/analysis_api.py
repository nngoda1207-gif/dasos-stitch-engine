"""Phase 2 API logic: analyse, directions preview, apply decisions, AI status.

Plain functions, no HTTP here, so they can be tested directly. server.py routes requests
to them. Analyses live in memory for the life of the server; nothing is written to disk.
"""

from __future__ import annotations

import base64
import binascii
import io
import re
import sys
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

ROOT = Path(__file__).resolve().parent
SRC = ROOT.parent / "src"
if SRC.exists() and str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from dasos_engine.analysis.analyzer import AnalysisOptions, AnalysisSession, analyze, apply_ai_refinement  # noqa: E402
from dasos_engine.analysis.hatch import hatch_segments  # noqa: E402
from dasos_engine.analysis.palette import DEFAULT_THREADS, ThreadPalette, hex_to_rgb  # noqa: E402
from dasos_engine.analysis.providers import (AnthropicProvider, LocalCVProvider, ProviderError,  # noqa: E402
                                             refine_with_anthropic)
from dasos_engine.analysis.schema import AIOutputError  # noqa: E402
from dasos_engine.core.profiles import BUILTIN_PROFILES, get_profile  # noqa: E402
from dasos_engine.core.serialize import pattern_to_dict  # noqa: E402
from dasos_engine.core.types import StitchCommand  # noqa: E402
from dasos_engine.core.units import units_to_mm  # noqa: E402
from dasos_engine.digitize import DecisionError, build_pattern, parse_decisions  # noqa: E402

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg"}
ALLOWED_FORMATS = {"PNG", "JPEG"}
MAX_SESSIONS = 12
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

SESSIONS: "OrderedDict[str, AnalysisSession]" = OrderedDict()


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400, extra: dict | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.extra = extra or {}


def _safe_name(name: object) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]", "_", Path(str(name or "upload.png")).name)[:120]
    return base or "upload.png"


def read_image(payload: dict) -> tuple[str, bytes]:
    if not isinstance(payload, dict):
        raise ApiError("request body must be a JSON object")
    filename = _safe_name(payload.get("filename"))
    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ApiError("only PNG and JPG files are supported", 415)
    enc = payload.get("image_base64")
    if not isinstance(enc, str) or not enc:
        raise ApiError("image_base64 is required")
    try:
        data = base64.b64decode(enc, validate=True)
    except (binascii.Error, ValueError):
        raise ApiError("image_base64 is not valid base64") from None
    if len(data) > MAX_IMAGE_BYTES:
        raise ApiError("image is larger than 8 MB", 413)
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
    except (UnidentifiedImageError, OSError):
        raise ApiError("file is not a readable PNG or JPEG image", 415) from None
    if fmt not in ALLOWED_FORMATS:
        raise ApiError("file content is not PNG or JPEG", 415)
    return filename, data


def _options(payload: dict) -> AnalysisOptions:
    try:
        width = float(payload.get("target_width_mm", 60.0))
        k = int(payload.get("k_colors", 6))
    except (TypeError, ValueError):
        raise ApiError("target_width_mm and k_colors must be numbers") from None
    if not 1.0 <= width <= 300.0:
        raise ApiError("target_width_mm must be between 1 and 300")
    if not 1 <= k <= 12:
        raise ApiError("k_colors must be between 1 and 12")
    pname = payload.get("profile", "cotton_stable")
    if pname not in BUILTIN_PROFILES:
        raise ApiError(f"unknown profile {pname!r}")
    palette = None
    raw_palette = payload.get("palette")
    if raw_palette:
        if not isinstance(raw_palette, list) or not 1 <= len(raw_palette) <= 24:
            raise ApiError("palette must be a list of 1 to 24 threads")
        threads = []
        for t in raw_palette:
            if not isinstance(t, dict) or not isinstance(t.get("hex"), str) or not _HEX.match(t["hex"]):
                raise ApiError("each palette thread needs a hex colour like #C8102E")
            threads.append({"name": str(t.get("name", t["hex"]))[:30], "hex": t["hex"].upper()})
        palette = ThreadPalette(threads, name="custom")
    return AnalysisOptions(target_width_mm=width, k_colors=k, profile=get_profile(pname), palette=palette)


def _store(session: AnalysisSession) -> None:
    SESSIONS[session.analysis_id] = session
    while len(SESSIONS) > MAX_SESSIONS:
        SESSIONS.popitem(last=False)


def _session(analysis_id: object) -> AnalysisSession:
    if not isinstance(analysis_id, str) or analysis_id not in SESSIONS:
        raise ApiError("analysis not found or expired; analyse the image again", 404)
    return SESSIONS[analysis_id]


def interpretation_png(session: AnalysisSession) -> bytes:
    """The embroidery interpretation: each region painted with the thread it was mapped to.
    Unlabelled pixels (background, specks) stay white. This is the real thread approximation."""
    n = int(session.comp.max()) + 1
    colours = np.full((n, 3), 255, dtype=np.uint8)
    for r in session.regions:
        colours[r.comp_id] = np.array(hex_to_rgb(r.thread_hex), dtype=np.uint8)
    img = colours[session.comp]
    buf = io.BytesIO()
    Image.fromarray(img, "RGB").save(buf, format="PNG")
    return buf.getvalue()


def analyze_payload(payload: dict) -> dict:
    filename, data = read_image(payload)
    opts = _options(payload)
    provider = payload.get("provider", "local")
    if provider == "local":
        local = LocalCVProvider()
        session = analyze(io.BytesIO(data), filename, opts, provider=local.describe())
    elif provider == "ai":
        ai = AnthropicProvider()
        status = ai.status()
        if not status["available"]:
            raise ApiError(status["message"], 409, {"ai_status": status, "fallback": "local"})
        session = analyze(io.BytesIO(data), filename, opts, provider=ai.describe())
        table = [{"id": r.rid, "colour_hex": r.thread_hex, "area_mm2": round(r.m.area_mm2, 1),
                  "width_mm": round(r.m.width_mm, 2), "length_mm": round(r.m.length_mm, 1),
                  "stitch_type": r.rec["stitch_type"], "centroid_mm": [round(v, 1) for v in r.m.centroid_mm]}
                 for r in session.regions]
        try:
            raw = refine_with_anthropic(ai, data, table)
            session = apply_ai_refinement(session, raw, ai.describe())
        except ProviderError as exc:
            raise ApiError(str(exc), 502) from None
        except AIOutputError as exc:
            raise ApiError(f"AI answer was rejected and not used: {exc}", 502) from None
    else:
        raise ApiError("provider must be 'local' or 'ai'")
    _store(session)
    return {
        "analysis_id": session.analysis_id,
        "plan": session.plan,
        "interpretation_png_base64": base64.b64encode(interpretation_png(session)).decode("ascii"),
        "ai_status": AnthropicProvider().status(),
    }


def directions_payload(payload: dict) -> dict:
    sess = _session(payload.get("analysis_id"))
    rid = payload.get("region_id")
    try:
        region = sess.region(rid)
    except KeyError:
        raise ApiError(f"unknown region {rid!r}", 404) from None
    try:
        angle = float(payload.get("angle_deg", region.angle_deg or 0.0))
    except (TypeError, ValueError):
        raise ApiError("angle_deg must be a number") from None
    if not -180 <= angle <= 180:
        raise ApiError("angle_deg must be between -180 and 180")
    spacing = payload.get("spacing_mm", sess.options.profile.fill_row_spacing_mm)
    try:
        spacing = float(spacing)
    except (TypeError, ValueError):
        raise ApiError("spacing_mm must be a number") from None
    if not 0.2 <= spacing <= 5.0:
        raise ApiError("spacing_mm must be between 0.2 and 5")
    mask = sess.comp == region.comp_id
    segs = hatch_segments(mask, angle, spacing, sess.ppm, sess.height_px)
    return {"region_id": rid, "angle_deg": angle, "spacing_mm": spacing,
            "segments": segs, "segment_count": len(segs), "capped": len(segs) >= 4000}


def apply_payload(payload: dict) -> dict:
    sess = _session(payload.get("analysis_id"))
    try:
        decisions = parse_decisions(payload.get("decisions"), sess)
    except DecisionError as exc:
        raise ApiError(str(exc)) from None
    res = build_pattern(sess, decisions)
    pattern = res.pattern
    normal = [s for s in pattern.stitches if s.cmd is StitchCommand.NORMAL]
    if normal:
        w = units_to_mm(max(s.x for s in normal) - min(s.x for s in normal))
        h = units_to_mm(max(s.y for s in normal) - min(s.y for s in normal))
    else:
        w = h = 0.0
    dx, dy = res.offset_units
    return {
        "pattern": pattern_to_dict(pattern),
        "per_region": res.per_region,
        "violations": [{"severity": v.severity, "code": v.code, "message": v.message} for v in res.violations],
        "stats": {
            "stitch_count": pattern.stitch_count(),
            "sewn_length_mm": round(units_to_mm(pattern.sewn_length_units()), 2),
            "jump_count": sum(1 for s in pattern.stitches if s.cmd is StitchCommand.JUMP),
            "trim_count": sum(1 for s in pattern.stitches if s.cmd is StitchCommand.TRIM),
            "colour_changes": sum(1 for s in pattern.stitches if s.cmd is StitchCommand.COLOR_CHANGE),
            "thread_colours": pattern.thread_colors,
            "design_width_mm": round(w, 2),
            "design_height_mm": round(h, 2),
        },
        "frame_units": {"x": dx, "y": dy,
                        "w": round(sess.width_px / sess.ppm * 10, 3),
                        "h": round(sess.height_px / sess.ppm * 10, 3)},
        "hoop_mm": pattern.metadata.get("hoop_mm", [100.0, 100.0]),
        "engine_version": __import__("dasos_engine").__version__,
    }


def ai_status_payload() -> dict:
    return {"providers": [LocalCVProvider().status(), AnthropicProvider().status()]}


def palette_payload() -> dict:
    return {"threads": DEFAULT_THREADS,
            "note": "Generic planning palette. Replace with the thread chart you stock."}
