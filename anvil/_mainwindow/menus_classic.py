"""Hauptfenster, gewohnter Aufbau: Menüleiste mit Titelzeile.

Gehört zu den Designs Anvil Dunkel und Anvil Hell (layout_mode). Die
Aktionen selbst (Einstellungen, Hilfe, Neu laden …) stehen in menus.py
und gelten für beide Aufbauten.
"""

from __future__ import annotations

from PySide6.QtWidgets import QToolButton
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QActionGroup, QKeySequence
from anvil.core.subprocess_env import host_open_url
from anvil.widgets.instance_dropdown import InstanceDropdown, TitleBarSpan
from anvil.widgets.switch_overlay import SwitchOverlay
from anvil.widgets.notification_panel import NotificationButton
from anvil.core.translator import tr


class _ClassicMenusMixin:
    # ── Menu bar ───────────────────────────────────────────────────

    def _build_classic_menu_bar(self) -> None:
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

        act = fm.addAction(tr("menu.check_mod_updates"))
        act.triggered.connect(self._on_menu_check_mod_updates)

        act = fm.addAction(tr("menu.get_all_mod_updates"))
        act.triggered.connect(self._updates_get_all)
        self._get_all_updates_actions = [*getattr(self, "_get_all_updates_actions", []), act]
        fm.aboutToShow.connect(self._updates_get_all_refresh)

        act = fm.addAction(tr("menu.install_collection"))
        act.triggered.connect(self._collection_menu)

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
        act_crash = tm.addAction(tr("crash.menu"))
        act_crash.triggered.connect(self._on_crash_help)
        self._crash_help_actions = [*getattr(self, "_crash_help_actions", []), act_crash]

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

    def _on_toggle_menubar(self, checked: bool) -> None:
        """Ansicht → Toolbars → Menüleiste (Toggle)."""
        self.menuBar().setVisible(checked)

    def _on_toggle_toolbar(self, checked: bool) -> None:
        """Ansicht → Toolbars → Hauptleiste (Toggle)."""
        self._toolbar.setVisible(checked)

    def _set_toolbar_icon_size(self, idx: int) -> None:
        """Set toolbar icon size: 0=small, 1=medium, 2=large."""
        size = self._ICON_SIZES[idx]
        self._toolbar.setIconSize(size)

    def _update_classic_toolbar_menu(self) -> None:
        """Häkchen für Menüleiste, Hauptleiste und Symbolgröße."""
        self._act_menubar.setChecked(self.menuBar().isVisible())
        self._act_toolbar.setChecked(self._toolbar.isVisible())
        cur_size = self._toolbar.iconSize()
        self._act_small_icons.setChecked(cur_size == self._ICON_SIZES[0])
        self._act_medium_icons.setChecked(cur_size == self._ICON_SIZES[1])
        self._act_large_icons.setChecked(cur_size == self._ICON_SIZES[2])
