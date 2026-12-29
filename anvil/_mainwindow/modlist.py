"""Hauptfenster: Mod-Liste: Reihenfolge, Hinweise, Speichern, Redeploy."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox
from anvil.core.mod_list_io import (
    write_active_mods,
    merge_hidden_order,
    apply_visible_move,
)
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _main, _active_instance_paths, _write_order
from anvil.widgets._mod_list import scroll_anchor


class _ModlistMixin:
    def _entry_for_row(self, source_row: int):
        """Resolve a source-model row to the matching ModEntry by folder name.

        Returns None if the row is out of range or no match is found.
        """
        model = self._mod_list_view.source_model()
        if 0 <= source_row < len(model._rows):
            folder = model._rows[source_row].folder_name
            for entry in self._current_mod_entries:
                if entry.name == folder:
                    return entry
        return None

    def _sync_separator_deploy_paths(self) -> None:
        """Extract custom deploy paths from separator ModEntries and sync to GamePanel."""
        paths: dict[str, str] = {}
        for entry in self._current_mod_entries:
            if entry.is_separator and entry.deploy_path:
                paths[entry.name] = entry.deploy_path
        self._game_panel.set_separator_deploy_paths(paths)

    def _sync_keep_file_name_mods(self) -> None:
        """Sammelt die Mods, die von der Nummerierung ausgenommen sind."""
        namen = {
            entry.name for entry in self._current_mod_entries
            if not entry.is_separator and entry.keep_file_names
        }
        self._game_panel.set_keep_file_name_mods(namen)

    def _order_hint_key(self) -> str:
        kurz = getattr(self._current_plugin, "GameShortName", "") or "?"
        return f"ModList/order_hint_hidden/{kurz}"

    def _hide_order_hint(self) -> None:
        """Weggeklickt bleibt weggeklickt -- pro Spiel."""
        self._settings().setValue(self._order_hint_key(), True)
        self._order_hint.setVisible(False)

    def _update_order_hint(self) -> None:
        """Zeigt den Hinweis nur, wo die Reihenfolge wirklich nicht ankommt."""
        hinweis = getattr(self, "_order_hint", None)
        if hinweis is None:
            return
        from anvil.core.load_order_scope import scope_for, scope_saetze

        scope = scope_for(self._current_plugin)
        if scope.archive_folgen_der_liste:
            hinweis.setVisible(False)
            return
        if self._settings().value(self._order_hint_key(), False, type=bool):
            hinweis.setVisible(False)
            return
        # Kein eigener Stil: das Zeichen macht die Zeile in allen neun
        # Themes als Hinweis erkennbar, ohne dass Farben geraten werden.
        self._order_hint_label.setText("ℹ  " + " ".join(scope_saetze(scope)))
        hinweis.setVisible(True)

    def _game_numbers_archives(self) -> bool:
        """True, wenn das aktive Spiel die Archive durchnummeriert.

        Muss dieselbe Bedingung sein wie im Deployer -- sonst zeigt das
        Menue etwas anderes an, als tatsaechlich passiert.
        """
        plugin = self._current_plugin
        if plugin is None:
            return False
        return bool(
            getattr(plugin, "GamePakLoadOrderDirs", [])
            or getattr(plugin, "GamePakLoadOrderPrefix", False)
        )

    def _toggle_keep_file_names(self, mod_names, an: bool) -> None:
        """Nimmt Mods von der Durchnummerierung aus -- oder zurueck."""
        if isinstance(mod_names, str):
            mod_names = [mod_names]
        namen = [n for n in (mod_names or []) if n]
        if not namen or not self._current_instance_path:
            return
        from anvil.core.mod_metadata import read_meta_ini, write_meta_ini

        # Nicht ".mods" annehmen -- der Ordner kann pro Instanz verlegt sein.
        mods_dir = _active_instance_paths(self).mods
        geaendert: list[str] = []
        for mod_name in namen:
            mod_dir = mods_dir / mod_name
            if not mod_dir.is_dir():
                self._log_panel.add_log(
                    "warning", tr("log.keep_file_names_failed", name=mod_name),
                )
                continue
            write_meta_ini(mod_dir, {"keep_file_names": "1" if an else "0"})
            # write_meta_ini meldet Schreibfehler nur auf stderr. Ohne
            # Nachlesen wuerde das Log Erfolg behaupten, obwohl der
            # Ordner schreibgeschuetzt ist.
            gelesen = str(
                read_meta_ini(mod_dir).get("keep_file_names", ""),
            ).strip().lower() in ("1", "true", "yes")
            if gelesen != an:
                self._log_panel.add_log(
                    "warning", tr("log.keep_file_names_failed", name=mod_name),
                )
                continue
            geaendert.append(mod_name)

        if not geaendert:
            return
        self._reload_mod_list()
        # _reload_mod_list liest die Eintraege neu ein, gibt sie aber
        # nicht an den Deployer weiter -- das macht sonst nur
        # _apply_instance.
        self._sync_keep_file_name_mods()
        schluessel = ("log.keep_file_names_on" if an
                      else "log.keep_file_names_off")
        for mod_name in geaendert:
            self._log_panel.add_log("info", tr(schluessel, name=mod_name))

    # ── Mod list persistence ─────────────────────────────────────────

    def _write_current_modlist(self) -> None:
        """Write the profile's mod order and active state.

        - ``<Profil>/modlist.txt`` holds the load order of this profile
        - ``<Profil>/active_mods.json`` holds the enabled mod names
        """
        if self._current_profile_path is None or self._current_instance_path is None:
            return
        if not self._current_profile_path.is_dir():
            return      # Platte abgezogen: nichts unter dem Mountpunkt anlegen

        # Fremde Eintraege liegen ausserhalb von .mods/ und werden ueber
        # ihren Dateinamen geschaltet. Kaemen sie hier mit hinein, wuerde
        # Anvil Mods verwalten wollen, die es gar nicht besitzt.
        eigene = [e for e in self._current_mod_entries if not e.is_foreign]

        # 1. Reihenfolge des Profils (alle Mod-Namen)
        _write_order(self, [e.name for e in eigene])

        # 2. Write active mods to current profile. Was aus Default geteilt
        # ist, bleibt an -- ausschalten nimmt es vorher aus dem Profil heraus.
        erzwungen = getattr(self, "_shared_forced", set())
        # Bei getrennten Profilen: was einem anderen Profil gehoert, ist aus
        verboten = getattr(self, "_owner_forbidden", set())
        for e in eigene:
            if e.name in erzwungen:
                e.enabled = True
            elif e.name in verboten:
                e.enabled = False
        _main(self, "_bl_force_off", eigene)
        active_mods = {e.name for e in eigene if e.enabled}
        write_active_mods(self._current_profile_path, active_mods)
        # Übersetzungen folgen ihrer Haupt-Mod
        self._translations_follow_here()
        # Die Liste des Körpers merkt sich ihr An/Aus
        _main(self, "_bl_remember")
        # Profil „Kleiderschrank“: unter einen anderen Trenner gezogen = anderes Fach
        _main(self, "_wp_after_write")
        _main(self, "_phone_offer_later")

    def _on_mod_toggled(self, row: int, enabled: bool) -> None:
        """A mod checkbox was toggled — update entries and persist."""
        model = self._mod_list_view.source_model()
        if not (0 <= row < len(model._rows)):
            return
        if _main(self, '_main_view_blocked', default=False):
            self._reload_mod_list()
            return
        row_data = model._rows[row]

        # ── BG3-Weiche: Toggle + Installer-State updaten ──
        if self._bg3_installer is not None:
            uuid = row_data.folder_name  # folder_name = UUID bei BG3
            if not uuid or row_data.is_separator:
                return
            # Nur .pak-Mods: modsettings.lsx aktualisieren
            if not row_data.is_data_override and not row_data.is_framework:
                if enabled:
                    self._bg3_installer.activate_mod(uuid)
                else:
                    self._bg3_installer.deactivate_mod(uuid)
            for entry in self._current_mod_entries:
                if entry.name == uuid:
                    entry.enabled = enabled
                    break
            self._update_active_count()
            # Recompute conflicts (enabled state changed → conflicts may differ)
            conflict_data = self._compute_conflict_data()
            for mod_row in model._rows:
                mod_row.conflicts = conflict_data.get(mod_row.folder_name, "")
            model.dataChanged.emit(
                model.index(0, 0),
                model.index(model.rowCount() - 1, model.columnCount() - 1),
            )
            return

        # ── Fremde Mods: nicht speichern, sondern umbenennen ──
        if getattr(row_data, "is_foreign", False):
            self._toggle_foreign_mod(row_data, enabled)
            return

        # ── Standard path ──
        # Aus Default Geteiltes: aus nimmt es nur aus diesem Profil heraus
        if self._toggle_shared_row(row):
            return
        # Körper einer anderen Familie lässt sich im Profil nicht anschalten
        if enabled and self._body_family_blocked([row_data.folder_name], only_on=True):
            row_data.enabled = False
            model.dataChanged.emit(model.index(row, 0), model.index(row, model.columnCount() - 1))
            self._body_family_toast([row_data.folder_name], only_on=True)
            return
        # Sichtbare Übersetzung ohne ihre Haupt-Mod oder Mod eines anderen Körpers: nicht an
        if enabled and (self._translation_needs_main(row_data.folder_name)
                        or _main(self, "_bl_refused", [row_data.folder_name], default=[])):
            row_data.enabled = False
            model.dataChanged.emit(model.index(row, 0), model.index(row, model.columnCount() - 1))
            return
        # Find matching entry by unique folder name
        for entry in self._current_mod_entries:
            if entry.name == row_data.folder_name:
                entry.enabled = enabled
                break

        self._write_current_modlist()
        self._after_own_toggle([row_data.folder_name], enabled)
        self._update_active_count()
        self._schedule_redeploy()
        # ── Konflikte neu berechnen ──
        conflict_data = self._compute_conflict_data()
        for mod_row in model._rows:
            folder = mod_row.folder_name
            mod_row.conflicts = conflict_data.get(folder, "")
        model.dataChanged.emit(
            model.index(0, 0),
            model.index(model.rowCount() - 1, model.columnCount() - 1),
        )

    def _on_mods_reordered(self) -> None:
        """Mods were reordered via drag & drop — sync entries and persist."""
        model = self._mod_list_view.source_model()
        if _main(self, '_main_view_blocked', default=False):
            self._reload_mod_list()
            return

        # ── BG3-Weiche: Reihenfolge über Installer speichern ──
        if self._bg3_installer is not None:
            # Only include ACTIVE mod UUIDs — inactive mods must stay out
            # of mod_order, otherwise their .pak in .disabled/ causes BG3
            # to reset modsettings.lsx (can't find referenced paks).
            bg3_active_uuids = {
                m["uuid"].lower()
                for m in (self._bg3_installer.get_mod_list().get("mods", []))
                if m.get("enabled", False)
            }
            uuid_order = [
                r.folder_name for r in model._rows
                if not r.is_separator and r.folder_name
                and r.folder_name.lower() in bg3_active_uuids
            ]
            self._bg3_installer.reorder_mods(uuid_order)
            # Save separator positions
            self._bg3_save_separators(model)
            # Rebuild _current_mod_entries in new order (needed for correct
            # conflict winners — ConflictScanner uses list order as priority)
            new_entries = []
            for row_data in model._rows:
                for entry in self._current_mod_entries:
                    if entry.name == row_data.folder_name and entry not in new_entries:
                        entry.priority = len(new_entries)
                        new_entries.append(entry)
                        break
            self._current_mod_entries = new_entries
            # Recompute conflicts (priority changed → winner may differ)
            conflict_data = self._compute_conflict_data()
            for row_data in model._rows:
                row_data.conflicts = conflict_data.get(row_data.folder_name, "")
            model.dataChanged.emit(
                model.index(0, 0),
                model.index(model.rowCount() - 1, model.columnCount() - 1),
            )
            return

        # ── Standard path ──
        # Clear stale conflict highlights (row indices changed)
        model.set_conflict_highlight(set(), set())
        # Rebuild visible entries from the model's new order
        koepfe = list(getattr(self, "_bl_heads", None) or [])
        new_entries = []
        for i in range(model.rowCount()):
            row_data = model._rows[i]
            # Find matching entry by unique folder name
            for entry in koepfe + self._current_mod_entries if koepfe else self._current_mod_entries:
                if entry.name == row_data.folder_name and entry not in new_entries:
                    entry.priority = i
                    new_entries.append(entry)
                    break
        # Der Filter liest die Eintraege ueber die Quellzeile -- sie muessen
        # der neuen Reihenfolge folgen.
        self._mod_list_view._proxy_model.set_mod_entries(new_entries)
        # Alles retten, was nicht in der Liste steht -- gesperrte Frameworks
        # und Presets. Wuerde es hier wegfallen, verschwaende es beim
        # naechsten Schreiben auch aus der modlist.txt und damit aus dem Spiel.
        # Anhaengen reicht nicht: ein Preset wuerde unter den letzten Trenner
        # rutschen. Es muss an seinen alten Platz zurueck.
        gerettet = {id(e) for e in new_entries}
        versteckt = {e.name for e in self._current_mod_entries
                     if id(e) not in gerettet}
        gezogen = getattr(model, "_last_moved", None)
        model._last_moved = None
        vorher = [e.name for e in self._current_mod_entries]
        bewegt = self._bl_whole_groups(gezogen or []) if koepfe else None
        if koepfe:
            # Körper-Bereich oben: eigene Reihenfolge, Platz in Default bleibt
            if not self._bl_reordered(model._rows, gezogen or []):
                self._refresh_shared_view()
                return
            weg = {e.name for e in koepfe} | set(self._bl_zone)
            new_entries = [e for e in new_entries if e.name not in weg]
            versteckt |= set(self._bl_zone)
            gezogen = [n for n in gezogen or [] if n not in weg]
        neu_sichtbar = [e.name for e in new_entries]
        if koepfe and not gezogen:
            reihenfolge = vorher        # nur im Körper-Bereich umsortiert
        elif self._separation_on():
            # Getrennte Profile: hier fehlen die Mods der anderen Profile
            # mitten in der Liste. Bewegt wird nur, was gezogen wurde --
            # haengten sie an einem Nachbarn, zoegen sie mit ihm um.
            # Die anderen Profile haben ihre eigene Reihenfolge -- ein Zug
            # hier aendert an ihnen nichts, ausser an geteilten Mods
            # (_follow_shared_order weiter unten).
            reihenfolge = apply_visible_move(
                vorher, [n for n in vorher if n not in versteckt],
                neu_sichtbar, gezogen, self._together_fn())
        else:
            reihenfolge = merge_hidden_order(neu_sichtbar, vorher, versteckt)
        # Übersetzungen (unsichtbar) bleiben direkt über ihrem Original
        oben_halten = getattr(self, "_translations_keep_above", None)
        if oben_halten is not None:
            reihenfolge = oben_halten(reihenfolge)
        # Nach Namen gruppiert, damit zwei gleichnamige Eintraege nicht
        # zu einem verschmelzen -- fruehe Rettung war objektweise.
        nach_name: dict[str, list] = {}
        for e in self._current_mod_entries:
            nach_name.setdefault(e.name, []).append(e)
        sortiert = []
        for n in reihenfolge:
            gruppe = nach_name.get(n)
            if gruppe:
                sortiert.append(gruppe.pop(0))
        self._current_mod_entries = sortiert
        for platz, eintrag in enumerate(self._current_mod_entries):
            eintrag.priority = platz
        self._write_current_modlist()
        self._update_active_count()
        # Recompute conflict icons (priorities changed → winner may differ)
        conflict_data = self._compute_conflict_data()
        for row_data in model._rows:
            folder = row_data.folder_name
            row_data.conflicts = conflict_data.get(folder, "")
        model.dataChanged.emit(
            model.index(0, 0),
            model.index(model.rowCount() - 1, model.columnCount() - 1),
        )
        # Check group consistency after DnD
        self._check_group_consistency_after_reorder(model, bewegt)
        self._mod_list_view._tree._apply_separator_filter()
        # Gekoppelte Profile haben dieselbe Reihenfolge -- egal, wo geschoben
        # wurde. Vor dem Abgleich, sonst zoege der den Zug hier zurueck.
        self._follow_shared_order(gezogen or [])
        # Auch andere und gekoppelte Profile: Übersetzung über ihr Original
        fix = getattr(self, "_translations_fix_profiles", None)
        if fix is not None:
            fix()
        # In Default kann eine Mod in einen geteilten Trenner gezogen worden
        # sein -- dann ist sie jetzt in dessen Profilen an. Bei Trennung kann
        # ein Trenner leer geworden sein, der hier nicht mehr zu sehen ist.
        if self._sync_shared_mods() or self._separation_on():
            self._refresh_shared_view()
        self._schedule_redeploy()

    def _check_group_consistency_after_reorder(self, model, moved: set[str] | None = None) -> None:
        """After DnD, check if any group members were moved out of their group.

        If a single member is no longer contiguous with its group, remove it.
        If a member crossed a separator boundary, remove it from the group.
        *moved*: nur Gruppen prüfen, aus denen etwas gezogen wurde (mit
        Körper-Listen kann eine Gruppe auf zwei Bereiche verteilt sein).
        """
        changed = False
        for gname in list(self._group_manager.all_groups().keys()):
            members = self._group_manager.get_members(gname)
            if not members or (moved is not None and moved.isdisjoint(members)):
                continue

            # Find rows for each member
            member_rows: dict[str, int] = {}
            for i, r in enumerate(model._rows):
                if r.folder_name in members:
                    member_rows[r.folder_name] = i

            # Find separator for each member
            member_seps: dict[str, str] = {}
            for folder_name, row_idx in member_rows.items():
                sep = ""
                for j in range(row_idx, -1, -1):
                    if j < len(model._rows) and (model._rows[j].is_separator
                                                 or model._rows[j].is_subseparator):
                        sep = model._rows[j].folder_name
                        break
                member_seps[folder_name] = sep

            # All members must be in the same separator
            seps = set(member_seps.values())
            if len(seps) > 1:
                from collections import Counter
                sep_counts = Counter(member_seps.values())
                main_sep = sep_counts.most_common(1)[0][0]
                for folder_name, sep in member_seps.items():
                    if sep != main_sep:
                        self._group_manager.remove_member(folder_name)
                        changed = True

            # Check contiguity
            rows_list = sorted(member_rows.values())
            if len(rows_list) >= 2:
                expected_span = rows_list[-1] - rows_list[0] + 1
                if expected_span != len(rows_list):
                    blocks: list[list[int]] = []
                    current_block = [rows_list[0]]
                    for ri in range(1, len(rows_list)):
                        if rows_list[ri] == current_block[-1] + 1:
                            current_block.append(rows_list[ri])
                        else:
                            blocks.append(current_block)
                            current_block = [rows_list[ri]]
                    blocks.append(current_block)

                    largest = max(blocks, key=len)
                    largest_set = set(largest)

                    row_to_folder = {v: k for k, v in member_rows.items()}
                    for row_idx in rows_list:
                        if row_idx not in largest_set:
                            folder = row_to_folder.get(row_idx, "")
                            if folder:
                                self._group_manager.remove_member(folder)
                                changed = True

        if changed:
            conflict_data = self._compute_conflict_data()
            for i, r in enumerate(model._rows):
                gname = self._group_manager.get_group_for_mod(r.folder_name)
                r.group_name = gname
                r.is_group_head = bool(gname and self._group_manager.is_group_head(r.folder_name))
            model.dataChanged.emit(
                model.index(0, 0),
                model.index(model.rowCount() - 1, model.columnCount() - 1),
            )

    def _update_active_count(self) -> None:
        """Update the active mod counter in the profile bar."""
        # Bei getrennten Profilen zaehlen die Mods der anderen nicht mit
        fremd = getattr(self, "_owner_hidden", set()) | _main(self, "_wi_hidden_now", default=set())
        if _main(self, "_bl_here", default=False):
            fremd |= self._bl_not_counted(self._current_profile_path.name)
        mods = [e for e in self._current_mod_entries
                if not e.is_separator and not getattr(e, "is_subseparator", False) and e.name not in fremd]
        active = sum(1 for e in mods if e.enabled)
        self._profile_bar.update_active_count(active, len(mods))
        bar_value = getattr(self._toolbar, "active_label", None)
        if _main(self, "_bl_view_on", default=False):       # oben steht, was zu sehen ist
            mods = [e for e in self._current_mod_entries if e.name in set(self._bl_zone)]
            active = sum(1 for e in mods if e.enabled)
        if bar_value is not None:
            bar_value.setText(f"{active} / {len(mods)}")

    # ── Auto-redeploy helpers ────────────────────────────────────────

    def _schedule_redeploy(self) -> None:
        """Schedule the debounced cleanup after a mod list change (500ms)."""
        if not self._current_instance_path:
            return
        _main(self, '_main_rebuild')
        self.statusBar().showMessage(tr("status.pending_launch"), 3000)
        self._redeploy_timer.start()

    def _do_redeploy(self) -> bool:
        """Clean up any leftover deployment.

        Mods go into the game directory on game start, so nothing is
        deployed here — this only removes what an earlier run left
        behind.  The exception is keep-deployed: there the game directory
        has to follow every change right away, because the user may never
        launch through Anvil again.
        """
        self._redeploy_timer.stop()
        if not self._current_instance_path:
            return False
        # BG3: kein Symlink-Deploy — Auto-Deploy läuft über den Installer
        if self._bg3_installer is not None:
            return True
        keep = self.keeps_mods_deployed()
        if not keep and not self._game_panel.has_deployment():
            return True
        if self._game_running or self._game_panel.is_game_running():
            print("[PURGE] game may still be running — leftover kept",
                  flush=True)
            return True
        print("[PURGE] Cleaning up leftover deployment", flush=True)
        _main(self, '_main_rebuild')
        purge_result = self._game_panel.silent_purge()
        if keep and self._default_uncoupled():
            # Sonst laedt ein Start ueber Steam die ganze Sammlung
            print("[PURGE] Default is the collection — nothing put out",
                  flush=True)
        elif keep and (purge_result is None
                       or getattr(purge_result, "success", False)):
            print("[PURGE] keep-deployed is on — putting the mods back out",
                  flush=True)
            deploy_result = self._game_panel.silent_deploy()
            if deploy_result is not None and not getattr(
                    deploy_result, "success", False):
                errors = getattr(deploy_result, "errors", [])
                QMessageBox.warning(
                    self,
                    tr("error.deploy_failed_title"),
                    tr("error.deploy_failed_message",
                       details="\n".join(str(e) for e in errors[:5])),
                )
                return False
        if purge_result is not None and not getattr(purge_result, "success", False):
            errors = getattr(purge_result, "errors", [])
            details = "\n".join(str(error) for error in errors[:5])
            QMessageBox.warning(
                self,
                tr("error.deploy_failed_title"),
                tr("error.deploy_failed_message", details=details),
            )
            return False
        return True

    def _on_filter_changed(self) -> None:
        """Mod search or FilterPanel chip changed — update proxy filter."""
        text = self._search_list_text()
        # BG3 nutzt jetzt das normale ModListView — kein Sonderpfad nötig
        proxy = self._mod_list_view._proxy_model
        tree = self._mod_list_view._tree
        zeilen = proxy.rowCount()
        weiter = getattr(self, "_filter_loosened", False)     # schon beim Löschen
        alt, neu = proxy._filter_text, text.lower()
        neue_suche = scroll_anchor.is_new_search(alt, neu)
        if neue_suche and (not alt or alt not in neu):
            tree.toggled_separator = ""
            self._filter_preselected = scroll_anchor.selected_name(tree)
        self._filter_anchor = scroll_anchor.pick(
            tree, getattr(self, "_filter_anchor", None), weiter,
            getattr(self, "_filter_preselected", "") if alt else "")
        proxy.set_translations(self._search_translation_names())
        proxy.set_known_names(self._search_known_names())
        self._search_apply_updates()
        proxy.set_filter_state(
            neu,
            self._filter_panel.active_property_ids(),
            self._filter_panel.active_category_ids(),
            self._filter_panel.active_nexus_category_ids(),
        )
        self._search_update_hint()
        if neue_suche:
            self._filter_loosened = False
            scroll_anchor.show_best(tree)
            return
        # Text gekürzt zählt immer: es können dabei auch weniger Zeilen werden, weil
        # zugeklappte Trenner ihre Mods ohne Suche wieder verstecken
        self._filter_loosened = neu != alt or proxy.rowCount() > zeilen or (
            weiter and proxy.rowCount() == zeilen)
        if self._filter_loosened:
            scroll_anchor.restore(tree, self._filter_anchor)
        if not neu:
            self._filter_loosened = False      # Suche zu Ende: ab jetzt gilt, was zu sehen ist
