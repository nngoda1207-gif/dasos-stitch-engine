"""Run engine work on Qt's thread pool so the window stays responsive.
Cancel discards the result when it arrives: the engine call itself is not interruptible."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Signal


class TaskSignals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Task(QRunnable):
    def __init__(self, fn: Callable, *args) -> None:
        super().__init__()
        self._fn = fn
        self._args = args
        self.signals = TaskSignals()
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True

    def run(self) -> None:
        try:
            result = self._fn(*self._args)
        except Exception as exc:  # reported to the UI, never crashes the window
            if not self.cancelled:
                self.signals.failed.emit(str(exc))
            return
        if not self.cancelled:
            self.signals.done.emit(result)
