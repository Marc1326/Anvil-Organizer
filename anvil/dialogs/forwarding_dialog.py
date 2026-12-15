"""Fenster „Wohin weitergeleitet?“: je Mod die Profile, in die sie geht."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHeaderView, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from anvil.core.translator import tr


class ForwardingDialog(QDialog):
    def __init__(self, parent, title: str, rows: list[tuple[str, list[str]]]):
        super().__init__(parent)
        self.setObjectName("forwardingDialog")
        self.setWindowTitle(tr("search.forward_title"))
        self.setMinimumSize(560, 320)
        lay = QVBoxLayout(self)
        kopf = QLabel(title, self)
        kopf.setObjectName("forwardingTitle")
        kopf.setWordWrap(True)
        lay.addWidget(kopf)
        self.table = QTableWidget(len(rows), 2, self)
        self.table.setObjectName("forwardingTable")
        self.table.setHorizontalHeaderLabels(
            [tr("search.forward_mod"), tr("search.forward_profiles")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        kopfzeile = self.table.horizontalHeader()
        kopfzeile.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        kopfzeile.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for nr, (name, profile) in enumerate(rows):
            self.table.setItem(nr, 0, QTableWidgetItem(name))
            ziel = ", ".join(profile) if profile else tr("search.forward_none")
            self.table.setItem(nr, 1, QTableWidgetItem(ziel))
        lay.addWidget(self.table, 1)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        knoepfe.rejected.connect(self.reject)
        knoepfe.button(QDialogButtonBox.StandardButton.Close).setText(tr("button.close"))
        lay.addWidget(knoepfe)
