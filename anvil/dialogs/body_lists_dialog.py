"""Körper-Listen einrichten: Vorschlag je Körper, einzelne Mods abwählbar."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from anvil.core.translator import tr

_NAME = Qt.ItemDataRole.UserRole + 1


class BodyListsDialog(QDialog):
    """*lists*: {Körper-Mod: Vorschlag in Reihenfolge}. *label*: Name -> Anzeige."""

    def __init__(self, parent, lists: dict[str, list[str]], label):
        super().__init__(parent)
        self.setWindowTitle(tr("body_lists.setup_title"))
        self.setMinimumSize(620, 520)
        self._lists = lists

        layout = QVBoxLayout(self)
        text = QLabel(tr("body_lists.setup_text"))
        text.setWordWrap(True)
        layout.addWidget(text)

        self._tree = QTreeWidget()
        self._tree.setHeaderHidden(True)
        for body, names in lists.items():
            kopf = QTreeWidgetItem([label(body)])
            kopf.setData(0, _NAME, body)
            kopf.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self._tree.addTopLevelItem(kopf)
            for n in names:
                if n == body:
                    continue
                item = QTreeWidgetItem([label(n)])
                item.setData(0, _NAME, n)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked)
                kopf.addChild(item)
            if not kopf.childCount():
                leer = QTreeWidgetItem([tr("body_lists.setup_empty")])
                leer.setFlags(Qt.ItemFlag.NoItemFlags)
                kopf.addChild(leer)
        self._tree.expandAll()
        layout.addWidget(self._tree)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        ok = QPushButton(tr("body_lists.setup_apply"))
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        spaeter = QPushButton(tr("body_lists.setup_later"))
        spaeter.clicked.connect(lambda _checked=False: self.reject())
        knoepfe.addWidget(ok)
        knoepfe.addWidget(spaeter)
        layout.addLayout(knoepfe)

    def chosen(self) -> dict[str, list[str]]:
        out = {}
        for i in range(self._tree.topLevelItemCount()):
            kopf = self._tree.topLevelItem(i)
            body = kopf.data(0, _NAME)
            aus = {kopf.child(k).data(0, _NAME) for k in range(kopf.childCount())
                   if kopf.child(k).checkState(0) != Qt.CheckState.Checked}
            out[body] = [n for n in self._lists[body] if n not in aus]
        return out
