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
from anvil.core.temp_space import remove_entries, temp_entries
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
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _main, _active_instance_paths, _read_order, _write_order


# Schluessel der meta.ini, die zur ersetzten Fassung gehoeren
_NUR_ALTE_FASSUNG = ("version", "newestVersion", "ignoredVersion", "nexusUpdated",
                     "installDate", "installationFile", "fileid", "newestFileId",
                     "newestFileName", "fileCategory", "lastUpdateCheck", "merged",
                     "newestUploaded", "newestGameVersions")
# Nach dem Zusammenfuehren neu zu pruefen
_NACH_ZUSAMMENFUEHREN = ("newestFileId", "newestFileName", "fileCategory",
                         "lastUpdateCheck", "nexusUpdated", "newestUploaded",
                         "newestGameVersions")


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
        zeile = self._install_row_for_selection()
        anker, ort = self._install_anchor(zeile), _main(self, "_bl_install_place", zeile)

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
                               insert_at=self._row_for_anchor(anker), body_place=ort)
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
        if row is None or _main(self, "_bl_view_on", default=False):
            return None     # Körper-Liste offen: eigener Weg (_bl_install_place)
        view = getattr(self, "_mod_list_view", None)
        rows = view.source_model()._rows if view is not None else []
        # Im Körper-Bereich: oben in Default (der Bereich hat eine eigene Liste)
        row = max(row, _main(self, "_bl_first_row", default=0))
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
        ort = _main(self, "_bl_install_place", None)
        # Pre-filter: detect framework mods before normal/BG3 install
        remaining = [p for p in paths if not self._try_install_as_framework(Path(p))]
        if not remaining:
            self._game_panel.refresh_downloads()
            return
        if self._bg3_installer is not None:
            self._on_bg3_archives_dropped(remaining)
            self._game_panel.refresh_downloads()
            return
        self._install_archives([Path(p) for p in remaining], body_place=ort)
        self._game_panel.refresh_downloads()

    def _on_archives_dropped_at(self, paths: list, target_row: int) -> None:
        """Handle archives dropped onto the mod list at a specific position."""
        if not self._current_instance_path:
            return
        anker = None if self._bg3_installer is not None else self._install_anchor(target_row)
        ort = _main(self, "_bl_install_place", target_row)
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
                               insert_at=self._row_for_anchor(anker), body_place=ort)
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
        zeile = self._install_row_for_selection()
        self._install_archives([Path(p) for p in paths], insert_at=zeile,
                               body_place=_main(self, "_bl_install_place", zeile))
        self._game_panel.refresh_downloads()

    def _install_archives(self, archives: list[Path], insert_at: int | None = None,
                          reinstall_mod_path: Path | None = None, body_place=None) -> None:
        if getattr(self, "_main_view", False):
            # Ins Haupt-Profil wird nicht installiert: zurück ins offene Profil
            self._main_view = False
            _main(self, '_main_set_read_only', False)
            insert_at = None
            self._reload_mod_list()
        # Update-Pruefungen warten, bis die Liste wieder stimmt
        if _main(self, "_bl_view_on", default=False):
            insert_at = None
        vorher = _main(self, "_bl_names")
        if not getattr(self, "_install_depth", 0):
            self._install_temp_before = temp_entries()
        self._install_depth = getattr(self, "_install_depth", 0) + 1
        self._installed_now: list[str] = []
        try:
            self._install_archives_now(archives, insert_at, reinstall_mod_path)
        except Exception:
            _main(self, "_reload_mod_list")     # was vorher fertig wurde, gehört in die Liste
            raise
        finally:
            self._install_depth -= 1
            if not self._install_depth:
                # Bricht eine Installation mittendrin ab (z. B. Platte voll),
                # bleibt ihr Entpackordner sonst liegen
                remove_entries(temp_entries() - self._install_temp_before)
                self._updates_resume()
                _main(self, "_bl_after_install", vorher, body_place)

    def _install_archives_now(self, archives: list[Path], insert_at: int | None = None,
                              reinstall_mod_path: Path | None = None) -> None:
        """Install one or more archives as mods.

        Duplikat-Pruefung:
        - Name berechnen, pruefen ob .mods/{name} existiert
        - NEIN → direkt installieren, kein Dialog
        - JA  → QuickInstallDialog → QueryOverwriteDialog falls nötig

        Framework mods are detected and installed directly into the game directory.
        """
        if self._storage_blocked_notice():
            return      # Ordner fehlt: nichts unter einem fehlenden Mountpunkt anlegen
        flatten = getattr(self._current_plugin, "GameFlattenArchive", True) if self._current_plugin else True
        se_dir = getattr(self._current_plugin, "ScriptExtenderDir", "") if self._current_plugin else ""
        installer = ModInstaller(
            self._current_instance_path,
            flatten=flatten,
            script_extender_dir=se_dir,
            mods_path=_active_instance_paths(self).mods,
        )
        installed = self._installed_now = []
        # Für den Kleiderschrank: nur Ordner, die es vorher nicht gab
        _vorher = {p.name for p in installer.mods_path.iterdir()} if installer.mods_path.is_dir() else set()
        neu_installiert = []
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
                        already_installed = self._fw_already_installed(fw)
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
                            store_root=self._fw_store_root(),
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

            # 2b. Heuristic: detect possible unknown framework -- nicht bei einem
            # angeforderten Update: die installierte Mod ist schon eine normale Mod
            if (self._current_plugin is not None and self._current_game_path
                    and not self._update_requested(archive)):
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
                            store_root=self._fw_store_root(),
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

            # Neue Fassung einer installierten Mod: ersetzt sie an ihrer Stelle
            # (beim Neu-Installieren steht das Ziel schon fest)
            update_ordner = (None if reinstall_mod_path
                             else self._update_target_for(archive))
            # Der Merker stammt nur aus diesem _update_target_for-Aufruf
            if not reinstall_mod_path and getattr(self, "_update_skip_archive", False):
                shutil.rmtree(temp_dir, ignore_errors=True)
                continue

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
                    alt_pfad = reinstall_mod_path or (
                        installer.mods_path / update_ordner if update_ordner else None)
                    if alt_pfad and alt_pfad.is_dir():
                        previous_choices = load_fomod_choices(alt_pfad, config)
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
                        if update_ordner:
                            self._update_user_skipped = True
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
            nur_eintragen = auch_hier = False  # Mod liegt schon woanders (Fenster)
            still_ersetzt = (alle_ersetzen and dest.exists()   # liegt sie woanders: fragen
                             and not self._lies_elsewhere(mod_name)
                             and not _main(self, "_pg_foreign_folder", mod_name, default=False))
            if update_ordner:
                # Alte Fassung kommt in die Sicherung, Name und Platz bleiben
                mod_name = update_ordner
                dest = installer.mods_path / mod_name
                alte_meta = self._update_take_old(dest)
                if alte_meta is None:
                    mod_name = None
                still_ersetzt = True
            elif still_ersetzt:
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
                fremd = _main(self, "_pg_foreign_ask", mod_name, default="")
                if fremd == "rename":
                    continue  # Ordner einer anderen Profil-Gruppe: nie ersetzen
                if fremd:
                    mod_name = None     # vorhandene Mod eingetragen (oder abgebrochen)
                    break
                wahl = self._ask_other_profile(mod_name, archive)
                if wahl == "rename":
                    continue
                if wahl:
                    if wahl == "cancel":
                        mod_name = None
                    elif wahl in ("replace", "replace_use"):
                        from anvil.core.mod_metadata import read_meta_ini
                        alte_meta = read_meta_ini(dest)  # Kategorie, Notizen, Farbe bleiben
                        shutil.rmtree(dest)
                    auch_hier = wahl in ("use", "replace_use", "merge_use")
                    nur_eintragen = wahl == "use"
                    break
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
            zusammen = (not update_ordner and not nur_eintragen
                        and (installer.mods_path / mod_name).is_dir())
            bisher = {}
            if zusammen:
                # Eingemischt wird oft nur eine Option: die Mod bleibt bei
                # ihrer Datei, sonst kaemen deren Updates nie mehr
                from anvil.core.mod_metadata import read_meta_ini
                vorher_meta = read_meta_ini(installer.mods_path / mod_name)
                vorher_neueste = vorher_meta.get("newestFileId", "")
                datei = vorher_meta.get("fileid", "") if vorher_meta.get("fileid", "") != "0" else ""
                if datei or vorher_meta.get("installationFile"):
                    bisher = {"modid": vorher_meta.get("modid", ""), "fileid": datei,
                              "version": vorher_meta.get("version", ""),
                              "newestVersion": vorher_meta.get("newestVersion", "")}
                    if vorher_meta.get("installationFile"):
                        bisher["installationFile"] = vorher_meta["installationFile"]
            if nur_eintragen:
                shutil.rmtree(temp_dir, ignore_errors=True)
                mod_path = installer.mods_path / mod_name
            else:
                mod_path = installer.install_from_extracted(temp_dir, mod_name)
            if update_ordner and not mod_path:
                self._update_restore_old()
            if mod_path and alte_meta:
                # Was der Nutzer der alten Mod gegeben hat, bleibt; die
                # Nexus-Angaben des neuen Archivs kommen gleich darueber
                from anvil.core.mod_metadata import write_meta_ini
                # Was zur alten Fassung gehoert, bleibt draussen -- sonst
                # meldet die Liste ein Update, das schon installiert ist
                for alt in _NUR_ALTE_FASSUNG:
                    alte_meta.pop(alt, None)
                write_meta_ini(mod_path, alte_meta)
            if update_ordner and mod_path:
                self._update_after_success(mod_path, Path(archive))
            if mod_path:
                if not nur_eintragen:  # Dateien und Angaben bleiben, wie sie sind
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
                    nexus_bekannt = False
                    dl_file_id = "0"
                    if meta_file.is_file():
                        cp_meta = configparser.ConfigParser(interpolation=None)
                        try:
                            cp_meta.read(str(meta_file), encoding="utf-8")
                            if cp_meta.has_section("General"):
                                dl_mod_id = cp_meta.get("General", "modID", fallback="0")
                                dl_file_id = cp_meta.get("General", "fileID", fallback="0")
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
                                    if dl_file_id and dl_file_id != "0":
                                        nexus_data["fileid"] = dl_file_id
                                        nexus_data["newestFileId"] = dl_file_id
                                    if dl_name:
                                        nexus_data["nexusName"] = dl_name
                                    if dl_picture:
                                        nexus_data["nexusPicture"] = dl_picture
                                    if dl_game:
                                        nexus_data["nexusURL"] = f"https://www.nexusmods.com/{dl_game}/mods/{dl_mod_id}"
                                    write_meta_ini(mod_path, nexus_data)
                                    nexus_bekannt = True
                        except (configparser.Error, OSError):
                            pass
                    # Eine .meta ohne modID legt Anvil selbst an (Ausblenden,
                    # Installiert-Vermerk) -- dann zaehlt der Dateiname
                    if not nexus_bekannt:
                        # Fallback: parse modID from Nexus filename (manual download)
                        from anvil.core.nexus_filename_parser import extract_nexus_mod_id
                        parsed_id = extract_nexus_mod_id(Path(archive).name)
                        from anvil.core.mod_metadata import write_meta_ini
                        # Der Archivname reicht der Pruefung, um Nexus per
                        # Pruefsumme zu fragen
                        daten = {"installationFile": Path(archive).name}
                        if parsed_id:
                            daten.update(modid=str(parsed_id), repository="Nexus")
                        write_meta_ini(mod_path, daten)
                    if zusammen:
                        from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
                        # Von einer anderen Mod-Seite: dann gilt die neue ganz
                        jetzt = read_meta_ini(mod_path).get("modid", "")
                        neue_datei = dl_file_id if dl_file_id not in ("", "0") else ""
                        auftrag = (int(jetzt) if jetzt.isdigit() else 0,
                                   int(neue_datei) if neue_datei.isdigit() else 0)
                        if jetzt != bisher.get("modid"):
                            bisher = {"fileid": neue_datei}
                        elif neue_datei and (neue_datei == vorher_neueste
                                             or self._update_requests.get(auftrag) == mod_name):
                            # Die gemeldete neue Datei selbst eingemischt: aktuell
                            bisher = {}
                            self._update_requests.pop(auftrag, None)
                        write_meta_ini(mod_path, {**dict.fromkeys(_NACH_ZUSAMMENFUEHREN, ""),
                                                  **bisher, "merged": "true"})

                if auch_hier:  # erst nach gelungener Installation
                    self._also_here(mod_path.name)
                # Ohne Zielzeile faengt der Auffang-Trenner den Zugang
                # auf. Erst anlegen, dann lesen -- das Anlegen schreibt
                # die Liste selbst.
                sammel = ("" if insert_at is not None or update_ordner
                          else self._ensure_catch_all_separator())
                mod_names = _read_order(self)
                if mod_path.name not in mod_names:
                    if mod_path.name not in _vorher:
                        neu_installiert.append(mod_path.name)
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
                        mod_names.insert(self._catch_all_insert(
                            mod_names, sammel, _prev_inserted_name, bool(update_ordner)),
                            mod_path.name)
                        _prev_inserted_name = mod_path.name
                    _write_order(self, mod_names)
                self._also_place_others(mod_path.name)
                # enabled=False → do NOT add to active_mods.json (default = disabled)
                installed.append(mod_path.name)
                self._updates_mark_touched([mod_path.name])
                # Mark as installed in .meta
                downloads_dir = _active_instance_paths(self).downloads
                if archive.parent == downloads_dir:
                    self._write_install_meta(archive, mod_path.name)
                    # Auto-hide: removed=true in Meta wenn Setting aktiv
                    s = self._settings()
                    if s.value("Interface/hide_downloads_after_install", False, type=bool):
                        meta_path = Path(str(archive) + ".meta")
                        cp = configparser.ConfigParser(interpolation=None)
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

        # Neue Mods gleich auf Updates pruefen
        if installed:
            self._updates_after_install(installed)

        if installed:
            names = ", ".join(installed)
            self.statusBar().showMessage(tr("status.installed", names=names), 5000)
            self._schedule_redeploy()
            # Kleidung kommt gleich in den Kleiderschrank
            self._wardrobe_after_install(neu_installiert)
            # stört sich eine neue Mod mit einer eingeschalteten?
            self._crash_new_after_install(neu_installiert)

    def _write_install_meta(self, archive: Path, mod_name: str) -> None:
        """Write installed=true and installationFile=mod_name to the archive's .meta file."""
        meta_path = Path(str(archive) + ".meta")
        cp = configparser.ConfigParser(interpolation=None)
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

    def _clear_install_meta(self, mod_name: str, unhide: bool = False) -> None:
        """Set installed=false in the .meta files that reference mod_name."""
        if not self._current_instance_path:
            return
        from anvil.core.download_meta import mark_not_installed
        mark_not_installed(_active_instance_paths(self).downloads, mod_name, unhide)

    def _update_install_meta_name(self, old_name: str, new_name: str) -> None:
        """Update installationFile in the .meta files when a mod is renamed."""
        if not self._current_instance_path:
            return
        from anvil.core.download_meta import rename_installed
        rename_installed(_active_instance_paths(self).downloads, old_name, new_name)
