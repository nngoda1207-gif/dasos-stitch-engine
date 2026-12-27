import json
import math

import pytest

from dasos_engine.core.constraints import GENERIC_DST, MachineConstraints, validate_pattern
from dasos_engine.core.geometry import (cubic_bezier_points, flatten_bezier_path,
                                        polyline_length, resample_polyline)
from dasos_engine.core.profiles import BUILTIN_PROFILES, FabricProfile, get_profile, load_profile_file
from dasos_engine.core.serialize import load_pattern, pattern_from_dict, pattern_to_dict, save_pattern
from dasos_engine.core.types import Pattern, Stitch, StitchCommand
from dasos_engine.core.units import UNITS_PER_MM, mm_to_units, to_units, units_to_mm

J, N, T = StitchCommand.JUMP, StitchCommand.NORMAL, StitchCommand.TRIM


def test_unit_conventions():
    assert UNITS_PER_MM == 10
    assert mm_to_units(2.5) == 25
    assert to_units(0.25) == pytest.approx(2.5)
    assert units_to_mm(25) == pytest.approx(2.5)


def test_bezier_straight_line_has_correct_endpoints_and_length():
    pts = cubic_bezier_points((0, 0), (1, 0), (2, 0), (3, 0), segments=10)
    assert pts[0] == (0, 0)
    assert pts[-1] == pytest.approx((3, 0))
    assert polyline_length(pts) == pytest.approx(3.0)


def test_flatten_bezier_path_joins_curves():
    ctrl = [(0, 0), (0, 1), (1, 1), (1, 0), (2, -1), (3, -1), (3, 0)]  # 3k+1 = 7
    path = flatten_bezier_path(ctrl, segments_per_curve=8)
    assert path[0] == (0, 0)
    assert path[-1] == pytest.approx((3, 0))
    assert len(path) == 1 + 2 * 8


def test_flatten_rejects_bad_control_count():
    with pytest.raises(ValueError):
        flatten_bezier_path([(0, 0), (1, 1), (2, 2)])


def test_resample_straight_line():
    pts = resample_polyline([(0, 0), (10, 0)], 2.5)
    assert [round(x, 6) for x, _ in pts] == [0, 2.5, 5, 7.5, 10]


def test_resample_follows_corners_by_arc_length():
    pts = resample_polyline([(0, 0), (5, 0), (5, 5)], 2.5)
    flat = [v for pt in pts for v in pt]
    assert flat == pytest.approx([0, 0, 2.5, 0, 5, 0, 5, 2.5, 5, 5])


def test_resample_short_tail_keeps_endpoint():
    pts = resample_polyline([(0, 0), (10, 0)], 3.0)
    assert len(pts) == 5
    assert pts[-1] == (10, 0)


def test_builtin_profiles():
    assert {"cotton_stable", "hoodie_fleece_stretch"} <= set(BUILTIN_PROFILES)
    assert get_profile("hoodie_fleece_stretch").category == "stretch"
    with pytest.raises(KeyError):
        get_profile("nope")


def test_profile_validation():
    with pytest.raises(ValueError):
        FabricProfile("x", "silk", 2.5, 0.4, 0.1, "none", "n")
    with pytest.raises(ValueError):
        FabricProfile.from_dict({**get_profile("cotton_stable").to_dict(), "colour": "red"})


def test_profile_file_roundtrip(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(get_profile("cotton_stable").to_dict()), encoding="utf-8")
    assert load_profile_file(path) == get_profile("cotton_stable")


def _pattern(*stitches):
    return Pattern(stitches=list(stitches))


def test_clean_pattern_has_no_violations():
    p = _pattern(Stitch(100, 100, J), Stitch(125, 100, N), Stitch(150, 100, T))
    assert validate_pattern(p, GENERIC_DST) == []


def test_stitch_too_long_is_error():
    p = _pattern(Stitch(100, 100, J), Stitch(230, 100, N))  # 13.0 mm
    v = validate_pattern(p, GENERIC_DST)
    assert [x.code for x in v if x.severity == "error"] == ["STITCH_TOO_LONG"]


def test_outside_hoop_is_error():
    p = _pattern(Stitch(-5, 100, J), Stitch(100, 100, N))
    assert "OUTSIDE_HOOP" in [x.code for x in validate_pattern(p, GENERIC_DST)]


def test_long_jump_is_warning_not_error():
    p = _pattern(Stitch(0, 0, J), Stitch(200, 0, J))  # 20 mm jump
    v = validate_pattern(p, GENERIC_DST)
    assert [(x.code, x.severity) for x in v] == [("JUMP_SPLIT_REQUIRED", "warning")]


def test_stitch_count_limit():
    small = MachineConstraints("tiny", 100, 100, 12.1, 0.2, 12.1, max_stitches=1)
    p = _pattern(Stitch(0, 0, J), Stitch(25, 0, N), Stitch(50, 0, N))
    assert "STITCH_COUNT" in [x.code for x in validate_pattern(p, small)]


def test_serialize_roundtrip(tmp_path):
    p = Pattern(stitches=[Stitch(1, 2, J), Stitch(3, 4, N), Stitch(3, 4, T), Stitch(3, 4, StitchCommand.END)],
                thread_colors=["#112233"], metadata={"k": 1})
    assert pattern_from_dict(pattern_to_dict(p)) == p
    save_pattern(p, tmp_path / "p.json")
    from dasos_engine.core.serialize import load_pattern as lp
    assert lp(tmp_path / "p.json") == p


def test_serialize_rejects_foreign_file():
    with pytest.raises(ValueError):
        pattern_from_dict({"format": "other", "version": 1, "stitches": []})
