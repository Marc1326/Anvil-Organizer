"""Hauptfenster: Frameworks: Schloss, fremde Mods, Auto-Installation, Re-Lock."""

from __future__ import annotations

from pathlib import Path

import shutil
import time

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QTimer
from anvil.core.mod_installer import ModInstaller
from anvil.core.temp_space import cleans_up_on_error
from anvil.core import framework_state, framework_store
from anvil.core.mod_list_io import read_profile_modlist
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _path_matches, _active_instance_paths



def _left_open(inst: Path) -> bool:
    """Noch etwas frei -- oder die 5-Minuten-Uhr steht noch da."""
    return (framework_state.has_unlocked(inst)
            or framework_state.get_box_expiry(inst) is not None)

class _FrameworksMixin:
    # ── Eigene Ablage der Frameworks ─────────────────────────────────

    def _fw_store_root(self) -> Path | None:
        """Ablage für neue Frameworks -- BG3 und Ghost Recon (eigene Deployer)
        behalten den alten Weg."""
        if (self._current_instance_path is None
                or getattr(self, "_bg3_installer", None) is not None
                or getattr(self._current_plugin, "RequiresForgeDeployment", False)):
            return None
        return framework_store.store_dir(self._current_instance_path)

    def _fw_migrate(self, instance_path: Path, paths, plugin, game_path,
                    configured: bool = False) -> None:
        """Frameworks einmal in die eigene Ablage umziehen (siehe framework_migration).

        Nur bei geschlossenem Spiel und leerem Spielordner (nichts ausgerollt,
        keine Schicht eingehängt) -- sonst beim nächsten Laden.
        """
        from anvil.core import framework_migration
        if getattr(plugin, "RequiresForgeDeployment", False):
            return
        game = Path(game_path) if game_path else None
        # Laufwerk fehlt (eingetragen, aber nicht da): Updates im Spielordner
        # gingen verloren und die Reste dort räumte später niemand weg
        if (game is None and configured) or (game is not None and not game.is_dir()):
            return
        vorhaben = framework_migration.plan(instance_path, plugin, paths.mods, game)
        if not (vorhaben.aus_mods or vorhaben.aus_spiel or vorhaben.nur_weg):
            return
        from anvil.core.mod_deployer import ModDeployer
        from anvil.core.overlay_deployer import OverlayDeployer
        laeuft = self._game_running or self._game_panel.is_game_running()
        ausgerollt = any((instance_path / n).is_file()
                         for n in (ModDeployer.MANIFEST_NAME, OverlayDeployer.MANIFEST_NAME))
        eingehaengt = False
        if game is not None and not laeuft and not ausgerollt:
            from anvil.core.overlay_mount import is_mounted
            eingehaengt = is_mounted(game) is not False
        if laeuft or ausgerollt or eingehaengt:
            print(f"[FW-MIGRATION] postponed (running={laeuft}, deployed={ausgerollt}, "
                  f"mounted={eingehaengt})", flush=True)
            # „Mods liegen lassen“: das Manifest bleibt -- einmal sagen, warum
            gemeldet = getattr(self, "_fw_migration_noted", None)
            if gemeldet is None:
                self._fw_migration_noted = gemeldet = set()
            if not laeuft and str(instance_path) not in gemeldet:
                gemeldet.add(str(instance_path))
                self._log_panel.add_log("info", tr("log.fw_migration_postponed"))
            return
        reihe = None
        profil = getattr(self, "_current_profile_path", None)
        if profil is not None and Path(profil).is_dir():
            reihe = read_profile_modlist(Path(profil), paths.profiles)
        ergebnis = framework_migration.migrate(
            instance_path, plugin, mods_dir=paths.mods, profiles_dir=paths.profiles,
            backups_dir=paths.backups, game=game, mod_index=self._mod_index,
            order=reihe)
        if ergebnis.mod_folders and self._group_manager is not None:
            fort = set(ergebnis.mod_folders)
            self._group_manager.cleanup_orphans(
                {d.name for d in paths.mods.iterdir() if d.is_dir()} - fort)
        if ergebnis.error:
            self._log_panel.add_log("warning", tr("log.fw_migration_failed", error=ergebnis.error))
        elif ergebnis.moved or ergebnis.mod_folders:
            self._log_panel.add_log("info", tr(
                "log.fw_migrated", names=", ".join(ergebnis.moved or ergebnis.mod_folders),
                backup=str(ergebnis.backup)))

    def _fw_already_installed(self, fw) -> bool:
        """In der Ablage oder (alt/von Hand) im Spielordner."""
        inst = self._current_instance_path
        if inst is not None and framework_store.is_stored(inst, fw.name):
            return True
        game = self._current_game_path
        return bool(game) and any(_path_matches(game, dp) for dp in fw.detect_installed)

    # ── Nach dem Installieren/Aktualisieren eines Frameworks ─────────

    def _sync_framework_mod_folders(self, fw, files: list[str], version: str,
                                    quelle: Path | None = None,
                                    nur_ausgerollte: bool = False) -> list[str]:
        """Den Mod-Ordner des Frameworks auf den neuen Stand bringen.

        Liegt das Framework auch in .mods/, legt der Deploy (mit OverlayFS
        sogar ueber dem Spielordner) sonst die alte Version ins Spiel.
        In den Ordnern, an denen das Framework erkannt wird, fliegt raus,
        was die neue Version nicht mehr mitbringt; alles andere bleibt.
        *quelle*: wo die neuen Dateien liegen (Ablage; sonst der Spielordner).
        *nur_ausgerollte*: nur Ordner, die der Deploy neben der Ablage noch
        ausrollt (siehe _refresh_skipped_mods).
        """
        plugin = self._current_plugin
        game = self._current_game_path
        if plugin is None or not game or self._current_instance_path is None:
            return []
        get_managed = getattr(plugin, "managed_framework_mods", None)
        if not callable(get_managed):
            return []
        ordner = get_managed().get(fw.name.lower(), [])
        if nur_ausgerollte:
            from anvil.core.mod_deployer import matches_direct_install
            direct = [m.lower() for m in getattr(plugin, "GameDirectInstallMods", []) or []]
            ordner = [o for o in ordner
                      if not (direct and matches_direct_install(o.lower(), direct))]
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
                    herkunft = Path(quelle or game) / rel
                    if not herkunft.is_file():
                        continue
                    dst = ziel / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    # Erst loesen: die alte Datei kann ein Hardlink in die
                    # Overlay-Stufe sein, die darf nicht mitgeaendert werden
                    dst.unlink(missing_ok=True)
                    shutil.copy2(herkunft, dst)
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
        self._fw_versions_memo = None  # sonst zeigt der Bereich kurz noch die alte Version
        if self._current_instance_path is not None:
            # Ab jetzt ist das Log vom letzten Spielstart veraltet (siehe _fw_installed_versions)
            framework_state.set_entry(self._current_instance_path, fw.name,
                                      installed_at=int(time.time()))
        # Liegt das Framework in der Ablage, lässt der Deploy echte Framework-
        # Ordner aus (der Umzug räumt sie weg); was er weiter ausrollt (F4SE
        # als normale Mod …), bekommt die neuen Dateien, sonst gewänne die alte
        dateien = result.get("files") or []
        if self._fw_store_root() is None:
            ordner = self._sync_framework_mod_folders(fw, dateien, version)
        elif result.get("root"):
            ordner = self._sync_framework_mod_folders(
                fw, dateien, version, quelle=Path(result["root"]), nur_ausgerollte=True)
        else:
            ordner = []
        text = tr("toast.framework_updated" if updated else "toast.framework_installed",
                  name=result["name"])
        if version:
            text += f" ({version})"
        protokoll = text
        if ordner:
            protokoll += " " + tr("log.framework_mod_folder_synced", folders=", ".join(ordner))
        self._log_panel.add_log("info", protokoll)
        return text

    # ── Frameworks als Mod-Ordner (alter Weg, vor dem Umzug) ─────────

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
            # Mitgelieferte Dateien in die Ablage (alter Weg: Spielordner)
            ziel = game_path
            if self._fw_store_root() is not None:
                ziel = framework_store.folder_for(self._current_instance_path, companion.name)
            copied = []
            for fname in companion.detect_installed:
                src = shim_dir / fname
                if src.is_file():
                    (ziel / fname).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, ziel / fname)
                    copied.append(fname)
            if copied and ziel != game_path:
                framework_store.ensure_listed(self._current_instance_path, companion.name)
            if copied:
                frameworks_installed.append(companion.name)
                print(
                    f"[auto-companion] installed {companion.name}: {copied}",
                    flush=True,
                )

    # Laeuft vor _install_archives und ist von dessen Aufraeumen nicht erfasst
    @cleans_up_on_error
    def _try_install_as_framework(self, archive: Path, expect: str = "") -> bool:
        """Check if an archive is a framework mod and install it if confirmed.

        Returns True if the archive was handled as a framework, False otherwise.
        Used as a pre-filter before the BG3/normal install paths.
        ``expect``: name of the framework an update was confirmed for (update
        window) -- no second question; anything else or a failed install -> False.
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
        if expect and (fw is None or fw.name != expect):
            shutil.rmtree(temp_dir, ignore_errors=True)
            return False
        if fw is not None:
            game_path = self._current_game_path
            already_installed = self._fw_already_installed(fw)
            if already_installed and not expect:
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
                store_root=self._fw_store_root(),
            )
            if result:
                text = self._after_framework_install(fw, result, already_installed)
                self.statusBar().showMessage(text, 5000)
                Toast(self, text)
                self._reload_mod_list()
            return bool(result) if expect else True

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

        Only flips its switch in ``frameworks.txt`` (valid for every
        profile) — the next game start leaves inactive frameworks out.
        Frameworks the user installed into the game directory by hand
        are not touched.
        """
        if not self._current_plugin or not self._current_instance_path:
            return
        if not any(fw.name == fw_name for fw in self._current_plugin.all_framework_mods()):
            return

        inst = self._current_instance_path
        if getattr(self, "_bg3_installer", None) is not None:
            # BG3 behält seinen eigenen Weg
            entry = framework_state.get(inst, fw_name)
            new_active = not entry.get("active", True)
            framework_state.set_entry(inst, fw_name, active=new_active)
        else:
            new_active = not framework_store.is_enabled(inst, fw_name)
            framework_store.set_enabled(inst, fw_name, new_active)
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
