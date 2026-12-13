"""Fenster „Unpassende ausschalten“: Kleidung, die nicht zum Körper passt."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from anvil.core.translator import tr

_ROLE_MOD = Qt.ItemDataRole.UserRole + 101


class UnfittingDialog(QDialog):
    """*rows*: [(Mod, Anzeige)]. Alle angehakt -- was man abhakt, bleibt an."""

    def __init__(self, parent, profile: str, body: str, rows: list[tuple[str, str]]):
        super().__init__(parent)
        self.setWindowTitle(tr("wardrobe.unfitting_title"))
        self.setMinimumSize(520, 420)

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("wardrobe.unfitting_header", profile=profile, body=body,
                         count=len(rows)))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        self.list = QListWidget(self)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        for mod, label in rows:
            item = QListWidgetItem(label)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(_ROLE_MOD, mod)
            item.setToolTip(mod)
            self.list.addItem(item)
        layout.addWidget(self.list, 1)

        hinweis = QLabel(tr("wardrobe.unfitting_note"))
        hinweis.setWordWrap(True)
        layout.addWidget(hinweis)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        self.ok = QPushButton(tr("wardrobe.unfitting_ok"))
        self.ok.setDefault(True)
        self.ok.clicked.connect(lambda _checked=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.clicked.connect(lambda _checked=False: self.reject())
        knoepfe.addWidget(self.ok)
        knoepfe.addWidget(abbrechen)
        layout.addLayout(knoepfe)

    def chosen(self) -> list[str]:
        return [self.list.item(i).data(_ROLE_MOD) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.CheckState.Checked]
