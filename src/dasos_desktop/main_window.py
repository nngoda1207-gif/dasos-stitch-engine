"""Main window: menus, toolbar, dock panels, canvas, simulation bar and status bar.
All document changes go through undoable commands; all engine work runs on the thread pool."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtGui import QAction, QKeySequence, QUndoStack
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QDockWidget, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QLabel, QMainWindow, QMessageBox, QProgressBar,
                               QSpinBox)

from dasos_engine import __version__ as engine_version
from dasos_engine.ai import providers as ai_registry
from dasos_engine.core.profiles import BUILTIN_PROFILES
from dasos_engine.core.serialize import save_pattern

from dasos_desktop import __version__, bridge, settings
from dasos_desktop.canvas import DesignCanvas
from dasos_desktop.commands import SetRegionFieldCommand
from dasos_desktop.document import AnalysisOptionsDoc, Document
from dasos_desktop.panels import (AIProvidersPanel, AnalysisPanel, PropertiesPanel, RegionList,
                                  SimulationBar, ThreadPanel)
from dasos_desktop.project import ProjectError, load_project, read_project, save_project
from dasos_desktop.worker import Task

IMAGE_FILTER = "Images (*.png *.jpg *.jpeg)"
PROJECT_FILTER = "DASOS project (*.dasos)"
PATTERN_FILTER = "Stitch pattern JSON (*.json)"


class AnalysisSettingsDialog(QDialog):
    def __init__(self, cfg: dict, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Analysis settings")
        self.width_mm = QDoubleSpinBox()
        self.width_mm.setRange(1.0, 300.0)
        self.width_mm.setValue(float(cfg["width_mm"]))
        self.width_mm.setSuffix(" mm")
        self.k = QSpinBox()
        self.k.setRange(1, 12)
        self.k.setValue(int(cfg["k_colors"]))
        self.profile = QComboBox()
        for name in BUILTIN_PROFILES:
            self.profile.addItem(name, name)
        self.profile.setCurrentIndex(max(0, self.profile.findData(cfg["profile"])))
        form = QFormLayout(self)
        form.addRow("Design width", self.width_mm)
        form.addRow("Colours to find", self.k)
        form.addRow("Fabric profile", self.profile)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self) -> dict:
        return {"width_mm": self.width_mm.value(), "k_colors": self.k.value(),
                "profile": self.profile.currentData()}


def ask_close_action(parent) -> str:
    """Default close prompt: returns 'save', 'discard' or 'cancel'. A modal dialog; tests inject a
    different function instead of waiting on it."""
    box = QMessageBox(parent)
    box.setWindowTitle("DASOS Digitizer")
    box.setText("Save changes to the project before closing?")
    box.setStandardButtons(QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                           | QMessageBox.StandardButton.Cancel)
    answer = box.exec()
    return {QMessageBox.StandardButton.Save: "save",
            QMessageBox.StandardButton.Discard: "discard"}.get(answer, "cancel")


class MainWindow(QMainWindow):
    def __init__(self, confirm_close=None) -> None:
        super().__init__()
        self._confirm_close = confirm_close or ask_close_action
        self._closing = False
        self.cfg = settings.load()
        self.doc = Document()
        self.undo = QUndoStack(self)
        self.undo.cleanChanged.connect(lambda _c: self._update_title())
        self.consent = ai_registry.ConsentState()
        self._task: Task | None = None
        self._selected: str | None = None

        self.canvas = DesignCanvas()
        self.setCentralWidget(self.canvas)
        self.regions = RegionList()
        self.props = PropertiesPanel()
        self.threads = ThreadPanel()
        self.analysis = AnalysisPanel()
        self.ai_panel = AIProvidersPanel()
        self.simbar = SimulationBar()

        self.dock_regions = self._dock("Regions", self.regions, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.dock_props = self._dock("Properties", self.props, Qt.DockWidgetArea.RightDockWidgetArea)
        self.dock_threads = self._dock("Thread palette", self.threads, Qt.DockWidgetArea.RightDockWidgetArea)
        self.dock_analysis = self._dock("Analysis", self.analysis, Qt.DockWidgetArea.RightDockWidgetArea)
        self.dock_ai = self._dock("AI providers", self.ai_panel, Qt.DockWidgetArea.RightDockWidgetArea)
        self.tabifyDockWidget(self.dock_props, self.dock_threads)
        self.tabifyDockWidget(self.dock_threads, self.dock_analysis)
        self.tabifyDockWidget(self.dock_analysis, self.dock_ai)
        self.dock_props.raise_()
        self.dock_sim = QDockWidget("Simulation", self)
        self.dock_sim.setWidget(self.simbar)
        self.dock_sim.setObjectName("dock_sim")
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.dock_sim)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(160)
        self.progress.hide()
        self.lbl_stats = QLabel("No design")
        self.lbl_cursor = QLabel("")
        self.lbl_zoom = QLabel("")
        status = self.statusBar()
        status.addWidget(self.lbl_stats, 1)
        status.addPermanentWidget(self.progress)
        status.addPermanentWidget(self.lbl_cursor)
        status.addPermanentWidget(self.lbl_zoom)

        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._wire()
        self._refresh_ai()
        self._update_title()
        self._rebuild_recent_menu()
        self.canvas.show_hoop = bool(self.cfg.get("show_hoop", True))
        self.canvas.show_artwork = bool(self.cfg.get("show_artwork", True))
        self.canvas.show_arrows = bool(self.cfg.get("show_arrows", True))
        self.resize(1600, 960)
        self.setMinimumSize(1280, 800)
        self.statusBar().showMessage("Import an artwork image (Ctrl+I) or open a project (Ctrl+O).", 8000)

    # ----- construction -----
    def _dock(self, title: str, widget, area) -> QDockWidget:
        d = QDockWidget(title, self)
        d.setObjectName("dock_" + title.lower().replace(" ", "_"))
        d.setWidget(widget)
        self.addDockWidget(area, d)
        return d

    def _act(self, text: str, slot, shortcut: str | None = None, checkable: bool = False,
             checked: bool = False, tip: str | None = None) -> QAction:
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.setCheckable(checkable)
        if checkable:
            a.setChecked(checked)
        if tip:
            a.setStatusTip(tip)
        a.triggered.connect(slot)
        self.addAction(a)
        return a

    def _build_actions(self) -> None:
        self.a_import = self._act("Import artwork…", self.import_image_dialog, "Ctrl+I")
        self.a_open = self._act("Open project…", self.open_project_dialog, "Ctrl+O")
        self.a_save = self._act("Save project", self.save_project_action, "Ctrl+S")
        self.a_save_as = self._act("Save project as…", lambda: self.save_project_action(True), "Ctrl+Shift+S")
        self.a_export = self._act("Export stitch pattern (JSON)…", self.export_pattern_dialog, "Ctrl+E")
        self.a_export_dst = QAction("Export DST machine file (not built yet)", self)
        self.a_export_dst.setEnabled(False)
        self.a_export_dst.setToolTip("DST export is on the roadmap after stitch generation is validated.")
        self.a_quit = self._act("Exit", self.close, "Ctrl+Q")
        # Plain Undo/Redo actions. The stack's own actions put the full command text on the button,
        # which truncates on the toolbar; the command is shown in the tooltip instead.
        self.a_undo = self._act("Undo", self.undo.undo, "Ctrl+Z")
        self.a_redo = self._act("Redo", self.undo.redo, "Ctrl+Y")
        self.a_redo.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        self.a_undo.setEnabled(False)
        self.a_redo.setEnabled(False)
        self.undo.canUndoChanged.connect(self.a_undo.setEnabled)
        self.undo.canRedoChanged.connect(self.a_redo.setEnabled)
        self.undo.undoTextChanged.connect(lambda t: self.a_undo.setToolTip(f"Undo: {t}" if t else "Undo"))
        self.undo.redoTextChanged.connect(lambda t: self.a_redo.setToolTip(f"Redo: {t}" if t else "Redo"))
        self.a_disable = self._act("Turn region off / on", self.toggle_selected_sew, "Delete")
        self.a_apply = self._act("Regenerate stitches", self.regenerate, "Ctrl+G")
        self.a_reanalyse = self._act("Analyse again", self.reanalyse, "F5")
        self.a_settings = self._act("Analysis settings…", self.analysis_settings_dialog)
        self.a_fit = self._act("Fit to screen", self.fit_view, "F")
        self.a_show_art = self._act("Show artwork", self._toggle_art, "Ctrl+Shift+A", True, self.canvas.show_artwork)
        self.a_show_hoop = self._act("Show hoop", self._toggle_hoop, "Ctrl+Shift+H", True, self.canvas.show_hoop)
        self.a_show_arrows = self._act("Show direction arrows", self._toggle_arrows, "Ctrl+Shift+D", True,
                                       self.canvas.show_arrows)
        self.a_play = self._act("Play / pause simulation", self.simbar.toggle_play, "Space")
        self.a_reset = self._act("Reset simulation", self.simbar.reset, "R")
        self.a_cancel = self._act("Cancel analysis", self.cancel_task, "Escape")
        self.a_ai = self._act("AI providers…", lambda: self.dock_ai.show() or self.dock_ai.raise_())
        self.a_about = self._act("About DASOS Digitizer", self.about)

    def _build_menus(self) -> None:
        m = self.menuBar()
        f = m.addMenu("&File")
        for a in (self.a_import, self.a_open, None, self.a_save, self.a_save_as, None, self.a_export,
                  self.a_export_dst, None):
            f.addSeparator() if a is None else f.addAction(a)
        self.menu_recent = f.addMenu("Recent projects and images")
        f.addSeparator()
        f.addAction(self.a_quit)
        e = m.addMenu("&Edit")
        e.addAction(self.a_undo)
        e.addAction(self.a_redo)
        e.addSeparator()
        e.addAction(self.a_disable)
        e.addAction(self.a_apply)
        v = m.addMenu("&View")
        v.addAction(self.a_fit)
        v.addAction(self.a_show_art)
        v.addAction(self.a_show_hoop)
        v.addAction(self.a_show_arrows)
        v.addSeparator()
        for d in (self.dock_regions, self.dock_props, self.dock_threads, self.dock_analysis, self.dock_ai, self.dock_sim):
            v.addAction(d.toggleViewAction())
        a = m.addMenu("&Analysis")
        a.addAction(self.a_reanalyse)
        a.addAction(self.a_settings)
        s = m.addMenu("&Simulate")
        s.addAction(self.a_play)
        s.addAction(self.a_reset)
        s.addAction(self.a_cancel)
        st = m.addMenu("&Settings")
        st.addAction(self.a_ai)
        h = m.addMenu("&Help")
        h.addAction(self.a_about)

    def _build_toolbar(self) -> None:
        tb = self.addToolBar("Main")
        tb.setObjectName("toolbar_main")
        tb.setMovable(False)
        for a in (self.a_import, self.a_open, self.a_save, None, self.a_undo, self.a_redo, None,
                  self.a_reanalyse, self.a_apply, None, self.a_fit):
            tb.addSeparator() if a is None else tb.addAction(a)

    def _wire(self) -> None:
        self.regions.regionSelected.connect(self._select_region)
        self.props.edited.connect(self.change_field)
        self.canvas.cursorMoved.connect(lambda x, y: self.lbl_cursor.setText(f"x {x:.1f} mm   y {y:.1f} mm"))
        self.canvas.zoomChanged.connect(lambda z: self.lbl_zoom.setText(f"zoom {z:.1f} px/mm"))
        self.simbar.indexChanged.connect(self._sim_changed)
        self.ai_panel.consentChanged.connect(self._consent_changed)

    # ----- task handling -----
    def _start(self, fn, *args, on_done, label: str) -> None:
        if self._task is not None:
            self.statusBar().showMessage("Please wait: another task is running (Esc cancels).", 5000)
            return
        task = Task(fn, *args)
        self._task = task
        task.signals.done.connect(lambda result: self._finish(task, on_done, result))
        task.signals.failed.connect(lambda msg: self._fail(task, msg))
        self.progress.show()
        self.statusBar().showMessage(label)
        QThreadPool.globalInstance().start(task)

    def _finish(self, task: Task, on_done, result) -> None:
        if task is not self._task:
            return
        self._task = None
        self.progress.hide()
        on_done(result)

    def _fail(self, task: Task, msg: str) -> None:
        if task is not self._task:
            return
        self._task = None
        self.progress.hide()
        self.statusBar().showMessage("Failed: " + msg, 10000)
        QMessageBox.warning(self, "DASOS Digitizer", msg)

    def cancel_task(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None
            self.progress.hide()
            self.statusBar().showMessage("Cancelled. The engine work finishes in the background; its result is discarded.", 8000)

    def wait_for_tasks(self) -> None:
        """For tests and scripts: block until background work is done and its results delivered."""
        QThreadPool.globalInstance().waitForDone()
        QApplication.processEvents()

    # ----- import / analysis -----
    def import_image_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import artwork", "", IMAGE_FILTER)
        if path:
            self.import_image(path)

    def import_image(self, path: str | Path) -> None:
        p = Path(path)
        if p.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            QMessageBox.warning(self, "DASOS Digitizer", "Only PNG and JPG images are supported.")
            return
        options = {"width_mm": self.cfg["width_mm"], "k_colors": self.cfg["k_colors"],
                   "profile": self.cfg["profile"], "palette": None}
        self._start(bridge.run_analysis, p, options, on_done=lambda s: self._analysis_done(p, s),
                    label=f"Analysing {p.name} …")

    def _analysis_done(self, path: Path, session) -> None:
        doc = Document(options=AnalysisOptionsDoc(width_mm=self.cfg["width_mm"], k_colors=self.cfg["k_colors"],
                                                  profile=self.cfg["profile"]))
        doc.attach_analysis(path, session)
        self._adopt(doc, fit=True)
        self.cfg = settings.add_recent(self.cfg, str(path))
        self._save_settings()
        self.statusBar().showMessage(f"Analysed {path.name}: {len(session.regions)} regions.", 8000)

    def reanalyse(self) -> None:
        if self.doc.image_path is not None:
            self.import_image(self.doc.image_path)

    def analysis_settings_dialog(self) -> None:
        dlg = AnalysisSettingsDialog(self.cfg, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.cfg.update(dlg.values())
            self._save_settings()
            self.statusBar().showMessage("Analysis settings saved. They apply to the next analysis.", 6000)

    def _adopt(self, doc: Document, fit: bool) -> None:
        self.doc = doc
        self.undo.clear()
        self._selected = None
        doc.regenerate()
        self._refresh_all(fit=fit)

    # ----- projects -----
    def open_project_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open project", "", PROJECT_FILTER)
        if path:
            self.open_project(path)

    def open_project(self, path: str | Path, image_path: str | Path | None = None) -> None:
        p = Path(path)
        try:
            recorded = read_project(p)
        except ProjectError as exc:
            QMessageBox.warning(self, "DASOS Digitizer", str(exc))
            return
        if image_path is None and not Path(recorded["source"]["path"]).exists():
            # The artwork has moved: ask the user where it is, rather than failing.
            chosen, _ = QFileDialog.getOpenFileName(
                self, f"Locate the artwork for this project: {recorded['source']['name']}", "", IMAGE_FILTER)
            if not chosen:
                self.statusBar().showMessage("Project not opened: its artwork was not located.", 8000)
                return
            image_path = chosen

        def done(result):
            doc, report = result
            self._adopt(doc, fit=True)
            self.cfg = settings.add_recent(self.cfg, str(p))
            self._save_settings()
            if report["source_changed"]:
                msg = "Artwork has changed since the project was saved; results may differ."
            elif report["pattern_identical"]:
                msg = "Project reopened: the stitch pattern is identical to the saved one."
            else:
                msg = "Project reopened, but the engine now produces a different pattern. Check the result."
            self.statusBar().showMessage(msg, 10000)

        self._start(load_project, p, image_path, on_done=done, label=f"Opening {p.name} …")

    def save_project_action(self, as_new: bool = False) -> None:
        if self.doc.session is None:
            self.statusBar().showMessage("Nothing to save: import an image first.", 6000)
            return
        path = self.doc.path
        if path is None or as_new:
            name, _ = QFileDialog.getSaveFileName(self, "Save project", str(Path(self.doc.name).with_suffix(".dasos")),
                                                  PROJECT_FILTER)
            if not name:
                return
            path = Path(name if name.lower().endswith(".dasos") else name + ".dasos")
        try:
            save_project(self.doc, path)
        except ProjectError as exc:
            QMessageBox.warning(self, "DASOS Digitizer", str(exc))
            return
        self.undo.setClean()
        self.cfg = settings.add_recent(self.cfg, str(path))
        self._save_settings()
        self._rebuild_recent_menu()
        self._update_title()
        self.statusBar().showMessage(f"Saved {path.name}.", 6000)

    def export_pattern_dialog(self) -> None:
        if self.doc.result is None:
            self.statusBar().showMessage("Nothing to export yet.", 6000)
            return
        name, _ = QFileDialog.getSaveFileName(self, "Export stitch pattern", str(Path(self.doc.name).with_suffix(".pattern.json")),
                                              PATTERN_FILTER)
        if name:
            save_pattern(self.doc.result.pattern, name)
            self.statusBar().showMessage(f"Exported {Path(name).name}.", 6000)

    # ----- editing -----
    def _select_region(self, rid: str) -> None:
        self._selected = rid
        self.props.show_region(self.doc, rid)
        self._update_hatch()

    def change_field(self, rid: str, name: str, value) -> None:
        cmd = SetRegionFieldCommand(self.doc, rid, name, value, on_applied=self._after_change)
        self.undo.push(cmd)

    def toggle_selected_sew(self) -> None:
        if self._selected is not None and self.doc.session is not None:
            current = self.doc.get_field(self._selected, "enabled")
            self.change_field(self._selected, "enabled", not current)

    def regenerate(self) -> None:
        if self.doc.session is not None:
            self._after_change()

    def _after_change(self) -> None:
        self.doc.regenerate()
        self._refresh_all(fit=False)

    def _update_hatch(self) -> None:
        rid = self._selected
        if rid and self.doc.session is not None and self.doc.get_field(rid, "stitch_type") != "running":
            angle = self.doc.get_field(rid, "angle_deg")
            if angle is not None:
                segs = bridge.directions(self.doc.session, rid, float(angle))
                self.canvas.set_hatch(rid, segs)
                return
        self.canvas.set_hatch(None, None)

    # ----- refresh -----
    def _refresh_all(self, fit: bool) -> None:
        doc = self.doc
        total = len(doc.result.pattern.stitches) if doc.result else 0
        self.simbar.set_total(total)
        self.canvas.sim_index = None
        self.canvas.set_document(doc if doc.session else None)
        self.regions.refresh(doc, self._selected)
        self.threads.refresh(doc)
        if doc.session is not None:
            self.analysis.show_plan(doc.session.plan)
        else:
            self.analysis.show_message("Import an image to analyse it.")
        self.props.show_region(doc, self._selected)
        self._update_hatch()
        if fit:
            self.canvas.fit_design()
        self._update_stats()
        self._update_title()

    def _update_stats(self) -> None:
        if self.doc.result is None:
            self.lbl_stats.setText("No design" if self.doc.session is None else "No stitches")
            return
        s = self.doc.stats()
        errs = len(s["errors"])
        text = (f"{s['stitches']} stitches · {s['sewn_mm']} mm sewn · {s['jumps']} jumps · "
                f"{s['colour_changes']} colour change(s) · threads {len(s['threads'])}")
        if errs:
            text += f" · {errs} error(s)"
        self.lbl_stats.setText(text)

    def _sim_changed(self, index: int) -> None:
        total = self.simbar.model.total
        self.canvas.set_sim_index(None if index >= total else index)

    def _update_title(self) -> None:
        if self._closing:
            return   # the undo stack may already be gone while the window is torn down
        try:
            clean = self.undo.isClean()
        except RuntimeError:
            return
        dirty = "" if clean or self.doc.session is None else " *"
        self.setWindowTitle(f"{self.doc.name}{dirty} — DASOS Digitizer {__version__}")

    def fit_view(self) -> None:
        self.canvas.fit_design()

    def _toggle_art(self, on: bool) -> None:
        self.canvas.show_artwork = on
        self.canvas.rebuild()
        self.cfg["show_artwork"] = on
        self._save_settings()

    def _toggle_hoop(self, on: bool) -> None:
        self.canvas.show_hoop = on
        self.canvas.rebuild()
        self.cfg["show_hoop"] = on
        self._save_settings()

    def _toggle_arrows(self, on: bool) -> None:
        self.canvas.show_arrows = on
        self.canvas.rebuild()
        self.cfg["show_arrows"] = on
        self._save_settings()

    # ----- AI, settings, help -----
    def _refresh_ai(self) -> None:
        self.ai_panel.refresh(ai_registry.all_status(consent=self.consent))

    def _consent_changed(self, provider_id: str, grant: bool) -> None:
        (self.consent.grant if grant else self.consent.revoke)(provider_id)
        self._refresh_ai()

    def _rebuild_recent_menu(self) -> None:
        self.menu_recent.clear()
        for p in self.cfg.get("recent_files", []):
            act = QAction(p, self)
            act.triggered.connect(lambda _c=False, path=p: self._open_recent(path))
            self.menu_recent.addAction(act)
        if not self.cfg.get("recent_files"):
            self.menu_recent.addAction("(none)").setEnabled(False)

    def _open_recent(self, path: str) -> None:
        if path.lower().endswith(".dasos"):
            self.open_project(path)
        else:
            self.import_image(path)

    def _save_settings(self) -> None:
        try:
            settings.save(self.cfg)
        except OSError:
            self.statusBar().showMessage("Could not save settings.", 5000)

    def about(self) -> None:
        QMessageBox.about(
            self, "About DASOS Digitizer",
            f"<b>DASOS Digitizer {__version__}</b><br>Engine {engine_version}<br>"
            "Built with Qt for Python (PySide6), used under the GNU LGPLv3. "
            "Licence and notice files are in the licences folder of the installation.<br>"
            "<i>Distribution terms are provisional until independently reviewed.</i>")

    def closeEvent(self, event) -> None:
        if self._closing:
            event.accept()
            return
        if not self.undo.isClean() and self.doc.session is not None:
            answer = self._confirm_close(self)
            if answer == "cancel":
                event.ignore()
                return
            if answer == "save":
                self.save_project_action()
                if not self.undo.isClean():
                    event.ignore()
                    return
        self._closing = True
        self._save_settings()
        event.accept()
