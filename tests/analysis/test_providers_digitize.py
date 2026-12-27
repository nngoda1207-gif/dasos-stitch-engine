import base64
import io
import json
import urllib.error
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from dasos_engine.analysis import providers as P
from dasos_engine.analysis.analyzer import AnalysisOptions, analyze
from dasos_engine.analysis.schema import AIOutputError
from dasos_engine.core.types import StitchCommand
from dasos_engine.digitize import DecisionError, RegionDecision, build_pattern, parse_decisions

ROOT = Path(__file__).resolve().parents[2]
COLOR = ROOT / "samples" / "color_art.png"


@pytest.fixture(scope="module")
def session():
    return analyze(COLOR, "color_art.png", AnalysisOptions(target_width_mm=80, k_colors=6))


# ---------- providers ----------

def test_ai_unavailable_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    st = P.AnthropicProvider().status()
    assert st["available"] is False and st["ai_connected"] is False
    assert "ANTHROPIC_API_KEY" in st["message"]
    with pytest.raises(P.ProviderError):
        P.refine_with_anthropic(P.AnthropicProvider(), b"", [])


def test_key_is_read_from_environment_and_never_echoed(monkeypatch):
    secret = "sk-test-DO-NOT-LEAK-12345"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret)
    st = P.AnthropicProvider(model="model-x").status()
    assert st["available"] is True and st["ai_connected"] is True
    assert "model-x" in st["label"]
    assert secret not in json.dumps(st)
    assert secret not in json.dumps(P.AnthropicProvider().describe())


def test_local_provider_needs_no_ai():
    st = P.LocalCVProvider().status()
    assert st["available"] is True and st["ai_connected"] is False
    assert "No AI model" in st["message"]


def test_parse_model_text_handles_fences_and_rejects_prose():
    assert P.parse_model_text('```json\n{"regions": []}\n```') == {"regions": []}
    with pytest.raises(AIOutputError):
        P.parse_model_text("Sure! Here is the analysis: ...")


def test_prepare_ai_image_downscales_and_returns_png():
    buf = io.BytesIO()
    Image.new("RGB", (3000, 1500), (10, 20, 30)).save(buf, format="JPEG")
    b64, media = P.prepare_ai_image(buf.getvalue())
    img = Image.open(io.BytesIO(base64.b64decode(b64)))
    assert media == "image/png" and max(img.size) == P.MAX_AI_IMAGE_DIM


def test_prompt_lists_ids_and_allowed_types():
    text = P.build_prompt([{"id": "r07", "colour_hex": "#C8102E", "area_mm2": 1, "width_mm": 2,
                            "length_mm": 3, "stitch_type": "fill", "centroid_mm": [1, 2]}])
    assert "id r07" in text and "running, satin, fill, zigzag, bean" in text
    assert "ONLY a JSON object" in text


class _FakeResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_refine_with_mocked_network_parses_answer(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-mock")
    answer = {"content": [{"type": "text", "text": json.dumps(
        {"regions": [{"id": "r01", "name": "Flower", "stitch_type": "fill", "angle_deg": 20}],
         "observations": []})}]}
    seen = {}

    def fake_urlopen(req, timeout=None):
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        seen["body"] = json.loads(req.data.decode())
        return _FakeResponse(json.dumps(answer).encode())

    monkeypatch.setattr(P.urllib.request, "urlopen", fake_urlopen)
    out = P.refine_with_anthropic(P.AnthropicProvider(model="m"), _png_bytes(), [])
    assert out["regions"][0]["name"] == "Flower"
    assert seen["headers"]["x-api-key"] == "sk-test-mock"
    assert seen["body"]["model"] == "m"
    assert seen["body"]["messages"][0]["content"][0]["type"] == "image"


def test_refine_maps_http_errors_without_leaking_details(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-mock")

    def boom(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "unauthorized", {}, None)

    monkeypatch.setattr(P.urllib.request, "urlopen", boom)
    with pytest.raises(P.ProviderError) as exc:
        P.refine_with_anthropic(P.AnthropicProvider(), _png_bytes(), [])
    assert "401" in str(exc.value) and "sk-test-mock" not in str(exc.value)


def _png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (255, 0, 0)).save(buf, format="PNG")
    return buf.getvalue()


# ---------- digitize: approved decisions -> Pattern ----------

def test_default_build_sews_only_running_regions(session):
    res = build_pattern(session)
    status = {e["id"]: e["status"] for e in res.per_region}
    assert status["r04"] == "sewn"
    assert all(v == "not_implemented" for k, v in status.items() if k != "r04")
    assert res.pattern.thread_colors == ["#111111"]
    assert res.pattern.metadata["stitch_types_generated"] == ["running"]
    assert not res.has_errors
    assert res.pattern.stitches[-1].cmd is StitchCommand.END


def test_enabling_fill_does_not_fake_stitches(session):
    base = build_pattern(session).pattern.stitch_count()
    res = build_pattern(session, {"r01": RegionDecision("r01", stitch_type="fill")})
    assert res.pattern.stitch_count() == base
    assert next(e for e in res.per_region if e["id"] == "r01")["status"] == "not_implemented"


def test_turning_a_region_off_and_empty_design(session):
    res = build_pattern(session, {"r04": RegionDecision("r04", enabled=False)})
    assert next(e for e in res.per_region if e["id"] == "r04")["status"] == "disabled"
    assert res.pattern.stitches == [] and res.pattern.thread_colors == []


def test_two_threads_produce_a_colour_change(session):
    decisions = {
        "r04": RegionDecision("r04", thread_index=0),                # Black
        "r02": RegionDecision("r02", stitch_type="running", thread_index=4),  # Dark green
    }
    res = build_pattern(session, decisions)
    cmds = [s.cmd for s in res.pattern.stitches]
    assert cmds.count(StitchCommand.COLOR_CHANGE) == 1
    assert len(res.pattern.thread_colors) == 2
    assert not res.has_errors
    assert next(e for e in res.per_region if e["id"] == "r02")["stitches"] > 0


def test_stitch_counts_are_exact_for_sewn_regions(session):
    res = build_pattern(session)
    total = sum(e["stitches"] for e in res.per_region)
    assert total == res.pattern.stitch_count()


def test_geometry_stays_inside_hoop(session):
    res = build_pattern(session, {"r02": RegionDecision("r02", stitch_type="running")})
    xs = [s.x for s in res.pattern.stitches]
    ys = [s.y for s in res.pattern.stitches]
    assert 0 <= min(xs) and max(xs) <= 1000 and 0 <= min(ys) and max(ys) <= 1000


@pytest.mark.parametrize("raw", [
    [{"region_id": "r99"}],
    [{"region_id": "r04", "thread_index": 99}],
    [{"region_id": "r04", "stitch_type": "embroider"}],
    [{"region_id": "r04", "angle_deg": 999}],
    [{"region_id": "r04", "stitch_length_mm": 50}],
    [{"region_id": "r04", "enabled": "yes"}],
    [{"region_id": "r04"}, {"region_id": "r04"}],
    "not a list",
])
def test_bad_decisions_are_rejected(session, raw):
    with pytest.raises(DecisionError):
        parse_decisions(raw, session)
