"""Phase 2 HTTP API: analyse, directions, apply, AI status. Uses the real engine."""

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

import analysis_api as A  # noqa: E402
import server  # noqa: E402

COLOR = ROOT / "samples" / "color_art.png"


def _b64(path):
    return base64.b64encode(Path(path).read_bytes()).decode()


@pytest.fixture(autouse=True)
def _no_ai_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture(scope="module")
def analysed():
    body = A.analyze_payload({"filename": "color_art.png", "image_base64": _b64(COLOR),
                              "provider": "local", "target_width_mm": 80, "k_colors": 6})
    return body


def test_analyze_local_returns_plan_and_interpretation(analysed):
    plan = analysed["plan"]
    assert plan["summary"]["region_count"] == 5
    png = base64.b64decode(analysed["interpretation_png_base64"])
    img = Image.open(io.BytesIO(png))
    assert img.size == (400, 300)
    assert analysed["ai_status"]["available"] is False


def test_interpretation_uses_thread_colours_not_original(analysed):
    img = Image.open(io.BytesIO(base64.b64decode(analysed["interpretation_png_base64"]))).convert("RGB")
    colours = {c for _, c in img.getcolors(maxcolors=100000)}
    assert (0x11, 0x11, 0x11) in colours                     # black thread
    assert (0xC8, 0x10, 0x2E) in colours                     # red thread
    assert (0x1E, 0x6B, 0x3A) in colours or (0x7C, 0xC2, 0x42) in colours  # a green thread


def test_ai_provider_without_key_is_clearly_unavailable():
    with pytest.raises(A.ApiError) as exc:
        A.analyze_payload({"filename": "c.png", "image_base64": _b64(COLOR), "provider": "ai"})
    assert exc.value.status == 409
    assert "ANTHROPIC_API_KEY" in str(exc.value)
    assert exc.value.extra["fallback"] == "local"


def test_unknown_provider_and_bad_options_rejected():
    base = {"filename": "c.png", "image_base64": _b64(COLOR)}
    with pytest.raises(A.ApiError):
        A.analyze_payload({**base, "provider": "magic"})
    with pytest.raises(A.ApiError):
        A.analyze_payload({**base, "k_colors": 99})
    with pytest.raises(A.ApiError):
        A.analyze_payload({**base, "palette": [{"name": "x", "hex": "red"}]})
    with pytest.raises(A.ApiError) as exc:
        A.analyze_payload({"filename": "c.gif", "image_base64": _b64(COLOR)})
    assert exc.value.status == 415


def test_custom_palette_is_used(analysed):
    body = A.analyze_payload({"filename": "color_art.png", "image_base64": _b64(COLOR),
                              "target_width_mm": 80, "k_colors": 6,
                              "palette": [{"name": "Only ink", "hex": "#101010"},
                                          {"name": "Only paper", "hex": "#FAFAFA"}]})
    names = {r["colour"]["thread"]["name"] for r in body["plan"]["regions"]}
    assert names <= {"Only ink", "Only paper"}
    assert body["plan"]["palette"]["name"] == "custom"


def test_directions_returns_hatch_for_region(analysed):
    d = A.directions_payload({"analysis_id": analysed["analysis_id"], "region_id": "r01", "angle_deg": 30})
    assert d["segment_count"] > 10 and d["angle_deg"] == 30
    for (x0, y0), (x1, y1) in d["segments"]:
        assert 0 <= x0 <= 80 and 0 <= x1 <= 80 and 0 <= y0 <= 60 and 0 <= y1 <= 60


def test_directions_angle_changes_the_preview(analysed):
    a = A.directions_payload({"analysis_id": analysed["analysis_id"], "region_id": "r01", "angle_deg": 0})
    b = A.directions_payload({"analysis_id": analysed["analysis_id"], "region_id": "r01", "angle_deg": 45})
    assert a["segments"] != b["segments"]


def test_directions_errors(analysed):
    aid = analysed["analysis_id"]
    with pytest.raises(A.ApiError) as exc:
        A.directions_payload({"analysis_id": aid, "region_id": "r77"})
    assert exc.value.status == 404
    with pytest.raises(A.ApiError):
        A.directions_payload({"analysis_id": aid, "region_id": "r01", "angle_deg": 400})
    with pytest.raises(A.ApiError) as exc:
        A.directions_payload({"analysis_id": "nope", "region_id": "r01"})
    assert exc.value.status == 404


def test_apply_reports_per_region_status_and_valid_pattern(analysed):
    ap = A.apply_payload({"analysis_id": analysed["analysis_id"],
                          "decisions": [{"region_id": "r02", "stitch_type": "running"}]})
    statuses = {e["id"]: e["status"] for e in ap["per_region"]}
    assert statuses["r02"] == "sewn" and statuses["r01"] == "not_implemented"
    assert ap["pattern"]["format"] == "dasos-pattern"
    assert ap["stats"]["stitch_count"] > 0
    assert not [v for v in ap["violations"] if v["severity"] == "error"]
    assert ap["frame_units"]["w"] == pytest.approx(800.0, rel=1e-3)


def test_apply_rejects_bad_decisions(analysed):
    with pytest.raises(A.ApiError) as exc:
        A.apply_payload({"analysis_id": analysed["analysis_id"],
                         "decisions": [{"region_id": "r01", "stitch_type": "rainbow"}]})
    assert exc.value.status == 400


def test_sessions_expire_after_limit(analysed):
    old_id = analysed["analysis_id"]
    for _ in range(A.MAX_SESSIONS + 1):
        A.analyze_payload({"filename": "c.png", "image_base64": _b64(COLOR), "target_width_mm": 80})
    assert old_id not in A.SESSIONS
    with pytest.raises(A.ApiError) as exc:
        A.apply_payload({"analysis_id": old_id, "decisions": []})
    assert exc.value.status == 404


@pytest.fixture(scope="module")
def live():
    httpd = server.make_server("127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _post(url, obj):
    req = urllib.request.Request(url, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_http_ai_status_reports_no_key(live, monkeypatch):
    with urllib.request.urlopen(live + "/api/ai/status", timeout=10) as r:
        data = json.loads(r.read())
    names = {p["name"]: p for p in data["providers"]}
    assert names["local-cv"]["available"] is True
    assert names["anthropic"]["available"] is False


def test_http_full_flow(live):
    status, analysed = _post(live + "/api/analyze", {"filename": "color_art.png",
                                                     "image_base64": _b64(COLOR), "target_width_mm": 80})
    assert status == 200
    status, d = _post(live + "/api/directions", {"analysis_id": analysed["analysis_id"],
                                                 "region_id": "r01", "angle_deg": 15})
    assert status == 200 and d["segment_count"] > 0
    status, ap = _post(live + "/api/apply", {"analysis_id": analysed["analysis_id"], "decisions": []})
    assert status == 200 and ap["stats"]["stitch_count"] > 0


def test_http_ai_without_key_is_409(live):
    status, body = _post(live + "/api/analyze", {"filename": "c.png", "image_base64": _b64(COLOR),
                                                 "provider": "ai"})
    assert status == 409 and "ANTHROPIC_API_KEY" in body["error"]


def test_phase0_generate_route_still_works(live):
    sample = ROOT / "samples" / "simple_line_drawing.png"
    status, body = _post(live + "/api/generate", {"filename": sample.name, "image_base64": _b64(sample)})
    assert status == 200 and body["stats"]["stitch_count"] == 56


def test_jpeg_input_is_analysed():
    import numpy as np
    arr = np.full((120, 160, 3), 255, np.uint8)
    arr[30:90, 40:120] = (200, 16, 46)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=95)
    body = A.analyze_payload({"filename": "photo.jpg", "image_base64": base64.b64encode(buf.getvalue()).decode(),
                              "target_width_mm": 40, "k_colors": 3})
    assert body["plan"]["source"]["filename"] == "photo.jpg"
    assert any(r["colour"]["thread"]["name"] == "Red" for r in body["plan"]["regions"])
