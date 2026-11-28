"""GamePanel: Reiter Downloads, Spielstände, Daten, Plugins.

Zwei Anordnungen: die Seitenleiste des gewohnten Aufbaus (Plugins zuerst,
Knöpfe über bzw. unter den Listen) und der niedrige Kasten oben links im
Aufbau mit Kästen (Downloads zuerst, Knöpfe in einer Zeile darunter).
"""

from __future__ import annotations

import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTreeWidget,
    QVBoxLayout,
    QWidget,
)

from anvil.core.persistent_header import PersistentHeader
from anvil.core.resource_path import get_anvil_base
from anvil.core.translator import tr
from anvil.widgets._game_panel.items import _DraggableDownloadTable, _PluginOrderTree

CLASSIC_TAB_ORDER = ("plugins", "data", "saves", "downloads")
BOX_TAB_ORDER = ("downloads", "saves", "data", "plugins")


class _TabsMixin:
    def _build_tabs(self, classic: bool) -> None:
        tabs = self._tabs
        if classic:
            tabs.setStyleSheet("QTabBar { qproperty-alignment: AlignCenter; }"
                               "QTabWidget::tab-bar { alignment: center; }")
        order = CLASSIC_TAB_ORDER if classic else BOX_TAB_ORDER
        builders = {
            "plugins": self._build_plugins_tab,
            "data": self._build_data_tab,
            "saves": self._build_saves_tab,
            "downloads": self._build_downloads_tab,
        }
        for key in order:
            page, title = builders[key](classic)
            tabs.addTab(page, title)
            if key == "plugins":
                # hidden until Bethesda game detected
                tabs.setTabVisible(tabs.count() - 1, False)
        self.tab_plugins = order.index("plugins")
        self.tab_data = order.index("data")
        self.tab_saves = order.index("saves")
        self.tab_downloads = order.index("downloads")
        # Plugins kann der aktuelle Reiter gewesen sein, als er versteckt wurde
        self._select_visible_tab()

    @staticmethod
    def _tab_page(classic: bool) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        if not classic:
            layout.setContentsMargins(0, 4, 0, 0)
        return page, layout

    def _build_downloads_tab(self, classic: bool):
        downloads, dl_layout = self._tab_page(classic)
        reload_btn = QPushButton(tr("game_panel.reload"))
        _refresh_icon2 = str(get_anvil_base() / "styles" / "icons" / "refresh.svg")
        if os.path.exists(_refresh_icon2):
            reload_btn.setIcon(QIcon(_refresh_icon2))
        reload_btn.setIconSize(QSize(20, 20))
        reload_btn.clicked.connect(self.refresh_downloads)
        if classic:
            dl_layout.addWidget(reload_btn)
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
        self._cb_hidden = QCheckBox(tr("game_panel.hidden_files"))
        self._cb_hidden.stateChanged.connect(self._on_toggle_hidden)
        self._dl_filter_edit = fe = QLineEdit()
        fe.setPlaceholderText(tr("placeholder.filter"))
        fe.textChanged.connect(self._on_dl_filter_changed)
        if classic:
            dl_layout.addWidget(self._cb_hidden)
            dl_layout.addWidget(fe)
        else:
            # Eine Zeile unter der Liste — der Kasten oben ist niedrig
            dl_bar = QHBoxLayout()
            dl_bar.addWidget(fe, 1)
            dl_bar.addWidget(self._cb_hidden)
            dl_bar.addWidget(reload_btn)
            dl_layout.addLayout(dl_bar)
        return downloads, tr("game_panel.downloads_tab")

    def _build_saves_tab(self, classic: bool):
        saves, saves_layout = self._tab_page(classic)

        # Button-Leiste
        saves_btn_bar = QHBoxLayout()
        saves_open_btn = QPushButton(tr("game_panel.saves_open_folder"))
        saves_open_btn.setToolTip(tr("game_panel.saves_open_folder_tip"))
        saves_open_btn.clicked.connect(self._on_open_saves_folder)
        saves_btn_bar.addWidget(saves_open_btn)
        saves_btn_bar.addStretch()
        if classic:
            saves_layout.addLayout(saves_btn_bar)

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
        if classic:
            saves_layout.addWidget(self._saves_count_label)
        else:
            # Anzahl neben dem Ordner-Knopf, in einer Zeile unter der Liste
            saves_btn_bar.addWidget(self._saves_count_label)
            saves_layout.addLayout(saves_btn_bar)
        return saves, tr("game_panel.saves_tab")

    def _build_data_tab(self, classic: bool):
        data, data_layout = self._tab_page(classic)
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
        return data, tr("game_panel.data_tab")

    def _build_plugins_tab(self, classic: bool):
        plugins_w, plugins_layout = self._tab_page(classic)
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
        return plugins_w, tr("game_panel.plugins_tab")
