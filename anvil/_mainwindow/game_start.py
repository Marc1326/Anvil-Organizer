"""Hauptfenster: Spielstart und Sperre während das Spiel läuft."""

from __future__ import annotations

from pathlib import Path

import os

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QTimer
from anvil.core.subprocess_env import clean_subprocess_env, host_popen
from anvil.widgets.game_panel import GAME_RUNNING
from anvil.core.profile_settings import local_inis_enabled, save_to_owner
from anvil.core.translator import tr


from anvil._mainwindow.helpers import _main


class _GameStartMixin:
    def _log_game_dir_state(self, phase: str) -> None:
        """Write a headcount of the game directory to the log.

        Makes the deploy-on-launch cycle traceable: empty before the
        game starts, filled while it runs, empty again afterwards.
        """
        game_path = self._current_game_path
        if game_path is None or not game_path.is_dir():
            print(f"[LAUNCH] {phase}: no game directory", flush=True)
            return
        links = files = 0
        try:
            for root, _dirs, names in os.walk(str(game_path)):
                for name in names:
                    if (Path(root) / name).is_symlink():
                        links += 1
                    else:
                        files += 1
        except OSError as exc:
            print(f"[LAUNCH] {phase}: cannot scan: {exc}", flush=True)
            return
        print(
            f"[LAUNCH] {phase}: {links} symlink(s), {files} real file(s) "
            f"in {game_path}",
            flush=True,
        )

    def _default_is_collection(self) -> bool:
        """Default ist bei getrennten Profilen die Mod-Sammlung, kein Spielprofil."""
        from anvil.core.mod_owners import DEFAULT_PROFILE
        # Mit Haupt-Profil ist Default ein normales Profil
        return (self._current_profile_path is not None
                and self._current_profile_path.name == DEFAULT_PROFILE
                and self._separation_on() and not _main(self, '_main_on', default=False))

    def _predeploy_for_launch(self, reason: str) -> bool | None:
        """Purge/deploy for a launch.

        Returns True on success, False if the deploy failed, and None if
        the launch was refused because a game is running or Default is the
        collection — the caller must not show a deploy error on top of the
        message already shown.
        """
        self._redeploy_timer.stop()
        self._last_deploy_errors: list[str] = []
        forced = self._game_panel.take_forced_launch()
        if self._default_launch_blocked():
            return None
        running = self._game_running or self._game_panel.game_state() == GAME_RUNNING
        if running and not forced:
            # Purge + Deploy würden dem laufenden Spiel die Dateien wegziehen.
            print("[LAUNCH] a game is still running — refused", flush=True)
            QMessageBox.warning(
                self, tr("game_panel.start"),
                tr("error.game_already_running"),
            )
            return None
        if self._current_instance_path:
            print(f"[LAUNCH] pre-launch deploy, reason={reason}", flush=True)
            _main(self, '_main_rebuild')
            self._log_game_dir_state("before deploy")
            print("[PURGE] Pre-launch purge", flush=True)
            _main(self, "_phone_clean_up")
            purge_result = self._game_panel.silent_purge()
            if purge_result is not None and not getattr(purge_result, "success", False):
                errors = getattr(purge_result, "errors", [])
                print(f"[LAUNCH] pre-launch purge FAILED: {errors[:5]}", flush=True)
                self._last_deploy_errors = list(errors)[:3]
                return False
            # A skipped swap (game was running) or another instance of the
            # same game may have left someone else's settings behind
            spielprofil = self._deploy_profile_path(self._current_profile_path)
            if spielprofil:
                # Without a recorded owner the live files count as this profile's
                # (Default gekoppelt: die des gekoppelten Profils)
                self._swap_profile_settings(spielprofil, spielprofil,
                                            purge=purge_result)
            print("[DEPLOY] Pre-launch full deploy (with BA2)", flush=True)
            self._sync_separator_deploy_paths()
            self._sync_keep_file_name_mods()
            deploy_result = self._game_panel.silent_deploy()
            if deploy_result is not None:
                print(
                    f"[LAUNCH] deploy result: success="
                    f"{getattr(deploy_result, 'success', None)}, "
                    f"links={getattr(deploy_result, 'links_created', 0)}, "
                    f"copies={getattr(deploy_result, 'files_copied', 0)}, "
                    f"errors={len(getattr(deploy_result, 'errors', []))}",
                    flush=True,
                )
                for err in getattr(deploy_result, "errors", [])[:5]:
                    print(f"[LAUNCH]   ERROR: {err}", flush=True)
            if deploy_result is not None and not getattr(deploy_result, "success", False):
                self._last_deploy_errors = list(getattr(deploy_result, "errors", []))[:3]
                return False
            self._log_game_dir_state("after deploy")
        return True

    def _report_predeploy_failure(self, result: bool | None) -> None:
        """Sagen, warum der Start nicht zustande kam.

        Bei None ist der Grund schon gemeldet (Spiel laeuft noch).
        """
        if result is None:
            return
        QMessageBox.warning(
            self,
            tr("error.deploy_failed_title"),
            tr("error.deploy_failed_message",
               details="\n".join(self._last_deploy_errors)),
        )

    def _on_start_game(self, binary_path: str, working_dir: str) -> None:
        """Launch the selected game executable."""
        result = self._predeploy_for_launch("game_start")
        if not result:
            self._report_predeploy_failure(result)
            return
        success, pid = True, -1
        try:
            proc = host_popen(
                [binary_path],
                cwd=working_dir,
                env=clean_subprocess_env(),
            )
            pid = proc.pid
        except OSError:
            success = False
        if not success:
            QMessageBox.warning(
                self, tr("error.start_failed_title"),
                tr("error.start_failed_message", path=binary_path),
            )
            return
        self._game_panel.notify_game_started(pid)

    def _on_custom_tool_start(
        self, exe_path: str, args: list, working_dir: str, use_proton: bool
    ) -> None:
        """Launch a user-defined program — mods are deployed first, like a game start.

        Bewusst KEIN game_started/UI-Lock: eigene Tools (xEdit, BodySlide, LOOT) laufen
        neben Anvil, man soll währenddessen weiterarbeiten können. Nur das Spiel sperrt
        die UI.
        """
        if self._default_launch_blocked():
            return
        if not self._game_panel.confirm_start_while_running():
            return
        predeploy = self._predeploy_for_launch("custom_tool_start")
        if not predeploy:
            self._report_predeploy_failure(predeploy)
            return
        # Erst nach dem Ausrollen umbiegen: dann steht im Manifest, wo die
        # Datei wirklich liegt. Ein Werkzeug in .mods/ saehe nur seine eigene Mod.
        exe_path, working_dir = self._game_panel.resolve_tool_path(
            exe_path, working_dir
        )
        if use_proton:
            self._game_panel.run_with_proton(exe_path, list(args), working_dir or None)
            return
        # Direktstart ohne Proton (native Linux-Tools/Skripte), inklusive Argumente
        exe = Path(exe_path)
        if not exe_path or not exe.is_file():
            QMessageBox.warning(
                self, tr("error.start_failed_title"),
                tr("error.start_failed_message", path=exe_path),
            )
            return
        try:
            host_popen(
                [exe_path, *args],
                cwd=working_dir or str(exe.parent),
                env=clean_subprocess_env(),
            )
        except OSError:
            QMessageBox.warning(
                self, tr("error.start_failed_title"),
                tr("error.start_failed_message", path=exe_path),
            )

    def _on_game_started(self, game_name: str, pid: int) -> None:
        """Lock the UI when a game has been started."""
        msg = tr("status.game_started", name=game_name)
        self.statusBar().showMessage(msg, 5000)
        self._lock_ui(game_name)
        self._crash_help_game_started()
        _main(self, "_pg_played")
        _main(self, "_wn_game_started")
        _main(self, "_phone_game_started")

    # ── Game Running Lock ─────────────────────────────────────────────

    def _lock_ui(self, game_name: str) -> None:
        """Disable the UI while a game is running."""
        self._game_running = True
        self._lock_game_name = game_name
        for glas in self._game_glasses():
            glas.set_text(tr("status.game_lock.glass_hint", name=game_name))
        self._log_container.setEnabled(False)
        self._toolbar.setEnabled(False)
        # Glas erst nach dem Ausschalten: jede Aufnahme zeigt dann dieselbe
        # (ausgeschaltete) Liste, auch nach einer Größenänderung
        if self._classic_layout:
            self._splitter.setEnabled(False)
            self.menuBar().setEnabled(False)
            for glas in self._game_glasses():
                glas.setVisible(True)
            return
        self._v_splitter.setEnabled(False)
        for glas in self._game_glasses():
            glas.setVisible(True)
        # Die Tastenkürzel hängen am Fenster — auch sie ruhen
        if not getattr(self, "_locked_actions", None):
            self._locked_actions = [a for a in self.actions() if a.isEnabled()]
            for act in self._locked_actions:
                act.setEnabled(False)

    def _on_unlock_clicked(self) -> None:
        """Gibt die Oberflaeche frei -- und sonst passiert nichts.

        Frueher kam hier eine Rueckfrage, ob die Mods aus dem Spielordner
        entfernt werden sollen. Die sass in der Falle: der Knopf heisst
        "Entsperren", das Fenster hiess "Spiel entsperren", und "Ja" las
        sich wie "ja, entsperren" -- gemeint war "ja, loeschen". Wer nur
        nachschauen wollte, riss dem laufenden Spiel die Mods weg.

        Entsperren ist eine bewusste Handlung und braucht keine zweite
        Bestaetigung. Vor allem bleibt der beobachtete Prozess stehen:
        wuerde er hier vergessen, hielte Anvil das Spiel fuer beendet und
        jede spaetere Aenderung an einer Mod schluege sofort in den
        Spielordner durch. Aufgeraeumt wird, wenn das Spiel wirklich endet.
        """
        print("[LAUNCH] unlock: UI freigegeben, Deployment unangetastet",
              flush=True)
        self._release_ui_lock()

    def _unlock_ui(self, stopped: bool = True) -> None:
        """Re-enable the UI after a game has stopped or user clicks Unlock.

        Never removes anything while the game is still running — pulling
        the mods out from under a running game crashes it.  ``stopped``
        is False when the game state could not be established; leftovers
        are then cleaned up on the next game start.
        """
        self._game_running = False
        self._lock_game_name = ""     # Spiel vorbei: nichts mehr „wieder sperren“
        if not stopped:
            print("[LAUNCH] game state unknown — keeping the deployment",
                  flush=True)
            self._crash_help_game_ended(clean=False)
        elif self._game_panel.is_game_running():
            print("[LAUNCH] unlock requested, but the game is still "
                  "running — keeping the deployment", flush=True)
            self._crash_help_game_ended(clean=False)
        else:
            print("[LAUNCH] game stopped — cleaning up", flush=True)
            self._purge_after_game()
            self._game_panel.clear_watch_target()
            self._crash_help_game_ended()
            self._game_patch_after_game()
        self._release_ui_lock()
        # Spielzeit für „Neu“ in WEAVE anhalten -- auch wenn unklar ist, ob das
        # Spiel noch läuft: der Wächter ist fertig, lieber zu wenig zählen
        _main(self, "_wn_game_stopped")
        # Kleidung, die während des Spiels installiert wurde
        self._wardrobe_new_later()
        # Spint: Körperwechsel während des Spiels nachholen
        _main(self, "_wi_enforce")

    def _refuse_while_game_runs(self, title: str) -> bool:
        """Block deletions in the game directory while the game is up."""
        if not (self._game_running or self._game_panel.is_game_running()):
            return False
        QMessageBox.warning(self, title, tr("error.game_already_running"))
        return True

    def keeps_mods_deployed(self) -> bool:
        """Whether the current instance leaves its mods in the game directory.

        Off by default, and only ever on for one instance: switching games
        lifts it again (see ``_lift_keep_deployed``).
        """
        name = self.instance_manager.current_instance()
        if not name:
            return False
        data = self.instance_manager.load_instance(name) or {}
        return str(data.get("keep_mods_deployed", "false")).lower() in ("true", "1")

    def set_keeps_mods_deployed(self, enabled: bool) -> None:
        """Write the flag back to the current instance."""
        name = self.instance_manager.current_instance()
        if not name:
            return
        data = self.instance_manager.load_instance(name)
        if not data:
            return
        data["keep_mods_deployed"] = bool(enabled)
        self.instance_manager.save_instance(name, data)

    def _apply_keep_deployed_change(self, was_keeping: bool) -> None:
        """Act on the keep-deployed switch right after the settings close.

        Switching it on has to put the mods out now and switching it off has
        to take them back — otherwise the game directory would only catch up
        on the next launch, which in this mode may never come.
        """
        keeping = self.keeps_mods_deployed()
        if keeping == was_keeping:
            return
        if self._game_running or self._game_panel.is_game_running():
            print("[PURGE] keep-deployed changed while the game runs — "
                  "game directory left alone", flush=True)
            return

        if keeping:
            answer = QMessageBox.warning(
                self,
                tr("game_panel.keep_on_title"),
                tr("game_panel.keep_on_text"),
                QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Ok:
                self.set_keeps_mods_deployed(False)
                print("[PURGE] keep-deployed cancelled by user", flush=True)
                return
            print("[PURGE] keep-deployed switched on — deploying now", flush=True)
            if self._game_panel.has_deployment():
                self._game_panel.silent_purge()
            if self._default_uncoupled():
                print("[PURGE] Default is the collection — nothing put out",
                      flush=True)
                return
            self._game_panel.silent_deploy()
            return

        print("[PURGE] keep-deployed switched off — cleaning up", flush=True)
        self._game_panel.silent_purge()

    def _lift_keep_deployed(self, instance_name: str) -> None:
        """Turn the flag off for the instance being left behind and say so.

        Anvil manages one game at a time; mods left in a game directory it no
        longer watches would go stale without anybody noticing.
        """
        data = self.instance_manager.load_instance(instance_name)
        if not data:
            return
        if str(data.get("keep_mods_deployed", "false")).lower() not in ("true", "1"):
            return
        data["keep_mods_deployed"] = False
        self.instance_manager.save_instance(instance_name, data)
        print(f"[PURGE] keep-deployed lifted for {instance_name}", flush=True)
        game = data.get("game_name") or instance_name
        # The switch is still running and the overlay is up — the message
        # waits for the new instance to be on screen.
        QTimer.singleShot(0, lambda: QMessageBox.information(
            self,
            tr("game_panel.keep_lifted_title"),
            tr("game_panel.keep_lifted_text", game=game),
        ))

    def _purge_after_game(self) -> None:
        """Remove the deployment and log what went out."""
        if self.keeps_mods_deployed():
            print("[LAUNCH] keep-deployed is on — mods stay in the game dir",
                  flush=True)
            return
        self._log_game_dir_state("before cleanup")
        _main(self, "_phone_clean_up")
        purge_result = self._game_panel.silent_purge()
        if purge_result is not None:
            print(
                f"[LAUNCH] purge result: success="
                f"{getattr(purge_result, 'success', None)}, "
                f"removed={getattr(purge_result, 'links_removed', 0)}, "
                f"errors={len(getattr(purge_result, 'errors', []))}",
                flush=True,
            )
            for err in getattr(purge_result, "errors", [])[:5]:
                print(f"[LAUNCH]   ERROR: {err}", flush=True)
            if getattr(purge_result, "overlay_still_mounted", False) is True:
                # Eine hängende Schicht sieht man nicht -- also sagen
                QMessageBox.warning(
                    self, tr("settings.deploy_overlay"),
                    tr("overlay.after_game_failed", detail="\n".join(
                        getattr(purge_result, "errors", [])[:3])))
        self._log_game_dir_state("after cleanup")
        self._store_profile_settings(purge_result)

    def _store_profile_settings(self, purge) -> None:
        """Keep what the user changed in the game with its profile right away.

        Until the next swap the changes would otherwise only live in the
        game's folder, where renaming the instance would orphan them.
        """
        files = self._profile_settings_files()
        if not files:
            return
        current_instance = self.instance_manager.current_instance()
        idata = (self.instance_manager.load_instance(current_instance)
                 if current_instance else None)
        if not local_inis_enabled(idata):
            return
        if not self._purge_left_clean_settings(purge):
            return
        for err in save_to_owner(files):
            print(f"[PROFILE] game settings: {err}", flush=True)

    def _release_ui_lock(self) -> None:
        """Hide the lock overlay and hand the UI back to the user."""
        for glas in self._game_glasses():
            glas.setVisible(False)
        self._log_container.setEnabled(True)
        self._toolbar.setEnabled(True)
        if self._classic_layout:
            self._splitter.setEnabled(True)
            self.menuBar().setEnabled(True)
            return
        self._v_splitter.setEnabled(True)
        for act in getattr(self, "_locked_actions", None) or []:
            act.setEnabled(True)
        self._locked_actions = []

    def _can_relock_game(self) -> bool:
        """Spiel läuft noch, die Oberfläche wurde aber freigegeben."""
        return (bool(getattr(self, "_lock_game_name", ""))
                and not self._lock_overlay.wanted()
                and (self._game_running or self._game_panel.is_game_running()))

    def _relock_game(self) -> None:
        # Das Spiel kann geendet haben, während das Menü offen war
        if not self._can_relock_game():
            return
        print("[LAUNCH] relock: UI wieder gesperrt", flush=True)
        self._lock_ui(self._lock_game_name)

    def _center_lock_overlay(self) -> None:
        """Die Gläser wieder genau über Mod-Liste und Framework-Kasten legen."""
        for glas in self._game_glasses():
            glas.sync()
