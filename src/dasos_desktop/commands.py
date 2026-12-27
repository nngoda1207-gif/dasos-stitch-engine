"""Undoable commands. Every change to a region decision goes through one of these, so
Ctrl+Z and Ctrl+Y restore the exact previous state."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtGui import QUndoCommand

from dasos_desktop.document import Document

FIELD_LABELS = {"enabled": "sew state", "thread_index": "thread", "stitch_type": "stitch type",
                "angle_deg": "direction"}


class SetRegionFieldCommand(QUndoCommand):
    def __init__(self, doc: Document, rid: str, name: str, new_value, on_applied: Callable[[], None]) -> None:
        super().__init__(f"Change {FIELD_LABELS.get(name, name)} of {rid}")
        self._doc = doc
        self._rid = rid
        self._name = name
        self._old = doc.get_field(rid, name)
        self._new = new_value
        self._on_applied = on_applied

    def redo(self) -> None:
        self._doc.set_field(self._rid, self._name, self._new)
        self._on_applied()

    def undo(self) -> None:
        self._doc.set_field(self._rid, self._name, self._old)
        self._on_applied()
