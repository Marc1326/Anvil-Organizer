"""Hauptfenster: Werkzeugleiste, Aufbau je nach Design, Statusleiste.

Anvil Dunkel/Hell: gewohnter Aufbau mit Menüleiste, Profil-Reiter und
Spiel-Seitenleiste (layout_classic.py). Anvil Cyberpunk und Cyber-Red: Aufbau
mit Kästen nach Entwurf A (layout.py). Gewählt wird beim Start nach dem gespeicherten
Design.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QApplication, QMainWindow
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon

from anvil.styles.cyber_red import variant_pref
from anvil.styles.dark_theme import (
    apply_theme, default_theme, migrate_theme_settings, pair_pref, style_prefs,
)
from anvil.styles.layout_mode import LAYOUT_CLASSIC, layout_for_theme, set_active_layout
from anvil.widgets.toolbar import create_toolbar
from anvil.widgets.status_bar import StatusBarWidget
from anvil.plugins.plugin_loader import PluginLoader
from anvil.core.instance_manager import InstanceManager
from anvil.core.instance_paths import InstancePaths
from anvil.core import phone_helper
from anvil.core.icon_manager import IconManager
from anvil.core.categories import CategoryManager
from anvil.version import APP_VERSION
from anvil.core.update_checker import UpdateChecker
from anvil.core.notification_center import NotificationCenter
from anvil.core.nexus_api import NexusAPI
from anvil.core.modindex import ModIndex
from anvil.core.mod_groups import GroupManager
from anvil.core.translator import tr


""" Anzeige und Deployer muessen dieselbe Frage gleich beantworten --
sonst zeigt die Liste eine gewoehnliche Mod und der Deployer rollt sie
trotzdem aus. Genau das war jahrelang der Fall. """
from anvil.core.mod_deployer import matches_direct_install as _matches_direct_install  # noqa: F401

from anvil._mainwindow.helpers import (  # noqa: F401
    _PRESET_SEP_COLOR,
    _has_installable_content,
    _path_matches,
    _CenteredClearLineEdit,  # noqa: F401
    _first_unavailable_storage,
)
from anvil._mainwindow.menus import _MenusMixin
from anvil._mainwindow.menus_classic import _ClassicMenusMixin
from anvil._mainwindow.layout import _LayoutMixin
from anvil._mainwindow.layout_classic import _ClassicLayoutMixin
from anvil._mainwindow.layout_switch import _LayoutSwitchMixin
from anvil._mainwindow.storage import _StorageMixin
from anvil._mainwindow.storage_missing import _StorageMissingMixin
from anvil._mainwindow.search import _SearchMixin
from anvil._mainwindow.tools import _ToolsMixin
from anvil._mainwindow.view_state import _ViewStateMixin
from anvil._mainwindow.instances import _InstancesMixin
from anvil._mainwindow.modlist import _ModlistMixin
from anvil._mainwindow.presets import _PresetsMixin
from anvil._mainwindow.wardrobe import _WardrobeMixin
from anvil._mainwindow.translations import _TranslationsMixin
from anvil._mainwindow.translation_follow import _TranslationFollowMixin
from anvil._mainwindow.wardrobe_sync import _WardrobeSyncMixin
from anvil._mainwindow.wardrobe_groups import _WardrobeGroupsMixin
from anvil._mainwindow.wardrobe_install import _WardrobeInstallMixin
from anvil._mainwindow.weave_new import _WeaveNewMixin
from anvil._mainwindow.profile_groups import _ProfileGroupsMixin
from anvil._mainwindow.wardrobe_addons import _WardrobeAddonsMixin
from anvil._mainwindow.body_choice import _BodyChoiceMixin
from anvil._mainwindow.body_buttons import _BodyButtonsMixin
from anvil._mainwindow.shared import _SharedModsMixin
from anvil._mainwindow.owners import _ModOwnersMixin
from anvil._mainwindow.default_normal import _DefaultNormalMixin
from anvil._mainwindow.multi_profile import _MultiProfileMixin
from anvil._mainwindow.coupling import _CouplingMixin
from anvil._mainwindow.main_profile import _MainProfileMixin
from anvil._mainwindow.body_sleep import _BodySleepMixin
from anvil._mainwindow.body_lists import _BodyListsMixin
from anvil._mainwindow.body_view import _BodyViewMixin
from anvil._mainwindow.wardrobe_profile import _WardrobeProfileMixin
from anvil._mainwindow.wardrobe_ids import _WardrobeIdsMixin
from anvil._mainwindow.wardrobe_pane_main import _WardrobePaneMainMixin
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
from anvil._mainwindow.updates import _UpdatesMixin
from anvil._mainwindow.updates_batch import _UpdatesBatchMixin
from anvil._mainwindow.fw_updates import _FwUpdatesMixin
from anvil._mainwindow.game_patch import _GamePatchMixin
from anvil._mainwindow.game_patch_logs import _GamePatchLogsMixin
from anvil._mainwindow.crash_help import _CrashHelpMixin
from anvil._mainwindow.crash_new_mod import _CrashNewModMixin
from anvil._mainwindow.crash_order import _CrashOrderMixin
from anvil._mainwindow.crash_scripts import _CrashScriptsMixin
from anvil._mainwindow.collections import _CollectionsMixin
from anvil._mainwindow.collection_install import _CollectionInstallMixin
from anvil._mainwindow.notifications import _NotificationsMixin
from anvil._mainwindow.mod_picture import _ModPictureMixin
from anvil._mainwindow.mod_window import _ModWindowMixin
from anvil._mainwindow.search_places import _SearchPlacesMixin
from anvil._mainwindow.phone_helper import CLEAN_UP_S, _PhoneHelperMixin


class MainWindow(
    _MenusMixin,
    _ClassicMenusMixin,
    _LayoutMixin,
    _ClassicLayoutMixin,
    _LayoutSwitchMixin,
    _StorageMixin,
    _StorageMissingMixin,
    _SearchMixin,
    _ToolsMixin,
    _ViewStateMixin,
    _InstancesMixin,
    _ModlistMixin,
    _PresetsMixin,
    _WardrobeMixin,
    _TranslationsMixin,
    _TranslationFollowMixin,
    _WardrobeSyncMixin,
    _WardrobeGroupsMixin,
    _WardrobeInstallMixin,
    _WeaveNewMixin,
    _ProfileGroupsMixin,
    _WardrobeAddonsMixin,
    _BodyChoiceMixin,
    _BodyButtonsMixin,
    _SharedModsMixin,
    _CouplingMixin,
    _MainProfileMixin,
    _BodySleepMixin, _BodyListsMixin, _BodyViewMixin, _WardrobeProfileMixin, _WardrobeIdsMixin,
    _WardrobePaneMainMixin,
    _ModOwnersMixin,
    _DefaultNormalMixin,
    _MultiProfileMixin,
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
    _UpdatesMixin,
    _UpdatesBatchMixin,
    _FwUpdatesMixin,
    _GamePatchMixin,
    _GamePatchLogsMixin,
    _CrashHelpMixin,
    _CrashNewModMixin,
    _CrashOrderMixin,
    _CrashScriptsMixin,
    _CollectionsMixin,
    _CollectionInstallMixin,
    _NotificationsMixin,
    _ModPictureMixin,
    _ModWindowMixin,
    _SearchPlacesMixin,
    _PhoneHelperMixin,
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
        # Der Aufbau gilt bis zum nächsten Start, die Farben wechseln live
        self._layout_mode = layout_for_theme(saved_theme)
        self._classic_layout = self._layout_mode == LAYOUT_CLASSIC
        set_active_layout(self._layout_mode)
        accent, density = style_prefs(self._settings())
        apply_theme(QApplication.instance(), saved_theme,
                    accent=accent, density=density,
                    pair=pair_pref(self._settings()),
                    variant=variant_pref(self._settings()))

        # ── Plugin-System ─────────────────────────────────────────────
        self.plugin_loader = PluginLoader()
        self.plugin_loader.load_plugins()

        # ── Instanz-System ────────────────────────────────────────────
        self.instance_manager = InstanceManager()
        self.icon_manager = IconManager()

        self._toolbar = create_toolbar(self, classic=self._classic_layout)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self._toolbar)
        self._toolbar.installEventFilter(self)
        if self._classic_layout:
            self.installEventFilter(self)  # Alt-key recovery for menubar
            self._build_classic_menu_bar()
            self._build_classic_layout()
        else:
            self._build_menu_bar()
            # Kästen nach Entwurf A (layout.py)
            self._build_layout()

        # BG3 mod list (lazy-created when needed)
        self._bg3_mod_list: None = None  # BG3ModListView, created on demand
        self._bg3_installer = None       # BG3ModInstaller, cached
        self._mod_index: ModIndex | None = None  # Central file index cache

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
        self._shared_namen: set[str] = set()
        self._shared_forced: set[str] = set()
        self._owner_hidden: set[str] = set()
        self._owner_block: set[str] = set()
        self._owner_forbidden: set[str] = set()
        self._stray_preset_namen: dict[str, set] = {}
        self._stray_presets_of: dict[str, list[str]] = {}
        self._pending_query_path: Path | None = None
        self._pending_dl_query_path: str | None = None
        self._fw_query_queue: list[tuple[str, int]] = []
        self._updates_worker = None
        self._updates_stopped: list = []
        self._updates_touched: set[str] = set()
        self._updates_queued: set[str] = set()
        self._update_requests: dict[tuple[int, int], str] = {}
        # Framework-Updates: (Mod, Datei) -> Name; ohne Premium nur die Mod
        self._fw_update_requests: dict[tuple[int, int], str] = {}
        self._fw_update_mod_requests: dict[int, tuple[str, float]] = {}
        self._fw_updates_worker = None
        self._fw_updates_stopped: list = []
        self._fw_updates_notified: set = set()  # (Instanz, Name, Version) in der Glocke
        self._update_mod_requests: dict[int, dict[str, float]] = {}
        self._update_found_ids = (0, 0)
        self._update_pending = None
        self._updates_deferred: list = []
        self._install_depth = 0
        self._update_backup = None
        self._update_batch = None
        self._update_skip_archive = False
        self._update_user_skipped = False
        self._fw_query_slug: str = ""
        self._fw_query_total: int = 0
        self._fw_query_done: int = 0
        self._fw_query_success: int = 0
        self._fw_query_errors: int = 0
        self._fw_query_active: bool = False
        self._pending_fw_query_name: str = ""
        # Die Framework-Abfrage fragt das ab, bevor je eine Mod-Abfrage lief
        self._batch_query_active: bool = False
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
        self._mod_list_view.update_clicked.connect(self._update_symbol_clicked)
        self._mod_list_view.preset_context_menu_requested.connect(
            self._on_preset_context_menu)
        self._mod_list_view.reorder_blocked.connect(
            lambda: self.statusBar().showMessage(tr("status.modlist_sort_locked"), 5000))
        self._mod_list_view.filter_hint.closed.connect(self._search_list_off)
        self._mod_list_view.filter_hint.place_clicked.connect(self._search_open_place)
        self._mod_list_view.wardrobe.bar.toggled.connect(lambda _offen: self._search_places_later())
        self._mod_list_view._proxy_model.entries_changed.connect(self._search_entries_changed)
        self._game_panel.downloads_scanned.connect(
            self._mod_list_view.source_model().set_archive_stats)
        self._game_panel.reorder_blocked.connect(
            lambda: self.statusBar().showMessage(tr("status.plugins_sort_locked"), 5000))
        self._game_panel.install_requested.connect(self._on_downloads_install)
        self._game_panel.install_preset_requested.connect(self._install_presets_as_preset)
        self._game_panel.install_wardrobe_requested.connect(self._install_to_wardrobe)
        self._game_panel.wardrobe_menu_groups = self._wardrobe_download_groups
        # „Als ACU-Preset installieren“ nur im Haupt-Profil
        self._game_panel.preset_menu_allowed = lambda: bool(getattr(self, "_wp_on", lambda: False)())
        self._game_panel.start_requested.connect(self._on_start_game)
        self._game_panel.custom_start_requested.connect(self._on_custom_tool_start)
        self._game_panel.game_started.connect(self._on_game_started)
        self._game_panel.game_stopped.connect(self._unlock_ui)
        self._game_panel.set_predeploy_hook(self._predeploy_for_launch)
        self._game_panel.set_launch_guard(self._launch_allowed)

        self._game_panel.dl_query_info_requested.connect(self._on_dl_query_info)
        if not self._classic_layout:
            self._connect_details_panel()
            self._connect_mod_picture()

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
        # Vor dem Assistenten: legt er die erste Instanz an, ist das kein Update
        self._had_instances_at_start = bool(self.instance_manager.list_instances())
        # Mod-Handy nach einem Absturz mitten im Spiel: vor dem Abhängen der Mods
        phone_helper.clean_up(CLEAN_UP_S)
        self._check_first_start()
        # Erst wenn das Fenster steht -- sonst geht das Fenster vor Anvil auf
        QTimer.singleShot(0, self._maybe_show_whats_new)

        # App-weiter Event-Filter für ContextMenu-Events (Wayland-Kompatibilität)
        QApplication.instance().installEventFilter(self)

        # ── Benachrichtigungen (Glocken-Button) ─────────────────────
        self._game_panel.deploy_gaps.connect(self._on_deploy_gaps)
        # Download-Ereignisse als Quellen anbinden (zusätzlich zur game_panel-Logik)
        dm = self._game_panel.download_manager()
        dm.download_finished.connect(self._on_notify_download_finished)
        dm.download_finished.connect(self._on_update_download_finished)
        dm.download_finished.connect(self._on_fw_update_download_finished)
        dm.download_error.connect(self._on_notify_download_error)

        # ── Update-Check (im Hintergrund, 3s nach Start) ────────────
        self._update_checker = UpdateChecker(self)
        self._update_checker.update_available.connect(self._on_update_available)
        self._update_checker.update_applied.connect(self._on_update_applied)
        self._update_checker.update_progress.connect(self._on_update_progress)
        QTimer.singleShot(3000, self._update_checker.check)
        # ReShade-Shader: höchstens einmal am Tag nach Updates fragen
        QTimer.singleShot(8000, self._check_shader_updates_daily)
