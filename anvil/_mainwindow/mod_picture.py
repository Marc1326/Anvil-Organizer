"""Hauptfenster: Vorschaubild von Nexus im Kasten Mod-Details."""

from __future__ import annotations

from pathlib import Path

from anvil.core.base_dir import anvil_base_paths
from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
from anvil.core.nexus_picture import PictureLoader
from anvil.core.subprocess_env import host_open_url
from anvil._mainwindow.helpers import _active_instance_paths


def _meta_wert(meta: dict[str, str], *namen: str) -> str:
    """Wert ohne Ruecksicht auf Gross-/Kleinschreibung (modid, modID …)."""
    klein = {k.lower(): v for k, v in meta.items()}
    for name in namen:
        wert = klein.get(name.lower(), "")
        if wert:
            return wert
    return ""


class _ModPictureMixin:
    def _connect_mod_picture(self) -> None:
        self._picture_loader = PictureLoader(anvil_base_paths().nexus_pictures, self)
        self._picture_loader.loaded.connect(lambda _pfad: self._update_details_picture())
        # Je Sitzung einmal bei Nexus nachfragen, nicht bei jedem Klick
        self._picture_asked: set[str] = set()
        self._details_panel.picture_clicked.connect(self._open_details_picture_page)

    def _picture_game(self) -> str:
        plugin = self._current_plugin
        if plugin is None:
            return ""
        return (getattr(plugin, "GameNexusName", "")
                or getattr(plugin, "GameShortName", ""))

    def _details_mod_path(self) -> Path | None:
        folder = self._details_panel.current_folder()
        if not folder or self._current_instance_path is None:
            return None
        return _active_instance_paths(self).mods / folder

    def _update_details_picture(self) -> None:
        """Bild der gezeigten Mod: von der Platte, sonst laden, sonst einmal
        bei Nexus nach der Adresse fragen."""
        panel = getattr(self, "_details_panel", None)
        if panel is None or not hasattr(self, "_picture_loader"):
            return
        mod_path = self._details_mod_path()
        if mod_path is None or self._bg3_installer is not None:
            panel.set_picture(None)
            return
        meta = read_meta_ini(mod_path)
        try:
            mod_id = int(_meta_wert(meta, "modid") or 0)
        except ValueError:
            mod_id = 0
        game = self._picture_game()
        url = _meta_wert(meta, "nexusPicture")
        if url:
            datei = self._picture_loader.picture(game, mod_id, url)
            panel.set_picture(str(datei) if datei else None)
            return
        panel.set_picture(None)
        if mod_id <= 0 or not game or not self._nexus_api.has_api_key():
            return
        # Das Kontingent gehoert Downloads und Updates, nicht den Bildern
        rest = self._nexus_api.hourly_remaining()
        if 0 <= rest < 20:
            return
        schluessel = f"{game}:{mod_id}"
        if schluessel in self._picture_asked:
            return
        self._picture_asked.add(schluessel)
        self._nexus_api.picture_info(game, mod_id)

    def _on_picture_info(self, game: str, mod_id: int, data: dict) -> None:
        """Antwort von Nexus: Adresse bei allen Mods dieser ID merken --
        nur, wenn die Instanz noch dasselbe Spiel ist (IDs gelten je Spiel)."""
        url = data.get("picture_url") or ""
        if (not url or self._current_instance_path is None
                or game != self._picture_game()):
            return
        mods = _active_instance_paths(self).mods
        for entry in self._current_mod_entries:
            if getattr(entry, "nexus_id", 0) == mod_id and not entry.is_separator:
                pfad = mods / entry.name
                if pfad.is_dir():
                    write_meta_ini(pfad, {"nexusPicture": url})
        self._update_details_picture()

    def _open_details_picture_page(self) -> None:
        mod_path = self._details_mod_path()
        if mod_path is None:
            return
        meta = read_meta_ini(mod_path)
        url = _meta_wert(meta, "nexusURL")
        if not url:
            mod_id = _meta_wert(meta, "modid")
            game = self._picture_game()
            if not (mod_id and game):
                return
            url = f"https://www.nexusmods.com/{game}/mods/{mod_id}"
        if url.startswith("https://"):
            host_open_url(url, self)
