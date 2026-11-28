"""Script Merger: Hintergrund-Threads fuer Scan und Auto-Merge."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import QThread, Signal

from anvil.core.script_merger.models import ScriptConflict
from anvil.core.script_merger.scanner import ScriptScanner
from anvil.core.script_merger.merger import ScriptMerger


# ---------------------------------------------------------------------------
# Worker-Threads
# ---------------------------------------------------------------------------

class _ScanWorker(QThread):
    """Fuehrt den Script-Scan im Hintergrund aus."""

    progress = Signal(int, int)           # aktuell, gesamt
    finished_signal = Signal(list)        # list[ScriptConflict]

    def __init__(self, scanner: ScriptScanner, parent: QWidget | None = None):
        super().__init__(parent)
        self._scanner = scanner

    def run(self) -> None:
        def cb(current: int, total: int) -> None:
            if self.isInterruptionRequested():
                return
            self.progress.emit(current, total)

        results = self._scanner.scan(progress_callback=cb)
        if not self.isInterruptionRequested():
            self.finished_signal.emit(results)


class _AutoMergeWorker(QThread):
    """Fuehrt Batch-Auto-Merge im Hintergrund aus."""

    progress = Signal(int, int)           # aktuell, gesamt
    finished_signal = Signal(list)        # list[MergeResult]

    def __init__(self, merger: ScriptMerger, conflicts: list[ScriptConflict],
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._merger = merger
        self._conflicts = conflicts

    def run(self) -> None:
        def cb(current: int, total: int) -> None:
            if self.isInterruptionRequested():
                return
            self.progress.emit(current, total)

        results = self._merger.auto_merge_all(
            self._conflicts, progress_callback=cb,
        )
        if not self.isInterruptionRequested():
            self.finished_signal.emit(results)
