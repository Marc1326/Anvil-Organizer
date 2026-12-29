"""Hauptfenster: was das Mod-Fenster vom Programm braucht (Bild, Nexus, Updates)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer
from shiboken6 import isValid

from anvil.core.base_dir import anvil_base_paths
from anvil.core.mod_metadata import read_meta_ini
from anvil.core.nexus_picture import cache_file
from anvil.core.subprocess_env import host_open_url
from anvil._mainwindow.helpers import _active_instance_paths
from anvil._mainwindow.mod_picture import _meta_wert


class _ModWindowMixin:
    def _mod_window_entry(self, name: str):
        return next((e for e in self._current_mod_entries if e.name == name), None)

    def _mod_window_args(self, name: str) -> dict:
        eigene = self._translation_links() if self._translations_on() else {}
        # Übersetzung und Original überschreiben sich mit Absicht
        gewollt = {u.name for u in eigene.get(name, [])}
        gewollt |= {orig for orig, uebers in eigene.items() if any(u.name == name for u in uebers)}
        eintrag = self._mod_window_entry(name)
        return dict(
            extra_tabs=self._translation_tabs(name),
            wanted_mods=gewollt,
            page_url=self._mod_page_url(_active_instance_paths(self).mods / name),
            get_entry=lambda: self._mod_window_entry(name),
            can_check=(self._bg3_installer is None and self._nexus_api.has_api_key()
                       and not getattr(eintrag, "is_foreign", False)
                       and not getattr(eintrag, "is_direct_install", False)),
        )

    def _mod_window_connect(self, dlg, name: str) -> None:
        ordner = _active_instance_paths(self).mods / name
        dlg.open_nexus.connect(lambda: self._open_mod_page(ordner))
        dlg.check_update.connect(lambda: self._mod_window_check(dlg, name))
        lader = getattr(self, "_picture_loader", None)
        if lader is None or self._bg3_installer is not None:
            return

        def bild(_pfad: str = "") -> None:
            if isValid(dlg) and not dlg.head.has_picture():
                dlg.set_picture(self._mod_window_picture(ordner))

        bild()
        # Der Kasten Mod-Details lädt fehlende Bilder; kommt eins an, zeigt es auch das Fenster
        lader.loaded.connect(bild)
        dlg.finished.connect(lambda _r: lader.loaded.disconnect(bild))

    def _mod_window_picture(self, ordner: Path) -> str | None:
        meta = read_meta_ini(ordner)
        url, mod_id = _meta_wert(meta, "nexusPicture"), _meta_wert(meta, "modid")
        if not url or not mod_id.isdigit():
            return None
        datei = cache_file(anvil_base_paths().nexus_pictures, self._picture_game(), int(mod_id), url)
        return str(datei) if datei.is_file() else None

    def _open_mod_page(self, ordner: Path) -> None:
        """Seite der Mod auf Nexus im Browser."""
        url = self._mod_page_url(ordner)
        if url.startswith("https://"):
            host_open_url(url, self)

    def _mod_page_url(self, ordner: Path) -> str:
        meta = read_meta_ini(ordner)
        url = _meta_wert(meta, "nexusURL")
        mod_id, game = _meta_wert(meta, "modid"), self._picture_game()
        if not url and mod_id and mod_id != "0" and game:
            url = f"https://www.nexusmods.com/{game}/mods/{mod_id}"
        return url

    def _mod_window_check(self, dlg, name: str) -> None:
        lief_schon = getattr(self, "_updates_worker", None) is not None
        if not self._updates_check(quiet=True, only={name}) and not lief_schon:
            dlg.update_done(None, ok=False)
            return
        dlg.update_running()
        self._mod_window_follow(dlg, name)

    def _mod_window_follow(self, dlg, name: str) -> None:
        """Auf die Prüfung dieser Mod warten; läuft gerade eine andere, kommt sie danach dran."""
        worker = getattr(self, "_updates_worker", None)
        if not isValid(dlg):
            return
        if worker is None:
            dlg.update_done(None, ok=False)
            return
        eigene = worker.only is not None and name in worker.only

        def fertig(_worker, ergebnisse, _stats) -> None:
            if not isValid(dlg):
                return
            if eigene:
                dlg.update_done(self._mod_window_entry(name), ok=bool(ergebnisse))
            else:
                # _on_updates_done startet die wartenden Mods mit singleShot(0), davor eingereiht
                QTimer.singleShot(0, lambda: self._mod_window_follow(dlg, name))

        # Nach _on_updates_done verbunden, läuft also nach dem Neuladen der Liste
        worker.done.connect(fertig)
