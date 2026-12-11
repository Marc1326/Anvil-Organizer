"""Seite Mods: jede Mod mit dem, was die Auswertung ueber sie weiss."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QButtonGroup, QHeaderView, QLineEdit, QPushButton, QTreeWidget, QTreeWidgetItem

from anvil.core.crash.analysis import (
    FLAG_CRACK, FLAG_NEW, FLAG_NOT_ARRIVED, FLAG_PARTLY, FLAG_PLUGIN, FLAG_RULED_OUT, FLAG_SPAM, FLAG_SUSPECT,
)
from anvil.core.crash.model import Result
from anvil.core.translator import tr
from anvil.dialogs._crash_help_window.widgets import Page, hbox_widget, label, when
from anvil.styles.dark_theme import theme_color

_FLAG_ROLE = {FLAG_SUSPECT: "bad", FLAG_CRACK: "warn", FLAG_NOT_ARRIVED: "warn", FLAG_PARTLY: "warn", FLAG_PLUGIN: "warn",
              FLAG_SPAM: "warn", FLAG_NEW: "accent", FLAG_RULED_OUT: "txt3"}
_FILTERS = ("all", "enabled", "disabled", "flagged", "ruled_out")


class ModsPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(tr("crash.page.mods"), tr("crash.mods.title", count=0), parent)
        self._ctx = ctx
        self._result: Result | None = None
        self._rows: list[dict] = []
        self._filter = "flagged"
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("crash.mods.search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self._fill())
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        buttons = []
        for key in _FILTERS:
            btn = QPushButton(tr(f"crash.mods.filter_{key}"))
            btn.setObjectName("crashChip")
            btn.setCheckable(True)
            btn.setChecked(key == self._filter)
            btn.clicked.connect(lambda _c=False, k=key: self._set_filter(k))
            self._group.addButton(btn)
            buttons.append(btn)
        self._count = label("", "crashMuted")
        self.outer.insertWidget(2, hbox_widget(self.search, *buttons, self._count))
        self.tree = QTreeWidget()
        self.tree.setObjectName("crashTable")
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels([tr("crash.mods.col_mod"), tr("crash.mods.col_version"),
                                   tr("crash.mods.col_status"), tr("crash.mods.col_installed"),
                                   tr("crash.mods.col_flags")])
        hdr = self.tree.header()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.tree.itemDoubleClicked.connect(
            lambda item, _c: self._ctx.provider.show_mod(item.data(0, Qt.ItemDataRole.UserRole)))
        self.tree.setMinimumHeight(420)
        self.outer.insertWidget(3, self.tree, 1)
        self.outer.insertWidget(4, label(tr("crash.mods.hint"), "crashMuted", wrap=True))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Erst jetzt hat das Feld die Schrift aus dem Design: Platz fuer den
        # ganzen Hinweistext plus Loeschknopf
        fm = self.search.fontMetrics()
        self.search.setMinimumWidth(fm.horizontalAdvance(self.search.placeholderText()) + 48)

    def _set_filter(self, key: str) -> None:
        self._filter = key
        self._fill()

    def show_result(self, result: Result | None, rows: list[dict]) -> None:
        self._result = result
        self._rows = rows
        self.set_title(tr("crash.mods.title", count=len(rows)))
        self._fill()

    def _fill(self) -> None:
        flags_all = self._result.mod_flags if self._result else {}
        needle = self.search.text().strip().lower()
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        shown = 0
        for r in self._rows:
            flags = flags_all.get(r["name"], set())
            on = r["enabled"] or r["shared"]
            if self._filter == "enabled" and not on:
                continue
            if self._filter == "disabled" and on:
                continue
            if self._filter == "flagged" and not (flags - {FLAG_RULED_OUT}):
                continue
            if self._filter == "ruled_out" and FLAG_RULED_OUT not in flags:
                continue
            flag_text = ", ".join(tr(f"crash.flag.{f}") for f in sorted(flags))
            if needle and needle not in r["label"].lower() and needle not in flag_text.lower():
                continue
            status = tr("crash.mods.on") if on else tr("crash.mods.off")
            item = QTreeWidgetItem([r["label"], r["version"], status,
                                    when(r["install_ts"]) if r["install_ts"] else "", flag_text])
            item.setData(0, Qt.ItemDataRole.UserRole, r["name"])
            item.setForeground(2, QColor(theme_color("ok" if on else "txt3", "#888888")))
            if flags:
                order = (FLAG_SUSPECT, FLAG_CRACK, FLAG_NOT_ARRIVED, FLAG_PARTLY, FLAG_PLUGIN, FLAG_SPAM,
                         FLAG_NEW, FLAG_RULED_OUT)
                worst = next((f for f in order if f in flags), "")
                item.setForeground(4, QColor(theme_color(_FLAG_ROLE.get(worst, "txt2"), "#888888")))
            self.tree.addTopLevelItem(item)
            shown += 1
        self.tree.setSortingEnabled(True)
        self._count.setText(tr("crash.mods.count", shown=shown, total=len(self._rows)))
