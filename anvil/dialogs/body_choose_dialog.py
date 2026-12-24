"""Bei welchen Körpern stehen die gewählten Mods in der Liste?"""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTreeWidgetItem, QVBoxLayout,
)

from anvil.core.translator import tr
from anvil.dialogs.share_profiles_dialog import _Liste
from anvil.styles.dark_theme import theme_color, theme_radius
from anvil.widgets.mod_list import CheckboxDelegate, _check_col_width

_BODY = Qt.ItemDataRole.UserRole + 1      # in Spalte 1: Spalte 0 liest der Schalter
_MAX_ROWS = 14                            # so viele Körper ohne Scrollen
_NAMES = 4
_ON, _OFF, _PART = (Qt.CheckState.Checked, Qt.CheckState.Unchecked,
                    Qt.CheckState.PartiallyChecked)


class _Switch(CheckboxDelegate):
    """Der Schalter der Mod-Liste, dazu „teilweise“: Knopf in der Mitte."""

    def _paint_switch(self, painter, option, enabled: bool) -> None:
        if option.checkState != _PART:
            super()._paint_switch(painter, option, enabled)
            return
        rect = option.rect
        cy = rect.y() + rect.height() // 2
        track = QRect(rect.x() + 8, cy - self._TRACK_H // 2, self._TRACK_W, self._TRACK_H)
        r = theme_radius(self._TRACK_H / 2)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QColor(theme_color("accent", "#4CAF50")))
        painter.drawRoundedRect(track.adjusted(0, 0, -1, -1), r, r)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(theme_color("accent", "#4CAF50"))))
        painter.drawRect(QRect(track.center().x() - 5, cy - 2, 11, 4))


class BodyChooseDialog(QDialog):
    """*mods*: Anzeigenamen der gewählten Mods. *bodies*: [(Körper-Mod, kurz, lang)].
    *counts*: wie viele der Mods schon bei dem Körper stehen. *active*: der offene Körper.

    Stehen erst einige dort, ist der Schalter „teilweise“ und ändert nichts,
    solange man ihn nicht anfasst."""

    def __init__(self, parent, mods: list[str], bodies: list[tuple[str, str, str]],
                 counts: dict[str, int], active: str = ""):
        super().__init__(parent)
        self.setObjectName("bodyChooseDialog")
        self.setWindowTitle(tr("body_lists.choose_title"))
        self.setMinimumWidth(640)
        self._total = len(mods)
        self._counts = counts

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        kopf = QLabel(mods[0] if len(mods) == 1 else tr("body_lists.choose_count", count=len(mods)))
        kopf.setObjectName("bodyChooseTitle")
        kopf.setTextFormat(Qt.TextFormat.PlainText)
        kopf.setWordWrap(True)
        layout.addWidget(kopf)
        if len(mods) > 1:
            namen = ", ".join(mods[:_NAMES])
            if len(mods) > _NAMES:
                namen += " " + tr("body_lists.choose_more", count=len(mods) - _NAMES)
            liste = QLabel(namen)
            liste.setObjectName("bodyChooseHint")
            liste.setTextFormat(Qt.TextFormat.PlainText)
            liste.setWordWrap(True)
            liste.setToolTip("\n".join(mods))
            layout.addWidget(liste)
        frage = QLabel(tr("body_lists.choose_text"))
        frage.setWordWrap(True)
        layout.addWidget(frage)

        schnell = QHBoxLayout()
        schnell.setSpacing(8)
        self.quick: dict[str, QPushButton] = {}
        kurz = {b: k for b, k, _l in bodies}
        wahl = [("all", tr("body_lists.choose_all"), set(kurz)),
                ("none", tr("body_lists.choose_none"), set())]
        if active in kurz:
            wahl.append(("only", tr("body_lists.choose_only", body=kurz[active]), {active}))
        for key, text, an in wahl:
            knopf = QPushButton(text.replace("&", "&&"))
            knopf.setAutoDefault(False)
            knopf.clicked.connect(lambda _c=False, a=an: self._set(a))
            schnell.addWidget(knopf)
            self.quick[key] = knopf
        schnell.addStretch()
        layout.addLayout(schnell)

        self.table = _Liste()
        self.table.setAllColumnsShowFocus(True)
        self.table.setHeaderHidden(True)
        self.table.setColumnCount(4)
        self.table.setRootIsDecorated(False)
        self.table.setIndentation(0)
        self.table.setUniformRowHeights(True)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setItemDelegateForColumn(0, _Switch(self.table, show_grip=False))
        spalten = self.table.header()
        spalten.setStretchLastSection(False)
        spalten.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        spalten.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        spalten.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        spalten.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setColumnWidth(0, _check_col_width(with_grip=False))
        grau = QBrush(QColor(theme_color("txt3", "#8a8a8a")))
        for body, kurzname, lang in bodies:
            item = QTreeWidgetItem(["", kurzname, lang if lang != kurzname else "", ""])
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(1, _BODY, body)
            schrift = self.table.font()
            schrift.setBold(True)
            item.setFont(1, schrift)
            item.setForeground(2, grau)
            item.setToolTip(2, lang)
            item.setTextAlignment(3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            zahl = counts.get(body, 0)
            item.setCheckState(0, _ON if zahl >= self._total else _PART if zahl else _OFF)
            self._show_count(item)
            self.table.addTopLevelItem(item)
        self.table.itemChanged.connect(lambda item, spalte: spalte == 0 and self._show_count(item))
        layout.addWidget(self.table)

        unten = QHBoxLayout()
        unten.addStretch()
        speichern = QPushButton(tr("body_lists.choose_save"))
        speichern.setDefault(True)
        speichern.clicked.connect(lambda _c=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.clicked.connect(lambda _c=False: self.reject())
        unten.addWidget(speichern)
        unten.addWidget(abbrechen)
        layout.addLayout(unten)
        self._fit()

    def _fit(self) -> None:
        """Alle Körper zeigen, ohne zu scrollen, und nichts zusammendrücken."""
        self.table.ensurePolished()
        for knopf in self.quick.values():
            knopf.ensurePolished()
            knopf.setMinimumHeight(knopf.sizeHint().height())
        zeilen = min(self.table.topLevelItemCount(), _MAX_ROWS)
        hoehe = max(self.table.sizeHintForRow(0), 20)
        self.table.setMinimumHeight(zeilen * hoehe + 2 * self.table.frameWidth() + 4)
        self.adjustSize()

    def _show_count(self, item) -> None:
        stand = item.checkState(0)
        if stand == _PART:
            text = tr("body_lists.choose_part", count=self._counts.get(item.data(1, _BODY), 0),
                      total=self._total)
        elif self._total == 1:
            text = ""
        else:
            text = tr("body_lists.choose_part_all" if stand == _ON else "body_lists.choose_part_none")
        item.setText(3, text)
        item.setForeground(3, QBrush(QColor(theme_color(
            "accent" if stand != _OFF else "txt3", "#8a8a8a"))))

    def _set(self, bodies: set[str]) -> None:
        for i in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(i)
            item.setCheckState(0, _ON if item.data(1, _BODY) in bodies else _OFF)

    def auswahl(self) -> dict[str, Qt.CheckState]:
        """Stand je Körper; „teilweise“ heißt: nicht angefasst, nichts ändern."""
        zeilen = [self.table.topLevelItem(i) for i in range(self.table.topLevelItemCount())]
        return {z.data(1, _BODY): z.checkState(0) for z in zeilen}
