"""Game-Panel: Spielstart ueber Steam, Proton oder direkt."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import QElapsedTimer, QThread

from anvil.core.subprocess_env import clean_subprocess_env, clean_env, host_popen
from anvil.core.game_process import plugin_watch_target, TOOL_ENV_MARKER
from anvil.core.translator import tr
from anvil.widgets._game_panel.helpers import (
    _dlog,
    _FORCED_LAUNCH_TTL,
    GAME_RUNNING,
    GAME_STOPPED,
)


def _deploy_ok_or_warn(parent, deploy_result) -> bool:
    """False (mit Meldung), wenn der Deploy vor dem Start gescheitert ist."""
    if deploy_result is not None and getattr(deploy_result, "success", False):
        return True
    errors = getattr(deploy_result, "errors", []) if deploy_result else []
    detail = "\n".join(str(error) for error in errors[:5])
    QMessageBox.warning(
        parent,
        tr("error.deploy_failed_title"),
        tr("error.deploy_failed_message", details=detail),
    )
    return False


class _LaunchMixin:
    def set_predeploy_hook(self, hook) -> None:
        """Set the pre-launch deploy callback (reason: str) -> bool.

        Called before launching Steam games so mods reach the game
        directory.  Returning False aborts the launch.
        """
        self._predeploy_hook = hook

    def set_launch_guard(self, guard) -> None:
        """Callback () -> bool, vor jedem Start über den Start-Knopf.

        False bricht ab; der Grund ist dann schon gemeldet. Läuft vor allen
        Deploy-Zweigen -- auch vor REDmod, der den Vorab-Deploy umgeht.
        """
        self._launch_guard = guard

    def selected_binary(self) -> str:
        """Pfad des gewaehlten Programms im Spielordner ("" bei eigenen Werkzeugen)."""
        idx = self._selected_exe_index
        if not 0 <= idx < len(self._executables):
            return ""
        exe = self._executables[idx]
        return "" if exe.get("custom") else str(exe.get("binary", ""))

    def _on_exe_selected(self, index: int) -> None:
        """Handle executable selection from the menu."""
        if index < 0 or index >= len(self._executables):
            return
        self._selected_exe_index = index
        self._update_start_tooltip()

    def confirm_start_while_running(self) -> bool:
        """Ask before starting on top of a game that may still be alive.

        The lookup can be wrong either way, so this never refuses
        outright — it asks, and an unknown state counts as reason to ask.
        """
        self._forced_launch = None
        state = self.game_state()
        if state == GAME_STOPPED:
            return True
        key = ("dialog.start_while_running_text" if state == GAME_RUNNING
               else "dialog.start_while_unknown_text")
        answer = QMessageBox.question(
            self,
            tr("game_panel.start"),
            tr(key),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            _dlog("[START] refused: a game is still running")
            return False
        _dlog("[START] user starts anyway while a game looks running")
        # Nicht das Watch-Ziel loeschen: der Vorab-Deploy fragt gleich noch
        # einmal, und ein leeres Ziel wuerde jede weitere Pruefung blenden.
        self._forced_launch = time.monotonic() + _FORCED_LAUNCH_TTL
        return True

    def take_forced_launch(self) -> bool:
        """Whether the user just insisted on starting — reads once.

        Expires on its own: a branch that never reads it must not leave
        the guards disarmed for the rest of the session.
        """
        forced = self._forced_launch is not None and time.monotonic() < self._forced_launch
        self._forced_launch = None
        return forced

    def _on_start_clicked(self) -> None:
        """Start the currently selected executable (deploy already happened).

        If the game needs REDmod deployment and the user has not skipped it,
        runs ``redMod.exe deploy`` first, then launches the game on success.
        """
        idx = self._selected_exe_index
        if idx < 0 or idx >= len(self._executables):
            return
        guard = getattr(self, "_launch_guard", None)
        if guard is not None and not guard():
            return

        exe = self._executables[idx]
        if exe.get("custom"):
            exe_path = exe.get("exe_path", "")
            if not exe_path:
                return
            self.custom_start_requested.emit(
                exe_path,
                list(exe.get("args", [])),
                exe.get("working_dir", ""),
                bool(exe.get("proton", True)),
            )
            return

        binary = exe.get("binary", "")
        if not binary:
            return

        # Vor allen Deploy-Zweigen: der Vorab-Deploy purgt, und das zieht
        # einem noch laufenden Spiel die Dateien weg.
        if not self.confirm_start_while_running():
            return

        plugin = self._current_plugin
        is_steam = (
            plugin
            and hasattr(plugin, "GameSteamId")
            and plugin.GameSteamId
            and hasattr(plugin, "detectedStore")
            and plugin.detectedStore() == "steam"
        )

        # Experiment (Sandbox): ein eigenes Steam mit demselben Konto meldete das
        # echte Steam ab. Vor allen Deploy-Zweigen.
        if is_steam and self._steam_blocked_in_experiment(plugin, binary):
            return

        # GRB must rebuild its Forge archives before every launch path.  Unlike
        # normal games, the Steam path does not pass through MainWindow's
        # generic pre-launch deploy hook.
        if getattr(plugin, "RequiresForgeDeployment", False):
            if not _deploy_ok_or_warn(self, self.silent_deploy()):
                return

        # Check if REDmod deploy is needed before launching
        needs_redmod = self._needs_redmod_deploy(plugin)
        print(f"[START] _needs_redmod_deploy={needs_redmod}, binary={binary}", flush=True)
        if needs_redmod:
            # Sicherstellen dass /mods/ gefuellt ist bevor redMod.exe darueber laeuft.
            # Scheitert das (z. B. Overlay nicht eingehaengt), fehlen dem Spiel
            # alle Mods -- dann nicht starten.
            if not _deploy_ok_or_warn(self, self.silent_deploy()):
                return
            self._run_redmod_deploy_then_launch(plugin, binary, is_steam)
            return

        # Steam launches don't pass through MainWindow's start_requested
        # hook — run the pre-launch deploy here before handing to Steam.
        # GRB deployed in its own branch above; REDmod returned already.
        forge_done = getattr(plugin, "RequiresForgeDeployment", False)
        if is_steam and not forge_done and self._predeploy_hook is not None:
            result = self._predeploy_hook("game_start")
            if not result:
                # None heisst: der Hook hat den Grund schon gemeldet.
                if result is not None:
                    QMessageBox.warning(
                        self,
                        tr("error.deploy_failed_title"),
                        tr("error.deploy_failed_message", details=""),
                    )
                return

        self._do_launch(plugin, binary, is_steam)

    def _steam_blocked_in_experiment(self, plugin, binary: str) -> bool:
        """Mit ANVIL_EXPERIMENT nie über Steam starten, nur Bescheid sagen."""
        if (not os.environ.get("ANVIL_EXPERIMENT")
                or binary != getattr(plugin, "GameBinary", None)
                or getattr(plugin, "GameLaunchViaProton", False)):
            return False
        print("[START] experiment: not launching through Steam", flush=True)
        QMessageBox.information(self, tr("label.experiment"),
                                tr("game_panel.experiment_no_steam"))
        return True

    def _do_launch(self, plugin, binary: str, is_steam: bool) -> None:
        """Actually launch the game binary (Steam, Proton, or direct)."""
        if is_steam:
            force_proton = getattr(plugin, "GameLaunchViaProton", False)
            is_main_binary = (
                hasattr(plugin, "GameBinary") and binary == plugin.GameBinary
            )
            if is_main_binary and not force_proton:
                self._launch_via_steam(plugin)
            else:
                self._launch_via_proton(plugin, binary)
            return

        # Non-Steam game: direct start (GOG, Epic, etc.)
        game_path = self._current_game_path
        if game_path is None:
            QMessageBox.warning(
                self, tr("game_panel.start"),
                tr("game_panel.game_dir_not_found"),
            )
            return

        binary_path = game_path / binary
        # Ein Loader aus der Framework-Ablage (SFSE …) kommt erst mit dem
        # Deploy nach dem Klick ins Spiel
        if not binary_path.exists() and not self._binary_in_framework_store(plugin, binary):
            QMessageBox.warning(
                self, tr("game_panel.start"),
                tr("game_panel.exe_not_found", path=str(binary_path)),
            )
            return

        working_dir = str(binary_path.parent)
        self.start_requested.emit(str(binary_path), working_dir)

    def _binary_in_framework_store(self, plugin, binary: str) -> bool:
        if getattr(self, "_instance_path", None) is None:
            return False
        from anvil.core import framework_store
        namen = [fw.name for fw in getattr(plugin, "all_framework_mods", lambda: [])()]
        return any((ordner / binary).is_file()
                   for _name, ordner in framework_store.deploy_dirs(self._instance_path, namen))

    def notify_game_started(self, pid: int) -> None:
        """Emit the running-state signal after the launcher confirms success."""
        self.launched_binary = ""
        self.game_started.emit(self._game_label.text(), pid)

    # So lange wird auf einen frisch gestarteten Steam-Client gewartet.
    _STEAM_WARTEN_S = 25

    def _ensure_steam_running(self, steam_bin: str) -> bool:
        """Make sure a Steam client is up before handing it the launch.

        ``steam -applaunch`` needs a client to forward the command to; with
        none running the launch quietly goes nowhere.

        Es wird **nicht** gefragt: den Startknopf hat der Benutzer schon
        gedrueckt, eine zweite Rueckfrage sagt ihm nichts Neues. Steam
        wird gestartet, und Anvil wartet still, bis der Client da ist.

        Returns:
            True if the launch should continue.
        """
        from anvil.stores.steam_utils import is_steam_running
        from anvil.core.subprocess_env import host_popen

        if is_steam_running():
            return True

        print("[START] Steam is not running, starting it", flush=True)
        try:
            host_popen([steam_bin], env=clean_subprocess_env())
        except OSError as exc:
            # Das ist ein echter Fehler und keine Rueckfrage -- ohne
            # Steam kommt der Startbefehl nirgendwo an.
            print(f"[START] could not start Steam: {exc}", flush=True)
            QMessageBox.warning(
                self, tr("game_panel.steam_not_running_title"),
                tr("game_panel.steam_start_failed", error=str(exc)),
            )
            return False

        if self._warte_auf_steam():
            print("[START] Steam is up", flush=True)
        else:
            # Anmeldung kann laenger dauern. Trotzdem weiter: abbrechen
            # waere hier genauso ein Ratespiel.
            print("[START] Steam still not running, launching anyway", flush=True)
        return True

    def _warte_auf_steam(self) -> bool:
        """Wartet auf den Steam-Client, ohne die Oberflaeche einzufrieren."""
        from anvil.stores.steam_utils import is_steam_running

        uhr = QElapsedTimer()
        uhr.start()
        while uhr.elapsed() < self._STEAM_WARTEN_S * 1000:
            QApplication.processEvents()
            if is_steam_running():
                return True
            QThread.msleep(250)
        return False

    def _launch_via_steam(self, plugin) -> None:
        """Launch the main game binary via steam -applaunch."""
        from anvil.core.subprocess_env import host_which, host_popen
        steam_bin = host_which("steam")
        if not steam_bin:
            QMessageBox.warning(
                self, tr("game_panel.start"),
                tr("game_panel.steam_not_found"),
            )
            return

        if not self._ensure_steam_running(steam_bin):
            return

        steam_id = plugin.GameSteamId
        if isinstance(steam_id, list):
            steam_id = steam_id[0]
        args = ["-applaunch", str(steam_id)]
        if hasattr(plugin, "GameLaunchArgs"):
            args.extend(plugin.GameLaunchArgs)
        try:
            proc = host_popen(
                [steam_bin, *args],
                env=clean_subprocess_env(),
            )
            success, pid = True, proc.pid
        except OSError:
            success, pid = False, 0
        if success:
            # Warn if Proton shim DLLs need WINEDLLOVERRIDES (Steam can't set env)
            if hasattr(plugin, "get_proton_env_overrides"):
                overrides = plugin.get_proton_env_overrides()
                if "WINEDLLOVERRIDES" in overrides:
                    QMessageBox.information(
                        self, tr("game_panel.start"),
                        tr("game_panel.shim_steam_hint",
                           overrides=overrides["WINEDLLOVERRIDES"]),
                    )
            self.launched_binary = ""
            self.game_started.emit(self._game_label.text(), -1)
            # Watch for game process by SteamAppId / binary name
            binary_name = Path(getattr(plugin, "GameBinary", "")).name.lower()
            self._start_process_watcher(binary_name, app_id=str(steam_id))
        else:
            QMessageBox.warning(
                self, tr("game_panel.start"),
                tr("game_panel.steam_not_found"),
            )

    def _build_proton_env(self, plugin) -> tuple[dict[str, str], Path, Path, Path] | None:
        """Build the Proton environment for running .exe files.

        Returns:
            Tuple of (env_dict, proton_script, compat_data, steam_root)
            or None if Proton is not available.
        """
        proton_info = plugin.findProtonRun()
        if proton_info is None:
            return None

        proton_script, compat_data, steam_root = proton_info

        env = clean_env(os.environ.copy())
        env["STEAM_COMPAT_DATA_PATH"] = str(compat_data)
        env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(steam_root)
        if self._current_game_path:
            env["STEAM_COMPAT_INSTALL_PATH"] = str(self._current_game_path)

        steam_id = plugin.GameSteamId
        if isinstance(steam_id, list):
            steam_id = steam_id[0]
        env["SteamAppId"] = str(steam_id)
        env["SteamGameId"] = str(steam_id)

        # Proton shim env overrides (e.g. WINEDLLOVERRIDES for F4SE)
        if hasattr(plugin, "get_proton_env_overrides"):
            for key, val in plugin.get_proton_env_overrides().items():
                if key == "WINEDLLOVERRIDES":
                    existing = env.get(key, "")
                    env[key] = f"{existing};{val}" if existing else val
                else:
                    env[key] = val

        # UMU_ID aktiviert den korrekten SLR-Pfad
        env["UMU_ID"] = f"umu-{steam_id}"

        return env, proton_script, compat_data, steam_root

    def _launch_via_proton(self, plugin, binary: str) -> None:
        """Launch a non-primary executable via Proton for Steam games.

        Uses ``proton run <exe>`` with the correct environment variables
        (STEAM_COMPAT_DATA_PATH, STEAM_COMPAT_CLIENT_INSTALL_PATH) so
        that tools like F4SE, REDmod, DX12 variants, etc. run inside
        the game's Proton prefix.
        """
        game_path = self._current_game_path
        if game_path is None:
            QMessageBox.warning(
                self, tr("game_panel.start"),
                tr("game_panel.game_dir_not_found"),
            )
            return

        binary_path = game_path / binary
        if not binary_path.exists():
            QMessageBox.warning(
                self, tr("game_panel.start"),
                tr("game_panel.exe_not_found", path=str(binary_path)),
            )
            return

        proton_result = self._build_proton_env(plugin)
        if proton_result is None:
            QMessageBox.warning(
                self, tr("game_panel.start"),
                tr("game_panel.proton_not_found"),
            )
            return

        env, proton_script, _compat_data, _steam_root = proton_result
        working_dir = str(binary_path.parent)

        try:
            from anvil.core.subprocess_env import host_popen
            proc = host_popen(
                [str(proton_script), "run", binary_path.name],
                cwd=working_dir,
                env=env,
            )
            self.launched_binary = binary
            self.game_started.emit(self._game_label.text(), proc.pid)
            # Watch the actual game binary (GameBinary), not the launcher (e.g. f4se_loader.exe),
            # because launchers exit early after spawning the real game process.
            # Die SteamAppId kommt mit: wo GameBinary selbst nur ein Launcher
            # ist, findet der Name den echten Prozess nie.  Anvils eigene
            # Werkzeuge tragen die AppId zwar auch, sind aber markiert.
            game_binary = Path(getattr(plugin, "GameBinary", binary)).name.lower()
            watch_app_id, _ = plugin_watch_target(plugin)
            self._start_process_watcher(game_binary, proc, app_id=watch_app_id)
        except OSError as exc:
            QMessageBox.warning(
                self, tr("game_panel.start"),
                tr("game_panel.proton_launch_failed", error=str(exc)),
            )

    def run_with_proton(
        self, exe_path: str, args: list[str] | None = None,
        working_dir: str | None = None,
    ) -> subprocess.Popen | None:
        """Launch an arbitrary Windows .exe via the current game's Proton."""
        plugin = self._current_plugin
        if plugin is None:
            QMessageBox.warning(
                self, tr("proton_tools.title"),
                tr("proton_tools.no_game"),
            )
            return None

        exe = Path(exe_path)
        if not exe.is_file():
            QMessageBox.warning(
                self, tr("proton_tools.title"),
                tr("proton_tools.exe_not_found", path=str(exe)),
            )
            return None

        proton_result = self._build_proton_env(plugin)
        if proton_result is None:
            QMessageBox.warning(
                self, tr("proton_tools.title"),
                tr("proton_tools.proton_not_found"),
            )
            return None

        env, proton_script, _compat_data, _steam_root = proton_result
        env["WINEPREFIX"] = str(_compat_data / "pfx")
        # Kein Spielstart: sonst haelt die Prozesssuche das Werkzeug fuer das Spiel
        env[TOOL_ENV_MARKER] = "1"

        cwd = working_dir or str(exe.parent)

        try:
            cmd = [str(proton_script), "run", str(exe)]
            if args:
                cmd.extend(args)
            proc = host_popen(
                cmd, cwd=cwd, env=env,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return proc
        except OSError as exc:
            QMessageBox.warning(
                self, tr("proton_tools.title"),
                tr("proton_tools.launch_failed", error=str(exc)),
            )
            return None
