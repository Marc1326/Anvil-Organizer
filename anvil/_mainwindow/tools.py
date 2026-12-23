"""Hauptfenster: Werkzeuge: ReShade, Proton, Script Merger, Plugin-Sortierung."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox
from anvil.core.ui_helpers import _center_on_parent
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths, _main


class _ToolsMixin:
    # ── ReShade-Shader: tägliche Update-Prüfung ──────────────────────

    def _check_shader_updates_daily(self) -> None:
        """Hat ReShade über Anvil Shader bekommen, einmal am Tag bei GitHub
        nachsehen; Neues meldet die Glocke."""
        from datetime import datetime, timedelta, timezone
        from pathlib import Path
        from PySide6.QtCore import QSettings, QThread, Signal
        from anvil.core import reshade_shaders

        game = self._current_game_path
        plugin = self._current_plugin
        if game is None or plugin is None:
            return
        binary_dir = Path(game) / Path(getattr(plugin, "GameBinary", "")).parent
        if not reshade_shaders.load_state(binary_dir):
            return
        instanz = self.instance_manager.current_instance() or ""
        s = QSettings("AnvilOrganizer", "AnvilOrganizer")
        schluessel = f"reshade/{instanz}/last_shader_check"
        zuletzt = s.value(schluessel, "")
        try:
            if zuletzt and datetime.now(timezone.utc) - datetime.fromisoformat(zuletzt) < timedelta(days=1):
                return
        except ValueError:
            pass
        anzahl = len(reshade_shaders.load_state(binary_dir))

        class _Pruefung(QThread):
            fertig = Signal(list, int)

            def run(self):
                try:
                    self.fertig.emit(*reshade_shaders.check_updates(binary_dir))
                except Exception:  # noqa: BLE001 -- ohne Netz einfach nichts melden
                    self.fertig.emit([], anzahl)

        def melden(neuer: list, fehler: int) -> None:
            # Erst wenn GitHub geantwortet hat, ist der Tag erledigt -- offline
            # beim Start versucht es der naechste Start wieder
            if fehler < anzahl:
                s.setValue(schluessel,
                           datetime.now(timezone.utc).isoformat(timespec="seconds"))
            if neuer:
                self._notification_center.add(
                    "info", tr("notifications.shader_updates", count=len(neuer)),
                    ", ".join(neuer) + "\n" + tr("notifications.shader_updates_how"))

        pruefung = _Pruefung(self)
        pruefung.fertig.connect(melden)
        pruefung.finished.connect(pruefung.deleteLater)
        self._shader_pruefung = pruefung
        pruefung.start()

    def _on_reshade_wizard(self) -> None:
        """Werkzeuge → ReShade Wizard."""
        from anvil.dialogs.reshade_wizard import ReshadeWizard

        game_path = self._current_game_path
        if game_path is None:
            return

        plugin = self._current_plugin
        game_binary = getattr(plugin, "GameBinary", "") if plugin else ""
        instance_name = self.instance_manager.current_instance() or ""

        dlg = ReshadeWizard(game_path, game_binary, instance_name, self)
        _center_on_parent(dlg)
        dlg.exec()

    # ── Proton Tools ─────────────────────────────────────────────────
    def _rebuild_proton_menu(self, menu) -> None:
        from anvil.widgets.proton_tools_dialog import load_proton_tools
        menu.clear()
        tools = []
        if self._current_instance_path:
            tools = load_proton_tools(self._current_instance_path)
        for i, tool in enumerate(tools):
            name = tool.get("name", "?")
            act = menu.addAction(name.replace("&", "&&"))
            act.triggered.connect(
                lambda checked=False, idx=i: self._run_proton_tool(idx)
            )
        if tools:
            menu.addSeparator()
        manage_act = menu.addAction(tr("proton_tools.manage"))
        manage_act.triggered.connect(lambda checked=False: self._on_proton_manage())

    def _run_proton_tool(self, idx: int) -> None:
        from anvil.widgets.proton_tools_dialog import load_proton_tools
        if not self._current_instance_path:
            return
        tools = load_proton_tools(self._current_instance_path)
        if idx < 0 or idx >= len(tools):
            return
        tool = tools[idx]
        exe_path = tool.get("exe_path", "")
        if not exe_path:
            return
        if self._default_launch_blocked():
            return
        if not self._game_panel.confirm_start_while_running():
            return
        predeploy = self._predeploy_for_launch("proton_tool_start")
        if not predeploy:
            self._report_predeploy_failure(predeploy)
            return
        args = tool.get("args", [])
        wdir = tool.get("working_dir", "")
        self._game_panel.run_with_proton(exe_path, args, wdir or None)

    def _on_proton_manage(self) -> None:
        from anvil.widgets.proton_tools_dialog import ProtonToolsDialog
        dlg = ProtonToolsDialog(self, instance_path=self._current_instance_path)
        dlg.exec()

    # ── Script Merger (Witcher 3) ────────────────────────────────

    def _on_script_merger_clicked(self) -> None:
        """Oeffnet den Script Merger Dialog fuer Witcher 3."""
        plugin = self._current_plugin
        if plugin is None or getattr(plugin, "GameShortName", "") != "witcher3":
            return

        vanilla_dir = plugin.vanilla_scripts_dir()
        if vanilla_dir is None:
            QMessageBox.warning(
                self,
                tr("script_merger.title"),
                tr("script_merger.no_vanilla_dir"),
            )
            return

        instance_path = self._current_instance_path
        paths = _active_instance_paths(self)
        mods_dir = paths.mods
        profiles_dir = paths.profiles

        # Aktive Mods aus aktuellem Profil lesen
        profile_path = profiles_dir / self._profile_bar.current_profile()
        active = read_active_mods(profile_path)
        active_names = [
            n for n in read_profile_modlist(profile_path, profiles_dir)
            if n in active and n != "_merged_"
        ]

        if _main(self, "_ci_is_child", default=False):
            # _merged_ läge im gemeinsamen Mod-Ordner und gälte für alle Instanzen
            QMessageBox.information(self, tr("script_merger.title"),
                                    tr("child_instance.script_merger_child"))
            return
        from anvil.widgets.script_merger_dialog import ScriptMergerDialog
        dlg = ScriptMergerDialog(
            parent=self,
            vanilla_scripts_dir=vanilla_dir,
            mods_dir=mods_dir,
            active_mod_names=active_names,
            profiles_dir=profiles_dir,
            instance_path=instance_path,
        )
        dlg.exec()

        if dlg.has_changes:
            self._reload_mod_list()

    # ── Native plugin sorting (Bethesda) ─────────────────────────

    def _on_plugin_sort_clicked(self) -> None:
        """Run Anvil's native dependency sorter for the current profile."""
        plugin = self._current_plugin
        if (
            plugin is None
            or not plugin.has_plugins_txt()
            or not getattr(plugin, "SupportsNativePluginSorting", False)
        ):
            self.statusBar().showMessage(tr("load_order.not_bethesda"), 5000)
            return

        result = self._game_panel.sort_plugins_native()
        if result is None:
            self.statusBar().showMessage(tr("load_order.sorting_failed"), 5000)
            return

        problems: list[str] = []
        if result.missing_masters:
            lines = [
                f"{name}: {', '.join(masters)}"
                for name, masters in result.missing_masters.items()
            ]
            problems.append(
                tr("load_order.missing_masters_title") + ":\n" + "\n".join(lines)
            )
        if result.cycles:
            problems.append(
                tr("load_order.cycles_title") + ":\n"
                + "\n".join(" → ".join(cycle) for cycle in result.cycles)
            )
        if result.parse_errors:
            lines = [
                f"{name}: {error}"
                for name, error in result.parse_errors.items()
            ]
            problems.append(
                tr("load_order.parse_errors_title") + ":\n" + "\n".join(lines)
            )

        if result.write_error:
            from anvil.widgets.game_panel import localized_write_error
            problems.append(
                tr("load_order.write_error_title") + ":\n" + localized_write_error(
                    result.write_error, getattr(result, "write_error_key", "")
                )
            )

        if problems:
            QMessageBox.warning(
                self,
                tr("load_order.sorting_failed"),
                "\n\n".join(problems),
            )
            return

        self.statusBar().showMessage(tr("load_order.sorting_complete"), 5000)
        QMessageBox.information(
            self,
            tr("toolbar.plugin_sort"),
            tr("load_order.sorting_complete"),
        )
