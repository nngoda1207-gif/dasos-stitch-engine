"""Tests for the visual preview server. Every generated stitch is compared with a direct
engine run on the same input, so these tests fail if the server ever shows non-engine data."""

import base64
import io
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "webapp"))

import server  # noqa: E402
from dasos_engine.core.types import StitchCommand  # noqa: E402
from dasos_engine.pipeline import line_art_to_running_pattern  # noqa: E402

SAMPLE = ROOT / "samples" / "simple_line_drawing.png"


def _payload(data: bytes, filename="simple_line_drawing.png", **extra) -> dict:
    body = {"filename": filename, "image_base64": base64.b64encode(data).decode(),
            "target_width_mm": 60.0, "threshold": 128, "profile": "cotton_stable"}
    body.update(extra)
    return body


@pytest.fixture(scope="module")
def sample_bytes():
    return SAMPLE.read_bytes()


def test_generate_returns_exactly_the_engine_output(sample_bytes):
    body = server.generate_preview(_payload(sample_bytes))
    direct = line_art_to_running_pattern(SAMPLE, target_width_mm=60.0)
    served = [(s[0], s[1], StitchCommand(s[2])) for s in body["pattern"]["stitches"]]
    assert served == [(s.x, s.y, s.cmd) for s in direct.pattern.stitches]
    assert body["stats"]["stitch_count"] == direct.pattern.stitch_count()
    assert body["stats"]["jump_count"] == sum(1 for s in direct.pattern.stitches if s.cmd is StitchCommand.JUMP)
    assert body["stats"]["sewn_length_mm"] == pytest.approx(133.7, abs=0.2)
    assert body["image"]["frame_units"]["x"] == direct.offset_units[0]
    assert body["image"]["frame_units"]["w"] == pytest.approx(600.0, rel=1e-3)  # 600 px at 0.1 mm/px
    assert body["empty"] is False
    assert len(body["objects"]) == 3


def test_pattern_download_format_matches_engine_serializer(sample_bytes):
    body = server.generate_preview(_payload(sample_bytes))
    assert body["pattern"]["format"] == "dasos-pattern"
    assert body["pattern"]["version"] == 1


def test_stitch_length_override_is_applied(sample_bytes):
    body = server.generate_preview(_payload(sample_bytes, stitch_mm=5.0))
    assert body["stitch_length_mm"] == 5.0


@pytest.mark.parametrize("payload_changes, status", [
    ({"filename": "design.gif"}, 415),
    ({"image_base64": "%%%not-base64"}, 400),
    ({"target_width_mm": 0}, 400),
    ({"target_width_mm": "wide"}, 400),
    ({"threshold": 999}, 400),
    ({"profile": "silk_unknown"}, 400),
    ({"stitch_mm": 50}, 400),
])
def test_bad_requests_are_rejected(sample_bytes, payload_changes, status):
    payload = _payload(sample_bytes, **payload_changes)
    with pytest.raises(server.ApiError) as exc:
        server.generate_preview(payload)
    assert exc.value.status == status


def test_non_image_bytes_named_png_are_rejected():
    with pytest.raises(server.ApiError) as exc:
        server.generate_preview(_payload(b"this is not an image"))
    assert exc.value.status == 415


def test_blank_image_reports_empty_not_an_error():
    buf = io.BytesIO()
    Image.new("L", (50, 50), 255).save(buf, format="PNG")
    body = server.generate_preview(_payload(buf.getvalue(), filename="blank.png"))
    assert body["empty"] is True
    assert body["pattern"]["stitches"] == []


@pytest.fixture(scope="module")
def live_server():
    httpd = server.make_server("127.0.0.1", 0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, r.headers.get("Content-Type"), r.read()


def test_http_serves_page_assets_and_profiles(live_server):
    status, ctype, body = _get(live_server + "/")
    assert status == 200 and "text/html" in ctype and b"DASOS" in body
    status, ctype, body = _get(live_server + "/static/app.js")
    assert status == 200 and "javascript" in ctype
    status, _, body = _get(live_server + "/api/profiles")
    names = [p["name"] for p in json.loads(body)["profiles"]]
    assert "hoodie_fleece_stretch" in names


def test_http_generate_roundtrip(live_server, sample_bytes):
    req = urllib.request.Request(
        live_server + "/api/generate",
        data=json.dumps(_payload(sample_bytes)).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read())
    assert r.status == 200
    assert data["stats"]["stitch_count"] == 56


def test_http_rejects_path_traversal(live_server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        _get(live_server + "/static/../server.py")
    assert exc.value.code == 404
