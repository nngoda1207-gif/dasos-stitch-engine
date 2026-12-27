"""Large embroidery canvas. Scene units are engine units (0.1 mm); Y is flipped so that
the design reads with Y up, as in the engine. Markers and arrows keep a fixed size on screen."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (QGraphicsEllipseItem, QGraphicsItem, QGraphicsLineItem, QGraphicsPathItem,
                               QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsScene, QGraphicsView)

from dasos_engine.core.types import StitchCommand

from dasos_desktop.document import Document

COL = {"hoop": "#64748b", "grid": "#c3cad4", "grid_major": "#94a3b8", "frame": "#2563eb",
       "stitch": "#2f5f94", "jump": "#8b95a1", "start": "#16a34a", "end": "#dc2626",
       "arrow": "#f59e0b", "hatch": "#0d9488", "cloth": "#f4f1ea"}
THREAD_COLOURS = ["#2f5f94", "#b45309", "#15803d", "#7e22ce", "#be123c", "#0e7490"]


def frame_units(doc: Document) -> tuple[float, float, float, float] | None:
    """Artwork rectangle (x, y, w, h) in engine units, bottom-left origin."""
    if doc.session is None:
        return None
    if doc.result is not None:
        f = doc.result.offset_units
        dx, dy = f
    else:
        dx = dy = None
    w_mm = doc.session.width_px / doc.session.ppm
    h_mm = doc.session.height_px / doc.session.ppm
    w, h = w_mm * 10, h_mm * 10
    if dx is None:
        dx, dy = (1000 - w) / 2, (1000 - h) / 2
    return float(dx), float(dy), w, h


class DesignCanvas(QGraphicsView):
    cursorMoved = Signal(float, float)   # mm, Y up
    zoomChanged = Signal(float)          # pixels per mm

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self._scene.setSceneRect(-3000, -3000, 6000, 6000)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        # Pan and zoom with the mouse; the scrollbars add clutter and are not needed.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setBackgroundBrush(QBrush(QColor(COL["cloth"])))
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._doc: Document | None = None
        self.show_artwork = True
        self.show_hoop = True
        self.show_arrows = True
        self.show_stitches = True
        self.sim_index: int | None = None     # None = show everything
        self.hatch_segments: list | None = None
        self.hatch_region: str | None = None
        self._middle_pan = False
        self._hand = False
        self._pan_origin = None
        self._auto_fit = True     # refit on resize until the user zooms or pans

    # ----- content -----
    def set_document(self, doc: Document | None) -> None:
        self._doc = doc
        self.rebuild()

    def set_sim_index(self, index: int | None) -> None:
        self.sim_index = index
        self.rebuild()

    def set_hatch(self, region_id: str | None, segments: list | None) -> None:
        self.hatch_region = region_id
        self.hatch_segments = segments
        self.rebuild()

    def rebuild(self) -> None:
        self._scene.clear()
        self._add_grid()
        if self.show_hoop:
            self._add_hoop()
        doc = self._doc
        if doc is not None and doc.session is not None:
            self._add_artwork(doc)
            self._add_hatch()
            if self.show_arrows:
                self._add_arrows(doc)
            if self.show_stitches and doc.result is not None:
                self._add_stitches(doc)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._auto_fit and self._doc is not None and self._doc.session is not None:
            self.fit_design()

    def fit_design(self) -> None:
        """Fit the design (artwork frame and stitches) to the view. The hoop is shown as a reference
        and is only fitted when there is no design yet."""
        rect = None
        doc = self._doc
        if doc is not None and doc.session is not None:
            x, y, w, h = frame_units(doc)
            rect = self._qrect(x, y, w, h)
            if doc.result is not None and doc.result.pattern.stitches:
                xs = [s.x for s in doc.result.pattern.stitches]
                ys = [s.y for s in doc.result.pattern.stitches]
                rect = rect.united(self._qrect(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)))
        if rect is None:
            rect = self._hoop_rect()
        # fitInView scales relative to the current transform, so reset first or refits compound.
        self.resetTransform()
        self.fitInView(rect.adjusted(-40, -40, 40, 40), Qt.AspectRatioMode.KeepAspectRatio)
        self._emit_zoom()

    # ----- helpers -----
    @staticmethod
    def _qrect(x, y_bottom, w, h):
        return QRectF(x, -(y_bottom + h), w, h)

    def _hoop_rect(self):
        return QRectF(0, -1000, 1000, 1000)

    def _pen(self, colour: str, width: float = 1.0, dash: bool = False) -> QPen:
        pen = QPen(QColor(colour), width)
        pen.setCosmetic(True)
        if dash:
            pen.setStyle(Qt.PenStyle.DashLine)
        return pen

    def _add_grid(self) -> None:
        for v in range(0, 1001, 100):
            major = v % 1000 == 0
            colour = COL["grid_major"] if major else COL["grid"]
            self._scene.addItem(self._line(v, -1000, v, 0, colour))
            self._scene.addItem(self._line(0, -v, 1000, -v, colour))

    def _line(self, x1, y1, x2, y2, colour):
        item = QGraphicsLineItem(x1, y1, x2, y2)
        item.setPen(self._pen(colour, 1.0))
        item.setZValue(-10)
        return item

    def _add_hoop(self) -> None:
        item = QGraphicsRectItem(self._hoop_rect())
        item.setPen(self._pen(COL["hoop"], 1.5, dash=True))
        item.setZValue(-5)
        self._scene.addItem(item)

    def _add_artwork(self, doc: Document) -> None:
        x, y, w, h = frame_units(doc)
        if self.show_artwork and doc.image_path is not None:
            pix = QPixmap(str(doc.image_path))
            if not pix.isNull():
                item = QGraphicsPixmapItem(pix)
                item.setTransform(QTransform().scale(w / pix.width(), h / pix.height()))
                item.setPos(x, -(y + h))
                item.setOpacity(0.9)
                item.setZValue(-4)
                self._scene.addItem(item)
        frame = QGraphicsRectItem(self._qrect(x, y, w, h))
        frame.setPen(self._pen(COL["frame"], 1.0, dash=True))
        frame.setZValue(-3)
        self._scene.addItem(frame)

    def _add_hatch(self) -> None:
        if not self.hatch_segments or self._doc is None:
            return
        x, y, _, _ = frame_units(self._doc)
        path = QPainterPath()
        for (x0, y0), (x1, y1) in self.hatch_segments:
            path.moveTo(x0 * 10 + x, -(y0 * 10 + y))
            path.lineTo(x1 * 10 + x, -(y1 * 10 + y))
        item = QGraphicsPathItem(path)
        item.setPen(self._pen(COL["hatch"], 1.2, dash=True))
        item.setZValue(2)
        self._scene.addItem(item)

    def _arrow_path(self, length_px: float = 14.0) -> QPainterPath:
        p = QPainterPath()
        p.moveTo(0, 0)
        p.lineTo(length_px, 0)
        p.moveTo(length_px, 0)
        p.lineTo(length_px - 6, -3.5)
        p.moveTo(length_px, 0)
        p.lineTo(length_px - 6, 3.5)
        return p

    def _place_arrow(self, x_units: float, y_units: float, deg: float, length_px: float, colour: str):
        item = QGraphicsPathItem(self._arrow_path(length_px))
        item.setPen(self._pen(colour, 2.0))
        item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        item.setPos(x_units, -y_units)
        # Scene y is flipped, so a design angle d maps to screen angle -d.
        item.setRotation(-deg)
        item.setZValue(3)
        self._scene.addItem(item)

    def _add_arrows(self, doc: Document) -> None:
        x, y, _, _ = frame_units(doc)
        for r in doc.session.regions:
            d = doc.decisions[r.rid]
            angle = d.angle_deg if d.angle_deg is not None else r.angle_deg
            selected = r.rid == self.hatch_region
            if angle is not None and d.stitch_type != "running":
                cx, cy = r.m.centroid_mm
                self._place_arrow(cx * 10 + x, cy * 10 + y, angle, 40 if selected else 28, COL["arrow"])
            for p in r.flow:
                self._place_arrow(p["x_mm"] * 10 + x, p["y_mm"] * 10 + y, p["angle_deg"], 12, COL["arrow"])

    def _add_stitches(self, doc: Document) -> None:
        pts = doc.result.pattern.stitches
        limit = len(pts) if self.sim_index is None else min(self.sim_index, len(pts))
        paths: dict[int, QPainterPath] = {}
        group = 0
        jumps = QPainterPath()
        starts, ends = [], []
        for i in range(limit):
            s = pts[i]
            if s.cmd is StitchCommand.COLOR_CHANGE:
                group += 1
                continue
            if i == 0:
                continue
            prev = pts[i - 1]
            if s.cmd is StitchCommand.NORMAL:
                path = paths.setdefault(group, QPainterPath())
                path.moveTo(prev.x, -prev.y)
                path.lineTo(s.x, -s.y)
            elif s.cmd is StitchCommand.JUMP:
                jumps.moveTo(prev.x, -prev.y)
                jumps.lineTo(s.x, -s.y)
        for i in range(limit):
            s = pts[i]
            if s.cmd is StitchCommand.JUMP and i + 1 < len(pts) and pts[i + 1].cmd is StitchCommand.NORMAL:
                starts.append((s.x, s.y))
            if s.cmd in (StitchCommand.TRIM, StitchCommand.END):
                ends.append((s.x, s.y))
        jitem = QGraphicsPathItem(jumps)
        jitem.setPen(self._pen(COL["jump"], 1.0, dash=True))
        jitem.setZValue(4)
        self._scene.addItem(jitem)
        for g, path in sorted(paths.items()):
            item = QGraphicsPathItem(path)
            item.setPen(self._pen(THREAD_COLOURS[g % len(THREAD_COLOURS)], 1.6))
            item.setZValue(5)
            self._scene.addItem(item)
        for x, y in starts:
            self._marker(x, y, COL["start"], 5.0, disc=True)
        for x, y in ends:
            self._marker(x, y, COL["end"], 3.0, disc=False)

    def _marker(self, x, y, colour, radius, disc):
        if disc:
            item = QGraphicsEllipseItem(-radius, -radius, 2 * radius, 2 * radius)
        else:
            item = QGraphicsRectItem(QRectF(-radius, -radius, 2 * radius, 2 * radius))
        item.setBrush(QBrush(QColor(colour)))
        item.setPen(self._pen("#ffffff", 1.0))
        item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        item.setPos(x, -y)
        item.setZValue(6)
        self._scene.addItem(item)

    def _emit_zoom(self) -> None:
        self.zoomChanged.emit(self.transform().m11() * 10.0)

    # ----- input -----
    def wheelEvent(self, event) -> None:
        self._auto_fit = False
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)
        self._emit_zoom()
        event.accept()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.MiddleButton or (self._hand and event.button() == Qt.MouseButton.LeftButton):
            self._auto_fit = False
            self._middle_pan = True
            self._pan_origin = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        sp = self.mapToScene(event.position().toPoint())
        self.cursorMoved.emit(sp.x() / 10.0, -sp.y() / 10.0)
        if self._middle_pan and self._pan_origin is not None:
            delta = event.position() - self._pan_origin
            self._pan_origin = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(delta.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(delta.y()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._middle_pan:
            self._middle_pan = False
            self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_H and not event.isAutoRepeat():
            self._hand = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_H and not event.isAutoRepeat():
            self._hand = False
            self.unsetCursor()
            event.accept()
            return
        super().keyReleaseEvent(event)
