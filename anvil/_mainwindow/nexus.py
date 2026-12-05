"""Hauptfenster: Nexus-API, nxm-Links und IPC."""

from __future__ import annotations

from pathlib import Path

import json

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QTimer
from anvil.core.nxm_handler import parse_nxm_url, is_collection_nxm
from anvil.core import framework_state
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _server_id


def _nexus_updated(data: dict) -> str:
    """Letzte Aenderung der Mod auf Nexus als Unix-Sekunden ("" = unbekannt)."""
    wert = data.get("updated_timestamp")
    try:
        return str(int(wert)) if wert else ""
    except (TypeError, ValueError):
        return ""


class _NexusMixin:
    # ── Nexus API integration ─────────────────────────────────────────

    def _handle_nxm_link(self, nxm_link) -> None:
        """Process an nxm:// link: request download URLs from Nexus API."""
        if not self._nexus_api.has_api_key():
            QMessageBox.warning(
                self, "Nexus API",
                tr("status.nexus_api_key_missing"),
            )
            return
        schluessel = (nxm_link.mod_id, nxm_link.file_id)
        offen = getattr(self, "_pending_nxm_links", {}).get(schluessel)
        if isinstance(offen, dict) and offen.get("verworfen"):
            # Die verworfene Anfrage laeuft noch: ihre Antwort gilt wieder
            offen["verworfen"] = False
            offen["nxm"] = nxm_link
            self.statusBar().showMessage(
                tr("status.nexus_loading", id=nxm_link.mod_id), 5000)
            return
        if self._update_is_loading(schluessel):
            # Schon angefragt oder am Laden: eine zweite Anfrage schriebe in
            # dieselbe .part oder faende nach einem Fehler keinen Eintrag mehr
            self.statusBar().showMessage(tr("status.nexus_already_requested"), 5000)
            return

        self.statusBar().showMessage(
            tr("status.nexus_loading", id=nxm_link.mod_id), 5000,
        )

        # First get mod info (for name/version), then download links
        self._nexus_api.get_mod_info(nxm_link.game, nxm_link.mod_id)
        self._nexus_api.get_download_links(
            nxm_link.game,
            nxm_link.mod_id,
            nxm_link.file_id,
            key=nxm_link.key or None,
            expires=nxm_link.expires or None,
        )

        # Store nxm link keyed by (mod_id, file_id) so rapid clicks don't overwrite
        if not hasattr(self, "_pending_nxm_links"):
            self._pending_nxm_links = {}
        self._pending_nxm_links[(nxm_link.mod_id, nxm_link.file_id)] = {
            "nxm": nxm_link,
            "mod_name": "",
            "mod_version": "",
            "mod_picture": "",
        }

    def _cache_known_servers(self, data: list) -> None:
        """Merkt die von Nexus gelieferten Server-Bezeichner (für die Settings-Auswahl).

        Defensiv: Caching darf einen Download niemals stören.
        """
        try:
            ids = []
            for entry in data:
                sid = _server_id(entry)
                if sid and sid not in ids:
                    ids.append(sid)
            if not ids:
                return
            settings = self._settings()
            raw = settings.value("Nexus/known_servers", "", type=str)
            try:
                existing = json.loads(raw) if raw else []
            except (ValueError, TypeError):
                existing = []
            merged = [str(s) for s in existing if s] if isinstance(existing, list) else []
            for sid in ids:
                if sid not in merged:
                    merged.append(sid)
            merged = merged[-20:]
            settings.setValue("Nexus/known_servers", json.dumps(merged))
        except Exception:  # noqa: BLE001 — Caching darf den Download nie killen
            pass

    def _select_download_server(self, data: list) -> str:
        """Wählt die Download-URL aus der Server-Liste.

        Premium/Einzel-Server-Antworten nutzen den einzigen Eintrag. Bei mehreren
        Servern (Free-Accounts) wird der bevorzugte Server gematcht; ohne Treffer
        oder Präferenz fällt es auf den ersten Eintrag zurück (= bisheriges Verhalten).
        """
        if not data:
            return ""
        if len(data) <= 1:
            return data[0].get("URI", "") if isinstance(data[0], dict) else ""
        pref = self._settings().value("Nexus/preferred_server", "", type=str)
        if pref:
            for entry in data:
                if isinstance(entry, dict) and _server_id(entry) == pref:
                    uri = entry.get("URI", "")
                    if uri:
                        return uri
        first = data[0]
        return first.get("URI", "") if isinstance(first, dict) else ""

    def _drop_pending_link(self, tag: str) -> None:
        """Link-Anfrage ist erledigt (auch ohne Download) -- sonst gilt die
        Datei bis zum Neustart als „wird schon geladen“."""
        try:
            _, _, mod_id, file_id = tag.split(":")
            key = (int(mod_id), int(file_id))
        except ValueError:
            return
        getattr(self, "_pending_nxm_links", {}).pop(key, None)

    def _on_nexus_response(self, tag: str, data: object) -> None:
        """Handle Nexus API responses."""
        if tag.startswith("download_link:") and not (isinstance(data, list) and data):
            self._drop_pending_link(tag)
            return
        if tag.startswith("download_link:") and isinstance(data, list) and data:
            # Download link response — start download
            # Parse tag: "download_link:{game}:{mod_id}:{file_id}"
            parts = tag.split(":")
            if len(parts) < 4:
                return
            try:
                tag_mod_id = int(parts[2])
                tag_file_id = int(parts[3])
            except (ValueError, IndexError):
                return

            pending = getattr(self, "_pending_nxm_links", {})
            entry = pending.get((tag_mod_id, tag_file_id))
            if not entry:
                return
            if entry.get("verworfen"):
                # Im Stapel angehalten: kein Download mehr
                pending.pop((tag_mod_id, tag_file_id), None)
                return
            nxm = entry["nxm"]

            # Gelieferte Server für die Settings-Auswahl merken
            self._cache_known_servers(data)
            # Bevorzugten Server wählen (Fallback: erster Eintrag)
            url = self._select_download_server(data)
            if not url:
                pending.pop((tag_mod_id, tag_file_id), None)
                self.statusBar().showMessage(tr("status.nexus_no_link"), 5000)
                return

            # Determine filename from URL
            from urllib.parse import urlparse
            parsed = urlparse(url)
            file_name = Path(parsed.path).name or f"mod_{nxm.mod_id}_{nxm.file_id}.zip"

            dm = self._game_panel.download_manager()
            dl_id = dm.enqueue(
                url=url,
                file_name=file_name,
                game=nxm.game,
                mod_id=nxm.mod_id,
                file_id=nxm.file_id,
                mod_name=entry["mod_name"],
                mod_version=entry["mod_version"],
                mod_picture=entry.get("mod_picture", ""),
            )
            if dl_id < 0:
                pending.pop((tag_mod_id, tag_file_id), None)
                self.statusBar().showMessage(tr("status.no_downloads_folder"), 5000)
                return
            self.statusBar().showMessage(
                tr("status.nexus_download_started", name=file_name), 5000,
            )

            # Switch to Downloads tab
            self._game_panel._tabs.setCurrentIndex(self._game_panel.tab_downloads)
            pending.pop((tag_mod_id, tag_file_id), None)

        elif tag.startswith("mod_info:") and isinstance(data, dict):
            # Store mod name/version — match by mod_id to correct pending entry
            parts = tag.split(":")
            if len(parts) >= 3:
                try:
                    tag_mod_id = int(parts[2])
                except (ValueError, IndexError):
                    tag_mod_id = None
                if tag_mod_id is not None:
                    pending = getattr(self, "_pending_nxm_links", {})
                    for key, entry in pending.items():
                        if key[0] == tag_mod_id:
                            entry["mod_name"] = data.get("name", "")
                            entry["mod_version"] = data.get("version", "")
                            entry["mod_picture"] = data.get("picture_url") or ""

        elif tag.startswith("mod_picture:") and isinstance(data, dict):
            teile = tag.split(":")
            try:
                self._on_picture_info(teile[1], int(teile[2]), data)
            except (ValueError, IndexError):
                pass

        elif tag.startswith("fw_update:") and isinstance(data, dict):
            name = tag.split(":", 1)[1]
            current = getattr(self, "_fw_update_check_current", "") or ""
            newest = str(data.get("version", "") or "")
            if newest and self._current_instance_path:
                if not current:
                    framework_state.set_entry(
                        self._current_instance_path, name, version=newest,
                    )
                    current = newest
            if newest and current and newest != current:
                txt = tr("status.fw_update_available",
                         name=name, current=current, newest=newest)
                self._log_panel.add_log("info", txt)
                QMessageBox.information(
                    self, tr("dialog.fw_update_title"), txt,
                )
            else:
                txt = tr("status.fw_no_update",
                         name=name, version=newest or current or "?")
                self._log_panel.add_log("info", txt)
                QMessageBox.information(
                    self, tr("dialog.fw_update_title"), txt,
                )
            self._fw_update_check_name = ""
            self._fw_update_check_current = ""
            self._reload_mod_list()

        elif tag.startswith("game_categories:") and isinstance(data, dict):
            # Category cache update
            categories = data.get("categories", [])
            if categories and self._current_plugin:
                from anvil.core.nexus_categories import NexusCategoryCache
                _name = self.instance_manager.current_instance()
                idata = self.instance_manager.load_instance(_name) if _name else None
                if idata:
                    inst_path = self.instance_manager.instances_path() / _name
                    if inst_path.exists():
                        cache = NexusCategoryCache(inst_path)
                        game_slug = tag.split(":", 1)[1]
                        cache.save(game_slug, categories)
                        self._log_panel.add_log("info",
                            tr("status.nexus_categories_loaded", count=len(categories)))
                        self._populate_nexus_filter_chips(cache)

        elif tag.startswith("query_mod_info:") and isinstance(data, dict):
            # ── Separate framework query mode ─────────────────────
            fw_qname = self._pending_fw_query_name
            if self._fw_query_active and fw_qname:
                self._pending_fw_query_name = ""
                self._save_framework_cache(fw_qname, data, slug=self._fw_query_slug)
                self._fw_query_success += 1
                self._fw_query_done += 1
                from PySide6.QtCore import QTimer
                QTimer.singleShot(1000, self._fw_query_next)
                return

            # ── Batch query mode ──────────────────────────────────
            batch_path = getattr(self, "_pending_batch_query_path", None)
            if getattr(self, "_batch_query_active", False) and batch_path:
                self._pending_batch_query_path = None

                if batch_path.exists():
                    from anvil.core.mod_metadata import write_meta_ini
                    from datetime import datetime, timezone
                    nexus_slug = self._batch_query_slug

                    # SAFE fields only — NEVER touch name, version, description
                    write_meta_ini(batch_path, {
                        "modid": str(data.get("mod_id", 0)),
                        "nexusUpdated": _nexus_updated(data),
                        "nexusName": data.get("name", ""),
                        "nexusAuthor": data.get("author", ""),
                        "nexusSummary": data.get("summary", ""),
                        "nexusCategory": str(data.get("category_id", 0)),
                        "gameName": nexus_slug,
                        "repository": "Nexus",
                        "lastNexusQuery": datetime.now(timezone.utc).isoformat(),
                        "nexusURL": f"https://www.nexusmods.com/{nexus_slug}/mods/{data.get('mod_id', 0)}",
                        "nexusPicture": data.get("picture_url") or "",
                    })
                    self._batch_query_success += 1

                self._batch_query_done += 1
                # Delay next request by 1s to respect rate limits
                from PySide6.QtCore import QTimer
                QTimer.singleShot(1000, self._batch_query_next)
                return

            # ── Single query mode (existing) ──────────────────────
            dl_path = self._pending_dl_query_path
            mod_path = self._pending_query_path

            if dl_path:
                # Downloads-Tab query
                self._pending_dl_query_path = None
                self._update_download_meta(dl_path, data)
                self._game_panel.refresh_downloads()
                # Set tooltip
                name = data.get("name", "")
                mod_id_val = data.get("mod_id", 0)
                version = data.get("version", "")
                summary = data.get("summary", "")
                tooltip = f"{name} (ID: {mod_id_val}) v{version}"
                if summary:
                    tooltip += f"\n{summary}"
                self._game_panel.update_download_tooltip(dl_path, tooltip)
                self.statusBar().showMessage(
                    tr("status.nexus_query_success", name=name), 5000,
                )
            elif mod_path:
                # Mod-Liste query (existing logic)
                self._pending_query_path = None
                if not mod_path.exists():
                    return
                from anvil.core.mod_metadata import write_meta_ini
                nexus_slug = ""
                if self._current_plugin:
                    nexus_slug = (
                        getattr(self._current_plugin, "GameNexusName", "")
                        or getattr(self._current_plugin, "GameShortName", "")
                    )

                from datetime import datetime, timezone
                write_meta_ini(mod_path, {
                    "modid": str(data.get("mod_id", 0)),
                    "nexusUpdated": _nexus_updated(data),
                    "nexusName": data.get("name", ""),
                    "nexusAuthor": data.get("author", ""),
                    "nexusSummary": data.get("summary", ""),
                    "nexusDescription": data.get("description", ""),
                    "nexusCategory": str(data.get("category_id", 0)),
                    "gameName": nexus_slug,
                    "repository": "Nexus",
                    "lastNexusQuery": datetime.now(timezone.utc).isoformat(),
                    "nexusURL": f"https://www.nexusmods.com/{nexus_slug}/mods/{data.get('mod_id', 0)}",
                    "nexusPicture": data.get("picture_url") or "",
                })
                self._reload_mod_list()
                self.statusBar().showMessage(
                    tr("status.nexus_query_success", name=data.get("name", "")), 5000,
                )

    def _on_nexus_error(self, tag: str, message: str) -> None:
        """Handle Nexus API errors."""
        if tag.startswith("mod_picture:"):
            # Nur fuers Vorschaubild -- ohne Bild geht es auch, keine Meldung
            return
        if tag.startswith("game_categories:"):
            self._log_panel.add_log("error", f"Nexus categories: {message}")
            return
        if tag.startswith("fw_update:"):
            name = tag.split(":", 1)[1]
            txt = tr("status.fw_update_error", name=name, reason=message)
            self._log_panel.add_log("error", txt)
            QMessageBox.warning(self, tr("dialog.fw_update_title"), txt)
            self._fw_update_check_name = ""
            self._fw_update_check_current = ""
            return
        if tag.startswith("download_link:"):
            if self._collection_link_failed(tag, message):
                return
            if self._update_download_failed(tag, message):
                return
            self._drop_pending_link(tag)
        if tag.startswith("query_mod_info:"):
            # Separate framework query mode
            if self._fw_query_active and self._pending_fw_query_name:
                self._pending_fw_query_name = ""
                self._fw_query_done += 1
                self._fw_query_errors += 1
                if "429" in message or "Rate Limit" in message:
                    from PySide6.QtCore import QTimer
                    self.statusBar().showMessage(tr("fw.query_rate_limit_wait"), 0)
                    QTimer.singleShot(60000, self._fw_query_next)
                else:
                    from PySide6.QtCore import QTimer
                    QTimer.singleShot(1000, self._fw_query_next)
                return
            # Batch mode: count error and continue with next
            if getattr(self, "_batch_query_active", False):
                self._pending_batch_query_path = None
                self._batch_query_done += 1
                self._batch_query_errors += 1
                # Rate limit hit → wait 60s before retry
                if "429" in message or "Rate Limit" in message:
                    from PySide6.QtCore import QTimer
                    self.statusBar().showMessage(
                        tr("batch_query.rate_limit_wait"), 0,
                    )
                    QTimer.singleShot(60000, self._batch_query_next)
                else:
                    from PySide6.QtCore import QTimer
                    QTimer.singleShot(1000, self._batch_query_next)
                return
            self._pending_dl_query_path = None
            self._pending_query_path = None
        self.statusBar().showMessage(tr("status.nexus_error", message=message), 5000)

    def _update_api_status(self, daily: int, hourly: int) -> None:
        """Update status bar API rate limit display."""
        hidden = self._settings().value("Nexus/hide_api_counter", False, type=bool)
        self._status_bar.set_api_counter_visible(not hidden)
        self._status_bar.update_api_status(
            daily_remaining=daily,
            hourly_remaining=hourly,
            queued=0,
            logged_in=self._nexus_api.has_api_key(),
        )

    def handle_nxm_url(self, url: str) -> None:
        """Public method to handle an nxm:// URL string.

        Can be called from external IPC when a second instance
        receives an nxm:// link.
        """
        if is_collection_nxm(url):
            self._collection_open_link(url)
            return
        nxm_link = parse_nxm_url(url)
        if nxm_link:
            self._handle_nxm_link(nxm_link)

    def handle_ipc_message(self, message: str) -> None:
        """Dispatch an IPC message from a second instance.

        ``anvil-launch:<Instanz>`` stammt von einer Spiel-Verknüpfung (#24),
        alles andere wird als nxm:// behandelt.
        """
        prefix = "anvil-launch:"
        if message.startswith(prefix):
            self.launch_instance_shortcut(message[len(prefix):])
        else:
            self.handle_nxm_url(message)

    def launch_instance_shortcut(self, name: str) -> None:
        """Zur Instanz wechseln; Spiel starten, falls der globale Schalter es erlaubt.

        Aufgerufen über eine .desktop-Verknüpfung (#24) — beim eigenen Start
        (``--launch-instance``) oder per IPC von einer zweiten Instanz weitergereicht.
        """
        name = (name or "").strip()
        if not name:
            return
        # list_instances() liefert dicts mit Key "name" — gegen die Namen prüfen
        names = [d.get("name", "") for d in self.instance_manager.list_instances()]
        if name not in names:
            self._log_panel.add_log(
                "error", f"Verknüpfung: Instanz '{name}' nicht gefunden"
            )
            return
        # Fenster nach vorn holen (Doppelklick auf die Verknüpfung)
        self.show()
        self.raise_()
        self.activateWindow()
        if getattr(self, "_update_batch", None) is not None:
            # Mitten in „Alle Updates holen“ weder wechseln noch spielen
            self.statusBar().showMessage(tr("updates.batch_already"), 8000)
            return
        if self._collection_busy():
            self.statusBar().showMessage(tr("collections.busy"), 8000)
            return
        if self.instance_manager.current_instance() != name:
            self.switch_instance(name)
        # Globaler Schalter: Spiel starten oder nur Anvil öffnen
        if self._settings().value("Interface/shortcut_launch_game", True, type=bool):
            QTimer.singleShot(0, self._game_panel.start_selected)
