"""Hauptfenster: Framework-Kontextmenü und seine Aktionen."""

from __future__ import annotations

from pathlib import Path

import configparser
import fnmatch
import shutil

from PySide6.QtWidgets import (
    QVBoxLayout,
    QMessageBox,
    QDialog,
    QFileDialog,
    QMenu,
    QTextEdit,
    QDialogButtonBox,
)
from anvil.core.subprocess_env import host_open_path, host_open_url
from anvil.core.ui_helpers import _center_on_parent
from anvil.core.case_paths import CaseIndex
from anvil.core.mod_installer import ModInstaller, SUPPORTED_EXTENSIONS, is_installable_archive
from anvil.core import framework_state, framework_store
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths, _main


class _FrameworkMenuMixin:
    # ── Framework context menu + handlers ──────────────────────────

    def _build_fw_dict(self, fw, installed: bool) -> dict:
        """Build a framework UI-dict enriched with per-instance state."""
        raw = framework_state.load(self._current_instance_path) \
            if self._current_instance_path else {}
        entry = raw.get(fw.name)
        if entry is None:
            active = True
            version = ""
        else:
            active = bool(entry.get("active", True))
            version = str(entry.get("version", ""))
        if self._current_instance_path is not None:
            # An/aus steht in frameworks.txt -- gilt für alle Profile
            active = framework_store.is_enabled(self._current_instance_path, fw.name)
        critical = bool(getattr(fw, "essential", False))
        update = ""
        if installed:
            # Erkannt aus Log/Installation/meta.ini -- der Zustand allein kennt oft nichts
            version = self._fw_installed_versions().get(fw.name, version)
            res = self._fw_update_for(fw.name, version)
            update = res.newest if res is not None else ""
        return {
            "name": fw.name,
            "description": fw.description,
            "installed": installed,
            "active": active,
            "version": version,
            "update": update,
            "is_critical": critical,
            "nexus_id": int(getattr(fw, "nexus_id", 0) or 0),
        }

    def _fw_nexus_url(self, fw_data: dict) -> str:
        """Seite des Frameworks auf Nexus, oder leer."""
        nummer = int(fw_data.get("nexus_id") or 0)
        spiel = (getattr(self._current_plugin, "GameNexusName", "")
                 or getattr(self._current_plugin, "GameShortName", "")) \
            if self._current_plugin is not None else ""
        if nummer <= 0 or not spiel:
            return ""
        return f"https://www.nexusmods.com/{spiel}/mods/{nummer}"

    def _fw_any_on_nexus(self) -> bool:
        return bool(self._current_plugin and any(
            fw.nexus_id > 0 and inst for fw, inst in self._current_plugin.get_installed_frameworks()
        ))

    def _fw_can_check_updates(self) -> bool:
        return (self._nexus_api.has_api_key() and self._fw_any_on_nexus()
                and getattr(self, "_bg3_installer", None) is None)

    def _fw_empty_menu(self, global_pos) -> None:
        """Rechtsklick auf die freie Fläche neben den Frameworks."""
        menu = QMenu(self)
        act_relock = self._fw_add_relock(menu)
        act_install = menu.addAction(tr("context.install_framework"))
        menu.addSeparator()
        act = menu.addAction(tr("context.fw_check_update"))
        act.setEnabled(self._fw_can_check_updates())
        gewaehlt = menu.exec(global_pos)
        if gewaehlt is act_install:
            self._fw_install_from_file()
        elif gewaehlt is act:
            self._fw_updates_check(quiet=False)
        elif act_relock is not None and gewaehlt is act_relock:
            self._relock_game()

    def _fw_add_relock(self, menu: QMenu):
        """Spiel läuft, das Glas wurde weggeklickt: wie in der Mod-Liste oben „Wieder sperren“."""
        if not self._can_relock_game():
            return None
        act = menu.addAction(tr("context.relock"))
        menu.addSeparator()
        return act

    def _on_fw_context_menu(self, global_pos, fw_data: dict) -> None:
        """Context menu for framework mods."""
        if self._storage_blocked_notice():
            return
        if not fw_data:
            self._fw_empty_menu(global_pos)
            return
        menu = QMenu(self)
        act_relock = self._fw_add_relock(menu)
        name = fw_data.get("name", "")
        installed = fw_data.get("installed", False)
        critical = bool(fw_data.get("is_critical", False))

        act_install = menu.addAction(tr("context.install_framework"))
        act_reinstall = menu.addAction(tr("context.reinstall_framework"))
        act_uninstall = menu.addAction(tr("context.uninstall_framework"))
        act_uninstall.setEnabled(installed)

        menu.addSeparator()

        act_nexus_query_fw = menu.addAction(tr("context.nexus_query_frameworks"))
        _has_fw = self._fw_any_on_nexus()
        act_nexus_query_fw.setEnabled(self._nexus_api.has_api_key() and _has_fw)

        act_check_update = menu.addAction(tr("context.fw_check_update"))
        # Prueft alle Frameworks -- deshalb auch auf jeder anderen Zeile
        act_check_update.setEnabled(self._fw_can_check_updates())
        act_get_update = None
        if fw_data.get("update"):
            act_get_update = menu.addAction(
                tr("fwupd.get", version=fw_data["update"]))
        act_nexus_open = menu.addAction(tr("context.fw_open_nexus"))
        act_nexus_open.setEnabled(bool(self._fw_nexus_url(fw_data)))

        menu.addSeparator()
        act_explorer = menu.addAction(tr("context.open_file_manager"))
        menu.addSeparator()
        act_info = menu.addAction(tr("context.fw_info"))
        act_info.setEnabled(installed)

        chosen = menu.exec(global_pos)
        if not chosen:
            return

        if act_relock is not None and chosen == act_relock:
            self._relock_game()
        elif chosen == act_info:
            self._fw_show_info(fw_data)
        elif chosen == act_nexus_open:
            host_open_url(self._fw_nexus_url(fw_data), self)
        elif chosen == act_nexus_query_fw:
            self._query_framework_nexus()
        elif chosen == act_check_update:
            # Eigene Framework-Pruefung: Ergebnis bleibt im Bereich sichtbar
            self._fw_updates_check(quiet=False)
        elif act_get_update is not None and chosen == act_get_update:
            self._fw_update_get(fw_data)
        elif chosen == act_install:
            self._fw_install_from_file()
        elif chosen == act_reinstall:
            self._fw_reinstall(name)
        elif chosen == act_uninstall:
            self._fw_uninstall(name)
        elif chosen == act_explorer:
            inst = self._current_instance_path
            if inst is not None and framework_store.is_stored(inst, name):
                host_open_path(str(framework_store.folder_for(inst, name)))
            elif self._current_game_path and self._current_game_path.is_dir():
                # Open the directory where the framework is actually installed
                target_dir = self._current_game_path
                if self._current_plugin:
                    for fw in self._current_plugin.all_framework_mods():
                        if fw.name == name:
                            # Use last existing detect_installed path (most specific)
                            for det in fw.detect_installed:
                                candidate = (self._current_game_path / det).parent
                                if candidate.is_dir():
                                    target_dir = candidate
                            break
                host_open_path(str(target_dir))

    def _fw_install_from_file(self) -> None:
        """Rechtsklick „Framework installieren…“: Archiv wählen, dann wie beim Hineinziehen."""
        if not self._current_instance_path or not self._current_plugin:
            return
        if self._refuse_while_game_runs(tr("dialog.install_framework_title")):
            return
        start = self._current_downloads_path
        if not start or not start.is_dir():
            start = Path.home()
        muster = " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTENSIONS))
        # Nexus-Downloads heißen oft nur nach ihrer UUID, ohne Endung
        files, _ = QFileDialog.getOpenFileNames(
            self,
            tr("dialog.install_framework_title"),
            str(start),
            f"{tr('dialog.install_framework_filter')} ({muster});;{tr('proton_tools.all_files')}",
        )
        if not files:
            return
        # Das Spiel kann gestartet sein, während das Fenster offen war
        if self._refuse_while_game_runs(tr("dialog.install_framework_title")):
            return
        archive = [f for f in files if is_installable_archive(f)]
        abgelehnt = [Path(f).name for f in files if f not in archive]
        if abgelehnt:
            QMessageBox.warning(
                self, tr("dialog.install_framework_title"),
                tr("dialog.install_framework_no_archive", names="\n".join(abgelehnt)),
            )
        if archive:
            self._on_fw_archives_dropped(archive)

    def _fw_reinstall(self, fw_name: str) -> None:
        """Reinstall a framework from its archive in the downloads directory."""
        if not self._current_instance_path or not self._current_plugin:
            return
        downloads_path = self._current_downloads_path
        if not downloads_path or not downloads_path.is_dir():
            QMessageBox.warning(
                self, tr("dialog.reinstall_title"),
                tr("status.no_downloads_folder"),
            )
            return

        fw_obj = None
        for fw in self._current_plugin.all_framework_mods():
            if fw.name == fw_name:
                fw_obj = fw
                break

        archive = self._find_framework_archive(downloads_path, fw_obj, fw_name)
        if not archive:
            QMessageBox.information(
                self, tr("dialog.reinstall_title"),
                tr("dialog.no_matching_archive", name=fw_name, path=str(downloads_path)),
            )
            return
        self._install_archives([archive])
        self._game_panel.refresh_downloads()

    def _find_framework_archive(
        self,
        downloads_path: Path,
        fw_obj,
        fw_name: str,
    ) -> Path | None:
        """Find the archive for a framework in the downloads directory.

        Match strategies (first winner wins, newest mtime per strategy):
          1. Nexus .meta file with matching modID (language-independent)
          2. Nexus mod-ID pattern in filename (``-{id}-`` / ``-{id}.``)
          3. Content match: extract and run ``is_framework_mod``
          4. Legacy substring match on the display name
        """
        candidates = [
            f for f in downloads_path.rglob("*")
            if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
        ]
        if not candidates:
            return None

        nexus_id = getattr(fw_obj, "nexus_id", 0) if fw_obj else 0

        def newest(files: list[Path]) -> Path | None:
            if not files:
                return None
            return max(files, key=lambda p: p.stat().st_mtime)

        # 1. Nexus .meta file with matching modID
        if nexus_id > 0:
            meta_hits: list[Path] = []
            for f in candidates:
                meta = f.with_suffix(f.suffix + ".meta")
                if not meta.is_file():
                    continue
                try:
                    cp = configparser.ConfigParser(interpolation=None, strict=False)
                    cp.read(meta, encoding="utf-8")
                    if cp.has_option("General", "modID"):
                        try:
                            if int(cp.get("General", "modID")) == nexus_id:
                                meta_hits.append(f)
                        except ValueError:
                            pass
                except (OSError, configparser.Error):
                    continue
            hit = newest(meta_hits)
            if hit:
                return hit

        # 2. Nexus ID pattern in filename
        if nexus_id > 0:
            id_str = str(nexus_id)
            id_hits = [
                f for f in candidates
                if f"-{id_str}-" in f.stem or f.stem.endswith(f"-{id_str}")
            ]
            hit = newest(id_hits)
            if hit:
                return hit

        # 3. Content match via extraction
        if fw_obj is not None:
            flatten = getattr(self._current_plugin, "GameFlattenArchive", True)
            se_dir = getattr(self._current_plugin, "ScriptExtenderDir", "")
            installer = ModInstaller(
                self._current_instance_path, flatten=flatten,
                script_extender_dir=se_dir,
                mods_path=_active_instance_paths(self).mods,
            )
            content_hits: list[Path] = []
            for f in candidates:
                temp_dir = installer.extract_to_temp(f)
                if temp_dir is None:
                    continue
                try:
                    file_list = [
                        str(p.relative_to(temp_dir))
                        for p in temp_dir.rglob("*") if p.is_file()
                    ]
                    detected = self._current_plugin.is_framework_mod(file_list)
                    if detected is not None and detected.name == fw_obj.name:
                        content_hits.append(f)
                finally:
                    shutil.rmtree(temp_dir, ignore_errors=True)
            hit = newest(content_hits)
            if hit:
                return hit

        # 4. Legacy substring fallback
        fw_lower = fw_name.lower()
        substr_hits = [f for f in candidates if fw_lower in f.stem.lower()]
        return newest(substr_hits)

    def _fw_uninstall(self, fw_name: str) -> None:
        """Framework entfernen: Ablage, alte Mod-Ordner und Kopien im Spielordner."""
        if not self._current_plugin or not self._current_game_path:
            return
        if self._refuse_while_game_runs(tr("dialog.uninstall_framework_title")):
            return
        fw_obj = None
        for fw in self._current_plugin.all_framework_mods():
            if fw.name == fw_name:
                fw_obj = fw
                break
        if not fw_obj:
            return
        # Neben-Instanzen teilen die Framework-Ablage: dort nur ausschalten
        if not _main(self, "_ci_framework_uninstall_ok", fw_name, default=True):
            return
        reply = QMessageBox.warning(
            self, tr("dialog.uninstall_framework_title"),
            tr("dialog.uninstall_framework_warning", name=fw_name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        game_path = self._current_game_path
        removed = 0

        # Eigene Ablage + Eintrag in frameworks.txt
        if self._current_instance_path:
            ablage = framework_store.folder_for(self._current_instance_path, fw_name)
            if ablage.is_dir():
                shutil.rmtree(ablage, ignore_errors=True)
                removed += 1
            framework_store.forget(self._current_instance_path, fw_name)

        # Managed framework: drop its mod folder from .mods/
        get_managed = getattr(self._current_plugin, "managed_framework_mods", None)
        if callable(get_managed) and self._current_instance_path:
            from anvil.core.mod_deployer import matches_direct_install
            from anvil.core.mod_list_io import remove_mod_globally
            pfade = _active_instance_paths(self)
            direct = [m.lower() for m in
                      getattr(self._current_plugin, "GameDirectInstallMods", []) or []]
            for folder in get_managed().get(fw_name.lower(), []):
                # Kennt das Spiel seine Framework-Ordner, nur die -- andere Mods,
                # die bloß passende Dateien mitbringen, bleiben
                if direct and not matches_direct_install(folder.lower(), direct):
                    continue
                mod_dir = pfade.mods / folder
                if mod_dir.is_dir():
                    shutil.rmtree(mod_dir, ignore_errors=True)
                    remove_mod_globally(pfade.profiles, folder)
                    removed += 1
                    if self._mod_index is not None:
                        self._mod_index.invalidate(folder)

        # Hand-installed copy in the game directory.
        # Die Erkennung (base_game._is_in_game_dir) loest Platzhalter auf,
        # das Loeschen muss das genauso tun -- sonst meldet die Liste
        # "installiert" und die Deinstallation findet nichts. Die
        # Schreibweise darf dabei abweichen, die Muster stammen aus der
        # Windows-Welt.
        namen = CaseIndex(game_path)
        for det_path in fw_obj.detect_installed:
            treffer: list[Path] = []
            if any(c in det_path for c in "*?["):
                ordner, _, muster = det_path.replace("\\", "/").rpartition("/")
                elternteil = game_path / namen.resolve(ordner) if ordner else game_path
                if elternteil.is_dir():
                    treffer = [
                        p for p in elternteil.iterdir()
                        if fnmatch.fnmatch(p.name, muster)
                        or fnmatch.fnmatch(
                            p.name, muster + framework_state.DISABLED_SUFFIX
                        )
                    ]
            else:
                full = game_path / namen.resolve(det_path)
                treffer = [
                    full,
                    full.with_name(full.name + framework_state.DISABLED_SUFFIX),
                ]
            for target in treffer:
                if target.is_file():
                    target.unlink()
                    removed += 1
                elif target.is_dir():
                    shutil.rmtree(target, ignore_errors=True)
                    removed += 1
        if removed:
            if self._current_instance_path:
                framework_state.remove(self._current_instance_path, fw_name)
            self.statusBar().showMessage(tr("status.framework_uninstalled", name=fw_name), 5000)
        else:
            self.statusBar().showMessage(tr("status.uninstall_failed"), 5000)
        self._reload_mod_list()

    def _fw_show_info(self, fw_data: dict) -> None:
        """Show info dialog for a single framework."""
        name = fw_data.get("name", "?")
        lines = [
            f"Name: {name}",
            f"{tr('label.header_description')}: {fw_data.get('description', '') or '—'}",
            f"{tr('game_panel.header_status')}: "
            f"{tr('game_panel.installed') if fw_data.get('installed') else tr('game_panel.not_installed')}",
            f"{tr('label.header_version')}: {fw_data.get('version') or '—'}",
            f"{tr('context.fw_activate')}: "
            f"{tr('common.yes') if fw_data.get('active', True) else tr('common.no')}",
            f"Nexus-ID: {fw_data.get('nexus_id') or '—'}",
        ]
        # Collect detect-paths from plugin
        if self._current_plugin and self._current_game_path:
            for fw in self._current_plugin.all_framework_mods():
                if fw.name == name:
                    paths = []
                    inst = self._current_instance_path
                    if inst is not None and framework_store.is_stored(inst, name):
                        paths.append(str(framework_store.folder_for(inst, name)))
                    get_managed = getattr(
                        self._current_plugin, "managed_framework_mods", None,
                    )
                    if callable(get_managed) and self._current_instance_path:
                        mods_dir = _active_instance_paths(self).mods
                        paths.extend(
                            str(mods_dir / folder)
                            for folder in get_managed().get(name.lower(), [])
                        )
                    for det in fw.detect_installed:
                        p = self._current_game_path / det
                        disabled = p.with_name(p.name + framework_state.DISABLED_SUFFIX)
                        if p.exists():
                            paths.append(str(p))
                        elif disabled.exists():
                            paths.append(str(disabled))
                    if paths:
                        lines.append("")
                        lines.append("Dateien:")
                        lines.extend(f"  {p}" for p in paths)
                    break

        dlg = QDialog(self)
        dlg.setObjectName("InfoDialog")
        dlg.setWindowTitle(tr("dialog.info_title", name=name))
        layout = QVBoxLayout(dlg)
        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setPlainText("\n".join(lines))
        layout.addWidget(text_edit)
        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        btn_box.accepted.connect(dlg.accept)
        layout.addWidget(btn_box)
        dlg.setMinimumSize(600, 400)
        dlg.resize(600, 400)
        _center_on_parent(dlg)
        dlg.exec()
