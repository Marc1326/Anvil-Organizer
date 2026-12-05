"""Nach „Alle Updates holen“: was noch offen ist, mit Weg zur Nexus-Seite."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from anvil.core.nexus_collections import plain_tooltip
from anvil.core.translator import tr

_ROLE_ORDNER = Qt.ItemDataRole.UserRole
_ABSCHNITTE = ("failed", "skipped", "page")


@dataclass
class RestItem:
    folder: str
    name: str
    old: str
    new: str
    section: str               # failed | skipped | page
    reason: str = ""
    direct: bool = False       # „Nochmal versuchen“ kann sie selbst laden


class UpdateRestDialog(QDialog):
    """Nicht modal: daneben laesst sich weiterarbeiten, waehrend Nexus offen ist."""

    link_requested = Signal(str)
    retry_requested = Signal(list)

    def __init__(self, parent, summary: str, items: list[RestItem], *,
                 title: str = "", intro: str = "", versions_only: bool = False,
                 texts: dict[str, str] | None = None):
        super().__init__(parent)
        self._nur_version = versions_only
        # Eigene Texte fuer einzelne Stellen, z. B. {"rest_link": "collections.rest_link"}
        self._texte = dict(texts or {})
        self.setObjectName("updateRestDialog")
        self.setWindowTitle(title or tr("updates.rest_title"))
        self.setModal(False)
        self.setMinimumSize(560, 360)
        breite, hoehe = 860, 560
        bildschirm = (parent.screen() if parent is not None else None) or self.screen()
        if bildschirm is not None:
            frei = bildschirm.availableGeometry()
            breite = max(560, min(breite, frei.width() - 40))
            hoehe = max(360, min(hoehe, frei.height() - 40))
        self.resize(breite, hoehe)
        self._summary = summary
        self._items = list(items)
        self._fertig: set[str] = set()
        self._zeilen: dict[str, QTreeWidgetItem] = {}

        layout = QVBoxLayout(self)
        kopf = QLabel(summary)
        kopf.setTextFormat(Qt.TextFormat.PlainText)
        kopf.setWordWrap(True)
        schrift = kopf.font()
        schrift.setBold(True)
        kopf.setFont(schrift)
        layout.addWidget(kopf)
        intro = QLabel(intro or tr("updates.rest_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self._liste = QTreeWidget()
        self._liste.setHeaderHidden(True)
        self._liste.setColumnCount(4)
        self._liste.setRootIsDecorated(False)
        self._liste.setIndentation(0)
        self._liste.setItemsExpandable(False)
        self._liste.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        # Nur die Knoepfe sind zum Klicken da -- sonst leuchtet die erste Zeile
        self._liste.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        kopfzeile = self._liste.header()
        kopfzeile.setStretchLastSection(False)
        kopfzeile.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        kopfzeile.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        kopfzeile.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        kopfzeile.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._liste.setColumnWidth(2, 240)

        for abschnitt in _ABSCHNITTE:
            teil = [i for i in self._items if i.section == abschnitt]
            if not teil:
                continue
            titel = QTreeWidgetItem()
            titel.setText(0, self._t(f"rest_section_{abschnitt}"))
            fett = titel.font(0)
            fett.setBold(True)
            titel.setFont(0, fett)
            titel.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self._liste.addTopLevelItem(titel)
            for it in teil:
                zeile = QTreeWidgetItem(titel)
                zeile.setText(0, it.name)
                zeile.setData(0, _ROLE_ORDNER, it.folder)
                zeile.setText(1, it.new if self._nur_version
                              else f"{it.old or '?'}  →  {it.new or '?'}")
                zeile.setText(2, it.reason)
                if it.reason:
                    zeile.setToolTip(2, plain_tooltip(it.reason))
                zeile.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self._zeilen[it.folder] = zeile
        self._liste.expandAll()
        for ordner, zeile in self._zeilen.items():
            knopf = QPushButton(self._t("rest_link"))
            knopf.setToolTip(self._t("rest_link_tip"))
            # Enter soll das Fenster schliessen, nicht Nexus oeffnen
            knopf.setAutoDefault(False)
            knopf.clicked.connect(
                lambda _checked=False, o=ordner: self.link_requested.emit(o))
            self._liste.setItemWidget(zeile, 3, knopf)
        layout.addWidget(self._liste, 1)

        unten = QHBoxLayout()
        self._nochmal = QPushButton()
        self._nochmal.setObjectName("setOkBtn")
        self._nochmal.setAutoDefault(False)
        self._nochmal.clicked.connect(lambda _checked=False: self._retry())
        schliessen = QPushButton(tr("button.close"))
        schliessen.setObjectName("setCancelBtn")
        schliessen.setDefault(True)
        schliessen.clicked.connect(lambda _checked=False: self.close())
        unten.addWidget(self._nochmal)
        unten.addStretch()
        unten.addWidget(schliessen)
        layout.addLayout(unten)
        self._zaehlen()

    def _t(self, key: str) -> str:
        return tr(self._texte.get(key, f"updates.{key}"))

    def _nochmal_ordner(self) -> list[str]:
        return [i.folder for i in self._items
                if i.direct and i.section != "page" and i.folder not in self._fertig]

    def _zaehlen(self) -> None:
        anzahl = len(self._nochmal_ordner())
        self._nochmal.setText(tr("updates.rest_retry", count=anzahl))
        self._nochmal.setVisible(anzahl > 0)

    def _retry(self) -> None:
        ordner = self._nochmal_ordner()
        if ordner:
            self.retry_requested.emit(ordner)

    def mark_done(self, folder: str) -> None:
        """Die Mod wurde ersetzt: Haken statt Knopf."""
        zeile = self._zeilen.get(folder)
        if zeile is None or folder in self._fertig:
            return
        self._fertig.add(folder)
        zeile.setText(0, f"✓  {zeile.text(0)}")
        zeile.setText(2, tr("updates.rest_done"))
        zeile.setToolTip(2, "")
        knopf = self._liste.itemWidget(zeile, 3)
        if knopf is not None:
            knopf.hide()            # removeItemWidget loescht erst spaeter
        self._liste.removeItemWidget(zeile, 3)
        self._zaehlen()

    def summary_text(self) -> str:
        return self._summary

    def done_folders(self) -> set[str]:
        return set(self._fertig)

    def as_text(self) -> str:
        """Zusammenfassung und Zeilen als Text (fuer Tests)."""
        zeilen = [self._summary]
        for abschnitt in _ABSCHNITTE:
            teil = [i for i in self._items if i.section == abschnitt]
            if teil:
                zeilen.append(self._t(f"rest_section_{abschnitt}") + ":")
                zeilen += [f"  {i.name}: {i.reason}" if i.reason else f"  {i.name}"
                           for i in teil]
        return "\n".join(zeilen)
