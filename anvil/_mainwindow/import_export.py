"""Hauptfenster: Export/Import: CSV und Collections."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QFileDialog, QDialog
from anvil.core.ui_helpers import _center_on_parent
from anvil.core.mod_list_io import write_active_mods
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths


class _ImportExportMixin:
    def _open_export_import(self) -> None:
        """Zeigt den Export/Import-Auswahldialog und leitet weiter."""
        from anvil.dialogs.export_import_dialog import ExportImportDialog

        dialog = ExportImportDialog(self)
        _center_on_parent(dialog)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        action = dialog.action()
        fmt = dialog.format_type()

        if action == "export" and fmt == "csv":
            self._ctx_export_csv()
        elif action == "export" and fmt == "anvilpack":
            self._export_collection()
        elif action == "import" and fmt == "csv":
            self._import_csv()
        elif action == "import" and fmt == "anvilpack":
            self._import_collection()
        elif action == "backup":
            bak = dialog.backup_action()
            if bak == "create":
                self._create_backup()
            else:
                self._restore_backup()

    def _import_csv(self) -> None:
        """CSV importieren: Mods aktivieren/deaktivieren basierend auf CSV."""
        import csv

        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("export_import.import_csv_title"),
            str(Path.home()),
            tr("dialog.csv_filter"),
        )
        if not path:
            return

        if not self._current_profile_path:
            QMessageBox.warning(
                self,
                tr("error.import_failed_title"),
                tr("export_import.import_no_profile"),
            )
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = f.read()

            if not raw.strip():
                QMessageBox.warning(
                    self,
                    tr("error.import_failed_title"),
                    tr("export_import.import_empty_csv"),
                )
                return

            # Delimiter auto-erkennen: erste Zeile prüfen
            first_line = raw.split("\n", 1)[0]
            if first_line.count(";") >= first_line.count(","):
                delimiter = ";"
            else:
                delimiter = ","

            reader = csv.reader(raw.strip().splitlines(), delimiter=delimiter)
            header = next(reader, None)
            if not header:
                QMessageBox.warning(
                    self,
                    tr("error.import_failed_title"),
                    tr("export_import.import_empty_csv"),
                )
                return

            # Spalten per Header-Name finden (case-insensitive)
            header_lower = [h.strip().lower() for h in header]
            name_col = None
            active_col = None
            for i, h in enumerate(header_lower):
                if h in ("name", "mod", "mod name", "modname"):
                    name_col = i
                elif h in ("active", "enabled", "aktiv"):
                    active_col = i

            if name_col is None:
                # Fallback: erste Spalte = Name
                name_col = 0
            if active_col is None:
                # Fallback: letzte Spalte oder Spalte 4
                active_col = min(4, len(header) - 1)

            csv_mods: dict[str, bool] = {}
            skipped = 0
            for row in reader:
                if len(row) <= max(name_col, active_col):
                    skipped += 1
                    continue
                mod_name = row[name_col].strip()
                if not mod_name:
                    skipped += 1
                    continue
                active_val = row[active_col].strip().lower()
                active = active_val in ("yes", "1", "true", "ja", "on")
                csv_mods[mod_name] = active

            if not csv_mods:
                QMessageBox.warning(
                    self,
                    tr("error.import_failed_title"),
                    tr("export_import.import_no_mods"),
                )
                return

            # Lookup-Map für case-insensitive Matching
            csv_lower: dict[str, bool] = {k.lower(): v for k, v in csv_mods.items()}

            # Auf aktuelle Modliste anwenden
            changed = 0
            matched = 0
            for entry in self._current_mod_entries:
                if entry.is_separator or getattr(entry, "is_subseparator", False):
                    continue
                display = entry.display_name or entry.name
                # Exakt → case-insensitive → Ordnername als Fallback
                if display in csv_mods:
                    new_state = csv_mods[display]
                elif display.lower() in csv_lower:
                    new_state = csv_lower[display.lower()]
                elif entry.name in csv_mods:
                    new_state = csv_mods[entry.name]
                elif entry.name.lower() in csv_lower:
                    new_state = csv_lower[entry.name.lower()]
                else:
                    continue
                matched += 1
                if entry.enabled != new_state:
                    entry.enabled = new_state
                    changed += 1

            if changed > 0:
                active_mods = {e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}
                write_active_mods(self._current_profile_path, active_mods)
                # Die Liste sagt, was an ist -- Gemerktes von vorher gilt nicht mehr
                from anvil.core.translation_follow import write_resting
                write_resting(self._current_profile_path, set())
                self._reload_mod_list()
                self._do_redeploy()

            not_found = len(csv_mods) - matched
            msg = tr("export_import.import_csv_result",
                      changed=changed, matched=matched,
                      total=len(csv_mods), not_found=not_found)
            QMessageBox.information(self, tr("export_import.import_csv_title"), msg)

        except OSError as exc:
            QMessageBox.warning(
                self,
                tr("error.import_failed_title"),
                str(exc),
            )

    def _ctx_export_csv(self) -> None:
        """Export the mod list as CSV file."""
        import csv

        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("dialog.export_modlist_title"),
            str(Path.home() / "modlist.csv"),
            tr("dialog.csv_filter"),
        )
        if not path:
            return

        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f, delimiter=";")
                writer.writerow(["Name", "Category", "Version", "Priority", "Active"])

                for entry in self._current_mod_entries:
                    if entry.is_separator or getattr(entry, "is_subseparator", False):
                        continue
                    cat_name = ""
                    if entry.category_ids:
                        cat_name = self._category_manager.get_name(entry.category_ids[0]) or ""
                    writer.writerow([
                        entry.display_name or entry.name,
                        cat_name,
                        entry.version,
                        entry.priority,
                        "Yes" if entry.enabled else "No",
                    ])

            self.statusBar().showMessage(tr("status.modlist_exported", path=path), 5000)
        except OSError as exc:
            QMessageBox.warning(
                self, tr("error.export_failed_title"), str(exc),
            )

    # ── Collection Export / Import ──────────────────────────────────

    def _export_collection(self) -> None:
        """Export the current mod setup as a .anvilpack collection."""
        from anvil.core.collection_io import build_manifest, export_collection

        if not self._current_instance_path or not self._current_profile_path:
            return

        # Gather info
        game_name = ""
        game_short = ""
        game_nexus = ""
        if self._current_plugin:
            game_name = getattr(self._current_plugin, "GameName", "")
            game_short = getattr(self._current_plugin, "GameShortName", "")
            game_nexus = (
                getattr(self._current_plugin, "GameNexusName", "")
                or game_short
            )

        # Choose save location — nativer Dialog
        suggested = str(Path.home() / f"{game_name}.anvilpack")
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("collection.save_dialog_title"),
            suggested,
            tr("collection.file_filter"),
        )
        if not path:
            return

        # Ensure extension
        if not path.endswith(".anvilpack"):
            path += ".anvilpack"

        # Dateiname als Collection-Name
        coll_name = Path(path).stem

        # Build manifest
        manifest = build_manifest(
            instance_path=self._current_instance_path,
            profile_path=self._current_profile_path,
            game_name=game_name,
            game_short_name=game_short,
            game_nexus_name=game_nexus,
            collection_name=coll_name,
            mods_path=_active_instance_paths(self).mods,
            profiles_path=_active_instance_paths(self).profiles,
        )

        try:
            cats_path = self._current_instance_path / "categories.json"
            export_collection(manifest, Path(path), cats_path)

            from anvil.widgets.toast import Toast
            Toast(
                self,
                tr(
                    "collection.export_success",
                    name=coll_name,
                    count=len(manifest.mods),
                ),
            )
            self.statusBar().showMessage(
                tr("collection.export_status", path=path), 5000,
            )
        except Exception as exc:
            QMessageBox.warning(
                self,
                tr("collection.export_error_title"),
                str(exc),
            )

    def _import_collection(self) -> None:
        """Import a .anvilpack collection into the current instance."""
        import zipfile
        from anvil.core.collection_io import (
            read_collection,
            read_collection_categories,
            analyze_collection,
            apply_collection,
        )
        from anvil.dialogs.collection_import_dialog import CollectionImportDialog

        if not self._current_instance_path or not self._current_profile_path:
            return

        # Choose file
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("collection.open_dialog_title"),
            str(Path.home()),
            tr("collection.file_filter"),
        )
        if not path:
            return

        zip_path = Path(path)

        # Read manifest
        try:
            manifest = read_collection(zip_path)
        except (ValueError, zipfile.BadZipFile) as exc:
            QMessageBox.warning(
                self,
                tr("collection.import_error_title"),
                str(exc),
            )
            return

        # Analyze against installed mods
        result = analyze_collection(
            manifest,
            self._current_instance_path,
            mods_path=_active_instance_paths(self).mods,
        )

        # Get current game short name
        current_game_short = ""
        if self._current_plugin:
            current_game_short = getattr(
                self._current_plugin, "GameShortName", ""
            )

        # Show import dialog
        dialog = CollectionImportDialog(
            self,
            result=result,
            current_game_short=current_game_short,
        )
        _center_on_parent(dialog)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        # Read categories from archive if needed
        cats_data = None
        if dialog.apply_categories():
            cats_data = read_collection_categories(zip_path)

        # Apply collection
        try:
            missing = apply_collection(
                manifest=manifest,
                instance_path=self._current_instance_path,
                profile_path=self._current_profile_path,
                apply_categories=dialog.apply_categories(),
                categories_data=cats_data,
                mods_path=_active_instance_paths(self).mods,
                profiles_path=_active_instance_paths(self).profiles,
                catch_all=self._catch_all_separator(),
            )
        except Exception as exc:
            QMessageBox.warning(
                self,
                tr("collection.import_error_title"),
                str(exc),
            )
            return

        # Reload
        self._reload_mod_list()
        self._do_redeploy()

        from anvil.widgets.toast import Toast
        Toast(
            self,
            tr(
                "collection.import_success",
                name=manifest.collection_name,
                missing=missing,
            ),
        )
