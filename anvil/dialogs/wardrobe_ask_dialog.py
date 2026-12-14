"""Fenster „Neue Kleidung – wohin?“: frisch installierte Mods, bei denen
Anvil nicht sicher ist, ob und wohin sie in den Kleiderschrank gehören."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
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

# Zeile: (Mod, Grund, vorgewähltes Fach oder "", Körper fragen?)
Row = tuple[str, str, str, bool]


class WardrobeAskDialog(QDialog):
    """*groups*: Fächer zur Wahl (Anzeige, Fach). *bodies*: (Kürzel, Anzeige)."""

    def __init__(self, parent, rows: list[Row], groups: list[tuple[str, str]],
                 bodies: list[tuple[str, str]]):
        super().__init__(parent)
        self.setWindowTitle(tr("wardrobe.ask_title"))
        self.setMinimumWidth(720)
        self._faecher: dict[str, QComboBox] = {}
        self._koerper: dict[str, QComboBox] = {}

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("wardrobe.ask_header", count=len(rows)))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        flaeche = QWidget()
        raster = QGridLayout(flaeche)
        for spalte, schluessel in enumerate(("wardrobe.ask_col_mod", "wardrobe.ask_col_why",
                                             "wardrobe.ask_col_group", "wardrobe.ask_col_body")):
            titel = QLabel(tr(schluessel))
            schrift = titel.font()
            schrift.setBold(True)
            titel.setFont(schrift)
            raster.addWidget(titel, 0, spalte)
        for zeile, (mod, grund, fach, koerper_fragen) in enumerate(rows, start=1):
            name = QLabel(mod)
            name.setWordWrap(True)
            raster.addWidget(name, zeile, 0)
            warum = QLabel(tr(f"wardrobe.new_reason_{grund}"))
            warum.setWordWrap(True)
            raster.addWidget(warum, zeile, 1)
            box = QComboBox()
            box.addItem(tr("wardrobe.ask_not_clothing"), "")
            for anzeige, gruppe in groups:
                box.addItem(anzeige, gruppe)
            box.setCurrentIndex(max(0, box.findData(fach)) if fach else 0)
            raster.addWidget(box, zeile, 2)
            self._faecher[mod] = box
            if koerper_fragen:
                kbox = QComboBox()
                kbox.addItem(tr("wardrobe.ask_body_unknown"), "")
                for tag, anzeige in bodies:
                    kbox.addItem(anzeige, tag)
                raster.addWidget(kbox, zeile, 3)
                self._koerper[mod] = kbox
        raster.setColumnStretch(0, 3)
        raster.setColumnStretch(1, 2)
        rollen = QScrollArea()
        rollen.setWidgetResizable(True)
        rollen.setWidget(flaeche)
        layout.addWidget(rollen, 1)

        hinweis = QLabel(tr("wardrobe.ask_note"))
        hinweis.setWordWrap(True)
        layout.addWidget(hinweis)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        ok = QPushButton(tr("button.ok"))
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.clicked.connect(lambda _checked=False: self.reject())
        knoepfe.addWidget(ok)
        knoepfe.addWidget(abbrechen)
        layout.addLayout(knoepfe)

    def choices(self) -> dict[str, tuple[str, str]]:
        """{Mod: (Fach, Körper)} -- Fach "" heißt: keine Kleidung, Körper "": unbekannt."""
        return {mod: (box.currentData() or "",
                      (self._koerper[mod].currentData() or "") if mod in self._koerper else "")
                for mod, box in self._faecher.items()}
