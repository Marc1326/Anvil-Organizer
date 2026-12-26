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
    catch_all_position,
    separator_label,
)
from anvil.models.mod_list_model import mod_entry_to_row, COL_COUNT
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import (
    _active_instance_paths, _main, _read_order, _write_order,
)


def _sammel_namen() -> set[str]:
    """„Nicht einsortiert“ in allen Sprachen.

    Der Auffang-Trenner heißt immer so. Ein umbenannter ist ein normaler
    Trenner; nach einem Sprachwechsel gilt der alte Name aber weiter.
    """
    import json
    from anvil.core.resource_path import get_anvil_base

    namen = set()
    for datei in (get_anvil_base() / "locales").glob("*.json"):
        try:
            wert = json.loads(datei.read_text(encoding="utf-8"))["separator"]["catch_all_default"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(wert, str) and wert:
            namen.add(wert)
    namen.add(tr("separator.catch_all_default"))
    return namen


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
        if not name or separator_label(name) not in _sammel_namen():
            return ""
        vorhanden = (_active_instance_paths(self).mods / name).is_dir()
        return name if vorhanden else ""

    def _new_mods_top(self) -> bool:
        """Einstellung: neue Mods oben in die Liste statt unten."""
        from anvil._mainwindow.view_state import _ViewStateMixin
        return _ViewStateMixin._settings().value("ModList/new_mods_top", False, type=bool)

    def _catch_all_insert(self, order: list[str], sammel: str, vorige: str | None,
                          update: bool = False) -> int:
        """Einfügestelle für einen Neuzugang ohne Zielzeile. Oben: mehrere in
        ihrer Reihenfolge; ein Update bleibt bei der alten Regel."""
        oben = self._new_mods_top() and not update
        if oben and vorige in order:
            return order.index(vorige) + 1
        return catch_all_position(order, sammel, oben)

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

        try:
            (mods_dir / folder).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            print(f"catch-all separator: {exc}", file=sys.stderr)
            return ""

        order = _read_order(self)
        if folder not in order:
            if self._new_mods_top():
                order.insert(0, folder)
            else:
                order.append(folder)
            _write_order(self, order)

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
        * **aus Default Geteiltes** -- wird nur in Default verwaltet.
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
            and not name.endswith("_subseparator")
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

        order = _read_order(self)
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
        order = _read_order(self)
        uebrig = [name for name in order if name not in fremd]
        pos = catch_all_position(uebrig, sammel)
        uebrig[pos:pos] = fremd
        _write_order(self, uebrig)

        self._reload_mod_list()
        self.statusBar().showMessage(
            tr(
                "status.tidy_catch_all_done",
                count=len(fremd), ziel=separator_label(sammel),
            ),
            5000,
        )

    def _follow_separator_rename(self, old_name: str, new_name: str) -> None:
        """Merkt sich den neuen Namen des Preset-Trenners.

        Ohne das zeigt der Schluessel in der Instanz-Konfiguration nach
        dem Umbenennen ins Leere, und Anvil legt einen zweiten an. Der
        Auffang-Trenner dagegen gibt seine Rolle ab.
        """
        inst = self.instance_manager.current_instance()
        if not inst:
            return
        data = self.instance_manager.load_instance(inst) or {}
        geaendert = False
        # Der Auffang-Trenner folgt nicht: umbenannt ist er ein normaler
        # Trenner, der nächste Zugang bekommt wieder „Nicht einsortiert“.
        if str(data.get(self._CATCH_ALL_KEY, "")) == old_name:
            # Leeren statt entfernen: save_instance() löscht keine Schlüssel
            data[self._CATCH_ALL_KEY] = ""
            geaendert = True
        for schluessel in (self._PRESET_SEP_KEY,):
            if str(data.get(schluessel, "")) == old_name:
                data[schluessel] = new_name
                geaendert = True
        if geaendert:
            self.instance_manager.save_instance(inst, data)

    def _add_mod_to_order(self, name: str) -> None:
        """Eine neue Mod in die Ladereihenfolge aufnehmen."""
        sammel = self._ensure_catch_all_separator()
        order = _read_order(self)
        if name in order:
            return
        order.insert(catch_all_position(order, sammel, self._new_mods_top()), name)
        _write_order(self, order)

    # ── Context menu actions ───────────────────────────────────────

    def _ctx_create_separator(self) -> None:
        """Create a new separator in the mod list."""
        if self._storage_blocked_notice():
            return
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
        if not (self._separator_name_ok(name, "dialog.create_separator_title")
                and self._separator_number_ok(name, "dialog.create_separator_title")):
            return
        mods_dir = _active_instance_paths(self).mods
        # Gleicher Name erlaubt: der Ordner bekommt still eine Nummer
        from anvil.core.subseparators import SEP_SUFFIX, free_folder
        folder_name = free_folder(mods_dir, name, SEP_SUFFIX)
        sep_path = mods_dir / folder_name

        try:
            sep_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(
                self, tr("dialog.create_separator_title"), str(exc),
            )
            return

        _main(self, "_main_close_view")     # zeigt nicht die Liste des Profils
        _main(self, "_bl_leave_view")       # in Körper-Listen stehen keine Trenner
        # Reihenfolge des Profils; in den anderen kommt er ans Ende
        order = _read_order(self)
        order.insert(self._new_separator_pos(order), folder_name)
        _write_order(self, order)

        # Separator als aktiv markieren
        active = read_active_mods(self._current_profile_path)
        active.add(folder_name)
        write_active_mods(self._current_profile_path, active)

        self._reload_mod_list()
        if not self._mod_list_view.reveal_mod(folder_name):
            # Die Suche blendet leere Trenner aus
            _main(self, "_search_list_off")
            if not self._mod_list_view.reveal_mod(folder_name):
                Toast(self, tr("search.not_visible", name=name))
        self.statusBar().showMessage(tr("status.separator_created", name=name), 5000)

    def _new_separator_pos(self, order: list[str]) -> int:
        """Ein neuer Trenner ist leer: vor den naechsten sichtbaren Trenner ab
        der Auswahl, sonst ans Ende. Mitten im Block naehme er alles darunter auf."""
        from anvil.core.subseparators import SEP_SUFFIX, end_of_visible
        zeilen = self._mod_list_view.source_model()._rows
        erste = _main(self, "_bl_first_row", default=0)
        sichtbar = {r.folder_name for r in zeilen[erste:]}
        for i in range(self._separator_insert_pos(order), len(order)):
            if order[i].endswith(SEP_SUFFIX) and order[i] in sichtbar:
                return i
        return end_of_visible(order, sichtbar)

    def _ctx_create_subseparator(self) -> None:
        """Unter-Trenner anlegen: unter einem gewaehlten Trenner, sonst vor der Auswahl."""
        if self._storage_blocked_notice():
            return
        if self._bg3_installer is not None:
            return
        name, ok = get_text_input(
            self, tr("dialog.create_subseparator_title"), tr("dialog.create_subseparator_prompt"),
        )
        if not ok or not name.strip():
            return
        name = name.strip()
        if not (self._separator_name_ok(name, "dialog.create_subseparator_title")
                and self._separator_number_ok(name, "dialog.create_subseparator_title")):
            return
        from anvil.core.subseparators import SUFFIX, free_folder
        mods_dir = _active_instance_paths(self).mods
        folder_name = free_folder(mods_dir, name, SUFFIX)    # gleicher Name: mit Nummer
        sep_path = mods_dir / folder_name
        try:
            sep_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, tr("dialog.create_subseparator_title"), str(exc))
            return
        _main(self, "_bl_leave_view")
        order = _read_order(self)
        from anvil.core.subseparators import new_position
        if self._mod_list_view._tree.selectionModel().selectedRows():
            pos = new_position(order, self._separator_insert_pos(order), self._selected_is_separator())
        else:
            # Ohne Auswahl ans Ende der eigenen Liste, nicht unter einen fremden Trenner
            from anvil.core.subseparators import end_of_visible
            sichtbar = {r.folder_name for r in self._mod_list_view.source_model()._rows}
            pos = end_of_visible(order, sichtbar)
        # Kein keep_hidden_in_group: es zoege Unsichtbares aus spaeteren Unterbloecken
        order.insert(pos, folder_name)
        _write_order(self, order)
        active = read_active_mods(self._current_profile_path)
        active.add(folder_name)
        write_active_mods(self._current_profile_path, active)
        self._reload_mod_list()
        self.statusBar().showMessage(tr("status.subseparator_created", name=name), 5000)

    def _separator_name_ok(self, name: str, title_key: str) -> bool:
        """Kein Pfad im Namen -- sonst laege der Ordner woanders als in .mods."""
        if "/" in name or "\\" in name or name in (".", ".."):
            QMessageBox.warning(self, tr(title_key), tr("dialog.separator_bad_name"))
            return False
        return True

    def _separator_number_ok(self, name: str, title_key: str) -> bool:
        """„~Zahl“ am Ende ist die stille Nummer gleichnamiger Trenner -- nur bei Trennern."""
        from anvil.core.subseparators import has_number
        if has_number(name):
            QMessageBox.warning(self, tr(title_key), tr("dialog.separator_number_name"))
            return False
        return True

    def _selected_is_separator(self) -> bool:
        gewaehlte = self._mod_list_view._tree.selectionModel().selectedRows()
        if not gewaehlte:
            return False
        quelle = self._mod_list_view._proxy_model.mapToSource(gewaehlte[0])
        zeilen = self._mod_list_view.source_model()._rows
        return 0 <= quelle.row() < len(zeilen) and zeilen[quelle.row()].is_separator

    def _ctx_select_separator_color(self, source_row: int) -> None:
        """Open QColorDialog for separator and save chosen color."""
        # Ueber den Namen suchen, nicht ueber die Zeilennummer: die Liste
        # blendet gesperrte Frameworks aus, dadurch zeigen beide Zaehlungen
        # auf verschiedene Mods.
        entry = self._entry_for_row(source_row)
        if entry is None or not (entry.is_separator or getattr(entry, "is_subseparator", False)):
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
        if entry is None or not (entry.is_separator or getattr(entry, "is_subseparator", False)):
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
        ziel_neu = getattr(self, "_bl_target_changed", None)    # Körper-Listen
        if ziel_neu is not None:
            ziel_neu()

    def _ctx_reset_deploy_path(self, source_row: int) -> None:
        """Remove custom deploy path from separator."""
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
