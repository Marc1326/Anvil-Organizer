"""Seite Reihenfolge: Mods in falscher Reihenfolge, zu viele Mods für dasselbe, Mods die sich stören, Hinweise."""

from __future__ import annotations

from PySide6.QtWidgets import QButtonGroup, QMessageBox, QPushButton

from anvil.core.crash import overlap
from anvil.core.crash.model import OrderFinding, Result
from anvil.core.translator import tr
from anvil.dialogs._crash_help_window.widgets import Card, Page, badge, hbox_widget, label, link_button, t

_LEVEL = {"high": "bad", "medium": "warn", "low": "", "info": "info"}
_GROUP_LEVEL = {"order": "warn", "too_many": "bad", "same_job": "warn", "hint": "info"}
_FILTERS = ("all", "order", "too_many", "same_job", "hint")
_SPLIT_TEST = overlap.PAIR_KINDS
_PER_ROW = 4


class OrderPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(tr("crash.page.order"), tr("crash.order.title", count=0), parent)
        self._ctx = ctx
        self._found: list[OrderFinding] = []
        self._filter = "all"
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        chips = []
        for key in _FILTERS:
            btn = QPushButton(tr(f"crash.order.filter_{key}"))
            btn.setObjectName("crashChip")
            btn.setCheckable(True)
            btn.setChecked(key == self._filter)
            btn.clicked.connect(lambda _c=False, k=key: self._set_filter(k))
            self._group.addButton(btn)
            chips.append(btn)
        self.sort_all = QPushButton(tr("crash.order.sort_all", count=0))
        self.sort_all.setObjectName("crashPrimary")
        self.sort_all.clicked.connect(lambda _c=False: self._sort_all())
        self.outer.insertWidget(2, label(tr("crash.order.intro"), "crashMuted", wrap=True))
        self.outer.insertWidget(3, hbox_widget(*chips))
        self.outer.insertWidget(4, hbox_widget(self.sort_all))
        self._running = label(tr("crash.order.game_running"), "crashWarn", wrap=True)
        self.outer.insertWidget(5, self._running)
        self._running.hide()

    def _set_filter(self, key: str) -> None:
        self._filter = key
        self._fill()

    def show_result(self, result: Result | None) -> None:
        self._found = list(result.order) if result is not None else []
        strong = sum(1 for f in self._found if f.group != "hint")
        self.set_title(tr("crash.order.title", count=strong))
        self._fill()

    def _moves(self) -> list[tuple[str, str]]:
        return [f.move for f in self._found if f.group == "order" and f.move]

    def _fill(self) -> None:
        self.clear()
        running = self._ctx.provider.game_running()
        self._running.setVisible(running)
        moves = self._moves()
        self.sort_all.setVisible(bool(moves))
        self.sort_all.setEnabled(not running)
        self.sort_all.setText(tr("crash.order.sort_all", count=len(moves)))
        shown = [f for f in self._found if self._filter in ("all", f.group)]
        if not shown:
            self.content.addWidget(label(tr("crash.order.empty"), "crashMuted", wrap=True))
            return
        for f in shown:
            self.content.addWidget(self._card(f, running))

    def _card(self, f: OrderFinding, running: bool) -> Card:
        level = _LEVEL.get(f.level, "")
        card = Card("", level)
        card.add(hbox_widget(badge(tr(f"crash.order.group_{f.group}"), _GROUP_LEVEL.get(f.group, "")),
                             label(tr(f"crash.order.{f.kind}.title"), "crashStrong", wrap=True)))
        if f.group != "hint":
            card.add(label(tr("crash.order.see", what=tr(f"crash.order.area_{f.area}")), "crashStrong", wrap=True))
        card.add(label(tr("crash.order.why", text=t(f.why)), "crashMuted", wrap=True, selectable=True))
        card.add(label(tr("crash.order.fix", text=t(f.fix)), "crashMuted", wrap=True, selectable=True))
        buttons = []
        if f.move:
            mod, above = f.move
            sep = self._ctx.provider.separator_of
            here, there = sep(mod), sep(above)
            if sep(mod, folder=True) != sep(above, folder=True):   # Namen können doppelt sein
                text = (tr("crash.order.separator_change", separator=there) if there
                        else tr("crash.order.separator_leave", separator=here))
                card.add(label(text, "crashMuted", wrap=True))
            btn = link_button(tr("crash.order.sort_one"), lambda mv=f.move: self._ctx.move([mv]))
            btn.setEnabled(not running)
            if running:
                btn.setToolTip(tr("crash.order.game_running"))
            buttons.append(btn)
        for name in f.off:
            if self._ctx.can_switch(name, False):
                btn = link_button(tr("crash.target.off", mod=self._ctx.label_of(name)),
                                  lambda n=name: self._ctx.go(f"off:{n}"))
                btn.setEnabled(not running)
                buttons.append(btn)
        if f.kind in overlap.KINDS:
            buttons += self._overlap_buttons(f, running)
        if f.mods and self._ctx.has_mod(f.mods[0]):
            buttons.append(link_button(tr("crash.target.show_mod"),
                                       lambda m=f.mods[0]: self._ctx.provider.show_mod(m)))
        if f.source:
            buttons.append(link_button(tr("crash.order.source"), lambda u=f.source: self._ctx.open_url(u)))
        # viele Varianten: Knöpfe in Reihen, sonst wird die Seite breiter als das Fenster
        for start in range(0, len(buttons), _PER_ROW):
            card.add(hbox_widget(*buttons[start:start + _PER_ROW]))
        return card

    def _overlap_buttons(self, f: OrderFinding, running: bool) -> list:
        out = []
        if f.kind in _SPLIT_TEST and len(f.mods) >= 2:
            pair = f.mods[:2]
            btn = link_button(tr("crash.order.split_test"), lambda p=pair: self._split_test(p))
            free = all(self._ctx.can_switch(n, False) for n in pair)
            btn.setEnabled(free and not running)
            if running:
                btn.setToolTip(tr("crash.order.game_running"))
            elif not free:
                btn.setToolTip(tr("crash.order.split_test_shared"))
            out.append(btn)
        out.append(link_button(tr("crash.order.accept"), lambda fd=f: self._accept(fd)))
        return out

    def _split_test(self, pair: list[str]) -> None:
        # das Halbieren schaltet die untere Hälfte aus -- bei zwei Mods die untere
        upper, lower = self._ctx.list_order(pair)
        ask = tr("crash.order.split_test_confirm", off=self._ctx.label_of(lower), other=self._ctx.label_of(upper))
        if QMessageBox.question(self, tr("crash.bisect.title"), ask) != QMessageBox.StandardButton.Yes:
            return
        error = self._ctx.provider.bisect_start([], pair)
        if error:
            QMessageBox.warning(self, tr("crash.bisect.title"), error)
        self._ctx.mods_changed()
        if not error:
            self._ctx.go("bisect")

    def _accept(self, f: OrderFinding) -> None:
        for key in overlap.finding_keys(f):
            self._ctx.provider.overlap_accept(key)
        self._found = [x for x in self._found if x is not f]
        strong = sum(1 for x in self._found if x.group != "hint")
        self.set_title(tr("crash.order.title", count=strong))
        self._fill()
        # Zahl in der Seitenleiste und Eintrag in „Gesundheit“ gleich mitziehen
        self._ctx.dismiss(f)

    def _sort_all(self) -> None:
        moves = self._moves()
        if moves:
            self._ctx.move(moves)
