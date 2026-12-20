"""Mod-Liste (QTreeView) + Filter-Leiste."""

from PySide6.QtWidgets import (
    QMenu,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTreeWidget,
    QAbstractItemView,
    QHeaderView,
)
from PySide6.QtCore import Qt, Signal, QPoint

from anvil.core.translator import tr
from anvil.core.persistent_header import PersistentHeader
from anvil.widgets.collapsible_bar import CollapsibleSectionBar
from anvil.models.mod_list_model import (
    ModListModel,
    COL_CHECK,
    COL_NAME,
    COL_CONFLICTS,
    COL_CATEGORY,
    COL_PRIORITY,
    COL_ALSO_IN,
    ROLE_IS_SEPARATOR,
    ROLE_FOLDER_NAME,
)
from anvil.widgets._mod_list.common import (  # noqa: F401
    _check_col_width,
    _COLUMN_KEYS,
    _COLUMN_TITLES,
    _DEFAULT_WIDTHS,
    _EXTRA_COLUMNS,
    _KEY_COLUMNS,
    _MOD_LIST_MIN,
    _NOT_HIDEABLE,
    _SAMPLE_VALUES,
    _SECTION_AUTO_HEIGHT,
    _SECTION_BAR_HEIGHT,
    _SECTION_OPEN_HEIGHT,
    _SEP_BAR_DEFAULT,
    _TREE_MIN_VISIBLE,
    _view_settings,
)
from anvil.widgets._mod_list.scrollbar import SeparatorMarkingScrollBar  # noqa: F401
from anvil.widgets._mod_list.delegates import (  # noqa: F401
    AlsoInDelegate,
    CategoryPillDelegate,
    CheckboxDelegate,
    ConflictBadgeDelegate,
    GroupNameDelegate,
)
from anvil.widgets._mod_list.proxy import ModListProxyModel  # noqa: F401
from anvil.widgets._mod_list.tree import _DropFrameworkTree, _DropTreeView  # noqa: F401
from anvil.widgets._mod_list.sections import _SectionsMixin
from anvil.widgets._mod_list.columns import _ColumnsMixin
from anvil.widgets._mod_list.extras import _ExtrasMixin
from anvil.widgets._mod_list.wardrobe import WardrobePane
from anvil.widgets._mod_list.filter_hint import FilterHint
from anvil.widgets._mod_list.slide_dock import DockSplitter, SlideDock


class ModListView(_SectionsMixin, _ColumnsMixin, _ExtrasMixin, QWidget):
    archives_dropped = Signal(list)  # forwarded from _DropTreeView
    archives_dropped_at = Signal(list, int)  # forwarded from _DropTreeView (with position)
    context_menu_requested = Signal(QPoint)  # global pos for context menu
    fw_context_menu_requested = Signal(QPoint, dict)  # global pos + fw_data for framework context menu
    fw_archives_dropped = Signal(list)  # archive paths dropped on framework tree
    fw_active_toggle = Signal(dict)  # Left-click on framework status column
    preset_toggled = Signal(str, bool)  # Mod-Ordnername + neuer Zustand
    preset_context_menu_requested = Signal(QPoint, str)  # global pos + Ordnername
    reorder_blocked = Signal()  # forwarded from _DropTreeView
    filter_drag_blocked = Signal()  # Ziehversuch, während nach Text gefiltert ist
    update_clicked = Signal(str)  # Update-Symbol angeklickt (Ordnername)
    frameworks_changed = Signal(int, str)  # Anzahl, Status („alle installiert")
    view_features_changed = Signal(bool)  # Sortieren/Spaltenwahl an (aus bei BG3)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Sortierung/Spaltenwahl: _restoring unterdrueckt das Speichern,
        # _view_features ist bei BG3 aus.
        self._sort_guard = False
        self._restoring = False
        self._view_features = True
        self._sort_indicator = (COL_PRIORITY, Qt.SortOrder.AscendingOrder)
        self._header_menu: QMenu | None = None

        self._tree = _DropTreeView()
        self._tree.archives_dropped.connect(self.archives_dropped)
        self._tree.archives_dropped_at.connect(self.archives_dropped_at)
        self._tree.reorder_blocked.connect(self.reorder_blocked)
        self._tree.filter_drag_blocked.connect(self.filter_drag_blocked)
        self._tree.update_clicked.connect(self.update_clicked)
        self._tree.setRootIsDecorated(False)
        self._tree.setAlternatingRowColors(True)
        self._tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._tree.setUniformRowHeights(True)
        self._tree.setDragEnabled(True)
        self._tree.setAcceptDrops(True)
        self._tree.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self._tree.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._tree.setDropIndicatorShown(True)
        self._tree.setDragDropOverwriteMode(False)
        self._tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tree.customContextMenuRequested.connect(
            lambda pos: self.context_menu_requested.emit(self._tree.viewport().mapToGlobal(pos))
        )
        # Source-Model und Proxy-Model für korrektes DnD
        self._source_model = ModListModel(self)
        self._proxy_model = ModListProxyModel(self)
        self._proxy_model.setSourceModel(self._source_model)
        self._tree.setModel(self._proxy_model)
        # Kein setSortingEnabled: das wuerde sofort nach Spalte 0 sortieren
        header = self._tree.header()
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.setSortIndicator(COL_PRIORITY, Qt.SortOrder.AscendingOrder)
        header.sortIndicatorChanged.connect(self._on_sort_indicator_changed)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._on_header_context_menu)
        self._model = self._proxy_model  # Für Kompatibilität

        # Connect model signals to update scrollbar separator markings
        self._source_model.dataChanged.connect(self._update_scrollbar_markings)
        self._source_model.layoutChanged.connect(self._update_scrollbar_markings)
        self._source_model.modelReset.connect(self._update_scrollbar_markings)
        self._source_model.rowsMoved.connect(self._update_scrollbar_markings)

        # Custom delegate for checkbox column (Schalter + Drag-Griff)
        self._check_delegate = CheckboxDelegate(self._tree, show_grip=True)
        self._tree.setItemDelegateForColumn(COL_CHECK, self._check_delegate)
        # Custom delegate for name column (group indentation + color bar)
        self._name_delegate = GroupNameDelegate(self._tree)
        self._tree.setItemDelegateForColumn(COL_NAME, self._name_delegate)
        # Konflikt-Badges + Kategorie-Pills
        self._conflict_delegate = ConflictBadgeDelegate(self._tree)
        self._tree.setItemDelegateForColumn(COL_CONFLICTS, self._conflict_delegate)
        self._category_delegate = CategoryPillDelegate(self._tree)
        self._tree.setItemDelegateForColumn(COL_CATEGORY, self._category_delegate)
        self._also_in_delegate = AlsoInDelegate(self._tree)
        self._tree.setItemDelegateForColumn(COL_ALSO_IN, self._also_in_delegate)
        # Column widths — all Interactive (resizable by mouse)
        header = self._tree.header()
        header.setStretchLastSection(False)
        header.setCascadingSectionResizes(True)
        header.setMinimumSectionSize(30)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_CHECK, QHeaderView.ResizeMode.Fixed)
        self._tree.setColumnWidth(COL_CHECK, _check_col_width())
        for col, width in _DEFAULT_WIDTHS.items():
            self._tree.setColumnWidth(col, width)
        for col in _EXTRA_COLUMNS:
            self._tree.setColumnHidden(col, True)

        # ── Frameworks section (below mod list) ──────────────────
        fw_container = QWidget()
        fw_layout = QVBoxLayout(fw_container)
        fw_layout.setContentsMargins(0, 0, 0, 0)
        fw_layout.setSpacing(0)

        self._fw_tree = _DropFrameworkTree()

        self._fw_label = CollapsibleSectionBar(
            tr("label.type_framework") + "s", "frameworks", self._fw_tree,
            container=fw_container,
            default_collapsed=True,
            bar_height=_SECTION_BAR_HEIGHT,
        )
        self._fw_label.set_count(0)
        fw_layout.addWidget(self._fw_label)
        self._fw_tree.setHeaderLabels([
            "",  # check column (toggle button, like mod list)
            tr("label.name"),
            tr("label.header_description"),
            tr("label.header_version"),
            tr("fwupd.column"),
        ])
        self._fw_check_delegate = CheckboxDelegate(self._fw_tree, show_grip=False)
        self._fw_tree.setItemDelegateForColumn(0, self._fw_check_delegate)
        self._fw_tree.itemChanged.connect(self._on_fw_item_changed)
        self._fw_tree.setRootIsDecorated(False)
        self._fw_tree.setIndentation(0)
        self._fw_tree.setAlternatingRowColors(True)
        self._fw_tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._fw_tree.setUniformRowHeights(True)
        self._fw_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._fw_tree.setAcceptDrops(True)
        self._fw_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._fw_tree.customContextMenuRequested.connect(self._on_fw_context_menu)
        self._fw_tree.archives_dropped.connect(self.fw_archives_dropped)
        fw_hdr = self._fw_tree.header()
        fw_hdr.setStretchLastSection(False)
        fw_hdr.setCascadingSectionResizes(True)
        fw_hdr.setMinimumSectionSize(30)
        fw_hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        fw_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._fw_tree.setColumnWidth(0, _check_col_width(with_grip=False))
        self._fw_tree.setColumnWidth(1, 220)
        self._fw_tree.setColumnWidth(2, 300)
        self._fw_tree.setColumnWidth(3, 90)
        self._fw_tree.setColumnWidth(4, 110)
        self._ph_frameworks = PersistentHeader(fw_hdr, "frameworks")
        fw_layout.addWidget(self._fw_tree)

        # Minimum height = label only (~28px), tree hides when collapsed
        fw_container.setMinimumHeight(_SECTION_BAR_HEIGHT)

        # ── Presets section (between mod list and frameworks) ────
        # Presets sind Einstellungsdateien, keine Mods -- sie greifen nicht
        # ins Spiel ein und koennen mit nichts kollidieren. In der Mod-Liste
        # standen sie nur im Weg.
        ps_container = QWidget()
        ps_layout = QVBoxLayout(ps_container)
        ps_layout.setContentsMargins(0, 0, 0, 0)
        ps_layout.setSpacing(0)

        # Mit Eltern erzeugt: sonst macht Qt daraus kurz ein eigenes
        # Fenster, falls die Leiste den Bereich sofort sichtbar schaltet.
        self._ps_tree = QTreeWidget(ps_container)
        self._ps_label = CollapsibleSectionBar(
            tr("label.presets"), "presets", self._ps_tree,
            container=ps_container,
            default_collapsed=True,
            bar_height=_SECTION_BAR_HEIGHT,
            slide_left=True,
        )
        self._ps_label.set_count(0)
        ps_layout.addWidget(self._ps_label)
        self._ps_tree.setHeaderLabels([
            "",  # Schaltspalte wie in der Mod-Liste
            tr("label.name"),
            tr("label.header_variant"),
        ])
        self._ps_check_delegate = CheckboxDelegate(self._ps_tree, show_grip=False)
        self._ps_tree.setItemDelegateForColumn(0, self._ps_check_delegate)
        self._ps_tree.itemChanged.connect(self._on_ps_item_changed)
        self._ps_tree.setRootIsDecorated(False)
        self._ps_tree.setIndentation(0)
        self._ps_tree.setAlternatingRowColors(True)
        self._ps_tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._ps_tree.setUniformRowHeights(True)
        self._ps_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._ps_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._ps_tree.customContextMenuRequested.connect(self._on_ps_context_menu)
        ps_hdr = self._ps_tree.header()
        ps_hdr.setStretchLastSection(False)
        ps_hdr.setCascadingSectionResizes(True)
        ps_hdr.setMinimumSectionSize(30)
        ps_hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        ps_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._ps_tree.setColumnWidth(0, _check_col_width(with_grip=False))
        self._ps_tree.setColumnWidth(1, 300)
        self._ps_tree.setColumnWidth(2, 120)
        self._ph_presets = PersistentHeader(ps_hdr, "presets")
        ps_layout.addWidget(self._ps_tree)
        ps_container.setMinimumHeight(_SECTION_BAR_HEIGHT)
        ps_container.setVisible(False)
        self._ps_container = ps_container

        # Splitter: mod list (top) + presets + frameworks
        self._splitter = DockSplitter(Qt.Orientation.Vertical)
        self._tree.setMinimumHeight(_MOD_LIST_MIN)
        self._splitter.addWidget(self._tree)
        self._splitter.addWidget(ps_container)
        self._splitter.addWidget(fw_container)
        # Kleiderschrank (Cyberpunk): ganz unten, das Hauptfenster blendet ihn ein
        self._wr_container = WardrobePane()
        self._splitter.addWidget(self._wr_container)
        # Zugeklappt schweben diese Leisten unten links über der Liste
        self._slide_dock = SlideDock(self, self._tree, self._splitter)
        self._slide_dock.add(self._ps_label, ps_container)
        self._slide_dock.add(self._wr_container.bar, self._wr_container)
        # Waechst das Fenster, bekommt nur die Mod-Liste den Platz dazu --
        # die Bereiche darunter behalten ihre Hoehe
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 0)
        self._splitter.setStretchFactor(2, 0)
        self._splitter.setStretchFactor(3, 0)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.splitterMoved.connect(self._on_lower_splitter_moved)
        # Die Leiste ist der Griff: festhalten und ziehen macht den
        # Bereich groesser, ein Klick ohne Bewegung klappt ihn.
        self._start_sizes = None
        self._ps_label.dragged.connect(
            lambda versatz: self._drag_section(ps_container, versatz))
        self._fw_label.dragged.connect(
            lambda versatz: self._drag_section(fw_container, versatz))
        self._ps_label.drag_finished.connect(self._end_section_drag)
        wr = self._wr_container
        # Update-Symbol im Kleiderschrank: dasselbe wie in der Liste
        wr.update_clicked.connect(self.update_clicked)
        wr.bar.dragged.connect(lambda versatz: self._drag_section(wr, versatz))
        wr.bar.drag_finished.connect(self._end_section_drag)
        wr.bar.toggled.connect(lambda offen: self._on_section_toggled(wr, offen))
        self._fw_label.drag_finished.connect(self._end_section_drag)
        self._open_heights: dict[QWidget, int] = {}
        self._drag_container = None
        self._griff_start: list[int] | None = None
        self._eingerichtet: set[QWidget] = set()
        # Ein Klick hebt nur die Hoechsthoehe auf -- der Splitter laesst den
        # Bereich trotzdem so klein wie die Leiste. Den Platz holen wir hier.
        self._ps_label.toggled.connect(
            lambda offen: self._on_section_toggled(ps_container, offen))
        self._fw_label.toggled.connect(
            lambda offen: self._on_section_toggled(fw_container, offen))
        # Hide frameworks section by default (shown when load_frameworks is called)
        fw_container.setVisible(False)
        self._fw_container = fw_container
        ps_container.installEventFilter(self)
        fw_container.installEventFilter(self)
        wr.installEventFilter(self)
        for griff in range(1, self._splitter.count()):
            self._splitter.handle(griff).installEventFilter(self)
        # Zeile unter der Suche, über den Spalten (Knöpfe des Kleiderschranks)
        self.tool_row = QWidget(self)
        self.tool_row_layout = QHBoxLayout(self.tool_row)
        self.tool_row_layout.setContentsMargins(0, 0, 0, 0)
        self.tool_row_layout.addStretch(1)
        self.tool_row.setVisible(False)
        layout.addWidget(self.tool_row)
        self.filter_hint = FilterHint(self)
        layout.addWidget(self.filter_hint)
        layout.addWidget(self._splitter)

        # Theme-abhängige Maße (Spaltenbreite/-dehnung) initial anwenden
        self.apply_theme_metrics()

    def detach_frameworks(self) -> QWidget:
        """Frameworks-Bereich aus dem Splitter unter der Liste lösen.

        Das Hauptfenster setzt ihn in einen eigenen Kasten. Dort ist er
        immer offen — die Leiste zum Auf-/Zuklappen entfällt, der Kasten
        hat seinen eigenen Titel (frameworks_changed).
        """
        container = self._fw_container
        if self._splitter.indexOf(container) >= 0:
            container.setParent(None)
        self._fw_label._collapsed = False
        self._fw_label._apply_state()
        self._fw_label.setVisible(False)
        self._fw_tree.setVisible(True)
        return container

    @property
    def wardrobe(self) -> WardrobePane:
        return self._wr_container

    def source_model(self) -> ModListModel:
        """Return the underlying ModListModel."""
        return self._source_model

    def set_group_manager(self, manager) -> None:
        """Set GroupManager reference for group display and filtering."""
        self._tree._group_manager = manager
        self._name_delegate.set_group_manager(manager)
        self._proxy_model.set_group_manager(manager)

    def clear_mods(self) -> None:
        """Remove all mods from the list."""
        self._source_model.clear()

    def header(self) -> QHeaderView:
        """Return the tree header for state save/restore."""
        return self._tree.header()

    def get_current_mod_name(self):
        """Liefert den Mod-Namen der aktuell gewählten Zeile oder None."""
        proxy_idx = self._tree.currentIndex()
        if not proxy_idx.isValid() or proxy_idx.row() < 0:
            return None
        source_idx = self._proxy_model.mapToSource(proxy_idx)
        name = self._source_model.data(self._source_model.index(source_idx.row(), COL_NAME), Qt.ItemDataRole.DisplayRole)
        return name if name is not None else None

    def get_mod_name_from_index(self, proxy_idx):
        """Liefert den Mod-Namen für einen gegebenen Proxy-Index oder None."""
        if not proxy_idx.isValid() or proxy_idx.row() < 0:
            return None
        source_idx = self._proxy_model.mapToSource(proxy_idx)
        name = self._source_model.data(self._source_model.index(source_idx.row(), COL_NAME), Qt.ItemDataRole.DisplayRole)
        return name if name is not None else None

    def select_mod_by_name(self, mod_name: str) -> None:
        """Selektiert einen Mod in der Liste anhand seines Namens."""
        for row in range(self._proxy_model.rowCount()):
            proxy_idx = self._proxy_model.index(row, COL_NAME)
            name = self._proxy_model.data(proxy_idx, Qt.ItemDataRole.DisplayRole)
            if name == mod_name:
                self._tree.setCurrentIndex(proxy_idx)
                self._tree.scrollTo(proxy_idx)
                return

    def get_visible_mod_names(self) -> list[str]:
        """Liefert die sichtbare Mod-Reihenfolge (ohne Separatoren) aus dem Proxy-Model."""
        names = []
        for row in range(self._proxy_model.rowCount()):
            proxy_idx = self._proxy_model.index(row, 0)
            source_idx = self._proxy_model.mapToSource(proxy_idx)
            is_sep = self._source_model.data(source_idx, ROLE_IS_SEPARATOR)
            if is_sep:
                continue
            name_idx = self._proxy_model.index(row, COL_NAME)
            name = self._proxy_model.data(name_idx, Qt.ItemDataRole.DisplayRole)
            if name:
                names.append(name)
        return names

    def get_folder_name_from_index(self, proxy_idx):
        """Ordnername der Mod zu einem Proxy-Index oder None."""
        if not proxy_idx.isValid() or proxy_idx.row() < 0:
            return None
        source_idx = self._proxy_model.mapToSource(proxy_idx)
        folder = self._source_model.data(
            self._source_model.index(source_idx.row(), COL_NAME), ROLE_FOLDER_NAME)
        return folder or None

    def get_current_folder_name(self):
        """Ordnername der aktuell gewählten Zeile oder None."""
        return self.get_folder_name_from_index(self._tree.currentIndex())

    def get_visible_mod_folder_names(self) -> list[str]:
        """Sichtbare Mods (ohne Trenner) in Anzeige-Reihenfolge, als Ordnernamen."""
        folders = []
        for row in range(self._proxy_model.rowCount()):
            proxy_idx = self._proxy_model.index(row, COL_NAME)
            if self._proxy_model.data(proxy_idx, ROLE_IS_SEPARATOR):
                continue
            folder = self._proxy_model.data(proxy_idx, ROLE_FOLDER_NAME)
            if folder and not folder.endswith("_subseparator"):
                folders.append(folder)
        return folders

    def select_preset(self, folder: str) -> bool:
        """Preset im Presets-Bereich zeigen und wählen (Suche)."""
        for nr in range(self._ps_tree.topLevelItemCount()):
            item = self._ps_tree.topLevelItem(nr)
            daten = item.data(0, Qt.ItemDataRole.UserRole) or {}
            if daten.get("folder") == folder:
                self._ps_label.expand()
                self._ps_tree.setCurrentItem(item)
                self._ps_tree.scrollToItem(item)
                self._ps_tree.setFocus()
                return True
        return False

    def reveal_mod(self, folder: str) -> bool:
        """Trenner, Unter-Trenner und Gruppe über *folder* aufklappen, dann wählen.

        False, wenn die Zeile trotzdem nicht zu sehen ist (Filter, anderes Profil).
        """
        from anvil.models.mod_list_model import ROLE_GROUP_NAME, ROLE_IS_SUBSEPARATOR

        quelle, tree = self._source_model, self._tree
        zeile = next((r for r in range(quelle.rowCount())
                      if quelle.data(quelle.index(r, 0), ROLE_FOLDER_NAME) == folder), -1)
        if zeile < 0:
            return False
        geaendert = False
        ziel = quelle.index(zeile, 0)
        # Ein Trenner liegt in keinem Block; ein Unter-Trenner nur im Trenner darüber
        unter_gesehen = bool(quelle.data(ziel, ROLE_IS_SUBSEPARATOR))
        oben = -1 if quelle.data(ziel, ROLE_IS_SEPARATOR) else zeile - 1
        for r in range(oben, -1, -1):
            idx = quelle.index(r, 0)
            ist_trenner = quelle.data(idx, ROLE_IS_SEPARATOR)
            ist_unter = quelle.data(idx, ROLE_IS_SUBSEPARATOR)
            if not (ist_trenner or (ist_unter and not unter_gesehen)):
                continue
            unter_gesehen = unter_gesehen or ist_unter
            name = quelle.data(idx, ROLE_FOLDER_NAME) or ""
            if name in tree._collapsed_separators:
                tree._collapsed_separators.discard(name)
                geaendert = True
            if ist_trenner:
                break
        gruppe = quelle.data(quelle.index(zeile, 0), ROLE_GROUP_NAME) or ""
        if gruppe and tree._group_manager and tree._group_manager.is_collapsed(gruppe):
            tree._group_manager.set_collapsed(gruppe, False)
            geaendert = True
        if geaendert:
            tree._apply_separator_filter()
        for row in range(self._proxy_model.rowCount()):
            idx = self._proxy_model.index(row, COL_NAME)
            if self._proxy_model.data(idx, ROLE_FOLDER_NAME) == folder:
                tree.setCurrentIndex(idx)
                tree.scrollTo(idx)
                tree.setFocus()
                return True
        return False

    def select_mod_by_folder_name(self, folder: str) -> None:
        """Mod anhand ihres Ordnernamens auswählen."""
        for row in range(self._proxy_model.rowCount()):
            proxy_idx = self._proxy_model.index(row, COL_NAME)
            if self._proxy_model.data(proxy_idx, ROLE_FOLDER_NAME) == folder:
                self._tree.setCurrentIndex(proxy_idx)
                self._tree.scrollTo(proxy_idx)
                return

    def get_selected_source_rows(self) -> list[int]:
        """Return sorted list of selected source-model row indices."""
        rows = set()
        for proxy_idx in self._tree.selectionModel().selectedRows():
            source_idx = self._proxy_model.mapToSource(proxy_idx)
            rows.add(source_idx.row())
        return sorted(rows)

    def install_row_for_selection(self) -> int | None:
        """Quellzeile, vor der eine neu installierte Mod landen soll.

        Hinter der ausgewählten Mod; bei einem Trenner als erste Mod darin,
        zugeklappt an sein Ende -- wie beim Hineinziehen. None ohne Auswahl
        oder wenn die Liste nach einer Spalte sortiert ist.
        """
        if not self._proxy_model.is_priority_order():
            return None
        rows = self.get_selected_source_rows()
        if not rows:
            return None
        row = rows[-1]
        source = self._source_model
        idx = source.index(row, COL_NAME)
        folder = source.data(idx, ROLE_FOLDER_NAME) or ""
        if source.data(idx, ROLE_IS_SEPARATOR) or folder.endswith("_subseparator"):
            if folder in getattr(self._tree, "_collapsed_separators", set()):
                return source._block_insert_row(row)
        return row + 1

    # ── Scrollbar separator markings ─────────────────────────────────

    def set_extra_drop_extensions(self, extensions: set[str]) -> None:
        """Add extra accepted file extensions for drag-and-drop (e.g. {'.pak'} for BG3)."""
        self._tree._extra_extensions = extensions

    def set_scrollbar_marking_enabled(self, enabled: bool) -> None:
        """Enable or disable separator color markings on the scrollbar."""
        self._tree._sep_scrollbar.set_marking_enabled(enabled)

    def _update_scrollbar_markings(self, *args) -> None:
        """Trigger a repaint of the scrollbar separator markings."""
        self._tree._sep_scrollbar.update()
