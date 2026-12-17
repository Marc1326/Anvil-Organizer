"""Beim Installieren: die Mod liegt schon in einem anderen Profil -- oder in
Default, ist hier aber nicht freigegeben (*default_note*)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidgetItem,
    QVBoxLayout,
)

from anvil.core.translator import tr
from anvil.dialogs.share_profiles_dialog import _Liste
from anvil.widgets.mod_list import CheckboxDelegate, _check_col_width

USE = "use"                  # Dateien bleiben, Mod auch in den gewaehlten Profilen
REPLACE_USE = "replace_use"  # neue Dateien, Mod auch in den gewaehlten Profilen
REPLACE = "replace"          # neue Dateien, Mod bleibt in den anderen Profilen
RENAME = "rename"            # eigene Mod unter neuem Namen
MERGE_USE = "merge_use"      # Dateien einmischen, Mod auch in den gewaehlten Profilen
MERGE = "merge"              # Dateien einmischen, Mod bleibt in den anderen Profilen


class OtherProfileModDialog(QDialog):
    """Fragt, was mit einer Mod geschehen soll, die schon woanders liegt."""

    def __init__(self, parent, *, name: str, profiles: list[str], installed: str,
                 new: str, newer: bool, can_use_here: bool,
                 all_profiles: list[str] = (), current: str = "",
                 default_note: str | None = None):
        super().__init__(parent)
        self.setObjectName("otherProfileModDialog")
        self.setWindowTitle(tr("otherprof.title"))
        self.setMinimumWidth(520)
        self._wahl = ""

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("otherprof.header", name=name))
        kopf.setTextFormat(Qt.TextFormat.PlainText)
        kopf.setWordWrap(True)
        schrift = kopf.font()
        schrift.setBold(True)
        kopf.setFont(schrift)
        layout.addWidget(kopf)

        form = QFormLayout()
        for beschriftung, wert in (
            (tr("otherprof.profiles"), ", ".join(profiles)),
            (tr("otherprof.installed"), installed or "?"),
            (tr("otherprof.new"), new or "?"),
        ):
            feld = QLabel(wert)
            feld.setTextFormat(Qt.TextFormat.PlainText)
            form.addRow(beschriftung, feld)
        layout.addLayout(form)
        aus_default = default_note is not None
        if default_note:
            # Warum sie hier fehlt -- und ob man sie hier freigeben kann
            grund = QLabel(default_note)
            grund.setTextFormat(Qt.TextFormat.PlainText)
            grund.setWordWrap(True)
            layout.addWidget(grund)

        if installed and new and installed == new:
            hinweis = tr("otherprof.same")
        elif newer:
            hinweis = tr("otherprof.newer")
        else:
            hinweis = ""
        if hinweis:
            zeile = QLabel(hinweis)
            zeile.setWordWrap(True)
            layout.addWidget(zeile)
        warnung = QLabel(tr("otherprof.warning", profiles=", ".join(profiles)))
        warnung.setWordWrap(True)
        layout.addWidget(warnung)

        self._schalter = None
        if can_use_here:
            # Dieselben Schalter wie bei „Auch in Profil nutzen …“
            layout.addWidget(QLabel(tr("otherprof.release_switch" if aus_default
                                       else "otherprof.switches")))
            self._schalter = _Liste()
            self._schalter.setAllColumnsShowFocus(True)
            self._schalter.setHeaderHidden(True)
            self._schalter.setColumnCount(2)
            self._schalter.setRootIsDecorated(False)
            self._schalter.setIndentation(0)
            self._schalter.setUniformRowHeights(True)
            self._schalter.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
            self._schalter.setItemDelegateForColumn(
                0, CheckboxDelegate(self._schalter, show_grip=False))
            kopfzeile = self._schalter.header()
            kopfzeile.setStretchLastSection(True)
            kopfzeile.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
            self._schalter.setColumnWidth(0, _check_col_width(with_grip=False))
            for profil in all_profiles:
                item = QTreeWidgetItem()
                flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
                text = profil
                if profil in profiles:
                    flags &= ~Qt.ItemFlag.ItemIsEnabled   # liegt schon dort
                    text = tr("otherprof.already_there", name=profil)
                elif profil == current:
                    text = tr("otherprof.this_profile", name=profil)
                item.setFlags(flags)
                item.setText(1, text)
                item.setData(1, Qt.ItemDataRole.UserRole, profil)
                item.setCheckState(0, Qt.CheckState.Checked
                                   if profil in profiles or profil == current
                                   else Qt.CheckState.Unchecked)
                self._schalter.addTopLevelItem(item)
            self._schalter.itemChanged.connect(self._schalter_geaendert)
            layout.addWidget(self._schalter)

        knoepfe = QVBoxLayout()
        self._knoepfe: dict[str, QPushButton] = {}
        if can_use_here and aus_default:
            self._knopf(knoepfe, USE, tr("otherprof.release"))
            self._knopf(knoepfe, REPLACE_USE, tr("otherprof.replace_release"))
            self._knopf(knoepfe, MERGE_USE, tr("otherprof.merge_release"))
        elif can_use_here:
            self._knopf(knoepfe, USE, tr("otherprof.use"))
            self._knopf(knoepfe, REPLACE_USE, tr("otherprof.replace_use"))
            self._knopf(knoepfe, MERGE_USE, tr("otherprof.merge_use"))
        else:
            self._knopf(knoepfe, REPLACE, tr("otherprof.replace"))
            self._knopf(knoepfe, MERGE, tr("otherprof.merge"))
        self._knopf(knoepfe, RENAME, tr("otherprof.rename"))
        layout.addLayout(knoepfe)

        unten = QHBoxLayout()
        unten.addStretch(1)
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.clicked.connect(lambda _checked=False: self.reject())
        unten.addWidget(abbrechen)
        layout.addLayout(unten)

        if can_use_here:
            empfohlen = REPLACE_USE if newer else USE
        else:
            empfohlen = REPLACE if newer else RENAME
        self._knoepfe[empfohlen].setDefault(True)
        self._knoepfe[empfohlen].setFocus()
        self._schalter_geaendert()

    def _schalter_geaendert(self, item=None, spalte: int = 0) -> None:
        if item is not None and spalte == 0 and not item.flags() & Qt.ItemFlag.ItemIsEnabled:
            self._schalter.blockSignals(True)
            item.setCheckState(0, Qt.CheckState.Checked)   # liegt schon dort: bleibt an
            self._schalter.blockSignals(False)
        if USE in self._knoepfe:
            # Ohne neues Profil gaebe es nichts zu tun
            self._knoepfe[USE].setEnabled(bool(self.chosen()))

    def chosen(self) -> set[str]:
        """Profile, in denen die Mod neu dazukommen soll."""
        if self._schalter is None:
            return set()
        ergebnis = set()
        for i in range(self._schalter.topLevelItemCount()):
            item = self._schalter.topLevelItem(i)
            if (item.flags() & Qt.ItemFlag.ItemIsEnabled
                    and item.checkState(0) == Qt.CheckState.Checked):
                ergebnis.add(item.data(1, Qt.ItemDataRole.UserRole))
        return ergebnis

    def _knopf(self, layout: QVBoxLayout, wahl: str, text: str) -> None:
        knopf = QPushButton(text)
        knopf.clicked.connect(lambda _checked=False, w=wahl: self._waehlen(w))
        layout.addWidget(knopf)
        self._knoepfe[wahl] = knopf

    def _waehlen(self, wahl: str) -> None:
        self._wahl = wahl
        self.accept()

    def choice(self) -> str:
        """Gewaehlte Aktion; leer bei Abbrechen."""
        return self._wahl
