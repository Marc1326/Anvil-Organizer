"""Hauptfenster: Werkzeuge: ReShade, Proton, Script Merger, Plugin-Sortierung."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox
from anvil.core.ui_helpers import _center_on_parent
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths


class _ToolsMixin:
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
            act = menu.addAction(name)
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
