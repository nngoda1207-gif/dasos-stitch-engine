"""Phase 3 acceptance scenario, step by step, on a real MainWindow. Each stage asserts on what
the user would see (canvas scene contents, panels, status bar), not only on engine output.
Arabic filenames are used throughout."""

import shutil

import pytest

from conftest import ARTIFACTS, SAMPLE

pytestmark = pytest.mark.qt
ARABIC_IMAGE = "تصميم دَاسُوس.png"
ARABIC_PROJECT = "مشروع دَاسُوس.dasos"


def _settle(window):
    """Process pending layout and resize events, then refit, so screenshots show the final state."""
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()
    window.canvas.fit_design()
    QApplication.processEvents()


def _scene_counts(window):
    from PySide6.QtWidgets import QGraphicsPathItem, QGraphicsPixmapItem
    items = window.canvas.scene().items()
    return {
        "pixmaps": sum(isinstance(i, QGraphicsPixmapItem) for i in items),
        "paths": sum(isinstance(i, QGraphicsPathItem) for i in items),
        "total": len(items),
    }


def test_phase3_acceptance_scenario(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from dasos_desktop.project import load_project

    # 1. Open an image (Arabic filename)
    image = tmp_path / ARABIC_IMAGE
    shutil.copy(SAMPLE, image)
    window.import_image(image)
    window.wait_for_tasks()
    assert window.doc.image_path.name == ARABIC_IMAGE
    assert ARABIC_IMAGE in window.doc.name

    # 2. Local analysis ran: regions listed, analysis panel filled, no AI involved
    assert window.regions.count() == 5
    assert "Local image analysis" in window.doc.session.plan["provider"]["label"]
    assert "Regions" in window.analysis.toPlainText()

    # 3. The design is displayed: artwork pixmap and stitch paths exist in the scene
    window.regenerate()
    counts = _scene_counts(window)
    assert counts["pixmaps"] == 1 and counts["paths"] >= 2
    _settle(window)
    window.grab().save(str(ARTIFACTS / "scenario_1_imported_analysed.png"))

    # 4. Edit a region (type change) and regenerate
    before = window.doc.stats()["stitches"]
    window._select_region("r02")
    window.change_field("r02", "stitch_type", "running")
    window.regenerate()
    after_edit = window.doc.stats()["stitches"]
    assert after_edit > before
    assert "stitches" in window.lbl_stats.text()
    _settle(window)
    window.grab().save(str(ARTIFACTS / "scenario_2_edited_regenerated.png"))

    # 5. Undo and redo restore the exact pattern
    edited_sig = window.doc.pattern_sha256()
    window.undo.undo()
    assert window.doc.stats()["stitches"] == before
    window.undo.redo()
    assert window.doc.pattern_sha256() == edited_sig

    # 6. Save a .dasos project with an Arabic name, then reload it
    project = tmp_path / ARABIC_PROJECT
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(project), "")))
    window.save_project_action(as_new=True)
    assert project.exists()
    assert ARABIC_PROJECT in project.name
    assert "*" not in window.windowTitle()
    doc2, report = load_project(project)
    assert report["pattern_identical"] is True
    assert doc2.name == ARABIC_IMAGE

    # 7. Reopen the project in the window and confirm the same design is displayed
    window.open_project(project)
    window.wait_for_tasks()
    assert window.doc.pattern_sha256() == edited_sig
    assert window.doc.stats()["stitches"] == after_edit
    assert "identical" in window.statusBar().currentMessage()
    _settle(window)
    window.grab().save(str(ARTIFACTS / "scenario_3_reopened_project.png"))
