"""Hauptfenster: Mod-Gruppen und Trenner auf-/zuklappen."""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QMessageBox
from anvil.core.ui_helpers import get_text_input
from anvil.core.translator import tr


class _GroupsMixin:
    # ── Group context menu actions ──────────────────────────────────

    def _get_separator_for_row(self, source_row: int) -> str:
        """Find the separator folder_name that contains the given row.
        Ein Unter-Trenner ist ebenfalls eine Grenze fuer Gruppen."""
        model = self._mod_list_view.source_model()
        for i in range(source_row, -1, -1):
            if i < len(model._rows) and (model._rows[i].is_separator
                                         or model._rows[i].is_subseparator):
                return model._rows[i].folder_name
        return ""

    def _ctx_create_group(self, source_rows: list[int]) -> None:
        """Create a new group from selected mods."""
        if len(source_rows) < 2:
            return

        model = self._mod_list_view.source_model()

        # Validate: all mods must be in the same separator
        sep_names = set()
        folder_names = []
        for row in source_rows:
            if row >= len(model._rows):
                return
            if model._rows[row].is_separator or model._rows[row].is_subseparator:
                return
            sep = self._get_separator_for_row(row)
            sep_names.add(sep)
            folder_names.append(model._rows[row].folder_name)

        if len(sep_names) > 1:
            QMessageBox.warning(
                self, tr("dialog.create_group_title"),
                tr("dialog.group_cross_separator"),
            )
            return

        name, ok = get_text_input(
            self, tr("dialog.create_group_title"), tr("dialog.create_group_prompt"),
        )
        if not ok or not name.strip():
            return
        name = name.strip()

        if self._group_manager.group_exists(name):
            QMessageBox.warning(
                self, tr("dialog.create_group_title"),
                tr("dialog.group_name_exists"),
            )
            return

        self._group_manager.create_group(name, folder_names)
        self._reload_mod_list()
        self.statusBar().showMessage(tr("context.create_group").replace("...", f": {name}"), 5000)

    def _ctx_dissolve_group(self, group_name: str) -> None:
        """Dissolve a group, keeping mods in place."""
        if not group_name:
            return

        reply = QMessageBox.question(
            self, tr("context.dissolve_group"),
            tr("dialog.dissolve_confirm", name=group_name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._group_manager.dissolve_group(group_name)
        self._reload_mod_list()

    def _ctx_rename_group(self, group_name: str) -> None:
        """Rename a group."""
        if not group_name:
            return

        new_name, ok = get_text_input(
            self, tr("dialog.rename_group_title"), tr("dialog.rename_group_prompt"),
            text=group_name,
        )
        if not ok or not new_name.strip():
            return
        new_name = new_name.strip()

        if new_name == group_name:
            return

        if self._group_manager.group_exists(new_name):
            QMessageBox.warning(
                self, tr("dialog.rename_group_title"),
                tr("dialog.group_name_exists"),
            )
            return

        self._group_manager.rename_group(group_name, new_name)
        self._reload_mod_list()

    def _ctx_group_color(self, group_name: str) -> None:
        """Change group color."""
        if not group_name:
            return

        from PySide6.QtWidgets import QColorDialog

        current = QColor(self._group_manager.get_group_color(group_name))
        color = QColorDialog.getColor(
            current, self, tr("context.group_color"),
            QColorDialog.ColorDialogOption.DontUseNativeDialog)
        if color.isValid():
            self._group_manager.set_color(group_name, color.name())
            self._reload_mod_list()

    def _ctx_add_to_group(self, source_row: int, group_name: str) -> None:
        """Add a mod to an existing group."""
        model = self._mod_list_view.source_model()
        if source_row >= len(model._rows):
            return
        folder_name = model._rows[source_row].folder_name

        current_group = self._group_manager.get_group_for_mod(folder_name)
        if current_group == group_name:
            QMessageBox.information(
                self, tr("context.add_to_group"),
                tr("dialog.group_already_member", mod=folder_name, group=group_name),
            )
            return

        # Validate same separator as group head
        members = self._group_manager.get_members(group_name)
        if members:
            head_folder = members[0]
            mod_sep = self._get_separator_for_row(source_row)
            head_sep = ""
            for i, r in enumerate(model._rows):
                if r.folder_name == head_folder:
                    head_sep = self._get_separator_for_row(i)
                    break
            if head_sep != mod_sep:
                QMessageBox.warning(
                    self, tr("context.add_to_group"),
                    tr("dialog.group_cross_separator"),
                )
                return

        self._group_manager.add_member(group_name, folder_name)
        self._reload_mod_list()

    def _ctx_remove_from_group(self, source_rows: list[int]) -> None:
        """Remove mods from their groups."""
        model = self._mod_list_view.source_model()
        for row in source_rows:
            if row < len(model._rows):
                folder_name = model._rows[row].folder_name
                self._group_manager.remove_member(folder_name)
        self._reload_mod_list()

    def _collapse_all_separators(self) -> None:
        """Collapse all separators in the mod list."""
        tree = self._mod_list_view._tree
        source = self._mod_list_view.source_model()

        # Collect all separator folder names
        separator_folders: set[str] = set()
        for row in range(source.rowCount()):
            row_data = source._rows[row]
            if row_data.is_separator or getattr(row_data, "is_subseparator", False):
                separator_folders.add(row_data.folder_name)

        # Add all to collapsed set
        if getattr(self, "_bl_view", False):        # Körper offen: Default behält seine
            separator_folders |= tree._collapsed_separators
        tree._collapsed_separators = separator_folders
        tree._apply_separator_filter()
        self.statusBar().showMessage(tr("status.separators_collapsed", count=len(separator_folders)), 3000)

    def _expand_all_separators(self) -> None:
        """Expand all separators in the mod list."""
        tree = self._mod_list_view._tree
        if getattr(self, "_bl_view", False):
            tree._collapsed_separators -= {r.folder_name for r in self._mod_list_view.source_model()._rows}
        else:
            tree._collapsed_separators.clear()
        tree._apply_separator_filter()
        self.statusBar().showMessage(tr("status.separators_expanded"), 3000)
