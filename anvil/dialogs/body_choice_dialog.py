"""Fenster „Körper wählen“: welche Körper-Mod im Profil an ist, und welche
Mods am Körper (Haut, Tattoos …) dazu an sind."""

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
_ROLE_GROUP = Qt.ItemDataRole.UserRole + 102
_BODIES = "bodies"
_SINGLE = "single"


class BodyChoiceDialog(QDialog):
    """*bodies*: [(Mod, Anzeige)]. *groups*: Gruppen von (Mod, Anzeige), in
    einer Gruppe höchstens einer an; eine Gruppe mit einer Mod schaltet frei.
    *states*: {Körper-Mod: {Mod: an}} -- so stehen die Schalter, wenn dieser
    Körper gewählt ist."""

    def __init__(self, parent, profile: str, bodies: list[tuple[str, str]],
                 current: str, groups: list[list[tuple[str, str]]],
                 states: dict[str, dict[str, bool]],
                 clashes: dict[str, set[str]] | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("body_choice.title"))
        self.setMinimumWidth(560)
        self._states = {k: dict(v) for k, v in states.items()}
        self._clashes = clashes
        self._body = current
        self._filling = False

        layout = QVBoxLayout(self)
        kopf = QLabel(tr("body_choice.header", profile=profile))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)
        erklaerung = QLabel(tr("body_choice.explanation"))
        erklaerung.setWordWrap(True)
        layout.addWidget(erklaerung)

        self.tree = QTreeWidget(self)
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setAllColumnsShowFocus(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tree.setItemDelegateForColumn(0, _SwitchDelegate(self.tree, show_grip=False))
        spalten = self.tree.header()
        spalten.setStretchLastSection(True)
        spalten.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(0, _check_col_width(with_grip=False) + self.tree.indentation())

        self._add_group(tr("body_choice.bodies"), _BODIES,
                        [(m, label, m == current) for m, label in bodies])
        einzeln = []
        nummer = 0
        for i, gruppe in enumerate(groups):
            if len(gruppe) == 1:
                einzeln.extend(gruppe)
                continue
            nummer += 1
            self._add_group(tr("body_choice.group", number=nummer), f"g{i}",
                            [(m, label, False) for m, label in gruppe])
        if einzeln:
            self._add_group(tr("body_choice.single"), _SINGLE,
                            [(m, label, False) for m, label in einzeln])
        if not groups:
            leer = QTreeWidgetItem(["", tr("body_choice.no_related")])
            leer.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.tree.addTopLevelItem(leer)
        self.tree.expandAll()
        self._load_states(current)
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

    def _add_group(self, title: str, key: str, rows) -> None:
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
            item.setData(1, _ROLE_GROUP, key)
            item.setToolTip(1, mod)
            item.setCheckState(0, Qt.CheckState.Checked if an else Qt.CheckState.Unchecked)
            kopf.addChild(item)
        self._filling = False

    def _items(self):
        for i in range(self.tree.topLevelItemCount()):
            kopf = self.tree.topLevelItem(i)
            for j in range(kopf.childCount()):
                yield kopf.child(j)

    def _load_states(self, body: str) -> None:
        """Schalter so, wie sie für *body* zuletzt standen."""
        stand = self._states.get(body, {})
        self._filling = True
        for item in self._items():
            if item.data(1, _ROLE_GROUP) == _BODIES:
                continue
            an = stand.get(item.data(1, _ROLE_MOD), False)
            item.setCheckState(0, Qt.CheckState.Checked if an else Qt.CheckState.Unchecked)
        self._filling = False

    # ── Schalten ─────────────────────────────────────────────────────

    def _on_changed(self, item, column: int) -> None:
        if self._filling or column != 0 or item.data(1, _ROLE_MOD) is None:
            return
        gruppe = item.data(1, _ROLE_GROUP)
        an = item.checkState(0) == Qt.CheckState.Checked
        self._filling = True
        if gruppe == _BODIES and not an:
            # Ein Körper ist immer an
            item.setCheckState(0, Qt.CheckState.Checked)
            self._filling = False
            return
        mod = item.data(1, _ROLE_MOD)
        if an and gruppe != _SINGLE:
            for anderes in self._items():
                if anderes is item or anderes.data(1, _ROLE_GROUP) != gruppe:
                    continue
                # Aus geht nur, was sich wirklich eine Datei mit ihr teilt
                if (gruppe == _BODIES or self._clashes is None
                        or anderes.data(1, _ROLE_MOD) in self._clashes.get(mod, ())):
                    anderes.setCheckState(0, Qt.CheckState.Unchecked)
        self._filling = False
        if gruppe == _BODIES:
            # Was für den bisherigen Körper eingestellt war, bleibt gemerkt
            self._states[self._body] = self.wanted()
            self._body = mod
            self._load_states(mod)

    def chosen(self) -> str:
        return next((i.data(1, _ROLE_MOD) for i in self._items()
                     if i.data(1, _ROLE_GROUP) == _BODIES
                     and i.checkState(0) == Qt.CheckState.Checked), "")

    def wanted(self) -> dict[str, bool]:
        """{Mod: an} für die Mods am Körper."""
        return {i.data(1, _ROLE_MOD): i.checkState(0) == Qt.CheckState.Checked
                for i in self._items() if i.data(1, _ROLE_GROUP) != _BODIES}
