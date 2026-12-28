"""Aufklapp-Fenster unter der Kopfzeile „Profile“: die Profil-Gruppen."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from anvil.core.translator import tr
from anvil.widgets.profile_group_cards import GroupRow

_MAX_LIST = 420     # höher wird die Liste nicht, dann rollt sie


class ProfileGroupsPopup(QFrame):
    chosen = Signal(str)
    new_requested = Signal()
    manage_requested = Signal()

    def __init__(self, parent, rows: list[dict]):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("instancePopup")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        # Klick auf den Knopf schließt nur, statt gleich wieder zu öffnen
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)
        hint = QLabel(tr("profile_groups.title"))
        hint.setObjectName("instPopupHint")
        lay.addWidget(hint)

        inner = QWidget()
        inner.setObjectName("groupRows")
        liste = QVBoxLayout(inner)
        liste.setContentsMargins(0, 0, 0, 0)
        liste.setSpacing(6)
        self.rows = [GroupRow(r) for r in rows]
        for row in self.rows:
            row.clicked.connect(self._on_row)
            liste.addWidget(row)
        self._scroll = QScrollArea()
        self._scroll.setObjectName("groupRowsScroll")
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setWidget(inner)
        lay.addWidget(self._scroll)

        self.new_btn = QPushButton("＋ " + tr("profile_groups.new"))
        self.new_btn.setObjectName("instNewBtn")
        self.new_btn.clicked.connect(lambda _checked=False: self._leave(self.new_requested))
        self.manage_btn = QPushButton(tr("profile_groups.manage"))
        self.manage_btn.setObjectName("instManagerBtn")
        self.manage_btn.clicked.connect(lambda _checked=False: self._leave(self.manage_requested))
        for btn in (self.new_btn, self.manage_btn):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            lay.addWidget(btn)

    def open_below(self, button: QWidget) -> None:
        self.setFixedWidth(max(300, button.width()))
        self.ensurePolished()
        inner = self._scroll.widget()
        inner.ensurePolished()
        self._scroll.setFixedHeight(min(_MAX_LIST, inner.sizeHint().height()))
        self.adjustSize()
        self.move(button.mapToGlobal(QPoint(0, button.height() + 4)))
        self.show()
        next((r for r in self.rows if r.property("active")), self.new_btn).setFocus()

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            self.focusNextPrevChild(event.key() == Qt.Key.Key_Down)
            return
        super().keyPressEvent(event)

    def _leave(self, signal) -> None:
        self.close()
        signal.emit()

    def _on_row(self, gid: str) -> None:
        geladen = any(r.group_id == gid and r.property("active") for r in self.rows)
        self.close()
        if not geladen:
            self.chosen.emit(gid)
