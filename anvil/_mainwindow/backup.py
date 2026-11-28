"""Hauptfenster: Sicherungen."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QDialog
from anvil.core.ui_helpers import _center_on_parent
from anvil.widgets.toast import Toast
from anvil.core.backup_io import RestoreError, create_backup_zip, restore_backup_zip
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths


class _BackupMixin:
    def _create_backup(self) -> None:
        """ZIP-Sicherung: Ladereihenfolge, aktive Mods, Kategorien, meta.ini."""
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
        fehler = None
        try:
            mit_reihenfolge = restore_backup_zip(
                zip_path, self._current_instance_path, paths.profiles, paths.mods)
        except RestoreError as exc:
            print(f"[BACKUP] Wiederherstellen fehlgeschlagen: {exc}")
            if not exc.teilweise:
                Toast(self, tr("toast.backup_restore_failed",
                               name=zip_path.name, error=str(exc)))
                return
            fehler = exc

        self._category_manager.load(self._current_instance_path)
        self._filter_panel.set_categories(self._category_manager.all_categories())
        # Angehakte Filter (Kategorien, Eigenschaften) hingen sonst unsichtbar weiter
        self._filter_panel.reset_all()
        self._reload_mod_list()
        # Zielpfade und Nummerierungs-Ausnahmen stehen in den meta.ini
        self._sync_separator_deploy_paths()
        self._sync_keep_file_name_mods()
        self._do_redeploy()
        if fehler is not None:
            Toast(self, tr("toast.backup_restore_partial",
                           name=zip_path.name, error=str(fehler)))
            return
        key = ("toast.backup_restored" if mit_reihenfolge
               else "toast.backup_restored_no_order")
        Toast(self, tr(key, name=zip_path.name))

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
