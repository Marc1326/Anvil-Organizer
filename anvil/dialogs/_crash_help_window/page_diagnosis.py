"""Seite Diagnose: ein Absturz, was ihn ausmacht und was zu tun ist."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from anvil.core.crash.model import Result
from anvil.core.translator import tr
from anvil.dialogs._crash_help_window.widgets import (
    LEVEL_OF_KIND, Card, Page, badge, confidence, duration, eyebrow, hbox_widget, label,
    link_button, t, vram_bar, when,
)

_ACTION_LEVEL = {"high": "bad", "medium": "warn", "low": ""}


class DiagnosisPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(tr("crash.page.diagnosis"), "", parent)
        self._ctx = ctx
        self._result: Result | None = None
        self._stamp = ""
        self._picker = QComboBox()
        self._picker.setObjectName("crashPicker")
        self._picker.currentIndexChanged.connect(self._on_pick)
        self.outer.insertWidget(1, hbox_widget(label(tr("crash.diag.pick"), "crashMuted"), self._picker))

    def show_result(self, result: Result | None, stamp: str = "") -> None:
        self._result = result
        crashes = [s for s in (result.sessions if result else []) if s.crashed]
        self._picker.blockSignals(True)
        self._picker.clear()
        for s in reversed(crashes):
            self._picker.addItem(f"{when(s.start)} · {duration(s.duration)}", s.stamp)
        self._picker.blockSignals(False)
        self._picker.setVisible(bool(crashes))
        if not stamp and crashes:
            stamp = crashes[-1].stamp
        self.show_session(stamp)

    def _on_pick(self, index: int) -> None:
        stamp = self._picker.itemData(index)
        if stamp and stamp != self._stamp:
            self.show_session(stamp)

    def show_session(self, stamp: str) -> None:
        self._stamp = stamp
        idx = self._picker.findData(stamp)
        if idx >= 0 and idx != self._picker.currentIndex():
            self._picker.blockSignals(True)
            self._picker.setCurrentIndex(idx)
            self._picker.blockSignals(False)
        self.clear()
        res = self._result
        if res is None:
            self.content.addWidget(label(tr("crash.diag.scanning"), "crashMuted", wrap=True))
            return
        diag = res.diagnoses.get(stamp)
        session = next((s for s in res.sessions if s.stamp == stamp), None)
        if diag is None or session is None:
            text = tr("crash.diag.no_crash") if res.sessions else tr("crash.diag.no_sessions")
            self.content.addWidget(label(text, "crashMuted", wrap=True))
            return

        cols = QHBoxLayout()
        cols.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(12)
        right = QVBoxLayout()
        right.setSpacing(12)
        cols.addLayout(left, 3)
        cols.addLayout(right, 2)
        self.content.addLayout(cols)

        main = Card("", "bad")
        meta = [label(when(session.start), "crashMono"), label(duration(session.duration), "crashMono")]
        if session.report_only:
            meta.append(badge(tr("crash.diag.report_only")))
        meta.append(badge(tr(f"crash.kind.{diag.kind}"), LEVEL_OF_KIND.get(diag.kind, "")))
        main.add(hbox_widget(*meta))
        main.add(label(t(diag.verdict), "crashVerdict", wrap=True, selectable=True))
        if diag.repeat_count > 1:
            main.add(label(tr("crash.diag.repeat", count=diag.repeat_count, first=when(diag.repeat_first),
                              last=when(diag.repeat_last)), "crashMuted", wrap=True))
        if session.vram and session.vram.total_mb:
            v = session.vram
            pos = session.report.position if session.report and session.report.position else ""
            cap = tr("crash.diag.vram_high") if v.peak_pct >= 95 else tr("crash.diag.vram_ok")
            if pos:
                cap += " " + tr("crash.diag.position", pos=pos)
            main.add(vram_bar(v.peak_mb, v.total_mb, cap))
        main.add(confidence(diag.confidence))
        if diag.suspects:
            main.add(label(tr("crash.diag.suspects", mods=", ".join(diag.suspects)), "crashStrong", wrap=True))
        if diag.ruled_out:
            names = ", ".join(diag.ruled_out[:8]) + (" …" if len(diag.ruled_out) > 8 else "")
            main.add(label(tr("crash.diag.ruled_out", mods=names), "crashMuted", wrap=True))
        main.add(link_button(tr("crash.diag.open_folder"),
                             lambda: self._ctx.provider.open_session_folder(session.stamp)))
        main.add(eyebrow(tr("crash.diag.evidence")))
        if diag.evidence:
            main.add(self._evidence(diag))
        else:
            main.add(label(tr("crash.diag.no_evidence"), "crashMuted", wrap=True))
        left.addWidget(main)

        if diag.knowledge:
            kb = Card(tr("crash.diag.knowledge"))
            kb.add(label(tr("crash.diag.knowledge_hint"), "crashMuted", wrap=True))
            for hit in diag.knowledge[:6]:
                kb.add(hbox_widget(label(tr(f"crash.kb.{hit.rule}.title"), "crashStrong"),
                                   badge(tr("crash.diag.seen_in", count=hit.crashes), "info")))
                kb.add(label(tr(f"crash.kb.{hit.rule}.says"), wrap=True))
                kb.add(label(tr("crash.diag.what_to_do") + " " + tr(f"crash.kb.{hit.rule}.do"), wrap=True))
                rep = f"  (×{hit.repeats})" if hit.repeats > 1 else ""
                kb.add(label(tr("crash.diag.matched", line=hit.line[:300]) + rep, "crashMono", wrap=True,
                             selectable=True))
            left.addWidget(kb)

        changed = Card(tr("crash.diag.changed"))
        if diag.new_mods:
            changed.add(label(tr("crash.diag.changed_hint", count=len(diag.new_mods)), "crashMuted", wrap=True))
            for name, ts in diag.new_mods[:15]:
                changed.add(hbox_widget(label(when(ts) if ts else "—", "crashMono"),
                                        badge(tr("crash.diag.installed"), "warn"),
                                        link_button(name, lambda n=name: self._ctx.provider.show_mod(n))))
        else:
            changed.add(label(tr("crash.diag.changed_none"), "crashMuted", wrap=True))
        left.addWidget(changed)

        todo = Card(tr("crash.diag.todo"))
        for act in diag.actions:
            todo.add(hbox_widget(label(t(act.title), "crashStrong", wrap=True),
                                 badge(tr(f"crash.level.{act.level}"), _ACTION_LEVEL.get(act.level, ""))))
            todo.add(label(t(act.body), "crashMuted", wrap=True))
            if act.target:
                todo.add(link_button(tr(f"crash.target.{act.target.split(':')[0]}"),
                                     lambda tg=act.target: self._ctx.go(tg)))
        right.addWidget(todo)
        right.addStretch(1)
        left.addStretch(1)

    def _evidence(self, diag) -> QWidget:
        box = QFrame()
        box.setObjectName("crashRow")
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        for i, ev in enumerate(diag.evidence):
            tm = "" if ev.t_minus is None else f"T-{ev.t_minus}s" if ev.t_minus else "T-0"
            when_lbl = label(tm, "crashTminus")
            when_lbl.setProperty("level", "bad" if ev.level == "error" and not ev.noise else "")
            src = ev.source.upper() + (f" · {ev.mod}" if ev.mod else "")
            if ev.noise:
                src += " · " + tr("crash.diag.noise").upper()
            head = label(src, "crashEvidenceSource")
            body = label(ev.text, "crashEvidenceText", wrap=True, selectable=True)
            if ev.noise:
                body.setProperty("level", "muted")
            cell = QVBoxLayout()
            cell.setSpacing(1)
            cell.addWidget(head)
            cell.addWidget(body)
            grid.addWidget(when_lbl, i, 0, Qt.AlignmentFlag.AlignTop)
            grid.addLayout(cell, i, 1)
        grid.setColumnStretch(1, 1)
        return box
