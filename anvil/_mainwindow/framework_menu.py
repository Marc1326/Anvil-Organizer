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
    QMenu,
    QTextEdit,
    QDialogButtonBox,
)
from PySide6.QtCore import QTimer
from anvil.core.subprocess_env import host_open_path
from anvil.core.ui_helpers import _center_on_parent
from anvil.core.case_paths import CaseIndex
from anvil.core.mod_installer import ModInstaller, SUPPORTED_EXTENSIONS
from anvil.core import framework_state
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths


class _FrameworkMenuMixin:
    # ── Framework context menu + handlers ──────────────────────────

    def _build_fw_dict(self, fw, installed: bool) -> dict:
        """Build a framework UI-dict enriched with per-instance state."""
        raw = framework_state.load(self._current_instance_path) \
            if self._current_instance_path else {}
        entry = raw.get(fw.name)
        if entry is None:
            locked = True
            active = True
            version = ""
        else:
            locked = bool(entry.get("locked", False))
            active = bool(entry.get("active", True))
            version = str(entry.get("version", ""))
        critical = bool(getattr(fw, "essential", False))
        return {
            "name": fw.name,
            "description": fw.description,
            "installed": installed,
            "locked": locked,
            "active": active,
            "version": version,
            "is_critical": critical,
            "nexus_id": int(getattr(fw, "nexus_id", 0) or 0),
        }

    def _on_fw_context_menu(self, global_pos, fw_data: dict) -> None:
        """Context menu for framework mods."""
        menu = QMenu(self)
        name = fw_data.get("name", "")
        installed = fw_data.get("installed", False)
        critical = bool(fw_data.get("is_critical", False))
        nexus_id = int(fw_data.get("nexus_id", 0) or 0)

        locked = bool(fw_data.get("locked", False))
        act_toggle_lock = menu.addAction(
            tr("context.fw_unlock" if locked else "context.fw_lock"),
        )
        act_toggle_lock.setEnabled(installed)

        menu.addSeparator()

        act_reinstall = menu.addAction(tr("context.reinstall_framework"))
        act_uninstall = menu.addAction(tr("context.uninstall_framework"))
        act_uninstall.setEnabled(installed and not locked)

        menu.addSeparator()

        act_nexus_query_fw = menu.addAction(tr("context.nexus_query_frameworks"))
        _has_fw = bool(self._current_plugin and any(
            fw.nexus_id > 0 and inst for fw, inst in self._current_plugin.get_installed_frameworks()
        ))
        act_nexus_query_fw.setEnabled(self._nexus_api.has_api_key() and _has_fw)

        act_check_update = menu.addAction(tr("context.fw_check_update"))
        act_check_update.setEnabled(
            installed and nexus_id > 0 and self._nexus_api.has_api_key(),
        )

        menu.addSeparator()
        act_explorer = menu.addAction(tr("context.open_file_manager"))
        menu.addSeparator()
        act_info = menu.addAction(tr("context.fw_info"))
        act_info.setEnabled(installed)

        chosen = menu.exec(global_pos)
        if not chosen:
            return

        if chosen == act_info:
            self._fw_show_info(fw_data)
        elif chosen == act_toggle_lock:
            self._fw_toggle_lock(name)
        elif chosen == act_nexus_query_fw:
            self._query_framework_nexus()
        elif chosen == act_check_update:
            self._fw_check_update(fw_data)
        elif chosen == act_reinstall:
            self._fw_reinstall(name)
        elif chosen == act_uninstall:
            self._fw_uninstall(name)
        elif chosen == act_explorer:
            if self._current_game_path and self._current_game_path.is_dir():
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
                tr("dialog.no_matching_archive", name=fw_name),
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
        """Uninstall a framework by removing its detect_installed files from game dir."""
        if not self._current_plugin or not self._current_game_path:
            return
        if self._refuse_while_game_runs(tr("dialog.uninstall_framework_title")):
            return
        # Lock-Guard
        if self._current_instance_path:
            st = framework_state.get(self._current_instance_path, fw_name)
            if st.get("locked"):
                QMessageBox.information(
                    self, tr("dialog.uninstall_framework_title"),
                    tr("status.fw_locked_cant_uninstall", name=fw_name),
                )
                return
        fw_obj = None
        for fw in self._current_plugin.all_framework_mods():
            if fw.name == fw_name:
                fw_obj = fw
                break
        if not fw_obj:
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

        # Managed framework: drop its mod folder from .mods/
        get_managed = getattr(self._current_plugin, "managed_framework_mods", None)
        if callable(get_managed) and self._current_instance_path:
            mods_dir = _active_instance_paths(self).mods
            for folder in get_managed().get(fw_name.lower(), []):
                mod_dir = mods_dir / folder
                if mod_dir.is_dir():
                    shutil.rmtree(mod_dir, ignore_errors=True)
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
            f"{tr('context.fw_lock')}: "
            f"{tr('common.yes') if fw_data.get('locked') else tr('common.no')}",
            f"{tr('context.fw_activate')}: "
            f"{tr('common.yes') if fw_data.get('active', True) else tr('common.no')}",
            f"Nexus-ID: {fw_data.get('nexus_id') or '—'}",
        ]
        # Collect detect-paths from plugin
        if self._current_plugin and self._current_game_path:
            for fw in self._current_plugin.all_framework_mods():
                if fw.name == name:
                    paths = []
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

    def _fw_toggle_lock(self, fw_name: str) -> None:
        """Toggle lock state of a framework."""
        if not self._current_instance_path:
            return
        st = framework_state.get(self._current_instance_path, fw_name)
        new_locked = not bool(st.get("locked", False))
        framework_state.set_entry(
            self._current_instance_path, fw_name, locked=new_locked,
        )
        # Shared unlock-box: every unlock resets the 5-min timer;
        # when nothing is unlocked anymore, drop the box.
        if not new_locked:
            from datetime import datetime, timedelta, timezone
            framework_state.set_box_expiry(
                self._current_instance_path,
                datetime.now(timezone.utc) + timedelta(minutes=5),
            )
        elif not framework_state.has_unlocked(self._current_instance_path):
            framework_state.clear_box(self._current_instance_path)
        self.statusBar().showMessage(
            tr("status.fw_locked" if new_locked else "status.fw_unlocked", name=fw_name),
            3000,
        )
        QTimer.singleShot(0, self._reload_mod_list)
