"""Hauptfenster: Ansicht- und Fensterzustand speichern/wiederherstellen."""

from __future__ import annotations

from pathlib import Path

import json

from PySide6.QtWidgets import QMenu, QSplitter, QToolBar
from PySide6.QtCore import QEvent, Qt, QSettings
from PySide6.QtGui import QCursor
from anvil._mainwindow.helpers import LAYOUT_GAP


class _ViewStateMixin:
    # ── View settings persistence ────────────────────────────────────

    def _toolbar_style_key(self) -> str:
        return ("view/toolbar_button_style_v2" if self._classic_layout
                else "view/toolbar_button_style_boxes")

    def _restore_view_settings(self) -> None:
        """Restore toolbar button style and visibility from QSettings."""
        s = self._settings()
        if self._classic_layout:
            self._restore_classic_icon_size(s)

        # Knopfstil: gewohnter Aufbau nur Text, mit Kästen Symbol und Text
        raw_style = s.value(self._toolbar_style_key())
        if raw_style is None:
            self._set_toolbar_button_style(
                Qt.ToolButtonStyle.ToolButtonTextOnly if self._classic_layout
                else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        else:
            self._set_toolbar_button_style(Qt.ToolButtonStyle(int(raw_style)))

        if self._classic_layout:
            self._restore_classic_bars(s)
        if s.value("view/statusbar_visible") is not None:
            self._status_bar.setVisible(s.value("view/statusbar_visible", True, type=bool))
        if self._classic_layout:
            self._classic_safety_net()
        else:
            # Werkzeugleiste bleibt immer sichtbar — dort sitzt ☰
            self._toolbar.setVisible(True)

        # Filter panel
        fp_open = s.value("view/filter_panel_open", False, type=bool)
        self._filter_panel.set_open(fp_open)
        self._act_filter_panel.setChecked(fp_open)
        fp_splitter = s.value("view/filter_splitter_state")
        if fp_splitter:
            self._filter_splitter.restoreState(fp_splitter)
        self._sync_filter_controls()

        # Log: CollapsibleSectionBar restores its own state; sync menu check
        self._act_log.setChecked(not self._log_bar.collapsed)

        self._apply_splitter_locks()

    def _layout_splitters(self) -> dict[str, QSplitter]:
        """Gespeicherte Splitter des Aufbaus: Schlüssel → Splitter.

        Jeder Aufbau hat eigene Schlüssel — wer das Design wechselt,
        findet beim Zurückwechseln seine alten Größen wieder.
        """
        if self._classic_layout:
            return {"splitter/state": self._splitter}
        return {
            "layout/main_splitter": self._splitter,
            "layout/v_splitter": self._v_splitter,
            "layout/top_splitter": self._top_splitter,
        }

    def _apply_splitter_locks(self) -> None:
        """Filter-Panel-Schieber fest (1-px-Linie), alle Kästen bzw. die
        Seitenleiste ziehbar, nichts klappt weg."""
        fs = self._filter_splitter
        fs.setHandleWidth(1)
        for i in range(1, fs.count()):
            h = fs.handle(i)
            if h is not None:
                h.setEnabled(False)
        # Muss nach restoreState laufen — der Stand bringt Griffbreite und
        # Zusammenklappbarkeit mit
        if self._classic_layout:
            self._apply_classic_splitter_locks()
        else:
            self._apply_box_splitter_locks()
        # Restaurierte Stände an die feste Filter-Panel-Breite angleichen —
        # der Splitter klemmt das Panel zwar auf min/max, positioniert den
        # Nachbarn aber nach dem alten Stand: die Differenz bliebe als
        # unsichtbare Lücke stehen (gleiche Hintergrundfarbe).
        fp_w = self._filter_panel.maximumWidth()
        total = sum(self._filter_splitter.sizes())
        if total > fp_w:
            self._filter_splitter.setSizes([fp_w, total - fp_w])
        if self._classic_layout:
            self._clamp_classic_side_panel()

    def _apply_box_splitter_locks(self) -> None:
        for sp in self._layout_splitters().values():
            sp.setHandleWidth(LAYOUT_GAP)
            for i in range(sp.count()):
                h = sp.handle(i)
                if i > 0 and h is not None:
                    h.setEnabled(True)
                sp.setCollapsible(i, False)
        # Beim Vergroessern waechst nur die Mod-Liste bzw. der untere Teil
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setStretchFactor(2, 0)
        self._v_splitter.setStretchFactor(0, 0)
        self._v_splitter.setStretchFactor(1, 1)
        self._top_splitter.setStretchFactor(0, 1)
        self._top_splitter.setStretchFactor(1, 1)

    # ── Mod-Liste Settings (Backend-Logik) ──────────────────────────

    def _apply_modlist_settings(self) -> None:
        """Read all 10 ModList/ QSettings keys and apply them to Model/View.

        Called after Settings-Dialog OK and after instance load.
        Settings 1-3 have full backend logic; settings 4-10 set
        attributes on Model/View for the parallel dev-agent.
        """
        s = self._settings()
        tree = self._mod_list_view._tree
        model = self._mod_list_view.source_model()

        # Setting 1: Separator colors on scrollbar
        show_sep_colors = s.value("ModList/show_separator_colors", True, type=bool)
        self._mod_list_view.set_scrollbar_marking_enabled(show_sep_colors)

        # Setting 2: Show external mods (applied during scan, stored for re-scan)
        # The actual filtering happens in scan_mods_directory(include_external=...)
        # which is called from _apply_instance and _reload_mod_list.

        # Setting 3: Check updates after install (flag read in _install_archives)
        # No runtime attribute needed — read directly from QSettings at install time.

        # Setting 4: Auto-expand on drag (attribute for drag handler)
        tree._auto_expand_on_drag = s.value(
            "ModList/auto_collapse_on_drag", False, type=bool)

        # Setting 5: Conflicts ON separator (aggregated in collapsed separator row)
        model._conflicts_on_separator = s.value(
            "ModList/conflicts_on_separator", True, type=bool)

        # Setting 6: Conflicts FROM separator (highlight external conflicting mods)
        # Note: This flag is checked in _DropTreeView._highlight_for_selection(), not in the model
        tree._conflicts_from_separator = s.value(
            "ModList/conflicts_from_separator", True, type=bool)

        # Conflict highlighting on mod selection
        tree._conflict_highlight_on_select = s.value(
            "ModList/conflict_highlight_on_select", True, type=bool)

        # Settings 7-10: Symbol icons on collapsed separators
        model._symbol_conflicts = s.value(
            "ModList/symbol_conflicts", True, type=bool)
        model._symbol_flags = s.value(
            "ModList/symbol_flags", True, type=bool)
        model._symbol_content = s.value(
            "ModList/symbol_content", True, type=bool)
        model._symbol_version = s.value(
            "ModList/symbol_version", True, type=bool)

    def _show_view_recovery_menu(self, global_pos) -> None:
        """Rechtsklick auf die Werkzeugleiste: Ansicht-Menü und Log.

        Im gewohnten Aufbau holt das auch die ausgeblendete Menüleiste zurück.
        """
        menu = QMenu(self)
        for action in self._tb_menu.actions():
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self._act_log)
        self._update_toolbar_menu()
        menu.exec(global_pos)

    def eventFilter(self, obj, event):
        # Läuft für jedes Ereignis der App, bei einem Farbwechsel zehntausendfach
        art = event.type()
        if art == QEvent.Type.ContextMenu:
            # Toolbar: Ansicht-Menü
            if isinstance(obj, QToolBar):
                self._show_view_recovery_menu(QCursor.pos())
                return True
            # FilterPanel und Chips handlen ihre Kontextmenüs selbst
            # via CustomContextMenu + customContextMenuRequested Signal

        if (art == QEvent.Type.KeyRelease and self._classic_layout
                and self._classic_alt_toggles_menubar(obj, event)):
            return True

        return super().eventFilter(obj, event)

    # ── UI state persistence ───────────────────────────────────────

    @staticmethod
    def _settings() -> QSettings:
        """Return QSettings with a fixed path independent of Flatpak sandbox."""
        path = str(Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf")
        return QSettings(path, QSettings.Format.IniFormat)

    def _save_ui_state(self) -> None:
        """Persist splitter proportions and view settings.

        Column widths are saved live by PersistentHeader (debounced).
        Flush any pending writes so nothing is lost on shutdown.
        """
        # Flush debounced column-width writes
        self._mod_list_view.flush_column_widths()
        self._game_panel.flush_column_widths()
        if self._bg3_mod_list is not None:
            self._bg3_mod_list.flush_column_widths()

        s = self._settings()
        for key, sp in self._layout_splitters().items():
            s.setValue(key, sp.saveState())
        if self._classic_layout:
            self._save_classic_bars(s)
        s.setValue("view/statusbar_visible", self._status_bar.isVisible())
        # Log state is persisted by CollapsibleSectionBar (log/collapsed)
        s.setValue("view/filter_panel_open", self._filter_panel.is_open())
        s.setValue("view/filter_splitter_state", self._filter_splitter.saveState())

        # Collapsed separators
        try:
            collapsed_list = sorted(self._mod_list_view._tree._collapsed_separators)
        except AttributeError:
            collapsed_list = []
        gesperrt = (getattr(self, "_current_instance_path", None) is not None
                    and getattr(self, "_current_profile_path", None) is None)
        if gesperrt:
            pass    # leere Liste einer gesperrten Instanz löschte den Stand
        elif s.value("ModList/collapse_per_profile", False, type=bool) and self._current_profile_path:
            ui_state_file = self._current_profile_path / "ui_state.json"
            ui_state_file.write_text(json.dumps({"collapsed_separators": collapsed_list}))
        else:
            s.setValue("ModList/collapsed_separators", collapsed_list)

        # Filter merken (gesperrt: wie oben nichts überschreiben)
        if gesperrt:
            pass
        elif s.value("ModList/remember_filters", False, type=bool):
            prop_ids = [int(x) for x in self._filter_panel.active_property_ids()]
            cat_ids = [int(x) for x in self._filter_panel.active_category_ids()]
            nexus_ids = [int(x) for x in self._filter_panel.active_nexus_category_ids()]
            s.setValue("ModList/saved_filter_props", prop_ids)
            s.setValue("ModList/saved_filter_cats", cat_ids)
            s.setValue("ModList/saved_filter_nexus_cats", nexus_ids)
        else:
            s.remove("ModList/saved_filter_props")
            s.remove("ModList/saved_filter_cats")
            s.remove("ModList/saved_filter_nexus_cats")

        if self._classic_layout:
            self._save_classic_icon_size(s)
        s.setValue(self._toolbar_style_key(),
                   self._toolbar.toolButtonStyle().value)
        s.sync()

    def _restore_ui_state(self) -> None:
        """Restore splitter and column widths.

        Column widths are restored via PersistentHeader.restore().
        Tab column restores are deferred until the tab becomes visible
        for the first time (hidden widgets may not layout correctly).
        """
        s = self._settings()
        restored = False
        for key, sp in self._layout_splitters().items():
            val = s.value(key)
            if val:
                sp.restoreState(val)
                restored = True
        # Alles ziehbar, nichts klappt weg — ein alter Stand darf das nicht
        # aufheben
        self._apply_splitter_locks()
        if self._classic_layout and not restored:
            self._classic_first_start_sizes()

        # Standard mod list — always visible
        self._mod_list_view.restore_column_widths()
        self._mod_list_view.restore_framework_widths()
        self._mod_list_view.restore_preset_widths()

        # BG3 mod list — visible when BG3 instance is active
        if self._bg3_mod_list is not None:
            self._bg3_mod_list.restore_column_widths()

        # Game-panel tabs — only restore the currently visible tab;
        # hidden tabs are restored on first switch via _on_tab_changed()
        self._restored_tabs.clear()
        active = self._game_panel._tabs.currentIndex()
        self._game_panel.restore_tab_column_widths(active)
        self._restored_tabs.add(active)

    def _on_tab_changed(self, index: int) -> None:
        """Restore column widths when a tab becomes visible for the first time."""
        if index not in self._restored_tabs:
            self._game_panel.restore_tab_column_widths(index)
            self._restored_tabs.add(index)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._game_running:
            self._center_lock_overlay()

    def closeEvent(self, event) -> None:
        self._redeploy_timer.stop()
        self._collection_abort()
        self._updates_stop()
        self._fw_updates_stop()
        self._game_patch_stop()
        self._crash_help_stop(wait=True)
        self._wardrobe_stop(wait=True)
        self._purge_on_close()
        self._save_ui_state()
        super().closeEvent(event)

    def _purge_on_close(self) -> None:
        """Clean up on exit — never out from under a running game.

        The next start purges instead.
        """
        if self._game_running or self._game_panel.is_game_running():
            print("[LAUNCH] closing while the game runs — keeping the "
                  "deployment", flush=True)
            return
        if self.keeps_mods_deployed():
            # Closing is the last chance to put the current mod list out —
            # without Anvil running, nothing else will.
            if self._default_uncoupled():
                print("[PURGE] keep-deployed is on, but Default is the "
                      "collection — nothing put out", flush=True)
                if self._game_panel.has_deployment():
                    self._game_panel.silent_purge()
            elif not self._game_panel.has_deployment():
                print("[PURGE] keep-deployed is on — deploying before exit",
                      flush=True)
                self._game_panel.silent_deploy()
            else:
                print("[PURGE] keep-deployed is on — deployment stays",
                      flush=True)
            return
        self._game_panel.silent_purge()
