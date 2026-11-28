"""Script Merger: Konflikte in KDiff3 loesen."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QProcess, QSettings

from anvil.core.translator import tr
from anvil.core.subprocess_env import is_flatpak
from anvil.core.script_merger.models import MergeStatus


class _KDiff3Mixin:
    # ------------------------------------------------------------------
    # Slots — KDiff3
    # ------------------------------------------------------------------

    def _on_kdiff3(self) -> None:
        """Oeffnet den ausgewaehlten Konflikt in KDiff3 fuer manuellen 3-Way-Merge."""
        idx = self._conflict_list.currentRow()
        if idx < 0 or idx >= len(self._conflicts):
            return

        conflict = self._conflicts[idx]
        if conflict.merge_status not in (MergeStatus.CONFLICT, MergeStatus.AUTO_MERGEABLE):
            return

        # KDiff3-Pfad aus Settings
        settings = QSettings()
        kdiff3_path = settings.value("ScriptMerger/kdiff3_path", "kdiff3", type=str)

        # Pruefen ob kdiff3 existiert
        import shutil as _shutil
        resolved = _shutil.which(kdiff3_path)
        if resolved is None and not Path(kdiff3_path).is_file():
            QMessageBox.warning(
                self, tr("script_merger.title"),
                tr("script_merger.kdiff3_not_found"),
            )
            return

        # Warnung bei >2 Mods
        if len(conflict.mod_versions) > 2:
            QMessageBox.information(
                self, tr("script_merger.title"),
                tr("script_merger.kdiff3_too_many_mods"),
            )

        # Temp-Dateien erstellen
        from anvil.core.script_merger.ws_codec import read_script_file
        tmp_dir = Path(tempfile.mkdtemp(prefix="anvil_merge_"))

        files = []
        # Vanilla
        if conflict.vanilla_path is not None:
            vanilla_tmp = tmp_dir / "vanilla.ws"
            vanilla_tmp.write_text(read_script_file(conflict.vanilla_path), encoding="utf-8")
            files.append(str(vanilla_tmp))

        # Mod-Versionen (max 2 fuer KDiff3)
        for i, mv in enumerate(conflict.mod_versions[:2]):
            mod_tmp = tmp_dir / f"mod{i}_{mv.mod_name}.ws"
            mod_tmp.write_text(read_script_file(mv.file_path), encoding="utf-8")
            files.append(str(mod_tmp))

        # Output
        output_path = tmp_dir / "merged_output.ws"

        self._kdiff3_conflict = conflict
        self._kdiff3_output_path = output_path
        self._kdiff3_btn.setEnabled(False)
        self._kdiff3_btn.setText(tr("script_merger.kdiff3_running"))

        # QProcess starten
        self._kdiff3_process = QProcess(self)
        self._kdiff3_process.finished.connect(self._on_kdiff3_finished)

        args = files + ["-o", str(output_path)]
        effective_path = resolved or kdiff3_path
        if is_flatpak():
            # Flatpak: KDiff3 ueber flatpak-spawn --host starten,
            # damit auf Host-Dateisystem zugegriffen werden kann
            self._kdiff3_process.start(
                "flatpak-spawn", ["--host", effective_path, *args]
            )
        else:
            self._kdiff3_process.start(effective_path, args)

    def _on_kdiff3_finished(self, exit_code: int, exit_status) -> None:
        """Callback wenn KDiff3 beendet wird."""
        self._kdiff3_btn.setText(tr("script_merger.kdiff3"))
        self._kdiff3_btn.setEnabled(True)

        if self._kdiff3_output_path is None or self._kdiff3_conflict is None:
            return

        if self._kdiff3_output_path.is_file() and self._kdiff3_output_path.stat().st_size > 0:
            # Ergebnis einlesen
            merged_text = self._kdiff3_output_path.read_text(encoding="utf-8")
            self._kdiff3_conflict.merged_content = merged_text
            self._kdiff3_conflict.merge_status = MergeStatus.MERGED

            # Liste aktualisieren
            idx = self._conflicts.index(self._kdiff3_conflict)
            self._update_list_item(idx)
            self._on_conflict_selected(self._conflict_list.currentItem(), None)

            QMessageBox.information(
                self, tr("script_merger.title"),
                tr("script_merger.kdiff3_finished"),
            )
        else:
            QMessageBox.information(
                self, tr("script_merger.title"),
                tr("script_merger.kdiff3_no_output"),
            )

        # Temp-Dateien aufraeumen
        import shutil as _shutil
        tmp_dir = self._kdiff3_output_path.parent
        _shutil.rmtree(tmp_dir, ignore_errors=True)

        self._kdiff3_conflict = None
        self._kdiff3_output_path = None
        self._update_buttons()
