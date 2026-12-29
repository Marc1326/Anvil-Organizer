"""Hauptfenster: Menü-Aktionen, Ansicht-Schalter; im Aufbau mit Kästen die
Menüs ☰ und ? mit den Tastenkürzeln am Fenster.

Die Menüleiste des gewohnten Aufbaus steht in menus_classic.py.
"""

from __future__ import annotations

from PySide6.QtWidgets import QApplication, QMenu, QToolButton, QMessageBox
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from anvil.core.subprocess_env import host_open_url
from anvil.core.ui_helpers import _center_on_parent
from anvil.styles.cyber_red import variant_pref
from anvil.styles.dark_theme import (
    apply_theme, default_theme, pair_pref, style_prefs,
)
from anvil.styles.live import refresh_widgets
from anvil.widgets.toast import Toast
from anvil.widgets.toolbar import set_bar_icon
from anvil.version import APP_VERSION
from anvil.widgets.instance_wizard import CreateInstanceWizard
from anvil.widgets.instance_dropdown import CenteredSlot, InstanceDropdown
from anvil.widgets.switch_overlay import SwitchOverlay
from anvil.widgets.notification_panel import NotificationButton
from anvil.core.translator import tr

# Knopfstil (Text/Symbol) lässt diese aus: ☰ und ? haben kein Symbol,
# die Glocke nur eins
_FIXED_STYLE_BUTTONS = {"mainMenuBtn", "helpMenuBtn", "titleNotifBtn"}


class _MenusMixin:
    # ── Aktionen, ☰ und ? ─────────────────────────────────────────────
    # Eine Menüleiste gibt es nicht mehr. Jede Aktion hängt am Fenster —
    # so wirken die Tastenkürzel, auch wenn kein Menü offen ist.

    def _window_action(self, text: str, slot, shortcut: str = "",
                       checkable: bool = False) -> QAction:
        act = QAction(text, self)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
        act.setCheckable(checkable)
        act.triggered.connect(slot)
        self.addAction(act)
        return act

    def _build_menu_bar(self) -> None:
        """☰ (alles außer Hilfe) und ? (Hilfe) mit allen Aktionen."""
        wa = self._window_action
        mm = self._main_menu = QMenu(self)
        mm.setObjectName("mainMenu")

        mm.addAction(wa(tr("menu.manage_instances"), self._on_manage_instances))
        mm.addAction(wa(tr("menu.install_mod"), self._on_install_mod, "Ctrl+M"))
        mm.addAction(wa(tr("menu.visit_nexus"), self._on_menu_visit_nexus, "Ctrl+N"))
        mm.addAction(wa(tr("menu.check_mod_updates"), self._on_menu_check_mod_updates))
        act_alle = wa(tr("menu.get_all_mod_updates"), self._updates_get_all)
        self._get_all_updates_actions = [*getattr(self, "_get_all_updates_actions", []), act_alle]
        mm.addAction(act_alle)
        mm.addAction(wa(tr("menu.install_collection"), self._collection_menu))
        mm.aboutToShow.connect(self._updates_get_all_refresh)
        mm.addSeparator()
        mm.addAction(wa(tr("export_import.menu_entry"), self._open_export_import))
        plugin_menu = mm.addMenu(tr("menu.plugin_menu"))
        plugin_menu.addAction(wa(tr("menu.create_plugin"), self._on_create_plugin))
        plugin_menu.addAction(wa(tr("menu.edit_plugin"), self._on_edit_plugin))
        mm.addSeparator()

        mm.addAction(wa(tr("menu.reload"), self._on_menu_refresh, "F5"))
        self._act_filter_panel = wa(
            tr("menu.filter_panel"), self._on_toggle_filter_panel, "Ctrl+F", True)
        mm.addAction(self._act_filter_panel)
        self._act_log = wa(tr("menu.log"), self._on_toggle_log, checkable=True)
        mm.addAction(self._act_log)
        self._build_view_menu(mm.addMenu(tr("menu.view")))
        mm.addSeparator()

        mm.addAction(wa(tr("menu.executables"), self._on_menu_executables, "Ctrl+E"))
        self._act_reshade = wa(tr("menu.reshade_wizard"), self._on_reshade_wizard)
        mm.addAction(self._act_reshade)
        act_crash = wa(tr("crash.menu"), self._on_crash_help)
        self._crash_help_actions = [*getattr(self, "_crash_help_actions", []), act_crash]
        mm.addAction(act_crash)
        mm.addAction(wa(tr("menu.settings"), self._on_menu_settings, "Ctrl+S"))
        mm.addSeparator()
        mm.addAction(wa(tr("menu.quit"), self.close))

        hm = self._help_menu = QMenu(self)
        hm.setObjectName("helpMenu")
        hm.addAction(wa(tr("menu.help_item"), self._on_menu_help, "Ctrl+H"))
        hm.addAction(wa(tr("menu.documentation"), lambda: host_open_url(
            "https://github.com/Marc1326/Anvil-Organizer/wiki")))
        hm.addAction(wa(tr("menu.report_issue"), lambda: host_open_url(
            "https://github.com/Marc1326/Anvil-Organizer/issues")))
        hm.addSeparator()
        # Die Pruefung arbeitet ueber git -- in Paketen (Flatpak, AUR, AppImage)
        # taete der Eintrag nichts
        from anvil.core.update_checker import is_git_checkout
        if is_git_checkout():
            hm.addAction(wa(tr("menu.check_updates"),
                            lambda checked=False: self._update_checker.check()))
        hm.addAction(wa(tr("menu.about_anvil"), self._on_about))
        hm.addAction(wa(tr("menu.about_qt"), self._on_about_qt))

        self._build_title_widgets()

    def _build_view_menu(self, menu: QMenu) -> None:
        """Ansicht: Statusleiste und Knopfstil der Werkzeugleiste.

        Die Symbolgröße gibt es nicht mehr — sie wirkte nie: die Knöpfe
        kommen per addWidget() in die Leiste, Qt reicht die Größe dorthin
        nicht weiter.
        """
        self._tb_menu = menu
        self._act_statusbar = menu.addAction(tr("menu.statusbar"))
        self._act_statusbar.setCheckable(True)
        self._act_statusbar.triggered.connect(self._on_toggle_statusbar)
        menu.addSeparator()

        style_group = QActionGroup(self)
        styles = (
            ("_act_icons_only", "menu.icons_only", Qt.ToolButtonStyle.ToolButtonIconOnly),
            ("_act_text_only", "menu.text_only", Qt.ToolButtonStyle.ToolButtonTextOnly),
            ("_act_icons_text", "menu.icons_and_text",
             Qt.ToolButtonStyle.ToolButtonTextBesideIcon),
        )
        for attr, key, style in styles:
            act = menu.addAction(tr(key))
            act.setCheckable(True)
            act.setActionGroup(style_group)
            act.triggered.connect(
                lambda checked=False, st=style: self._set_toolbar_button_style(st))
            setattr(self, attr, act)
        menu.aboutToShow.connect(self._update_toolbar_menu)

    def _build_title_widgets(self) -> None:
        """☰ vorne, Instanz-Auswahl in der Mitte, rechts Hell/Dunkel, Glocke und ?."""
        bar = self._toolbar
        self._main_menu_btn = QToolButton(bar)
        self._main_menu_btn.setObjectName("mainMenuBtn")
        self._main_menu_btn.setText("☰")
        self._main_menu_btn.setToolTip(tr("menu.main_menu"))
        self._main_menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._main_menu_btn.setMenu(self._main_menu)
        first = bar.actions()[0] if bar.actions() else None
        bar.insertWidget(first, self._main_menu_btn)

        self._instance_dropdown = InstanceDropdown(
            self.instance_manager, self.icon_manager)
        self._instance_dropdown.instance_selected.connect(
            self._switch_instance_with_overlay)
        self._instance_dropdown.new_instance_requested.connect(
            self._on_dropdown_new_instance)
        self._instance_dropdown.manager_requested.connect(
            self._on_manage_instances)
        # Schmaler als früher in der Titelzeile — alles steht jetzt in einer Reihe
        self._instance_dropdown.set_normal_min_width(200)
        self._instance_dropdown.setMinimumHeight(40)
        # In der Mitte der Leiste: der Platz ersetzt den Abstandhalter vor
        # den rechten Knöpfen
        for act in bar.actions():
            w = bar.widgetForAction(act)
            if w is not None and w.objectName() == "toolbarSpacer":
                act.setVisible(False)
        bar.addWidget(CenteredSlot(bar, self._instance_dropdown))

        self._title_theme_btn = QToolButton()
        self._title_theme_btn.setObjectName("titleThemeBtn")
        self._title_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._title_theme_btn.clicked.connect(self._on_title_theme_toggle)
        self._update_title_theme_btn()
        bar.addWidget(self._title_theme_btn)

        # Glocke statt Schriftzug — in einer Reihe mit allem anderen ist der
        # Platz knapp; der Zähler-Badge bleibt
        self._title_notif_btn = NotificationButton()
        self._title_notif_btn.setObjectName("titleNotifBtn")
        self._title_notif_btn.setText(tr("status.notifications"))
        self._title_notif_btn.setToolTip(tr("status.notifications"))
        set_bar_icon(self._title_notif_btn, "bar/bell.svg")
        self._title_notif_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._title_notif_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._title_notif_btn.clicked.connect(
            self._on_title_notifications_clicked)
        bar.addWidget(self._title_notif_btn)

        self._help_menu_btn = QToolButton(bar)
        self._help_menu_btn.setObjectName("helpMenuBtn")
        self._help_menu_btn.setText("?")
        self._help_menu_btn.setToolTip(tr("menu.help"))
        self._help_menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._help_menu_btn.setMenu(self._help_menu)
        bar.addWidget(self._help_menu_btn)
        self._switch_overlay = SwitchOverlay(self)

    # ── Menu action handlers ──────────────────────────────────────────

    def _on_manage_instances(self) -> None:
        """Datei → Instanzen verwalten..."""
        from anvil.widgets.instance_manager_dialog import InstanceManagerDialog
        dlg = InstanceManagerDialog(
            self, self.instance_manager, self.plugin_loader,
            self.icon_manager,
        )
        _center_on_parent(dlg)
        dlg.exec()
        self.update()
        if dlg.switched_to:
            self.switch_instance(dlg.switched_to)
        elif hasattr(self, "_instance_dropdown"):
            # Cover könnte geändert worden sein — Chip und GamePanel aktualisieren
            self._instance_dropdown.refresh_current()
            if hasattr(self, "_game_panel"):
                self._game_panel._update_game_button_icon(
                    self._game_panel._last_game_name)

    def _switch_instance_with_overlay(self, name: str) -> None:
        """Instanzwechsel aus dem Dropdown: Overlay-Sequenz um das
        bestehende switch_instance() herum — die Logik bleibt unberührt."""
        old = self.instance_manager.current_instance() or ""
        if name == old:
            return
        ovl = self._switch_overlay
        if old:
            ovl.start(tr("instance.closing", name=old))
        else:
            ovl.start(tr("instance.opening", name=name))

        def _phase2() -> None:
            ovl.set_phase(tr("instance.opening", name=name))
            QTimer.singleShot(60, _do_switch)

        def _do_switch() -> None:
            try:
                self.switch_instance(name)
            finally:
                ovl.finish()
                if self.instance_manager.current_instance() == name:   # nicht abgelehnt
                    Toast(self, tr("toast.instance_loaded", name=name))

        QTimer.singleShot(650, _phase2)

    def _on_dropdown_new_instance(self) -> None:
        """＋ Neue Instanz… aus dem Dropdown — öffnet den Assistenten."""
        wizard = CreateInstanceWizard(
            self, self.instance_manager, self.plugin_loader,
            self.icon_manager,
        )
        _center_on_parent(wizard)
        wizard.exec()
        if wizard.created_instance:
            self._switch_instance_with_overlay(wizard.created_instance)

    def _on_create_plugin(self) -> None:
        """Datei → Game Plugin erstellen (leerer Dialog)."""
        from anvil.widgets.plugin_creator_dialog import PluginCreatorDialog
        dlg = PluginCreatorDialog(
            self,
            plugin=None,
            icon_manager=self._game_panel._icon_manager if self._game_panel else None,
        )
        if dlg.exec() == PluginCreatorDialog.DialogCode.Accepted:
            QMessageBox.information(
                self, "Neustart",
                tr("plugin_creator.restart_hint"),
            )

    def _on_edit_plugin(self) -> None:
        """Datei → Game Plugin ändern (aktuelles Plugin)."""
        from anvil.widgets.plugin_creator_dialog import PluginCreatorDialog
        dlg = PluginCreatorDialog(
            self,
            plugin=self._current_plugin,
            icon_manager=self._game_panel._icon_manager if self._game_panel else None,
        )
        if dlg.exec() == PluginCreatorDialog.DialogCode.Accepted:
            QMessageBox.information(
                self, "Neustart",
                tr("plugin_creator.restart_hint"),
            )

    def _on_menu_visit_nexus(self) -> None:
        """Datei → Nexus besuchen."""
        nexus_slug = ""
        if self._current_plugin:
            nexus_slug = getattr(self._current_plugin, "GameNexusName", "") or getattr(self._current_plugin, "GameShortName", "")
        if nexus_slug:
            host_open_url(f"https://www.nexusmods.com/{nexus_slug}")
        else:
            host_open_url("https://www.nexusmods.com")

    def _on_menu_refresh(self) -> None:
        """Ansicht → Neu laden (F5)."""
        if self._storage_retry_if_blocked():
            return
        self._reload_mod_list()
        self.statusBar().showMessage(tr("status.mod_list_reloaded"), 3000)

    def _on_toggle_filter_panel(self, checked: bool) -> None:
        """Filter-Panel an/aus (☰, Strg+F, Filter-Knopf, Filter-Leiste)."""
        self._filter_panel.set_open(checked)
        self._act_filter_panel.blockSignals(True)
        self._act_filter_panel.setChecked(checked)
        self._act_filter_panel.blockSignals(False)
        self._sync_filter_controls()

    def _on_toggle_log(self, checked: bool) -> None:
        """Ansicht → Log (Toggle) — sync with CollapsibleSectionBar."""
        self._log_bar.set_collapsed(not checked)

    def _on_log_bar_toggled(self, is_open: bool) -> None:
        """Log bar was clicked — sync menu action."""
        self._act_log.blockSignals(True)
        self._act_log.setChecked(is_open)
        self._act_log.blockSignals(False)

    def _on_toggle_statusbar(self, checked: bool) -> None:
        """Ansicht → Toolbars → Statusleiste (Toggle)."""
        self._status_bar.setVisible(checked)

    def _set_toolbar_button_style(self, style: Qt.ToolButtonStyle) -> None:
        """Set toolbar button style."""
        self._toolbar.setToolButtonStyle(style)
        # Qt propagiert den Stil nur auf addAction()-Buttons — unsere
        # Buttons kommen per addWidget() und brauchen ihn einzeln.
        # ☰, ? und die Glocke behalten ihren, ebenso „Mod installieren"
        # im gewohnten Aufbau.
        install_btn = getattr(self._toolbar, "install_btn", None)
        for btn in self._toolbar.findChildren(QToolButton):
            if (btn is install_btn
                    or btn.objectName() in _FIXED_STYLE_BUTTONS
                    or btn.objectName().startswith("qt_")):
                continue
            btn.setToolButtonStyle(style)

    def _update_toolbar_menu(self) -> None:
        """Sync checkmarks with actual widget state."""
        if self._classic_layout:
            self._update_classic_toolbar_menu()
        self._act_statusbar.setChecked(self._status_bar.isVisible())

        cur_style = self._toolbar.toolButtonStyle()
        self._act_icons_only.setChecked(cur_style == Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._act_text_only.setChecked(cur_style == Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._act_icons_text.setChecked(cur_style in (
            Qt.ToolButtonStyle.ToolButtonTextUnderIcon,
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon))

    def _on_menu_executables(self) -> None:
        """Werkzeuge → Executables... (Strg+E): eigene Programme der Instanz."""
        if not self.instance_manager.current_instance():
            self.statusBar().showMessage(tr("shortcut.no_game"), 4000)
            return
        self._game_panel._on_edit_executables()

    def _on_menu_settings(self) -> None:
        """Werkzeuge → Einstellungen... (Strg+S)."""
        from anvil.widgets.settings_dialog import SettingsDialog
        dlg = SettingsDialog(
            self,
            self.plugin_loader,
            self.instance_manager,
            on_clear_modindex=self._clear_modindex_cache,
            diagnostics_provider=self.collect_diagnostics_conflicts,
            on_storage_migration=self._on_storage_migration,
            on_locate_storage=self._on_locate_storage,
        )
        _center_on_parent(dlg)
        was_keeping = self.keeps_mods_deployed()
        war_getrennt = self._separation_on()
        vorher = self._reload_relevant_settings()
        self._modindex_cleared = False
        accepted = dlg.exec() == SettingsDialog.DialogCode.Accepted
        if accepted:
            self._apply_keep_deployed_change(was_keeping)
            self._apply_separation_change(war_getrennt)
        # Re-read API key (SSO/manual entry saves immediately, even before OK)
        new_key = SettingsDialog.load_api_key()
        if new_key:
            self._nexus_api.set_api_key(new_key)
            self._status_bar.update_api_status(logged_in=True)
        else:
            self._nexus_api.set_api_key("")
            self._status_bar.update_api_status(logged_in=False)
        dlg.dispose()
        if accepted:
            # Theme + Farben final anwenden — konsequent auf App-Ebene,
            # damit Vorschau und finaler Zustand identisch wirken.
            saved_theme = self._settings().value("style/theme", default_theme())
            accent, density = style_prefs(self._settings())
            self._apply_window_theme(saved_theme, accent, density,
                                     pair=pair_pref(self._settings()),
                                     variant=variant_pref(self._settings()))
            # Ansichts-Einstellungen neu anwenden
            self._restore_view_settings()
            self._update_title_theme_btn()
            # Apply API counter visibility immediately
            hidden = self._settings().value("Nexus/hide_api_counter", False, type=bool)
            self._status_bar.set_api_counter_visible(not hidden)
            # Neu laden nur, wenn sich mehr als das Aussehen geändert hat
            if self.instance_manager.current_instance() and (
                    self._modindex_cleared or vorher != self._reload_relevant_settings()):
                self.switch_instance(self.instance_manager.current_instance())
            # Anderes Design mit anderem Aufbau: der wechselt erst beim Neustart
            self._offer_layout_restart()

    def _reload_relevant_settings(self) -> tuple:
        """Alles aus den Einstellungen, wofür die Instanz neu geladen werden muss."""
        s = self._settings()
        s.sync()
        # Frisch gesetzt ist ein Schalter ein bool, aus der Datei gelesen ein Text
        werte = {k: str(s.value(k)).lower() for k in s.allKeys()
                 if not k.startswith(("style/", "SettingsDialog/"))}
        name = self.instance_manager.current_instance()
        return (werte, name, self.instance_manager.load_instance(name) if name else {},
                self._nexus_api.api_key())

    def _apply_window_theme(self, theme: str, accent, density, **mehr) -> None:
        """Design auf App-Ebene setzen und Zeilenhöhen und Leisten nachziehen."""
        app = QApplication.instance()
        alt = app.styleSheet()
        neu = apply_theme(app, theme, accent=accent, density=density, **mehr)
        # Altes Fenster-Stylesheet entfernen — es würde das App-QSS überdecken
        if self.styleSheet():
            self.setStyleSheet("")
        if neu == alt:
            return
        refresh_widgets(app)

    def _on_menu_help(self) -> None:
        """Hilfe → Hilfe (Strg+H)."""
        host_open_url("https://github.com/Marc1326/Anvil-Organizer")

    def _clear_modindex_cache(self) -> None:
        """Clear the mod file index cache and trigger a full re-scan."""
        if self._mod_index is not None:
            self._mod_index.clear()
            self._modindex_cleared = True
            self.statusBar().showMessage(tr("status.modindex_cleared"), 3000)

    # ── Other slots ───────────────────────────────────────────────────

    def _on_about(self):
        QMessageBox.about(self, tr("menu.about_anvil"), tr("dialog.about_text", version=APP_VERSION))

    def _on_about_qt(self):
        """Hilfe → Über Qt (vollständig übersetzt)."""
        from PySide6.QtCore import qVersion
        text = tr("dialog.about_qt_text", version=qVersion())
        QMessageBox.about(self, tr("menu.about_qt"), text)
