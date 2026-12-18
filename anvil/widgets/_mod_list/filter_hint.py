"""Leiste über der Mod-Liste, solange sie nach einem Suchtext gefiltert ist.

Sagt, wonach gefiltert wird und ob eine Mod genau so heißt; das ✕ hebt den
Filter auf. Nur Anzeige -- an der Reihenfolge ändert sich nichts.
Aussehen aus den Themes: ``#modListFilterHint``, ``#modListFilterHintText``.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton

from anvil.core.translator import tr


class FilterHint(QFrame):
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("modListFilterHint")
        reihe = QHBoxLayout(self)
        reihe.setContentsMargins(8, 3, 4, 3)
        reihe.setSpacing(6)
        self.text = QLabel(self)
        self.text.setObjectName("modListFilterHintText")
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        # Lange Namen nicht die Liste verbreitern lassen
        self.text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.close_btn = QToolButton(self)
        self.close_btn.setText("✕")
        self.close_btn.setAutoRaise(True)
        self.close_btn.setToolTip(tr("search.list_clear"))
        self.close_btn.setAccessibleName(tr("search.list_clear"))
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(lambda _c=False: self.closed.emit())
        reihe.addWidget(self.text, 1)
        reihe.addWidget(self.close_btn)
        self.hide()

    def set_text(self, text: str) -> None:
        """Leer: Leiste weg."""
        self.text.setText(text)
        self.text.setToolTip(text)
        self.setVisible(bool(text))
