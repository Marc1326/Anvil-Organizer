"""Game-Panel: Plugins-Tab und plugins.txt-Reihenfolge."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QTreeWidgetItem, QMessageBox
from PySide6.QtGui import QColor
from PySide6.QtCore import Qt, QSettings, QTimer

from anvil.core.plugins_txt_writer import (
    PluginEntry,
    PluginSortResult,
    PluginsTxtWriter,
)
from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.widgets._game_panel.helpers import (
    localized_write_error,
    _plugin_write_error_text,
    _tune_for_overlay,
)
from anvil.widgets._game_panel.items import _SortKeyTreeItem


class _PluginsMixin:
    @staticmethod
    def _record_plugin_write_failure(
        result: object,
        writer: PluginsTxtWriter,
        message: str = "",
    ) -> None:
        message = (
            message
            or _plugin_write_error_text(writer)
            or "plugins.txt write failed"
        )
        # Ein fehlendes Proton-Prefix ist kein gescheitertes Deploy: das
        # Prefix entsteht erst beim ersten Spielstart. Wer den Start dann
        # sperrt, sperrt den einzigen Weg heraus (Issue #103).
        if getattr(writer, "last_error_key", "") != "game_panel.plugins_no_prefix":
            setattr(result, "success", False)
        errors = getattr(result, "errors", None)
        if isinstance(errors, list):
            errors.append(message)

    @staticmethod
    def _plugin_sort_failure_message(result: PluginSortResult) -> str:
        if result.write_error:
            return localized_write_error(
                result.write_error, getattr(result, "write_error_key", "")
            )
        details: list[str] = []
        if result.missing_masters:
            details.append(f"missing masters: {len(result.missing_masters)}")
        if result.cycles:
            details.append(f"cycles: {len(result.cycles)}")
        if result.parse_errors:
            details.append(f"unreadable plugins: {len(result.parse_errors)}")
        if not details:
            return ""
        return "plugin auto-sort not applied (" + ", ".join(details) + ")"

    @staticmethod
    def _auto_plugin_sort_enabled() -> bool:
        """Read native setting, falling back to the legacy LOOT key once."""
        settings = QSettings()
        legacy = settings.value("LOOT/auto_sort_on_deploy", False, type=bool)
        return bool(settings.value(
            "LoadOrder/auto_sort_on_deploy", legacy, type=bool
        ))

    def _auto_plugin_sort(
        self, writer: PluginsTxtWriter
    ) -> PluginSortResult:
        """Run Anvil's native sorter after deploy when enabled."""
        result = writer.sort_and_write()
        if (
            result.missing_masters
            or result.cycles
            or result.parse_errors
            or result.write_error
        ):
            print(
                "[PluginSort] Auto-sort not applied: "
                f"missing={len(result.missing_masters)}, "
                f"cycles={len(result.cycles)}, "
                f"parse_errors={len(result.parse_errors)}",
                flush=True,
            )
        return result

    def sort_plugins_native(self) -> PluginSortResult | None:
        """Sort and persist the current profile without an external process."""
        if (
            self._current_plugin is None
            or self._current_game_path is None
            or self._instance_path is None
            or not self._current_plugin.has_plugins_txt()
            or not getattr(
                self._current_plugin, "SupportsNativePluginSorting", False
            )
        ):
            return None
        writer = PluginsTxtWriter(
            self._current_plugin,
            self._current_game_path,
            self._instance_path,
            profile_name=self._current_profile_name,
            profiles_path=self._profiles_path,
        )
        _tune_for_overlay(self, writer)
        result = writer.sort_and_write()
        if (
            not result.missing_masters
            and not result.cycles
            and not result.parse_errors
            and not result.write_error
        ):
            self._refresh_plugins_tab()
        return result

    def _refresh_plugins_tab(self) -> None:
        """Populate the plugins tree with scanned plugin files."""
        self._plugins_tree.clear()

        if (
            self._current_plugin is None
            or self._current_game_path is None
            or self._instance_path is None
            or not hasattr(self._current_plugin, "has_plugins_txt")
            or not self._current_plugin.has_plugins_txt()
        ):
            return

        writer = PluginsTxtWriter(
            self._current_plugin,
            self._current_game_path,
            self._instance_path,
            profile_name=self._current_profile_name,
            profiles_path=self._profiles_path,
        )
        _tune_for_overlay(self, writer)
        entries = writer.read_entries()

        primary_lower = (
            {
                p.casefold()
                for p in getattr(self._current_plugin, "PRIMARY_PLUGINS", [])
            }
            if getattr(self._current_plugin, "ForcePrimaryPluginsActive", True)
            else set()
        )
        locked_lower = primary_lower | {
            name.casefold() for name in writer.implicit_plugin_names(entries)
        }

        indices = writer.plugin_indices(entries)
        self._updating_plugins = True
        for position, entry in enumerate(entries):
            name = entry.name
            ext = Path(name).suffix.lower()
            is_locked = name.casefold() in locked_lower

            item = _SortKeyTreeItem()
            # Column 0: Plugin name and real persisted activation state
            item.setText(0, name)
            # Sortierwerte vor addTopLevelItem — sonst meldet der Baum itemChanged.
            # Der Index-Text ("FE:000", leer bei inaktiv) ist nicht sortierbar.
            item.setData(0, Qt.ItemDataRole.UserRole, name.casefold())
            item.setData(2, Qt.ItemDataRole.UserRole, position)
            item.setCheckState(
                0,
                Qt.CheckState.Checked if entry.active else Qt.CheckState.Unchecked,
            )
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            if is_locked:
                item.setFlags(
                    item.flags()
                    & ~Qt.ItemFlag.ItemIsUserCheckable
                    & ~Qt.ItemFlag.ItemIsDragEnabled
                )
                font = item.font(0)
                font.setItalic(True)
                item.setFont(0, font)
                item.setForeground(0, QColor(theme_color("txt3", "#808080")))

            # Column 1: Type
            type_label = ext.lstrip(".").upper()
            item.setText(1, type_label)

            # Column 2: load index (regular or FE light-plugin slot)
            item.setText(2, indices.get(name.casefold(), ""))

            self._plugins_tree.addTopLevelItem(item)
        self._apply_plugins_sort()
        self._updating_plugins = False

    def _plugins_in_load_order(self) -> bool:
        """True, solange der Baum die Ladereihenfolge zeigt (Index aufsteigend)."""
        return self._plugins_sort == (2, Qt.SortOrder.AscendingOrder)

    def _on_plugins_sort_changed(self, column: int, order: Qt.SortOrder) -> None:
        if self._plugins_sorting:
            return
        self._plugins_sort = (column, order)
        self._apply_plugins_sort()

    def _apply_plugins_sort(self) -> None:
        """Sortiert die Anzeige; Index aufsteigend stellt die Ladereihenfolge
        ueber die gemerkte Position wieder her, ohne die Platte zu lesen."""
        column, order = self._plugins_sort
        self._plugins_sorting = True
        try:
            self._plugins_tree.sortItems(column, order)
        finally:
            self._plugins_sorting = False
        self._plugins_tree.order_locked = not self._plugins_in_load_order()

    def _on_plugin_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        """Persist user activation changes from the Plugins tab."""
        if self._updating_plugins or column != 0:
            return
        if (
            self._current_plugin is None
            or self._current_game_path is None
            or self._instance_path is None
        ):
            return

        name = item.text(0)
        writer = PluginsTxtWriter(
            self._current_plugin,
            self._current_game_path,
            self._instance_path,
            profile_name=self._current_profile_name,
            profiles_path=self._profiles_path,
        )
        _tune_for_overlay(self, writer)
        current_entries = writer.read_entries()
        primary_locked = (
            {
                plugin.casefold()
                for plugin in getattr(self._current_plugin, "PRIMARY_PLUGINS", [])
            }
            if getattr(self._current_plugin, "ForcePrimaryPluginsActive", True)
            else set()
        )
        locked = primary_locked | {
            plugin.casefold()
            for plugin in writer.implicit_plugin_names(current_entries)
        }
        if name.casefold() in locked:
            return

        changed_active = item.checkState(0) == Qt.CheckState.Checked
        entries = [
            PluginEntry(entry.name, changed_active)
            if entry.name.casefold() == name.casefold()
            else entry
            for entry in current_entries
        ]
        if writer.write_entries(entries) is not None:
            QTimer.singleShot(0, self._refresh_plugins_tab)
        else:
            QMessageBox.warning(
                self,
                tr("load_order.write_error_title"),
                _plugin_write_error_text(writer)
                or tr("load_order.sorting_failed"),
            )
            QTimer.singleShot(0, self._refresh_plugins_tab)

    def _on_plugin_order_dropped(self) -> None:
        if not self._updating_plugins:
            self._persist_plugin_tree_order()
            QTimer.singleShot(0, self._refresh_plugins_tab)

    def _persist_plugin_tree_order(self) -> bool:
        """Persist drag-and-drop order while keeping primary plugins canonical."""
        # Eine sortierte Ansicht ist nicht die Ladereihenfolge — nie schreiben
        if not self._plugins_in_load_order():
            return False
        if (
            self._current_plugin is None
            or self._current_game_path is None
            or self._instance_path is None
        ):
            return False

        tree_entries: list[PluginEntry] = []
        for index in range(self._plugins_tree.topLevelItemCount()):
            item = self._plugins_tree.topLevelItem(index)
            if item is None:
                continue
            tree_entries.append(
                PluginEntry(
                    item.text(0),
                    item.checkState(0) == Qt.CheckState.Checked,
                )
            )

        writer = PluginsTxtWriter(
            self._current_plugin,
            self._current_game_path,
            self._instance_path,
            profile_name=self._current_profile_name,
            profiles_path=self._profiles_path,
        )
        _tune_for_overlay(self, writer)
        by_key = {entry.name.casefold(): entry for entry in tree_entries}
        locked: list[PluginEntry] = []
        locked_keys: set[str] = set()
        declared_primary = (
            list(getattr(self._current_plugin, "PRIMARY_PLUGINS", []))
            if getattr(self._current_plugin, "ForcePrimaryPluginsActive", True)
            else []
        )
        declared_locked = [
            *declared_primary,
            *writer.implicit_plugin_names(tree_entries),
        ]
        for declared in declared_locked:
            key = declared.casefold()
            entry = by_key.get(key)
            if entry is not None and key not in locked_keys:
                locked.append(PluginEntry(entry.name, True))
                locked_keys.add(key)
        remaining = [
            entry for entry in tree_entries
            if entry.name.casefold() not in locked_keys
        ]
        if writer.write_entries(locked + remaining) is None:
            QMessageBox.warning(
                self,
                tr("load_order.write_error_title"),
                _plugin_write_error_text(writer)
                or tr("load_order.sorting_failed"),
            )
            return False
        return True
