"""Seiten Gesundheit und Voraussetzungen: was dauerhaft auffaellt."""

from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QWidget

from anvil.core.crash.model import Result
from anvil.core.translator import tr
from anvil.dialogs._crash_help_window.widgets import Card, Page, badge, hbox_widget, label, link_button, t

_LEVEL = {"high": "bad", "medium": "warn", "low": "", "info": "info"}
_STATUS = {"ok": "ok", "warn": "warn", "bad": "bad", "info": "info"}


class HealthPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(tr("crash.page.health_section"), tr("crash.health.title", count=0), parent)
        self._ctx = ctx

    def show_result(self, result: Result | None) -> None:
        self.clear()
        items = result.health if result else []
        self.set_title(tr("crash.health.title", count=len(items)))
        if not items:
            self.content.addWidget(label(tr("crash.health.empty"), "crashMuted", wrap=True))
            return
        for f in items:
            card = Card("", _LEVEL.get(f.level, ""))
            head = [badge(tr(f"crash.level.{f.level}"), _LEVEL.get(f.level, "")),
                    label(t(f.title), "crashStrong", wrap=True)]
            card.add(hbox_widget(*head))
            card.add(label(t(f.body), "crashMuted", wrap=True, selectable=True))
            buttons = []
            known = not f.mod or self._ctx.has_mod(f.mod)
            if f.mod and known:
                buttons.append(link_button(tr("crash.target.show_mod"),
                                           lambda m=f.mod: self._ctx.provider.show_mod(m)))
            # eine Mod, die nicht in der Liste steht, findet man auch auf der Mods-Seite nicht
            if f.target and (known or f.target != "mods"):
                buttons.append(link_button(tr(f"crash.target.{f.target.split(':')[0]}"),
                                           lambda tg=f.target: self._ctx.go(tg)))
            for act in f.actions:
                kind, _sep, arg = act.partition(":")
                # Schalten geht nur mit Mods, die in der offenen Liste stehen und dort schaltbar sind
                if kind in ("off", "on") and not self._ctx.can_switch(arg, kind == "on"):
                    continue
                text = tr(f"crash.target.{kind}", mod=arg) if kind in ("off", "on") else tr(f"crash.target.{kind}")
                buttons.append(link_button(text, lambda a=act: self._ctx.go(a)))
            if buttons:
                card.add(hbox_widget(*buttons))
            self.content.addWidget(card)


class RequirementsPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(tr("crash.page.requirements"), tr("crash.req.title"), parent)
        self._ctx = ctx

    def show_result(self, result: Result | None) -> None:
        self.clear()
        if result is None:
            return
        card = Card()
        box = QWidget()
        box.setObjectName("crashRow")
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        for i, req in enumerate(result.requirements):
            name = tr("crash.req.game_name") if req.name == "game" else req.name
            grid.addWidget(label(name, "crashStrong"), i, 0)
            grid.addWidget(badge(tr(f"crash.status.{req.status}"), _STATUS.get(req.status, "")), i, 1)
            grid.addWidget(label(t(req.detail), "crashMuted", wrap=True), i, 2)
        grid.setColumnStretch(2, 1)
        card.add(box)
        self.content.addWidget(card)
        self.content.addWidget(label(tr("crash.req.hint"), "crashMuted", wrap=True))
