"""Hauptfenster: Trenner: Auffang-Trenner, Anlegen, Farbe, Deploy-Pfad."""

from __future__ import annotations

from pathlib import Path

import sys

from PySide6.QtWidgets import QMessageBox, QFileDialog
from PySide6.QtCore import Qt, QModelIndex
from anvil.core.ui_helpers import get_text_input
from anvil.core.mod_entry import ModEntry
from anvil.core.mod_list_io import (
    read_active_mods,
    write_active_mods,
    read_global_modlist,
    write_global_modlist,
    catch_all_position,
    separator_label,
)
from anvil.models.mod_list_model import mod_entry_to_row, COL_COUNT
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths


class _SeparatorsMixin:
    # ── Auffang-Trenner ──────────────────────────────────────────────

    _CATCH_ALL_KEY = "catchall_separator"

    def _catch_all_separator(self, instanz: str = "") -> str:
        """Der Auffang-Trenner der Instanz, oder leer.

        Geprueft wird der Ordner auf der Platte und nicht die angezeigte
        Liste -- waehrend einer Installation ist die noch die alte.

        Args:
            instanz: Name der gemeinten Instanz. Muss beim Umschalten
                mitgegeben werden: ``.current`` zeigt bis zum Ende von
                ``_apply_instance`` noch auf die vorige Instanz, die
                Pfade aber schon auf die neue.
        """
        inst = instanz or self.instance_manager.current_instance()
        if not inst:
            return ""
        data = self.instance_manager.load_instance(inst) or {}
        name = str(data.get(self._CATCH_ALL_KEY, ""))
        if not name:
            return ""
        vorhanden = (_active_instance_paths(self).mods / name).is_dir()
        return name if vorhanden else ""

    def _ensure_catch_all_separator(self) -> str:
        """Legt den Auffang-Trenner an, falls die Instanz noch keinen hat.

        Ohne Rueckfrage: er entsteht erst beim ersten Zugang und
        verschiebt nichts, was schon in der Liste steht.
        """
        vorhanden = self._catch_all_separator()
        if vorhanden:
            return vorhanden

        inst = self.instance_manager.current_instance()
        if not inst:
            return ""

        folder = f"{tr('separator.catch_all_default')}_separator"
        mods_dir = _active_instance_paths(self).mods
        profiles_dir = _active_instance_paths(self).profiles

        try:
            (mods_dir / folder).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            print(f"catch-all separator: {exc}", file=sys.stderr)
            return ""

        order = read_global_modlist(profiles_dir)
        if folder not in order:
            order.append(folder)
            write_global_modlist(profiles_dir, order)

        if self._current_profile_path:
            aktiv = read_active_mods(self._current_profile_path)
            aktiv.add(folder)
            write_active_mods(self._current_profile_path, aktiv)

        data = self.instance_manager.load_instance(inst) or {}
        data[self._CATCH_ALL_KEY] = folder
        self.instance_manager.save_instance(inst, data)

        self.statusBar().showMessage(
            tr("status.catch_all_created", name=separator_label(folder)), 5000,
        )
        return folder

    _TIDY_ASKED_KEY = "catchall_tidy_asked"

    def _sammler_kinder(self, order: list[str], separator: str) -> list[str]:
        """Die Eintraege, die unter *separator* haengen."""
        if separator not in order:
            return []
        start = order.index(separator) + 1
        ende = start
        while ende < len(order) and not order[ende].endswith("_separator"):
            ende += 1
        return order[start:ende]

    def _tidy_kandidaten(self, order: list[str], preset_sep: str) -> list[str]:
        """Was unter dem Preset-Trenner haengt und dort nicht hingehoert.

        Drei Gruppen bleiben ausdruecklich draussen:

        * **Presets** -- die stehen ja richtig.
        * **Frameworks** -- die werden getrennt verwaltet, haben ihre
          eigene Liste und sind in der Mod-Liste gar nicht sichtbar.
          Ihre Position in der ``modlist.txt`` ist ihr Ladeindex; sie zu
          verschieben hiesse, an der Ladereihenfolge von RED4ext,
          redscript und ArchiveXL zu drehen.
        * **verirrte Presets** -- ein Preset am falschen Ort ist immer
          noch ein Preset. Es gehoert geraderueckt, danach wandert es von
          selbst in den Presets-Bereich.
        * **aus Default Geteiltes** -- steht hier nicht in der Liste und
          wird nur in Default verwaltet.
        * **Mods anderer Profile** (Profile getrennt) -- hier unsichtbar.
        """
        frameworks = {
            e.name for e in self._current_mod_entries
            if getattr(e, "is_direct_install", False)
        }
        return [
            name for name in self._sammler_kinder(order, preset_sep)
            if name not in self._preset_namen
            and name not in frameworks
            and name not in self._stray_presets_of
            and name not in getattr(self, "_shared_namen", set())
            and name not in getattr(self, "_owner_hidden", set())
        ]

    def _offer_tidy_catch_all(self) -> None:
        """Bietet genau einmal an, den Preset-Trenner aufzuraeumen.

        Unter ihm sammelt sich alles, was frueher ans Listenende
        gehaengt wurde. Verschoben wird nur nach ausdruecklichem Ja;
        ein Nein wird dauerhaft gemerkt.
        """
        inst = self.instance_manager.current_instance()
        if not inst:
            return
        data = self.instance_manager.load_instance(inst) or {}
        if str(data.get(self._TIDY_ASKED_KEY, "")).lower() == "true":
            return

        preset_sep = self._preset_separator()
        if not preset_sep:
            return

        profiles_dir = _active_instance_paths(self).profiles
        order = read_global_modlist(profiles_dir)
        fremd = self._tidy_kandidaten(order, preset_sep)
        if not fremd:
            return

        # Den Namen nehmen, der wirklich benutzt wird -- sonst nennt der
        # Dialog ein anderes Ziel als die Meldung danach.
        vorhanden = self._catch_all_separator()
        ziel = (
            separator_label(vorhanden) if vorhanden
            else tr("separator.catch_all_default")
        )
        antwort = QMessageBox.question(
            self,
            tr("dialog.tidy_catch_all_title"),
            tr(
                "dialog.tidy_catch_all_message",
                sep=separator_label(preset_sep), ziel=ziel,
            ) + "\n\n" + "\n".join(fremd),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

        data = self.instance_manager.load_instance(inst) or {}
        data[self._TIDY_ASKED_KEY] = "true"
        self.instance_manager.save_instance(inst, data)

        if antwort != QMessageBox.StandardButton.Yes:
            return

        sammel = self._ensure_catch_all_separator()
        if not sammel:
            return

        # Neu einlesen: das Anlegen des Trenners hat die Liste schon
        # geschrieben.
        order = read_global_modlist(profiles_dir)
        uebrig = [name for name in order if name not in fremd]
        pos = catch_all_position(uebrig, sammel)
        uebrig[pos:pos] = fremd
        write_global_modlist(profiles_dir, uebrig)

        self._reload_mod_list()
        self.statusBar().showMessage(
            tr(
                "status.tidy_catch_all_done",
                count=len(fremd), ziel=separator_label(sammel),
            ),
            5000,
        )

    def _follow_separator_rename(self, old_name: str, new_name: str) -> None:
        """Merkt sich den neuen Namen eines besonderen Trenners.

        Ohne das zeigt der Schluessel in der Instanz-Konfiguration nach
        dem Umbenennen ins Leere, und Anvil legt beim naechsten Zugang
        einen zweiten Trenner an.
        """
        inst = self.instance_manager.current_instance()
        if not inst:
            return
        data = self.instance_manager.load_instance(inst) or {}
        geaendert = False
        for schluessel in (self._CATCH_ALL_KEY, self._PRESET_SEP_KEY):
            if str(data.get(schluessel, "")) == old_name:
                data[schluessel] = new_name
                geaendert = True
        if geaendert:
            self.instance_manager.save_instance(inst, data)

    def _add_mod_to_order(self, name: str) -> None:
        """Eine neue Mod in die Ladereihenfolge aufnehmen."""
        profiles_dir = _active_instance_paths(self).profiles
        sammel = self._ensure_catch_all_separator()
        order = read_global_modlist(profiles_dir)
        if name in order:
            return
        order.insert(catch_all_position(order, sammel), name)
        write_global_modlist(profiles_dir, order)

    # ── Context menu actions ───────────────────────────────────────

    def _ctx_create_separator(self) -> None:
        """Create a new separator in the mod list."""
        name, ok = get_text_input(
            self, tr("dialog.create_separator_title"), tr("dialog.create_separator_prompt"),
        )
        if not ok or not name.strip():
            return
        name = name.strip()
        folder_name = f"{name}_separator"

        # ── BG3-Weiche: Separator direkt ins Model + bg3_separators.json ──
        if self._bg3_installer is not None:
            model = self._mod_list_view.source_model()
            # Duplikat-Prüfung gegen bestehende Separatoren im Model
            for r in model._rows:
                if r.is_separator and r.folder_name == folder_name:
                    QMessageBox.warning(
                        self, tr("dialog.create_separator_title"),
                        tr("dialog.separator_exists", name=name),
                    )
                    return

            sep_entry = ModEntry(
                name=folder_name,
                enabled=True,
                priority=0,
                is_separator=True,
                display_name=name,
            )
            sep_row = mod_entry_to_row(sep_entry)
            # Insert at current selection or at the top
            tree = self._mod_list_view._tree
            sel_indexes = tree.selectionModel().selectedRows()
            if sel_indexes:
                proxy_row = sel_indexes[0].row()
                source_idx = self._mod_list_view._proxy_model.mapToSource(sel_indexes[0])
                insert_pos = source_idx.row()
            else:
                insert_pos = 0

            model.beginInsertRows(QModelIndex(), insert_pos, insert_pos)
            model._rows.insert(insert_pos, sep_row)
            model.endInsertRows()

            # Update internal entries list
            self._current_mod_entries.insert(insert_pos, sep_entry)
            for i, e in enumerate(self._current_mod_entries):
                e.priority = i
            self._mod_list_view._proxy_model.set_mod_entries(self._current_mod_entries)

            self._bg3_save_separators(model)
            self._mod_list_view._tree._apply_separator_filter()
            self.statusBar().showMessage(tr("status.separator_created", name=name), 5000)
            return

        # ── Standard path: Ordner in .mods/ + modlist.txt ──
        mods_dir = _active_instance_paths(self).mods
        sep_path = mods_dir / folder_name

        if sep_path.exists():
            QMessageBox.warning(
                self, tr("dialog.create_separator_title"),
                tr("dialog.separator_exists", name=name),
            )
            return

        try:
            sep_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(
                self, tr("dialog.create_separator_title"), str(exc),
            )
            return

        # Globale Modlist aktualisieren (nicht Legacy per-Profile)
        profiles_dir = _active_instance_paths(self).profiles
        global_list = read_global_modlist(profiles_dir)
        # Position: vor der aktuellen Auswahl, oder ganz oben. Ueber den
        # Ordnernamen, nicht ueber die Zeilennummer -- die Liste blendet
        # gesperrte Frameworks und Presets aus, dadurch zeigen beide
        # Zaehlungen auf verschiedene Stellen.
        vorher = list(global_list)
        global_list.insert(self._separator_insert_pos(global_list), folder_name)
        global_list = self._keep_group_after_new_separator(global_list, folder_name)
        if self._separation_on() and self._sharing_would_change(vorher, global_list):
            # Wie beim Ziehen: ausserhalb von Default nichts am Teilen aendern
            try:
                sep_path.rmdir()
            except OSError:
                pass
            from anvil.widgets.toast import Toast
            Toast(self, tr("toast.move_changes_sharing"))
            return
        write_global_modlist(profiles_dir, global_list)

        # Separator als aktiv markieren
        active = read_active_mods(self._current_profile_path)
        active.add(folder_name)
        write_active_mods(self._current_profile_path, active)

        self._reload_mod_list()
        self.statusBar().showMessage(tr("status.separator_created", name=name), 5000)

    def _ctx_select_separator_color(self, source_row: int) -> None:
        """Open QColorDialog for separator and save chosen color."""
        # Ueber den Namen suchen, nicht ueber die Zeilennummer: die Liste
        # blendet gesperrte Frameworks aus, dadurch zeigen beide Zaehlungen
        # auf verschiedene Mods.
        entry = self._entry_for_row(source_row)
        if entry is None or not entry.is_separator:
            return

        from PySide6.QtWidgets import QColorDialog
        from PySide6.QtGui import QColor

        initial = QColor(entry.color) if entry.color else QColor(Qt.GlobalColor.white)
        if not initial.isValid():
            initial = QColor(Qt.GlobalColor.white)

        # Qt-eigener Dialog — der native GTK-Portal-Dialog ist unzuverlässig
        color = QColorDialog.getColor(
            initial, self, tr("context.select_color"),
            QColorDialog.ColorDialogOption.DontUseNativeDialog)
        if not color.isValid():
            return  # User cancelled

        hex_color = color.name()  # e.g. "#ff0000"

        # Persist to meta.ini
        from anvil.core.mod_metadata import write_meta_ini
        write_meta_ini(entry.install_path, {"color": hex_color})

        # Update in-memory data
        entry.color = hex_color

        # Update ModRow in model
        model = self._mod_list_view.source_model()
        rows = model._rows
        if source_row < len(rows):
            rows[source_row].color = hex_color
            model.dataChanged.emit(
                model.index(source_row, 0),
                model.index(source_row, COL_COUNT - 1),
                [Qt.ItemDataRole.BackgroundRole],
            )
        # Repaint scrollbar
        self._mod_list_view._tree.verticalScrollBar().update()

    def _ctx_reset_separator_color(self, source_row: int) -> None:
        """Remove custom color from separator."""
        entry = self._entry_for_row(source_row)
        if entry is None or not entry.is_separator:
            return

        # Persist empty color to meta.ini
        from anvil.core.mod_metadata import write_meta_ini
        write_meta_ini(entry.install_path, {"color": ""})

        # Update in-memory data
        entry.color = ""

        # Update ModRow in model
        model = self._mod_list_view.source_model()
        rows = model._rows
        if source_row < len(rows):
            rows[source_row].color = ""
            model.dataChanged.emit(
                model.index(source_row, 0),
                model.index(source_row, COL_COUNT - 1),
                [Qt.ItemDataRole.BackgroundRole],
            )
        # Repaint scrollbar
        self._mod_list_view._tree.verticalScrollBar().update()

    # ── Deploy path context menu actions ─────────────────────────────

    def _ctx_set_deploy_path(self, source_row: int) -> None:
        """Open QFileDialog for separator and save chosen deploy path."""
        if source_row >= len(self._current_mod_entries):
            return
        entry = self._entry_for_row(source_row)
        if entry is None or not entry.is_separator:
            return

        chosen_path = QFileDialog.getExistingDirectory(
            self,
            tr("dialog.deploy_path_title"),
            entry.deploy_path or str(Path.home()),
        )
        if not chosen_path:
            return  # User cancelled

        # Persist to meta.ini
        from anvil.core.mod_metadata import write_meta_ini
        write_meta_ini(entry.install_path, {"deploy_path": chosen_path})

        # Update in-memory data
        entry.deploy_path = chosen_path

        # Update ModRow tooltip in model
        model = self._mod_list_view.source_model()
        rows = model._rows
        if source_row < len(rows):
            rows[source_row].deploy_path = chosen_path
            model.dataChanged.emit(
                model.index(source_row, 0),
                model.index(source_row, COL_COUNT - 1),
                [Qt.ItemDataRole.ToolTipRole],
            )

        # Log
        sep_name = entry.display_name or entry.name
        self._log_panel.add_log(
            "info",
            tr("dialog.deploy_path_set", name=sep_name, path=chosen_path),
        )

    def _ctx_reset_deploy_path(self, source_row: int) -> None:
        """Remove custom deploy path from separator."""
        if source_row >= len(self._current_mod_entries):
            return
        entry = self._entry_for_row(source_row)
        if entry is None or not entry.is_separator:
            return

        # Persist empty deploy_path to meta.ini
        from anvil.core.mod_metadata import write_meta_ini
        write_meta_ini(entry.install_path, {"deploy_path": ""})

        # Update in-memory data
        entry.deploy_path = ""

        # Update ModRow tooltip in model
        model = self._mod_list_view.source_model()
        rows = model._rows
        if source_row < len(rows):
            rows[source_row].deploy_path = ""
            model.dataChanged.emit(
                model.index(source_row, 0),
                model.index(source_row, COL_COUNT - 1),
                [Qt.ItemDataRole.ToolTipRole],
            )

        # Log
        sep_name = entry.display_name or entry.name
        self._log_panel.add_log(
            "info",
            tr("dialog.deploy_path_reset", name=sep_name),
        )
