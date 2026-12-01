"""Baumansichten der Mod-Liste mit Ziehen und Ablegen."""

from PySide6.QtWidgets import QTreeView, QTreeWidget, QAbstractItemView
from PySide6.QtCore import Qt, QModelIndex, Signal, QTimer, QItemSelection
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen

from anvil.core.mod_installer import is_installable_archive
from anvil.models.mod_list_model import (
    COL_CHECK,
    COL_NAME,
    COL_PRIORITY,
    MIME_MOD_ROWS,
    ROLE_IS_SEPARATOR,
    ROLE_FOLDER_NAME,
    ROLE_GROUP_NAME,
    ROLE_IS_GROUP_HEAD,
)
from anvil.widgets._mod_list.scrollbar import SeparatorMarkingScrollBar
from anvil.widgets._mod_list.proxy import ModListProxyModel


class _DropTreeView(QTreeView):
    """QTreeView that accepts external archive file drops in addition to internal DnD."""

    archives_dropped = Signal(list)  # list of file path strings
    archives_dropped_at = Signal(list, int)  # list of file paths + target source row
    reorder_blocked = Signal()  # Ziehversuch, waehrend nicht nach Priorität sortiert ist

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._collapsed_separators: set[str] = set()
        self._collapsible_asc: bool = True
        self._collapsible_dsc: bool = True
        self._extra_extensions: set[str] = set()

        # Install custom scrollbar for separator markings
        self._sep_scrollbar = SeparatorMarkingScrollBar(self)
        self._sep_scrollbar.set_tree_view(self)
        self.setVerticalScrollBar(self._sep_scrollbar)

        # ── Setting 4: Auto-Expand bei Drag & Drop ──
        self._auto_expand_on_drag: bool = False
        self._expand_timer = QTimer(self)
        self._expand_timer.setSingleShot(True)
        self._expand_timer.setInterval(500)
        self._expand_timer.timeout.connect(self._on_expand_timer)
        self._expand_hover_index: QModelIndex = QModelIndex()

        # Auto-scroll during drag & drop
        self._auto_scroll_timer = QTimer(self)
        self._auto_scroll_timer.setInterval(50)
        self._auto_scroll_timer.timeout.connect(self._do_auto_scroll)
        self._auto_scroll_speed: int = 0

        # ── Deferred separator toggle (allows DnD to start) ──
        self._pending_separator_toggle: str | None = None

        # ── Setting 6: Konflikte VON Trenner ──
        self._conflicts_from_separator: bool = False

        # ── Conflict highlighting for selected mod ──
        self._conflict_highlight_on_select: bool = False

        # ── Group manager reference ──
        self._group_manager = None

    def _collapse_allowed(self) -> bool:
        """Einklappen je nach Sortierung; andere Spalten folgen „aufsteigend"."""
        proxy = self.model()
        if not isinstance(proxy, ModListProxyModel) or proxy.is_priority_order():
            return self._collapsible_asc
        if proxy.sortColumn() == COL_PRIORITY:
            return self._collapsible_dsc
        return self._collapsible_asc

    def _apply_separator_filter(self):
        """Recalculate which rows to hide based on collapsed separators and groups."""
        proxy = self.model()
        if not isinstance(proxy, ModListProxyModel):
            return
        source = proxy.sourceModel()
        if not source:
            return

        # Sync collapsed state to source model for data() queries (Settings 5, 7-10)
        source._collapsed_separators = set(self._collapsed_separators)

        if not self._collapse_allowed():
            proxy.set_hidden_rows(set())
            return

        hidden: set[int] = set()
        current_sep_collapsed = False
        # Eine Gruppe ohne Kopfzeile laesst sich nicht aufklappen -- etwa wenn
        # der Kopf bei getrennten Profilen einem anderen Profil gehoert.
        mit_kopf = {
            source.data(source.index(r, 0), ROLE_GROUP_NAME) or ""
            for r in range(source.rowCount())
            if source.data(source.index(r, 0), ROLE_IS_GROUP_HEAD)
        }

        for row in range(source.rowCount()):
            idx = source.index(row, 0)
            is_sep = source.data(idx, ROLE_IS_SEPARATOR)
            if is_sep:
                folder = source.data(idx, ROLE_FOLDER_NAME) or ""
                current_sep_collapsed = folder in self._collapsed_separators
                continue
            if current_sep_collapsed:
                hidden.add(row)
            else:
                # Group collapse: hide non-head members of collapsed groups
                if self._group_manager:
                    group_name = source.data(idx, ROLE_GROUP_NAME) or ""
                    is_head = source.data(idx, ROLE_IS_GROUP_HEAD)
                    if (group_name and not is_head and group_name in mit_kopf
                            and self._group_manager.is_collapsed(group_name)):
                        hidden.add(row)

        proxy.set_hidden_rows(hidden)

    # ── Separator click on any column ────────────────────────────

    def mousePressEvent(self, event):
        """Klick auf Separator/Group-Head merken — Toggle erst in mouseReleaseEvent (damit DnD starten kann)."""
        self._pending_separator_toggle = None
        self._pending_group_toggle = None
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self.indexAt(event.pos())
            if idx.isValid():
                proxy = self.model()
                if isinstance(proxy, ModListProxyModel):
                    source = proxy.sourceModel()
                    source_idx = proxy.mapToSource(idx)
                    if source and source_idx.isValid():
                        is_sep = source.data(source.index(source_idx.row(), 0), ROLE_IS_SEPARATOR)
                        if is_sep and idx.column() != COL_CHECK:
                            folder = source.data(source.index(source_idx.row(), 0), ROLE_FOLDER_NAME) or ""
                            self._pending_separator_toggle = folder
                        elif not is_sep and idx.column() == COL_NAME:
                            # Check if this is a group head click
                            is_head = source.data(source.index(source_idx.row(), 0), ROLE_IS_GROUP_HEAD)
                            if is_head:
                                group_name = source.data(source.index(source_idx.row(), 0), ROLE_GROUP_NAME) or ""
                                if group_name:
                                    self._pending_group_toggle = group_name
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        """Toggle Separator/Group nur wenn KEIN Drag stattfand."""
        if self._pending_separator_toggle is not None:
            folder = self._pending_separator_toggle
            self._pending_separator_toggle = None
            if self.state() != QAbstractItemView.State.DraggingState:
                if folder in self._collapsed_separators:
                    self._collapsed_separators.discard(folder)
                else:
                    self._collapsed_separators.add(folder)
                self._apply_separator_filter()
        if self._pending_group_toggle is not None:
            group_name = self._pending_group_toggle
            self._pending_group_toggle = None
            if self.state() != QAbstractItemView.State.DraggingState:
                if self._group_manager:
                    self._group_manager.toggle_collapsed(group_name)
                    self._apply_separator_filter()
        super().mouseReleaseEvent(event)

    # ── Setting 4: Auto-Expand timer logic ──────────────────────

    def _on_expand_timer(self) -> None:
        """Timer fired: expand the separator we've been hovering over."""
        if not self._expand_hover_index.isValid():
            return
        proxy = self.model()
        if not isinstance(proxy, ModListProxyModel):
            return
        source = proxy.sourceModel()
        if not source:
            return
        source_idx = proxy.mapToSource(self._expand_hover_index)
        if not source_idx.isValid():
            return
        folder = source.data(source.index(source_idx.row(), 0), ROLE_FOLDER_NAME) or ""
        if folder and folder in self._collapsed_separators:
            self._collapsed_separators.discard(folder)
            self._apply_separator_filter()
        self._expand_hover_index = QModelIndex()

    def _stop_expand_timer(self) -> None:
        """Stop the auto-expand timer and clear the hover index."""
        self._expand_timer.stop()
        self._expand_hover_index = QModelIndex()

    # ── Auto-scroll during drag ─────────────────────────────────

    def _do_auto_scroll(self) -> None:
        """Scroll the view during drag based on cursor proximity to edges."""
        if self._auto_scroll_speed == 0:
            self._auto_scroll_timer.stop()
            return
        sb = self.verticalScrollBar()
        sb.setValue(sb.value() + self._auto_scroll_speed)

    def _stop_auto_scroll(self) -> None:
        """Stop the auto-scroll timer."""
        self._auto_scroll_speed = 0
        self._auto_scroll_timer.stop()

    # ── Drag & Drop events ────────────────────────────────────────

    def startDrag(self, supportedActions):
        """Hide selection highlight during drag, restore + reselect after drop."""
        from PySide6.QtGui import QPalette
        proxy = self.model()
        if isinstance(proxy, ModListProxyModel) and not proxy.is_priority_order():
            # Sonst klappt das folgende Loslassen den Trenner um, den man
            # ziehen wollte.
            self._pending_separator_toggle = None
            self._pending_group_toggle = None
            self.reorder_blocked.emit()
            return
        # Save dragged mod names for reselection after drop
        self._dragged_mod_names = []
        if isinstance(proxy, ModListProxyModel):
            source = proxy.sourceModel()
            if source:
                for idx in self.selectedIndexes():
                    if idx.column() == 0:
                        src_idx = proxy.mapToSource(idx)
                        if src_idx.isValid():
                            self._dragged_mod_names.append(source._rows[src_idx.row()].name)
        # Make highlight transparent AFTER pixmap is created (QTimer fires inside drag event loop)
        self._orig_highlight = self.palette().color(QPalette.ColorRole.Highlight)
        QTimer.singleShot(0, self._hide_drag_highlight)
        super().startDrag(supportedActions)  # blocks until drag ends
        # Restore highlight color
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Highlight, self._orig_highlight)
        self.setPalette(pal)
        # Reselect moved mods at new positions
        names = getattr(self, "_dragged_mod_names", [])
        if names and isinstance(proxy, ModListProxyModel):
            source = proxy.sourceModel()
            if source:
                from PySide6.QtCore import QItemSelectionModel
                sel = self.selectionModel()
                sel.clearSelection()
                for i, row_data in enumerate(source._rows):
                    if row_data.name in names:
                        for col in range(source.columnCount()):
                            proxy_idx = proxy.mapFromSource(source.index(i, col))
                            if proxy_idx.isValid():
                                sel.select(proxy_idx, QItemSelectionModel.SelectionFlag.Select)
        self._dragged_mod_names = []

    def _hide_drag_highlight(self):
        """Called via QTimer.singleShot(0) inside drag event loop — after pixmap is rendered."""
        from PySide6.QtGui import QPalette
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Highlight, QColor(0, 0, 0, 0))
        self.setPalette(pal)
        self.viewport().update()

    def dragEnterEvent(self, event):
        super().dragEnterEvent(event)
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    if is_installable_archive(
                        url.toLocalFile(), self._extra_extensions,
                    ):
                        event.acceptProposedAction()
                        return

    def dragMoveEvent(self, event):
        super().dragMoveEvent(event)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

        # Auto-scroll when dragging near edges
        EDGE_SIZE = 40
        pos = event.position().toPoint()
        viewport_height = self.viewport().height()
        y = pos.y()

        if y < EDGE_SIZE:
            ratio = 1.0 - (y / EDGE_SIZE)
            self._auto_scroll_speed = -max(1, int(ratio * 5))
            if not self._auto_scroll_timer.isActive():
                self._auto_scroll_timer.start()
        elif y > viewport_height - EDGE_SIZE:
            ratio = 1.0 - ((viewport_height - y) / EDGE_SIZE)
            self._auto_scroll_speed = max(1, int(ratio * 5))
            if not self._auto_scroll_timer.isActive():
                self._auto_scroll_timer.start()
        else:
            self._stop_auto_scroll()

        # Setting 4: Auto-Expand logic
        if not self._auto_expand_on_drag:
            return

        proxy_idx = self.indexAt(event.position().toPoint())
        if not proxy_idx.isValid():
            self._stop_expand_timer()
            return

        proxy = self.model()
        if not isinstance(proxy, ModListProxyModel):
            return
        source = proxy.sourceModel()
        if not source:
            return
        source_idx = proxy.mapToSource(proxy_idx)
        if not source_idx.isValid():
            self._stop_expand_timer()
            return

        is_sep = source.data(source.index(source_idx.row(), 0), ROLE_IS_SEPARATOR)
        if not is_sep:
            self._stop_expand_timer()
            return

        folder = source.data(source.index(source_idx.row(), 0), ROLE_FOLDER_NAME) or ""
        # Only trigger for collapsed separators (expand them on hover)
        if folder not in self._collapsed_separators:
            self._stop_expand_timer()
            return

        # Check if we're still hovering over the same separator
        if self._expand_hover_index.isValid() and self._expand_hover_index == proxy_idx:
            # Timer already running for this separator, keep going
            return

        # New separator: start timer
        self._stop_expand_timer()
        self._expand_hover_index = proxy_idx
        self._expand_timer.start()

    def dragLeaveEvent(self, event):
        self._stop_auto_scroll()
        self._stop_expand_timer()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._stop_auto_scroll()
        self._stop_expand_timer()
        if event.mimeData().hasUrls():
            paths = []
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    path = url.toLocalFile()
                    if is_installable_archive(path, self._extra_extensions):
                        paths.append(path)
            if paths:
                event.acceptProposedAction()
                proxy = self.model()
                if isinstance(proxy, ModListProxyModel) and not proxy.is_priority_order():
                    # Sortiert sagt die Ablagestelle nichts ueber die Priorität
                    self.archives_dropped.emit(paths)
                    return
                # Compute drop target source row
                proxy_idx = self.indexAt(event.position().toPoint())
                if proxy_idx.isValid():
                    proxy = self.model()
                    if isinstance(proxy, ModListProxyModel):
                        source_idx = proxy.mapToSource(proxy_idx)
                        source = proxy.sourceModel()
                        if source_idx.isValid() and source:
                            target_row = source_idx.row()
                            is_sep = source.data(source.index(target_row, 0), ROLE_IS_SEPARATOR)
                            if is_sep:
                                folder = source.data(source.index(target_row, 0), ROLE_FOLDER_NAME) or ""
                                if folder in self._collapsed_separators:
                                    # K3: Collapsed separator → last child + 1
                                    children = source._get_separator_children(target_row)
                                    target_row = children[-1] + 1 if children else target_row + 1
                                else:
                                    # K1: Expanded separator → after separator row
                                    target_row = target_row + 1
                            # K2: Normal mod → insert at that position
                            self.archives_dropped_at.emit(paths, target_row)
                            return
                # No valid target → append at end (K4 / file manager drop)
                self.archives_dropped.emit(paths)
                return
        # Internal DnD (mod reorder)
        # Detect if a separator is being moved — auto-collapse after drop
        _sep_to_collapse = None
        from anvil.models.mod_list_model import MIME_MOD_ROWS
        if event.mimeData().hasFormat(MIME_MOD_ROWS):
            from PySide6.QtCore import QDataStream, QIODevice
            raw = event.mimeData().data(MIME_MOD_ROWS)
            stream = QDataStream(raw, QIODevice.OpenModeFlag.ReadOnly)
            rows = []
            while not stream.atEnd():
                rows.append(stream.readInt32())
            if len(rows) == 1:
                proxy = self.model()
                if isinstance(proxy, ModListProxyModel):
                    source = proxy.sourceModel()
                    if source and 0 <= rows[0] < source.rowCount():
                        is_sep = source.data(source.index(rows[0], 0), ROLE_IS_SEPARATOR)
                        if is_sep:
                            _sep_to_collapse = source.data(source.index(rows[0], 0), ROLE_FOLDER_NAME) or ""

        super().dropEvent(event)

        # Auto-collapse the moved separator (Anforderung 4)
        if _sep_to_collapse and _sep_to_collapse not in self._collapsed_separators:
            self._collapsed_separators.add(_sep_to_collapse)
            self._apply_separator_filter()

    # ── Setting 6: Selection-based conflict highlighting ──────────

    def selectionChanged(self, selected: QItemSelection, deselected: QItemSelection) -> None:
        """Handle Setting 6 (separator conflict highlighting) and mod conflict highlighting."""
        super().selectionChanged(selected, deselected)

        if not self._conflicts_from_separator and not self._conflict_highlight_on_select:
            return

        proxy = self.model()
        if not isinstance(proxy, ModListProxyModel):
            return
        source = proxy.sourceModel()
        if not source:
            return

        sel_model = self.selectionModel()
        if sel_model is None:
            return
        selected_indexes = sel_model.selectedRows()

        # Multi-select or no selection → clear all highlights
        if len(selected_indexes) != 1:
            source.set_highlighted_rows(set())
            source.set_conflict_highlight(set(), set())
            return

        proxy_idx = selected_indexes[0]
        source_idx = proxy.mapToSource(proxy_idx)
        if not source_idx.isValid():
            source.set_highlighted_rows(set())
            source.set_conflict_highlight(set(), set())
            return

        row = source_idx.row()
        if row >= len(source._rows):
            source.set_highlighted_rows(set())
            source.set_conflict_highlight(set(), set())
            return

        r = source._rows[row]

        if r.is_separator:
            # Separator selected → clear mod conflict highlights, apply Setting 6
            source.set_conflict_highlight(set(), set())

            if not self._conflicts_from_separator:
                source.set_highlighted_rows(set())
                return

            # Only for collapsed separators
            if r.folder_name not in self._collapsed_separators:
                source.set_highlighted_rows(set())
                return

            # Collect folder_names of mods that conflict with children
            child_conflict_mods: set[str] = set()
            children = source._get_separator_children(row)
            for child_row in children:
                child = source._rows[child_row]
                if isinstance(child.conflicts, dict) and child.conflicts.get("type", ""):
                    for mod_name in child.conflicts.get("win_mods_list", []):
                        child_conflict_mods.add(mod_name)
                    for mod_name in child.conflicts.get("lose_mods_list", []):
                        child_conflict_mods.add(mod_name)

            if not child_conflict_mods:
                source.set_highlighted_rows(set())
                return

            # Find source rows outside this separator that match conflicting mod names
            children_set = set(children)
            children_set.add(row)  # Exclude the separator itself
            highlighted: set[int] = set()
            for i, mod_row in enumerate(source._rows):
                if i in children_set:
                    continue
                if mod_row.folder_name in child_conflict_mods:
                    highlighted.add(i)
            source.set_highlighted_rows(highlighted)
        else:
            # Normal mod selected → clear Setting 6, apply conflict highlighting
            source.set_highlighted_rows(set())

            if not self._conflict_highlight_on_select:
                source.set_conflict_highlight(set(), set())
                return

            if not isinstance(r.conflicts, dict) or not r.conflicts.get("type", ""):
                source.set_conflict_highlight(set(), set())
                return

            # Build win/lose row sets from conflict data
            win_names = set(r.conflicts.get("win_mods_list", []))
            lose_names = set(r.conflicts.get("lose_mods_list", []))

            win_rows: set[int] = set()
            lose_rows: set[int] = set()
            for i, mod_row in enumerate(source._rows):
                if mod_row.folder_name in lose_names:
                    lose_rows.add(i)   # Lose takes priority (criterion 10)
                elif mod_row.folder_name in win_names:
                    win_rows.add(i)

            source.set_conflict_highlight(win_rows, lose_rows)


def _lock_overlay(painter: QPainter, rect, theme_color) -> None:
    """Gesperrte Framework-Zeile: dezente Glasschicht, rechts ein feines Schloss.

    Farben aus dem Design: das Glas in der Textfarbe (hell auf dunkel,
    dunkel auf hell), das Schloss in der gedaempften Textfarbe.
    """
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    glas = QColor(theme_color("txt", "#e7e9ed"))
    oben, unten = QColor(glas), QColor(glas)
    oben.setAlpha(22)
    unten.setAlpha(6)
    verlauf = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    verlauf.setColorAt(0, oben)
    verlauf.setColorAt(1, unten)
    painter.fillRect(rect, verlauf)
    kante = QColor(glas)
    kante.setAlpha(30)
    painter.setPen(QPen(kante, 1))
    painter.drawLine(rect.left(), rect.top(), rect.right(), rect.top())

    farbe = QColor(theme_color("txt3", "#8a919c"))
    farbe.setAlpha(170)
    h = max(9.0, min(14.0, rect.height() * 0.48))
    b = h * 0.78
    # Rechts am Zeilenende -- dort steht kein Text
    x = rect.right() - b - 10
    y = rect.center().y() - h / 2
    koerper_h = h * 0.58
    stift = QPen(farbe, 1.3)
    painter.setPen(stift)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(x, y + h - koerper_h, b, koerper_h, 1.6, 1.6)
    buegel = QPainterPath()
    rand = b * 0.2
    buegel.moveTo(x + rand, y + h - koerper_h)
    buegel.lineTo(x + rand, y + h * 0.28)
    buegel.arcTo(x + rand, y, b - 2 * rand, h * 0.56, 180, -180)
    buegel.lineTo(x + b - rand, y + h - koerper_h)
    painter.drawPath(buegel)
    painter.restore()


class _DropFrameworkTree(QTreeWidget):
    """QTreeWidget that accepts external archive file drops for framework installation."""

    archives_dropped = Signal(list)  # list of file path strings

    def drawRow(self, painter, option, index):
        super().drawRow(painter, option, index)
        fw = index.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)
        if isinstance(fw, dict) and fw.get("locked") and fw.get("installed"):
            from anvil.styles.dark_theme import theme_color
            _lock_overlay(painter, option.rect, theme_color)

    def dragEnterEvent(self, event):
        print(f"[FW-TREE] dragEnterEvent: hasUrls={event.mimeData().hasUrls()}", flush=True)
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    path = url.toLocalFile()
                    print(f"[FW-TREE] dragEnter url: {path}", flush=True)
                    if is_installable_archive(path):
                        event.acceptProposedAction()
                        return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        print(f"[FW-TREE] dropEvent: hasUrls={event.mimeData().hasUrls()}", flush=True)
        if event.mimeData().hasUrls():
            paths = []
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    path = url.toLocalFile()
                    print(f"[FW-TREE] drop url: {path}", flush=True)
                    if is_installable_archive(path):
                        paths.append(path)
            if paths:
                print(f"[FW-TREE] emitting archives_dropped: {paths}", flush=True)
                event.acceptProposedAction()
                self.archives_dropped.emit(paths)
                return
        super().dropEvent(event)
