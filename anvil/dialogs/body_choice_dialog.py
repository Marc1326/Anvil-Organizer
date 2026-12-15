"""Fenster „Körper wählen“: welche Körper-Mod im Profil an ist."""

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
from anvil.widgets._mod_list.common import _check_col_width
from anvil.widgets._mod_list.wardrobe import _SwitchDelegate

# In Spalte 1: Spalte 0 liest der Schalter
_ROLE_MOD = Qt.ItemDataRole.UserRole + 101


def switch_tree(parent, indented: bool = False) -> QTreeWidget:
    """Liste mit Schiebeschaltern in Spalte 0 (wie in der Mod-Liste), Text in
    Spalte 1. *indented*: mit Gruppen-Köpfen (Zeilen eingerückt)."""
    tree = QTreeWidget(parent)
    tree.setHeaderHidden(True)
    tree.setColumnCount(2)
    tree.setRootIsDecorated(False)
    tree.setUniformRowHeights(True)
    tree.setAllColumnsShowFocus(True)
    tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    tree.setItemDelegateForColumn(0, _SwitchDelegate(tree, show_grip=False))
    spalten = tree.header()
    spalten.setStretchLastSection(True)
    spalten.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
    tree.setColumnWidth(0, _check_col_width(with_grip=False)
                        + (tree.indentation() if indented else 0))
    return tree


class BodyChoiceDialog(QDialog):
    """*bodies*: [(Mod, Anzeige)], *current*: die eingeschaltete. Es ist
    immer genau eine an."""

    def __init__(self, parent, profile: str, bodies: list[tuple[str, str]],
                 current: str):
        super().__init__(parent)
        self.setWindowTitle(tr("body_choice.title"))
        self.setMinimumWidth(560)
        self._filling = False

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("body_choice.header", profile=profile))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)
        erklaerung = QLabel(tr("body_choice.explanation"))
        erklaerung.setWordWrap(True)
        layout.addWidget(erklaerung)

        self.tree = switch_tree(self, indented=True)

        self._add_group(tr("body_choice.bodies"),
                        [(m, label, m == current) for m, label in bodies])
        self.tree.expandAll()
        self.tree.itemChanged.connect(self._on_changed)
        layout.addWidget(self.tree, 1)

        hinweis = QLabel(tr("body_choice.clothing_note"))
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

    # ── Aufbau ───────────────────────────────────────────────────────

    def _add_group(self, title: str, rows) -> None:
        kopf = QTreeWidgetItem([title, ""])
        schrift = kopf.font(0)
        schrift.setBold(True)
        kopf.setFont(0, schrift)
        kopf.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.tree.addTopLevelItem(kopf)
        kopf.setFirstColumnSpanned(True)
        self._filling = True
        for mod, label, an in rows:
            item = QTreeWidgetItem(["", label])
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(1, _ROLE_MOD, mod)
            item.setToolTip(1, mod)
            item.setCheckState(0, Qt.CheckState.Checked if an else Qt.CheckState.Unchecked)
            kopf.addChild(item)
        self._filling = False

    def _items(self):
        for i in range(self.tree.topLevelItemCount()):
            kopf = self.tree.topLevelItem(i)
            for j in range(kopf.childCount()):
                yield kopf.child(j)

    # ── Schalten ─────────────────────────────────────────────────────

    def _on_changed(self, item, column: int) -> None:
        if self._filling or column != 0 or item.data(1, _ROLE_MOD) is None:
            return
        self._filling = True
        if item.checkState(0) != Qt.CheckState.Checked:
            # Ein Körper ist immer an
            item.setCheckState(0, Qt.CheckState.Checked)
        else:
            for anderes in self._items():
                if anderes is not item:
                    anderes.setCheckState(0, Qt.CheckState.Unchecked)
        self._filling = False

    def chosen(self) -> str:
        return next((i.data(1, _ROLE_MOD) for i in self._items()
                     if i.checkState(0) == Qt.CheckState.Checked), "")
