"""Mod-Liste: Spaltenbreiten, Sortierung und Spaltenwahl."""

import time

from PySide6.QtWidgets import QApplication, QMenu, QHeaderView, QStyle, QStyleOptionViewItem
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QAction, QFontMetrics

from anvil.core.translator import tr
from anvil.styles.header_arrow_style import (
    apply_header_arrow_style, header_title_font, title_arrow_width,
)
from anvil.models.mod_list_model import (
    COL_CHECK,
    COL_NAME,
    COL_PRIORITY,
    COL_INSTALLED_AT,
    COL_COUNT,
    COL_ALSO_IN,
)
from anvil.widgets._mod_list.common import (
    _check_col_width,
    _COLUMN_KEYS,
    _COLUMN_TITLES,
    _DEFAULT_WIDTHS,
    _EXTRA_COLUMNS,
    _KEY_COLUMNS,
    _NOT_HIDEABLE,
    _SAMPLE_VALUES,
    _view_settings,
    _ALSO_IN_DEFAULT_VISIBLE,
)


class _ColumnsMixin:
    def restore_column_widths(self) -> None:
        """Spaltenbreiten und gespeicherte Ansicht anwenden (nach dem Befüllen)."""
        self._tree.setColumnWidth(COL_CHECK, _check_col_width())
        self._widen_visible_columns()
        self._apply_saved_view_state()

    def _standard_width(self, col: int) -> int:
        """Breite, in der Titel, Sortierpfeil und ein typischer Wert Platz haben."""
        title = self._source_model.headerData(col, Qt.Orientation.Horizontal) or ""
        header = self._tree.header()
        text_width = QFontMetrics(header_title_font(header)).horizontalAdvance(title)
        width = title_arrow_width(text_width, header.defaultAlignment())
        width = max(_DEFAULT_WIDTHS[col], width)
        sample = _SAMPLE_VALUES.get(col)
        if sample:
            self._tree.ensurePolished()
            opt = QStyleOptionViewItem()
            opt.initFrom(self._tree)
            opt.font = self._tree.font()
            opt.text = sample
            opt.features |= QStyleOptionViewItem.ViewItemFeature.HasDisplay
            cell = self._tree.style().sizeFromContents(
                QStyle.ContentsType.CT_ItemViewItem, opt, QSize(), self._tree)
            width = max(width, cell.width())
        return width

    def _widen_visible_columns(self) -> None:
        # Die Spalten sind fest und nicht ziehbar: jede bekommt ihre
        # Standardbreite in der aktiven Sprache. Nur Anzeige -- es wird
        # nichts gespeichert.
        for col in _DEFAULT_WIDTHS:
            if col != COL_NAME:
                self._tree.setColumnWidth(col, self._standard_width(col))

    # ── Sortierung und Spaltenwahl ────────────────────────────────

    def is_priority_order(self) -> bool:
        """True, solange nach Priorität aufsteigend sortiert ist."""
        return self._proxy_model.is_priority_order()

    def _set_indicator_quietly(self, col: int, order) -> None:
        self._sort_guard = True
        try:
            self._tree.header().setSortIndicator(col, order)
        finally:
            self._sort_guard = False

    def _on_header_pressed(self, col: int) -> None:
        self._header_press = col

    def _on_header_clicked(self, col: int) -> None:
        self._header_click = (col, time.monotonic())

    def _on_header_double_clicked(self, col: int) -> None:
        # Schnell geklickt: Qt dreht beim Doppelklick nicht -- wie ein Klick behandeln,
        # wenn der erste Klick an derselben Spalte gezählt hat (nicht am Spaltenrand)
        spalte, zeit = self._header_click
        if spalte != col or time.monotonic() - zeit > QApplication.doubleClickInterval() / 1000:
            return
        self._header_click = (col, time.monotonic())
        header = self._tree.header()
        order = Qt.SortOrder.AscendingOrder
        if (header.sortIndicatorSection() == col
                and header.sortIndicatorOrder() == Qt.SortOrder.AscendingOrder):
            order = Qt.SortOrder.DescendingOrder
        self._header_press = col
        header.setSortIndicator(col, order)
        self._header_press = None

    def _on_sort_indicator_changed(self, col: int, order) -> None:
        if self._sort_guard:
            return
        geklickt = self._header_press == col
        self._header_press = None
        if col == COL_CHECK or not self._view_features:
            self._set_indicator_quietly(*self._sort_indicator)
            return
        if (geklickt and col != COL_PRIORITY and not self._restoring
                and self._sort_indicator == (col, Qt.SortOrder.DescendingOrder)
                and order == Qt.SortOrder.AscendingOrder):
            # Dritter Klick auf dieselbe Spalte: Sortierung aus, echte Reihenfolge
            self._tree.header().setSortIndicator(COL_PRIORITY, Qt.SortOrder.AscendingOrder)
            return
        vorher = self._tree._collapse_allowed()
        self._proxy_model.sort(col, order)
        self._sort_indicator = (col, order)
        # Nur bei Bedarf -- der Reset kostet Auswahl und Scrollposition
        if self._tree._collapse_allowed() != vorher:
            self._tree._apply_separator_filter()
        if not self._restoring:
            s = _view_settings()
            s.setValue("modlist/sort_column", _COLUMN_KEYS.get(col, "priority"))
            s.setValue(
                "modlist/sort_order",
                "desc" if order == Qt.SortOrder.DescendingOrder else "asc",
            )
        self._update_scrollbar_markings()
        current = self._tree.currentIndex()
        if current.isValid():
            self._tree.scrollTo(current)

    def _column_offered(self, col: int) -> bool:
        """„Auch in“ gibt es nur, wo eine Mod in mehreren Profilen liegen kann."""
        return col != COL_ALSO_IN or getattr(self, "_also_in_available", False)

    def set_also_in_available(self, available: bool) -> None:
        """Spalte „Auch in“ anbieten (Cyberpunk, getrennte Profile, nicht Default)."""
        available = bool(available)
        if available == getattr(self, "_also_in_available", False):
            return
        self._also_in_available = available
        if not self._view_features:
            return
        sichtbar = available and bool(_view_settings().value(
            f"modlist/column_visible/{_COLUMN_KEYS[COL_ALSO_IN]}",
            _ALSO_IN_DEFAULT_VISIBLE, type=bool))
        self._tree.setColumnHidden(COL_ALSO_IN, not sichtbar)
        header = self._tree.header()
        s = _view_settings()
        # Die gemerkte Sortierung bleibt -- auch wenn die Spalte kurz fehlt
        ziel = None
        if sichtbar:
            self._tree.setColumnWidth(COL_ALSO_IN, self._standard_width(COL_ALSO_IN))
            if (_KEY_COLUMNS.get(str(s.value("modlist/sort_column", ""))) == COL_ALSO_IN
                    and header.sortIndicatorSection() != COL_ALSO_IN):
                ziel = (COL_ALSO_IN, Qt.SortOrder.DescendingOrder
                        if str(s.value("modlist/sort_order", "asc")) == "desc"
                        else Qt.SortOrder.AscendingOrder)
        elif header.sortIndicatorSection() == COL_ALSO_IN:
            ziel = (COL_PRIORITY, Qt.SortOrder.AscendingOrder)
        if ziel is not None:
            self._restoring = True
            try:
                header.setSortIndicator(*ziel)
            finally:
                self._restoring = False

    def set_column_visible(self, col: int, visible: bool) -> None:
        """Spalte ein- oder ausblenden und die Wahl merken."""
        if (col in _NOT_HIDEABLE or col not in _COLUMN_KEYS or not self._view_features
                or not self._column_offered(col)):
            return
        header = self._tree.header()
        self._tree.setColumnHidden(col, not visible)
        if visible:
            standard = self._standard_width(col)
            if header.sectionSize(col) < standard:
                self._tree.setColumnWidth(col, standard)
        if not visible and col == header.sortIndicatorSection():
            # Unsichtbar sortiert waere Ziehen unerklaerlich gesperrt
            header.setSortIndicator(COL_PRIORITY, Qt.SortOrder.AscendingOrder)
        if not self._restoring:
            _view_settings().setValue(f"modlist/column_visible/{_COLUMN_KEYS[col]}", bool(visible))

    def _apply_saved_view_state(self) -> None:
        """Gespeicherte Spaltenwahl und Sortierung anwenden (mehrfach aufrufbar)."""
        if not self._view_features:
            return
        s = _view_settings()
        header = self._tree.header()
        self._restoring = True
        try:
            for col, key in _COLUMN_KEYS.items():
                visible = col < COL_INSTALLED_AT
                if col == COL_ALSO_IN:
                    visible = _ALSO_IN_DEFAULT_VISIBLE
                name = f"modlist/column_visible/{key}"
                if col not in _NOT_HIDEABLE and s.contains(name):
                    visible = s.value(name, visible, type=bool)
                if not self._column_offered(col):
                    visible = False
                self._tree.setColumnHidden(col, not visible)
            self._widen_visible_columns()

            col = _KEY_COLUMNS.get(str(s.value("modlist/sort_column", "priority")), COL_PRIORITY)
            order = (Qt.SortOrder.DescendingOrder
                     if str(s.value("modlist/sort_order", "asc")) == "desc"
                     else Qt.SortOrder.AscendingOrder)
            if self._tree.isColumnHidden(col):
                col, order = COL_PRIORITY, Qt.SortOrder.AscendingOrder
            if (header.sortIndicatorSection(), header.sortIndicatorOrder()) != (col, order):
                header.setSortIndicator(col, order)
            else:
                ziel = -1 if (col == COL_PRIORITY and order == Qt.SortOrder.AscendingOrder) else col
                if (self._proxy_model.sortColumn() != ziel
                        or (ziel >= 0 and self._proxy_model.sortOrder() != order)):
                    self._on_sort_indicator_changed(col, order)
        finally:
            self._restoring = False

    def set_view_features_enabled(self, enabled: bool) -> None:
        """Sortieren und Spaltenwahl ein-/ausschalten (aus bei BG3).

        Aus: Liste in Prioritätsordnung, Standardspalten, nichts wird gespeichert.
        """
        self._source_model.whole_blocks = enabled
        self.view_features_changed.emit(enabled)
        header = self._tree.header()
        if enabled:
            self._view_features = True
            header.setSectionsClickable(True)
            header.setSortIndicatorShown(True)
            header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self._apply_saved_view_state()
            return
        vorher = self._tree._collapse_allowed()
        self._view_features = False
        self._set_indicator_quietly(COL_PRIORITY, Qt.SortOrder.AscendingOrder)
        self._sort_indicator = (COL_PRIORITY, Qt.SortOrder.AscendingOrder)
        self._proxy_model.sort(-1)
        header.setSectionsClickable(False)
        header.setSortIndicatorShown(False)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        for col in range(COL_NAME, COL_COUNT):
            self._tree.setColumnHidden(col, col in _EXTRA_COLUMNS)
        self._widen_visible_columns()
        if self._tree._collapse_allowed() != vorher:
            self._tree._apply_separator_filter()
        self._update_scrollbar_markings()

    def _build_header_menu(self) -> QMenu:
        menu = QMenu(self)
        header = self._tree.header()
        act_priority = menu.addAction(tr("label.sort_by_priority"))
        act_priority.setMenuRole(QAction.MenuRole.NoRole)
        act_priority.setEnabled(not self.is_priority_order())
        act_priority.triggered.connect(
            lambda checked=False: header.setSortIndicator(
                COL_PRIORITY, Qt.SortOrder.AscendingOrder))
        menu.addSeparator()
        for col in _COLUMN_KEYS:
            if not self._column_offered(col):
                continue
            act = menu.addAction(tr(_COLUMN_TITLES[col]))
            act.setMenuRole(QAction.MenuRole.NoRole)
            act.setCheckable(True)
            act.setChecked(not self._tree.isColumnHidden(col))
            act.setData(col)
            if col in _NOT_HIDEABLE:
                act.setEnabled(False)
            act.toggled.connect(lambda checked, c=col: self.set_column_visible(c, checked))
        return menu

    def _on_header_context_menu(self, pos) -> None:
        self.show_sort_menu(self._tree.header().viewport().mapToGlobal(pos))

    def show_sort_menu(self, global_pos) -> None:
        """Sortierung/Spaltenwahl — Spaltenkopf-Rechtsklick und „Sortieren“."""
        if not self._view_features:
            return
        if self._header_menu is not None:
            self._header_menu.deleteLater()
        self._header_menu = self._build_header_menu()
        self._header_menu.exec(global_pos)

    def apply_theme_metrics(self) -> None:
        """Theme-abhängige Maße nachziehen (Live-Theme-Wechsel):
        Schalter-Spalte, Name-Spalte füllt die Restbreite."""
        # Sortierpfeil neben dem Titel statt am Spaltenrand
        apply_header_arrow_style((self._tree.header(),))
        self._tree.setColumnWidth(COL_CHECK, _check_col_width())
        self._fw_tree.setColumnWidth(0, _check_col_width(with_grip=False))
        self._ps_tree.setColumnWidth(0, _check_col_width(with_grip=False))
        # ALLE Spalten verriegelt (nicht ziehbar), Name- bzw.
        # Beschreibungs-Spalte dehnt sich als Füller bis zur Panelkante
        # (Vorlage: Name = 1fr).
        header = self._tree.header()
        fw_hdr = self._fw_tree.header()
        ps_hdr = self._ps_tree.header()
        for col in range(header.count()):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        for col in range(fw_hdr.count()):
            fw_hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
        fw_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for col in range(ps_hdr.count()):
            ps_hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
        ps_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._widen_visible_columns()

    def flush_column_widths(self) -> None:
        """Flush any pending debounced column-width write."""
        self._ph_frameworks.flush()
        self._ph_presets.flush()
