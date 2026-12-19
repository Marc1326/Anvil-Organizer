"""Auswahl vor „Alle Updates holen“: ein Schalter je Mod, nach Trenner gruppiert."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QMouseEvent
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

from anvil.core.translator import tr
from anvil.widgets.mod_list import CheckboxDelegate, _check_col_width

# Die Daten stehen in Spalte 1: Spalte 0 liest der Schalter
_ROLE_ORDNER = Qt.ItemDataRole.UserRole
_ROLE_KOPF = Qt.ItemDataRole.UserRole + 1


@dataclass
class UpdateItem:
    folder: str
    name: str
    old: str
    new: str
    direct: bool = True        # Datei bekannt: Anvil kann sie selbst laden
    framework: bool = False    # Grundlage fuer andere Mods
    fomod: bool = False        # fragt beim Installieren nach
    game_risk: str = ""        # wohl fuer diese neuere Spielversion gemacht


class _Schalter(CheckboxDelegate):
    """Der Schalter der Mod-Liste -- nur wo man ihn auch schalten kann."""

    def editorEvent(self, event, model, option, index):
        # Nur die linke Taste schaltet -- wie beim Klick auf den Namen
        if (isinstance(event, QMouseEvent)
                and event.button() != Qt.MouseButton.LeftButton):
            return False
        return super().editorEvent(event, model, option, index)

    def paint(self, painter, option, index):
        if index.flags() & Qt.ItemFlag.ItemIsUserCheckable:
            super().paint(painter, option, index)
            return
        self.initStyleOption(option, index)
        stil = option.widget.style() if option.widget else None
        if stil:
            stil.drawPrimitive(stil.PrimitiveElement.PE_PanelItemViewItem,
                               option, painter, option.widget)


class _Liste(QTreeWidget):
    """Leertaste schaltet die aktuelle Zeile."""

    def keyPressEvent(self, event):
        item = self.currentItem()
        if (event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Select)
                and item is not None):
            if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                an = item.checkState(0) == Qt.CheckState.Checked
                item.setCheckState(
                    0, Qt.CheckState.Unchecked if an else Qt.CheckState.Checked)
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        # Qt meldet Doppelklicks jeder Taste, Einfachklicks nur der linken
        if event.button() != Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class UpdateAllDialog(QDialog):
    """*gruppen*: Liste aus (Trennername, [UpdateItem, ...]) in Listenreihenfolge.

    Alle Schalter stehen anfangs an. Der Schalter an einer Trenner-Zeile
    schaltet die ganze Gruppe; er bleibt an, solange eine Mod darin an ist.
    Ein Klick auf Name oder Version schaltet die Zeile mit. Mods ohne
    bekannte Datei stehen grau und ohne Schalter da -- die gehen nur ueber
    die Nexus-Seite.
    """

    def __init__(self, parent, gruppen: list[tuple[str, list[UpdateItem]]]):
        super().__init__(parent)
        self.setObjectName("updateAllDialog")
        self.setWindowTitle(tr("updates.batch_title"))
        self.setMinimumSize(560, 420)
        breite, hoehe = 820, 660
        bildschirm = (parent.screen() if parent is not None else None) or self.screen()
        if bildschirm is not None:
            frei = bildschirm.availableGeometry()
            breite = max(560, min(breite, frei.width() - 40))
            hoehe = max(420, min(hoehe, frei.height() - 40))
        self.resize(breite, hoehe)
        self._sperre = False

        layout = QVBoxLayout(self)
        intro = QLabel(tr("updates.batch_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        riskant = next((i.game_risk for _, items in gruppen for i in items if i.game_risk), "")
        if riskant:
            hinweis = QLabel(tr("gamepatch.batch_hint", version=riskant))
            hinweis.setWordWrap(True)
            layout.addWidget(hinweis)

        oben = QHBoxLayout()
        self._alle_an = QPushButton(tr("updates.batch_all_on"))
        self._alle_an.clicked.connect(lambda _checked=False: self._alle(True))
        self._alle_aus = QPushButton(tr("updates.batch_all_off"))
        self._alle_aus.clicked.connect(lambda _checked=False: self._alle(False))
        oben.addWidget(self._alle_an)
        oben.addWidget(self._alle_aus)
        oben.addStretch()
        layout.addLayout(oben)

        self._liste = _Liste()
        self._liste.setAllColumnsShowFocus(True)
        self._liste.setHeaderHidden(True)
        self._liste.setColumnCount(3)
        self._liste.setRootIsDecorated(False)
        self._liste.setIndentation(0)
        self._liste.setUniformRowHeights(True)
        self._liste.setItemsExpandable(False)
        self._liste.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._liste.setItemDelegateForColumn(
            0, _Schalter(self._liste, show_grip=False))
        kopfzeile = self._liste.header()
        kopfzeile.setStretchLastSection(False)
        kopfzeile.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        kopfzeile.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        kopfzeile.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._liste.setColumnWidth(0, _check_col_width(with_grip=False))

        for trenner, items in gruppen:
            if not items:
                continue
            kopf = QTreeWidgetItem()
            kopf.setText(1, trenner or tr("updates.batch_no_group"))
            kopf.setData(1, _ROLE_KOPF, True)
            schrift = kopf.font(1)
            schrift.setBold(True)
            kopf.setFont(1, schrift)
            if any(i.direct and not i.framework for i in items):
                kopf.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                kopf.setCheckState(0, Qt.CheckState.Checked)
            else:
                kopf.setFlags(Qt.ItemFlag.NoItemFlags)       # grau: hier gibt es nichts zu holen
            self._liste.addTopLevelItem(kopf)
            for it in items:
                zeile = QTreeWidgetItem(kopf)
                text = it.name
                tipp = ""
                if it.framework:
                    # Laeuft ueber die Framework-Weiche der Installation, nicht
                    # ueber das Ersetzen -- deshalb nur einzeln
                    text = f"{it.name}  ({tr('updates.batch_framework')})"
                    tipp = tr("updates.batch_framework_tip")
                elif not it.direct:
                    text = f"{it.name}  ({tr('updates.batch_page_only')})"
                elif it.game_risk:
                    text = f"{it.name}  ({tr('gamepatch.batch_item', version=it.game_risk)})"
                    tipp = tr("gamepatch.batch_item_tip", version=it.game_risk)
                elif it.fomod:
                    text = f"{it.name}  ({tr('updates.batch_fomod')})"
                    tipp = tr("updates.batch_fomod_tip")
                zeile.setText(1, text)
                zeile.setText(2, f"{it.old or '?'}  →  {it.new or '?'}")
                zeile.setData(1, _ROLE_ORDNER, it.folder)
                if tipp:
                    zeile.setToolTip(1, tipp)
                if it.direct and not it.framework:
                    zeile.setFlags(Qt.ItemFlag.ItemIsEnabled
                                   | Qt.ItemFlag.ItemIsUserCheckable)
                    # Passt wohl nicht zum Spiel: erst einmal aus
                    zeile.setCheckState(0, Qt.CheckState.Unchecked if it.game_risk
                                        else Qt.CheckState.Checked)
                else:
                    zeile.setFlags(Qt.ItemFlag.NoItemFlags)
            self._kopf_nachziehen(kopf)
        self._liste.expandAll()
        self._liste.itemChanged.connect(self._on_item_changed)
        self._liste.itemClicked.connect(self._on_item_clicked)
        # Doppelklick wie auf dem Schalter: zweimal geschaltet, also unveraendert
        self._liste.itemDoubleClicked.connect(self._on_item_clicked)
        layout.addWidget(self._liste, 1)

        unten = QHBoxLayout()
        unten.addStretch()
        self._los = QPushButton()
        self._los.setObjectName("setOkBtn")   # Akzentfarbe aus dem Theme
        self._los.setDefault(True)
        self._los.clicked.connect(lambda _checked=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.setObjectName("setCancelBtn")
        abbrechen.clicked.connect(lambda _checked=False: self.reject())
        unten.addWidget(self._los)
        unten.addWidget(abbrechen)
        layout.addLayout(unten)
        self._zaehlen()

    # ── Schalten ─────────────────────────────────────────────────────

    def _koepfe(self):
        return [self._liste.topLevelItem(i)
                for i in range(self._liste.topLevelItemCount())]

    @staticmethod
    def _schaltbar(item) -> bool:
        return bool(item.flags() & Qt.ItemFlag.ItemIsUserCheckable)

    def _on_item_clicked(self, item, spalte: int) -> None:
        # Spalte 0 schaltet der Schalter selbst; Name und Version schalten mit
        if spalte == 0 or not self._schaltbar(item):
            return
        an = item.checkState(0) == Qt.CheckState.Checked
        item.setCheckState(0, Qt.CheckState.Unchecked if an else Qt.CheckState.Checked)

    def _on_item_changed(self, item, spalte: int) -> None:
        if spalte != 0 or self._sperre:
            return
        if not self._schaltbar(item):
            # Der Schalter-Delegate setzt den Stand auch ohne Erlaubnis
            self._sperre = True
            item.setData(0, Qt.ItemDataRole.CheckStateRole, None)
            self._sperre = False
            return
        self._sperre = True
        try:
            an = item.checkState(0)
            if item.data(1, _ROLE_KOPF):
                for k in range(item.childCount()):
                    kind = item.child(k)
                    if self._schaltbar(kind):
                        kind.setCheckState(0, an)
            elif item.parent() is not None:
                self._kopf_nachziehen(item.parent())
        finally:
            self._sperre = False
        self._zaehlen()

    def _kopf_nachziehen(self, kopf) -> None:
        if not self._schaltbar(kopf):
            return
        kinder = [kopf.child(k) for k in range(kopf.childCount())
                  if self._schaltbar(kopf.child(k))]
        # An, solange noch eine Mod der Gruppe an ist -- sonst sieht eine
        # einzeln abgewaehlte Mod aus, als waere die ganze Gruppe aus
        eine = any(k.checkState(0) == Qt.CheckState.Checked for k in kinder)
        kopf.setCheckState(0, Qt.CheckState.Checked if eine else Qt.CheckState.Unchecked)

    def _alle(self, an: bool) -> None:
        stand = Qt.CheckState.Checked if an else Qt.CheckState.Unchecked
        self._sperre = True
        try:
            for kopf in self._koepfe():
                if self._schaltbar(kopf):
                    kopf.setCheckState(0, stand)
                for k in range(kopf.childCount()):
                    if self._schaltbar(kopf.child(k)):
                        kopf.child(k).setCheckState(0, stand)
        finally:
            self._sperre = False
        self._zaehlen()

    def _zaehlen(self) -> None:
        anzahl = len(self.auswahl())
        self._los.setText(tr("updates.batch_start_one") if anzahl == 1
                          else tr("updates.batch_start", count=anzahl))
        self._los.setEnabled(anzahl > 0)

    def auswahl(self) -> list[str]:
        """Ordnernamen der eingeschalteten Mods, in Listenreihenfolge."""
        ordner = []
        for kopf in self._koepfe():
            for k in range(kopf.childCount()):
                kind = kopf.child(k)
                if (self._schaltbar(kind)
                        and kind.checkState(0) == Qt.CheckState.Checked):
                    ordner.append(kind.data(1, _ROLE_ORDNER))
        return ordner
