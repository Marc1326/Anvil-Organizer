"""Kleiderschrank: Zusätze ihrer Haupt-Mod zuordnen.

``AddonAskDialog``: Anvil ist nicht sicher -- je Zusatz eine Auswahl.
``CorePickDialog``: Rechtsklick „Gehört zu …“ -- Haupt-Mod suchen und wählen.
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anvil.core.subprocess_env import host_open_url
from anvil.core.translator import tr

# Auswahl „gehört zu keiner“ (eigene Mod)
NONE = ""


def mod_name_label(parent, name: str, url: str = "") -> QLabel:
    """Mod-Name hervorgehoben (fett); mit *url* ein Link zur Nexus-Seite."""
    lab = QLabel(parent)
    lab.setWordWrap(True)
    if url:
        lab.setTextFormat(Qt.TextFormat.RichText)
        lab.setText(f'<a href="{html.escape(url)}"><b>{html.escape(name)}</b></a>')
        lab.setToolTip(tr("wardrobe.addon_ask_open_nexus"))
        lab.linkActivated.connect(lambda adresse: host_open_url(adresse, parent))
    else:
        # Fett in der Linkfarbe (Akzent) wie die Namen mit Nexus-Seite; die
        # Farbe steht im Text, weil das Theme die Schriftfarbe der Labels setzt
        farbe = lab.palette().color(QPalette.ColorRole.Link).name()
        lab.setTextFormat(Qt.TextFormat.RichText)
        lab.setText(f'<b><span style="color:{farbe}">{html.escape(name)}</span></b>')
    # Markieren + Strg+C, damit man den Namen selbst suchen kann
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                | Qt.TextInteractionFlag.LinksAccessibleByMouse)
    return lab


class AddonAskDialog(QDialog):
    """*rows*: [(Zusatz, [mögliche Haupt-Mods])]. Vorgewählt ist der erste
    Vorschlag. *pages*: {Zusatz: Nexus-Adresse} -- der Name wird ein Link.
    ``choices()``: {Zusatz: Haupt-Mod oder NONE}."""

    def __init__(self, parent, rows: list[tuple[str, list[str]]],
                 pages: dict[str, str] | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("wardrobe.addon_ask_title"))
        self.setMinimumWidth(720)

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("wardrobe.addon_ask_header_one") if len(rows) == 1
                      else tr("wardrobe.addon_ask_header", count=len(rows)))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        flaeche = QWidget()
        raster = QGridLayout(flaeche)
        raster.setColumnStretch(0, 1)
        raster.setColumnStretch(1, 1)
        for spalte, schluessel in enumerate(("wardrobe.addon_ask_col_addon",
                                             "wardrobe.addon_ask_col_core")):
            titel = QLabel(tr(schluessel))
            schrift = titel.font()
            schrift.setBold(True)
            titel.setFont(schrift)
            raster.addWidget(titel, 0, spalte)
        self._boxen: dict[str, QComboBox] = {}
        self._namen: dict[str, QLabel] = {}
        for zeile, (zusatz, kerne) in enumerate(rows, start=1):
            name = mod_name_label(self, zusatz, (pages or {}).get(zusatz, ""))
            self._namen[zusatz] = name
            raster.addWidget(name, zeile, 0)
            box = QComboBox()
            for kern in kerne:
                box.addItem(kern, kern)
            box.addItem(tr("wardrobe.addon_none_choice"), NONE)
            box.setCurrentIndex(0)
            raster.addWidget(box, zeile, 1)
            self._boxen[zusatz] = box
        raster.setRowStretch(len(rows) + 1, 1)
        rolle = QScrollArea()
        rolle.setWidgetResizable(True)
        rolle.setWidget(flaeche)
        layout.addWidget(rolle, 1)

        hinweis = QLabel(tr("wardrobe.addon_ask_note"))
        hinweis.setWordWrap(True)
        layout.addWidget(hinweis)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        ok = QPushButton(tr("button.ok"))
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        spaeter = QPushButton(tr("wardrobe.addon_ask_later"))
        spaeter.setAutoDefault(False)
        spaeter.clicked.connect(lambda _checked=False: self.reject())
        knoepfe.addWidget(ok)
        knoepfe.addWidget(spaeter)
        layout.addLayout(knoepfe)

    def choices(self) -> dict[str, str]:
        return {zusatz: box.currentData() or NONE for zusatz, box in self._boxen.items()}


class CorePickDialog(QDialog):
    """Haupt-Mod für *names* wählen. *options*: [(Mod, vorgeschlagen?)] --
    Vorschläge stehen oben. ``chosen()``: die gewählte Mod oder ""."""

    def __init__(self, parent, names: list[str], options: list[tuple[str, bool]]):
        super().__init__(parent)
        self.setWindowTitle(tr("wardrobe.addon_pick_title"))
        self.setMinimumSize(520, 480)

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("wardrobe.addon_pick_header", name=names[0]) if len(names) == 1
                      else tr("wardrobe.addon_pick_header_many", count=len(names)))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("wardrobe.addon_pick_filter"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._filter)
        layout.addWidget(self.filter)

        self.list = QListWidget()
        for mod, vorschlag in options:
            item = QListWidgetItem(("★ " if vorschlag else "") + mod)
            item.setData(Qt.ItemDataRole.UserRole, mod)
            if vorschlag:
                item.setToolTip(tr("wardrobe.addon_pick_suggested"))
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _item: self.accept())
        layout.addWidget(self.list, 1)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        self._ok = QPushButton(tr("button.ok"))
        self._ok.setDefault(True)
        self._ok.clicked.connect(lambda _checked=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.setAutoDefault(False)
        abbrechen.clicked.connect(lambda _checked=False: self.reject())
        knoepfe.addWidget(self._ok)
        knoepfe.addWidget(abbrechen)
        layout.addLayout(knoepfe)
        self.filter.setFocus()

    def _filter(self, text: str) -> None:
        worte = text.lower().split()
        erster = None
        for i in range(self.list.count()):
            item = self.list.item(i)
            name = (item.data(Qt.ItemDataRole.UserRole) or "").lower()
            weg = not all(w in name for w in worte)
            item.setHidden(weg)
            if not weg and erster is None:
                erster = item
        aktuell = self.list.currentItem()
        if erster is not None and (aktuell is None or aktuell.isHidden()):
            self.list.setCurrentItem(erster)
        self._ok.setEnabled(erster is not None)

    def chosen(self) -> str:
        item = self.list.currentItem()
        if item is None or item.isHidden():
            return ""
        return item.data(Qt.ItemDataRole.UserRole) or ""
