"""Baumansichten der Mod-Liste mit Ziehen und Ablegen."""

from PySide6.QtWidgets import (
    QApplication, QTreeView, QTreeWidget, QAbstractItemView, QStyle, QStyleOptionViewItem,
)
from PySide6.QtCore import Qt, QEvent, QModelIndex, QPoint, Signal, QTimer, QItemSelection
from PySide6.QtGui import QColor, QPainter

from anvil.core.mod_installer import is_installable_archive
from anvil.models.mod_list_model import (
    COL_CHECK,
    COL_NAME,
    COL_PRIORITY,
    COL_VERSION,
    MIME_MOD_ROWS,
    ROLE_IS_SEPARATOR,
    ROLE_IS_SUBSEPARATOR,
    ROLE_FOLDER_NAME,
    ROLE_GROUP_NAME,
    ROLE_IS_GROUP_HEAD,
)
from anvil.widgets._mod_list.scrollbar import SeparatorMarkingScrollBar
from anvil.widgets._mod_list.proxy import ModListProxyModel
from anvil.widgets._mod_list import drop_target, scroll_anchor


def auto_scroll_speed(y: int, height: int) -> int:
    """Pixel pro Schritt beim Ziehen nahe am Rand (negativ = nach oben)."""
    rand = max(30, min(80, height // 6))
    schnell = max(40, height // 4)
    if y < rand:
        anteil = 1.0 - max(0, y) / rand
    elif y > height - rand:
        anteil = 1.0 - max(0, height - y) / rand
    else:
        return 0
    tempo = max(2, int(anteil * anteil * schnell))
    return -tempo if y < rand else tempo


class _DropTreeView(QTreeView):
    """QTreeView that accepts external archive file drops in addition to internal DnD."""

    archives_dropped = Signal(list)  # list of file path strings
    archives_dropped_at = Signal(list, int)  # list of file paths + target source row
    reorder_blocked = Signal()  # Ziehversuch, waehrend nicht nach Priorität sortiert ist
    update_clicked = Signal(str)  # Klick auf das Update-Symbol (Ordnername)
    # Ziehen über der Liste: schwebende Leisten lassen die Maus dann durch
    drag_active = Signal(bool)

    def set_extra_bottom(self, px: int) -> None:
        """So viele Pixel lässt sich die Liste unter die letzte Zeile rollen --
        damit die letzten Mods nicht unter den schwebenden Leisten bleiben."""
        if px != self._extra_bottom:
            self._extra_bottom = px
            self.updateGeometries()

    def _content_bottom(self) -> int:
        """Unterkante der letzten sichtbaren Zeile (im Viewport)."""
        model = self.model()
        if model is None or model.rowCount() == 0:
            return 0
        idx = model.index(model.rowCount() - 1, 0)
        while self.isExpanded(idx) and model.rowCount(idx) > 0:
            idx = model.index(model.rowCount(idx) - 1, 0, idx)
        return self.visualRect(idx).bottom() + 1

    def updateGeometries(self) -> None:  # noqa: N802
        sb = self.verticalScrollBar()
        # super() kürzt den Wert auf das natürliche Maximum -- danach zurück
        alt = sb.value()
        super().updateGeometries()
        self._extend_scroll(alt)

    def scrollTo(self, index, hint=QAbstractItemView.ScrollHint.EnsureVisible) -> None:  # noqa: N802
        # Qt rechnet hier den Rollbereich selbst neu -- am Zusatzplatz vorbei
        sb = self.verticalScrollBar()
        vorher, alt = sb.maximum(), sb.value()
        super().scrollTo(index, hint)
        if sb.maximum() != vorher:
            # Hat Qt den Wert nur aufs natürliche Ende gekürzt: alten zurück
            self._extend_scroll(alt if sb.value() == sb.maximum() else sb.value())
        extra = getattr(self, "_extra_bottom", 0)
        if extra <= 0 or not index.isValid():
            return
        r = self.visualRect(index)
        if r.top() < 0:
            sb.setValue(sb.value() + r.top())  # oben abgeschnitten
            return
        if hint in (QAbstractItemView.ScrollHint.PositionAtTop,
                    QAbstractItemView.ScrollHint.PositionAtCenter):
            return
        # Zeile nicht unter den schwebenden Leisten stehen lassen
        unten = r.bottom() + 1
        grenze = self.viewport().height() - extra
        if unten > grenze:
            sb.setValue(min(sb.maximum(), sb.value() + unten - grenze))

    def _extend_scroll(self, alt: int) -> None:
        sb = self.verticalScrollBar()
        extra = getattr(self, "_extra_bottom", 0)
        if extra <= 0:
            return
        if sb.maximum() > 0:
            sb.setMaximum(sb.maximum() + extra)
        else:
            # Alles passt hinein: nur rollen, wenn die Leisten Zeilen verdecken
            unten = self._content_bottom()
            frei = self.viewport().height() - unten
            if unten > 0 and frei < extra:
                sb.setMaximum(extra - frei)
        if alt > sb.value():
            sb.setValue(min(alt, sb.maximum()))

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pending_update_row = -1
        self._hand_cursor = False
        self.viewport().setMouseTracking(True)
        # Erst melden, wenn kein Doppelklick folgt -- der oeffnet die Details
        self._update_click_timer = QTimer(self)
        self._update_click_timer.setSingleShot(True)
        self._update_click_timer.timeout.connect(
            lambda: self.update_clicked.emit(self._update_click_folder))
        self._update_click_folder = ""
        self._update_press_pos = QPoint()
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._collapsed_separators: set[str] = set()
        self._collapsible_asc: bool = True
        self._collapsible_dsc: bool = True
        self._extra_extensions: set[str] = set()
        # Platz zum Weiterrollen unter der letzten Zeile (schwebende Leisten)
        self._extra_bottom = 0
        self._own_drag = False
        self._drop_mark = self._drop_rows = self._drop_pos = None   # drop_target
        self._drop_check = False

        # Install custom scrollbar for separator markings
        self._sep_scrollbar = SeparatorMarkingScrollBar(self)
        self._sep_scrollbar.set_tree_view(self)
        self.setVerticalScrollBar(self._sep_scrollbar)
        scroll_anchor.watch(self)

        # ── Setting 4: Auto-Expand bei Drag & Drop ──
        self._auto_expand_on_drag: bool = False
        self._expand_timer = QTimer(self)
        self._expand_timer.setSingleShot(True)
        self._expand_timer.setInterval(500)
        self._expand_timer.timeout.connect(self._on_expand_timer)
        self._expand_hover_index: QModelIndex = QModelIndex()

        # Auto-scroll during drag & drop
        self._auto_scroll_timer = QTimer(self)
        self._auto_scroll_timer.setInterval(25)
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

    def toggle_separator(self, folder: str) -> None:
        self._collapsed_separators ^= {folder}
        self._apply_separator_filter()
        self.toggled_separator = folder     # das Neubauen der Liste verwirft die Auswahl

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

        current_sub_collapsed = False
        for row in range(source.rowCount()):
            idx = source.index(row, 0)
            is_sep = source.data(idx, ROLE_IS_SEPARATOR)
            if is_sep:
                folder = source.data(idx, ROLE_FOLDER_NAME) or ""
                current_sep_collapsed = folder in self._collapsed_separators
                current_sub_collapsed = False
                continue
            if source.data(idx, ROLE_IS_SUBSEPARATOR):
                # Unter-Trenner: verschwindet mit seinem Trenner, klappt selbst seine Mods zu
                folder = source.data(idx, ROLE_FOLDER_NAME) or ""
                current_sub_collapsed = folder in self._collapsed_separators
                if current_sep_collapsed:
                    hidden.add(row)
                continue
            if current_sep_collapsed or current_sub_collapsed:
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

    def _update_icon_row(self, pos) -> int:
        """Quellzeile, wenn *pos* auf dem Update-Symbol einer Mod liegt, sonst -1."""
        idx = self.indexAt(pos)
        if not idx.isValid() or idx.column() != COL_VERSION:
            return -1
        proxy = self.model()
        if not isinstance(proxy, ModListProxyModel):
            return -1
        source_idx = proxy.mapToSource(idx)
        source = proxy.sourceModel()
        if not source_idx.isValid() or source is None:
            return -1
        head = source.index(source_idx.row(), 0)
        if source.data(head, ROLE_IS_SEPARATOR) or source.data(head, ROLE_IS_SUBSEPARATOR):
            return -1
        if idx.data(Qt.ItemDataRole.DecorationRole) is None:
            return -1
        zeilen = getattr(source, "_rows", None)
        if zeilen is not None and 0 <= source_idx.row() < len(zeilen) and \
                not getattr(zeilen[source_idx.row()], "update_info", ()):
            return -1   # Sanduhr (Spiel-Patch), kein Update
        opt = QStyleOptionViewItem()
        self.initViewItemOption(opt)
        opt.rect = self.visualRect(idx)
        self.itemDelegateForIndex(idx).initStyleOption(opt, idx)
        rect = self.style().subElementRect(
            QStyle.SubElement.SE_ItemViewItemDecoration, opt, self)
        if rect.isEmpty():
            return -1
        return source_idx.row() if rect.adjusted(-3, -3, 3, 3).contains(pos) else -1

    def mouseDoubleClickEvent(self, event):
        # Laeuft der Zeitgeber noch, gehoert dieser Doppelklick zum Symbol-Klick
        # (jeder andere Druck dazwischen haette ihn schon gemeldet): verwerfen
        self._update_click_timer.stop()
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.NoButton:
            ueber = self._update_icon_row(event.position().toPoint()) >= 0
            if ueber != self._hand_cursor:
                self._hand_cursor = ueber
                if ueber:
                    self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
                else:
                    self.viewport().unsetCursor()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hand_cursor:
            self._hand_cursor = False
            self.viewport().unsetCursor()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        """Klick auf Separator/Group-Head merken — Toggle erst in mouseReleaseEvent (damit DnD starten kann)."""
        self._pending_separator_toggle = None
        self._pending_group_toggle = None
        self._pending_update_row = -1
        if self._update_click_timer.isActive():
            # Neuer Druck (links, rechts, Strg …), kein Doppelklick -- der kaeme als
            # eigenes Ereignis: der Klick aufs Symbol davor zaehlt, und zwar vor
            # allem, was dieser Druck ausloest (z. B. ein Kontextmenue)
            self._update_click_timer.stop()
            self.update_clicked.emit(self._update_click_folder)
        self._update_press_pos = event.position().toPoint()
        # Qt reicht auch den zweiten Druck eines Doppelklicks hierher durch --
        # der ist nie ein Klick aufs Symbol (auch nicht in der Nachbarzeile).
        # Strg/Umschalt waehlen nur aus.
        if (event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton
                and event.modifiers() == Qt.KeyboardModifier.NoModifier):
            self._pending_update_row = self._update_icon_row(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self.indexAt(event.pos())
            if idx.isValid():
                proxy = self.model()
                if isinstance(proxy, ModListProxyModel):
                    source = proxy.sourceModel()
                    source_idx = proxy.mapToSource(idx)
                    if source and source_idx.isValid():
                        head = source.index(source_idx.row(), 0)
                        is_sep = (source.data(head, ROLE_IS_SEPARATOR)
                                  or source.data(head, ROLE_IS_SUBSEPARATOR))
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
        zeile, self._pending_update_row = self._pending_update_row, -1
        if (zeile >= 0 and event.button() == Qt.MouseButton.LeftButton
                and self._update_icon_row(event.position().toPoint()) == zeile
                # Ein Zittern beim Klicken ist noch kein Ziehen
                and (event.position().toPoint() - self._update_press_pos).manhattanLength()
                < QApplication.startDragDistance()):
            source = self.model().sourceModel()
            # Der Name, nicht die Zeile: bis zum Melden kann die Liste neu laden
            self._update_click_folder = source.data(source.index(zeile, 0), ROLE_FOLDER_NAME) or ""
            if self._update_click_folder:
                self._update_click_timer.start(QApplication.doubleClickInterval())
        if self._pending_separator_toggle is not None:
            folder = self._pending_separator_toggle
            self._pending_separator_toggle = None
            if self.state() != QAbstractItemView.State.DraggingState:
                self.toggle_separator(folder)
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
            drop_target.retrack(self)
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
        drop_target.retrack(self)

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
        self._own_drag = True
        self.drag_active.emit(True)
        try:
            super().startDrag(supportedActions)  # blocks until drag ends
        finally:
            self._own_drag = False
            self.drag_active.emit(False)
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
        # Mods: eigene Linie + Rahmen um den Ziel-Trenner (drop_target)
        self.setDropIndicatorShown(not event.mimeData().hasFormat(MIME_MOD_ROWS))
        super().dragEnterEvent(event)
        self.drag_active.emit(True)
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    if is_installable_archive(
                        url.toLocalFile(), self._extra_extensions,
                    ):
                        event.acceptProposedAction()
                        return

    def selectedIndexes(self):
        # drop_target.checking: Qt lehnt sonst gewählte Zeilen als Ziel ab
        return [] if self._drop_check else super().selectedIndexes()

    def dragMoveEvent(self, event):
        with drop_target.checking(self):
            super().dragMoveEvent(event)
        drop_target.track(self, event)
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

        # Auto-scroll when dragging near edges
        # Je näher am Rand, desto schneller -- ganz am Rand eine Viertel-
        # Seite pro Schritt, damit auch lange Listen schnell durchlaufen
        pos = event.position().toPoint()
        viewport_height = self.viewport().height()
        y = pos.y()
        speed = auto_scroll_speed(y, viewport_height)
        if speed:
            self._auto_scroll_speed = speed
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

        head = source.index(source_idx.row(), 0)
        is_sep = source.data(head, ROLE_IS_SEPARATOR) or source.data(head, ROLE_IS_SUBSEPARATOR)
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

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._drop_mark is not None:
            maler = QPainter(self.viewport())
            try:
                drop_target.paint(self, maler)
            finally:
                maler.end()

    def dragLeaveEvent(self, event):
        drop_target.clear(self)
        self._stop_auto_scroll()
        self._stop_expand_timer()
        super().dragLeaveEvent(event)
        if not self._own_drag:
            self.drag_active.emit(False)

    def dropEvent(self, event):
        drop_target.clear(self)
        self._stop_auto_scroll()
        self._stop_expand_timer()
        if not self._own_drag:
            self.drag_active.emit(False)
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
                            head = source.index(target_row, 0)
                            is_sep = (source.data(head, ROLE_IS_SEPARATOR)
                                      or source.data(head, ROLE_IS_SUBSEPARATOR))
                            if is_sep:
                                folder = source.data(source.index(target_row, 0), ROLE_FOLDER_NAME) or ""
                                if folder in self._collapsed_separators:
                                    # K3: Collapsed separator → Ende (vor dem ersten Unter-Trenner)
                                    target_row = source._block_insert_row(target_row)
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
                        head = source.index(rows[0], 0)
                        is_sep = (source.data(head, ROLE_IS_SEPARATOR)
                                  or source.data(head, ROLE_IS_SUBSEPARATOR))
                        if is_sep:
                            _sep_to_collapse = source.data(source.index(rows[0], 0), ROLE_FOLDER_NAME) or ""

        with drop_target.checking(self):
            super().dropEvent(event)

        # Auto-collapse the moved separator (Anforderung 4)
        if _sep_to_collapse and _sep_to_collapse not in self._collapsed_separators:
            self._collapsed_separators.add(_sep_to_collapse)
            self._apply_separator_filter()

    # ── Setting 6: Selection-based conflict highlighting ──────────

    def selectionChanged(self, selected: QItemSelection, deselected: QItemSelection) -> None:
        """Handle Setting 6 (separator conflict highlighting) and mod conflict highlighting."""
        super().selectionChanged(selected, deselected)
        # Erst danach hervorheben: die Auswahl aendert sich auch mitten im
        # Umbau des Filters (Suche geleert). Ein dataChanged genau dann
        # liess den Filter Zeilen doppelt einfuegen und lief im Kreis, bis
        # Python abbrach -- im Flatpak ein Absturz.
        if not getattr(self, "_highlight_pending", False):
            self._highlight_pending = True
            QTimer.singleShot(0, self, self._highlight_later)

    def _highlight_later(self) -> None:
        self._highlight_pending = False
        self._highlight_for_selection()

    def _highlight_for_selection(self) -> None:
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

        if r.is_separator or r.is_subseparator:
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


class _DropFrameworkTree(QTreeWidget):
    """QTreeWidget that accepts external archive file drops for framework installation."""

    archives_dropped = Signal(list)  # list of file path strings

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
