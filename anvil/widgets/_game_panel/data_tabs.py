"""Game-Panel: Daten- und Spielstand-Tab."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QTreeWidgetItem
from PySide6.QtCore import Qt

from anvil.core.subprocess_env import host_open_path
from anvil.core.translator import tr
from anvil.widgets._game_panel.items import _FOLDER_ROLE, _SortKeyTreeItem


class _DataTabsMixin:
    def _on_explore_virtual_folder(self) -> None:
        """Open the .mods/ directory in the file manager."""
        mods_path = getattr(self, "_mods_path", None)
        if mods_path and mods_path.is_dir():
            host_open_path(str(mods_path))

    def set_virtual_files(self, file_owners: dict | None) -> None:
        """Files the active mods would deploy, mapped to their owners.

        Priority order, last entry wins.  Passing None falls back to
        showing the game directory alone.
        """
        self._virtual_files = file_owners or {}
        self._populate_data_tree(self._current_game_path)

    def _populate_data_tree(self, game_path: Path | None) -> None:
        """Show the game directory plus what the mods would deploy into it."""
        # Beim Befuellen nicht sortieren — danach einmal nach dem Pfeil
        self._data_tree.setSortingEnabled(False)
        try:
            self._fill_data_tree(game_path)
        finally:
            self._data_tree.setSortingEnabled(True)

    def _fill_data_tree(self, game_path: Path | None) -> None:
        self._data_tree.clear()

        if game_path is None or not game_path.is_dir():
            QTreeWidgetItem(self._data_tree, [tr("game_panel.dir_not_available"), "", "", "", ""])
            return

        try:
            entries = sorted(game_path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            QTreeWidgetItem(self._data_tree, [tr("game_panel.read_error"), "", "", "", ""])
            return

        # Roll the mods' file lists up to top level: name -> owning mods.
        # Schluessel ohne Ruecksicht auf die Schreibweise -- der Deployer
        # legt "meshes" und "Meshes" in denselben Ordner, sonst stuende der
        # echte Ordner ohne Besitzer da und daneben eine Zeile fuer einen
        # Ordner, der nie entsteht.
        virtual_dirs: dict[str, set[str]] = {}
        virtual_files: dict[str, list[str]] = {}
        anzeige: dict[str, str] = {}
        for rel, owners in getattr(self, "_virtual_files", {}).items():
            head, _, tail = str(rel).partition("/")
            schluessel = head.lower()
            anzeige.setdefault(schluessel, head)
            if tail:
                virtual_dirs.setdefault(schluessel, set()).update(owners)
            else:
                virtual_files[schluessel] = list(owners)

        on_disk: set[str] = set()
        for entry in entries:
            on_disk.add(entry.name.lower())
            try:
                if entry.is_dir():
                    item = _SortKeyTreeItem(self._data_tree, [
                        entry.name,
                        self._owner_label(
                            sorted(virtual_dirs.get(entry.name.lower(), ()))
                        ),
                        tr("game_panel.folder"), "-", "-",
                    ])
                    self._set_data_sort_keys(item, entry.name, True, -1)
                else:
                    st_size = entry.stat().st_size
                    size = self._format_size(st_size)
                    owners = virtual_files.get(entry.name.lower(), [])
                    item = _SortKeyTreeItem(self._data_tree, [
                        entry.name,
                        self._owner_label(owners) or tr("game_panel.unmanaged"),
                        "", size, "",
                    ])
                    self._set_data_sort_keys(item, entry.name, False, st_size)
            except OSError:
                continue

        # Entries that only exist once the mods are deployed
        pending = sorted(
            (set(virtual_dirs) | set(virtual_files)) - on_disk,
            key=str.lower,
        )
        for name in pending:
            is_dir = name in virtual_dirs
            owners = sorted(virtual_dirs[name]) if is_dir else virtual_files[name]
            item = _SortKeyTreeItem(self._data_tree, [
                anzeige.get(name, name),
                self._owner_label(owners),
                tr("game_panel.folder") if is_dir else "",
                "-", "-",
            ])
            self._set_data_sort_keys(item, anzeige.get(name, name), is_dir, -1)

    @staticmethod
    def _set_data_sort_keys(
        item: QTreeWidgetItem, name: str, is_dir: bool, size: int,
    ) -> None:
        """Ordner vor Dateien in jeder Spalte; Groesse in Bytes ("-" = -1)."""
        item.setData(0, _FOLDER_ROLE, is_dir)
        item.setData(0, Qt.ItemDataRole.UserRole, name.casefold())
        item.setData(3, Qt.ItemDataRole.UserRole, size)

    @staticmethod
    def _owner_label(owners) -> str:
        """Format the owning mods for the data tree's Mod column."""
        owners = list(owners)
        if not owners:
            return ""
        if len(owners) == 1:
            return owners[0]
        # Highest priority last — that one wins on conflict
        return f"{owners[-1]} (+{len(owners) - 1})"

    # ── Saves-Tab helpers ────────────────────────────────────────

    def _populate_saves_tree(self, saves_dir: Path, game_plugin) -> None:
        """Fill the saves tree with save-game files from *saves_dir*."""
        # Beim Befuellen nicht sortieren — danach einmal nach dem Pfeil
        self._saves_tree.setSortingEnabled(False)
        try:
            self._fill_saves_tree(saves_dir, game_plugin)
        finally:
            self._saves_tree.setSortingEnabled(True)

    def _fill_saves_tree(self, saves_dir: Path, game_plugin) -> None:
        self._saves_tree.clear()
        saves = game_plugin.listSaves(saves_dir) if game_plugin else []
        if not saves:
            item = QTreeWidgetItem(self._saves_tree, [tr("game_panel.saves_empty"), "", ""])
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self._saves_count_label.setText(tr("game_panel.saves_count", count=0))
            return
        for p in saves:
            try:
                if p.is_dir():
                    sav_file = p / "sav.dat"
                    st = sav_file.stat() if sav_file.exists() else p.stat()
                else:
                    st = p.stat()
                dt = datetime.fromtimestamp(st.st_mtime).strftime("%d.%m.%Y %H:%M")
                sz = self._format_size(st.st_size)
                mtime, size = st.st_mtime, st.st_size
            except OSError:
                dt, sz = "—", "—"
                mtime, size = 0.0, -1
            it = _SortKeyTreeItem(self._saves_tree, [p.name, dt, sz])
            # Datumstext sortiert alphabetisch falsch — Rohwerte fuer Qt
            it.setData(0, Qt.ItemDataRole.UserRole, p.name.casefold())
            it.setData(1, Qt.ItemDataRole.UserRole, mtime)
            it.setData(2, Qt.ItemDataRole.UserRole, size)
            # Größe als Tooltip — die Spalte ist versteckt
            it.setToolTip(0, sz)
        self._saves_count_label.setText(tr("game_panel.saves_count", count=len(saves)))

    def _on_open_saves_folder(self) -> None:
        """Open the saves directory in the system file manager."""
        saves_dir = getattr(self, "_current_saves_dir", None)
        if saves_dir and saves_dir.is_dir():
            host_open_path(str(saves_dir))

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        """Format file size in human-readable form."""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        if size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.2f} KB"
        if size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.2f} MB"
        return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
