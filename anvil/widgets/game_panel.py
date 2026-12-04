"""Game-Panel — grosses Game-Icon, Tabs, Downloads mit Neu laden."""

from __future__ import annotations

import os
from pathlib import Path

from anvil.core.resource_path import get_anvil_base

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QTabWidget,
    QHeaderView,
    QMenu,
    QFrame,
)

from PySide6.QtGui import QPixmap, QIcon, QColor
from PySide6.QtCore import Qt, QSize, Signal

from anvil.core.download_manager import DownloadManager
from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.styles.header_arrow_style import apply_header_arrow_style
from anvil.widgets._game_panel.helpers import (  # noqa: F401
    _cover_size,
    _Deployer,
    _dlog,
    _download_archive_record,
    _FORCED_LAUNCH_TTL,
    _game_btn_style,
    GAME_RUNNING,
    _GAME_STATE_TTL,
    GAME_STOPPED,
    GAME_UNKNOWN,
    localized_write_error,
    _overlay_stage_root,
    PANEL_MIN_WIDTH,
    TAB_DATA,
    TAB_DOWNLOADS,
    TAB_PLUGINS,
    TAB_SAVES,
    _plugin_write_error_text,
    _QUERY_STATE_TTL,
    _state_of,
    _tune_for_overlay,
)
from anvil.widgets._game_panel.items import (  # noqa: F401
    _DraggableDownloadTable,
    _FOLDER_ROLE,
    _NumericSortItem,
    _PluginOrderTree,
    _sort_title_width,
    _SortKeyTreeItem,
)
from anvil.widgets._game_panel.executables import _ExecutablesMixin
from anvil.widgets._game_panel.deploy import _DeployMixin
from anvil.widgets._game_panel.proton_shims import _ProtonShimsMixin
from anvil.widgets._game_panel.plugins import _PluginsMixin
from anvil.widgets._game_panel.launch import _LaunchMixin
from anvil.widgets._game_panel.redmod import _RedmodMixin
from anvil.widgets._game_panel.watcher import _WatcherMixin
from anvil.widgets._game_panel.data_tabs import _DataTabsMixin
from anvil.widgets._game_panel.downloads import _DownloadsMixin
from anvil.widgets._game_panel.download_actions import _DownloadActionsMixin
from anvil.widgets._game_panel.tabs import _TabsMixin


class GamePanel(
    _ExecutablesMixin,
    _DeployMixin,
    _ProtonShimsMixin,
    _PluginsMixin,
    _LaunchMixin,
    _RedmodMixin,
    _WatcherMixin,
    _DataTabsMixin,
    _DownloadsMixin,
    _DownloadActionsMixin,
    _TabsMixin,
    QWidget,
):
    install_requested = Signal(list)  # list of archive path strings
    start_requested = Signal(str, str)  # (binary_path, working_dir)
    custom_start_requested = Signal(str, list, str, bool)  # (exe_path, args, working_dir, use_proton)
    game_started = Signal(str, int)  # (game_name, pid) — pid=-1 if unknown
    # True = the process was seen and is gone for good, False = state unknown
    game_stopped = Signal(bool)
    deploy_gaps = Signal(list)  # Mods/Dateien, die nicht im Spiel gelandet sind

    dl_query_info_requested = Signal(str)  # archive_path
    reorder_blocked = Signal()  # Plugins: Ziehversuch in sortierter Ansicht
    downloads_scanned = Signal(dict, dict)  # Archivname / Mod-Ordner -> (Groesse, mtime)
    _redmod_finished = Signal(int, str, str, str, bool)  # (exit_code, stdout, stderr, binary, is_steam)
    _redmod_manual_finished = Signal(int, str, str)       # (exit_code, stdout, stderr)

    def __init__(self, parent=None, classic: bool = True):
        super().__init__(parent)
        self.setObjectName("gamePanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Rechte Seite oben: Game-Button (140x140) mit Dropdown + Label, Starten; Verknüpfung-Button oben rechts
        top_frame = QFrame()
        top_layout = QVBoxLayout(top_frame)
        top_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Verknüpfung-Button oben rechts
        link_btn = self._link_btn = QPushButton()
        link_btn.setObjectName("linkButton")
        from anvil.styles.dark_theme import themed_icon
        _exec_icon = str(get_anvil_base() / "styles" / "icons" / "executables.svg")
        if os.path.exists(_exec_icon):
            link_btn.setIcon(themed_icon(_exec_icon))
        link_btn.setIconSize(QSize(20, 20))
        link_btn.setToolTip(tr("tooltip.link"))
        link_btn.setFixedWidth(32)
        link_btn.clicked.connect(lambda checked=False: self._on_create_shortcut())
        link_btn_row = QHBoxLayout()
        link_btn_row.addStretch()
        link_btn_row.addWidget(link_btn)
        top_layout.addLayout(link_btn_row)

        # Game-Icon (Banner/Cover) — Klick öffnet Executable-Menü
        cover = _cover_size()
        pix = QPixmap(cover)
        pix.fill(QColor(theme_color("panel2", "#242424")))
        self._game_btn = QToolButton(self)
        self._game_btn.setIcon(QIcon(pix))
        self._game_btn.setIconSize(cover)
        self._game_btn.setFixedSize(cover)
        self._game_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._exe_menu = QMenu(self)
        # Menü bei jedem Öffnen frisch aufbauen — so sind eigene Programme nach dem
        # Editor sofort aktuell, unabhängig von der set_instance_path-Reihenfolge.
        self._exe_menu.aboutToShow.connect(self._on_exe_menu_about_to_show)
        self._game_btn.setStyleSheet(_game_btn_style())
        top_layout.addWidget(self._game_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self._game_label = QLabel(tr("game_panel.no_game_selected"))
        self._game_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top_layout.addWidget(self._game_label)

        # Start-Button
        self._start_btn = QPushButton()
        self._start_btn.setObjectName("startButton")
        _play_icon = str(get_anvil_base() / "styles" / "icons" / "files" / "play.png")
        if os.path.exists(_play_icon):
            # Dreieck dunkel wie der Button-Text (accent_text)
            from anvil.styles.dark_theme import tinted_pixmap
            pix = tinted_pixmap(
                QPixmap(_play_icon), theme_color("accent_text", "#0d1113"))
            self._start_btn.setIcon(QIcon(pix))
            self._start_btn.setIconSize(QSize(24, 24))
        self._start_btn.setFixedHeight(36)
        self._start_btn.setToolTip(tr("game_panel.start"))
        self._start_btn.clicked.connect(self._on_start_clicked)
        # ▾-Button rechts neben Starten: öffnet das Exe-Menü
        self._exe_btn = QToolButton()
        self._exe_btn.setObjectName("exeMenuBtn")
        self._exe_btn.setText("▾")
        self._exe_btn.setFixedSize(36, 36)
        self._exe_btn.setToolTip(tr("game_panel.exe_menu_tip"))
        self._exe_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._exe_btn.setMenu(self._exe_menu)
        start_row = QHBoxLayout()
        start_row.setSpacing(6)
        start_row.addWidget(self._start_btn)
        start_row.addWidget(self._exe_btn)
        top_layout.addLayout(start_row)
        self._start_row = start_row
        self._top_layout = top_layout
        self._apply_start_btn_mode()
        self._apply_panel_width()

        # Exe-Hinweis unter dem Start-Button
        self._exe_hint = QLabel("")
        self._exe_hint.setObjectName("exeHint")
        self._exe_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._exe_hint.setVisible(False)
        top_layout.addWidget(self._exe_hint)


        # (Deploy-UI entfernt — Deploy/Purge läuft jetzt automatisch)

        # Executables data: list of {"name", "binary"} dicts
        self._executables: list[dict[str, str]] = []
        self._selected_exe_index: int = 0
        self._last_game_name: str = ""

        layout.addWidget(top_frame)

        self._tabs = QTabWidget()
        tabs = self._tabs  # local alias for existing code
        tabs.tabBar().setExpanding(False)
        tabs.tabBar().setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        self._build_tabs(classic)

        # Sortierpfeil neben dem Titel statt am Spaltenrand
        apply_header_arrow_style(self._sort_headers())

        layout.addWidget(tabs)

        # Track current state for reload / icon updates
        self._current_game_path: Path | None = None
        self._current_short_name: str = ""
        self._current_plugin = None
        self._icon_manager = None
        self._has_nexus_api_key: bool = False
        self._downloads_path: Path | None = None
        self._mods_path: Path | None = None
        self._profiles_path: Path | None = None
        self._overwrite_path: Path | None = None
        self._instance_path: Path | None = None
        # Pre-launch deploy hook (set by MainWindow) — Steam launches
        # don't pass through start_requested, so they deploy via this.
        self._predeploy_hook = None
        # Startsperre (set by MainWindow): False = nicht starten, Grund ist gemeldet
        self._launch_guard = None
        # Default gekoppelt: Name des Profils, das stattdessen startet
        self._start_target = ""
        self._instance_dir: Path | None = None
        self._instance_cover_image: str = ""
        self._instance_cover_color: str = ""
        self._current_profile_name: str = "Default"
        self._deployer: _Deployer | None = None
        self._separator_deploy_paths: dict[str, str] = {}
        self._keep_file_name_mods: set[str] = set()
        self._use_overlay = False   # overlayfs statt Symlinks, pro Instanz
        self._mod_index = None  # ModIndex, set from mainwindow
        self._virtual_files: dict = {}  # what the mods would deploy
        self._watch_binary = ""     # game binary the process watcher looks for
        self._watch_app_id = None
        self._game_state: tuple[float, str] | None = None
        self._watch_generation = 0
        self._forced_launch: float | None = None
        # REDmod deploy state
        self._redmod_process = None
        self._redmod_cancel_requested = False
        self._redmod_overlay = None
        self._redmod_launch_plugin = None  # captured at deploy start
        self._redmod_finished.connect(self._on_redmod_finished)
        self._redmod_manual_finished.connect(self._on_manual_redmod_finished)
        # Map row index → archive Path for installation
        self._dl_archives: list[Path] = []
        # Hidden downloads toggle
        self._show_hidden: bool = False
        # Collapsed folder separators in downloads tab
        self._dl_collapsed: set[str] = set()

        # Download manager for active Nexus downloads
        self._download_manager = DownloadManager(self)
        self._download_manager.download_started.connect(self._on_dm_started)
        self._download_manager.download_progress.connect(self._on_dm_progress)
        self._download_manager.download_finished.connect(self._on_dm_finished)
        self._download_manager.download_error.connect(self._on_dm_error)
        # Track active download rows: download_id → dl_table row
        self._active_dl_rows: dict[int, int] = {}

    # ── Column persistence ─────────────────────────────────────────────

    def restore_tab_column_widths(self, tab_index: int) -> None:
        """Restore column widths for a specific tab (self.tab_* indices)."""
        if tab_index == self.tab_plugins:
            self._ph_plugins.restore()
        elif tab_index == self.tab_data:
            self._ph_data.restore()
        elif tab_index == self.tab_saves:
            self._ph_saves.restore()
        elif tab_index == self.tab_downloads:
            self._ph_downloads.restore()
        self._fit_sort_titles()

    def _sort_headers(self) -> tuple[QHeaderView, ...]:
        """Die sortierbaren Spaltenköpfe der Seitenleiste."""
        return (
            self._plugins_tree.header(),
            self._data_tree.header(),
            self._saves_tree.header(),
            self._dl_table.horizontalHeader(),
        )

    def _fit_sort_titles(self) -> None:
        """Feste Spalten mindestens so breit wie Titel plus Sortierpfeil.

        Ziehen kann man sie nicht — ein langer Titel (andere Sprache) laege
        sonst unter dem Pfeil.
        """
        for header in self._sort_headers():
            for col in range(header.count()):
                if (header.isSectionHidden(col)
                        or header.sectionResizeMode(col) != QHeaderView.ResizeMode.Fixed):
                    continue
                need = _sort_title_width(header, col)
                if header.sectionSize(col) < need:
                    header.resizeSection(col, need)

    def flush_column_widths(self) -> None:
        """Flush any pending debounced column-width writes."""
        self._ph_plugins.flush()
        self._ph_data.flush()
        self._ph_saves.flush()
        self._ph_downloads.flush()

    # ── Public API ────────────────────────────────────────────────────

    def _select_visible_tab(self) -> None:
        tabs = self._tabs
        if tabs.isTabVisible(tabs.currentIndex()):
            return
        for i in range(tabs.count()):
            if tabs.isTabVisible(i) and tabs.isTabEnabled(i):
                tabs.setCurrentIndex(i)
                return

    def update_game(
        self,
        game_name: str,
        game_path: Path | None,
        game_plugin=None,
        icon_manager=None,
        game_short_name: str = "",
        instance_dir: Path | None = None,
        instance_cover_image: str = "",
        instance_cover_color: str = "",
    ) -> None:
        """Update the panel to reflect the active game instance.

        Args:
            game_name: Display name of the game.
            game_path: Path to the game installation directory,
                       or None if not detected.
            game_plugin: The BaseGame plugin instance, or None.
            icon_manager: IconManager for loading icons.
            game_short_name: Short name for icon lookups.
        """
        self._current_game_path = game_path
        self._current_short_name = game_short_name
        self._current_plugin = game_plugin
        # Der gemerkte Zustand gehoert zum vorigen Spiel
        self._game_state = None
        self._icon_manager = icon_manager
        self._instance_dir = instance_dir
        self._instance_cover_image = instance_cover_image
        self._instance_cover_color = instance_cover_color

        # Re-init deployer if instance_path already set
        if self._instance_path and game_path:
            self._deployer = self._create_deployer(
                self._instance_path, game_path, self._current_profile_name
            )

        # Update label
        self._game_label.setText(game_name or tr("game_panel.no_game_selected"))

        # Update game button icon (banner or placeholder)
        self._update_game_button_icon(game_name)

        # Rebuild executables menu (in game button)
        self._rebuild_executables_menu(game_plugin)

        # Update data tree with real directory contents
        self._populate_data_tree(game_path)

        # Plugins-Tab visibility
        has_plugins = (
            game_plugin is not None
            and hasattr(game_plugin, "has_plugins_txt")
            and game_plugin.has_plugins_txt()
        )
        self._tabs.setTabVisible(self.tab_plugins, has_plugins)
        self._select_visible_tab()
        instance_matches = (
            self._instance_path is not None
            and (instance_dir is None or self._instance_path == instance_dir)
        )
        if has_plugins and instance_matches:
            self._refresh_plugins_tab()
        else:
            self._plugins_tree.clear()

        # Saves-Tab: dynamisch aktivieren
        saves_dir = None
        if game_plugin is not None and hasattr(game_plugin, "gameSavesDirectory"):
            saves_dir = game_plugin.gameSavesDirectory()
        self._current_saves_dir = saves_dir
        if saves_dir is not None and saves_dir.is_dir():
            self._tabs.setTabEnabled(self.tab_saves, True)
            self._populate_saves_tree(saves_dir, game_plugin)
        else:
            self._tabs.setTabEnabled(self.tab_saves, False)
            self._saves_tree.clear()
            self._saves_count_label.setText("")
