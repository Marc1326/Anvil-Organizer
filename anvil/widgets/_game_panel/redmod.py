"""Game-Panel: REDmod-Deploy, Wartefenster und Script-Shim."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
from pathlib import Path

from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QMessageBox
from PySide6.QtCore import Qt, QSettings

from anvil.core.subprocess_env import host_popen
from anvil.core.game_process import TOOL_ENV_MARKER
from anvil.core.translator import tr


class _RedmodMixin:
    # ── REDmod Deploy ─────────────────────────────────────────────────

    def _needs_redmod_deploy(self, plugin) -> bool:
        """Check if REDmod deployment is needed before game launch.

        Returns True only when ALL of these conditions are met:
        - The plugin has NeedsRedmodDeploy == True
        - The user has not checked "skip REDmod deploy"
        - At least one active mod has a REDmod component (info.json)
        - redMod.exe exists in the game directory
        - Proton is available (Steam game)
        """
        if plugin is None:
            return False
        if not getattr(plugin, "NeedsRedmodDeploy", False):
            return False

        # Check "skip REDmod deploy" setting
        settings = QSettings("AnvilOrganizer", "Anvil")
        instance_key = str(self._instance_path) if self._instance_path else ""
        if settings.value(f"redmod_skip/{instance_key}", False, type=bool):
            return False

        game_path = self._current_game_path
        if game_path is None:
            return False

        # Check if redMod.exe exists
        redmod_binary = getattr(plugin, "_REDMOD_BINARY", "")
        if not redmod_binary or not (game_path / redmod_binary).exists():
            print(
                "[REDmod] redMod.exe not found — skipping deploy",
                flush=True,
            )
            return False

        # Check Proton availability
        if not hasattr(plugin, "findProtonRun") or plugin.findProtonRun() is None:
            print(
                "[REDmod] Proton not available — skipping deploy",
                flush=True,
            )
            return False

        # Check if any active mod has a REDmod component
        if self._instance_path is None:
            return False
        mods_path = (
            self._mods_path
            if self._mods_path is not None
            else self._instance_path / ".mods"
        )
        if not mods_path.is_dir():
            return False

        from anvil.core.mod_list_io import read_profile_modlist, read_active_mods
        profiles_dir = (
            self._profiles_path
            if self._profiles_path is not None
            else self._instance_path / ".profiles"
        )
        profile_path = profiles_dir / self._current_profile_name
        profile_order = read_profile_modlist(profile_path, profiles_dir)
        active_mods = read_active_mods(profile_path)

        for mod_name in profile_order:
            if mod_name not in active_mods:
                continue
            mod_dir = mods_path / mod_name
            if not mod_dir.is_dir():
                continue
            # Pattern A: info.json in root
            if (mod_dir / "info.json").is_file():
                return True
            # Pattern B: mods/<name>/info.json
            mods_sub = mod_dir / "mods"
            if mods_sub.is_dir():
                for child in mods_sub.iterdir():
                    if child.is_dir() and (child / "info.json").is_file():
                        return True
            # Pattern C: <subfolder>/info.json (not under mods/)
            for child in mod_dir.iterdir():
                if (
                    child.is_dir()
                    and child.name != "mods"
                    and child.name != "fomod"
                    and (child / "info.json").is_file()
                ):
                    return True

        return False

    def _run_redmod_deploy_then_launch(
        self, plugin, binary: str, is_steam: bool
    ) -> None:
        """Run redMod.exe deploy in a worker thread, then launch the game."""
        import threading

        game_path = self._current_game_path
        if game_path is None:
            return

        redmod_binary = getattr(plugin, "_REDMOD_BINARY", "")
        proton_result = self._build_proton_env(plugin)
        if proton_result is None:
            print("[REDmod] Proton env build failed", flush=True)
            self._do_launch(plugin, binary, is_steam)
            return

        env, proton_script, compat_data, _steam_root = proton_result

        # Use wine directly instead of proton run (proton run hangs for CLI tools).
        # Older Proton ships wine64, newer builds only wine — both are 64-bit.
        wine_bin_dir = Path(proton_script).parent / "files" / "bin"
        wine64 = next(
            (wine_bin_dir / n for n in ("wine64", "wine") if (wine_bin_dir / n).exists()),
            None,
        )
        if wine64 is None:
            print("[REDmod] no wine binary found, falling back to proton run", flush=True)
        else:
            print(f"[REDmod] wine: {wine64}", flush=True)
        wineprefix = compat_data / "pfx"

        # Capture plugin reference before async work (instance switch safety)
        self._redmod_launch_plugin = plugin

        # Show overlay
        self._show_redmod_overlay()
        self._start_btn.setEnabled(False)
        self._redmod_cancel_requested = False

        # Convert Linux path to Windows Z: path for -root argument
        wine_root = "Z:" + str(game_path).replace("/", "\\")

        def _worker() -> None:
            """Run redMod.exe deploy in background thread."""
            # Shim: temporarily hide scripts/ dirs (Wine compat workaround)
            hidden_scripts = self._shim_redmod_scripts(game_path)
            try:
                if wine64:
                    cmd = [str(wine64), str(game_path / redmod_binary), "deploy", "-root", wine_root]
                    run_env = env.copy()
                    run_env["WINEPREFIX"] = str(wineprefix)
                    run_env["WINEDLLOVERRIDES"] = "mscoree=;mshtml="
                else:
                    cmd = [str(proton_script), "run", str(game_path / redmod_binary), "deploy", "-root", wine_root]
                    run_env = env.copy()
                run_env[TOOL_ENV_MARKER] = "1"
                print(f"[REDmod] CMD: {' '.join(cmd)}", flush=True)
                # redMod.exe resolves its schema as ..\metadata.json relative to
                # the working directory, so it has to run from its own bin/.
                redmod_cwd = (game_path / redmod_binary).parent
                print(f"[REDmod] CWD: {redmod_cwd}", flush=True)
                proc = host_popen(
                    cmd,
                    cwd=str(redmod_cwd),
                    env=run_env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=True,
                )
                self._redmod_process = proc

                try:
                    stdout, stderr = proc.communicate(timeout=300)
                except subprocess.TimeoutExpired:
                    self._kill_redmod_process_tree(proc)
                    stdout, stderr = proc.communicate()

                if self._redmod_cancel_requested:
                    exit_code = -1
                    stdout_text = ""
                    stderr_text = "Cancelled by user"
                else:
                    exit_code = proc.returncode
                    stdout_text = stdout.decode("utf-8", errors="replace") if stdout else ""
                    stderr_text = stderr.decode("utf-8", errors="replace") if stderr else ""

            except OSError as exc:
                exit_code = -1
                stdout_text = ""
                stderr_text = str(exc)
            finally:
                self._restore_redmod_scripts(hidden_scripts)

            # Signal emitted → delivered to main thread via Qt event loop
            self._redmod_finished.emit(
                exit_code, stdout_text, stderr_text, binary, is_steam
            )

        self._redmod_process = None
        t = threading.Thread(target=_worker, daemon=True)
        t.start()

    def _on_redmod_finished(
        self,
        exit_code: int,
        stdout_text: str,
        stderr_text: str,
        binary: str,
        is_steam: bool,
    ) -> None:
        """Handle REDmod deploy completion (called on main thread)."""
        self._hide_redmod_overlay()
        self._start_btn.setEnabled(True)
        self._redmod_process = None

        plugin = self._redmod_launch_plugin or self._current_plugin
        self._redmod_launch_plugin = None

        if self._redmod_cancel_requested:
            print("[REDmod] Deploy cancelled by user", flush=True)
            return

        # Log everything for debugging
        print(f"[REDmod] exit_code={exit_code}", flush=True)
        if stdout_text:
            for line in stdout_text.strip().splitlines()[:30]:
                print(f"[REDmod] stdout: {line}", flush=True)
        if stderr_text:
            for line in stderr_text.strip().splitlines()[:10]:
                print(f"[REDmod] stderr: {line}", flush=True)

        # Proton often returns non-zero exit codes even on success.
        # Check stdout for redMod.exe success indicator instead.
        deploy_ok = exit_code == 0 or "succeeded" in stdout_text.lower()

        if deploy_ok:
            print("[REDmod] Deploy successful", flush=True)
            self._do_launch(plugin, binary, is_steam)
        else:
            print("[REDmod] Deploy FAILED", flush=True)

            # Show error dialog with "Launch anyway?" option
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle(tr("game_panel.redmod_deploy_failed_title"))
            msg.setText(tr("game_panel.redmod_deploy_failed_text"))
            msg.setDetailedText(stderr_text or stdout_text or f"Exit code: {exit_code}")
            launch_btn = msg.addButton(
                tr("game_panel.redmod_launch_anyway"),
                QMessageBox.ButtonRole.AcceptRole,
            )
            msg.addButton(
                tr("game_panel.redmod_cancel"),
                QMessageBox.ButtonRole.RejectRole,
            )
            msg.exec()
            if msg.clickedButton() == launch_btn:
                self._do_launch(plugin, binary, is_steam)

    def _kill_redmod_process_tree(self, proc) -> None:
        """Kill the redMod.exe deploy subprocess and its Wine/Proton children.

        Uses the process group (set via start_new_session=True on Popen) so
        wineserver, the steam.exe wrapper and the GameThread child terminate
        together. Without this, proc.kill() only reaches the direct child and
        the real redMod.exe keeps running while communicate() blocks forever.
        """
        if proc is None:
            return
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (OSError, ProcessLookupError):
            pass

    def _on_redmod_cancel(self) -> None:
        """Cancel the running REDmod deploy process."""
        self._redmod_cancel_requested = True
        self._kill_redmod_process_tree(self._redmod_process)

    def cancel_redmod_if_running(self) -> None:
        """Cancel any running REDmod deploy process.

        Safe to call even if no REDmod deploy is running.
        Called by MainWindow._teardown_current_instance() during game switch.
        """
        self._redmod_cancel_requested = True
        self._kill_redmod_process_tree(self._redmod_process)

    # ── REDmod Overlay ────────────────────────────────────────────────

    def _show_redmod_overlay(self) -> None:
        """Show a pulsing progress overlay while REDmod compiles."""
        from PySide6.QtWidgets import QProgressBar

        overlay = QWidget(self)
        overlay.setObjectName("redmodOverlay")
        overlay_layout = QVBoxLayout(overlay)
        overlay_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel(tr("game_panel.redmod_overlay_title"))
        title.setObjectName("redmodOverlayTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = title.font()
        font.setPointSize(14)
        font.setBold(True)
        title.setFont(font)

        bar = QProgressBar()
        bar.setObjectName("redmodProgressBar")
        bar.setRange(0, 0)  # pulsing / busy mode
        bar.setFixedWidth(300)
        bar.setFixedHeight(24)

        status = QLabel(tr("game_panel.redmod_overlay_status"))
        status.setObjectName("redmodOverlayStatus")
        status.setAlignment(Qt.AlignmentFlag.AlignCenter)

        cancel_btn = QPushButton(tr("game_panel.redmod_overlay_cancel"))
        cancel_btn.setObjectName("redmodCancelButton")
        cancel_btn.setFixedWidth(120)
        cancel_btn.clicked.connect(lambda checked=False: self._on_redmod_cancel())

        overlay_layout.addWidget(title)
        overlay_layout.addWidget(bar, 0, Qt.AlignmentFlag.AlignHCenter)
        overlay_layout.addWidget(status)
        overlay_layout.addWidget(cancel_btn, 0, Qt.AlignmentFlag.AlignRight)

        overlay.setGeometry(self.rect())
        overlay.show()
        overlay.raise_()
        self._redmod_overlay = overlay

    def resizeEvent(self, event) -> None:
        """Keep the REDmod overlay covering the full panel on resize."""
        super().resizeEvent(event)
        if self._redmod_overlay is not None:
            self._redmod_overlay.setGeometry(self.rect())

    def _hide_redmod_overlay(self) -> None:
        """Remove the REDmod overlay widget."""
        overlay = getattr(self, "_redmod_overlay", None)
        if overlay is not None:
            overlay.hide()
            overlay.deleteLater()
            self._redmod_overlay = None

    # ── REDmod Script Shim (Wine compat) ────────────────────────────

    def _shim_redmod_scripts(self, game_path: Path) -> list[tuple[Path, Path]]:
        """Temporarily hide scripts/ dirs in REDmod mods.

        Wine's redMod.exe script compiler fails on certain opcodes that
        work fine on native Windows.  Hiding the scripts/ folders lets
        redMod.exe compile tweaks, archives and sounds successfully.
        The scripts are loaded at runtime by the Redscript framework
        inside Proton, which handles them correctly.

        Returns a list of (backup_path, original_path) tuples for restore.
        """
        hidden: list[tuple[Path, Path]] = []
        mods_dir = game_path / "mods"
        if not mods_dir.is_dir():
            return hidden
        for mod_dir in mods_dir.iterdir():
            if not mod_dir.is_dir():
                continue
            scripts_dir = mod_dir / "scripts"
            if scripts_dir.is_dir():
                bak = mod_dir / "_scripts_bak"
                if bak.exists():
                    shutil.rmtree(bak, ignore_errors=True)
                try:
                    scripts_dir.rename(bak)
                    hidden.append((bak, scripts_dir))
                    print(f"[REDmod] Shim: hid scripts/ in {mod_dir.name}", flush=True)
                except OSError as exc:
                    print(f"[REDmod] Shim: failed to hide scripts/ in {mod_dir.name}: {exc}", flush=True)
        return hidden

    def _restore_redmod_scripts(self, hidden: list[tuple[Path, Path]]) -> None:
        """Restore scripts/ dirs after REDmod deploy."""
        for bak, original in hidden:
            try:
                bak.rename(original)
            except OSError as exc:
                print(f"[REDmod] Shim: failed to restore {original}: {exc}", flush=True)
        if hidden:
            print(f"[REDmod] Shim: restored {len(hidden)} scripts/ dir(s)", flush=True)

    def _on_skip_redmod_toggled(self, checked: bool) -> None:
        """Save the 'skip REDmod deploy' preference per instance."""
        settings = QSettings("AnvilOrganizer", "Anvil")
        instance_key = str(self._instance_path) if self._instance_path else ""
        settings.setValue(f"redmod_skip/{instance_key}", checked)

    def _on_manual_redmod_deploy(self) -> None:
        """Manually run redMod.exe deploy without starting the game afterwards."""
        import threading

        plugin = self._current_plugin
        game_path = self._current_game_path
        if plugin is None or game_path is None:
            return

        redmod_binary = getattr(plugin, "_REDMOD_BINARY", "")
        if not redmod_binary or not (game_path / redmod_binary).exists():
            QMessageBox.warning(
                self,
                tr("game_panel.redmod_deploy_failed_title"),
                tr("game_panel.redmod_exe_not_found"),
            )
            return

        proton_result = self._build_proton_env(plugin)
        if proton_result is None:
            QMessageBox.warning(
                self,
                tr("game_panel.redmod_deploy_failed_title"),
                tr("game_panel.proton_not_found"),
            )
            return

        env, proton_script, compat_data, _steam_root = proton_result

        # Use wine directly instead of proton run (proton run hangs for CLI tools).
        # Older Proton ships wine64, newer builds only wine — both are 64-bit.
        wine_bin_dir = Path(proton_script).parent / "files" / "bin"
        wine64 = next(
            (wine_bin_dir / n for n in ("wine64", "wine") if (wine_bin_dir / n).exists()),
            None,
        )
        if wine64 is None:
            print("[REDmod] no wine binary found, falling back to proton run", flush=True)
        else:
            print(f"[REDmod] wine: {wine64}", flush=True)
        wineprefix = compat_data / "pfx"

        # Convert Linux path to Windows Z: path for -root argument
        wine_root = "Z:" + str(game_path).replace("/", "\\")

        self._show_redmod_overlay()
        self._start_btn.setEnabled(False)
        self._redmod_cancel_requested = False

        def _worker() -> None:
            # Shim: temporarily hide scripts/ dirs (Wine compat workaround)
            hidden_scripts = self._shim_redmod_scripts(game_path)
            try:
                if wine64:
                    cmd = [str(wine64), str(game_path / redmod_binary), "deploy", "-root", wine_root]
                    run_env = env.copy()
                    run_env["WINEPREFIX"] = str(wineprefix)
                    run_env["WINEDLLOVERRIDES"] = "mscoree=;mshtml="
                else:
                    cmd = [str(proton_script), "run", str(game_path / redmod_binary), "deploy", "-root", wine_root]
                    run_env = env.copy()
                run_env[TOOL_ENV_MARKER] = "1"
                print(f"[REDmod] CMD: {' '.join(cmd)}", flush=True)
                # redMod.exe resolves its schema as ..\metadata.json relative to
                # the working directory, so it has to run from its own bin/.
                redmod_cwd = (game_path / redmod_binary).parent
                print(f"[REDmod] CWD: {redmod_cwd}", flush=True)
                proc = host_popen(
                    cmd,
                    cwd=str(redmod_cwd),
                    env=run_env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=True,
                )
                self._redmod_process = proc

                try:
                    stdout, stderr = proc.communicate(timeout=300)
                except subprocess.TimeoutExpired:
                    self._kill_redmod_process_tree(proc)
                    stdout, stderr = proc.communicate()

                if self._redmod_cancel_requested:
                    exit_code = -1
                    stdout_text = ""
                    stderr_text = "Cancelled by user"
                else:
                    exit_code = proc.returncode
                    stdout_text = stdout.decode("utf-8", errors="replace") if stdout else ""
                    stderr_text = stderr.decode("utf-8", errors="replace") if stderr else ""
            except OSError as exc:
                exit_code = -1
                stdout_text = ""
                stderr_text = str(exc)
            finally:
                self._restore_redmod_scripts(hidden_scripts)

            self._redmod_manual_finished.emit(
                exit_code, stdout_text, stderr_text
            )

        self._redmod_process = None
        t = threading.Thread(target=_worker, daemon=True)
        t.start()

    def _on_manual_redmod_finished(
        self, exit_code: int, stdout_text: str, stderr_text: str
    ) -> None:
        """Handle manual REDmod deploy completion (no game launch)."""
        self._hide_redmod_overlay()
        self._start_btn.setEnabled(True)
        self._redmod_process = None

        if self._redmod_cancel_requested:
            return

        deploy_ok = exit_code == 0 or "succeeded" in stdout_text.lower()

        if deploy_ok:
            print("[REDmod] Manual deploy successful", flush=True)
            QMessageBox.information(
                self,
                tr("game_panel.redmod_deploy_success_title"),
                tr("game_panel.redmod_deploy_success_text"),
            )
        else:
            print(f"[REDmod] Manual deploy failed (exit_code={exit_code})", flush=True)
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Warning)
            msg.setWindowTitle(tr("game_panel.redmod_deploy_failed_title"))
            msg.setText(tr("game_panel.redmod_deploy_failed_text"))
            msg.setDetailedText(stderr_text or stdout_text or f"Exit code: {exit_code}")
            msg.exec()
