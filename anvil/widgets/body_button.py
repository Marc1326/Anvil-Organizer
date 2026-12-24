"""Flacher Text-Knopf der Kopfzeilen (Körper-Knöpfe, Kleiderschrank).

Eingeschaltet ist die Schrift fett. Das Stylesheet rechnet die Breite aber mit
der normalen Schrift, dadurch fehlten die Ränder langer Namen. Körper-Knöpfe
nehmen außerdem Mods aus der Mod-Liste an.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QPushButton

from anvil.models.mod_list_model import MIME_MOD_ROWS
from anvil.widgets._mod_list.proxy import _rows_in


class BodyButton(QPushButton):
    mods_dropped = Signal(list)     # Quellzeilen der Mod-Liste

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setObjectName("bodyBtn")
        self._takes_mods = None

    def take_mods(self, allowed) -> None:
        """Mods dürfen hier abgelegt werden, solange *allowed()* wahr ist."""
        self._takes_mods = allowed
        self.setAcceptDrops(True)

    # ── Breite ───────────────────────────────────────────────────────

    def _with_bold(self, size: QSize) -> QSize:
        self.ensurePolished()
        fett = QFont(self.font())
        fett.setWeight(QFont.Weight.Bold)
        flag = Qt.TextFlag.TextShowMnemonic
        mehr = (QFontMetrics(fett).size(flag, self.text()).width()
                - self.fontMetrics().size(flag, self.text()).width())
        return QSize(size.width() + max(0, mehr), size.height())

    def sizeHint(self) -> QSize:
        return self._with_bold(super().sizeHint())

    def minimumSizeHint(self) -> QSize:
        return self._with_bold(super().minimumSizeHint())

    # ── Ablegen ──────────────────────────────────────────────────────

    def _mark(self, on: bool) -> None:
        if bool(self.property("dropTarget")) != on:
            self.setProperty("dropTarget", on)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragEnterEvent(self, event) -> None:
        if (event.mimeData().hasFormat(MIME_MOD_ROWS) and self._takes_mods is not None
                and self._takes_mods()):
            self._mark(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self.property("dropTarget"):
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self._mark(False)

    def dropEvent(self, event) -> None:
        self._mark(False)
        event.acceptProposedAction()
        self.mods_dropped.emit(_rows_in(event.mimeData()))
