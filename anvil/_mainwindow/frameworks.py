"""Hauptfenster: Frameworks: Schloss, fremde Mods, Auto-Installation, Re-Lock."""

from __future__ import annotations

from pathlib import Path

import shutil

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QTimer
from anvil.core.mod_installer import ModInstaller
from anvil.core.temp_space import cleans_up_on_error
from anvil.core import framework_state
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _path_matches, _active_instance_paths



def _left_open(inst: Path) -> bool:
    """Noch etwas frei -- oder die 5-Minuten-Uhr steht noch da."""
    return (framework_state.has_unlocked(inst)
            or framework_state.get_box_expiry(inst) is not None)

class _FrameworksMixin:
    # ── Nach dem Installieren/Aktualisieren eines Frameworks ─────────

    def _sync_framework_mod_folders(self, fw, files: list[str], version: str) -> list[str]:
        """Den Mod-Ordner des Frameworks auf den neuen Stand bringen.

        Liegt das Framework auch in .mods/, legt der Deploy (mit OverlayFS
        sogar ueber dem Spielordner) sonst die alte Version ins Spiel.
        In den Ordnern, an denen das Framework erkannt wird, fliegt raus,
        was die neue Version nicht mehr mitbringt; alles andere bleibt.
        """
        plugin = self._current_plugin
        game = self._current_game_path
        if plugin is None or not game or self._current_instance_path is None:
            return []
        get_managed = getattr(plugin, "managed_framework_mods", None)
        if not callable(get_managed):
            return []
        ordner = get_managed().get(fw.name.lower(), [])
        if not ordner:
            return []
        neu = {Path(f).as_posix() for f in files}
        eigene_dirs = [p.strip("/").lower() + "/" for p in fw.pattern if p.endswith("/")]
        mods = _active_instance_paths(self).mods
        erledigt: list[str] = []
        for name in ordner:
            ziel = mods / name
            if not ziel.is_dir():
                continue
            try:
                for alt in sorted(ziel.rglob("*"), reverse=True):
                    rel = alt.relative_to(ziel).as_posix()
                    if (alt.is_file() and rel not in neu and rel != "meta.ini"
                            and any(rel.lower().startswith(d) for d in eigene_dirs)):
                        alt.unlink()
                for rel in sorted(neu):
                    quelle = Path(game) / rel
                    if not quelle.is_file():
                        continue
                    dst = ziel / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    # Erst loesen: die alte Datei kann ein Hardlink in die
                    # Overlay-Stufe sein, die darf nicht mitgeaendert werden
                    dst.unlink(missing_ok=True)
                    shutil.copy2(quelle, dst)
                for leer in sorted((d for d in ziel.rglob("*") if d.is_dir()), reverse=True):
                    if not any(leer.iterdir()):
                        leer.rmdir()
            except OSError as exc:
                self._log_panel.add_log("warning", f"{name}: {exc}")
                continue
            if version:
                from anvil.core.mod_metadata import write_meta_ini
                write_meta_ini(ziel, {"version": version, "newestVersion": version})
            erledigt.append(name)
        return erledigt

    def _after_framework_install(self, fw, result: dict, updated: bool) -> str:
        """Mod-Ordner nachziehen, ins Protokoll schreiben; Text fuer die Meldung."""
        version = result.get("version") or ""
        ordner = self._sync_framework_mod_folders(fw, result.get("files") or [], version)
        text = tr("toast.framework_updated" if updated else "toast.framework_installed",
                  name=result["name"])
        if version:
            text += f" ({version})"
        protokoll = text
        if ordner:
            protokoll += " " + tr("log.framework_mod_folder_synced", folders=", ".join(ordner))
        self._log_panel.add_log("info", protokoll)
        return text

    # ── Frameworks: Schloss auf = gewoehnliche Mod ───────────────────

    def _framework_mod_folders(self) -> dict[str, str]:
        """Ordnet jedem verwalteten Mod-Ordner seinen Framework-Namen zu."""
        plugin = self._current_plugin
        if plugin is None:
            return {}
        get_managed = getattr(plugin, "managed_framework_mods", None)
        if not callable(get_managed):
            return {}
        # Einmal abfragen. Der Aufruf laeuft ueber die Dateilisten aller
        # Mods -- in der Schleife waere er pro Framework einmal faellig.
        managed = get_managed()
        zuordnung: dict[str, str] = {}
        for fw in plugin.all_framework_mods():
            for ordner in managed.get(fw.name.lower(), []):
                zuordnung[ordner] = fw.name
        return zuordnung

    def _unlocked_framework_mods(self) -> set[str]:
        """Mod-Ordner, deren Framework offen ist -- nur die kommen in die Liste.

        Bewusst andersherum gedacht: aufgezaehlt wird, was sichtbar sein
        darf. Laesst sich die Zuordnung nicht bilden, bleibt ein Framework
        verborgen. Lieber unsichtbar als versehentlich veraenderbar.

        Ein Framework ohne Eintrag im Zustand gilt als gesperrt. ``get()``
        wuerde dort ``locked=False`` liefern, und ``lock_all()`` fasst nur
        vorhandene Eintraege an -- ArchiveXL, TweakXL und CET haben naemlich
        gar keinen. Die waeren sonst von sich aus offen.
        """
        if self._current_instance_path is None:
            return set()

        # Einmal laden statt pro Framework -- get() liest jedes Mal die Datei.
        zustand = framework_state.load(self._current_instance_path)

        offen: set[str] = set()
        for ordner, fw_name in self._framework_mod_folders().items():
            eintrag = zustand.get(fw_name)
            if isinstance(eintrag, dict) and not eintrag.get("locked", False):
                offen.add(ordner)
        return offen

    def _framework_for_mod(self, mod_name: str) -> str:
        """Framework-Name zu einem Mod-Ordner, oder leer."""
        return self._framework_mod_folders().get(mod_name, "")

    def _sync_framework_active(self, mod_name: str, enabled: bool) -> None:
        """Haelt den Framework-Schalter mit dem Haken in der Liste gleich."""
        if self._current_instance_path is None:
            return
        fw_name = self._framework_for_mod(mod_name)
        if fw_name:
            framework_state.set_entry(
                self._current_instance_path, fw_name, active=enabled,
            )

    # ── Von Hand installierte Mods ───────────────────────────────────

    def _scan_foreign_entries(self, plugin, instance_path) -> list:
        """Sucht Mods, die ohne Anvil im Spielordner gelandet sind.

        Anvil entfernt beim Aufraeumen nur Eigenes -- handkopierte Mods
        bleiben dauerhaft aktiv und tauchen in keiner Liste auf. Genau
        das hat schon einen Fehler tagelang verschleiert.
        """
        from anvil.core import foreign_mods

        mod_dirs = getattr(plugin, "GameModDirs", []) if plugin else []
        if not mod_dirs:
            return []

        game_dir = plugin.gameDirectory() if plugin else None
        if game_dir is None:
            return []

        try:
            funde = foreign_mods.scan_instance(
                game_dir, mod_dirs, instance_path / ".deploy_manifest.json",
            )
        except OSError:
            return []

        if not funde:
            return []

        self._log_panel.add_log(
            "warning",
            tr("foreign.found", count=len(funde)),
        )
        return foreign_mods.to_entries(funde, len(self._current_mod_entries))

    def _toggle_foreign_mod(self, row_data, enabled: bool) -> None:
        """Schaltet eine handkopierte Mod ueber ihren Dateinamen um."""
        from anvil.core import foreign_mods

        eintrag = next(
            (e for e in self._current_mod_entries
             if e.is_foreign and e.name == row_data.folder_name),
            None,
        )
        if eintrag is None or eintrag.foreign_path is None:
            return

        try:
            eintrag.foreign_path = foreign_mods.set_enabled(
                eintrag.foreign_path, enabled,
            )
        except OSError as exc:
            QMessageBox.warning(
                self,
                tr("foreign.title"),
                tr("foreign.rename_failed", error=str(exc)),
            )
            self._reload_mod_list()
            return

        eintrag.enabled = enabled
        self._update_active_count()

    def _auto_install_companion_frameworks(
        self,
        installed_name: str,
        game_path: "Path",
        frameworks_installed: list[str],
    ) -> None:
        """Auto-install bundled companion frameworks (e.g. F4SE Proton Shim when F4SE is installed).

        Checks all FrameworkMods for the current game and installs any
        companion whose ``required_by`` list contains *installed_name*.
        The source files come from ``anvil/data/shims/<GameShortName>/``.
        """
        if self._current_plugin is None:
            return

        from anvil.core.resource_path import get_anvil_base
        short_name = getattr(self._current_plugin, "GameShortName", "").lower()
        shim_dir = get_anvil_base() / "data" / "shims" / short_name

        for companion in self._current_plugin.all_framework_mods():
            if installed_name not in companion.required_by:
                continue
            # Already there?  Covers both the managed .mods/ copy and a
            # hand-installed one in the game directory.
            already = any(
                fw.name == companion.name and installed
                for fw, installed in self._current_plugin.get_installed_frameworks()
            )
            if already:
                continue
            # Copy bundled shim files to game_path
            copied = []
            for fname in companion.detect_installed:
                src = shim_dir / fname
                if src.is_file():
                    import shutil
                    shutil.copy2(src, game_path / fname)
                    copied.append(fname)
            if copied:
                frameworks_installed.append(companion.name)
                print(
                    f"[auto-companion] installed {companion.name}: {copied}",
                    flush=True,
                )

    # Laeuft vor _install_archives und ist von dessen Aufraeumen nicht erfasst
    @cleans_up_on_error
    def _try_install_as_framework(self, archive: Path) -> bool:
        """Check if an archive is a framework mod and install it if confirmed.

        Returns True if the archive was handled as a framework, False otherwise.
        Used as a pre-filter before the BG3/normal install paths.
        """
        if self._current_plugin is None or not self._current_game_path:
            return False

        flatten = getattr(self._current_plugin, "GameFlattenArchive", True)
        se_dir = getattr(self._current_plugin, "ScriptExtenderDir", "")
        installer = ModInstaller(
            self._current_instance_path, flatten=flatten,
            script_extender_dir=se_dir,
            mods_path=_active_instance_paths(self).mods,
        )
        temp_dir = installer.extract_to_temp(archive)
        if temp_dir is None:
            return False

        file_list = [
            str(f.relative_to(temp_dir))
            for f in temp_dir.rglob("*") if f.is_file()
        ]

        # 1. Known framework?
        fw = self._current_plugin.is_framework_mod(file_list)
        if fw is not None:
            game_path = self._current_game_path
            already_installed = any(
                _path_matches(game_path, dp) for dp in fw.detect_installed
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
                    return True  # handled (user declined update)
            result = installer.install_framework(
                temp_dir, fw, game_path, archive_path=archive,
            )
            if result:
                text = self._after_framework_install(fw, result, already_installed)
                self.statusBar().showMessage(text, 5000)
                Toast(self, text)
                self._reload_mod_list()
            return True

        # Not a framework
        shutil.rmtree(temp_dir, ignore_errors=True)
        return False

    # ── Framework Auto-Re-Lock ────────────────────────────────────────

    def _auto_relock_instance(self, instance_path: Path, reason: str) -> list[str]:
        """Lock all frameworks in ``instance_path`` and show a status
        message. Refreshes the framework panel when the current instance
        is affected. Returns the list of framework names that changed."""
        if not instance_path or not instance_path.is_dir():
            return []
        changed = framework_state.lock_all(instance_path)
        if self._current_instance_path == instance_path:
            self._sync_fw_glass()
        if not changed:
            return []
        if self._current_instance_path == instance_path:
            self.statusBar().showMessage(
                tr("status.fw_auto_relocked", count=len(changed), reason=tr(f"status.fw_auto_reason_{reason}")),
                5000,
            )
            QTimer.singleShot(0, self._reload_mod_list)
        return changed

    def _fw_relock_tick(self) -> None:
        """Periodic check: if the shared unlock-box of the current
        instance has expired, lock everything."""
        inst = self._current_instance_path
        if not inst:
            return
        expires = framework_state.get_box_expiry(inst)
        if expires is None:
            return
        from datetime import datetime, timezone
        if datetime.now(timezone.utc) >= expires:
            self._auto_relock_instance(inst, "timeout")

    def _fw_relock_startup_scan(self) -> None:
        """On Anvil start, lock all frameworks in all instances across
        all games that still have unlocked entries."""
        try:
            inst_root = self.instance_manager.instances_path()
        except Exception:
            return
        if not inst_root or not inst_root.is_dir():
            return
        for inst in inst_root.iterdir():
            if inst.is_dir() and _left_open(inst):
                framework_state.lock_all(inst)

    def _fw_toggle_active(self, fw_name: str) -> None:
        """Activate/deactivate a framework.

        Only flips the ``active`` flag in framework_state.json — the
        deployer skips inactive frameworks on the next game start.
        Frameworks the user installed into the game directory by hand
        are not touched.
        """
        if not self._current_plugin or not self._current_instance_path:
            return
        if not any(fw.name == fw_name for fw in self._current_plugin.all_framework_mods()):
            return

        entry = framework_state.get(self._current_instance_path, fw_name)
        new_active = not entry.get("active", True)
        framework_state.set_entry(
            self._current_instance_path, fw_name, active=new_active,
        )
        self.statusBar().showMessage(
            tr("status.fw_activated" if new_active else "status.fw_deactivated", name=fw_name),
            3000,
        )
        QTimer.singleShot(0, self._reload_mod_list)

    def _on_fw_active_toggle(self, fw_data: dict) -> None:
        """Click on the status column toggles active/inactive."""
        name = fw_data.get("name", "")
        if not name or not fw_data.get("installed"):
            return
        if fw_data.get("locked"):
            return
        self._fw_toggle_active(name)

    def _fw_check_update(self, fw_data: dict) -> None:
        """Check Nexus for a newer version of this framework."""
        name = fw_data.get("name", "")
        nexus_id = int(fw_data.get("nexus_id", 0) or 0)
        if nexus_id <= 0 or not self._current_plugin:
            QMessageBox.information(
                self, tr("dialog.fw_update_title"),
                tr("status.fw_no_nexus_id", name=name),
            )
            return
        slug = getattr(self._current_plugin, "NexusSlug", "")
        if not slug:
            return
        if not self._nexus_api.has_api_key():
            QMessageBox.warning(
                self, tr("dialog.fw_update_title"),
                tr("status.nexus_api_key_missing"),
            )
            return
        self._fw_update_check_name = name
        self._fw_update_check_current = str(fw_data.get("version", ""))
        msg = tr("status.fw_checking", name=name)
        self._log_panel.add_log("info", msg)
        self.statusBar().showMessage(msg, 3000)
        self._nexus_api.update_check_framework(slug, nexus_id, name)

    @cleans_up_on_error
    def _on_fw_archives_dropped(self, paths: list) -> None:
        """Handle archives dropped onto the framework tree."""
        if not self._current_instance_path or not self._current_plugin:
            return

        # Filter: only install archives that are actually framework mods
        flatten = getattr(self._current_plugin, "GameFlattenArchive", True)
        se_dir = getattr(self._current_plugin, "ScriptExtenderDir", "")
        installer = ModInstaller(
            self._current_instance_path,
            flatten=flatten,
            script_extender_dir=se_dir,
            mods_path=_active_instance_paths(self).mods,
        )
        fw_archives: list[Path] = []
        rejected: list[str] = []

        for p in paths:
            archive = Path(p)
            temp_dir = installer.extract_to_temp(archive)
            if temp_dir is None:
                continue
            file_list = [
                str(f.relative_to(temp_dir))
                for f in temp_dir.rglob("*") if f.is_file()
            ]
            fw = self._current_plugin.is_framework_mod(file_list)
            shutil.rmtree(temp_dir, ignore_errors=True)
            if fw is not None:
                fw_archives.append(archive)
            else:
                rejected.append(archive.name)

        if rejected:
            QMessageBox.warning(
                self,
                tr("dialog.not_a_framework_title"),
                tr("dialog.not_a_framework_message",
                   names="\n".join(rejected)),
            )

        if fw_archives:
            self._install_archives(fw_archives)
        self._game_panel.refresh_downloads()
