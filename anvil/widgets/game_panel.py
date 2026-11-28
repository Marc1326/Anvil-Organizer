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
    QTableWidget,
    QHeaderView,
    QCheckBox,
    QLineEdit,
    QMenu,
    QFrame,
    QTreeWidget,
    QAbstractItemView,
)

from PySide6.QtGui import QPixmap, QIcon, QColor
from PySide6.QtCore import Qt, QSize, Signal

from anvil.core.download_manager import DownloadManager
from anvil.core.persistent_header import PersistentHeader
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

    def __init__(self, parent=None):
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
        tabs.setStyleSheet("QTabBar { qproperty-alignment: AlignCenter; }"
                           "QTabWidget::tab-bar { alignment: center; }")

        # ── Downloads-Tab ─────────────────────────────────────────────
        downloads = QWidget()
        dl_layout = QVBoxLayout(downloads)
        dl_layout.setContentsMargins(0, 4, 0, 0)
        reload_btn = QPushButton(tr("game_panel.reload"))
        _refresh_icon2 = str(get_anvil_base() / "styles" / "icons" / "refresh.svg")
        if os.path.exists(_refresh_icon2):
            reload_btn.setIcon(QIcon(_refresh_icon2))
        reload_btn.setIconSize(QSize(20, 20))
        reload_btn.clicked.connect(self.refresh_downloads)
        self._dl_table = _DraggableDownloadTable()
        self._dl_table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._dl_table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._dl_table.setColumnCount(4)
        self._dl_table.setHorizontalHeaderLabels([tr("game_panel.header_name"), tr("game_panel.header_size"), tr("game_panel.header_status"), tr("game_panel.header_filetime")])
        dl_header = self._dl_table.horizontalHeader()
        dl_header.setStretchLastSection(False)
        dl_header.setCascadingSectionResizes(True)
        dl_header.setMinimumSectionSize(40)
        dl_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._dl_table.setColumnWidth(0, 250)
        self._dl_table.setColumnWidth(1, 90)
        self._dl_table.setColumnWidth(2, 120)
        self._dl_table.setColumnWidth(3, 140)
        self._ph_downloads = PersistentHeader(dl_header, "downloads")
        self._dl_table.verticalHeader().setDefaultSectionSize(46)
        self._dl_table.verticalHeader().setVisible(False)
        self._dl_table.setStyleSheet("QTableWidget { font-size: 14px; }")
        # Kein setSortingEnabled: Qt wuerde die Ordner-Trennzeilen mitsortieren.
        # Sortiert wird innerhalb der Gruppen in _sort_download_rows().
        self._dl_sort = (0, Qt.SortOrder.AscendingOrder)
        dl_header.setSortIndicatorShown(True)
        dl_header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        dl_header.sortIndicatorChanged.connect(self._on_dl_sort_changed)
        self._dl_table.setAlternatingRowColors(True)
        self._dl_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._dl_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._dl_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._dl_table.setRowCount(0)
        self._dl_table.cellDoubleClicked.connect(self._on_dl_double_click)
        self._dl_table.cellClicked.connect(self._on_dl_cell_clicked)
        self._dl_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._dl_table.customContextMenuRequested.connect(self._on_dl_context_menu)
        dl_layout.addWidget(self._dl_table)
        # Eine Zeile unter der Liste — der Kasten oben ist niedrig
        dl_bar = QHBoxLayout()
        self._dl_filter_edit = fe = QLineEdit()
        fe.setPlaceholderText(tr("placeholder.filter"))
        fe.textChanged.connect(self._on_dl_filter_changed)
        dl_bar.addWidget(fe, 1)
        self._cb_hidden = QCheckBox(tr("game_panel.hidden_files"))
        self._cb_hidden.stateChanged.connect(self._on_toggle_hidden)
        dl_bar.addWidget(self._cb_hidden)
        dl_bar.addWidget(reload_btn)
        dl_layout.addLayout(dl_bar)
        tabs.addTab(downloads, tr("game_panel.downloads_tab"))
        # ── Spielstände-Tab ───────────────────────────────────────────
        saves = QWidget()
        saves_layout = QVBoxLayout(saves)
        saves_layout.setContentsMargins(0, 4, 0, 0)

        # Button-Leiste
        saves_btn_bar = QHBoxLayout()
        saves_open_btn = QPushButton(tr("game_panel.saves_open_folder"))
        saves_open_btn.setToolTip(tr("game_panel.saves_open_folder_tip"))
        saves_open_btn.clicked.connect(self._on_open_saves_folder)
        saves_btn_bar.addWidget(saves_open_btn)
        saves_btn_bar.addStretch()

        self._saves_tree = QTreeWidget()
        self._saves_tree.setObjectName("savesTree")
        self._saves_tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._saves_tree.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._saves_tree.setColumnCount(3)
        self._saves_tree.setHeaderLabels([tr("game_panel.header_name"), tr("game_panel.header_date"), tr("game_panel.header_size")])
        self._saves_tree.setAlternatingRowColors(True)
        self._saves_tree.setEditTriggers(QTreeWidget.EditTrigger.NoEditTriggers)
        self._saves_tree.setSelectionBehavior(QTreeWidget.SelectionBehavior.SelectRows)
        saves_header = self._saves_tree.header()
        saves_header.setStretchLastSection(False)
        saves_header.setCascadingSectionResizes(True)
        saves_header.setMinimumSectionSize(40)
        saves_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._saves_tree.setColumnWidth(0, 250)
        self._saves_tree.setColumnWidth(1, 150)
        self._saves_tree.setColumnWidth(2, 90)
        # Neueste zuerst — die Reihenfolge aus listSaves()
        saves_header.setSortIndicator(1, Qt.SortOrder.DescendingOrder)
        self._saves_tree.setSortingEnabled(True)
        self._ph_saves = PersistentHeader(saves_header, "saves")
        saves_layout.addWidget(self._saves_tree)
        self._saves_count_label = QLabel()
        self._saves_count_label.setObjectName("savesCount")
        self._saves_count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        saves_btn_bar.addWidget(self._saves_count_label)
        saves_layout.addLayout(saves_btn_bar)
        tabs.addTab(saves, tr("game_panel.saves_tab"))

        # ── Daten-Tab ─────────────────────────────────────────────────
        data = QWidget()
        data_layout = QVBoxLayout(data)
        data_layout.setContentsMargins(0, 4, 0, 0)
        self._data_tree = QTreeWidget()
        self._data_tree.setObjectName("dataTree")
        self._data_tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._data_tree.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._data_tree.setColumnCount(5)
        self._data_tree.setHeaderLabels([tr("game_panel.header_name"), tr("game_panel.header_mod"), tr("game_panel.header_type"), tr("game_panel.header_size"), tr("game_panel.header_date")])
        self._data_tree.setAlternatingRowColors(True)
        data_header = self._data_tree.header()
        data_header.setStretchLastSection(False)
        data_header.setCascadingSectionResizes(True)
        data_header.setMinimumSectionSize(40)
        data_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._data_tree.setColumnWidth(0, 200)
        self._data_tree.setColumnWidth(1, 100)
        self._data_tree.setColumnWidth(2, 70)
        self._data_tree.setColumnWidth(3, 80)
        self._data_tree.setColumnWidth(4, 130)
        # Ohne Sortierspalte bleibt die Einfuege-Reihenfolge (Ordner, Dateien,
        # erst nach dem Deploy) — der erste Klick sortiert
        data_header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self._data_tree.setSortingEnabled(True)
        self._ph_data = PersistentHeader(data_header, "data")
        data_layout.addWidget(self._data_tree)
        data_bar = QHBoxLayout()
        data_bar.addWidget(QCheckBox(tr("game_panel.conflicts_only")))
        data_bar.addWidget(QCheckBox(tr("game_panel.archives")))
        data_filter_edit = QLineEdit()
        data_filter_edit.setPlaceholderText(tr("placeholder.filter"))
        data_bar.addWidget(data_filter_edit)
        data_bar.addStretch()
        data_layout.addLayout(data_bar)
        tabs.addTab(data, tr("game_panel.data_tab"))

        # ── Plugins-Tab ──────────────────────────────────────
        plugins_w = QWidget()
        plugins_layout = QVBoxLayout(plugins_w)
        plugins_layout.setContentsMargins(0, 4, 0, 0)
        self._plugins_tree = _PluginOrderTree()
        self._plugins_tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._plugins_tree.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._plugins_tree.setColumnCount(3)
        self._plugins_tree.setHeaderLabels([
            tr("game_panel.plugins_col_name"),
            tr("game_panel.plugins_col_type"),
            tr("game_panel.plugins_col_index"),
        ])
        self._plugins_tree.setAlternatingRowColors(True)
        self._plugins_tree.setRootIsDecorated(False)
        self._plugins_tree.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
        )
        self._plugins_tree.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._plugins_tree.setDropIndicatorShown(True)
        self._updating_plugins = False
        self._plugins_tree.itemChanged.connect(self._on_plugin_item_changed)
        self._plugins_tree.order_dropped.connect(self._on_plugin_order_dropped)
        self._plugins_tree.drag_blocked.connect(self.reorder_blocked)
        plugins_header = self._plugins_tree.header()
        # Kein setSortingEnabled: die natuerliche Reihenfolge ist die
        # Ladereihenfolge (Index aufsteigend), sortiert wird per sortItems
        self._plugins_sort = (2, Qt.SortOrder.AscendingOrder)
        self._plugins_sorting = False
        plugins_header.setSectionsClickable(True)
        plugins_header.setSortIndicatorShown(True)
        plugins_header.setSortIndicator(2, Qt.SortOrder.AscendingOrder)
        plugins_header.sortIndicatorChanged.connect(self._on_plugins_sort_changed)
        plugins_header.setStretchLastSection(False)
        plugins_header.setCascadingSectionResizes(True)
        plugins_header.setMinimumSectionSize(40)
        plugins_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        plugins_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        plugins_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self._plugins_tree.setColumnWidth(1, 80)
        self._plugins_tree.setColumnWidth(2, 60)
        self._ph_plugins = PersistentHeader(plugins_header, "plugins")
        plugins_layout.addWidget(self._plugins_tree)
        tabs.addTab(plugins_w, tr("game_panel.plugins_tab"))
        tabs.setTabVisible(TAB_PLUGINS, False)  # hidden until Bethesda game detected

        self._select_visible_tab()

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
        """Restore column widths for a specific tab (TAB_* constants)."""
        if tab_index == TAB_PLUGINS:
            self._ph_plugins.restore()
        elif tab_index == TAB_DATA:
            self._ph_data.restore()
        elif tab_index == TAB_SAVES:
            self._ph_saves.restore()
        elif tab_index == TAB_DOWNLOADS:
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
        self._tabs.setTabVisible(TAB_PLUGINS, has_plugins)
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
            self._tabs.setTabEnabled(TAB_SAVES, True)
            self._populate_saves_tree(saves_dir, game_plugin)
        else:
            self._tabs.setTabEnabled(TAB_SAVES, False)
            self._saves_tree.clear()
            self._saves_count_label.setText("")
