import json
from pathlib import Path

import numpy as np
import pytest

from dasos_engine.analysis.analyzer import AnalysisOptions, analyze, apply_ai_refinement
from dasos_engine.analysis.analyzer import _direction_mode
from dasos_engine.analysis.schema import AIOutputError, validate_ai_refinement

ROOT = Path(__file__).resolve().parents[2]
COLOR = ROOT / "samples" / "color_art.png"


@pytest.fixture(scope="module")
def session():
    return analyze(COLOR, "color_art.png", AnalysisOptions(target_width_mm=80, k_colors=6))


def _by_thread(session, name):
    return [r for r in session.regions if r.thread_name == name]


def test_plan_is_json_serialisable_and_well_formed(session):
    plan = json.loads(json.dumps(session.plan))
    assert plan["format"] == "dasos-analysis" and plan["version"] == 1
    assert plan["provider"]["ai_connected"] is False
    assert "Local image analysis" in plan["provider"]["label"]
    assert plan["background"] == {"detected": True, "hex": "#FFFFFF"}
    assert plan["summary"]["design_width_mm"] == 80.0


def test_five_regions_with_expected_threads(session):
    assert len(session.regions) == 5
    assert len(_by_thread(session, "Red")) == 1
    assert len(_by_thread(session, "Black")) == 1
    assert len(_by_thread(session, "Yellow")) == 1


def test_red_disc_measurements_match_ground_truth(session):
    red = _by_thread(session, "Red")[0]
    assert red.m.area_mm2 == pytest.approx(np.pi * 14 ** 2, rel=0.05)
    assert red.m.width_mm == pytest.approx(28.0, rel=0.05)
    assert red.accurate is True
    assert red.rec["stitch_type"] == "fill"


def test_black_outline_is_running_stitch(session):
    black = _by_thread(session, "Black")[0]
    assert black.rec["stitch_type"] == "running"
    assert black.m.width_mm == pytest.approx(0.8, abs=0.2)
    assert black.angle_deg is None


def test_gradient_leaf_is_split_and_flagged_as_inaccurate(session):
    greens = [r for r in session.regions if "green" in r.thread_name.lower()]
    assert len(greens) == 2
    assert all(not r.accurate for r in greens)
    codes = {w["code"] for r in greens for w in r.warnings}
    assert {"COLOUR_NOT_ACCURATE", "GRADIENT_APPROXIMATED"} <= codes
    assert "GRADIENTS_PRESENT" in [w["code"] for w in session.plan["warnings"]]


def test_flat_regions_have_no_invented_direction(session):
    red = _by_thread(session, "Red")[0]
    assert red.direction_mode == "uniform" and red.flow == []
    greens = [r for r in session.regions if "green" in r.thread_name.lower()]
    assert all(r.flow and r.direction_mode == "uniform" for r in greens)


def test_unimplemented_types_are_marked(session):
    for r in session.regions:
        if r.rec["stitch_type"] != "running":
            codes = [w["code"] for w in r.warnings]
            assert "NOT_IMPLEMENTED" in codes
            assert r.implemented is False
    assert session.plan["summary"]["implemented_regions"] == 1


def test_analysis_is_deterministic(session):
    again = analyze(COLOR, "color_art.png", AnalysisOptions(target_width_mm=80, k_colors=6))
    assert again.plan["regions"] == session.plan["regions"]


def test_direction_mode_rule():
    assert _direction_mode([]) == "uniform"
    assert _direction_mode([10.0, 11.0, 9.0]) == "uniform"
    assert _direction_mode([0.0, 45.0, 90.0, 135.0]) == "curved"


def test_ai_refinement_changes_only_allowed_fields(session):
    before = {r.rid: (r.m.area_mm2, r.count, r.thread_index) for r in session.regions}
    raw = {"regions": [{"id": "r01", "name": "Rose petal", "stitch_type": "satin", "angle_deg": 35,
                        "notes": "smooth edge"}],
           "observations": ["Shading on the leaf runs horizontally."]}
    apply_ai_refinement(session, raw, {"name": "anthropic", "ai_connected": True, "label": "AI"})
    red = session.region("r01")
    assert red.name == "Rose petal"
    assert red.rec["stitch_type"] == "satin" and red.rec["reason"].startswith("AI suggestion")
    assert red.angle_deg == 35
    assert (red.m.area_mm2, red.count, red.thread_index) == before["r01"]
    assert session.plan["observations"] == ["Shading on the leaf runs horizontally."]
    assert session.plan["regions"][0]["recommendation"]["source"] == "ai"


@pytest.mark.parametrize("raw", [
    "not an object",
    {"regions": [{"id": "r99", "name": "x"}]},
    {"regions": [{"id": "r01", "stitch_type": "embroider"}]},
    {"regions": [{"id": "r01", "angle_deg": True}]},
    {"regions": [{"id": "r01", "angle_deg": 500}]},
    {"regions": "many"},
    {"regions": [{"name": "no id"}]},
])
def test_invalid_ai_output_is_rejected(session, raw):
    with pytest.raises(AIOutputError):
        validate_ai_refinement(raw, {r.rid for r in session.regions})


def test_ai_text_is_truncated_and_observations_capped():
    out = validate_ai_refinement({"regions": [{"id": "r01", "name": "n" * 500, "notes": "x" * 900}],
                                  "observations": ["o"] * 40}, {"r01"})
    assert len(out["regions"]["r01"]["name"]) == 40
    assert len(out["regions"]["r01"]["notes"]) == 240
    assert len(out["observations"]) == 12


def test_example_ai_refinement_file_matches_the_real_validator(session):
    """The shipped example must stay valid under the same validator the server uses."""
    example = json.loads((ROOT / "samples" / "expected" / "example_ai_refinement.json").read_text())
    example.pop("_note", None)
    cleaned = validate_ai_refinement(example, {r.rid for r in session.regions})
    assert set(cleaned["regions"]) == {"r01", "r02"}
