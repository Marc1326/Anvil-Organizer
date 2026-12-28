"""Hauptfenster: Mod-Aktionen aus dem Kontextmenü."""

from __future__ import annotations

import shutil

from PySide6.QtWidgets import (
    QVBoxLayout,
    QMessageBox,
    QDialog,
    QTextEdit,
    QDialogButtonBox,
)
from PySide6.QtCore import Qt
from anvil.core.subprocess_env import host_open_path
from anvil.core.ui_helpers import _center_on_parent, get_text_input
from anvil.core.mod_entry import scan_mods_directory
from anvil.core.mod_list_io import rename_mod_globally, remove_mod_globally, separator_label
from anvil.core.shared_mods import separator_of
from anvil.core.subseparators import is_subseparator
from anvil.models.mod_list_model import mod_entry_to_row
from anvil.core import framework_state, framework_store
from anvil.core.translator import tr
from anvil.core.mod_deployer import matches_direct_install as _matches_direct_install
from anvil._mainwindow.helpers import _main, _active_instance_paths


def _schaltbar(fenster, r) -> bool:
    """Mod-Zeile, die hier wie eine eigene geschaltet wird -- kein Trenner,
    nichts aus Default Geteiltes (das geht beim Ausschalten nur heraus)."""
    return not (r.is_separator or r.is_subseparator or _geteilt(fenster, r))


def _andere_koerper(fenster, enabled: bool) -> set[str]:
    """Bleiben aus, wenn viele auf einmal angehen: Mit Körper-Listen stehen die
    anderen Körper mit da; mitgeschaltet würde der Körper wechseln."""
    return _main(fenster, "_bl_other_bodies", default=set()) if enabled else set()


def _geteilt(fenster, r) -> bool:
    return r.folder_name in getattr(fenster, "_shared_forced", set())


class _ModActionsMixin:
    def _ctx_install_mod(self) -> None:
        """Rechtsklick „Installiere Mod…“: derselbe Weg wie der Knopf --
        mehrere Archive, Frameworks, Rueckfragen und „Alle ersetzen“."""
        self._on_install_mod()

    def _ctx_create_empty_mod(self) -> None:
        """Create a new empty mod folder."""
        from anvil.core.mod_metadata import create_default_meta_ini

        name, ok = get_text_input(
            self, tr("dialog.create_empty_mod_title"), tr("dialog.create_empty_mod_prompt"),
        )
        if not ok or not name.strip():
            return
        name = name.strip()

        mods_dir = _active_instance_paths(self).mods
        mod_path = mods_dir / name

        if mod_path.exists():
            QMessageBox.warning(
                self, tr("error.mod_create_error"),
                tr("dialog.mod_exists_message", name=name),
            )
            return

        try:
            mod_path.mkdir(parents=True, exist_ok=True)
            create_default_meta_ini(mod_path, name)
        except OSError as exc:
            QMessageBox.warning(
                self, tr("error.mod_create_error"), str(exc),
            )
            return

        _main(self, "_bl_leave_view")
        self._add_mod_to_order(name)
        self._reload_mod_list()
        self.statusBar().showMessage(tr("status.empty_mod_created", name=name), 5000)

    def _ctx_enable_selected(self, rows: list[int], enabled: bool,
                             take_out: bool = False) -> list[str]:
        """Enable or disable selected mods. Gibt die geschalteten Namen zurück.

        *take_out* (nur „Deaktiviere Ausgewählte“): Geteiltes aus Default geht
        beim Ausschalten aus diesem Profil heraus; sonst bleibt es an.
        """
        model = self._mod_list_view.source_model()
        geschaltet: list[str] = []
        heraus = [] if enabled or not take_out else [
            model._rows[r].folder_name for r in rows
            if 0 <= r < len(model._rows) and not model._rows[r].is_separator
            and not model._rows[r].is_subseparator and _geteilt(self, model._rows[r])]
        gesperrt: list[str] = []
        if enabled and self._bg3_installer is None:
            gesperrt = self._body_family_blocked(
                [model._rows[r].folder_name for r in rows if 0 <= r < len(model._rows)],
                only_on=True)
            if gesperrt:
                self._body_family_toast(gesperrt, only_on=True)
            # Sichtbare Übersetzung ohne ihre Haupt-Mod: bleibt aus (wie beim Haken)
            namen = [model._rows[r].folder_name for r in rows if 0 <= r < len(model._rows)]
            gesperrt += self._translations_need_main(
                namen, also_on=[n for n in namen if n not in gesperrt])
            gesperrt += _main(self, "_bl_refused", namen, default=[])
        for row in rows:
            if 0 <= row < len(model._rows):
                r = model._rows[row]
                if not _schaltbar(self, r) or r.folder_name in gesperrt:
                    continue
                geschaltet.append(r.folder_name)
                # Fremde Mods liegen im Spielordner und werden ueber ihren
                # Dateinamen geschaltet. Ohne das hier wuerde der Haken
                # umspringen, die Datei aber aktiv bleiben -- und beim
                # naechsten Laden stuende wieder der alte Stand da.
                if getattr(r, "is_foreign", False):
                    self._toggle_foreign_mod(r, enabled)
                    r.enabled = enabled
                    continue
                r.enabled = enabled
                # BG3: persist via installer (skip frameworks + data-overrides)
                if self._bg3_installer is not None and r.folder_name:
                    if not r.is_data_override and not r.is_framework:
                        if enabled:
                            self._bg3_installer.activate_mod(r.folder_name)
                        else:
                            self._bg3_installer.deactivate_mod(r.folder_name)
            entry = self._entry_for_row(row)
            if entry:
                entry.enabled = enabled
        model.dataChanged.emit(
            model.index(0, 0),
            model.index(model.rowCount() - 1, 0),
            [Qt.ItemDataRole.CheckStateRole],
        )
        if self._bg3_installer is None:
            self._write_current_modlist()
            # Nur wirklich Geschaltetes: Geteiltes bleibt sonst nicht mehr gemerkt
            self._after_own_toggle(geschaltet, enabled)
            self._schedule_redeploy()
        self._update_active_count()
        if heraus:
            geschaltet += self._take_out_here(heraus)
        return geschaltet

    def _ctx_enable_all(self, enabled: bool) -> None:
        """Enable or disable ALL mods."""
        model = self._mod_list_view.source_model()
        andere = _andere_koerper(self, enabled)
        all_rows = [i for i, r in enumerate(model._rows) if r.folder_name not in andere]
        # Ein Klick schaltet sonst das ganze Profil an (12.12.: gemeint war ein Trenner)
        aus = [r.folder_name for r in model._rows if _schaltbar(self, r) and not r.enabled
               and r.folder_name not in andere]
        anzahl = len(aus) - len(_main(self, "_bl_refused", aus, True, default=[]))
        if enabled and anzahl:
            reply = QMessageBox.question(
                self, tr("dialog.enable_all_title"),
                tr("dialog.enable_all_message", count=anzahl),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        # Geteiltes bleibt: sonst gingen still ganze Trenner aus dem Profil
        self._ctx_enable_selected(all_rows, enabled)
        msg = tr("status.all_mods_enabled") if enabled else tr("status.all_mods_disabled")
        self.statusBar().showMessage(msg, 3000)

    def _ctx_enable_separators(self, rows: list[int], enabled: bool) -> None:
        """Alle Mods der gewählten Trenner schalten, Unter-Trenner eingeschlossen.

        Ausschalten nimmt Geteiltes aus Default nur aus diesem Profil heraus;
        ein geteilter Trenner geht dabei nach Rückfrage als Ganzes.
        """
        model = self._mod_list_view.source_model()
        zeilen = model._rows
        koepfe = [r for r in rows if 0 <= r < len(zeilen)
                  and (zeilen[r].is_separator or zeilen[r].is_subseparator)]
        if not koepfe:
            return
        trenner_raus: list[str] = []
        if not enabled:
            trenner_raus = self._shared_separators_here(
                [zeilen[r].folder_name for r in koepfe if zeilen[r].is_separator])
        eigene: list[int] = []
        geteilt: dict[str, bool] = {}     # Name -> kommt mit seinem Trenner heraus
        unter_raus: set[str] = set()      # steht hier unter einem Trenner, der herausgeht
        # Was ein Trenner mitnimmt, entscheidet die Reihenfolge von Default --
        # im Profil kann eine geteilte Mod unter einem anderen Trenner stehen
        order = self._shared_order() if not enabled else []
        andere = _andere_koerper(self, enabled)
        for row in koepfe:
            # Ein geteilter Unter-Trenner ginge sonst als leere Überschrift nicht mehr weg
            if not enabled and zeilen[row].is_subseparator and _geteilt(self, zeilen[row]):
                geteilt[zeilen[row].folder_name] = False
            for k in self._separator_rows(model, row):
                z = zeilen[k]
                if zeilen[row].folder_name in trenner_raus:
                    unter_raus.add(z.folder_name)
                if z.is_subseparator and not enabled and _geteilt(self, z):
                    geteilt[z.folder_name] = separator_of(z.folder_name, order) in trenner_raus
                if z.is_separator or z.is_subseparator:
                    continue
                if _geteilt(self, z):
                    if not enabled:
                        geteilt[z.folder_name] = separator_of(z.folder_name, order) in trenner_raus
                elif (k not in eigene and _schaltbar(self, z) and z.enabled != enabled
                      and z.folder_name not in andere):
                    eigene.append(k)
        # Die Zahl in der Rückfrage = was unter diesen Trennern danach aus ist
        # (auch eigene Mods darunter, nicht die unter mitmarkierten eigenen Trennern)
        if trenner_raus and not self._confirm_take_out_separators(
                trenner_raus, [self._shared_profile()],
                [n for n, mit in geteilt.items() if not mit and n in unter_raus]
                + [zeilen[k].folder_name for k in eigene
                   if zeilen[k].folder_name in unter_raus]):
            # „Nein“: der geteilte Trenner und alles unter ihm bleibt, der Rest gilt
            trenner_raus = []
            geteilt = {n: False for n in geteilt if n not in unter_raus}
            eigene = [k for k in eigene if zeilen[k].folder_name not in unter_raus]
        anzahl = 0
        if eigene:
            # Vor dem Herausnehmen: das baut die Liste neu
            anzahl += len(self._ctx_enable_selected(eigene, enabled))
        if trenner_raus or geteilt:
            einzeln = [n for n, mit in geteilt.items() if not mit]
            vorher = set(getattr(self, "_shared_forced", set()))
            if self._take_out_here(trenner_raus + einzeln):
                weg = vorher - set(getattr(self, "_shared_forced", set()))
                anzahl += sum(1 for n in weg if not is_subseparator(n))
        key = "status.separator_mods_enabled" if enabled else "status.separator_mods_disabled"
        self.statusBar().showMessage(tr(key, count=anzahl), 3000)

    @staticmethod
    def _separator_rows(model, row: int) -> list[int]:
        """Zeilen unter einem Trenner oder Unter-Trenner."""
        zeilen = model._rows
        if zeilen[row].is_subseparator:
            return model._get_separator_children(row)
        # Bis zum naechsten Trenner, wie die Anzeige -- child_count
        # hinkt nach Drag & Drop bis zum Neuladen hinterher
        kinder = []
        for i in range(row + 1, len(zeilen)):
            if zeilen[i].is_separator:
                break
            kinder.append(i)
        return kinder

    def _ctx_move_to_separator(self, source_rows: list[int], separator_folder: str) -> None:
        """Move selected mods to the end of the given separator's children."""
        if not self._mod_list_view.is_priority_order():
            self.statusBar().showMessage(tr("status.modlist_sort_locked"), 5000)
            return
        model = self._mod_list_view.source_model()
        # Ein gewaehlter Unter-Trenner wandert mit seinem Unterblock ans Ende
        # des Ziels; seine Mods dann nicht noch einmal einzeln
        subs = [model._rows[r].folder_name for r in source_rows
                if 0 <= r < len(model._rows) and model._rows[r].is_subseparator]
        im_block = {k for r in source_rows if 0 <= r < len(model._rows)
                    and model._rows[r].is_subseparator
                    for k in model._get_separator_children(r)}
        self._move_mods_to_separator(model, [r for r in source_rows if r not in im_block],
                                     separator_folder)
        for name in subs:
            self._move_sub_to_separator(name, separator_folder)

    def _ctx_move_to_edge(self, source_rows: list[int], top: bool) -> None:
        """Ganz nach oben bzw. unten -- wie Hinziehen (Trenner mit Block)."""
        from PySide6.QtCore import QModelIndex
        if not self._mod_list_view.is_priority_order():
            self.statusBar().showMessage(tr("status.modlist_sort_locked"), 5000)
            return
        model = self._mod_list_view.source_model()
        rows = sorted(r for r in source_rows if 0 <= r < len(model._rows)
                      and not getattr(model._rows[r], "is_foreign", False))
        if not rows:
            return
        # Unten: vor den fremden Zeilen, die stehen nicht in der modlist
        ende = next((i for i, r in enumerate(model._rows) if getattr(r, "is_foreign", False)),
                    len(model._rows))
        ziel = _main(self, "_bl_edge_row", rows, top, default=None)
        if ziel is None:
            ziel = 0 if top else ende
        mime = model.mimeData([model.index(r, 0) for r in rows])
        nur_trenner = model.moves_separators(rows)
        name = model._rows[rows[0]].folder_name
        model.dropMimeData(mime, Qt.DropAction.MoveAction, ziel, 0, QModelIndex())
        if nur_trenner:                   # steht unter den freien Mods, nicht ganz oben
            self._mod_list_view.reveal_mod(name)

    def _move_sub_to_separator(self, name: str, target: str) -> None:
        model = self._mod_list_view.source_model()
        zeile = {r.folder_name: i for i, r in enumerate(model._rows)}
        if name == target or name not in zeile or target not in zeile:
            return
        block = [zeile[name], *model._get_separator_children(zeile[name])]
        kinder = model._get_separator_children(zeile[target])
        ende = kinder[-1] + 1 if kinder else zeile[target] + 1
        if zeile[target] in block or block[-1] + 1 == ende:
            return
        model._move_multiple_rows(block, ende)
        model._recalculate_child_counts()

    def _move_mods_to_separator(self, model, source_rows: list[int], separator_folder: str) -> None:
        # Separator-Position im Model finden
        sep_row = None
        for i, row in enumerate(model._rows):
            if (row.is_separator or row.is_subseparator) and row.folder_name == separator_folder:
                sep_row = i
                break
        if sep_row is None:
            return

        # Kinder des Ziels ermitteln. Bei einem Trenner nur die Mods direkt
        # darunter -- Neues gehoert keinem seiner Unter-Trenner.
        children = model._get_separator_children(sep_row)
        if not model._rows[sep_row].is_subseparator:
            direkt = []
            for r in children:
                if model._rows[r].is_subseparator:
                    break
                direkt.append(r)
            children = direkt
        target = children[-1] + 1 if children else sep_row + 1

        # (Unter-)Trenner und bereits im Ziel befindliche Mods herausfiltern
        child_set = set(children)
        filtered = [r for r in source_rows
                    if not model._rows[r].is_separator
                    and not model._rows[r].is_subseparator and r not in child_set]
        if not filtered:
            return

        # Kinderzahlen einzeln nachziehen (BG3 speichert sie so). Bei einem
        # Unter-Trenner als Ziel gewinnt sein Trenner.
        ziel_trenner = (separator_folder if not model._rows[sep_row].is_subseparator
                        else model._find_parent_separator(sep_row) or "")
        source_sep_counts: dict[str, int] = {}
        for r in filtered:
            src = model._find_parent_separator(r)
            if src:
                source_sep_counts[src] = source_sep_counts.get(src, 0) + 1

        zeilen_vorher = model._rows
        model._move_multiple_rows(filtered, target)
        if model._rows is not zeilen_vorher:
            # Nach dem Zug neu aufgebaut -- die Zahlen stimmen schon
            return
        for sep_folder, count in source_sep_counts.items():
            if sep_folder != ziel_trenner:
                model._adjust_child_count(sep_folder, -count)
        if ziel_trenner:
            model._adjust_child_count(ziel_trenner, len(filtered) - source_sep_counts.get(ziel_trenner, 0))

    def _ctx_rename_mod(self, row: int) -> None:
        """Rename a mod (folder + modlist.txt)."""
        entry = self._entry_for_row(row)
        if not entry:
            return
        self._rename_mod_folder(entry.name, entry.display_name or entry.name)

    def _rename_mod_folder(self, old_name: str, display: str) -> None:
        """Ordner und alle Listeneintraege umbenennen.

        Ueber den Namen und nicht ueber die Zeilennummer: der
        Presets-Bereich hat keine Zeilen in der Mod-Liste.
        """
        new_name, ok = get_text_input(
            self, tr("dialog.rename_mod_title"), tr("dialog.rename_mod_prompt"), text=display,
        )
        if not ok or not new_name.strip() or new_name.strip() == display:
            return
        new_name = new_name.strip()
        # Angeboten wird der Anzeigename ohne Endung. Ohne sie waere der
        # Ordner danach eine gewoehnliche Mod.
        # Kein Pfad im Namen (BG3 bleibt, wie es ist)
        if self._bg3_installer is None and not self._separator_name_ok(
                new_name, "dialog.rename_mod_title"):
            return
        from anvil.core.subseparators import SEP_SUFFIX, SUFFIX, free_folder
        endung = (SUFFIX if old_name.endswith(SUFFIX)
                  else SEP_SUFFIX if old_name.endswith(SEP_SUFFIX) else "")
        if endung and self._bg3_installer is not None:
            if not new_name.endswith(endung):     # BG3 bleibt, wie es war
                new_name += endung
        elif endung:
            anzeige = new_name.removesuffix(endung)
            if not self._separator_number_ok(anzeige, "dialog.rename_mod_title"):
                return
            # Trenner dürfen gleich heißen: der Ordner bekommt still eine Nummer
            new_name = free_folder(_active_instance_paths(self).mods, anzeige, endung,
                                   ausser=old_name)
            if new_name == old_name:
                # Gleicher Ordner (z. B. meta.ini-Name wich ab): nur den Anzeigenamen nachziehen
                from anvil.core.mod_metadata import write_meta_ini
                write_meta_ini(_active_instance_paths(self).mods / old_name,
                               {"name": separator_label(old_name)})
                self._reload_mod_list()
                return
        self._rename_mod_folder_to(old_name, new_name, display)

    def _rename_mod_folder_to(self, old_name: str, new_name: str, display: str,
                              wardrobe_check: bool = True) -> bool:
        """Ordner *old_name* heißt jetzt *new_name* (schon geprüft), alle Listen ziehen nach.
        *wardrobe_check* False: das Fach ist schon umbenannt (Kleiderschrank-Bereich)."""
        old_path = _active_instance_paths(self).mods / old_name
        new_path = _active_instance_paths(self).mods / new_name
        # Fach-Trenner im Kleiderschrank: Name eines anderen Fachs ist vergeben
        if wardrobe_check and _main(self, "_wp_rename_blocked", old_name, new_name,
                                    default=False):
            return False

        if new_path.exists():
            QMessageBox.warning(
                self, tr("error.rename_failed_title"),
                tr("dialog.mod_exists_message", name=new_name),
            )
            return False

        try:
            old_path.rename(new_path)
        except OSError as exc:
            QMessageBox.warning(
                self, tr("error.rename_failed_title"), str(exc),
            )
            return False

        profiles_dir = _active_instance_paths(self).profiles
        rename_mod_globally(profiles_dir, old_name, new_name)
        self._crash_help_mod_renamed(old_name, new_name)
        self._follow_separator_rename(old_name, new_name)
        self._translations_follow_rename(old_name, new_name)
        schrank = getattr(self._mod_list_view, "wardrobe", None)
        if schrank is not None:
            schrank.rename_mod_state(old_name, new_name)
        _main(self, "_wp_renamed", old_name, new_name)
        _main(self, "_wn_renamed", old_name, new_name)
        _main(self, "_ci_renamed", old_name, new_name)
        self._update_install_meta_name(old_name, new_name)
        # Anzeigename (meta.ini "name") nachziehen, sonst zeigt die Liste den alten Namen
        from anvil.core.mod_metadata import write_meta_ini
        write_meta_ini(new_path, {"name": separator_label(new_name)})
        # Update mod index cache for the renamed mod
        if self._mod_index is not None:
            self._mod_index.rename(old_name, new_name)
        self._reload_mod_list()
        self._do_redeploy()
        self._game_panel.refresh_downloads()
        self.statusBar().showMessage(tr("status.renamed", old=display,
                                        new=separator_label(new_name)), 5000)
        return True

    def _ctx_reinstall_mod(self, row: int) -> None:
        """Reinstall a mod from its archive in the configured downloads folder."""
        entry = self._entry_for_row(row)
        if not entry:
            return
        downloads_path = _active_instance_paths(self).downloads

        if not downloads_path.is_dir():
            QMessageBox.warning(
                self, tr("dialog.reinstall_title"),
                tr("status.no_downloads_folder"),
            )
            return

        # Find matching archive by mod name or installationFile from meta.ini
        archive = None
        mod_lower = entry.name.lower()

        # 1. Try exact match from meta.ini installationFile
        from anvil.core.mod_metadata import read_meta_ini
        mod_dir = _active_instance_paths(self).mods / entry.name
        meta = read_meta_ini(mod_dir)
        inst_file = meta.get("installationFile", "")
        if inst_file:
            candidate = downloads_path / inst_file
            if candidate.is_file():
                archive = candidate

        # 2. Fuzzy match: all mod name words must appear in archive name
        if not archive:
            mod_words = [w for w in mod_lower.replace("-", " ").replace("_", " ").split() if len(w) > 1]
            best_score = 0
            for f in downloads_path.iterdir():
                if f.is_file() and f.suffix.lower() in ('.zip', '.rar', '.7z'):
                    stem = f.stem.lower()
                    # Exact substring match (original behavior)
                    if mod_lower in stem:
                        archive = f
                        break
                    # Word match: count how many mod words appear in filename
                    matches = sum(1 for w in mod_words if w in stem)
                    if matches > best_score and matches >= len(mod_words) * 0.6:
                        best_score = matches
                        archive = f

        if not archive:
            QMessageBox.information(
                self, tr("dialog.reinstall_title"),
                tr("dialog.no_matching_archive", name=entry.name, path=str(downloads_path)),
            )
            return

        # Pass existing mod path for FOMOD Selection Memory
        mod_path = _active_instance_paths(self).mods / entry.name
        self._install_archives([archive], reinstall_mod_path=mod_path)
        self._game_panel.refresh_downloads()
        self._do_redeploy()

    def _drop_foreign_separators(self, names: list[str]) -> list[str]:
        """Haupt-Profil: ein Trenner, der einem anderen Profil gehört, steht
        hier nur als Überschrift -- löschen würde ihn überall entfernen."""
        if not _main(self, "_main_on", default=False):
            return names
        from anvil.core import mod_owners
        profil = self._current_profile_path.name
        if profil == mod_owners.DEFAULT_PROFILE:
            return names
        owners = mod_owners.load_owners(_active_instance_paths(self).profiles)
        fremd = [n for n in names if mod_owners.is_separator(n)
                 and mod_owners.owner_of(n, owners) != profil]
        if fremd:
            from anvil.widgets.toast import Toast
            Toast(self, tr("main_profile.separator_foreign"))
        return [n for n in names if n not in fremd]

    def _ctx_remove_mods(self, rows: list[int]) -> None:
        """Remove selected mods (folder + modlist.txt entry)."""
        if self._refuse_while_game_runs(tr("dialog.remove_mod_title")):
            return
        entries = []
        for row in rows:
            entry = self._entry_for_row(row)
            if entry:
                entries.append(entry)
        if not entries:
            return

        # BG3 mode: entry.name is UUID, use bg3_installer.uninstall_mod()
        if self._bg3_installer is not None:
            display_names = [e.display_name or e.name for e in entries]
            if len(display_names) == 1:
                msg = tr("dialog.uninstall_mod_message", name=display_names[0])
            else:
                names_list = "\n".join(f"  • {n}" for n in display_names)
                msg = tr("dialog.remove_mod_multi", count=len(display_names), list=names_list)

            reply = QMessageBox.question(
                self, tr("dialog.uninstall_mod_title"), msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

            for entry in entries:
                self._bg3_installer.uninstall_mod(entry.name, "")
            self._bg3_reload_mod_list()
            self.statusBar().showMessage(
                tr("status.uninstalled", name=", ".join(display_names)), 5000)
            return

        names = [e.name for e in entries]
        names = _main(self, "_drop_foreign_separators", names, default=names)
        if not names:
            return
        # Liegt eine Mod noch in anderen Profilen, geht sie nur hier weg --
        # der Ordner bleibt
        nur_hier = self._only_here_names(names)
        loeschen = [n for n in names if n not in nur_hier]
        # Im Text Trenner ohne Endung und stille Nummer
        zeige = separator_label

        teile = []
        if loeschen and _main(self, "_ci_is_child", default=False):
            teile.append(self._ci_remove_text(loeschen))
        elif len(loeschen) == 1:
            teile.append(tr("dialog.remove_mod_single", name=zeige(loeschen[0])))
        elif loeschen:
            names_list = "\n".join(f"  • {zeige(n)}" for n in loeschen)
            teile.append(tr("dialog.remove_mod_multi", count=len(loeschen), list=names_list))
        if len(nur_hier) == 1:
            teile.append(tr("dialog.remove_only_here_one", name=zeige(nur_hier[0])))
        elif nur_hier:
            teile.append(tr("dialog.remove_only_here",
                            list="\n".join(f"  • {zeige(n)}" for n in nur_hier)))
        msg = "\n\n".join(teile)

        reply = QMessageBox.question(
            self, tr("dialog.remove_mod_title"), msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        # Übersetzungen gehören zu ihrer Mod: mit löschen? (Standard: Ja)
        loeschen += self._translations_to_delete(loeschen, names)

        if nur_hier:
            self._remove_from_this_profile(nur_hier)
        if loeschen:
            self._delete_mod_folders(loeschen)
        else:
            self._reload_mod_list()
            self._refresh_profile_counts()
            self._schedule_redeploy()

    def _delete_mod_folders(self, names: list[str]) -> None:
        """Ordner, Listeneintrag und Zwischenspeicher der Mods entfernen.

        Ohne Rueckfrage -- die stellt der Aufrufer.
        """
        # Neben-Instanz: nur austragen; Haupt-Instanz: Neben-Instanzen fragen
        names = _main(self, "_ci_before_delete", names, default=names)
        if not names:
            return
        profiles_dir = _active_instance_paths(self).profiles
        # Einmal vor der Schleife: die Zuordnung liest die Dateilisten aller
        # Mods, und nach dem ersten rmtree stimmt sie ohnehin nicht mehr.
        fw_zuordnung = self._framework_mod_folders()
        self._translations_forget(names)
        from anvil.core.mod_deployer import matches_direct_install
        direct = [m.lower() for m in
                  getattr(self._current_plugin, "GameDirectInstallMods", []) or []]
        for name in names:
            # Remove from group before deleting
            self._group_manager.remove_member(name)
            # Gehoerte die Mod zu einem Framework, muss auch dessen Eintrag
            # weg. Sonst steht das Framework weiter im Zustand, waehrend der
            # Ordner laengst geloescht ist -- und Anvil meldet es als
            # installiert, obwohl nichts mehr da ist.
            fw_name = fw_zuordnung.get(name, "")
            # Kennt das Spiel seine Framework-Ordner, zählt nur so einer -- eine
            # Mod, die bloß passende Dateien mitbringt, ist nicht das Framework
            if direct and not matches_direct_install(name.lower(), direct):
                fw_name = ""
            mod_path = _active_instance_paths(self).mods / name
            if mod_path.is_dir():
                shutil.rmtree(mod_path)
            remove_mod_globally(profiles_dir, name)
            self._crash_help_mod_removed(name)
            # Liegt das Framework in der eigenen Ablage, lebt es dort weiter
            if (fw_name and self._current_instance_path
                    and not framework_store.is_stored(self._current_instance_path, fw_name)):
                framework_state.remove(self._current_instance_path, fw_name)
            self._clear_install_meta(name)
            # Remove deleted mod from index cache
            if self._mod_index is not None:
                self._mod_index.invalidate(name)

        self._reload_mod_list()
        self._do_redeploy()
        self._game_panel.refresh_downloads()
        self.statusBar().showMessage(
            tr("status.removed", names=", ".join(separator_label(n) for n in names)), 5000)

    def _ctx_open_explorer(self, row: int) -> None:
        """Open the mod folder in the file manager."""
        entry = self._entry_for_row(row)
        if not entry:
            return
        mod_path = _active_instance_paths(self).mods / entry.name
        if mod_path.is_dir():
            host_open_path(str(mod_path))

    def _ctx_show_info(self, row: int) -> None:
        """Show mod information dialog."""
        entry = self._entry_for_row(row)
        if not entry:
            return
        mod_path = _active_instance_paths(self).mods / entry.name

        # Collect info
        info_lines = [
            f"Name: {entry.display_name or entry.name}",
            f"Ordner: {entry.name}",
            f"Pfad: {mod_path}",
            f"Aktiviert: {'Ja' if entry.enabled else 'Nein'}",
            f"Version: {entry.version or '—'}",
            f"Kategorie: {entry.category or '—'}",
            f"Priorität: {entry.priority}",
        ]

        # Folder size
        if mod_path.is_dir():
            total = sum(f.stat().st_size for f in mod_path.rglob("*") if f.is_file())
            if total < 1024 * 1024:
                size_str = f"{total / 1024:.1f} KB"
            else:
                size_str = f"{total / (1024 * 1024):.1f} MB"
            info_lines.append(f"Größe: {size_str}")

        # meta.ini content
        meta_ini = mod_path / "meta.ini"
        if meta_ini.is_file():
            try:
                meta_text = meta_ini.read_text(encoding="utf-8")
                info_lines.append(f"\n── meta.ini ──\n{meta_text}")
            except OSError:
                pass

        dlg = QDialog(self)
        dlg.setObjectName("InfoDialog")
        dlg.setWindowTitle(tr("dialog.info_title", name=entry.display_name or entry.name))
        layout = QVBoxLayout(dlg)
        text_edit = QTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setPlainText("\n".join(info_lines))
        layout.addWidget(text_edit)
        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        btn_box.accepted.connect(dlg.accept)
        layout.addWidget(btn_box)
        # Größe NACH Layout setzen — Wayland braucht das vor exec()
        dlg.setMinimumSize(750, 600)
        dlg.resize(750, 600)
        _center_on_parent(dlg)
        dlg.exec()

    def _reload_mod_list(self) -> None:
        """Reload mod list from disk and update UI.

        Dispatches to BG3-specific reload when a BG3 instance is active.
        """
        if self._bg3_installer is not None:
            self._bg3_reload_mod_list()
            return
        if self._current_profile_path is None:
            return      # gesperrt (Ordner fehlt) oder kein Spiel: nichts zu lesen

        # Rebuild mod file index (only re-scans changed mods)
        if self._mod_index is not None:
            self._mod_index.rebuild()

        include_ext = self._settings().value("ModList/show_external_mods", True, type=bool)
        include_ext, versteckt = _main(self, "_ci_scan_filter", include_ext,
                                       default=(include_ext, frozenset()))
        # Von Hand in den Spielordner kopierte Mods stehen in keiner Liste --
        # sie bleiben, sonst fehlten sie z. B. nach jedem Profilwechsel
        fremde = [e for e in self._current_mod_entries if e.is_foreign]
        self._current_mod_entries = scan_mods_directory(
            self._current_instance_path, self._current_profile_path,
            include_external=include_ext,
            hidden=versteckt,
            mod_index=self._mod_index,
            mods_path=_active_instance_paths(self).mods,
            profiles_path=_active_instance_paths(self).profiles,
            catch_all=self._catch_all_separator(),
        ) + fremde
        for platz, eintrag in enumerate(self._current_mod_entries):
            eintrag.priority = platz
        # Re-mark direct-install mods
        plugin = self._current_plugin
        direct_patterns = getattr(plugin, "GameDirectInstallMods", []) if plugin else []
        if direct_patterns:
            lp = [p.lower() for p in direct_patterns]
            for entry in self._current_mod_entries:
                name_lower = (entry.display_name or entry.name).lower()
                if _matches_direct_install(name_lower, lp):
                    entry.is_direct_install = True
        # Cleanup orphaned group members
        if self._current_instance_path:
            mods_dir = _active_instance_paths(self).mods
            if mods_dir.is_dir():
                existing_folders = {d.name for d in mods_dir.iterdir() if d.is_dir()}
                self._group_manager.cleanup_orphans(existing_folders)
        if getattr(self, "_main_view", False) and _main(self, '_main_on', default=False):
            _main(self, '_main_show_view')
            return
        _main(self, '_main_set_read_only', False)
        # Wie oben: Frameworks stehen nie in der Mod-Liste.
        visible_entries = [
            e for e in self._current_mod_entries
            if not e.is_direct_install
        ]
        visible_entries = self._split_shared(visible_entries)
        visible_entries = _main(self, '_split_sleeping', visible_entries, default=visible_entries)
        visible_entries = self._split_presets(self._current_plugin, visible_entries)
        visible_entries = self._split_wardrobe(visible_entries)
        visible_entries = self._split_translations(visible_entries)
        visible_entries = _main(self, "_bl_arrange", visible_entries, default=visible_entries)
        # Erst jetzt: der Abgleich mit Default kann Mods eingeschaltet haben
        conflict_data = self._compute_conflict_data()
        mod_rows = self._mark_shared_rows(
            [mod_entry_to_row(e, conflict_data, self._group_manager) for e in visible_entries])
        self._mod_list_view.source_model().set_mods(mod_rows)
        self._mod_list_view._proxy_model.set_mod_entries(visible_entries)
        self._search_reset()
        self._mod_list_view._tree._apply_separator_filter()
        self._update_active_count()
        self._populate_nexus_filter_chips()

        # Refresh framework status (nach Framework-Installation)
        if self._current_plugin is not None:
            fw_list = [
                self._build_fw_dict(fw, installed)
                for fw, installed in self._current_plugin.get_installed_frameworks()
            ]
            self._mod_list_view.load_frameworks(fw_list)
        if not getattr(self, "_bl_view", False):    # sonst erst, wenn Neues seinen Platz hat
            _main(self, "_default_heal")
        # Liste neu geladen (z. B. Körper installiert, gelöscht, verschoben): Knöpfe nachziehen
        self._body_buttons_schedule()
