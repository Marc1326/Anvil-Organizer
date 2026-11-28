"""Hauptfenster: Menüleiste, Ansicht-Schalter und Menü-Aktionen."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication, QToolButton, QMessageBox
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QActionGroup, QKeySequence
from anvil.core.subprocess_env import host_open_url
from anvil.core.ui_helpers import _center_on_parent
from anvil.styles.dark_theme import apply_theme, default_theme, pair_pref, style_prefs
from anvil.widgets.toast import Toast
from anvil.version import APP_VERSION
from anvil.widgets.instance_wizard import CreateInstanceWizard
from anvil.widgets.instance_dropdown import InstanceDropdown, TitleBarSpan
from anvil.widgets.switch_overlay import SwitchOverlay
from anvil.widgets.notification_panel import NotificationButton
from anvil.core.translator import tr


class _MenusMixin:
    # ── Menu bar ───────────────────────────────────────────────────

    def _build_menu_bar(self) -> None:
        """Build the full menu bar."""
        menubar = self.menuBar()

        # ════════════════════════════════════════════════════════════════
        # 1. DATEI
        # ════════════════════════════════════════════════════════════════
        fm = menubar.addMenu(tr("menu.file"))

        act = fm.addAction(tr("menu.manage_instances"))
        act.triggered.connect(self._on_manage_instances)

        act = fm.addAction(tr("menu.install_mod"))
        act.setShortcut(QKeySequence("Ctrl+M"))
        act.triggered.connect(self._on_install_mod)

        act = fm.addAction(tr("menu.visit_nexus"))
        act.setShortcut(QKeySequence("Ctrl+N"))
        act.triggered.connect(self._on_menu_visit_nexus)

        fm.addSeparator()

        act = fm.addAction(tr("export_import.menu_entry"))
        act.triggered.connect(self._open_export_import)

        fm.addSeparator()

        plugin_menu = fm.addMenu(tr("menu.plugin_menu"))
        act = plugin_menu.addAction(tr("menu.create_plugin"))
        act.triggered.connect(self._on_create_plugin)
        act = plugin_menu.addAction(tr("menu.edit_plugin"))
        act.triggered.connect(self._on_edit_plugin)

        fm.addSeparator()

        act = fm.addAction(tr("menu.quit"))
        act.triggered.connect(self.close)

        # ════════════════════════════════════════════════════════════════
        # 2. ANSICHT
        # ════════════════════════════════════════════════════════════════
        vm = menubar.addMenu(tr("menu.view"))

        act = vm.addAction(tr("menu.reload"))
        act.setShortcut(QKeySequence("F5"))
        act.triggered.connect(self._on_menu_refresh)

        # ── Toolbars (Submenu) ─────────────────────────────────────
        self._tb_menu = vm.addMenu("Toolbars")

        # Visibility toggles
        self._act_menubar = self._tb_menu.addAction(tr("menu.menubar"))
        self._act_menubar.setCheckable(True)
        self._act_menubar.triggered.connect(self._on_toggle_menubar)

        self._act_toolbar = self._tb_menu.addAction(tr("menu.toolbar"))
        self._act_toolbar.setCheckable(True)
        self._act_toolbar.triggered.connect(self._on_toggle_toolbar)

        self._act_statusbar = self._tb_menu.addAction(tr("menu.statusbar"))
        self._act_statusbar.setCheckable(True)
        self._act_statusbar.triggered.connect(self._on_toggle_statusbar)

        self._tb_menu.addSeparator()

        # Icon size (radio group)
        size_group = QActionGroup(self)
        self._act_small_icons = self._tb_menu.addAction(tr("menu.small_icons"))
        self._act_small_icons.setCheckable(True)
        self._act_small_icons.setActionGroup(size_group)
        self._act_small_icons.triggered.connect(lambda: self._set_toolbar_icon_size(0))

        self._act_medium_icons = self._tb_menu.addAction(tr("menu.medium_icons"))
        self._act_medium_icons.setCheckable(True)
        self._act_medium_icons.setActionGroup(size_group)
        self._act_medium_icons.triggered.connect(lambda: self._set_toolbar_icon_size(1))

        self._act_large_icons = self._tb_menu.addAction(tr("menu.large_icons"))
        self._act_large_icons.setCheckable(True)
        self._act_large_icons.setActionGroup(size_group)
        self._act_large_icons.triggered.connect(lambda: self._set_toolbar_icon_size(2))

        self._tb_menu.addSeparator()

        # Button style (radio group)
        style_group = QActionGroup(self)
        self._act_icons_only = self._tb_menu.addAction(tr("menu.icons_only"))
        self._act_icons_only.setCheckable(True)
        self._act_icons_only.setActionGroup(style_group)
        self._act_icons_only.triggered.connect(
            lambda: self._set_toolbar_button_style(Qt.ToolButtonStyle.ToolButtonIconOnly))

        self._act_text_only = self._tb_menu.addAction(tr("menu.text_only"))
        self._act_text_only.setCheckable(True)
        self._act_text_only.setActionGroup(style_group)
        self._act_text_only.triggered.connect(
            lambda: self._set_toolbar_button_style(Qt.ToolButtonStyle.ToolButtonTextOnly))

        self._act_icons_text = self._tb_menu.addAction(tr("menu.icons_and_text"))
        self._act_icons_text.setCheckable(True)
        self._act_icons_text.setActionGroup(style_group)
        self._act_icons_text.triggered.connect(
            lambda: self._set_toolbar_button_style(Qt.ToolButtonStyle.ToolButtonTextUnderIcon))

        # Sync checkmarks when menu is about to show
        self._tb_menu.aboutToShow.connect(self._update_toolbar_menu)

        # ── Filter-Panel (Toggle) ─────────────────────────────────
        self._act_filter_panel = vm.addAction(tr("menu.filter_panel"))
        self._act_filter_panel.setCheckable(True)
        self._act_filter_panel.setChecked(False)
        self._act_filter_panel.setShortcut(QKeySequence("Ctrl+F"))
        self._act_filter_panel.triggered.connect(self._on_toggle_filter_panel)

        # ── Log (Toggle) ──────────────────────────────────────────
        self._act_log = vm.addAction(tr("menu.log"))
        self._act_log.setCheckable(True)
        self._act_log.setChecked(False)  # default_collapsed=True
        self._act_log.triggered.connect(self._on_toggle_log)

        # ════════════════════════════════════════════════════════════════
        # 3. WERKZEUGE
        # ════════════════════════════════════════════════════════════════
        tm = menubar.addMenu(tr("menu.tools"))

        act = tm.addAction(tr("menu.executables"))
        act.setShortcut(QKeySequence("Ctrl+E"))
        act.triggered.connect(self._on_menu_executables)

        tm.addSeparator()

        self._act_reshade = tm.addAction(tr("menu.reshade_wizard"))
        self._act_reshade.triggered.connect(self._on_reshade_wizard)

        tm.addSeparator()

        act = tm.addAction(tr("menu.settings"))
        act.setShortcut(QKeySequence("Ctrl+S"))
        act.triggered.connect(self._on_menu_settings)

        # ════════════════════════════════════════════════════════════════
        # 4. HILFE
        # ════════════════════════════════════════════════════════════════
        hm = menubar.addMenu(tr("menu.help"))

        act = hm.addAction(tr("menu.help_item"))
        act.setShortcut(QKeySequence("Ctrl+H"))
        act.triggered.connect(self._on_menu_help)

        act = hm.addAction(tr("menu.documentation"))
        act.triggered.connect(
            lambda: host_open_url("https://github.com/Marc1326/Anvil-Organizer/wiki")
        )

        act = hm.addAction(tr("menu.report_issue"))
        act.triggered.connect(
            lambda: host_open_url("https://github.com/Marc1326/Anvil-Organizer/issues")
        )

        hm.addSeparator()

        # Die Pruefung arbeitet ueber git -- in Paketen (Flatpak, AUR, AppImage)
        # taete der Eintrag nichts
        from anvil.core.update_checker import is_git_checkout
        if is_git_checkout():
            act = hm.addAction(tr("menu.check_updates"))
            act.triggered.connect(lambda checked=False: self._update_checker.check())

        act = hm.addAction(tr("menu.about_anvil"))
        act.triggered.connect(self._on_about)

        act = hm.addAction(tr("menu.about_qt"))
        act.triggered.connect(self._on_about_qt)

        # Titelzeile wie im Handoff: Instanz-Dropdown mittig,
        # Benachrichtigungen rechts
        self._instance_dropdown = InstanceDropdown(
            self.instance_manager, self.icon_manager)
        self._instance_dropdown.instance_selected.connect(
            self._switch_instance_with_overlay)
        self._instance_dropdown.new_instance_requested.connect(
            self._on_dropdown_new_instance)
        self._instance_dropdown.manager_requested.connect(
            self._on_manage_instances)
        self._title_notif_btn = NotificationButton()
        self._title_notif_btn.setObjectName("titleNotifBtn")
        self._title_notif_btn.setText(tr("status.notifications"))
        self._title_notif_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._title_notif_btn.clicked.connect(
            self._on_title_notifications_clicked)
        self._title_theme_btn = QToolButton()
        self._title_theme_btn.setObjectName("titleThemeBtn")
        self._title_theme_btn.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._title_theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._title_theme_btn.clicked.connect(self._on_title_theme_toggle)
        self._update_title_theme_btn()
        self._title_span = TitleBarSpan(
            menubar, self._instance_dropdown, self._title_notif_btn,
            self._title_theme_btn)
        self._switch_overlay = SwitchOverlay(self)

    # ── Icon size constants ─────────────────────────────────────────

    _ICON_SIZES = [QSize(24, 24), QSize(32, 32), QSize(42, 36)]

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
        self._reload_mod_list()
        self.statusBar().showMessage(tr("status.mod_list_reloaded"), 3000)

    def _on_toggle_filter_panel(self, checked: bool) -> None:
        """Ansicht → Filter-Panel (Menu action / Strg+F)."""
        self._filter_panel.set_open(checked)
        self._act_filter_panel.blockSignals(True)
        self._act_filter_panel.setChecked(checked)
        self._act_filter_panel.blockSignals(False)

    def _on_toggle_log(self, checked: bool) -> None:
        """Ansicht → Log (Toggle) — sync with CollapsibleSectionBar."""
        self._log_bar.set_collapsed(not checked)

    def _on_log_bar_toggled(self, is_open: bool) -> None:
        """Log bar was clicked — sync menu action."""
        self._act_log.blockSignals(True)
        self._act_log.setChecked(is_open)
        self._act_log.blockSignals(False)

    def _on_toggle_menubar(self, checked: bool) -> None:
        """Ansicht → Toolbars → Menüleiste (Toggle)."""
        self.menuBar().setVisible(checked)

    def _on_toggle_toolbar(self, checked: bool) -> None:
        """Ansicht → Toolbars → Hauptleiste (Toggle)."""
        self._toolbar.setVisible(checked)

    def _on_toggle_statusbar(self, checked: bool) -> None:
        """Ansicht → Toolbars → Statusleiste (Toggle)."""
        self._status_bar.setVisible(checked)

    def _set_toolbar_icon_size(self, idx: int) -> None:
        """Set toolbar icon size: 0=small, 1=medium, 2=large."""
        size = self._ICON_SIZES[idx]
        self._toolbar.setIconSize(size)

    def _set_toolbar_button_style(self, style: Qt.ToolButtonStyle) -> None:
        """Set toolbar button style."""
        self._toolbar.setToolButtonStyle(style)
        # Qt propagiert den Stil nur auf addAction()-Buttons — unsere
        # Buttons kommen per addWidget() und brauchen ihn einzeln.
        install_btn = getattr(self._toolbar, "install_btn", None)
        for btn in self._toolbar.findChildren(QToolButton):
            if btn is install_btn or btn.objectName().startswith("qt_"):
                continue
            btn.setToolButtonStyle(style)

    def _update_toolbar_menu(self) -> None:
        """Sync checkmarks with actual widget state."""
        self._act_menubar.setChecked(self.menuBar().isVisible())
        self._act_toolbar.setChecked(self._toolbar.isVisible())
        self._act_statusbar.setChecked(self._status_bar.isVisible())

        cur_size = self._toolbar.iconSize()
        self._act_small_icons.setChecked(cur_size == self._ICON_SIZES[0])
        self._act_medium_icons.setChecked(cur_size == self._ICON_SIZES[1])
        self._act_large_icons.setChecked(cur_size == self._ICON_SIZES[2])

        cur_style = self._toolbar.toolButtonStyle()
        self._act_icons_only.setChecked(cur_style == Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._act_text_only.setChecked(cur_style == Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._act_icons_text.setChecked(cur_style == Qt.ToolButtonStyle.ToolButtonTextUnderIcon)

    def keyPressEvent(self, event):
        """Forward to super (Alt handling moved to eventFilter)."""
        super().keyPressEvent(event)


    def _on_menu_executables(self) -> None:
        """Werkzeuge → Executables... (Strg+E)."""
        from anvil.widgets.executables_dialog import ExecutablesDialog
        dlg = ExecutablesDialog(self)
        _center_on_parent(dlg)
        dlg.exec()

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
        accepted = dlg.exec() == SettingsDialog.DialogCode.Accepted
        if accepted:
            self._apply_keep_deployed_change(was_keeping)
        # Re-read API key (SSO/manual entry saves immediately, even before OK)
        new_key = SettingsDialog.load_api_key()
        if new_key:
            self._nexus_api.set_api_key(new_key)
            self._status_bar.update_api_status(logged_in=True)
        else:
            self._nexus_api.set_api_key("")
            self._status_bar.update_api_status(logged_in=False)
        if accepted:
            # Theme + Farben final anwenden — konsequent auf App-Ebene,
            # damit Vorschau und finaler Zustand identisch wirken.
            saved_theme = self._settings().value("style/theme", default_theme())
            accent, density = style_prefs(self._settings())
            apply_theme(QApplication.instance(), saved_theme,
                        accent=accent, density=density,
                        pair=pair_pref(self._settings()))
            # Altes Fenster-Stylesheet entfernen — es würde das App-QSS überdecken
            self.setStyleSheet("")
            # Ansichts-Einstellungen neu anwenden
            self._restore_view_settings()
            # Apply API counter visibility immediately
            hidden = self._settings().value("Nexus/hide_api_counter", False, type=bool)
            self._status_bar.set_api_counter_visible(not hidden)
            # Reload current instance to apply changed paths
            if self.instance_manager.current_instance():
                self.switch_instance(self.instance_manager.current_instance())

    def _on_menu_help(self) -> None:
        """Hilfe → Hilfe (Strg+H)."""
        host_open_url("https://github.com/Marc1326/Anvil-Organizer")

    def _clear_modindex_cache(self) -> None:
        """Clear the mod file index cache and trigger a full re-scan."""
        if self._mod_index is not None:
            self._mod_index.clear()
            self.statusBar().showMessage(tr("status.modindex_cleared"), 3000)

    # ── Other slots ───────────────────────────────────────────────────

    def _on_about(self):
        QMessageBox.about(self, tr("menu.about_anvil"), tr("dialog.about_text", version=APP_VERSION))

    def _on_about_qt(self):
        """Hilfe → Über Qt (vollständig übersetzt)."""
        from PySide6.QtCore import qVersion
        text = tr("dialog.about_qt_text", version=qVersion())
        QMessageBox.about(self, tr("menu.about_qt"), text)
