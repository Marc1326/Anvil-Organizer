"""Fenster „Default für neues Profil“: was ein Profil beim ersten Koppeln aus Default bekommt."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from anvil.core import subseparators
from anvil.core.translator import tr

_ROLE_NAME = Qt.ItemDataRole.UserRole


class DefaultIntroDialog(QDialog):
    """*templates*: [(Anzeige, Namen, die dort aus Default kommen)], der erste ist vorgewählt.
    *labels*: Ordnername -> Anzeigename. *off_in_default*: dort aus, kommt also ohnehin nicht."""

    def __init__(self, parent, profile: str, order: list[str], labels: dict[str, str],
                 templates: list[tuple[str, set[str]]], off_in_default: set[str]):
        super().__init__(parent)
        self.setWindowTitle(tr("default_intro.title"))
        self.setMinimumSize(560, 520)
        self._order = order
        self._templates = templates
        self._leaves: list[QTreeWidgetItem] = []
        self._separators: list[QTreeWidgetItem] = []

        layout = QVBoxLayout(self)
        head = QLabel(tr("default_intro.header", profile=profile))
        head.setWordWrap(True)
        layout.addWidget(head)

        row = QHBoxLayout()
        row.addWidget(QLabel(tr("default_intro.template")))
        self._combo = QComboBox()
        for label, _on in templates:
            self._combo.addItem(label)
        row.addWidget(self._combo, 1)
        layout.addLayout(row)

        hint = QLabel(tr("default_intro.hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._tree = QTreeWidget()
        self._tree.setHeaderHidden(True)
        self._tree.setUniformRowHeights(True)
        for sep, entries in subseparators.tree(order):
            parent_item = self._tree.invisibleRootItem()
            if sep:
                parent_item = self._node(self._tree.invisibleRootItem(), sep, labels)
                self._separators.append(parent_item)
            for name, kids in entries:
                if subseparators.is_subseparator(name):
                    if kids and all(k in off_in_default for k in kids):
                        continue  # alles darunter aus: sein Schalter täte nichts
                    sub = self._node(parent_item, name, labels)
                    self._separators.append(sub)
                    for kid in kids:
                        self._leaf(sub, kid, labels, kid in off_in_default)
                    if not sub.childCount():
                        self._leaves.append(sub)
                else:
                    self._leaf(parent_item, name, labels, name in off_in_default)
            if sep and not parent_item.childCount():
                self._leaves.append(parent_item)
        layout.addWidget(self._tree, 1)

        buttons = QHBoxLayout()
        buttons.addStretch()
        ok = QPushButton(tr("default_intro.apply"))
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        cancel = QPushButton(tr("button.cancel"))
        cancel.clicked.connect(lambda _checked=False: self.reject())
        buttons.addWidget(ok)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

        self._combo.currentIndexChanged.connect(self._apply_template)
        self._apply_template(0)
        self._start = self._state()

    def _state(self) -> list:
        return [item.checkState(0) for item in self._leaves]

    def unchanged(self) -> bool:
        """„So wie jetzt“ (erste Vorlage) und nichts angefasst."""
        return self._combo.currentIndex() == 0 and self._state() == self._start

    def _node(self, parent, name: str, labels: dict[str, str]) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent)
        item.setText(0, labels.get(name, name))
        item.setData(0, _ROLE_NAME, name)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
        item.setCheckState(0, Qt.CheckState.Unchecked)
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        return item

    def _leaf(self, parent, name: str, labels: dict[str, str], off: bool) -> None:
        if off:
            # In Default aus: kommt in kein Profil, hier nichts zu wählen. Ein
            # Eintrag ohne Schalter nähme dem Trenner darüber seinen Schalter.
            return
        item = QTreeWidgetItem(parent)
        item.setData(0, _ROLE_NAME, name)
        item.setText(0, labels.get(name, name))
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(0, Qt.CheckState.Unchecked)
        self._leaves.append(item)

    def _apply_template(self, index: int) -> None:
        on = self._templates[index][1] if 0 <= index < len(self._templates) else set()
        for item in self._leaves:
            name = item.data(0, _ROLE_NAME)
            item.setCheckState(0, Qt.CheckState.Checked if name in on else Qt.CheckState.Unchecked)

    def chosen(self) -> set[str]:
        """Namen, die an sind -- Mods, leere Trenner/Unter-Trenner, deren Schalter an ist."""
        out = {item.data(0, _ROLE_NAME) for item in self._leaves
               if item.checkState(0) == Qt.CheckState.Checked}
        for item in self._separators:
            if item.checkState(0) != Qt.CheckState.Unchecked:
                out.add(item.data(0, _ROLE_NAME))
        return out
