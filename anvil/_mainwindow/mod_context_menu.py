"""Hauptfenster: Doppelklick und Kontextmenü der Mod-Liste."""

from __future__ import annotations

from PySide6.QtWidgets import QMenu
from PySide6.QtCore import Qt
from anvil.core.ui_helpers import _center_on_parent
from anvil.dialogs import ModDetailDialog
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths, _main
from anvil._mainwindow.body_lists import is_head
from anvil._mainwindow.marker_menu import add_marker_menu
from anvil._mainwindow.move_menu import _menu_text, add_move_entries


class _ModContextMenuMixin:
    # ── Other slots ───────────────────────────────────────────────────

    def _on_mod_double_click(self, index=None):
        view = self._mod_list_view
        # Ordnername statt Anzeigename -- Pfad und Eintrag haengen am Ordner.
        # BG3 bleibt beim Anzeigenamen, dort ist der Ordnername eine UUID.
        by_folder = self._bg3_installer is None
        # Index aus dem doubleClicked Signal verwenden (falls vorhanden)
        if index is not None and index.isValid():
            mod_name = (view.get_folder_name_from_index(index) if by_folder
                        else view.get_mod_name_from_index(index))
        else:
            mod_name = (view.get_current_folder_name() if by_folder
                        else view.get_current_mod_name())
        if not mod_name or is_head(mod_name):
            return

        # Sichtbare Mod-Reihenfolge aus dem Proxy-Model (ohne Separatoren)
        mod_names = (view.get_visible_mod_folder_names() if by_folder
                     else view.get_visible_mod_names())
        select_mod = (view.select_mod_by_folder_name if by_folder
                      else view.select_mod_by_name)

        while mod_name:
            dlg = ModDetailDialog(self, **self._mod_detail_args(mod_name),
                                  **_main(self, "_mod_window_args", mod_name, default={}))
            _main(self, "_mod_window_connect", dlg, mod_name)
            _center_on_parent(dlg)
            result = dlg.exec()

            if result == ModDetailDialog.RESULT_PREV:
                idx = mod_names.index(mod_name) if mod_name in mod_names else -1
                if idx > 0:
                    mod_name = mod_names[idx - 1]
                else:
                    mod_name = mod_names[-1]  # wrap around
                select_mod(mod_name)
            elif result == ModDetailDialog.RESULT_NEXT:
                idx = mod_names.index(mod_name) if mod_name in mod_names else -1
                if idx < len(mod_names) - 1:
                    mod_name = mod_names[idx + 1]
                else:
                    mod_name = mod_names[0]  # wrap around
                select_mod(mod_name)
            else:
                break  # Schliessen

    def _mod_detail_args(self, mod_name: str) -> dict:
        """Alles, was Mod-Detail-Dialog und Mod-Details-Kasten brauchen."""
        mod_path = str(_active_instance_paths(self).mods / mod_name)
        all_mods = self._conflict_mod_list()
        mod_entry = next(
            (e for e in self._current_mod_entries if e.name == mod_name),
            None
        )
        # Fuer den Voraussetzungs-Tab: welche Nexus-Mods liegen schon hier?
        # Aus den Eintraegen statt aus den meta.ini-Dateien -- die
        # Nummer steht dort bereits.
        nexus_ids = {
            e.nexus_id: e.name
            for e in self._current_mod_entries
            if getattr(e, "nexus_id", 0) > 0
        }
        # Frameworks stehen nicht in der Mod-Liste, sondern in ihrer eigenen Ablage
        if self._current_plugin is not None:
            for fw, da in self._current_plugin.get_installed_frameworks():
                if da and fw.nexus_id > 0:
                    nexus_ids.setdefault(fw.nexus_id, fw.name)
        cache = (
            self._current_instance_path / "nexus_requirements.json"
            if self._current_instance_path else None
        )
        return dict(
            mod_name=mod_name, mod_path=mod_path,
            all_mods=all_mods, game_plugin=self._current_plugin,
            category_manager=self._category_manager,
            mod_entry=mod_entry,
            installed_nexus_ids=nexus_ids,
            requirements_cache=cache,
            # Ohne den Index liest der Dialog bei jedem Oeffnen alle
            # Mod-Ordner neu von der Platte.
            mod_index=self._mod_index,
            archive_hashes=self._archive_hashes(all_mods),
        )

    # ── Mod list context menu ──────────────────────────────────────

    def _on_mod_context_menu(self, global_pos) -> None:
        """Build and show the mod list context menu."""
        if not self._current_instance_path:
            return
        if self._storage_blocked_notice():
            return
        if getattr(self, "_main_view", False):
            return      # Haupt-Profil: nur ansehen

        selected_rows = self._mod_list_view.get_selected_source_rows()
        if _main(self, "_bl_head_clicked", selected_rows, global_pos, default=False):
            return
        selected_rows = _main(self, "_bl_without_heads", selected_rows, default=selected_rows)
        has_selection = len(selected_rows) > 0
        single = len(selected_rows) == 1

        menu = QMenu(self)

        # Spiel läuft, das Glas wurde weggeklickt: wieder drüberlegen
        act_relock = None
        if self._can_relock_game():
            act_relock = menu.addAction(tr("context.relock"))
            menu.addSeparator()

        # Vorlage: Mod-Name als Kopfzeile (bei Einzelauswahl)
        if single:
            _hdr_name = self._mod_list_view.get_current_mod_name()
            if _hdr_name:
                _hdr = menu.addAction(_menu_text(_hdr_name))
                _hdr.setEnabled(False)
                menu.addSeparator()

        # ── Alle Mods (Submenu) ────────────────────────────────────
        all_mods_menu = menu.addMenu(tr("context.all_mods"))
        act_install_mod = all_mods_menu.addAction(tr("context.install_mod"))
        act_create_empty = all_mods_menu.addAction(tr("context.create_empty_mod"))
        act_create_sep = all_mods_menu.addAction(tr("context.create_separator"))
        act_create_subsep = None
        if self._bg3_installer is None:
            act_create_subsep = all_mods_menu.addAction(tr("context.create_subseparator"))
        all_mods_menu.addSeparator()
        act_collapse_all = all_mods_menu.addAction(tr("context.collapse_all"))
        act_expand_all = all_mods_menu.addAction(tr("context.expand_all"))
        all_mods_menu.addSeparator()
        act_enable_all = all_mods_menu.addAction(tr("context.enable_all"))
        act_disable_all = all_mods_menu.addAction(tr("context.disable_all"))
        act_reload = all_mods_menu.addAction(tr("context.reload"))
        act_export_csv = all_mods_menu.addAction(tr("context.export_csv"))

        # ── Kategorien (Submenus) ─────────────────────────────────
        andere_kat_menu = menu.addMenu(tr("context.other_categories"))
        primaere_kat_menu = menu.addMenu(tr("label.primary_category"))
        # Kein eigenes Stylesheet - das globale Theme greift

        _cat_buttons = []  # keep refs: (cat_id, QPushButton)

        _ctx_entry = self._entry_for_row(selected_rows[0]) if single else None
        if single and _ctx_entry:
            entry = _ctx_entry
            row = selected_rows[0]
            assigned_ids = set(entry.category_ids)

            from PySide6.QtWidgets import QWidgetAction, QPushButton

            def _cat_btn_style(assigned: bool) -> str:
                from anvil.styles.dark_theme import theme_color
                color = theme_color("accent") if assigned else theme_color("txt")
                hover = theme_color("hov")
                weight = "font-weight: bold;" if assigned else ""
                return f"""
                    QPushButton {{
                        color: {color};
                        {weight}
                        text-align: left;
                        padding: 6px 12px;
                        border: none;
                        background: transparent;
                    }}
                    QPushButton:hover {{ background: {hover}; }}
                """

            # "Andere Kategorien" — toggle buttons (Menü bleibt offen)
            for cat in self._category_manager.all_categories():
                cat_id = cat["id"]
                is_assigned = cat_id in assigned_ids
                prefix = "●  " if is_assigned else "    "

                btn = QPushButton(_menu_text(f"{prefix}{cat['name']}"))
                btn.setFlat(True)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                # Styling: türkis wenn zugewiesen
                btn.setStyleSheet(_cat_btn_style(is_assigned))

                # Click-Handler: Toggle und UI aktualisieren
                def make_toggle_handler(cid, button, cats_menu, prim_menu):
                    def handler():
                        self._toggle_category(row, cid)
                        entry = self._entry_for_row(row)
                        # UI aktualisieren ohne Menü zu schließen
                        new_assigned = cid in entry.category_ids
                        new_prefix = "●  " if new_assigned else "    "
                        cat_name = self._category_manager.get_name(cid)
                        button.setText(_menu_text(f"{new_prefix}{cat_name}"))
                        button.setStyleSheet(_cat_btn_style(new_assigned))
                        if new_assigned:
                            # Erste Kategorie zugewiesen → automatisch als Primary
                            if len(entry.category_ids) == 1:
                                self._set_primary_category(row, cid)
                        else:
                            # Letzte Kategorie entfernt → Primary auf 0
                            if not entry.category_ids:
                                self._set_primary_category(row, 0)
                            # Entfernte Kategorie war Primary → neue Primary setzen
                            elif entry.primary_category == cid or entry.primary_category not in entry.category_ids:
                                self._set_primary_category(row, entry.category_ids[0])

                        # "Primäre Kategorie" Menü NEU befüllen (mit gelbem Stern-Icon)
                        from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
                        prim_menu.clear()
                        if entry.category_ids:
                            prim_menu.setEnabled(True)
                            # Gelbes Stern-Icon erstellen
                            px = QPixmap(16, 16)
                            px.fill(Qt.GlobalColor.transparent)
                            p = QPainter(px)
                            p.setRenderHint(QPainter.RenderHint.Antialiasing)
                            f = QFont()
                            f.setPixelSize(16)
                            p.setFont(f)
                            p.setPen(QColor('#FFD700'))
                            p.drawText(0, 0, 16, 16, Qt.AlignmentFlag.AlignCenter, '★')
                            p.end()
                            s_icon = QIcon(px)

                            for cat_id_p in entry.category_ids:
                                name_p = self._category_manager.get_name(cat_id_p)
                                if not name_p:
                                    continue
                                is_prim = cat_id_p == entry.primary_category
                                if is_prim:
                                    act_p = prim_menu.addAction(s_icon, _menu_text(name_p))
                                else:
                                    act_p = prim_menu.addAction(_menu_text(f"    {name_p}"))
                                act_p.setData(cat_id_p)
                        else:
                            prim_menu.setEnabled(False)
                    return handler

                btn.clicked.connect(make_toggle_handler(cat_id, btn, andere_kat_menu, primaere_kat_menu))

                wa = QWidgetAction(andere_kat_menu)
                wa.setDefaultWidget(btn)
                andere_kat_menu.addAction(wa)
                _cat_buttons.append((cat_id, btn))

            # "Primäre Kategorie" — QActions mit gelbem Stern-Icon
            from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont

            def create_star_icon(size=16):
                """Erstellt ein gelbes Stern-Icon."""
                pixmap = QPixmap(size, size)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                font = QFont()
                font.setPixelSize(size)
                painter.setFont(font)
                painter.setPen(QColor('#FFD700'))  # Gold
                painter.drawText(0, 0, size, size, Qt.AlignmentFlag.AlignCenter, '★')
                painter.end()
                return QIcon(pixmap)

            star_icon = create_star_icon()

            if assigned_ids:
                for cat_id in entry.category_ids:
                    name = self._category_manager.get_name(cat_id)
                    if not name:
                        continue
                    is_primary = cat_id == entry.primary_category
                    if is_primary:
                        act = primaere_kat_menu.addAction(star_icon, _menu_text(name))
                    else:
                        act = primaere_kat_menu.addAction(_menu_text(f"    {name}"))
                    act.setData(cat_id)
            else:
                primaere_kat_menu.setEnabled(False)
        else:
            andere_kat_menu.setEnabled(False)
            primaere_kat_menu.setEnabled(False)

        # ── Eigene Eigenschaften (Submenu, nur wenn welche angelegt) ──
        _all_props = self._property_manager.all_properties()
        if _all_props:
            props_menu = menu.addMenu(tr("context.properties"))
            if single and _ctx_entry:
                _assigned_props = set(_ctx_entry.property_ids)
                for prop in _all_props:
                    act_p = props_menu.addAction(_menu_text(prop["name"]))
                    act_p.setCheckable(True)
                    act_p.setChecked(prop["id"] in _assigned_props)
                    act_p.triggered.connect(
                        lambda checked, pid=prop["id"], r=selected_rows[0]:
                        self._toggle_property(r, pid))
            else:
                props_menu.setEnabled(False)
        # Eigene Markierung (Symbol in der Spalte „Markierungen“)
        if has_selection:
            add_marker_menu(self, menu, selected_rows)
        menu.addSeparator()

        # ── Aktivieren ────────────────────────────────────────────
        act_enable = menu.addAction(tr("context.enable_selected"))
        act_enable.setEnabled(has_selection)
        act_disable = menu.addAction(tr("context.disable_selected"))
        act_disable.setEnabled(has_selection)
        # Rechtsklick auf Trenner: nur dessen Mods schalten
        act_enable_sep = act_disable_sep = None
        _src = self._mod_list_view.source_model()._rows
        if any(0 <= r < len(_src) and (_src[r].is_separator or _src[r].is_subseparator)
               for r in selected_rows):
            act_enable_sep = menu.addAction(tr("context.enable_in_separator"))
            act_disable_sep = menu.addAction(tr("context.disable_in_separator"))
        # Nur im Profil Default: dort wird fuer die anderen Profile geschaltet
        act_share = None
        if has_selection and self._can_share(selected_rows):
            act_share = menu.addAction(tr("context.share_to_profiles"))
        # Cyberpunk: dieselbe Mod auch in anderen Profilen, mit eigener Prioritaet
        act_also = None
        if has_selection and self._multi_profile_entries(selected_rows):
            act_also = menu.addAction(tr("context.also_in_profiles"))
        # Profile getrennt: Mods in ein anderes Profil geben
        wandert = self._move_entries(selected_rows) if has_selection else []
        act_move, move_klick = add_move_entries(
            self, menu, wandert, self._move_targets() if wandert else [])

        menu.addSeparator()

        # ── Gruppen ───────────────────────────────────────────────
        act_create_group = None
        act_dissolve_group = None
        act_rename_group = None
        act_add_to_group = None
        act_remove_from_group = None
        act_group_color = None
        _selected_group_name = ""

        # Check if any selected row is a separator
        model = self._mod_list_view.source_model()
        has_separator_in_selection = any(
            0 <= r < len(model._rows)
            and (model._rows[r].is_separator or model._rows[r].is_subseparator)
            for r in selected_rows
        )

        if has_selection and not has_separator_in_selection:
            if len(selected_rows) >= 2:
                act_create_group = menu.addAction(tr("context.create_group"))

            if single:
                row = selected_rows[0]
                if 0 <= row < len(model._rows):
                    row_data = model._rows[row]
                    if row_data.group_name:
                        _selected_group_name = row_data.group_name
                        if row_data.is_group_head:
                            act_dissolve_group = menu.addAction(tr("context.dissolve_group"))
                            act_rename_group = menu.addAction(tr("context.rename_group"))
                            act_group_color = menu.addAction(tr("context.group_color"))
                        else:
                            act_remove_from_group = menu.addAction(tr("context.remove_from_group"))
                    else:
                        group_names = self._group_manager.group_names()
                        if group_names:
                            add_group_menu = menu.addMenu(tr("context.add_to_group"))
                            for gn in group_names:
                                act_g = add_group_menu.addAction(_menu_text(gn))
                                act_g.setData(gn)
                            act_add_to_group = add_group_menu
            elif len(selected_rows) >= 2:
                has_grouped = any(
                    0 <= r < len(model._rows) and model._rows[r].group_name
                    for r in selected_rows
                )
                if has_grouped:
                    act_remove_from_group = menu.addAction(tr("context.remove_from_group"))

        menu.addSeparator()

        # ── Mod-Aktionen ──────────────────────────────────────────
        move_to_sep_menu = menu.addMenu(tr("context.move_to_separator"))
        separators = [s for s in self._mod_list_view.source_model().get_all_separators()
                      if not is_head(s[1])]
        sort_locked = not self._mod_list_view.is_priority_order()
        if separators and has_selection and not sort_locked:
            from anvil.core.subseparators import number_duplicates
            # Gleichnamige Haupt-Trenner: „HUD (2)“ (Unter-Trenner stehen eingerückt darunter)
            haupt = number_duplicates([n for _r, _f, n in separators if not n.startswith("\u2003")])
            haupt.reverse()
            for sep_row, sep_folder, sep_name in separators:
                if not sep_name.startswith("\u2003"):
                    sep_name = haupt.pop()
                act_sep = move_to_sep_menu.addAction(_menu_text(sep_name))
                act_sep.setData(sep_folder)
        else:
            move_to_sep_menu.setEnabled(False)
            if sort_locked:
                menu.setToolTipsVisible(True)
                move_to_sep_menu.menuAction().setToolTip(tr("status.modlist_sort_locked"))
        # BG3 hat seine eigene Reihenfolge -- dort nicht
        act_top = act_bottom = None
        if self._bg3_installer is None:
            act_top = menu.addAction(tr("context.move_to_top"))
            act_bottom = menu.addAction(tr("context.move_to_bottom"))
            for act in (act_top, act_bottom):
                act.setEnabled(has_selection and not sort_locked)
        act_translation = None
        if single and self._translations_on():
            zeile = model._rows[selected_rows[0]] if 0 <= selected_rows[0] < len(model._rows) else None
            if zeile is not None and not (zeile.is_separator or zeile.is_subseparator
                                          or getattr(zeile, "is_foreign", False)
                                          or self._translation_has_own(zeile.folder_name)):
                act_translation = menu.addAction(tr("translation.link_menu"))
        act_rename = menu.addAction(tr("context.rename_mod"))
        act_rename.setEnabled(single)
        act_reinstall = menu.addAction(tr("context.reinstall_mod"))
        act_reinstall.setEnabled(single)

        # Nur wenn die Update-Pruefung etwas gefunden hat
        act_update_get = act_update_skip = act_update_unskip = None
        if single and _ctx_entry is not None and not _ctx_entry.is_separator:
            from anvil.models.mod_list_model import mod_entry_to_row
            if mod_entry_to_row(_ctx_entry).update_info:
                act_update_get = menu.addAction(tr("context.update_get"))
                if _ctx_entry.newest_version:
                    act_update_skip = menu.addAction(
                        tr("context.update_skip", version=_ctx_entry.newest_version))
            if _ctx_entry.ignored_version:
                act_update_unskip = menu.addAction(
                    tr("context.update_unskip", version=_ctx_entry.ignored_version))
        act_remove = menu.addAction(tr("context.remove_mod"))
        act_remove.setEnabled(has_selection)

        # Nur bei einer Mod, deren Preset am falschen Ort liegt.
        act_fix_preset = None
        if single:
            eintrag = self._entry_for_row(selected_rows[0])
            if eintrag is not None and eintrag.name in self._stray_presets_of:
                act_fix_preset = menu.addAction(tr("context.fix_preset"))
                act_fix_preset.setData(eintrag.name)
        act_phone = None
        if single and _main(self, "_phone_wants_setup", self._entry_for_row(selected_rows[0])):
            act_phone = menu.addAction(tr("phone.setup_menu"))
        act_phone_off = None
        if single and _main(self, "_phone_runs_direct", self._entry_for_row(selected_rows[0])):
            act_phone_off = menu.addAction(tr("phone.direct_forbid"))

        # Nur bei Spielen, die die Archive ueberhaupt durchnummerieren --
        # sonst waere der Eintrag wirkungslos. Dieselbe Bedingung wertet
        # der Deployer aus, sie muss gleich bleiben.
        act_keep_names = None
        if has_selection and self._game_numbers_archives():
            gewaehlt = [self._entry_for_row(r) for r in selected_rows]
            # Fremde Mods liegen von Hand im Spielordner -- Anvil rollt
            # sie nicht aus und benennt daher auch nichts um.
            gewaehlt = [e for e in gewaehlt
                        if e is not None and not e.is_separator
                        and not getattr(e, "is_subseparator", False)
                        and not getattr(e, "is_foreign", False)]
            if gewaehlt:
                act_keep_names = menu.addAction(tr("context.keep_file_names"))
                act_keep_names.setCheckable(True)
                # Bei gemischter Auswahl bleibt das Haken leer -- ein Klick
                # schaltet dann alle gemeinsam ein.
                act_keep_names.setChecked(
                    all(getattr(e, "keep_file_names", False) for e in gewaehlt)
                )
                act_keep_names.setData([e.name for e in gewaehlt])

        menu.addSeparator()

        # ── Sicherung / Nexus / Explorer ─────────────────────────
        act_backup = menu.addAction(tr("context.create_backup"))
        act_backup.setEnabled(single)

        # Category reassign (Nexus)
        act_reassign_cat = menu.addAction(tr("context.reassign_category"))
        act_reassign_cat.setEnabled(
            single and _ctx_entry is not None
            and _ctx_entry.nexus_id > 0
            and self._nexus_api.has_api_key()
        )

        nexus_info_menu = menu.addMenu(tr("context.nexus_info_menu"))
        nexus_info_menu.setEnabled(self._nexus_api.has_api_key())
        act_nexus_query = nexus_info_menu.addAction(tr("context.nexus_query"))
        act_nexus_query.setEnabled(single and self._nexus_api.has_api_key())
        act_nexus_query_all = nexus_info_menu.addAction(tr("context.nexus_query_all"))
        act_nexus_query_all.setEnabled(self._nexus_api.has_api_key() and bool(self._current_mod_entries))
        act_check_updates = nexus_info_menu.addAction(tr("menu.check_mod_updates"))
        act_check_updates.setEnabled(self._nexus_api.has_api_key() and bool(self._current_mod_entries))
        act_get_all_updates = nexus_info_menu.addAction(tr("menu.get_all_mod_updates"))
        act_get_all_updates.setEnabled(self._updates_get_all_allowed())
        # Nexus: nur aktiviert wenn Mod eine Nexus-ID hat
        act_nexus = menu.addAction(tr("context.visit_nexus"))
        has_nexus = single and _ctx_entry is not None and _ctx_entry.nexus_id > 0
        act_nexus.setEnabled(has_nexus)
        act_explorer = menu.addAction(tr("context.open_explorer"))
        act_explorer.setEnabled(single)
        act_info = menu.addAction(tr("context.information"))
        act_info.setEnabled(single)

        # ── Separator-Farbe ──────────────────────────────────────
        act_select_color = None
        act_reset_color = None
        act_set_deploy_path = None
        act_reset_deploy_path = None
        _sep_entry = None
        if single and _ctx_entry:
            _sep_entry = _ctx_entry
            if getattr(_sep_entry, "is_subseparator", False):
                # Farbe ja, Zielordner nicht -- der gilt am Trenner fuer den ganzen Block
                menu.addSeparator()
                act_select_color = menu.addAction(tr("context.select_color"))
                if _sep_entry.color:
                    act_reset_color = menu.addAction(tr("context.reset_color"))
            elif _sep_entry.is_separator:
                menu.addSeparator()
                act_select_color = menu.addAction(tr("context.select_color"))
                if _sep_entry.color:
                    act_reset_color = menu.addAction(tr("context.reset_color"))
                menu.addSeparator()
                act_set_deploy_path = menu.addAction(tr("context.set_deploy_path"))
                if _sep_entry.deploy_path:
                    act_reset_deploy_path = menu.addAction(tr("context.reset_deploy_path"))
        # Kleiderschrank: hineinlegen (eigene Aktionen, wirken direkt)
        self._wardrobe_list_menu(menu, selected_rows)
        _main(self, "_bl_menu", menu, selected_rows)

        # ── Execute ───────────────────────────────────────────────
        chosen = menu.exec(global_pos)
        if chosen is None:
            # Profilname angeklickt (Untermenue-Titel) -- exec() kennt den nicht
            chosen = move_klick.chosen

        if act_relock is not None and chosen == act_relock:
            self._relock_game()
            return
        if act_share is not None and chosen == act_share:
            self._ctx_share_to_profiles(selected_rows)
            return
        if act_also is not None and chosen == act_also:
            self._ctx_also_in_profiles(selected_rows)
            return
        if chosen in act_move:
            self._ctx_move_to_profile(selected_rows, *act_move[chosen])
            return

        # Handle "Primäre Kategorie" actions
        if chosen and single and selected_rows[0] < len(self._mod_list_view.source_model()._rows):
            row = selected_rows[0]
            # Prüfe ob Action aus "Primäre Kategorie" (via .data())
            if chosen.data() is not None and chosen.parent() == primaere_kat_menu:
                cat_id = chosen.data()
                self._set_primary_category(row, cat_id)

        # Handle "In Trenner verschieben" actions
        if chosen and chosen.data() is not None and chosen.parent() == move_to_sep_menu:
            self._ctx_move_to_separator(selected_rows, chosen.data())
            return

        if not chosen:
            return

        if act_translation is not None and chosen == act_translation:
            self._translation_link(model._rows[selected_rows[0]].folder_name)
            return

        if act_top is not None and chosen in (act_top, act_bottom):
            self._ctx_move_to_edge(selected_rows, top=chosen == act_top)
            return

        if chosen == act_install_mod:
            self._ctx_install_mod()
        elif chosen == act_create_empty:
            self._ctx_create_empty_mod()
        elif chosen == act_create_sep:
            self._ctx_create_separator()
        elif act_create_subsep is not None and chosen == act_create_subsep:
            self._ctx_create_subseparator()
        elif chosen == act_export_csv:
            self._ctx_export_csv()
        elif chosen == act_enable_all:
            self._ctx_enable_all(True)
        elif chosen == act_disable_all:
            self._ctx_enable_all(False)
        elif chosen == act_reload:
            self._on_menu_refresh()
        elif chosen == act_collapse_all:
            self._collapse_all_separators()
        elif chosen == act_expand_all:
            self._expand_all_separators()
        elif chosen == act_enable:
            self._ctx_enable_selected(selected_rows, True)
        elif chosen == act_disable:
            self._ctx_enable_selected(selected_rows, False, take_out=True)
        elif act_enable_sep is not None and chosen == act_enable_sep:
            self._ctx_enable_separators(selected_rows, True)
        elif act_disable_sep is not None and chosen == act_disable_sep:
            self._ctx_enable_separators(selected_rows, False)
        elif chosen == act_rename:
            self._ctx_rename_mod(selected_rows[0])
        elif chosen == act_reinstall:
            self._ctx_reinstall_mod(selected_rows[0])
        elif act_update_get is not None and chosen == act_update_get:
            self._ctx_update_get(selected_rows[0])
        elif act_update_skip is not None and chosen == act_update_skip:
            self._ctx_update_skip(selected_rows[0])
        elif act_update_unskip is not None and chosen == act_update_unskip:
            self._ctx_update_skip(selected_rows[0], skip=False)
        elif chosen == act_check_updates:
            self._on_menu_check_mod_updates()
        elif chosen == act_get_all_updates:
            self._updates_get_all()
        elif chosen == act_remove:
            self._ctx_remove_mods(selected_rows)
        elif act_phone is not None and chosen == act_phone:
            self._phone_ask()
        elif act_phone_off is not None and chosen == act_phone_off:
            self._phone_forbid()
        elif act_fix_preset is not None and chosen == act_fix_preset:
            self._fix_stray_preset(act_fix_preset.data())
        elif act_keep_names is not None and chosen == act_keep_names:
            self._toggle_keep_file_names(
                act_keep_names.data(), act_keep_names.isChecked(),
            )
        elif chosen == act_backup:
            self._ctx_create_backup(selected_rows[0])
        elif chosen == act_reassign_cat:
            self._ctx_reassign_category(selected_rows[0])
        elif chosen == act_nexus:
            self._ctx_visit_nexus(selected_rows[0])
        elif chosen == act_nexus_query:
            self._ctx_query_nexus_info(selected_rows[0])
        elif chosen == act_nexus_query_all:
            self._ctx_query_all_nexus_info()
        elif chosen == act_explorer:
            self._ctx_open_explorer(selected_rows[0])
        elif chosen == act_info:
            self._ctx_show_info(selected_rows[0])
        elif chosen is not None and chosen == act_select_color and act_select_color:
            self._ctx_select_separator_color(selected_rows[0])
        elif chosen is not None and chosen == act_reset_color and act_reset_color:
            self._ctx_reset_separator_color(selected_rows[0])
        elif chosen is not None and chosen == act_set_deploy_path and act_set_deploy_path:
            self._ctx_set_deploy_path(selected_rows[0])
        elif chosen is not None and chosen == act_reset_deploy_path and act_reset_deploy_path:
            self._ctx_reset_deploy_path(selected_rows[0])
        elif act_create_group is not None and chosen == act_create_group:
            self._ctx_create_group(selected_rows)
        elif act_dissolve_group is not None and chosen == act_dissolve_group:
            self._ctx_dissolve_group(_selected_group_name)
        elif act_rename_group is not None and chosen == act_rename_group:
            self._ctx_rename_group(_selected_group_name)
        elif act_group_color is not None and chosen == act_group_color:
            self._ctx_group_color(_selected_group_name)
        elif act_remove_from_group is not None and chosen == act_remove_from_group:
            self._ctx_remove_from_group(selected_rows)
        elif act_add_to_group is not None and isinstance(act_add_to_group, QMenu):
            if chosen and chosen.data() is not None and chosen.parent() == act_add_to_group:
                self._ctx_add_to_group(selected_rows[0], chosen.data())
