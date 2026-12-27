"""End-to-end test of the Phase 0 vertical slice on the committed sample."""

import json
from pathlib import Path

import pytest

from dasos_engine.cli import main
from dasos_engine.core.serialize import load_pattern
from dasos_engine.core.types import StitchCommand, StitchType
from dasos_engine.core.units import units_to_mm
from dasos_engine.pipeline import line_art_to_running_pattern

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "samples" / "simple_line_drawing.png"
GOLDEN = ROOT / "samples" / "expected" / "simple_line_drawing.running.json"

# Centerline lengths of the drawn shapes, from their geometry:
#   rectangle 240 x 120 px centerline perimeter ~704 px = 70.4 mm
#   diagonal (240, 120) px ~268 px = 26.8 mm
#   circle r ~58 px centerline ~364 px = 36.4 mm
EXPECTED_CENTERLINE_MM = 133.6


@pytest.fixture(scope="module")
def result():
    return line_art_to_running_pattern(SAMPLE, target_width_mm=60.0)


def test_sample_input_exists():
    assert SAMPLE.exists()


def test_pattern_has_no_blocking_errors(result):
    assert not result.has_errors, result.violations


def test_all_three_shapes_are_traced(result):
    assert len(result.objects) == 3, [o.object_id for o in result.objects]
    assert all(o.stitch_type is StitchType.RUNNING for o in result.objects)


def test_sewn_length_matches_drawn_centerlines(result):
    sewn = units_to_mm(result.pattern.sewn_length_units())
    assert sewn == pytest.approx(EXPECTED_CENTERLINE_MM, rel=0.08)


def test_stitch_program_structure(result):
    stitches = result.pattern.stitches
    assert stitches[-1].cmd is StitchCommand.END
    assert stitches[0].cmd is StitchCommand.JUMP
    assert sum(1 for s in stitches if s.cmd is StitchCommand.TRIM) == 3


def test_stitches_sit_inside_hoop(result):
    xs = [s.x for s in result.pattern.stitches]
    ys = [s.y for s in result.pattern.stitches]
    assert 0 <= min(xs) and max(xs) <= 1000
    assert 0 <= min(ys) and max(ys) <= 1000


def test_matches_golden_output(result):
    golden = load_pattern(GOLDEN)
    assert result.pattern.stitches == golden.stitches


def test_cli_writes_pattern_and_returns_zero(tmp_path):
    out = tmp_path / "out.json"
    code = main(["running-stitch", str(SAMPLE), "-o", str(out)])
    assert code == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["format"] == "dasos-pattern"
    assert len(data["stitches"]) > 0


def test_cli_profiles_command_returns_zero(capsys):
    assert main(["profiles"]) == 0
    assert "hoodie_fleece_stretch" in capsys.readouterr().out

