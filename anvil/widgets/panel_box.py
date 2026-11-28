"""Kasten mit Titelzeile — Grundbaustein des Hauptfenster-Aufbaus.

Optik kommt aus dem Theme-QSS (#panelBox, #panelBoxTitle).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


class PanelBox(QFrame):
    """Rahmen mit optionalem Titel, Knöpfen rechts im Kopf und Inhalt."""

    def __init__(self, title: str = "", name: str = "",
                 parent: QWidget | None = None, margins: int = 10):
        super().__init__(parent)
        self.setObjectName("panelBox")
        if name:
            self.setProperty("box", name)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(margins, 8, margins, margins)
        outer.setSpacing(6)

        self._head = QWidget()
        self._head.setObjectName("panelBoxHead")
        head = QHBoxLayout(self._head)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(6)
        self._title = QLabel(title.upper())
        self._title.setObjectName("panelBoxTitle")
        head.addWidget(self._title)
        head.addStretch(1)
        self._head_layout = head
        self._head.setVisible(bool(title))
        outer.addWidget(self._head)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(6)
        outer.addLayout(self.body, 1)

    def set_title(self, title: str) -> None:
        self._title.setText(title.upper())
        self._head.setVisible(True)

    def title(self) -> str:
        return self._title.text()

    def add_head_widget(self, widget: QWidget) -> None:
        """Knopf o. ä. rechts in die Kopfzeile."""
        self._head_layout.addWidget(widget)
        self._head.setVisible(True)
