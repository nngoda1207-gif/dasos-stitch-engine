"""Qt-free desktop core: simulation model, document, project files, settings."""

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from dasos_desktop import settings  # noqa: E402
from dasos_desktop.bridge import pattern_sha256, run_analysis  # noqa: E402
from dasos_desktop.document import Document  # noqa: E402
from dasos_desktop.project import ProjectError, load_project, read_project, save_project  # noqa: E402
from dasos_desktop.simulation import Simulation  # noqa: E402

SAMPLE = ROOT / "samples" / "color_art.png"


# ---------- simulation ----------

def test_simulation_play_pause_reset():
    s = Simulation(100, speed=10)
    s.play()
    assert s.playing
    s.advance(0.25)          # steps are capped at 0.25 s; two steps make 0.5 s
    s.advance(0.25)
    assert s.index == 5
    s.pause()
    assert s.advance(5.0) is False and s.index == 5
    s.reset()
    assert s.index == 0 and not s.playing


def test_simulation_stops_at_end_and_clamps_stalls():
    s = Simulation(20, speed=100)
    s.play()
    s.advance(10.0)          # a huge stall is clamped to 0.25 s
    assert s.index == 20 and not s.playing


def test_simulation_seek_and_show_all_and_empty():
    s = Simulation(50)
    s.seek(999)
    assert s.index == 50
    s.seek(-4)
    assert s.index == 0
    empty = Simulation(0)
    empty.play()
    assert not empty.playing


def test_simulation_rejects_bad_speed():
    with pytest.raises(ValueError):
        Simulation(10).set_speed(0)


# ---------- document and project ----------

@pytest.fixture(scope="module")
def analysed_doc():
    doc = Document()
    doc.attach_analysis(SAMPLE, run_analysis(SAMPLE, {"width_mm": 60}))
    doc.regenerate()
    return doc


def test_document_defaults_and_validation(analysed_doc):
    assert len(analysed_doc.region_ids) == 5
    assert analysed_doc.stats()["stitches"] == 30
    with pytest.raises(ValueError):
        analysed_doc.set_field("r01", "stitch_type", "embroider")
    with pytest.raises(KeyError):
        analysed_doc.set_field("r01", "colour", "red")


def test_project_roundtrip_is_identical(tmp_path, analysed_doc):
    path = tmp_path / "design.dasos"
    data = save_project(analysed_doc, path)
    assert data["format"] == "dasos-project" and data["version"] == 1
    doc2, report = load_project(path)
    assert report["pattern_identical"] is True
    assert report["source_changed"] is False
    assert doc2.pattern_sha256() == analysed_doc.pattern_sha256()


def test_project_keeps_user_decisions(tmp_path, analysed_doc):
    doc = Document()
    doc.attach_analysis(SAMPLE, run_analysis(SAMPLE, {"width_mm": 60}))
    doc.set_field("r02", "stitch_type", "running")
    doc.set_field("r04", "thread_index", 0)
    doc.regenerate()
    path = tmp_path / "edited.dasos"
    save_project(doc, path)
    doc2, report = load_project(path)
    assert report["pattern_identical"] is True
    assert doc2.get_field("r02", "stitch_type") == "running"
    assert doc2.stats()["stitches"] == doc.stats()["stitches"]


def test_arabic_filename_survives_save_and_load(tmp_path):
    arabic = "تصميم دَاسُوس.png"
    src = tmp_path / arabic
    shutil.copy(SAMPLE, src)
    doc = Document()
    doc.attach_analysis(src, run_analysis(src, {"width_mm": 60}))
    doc.regenerate()
    proj = tmp_path / "مشروع دَاسُوس.dasos"
    save_project(doc, proj)
    raw = proj.read_text(encoding="utf-8")
    assert arabic in raw                      # stored as UTF-8, not escaped or replaced
    doc2, report = load_project(proj)
    assert doc2.name == arabic
    assert report["pattern_identical"] is True


def test_load_rejects_foreign_and_changed_versions(tmp_path):
    bad = tmp_path / "x.dasos"
    bad.write_text(json.dumps({"format": "other", "version": 1}), encoding="utf-8")
    with pytest.raises(ProjectError):
        read_project(bad)
    bad.write_text(json.dumps({"format": "dasos-project", "version": 99}), encoding="utf-8")
    with pytest.raises(ProjectError):
        read_project(bad)


def test_load_reports_missing_artwork(tmp_path, analysed_doc):
    path = tmp_path / "m.dasos"
    save_project(analysed_doc, path)
    moved = tmp_path / "moved"
    moved.mkdir()
    with pytest.raises(FileNotFoundError):
        load_project(path, image_path=moved / "absent.png")


def test_load_with_relocated_artwork_reports_source_change(tmp_path, analysed_doc):
    path = tmp_path / "r.dasos"
    save_project(analysed_doc, path)
    copy = tmp_path / "elsewhere.png"
    copy.write_bytes(SAMPLE.read_bytes()[:-1] + b"\x00")  # different bytes
    doc2, report = load_project(path, image_path=copy)
    assert report["source_changed"] is True


def test_pattern_signature_ignores_run_only_metadata(analysed_doc):
    first = pattern_sha256(analysed_doc.result.pattern)
    analysed_doc.result.pattern.metadata["analysis_id"] = "different-run"
    assert pattern_sha256(analysed_doc.result.pattern) == first


def test_pattern_signature_ignores_artwork_file_name_but_not_stitches(analysed_doc):
    import copy
    base = analysed_doc.result.pattern
    renamed = copy.deepcopy(base)
    renamed.metadata["source"] = "relocated-copy.png"
    assert pattern_sha256(renamed) == pattern_sha256(base)       # a rename is not a design change
    moved = copy.deepcopy(base)
    moved.stitches[1] = type(moved.stitches[1])(moved.stitches[1].x + 1, moved.stitches[1].y, moved.stitches[1].cmd)
    assert pattern_sha256(moved) != pattern_sha256(base)         # a stitch change is


def test_settings_roundtrip_and_recent_list(tmp_path, monkeypatch):
    monkeypatch.setenv("DASOS_CONFIG_DIR", str(tmp_path / "cfg"))
    cfg = settings.load()
    assert cfg["width_mm"] == 60.0
    for i in range(12):
        cfg = settings.add_recent(cfg, f"file{i}.png")
    assert len(cfg["recent_files"]) == settings.MAX_RECENT
    settings.save(cfg)
    assert settings.load()["recent_files"][0] == "file11.png"


def test_smoke_command_runs_the_real_path_and_exits_zero(capsys):
    from dasos_desktop.app import smoke
    assert smoke() == 0
    out = capsys.readouterr().out
    assert out.startswith("SMOKE OK") and "stitches=30" in out
