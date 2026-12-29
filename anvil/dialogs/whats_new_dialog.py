"""Fenster „Was ist neu“ nach einem Update."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anvil.core.subprocess_env import host_open_url
from anvil.core.translator import tr
from anvil.core.whats_new import CHANGELOG_URL, no_lonely_marks, parse_items, split_columns

_SYMBOLE = ("◆", "✚", "☰", "★", "⚙", "✔")
# Farben der Überschriften im Wechsel, zugeordnet im Theme (whatsNewTone)
_FARBEN = ("a", "b", "c")


def _label(text: str, name: str, umbruch: bool = True) -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(umbruch)
    return label


class WhatsNewDialog(QDialog):
    def __init__(self, parent, version: str, mit_2_0: bool = False):
        super().__init__(parent)
        # Schrift und Farben kommen aus dem Theme (#whatsNew…)
        self.setObjectName("whatsNewDialog")
        self.setWindowTitle(tr("whats_new.title", version=version))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(12)
        layout.addWidget(self._banner(version))

        inhalt = QWidget()
        inhalt.setObjectName("whatsNewContent")
        spalte = QVBoxLayout(inhalt)
        # Rechts Platz für den Scrollbalken
        spalte.setContentsMargins(0, 0, 8 if mit_2_0 else 0, 0)
        spalte.setSpacing(18)
        spalte.addLayout(self._spalten(tr("whats_new.items"), _SYMBOLE))
        if mit_2_0:
            spalte.addWidget(_label(tr("whats_new.title_2_0"), "whatsNewOlder"))
            spalte.addLayout(self._spalten(tr("whats_new.items_2_0"), ("◆",)))
        spalte.addStretch(1)

        flaeche = QScrollArea()
        flaeche.setObjectName("whatsNewScroll")
        flaeche.setFrameShape(QFrame.Shape.NoFrame)
        flaeche.setWidgetResizable(True)
        flaeche.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        flaeche.setWidget(inhalt)
        layout.addWidget(flaeche, 1)
        layout.addLayout(self._fuss())
        # Quer, aber nie größer als der Bildschirm
        breite, hoehe = 1020, 680
        bildschirm = (parent.screen() if parent is not None else None) or self.screen()
        if bildschirm is not None:
            frei = bildschirm.availableGeometry()
            breite, hoehe = min(breite, frei.width() - 40), min(hoehe, frei.height() - 40)
        self.setMinimumSize(min(760, breite), min(460, hoehe))
        self.resize(breite, hoehe)

    def _banner(self, version: str) -> QFrame:
        banner = QFrame()
        banner.setObjectName("whatsNewBanner")
        reihe = QHBoxLayout(banner)
        reihe.setContentsMargins(18, 12, 18, 12)
        reihe.setSpacing(20)
        reihe.addWidget(_label(version, "whatsNewVersion", umbruch=False))
        texte = QVBoxLayout()
        texte.setSpacing(2)
        texte.addWidget(_label(tr("whats_new.title", version="").strip(), "whatsNewTitle"))
        texte.addWidget(_label(tr("whats_new.intro").rstrip(" :\u00a0"), "whatsNewSub"))
        reihe.addLayout(texte, 1)
        return banner

    def _spalten(self, text: str, symbole: tuple) -> QHBoxLayout:
        reihe = QHBoxLayout()
        reihe.setSpacing(16)
        nr = 0
        for gruppen in split_columns(parse_items(text)):
            spalte = QVBoxLayout()
            spalte.setSpacing(18)
            for titel, punkte in gruppen:
                spalte.addWidget(self._gruppe(titel, punkte, symbole[nr % len(symbole)],
                                              _FARBEN[nr % len(_FARBEN)]))
                nr += 1
            spalte.addStretch(1)
            reihe.addLayout(spalte, 1)
        return reihe

    def _gruppe(self, titel: str, punkte: list, symbol: str, farbe: str) -> QFrame:
        gruppe = QFrame()
        gruppe.setObjectName("whatsNewGroup")
        lay = QVBoxLayout(gruppe)
        lay.setContentsMargins(12, 8, 12, 10)
        lay.setSpacing(2)
        if titel:
            kopf = _label(f"{symbol}  {titel.upper()}", "whatsNewHead")
            kopf.setProperty("whatsNewTone", farbe)
            lay.addWidget(kopf)
        for name, beschreibung in punkte:
            lay.addSpacing(6)
            if name:
                lay.addWidget(_label(no_lonely_marks(name), "whatsNewName"))
            else:
                beschreibung = "• " + beschreibung
            if beschreibung:
                lay.addWidget(_label(no_lonely_marks(beschreibung), "whatsNewText"))
        return gruppe

    def _fuss(self) -> QHBoxLayout:
        reihe = QHBoxLayout()
        reihe.setSpacing(14)
        changelog = QPushButton(tr("whats_new.open_changelog"))
        changelog.clicked.connect(lambda _checked=False: host_open_url(CHANGELOG_URL))
        reihe.addWidget(changelog)
        reihe.addWidget(_label(tr("whats_new.more"), "whatsNewSub"), 1)
        ok = QPushButton(tr("button.ok"))
        ok.setMinimumWidth(110)
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        reihe.addWidget(ok)
        return reihe
