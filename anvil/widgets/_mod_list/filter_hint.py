"""Leiste über der Mod-Liste, solange sie nach einem Suchtext gefiltert ist.

Sagt, wonach gefiltert wird und ob eine Mod genau so heißt; das ✕ hebt den
Filter auf. Darunter anklickbar, wo es noch Treffer gibt. Nur Anzeige -- an der Reihenfolge ändert sich nichts.
Aussehen aus den Themes: ``#modListFilterHint``, ``#modListFilterHintText``.
"""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QVBoxLayout

from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color


class FilterHint(QFrame):
    closed = Signal()
    place_clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("modListFilterHint")
        spalte = QVBoxLayout(self)
        spalte.setContentsMargins(8, 3, 4, 3)
        spalte.setSpacing(2)
        reihe = QHBoxLayout()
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
        spalte.addLayout(reihe)
        self._places: list[tuple[str, int]] = []
        self.places = QLabel(self)
        self.places.setObjectName("modListFilterHintText")
        self.places.setTextFormat(Qt.TextFormat.RichText)
        self.places.setWordWrap(True)       # viele Profile: lieber zweizeilig als abgeschnitten
        self.places.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse
                                            | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
        self.places.linkActivated.connect(lambda nr: self.place_clicked.emit(int(nr)))
        self.places.hide()
        spalte.addWidget(self.places)
        self.hide()

    def set_text(self, text: str) -> None:
        """Leer: Leiste weg."""
        self.text.setText(text)
        self.text.setToolTip(text)
        self.setVisible(bool(text))

    def set_places(self, places: list[tuple[str, int]]) -> None:
        """„Auch in: …“ aus (Name, Anzahl); leer: Zeile weg."""
        self._places = places
        farbe = theme_color("accent")
        links = " · ".join(
            f'<a href="{nr}" style="color:{farbe}">{escape(name)} ({anzahl})</a>'
            for nr, (name, anzahl) in enumerate(places))
        self.places.setText(f"{escape(tr('search.also_in'))} {links}" if places else "")
        self.places.setVisible(bool(places))

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.StyleChange and getattr(self, "_places", None):
            self.set_places(self._places)       # Linkfarbe des neuen Designs
