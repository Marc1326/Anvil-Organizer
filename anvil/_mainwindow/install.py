"""Hauptfenster: Mod-Installation aus Archiven."""

from __future__ import annotations

from pathlib import Path

import configparser
import shutil

from PySide6.QtWidgets import QMessageBox, QFileDialog, QDialog
from anvil.core.ui_helpers import _center_on_parent
from anvil.dialogs.quick_install_dialog import QuickInstallDialog
from anvil.dialogs.query_overwrite_dialog import QueryOverwriteDialog, OverwriteAction
from anvil.core.mod_installer import ModInstaller
from anvil.core.fomod_parser import (
    detect_fomod,
    detect_fomod_script,
    parse_fomod,
    parse_fomod_info,
    collect_fomod_files,
    assemble_fomod_files,
    save_fomod_choices,
    load_fomod_choices,
)
from anvil.dialogs.fomod_dialog import FomodDialog
from anvil.core.mod_list_io import (
    catch_all_position,
)
from anvil.core.translator import tr
from anvil._mainwindow.helpers import (
    _path_matches, _active_instance_paths, _read_order, _write_order,
)


# Schluessel der meta.ini, die zur ersetzten Fassung gehoeren
_NUR_ALTE_FASSUNG = ("version", "newestVersion", "ignoredVersion", "nexusUpdated",
                     "installDate", "installationFile")


class _InstallMixin:
    # ── Mod installation ─────────────────────────────────────────────

    def _on_install_mod(self) -> None:
        """Menu: Datei → Mod installieren..."""
        if not self._current_instance_path:
            QMessageBox.warning(self, tr("dialog.no_instance_title"), tr("dialog.no_instance_message"))
            return

        # BG3: also accept .pak files
        if self._bg3_installer is not None:
            file_filter = "Mod-Dateien (*.zip *.rar *.7z *.pak);;Alle Dateien (*)"
        else:
            file_filter = "Archive (*.zip *.rar *.7z);;Alle Dateien (*)"

        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Mod-Archiv(e) auswählen",
            str(Path.home()),
            file_filter,
        )
        if not files:
            return

        # Vor dem Framework-Vorfilter merken: er laedt die Liste neu und
        # leert dabei die Auswahl
        anker = self._install_anchor(self._install_row_for_selection())

        # Pre-filter: detect framework mods before normal/BG3 install
        remaining = [f for f in files if not self._try_install_as_framework(Path(f))]
        if not remaining:
            self._game_panel.refresh_downloads()
            return

        # BG3: use BG3ModInstaller
        if self._bg3_installer is not None:
            self._on_bg3_archives_dropped(remaining)
            return

        self._install_archives([Path(f) for f in remaining],
                               insert_at=self._row_for_anchor(anker))
        self._game_panel.refresh_downloads()

    def _install_row_for_selection(self) -> int | None:
        """Ausgewählte Zeile der Modliste → Einfügestelle (None = Auffang-Trenner)."""
        view = getattr(self, "_mod_list_view", None)
        finder = getattr(view, "install_row_for_selection", None)
        return finder() if finder else None

    def _install_anchor(self, row: int | None) -> tuple[str, bool] | None:
        """Einfügestelle als (Ordnername, dahinter).

        Normal die Zeile, vor die die neue Mod kommt. Ganz unten die
        letzte Zeile mit ``dahinter`` -- haengt bis dahin jemand etwas
        ans Ende (z. B. einen Preset-Trenner), bleibt die Mod davor.
        Zeilennummern gelten nur bis zum naechsten Neuladen der Liste.
        """
        if row is None:
            return None
        view = getattr(self, "_mod_list_view", None)
        rows = view.source_model()._rows if view is not None else []
        if 0 <= row < len(rows) and not getattr(rows[row], "is_foreign", False):
            return rows[row].folder_name, False
        # Ende der Liste oder eine fremde Zeile (stehen unten, nicht in der
        # modlist): hinter die letzte eigene Zeile davor
        for vorher in reversed(rows[:max(0, min(row, len(rows)))]):
            if not getattr(vorher, "is_foreign", False):
                return vorher.folder_name, True
        return "", True

    def _row_for_anchor(self, anker: tuple[str, bool] | None) -> int | None:
        """Gegenstück zu ``_install_anchor`` nach einem Neuladen."""
        if anker is None:
            return None
        view = getattr(self, "_mod_list_view", None)
        rows = view.source_model()._rows if view is not None else []
        name, dahinter = anker
        for i, row in enumerate(rows):
            if row.folder_name == name:
                return i + 1 if dahinter else i
        return len(rows) if dahinter else None

    def _on_archives_dropped(self, paths: list) -> None:
        """Handle archives dropped onto the mod list."""
        if not self._current_instance_path:
            return
        # Pre-filter: detect framework mods before normal/BG3 install
        remaining = [p for p in paths if not self._try_install_as_framework(Path(p))]
        if not remaining:
            self._game_panel.refresh_downloads()
            return
        if self._bg3_installer is not None:
            self._on_bg3_archives_dropped(remaining)
            self._game_panel.refresh_downloads()
            return
        self._install_archives([Path(p) for p in remaining])
        self._game_panel.refresh_downloads()

    def _on_archives_dropped_at(self, paths: list, target_row: int) -> None:
        """Handle archives dropped onto the mod list at a specific position."""
        if not self._current_instance_path:
            return
        anker = None if self._bg3_installer is not None else self._install_anchor(target_row)
        # Pre-filter: detect framework mods before normal/BG3 install
        remaining = [p for p in paths if not self._try_install_as_framework(Path(p))]
        if not remaining:
            self._game_panel.refresh_downloads()
            return
        if self._bg3_installer is not None:
            self._on_bg3_archives_dropped(remaining, insert_at=target_row)
            self._game_panel.refresh_downloads()
            return
        self._install_archives([Path(p) for p in remaining],
                               insert_at=self._row_for_anchor(anker))
        self._game_panel.refresh_downloads()

    def _on_downloads_install(self, paths: list) -> None:
        """Handle install request from the Downloads tab."""
        if not self._current_instance_path:
            return
        # BG3 uses its own installer
        if self._bg3_installer is not None:
            self._on_bg3_archives_dropped(paths)
            self._game_panel.refresh_downloads()
            return
        self._install_archives([Path(p) for p in paths],
                               insert_at=self._install_row_for_selection())
        self._game_panel.refresh_downloads()

    def _install_archives(self, archives: list[Path], insert_at: int | None = None,
                          reinstall_mod_path: Path | None = None) -> None:
        """Install one or more archives as mods.

        Duplikat-Pruefung:
        - Name berechnen, pruefen ob .mods/{name} existiert
        - NEIN → direkt installieren, kein Dialog
        - JA  → QuickInstallDialog → QueryOverwriteDialog falls nötig

        Framework mods are detected and installed directly into the game directory.
        """
        flatten = getattr(self._current_plugin, "GameFlattenArchive", True) if self._current_plugin else True
        se_dir = getattr(self._current_plugin, "ScriptExtenderDir", "") if self._current_plugin else ""
        installer = ModInstaller(
            self._current_instance_path,
            flatten=flatten,
            script_extender_dir=se_dir,
            mods_path=_active_instance_paths(self).mods,
        )
        installed = []
        frameworks_installed = []
        framework_meldungen: list[str] = []
        # „Alle ersetzen“: weitere vorhandene Mods ohne Rueckfrage ersetzen
        alle_ersetzen = False
        _prev_inserted_name: str | None = None  # Track last inserted mod for multi-DnD
        # Ein mitinstalliertes Framework laedt die Liste neu -- die Zeile
        # gilt dann nicht mehr, ihr Name schon
        _ziel = self._install_anchor(insert_at) if insert_at is not None else None

        for nummer, archive in enumerate(archives):
            weitere_folgen = nummer < len(archives) - 1
            # 1. Extract to temp
            temp_dir = installer.extract_to_temp(archive)
            if temp_dir is None:
                # Nur die Statuszeile war zu wenig: die Meldung verschwand,
                # und die Mod fehlte danach kommentarlos in der Liste.
                self.statusBar().showMessage(
                    tr("error.extract_failed", name=archive.name), 8000,
                )
                QMessageBox.warning(
                    self,
                    tr("error.extract_failed_title"),
                    tr("error.extract_failed_detail", name=archive.name),
                )
                continue

            # 1b. Charakter-Presets: keine gewoehnliche Mod, sondern eine
            # Einstellungsdatei. Aus jeder wird eine eigene kleine Mod mit
            # dem Zielpfad im Ordner -- dann traegt der normale Deploy-Weg
            # sie an die richtige Stelle, und ein Update des Frameworks
            # wirft sie nicht weg.
            if self._install_presets_from(temp_dir, archive):
                shutil.rmtree(temp_dir, ignore_errors=True)
                continue

            # 2. Check if this is a framework mod
            if self._current_plugin is not None:
                file_list = [
                    str(f.relative_to(temp_dir))
                    for f in temp_dir.rglob("*") if f.is_file()
                ]
                fw = self._current_plugin.is_framework_mod(file_list)
                if fw is not None:
                    game_path = self._current_game_path
                    if game_path:
                        # Check if framework is already installed
                        already_installed = any(
                            _path_matches(game_path, dp)
                            for dp in fw.detect_installed
                        )
                        if already_installed:
                            answer = QMessageBox.question(
                                self,
                                tr("status.framework_update_title"),
                                tr("status.framework_update_message", name=fw.name),
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.Yes,
                            )
                            if answer != QMessageBox.StandardButton.Yes:
                                shutil.rmtree(temp_dir, ignore_errors=True)
                                continue
                        result = installer.install_framework(
                            temp_dir, fw, game_path, archive_path=archive,
                        )
                        if result:
                            frameworks_installed.append(result["name"])
                            framework_meldungen.append(
                                self._after_framework_install(fw, result, already_installed))
                            self._auto_install_companion_frameworks(
                                result["name"], game_path, frameworks_installed
                            )
                        continue
                    else:
                        shutil.rmtree(temp_dir, ignore_errors=True)
                        continue

            # 2b. Heuristic: detect possible unknown framework
            if self._current_plugin is not None and self._current_game_path:
                detection = self._current_plugin.detect_possible_framework(file_list)
                if detection is not None:
                    from anvil.widgets.framework_detect_dialog import FrameworkDetectDialog
                    dlg = FrameworkDetectDialog(
                        self,
                        archive_name=archive.stem,
                        score=detection["score"],
                        reasons=detection["reasons"],
                        detected_files=detection["detected_files"],
                    )
                    _center_on_parent(dlg)
                    if dlg.exec() == QDialog.DialogCode.Accepted:
                        fw_name = dlg.framework_name()
                        fw_target = dlg.framework_target()
                        fw_detect = dlg.framework_detect_installed()
                        # Build pattern from detected files for future recognition
                        fw_pattern = [
                            Path(f).name for f in detection["detected_files"]
                        ]
                        # Create temporary FrameworkMod for installation
                        from anvil.plugins.framework_mod import FrameworkMod
                        new_fw = FrameworkMod(
                            name=fw_name,
                            pattern=fw_pattern,
                            target=fw_target,
                            description="",
                            detect_installed=fw_detect or fw_pattern,
                        )
                        game_path = self._current_game_path
                        result = installer.install_framework(
                            temp_dir, new_fw, game_path,
                            archive_path=archive,
                        )
                        if result:
                            frameworks_installed.append(result["name"])
                            # Persist to plugin JSON
                            self._current_plugin.save_framework_to_json(
                                fw_name, fw_target,
                                fw_detect or fw_pattern,
                                fw_pattern,
                            )
                        continue
                    # User declined — install as normal mod (fall through)

            # 3. FOMOD installer check
            fomod_name_override = None
            fomod_config_for_save = None   # held for post-install choices save
            fomod_selections_for_save = None
            fomod_flags_for_save = None
            fomod_xml = detect_fomod(temp_dir)
            if fomod_xml is not None:
                config = parse_fomod(fomod_xml)
                if config is not None and config.install_steps:
                    # FOMOD Selection Memory: try to load previous choices
                    previous_choices = None
                    # Priority 1: explicit reinstall path (from context menu)
                    if reinstall_mod_path and reinstall_mod_path.is_dir():
                        previous_choices = load_fomod_choices(reinstall_mod_path, config)
                    # Priority 2: check by FOMOD info name
                    if previous_choices is None:
                        candidate_name = None
                        info_pre = parse_fomod_info(fomod_xml.parent)
                        if "name" in info_pre:
                            candidate_name = info_pre["name"]
                        elif config.module_name and config.module_name != "FOMOD Package":
                            candidate_name = config.module_name
                        if candidate_name:
                            candidate_path = installer.mods_path / candidate_name
                            if candidate_path.is_dir():
                                previous_choices = load_fomod_choices(candidate_path, config)
                    # Priority 3: check by archive stem name
                    if previous_choices is None:
                        stem_name = installer.suggest_name(archive)
                        stem_path = installer.mods_path / stem_name
                        if stem_path.is_dir():
                            previous_choices = load_fomod_choices(stem_path, config)

                    dlg = FomodDialog(config, temp_dir, parent=self,
                                      previous_choices=previous_choices)
                    _center_on_parent(dlg)
                    if dlg.exec() != QDialog.DialogCode.Accepted:
                        shutil.rmtree(temp_dir, ignore_errors=True)
                        continue
                    # Save choices data for post-install persistence
                    fomod_config_for_save = config
                    fomod_selections_for_save = dlg.step_selections()
                    fomod_flags_for_save = dlg.flags()
                    all_files = collect_fomod_files(
                        config, dlg.selected_plugins(), dlg.flags()
                    )
                    # Read FOMOD info BEFORE deleting temp_dir (K3 fix)
                    info = parse_fomod_info(fomod_xml.parent)
                    new_temp = assemble_fomod_files(temp_dir, all_files)
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    if new_temp is None:
                        continue
                    temp_dir = new_temp
                    # Use FOMOD name for suggestion
                    if "name" in info:
                        fomod_name_override = info["name"]
                    elif config.module_name and config.module_name != "FOMOD Package":
                        fomod_name_override = config.module_name
                elif config is not None and config.required_files:
                    # No steps but required files — install them directly
                    # Read FOMOD info BEFORE deleting temp_dir (K3 fix)
                    info = parse_fomod_info(fomod_xml.parent)
                    new_temp = assemble_fomod_files(temp_dir, config.required_files)
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    if new_temp is None:
                        continue
                    temp_dir = new_temp
                    if "name" in info:
                        fomod_name_override = info["name"]
            else:
                # Kein XML-FOMOD — evtl. ein Script-FOMOD (C#), das Anvil nicht ausführen kann
                if detect_fomod_script(temp_dir) is not None:
                    reply = QMessageBox.question(
                        self, tr("fomod.script_title"), tr("fomod.script_message"),
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if reply != QMessageBox.StandardButton.Yes:
                        shutil.rmtree(temp_dir, ignore_errors=True)
                        continue

            # 4. Normal mod installation
            best, variants = installer.suggest_names(archive)
            if fomod_name_override:
                best = fomod_name_override
                if best not in variants:
                    variants.insert(0, best)
            mod_name = best
            dest = installer.mods_path / mod_name

            # Vorlage: Dialog bei JEDER Installation — Name +
            # Kategorie bestätigen.
            install_category_id = 0
            try:
                archive_size = Path(archive).stat().st_size
            except OSError:
                archive_size = 0
            cats = [
                (c["id"], c["name"])
                for c in self._category_manager.all_categories()
            ]
            alte_meta: dict[str, str] = {}
            still_ersetzt = alle_ersetzen and dest.exists()
            if still_ersetzt:
                # Ohne Rueckfrage ersetzen -- Kategorie, Notizen, Farbe bleiben
                from anvil.core.mod_metadata import read_meta_ini
                alte_meta = read_meta_ini(dest)
                shutil.rmtree(dest)
            while not still_ersetzt:
                dlg = QuickInstallDialog(
                    variants, mod_name, self,
                    archive_name=Path(archive).name,
                    archive_size=archive_size,
                    fomod=fomod_xml is not None,
                    categories=cats,
                )
                _center_on_parent(dlg)
                if dlg.exec() != QDialog.DialogCode.Accepted:
                    mod_name = None
                    break
                mod_name = dlg.mod_name()
                install_category_id = dlg.category_id()
                if not mod_name:
                    continue  # empty name → show dialog again
                dest = installer.mods_path / mod_name
                if not dest.exists():
                    break  # neuer Name, kein Konflikt mehr
                # Immer noch Duplikat → QueryOverwriteDialog
                ovr = QueryOverwriteDialog(mod_name, self, more_follow=weitere_folgen)
                _center_on_parent(ovr)
                if ovr.exec() != QDialog.DialogCode.Accepted:
                    mod_name = None
                    break
                action = ovr.action()
                if action == OverwriteAction.RENAME:
                    continue  # zurück zum QuickInstallDialog
                elif action == OverwriteAction.REPLACE:
                    shutil.rmtree(dest)
                elif action == OverwriteAction.REPLACE_ALL:
                    shutil.rmtree(dest)
                    alle_ersetzen = True
                # MERGE: dest bleibt, Dateien werden reingeschrieben
                break

            if not mod_name:
                shutil.rmtree(temp_dir, ignore_errors=True)
                continue  # user cancelled

            # Install from extracted temp dir
            mod_path = installer.install_from_extracted(temp_dir, mod_name)
            if mod_path and alte_meta:
                # Was der Nutzer der alten Mod gegeben hat, bleibt; die
                # Nexus-Angaben des neuen Archivs kommen gleich darueber
                from anvil.core.mod_metadata import write_meta_ini
                # Was zur alten Fassung gehoert, bleibt draussen -- sonst
                # meldet die Liste ein Update, das schon installiert ist
                for alt in _NUR_ALTE_FASSUNG:
                    alte_meta.pop(alt, None)
                write_meta_ini(mod_path, alte_meta)
            if mod_path:
                # Kategorie aus dem Install-Dialog übernehmen
                if install_category_id:
                    from anvil.core.mod_metadata import write_meta_ini
                    write_meta_ini(
                        mod_path, {"category": str(install_category_id)})

                # FOMOD Selection Memory: save choices after installation
                if fomod_config_for_save and fomod_selections_for_save is not None:
                    save_fomod_choices(
                        mod_path, fomod_config_for_save,
                        fomod_selections_for_save, fomod_flags_for_save or {},
                    )

                # Transfer Nexus info from download .meta to mod meta.ini
                meta_file = Path(str(archive) + ".meta")
                if meta_file.is_file():
                    cp_meta = configparser.ConfigParser(interpolation=None)
                    try:
                        cp_meta.read(str(meta_file), encoding="utf-8")
                        if cp_meta.has_section("General"):
                            dl_mod_id = cp_meta.get("General", "modID", fallback="0")
                            dl_name = cp_meta.get("General", "name", fallback="")
                            dl_version = cp_meta.get("General", "version", fallback="")
                            dl_game = cp_meta.get("General", "gameName", fallback="")
                            dl_picture = cp_meta.get("General", "nexusPicture", fallback="")
                            if dl_mod_id and dl_mod_id != "0":
                                from anvil.core.mod_metadata import write_meta_ini
                                nexus_data = {
                                    "modid": dl_mod_id,
                                    "installationFile": Path(archive).name,
                                    "version": dl_version,
                                    "newestVersion": dl_version,
                                    "gameName": dl_game,
                                    "repository": "Nexus",
                                }
                                if dl_name:
                                    nexus_data["nexusName"] = dl_name
                                if dl_picture:
                                    nexus_data["nexusPicture"] = dl_picture
                                if dl_game:
                                    nexus_data["nexusURL"] = f"https://www.nexusmods.com/{dl_game}/mods/{dl_mod_id}"
                                write_meta_ini(mod_path, nexus_data)
                    except (configparser.Error, OSError):
                        pass
                else:
                    # Fallback: parse modID from Nexus filename (manual download)
                    from anvil.core.nexus_filename_parser import extract_nexus_mod_id
                    parsed_id = extract_nexus_mod_id(Path(archive).name)
                    if parsed_id:
                        from anvil.core.mod_metadata import write_meta_ini
                        write_meta_ini(mod_path, {
                            "modid": str(parsed_id),
                            "installationFile": Path(archive).name,
                            "repository": "Nexus",
                        })

                # Ohne Zielzeile faengt der Auffang-Trenner den Zugang
                # auf. Erst anlegen, dann lesen -- das Anlegen schreibt
                # die Liste selbst.
                sammel = "" if insert_at is not None else self._ensure_catch_all_separator()
                mod_names = _read_order(self)
                if mod_path.name not in mod_names:
                    if insert_at is not None:
                        if _prev_inserted_name and _prev_inserted_name in mod_names:
                            # 2nd+ mod: insert right after the previously
                            # installed mod (stays in same separator)
                            pos = mod_names.index(_prev_inserted_name) + 1
                        else:
                            # 1st mod: Bezugszeile per Ordnername in der
                            # modlist wiederfinden
                            ref_name, dahinter = _ziel or ("", True)
                            if ref_name and ref_name in mod_names:
                                pos = mod_names.index(ref_name) + (1 if dahinter else 0)
                            else:
                                pos = len(mod_names)
                            # Ein ausgeblendeter Trenner (anderes Profil)
                            # fehlt in der Liste. Steht er direkt vor der
                            # Zielzeile, gehoert die neue Mod davor.
                            from anvil.core.shared_mods import before_block
                            pos = before_block(
                                mod_names, pos,
                                getattr(self, "_owner_block", set()))
                        mod_names.insert(pos, mod_path.name)
                        _prev_inserted_name = mod_path.name
                    else:
                        mod_names.insert(
                            catch_all_position(mod_names, sammel),
                            mod_path.name,
                        )
                    _write_order(self, mod_names)
                # enabled=False → do NOT add to active_mods.json (default = disabled)
                installed.append(mod_path.name)
                # Mark as installed in .meta
                downloads_dir = _active_instance_paths(self).downloads
                if archive.parent == downloads_dir:
                    self._write_install_meta(archive, mod_path.name)
                    # Auto-hide: removed=true in Meta wenn Setting aktiv
                    s = self._settings()
                    if s.value("Interface/hide_downloads_after_install", False, type=bool):
                        meta_path = Path(str(archive) + ".meta")
                        cp = configparser.ConfigParser()
                        cp.optionxform = str  # CamelCase-Keys beibehalten
                        if meta_path.is_file():
                            try:
                                cp.read(str(meta_path), encoding="utf-8")
                            except Exception as exc:
                                print(f"[META] parse failed: {meta_path}: {exc}", flush=True)
                        if not cp.has_section("General"):
                            cp.add_section("General")
                        cp.set("General", "removed", "true")
                        try:
                            with open(meta_path, "w", encoding="utf-8") as f:
                                cp.write(f)
                        except OSError:
                            pass
            else:
                shutil.rmtree(temp_dir, ignore_errors=True)
                QMessageBox.warning(
                    self, tr("error.install_failed_title"),
                    tr("error.install_failed_message", name=mod_name),
                )

        # Show status messages
        if frameworks_installed:
            names = ", ".join(frameworks_installed)
            self.statusBar().showMessage(tr("status.framework_installed", names=names), 5000)
            # Die Statuszeile allein uebersieht man -- deutlich melden
            if framework_meldungen:
                from anvil.widgets.toast import Toast
                Toast(self, "\n".join(framework_meldungen))

        if not installed and not frameworks_installed:
            return

        # Reload mod list (reuses _reload_mod_list which handles framework filtering)
        self._reload_mod_list()

        # Setting 3: Update-Check after installation
        s = self._settings()
        if (
            installed
            and s.value("ModList/check_updates_after_install", True, type=bool)
            and s.value("Nexus/tracking_enabled", True, type=bool)
            and self._nexus_api.has_api_key()
            and self._current_plugin
        ):
            nexus_slug = (
                getattr(self._current_plugin, "GameNexusName", "")
                or getattr(self._current_plugin, "GameShortName", "")
            )
            if nexus_slug:
                queue = []
                for mod_folder_name in installed:
                    for entry in self._current_mod_entries:
                        if entry.name == mod_folder_name and entry.nexus_id > 0:
                            queue.append((
                                entry.display_name or entry.name,
                                entry.nexus_id,
                                entry.version,
                                entry.install_path,
                            ))
                            break
                if queue:
                    already_running = bool(self._pending_update_check)
                    self._update_check_queue.extend(queue)
                    self._update_check_slug = nexus_slug
                    if not already_running:
                        self._update_check_next()

        if installed:
            names = ", ".join(installed)
            self.statusBar().showMessage(tr("status.installed", names=names), 5000)
            self._schedule_redeploy()

    def _update_check_next(self) -> None:
        """Send the next update-check request from the queue."""
        if not self._update_check_queue:
            # Erst am Ende einmal neu laden, damit die Hinweise erscheinen
            if getattr(self, "_update_check_changed", False):
                self._update_check_changed = False
                self._reload_mod_list()
            return
        if not self._update_check_slug:
            self._update_check_queue.clear()
            return
        name, nexus_id, version, mod_path = self._update_check_queue.pop(0)
        self._pending_update_check = (name, nexus_id, version, mod_path)
        self._nexus_api.update_check_mod(self._update_check_slug, nexus_id)

    def _write_install_meta(self, archive: Path, mod_name: str) -> None:
        """Write installed=true and installationFile=mod_name to the archive's .meta file."""
        meta_path = Path(str(archive) + ".meta")
        cp = configparser.ConfigParser()
        cp.optionxform = str  # CamelCase-Keys beibehalten
        if meta_path.is_file():
            try:
                cp.read(str(meta_path), encoding="utf-8")
            except Exception as exc:
                print(f"[META] parse failed: {meta_path}: {exc}", flush=True)
        if not cp.has_section("General"):
            cp.add_section("General")
        cp.set("General", "installed", "true")
        cp.set("General", "installationFile", mod_name)
        try:
            with open(meta_path, "w", encoding="utf-8") as f:
                cp.write(f)
        except OSError:
            pass

    def _clear_install_meta(self, mod_name: str) -> None:
        """Find the .meta file that references mod_name and set installed=false."""
        if not self._current_instance_path:
            return
        downloads_path = _active_instance_paths(self).downloads
        if not downloads_path.is_dir():
            return
        for meta_file in downloads_path.glob("*.meta"):
            cp = configparser.ConfigParser()
            cp.optionxform = str  # CamelCase-Keys beibehalten
            try:
                cp.read(str(meta_file), encoding="utf-8")
            except Exception:
                continue
            if cp.get("General", "installationFile", fallback="") == mod_name:
                cp.set("General", "installed", "false")
                try:
                    with open(meta_file, "w", encoding="utf-8") as f:
                        cp.write(f)
                except OSError:
                    pass
                break

    def _update_install_meta_name(self, old_name: str, new_name: str) -> None:
        """Update installationFile in the .meta file when a mod is renamed."""
        if not self._current_instance_path:
            return
        downloads_path = _active_instance_paths(self).downloads
        if not downloads_path.is_dir():
            return
        for meta_file in downloads_path.glob("*.meta"):
            cp = configparser.ConfigParser()
            cp.optionxform = str  # CamelCase-Keys beibehalten
            try:
                cp.read(str(meta_file), encoding="utf-8")
            except Exception as exc:
                print(f"[META] parse failed: {meta_file}: {exc}", flush=True)
                continue
            if cp.get("General", "installationFile", fallback="") == old_name:
                cp.set("General", "installationFile", new_name)
                try:
                    with open(meta_file, "w", encoding="utf-8") as f:
                        cp.write(f)
                except OSError:
                    pass
                break
