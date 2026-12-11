"""Hauptfenster: Sicherungen."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QDialog
from anvil.core.ui_helpers import _center_on_parent
from anvil.widgets.toast import Toast
from anvil.core.backup_io import RestoreError, create_backup_zip, restore_backup_zip
from anvil.core.profile_settings import (
    live_owner, local_inis_enabled, restore_from_profile,
)
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths

# Ergebnis von _restore_live_settings
_INIS_GESCHRIEBEN = "geschrieben"
_INIS_SPIEL_LAEUFT = "spiel_laeuft"
_INIS_FEHLER = "fehler"


class _BackupMixin:
    def _create_backup(self) -> None:
        """ZIP-Sicherung der Listen und Einstellungen der Instanz (ohne Mod-Dateien)."""
        try:
            from datetime import datetime
            print("[BACKUP] Start")

            if not self._current_instance_path or not self._current_profile_path:
                print("[BACKUP] Keine Instanz/Profil")
                return

            paths = _active_instance_paths(self)
            backups_dir = paths.backups
            backups_dir.mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y_%m_%d_%H_%M_%S")
            zip_path = backups_dir / f"backup_{timestamp}.zip"
            print(f"[BACKUP] ZIP: {zip_path}")

            mod_count = create_backup_zip(
                zip_path, self._current_instance_path, paths.profiles, paths.mods)
            print("[BACKUP] ZIP erstellt")

            # Keep max 10 backups
            backups = sorted(backups_dir.glob("backup_*.zip"))
            while len(backups) > 10:
                backups[0].unlink()
                backups.pop(0)

            # Show confirmation with details
            zip_size = zip_path.stat().st_size
            size_str = f"{zip_size / 1024:.1f} KB"
            print(f"[BACKUP] {mod_count} Mods, {size_str}")

            Toast(self, tr("toast.backup_created", count=mod_count, name=zip_path.name, size=size_str))
            print("[BACKUP] Toast gezeigt")
            self.statusBar().showMessage(tr("status.backup_created", name=zip_path.name), 5000)

        except Exception as e:
            print(f"[BACKUP] FEHLER: {e}")
            import traceback
            traceback.print_exc()

    def _restore_backup(self) -> None:
        """Restore from a ZIP backup using the card-based dialog."""
        from anvil.dialogs.backup_dialog import BackupDialog

        if not self._current_instance_path or not self._current_profile_path:
            return

        backups_dir = _active_instance_paths(self).backups
        backups = sorted(backups_dir.glob("backup_*.zip"), reverse=True)

        if not backups:
            QMessageBox.information(self, tr("dialog.no_backups_title"), tr("dialog.backup_none"))
            return

        # Show card-based dialog
        dialog = BackupDialog(self, backups)
        _center_on_parent(dialog)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        zip_path = dialog.selected_backup()
        if not zip_path:
            return

        paths = _active_instance_paths(self)
        frameworks: set[str] = set()
        if self._current_plugin is not None:
            frameworks = {fw.name for fw, installed
                          in self._current_plugin.get_installed_frameworks()
                          if installed}
        fehler = None
        mit_reihenfolge = True
        getrennt = False
        try:
            ergebnis = restore_backup_zip(
                zip_path, self._current_instance_path, paths.profiles, paths.mods,
                frameworks=frameworks)
            mit_reihenfolge = ergebnis.mit_reihenfolge
            einstellungen = ergebnis.einstellungen
            getrennt = ergebnis.getrennt
        except RestoreError as exc:
            print(f"[BACKUP] Wiederherstellen fehlgeschlagen: {exc}")
            if not exc.teilweise:
                Toast(self, tr("toast.backup_restore_failed",
                               name=zip_path.name, error=str(exc)))
                return
            fehler = exc
            einstellungen = exc.einstellungen
            getrennt = exc.getrennt
        self._crash_help_backup_restored()
        if getrennt and not self._separation_on():
            # Eine Sicherung aus getrennter Zeit bringt deren Teilen und
            # Zuordnung mit -- ohne Trennung wirkten sie anders
            from anvil.core.mod_list_io import read_profile_modlist
            from anvil.core.mod_owners import DEFAULT_PROFILE, leave_separation
            leave_separation(paths.profiles, read_profile_modlist(
                paths.profiles / DEFAULT_PROFILE, paths.profiles))

        self._category_manager.load(self._current_instance_path)
        self._filter_panel.set_categories(self._category_manager.all_categories())
        self._property_manager.load(self._current_instance_path)
        self._filter_panel.set_properties(self._property_manager.all_properties())
        # Angehakte Filter (Kategorien, Eigenschaften) hingen sonst unsichtbar weiter
        self._filter_panel.reset_all()
        self._group_manager.load(self._current_profile_path)
        if paths.mods.is_dir():
            self._group_manager.cleanup_orphans(
                {d.name for d in paths.mods.iterdir() if d.is_dir()})
        self._reload_mod_list()
        inis = self._restore_live_settings(einstellungen)
        # Liest die Plugin-Liste neu ein
        self._game_panel.set_instance_path(
            self._current_instance_path,
            profile_name=self._deploy_profile_name(self._current_profile_path.name))
        self._refresh_coupling_ui()
        # Zielpfade und Nummerierungs-Ausnahmen stehen in den meta.ini
        self._sync_separator_deploy_paths()
        self._sync_keep_file_name_mods()
        self._do_redeploy()
        # _do_redeploy rollt bei BG3 nie aus; aufgeraeumt wurde fuer die
        # INIs aber -- wie beim Profilwechsel wieder ausrollen
        if (inis in (_INIS_GESCHRIEBEN, _INIS_FEHLER)
                and self._bg3_installer is not None
                and self.keeps_mods_deployed()):
            self._game_panel.silent_deploy()
        if fehler is not None:
            Toast(self, tr("toast.backup_restore_partial",
                           name=zip_path.name, error=str(fehler)))
        elif inis != _INIS_FEHLER:
            key = ("toast.backup_restored" if mit_reihenfolge
                   else "toast.backup_restored_no_order")
            Toast(self, tr(key, name=zip_path.name))
        hinweis = {_INIS_SPIEL_LAEUFT: "dialog.backup_settings_game_running",
                   _INIS_FEHLER: "dialog.backup_settings_not_written"}.get(inis)
        if hinweis:
            QMessageBox.information(self, tr("dialog.backup_title"), tr(hinweis))

    def _restore_live_settings(self, restored: dict[Path, list[str]]) -> str | None:
        """Bringt die zurueckgespielten Spiel-Einstellungen ins Spiel, wenn
        sie dem Profil gehoeren, dem die echten Dateien gehoeren -- wie beim
        Profilwechsel. Nur Dateien aus der Sicherung; nichts wird geloescht.

        None: nichts zu tun. Sonst eines der ``_INIS_*``.
        """
        files = self._profile_settings_files()
        if not files or not restored:
            return None
        current_instance = self.instance_manager.current_instance()
        idata = (self.instance_manager.load_instance(current_instance)
                 if current_instance else None)
        if not local_inis_enabled(idata):
            return None
        owner = live_owner(files, self._deploy_profile_path(self._current_profile_path))
        if owner is None:
            return None
        names = next((n for p, n in restored.items()
                      if p.resolve() == owner.resolve()), [])
        # Was die Sicherung nicht enthielt, bleibt im Spiel, wie es ist --
        # restore_from_profile loescht sonst, was in der Kopie fehlt
        targets = [f for f in files if f.name in names]
        if not targets:
            return None
        if self._game_running or self._game_panel.is_game_running():
            print("[BACKUP] game may run — game settings not written", flush=True)
            return _INIS_SPIEL_LAEUFT
        # Die Custom-INI enthaelt erst nach sauberem Aufraeumen nur die Werte des Nutzers
        purge = self._game_panel.silent_purge()
        if not self._purge_left_clean_settings(purge):
            return _INIS_FEHLER
        errors = restore_from_profile(targets, owner)
        for err in errors:
            print(f"[BACKUP] game settings: {err}", flush=True)
        return _INIS_FEHLER if errors else _INIS_GESCHRIEBEN

    def _ctx_create_backup(self, row: int) -> None:
        """Create a ZIP backup of the mod folder in .backups/."""
        import zipfile
        entry = self._entry_for_row(row)
        if not entry:
            return
        mod_path = _active_instance_paths(self).mods / entry.name

        if not mod_path.is_dir():
            return

        backups_dir = _active_instance_paths(self).backups
        backups_dir.mkdir(parents=True, exist_ok=True)

        zip_name = f"{entry.name}.zip"
        zip_path = backups_dir / zip_name

        # Avoid overwriting existing backup
        counter = 1
        while zip_path.exists():
            zip_name = f"{entry.name}_{counter}.zip"
            zip_path = backups_dir / zip_name
            counter += 1

        try:
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for file in mod_path.rglob("*"):
                    if file.is_file():
                        zf.write(file, file.relative_to(mod_path))
            self.statusBar().showMessage(
                tr("status.backup_created", name=zip_name), 5000,
            )
        except OSError as exc:
            QMessageBox.warning(
                self, tr("error.backup_failed_title"), str(exc),
            )
