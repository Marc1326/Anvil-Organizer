"""Game-Panel: Ueberwachung des laufenden Spielprozesses."""

from __future__ import annotations

import time

from anvil.core.game_process import find_game_process, plugin_watch_target
from anvil.widgets._game_panel.helpers import (
    _dlog,
    _GAME_STATE_TTL,
    GAME_STOPPED,
    _QUERY_STATE_TTL,
    _state_of,
)


class _WatcherMixin:
    # Seconds to wait for the game process to show up.  Running out is not
    # dangerous any more: MainWindow re-checks before removing anything.
    _GAME_APPEAR_TIMEOUT = 120

    # Poll interval while the game runs.  Inside Flatpak every check spawns a
    # host process, so this stays coarse — the game runs for hours.
    _GAME_POLL_INTERVAL = 5

    # How long the lookup may keep failing before the watcher gives up.
    _GAME_LOOKUP_GRACE = 60

    def clear_watch_target(self) -> None:
        """Forget the launched game after acting on it being gone.

        Retires the running watcher too, or it reads the empty target as
        "process gone" and reports a stop that never happened.
        """
        self._watch_binary = ""
        self._watch_app_id = None
        self._game_state = None
        self._watch_generation += 1

    def _search_terms(self) -> tuple[str | None, str | None]:
        """What to look for: the running launch, else the current game.

        The watch target does not survive an Anvil restart — without the
        fallback a game from an earlier session would look stopped.
        """
        if self._watch_binary or self._watch_app_id:
            return self._watch_app_id, self._watch_binary
        return plugin_watch_target(self._current_plugin)

    def lookup_game_pid(self) -> tuple[int | None, bool]:
        """Return ``(pid, reliable)`` for the watched game process.

        ``reliable`` is False when the lookup itself failed — that must
        never be mistaken for "the game has stopped".
        """
        app_id, binary = self._search_terms()
        if not app_id and not binary:
            return None, True
        return find_game_process(app_id, binary)

    def game_state(self) -> str:
        """RUNNING, STOPPED or UNKNOWN.

        Purges treat UNKNOWN as running so nothing is deleted on a guess;
        decisions that could lock the user out act only on a definite
        RUNNING.  Answers from the last reading while that is fresh — in
        Flatpak every lookup costs a host process.
        """
        app_id, binary = self._search_terms()
        if not app_id and not binary:
            return GAME_STOPPED
        cached = self._game_state
        # STOPPED wird nie aus dem Zwischenspeicher beantwortet: es ist die
        # einzige Antwort, auf die hin gelöscht wird, und muss aktuell sein.
        if (
            cached is not None
            and cached[1] != GAME_STOPPED
            and time.monotonic() < cached[0]
        ):
            return cached[1]
        pid, reliable = self.lookup_game_pid()
        return self._note_game_state(pid, reliable, _QUERY_STATE_TTL)

    def _note_game_state(
        self, pid: int | None, reliable: bool, ttl: float = _GAME_STATE_TTL
    ) -> str:
        """Record what was just seen, so queries need no host call."""
        state = _state_of(pid, reliable)
        self._game_state = (time.monotonic() + ttl, state)
        return state

    def is_game_running(self) -> bool:
        """True unless the game is known to have stopped.

        Unknown counts as running: better a leftover deployment than
        files pulled out from under a running game.
        """
        return self.game_state() != GAME_STOPPED

    def _start_process_watcher(
        self, binary_name: str, proc=None, app_id: str | None = None
    ) -> None:
        """Start a background thread that emits game_stopped when the game ends.

        If proc is given, it is used as a fallback when nothing is found.
        """
        import threading

        self._watch_binary = binary_name
        self._watch_app_id = app_id
        self._game_state = None
        self._watch_generation += 1
        generation = self._watch_generation

        def _watcher() -> None:
            def outdated() -> bool:
                # A newer launch has taken over — this thread must not touch
                # the shared state or report on the new game's behalf.
                return self._watch_generation != generation

            def observe(pid, reliable) -> None:
                if not outdated():
                    self._note_game_state(pid, reliable)

            appeared = False
            blind_since = None
            deadline = time.monotonic() + self._GAME_APPEAR_TIMEOUT
            while time.monotonic() < deadline:
                if outdated():
                    return
                pid, reliable = self.lookup_game_pid()
                observe(pid, reliable)
                if pid:
                    appeared = True
                    break
                blind_since = None if reliable else (blind_since or time.monotonic())
                time.sleep(1)

            if not appeared:
                # Never showed up.  It may be a slow first start behind a
                # shader cache or a fresh Proton prefix, so this is not
                # evidence that the game is gone — unlock the UI and leave
                # the files alone.  The next launch purges anyway.
                if blind_since is not None:
                    _dlog("[WATCHER] cannot read the host process list — "
                          "game state unknown, keeping the deployment")
                else:
                    _dlog("[WATCHER] game process never appeared — "
                          "keeping the deployment")
                if proc is not None:
                    proc.wait()
                if not outdated():
                    self.game_stopped.emit(False)
                return

            _dlog("[WATCHER] game process running, waiting for it to end")
            blind_since = None
            while True:
                if outdated():
                    return
                pid, reliable = self.lookup_game_pid()
                observe(pid, reliable)
                if reliable:
                    if pid is None:
                        break
                    blind_since = None
                else:
                    # A single failed lookup means nothing — the host call can
                    # time out under load.  Only give up once it stays broken.
                    blind_since = blind_since or time.monotonic()
                    if time.monotonic() - blind_since > self._GAME_LOOKUP_GRACE:
                        _dlog("[WATCHER] process lookup keeps failing — "
                              "keeping the deployment")
                        if not outdated():
                            self.game_stopped.emit(False)
                        return
                time.sleep(self._GAME_POLL_INTERVAL)

            _dlog("[WATCHER] game process gone")
            if not outdated():
                self.game_stopped.emit(True)

        t = threading.Thread(target=_watcher, daemon=True)
        t.start()
