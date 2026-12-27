"""Side panels: regions, properties, thread palette, analysis summary, AI providers, and the
simulation bar. Panels emit signals; they do not change the document themselves."""

from __future__ import annotations

import html

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QSlider, QTableWidget, QTableWidgetItem,
                               QTextBrowser, QVBoxLayout, QWidget, QFormLayout, QHeaderView)

from dasos_engine.analysis.schema import IMPLEMENTED_TYPES, RECOMMENDABLE_TYPES

from dasos_desktop.document import Document
from dasos_desktop.simulation import Simulation

TYPE_LABELS = {"running": "Running stitch", "satin": "Satin", "fill": "Fill (tatami)",
               "zigzag": "Zigzag", "bean": "Bean"}


def swatch(hex_colour: str, size: int = 16) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(QColor(hex_colour))
    return QIcon(pix)


def type_label(stitch_type: str) -> str:
    label = TYPE_LABELS.get(stitch_type, stitch_type)
    return label if stitch_type in IMPLEMENTED_TYPES else f"{label} (not implemented yet)"


class RegionList(QListWidget):
    regionSelected = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Regions")
        self.currentItemChanged.connect(self._changed)

    def refresh(self, doc: Document, selected: str | None = None) -> None:
        self.blockSignals(True)
        self.clear()
        if doc.session is not None:
            for r in doc.session.regions:
                d = doc.decisions[r.rid]
                state = "off" if not d.enabled else TYPE_LABELS.get(d.stitch_type, d.stitch_type)
                item = QListWidgetItem(swatch(r.thread_hex), f"{r.name} · {state} · {r.thread_name}")
                item.setData(Qt.ItemDataRole.UserRole, r.rid)
                self.addItem(item)
                if r.rid == selected:
                    self.setCurrentItem(item)
        self.blockSignals(False)

    def _changed(self, current, _previous) -> None:
        if current is not None:
            self.regionSelected.emit(current.data(Qt.ItemDataRole.UserRole))


class PropertiesPanel(QWidget):
    edited = Signal(str, str, object)   # region id, field, value

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rid: str | None = None
        self.title = QLabel("No region selected")
        self.title.setStyleSheet("font-weight: 600; font-size: 14px;")
        self.type_box = QComboBox()
        for t in RECOMMENDABLE_TYPES:
            self.type_box.addItem(type_label(t), t)
        self.thread_box = QComboBox()
        self.sew = QCheckBox("Sew this region")
        self.angle = QDoubleSpinBox()
        self.angle.setRange(-180.0, 180.0)
        self.angle.setDecimals(0)
        self.angle.setSuffix(" °")
        self.status = QLabel("")
        self.reason = QLabel("")
        self.reason.setWordWrap(True)
        self.warning = QLabel("")
        self.warning.setWordWrap(True)
        self.warning.setStyleSheet("color:#b45309;")
        form = QFormLayout()
        form.addRow("Stitch type", self.type_box)
        form.addRow("Thread", self.thread_box)
        form.addRow("", self.sew)
        form.addRow("Direction", self.angle)
        lay = QVBoxLayout(self)
        lay.addWidget(self.title)
        lay.addLayout(form)
        lay.addWidget(self.status)
        lay.addWidget(self.warning)
        lay.addWidget(self.reason)
        lay.addStretch(1)
        self.type_box.currentIndexChanged.connect(lambda _i: self._emit("stitch_type", self.type_box.currentData()))
        self.thread_box.currentIndexChanged.connect(lambda _i: self._emit("thread_index", self.thread_box.currentData()))
        self.sew.toggled.connect(lambda v: self._emit("enabled", bool(v)))
        self.angle.valueChanged.connect(lambda v: self._emit("angle_deg", float(v)))
        self.setAccessibleName("Properties")

    def show_region(self, doc: Document, rid: str | None) -> None:
        self._rid = rid
        widgets = (self.type_box, self.thread_box, self.sew, self.angle)
        for w in widgets:
            w.blockSignals(True)
        if rid is None or doc.session is None:
            self.title.setText("No region selected")
            self.status.setText("")
            self.reason.setText("")
            self.warning.setText("")
            for w in widgets:
                w.setEnabled(False)
        else:
            r = doc.region(rid)
            d = doc.decisions[rid]
            self.title.setText(f"{r.name} · {r.m.area_mm2:.0f} mm²")
            self.type_box.setCurrentIndex(max(0, self.type_box.findData(d.stitch_type)))
            self.thread_box.clear()
            for t in doc.session.options.palette.threads:
                self.thread_box.addItem(swatch(t.hex), t.name, t.index)
            self.thread_box.setCurrentIndex(max(0, self.thread_box.findData(d.thread_index)))
            self.sew.setChecked(d.enabled)
            self.angle.setValue(float(d.angle_deg) if d.angle_deg is not None else 0.0)
            self.angle.setEnabled(d.stitch_type != "running")
            for w in widgets:
                w.setEnabled(True)
            self.angle.setEnabled(d.stitch_type != "running")
            sewn = d.enabled and d.stitch_type in IMPLEMENTED_TYPES
            self.status.setText("Will be sewn" if sewn else
                                ("Off" if not d.enabled else "Not implemented yet: not sewn"))
            self.reason.setText(f"Suggested: {r.rec['reason']}")
            if d.stitch_type == "running" and r.m.width_mm > 1.2:
                self.warning.setText(f"Running stitch on a {r.m.width_mm:.1f} mm wide region sews only its "
                                     "centre line. Use fill or satin for solid areas.")
            else:
                self.warning.setText("")
        for w in widgets:
            w.blockSignals(False)

    def _emit(self, name: str, value) -> None:
        if self._rid is not None:
            self.edited.emit(self._rid, name, value)


class ThreadPanel(QListWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Thread palette")

    def refresh(self, doc: Document) -> None:
        self.clear()
        if doc.session is None:
            return
        used: dict[int, int] = {}
        for r in doc.session.regions:
            used[doc.decisions[r.rid].thread_index] = used.get(doc.decisions[r.rid].thread_index, 0) + 1
        for t in doc.session.options.palette.threads:
            n = used.get(t.index, 0)
            self.addItem(QListWidgetItem(swatch(t.hex), f"{t.name} {t.hex} · {n} region(s)"))


class AnalysisPanel(QTextBrowser):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setOpenExternalLinks(False)
        self.setAccessibleName("Analysis summary")
        self.show_message("Import an image to analyse it.")

    def show_message(self, text: str) -> None:
        self.setHtml(f"<p>{html.escape(text)}</p>")

    def show_plan(self, plan: dict) -> None:
        s = plan["summary"]
        rows = [
            ("Design size", f"{s['design_width_mm']} × {s['design_height_mm']} mm"),
            ("Regions", s["region_count"]),
            ("Sewable now", s["implemented_regions"]),
            ("Not implemented yet", s["not_implemented_regions"]),
            ("Estimated stitches (all)", s["estimated_stitches_total"]),
            ("Analysed by", plan["provider"]["label"]),
        ]
        body = "".join(f"<tr><td>{html.escape(str(k))}</td><td align='right'><b>{html.escape(str(v))}</b></td></tr>"
                       for k, v in rows)
        warns = "".join(f"<li>{html.escape(w['message'])}</li>" for w in plan["warnings"])
        self.setHtml(f"<table width='100%'>{body}</table>"
                     + (f"<h4>Warnings</h4><ul>{warns}</ul>" if warns else "<p>No warnings.</p>"))


class AIProvidersPanel(QWidget):
    consentChanged = Signal(str, bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.banner = QLabel("Paid AI calls are disabled in this version. Nothing is sent to any provider.")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet("background:#2a2212; color:#f5d7a0; padding:6px; border-radius:6px;")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Provider", "Key", "State", "Default model", "Consent"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setAccessibleName("AI providers")
        self.notes = QTextBrowser()
        self.notes.setMaximumHeight(160)
        self.table.itemSelectionChanged.connect(self._show_notes)
        self._rows: list[dict] = []
        self.toggle = QPushButton("Grant consent for this session")
        self.toggle.clicked.connect(self._toggle_consent)
        self._current = None
        lay = QVBoxLayout(self)
        lay.addWidget(self.banner)
        lay.addWidget(self.table)
        lay.addWidget(self.toggle)
        lay.addWidget(self.notes)

    def refresh(self, statuses: list[dict]) -> None:
        self._rows = statuses
        self.table.setRowCount(len(statuses))
        for i, st in enumerate(statuses):
            vals = [st["display_name"], "set" if st["key_present"] else "not set", st["state"],
                    st["default_model"] or "not chosen", "yes" if st["consent_recorded"] else "no"]
            for j, v in enumerate(vals):
                self.table.setItem(i, j, QTableWidgetItem(v))
        if statuses:
            self.table.selectRow(0)

    def _current_status(self) -> dict | None:
        row = self.table.currentRow()
        return self._rows[row] if 0 <= row < len(self._rows) else None

    def _show_notes(self) -> None:
        st = self._current_status()
        if not st:
            return
        self._current = st
        self.notes.setHtml(
            f"<p><b>{html.escape(st['display_name'])}</b>: {html.escape(st['message'])}</p>"
            f"<p>{html.escape(st['model_note'])}</p>"
            f"<p><i>{html.escape(st['tiers_note'])}</i></p>"
            f"<p><i>{html.escape(st['billing_note'])}</i></p>")
        self.toggle.setText("Revoke consent" if st["consent_recorded"] else "Grant consent for this session")

    def _toggle_consent(self) -> None:
        st = self._current_status()
        if st:
            self.consentChanged.emit(st["provider_id"], not st["consent_recorded"])


class SimulationBar(QWidget):
    indexChanged = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.model = Simulation(0, speed=60)
        self.play_btn = QPushButton("Play")
        self.pause_btn = QPushButton("Pause")
        self.reset_btn = QPushButton("Reset")
        self.speed = QSlider(Qt.Orientation.Horizontal)
        self.speed.setRange(5, 400)
        self.speed.setValue(60)
        self.speed.setFixedWidth(160)
        self.scrub = QSlider(Qt.Orientation.Horizontal)
        self.scrub.setRange(0, 0)
        self.counter = QLabel("0 / 0 points")
        self.counter.setMinimumWidth(150)
        lay = QHBoxLayout(self)
        for w in (self.play_btn, self.pause_btn, self.reset_btn, QLabel("Speed"), self.speed, self.scrub, self.counter):
            lay.addWidget(w)
        self.play_btn.clicked.connect(self.play)
        self.pause_btn.clicked.connect(self.pause)
        self.reset_btn.clicked.connect(self.reset)
        self.speed.valueChanged.connect(lambda v: self.model.set_speed(float(v)))
        self.scrub.valueChanged.connect(self._scrubbed)
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self._last = None
        self.setAccessibleName("Simulation controls")

    def set_total(self, total: int) -> None:
        self.model.set_total(total)
        self.scrub.blockSignals(True)
        self.scrub.setRange(0, total)
        self.model.show_all()
        self.scrub.setValue(total)
        self.scrub.blockSignals(False)
        self._update()

    def play(self) -> None:
        if self.model.total == 0:
            return
        self.model.play()
        self._last = None
        self.timer.start()
        self._update()

    def pause(self) -> None:
        self.model.pause()
        self.timer.stop()
        self._update()

    def toggle_play(self) -> None:
        self.pause() if self.model.playing else self.play()

    def reset(self) -> None:
        self.model.reset()
        self.timer.stop()
        self._update()

    def _scrubbed(self, value: int) -> None:
        self.model.pause()
        self.timer.stop()
        self.model.seek(value)
        self._update()

    def _tick(self) -> None:
        import time
        now = time.monotonic()
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self.model.advance(dt)
        if not self.model.playing:
            self.timer.stop()
        self._update()

    def _update(self) -> None:
        self.scrub.blockSignals(True)
        self.scrub.setValue(self.model.index)
        self.scrub.blockSignals(False)
        self.counter.setText(f"{self.model.index} / {self.model.total} points")
        self.indexChanged.emit(self.model.index)
