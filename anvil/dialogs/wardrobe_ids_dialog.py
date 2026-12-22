"""Fenster „Für welchen Körper?“: Kleidung, bei der Anvil keinen Körper
erkennt -- einmal nach dem Einrichten des Spints, alle auf einmal."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anvil.core.translator import tr
from anvil.dialogs.wardrobe_ask_dialog import BodiesDialog

# Zeile: (Mod-Ordner, Anzeige-Name, Profile, in denen sie lag)
Row = tuple[str, str, list[str]]


class WardrobeIdsDialog(QDialog):

    def __init__(self, parent, rows: list[Row], bodies: list[tuple[str, str]]):
        super().__init__(parent)
        self.setWindowTitle(tr("wardrobe.ids_ask_title"))
        self.setMinimumWidth(720)
        self.setMinimumHeight(480)
        self._bodies = bodies
        self._wahl: dict[str, set[str]] = {}
        self._knoepfe: dict[str, QPushButton] = {}
        self._namen: dict[str, str] = {}

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("wardrobe.ids_ask_header", count=len(rows)))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        flaeche = QWidget()
        raster = QGridLayout(flaeche)
        for spalte, schluessel in enumerate(("wardrobe.ask_col_mod", "wardrobe.ids_ask_col_where",
                                             "wardrobe.ask_col_body")):
            titel = QLabel(tr(schluessel))
            schrift = titel.font()
            schrift.setBold(True)
            titel.setFont(schrift)
            raster.addWidget(titel, 0, spalte)
        for zeile, (mod, anzeige, wo) in enumerate(rows, start=1):
            name = QLabel(anzeige)
            name.setWordWrap(True)
            name.setToolTip(mod)
            raster.addWidget(name, zeile, 0)
            lag = QLabel(", ".join(wo) or "–")
            lag.setWordWrap(True)
            raster.addWidget(lag, zeile, 1)
            knopf = QPushButton()
            knopf.setAutoDefault(False)
            knopf.setToolTip(tr("wardrobe.ask_body_tip"))
            knopf.clicked.connect(lambda _checked=False, m=mod: self._choose(m))
            raster.addWidget(knopf, zeile, 2)
            self._wahl[mod] = set()
            self._knoepfe[mod] = knopf
            self._namen[mod] = anzeige
            self._show(mod)
        raster.setColumnStretch(0, 3)
        raster.setColumnStretch(1, 2)
        raster.setRowStretch(len(rows) + 1, 1)
        rollen = QScrollArea()
        rollen.setWidgetResizable(True)
        rollen.setWidget(flaeche)
        layout.addWidget(rollen, 1)

        hinweis = QLabel(tr("wardrobe.ids_ask_note"))
        hinweis.setWordWrap(True)
        layout.addWidget(hinweis)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        ok = QPushButton(tr("button.ok"))
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        spaeter = QPushButton(tr("wardrobe.ids_ask_later"))
        spaeter.setAutoDefault(False)
        spaeter.clicked.connect(lambda _checked=False: self.reject())
        knoepfe.addWidget(ok)
        knoepfe.addWidget(spaeter)
        layout.addLayout(knoepfe)

    def _show(self, mod: str) -> None:
        gewaehlt = [anzeige for t, anzeige in self._bodies if t in self._wahl[mod]]
        self._knoepfe[mod].setText(", ".join(gewaehlt) if gewaehlt
                                   else tr("wardrobe.ask_body_unknown"))

    def _choose(self, mod: str) -> None:
        # Hier stehen nur die Körper-IDs zur Wahl, nicht jeder Körper
        dlg = BodiesDialog(self, self._namen[mod], self._bodies, self._wahl[mod],
                           every_body=False)
        try:
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self._wahl[mod] = dlg.chosen()
                self._show(mod)
        finally:
            dlg.deleteLater()

    def choices(self) -> dict[str, set[str]]:
        """{Mod: gewählte Körper} -- nur, wo etwas gewählt ist."""
        return {m: set(t) for m, t in self._wahl.items() if t}
