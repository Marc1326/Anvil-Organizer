"""Script Merger: Merge-Mod erstellen und aufraeumen."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone

from PySide6.QtWidgets import QMessageBox

from anvil.core.translator import tr
from anvil.core.script_merger.models import MergeStatus, MergeInventoryEntry
from anvil.core.script_merger.ws_codec import write_script_file, file_hash


class _MergeModMixin:
    # ------------------------------------------------------------------
    # Slots — Merge-Mod erstellen
    # ------------------------------------------------------------------

    def _on_create_merge_mod(self) -> None:
        """Erstellt den _merged_-Mod mit allen gemergten Dateien."""
        merged_dir = self._mods_dir / "_merged_" / "mods" / "mod0000_MergedFiles"

        merged_count = 0
        for conflict in self._conflicts:
            if conflict.merge_status != MergeStatus.MERGED:
                continue
            content = conflict.merged_content
            if content is None:
                continue
            # XML-Konflikte haben "xml/" Prefix → nach content/ (ohne scripts/)
            if conflict.relative_path.startswith("xml/"):
                target = merged_dir / "content" / conflict.relative_path[4:]
            else:
                target = merged_dir / "content" / "scripts" / conflict.relative_path
            try:
                write_script_file(target, content)
                merged_count += 1
            except OSError as e:
                QMessageBox.warning(
                    self,
                    tr("script_merger.title"),
                    tr("script_merger.write_error", path=str(target), error=str(e)),
                )
                return

        if merged_count == 0:
            QMessageBox.information(
                self,
                tr("script_merger.title"),
                tr("script_merger.nothing_to_write"),
            )
            return

        # modlist.txt aktualisieren: _merged_ an Position 0
        try:
            from anvil.core.mod_list_io import (
                read_global_modlist,
                write_global_modlist,
                read_active_mods,
                write_active_mods,
            )

            order = read_global_modlist(self._profiles_dir)
            order = [n for n in order if n != "_merged_"]
            order.insert(0, "_merged_")
            write_global_modlist(self._profiles_dir, order)

            # In ALLEN Profilen aktivieren
            for profile_dir in self._profiles_dir.iterdir():
                if profile_dir.is_dir():
                    active = read_active_mods(profile_dir)
                    active.add("_merged_")
                    write_active_mods(profile_dir, active)
        except Exception as e:
            QMessageBox.warning(
                self,
                tr("script_merger.title"),
                tr("script_merger.modlist_error", error=str(e)),
            )
            return

        # Inventar aktualisieren und speichern
        self._record_merges()
        self._inventory.save()
        self._has_changes = True

        QMessageBox.information(
            self,
            tr("script_merger.title"),
            tr("script_merger.mod_created", count=merged_count),
        )

    def _record_merges(self) -> None:
        """Erzeugt MergeInventoryEntry fuer jeden MERGED-Konflikt und speichert."""
        now = datetime.now(timezone.utc).isoformat()
        for conflict in self._conflicts:
            if conflict.merge_status != MergeStatus.MERGED:
                continue
            source_hashes: dict[str, str] = {}
            if conflict.vanilla_path is not None:
                source_hashes["vanilla"] = file_hash(conflict.vanilla_path)
            for mv in conflict.mod_versions:
                source_hashes[mv.mod_name] = mv.file_hash
            merged_base = (
                self._mods_dir / "_merged_" / "mods" / "mod0000_MergedFiles"
            )
            if conflict.relative_path.startswith("xml/"):
                merged_path = merged_base / "content" / conflict.relative_path[4:]
            else:
                merged_path = merged_base / "content" / "scripts" / conflict.relative_path
            merged_h = file_hash(merged_path) if merged_path.is_file() else ""
            entry = MergeInventoryEntry(
                relative_path=conflict.relative_path,
                mods=[mv.mod_name for mv in conflict.mod_versions],
                method="auto",
                timestamp=now,
                source_hashes=source_hashes,
                merged_hash=merged_h,
            )
            self._inventory.add_merge(entry)

    # ------------------------------------------------------------------
    # Slots — Aufraeumen
    # ------------------------------------------------------------------

    def _on_cleanup(self) -> None:
        """Loescht den _merged_-Mod, Inventar und setzt alle Konflikte zurueck."""
        reply = QMessageBox.question(
            self,
            tr("script_merger.cleanup_title"),
            tr("script_merger.cleanup_confirm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        # _merged_-Ordner loeschen
        merged_path = self._mods_dir / "_merged_"
        if merged_path.exists():
            try:
                shutil.rmtree(merged_path)
            except OSError as e:
                QMessageBox.warning(
                    self,
                    tr("script_merger.title"),
                    tr("script_merger.cleanup_error", error=str(e)),
                )
                return

        # Aus modlist.txt und active_mods.json aller Profile entfernen
        try:
            from anvil.core.mod_list_io import remove_mod_globally
            remove_mod_globally(self._profiles_dir, "_merged_")
        except Exception as e:
            QMessageBox.warning(
                self,
                tr("script_merger.title"),
                tr("script_merger.modlist_error", error=str(e)),
            )

        # Inventar loeschen
        self._inventory.clear()
        inv_path = self._instance_path / ".merge_inventory.json"
        inv_path.unlink(missing_ok=True)

        self._has_changes = True

        # Alle Konflikte zuruecksetzen
        for c in self._conflicts:
            c.merge_status = MergeStatus.UNSCANNED
            c.merged_content = None

        self._populate_conflict_list()
        self._update_buttons()
