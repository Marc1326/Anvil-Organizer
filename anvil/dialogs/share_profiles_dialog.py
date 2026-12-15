"""Auswahl, in welchen Profilen Mods aus Default eingeschaltet sind."""

from __future__ import annotations

from PySide6.QtCore import Qt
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

# Die Daten stehen in Spalte 1: Spalte 0 liest der Schalter, und der
# deutet eigene Rollen dort als Trenner.
_ROLE_PROFIL = Qt.ItemDataRole.UserRole
_ROLE_START = Qt.ItemDataRole.UserRole + 1


class _Liste(QTreeWidget):
    """Leertaste schaltet die aktuelle Zeile -- egal, welche Spalte den Fokus hat."""

    def keyPressEvent(self, event):
        item = self.currentItem()
        if (event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Select)
                and item is not None):
            if item.flags() & Qt.ItemFlag.ItemIsEnabled:
                an = item.checkState(0) == Qt.CheckState.Checked
                item.setCheckState(
                    0, Qt.CheckState.Unchecked if an else Qt.CheckState.Checked)
            event.accept()
            return
        super().keyPressEvent(event)


class ShareProfilesDialog(QDialog):
    """Ein Schalter je Profil -- derselbe wie in der Mod-Liste.

    *zustand* sagt je Profil, wie viele der gewaehlten Eintraege dort schon
    geteilt sind: alle (an), keiner (aus) oder ein Teil. Ein Teil steht als
    „aus“ mit dem Zusatz „bei manchen“ da; solange man den Schalter nicht
    anfasst, aendert sich in diesem Profil nichts.
    *gesperrt* sind Profile, die sich hier nicht schalten lassen.
    *via*: Profile, in die die Mod ueber ihren Trenner kommt -- sie stehen
    mit diesem Zusatz da und lassen sich trotzdem abwaehlen.
    """

    def __init__(self, parent, titel: str, profile: list[str],
                 zustand: dict[str, Qt.CheckState],
                 gesperrt: set[str] | None = None, *,
                 via: set[str] | None = None,
                 window_title: str = "", explanation: str = "",
                 locked_key: str = "dialog.share_via_separator",
                 partly_key: str = "dialog.share_partly"):
        super().__init__(parent)
        self.setWindowTitle(window_title or tr("dialog.share_title"))
        self.setMinimumWidth(540)
        gesperrt = gesperrt or set()
        via = via or set()

        layout = QVBoxLayout(self)

        kopf = QLabel(titel)
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        erklaerung = QLabel(explanation or tr("dialog.share_explanation"))
        erklaerung.setWordWrap(True)
        layout.addWidget(erklaerung)

        self._liste = _Liste()
        # Die aktuelle Zeile ist sonst nicht zu sehen
        self._liste.setAllColumnsShowFocus(True)
        self._liste.setHeaderHidden(True)
        self._liste.setColumnCount(2)
        self._liste.setRootIsDecorated(False)
        self._liste.setIndentation(0)
        self._liste.setUniformRowHeights(True)
        self._liste.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._liste.setItemDelegateForColumn(
            0, CheckboxDelegate(self._liste, show_grip=False))
        kopfzeile = self._liste.header()
        kopfzeile.setStretchLastSection(True)
        kopfzeile.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._liste.setColumnWidth(0, _check_col_width(with_grip=False))

        for name in profile:
            item = QTreeWidgetItem()
            stand = zustand.get(name, Qt.CheckState.Unchecked)
            text = name
            flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            if name in gesperrt:
                stand = Qt.CheckState.Checked
                flags &= ~Qt.ItemFlag.ItemIsEnabled
                text = tr(locked_key, name=name)
            elif stand == Qt.CheckState.PartiallyChecked:
                text = tr(partly_key, name=name)
            elif name in via:
                text = tr("dialog.share_via_separator", name=name)
            item.setFlags(flags)
            item.setText(1, text)
            item.setData(1, _ROLE_PROFIL, name)
            item.setData(1, _ROLE_START, stand)
            # Der Schalter kennt nur an und aus
            item.setCheckState(
                0, Qt.CheckState.Checked if stand == Qt.CheckState.Checked
                else Qt.CheckState.Unchecked)
            self._liste.addTopLevelItem(item)
        self._liste.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self._liste)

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

    def _on_item_changed(self, item, spalte: int) -> None:
        if spalte != 0:
            return
        if not item.flags() & Qt.ItemFlag.ItemIsEnabled:
            # Gesperrt: bleibt an
            self._liste.blockSignals(True)
            item.setCheckState(0, Qt.CheckState.Checked)
            self._liste.blockSignals(False)
            return
        # Angefasst: ab jetzt gilt der Schalter, nicht mehr „bei manchen“
        if item.data(1, _ROLE_START) == Qt.CheckState.PartiallyChecked:
            self._liste.blockSignals(True)
            item.setData(1, _ROLE_START, None)
            item.setText(1, item.data(1, _ROLE_PROFIL))
            self._liste.blockSignals(False)

    def auswahl(self) -> dict[str, Qt.CheckState]:
        """Stand je Profil (ohne gesperrte)."""
        ergebnis: dict[str, Qt.CheckState] = {}
        for i in range(self._liste.topLevelItemCount()):
            item = self._liste.topLevelItem(i)
            if not item.flags() & Qt.ItemFlag.ItemIsEnabled:
                continue
            name = item.data(1, _ROLE_PROFIL)
            if item.data(1, _ROLE_START) == Qt.CheckState.PartiallyChecked:
                ergebnis[name] = Qt.CheckState.PartiallyChecked
            else:
                ergebnis[name] = item.checkState(0)
        return ergebnis
