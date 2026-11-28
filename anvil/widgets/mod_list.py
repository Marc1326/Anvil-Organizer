"""Mod-Liste (QTreeView) + Filter-Leiste."""

from pathlib import Path

from PySide6.QtWidgets import (
    QMenu,
    QWidget,
    QVBoxLayout,
    QTreeView,
    QTreeWidget,
    QTreeWidgetItem,
    QSplitter,
    QSplitterHandle,
    QAbstractItemView,
    QStyledItemDelegate,
    QHeaderView,
    QScrollBar,
    QStyle,
    QStyleOptionSlider,
    QStyleOptionViewItem,
)
from PySide6.QtCore import Qt, QSortFilterProxyModel, QModelIndex, QSize, QRect, Signal, QPoint, QTimer, QItemSelection, QSettings, QEvent
from PySide6.QtGui import QAction, QFont, QFontMetrics, QPainter, QColor, QPen, QBrush

from anvil.core.mod_installer import is_installable_archive
from anvil.core.translator import tr
from anvil.core.persistent_header import PersistentHeader
from anvil.styles.dark_theme import theme_color
from anvil.styles.header_arrow_style import (
    apply_header_arrow_style, header_title_font, title_arrow_width,
)
from anvil.widgets.collapsible_bar import CollapsibleSectionBar
from anvil.models.mod_list_model import (
    ModListModel, COL_CHECK, COL_NAME, COL_CONFLICTS, COL_MARKERS, COL_CATEGORY, COL_VERSION,
    COL_PRIORITY, COL_INSTALLED_AT, COL_SIZE, COL_DOWNLOAD_DATE, COL_ARCHIVE_SIZE, COL_COUNT,
    MIME_MOD_ROWS, ROLE_IS_SEPARATOR, ROLE_FOLDER_NAME, ROLE_SEP_COLOR, ROLE_IS_DATA_OVERRIDE,
    ROLE_GROUP_NAME, ROLE_IS_GROUP_HEAD, ROLE_CONFLICT_TYPE,
)


def _modern_active() -> bool:
    """True wenn ein modernes Theme (Anvil Dunkel/Hell) geladen ist."""
    return bool(theme_color("panel2", ""))


# Standard-Balkenfarbe für Separatoren ohne eigene Farbe (Handoff: Violett)
_SEP_BAR_DEFAULT = "#6f63b8"

# Klassik-Stil der Abschnittsleisten unter der Mod-Liste. Das moderne Theme
# wirft ihn weg und greift über #sectionBar aus dem QSS.
_SECTION_BAR_STYLE = (
    "QLabel { font-weight: bold; padding: 4px 6px; "
    "background: #1a2a3a; border-bottom: 1px solid #333; }"
)


# Hoehe der Leisten unter der Mod-Liste. Hoeher als der Standard, damit
# Text und Schalter nicht am Rand kleben.
_SECTION_BAR_HEIGHT = 34

# So hoch bleibt die Mod-Liste immer -- beim Ziehen, Aufklappen und
# Verkleinern des Fensters (Mindesthoehe im Splitter).
_MOD_LIST_MIN = 120

# So hoch geht ein Bereich per Klick auf, solange keine gezogene Hoehe
# gemerkt ist.
_SECTION_OPEN_HEIGHT = 220

# Erscheint ein offener Bereich zum ersten Mal (Programmstart, Einblenden),
# bekommt er nur so viel -- ein paar Zeilen, die Mod-Liste bleibt vorn.
_SECTION_AUTO_HEIGHT = 130

# Leiste (34) + Spaltenkopf (20-22) + eine Zeile (bis 32). Bei dieser
# Hoehe oder weniger ist im Bereich keine Zeile zu sehen: die Liste wird
# ausgeblendet, und offen lassen ihn weder Klick noch Ziehen.
_TREE_MIN_VISIBLE = 90

# Stabile Namen fuer die Einstellungen -- Spaltennummern koennen sich aendern.
_COLUMN_KEYS = {
    COL_NAME: "name",
    COL_CONFLICTS: "conflicts",
    COL_MARKERS: "markers",
    COL_CATEGORY: "category",
    COL_VERSION: "version",
    COL_PRIORITY: "priority",
    COL_INSTALLED_AT: "installed_at",
    COL_SIZE: "size",
    COL_DOWNLOAD_DATE: "download_date",
    COL_ARCHIVE_SIZE: "archive_size",
}
_KEY_COLUMNS = {key: col for col, key in _COLUMN_KEYS.items()}
_COLUMN_TITLES = {
    COL_NAME: "label.header_mod_name",
    COL_CONFLICTS: "label.header_conflicts",
    COL_MARKERS: "label.header_markers",
    COL_CATEGORY: "label.header_category",
    COL_VERSION: "label.header_version",
    COL_PRIORITY: "label.header_priority",
    COL_INSTALLED_AT: "label.header_installed_at",
    COL_SIZE: "label.header_mod_size",
    COL_DOWNLOAD_DATE: "label.header_download_date",
    COL_ARCHIVE_SIZE: "label.header_archive_size",
}
_DEFAULT_WIDTHS = {
    COL_NAME: 300,
    COL_CONFLICTS: 80,
    COL_MARKERS: 80,
    COL_CATEGORY: 100,
    COL_VERSION: 80,
    # Titel + Sortierpfeil brauchen in allen Sprachen etwa 90 px
    COL_PRIORITY: 90,
    COL_INSTALLED_AT: 130,
    COL_SIZE: 80,
    COL_DOWNLOAD_DATE: 130,
    COL_ARCHIVE_SIZE: 90,
}
# Ohne Priorität gäbe es keinen Weg zurück in die Ordnung, in der man ziehen kann.
_NOT_HIDEABLE = {COL_CHECK, COL_NAME, COL_PRIORITY}
_EXTRA_COLUMNS = (COL_INSTALLED_AT, COL_SIZE, COL_DOWNLOAD_DATE, COL_ARCHIVE_SIZE)
# Breitester Wert, den die Zusatzspalten anzeigen -- er soll ganz hineinpassen
_SAMPLE_VALUES = {
    COL_INSTALLED_AT: "2026-09-14 21:27",
    COL_SIZE: "1023.99 MB",
    COL_DOWNLOAD_DATE: "2026-09-14 21:27",
    COL_ARCHIVE_SIZE: "1023.99 MB",
}
# Kopf klassisch: Innenabstand 2 x 5 px und Sortierpfeil 10 px mit 4 px Rand
# (modern rechnet title_arrow_width, der Pfeil steht dort neben dem Titel)
_HEADER_TITLE_EXTRA = 24


def _view_settings() -> QSettings:
    path = str(Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf")
    return QSettings(path, QSettings.Format.IniFormat)


def _check_col_width(with_grip: bool = True) -> int:
    """Breite der Schalter-Spalte: modern (Schalter+Griff) vs. klassisch (Kreis)."""
    if _modern_active():
        return 62 if with_grip else 46
    return 36


class SeparatorMarkingScrollBar(QScrollBar):
    """Custom vertical scrollbar that draws colored markers at separator positions.

    When enabled, iterates over the source model to find separator rows,
    reads their color (ROLE_SEP_COLOR), and paints small rectangles on top
    of the normal scrollbar at proportional positions.  Respects the QSS
    theme by only painting markers, not the scrollbar background.
    """

    _DEFAULT_COLOR = QColor("#4FC3F7")

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Vertical, parent)
        self._marking_enabled: bool = False
        self._tree_view = None  # Set by _DropTreeView after init

    def set_tree_view(self, tree_view):
        """Store a reference to the tree view (needed to access the model)."""
        self._tree_view = tree_view

    def set_marking_enabled(self, enabled: bool) -> None:
        """Enable or disable separator color markings on the scrollbar."""
        self._marking_enabled = enabled
        self.update()

    def paintEvent(self, event):
        """Paint the normal scrollbar first, then overlay separator markers."""
        super().paintEvent(event)

        if not self._marking_enabled or self._tree_view is None:
            return

        proxy = self._tree_view.model()
        if proxy is None:
            return

        # Get source model through proxy
        source = None
        if hasattr(proxy, "sourceModel"):
            source = proxy.sourceModel()
        if source is None:
            return

        total_rows = source.rowCount()
        if total_rows == 0:
            return

        # Calculate the groove area (where the scrollbar handle moves)
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        style = self.style()
        groove_rect = style.subControlRect(
            style.ComplexControl.CC_ScrollBar, opt,
            style.SubControl.SC_ScrollBarGroove, self,
        )

        if groove_rect.height() <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        marker_height = max(3, groove_rect.height() // max(total_rows, 1))
        marker_height = min(marker_height, 6)

        for row in range(total_rows):
            idx = source.index(row, 0)
            if not source.data(idx, ROLE_IS_SEPARATOR):
                continue

            # Get separator color
            color_str = source.data(idx, ROLE_SEP_COLOR) or ""
            if color_str:
                color = QColor(color_str)
                if not color.isValid():
                    color = self._DEFAULT_COLOR
            else:
                color = self._DEFAULT_COLOR

            # Calculate Y position proportional to row position
            y = groove_rect.y() + int(
                (row / total_rows) * groove_rect.height()
            )

            # Draw marker rectangle
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(color))
            painter.drawRect(
                groove_rect.x() + 2,
                y,
                groove_rect.width() - 4,
                marker_height,
            )

        painter.end()


class CheckboxDelegate(QStyledItemDelegate):
    """Delegate für COL_CHECK: Schiebeschalter (an/aus) + optionaler Drag-Griff ⠿.
    Separators get a collapse/expand triangle (▾/▸) instead.

    Maße laut Handoff: Track 34×18 (r=9), Knopf 14×14 weiß, AN = Akzent-Track
    mit Knopf rechts, AUS = Rahmenfarben-Track mit Knopf links.
    """

    _COLOR_ON = QColor("#4CAF50")    # Fallback klassische Themes ohne Akzent
    _COLOR_OFF = QColor("#666666")
    _COLOR_SEP = QColor("#D3D3D3")

    _TRACK_W = 34
    _TRACK_H = 18
    _KNOB = 14

    def __init__(self, parent=None, show_grip: bool = True):
        super().__init__(parent)
        self._show_grip = show_grip

    def paint(self, painter: QPainter, option, index):
        # Draw background (selection, alternating rows)
        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else None
        if style:
            style.drawPrimitive(style.PrimitiveElement.PE_PanelItemViewItem, option, painter, option.widget)

        is_sep = index.data(ROLE_IS_SEPARATOR)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Delegates werden von Qt NICHT auf ihre Zelle geclippt — ohne das
        # ragt der Schalter bei zu schmaler Spalte in die Nachbarspalte
        painter.setClipRect(option.rect)

        if is_sep:
            # Draw collapse/expand triangle for separators
            folder = index.data(ROLE_FOLDER_NAME) or ""
            view = option.widget
            collapsed = False
            if view and hasattr(view, '_collapsed_separators'):
                collapsed = folder in view._collapsed_separators

            size = 10
            cx = option.rect.x() + option.rect.width() // 2
            cy = option.rect.y() + option.rect.height() // 2

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(theme_color("txt2", "#D3D3D3"))))

            from PySide6.QtGui import QPolygonF
            from PySide6.QtCore import QPointF
            if collapsed:
                # pointing right
                tri = QPolygonF([
                    QPointF(cx - 3, cy - size // 2),
                    QPointF(cx - 3, cy + size // 2),
                    QPointF(cx + size // 2 - 1, cy),
                ])
            else:
                # pointing down
                tri = QPolygonF([
                    QPointF(cx - size // 2, cy - 3),
                    QPointF(cx + size // 2, cy - 3),
                    QPointF(cx, cy + size // 2 - 1),
                ])
            painter.drawPolygon(tri)
        else:
            # Prefer option.checkState (set by initStyleOption from the model)
            # over index.data(CheckStateRole) — the latter returns None for
            # QTreeWidget in some Qt versions while option.checkState is always
            # populated when ItemIsUserCheckable is set.
            cs = getattr(option, "checkState", None)
            if cs is None:
                cs = index.data(Qt.ItemDataRole.CheckStateRole)
            try:
                enabled = int(cs) == int(Qt.CheckState.Checked)
            except (TypeError, ValueError):
                enabled = cs == Qt.CheckState.Checked

            if _modern_active():
                self._paint_switch(painter, option, enabled)
            else:
                self._paint_circle(painter, option, enabled)

        painter.restore()

    def _paint_switch(self, painter: QPainter, option, enabled: bool) -> None:
        """Modernes Theme: Schiebeschalter (+ Drag-Griff links)."""
        rect = option.rect
        cy = rect.y() + rect.height() // 2

        grip_w = 0
        if self._show_grip:
            # Drag-Griff ⠿: 2×3 Punkte in txt3
            grip_w = 12
            dot_color = QColor(theme_color("txt3", "#666d78"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(dot_color))
            gx = rect.x() + 6
            for col in (0, 1):
                for row in (-1, 0, 1):
                    painter.drawEllipse(gx + col * 5, cy + row * 5 - 1, 2, 2)

        # Schalter-Track
        tx = rect.x() + grip_w + 8
        ty = cy - self._TRACK_H // 2
        track = QRect(tx, ty, self._TRACK_W, self._TRACK_H)

        if enabled:
            track_color = QColor(theme_color("accent", "#4CAF50"))
        else:
            track_color = QColor(theme_color("line", "#666666"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(track_color))
        painter.drawRoundedRect(track, self._TRACK_H / 2, self._TRACK_H / 2)

        # Knopf (immer weiß, Handoff)
        kx = tx + (self._TRACK_W - self._KNOB - 2) if enabled else tx + 2
        ky = ty + (self._TRACK_H - self._KNOB) // 2
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawEllipse(QRect(kx, ky, self._KNOB, self._KNOB))

    def _paint_circle(self, painter: QPainter, option, enabled: bool) -> None:
        """Klassische Themes: grüner Kreis mit Haken / grauer Kreis (alte Optik)."""
        size = 16
        x = option.rect.x() + (option.rect.width() - size) // 2
        y = option.rect.y() + (option.rect.height() - size) // 2
        rect = QRect(x, y, size, size)

        if enabled:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(self._COLOR_ON))
            painter.drawEllipse(rect)
            painter.setPen(QPen(QColor("#FFFFFF"), 2.0))
            painter.drawLine(x + 3, y + 8, x + 6, y + 12)
            painter.drawLine(x + 6, y + 12, x + 12, y + 4)
        else:
            painter.setPen(QPen(self._COLOR_OFF, 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(rect)

    def sizeHint(self, option, index):
        if _modern_active():
            w = 62 if self._show_grip else 46
        else:
            w = 36
        try:
            h = int(theme_color("row_height", "28"))
        except ValueError:
            h = 28
        return QSize(w, h)

    def editorEvent(self, event, model, option, index):
        is_sep = index.data(ROLE_IS_SEPARATOR)
        if is_sep:
            # Separator in COL_CHECK: let Press through for DnD, toggle on Release
            if event.type() == event.Type.MouseButtonPress:
                return False  # Don't consume — Qt needs this for DnD start
            if event.type() == event.Type.MouseButtonRelease:
                view = option.widget
                if view and hasattr(view, '_collapsed_separators'):
                    # Only toggle if no drag occurred
                    if view.state() != QAbstractItemView.State.DraggingState:
                        folder = index.data(ROLE_FOLDER_NAME) or ""
                        if folder in view._collapsed_separators:
                            view._collapsed_separators.discard(folder)
                        else:
                            view._collapsed_separators.add(folder)
                        view._apply_separator_filter()
                return True
            if event.type() == event.Type.MouseButtonDblClick:
                return True
            return False
        # Normal mod: toggle checkbox on Release, consume DblClick
        if event.type() == event.Type.MouseButtonRelease:
            current = index.data(Qt.ItemDataRole.CheckStateRole)
            is_on = current == Qt.CheckState.Checked.value or current == Qt.CheckState.Checked
            new_val = Qt.CheckState.Unchecked.value if is_on else Qt.CheckState.Checked.value
            model.setData(index, new_val, Qt.ItemDataRole.CheckStateRole)
            return True
        if event.type() == event.Type.MouseButtonDblClick:
            return True
        return False


class GroupNameDelegate(QStyledItemDelegate):
    """Custom delegate for COL_NAME that draws group indentation and color bar.

    - Group-head: single indent + collapse triangle + group name suffix
    - Group member: double indent + vertical color bar on the left
    - Normal mod: no change
    """

    _INDENT_GROUP_HEAD = 20   # px indent for group head
    _INDENT_GROUP_MEMBER = 32  # px indent for group members
    _BAR_WIDTH = 3             # px width of color bar

    def __init__(self, parent=None):
        super().__init__(parent)
        self._group_manager = None  # Set by ModListView

    def set_group_manager(self, manager) -> None:
        self._group_manager = manager

    def paint(self, painter: QPainter, option, index):
        group_name = index.data(ROLE_GROUP_NAME) or ""
        is_head = index.data(ROLE_IS_GROUP_HEAD)
        is_sep = index.data(ROLE_IS_SEPARATOR)

        if is_sep and _modern_active():
            # Moderner Separator: Farbbalken (3×14, r=2) + linksbündiger Name
            self._paint_separator_modern(painter, option, index)
            return

        if is_sep or not group_name:
            # Normal separator or non-grouped mod — default painting
            super().paint(painter, option, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw background (selection, alternating rows)
        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else None
        if style:
            style.drawPrimitive(style.PrimitiveElement.PE_PanelItemViewItem, option, painter, option.widget)

        # Get group color
        color_str = ""
        if self._group_manager:
            color_str = self._group_manager.get_group_color(group_name)
        group_color = QColor(color_str) if color_str else QColor("#4FC3F7")
        if not group_color.isValid():
            group_color = QColor("#4FC3F7")

        rect = option.rect

        if is_head:
            # Draw color bar on left
            bar_rect = QRect(rect.x() + 2, rect.y() + 2, self._BAR_WIDTH, rect.height() - 4)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(group_color))
            painter.drawRect(bar_rect)

            # Draw collapse/expand triangle
            collapsed = False
            if self._group_manager:
                collapsed = self._group_manager.is_collapsed(group_name)

            tri_x = rect.x() + 10
            tri_cy = rect.y() + rect.height() // 2
            tri_size = 8

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(theme_color("txt2", "#D3D3D3"))))

            from PySide6.QtGui import QPolygonF
            from PySide6.QtCore import QPointF
            if collapsed:
                tri = QPolygonF([
                    QPointF(tri_x, tri_cy - tri_size // 2),
                    QPointF(tri_x, tri_cy + tri_size // 2),
                    QPointF(tri_x + tri_size // 2, tri_cy),
                ])
            else:
                tri = QPolygonF([
                    QPointF(tri_x - tri_size // 4, tri_cy - 2),
                    QPointF(tri_x + tri_size // 2 + tri_size // 4, tri_cy - 2),
                    QPointF(tri_x + tri_size // 4, tri_cy + tri_size // 2 - 1),
                ])
            painter.drawPolygon(tri)

            # Draw text with indent
            text_rect = QRect(rect.x() + self._INDENT_GROUP_HEAD, rect.y(), rect.width() - self._INDENT_GROUP_HEAD, rect.height())
            display_text = index.data(Qt.ItemDataRole.DisplayRole) or ""

            # If collapsed, append member count
            if collapsed and self._group_manager:
                members = self._group_manager.get_members(group_name)
                count = len(members)
                count_text = tr("tooltip.group_collapsed", count=count)
                display_text = f"{display_text}  [{count_text}]"

            text_color = option.palette.highlightedText().color() if option.state & option.widget.style().StateFlag.State_Selected else option.palette.text().color()
            painter.setPen(QPen(text_color))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, display_text)
        else:
            # Group member: draw color bar + indented text
            bar_rect = QRect(rect.x() + 2, rect.y(), self._BAR_WIDTH, rect.height())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(group_color))
            painter.drawRect(bar_rect)

            # Draw text with double indent
            text_rect = QRect(rect.x() + self._INDENT_GROUP_MEMBER, rect.y(), rect.width() - self._INDENT_GROUP_MEMBER, rect.height())
            display_text = index.data(Qt.ItemDataRole.DisplayRole) or ""
            text_color = option.palette.highlightedText().color() if option.state & option.widget.style().StateFlag.State_Selected else option.palette.text().color()
            painter.setPen(QPen(text_color))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, display_text)

        painter.restore()

    def _paint_separator_modern(self, painter: QPainter, option, index):
        """Handoff-Optik: panel2-Zeile, Farbbalken 3×14 r=2, Name links fett."""
        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else None
        if style:
            style.drawPrimitive(style.PrimitiveElement.PE_PanelItemViewItem, option, painter, option.widget)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = option.rect
        bar_color = QColor(index.data(ROLE_SEP_COLOR) or _SEP_BAR_DEFAULT)
        if not bar_color.isValid():
            bar_color = QColor(_SEP_BAR_DEFAULT)
        bar = QRect(rect.x() + 6, rect.y() + (rect.height() - 14) // 2, 3, 14)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(bar_color))
        painter.drawRoundedRect(bar, 2, 2)

        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QPen(QColor(theme_color("txt", "#e7e9ed"))))
        text_rect = QRect(rect.x() + 16, rect.y(), rect.width() - 18, rect.height())
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        painter.restore()

    def sizeHint(self, option, index):
        hint = super().sizeHint(option, index)
        try:
            min_h = int(theme_color("row_height", "28"))
        except ValueError:
            min_h = 28
        return QSize(hint.width(), max(hint.height(), min_h))


class ConflictBadgeDelegate(QStyledItemDelegate):
    """COL_CONFLICTS: Badge „△ gewinnt" (ok) / „△ verliert" (warn) im modernen
    Theme; klassische Themes behalten die bisherigen Icons (Default-Painting)."""

    def paint(self, painter: QPainter, option, index):
        ctype = index.data(ROLE_CONFLICT_TYPE) or ""
        if not _modern_active() or index.data(ROLE_IS_SEPARATOR) or not ctype:
            super().paint(painter, option, index)
            return

        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else None
        if style:
            style.drawPrimitive(style.PrimitiveElement.PE_PanelItemViewItem, option, painter, option.widget)

        if ctype == "win":
            color = QColor(theme_color("ok", "#4cae7d"))
            label = "△ " + tr("label.badge_wins")
        elif ctype == "lose":
            color = QColor(theme_color("warn", "#b8923f"))
            label = "△ " + tr("label.badge_loses")
        else:  # both
            color = QColor(theme_color("warn", "#b8923f"))
            label = "△ " + tr("label.badge_both")

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = painter.font()
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        painter.setFont(font)

        metrics = painter.fontMetrics()
        text_w = metrics.horizontalAdvance(label)
        badge_h = min(18, option.rect.height() - 6)
        badge_w = min(text_w + 14, option.rect.width() - 4)
        bx = option.rect.x() + 4
        by = option.rect.y() + (option.rect.height() - badge_h) // 2

        bg = QColor(color)
        bg.setAlpha(38)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(bg))
        painter.drawRoundedRect(QRect(bx, by, badge_w, badge_h), 9, 9)

        painter.setPen(QPen(color))
        painter.drawText(
            QRect(bx + 7, by, badge_w - 10, badge_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            metrics.elidedText(label, Qt.TextElideMode.ElideRight, badge_w - 12),
        )
        painter.restore()


class CategoryPillDelegate(QStyledItemDelegate):
    """COL_CATEGORY: Kategorie als Pill (panel2, r=10, txt2) im modernen Theme."""

    def paint(self, painter: QPainter, option, index):
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        if not _modern_active() or index.data(ROLE_IS_SEPARATOR) or not text:
            super().paint(painter, option, index)
            return

        self.initStyleOption(option, index)
        style = option.widget.style() if option.widget else None
        if style:
            style.drawPrimitive(style.PrimitiveElement.PE_PanelItemViewItem, option, painter, option.widget)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = painter.font()
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        painter.setFont(font)

        metrics = painter.fontMetrics()
        text_w = metrics.horizontalAdvance(text)
        pill_h = min(18, option.rect.height() - 6)
        pill_w = min(text_w + 14, option.rect.width() - 4)
        px = option.rect.x() + 4
        py = option.rect.y() + (option.rect.height() - pill_h) // 2

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(theme_color("panel2", "#20242a"))))
        painter.drawRoundedRect(QRect(px, py, pill_w, pill_h), 10, 10)

        painter.setPen(QPen(QColor(theme_color("txt2", "#9aa1ac"))))
        painter.drawText(
            QRect(px + 7, py, pill_w - 10, pill_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            metrics.elidedText(text, Qt.TextElideMode.ElideRight, pill_w - 12),
        )
        painter.restore()


class ModListProxyModel(QSortFilterProxyModel):
    """Proxy-Model für Mod-Liste. Qt leitet DnD automatisch ans Source-Model weiter.
    Supports hiding mods under collapsed separators and chip-based filtering."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hidden_rows: set[int] = set()
        # Filter state (set by FilterPanel via MainWindow)
        self._filter_text: str = ""
        self._filter_prop_ids: set[int] = set()
        self._filter_cat_ids: set[int] = set()
        self._filter_nexus_cat_ids: set[int] = set()
        self._mod_entries: list = []  # Reference to MainWindow._current_mod_entries
        self._category_manager = None
        self._group_manager = None  # Set by MainWindow for group-head visibility
        # Rang je Quellzeile fuer die aktuelle Sortierung (None = neu bauen)
        self._ranks: list[int] | None = None
        self._ranks_desc = False
        self._resort_timer = QTimer(self)
        self._resort_timer.setSingleShot(True)
        self._resort_timer.setInterval(0)
        self._resort_timer.timeout.connect(self._resort)

    # ── Sortierung ────────────────────────────────────────────────
    #
    # Priorität aufsteigend ist die natuerliche Reihenfolge (sortColumn -1).
    # Alles andere sortiert nur die Abbildung: Trenner bleiben stehen,
    # sortiert wird innerhalb ihrer Bloecke. Das Quellmodell bleibt unberuehrt.

    def setSourceModel(self, model):
        old = self.sourceModel()
        if old is not None:
            for signal in (old.modelAboutToBeReset, old.layoutAboutToBeChanged,
                           old.rowsAboutToBeMoved, old.rowsAboutToBeInserted,
                           old.rowsAboutToBeRemoved):
                try:
                    signal.disconnect(self._drop_ranks)
                except (RuntimeError, TypeError):
                    pass
            try:
                old.dataChanged.disconnect(self._on_source_data_changed)
            except (RuntimeError, TypeError):
                pass
        if model is not None:
            # Vor super() verbinden: diese Slots laufen vor der eigenen
            # Umsortierung des Proxys.
            model.modelAboutToBeReset.connect(self._drop_ranks)
            model.layoutAboutToBeChanged.connect(self._drop_ranks)
            model.rowsAboutToBeMoved.connect(self._drop_ranks)
            model.rowsAboutToBeInserted.connect(self._drop_ranks)
            model.rowsAboutToBeRemoved.connect(self._drop_ranks)
            model.dataChanged.connect(self._on_source_data_changed)
        self._ranks = None
        super().setSourceModel(model)

    def _drop_ranks(self, *args) -> None:
        self._ranks = None

    def _on_source_data_changed(self, top_left, bottom_right, roles=()) -> None:
        if self.is_priority_order():
            return
        col = self.sortColumn()
        if not (top_left.column() <= col <= bottom_right.column()):
            return
        if roles:
            werte = {getattr(r, "value", r) for r in roles}
            if not werte & {Qt.ItemDataRole.DisplayRole.value, Qt.ItemDataRole.CheckStateRole.value}:
                return
        self._ranks = None
        self._resort_timer.start()

    def _resort(self) -> None:
        # Qt hat die geaenderten Zeilen schon einsortiert. Neu sortieren nur,
        # wenn dabei etwas liegen blieb (z. B. Gruppenmitglieder hinter ihrem Kopf).
        if self.is_priority_order():
            return
        source = self.sourceModel()
        ranks = self._ranks
        if ranks is None or source is None or len(ranks) != source.rowCount():
            ranks = self._ranks = self._build_ranks()
        vorher = -1
        for row in range(self.rowCount()):
            rang = ranks[self.mapToSource(self.index(row, 0)).row()]
            if rang <= vorher:
                self.invalidate()
                return
            vorher = rang

    def sort(self, column, order=Qt.SortOrder.AscendingOrder):
        if column == COL_PRIORITY and order == Qt.SortOrder.AscendingOrder:
            column = -1
        if column < 0:
            order = Qt.SortOrder.AscendingOrder
        self._ranks = None
        super().sort(column, order)

    def is_priority_order(self) -> bool:
        """True, solange die Liste in ihrer echten Reihenfolge steht."""
        return self.sortColumn() < 0

    def lessThan(self, left, right):
        ranks = self._ranks
        if ranks is None or left.row() >= len(ranks) or right.row() >= len(ranks):
            ranks = self._ranks = self._build_ranks()
        # Qt vertauscht die Argumente beim absteigenden Sortieren. Der Rang
        # gilt schon fuer die gewuenschte Richtung.
        if self._ranks_desc:
            return ranks[left.row()] > ranks[right.row()]
        return ranks[left.row()] < ranks[right.row()]

    def _build_ranks(self) -> list[int]:
        source = self.sourceModel()
        rows = getattr(source, "_rows", None) or []
        col = self.sortColumn()
        desc = self.sortOrder() == Qt.SortOrder.DescendingOrder
        self._ranks_desc = desc

        # Bloecke: ein Trenner beginnt einen neuen, Mods davor bilden Block 0
        blocks: list[tuple[int | None, list[int]]] = []
        sep_row: int | None = None
        members: list[int] = []
        for i, r in enumerate(rows):
            if r.is_separator:
                if sep_row is not None or members:
                    blocks.append((sep_row, members))
                sep_row, members = i, []
            else:
                members.append(i)
        if sep_row is not None or members:
            blocks.append((sep_row, members))

        ranks = [0] * len(rows)
        pos = 0
        for sep_row, block in blocks:
            if sep_row is not None:
                ranks[sep_row] = pos
                pos += 1
            # Gruppen bleiben zusammen, wenn ihr Kopf im selben Block steht
            heads: dict[str, int] = {}
            for i in block:
                r = rows[i]
                if r.is_group_head and r.group_name and r.group_name not in heads:
                    heads[r.group_name] = i
            followers: dict[int, list[int]] = {}
            leads: list[int] = []
            for i in block:
                r = rows[i]
                head = heads.get(r.group_name) if r.group_name else None
                if head is not None and head != i:
                    followers.setdefault(head, []).append(i)
                else:
                    leads.append(i)
            mit_wert = []
            ohne_wert = []
            for lead in leads:
                hat_wert, wert = source.sort_value(lead, col)
                if hat_wert:
                    mit_wert.append((wert, lead))
                else:
                    ohne_wert.append(lead)
            mit_wert.sort(key=lambda t: t[0], reverse=desc)
            # Leere Werte stehen in beiden Richtungen unten
            for lead in [t[1] for t in mit_wert] + ohne_wert:
                ranks[lead] = pos
                pos += 1
                for i in followers.get(lead, ()):
                    ranks[i] = pos
                    pos += 1
        return ranks

    def canDropMimeData(self, data, action, row, column, parent):
        if data.hasFormat(MIME_MOD_ROWS) and not self.is_priority_order():
            return False
        return super().canDropMimeData(data, action, row, column, parent)

    def dropMimeData(self, data, action, row, column, parent):
        if data.hasFormat(MIME_MOD_ROWS) and not self.is_priority_order():
            return False
        return super().dropMimeData(data, action, row, column, parent)

    def set_group_manager(self, manager):
        """Set GroupManager reference for group-head filter logic."""
        self._group_manager = manager

    def set_hidden_rows(self, rows: set[int]):
        """Set which source rows should be hidden (collapsed under a separator)."""
        self.beginResetModel()
        self._hidden_rows = rows
        self.endResetModel()

    def set_filter_state(self, text: str, prop_ids: set[int], cat_ids: set[int],
                         nexus_cat_ids: set[int] | None = None):
        """Update filter criteria from FilterPanel and re-filter."""
        self._filter_text = text
        self._filter_prop_ids = prop_ids
        self._filter_cat_ids = cat_ids
        self._filter_nexus_cat_ids = nexus_cat_ids or set()
        self.invalidateFilter()

    def set_mod_entries(self, entries: list):
        """Set reference to the current mod entries for filter logic."""
        self._mod_entries = entries

    def set_category_manager(self, manager):
        """Set CategoryManager reference for category name lookup."""
        self._category_manager = manager

    def filterAcceptsRow(self, source_row, source_parent):
        has_filter = (self._filter_text or self._filter_prop_ids
                      or self._filter_cat_ids or self._filter_nexus_cat_ids)
        if source_row in self._hidden_rows:
            # When search/filter is active, show mods even in collapsed separators
            if not has_filter:
                return False

        # If no filters active, accept all
        if not has_filter:
            return True

        # Separators always visible (they structure the list)
        source = self.sourceModel()
        if source:
            from anvil.models.mod_list_model import ROLE_IS_SEPARATOR, ROLE_IS_GROUP_HEAD, ROLE_GROUP_NAME
            idx = source.index(source_row, 0)
            if source.data(idx, ROLE_IS_SEPARATOR):
                return True

            # Group-head: visible if ANY member passes the filter
            if source.data(idx, ROLE_IS_GROUP_HEAD) and self._group_manager:
                group_name = source.data(idx, ROLE_GROUP_NAME) or ""
                if group_name:
                    members = self._group_manager.get_members(group_name)
                    for member_folder in members:
                        for sr in range(source.rowCount()):
                            sr_idx = source.index(sr, 0)
                            if source.data(sr_idx, ROLE_FOLDER_NAME) == member_folder:
                                if sr != source_row and self._entry_matches_filter(sr):
                                    return True
                                break

        # Get corresponding ModEntry (visible_entries index = source_row)
        return self._entry_matches_filter(source_row)

    def _entry_matches_filter(self, source_row: int) -> bool:
        """Check if the entry at source_row matches current filters."""
        source = self.sourceModel()

        if source_row >= len(self._mod_entries):
            return True
        entry = self._mod_entries[source_row]

        # Text filter (AND: all words must match name, author, or category)
        if self._filter_text:
            words = self._filter_text.split()
            search_name = (entry.display_name or entry.name).lower()
            search_author = (entry.author or "").lower()
            # Resolve category name for text search
            cat_name = ""
            if self._category_manager and entry.primary_category:
                cat_name = self._category_manager.get_name(entry.primary_category).lower()
            search_target = f"{search_name} {search_author} {cat_name}"
            for word in words:
                if word not in search_target:
                    return False

        # Property filters (OR within properties: show if ANY checked property matches)
        if self._filter_prop_ids:
            from anvil.widgets.filter_panel import (
                PROP_ENABLED, PROP_DISABLED, PROP_HAS_NOTES,
                PROP_HAS_CATEGORY, PROP_NO_CATEGORY,
                PROP_CONFLICT_WIN, PROP_CONFLICT_LOSE,
            )
            match = False
            if PROP_ENABLED in self._filter_prop_ids and entry.enabled:
                match = True
            if PROP_DISABLED in self._filter_prop_ids and not entry.enabled:
                match = True
            if PROP_HAS_NOTES in self._filter_prop_ids and getattr(entry, "notes", ""):
                match = True
            if PROP_HAS_CATEGORY in self._filter_prop_ids and entry.category_ids:
                match = True
            if PROP_NO_CATEGORY in self._filter_prop_ids and not entry.category_ids:
                match = True
            # Benutzerdefinierte Eigenschaften (positive IDs aus properties.json)
            custom_ids = {p for p in self._filter_prop_ids if p > 0}
            if custom_ids and custom_ids.intersection(
                    getattr(entry, "property_ids", []) or []):
                match = True
            # Conflict filters need conflict data from model row
            if source and source_row < source.rowCount():
                row_data = source._rows[source_row] if source_row < len(source._rows) else None
                if row_data and isinstance(row_data.conflicts, dict):
                    ctype = row_data.conflicts.get("type", "")
                    if PROP_CONFLICT_WIN in self._filter_prop_ids and ctype in ("win", "both"):
                        match = True
                    if PROP_CONFLICT_LOSE in self._filter_prop_ids and ctype in ("lose", "both"):
                        match = True
            if not match:
                return False

        # Category filters (OR: show if mod has ANY of the checked categories)
        if self._filter_cat_ids:
            mod_cats = set(entry.category_ids)
            if not mod_cats.intersection(self._filter_cat_ids):
                return False

        # Nexus category filters (OR: show if mod's nexus_category matches ANY chip)
        if self._filter_nexus_cat_ids:
            if entry.nexus_category not in self._filter_nexus_cat_ids:
                return False

        return True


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
                    if group_name and not is_head and self._group_manager.is_collapsed(group_name):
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
            from PySide6.QtCore import QDataStream, QIODevice, QByteArray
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


class ModListView(QWidget):
    archives_dropped = Signal(list)  # forwarded from _DropTreeView
    archives_dropped_at = Signal(list, int)  # forwarded from _DropTreeView (with position)
    context_menu_requested = Signal(QPoint)  # global pos for context menu
    fw_context_menu_requested = Signal(QPoint, dict)  # global pos + fw_data for framework context menu
    fw_archives_dropped = Signal(list)  # archive paths dropped on framework tree
    fw_active_toggle = Signal(dict)  # Left-click on framework status column
    preset_toggled = Signal(str, bool)  # Mod-Ordnername + neuer Zustand
    preset_context_menu_requested = Signal(QPoint, str)  # global pos + Ordnername
    reorder_blocked = Signal()  # forwarded from _DropTreeView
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
        # Konflikt-Badges + Kategorie-Pills (modernes Theme)
        self._conflict_delegate = ConflictBadgeDelegate(self._tree)
        self._tree.setItemDelegateForColumn(COL_CONFLICTS, self._conflict_delegate)
        self._category_delegate = CategoryPillDelegate(self._tree)
        self._tree.setItemDelegateForColumn(COL_CATEGORY, self._category_delegate)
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
        # Vor dem PersistentHeader ausblenden -- sonst speichert schon der
        # Konstruktor Breiten.
        for col in _EXTRA_COLUMNS:
            self._tree.setColumnHidden(col, True)
        self._persistent_header = PersistentHeader(
            header, "modlist", fixed_columns=frozenset({COL_CHECK}),
        )

        # ── Frameworks section (below mod list) ──────────────────
        fw_container = QWidget()
        fw_layout = QVBoxLayout(fw_container)
        fw_layout.setContentsMargins(0, 0, 0, 0)
        fw_layout.setSpacing(0)

        self._fw_tree = _DropFrameworkTree()

        # Klassik-Style mitgeben — die Bar wählt selbst je nach aktivem Theme
        self._fw_label = CollapsibleSectionBar(
            tr("label.type_framework") + "s", "frameworks", self._fw_tree,
            style=_SECTION_BAR_STYLE,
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
            style=_SECTION_BAR_STYLE,
            container=ps_container,
            default_collapsed=True,
            bar_height=_SECTION_BAR_HEIGHT,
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

        # Splitter: mod list (top) + presets + frameworks (bottom)
        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._tree.setMinimumHeight(_MOD_LIST_MIN)
        self._splitter.addWidget(self._tree)
        self._splitter.addWidget(ps_container)
        self._splitter.addWidget(fw_container)
        # Waechst das Fenster, bekommt nur die Mod-Liste den Platz dazu --
        # die Bereiche darunter behalten ihre Hoehe
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 0)
        self._splitter.setStretchFactor(2, 0)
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
        for griff in (1, 2):
            self._splitter.handle(griff).installEventFilter(self)
        layout.addWidget(self._splitter)

        # Theme-abhängige Maße (Spaltenbreite/-dehnung) initial anwenden
        self.apply_theme_metrics()

    def _on_fw_item_changed(self, item, column: int) -> None:
        """Handle CheckState toggle in the framework tree (col 0)."""
        if column != 0:
            return
        fw_data = item.data(0, Qt.ItemDataRole.UserRole)
        if not fw_data:
            return
        want_active = item.checkState(0) == Qt.CheckState.Checked
        if fw_data.get("locked"):
            self._fw_tree.blockSignals(True)
            try:
                item.setCheckState(
                    0,
                    Qt.CheckState.Checked if fw_data.get("active", True)
                    else Qt.CheckState.Unchecked,
                )
            finally:
                self._fw_tree.blockSignals(False)
            return
        if want_active == bool(fw_data.get("active", True)):
            return
        self.fw_active_toggle.emit(fw_data)

    def _drag_section(self, container, versatz: int) -> None:
        """Bereich mitziehen, waehrend die Maustaste auf der Leiste haelt.

        *versatz* ist die Verschiebung seit dem Aufsetzen, negativ heisst
        nach oben. Nach oben ziehen macht den Bereich groesser -- die
        Leiste wandert mit dem Zeiger, so wie man es erwartet.

        Ein zugeklappter Bereich hat Mindest- und Hoechsthoehe gleich und
        laesst sich nicht dehnen. Wer ihn nach oben zieht, will ihn
        offensichtlich sehen, also wird er dabei aufgeklappt.
        """
        i = self._splitter.indexOf(container)
        if i <= 0:
            return
        if self._start_sizes is None:
            self._start_sizes = self._splitter.sizes()
            self._drag_container = container

        groessen = list(self._start_sizes)
        if len(groessen) <= i:
            return
        # Der Platz kommt immer aus der Mod-Liste, nicht vom Nachbar-
        # bereich: sonst schrumpft beim Aufziehen des einen der andere.
        wachstum = -versatz
        wachstum = max(wachstum, container.minimumHeight() - groessen[i])
        wachstum = min(wachstum, groessen[0] - _MOD_LIST_MIN)
        leiste = self._section_bar(container)
        if leiste.collapsed:
            if wachstum <= 0:
                return
            leiste.expand()
        groessen[i] += wachstum
        groessen[0] -= wachstum
        self._splitter.setSizes(groessen)
        self._update_lower_trees()

    def _end_section_drag(self) -> None:
        """Leiste losgelassen: zu klein gezogen klappt zu, sonst Hoehe merken."""
        container = self._drag_container
        self._start_sizes = None
        self._drag_container = None
        if container is not None:
            self._settle_after_drag(container)

    def _settle_after_drag(self, container, merken: bool = True) -> None:
        if container.isHidden() or self._section_bar(container).collapsed:
            return
        h = self._splitter.sizes()[self._splitter.indexOf(container)]
        if h <= _TREE_MIN_VISIBLE:
            # Offen, aber ohne sichtbare Zeile hilft niemandem
            self._section_bar(container).set_collapsed(True)
            self._close_section(container)
        elif merken:
            self._open_heights[container] = h

    def _lower_sections(self):
        return ((self._ps_container, self._ps_label, self._ps_tree),
                (self._fw_container, self._fw_label, self._fw_tree))

    def _section_bar(self, container):
        return self._ps_label if container is self._ps_container else self._fw_label

    def _on_section_toggled(self, container, offen: bool) -> None:
        """Nach einem Klick auf die Leiste die Hoehen selbst setzen.

        Qt hebt beim Aufklappen nur die Hoechstgrenze auf und laesst den
        Bereich so hoch wie die Leiste; beim Zuklappen verteilt es den
        frei gewordenen Platz auch an den Nachbarbereich.
        """
        # Beim Ziehen regelt _drag_section die Groesse selbst
        if self._start_sizes is not None:
            return
        if offen:
            if not self._open_section(container):
                # Kein Platz, in dem man etwas sehen koennte
                self._section_bar(container).set_collapsed(True)
        else:
            self._close_section(container)
        self._update_lower_trees()

    def _open_section(self, container, ziel: int | None = None) -> bool:
        """*ziel*, sonst gemerkte Hoehe, sonst 220 px geben. Den Platz gibt die Mod-Liste
        bis auf ihren Rest, danach der offene Nachbar, solange seine Liste
        sichtbar bleibt. False, wenn es fuer eine sichtbare Liste nicht reicht.
        """
        groessen = self._splitter.sizes()
        gesamt = sum(groessen)
        i = self._splitter.indexOf(container)
        if ziel is None:
            ziel = self._open_heights.get(container, _SECTION_OPEN_HEIGHT)
        groessen[i] = ziel
        fehlt = sum(groessen[1:]) + _MOD_LIST_MIN - gesamt
        for bereich, leiste, _ in self._lower_sections():
            j = self._splitter.indexOf(bereich)
            if fehlt <= 0 or j == i or leiste.collapsed or bereich.isHidden():
                continue
            weg = min(fehlt, max(0, groessen[j] - _TREE_MIN_VISIBLE - 1))
            groessen[j] -= weg
            fehlt -= weg
        if fehlt > 0:
            groessen[i] -= fehlt
        if groessen[i] <= _TREE_MIN_VISIBLE:
            return False
        groessen[0] = gesamt - sum(groessen[1:])
        self._splitter.setSizes(groessen)
        return True

    def _close_section(self, container) -> None:
        """Auf Leistenhoehe, den Platz bekommt die Mod-Liste zurueck."""
        groessen = self._splitter.sizes()
        i = self._splitter.indexOf(container)
        groessen[0] += groessen[i] - _SECTION_BAR_HEIGHT
        groessen[i] = _SECTION_BAR_HEIGHT
        self._splitter.setSizes(groessen)

    def _ensure_section_room(self) -> None:
        """Nach dem Einblenden: Hoehen der Bereiche festlegen.

        Ein offener Bereich, der zum ersten Mal erscheint, bekommt 130 px
        statt Qts Schaetzung (ausgeblendet behaelt Qt die Hoehe). Spaeter
        bekommt nur ein offener Bereich ohne sichtbare Zeile Platz:
        gemerkte Hoehe, sonst 130 px.
        Klappt nichts zu -- das bleibt dem Benutzer ueberlassen. Wo auch so
        kein Platz ist, blendet _update_lower_trees nur die Liste aus.
        """
        for bereich, leiste, _ in self._lower_sections():
            if bereich.isHidden():
                continue
            # Zum ersten Mal sichtbar: Qt hat die Hoehe nur geraten
            neu = bereich not in self._eingerichtet
            self._eingerichtet.add(bereich)
            if leiste.collapsed:
                continue
            if neu:
                self._open_section(bereich, _SECTION_AUTO_HEIGHT)
            elif self._splitter.sizes()[
                    self._splitter.indexOf(bereich)] <= _TREE_MIN_VISIBLE:
                self._open_section(bereich, self._open_heights.get(
                    bereich, _SECTION_AUTO_HEIGHT))
        self._update_lower_trees()

    def _on_lower_splitter_moved(self, _pos: int = 0, _index: int = 0) -> None:
        """Griff wird gezogen -- gemerkt wird erst beim Loslassen."""
        self._update_lower_trees()

    def _update_lower_trees(self) -> None:
        """Hide/show the lower trees based on available space (respects collapsed state)."""
        for bereich, leiste, liste in self._lower_sections():
            # Versteckte Bereiche haben keine echte Hoehe
            if not leiste.collapsed and not bereich.isHidden():
                liste.setVisible(bereich.height() > _TREE_MIN_VISIBLE)

    def eventFilter(self, obj, event) -> bool:
        art = event.type()
        if obj in (self._ps_container, self._fw_container):
            if art == QEvent.Type.Resize:
                # Auch beim Groesser-/Kleinerwerden des Fensters
                self._update_lower_trees()
            elif art == QEvent.Type.Show:
                # Eingeblendet oder Fenster erstmals gezeigt. Qt verteilt
                # den Platz erst im naechsten Durchlauf.
                QTimer.singleShot(0, self, self._ensure_section_room)
        elif (art in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease)
              and isinstance(obj, QSplitterHandle)
              and obj.splitter() is self._splitter
              and event.button() == Qt.MouseButton.LeftButton):
            if art == QEvent.Type.MouseButtonPress:
                self._griff_start = self._splitter.sizes()
            else:
                self._on_handle_released(self._splitter.indexOf(obj))
        return super().eventFilter(obj, event)

    def _on_handle_released(self, griff: int) -> None:
        """Griff losgelassen: dieselbe Regel wie an der Leiste.

        Gemerkt wird nur bei den zwei Bereichen am Griff. Einen weiter
        entfernten Bereich kann Qt mitgeschoben haben -- der klappt zu,
        wenn er dabei zu klein wurde, behaelt aber seine gemerkte Hoehe.
        """
        vorher, self._griff_start = self._griff_start, None
        jetzt = self._splitter.sizes()
        if vorher is None:
            return
        for bereich, _, _ in self._lower_sections():
            i = self._splitter.indexOf(bereich)
            # Nur geklickt statt gezogen: nichts hat sich veraendert
            if jetzt[i] != vorher[i]:
                self._settle_after_drag(bereich, merken=i in (griff - 1, griff))
        self._update_lower_trees()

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

    def restore_column_widths(self) -> None:
        """Restore saved column widths (call after data is populated)."""
        self._persistent_header.restore()
        # Fixe Schalter-Spalte immer erzwingen (theme-abhängige Breite)
        self._tree.setColumnWidth(COL_CHECK, _check_col_width())
        self._widen_visible_columns()
        self._apply_saved_view_state()

    def _standard_width(self, col: int) -> int:
        """Breite, in der Titel, Sortierpfeil und ein typischer Wert Platz haben."""
        title = self._source_model.headerData(col, Qt.Orientation.Horizontal) or ""
        header = self._tree.header()
        text_width = QFontMetrics(header_title_font(header)).horizontalAdvance(title)
        if _modern_active():
            width = title_arrow_width(text_width, header.defaultAlignment())
        else:
            width = text_width + _HEADER_TITLE_EXTRA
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

    def _apply_modern_widths(self) -> None:
        # Modern sind die Spalten fest und nicht ziehbar: jede bekommt ihre
        # Standardbreite in der aktiven Sprache. Nur Anzeige -- modern wird
        # nichts gespeichert.
        if not _modern_active():
            return
        for col in _DEFAULT_WIDTHS:
            if col != COL_NAME:
                self._tree.setColumnWidth(col, self._standard_width(col))

    def _widen_visible_columns(self) -> None:
        if _modern_active():
            self._apply_modern_widths()
            return
        # Ohne brauchbare gespeicherte Breite (0 = war ausgeblendet, fehlt in
        # einer aelteren Liste) mindestens die Standardbreite; die Mindestbreite
        # liesse die Spalte unlesbar schmal.
        header = self._tree.header()
        gespeichert = self._persistent_header.saved_widths()
        with self._persistent_header.silenced():
            for col in _DEFAULT_WIDTHS:
                if self._tree.isColumnHidden(col):
                    continue
                breite = header.sectionSize(col)
                ohne_wert = bool(gespeichert) and (
                    col >= len(gespeichert) or gespeichert[col] <= 0)
                if breite <= header.minimumSectionSize() or ohne_wert:
                    standard = self._standard_width(col)
                    if breite < standard:
                        self._tree.setColumnWidth(col, standard)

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

    def _on_sort_indicator_changed(self, col: int, order) -> None:
        if self._sort_guard:
            return
        if col == COL_CHECK or not self._view_features:
            self._set_indicator_quietly(*self._sort_indicator)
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

    def set_column_visible(self, col: int, visible: bool) -> None:
        """Spalte ein- oder ausblenden und die Wahl merken."""
        if col in _NOT_HIDEABLE or col not in _COLUMN_KEYS or not self._view_features:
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
            with self._persistent_header.silenced():
                for col, key in _COLUMN_KEYS.items():
                    visible = col < COL_INSTALLED_AT
                    name = f"modlist/column_visible/{key}"
                    if col not in _NOT_HIDEABLE and s.contains(name):
                        visible = s.value(name, visible, type=bool)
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
        with self._persistent_header.silenced():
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
        if not self._view_features:
            return
        if self._header_menu is not None:
            self._header_menu.deleteLater()
        self._header_menu = self._build_header_menu()
        self._header_menu.exec(self._tree.header().viewport().mapToGlobal(pos))

    def apply_theme_metrics(self) -> None:
        """Theme-abhängige Maße nachziehen (Live-Theme-Wechsel):
        Schalter-Spalte 62/36 px, Name-Spalte füllt modern die Restbreite."""
        ph = self._persistent_header
        if _modern_active() and ph.enabled:
            # Modern ist die Breite reine Anzeige: vor der ersten Aenderung
            # abschalten, eine offene klassische Breite noch schreiben
            ph.flush()
            ph.enabled = False
        # Modern: Sortierpfeil neben dem Titel statt am Spaltenrand
        apply_header_arrow_style((self._tree.header(),))
        self._tree.setColumnWidth(COL_CHECK, _check_col_width())
        self._fw_tree.setColumnWidth(0, _check_col_width(with_grip=False))
        self._ps_tree.setColumnWidth(0, _check_col_width(with_grip=False))
        # Modern: ALLE Spalten verriegelt (nicht ziehbar), Name- bzw.
        # Beschreibungs-Spalte dehnt sich als Füller bis zur Panelkante
        # (Vorlage: Name = 1fr). Klassisch: alles frei wie bisher.
        header = self._tree.header()
        fw_hdr = self._fw_tree.header()
        ps_hdr = self._ps_tree.header()
        if _modern_active():
            for col in range(header.count()):
                header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            header.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
            for col in range(fw_hdr.count()):
                fw_hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            fw_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
            for col in range(ps_hdr.count()):
                ps_hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            ps_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            self._apply_modern_widths()
        else:
            header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            header.setSectionResizeMode(COL_CHECK, QHeaderView.ResizeMode.Fixed)
            fw_hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            fw_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
            ps_hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            ps_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
            war_modern = not ph.enabled
            ph.enabled = True
            if war_modern:
                # Zurueck zu den klassisch gespeicherten Breiten
                ph.restore()
                self._tree.setColumnWidth(COL_CHECK, _check_col_width())
                self._widen_visible_columns()

    def flush_column_widths(self) -> None:
        """Flush any pending debounced column-width write."""
        self._persistent_header.flush()
        self._ph_frameworks.flush()
        self._ph_presets.flush()

    # ── Frameworks section ────────────────────────────────────────

    def load_frameworks(self, frameworks: list[dict]) -> None:
        """Populate the frameworks tree.

        Each dict may contain: name, description, installed (bool),
        locked (bool), active (bool), version (str).
        If the list is empty the section is hidden.
        """
        self._fw_tree.clear()
        if not frameworks:
            self._fw_container.setVisible(False)
            return

        self._fw_container.setVisible(True)
        self._fw_label.set_count(len(frameworks))
        # Status-Text wie in der Vorlage („alle installiert" / „x von n") —
        # nur im modernen Design, Klassik bleibt unverändert
        if _modern_active():
            installed = sum(1 for fw in frameworks if fw.get("installed"))
            if installed == len(frameworks):
                self._fw_label.set_status(tr("label.fw_all_installed"))
            else:
                self._fw_label.set_status(tr(
                    "label.fw_installed_count",
                    x=installed, n=len(frameworks)))
        else:
            self._fw_label.set_status("")

        self._fw_tree.blockSignals(True)
        try:
            for fw in frameworks:
                item = QTreeWidgetItem()
                name = fw.get("name", "?")
                active = bool(fw.get("active", True))
                installed = fw.get("installed", False)
                locked = bool(fw.get("locked", False))

                item.setText(1, ("\U0001F512 " if locked else "") + name)
                item.setText(2, fw.get("description", ""))
                item.setText(3, fw.get("version", ""))
                item.setForeground(3, QBrush(QColor(theme_color("txt3", "#BDBDBD"))))

                flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
                if not installed:
                    flags &= ~Qt.ItemFlag.ItemIsEnabled
                item.setFlags(flags)
                want_state = (
                    Qt.CheckState.Checked if (installed and active)
                    else Qt.CheckState.Unchecked
                )
                item.setCheckState(0, want_state)
                item.setData(0, Qt.ItemDataRole.UserRole, fw)
                self._fw_tree.addTopLevelItem(item)
        finally:
            self._fw_tree.blockSignals(False)

    # ── Presets section ───────────────────────────────────────────

    def load_presets(self, presets: list[dict], title: str = "") -> None:
        """Fuellt den Presets-Bereich.

        Jeder Eintrag: folder (Ordnername), name (Anzeige), variant, enabled.
        Leere Liste blendet den Bereich aus -- Spiele ohne Presets sehen ihn nie.
        """
        self._ps_tree.blockSignals(True)
        try:
            self._ps_tree.clear()
            if not presets:
                self._ps_container.setVisible(False)
                return

            self._ps_container.setVisible(True)
            self._ps_label.set_title(title or tr("label.presets"))
            self._ps_label.set_count(len(presets))
            aktiv = sum(1 for p in presets if p.get("enabled"))
            self._ps_label.set_status(
                tr("label.presets_active_count", x=aktiv, n=len(presets)))

            for eintrag in presets:
                item = QTreeWidgetItem()
                ordner = eintrag.get("folder", "?")
                item.setText(1, eintrag.get("name") or ordner)
                item.setText(2, eintrag.get("variant", ""))
                # Der Anzeigename ist gekuerzt -- zwei Presets gleichen
                # Namens sind sonst nicht auseinanderzuhalten.
                item.setToolTip(1, ordner)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    0,
                    Qt.CheckState.Checked if eintrag.get("enabled")
                    else Qt.CheckState.Unchecked,
                )
                item.setData(0, Qt.ItemDataRole.UserRole, eintrag)
                self._ps_tree.addTopLevelItem(item)
        finally:
            self._ps_tree.blockSignals(False)

    def _on_ps_item_changed(self, item, column: int) -> None:
        """Preset an- oder abgeschaltet (Spalte 0)."""
        if column != 0:
            return
        daten = item.data(0, Qt.ItemDataRole.UserRole)
        if not daten or not daten.get("folder"):
            return
        an = item.checkState(0) == Qt.CheckState.Checked
        daten["enabled"] = an
        self.preset_toggled.emit(daten["folder"], an)

    def _on_ps_context_menu(self, pos) -> None:
        """Rechtsklick im Presets-Baum weiterreichen."""
        item = self._ps_tree.itemAt(pos)
        if item is None:
            return
        daten = item.data(0, Qt.ItemDataRole.UserRole)
        if daten and daten.get("folder"):
            self.preset_context_menu_requested.emit(
                self._ps_tree.viewport().mapToGlobal(pos), daten["folder"],
            )

    def restore_preset_widths(self) -> None:
        """Gespeicherte Spaltenbreiten des Presets-Baums wiederherstellen."""
        self._ph_presets.restore()
        self._ps_tree.setColumnWidth(0, _check_col_width(with_grip=False))

    def restore_framework_widths(self) -> None:
        """Restore saved column widths for the frameworks tree."""
        self._ph_frameworks.restore()
        # Col 0 is the fixed check column — always force width regardless of saved state
        self._fw_tree.setColumnWidth(0, _check_col_width(with_grip=False))

    def _on_fw_context_menu(self, pos) -> None:
        """Forward framework context menu request with item data."""
        item = self._fw_tree.itemAt(pos)
        if item is None:
            return
        fw_data = item.data(0, Qt.ItemDataRole.UserRole)
        if fw_data:
            self.fw_context_menu_requested.emit(
                self._fw_tree.viewport().mapToGlobal(pos), fw_data,
            )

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
            if folder:
                folders.append(folder)
        return folders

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
