"""Tabellen-/Baum-Elemente und Spezial-Widgets des Game-Panels."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QTreeWidget,
    QTreeWidgetItem,
    QAbstractItemView,
    QStyle,
    QStyleOptionHeader,
)
from PySide6.QtGui import QFontMetrics
from PySide6.QtCore import Qt, QSize, QRect, Signal, QUrl, QMimeData, QTimer

from anvil.styles.header_arrow_style import header_title_font, title_arrow_width


class _NumericSortItem(QTableWidgetItem):
    """QTableWidgetItem that sorts by UserRole data (numeric) instead of text."""
    def __lt__(self, other):
        val = self.data(Qt.ItemDataRole.UserRole)
        other_val = other.data(Qt.ItemDataRole.UserRole)
        if val is not None and other_val is not None:
            return val < other_val
        return super().__lt__(other)


def _sort_title_width(header: QHeaderView, column: int) -> int:
    """Breite, in der Titel und Sortierpfeil im aktiven Stil nebeneinander passen."""
    header.ensurePolished()
    style = header.style()
    opt = QStyleOptionHeader()
    opt.initFrom(header)
    opt.orientation = Qt.Orientation.Horizontal
    opt.section = column
    opt.text = str(header.model().headerData(column, Qt.Orientation.Horizontal) or "")
    opt.rect = QRect(0, 0, header.sectionSize(column),
                     max(header.height(), header.sizeHint().height()))
    # QSize(0, 0) statt QSize(): sonst misst der Stil mit der Schrift des
    # Widgets statt mit der Schrift der Kopfzeilen-Regel
    width = style.sizeFromContents(
        QStyle.ContentsType.CT_HeaderSection, opt, QSize(0, 0), header).width()
    opt.sortIndicator = QStyleOptionHeader.SortIndicator.SortDown
    arrow = style.subElementRect(QStyle.SubElement.SE_HeaderArrow, opt, header)
    width += arrow.width() + 2
    # Der Pfeil steht neben dem Titel, mittig braucht er mehr Platz
    alignment = header.model().headerData(
        column, Qt.Orientation.Horizontal, Qt.ItemDataRole.TextAlignmentRole)
    alignment = (header.defaultAlignment() if alignment is None
                 else Qt.AlignmentFlag(int(alignment)))
    text_width = QFontMetrics(header_title_font(header)).horizontalAdvance(opt.text)
    width = max(width, title_arrow_width(text_width, alignment))
    return width


_FOLDER_ROLE = Qt.ItemDataRole.UserRole + 1


class _SortKeyTreeItem(QTreeWidgetItem):
    """Sortiert nach dem Rohwert in UserRole, sonst nach dem Text.

    Traegt Spalte 0 den Ordner-Merker (_FOLDER_ROLE), stehen Ordner in jeder
    Spalte und Richtung vor Dateien.
    """

    def __lt__(self, other):
        tree = self.treeWidget()
        col = tree.sortColumn() if tree is not None else 0
        a_dir = self.data(0, _FOLDER_ROLE)
        b_dir = other.data(0, _FOLDER_ROLE)
        if a_dir is not None and b_dir is not None and bool(a_dir) != bool(b_dir):
            # Qt dreht bei absteigend den Vergleich um — hier zurueckdrehen
            descending = (
                tree is not None
                and tree.header().sortIndicatorOrder() == Qt.SortOrder.DescendingOrder
            )
            return bool(a_dir) != descending
        a = self.data(col, Qt.ItemDataRole.UserRole)
        b = other.data(col, Qt.ItemDataRole.UserRole)
        if a is not None and b is not None:
            return a < b
        return self.text(col).casefold() < other.text(col).casefold()


class _PluginOrderTree(QTreeWidget):
    """Top-level-only plugin tree that reports a completed internal drop."""

    order_dropped = Signal()
    drag_blocked = Signal()  # Ziehversuch, waehrend nicht nach Index sortiert ist

    # Gesetzt vom GamePanel: sortierte Ansicht ist nicht die Ladereihenfolge
    order_locked = False

    def startDrag(self, supportedActions) -> None:
        if self.order_locked:
            self.drag_blocked.emit()
            return
        super().startDrag(supportedActions)

    def dropEvent(self, event) -> None:
        if self.order_locked:
            event.ignore()
            return
        before = [
            id(self.topLevelItem(index))
            for index in range(self.topLevelItemCount())
        ]
        super().dropEvent(event)
        after = [
            id(self.topLevelItem(index))
            for index in range(self.topLevelItemCount())
        ]
        if event.isAccepted() and before != after:
            QTimer.singleShot(0, self.order_dropped.emit)


class _DraggableDownloadTable(QTableWidget):
    """QTableWidget that supports dragging archive rows as file URIs."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)

    def mimeData(self, items):
        mime = QMimeData()
        urls = []
        rows_seen = set()
        for item in items:
            r = item.row()
            if r in rows_seen:
                continue
            rows_seen.add(r)
            name_item = self.item(r, 0)
            if name_item and name_item.data(Qt.ItemDataRole.UserRole + 2):
                continue  # Separator-Zeile überspringen
            if name_item:
                path = name_item.data(Qt.ItemDataRole.UserRole)
                if path:
                    p = Path(path)
                    # Skip files still being downloaded (.part exists)
                    if Path(str(p) + ".part").exists():
                        continue
                    if not p.exists():
                        continue
                    urls.append(QUrl.fromLocalFile(str(path)))
        if urls:
            mime.setUrls(urls)
        return mime
