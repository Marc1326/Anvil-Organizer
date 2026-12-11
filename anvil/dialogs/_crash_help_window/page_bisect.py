"""Seite Halbieren: gefuehrte Suche, wenn die Logs nichts sagen."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton

from anvil.core.crash import bisect
from anvil.core.crash.analysis import typical_crash_minutes
from anvil.core.crash.model import Result
from anvil.core.translator import tr
from anvil.dialogs._crash_help_window.widgets import Card, Page, badge, duration, hbox_widget, label, when

# Mods, die beim Halbieren von selbst an bleiben: Werkzeuge der Absturz-Suche
_ALWAYS_ON_HINT = ("advanced crash reporter",)


class BisectPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(tr("crash.page.bisect"), tr("crash.bisect.title"), parent)
        self._ctx = ctx
        self._result: Result | None = None
        self._rows: list[dict] = []

    def show_result(self, result: Result | None, rows: list[dict]) -> None:
        self._result = result
        self._rows = rows
        self._build()

    # ── Aufbau je nach Stand ──────────────────────────────────────────

    def _build(self) -> None:
        self.clear()
        state = self._ctx.provider.bisect_state()
        if state is None:
            self._build_start()
        elif state.finished:
            self._build_done(state)
        else:
            self._build_round(state)

    def _build_start(self) -> None:
        intro = Card(tr("crash.bisect.how"))
        intro.add(label(tr("crash.bisect.intro"), wrap=True))
        typical = typical_crash_minutes(self._result.sessions) if self._result else 0
        if typical:
            intro.add(label(tr("crash.bisect.typical", minutes=typical), "crashMuted", wrap=True))
        candidates = [r for r in self._rows if r["enabled"] and not (r["framework"] or r["foreign"] or r["shared"])]
        rounds = bisect.BisectState("", 0, {}, [], [r["name"] for r in candidates]).rounds_left()
        intro.add(label(tr("crash.bisect.estimate", mods=len(candidates), rounds=rounds), "crashStrong", wrap=True))
        intro.add(label(tr("crash.bisect.safety"), "crashMuted", wrap=True))
        shared = sum(1 for r in self._rows if r["shared"])
        if shared:
            intro.add(label(tr("crash.bisect.shared_hint", count=shared), "crashWarn", wrap=True))
        if self._ctx.provider.in_default():
            intro.add(label(tr("crash.bisect.default_hint"), "crashWarn", wrap=True))
        self.content.addWidget(intro)

        pin = Card(tr("crash.bisect.pinned"))
        pin.add(label(tr("crash.bisect.pinned_hint"), "crashMuted", wrap=True))
        search = QLineEdit()
        search.setPlaceholderText(tr("crash.mods.search"))
        search.setClearButtonEnabled(True)
        lst = QListWidget()
        lst.setObjectName("crashPinList")
        lst.setMinimumHeight(240)
        for r in sorted(candidates, key=lambda x: x["label"].lower()):
            item = QListWidgetItem(r["label"])
            item.setData(Qt.ItemDataRole.UserRole, r["name"])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            pinned = any(h in r["label"].lower() for h in _ALWAYS_ON_HINT)
            item.setCheckState(Qt.CheckState.Checked if pinned else Qt.CheckState.Unchecked)
            lst.addItem(item)

        def _filter(text: str) -> None:
            low = text.strip().lower()
            for i in range(lst.count()):
                lst.item(i).setHidden(bool(low) and low not in lst.item(i).text().lower())
        search.textChanged.connect(_filter)
        pin.add(search)
        pin.add(lst)
        start = QPushButton(tr("crash.bisect.start"))
        start.setObjectName("crashPrimary")
        start.clicked.connect(lambda _c=False: self._start(lst))
        pin.add(hbox_widget(start))
        self.content.addWidget(pin)

    def _start(self, lst: QListWidget) -> None:
        pinned = [lst.item(i).data(Qt.ItemDataRole.UserRole) for i in range(lst.count())
                  if lst.item(i).checkState() == Qt.CheckState.Checked]
        if QMessageBox.question(self, tr("crash.bisect.title"), tr("crash.bisect.confirm_start")) \
                != QMessageBox.StandardButton.Yes:
            return
        self._run(self._ctx.provider.bisect_start(pinned))

    def _run(self, error: str) -> None:
        if error:
            QMessageBox.warning(self, tr("crash.bisect.title"), error)
        self._ctx.mods_changed()
        self._build()

    def _last_game(self, state: bisect.BisectState):
        """Spiel nach Beginn dieser Runde -- daraus der Vorschlag."""
        if self._result is None or state.current is None:
            return None
        since = max([r.finished_at for r in state.rounds if r.finished_at] + [state.started])
        after = [s for s in self._result.sessions if s.start >= since]
        return after[-1] if after else None

    def _build_round(self, state: bisect.BisectState) -> None:
        rnd = state.current
        card = Card(tr("crash.bisect.round", number=rnd.number if rnd else 0,
                       total=len(state.rounds) + state.rounds_left() - (1 if rnd else 0)), "warn")
        card.add(label(tr("crash.bisect.round_text", off=len(rnd.off) if rnd else 0,
                          suspects=len(state.suspects), profile=state.profile), wrap=True))
        wrong = self._ctx.provider.bisect_mismatches()
        if wrong:
            card.add(label(tr("crash.bisect.mismatch", count=len(wrong), mods=", ".join(wrong[:6])),
                           "crashWarn", wrap=True))
            known = {r["name"] for r in self._rows}
            missing = [n for n in wrong if n not in known]
            if missing:
                card.add(label(tr("crash.bisect.mismatch_missing", mods=", ".join(missing[:6])),
                               "crashWarn", wrap=True))
            shared = [r["name"] for r in self._rows if r["shared"] and r["name"] in wrong]
            if shared:
                card.add(label(tr("crash.bisect.mismatch_shared", mods=", ".join(shared[:6])),
                               "crashWarn", wrap=True))
            fix = QPushButton(tr("crash.bisect.reapply"))
            fix.clicked.connect(lambda _c=False: self._run(self._ctx.provider.bisect_reapply()))
            card.add(hbox_widget(fix))
        last = self._last_game(state)
        typical = typical_crash_minutes(self._result.sessions) if self._result else 0
        if last is None:
            card.add(label(tr("crash.bisect.play"), "crashStrong", wrap=True))
        elif last.crashed:
            card.add(label(tr("crash.bisect.last_crash", when=when(last.start), length=duration(last.duration)),
                           "crashStrong", wrap=True))
        else:
            card.add(label(tr("crash.bisect.last_clean", when=when(last.start), length=duration(last.duration)),
                           "crashStrong", wrap=True))
            if typical and last.duration < typical * 60 * 1.5:
                card.add(label(tr("crash.bisect.too_short", minutes=typical), "crashWarn", wrap=True))
        crash_btn = QPushButton(tr("crash.bisect.answer_crash"))
        clean_btn = QPushButton(tr("crash.bisect.answer_clean"))
        for btn, crashed in ((crash_btn, True), (clean_btn, False)):
            btn.setObjectName("crashPrimary" if last is not None and last.crashed == crashed else "")
            btn.setEnabled(not wrong)   # falsch geschaltet: die Runde zaehlt nicht
            btn.clicked.connect(lambda _c=False, c=crashed, s=(last.stamp if last else ""):
                                self._answer(c, s))
        card.add(hbox_widget(crash_btn, clean_btn))
        undo = QPushButton(tr("crash.bisect.undo"))
        undo.setEnabled(any(r.result for r in state.rounds))
        undo.clicked.connect(lambda _c=False: self._run(self._ctx.provider.bisect_undo()))
        stop = QPushButton(tr("crash.bisect.stop"))
        stop.clicked.connect(lambda _c=False: self._stop(False))
        card.add(hbox_widget(undo, stop))
        self.content.addWidget(card)

        off = Card(tr("crash.bisect.off_now", count=len(rnd.off) if rnd else 0))
        names = sorted(rnd.off, key=str.lower) if rnd else []
        text = ", ".join(names[:80])
        if len(names) > 80:
            text += " " + tr("crash.bisect.more", count=len(names) - 80)
        off.add(label(text, "crashMuted", wrap=True, selectable=True))
        self.content.addWidget(off)
        self._history(state)

    def _answer(self, crashed: bool, session: str) -> None:
        if not session and QMessageBox.question(
                self, tr("crash.bisect.title"), tr("crash.bisect.confirm_no_game")) \
                != QMessageBox.StandardButton.Yes:
            return
        self._run(self._ctx.provider.bisect_record(crashed, session))

    def _stop(self, keep_off: bool) -> None:
        if QMessageBox.question(self, tr("crash.bisect.title"), tr("crash.bisect.confirm_stop")) \
                != QMessageBox.StandardButton.Yes:
            return
        self._run(self._ctx.provider.bisect_stop(keep_off))

    def _build_done(self, state: bisect.BisectState) -> None:
        name = state.culprit
        if not name:   # Verdächtige gelöscht -- ein Ergebnis gibt es so nicht
            gone = Card(tr("crash.bisect.gone_title"))
            gone.add(label(tr("crash.bisect.culprit_gone"), wrap=True))
            back = QPushButton(tr("crash.bisect.finish_restore"))
            back.setObjectName("crashPrimary")
            back.clicked.connect(lambda _c=False: self._stop(False))
            gone.add(hbox_widget(back))
            self.content.addWidget(gone)
            self._history(state)
            return
        card = Card(tr("crash.bisect.found"), "bad")
        card.add(hbox_widget(badge(tr("crash.flag.suspect"), "bad"), label(name, "crashVerdict")))
        card.add(label(tr("crash.bisect.found_text", mod=name), wrap=True))
        keep = QPushButton(tr("crash.bisect.finish_keep_off", mod=name))
        keep.setObjectName("crashPrimary")
        keep.clicked.connect(lambda _c=False: self._stop(True))
        back = QPushButton(tr("crash.bisect.finish_restore"))
        back.clicked.connect(lambda _c=False: self._stop(False))
        show = QPushButton(tr("crash.target.show_mod"))
        show.clicked.connect(lambda _c=False: self._ctx.provider.show_mod(name))
        card.add(hbox_widget(keep, back, show))
        undo = QPushButton(tr("crash.bisect.undo"))
        undo.clicked.connect(lambda _c=False: self._run(self._ctx.provider.bisect_undo()))
        card.add(hbox_widget(undo))
        self.content.addWidget(card)
        self._history(state)

    def _history(self, state: bisect.BisectState) -> None:
        done = [r for r in state.rounds if r.result]
        if not done:
            return
        hist = Card(tr("crash.bisect.history"))
        for r in done:
            res = tr("crash.bisect.answer_crash") if r.result == "crash" else tr("crash.bisect.answer_clean")
            hist.add(label(tr("crash.bisect.history_line", number=r.number, off=len(r.off), result=res,
                              when=when(r.finished_at)), "crashMono", wrap=True))
        self.content.addWidget(hist)
