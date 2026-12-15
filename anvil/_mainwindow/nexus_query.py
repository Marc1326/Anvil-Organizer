"""Hauptfenster: Nexus-Abfragen für Mods, Frameworks und Downloads."""

from __future__ import annotations

from pathlib import Path

import configparser
import re

from PySide6.QtWidgets import QMessageBox
from anvil.core.subprocess_env import host_open_url
from anvil.core.ui_helpers import get_text_input
from anvil.widgets.toast import Toast
from anvil.core.translator import tr


class _NexusQueryMixin:
    def _ctx_query_nexus_info(self, row: int) -> None:
        """Context menu / panel button: Query Nexus Info for a mod."""
        entry = self._entry_for_row(row)
        if not entry:
            return

        nexus_id = entry.nexus_id

        # Step 2: Try to find modID from meta.ini or .meta files
        if nexus_id <= 0:
            from anvil.core.mod_metadata import read_meta_ini
            meta_data = read_meta_ini(Path(entry.install_path))
            inst_file = meta_data.get("installationFile", "")
            downloads_path = self._current_downloads_path

            # 2a: Find .meta file by installationFile name (recursive)
            if inst_file and downloads_path and downloads_path.is_dir():
                for meta_candidate in downloads_path.rglob(inst_file + ".meta"):
                    cp_meta = configparser.ConfigParser(interpolation=None)
                    cp_meta.optionxform = str
                    try:
                        cp_meta.read(str(meta_candidate), encoding="utf-8")
                        mid = int(cp_meta.get("General", "modID", fallback="0"))
                        if mid > 0:
                            nexus_id = mid
                            break
                    except (configparser.Error, OSError, ValueError):
                        pass

            # 2b: Fallback — parse modID from installationFile filename
            if nexus_id <= 0 and inst_file:
                from anvil.core.nexus_filename_parser import extract_nexus_mod_id
                parsed_id = extract_nexus_mod_id(inst_file)
                if parsed_id and parsed_id > 0:
                    nexus_id = parsed_id

            # 2c: Search archive filenames matching mod name → get modID from .meta or filename
            if nexus_id <= 0 and downloads_path and downloads_path.is_dir():
                from anvil.core.nexus_filename_parser import extract_nexus_mod_id as _parse_id
                mod_folder = Path(entry.install_path).name
                mod_lower = mod_folder.lower()
                # Search downloads path and its parent (archives may be one level up)
                search_dirs = [downloads_path]
                if downloads_path.parent != downloads_path:
                    search_dirs.append(downloads_path.parent)
                for search_dir in search_dirs:
                    if not search_dir.is_dir():
                        continue
                    for f in search_dir.rglob("*"):
                        if not f.is_file():
                            continue
                        if f.suffix.lower() not in ('.zip', '.rar', '.7z', '.meta'):
                            continue
                        # Check if mod name appears in archive filename
                        fname_lower = f.stem.lower()
                        if f.suffix.lower() == '.meta':
                            fname_lower = Path(f.stem).stem.lower()  # strip .zip from .zip.meta
                        if re.sub(r'[^a-z0-9]', '', mod_lower) not in re.sub(r'[^a-z0-9]', '', fname_lower):
                            continue
                        # Try .meta file first for modID
                        meta_path = f if f.suffix.lower() == '.meta' else Path(str(f) + ".meta")
                        if meta_path.is_file():
                            cp_meta = configparser.ConfigParser(interpolation=None)
                            cp_meta.optionxform = str
                            try:
                                cp_meta.read(str(meta_path), encoding="utf-8")
                                mid = int(cp_meta.get("General", "modID", fallback="0"))
                                if mid > 0:
                                    nexus_id = mid
                                    break
                            except (configparser.Error, OSError, ValueError):
                                pass
                        # Fallback: parse modID from archive filename
                        archive_name = f.name if f.suffix.lower() != '.meta' else f.stem
                        parsed = _parse_id(archive_name)
                        if parsed and parsed > 0:
                            nexus_id = parsed
                            break
                    if nexus_id > 0:
                        break

        # Step 3: No ID found → ask user for Nexus URL or mod ID
        if nexus_id <= 0:
            from PySide6.QtWidgets import QInputDialog
            text, ok = QInputDialog.getText(
                self,
                tr("dialog.nexus_query_title"),
                tr("dialog.nexus_query_prompt"),
            )
            if not ok or not text.strip():
                return
            text = text.strip()
            # Parse: full URL (nexusmods.com/.../mods/123) or plain number
            m = re.search(r'/mods/(\d+)', text)
            if m:
                nexus_id = int(m.group(1))
            elif text.isdigit():
                nexus_id = int(text)
            else:
                self.statusBar().showMessage(tr("status.nexus_query_invalid_id"), 5000)
                return
            if nexus_id <= 0:
                return

        self._pending_query_path = entry.install_path
        self._pending_dl_query_path = None

        nexus_slug = ""
        if self._current_plugin:
            nexus_slug = (
                getattr(self._current_plugin, "GameNexusName", "")
                or getattr(self._current_plugin, "GameShortName", "")
            )
        if not nexus_slug:
            self._pending_query_path = None
            self.statusBar().showMessage(tr("status.nexus_no_game_slug"), 5000)
            return

        self._nexus_api.query_mod_info(nexus_slug, nexus_id)
        self.statusBar().showMessage(tr("status.nexus_query_loading"), 5000)

    # ── Batch Query All Nexus Info ────────────────────────────────

    def _ctx_query_all_nexus_info(self) -> None:
        """Query Nexus info for ALL mods in the mod list (batch)."""
        if not self._nexus_api.has_api_key():
            return

        nexus_slug = ""
        if self._current_plugin:
            nexus_slug = (
                getattr(self._current_plugin, "GameNexusName", "")
                or getattr(self._current_plugin, "GameShortName", "")
            )
        if not nexus_slug:
            self.statusBar().showMessage(tr("status.nexus_no_game_slug"), 5000)
            return

        # Collect all non-separator mods with their resolved nexus_id
        queue: list[tuple[Path, int]] = []  # (mod_path, nexus_id)
        skipped: list[str] = []  # display names of mods without nexus_id

        downloads_path = self._current_downloads_path

        for entry in self._current_mod_entries:
            if entry.is_separator or getattr(entry, "is_subseparator", False):
                continue

            mod_path = Path(entry.install_path)
            nexus_id = entry.nexus_id
            inst_file = ""

            # Fallback 1: meta.ini modid + read installationFile for later
            if nexus_id <= 0:
                from anvil.core.mod_metadata import read_meta_ini
                meta_data = read_meta_ini(mod_path)
                try:
                    nexus_id = int(meta_data.get("modid", "0"))
                except (ValueError, TypeError):
                    nexus_id = 0
                inst_file = meta_data.get("installationFile", "")

            # Fallback 2: .meta file via installationFile
                if inst_file and downloads_path and downloads_path.is_dir():
                    for meta_candidate in downloads_path.rglob(inst_file + ".meta"):
                        cp_meta = configparser.ConfigParser(interpolation=None)
                        cp_meta.optionxform = str
                        try:
                            cp_meta.read(str(meta_candidate), encoding="utf-8")
                            mid = int(cp_meta.get("General", "modID", fallback="0"))
                            if mid > 0:
                                nexus_id = mid
                                break
                        except (configparser.Error, OSError, ValueError):
                            pass

            # Fallback 3: parse modID from installationFile filename
            if nexus_id <= 0 and inst_file:
                from anvil.core.nexus_filename_parser import extract_nexus_mod_id
                parsed_id = extract_nexus_mod_id(inst_file)
                if parsed_id and parsed_id > 0:
                    nexus_id = parsed_id

            # Fallback 4: search downloads for matching archive
            if nexus_id <= 0 and downloads_path and downloads_path.is_dir():
                from anvil.core.nexus_filename_parser import extract_nexus_mod_id as _parse_id
                mod_folder = mod_path.name
                mod_lower = mod_folder.lower()
                search_dirs = [downloads_path]
                if downloads_path.parent != downloads_path:
                    search_dirs.append(downloads_path.parent)
                for search_dir in search_dirs:
                    if not search_dir.is_dir():
                        continue
                    for f in search_dir.rglob("*"):
                        if not f.is_file():
                            continue
                        if f.suffix.lower() not in ('.zip', '.rar', '.7z', '.meta'):
                            continue
                        fname_lower = f.stem.lower()
                        if f.suffix.lower() == '.meta':
                            fname_lower = Path(f.stem).stem.lower()
                        if re.sub(r'[^a-z0-9]', '', mod_lower) not in re.sub(r'[^a-z0-9]', '', fname_lower):
                            continue
                        meta_path = f if f.suffix.lower() == '.meta' else Path(str(f) + ".meta")
                        if meta_path.is_file():
                            cp_meta = configparser.ConfigParser(interpolation=None)
                            cp_meta.optionxform = str
                            try:
                                cp_meta.read(str(meta_path), encoding="utf-8")
                                mid = int(cp_meta.get("General", "modID", fallback="0"))
                                if mid > 0:
                                    nexus_id = mid
                                    break
                            except (configparser.Error, OSError, ValueError):
                                pass
                        archive_name = f.name if f.suffix.lower() != '.meta' else f.stem
                        parsed = _parse_id(archive_name)
                        if parsed and parsed > 0:
                            nexus_id = parsed
                            break
                    if nexus_id > 0:
                        break

            if nexus_id > 0:
                queue.append((mod_path, nexus_id))
            else:
                skipped.append(entry.display_name or entry.name)

        if not queue and skipped:
            QMessageBox.information(
                self,
                tr("batch_query.title"),
                tr("batch_query.no_ids_found", count=len(skipped)),
            )
            return

        if not queue:
            self.statusBar().showMessage(tr("batch_query.no_mods"), 3000)
            return

        total = len(queue)

        # Initialize batch state
        self._batch_query_queue = queue
        self._batch_query_slug = nexus_slug
        self._batch_query_total = total
        self._batch_query_done = 0
        self._batch_query_success = 0
        self._batch_query_errors = 0
        self._batch_query_skipped = skipped
        self._batch_query_active = True

        self.statusBar().showMessage(
            tr("batch_query.starting", total=total, skipped=len(skipped)), 5000,
        )
        Toast(self, tr("batch_query.starting", total=total, skipped=len(skipped)), duration=5000)

        # Start first request
        self._batch_query_next()

    def _batch_query_next(self) -> None:
        """Send the next request from the batch queue."""
        # Guard: Teardown setzt _batch_query_active auf False.
        # Ohne diesen Guard wuerde Queue-Clearing → _batch_query_finished() →
        # _reload_mod_list() einen ungewollten Reload ausloesen.
        if not getattr(self, "_batch_query_active", False):
            return
        if self._batch_query_queue:
            mod_path, nexus_id = self._batch_query_queue.pop(0)
            self._pending_batch_query_path = mod_path
        else:
            self._batch_query_finished()
            return

        self._nexus_api.query_mod_info(self._batch_query_slug, nexus_id)

        done = self._batch_query_done
        total = self._batch_query_total
        self.statusBar().showMessage(
            tr("batch_query.progress", current=done + 1, total=total), 0,
        )

    def _batch_query_finished(self) -> None:
        """Show results dialog when batch query completes."""
        self._batch_query_active = False
        self._reload_mod_list()

        success = self._batch_query_success
        errors = self._batch_query_errors
        skipped = self._batch_query_skipped
        total_attempted = self._batch_query_total

        Toast(self, tr("batch_query.result_updated", count=success, total=total_attempted), duration=5000)

        msg_parts = [tr("batch_query.result_updated", count=success, total=total_attempted)]

        if errors > 0:
            msg_parts.append(tr("batch_query.result_errors", count=errors))

        if skipped:
            msg_parts.append(tr("batch_query.result_skipped", count=len(skipped)))
            # Show max 20 mod names
            show_names = skipped[:20]
            msg_parts.append("\n".join(f"  • {n}" for n in show_names))
            if len(skipped) > 20:
                msg_parts.append(f"  ... +{len(skipped) - 20}")

        QMessageBox.information(
            self,
            tr("batch_query.title"),
            "\n\n".join(msg_parts),
        )

    def _save_framework_cache(self, fw_name: str, data: dict, slug: str = "") -> None:
        """Save Nexus query result for a framework to framework_cache.json."""
        if not self._current_instance_path:
            return
        import json
        from datetime import datetime, timezone

        cache_path = self._current_instance_path / "framework_cache.json"
        cache: dict = {}
        if cache_path.is_file():
            try:
                cache = json.loads(cache_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass

        nexus_slug = slug or getattr(self, "_batch_query_slug", "")
        cache[fw_name] = {
            "nexus_id": data.get("mod_id", 0),
            "nexus_name": data.get("name", ""),
            "nexus_version": data.get("version", ""),
            "nexus_author": data.get("author", ""),
            "nexus_summary": data.get("summary", ""),
            "nexus_category": data.get("category_id", 0),
            "nexus_url": f"https://www.nexusmods.com/{nexus_slug}/mods/{data.get('mod_id', 0)}",
            "last_query": datetime.now(timezone.utc).isoformat(),
        }

        try:
            cache_path.write_text(
                json.dumps(cache, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass

    # ── Separate framework Nexus query ──────────────────────────

    def _query_framework_nexus(self) -> None:
        """Query installed frameworks on NexusMods (separate from mod batch query)."""
        if not self._nexus_api.has_api_key():
            Toast(self, tr("fw.query_no_apikey"), duration=3000)
            return

        if self._batch_query_active or self._fw_query_active:
            return

        nexus_slug = ""
        if self._current_plugin:
            nexus_slug = (
                getattr(self._current_plugin, "GameNexusName", "")
                or getattr(self._current_plugin, "GameShortName", "")
            )
        if not nexus_slug:
            self.statusBar().showMessage(tr("status.nexus_no_game_slug"), 5000)
            return

        fw_queue: list[tuple[str, int]] = []
        if self._current_plugin:
            for fw, installed in self._current_plugin.get_installed_frameworks():
                if fw.nexus_id > 0 and installed:
                    fw_queue.append((fw.name, fw.nexus_id))

        if not fw_queue:
            Toast(self, tr("fw.query_no_frameworks"), duration=3000)
            return

        self._fw_query_queue = fw_queue
        self._fw_query_slug = nexus_slug
        self._fw_query_total = len(fw_queue)
        self._fw_query_done = 0
        self._fw_query_success = 0
        self._fw_query_errors = 0
        self._fw_query_active = True
        self._pending_fw_query_name = ""

        Toast(self, tr("fw.query_starting", total=len(fw_queue)), duration=3000)
        self.statusBar().showMessage(
            tr("fw.query_starting", total=len(fw_queue)), 5000,
        )
        self._fw_query_next()

    def _fw_query_next(self) -> None:
        """Send the next framework query request."""
        # Guard: Teardown setzt _fw_query_active auf False und leert die Queue.
        # Ohne diesen Guard wuerde Queue-Clearing → _fw_query_finished() →
        # _reload_mod_list() einen ungewollten Reload ausloesen.
        if not self._fw_query_active:
            return
        if not self._fw_query_queue:
            self._fw_query_finished()
            return

        fw_name, nexus_id = self._fw_query_queue.pop(0)
        self._pending_fw_query_name = fw_name

        self._nexus_api.query_mod_info(self._fw_query_slug, nexus_id)

        done = self._fw_query_done
        total = self._fw_query_total
        self.statusBar().showMessage(
            tr("fw.query_progress", current=done + 1, total=total), 0,
        )

    def _fw_query_finished(self) -> None:
        """Show results when framework query completes."""
        self._fw_query_active = False
        self._reload_mod_list()

        success = self._fw_query_success
        errors = self._fw_query_errors
        total = self._fw_query_total

        msg = tr("fw.query_result", count=success, total=total)
        if errors > 0:
            msg += "\n" + tr("fw.query_errors", count=errors)

        Toast(self, msg, duration=5000)
        self.statusBar().showMessage(msg, 5000)

    def _on_dl_query_info(self, archive_path: str) -> None:
        """Handle 'Query Nexus Info' from Downloads tab context menu."""
        from anvil.core.nexus_filename_parser import extract_nexus_mod_id

        # 1. Try .meta modID
        mod_id_str = self._game_panel._read_meta_mod_id(archive_path)
        mod_id = 0
        if mod_id_str:
            try:
                mod_id = int(mod_id_str)
            except ValueError:
                pass

        # 2. Filename parsing
        if mod_id <= 0:
            filename = Path(archive_path).name
            parsed_id = extract_nexus_mod_id(filename)
            if parsed_id and parsed_id > 0:
                answer = QMessageBox.question(
                    self,
                    tr("game_panel.query_nexus_info"),
                    tr("game_panel.query_nexus_parsed_id", id=parsed_id),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    mod_id = parsed_id

        # 3. Manual input
        if mod_id <= 0:
            text, ok = get_text_input(
                self, tr("game_panel.query_nexus_info"),
                tr("game_panel.query_nexus_enter_id"),
            )
            if not ok or not text.strip():
                return
            try:
                mod_id = int(text.strip())
                if mod_id <= 0:
                    raise ValueError
            except ValueError:
                self.statusBar().showMessage(tr("status.nexus_query_invalid_id"), 5000)
                return

        # 4. Fire API request
        self._pending_dl_query_path = archive_path
        self._pending_query_path = None

        nexus_slug = ""
        if self._current_plugin:
            nexus_slug = (
                getattr(self._current_plugin, "GameNexusName", "")
                or getattr(self._current_plugin, "GameShortName", "")
            )
        if not nexus_slug:
            return

        self._nexus_api.query_mod_info(nexus_slug, mod_id)
        self.statusBar().showMessage(tr("status.nexus_query_loading"), 5000)

    def _update_download_meta(self, archive_path: str, nexus_data: dict) -> None:
        """Update .meta neben Archiv mit Nexus-Daten. Bestehende Felder bleiben erhalten."""
        meta_path = Path(archive_path + ".meta")
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        if meta_path.is_file():
            try:
                cp.read(str(meta_path), encoding="utf-8")
            except Exception as exc:
                print(f"[META] parse failed: {meta_path}: {exc}", flush=True)
        if not cp.has_section("General"):
            cp.add_section("General")
        cp.set("General", "modID", str(nexus_data.get("mod_id", 0)))
        cp.set("General", "modName", nexus_data.get("name", ""))
        cp.set("General", "name", nexus_data.get("name", ""))
        cp.set("General", "version", nexus_data.get("version", ""))
        cp.set("General", "description", nexus_data.get("summary", ""))
        if nexus_data.get("picture_url"):
            cp.set("General", "nexusPicture", nexus_data["picture_url"])
        with open(meta_path, "w", encoding="utf-8") as f:
            cp.write(f)

    def _ctx_visit_nexus(self, row: int) -> None:
        """Open the mod's Nexus Mods page in the browser."""
        entry = self._entry_for_row(row)
        if not entry:
            return
        self._open_nexus_mod(entry.nexus_id)

    def _nexus_mod_url(self, nexus_id: int) -> str:
        if nexus_id <= 0:
            return ""
        # Get Nexus game slug from plugin (self._current_plugin, NOT _game_panel)
        nexus_slug = ""
        if self._current_plugin:
            nexus_slug = getattr(self._current_plugin, "GameNexusName", "") or getattr(self._current_plugin, "GameShortName", "")
        if not nexus_slug:
            nexus_slug = "site"
        return f"https://www.nexusmods.com/{nexus_slug}/mods/{nexus_id}"

    def _open_nexus_mod(self, nexus_id: int) -> None:
        url = self._nexus_mod_url(nexus_id)
        if url:
            host_open_url(url)
