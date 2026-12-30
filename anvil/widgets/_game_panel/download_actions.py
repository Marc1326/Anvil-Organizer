"""Game-Panel: Downloads ausblenden, loeschen, Kontextmenue und Download-Manager."""

from __future__ import annotations

import configparser
import os
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QTableWidgetItem, QMenu, QMessageBox
from PySide6.QtCore import Qt

from anvil.core.subprocess_env import host_open_url, host_open_path
from anvil.core.download_manager import DownloadManager
from anvil.core.translator import tr
from anvil.styles.live import color_item


class _DownloadActionsMixin:
    def _bulk_delete_by_status(self, filter_status: str | None) -> None:
        """Delete archives filtered by status column. None = all."""
        installed_text = tr("game_panel.installed")
        not_installed_text = tr("game_panel.not_installed")
        paths: list[str] = []
        for row in range(self._dl_table.rowCount()):
            if self._is_separator_row(row):
                continue
            if filter_status is not None:
                status_item = self._dl_table.item(row, 2)
                if not status_item or status_item.text() != filter_status:
                    continue
            p = self._get_dl_archive_path(row)
            if p:
                paths.append(p)
        if not paths:
            return
        count = len(paths)
        if filter_status == installed_text:
            msg = tr("game_panel.delete_confirm_installed", count=count)
        elif filter_status == not_installed_text:
            msg = tr("game_panel.delete_confirm_uninstalled", count=count)
        else:
            msg = tr("game_panel.delete_confirm_all", count=count)
        answer = QMessageBox.question(
            self, tr("game_panel.delete_confirm_title"), msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            for p in paths:
                try:
                    os.remove(p)
                except OSError:
                    pass
                # Also remove .meta file
                meta = p + ".meta"
                try:
                    os.remove(meta)
                except OSError:
                    pass
            self.refresh_downloads()

    # ── Hide/Un-Hide ─────────────────────────────────────────────

    def _on_dl_filter_changed(self, text: str) -> None:
        """Filter-Änderung → _apply_dl_collapse() steuert alle Visibility-Ebenen."""
        self._apply_dl_collapse()

    def _on_toggle_hidden(self, state: int) -> None:
        """Toggle visibility of hidden downloads."""
        self._show_hidden = bool(state)
        self.refresh_downloads()

    def _is_row_hidden(self, row: int) -> bool:
        """Check if a download row is marked as hidden in its .meta file."""
        path = self._get_dl_archive_path(row)
        if not path:
            return False
        meta = Path(path + ".meta")
        if not meta.is_file():
            return False
        cp = configparser.ConfigParser(interpolation=None)
        try:
            cp.read(str(meta), encoding="utf-8")
            return cp.getboolean("General", "removed", fallback=False)
        except Exception:
            return False

    def _set_hidden(self, row: int, hidden: bool) -> None:
        """Write removed=true/false to .meta file and update row visibility."""
        path = self._get_dl_archive_path(row)
        if not path:
            return
        meta_path = Path(path + ".meta")
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str  # CamelCase-Keys beibehalten
        if meta_path.is_file():
            try:
                cp.read(str(meta_path), encoding="utf-8")
            except Exception:
                pass
        if not cp.has_section("General"):
            cp.add_section("General")
        cp.set("General", "removed", str(hidden).lower())
        try:
            with open(meta_path, "w", encoding="utf-8") as f:
                cp.write(f)
        except OSError:
            pass

    def _bulk_hide_by_status(self, filter_status: str | None, hidden: bool) -> None:
        """Batch hide/unhide downloads filtered by status column."""
        for row in range(self._dl_table.rowCount()):
            if self._is_separator_row(row):
                continue
            if filter_status is not None:
                status_item = self._dl_table.item(row, 2)
                if not status_item or status_item.text() != filter_status:
                    continue
            self._set_hidden(row, hidden)
        self.refresh_downloads()

    def _on_dl_context_menu(self, pos) -> None:
        """Rechtsklick-Kontextmenue fuer die Download-Tabelle."""
        # Collect all selected archive paths (Separator-Zeilen filtern)
        selected_rows = sorted({idx.row() for idx in self._dl_table.selectedIndexes()})
        selected_rows = [r for r in selected_rows if not self._is_separator_row(r)]
        paths: list[str] = []
        for r in selected_rows:
            p = self._get_dl_archive_path(r)
            if p:
                paths.append(p)
        if not paths:
            return

        first = paths[0]
        meta_path = self._get_meta_path(first)
        mod_id = self._read_meta_mod_id(first)

        menu = QMenu(self)

        # ── Group 1: Install ──
        act_install = menu.addAction(tr("game_panel.install"))
        # Nur bei eingeschaltetem Kleiderschrank
        schrank: dict = {}
        faecher = getattr(self, "wardrobe_menu_groups", lambda: [])()
        if faecher:
            unter = menu.addMenu(tr("game_panel.install_to_wardrobe"))
            schrank[unter.addAction(tr("game_panel.wardrobe_auto"))] = ""
            unter.addSeparator()
            for anzeige, fach in faecher:
                schrank[unter.addAction(anzeige.replace("&", "&&"))] = fach
        act_preset = None
        arten = (self._current_plugin.get_preset_kinds()
                 if self._current_plugin is not None
                 and hasattr(self._current_plugin, "get_preset_kinds") else [])
        if arten and getattr(self, "preset_menu_allowed", lambda: False)():
            act_preset = menu.addAction(tr("game_panel.install_as_preset", kind=arten[0].label))

        menu.addSeparator()

        # ── Group 2: Open / Nexus ──
        act_nexus = menu.addAction(tr("game_panel.visit_nexus"))
        act_nexus.setEnabled(mod_id is not None)
        act_query = None
        if len(paths) == 1:
            act_query = menu.addAction(tr("game_panel.query_nexus_info"))
            act_query.setEnabled(self._has_nexus_api_key)
        act_open = menu.addAction(tr("game_panel.open_file"))
        act_meta = menu.addAction(tr("game_panel.open_meta"))
        act_meta.setEnabled(meta_path is not None)

        menu.addSeparator()

        # ── Group 3: Show in folder ──
        act_show = menu.addAction(tr("game_panel.show_in_downloads"))

        menu.addSeparator()

        # ── Group 4: Delete / Hide/Un-Hide ──
        act_delete = menu.addAction(tr("game_panel.delete"))
        first_hidden = self._is_row_hidden(selected_rows[0])
        act_hide = act_unhide = None
        if first_hidden:
            act_unhide = menu.addAction(tr("game_panel.unhide"))
        else:
            act_hide = menu.addAction(tr("game_panel.hide"))

        menu.addSeparator()

        # ── Group 5: Bulk delete ──
        act_del_installed = menu.addAction(tr("game_panel.delete_installed"))
        act_del_uninstalled = menu.addAction(tr("game_panel.delete_uninstalled"))
        act_del_all = menu.addAction(tr("game_panel.delete_all"))

        menu.addSeparator()

        # ── Group 6: Bulk hide/unhide ──
        act_hide_installed = act_hide_uninstalled = act_hide_all = None
        act_unhide_all = None
        if self._show_hidden:
            act_unhide_all = menu.addAction(tr("game_panel.unhide_all"))
        act_hide_installed = menu.addAction(tr("game_panel.hide_installed"))
        act_hide_uninstalled = menu.addAction(tr("game_panel.hide_uninstalled"))
        act_hide_all = menu.addAction(tr("game_panel.hide_all"))

        chosen = menu.exec(self._dl_table.viewport().mapToGlobal(pos))
        if chosen is None:
            return

        if chosen == act_install:
            self.install_requested.emit(paths)
        elif chosen in schrank:
            self.install_wardrobe_requested.emit(paths, schrank[chosen])
        elif act_preset is not None and chosen == act_preset:
            self.install_preset_requested.emit(paths)
        elif chosen == act_nexus:
            game = (getattr(self._current_plugin, "GameNexusName", "")
                    or self._current_short_name or "site")
            host_open_url(f"https://www.nexusmods.com/{game}/mods/{mod_id}")
        elif act_query and chosen == act_query:
            self.dl_query_info_requested.emit(first)
        elif chosen == act_open:
            host_open_path(first)
        elif chosen == act_meta:
            host_open_path(str(meta_path))
        elif chosen == act_show:
            host_open_path(str(Path(first).parent))
        elif chosen == act_delete:
            count = len(paths)
            if count == 1:
                msg = tr("game_panel.delete_confirm_single", name=Path(first).name)
            else:
                msg = tr("game_panel.delete_confirm_multi", count=count)
            answer = QMessageBox.question(
                self, tr("game_panel.delete_confirm_title"), msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                for p in paths:
                    try:
                        os.remove(p)
                    except OSError:
                        pass
                    # Also remove .meta file
                    meta = p + ".meta"
                    try:
                        os.remove(meta)
                    except OSError:
                        pass
                self.refresh_downloads()
        elif chosen == act_hide:
            for r in selected_rows:
                self._set_hidden(r, True)
            self.refresh_downloads()
        elif chosen == act_unhide:
            for r in selected_rows:
                self._set_hidden(r, False)
            self.refresh_downloads()
        elif chosen == act_del_installed:
            self._bulk_delete_by_status(tr("game_panel.installed"))
        elif chosen == act_del_uninstalled:
            self._bulk_delete_by_status(tr("game_panel.not_installed"))
        elif chosen == act_del_all:
            self._bulk_delete_by_status(None)
        elif chosen == act_hide_installed:
            self._bulk_hide_by_status(tr("game_panel.installed"), True)
        elif chosen == act_hide_uninstalled:
            self._bulk_hide_by_status(tr("game_panel.not_installed"), True)
        elif chosen == act_hide_all:
            self._bulk_hide_by_status(None, True)
        elif chosen == act_unhide_all:
            self._bulk_hide_by_status(None, False)

    # ── Download manager integration ──────────────────────────────────

    def download_manager(self) -> DownloadManager:
        """Return the DownloadManager instance."""
        return self._download_manager

    def _on_dm_started(self, download_id: int) -> None:
        """Insert a new row at the top of the downloads table for an active download."""
        task = self._download_manager.get_task(download_id)
        # Wartender Download einer anderen Instanz: keine Zeile, wie beim Neuaufbau
        if task is None or not self._in_downloads_folder(task.save_path):
            return
        self._insert_active_download_row(download_id)

    def _insert_active_download_row(self, download_id: int) -> None:
        """Zeile eines laufenden Downloads oben einfuegen und zuordnen."""
        task = self._download_manager.get_task(download_id)
        if not task:
            return

        row = 0
        self._dl_table.insertRow(row)

        item_name = QTableWidgetItem(task.display_name())
        item_name.setData(Qt.ItemDataRole.UserRole, str(task.save_path))
        self._dl_table.setItem(row, 0, item_name)

        item_size = QTableWidgetItem("—")
        item_size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._dl_table.setItem(row, 1, item_size)

        item_status = QTableWidgetItem(tr("game_panel.downloading"))
        color_item(item_status, "accent", "#42A5F5")
        self._dl_table.setItem(row, 2, item_status)

        self._dl_table.setItem(row, 3, QTableWidgetItem("—"))

        # Shift existing active row mappings down
        new_map = {}
        for did, r in self._active_dl_rows.items():
            new_map[did] = r + 1
        self._active_dl_rows = new_map
        self._active_dl_rows[download_id] = row
        # Keine Qt-Sortierung — sonst springt der laufende Download von Zeile 0
        # weg; _sort_download_rows() laesst diese Zeilen stehen

    def _on_dm_progress(self, download_id: int, percent: float, speed_str: str) -> None:
        """Update progress for an active download row."""
        row = self._active_dl_rows.get(download_id)
        if row is None:
            return
        task = self._download_manager.get_task(download_id)
        if not task:
            return

        status_item = self._dl_table.item(row, 2)
        if status_item:
            status_item.setText(f"{percent:.0f}% — {speed_str}")

        size_item = self._dl_table.item(row, 1)
        if size_item and task.bytes_total > 0:
            size_item.setText(self._format_size(task.bytes_total))

    def _on_dm_finished(self, download_id: int, save_path: str) -> None:
        """Mark a download as finished and refresh the downloads table."""
        row = self._active_dl_rows.pop(download_id, None)
        if row is not None:
            status_item = self._dl_table.item(row, 2)
            if status_item:
                status_item.setText(tr("game_panel.not_installed"))
                color_item(status_item, "txt", "#FFFFFF")

            # Update date column
            from datetime import datetime
            date_item = self._dl_table.item(row, 3)
            if date_item:
                date_item.setText(datetime.now().strftime("%Y-%m-%d %H:%M"))

    def _on_dm_error(self, download_id: int, message: str) -> None:
        """Mark a download as failed."""
        row = self._active_dl_rows.pop(download_id, None)
        if row is not None:
            status_item = self._dl_table.item(row, 2)
            if status_item:
                status_item.setText(tr("game_panel.error_prefix", message=message))
                color_item(status_item, "", "#F44336")
