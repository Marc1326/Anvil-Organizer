"""Hauptfenster: Ansicht- und Fensterzustand speichern/wiederherstellen."""

from __future__ import annotations

from pathlib import Path

import json

from PySide6.QtWidgets import QMenu
from PySide6.QtCore import Qt, QSettings
from anvil.widgets.game_panel import PANEL_MIN_WIDTH
from anvil._mainwindow.helpers import _MAIN_HANDLE_MODERN


class _ViewStateMixin:
    # ── View settings persistence ────────────────────────────────────

    def _restore_view_settings(self) -> None:
        """Restore toolbar icon size, button style, and visibility from QSettings."""
        s = self._settings()

        # Icon size (default: 1 = medium = 32x32)
        size_idx = int(s.value("view/toolbar_icon_size", 1))
        if 0 <= size_idx < len(self._ICON_SIZES):
            self._toolbar.setIconSize(self._ICON_SIZES[size_idx])
        else:
            self._toolbar.setIconSize(self._ICON_SIZES[1])

        # Button style — Default Textbuttons (Handoff)
        raw_style = s.value("view/toolbar_button_style_v2")
        if raw_style is None:
            self._set_toolbar_button_style(Qt.ToolButtonStyle.ToolButtonTextOnly)
        else:
            self._set_toolbar_button_style(Qt.ToolButtonStyle(int(raw_style)))

        # Visibility (default: all visible except log)
        if s.value("view/menubar_visible") is not None:
            self.menuBar().setVisible(s.value("view/menubar_visible", True, type=bool))
        if s.value("view/toolbar_visible") is not None:
            self._toolbar.setVisible(s.value("view/toolbar_visible", True, type=bool))
        if s.value("view/statusbar_visible") is not None:
            self._status_bar.setVisible(s.value("view/statusbar_visible", True, type=bool))

        # Safety net: if both menubar AND toolbar are hidden, force menubar visible
        if not self.menuBar().isVisible() and not self._toolbar.isVisible():
            self.menuBar().setVisible(True)
            if hasattr(self, "_act_menubar"):
                self._act_menubar.setChecked(True)

        # Filter panel
        fp_open = s.value("view/filter_panel_open", False, type=bool)
        self._filter_panel.set_open(fp_open)
        self._act_filter_panel.setChecked(fp_open)
        fp_splitter = s.value("view/filter_splitter_state")
        if fp_splitter:
            self._filter_splitter.restoreState(fp_splitter)

        # Log: CollapsibleSectionBar restores its own state; sync menu check
        self._act_log.setChecked(not self._log_bar.collapsed)

        # Filter-Panel verriegeln, Seitenleiste nur nach unten begrenzen
        self._apply_splitter_locks()

    def _apply_splitter_locks(self) -> None:
        """Filter-Panel-Schieber nicht ziehbar (feste Breite, 1-px-Linie),
        Seitenleiste ziehbar ab PANEL_MIN_WIDTH, nichts klappt weg."""
        fs = self._filter_splitter
        fs.setHandleWidth(1)
        for i in range(1, fs.count()):
            h = fs.handle(i)
            if h is not None:
                h.setEnabled(False)
        # Muss nach restoreState laufen — der Stand bringt Griffbreite und
        # Zusammenklappbarkeit mit
        ms = self._splitter
        ms.setHandleWidth(_MAIN_HANDLE_MODERN)
        for i in range(ms.count()):
            h = ms.handle(i)
            if i > 0 and h is not None:
                h.setEnabled(True)
            ms.setCollapsible(i, False)
        # Beim Vergroessern waechst nur die Mod-Liste
        ms.setStretchFactor(0, 1)
        ms.setStretchFactor(1, 0)
        # Kein Abstand zwischen Splittern und Log-Leiste —
        # die 1-px-Linien enden direkt an der Leiste (wie in der Vorlage)
        self.centralWidget().layout().setSpacing(0)
        # Restaurierte Stände an die feste Filter-Panel-Breite angleichen —
        # der Splitter klemmt das Panel zwar auf min/max, positioniert den
        # Nachbarn aber nach dem alten Stand: die Differenz bleibt als
        # unsichtbare Lücke stehen (gleiche Hintergrundfarbe).
        fp_w = self._filter_panel.maximumWidth()
        total = sum(self._filter_splitter.sizes())
        if total > fp_w:
            self._filter_splitter.setSizes([fp_w, total - fp_w])
        # Seitenleiste nur nach unten klemmen (alter Stand).
        # Die Konstante, nicht minimumWidth(): beim Live-Wechsel laeuft das
        # hier vor GamePanel.apply_theme_metrics().
        sizes = ms.sizes()
        if len(sizes) == 2 and sizes[1] < PANEL_MIN_WIDTH:
            total = sum(sizes)
            if total > PANEL_MIN_WIDTH:
                ms.setSizes([total - PANEL_MIN_WIDTH, PANEL_MIN_WIDTH])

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
        # Note: This flag is checked in _DropTreeView.selectionChanged(), not in the model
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
        """Show the view/toolbar recovery context menu at *global_pos*.

        This allows recovering the menu bar when it's hidden.
        """
        menu = QMenu(self)
        for action in self._tb_menu.actions():
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self._act_log)
        self._update_toolbar_menu()
        menu.exec(global_pos)

    def eventFilter(self, obj, event):
        from PySide6.QtWidgets import QToolBar
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QCursor

        if event.type() == QEvent.Type.ContextMenu:
            # Toolbar: View-Recovery-Menü
            if isinstance(obj, QToolBar):
                self._show_view_recovery_menu(QCursor.pos())
                return True
            # FilterPanel und Chips handlen ihre Kontextmenüs selbst
            # via CustomContextMenu + customContextMenuRequested Signal

        # Alt-key toggles menubar (robust recovery, works even when hidden)
        if (obj is self
                and event.type() == QEvent.Type.KeyRelease
                and event.key() == Qt.Key.Key_Alt
                and not event.isAutoRepeat()
                and not event.modifiers() & ~Qt.KeyboardModifier.AltModifier):
            s = self._settings()
            if s.value("Interface/show_menubar_on_alt", True, type=bool):
                mb = self.menuBar()
                mb.setVisible(not mb.isVisible())
                if hasattr(self, "_act_menubar"):
                    self._act_menubar.setChecked(mb.isVisible())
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
        s.setValue("splitter/state", self._splitter.saveState())
        # View settings
        menubar_vis = self.menuBar().isVisible()
        toolbar_vis = self._toolbar.isVisible()
        # Safety net: never persist both-hidden state (dead end)
        if not menubar_vis and not toolbar_vis:
            menubar_vis = True
        s.setValue("view/menubar_visible", menubar_vis)
        s.setValue("view/toolbar_visible", toolbar_vis)
        s.setValue("view/statusbar_visible", self._status_bar.isVisible())
        # Log state is persisted by CollapsibleSectionBar (log/collapsed)
        s.setValue("view/filter_panel_open", self._filter_panel.is_open())
        s.setValue("view/filter_splitter_state", self._filter_splitter.saveState())

        # Collapsed separators
        try:
            collapsed_list = sorted(self._mod_list_view._tree._collapsed_separators)
        except AttributeError:
            collapsed_list = []
        if s.value("ModList/collapse_per_profile", False, type=bool) and self._current_profile_path:
            ui_state_file = self._current_profile_path / "ui_state.json"
            ui_state_file.write_text(json.dumps({"collapsed_separators": collapsed_list}))
        else:
            s.setValue("ModList/collapsed_separators", collapsed_list)

        # Filter merken
        if s.value("ModList/remember_filters", False, type=bool):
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

        # Icon size → index (0=small, 1=medium, 2=large)
        cur_size = self._toolbar.iconSize()
        size_idx = 1  # default medium
        for i, sz in enumerate(self._ICON_SIZES):
            if cur_size == sz:
                size_idx = i
                break
        s.setValue("view/toolbar_icon_size", size_idx)
        s.setValue("view/toolbar_button_style_v2",
                   self._toolbar.toolButtonStyle().value)
        s.sync()

    def _restore_ui_state(self) -> None:
        """Restore splitter and column widths.

        Column widths are restored via PersistentHeader.restore().
        Tab column restores are deferred until the tab becomes visible
        for the first time (hidden widgets may not layout correctly).
        """
        s = self._settings()
        val = s.value("splitter/state")
        if val:
            self._splitter.restoreState(val)
        # Filter-Panel fest, Seitenleiste mindestens PANEL_MIN_WIDTH —
        # ein alter Stand darf keine Lücke hinterlassen
        self._apply_splitter_locks()
        if not val:
            # Erststart: Seitenleiste in Mindestbreite statt 420
            total = sum(self._splitter.sizes())
            if total > PANEL_MIN_WIDTH:
                self._splitter.setSizes([total - PANEL_MIN_WIDTH, PANEL_MIN_WIDTH])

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
            if not self._game_panel.has_deployment():
                print("[PURGE] keep-deployed is on — deploying before exit",
                      flush=True)
                self._game_panel.silent_deploy()
            else:
                print("[PURGE] keep-deployed is on — deployment stays",
                      flush=True)
            return
        self._game_panel.silent_purge()
