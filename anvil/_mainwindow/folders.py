"""Hauptfenster: Ordner öffnen."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox
from anvil.core.subprocess_env import host_open_path
from anvil.core.base_dir import anvil_base_paths
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths


class _FoldersMixin:
    def _open_mods_folder(self) -> None:
        """Open the mods folder in file manager."""
        if not self._current_instance_path:
            return
        path = _active_instance_paths(self).mods
        if path.is_dir():
            host_open_path(str(path))

    def _open_game_folder(self) -> None:
        """Open the game installation folder in file manager."""
        if not self._current_game_path:
            return
        if self._current_game_path.is_dir():
            host_open_path(str(self._current_game_path))

    def _open_mygames_folder(self) -> None:
        """Open the My Games folder in file manager."""
        if not self._current_plugin:
            return
        if hasattr(self._current_plugin, "gameDocumentsDirectory"):
            path = self._current_plugin.gameDocumentsDirectory()
            if path and path.is_dir():
                host_open_path(str(path))

    def _open_saves_folder(self) -> None:
        """Open the save game directory in file manager."""
        if not self._current_plugin:
            return
        if hasattr(self._current_plugin, "gameSavesDirectory"):
            path = self._current_plugin.gameSavesDirectory()
            if path and path.is_dir():
                host_open_path(str(path))
            else:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.information(
                    self, tr("dialog.saves_not_found_title"),
                    tr("dialog.saves_not_found_message"),
                )

    def _open_ini_folder(self) -> None:
        """Open the INI folder in file manager (same as My Games for most games)."""
        if not self._current_plugin:
            return
        if hasattr(self._current_plugin, "gameDocumentsDirectory"):
            path = self._current_plugin.gameDocumentsDirectory()
            if path and path.is_dir():
                host_open_path(str(path))

    def _open_instance_folder(self) -> None:
        """Open the instance folder in file manager."""
        if not self._current_instance_path:
            return
        if self._current_instance_path.is_dir():
            host_open_path(str(self._current_instance_path))

    def _open_profile_folder(self) -> None:
        """Open the profile folder in file manager."""
        if not self._current_profile_path:
            return
        if self._current_profile_path.is_dir():
            host_open_path(str(self._current_profile_path))

    def _open_downloads_folder(self) -> None:
        """Open the downloads folder in file manager."""
        if not self._current_instance_path:
            return
        path = _active_instance_paths(self).downloads
        if path.is_dir():
            host_open_path(str(path))

    def _open_ao_install_folder(self) -> None:
        """Open the Anvil Organizer installation folder in file manager."""
        from anvil.core.resource_path import get_anvil_base
        path = get_anvil_base().parent
        if path.is_dir():
            host_open_path(str(path))

    def _open_ao_plugins_folder(self) -> None:
        """Open the Anvil Organizer plugins folder in file manager."""
        from anvil.core.resource_path import get_anvil_base
        path = get_anvil_base() / "plugins"
        if path.is_dir():
            host_open_path(str(path))

    def _open_ao_logs_folder(self) -> None:
        """Open the Anvil Organizer logs folder in file manager."""
        path = anvil_base_paths().logs
        if path.is_dir():
            host_open_path(str(path))
            return
        QMessageBox.warning(
            self,
            tr("dialog.warning"),
            tr("storage.base_unavailable", path=str(path.parent)),
        )
