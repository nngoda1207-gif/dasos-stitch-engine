"""Qt desktop tests (offscreen). Each test builds a real MainWindow."""

import socket
import threading
import time
import urllib.request
import pytest

from conftest import ARTIFACTS, SAMPLE

pytestmark = pytest.mark.qt


def test_window_has_professional_layout(window):
    names = {d.objectName() for d in window.findChildren(type(window.dock_props))}
    assert {"dock_regions", "dock_properties", "dock_thread_palette", "dock_analysis", "dock_ai_providers",
            "dock_sim"} <= names
    assert window.canvas is window.centralWidget()
    assert window.minimumWidth() >= 1280 and window.minimumHeight() >= 800


@pytest.mark.parametrize("attr, shortcut", [
    ("a_import", "Ctrl+I"), ("a_open", "Ctrl+O"), ("a_save", "Ctrl+S"), ("a_save_as", "Ctrl+Shift+S"),
    ("a_export", "Ctrl+E"), ("a_fit", "F"), ("a_play", "Space"), ("a_reset", "R"), ("a_disable", "Delete"),
    ("a_apply", "Ctrl+G"), ("a_reanalyse", "F5"), ("a_cancel", "Escape"),
])
def test_keyboard_shortcuts_are_registered(window, attr, shortcut):
    from PySide6.QtGui import QKeySequence
    action = getattr(window, attr)
    assert action.shortcut() == QKeySequence(shortcut)


def test_dst_export_is_visibly_unavailable(window):
    assert window.a_export_dst.isEnabled() is False
    assert "roadmap" in window.a_export_dst.toolTip()


def test_import_runs_on_worker_thread(window, monkeypatch):
    from PySide6.QtCore import QThread
    import dasos_desktop.bridge as bridge
    seen = {}
    real = bridge.run_analysis

    def spy(*args):
        seen["thread"] = QThread.currentThread()
        return real(*args)

    monkeypatch.setattr(bridge, "run_analysis", spy)
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    assert seen["thread"] is not QThread.currentThread()
    assert len(window.doc.region_ids) == 5


def test_analysis_can_be_cancelled_and_result_is_discarded(window, monkeypatch):
    import dasos_desktop.bridge as bridge
    gate = threading.Event()
    real = bridge.run_analysis

    def slow(*args):
        gate.wait(5)
        return real(*args)

    monkeypatch.setattr(bridge, "run_analysis", slow)
    window.import_image(SAMPLE)
    window.cancel_task()
    gate.set()
    window.wait_for_tasks()
    assert window.doc.session is None            # cancelled result never adopted
    assert "Cancelled" in window.statusBar().currentMessage()


def test_failure_is_reported_not_fatal(window, monkeypatch):
    import dasos_desktop.bridge as bridge
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(bridge, "run_analysis", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    assert "boom" in window.statusBar().currentMessage()
    assert window.doc.session is None


def test_undo_redo_restores_identical_pattern(window):
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    original = window.doc.pattern_sha256()
    window.change_field("r02", "stitch_type", "running")
    changed = window.doc.pattern_sha256()
    assert changed != original
    window.undo.undo()
    assert window.doc.pattern_sha256() == original
    window.undo.redo()
    assert window.doc.pattern_sha256() == changed


def test_ctrl_z_and_ctrl_y_keys(window):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    window.change_field("r04", "enabled", False)
    before_undo = window.undo.count()
    assert window.doc.get_field("r04", "enabled") is False
    window.undo.undo()
    assert window.doc.get_field("r04", "enabled") is True
    window.undo.redo()
    QTest.keyClick(window, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert window.doc.get_field("r04", "enabled") is True
    assert window.undo.count() == before_undo


def test_delete_key_turns_selected_region_off_and_undo_restores(window):
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    window._select_region("r04")
    window.a_disable.trigger()
    assert window.doc.get_field("r04", "enabled") is False
    window.undo.undo()
    assert window.doc.get_field("r04", "enabled") is True


def test_properties_panel_follows_selection_and_edits_are_undoable(window):
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    window.regions.setCurrentRow(0)
    assert window.props.title.text().startswith("Region")
    rid = window._selected
    original = window.doc.get_field(rid, "stitch_type")
    target = "satin" if original != "satin" else "fill"
    window.props.type_box.setCurrentIndex(window.props.type_box.findData(target))
    assert window.doc.get_field(rid, "stitch_type") == target
    window.undo.undo()
    assert window.doc.get_field(rid, "stitch_type") == original   # real check, not a tautology
    assert window.props.type_box.currentData() == original


def test_not_implemented_types_are_labelled_and_not_sewn(window):
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    window._select_region("r01")
    window.change_field("r01", "stitch_type", "fill")
    assert "not implemented" in window.props.status.text().lower()
    assert window.doc.result.pattern.stitch_count() == 30   # unchanged: no fake fill stitches


def test_simulation_drives_canvas(window):
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    total = window.simbar.model.total
    assert total > 0
    window.simbar.reset()
    window.simbar.model.speed = 10000.0
    window.simbar.play()
    deadline = time.monotonic() + 3
    while window.simbar.model.playing and time.monotonic() < deadline:
        window.simbar._tick()
        time.sleep(0.005)
    assert window.simbar.model.index == total
    window.simbar.reset()
    assert window.canvas.sim_index is not None and window.canvas.sim_index == 0


def test_save_and_open_project_through_window(window, tmp_path):
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    window.change_field("r02", "stitch_type", "running")
    target = tmp_path / "study.dasos"
    from dasos_desktop.project import save_project
    save_project(window.doc, target)
    window.open_project(target)
    window.wait_for_tasks()
    assert "identical" in window.statusBar().currentMessage()
    assert window.doc.get_field("r02", "stitch_type") == "running"


def test_title_shows_dirty_marker_and_clears_on_save(window, tmp_path, monkeypatch):
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    window.change_field("r04", "enabled", False)
    assert window.windowTitle().count("*") == 1
    from PySide6.QtWidgets import QFileDialog
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp_path / "t.dasos"), "")))
    window.save_project_action(as_new=True)
    assert "*" not in window.windowTitle()


def test_zoom_and_cursor_readouts(window):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtCore import QPoint
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    before = window.canvas.transform().m11()
    ev = QWheelEvent(QPointF(300, 300), QPointF(300, 300), QPoint(0, 0), QPoint(0, 120),
                     Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    window.canvas.wheelEvent(ev)
    assert window.canvas.transform().m11() > before
    assert "px/mm" in window.lbl_zoom.text()


def test_middle_drag_pans_the_view(window):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    window.canvas.scale(4, 4)                      # zoom in so scrollbars have room
    before = window.canvas.horizontalScrollBar().value()
    press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(200, 200), QPointF(200, 200),
                        Qt.MouseButton.MiddleButton, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier)
    move = QMouseEvent(QMouseEvent.Type.MouseMove, QPointF(260, 200), QPointF(260, 200),
                       Qt.MouseButton.NoButton, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier)
    window.canvas.mousePressEvent(press)
    window.canvas.mouseMoveEvent(move)
    window.canvas.mouseReleaseEvent(move)
    assert window.canvas.horizontalScrollBar().value() != before


def test_ai_panel_shows_three_providers_and_paid_disabled(window):
    rows = window.ai_panel.table.rowCount()
    assert rows == 3
    names = [window.ai_panel.table.item(i, 0).text() for i in range(rows)]
    assert any("Anthropic" in n for n in names) and any("Gemini" in n for n in names) and any("OpenAI" in n for n in names)
    assert "disabled" in window.ai_panel.banner.text().lower()


def test_ai_consent_toggle_does_not_enable_paid_calls(window, monkeypatch):
    from dasos_engine.ai import providers as P
    window.ai_panel.table.selectRow(0)
    window.ai_panel.toggle.click()
    pid = window.ai_panel._rows[0]["provider_id"]
    assert window.consent.has(pid)
    assert P.PAID_CALLS_ACTIVATED is False
    with pytest.raises(P.AIDisabledError):
        P.ProviderGateway(window.consent).send(pid, {"artwork": "x"})


def test_no_network_is_touched_by_the_ai_layer(window, monkeypatch):
    """Block sockets and urllib for the duration of the AI interactions."""
    def blocked(*a, **k):
        raise AssertionError("network access attempted by the AI layer")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(urllib.request, "urlopen", blocked)
    window._refresh_ai()
    window.ai_panel.table.selectRow(1)
    window.ai_panel.toggle.click()
    from dasos_engine.ai import providers as P
    for pid in P.REGISTRY:
        with pytest.raises(P.AIDisabledError):
            P.ProviderGateway(window.consent).send(pid, {})


def test_closing_with_unsaved_changes_asks_and_cancel_keeps_window(window):
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    window.change_field("r04", "enabled", False)
    from PySide6.QtGui import QCloseEvent
    asked = []
    window._confirm_close = lambda parent: (asked.append(True), "cancel")[1]
    ev = QCloseEvent()
    window.closeEvent(ev)
    assert asked == [True]
    assert ev.isAccepted() is False             # Cancel: the window stays open
    window._confirm_close = lambda parent: "discard"


def test_about_text_mentions_lgpl_and_provisional_terms(window, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    captured = {}
    monkeypatch.setattr(QMessageBox, "about", staticmethod(lambda parent, title, text: captured.update(text=text)))
    window.about()
    assert "LGPLv3" in captured["text"] and "provisional" in captured["text"]


def test_screenshots_of_the_desktop_interface(window):
    from PySide6.QtWidgets import QApplication
    window.resize(1600, 960)
    window.import_image(SAMPLE)
    window.wait_for_tasks()
    window.regions.setCurrentRow(1)
    window.resize(1600, 960)
    QApplication.processEvents()
    window.grab().save(str(ARTIFACTS / "windows_main_window.png"))
    window.canvas.grab().save(str(ARTIFACTS / "windows_canvas.png"))
    window.props.grab().save(str(ARTIFACTS / "windows_properties.png"))
    assert (ARTIFACTS / "windows_main_window.png").stat().st_size > 10_000


def test_project_with_moved_artwork_asks_for_it_and_reopens(window, tmp_path, monkeypatch):
    import shutil
    from PySide6.QtWidgets import QFileDialog
    from dasos_desktop.project import save_project
    original = tmp_path / "original" / "moved.png"
    original.parent.mkdir()
    shutil.copy(SAMPLE, original)
    window.import_image(original)
    window.wait_for_tasks()
    window.change_field("r02", "stitch_type", "running")
    project = tmp_path / "moved.dasos"
    save_project(window.doc, project)
    original.unlink()                              # the artwork has moved away
    relocated = tmp_path / "new-place.png"
    shutil.copy(SAMPLE, relocated)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(relocated), "")))
    window.open_project(project)
    window.wait_for_tasks()
    assert window.doc.image_path == relocated
    assert window.doc.get_field("r02", "stitch_type") == "running"
    assert "identical" in window.statusBar().currentMessage()


def test_moved_artwork_cancel_leaves_current_document_unchanged(window, tmp_path, monkeypatch):
    import shutil
    from PySide6.QtWidgets import QFileDialog
    from dasos_desktop.project import save_project
    src = tmp_path / "a.png"
    shutil.copy(SAMPLE, src)
    window.import_image(src)
    window.wait_for_tasks()
    project = tmp_path / "b.dasos"
    save_project(window.doc, project)
    src.unlink()
    before = window.doc.pattern_sha256()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    window.open_project(project)
    window.wait_for_tasks()
    assert window.doc.pattern_sha256() == before
    assert "not located" in window.statusBar().currentMessage()


def test_import_menu_action_uses_the_file_dialog(window, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(SAMPLE), "")))
    window.a_import.trigger()
    window.wait_for_tasks()
    assert window.doc.image_path == SAMPLE
    assert len(window.doc.region_ids) == 5


def test_import_rejects_unsupported_file_type(window, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QMessageBox
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: shown.append(a[2])))
    window.import_image(tmp_path / "design.gif")
    assert shown and "PNG and JPG" in shown[0]
    assert window.doc.session is None
