"""Hauptfenster: Mod-Handy in Cyberpunk mitstarten und melden, ob es läuft."""

from __future__ import annotations

from PySide6.QtCore import QTimer

from anvil.core import phone_helper
from anvil.core.translator import tr
from anvil.widgets.toast import Toast

POLL_MS = 1000
TOAST_MS = 8000
CLEAN_UP_S = 5


class _PhoneHelperMixin:
    def _phone_is_game(self) -> bool:
        return getattr(self._current_plugin, "GameShortName", "") == phone_helper.GAME

    def _phone_clean_up(self) -> None:
        """Vor dem Abhängen der Mods: ein liegengebliebenes Handy hielte den Spielordner fest."""
        if self._phone_is_game():
            phone_helper.clean_up(CLEAN_UP_S)

    def _phone_game_started(self) -> None:
        plugin = self._current_plugin
        if not self._phone_is_game() or self._current_game_path is None:
            return
        # REDmod und andere Werkzeuge sind nicht das Spiel
        if self._game_panel.launched_binary not in ("", plugin.GameBinary, plugin.GameLauncher):
            return
        prefix = plugin.protonPrefix()
        if prefix is None:
            return
        compat = prefix.parent if prefix.name == "pfx" else prefix
        try:
            self._phone_run, self._phone_proc = phone_helper.start(self._current_game_path, compat)
        except OSError as exc:
            self._phone_run = ""
            self._phone_say("toast.phone_failed", reason=str(exc))
        if not self._phone_run:
            return
        self._phone_last = ""
        if getattr(self, "_phone_timer", None) is None:
            self._phone_timer = QTimer(self)
            self._phone_timer.setInterval(POLL_MS)
            self._phone_timer.timeout.connect(self._phone_poll)
        self._phone_timer.start()

    def _phone_poll(self) -> None:
        ended = self._phone_proc.poll() is not None  # vor dem Lesen, sonst fehlt der letzte Zustand
        now, reason = phone_helper.state(self._phone_run)
        if ended and now not in phone_helper.DONE:
            now, reason = "fehler", tr("toast.phone_no_answer")
        if now == self._phone_last:
            return
        before, self._phone_last = self._phone_last, now
        if now == "laeuft":
            self._phone_say("toast.phone_running")
        elif now == "fehler":
            self._phone_say("toast.phone_lost" if before == "laeuft" else "toast.phone_failed", reason=reason)
        elif now == "ende" and before == "laeuft":
            self._phone_say("toast.phone_ended")
        if now in phone_helper.DONE:
            self._phone_timer.stop()

    def _phone_say(self, key: str, **values) -> None:
        print(f"[PHONE] {key} {values or ''}", flush=True)
        Toast(self, tr(key, **values), duration=TOAST_MS)
