"""Game-Panel: Downloads-Tab (Liste, Sortierung, Gruppen)."""

from __future__ import annotations

import configparser
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QTableWidgetItem
from PySide6.QtGui import QColor
from PySide6.QtCore import Qt, QSettings, QItemSelectionModel

from anvil.core.mod_installer import ModInstaller
from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.widgets._game_panel.helpers import _download_archive_record
from anvil.widgets._game_panel.items import _NumericSortItem


class _DownloadsMixin:
    # ── Downloads-Tab ──────────────────────────────────────────────

    def set_downloads_path(
        self,
        downloads_path: Path,
        mods_path: Path,
        profiles_path: Path | None = None,
        overwrite_path: Path | None = None,
    ) -> None:
        """Set storage paths and populate the downloads table."""
        self._downloads_path = downloads_path
        self._mods_path = mods_path
        if profiles_path is not None:
            self._profiles_path = profiles_path
        if overwrite_path is not None:
            self._overwrite_path = overwrite_path
        self.refresh_downloads()

    def _is_separator_row(self, row: int) -> bool:
        """Check if a row is a folder separator."""
        item = self._dl_table.item(row, 0)
        return bool(item and item.data(Qt.ItemDataRole.UserRole + 2))

    def _scan_archives(self, folder: Path) -> list[tuple[str, int, float, Path, bool, bool, str]]:
        """Scan a folder for archives and return metadata tuples."""
        results = []
        for entry in folder.rglob("*"):
            record = _download_archive_record(entry)
            if record is not None:
                results.append(record)
        results.sort(key=lambda t: t[0].lower())
        return results

    def refresh_downloads(self) -> None:
        """Scan .downloads/ recursively (1 level deep) and populate the table with folder separators."""
        # Reihenfolge der laufenden Downloads merken (oben nach unten) — ihre
        # Zeilen gehen gleich verloren, und _active_dl_rows zeigte sonst auf
        # fremde Archive
        shown = [
            did for did, _row in sorted(
                self._active_dl_rows.items(), key=lambda kv: kv[1])
        ]
        self._active_dl_rows = {}
        self._dl_table.setRowCount(0)
        self._dl_archives.clear()

        if not self._downloads_path or not self._downloads_path.is_dir():
            self._restore_active_download_rows(shown)
            self.downloads_scanned.emit({}, {})
            return

        from datetime import datetime

        # 1. Root-Dateien sammeln (direkte Kinder, keine Rekursion)
        root_archives = []
        for entry in self._downloads_path.iterdir():
            record = _download_archive_record(entry)
            if record is not None:
                root_archives.append(record)
        root_archives.sort(key=lambda t: t[0].lower())

        # 2. Unterordner sammeln (1 Ebene), Archive darin rekursiv
        subfolders: list[tuple[str, list]] = []
        for entry in sorted(self._downloads_path.iterdir(), key=lambda e: e.name.lower()):
            if entry.is_dir():
                folder_archives = self._scan_archives(entry)
                if folder_archives:  # Leere Ordner ignorieren
                    subfolders.append((entry.name, folder_archives))

        # 3. Gesamtzahl Zeilen berechnen (Root + pro Ordner: 1 Separator + Archive)
        total_rows = len(root_archives)
        for folder_name, folder_archives in subfolders:
            total_rows += 1 + len(folder_archives)  # 1 Separator + Archive

        # Build set of installed mod folder names for status check
        installed_names: set[str] = set()
        if self._mods_path and self._mods_path.is_dir():
            for d in self._mods_path.iterdir():
                if d.is_dir():
                    installed_names.add(d.name.lower())
                    meta_ini = d / "meta.ini"
                    if meta_ini.is_file():
                        cp = configparser.ConfigParser(interpolation=None)
                        cp.optionxform = str
                        try:
                            cp.read(str(meta_ini), encoding="utf-8")
                            dn = cp.get("installed", "name", fallback="")
                            if dn.strip():
                                installed_names.add(dn.strip().lower())
                        except Exception:
                            pass

        s = QSettings(
            str(Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf"),
            QSettings.Format.IniFormat,
        )

        self._dl_table.setRowCount(total_rows)

        row = 0

        def _insert_archive_row(row_idx, name, size, mtime, path, is_hidden, meta_installed, meta_install_file, folder_name_for_filter=""):
            """Insert a single archive row into the table."""
            self._dl_archives.append(path)

            # Name — store archive path in UserRole
            item_name = QTableWidgetItem(name)
            item_name.setData(Qt.ItemDataRole.UserRole, str(path))
            # Ordnername für Filter speichern (UserRole + 3)
            if folder_name_for_filter:
                item_name.setData(Qt.ItemDataRole.UserRole + 3, folder_name_for_filter)
            self._dl_table.setItem(row_idx, 0, item_name)

            # Size
            item_size = _NumericSortItem()
            item_size.setText(self._format_size(size))
            item_size.setData(Qt.ItemDataRole.UserRole, size)
            item_size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._dl_table.setItem(row_idx, 1, item_size)

            # Status bestimmen (installiert / nicht installiert)
            if meta_installed:
                is_installed = True
            elif meta_install_file:
                is_installed = meta_install_file.lower() in installed_names
            else:
                suggested = ModInstaller.suggest_name(path)
                is_installed = suggested.lower() in installed_names or path.stem.lower() in installed_names
            status_text = tr("game_panel.installed") if is_installed else tr("game_panel.not_installed")
            item_status = QTableWidgetItem(status_text)
            if is_installed:
                item_status.setForeground(QColor(theme_color("ok", "#4CAF50")))
            self._dl_table.setItem(row_idx, 2, item_status)

            # Auto-hide installed
            if is_installed and not is_hidden:
                hide_after = s.value("Interface/hide_downloads_after_install", False, type=bool)
                if hide_after and not self._show_hidden:
                    self._dl_table.setRowHidden(row_idx, True)

            # Date
            date_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
            item_date = QTableWidgetItem(date_str)
            item_date.setData(Qt.ItemDataRole.UserRole, mtime)
            self._dl_table.setItem(row_idx, 3, item_date)

            # Größe + Datum als Tooltip — die Spalten sind versteckt
            item_name.setToolTip(f"{self._format_size(size)} · {date_str}")

            # Hidden: grey text + hide row
            if is_hidden:
                grey = QColor(theme_color("txt3", "#808080"))
                for col in range(4):
                    ci = self._dl_table.item(row_idx, col)
                    if ci:
                        ci.setForeground(grey)
                if not self._show_hidden:
                    self._dl_table.setRowHidden(row_idx, True)

            # Base-Hidden-Flag für Text-Filter-Interop
            item_name.setData(Qt.ItemDataRole.UserRole + 1, self._dl_table.isRowHidden(row_idx))

        # 4. Root-Archive einfügen (ohne Separator)
        for (name, size, mtime, path, is_hidden, meta_installed, meta_install_file) in root_archives:
            _insert_archive_row(row, name, size, mtime, path, is_hidden, meta_installed, meta_install_file)
            row += 1

        # 5. Pro Unterordner: Separator + Archive
        for folder_name, folder_archives in subfolders:
            # Separator-Zeile — Pfeil je nach Collapse-State
            collapsed = folder_name in self._dl_collapsed
            count = len(folder_archives)
            if collapsed:
                sep_text = f"\u25B6 \U0001F4C1 {folder_name} ({count})"
            else:
                sep_text = f"\u25BC \U0001F4C1 {folder_name}"
            sep_item = QTableWidgetItem(sep_text)
            sep_item.setData(Qt.ItemDataRole.UserRole + 2, True)  # Separator-Marker
            sep_item.setData(Qt.ItemDataRole.UserRole + 3, folder_name)  # Ordnername für Collapse
            sep_item.setFlags(Qt.ItemFlag.ItemIsEnabled)  # Klickbar aber nicht selektierbar/editierbar
            sep_item.setBackground(QColor(theme_color("panel2", "#1a2a3a")))
            sep_item.setForeground(QColor(theme_color("txt", "#FFFFFF")))
            font = sep_item.font()
            font.setBold(True)
            sep_item.setFont(font)
            self._dl_table.setItem(row, 0, sep_item)
            # Leere Items für restliche Spalten mit gleichem Hintergrund
            for col in range(1, 4):
                empty = QTableWidgetItem()
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                empty.setBackground(QColor(theme_color("panel2", "#1a2a3a")))
                self._dl_table.setItem(row, col, empty)
            self._dl_table.setSpan(row, 0, 1, 4)
            row += 1

            # Archive in diesem Ordner
            for (name, size, mtime, path, is_hidden, meta_installed, meta_install_file) in folder_archives:
                _insert_archive_row(row, name, size, mtime, path, is_hidden, meta_installed, meta_install_file, folder_name)
                row += 1

        # Keine Qt-Sortierung — die Ordner-Gruppen sind eine manuelle Ordnung;
        # eine gewaehlte Sortierung stellt _sort_download_rows() unten her
        self._restore_active_download_rows(shown)

        # Spalten-Sichtbarkeit + Zeilenhöhe je nach Theme und Settings
        self._apply_tab_view_modes()

        # Text-Filter erneut anwenden nach Tabellen-Rebuild
        self._on_dl_filter_changed(self._dl_filter_edit.text())
        # Collapse-State anwenden (bleibt über Refresh erhalten)
        self._apply_dl_collapse()
        if self._dl_sort != (0, Qt.SortOrder.AscendingOrder):
            self._sort_download_rows()

        # Archivdaten fuer die Mod-Liste -- aus dem Scan oben, ohne neuen
        # Plattenzugriff. Gleicher Name mehrfach: das neueste gewinnt.
        by_file: dict[str, tuple[int, float]] = {}
        by_mod: dict[str, tuple[int, float]] = {}
        alle = list(root_archives)
        for _folder, folder_archives in subfolders:
            alle.extend(folder_archives)
        for (_name, size, mtime, path, _hidden, _installed, meta_install_file) in alle:
            key = path.name.casefold()
            if key not in by_file or by_file[key][1] < mtime:
                by_file[key] = (size, mtime)
            if meta_install_file:
                key = meta_install_file.casefold()
                if key not in by_mod or by_mod[key][1] < mtime:
                    by_mod[key] = (size, mtime)
        self.downloads_scanned.emit(by_file, by_mod)

    def _restore_active_download_rows(self, shown: list[int]) -> None:
        """Laufende Downloads dieses Download-Ordners wieder oben einfuegen.

        Ein Download einer anderen Instanz bekommt hier keine Zeile — sein
        Archiv waere sonst in dieser Liste installier- und loeschbar. Beim
        Zurueckwechseln ist er wieder da, solange er laeuft.
        """
        running = {
            task.download_id
            for task in self._download_manager.active_downloads()
            # "pending" hat noch keine Zeile, die kommt mit download_started
            if task.status == "downloading"
            and self._in_downloads_folder(task.save_path)
        }
        # Bisher gezeigte in ihrer Reihenfolge, der Rest wie beim Start: neueste oben
        order = [did for did in shown if did in running]
        order += sorted(running.difference(order), reverse=True)
        for download_id in reversed(order):
            self._insert_active_download_row(download_id)

    def _in_downloads_folder(self, path: Path) -> bool:
        if not self._downloads_path:
            return False
        try:
            return Path(path).parent.resolve().is_relative_to(
                self._downloads_path.resolve())
        except (OSError, RuntimeError):
            return False

    def _on_dl_sort_changed(self, column: int, order: Qt.SortOrder) -> None:
        self._dl_sort = (column, order)
        self._sort_download_rows()

    def _sort_download_rows(self) -> None:
        """Sortiert die Archive innerhalb ihrer Ordner-Gruppe, an Ort und Stelle.

        Trennzeilen bleiben stehen (ihr Span haengt an der Zeilennummer),
        Zeilen laufender Downloads auch (_active_dl_rows zeigt auf sie).
        Die Sichtbarkeit wandert mit: _apply_dl_collapse fasst basis-versteckte
        Zeilen nicht an.
        """
        table = self._dl_table
        column, order = self._dl_sort
        descending = order == Qt.SortOrder.DescendingOrder
        selected = {
            self._get_dl_archive_path(idx.row())
            for idx in table.selectedIndexes()
        }
        selected.discard(None)
        fixed = set(self._active_dl_rows.values())
        segments: list[list[int]] = [[]]
        for r in range(table.rowCount()):
            if self._is_separator_row(r):
                segments.append([])
            elif r not in fixed:
                segments[-1].append(r)

        table.clearSelection()
        table.setUpdatesEnabled(False)
        try:
            for rows in segments:
                if len(rows) < 2:
                    continue
                with_value = []
                without_value = []
                for r in rows:
                    name_item = table.item(r, 0)
                    name = name_item.text().lower() if name_item else ""
                    key_item = table.item(r, column)
                    if key_item is None:
                        value = None
                    elif column in (1, 3):
                        value = key_item.data(Qt.ItemDataRole.UserRole)
                    else:
                        value = key_item.text().lower()
                    entry = (
                        value, name,
                        [table.takeItem(r, c) for c in range(table.columnCount())],
                        table.isRowHidden(r),
                    )
                    (without_value if value is None else with_value).append(entry)
                with_value.sort(key=lambda e: (e[0], e[1]), reverse=descending)
                for slot, (_value, _name, items, hidden) in zip(
                    rows, with_value + without_value
                ):
                    for c, item in enumerate(items):
                        if item is not None:
                            table.setItem(slot, c, item)
                    table.setRowHidden(slot, hidden)
            self._apply_dl_collapse()
            if selected:
                flags = (
                    QItemSelectionModel.SelectionFlag.Select
                    | QItemSelectionModel.SelectionFlag.Rows
                )
                for r in range(table.rowCount()):
                    if self._get_dl_archive_path(r) in selected:
                        table.selectionModel().select(
                            table.model().index(r, 0), flags)
        finally:
            table.setUpdatesEnabled(True)

    def _get_dl_archive_path(self, row: int) -> str | None:
        """Get archive path from the name column's UserRole data."""
        item = self._dl_table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_dl_cell_clicked(self, row: int, col: int) -> None:
        """Toggle collapse/expand when clicking a separator row."""
        if not self._is_separator_row(row):
            return
        item = self._dl_table.item(row, 0)
        if item is None:
            return
        folder_name = item.data(Qt.ItemDataRole.UserRole + 3)
        if not folder_name:
            return

        if folder_name in self._dl_collapsed:
            self._dl_collapsed.discard(folder_name)
        else:
            self._dl_collapsed.add(folder_name)

        self._apply_dl_collapse()

    def _apply_dl_collapse(self) -> None:
        """Zentrale Visibility-Steuerung: base-hidden, collapse, filter.
        Eine Zeile ist nur sichtbar wenn alle 3 Ebenen 'sichtbar' sagen.
        """
        needle = self._dl_filter_edit.text().strip().lower()
        current_folder = ""
        current_collapsed = False

        for row in range(self._dl_table.rowCount()):
            item = self._dl_table.item(row, 0)
            if item is None:
                continue

            if item.data(Qt.ItemDataRole.UserRole + 2):
                # Separator-Zeile — State + Text aktualisieren
                folder_name = item.data(Qt.ItemDataRole.UserRole + 3) or ""
                current_folder = folder_name
                current_collapsed = folder_name in self._dl_collapsed

                # Kinder zählen
                child_count = 0
                for peek in range(row + 1, self._dl_table.rowCount()):
                    peek_item = self._dl_table.item(peek, 0)
                    if peek_item and peek_item.data(Qt.ItemDataRole.UserRole + 2):
                        break
                    child_count += 1

                if current_collapsed:
                    item.setText(f"\u25B6 \U0001F4C1 {folder_name} ({child_count})")
                else:
                    item.setText(f"\u25BC \U0001F4C1 {folder_name}")

                # Separator sichtbar wenn ≥1 Kind nicht base-hidden (+ Filter-Match)
                has_any_child = False
                for peek in range(row + 1, self._dl_table.rowCount()):
                    peek_item = self._dl_table.item(peek, 0)
                    if peek_item is None:
                        continue
                    if peek_item.data(Qt.ItemDataRole.UserRole + 2):
                        break
                    if peek_item.data(Qt.ItemDataRole.UserRole + 1):
                        continue  # base-hidden
                    if needle:
                        name = peek_item.text().lower()
                        folder = (peek_item.data(Qt.ItemDataRole.UserRole + 3) or "").lower()
                        if needle in name or (folder and needle in folder):
                            has_any_child = True
                            break
                    else:
                        has_any_child = True
                        break
                self._dl_table.setRowHidden(row, not has_any_child)
                continue

            # ── Archiv-Zeile: 3 Ebenen prüfen ──

            # Ebene 1: Base-hidden (meta-hidden, auto-hide installed)
            if item.data(Qt.ItemDataRole.UserRole + 1):
                continue  # bleibt versteckt, nicht anfassen

            # Ebene 2: Collapse (nur wenn kein Filter aktiv)
            if current_collapsed and not needle:
                self._dl_table.setRowHidden(row, True)
                continue

            # Ebene 3: Filter
            if needle:
                name = item.text().lower()
                folder = (item.data(Qt.ItemDataRole.UserRole + 3) or "").lower()
                visible = needle in name or (folder and needle in folder)
                self._dl_table.setRowHidden(row, not visible)
            else:
                # Nicht base-hidden, nicht collapsed, kein Filter → SICHTBAR
                self._dl_table.setRowHidden(row, False)

    def _on_dl_double_click(self, row: int, _col: int) -> None:
        """Double-click on a download row → install it."""
        if self._is_separator_row(row):
            return
        path = self._get_dl_archive_path(row)
        if path:
            # Skip files still being downloaded
            if Path(str(path) + ".part").exists():
                return
            self.install_requested.emit([path])

    def _read_meta_mod_id(self, archive_path: str) -> str | None:
        """Read modID from the .meta file next to an archive."""
        meta = Path(archive_path + ".meta")
        if not meta.is_file():
            return None
        cp = configparser.ConfigParser(interpolation=None)
        try:
            cp.read(str(meta), encoding="utf-8")
        except Exception:
            return None
        mod_id = cp.get("General", "modID", fallback=None)
        if mod_id and mod_id.strip():
            return mod_id.strip()
        return None

    def _get_meta_path(self, archive_path: str) -> Path | None:
        """Return the .meta file path if it exists."""
        meta = Path(archive_path + ".meta")
        return meta if meta.is_file() else None

    def set_nexus_api_available(self, available: bool) -> None:
        """Set whether Nexus API key is configured (for context menu state)."""
        self._has_nexus_api_key = available

    def update_download_tooltip(self, archive_path: str, tooltip: str) -> None:
        """Set tooltip on the download row matching archive_path."""
        for row in range(self._dl_table.rowCount()):
            item = self._dl_table.item(row, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == archive_path:
                item.setToolTip(tooltip)
                break
