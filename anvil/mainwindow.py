"""Hauptfenster: Menü, Toolbar, Profil-Leiste, Splitter 65:35, Statusbar."""

from __future__ import annotations

from pathlib import Path

import configparser
import fnmatch
import json
import os
import re
import shutil
import sys
import threading
import time

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QToolButton,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QSplitter,
    QStackedWidget,
    QMessageBox,
    QFileDialog,
    QDialog,
    QMenu,
    QTextEdit,
    QDialogButtonBox,
    QLineEdit,
    QLabel,
    QPushButton,
    QFrame,
    QInputDialog,
)
from PySide6.QtCore import Qt, QModelIndex, QSettings, QThread, QTimer, QSize
from PySide6.QtGui import QActionGroup, QIcon, QKeySequence

from anvil.core.subprocess_env import clean_subprocess_env, host_popen, host_open_url, host_open_path
from anvil.core.ui_helpers import _center_on_parent, get_text_input
from anvil.styles.dark_theme import (
    apply_theme, default_theme, migrate_theme_settings, style_prefs,
)
from anvil.widgets.toolbar import create_toolbar
from anvil.widgets.profile_bar import ProfileBar
from anvil.widgets.mod_list import ModListView
from anvil.widgets.collapsible_bar import CollapsibleSectionBar
from anvil.widgets.filter_panel import FilterPanel
from anvil.widgets.game_panel import GamePanel, GAME_RUNNING, PANEL_MIN_WIDTH
from anvil.widgets.status_bar import StatusBarWidget
from anvil.widgets.toast import Toast
from anvil.core.backup_io import RestoreError, create_backup_zip, restore_backup_zip
from anvil.dialogs import ModDetailDialog
from anvil.dialogs.quick_install_dialog import QuickInstallDialog
from anvil.dialogs.query_overwrite_dialog import QueryOverwriteDialog, OverwriteAction
from anvil.plugins.plugin_loader import PluginLoader
from anvil.core.base_dir import anvil_base_paths
from anvil.core.case_paths import CaseIndex
from anvil.core.instance_manager import InstanceManager
from anvil.core.instance_paths import (
    InstancePaths,
    StorageComponentStatus,
    resolve_instance_paths,
    unavailable_configured_storage,
)
from anvil.core.profile_name import is_valid_profile_name, safe_profile_directory
from anvil.core.profile_settings import (
    clear_owner, local_inis_enabled, rename_owner, save_to_owner,
    switch_profile_settings,
)
from anvil.core.icon_manager import IconManager
from anvil.core.mod_entry import ModEntry, scan_mods_directory
from anvil.core.mod_installer import ModInstaller, SUPPORTED_EXTENSIONS
from anvil.core.fomod_parser import (
    detect_fomod, detect_fomod_script, parse_fomod, parse_fomod_info,
    collect_fomod_files, assemble_fomod_files,
    save_fomod_choices, load_fomod_choices,
)
from anvil.dialogs.fomod_dialog import FomodDialog
from anvil.core.mod_list_io import (
    read_active_mods, write_active_mods,
    read_global_modlist, write_global_modlist, ensure_global_modlist,
    rename_mod_globally, remove_mod_globally,
    merge_hidden_order, catch_all_position, separator_label,
)
from anvil.core.categories import CategoryManager
from anvil.version import APP_VERSION
from anvil.core.update_checker import UpdateChecker
from anvil.core.notification_center import NotificationCenter
from anvil.core.nexus_api import NexusAPI
from anvil.core.nxm_handler import parse_nxm_url, is_collection_nxm, get_nxm_arg
from anvil.core.desktop_shortcut import get_launch_instance_arg
from anvil.core.conflict_scanner import ConflictScanner
from anvil.core.modindex import ModIndex
from anvil.core.lspk_parser import LSPKReader
from anvil.models.mod_list_model import mod_entry_to_row, COL_COUNT
from anvil.core.mod_groups import GroupManager
from anvil.widgets.instance_wizard import CreateInstanceWizard
from anvil.widgets.instance_dropdown import InstanceDropdown, TitleBarSpan
from anvil.widgets.switch_overlay import SwitchOverlay
from anvil.widgets.notification_panel import NotificationButton, NotificationPanel
from anvil.widgets.log_panel import LogPanel
from anvil.core import framework_state
from anvil.core.translator import tr


""" Anzeige und Deployer muessen dieselbe Frage gleich beantworten --
sonst zeigt die Liste eine gewoehnliche Mod und der Deployer rollt sie
trotzdem aus. Genau das war jahrelang der Fall. """
from anvil.core.mod_deployer import matches_direct_install as _matches_direct_install

from anvil._mainwindow.helpers import (
    _PRESET_SEP_COLOR,
    _NUR_BEIWERK,
    _NUR_BEIWERK_NAMEN,
    _MAIN_HANDLE_MODERN,
    _has_installable_content,
    _path_matches,
    _ensure_list,
    _server_id,
    _CenteredClearLineEdit,
    _first_unavailable_storage,
    _active_instance_paths,
)
from anvil._mainwindow.menus import _MenusMixin
from anvil._mainwindow.storage import _StorageMixin
from anvil._mainwindow.tools import _ToolsMixin
from anvil._mainwindow.view_state import _ViewStateMixin
from anvil._mainwindow.instances import _InstancesMixin
from anvil._mainwindow.modlist import _ModlistMixin
from anvil._mainwindow.presets import _PresetsMixin
from anvil._mainwindow.separators import _SeparatorsMixin
from anvil._mainwindow.groups import _GroupsMixin
from anvil._mainwindow.frameworks import _FrameworksMixin
from anvil._mainwindow.framework_menu import _FrameworkMenuMixin
from anvil._mainwindow.conflicts import _ConflictsMixin
from anvil._mainwindow.bg3 import _Bg3Mixin
from anvil._mainwindow.game_start import _GameStartMixin
from anvil._mainwindow.install import _InstallMixin
from anvil._mainwindow.mod_context_menu import _ModContextMenuMixin
from anvil._mainwindow.folders import _FoldersMixin
from anvil._mainwindow.backup import _BackupMixin
from anvil._mainwindow.profiles import _ProfilesMixin
from anvil._mainwindow.mod_actions import _ModActionsMixin
from anvil._mainwindow.import_export import _ImportExportMixin
from anvil._mainwindow.categories import _CategoriesMixin
from anvil._mainwindow.nexus_query import _NexusQueryMixin
from anvil._mainwindow.nexus import _NexusMixin
from anvil._mainwindow.notifications import _NotificationsMixin


class MainWindow(
    _MenusMixin,
    _StorageMixin,
    _ToolsMixin,
    _ViewStateMixin,
    _InstancesMixin,
    _ModlistMixin,
    _PresetsMixin,
    _SeparatorsMixin,
    _GroupsMixin,
    _FrameworksMixin,
    _FrameworkMenuMixin,
    _ConflictsMixin,
    _Bg3Mixin,
    _GameStartMixin,
    _InstallMixin,
    _ModContextMenuMixin,
    _FoldersMixin,
    _BackupMixin,
    _ProfilesMixin,
    _ModActionsMixin,
    _ImportExportMixin,
    _CategoriesMixin,
    _NexusQueryMixin,
    _NexusMixin,
    _NotificationsMixin,
    QMainWindow,
):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Anvil Organizer v{APP_VERSION}")
        from anvil.core.resource_path import get_anvil_base
        logo_path = get_anvil_base() / "resources" / "logo.svg"
        self.setWindowIcon(QIcon(str(logo_path)))
        self.setMinimumSize(1000, 650)
        self.resize(1200, 750)
        # Theme aus QSettings laden — auf QApplication-Ebene, NICHT aufs Fenster:
        # ein Fenster-Stylesheet würde die Live-Vorschau (App-Ebene) überdecken.
        # Alte Theme-Namen vorher auf Anvil Dunkel umstellen.
        migrate_theme_settings(self._settings())
        saved_theme = self._settings().value("style/theme", default_theme())
        accent, density = style_prefs(self._settings())
        apply_theme(QApplication.instance(), saved_theme,
                    accent=accent, density=density)

        # ── Plugin-System ─────────────────────────────────────────────
        self.plugin_loader = PluginLoader()
        self.plugin_loader.load_plugins()

        # ── Instanz-System ────────────────────────────────────────────
        self.instance_manager = InstanceManager()
        self.icon_manager = IconManager()

        self._toolbar = create_toolbar(self)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self._toolbar)
        self._toolbar.installEventFilter(self)
        self.installEventFilter(self)  # Alt-key recovery for menubar
        self._build_menu_bar()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # Profil-Leiste NUR ueber der linken Seite, nicht ueber die ganze Breite
        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setObjectName("mainSplitter")
        splitter = self._splitter
        left_pane = QWidget()
        left_layout = QVBoxLayout(left_pane)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        self._profile_bar = ProfileBar(self)
        self._profile_bar.collapse_all_requested.connect(self._collapse_all_separators)
        self._profile_bar.expand_all_requested.connect(self._expand_all_separators)
        self._profile_bar.reload_requested.connect(self._on_menu_refresh)
        self._profile_bar.export_import_requested.connect(self._open_export_import)
        self._profile_bar.install_mod_requested.connect(self._on_install_mod)
        self._profile_bar.create_separator_requested.connect(self._ctx_create_separator)
        self._profile_bar.enable_all_requested.connect(lambda: self._ctx_enable_all(True))
        self._profile_bar.disable_all_requested.connect(lambda: self._ctx_enable_all(False))
        # export_import_requested ist oben verbunden
        self._profile_bar.profile_create_confirmed.connect(self._on_profile_created)
        self._profile_bar.profile_create_rejected.connect(
            self._on_profile_create_rejected
        )
        self._profile_bar.profile_renamed.connect(self._on_profile_renamed)
        self._profile_bar.profile_changed.connect(self._on_profile_changed)
        self._profile_bar.profile_delete_requested.connect(self._on_profile_deleted)
        self._profile_bar.profiles_reordered.connect(self._on_profiles_reordered)
        left_layout.addWidget(self._profile_bar)

        # ── Mod-Suche ──
        self._mod_search = _CenteredClearLineEdit()
        self._mod_search.setPlaceholderText(tr("filter.search_placeholder"))
        self._mod_search.setClearButtonEnabled(True)
        self._mod_search.textChanged.connect(self._on_filter_changed)

        self._mod_list_view = ModListView()
        self._mod_list_view._tree.doubleClicked.connect(self._on_mod_double_click)
        self._mod_list_view.context_menu_requested.connect(self._on_mod_context_menu)

        # Stacked widget: standard mod list (index 0) / BG3 mod list (index 1)
        self._mod_list_stack = QStackedWidget()
        self._mod_list_stack.addWidget(self._mod_list_view)

        # Wrapper: Suche + ModList (nur über Mod-Liste, nicht über FilterPanel)
        mod_list_wrapper = QWidget()
        mod_list_layout = QVBoxLayout(mod_list_wrapper)
        mod_list_layout.setContentsMargins(0, 0, 0, 0)
        mod_list_layout.setSpacing(4)
        mod_list_layout.addWidget(self._mod_search)
        mod_list_layout.addWidget(self._mod_list_stack)

        # Hinweis, wenn die Reihenfolge fuer gepackte Archive nichts
        # bewirkt. Sitzt unter dem Stapel, also ausserhalb der Bereiche
        # fuer Presets und Frameworks -- deren Leisten zu ziehen darf die
        # Zeile nicht zerquetschen.
        self._order_hint = QWidget()
        self._order_hint.setObjectName("orderScopeHint")
        hint_layout = QHBoxLayout(self._order_hint)
        hint_layout.setContentsMargins(4, 0, 4, 0)
        hint_layout.setSpacing(6)
        self._order_hint_label = QLabel()
        self._order_hint_label.setWordWrap(True)
        hint_layout.addWidget(self._order_hint_label, 1)
        self._order_hint_close = QToolButton()
        self._order_hint_close.setText("×")
        self._order_hint_close.setToolTip(tr("order_scope.hide"))
        self._order_hint_close.setAutoRaise(True)
        self._order_hint_close.clicked.connect(
            lambda checked=False: self._hide_order_hint(),
        )
        hint_layout.addWidget(self._order_hint_close, 0)
        self._order_hint.setVisible(False)
        mod_list_layout.addWidget(self._order_hint)

        # ── FilterPanel + ModList ────────────────────────────────────
        self._filter_panel = FilterPanel()
        self._filter_panel.filter_changed.connect(self._on_filter_changed)
        self._filter_panel.nexus_load_requested.connect(self._on_nexus_load_requested)

        self._filter_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._filter_splitter.addWidget(self._filter_panel)
        self._filter_splitter.addWidget(mod_list_wrapper)
        self._filter_splitter.setStretchFactor(0, 0)
        self._filter_splitter.setStretchFactor(1, 1)
        self._filter_splitter.setSizes([220, 560])
        self._filter_splitter.setChildrenCollapsible(False)
        self._filter_panel.set_splitter(self._filter_splitter)

        left_layout.addWidget(self._filter_splitter)

        # BG3 mod list (lazy-created when needed)
        self._bg3_mod_list: None = None  # BG3ModListView, created on demand
        self._bg3_installer = None       # BG3ModInstaller, cached
        self._mod_index: ModIndex | None = None  # Central file index cache
        splitter.addWidget(left_pane)
        self._game_panel = GamePanel()
        splitter.addWidget(self._game_panel)
        splitter.setSizes([780, 420])
        main_layout.addWidget(splitter)

        # ── Lock-Overlay (Game Running Lock) ─────────────────────────
        # Overlay-Widget as child of central — NOT in the layout.
        # Floats centered over the UI without shifting anything.
        self._lock_overlay = QFrame(central)
        self._lock_overlay.setObjectName("game_lock_overlay")
        self._lock_overlay.setFixedSize(420, 120)
        overlay_layout = QVBoxLayout(self._lock_overlay)
        overlay_layout.setContentsMargins(20, 16, 20, 16)
        overlay_layout.setSpacing(12)
        self._lock_label = QLabel()
        self._lock_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lock_label.setWordWrap(True)
        overlay_layout.addWidget(self._lock_label)
        self._unlock_btn = QPushButton(tr("status.game_lock.unlock_button"))
        self._unlock_btn.setFixedWidth(160)
        self._unlock_btn.clicked.connect(lambda checked=False: self._on_unlock_clicked())
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(self._unlock_btn)
        btn_layout.addStretch()
        overlay_layout.addLayout(btn_layout)
        self._lock_overlay.setVisible(False)
        self._lock_overlay.raise_()

        # ── Log-Panel (collapsible section with card-style panel) ───────
        self._log_container = QWidget()
        self._log_container.setMinimumHeight(28)
        self._log_container.setMaximumHeight(232)  # 28 bar + 204 LogPanel
        log_layout = QVBoxLayout(self._log_container)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_layout.setSpacing(0)

        self._log_panel = LogPanel()
        self._log_panel.setMaximumHeight(204)

        self._log_bar = CollapsibleSectionBar(
            "Log",
            "log",
            self._log_panel,
            container=self._log_container,
            default_collapsed=True,
            max_expanded_height=232,
        )
        self._log_bar.toggled.connect(self._on_log_bar_toggled)
        log_layout.addWidget(self._log_bar)
        log_layout.addWidget(self._log_panel)
        main_layout.addWidget(self._log_container)

        self._status_bar = StatusBarWidget(self)
        self.setStatusBar(self._status_bar)

        # ── Restore view settings (toolbar size, visibility, etc.) ────
        self._restore_view_settings()

        # ── Category manager ────────────────────────────────────────────
        self._category_manager = CategoryManager()
        self._filter_panel.set_category_manager(self._category_manager)
        from anvil.core.properties import PropertyManager
        self._property_manager = PropertyManager()
        self._filter_panel.set_property_manager(self._property_manager)

        # ── Group manager ──────────────────────────────────────────────
        self._group_manager = GroupManager()
        self._mod_list_view.set_group_manager(self._group_manager)

        # ── Nexus API ────────────────────────────────────────────────
        self._nexus_api = NexusAPI(self)
        from anvil.widgets.settings_dialog import SettingsDialog
        saved_key = SettingsDialog.load_api_key()
        if saved_key:
            self._nexus_api.set_api_key(saved_key)
            self._status_bar.update_api_status(logged_in=True)
        hidden = self._settings().value("Nexus/hide_api_counter", False, type=bool)
        self._status_bar.set_api_counter_visible(not hidden)
        self._nexus_api.request_finished.connect(self._on_nexus_response)
        self._nexus_api.request_error.connect(self._on_nexus_error)
        self._nexus_api.rate_limit_updated.connect(self._update_api_status)
        self._game_panel.set_nexus_api_available(self._nexus_api.has_api_key())

        # ── Mod state ─────────────────────────────────────────────────
        self._current_mod_entries = []
        self._preset_namen: set[str] = set()
        self._stray_preset_namen: dict[str, set] = {}
        self._stray_presets_of: dict[str, list[str]] = {}
        self._pending_query_path: Path | None = None
        self._pending_dl_query_path: str | None = None
        self._fw_query_queue: list[tuple[str, int]] = []
        self._update_check_queue: list = []
        self._update_check_slug: str = ""
        self._pending_update_check = None
        self._fw_query_slug: str = ""
        self._fw_query_total: int = 0
        self._fw_query_done: int = 0
        self._fw_query_success: int = 0
        self._fw_query_errors: int = 0
        self._fw_query_active: bool = False
        self._pending_fw_query_name: str = ""
        self._current_profile_path: Path | None = None
        self._current_instance_path: Path | None = None
        self._current_instance_paths: InstancePaths | None = None
        self._current_downloads_path: Path | None = None
        self._current_plugin = None  # Active game plugin
        self._current_game_path: Path | None = None

        # Connect model signals for persistence
        model = self._mod_list_view.source_model()
        model.mod_toggled.connect(self._on_mod_toggled)
        model.mods_reordered.connect(self._on_mods_reordered)
        self._mod_list_view.archives_dropped.connect(
            self._on_archives_dropped, Qt.ConnectionType.QueuedConnection,
        )
        self._mod_list_view.archives_dropped_at.connect(
            self._on_archives_dropped_at, Qt.ConnectionType.QueuedConnection,
        )
        self._mod_list_view.fw_context_menu_requested.connect(self._on_fw_context_menu)
        self._mod_list_view.fw_archives_dropped.connect(self._on_fw_archives_dropped)
        self._mod_list_view.fw_active_toggle.connect(self._on_fw_active_toggle)
        self._mod_list_view.preset_toggled.connect(self._on_preset_toggled)
        self._mod_list_view.preset_context_menu_requested.connect(
            self._on_preset_context_menu)
        self._mod_list_view.reorder_blocked.connect(
            lambda: self.statusBar().showMessage(tr("status.modlist_sort_locked"), 5000))
        self._game_panel.downloads_scanned.connect(
            self._mod_list_view.source_model().set_archive_stats)
        self._game_panel.reorder_blocked.connect(
            lambda: self.statusBar().showMessage(tr("status.plugins_sort_locked"), 5000))
        self._game_panel.install_requested.connect(self._on_downloads_install)
        self._game_panel.start_requested.connect(self._on_start_game)
        self._game_panel.custom_start_requested.connect(self._on_custom_tool_start)
        self._game_panel.game_started.connect(self._on_game_started)
        self._game_panel.game_stopped.connect(self._unlock_ui)
        self._game_panel.set_predeploy_hook(self._predeploy_for_launch)

        self._game_panel.dl_query_info_requested.connect(self._on_dl_query_info)

        # ── Deferred tab column restore ───────────────────────────────
        self._restored_tabs: set[int] = set()
        self._game_panel._tabs.currentChanged.connect(self._on_tab_changed)

        # Debounce timer for auto-redeploy after mod changes
        self._redeploy_timer = QTimer()
        self._redeploy_timer.setSingleShot(True)
        self._redeploy_timer.setInterval(500)
        self._redeploy_timer.timeout.connect(self._do_redeploy)

        # ── Game Running Lock ─────────────────────────────────────────
        self._game_running: bool = False

        # ── Framework Auto-Re-Lock (5-min unlock-box) ─────────────────
        self._fw_relock_timer = QTimer(self)
        self._fw_relock_timer.setInterval(30_000)  # 30s check interval
        self._fw_relock_timer.timeout.connect(self._fw_relock_tick)
        self._fw_relock_timer.start()

        # Die Glocke muss stehen, bevor die erste Instanz geladen wird --
        # schon beim Aufbau der Liste koennen Meldungen anfallen.
        self._notification_center = NotificationCenter(self)
        self._notification_center.changed.connect(self._on_notifications_changed)

        # Ein einziger Timer statt QTimer.singleShot: bei zwei schnellen
        # Instanzwechseln stapelten sich sonst zwei Aufraeum-Dialoge.
        self._tidy_timer = QTimer(self)
        self._tidy_timer.setSingleShot(True)
        self._tidy_timer.timeout.connect(self._offer_tidy_catch_all)

        # ── Erster Start / Instanz laden ──────────────────────────────
        # Locke Frameworks in ALLEN Instanzen bevor die aktuelle geladen wird
        self._fw_relock_startup_scan()
        self._check_first_start()

        # App-weiter Event-Filter für ContextMenu-Events (Wayland-Kompatibilität)
        QApplication.instance().installEventFilter(self)

        # ── Benachrichtigungen (Glocken-Button) ─────────────────────
        self._game_panel.deploy_gaps.connect(self._on_deploy_gaps)
        # Download-Ereignisse als Quellen anbinden (zusätzlich zur game_panel-Logik)
        dm = self._game_panel.download_manager()
        dm.download_finished.connect(self._on_notify_download_finished)
        dm.download_error.connect(self._on_notify_download_error)

        # ── Update-Check (im Hintergrund, 3s nach Start) ────────────
        self._update_checker = UpdateChecker(self)
        self._update_checker.update_available.connect(self._on_update_available)
        self._update_checker.update_applied.connect(self._on_update_applied)
        self._update_checker.update_progress.connect(self._on_update_progress)
        QTimer.singleShot(3000, self._update_checker.check)
