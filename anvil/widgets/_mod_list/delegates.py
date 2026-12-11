"""Zeichen-Delegates der Mod-Liste."""

from PySide6.QtWidgets import QAbstractItemView, QStyleOptionViewItem, QStyledItemDelegate
from PySide6.QtCore import Qt, QSize, QRect
from PySide6.QtGui import QPainter, QColor, QPen, QBrush

from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color, theme_radius
from anvil.models.mod_list_model import (
    ROLE_IS_SEPARATOR,
    ROLE_IS_SUBSEPARATOR,
    ROLE_SUB_PARENT,
    ROLE_FOLDER_NAME,
    ROLE_SEP_COLOR,
    ROLE_GROUP_NAME,
    ROLE_IS_GROUP_HEAD,
    ROLE_CONFLICT_TYPE,
    ROLE_ALSO_IN,
)
from anvil.widgets._mod_list.common import _SEP_BAR_DEFAULT


class CheckboxDelegate(QStyledItemDelegate):
    """Delegate für COL_CHECK: Schiebeschalter (an/aus) + optionaler Drag-Griff ⠿.
    Separators get a collapse/expand triangle (▾/▸) instead.

    Maße laut Handoff: Track 34×18 (r=9), Knopf 14×14 weiß, AN = Akzent-Track
    mit Knopf rechts, AUS = Rahmenfarben-Track mit Knopf links.
    """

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

        is_sub = bool(index.data(ROLE_IS_SUBSEPARATOR))
        is_sep = index.data(ROLE_IS_SEPARATOR) or is_sub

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

            # Unter-Trenner: kleineres Dreieck
            size = 8 if is_sub else 10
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

            self._paint_switch(painter, option, enabled)

        painter.restore()

    def _paint_switch(self, painter: QPainter, option, enabled: bool) -> None:
        """Schiebeschalter (+ Drag-Griff links)."""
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
        r = theme_radius(self._TRACK_H / 2)
        painter.drawRoundedRect(track, r, r)

        # Knopf (Handoff: immer weiß; eckig wie die Schalter im QSS)
        kx = tx + (self._TRACK_W - self._KNOB - 2) if enabled else tx + 2
        ky = ty + (self._TRACK_H - self._KNOB) // 2
        knob = QRect(kx, ky, self._KNOB, self._KNOB)
        if r:
            painter.setBrush(QBrush(QColor("#FFFFFF")))
            painter.drawEllipse(knob)
        else:
            knob_color = (theme_color("accent_text", "#000000") if enabled
                          else theme_color("txt2", "#FFFFFF"))
            painter.setBrush(QBrush(QColor(knob_color)))
            painter.drawRect(knob.adjusted(1, 1, -1, -1))

    def sizeHint(self, option, index):
        w = 62 if self._show_grip else 46
        try:
            h = int(theme_color("row_height", "28"))
        except ValueError:
            h = 28
        return QSize(w, h)

    def editorEvent(self, event, model, option, index):
        is_sep = index.data(ROLE_IS_SEPARATOR) or index.data(ROLE_IS_SUBSEPARATOR)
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

    _INDENT_SUB = 14          # px: Unter-Trenner und seine Mods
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

        if is_sep:
            # Separator: Farbbalken (3×14, r=2) + linksbündiger Name
            self._paint_separator_modern(painter, option, index)
            return
        if index.data(ROLE_IS_SUBSEPARATOR):
            self._paint_separator_modern(painter, option, index, indent=self._INDENT_SUB)
            return

        if not group_name:
            if index.data(ROLE_SUB_PARENT):
                self._paint_sub_child(painter, option, index)
                return
            # Non-grouped mod — default painting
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

    def _paint_sub_child(self, painter: QPainter, option, index):
        """Mod unter einem Unter-Trenner: Hintergrund ganz, Text eingerückt, feine Führungslinie."""
        full = QStyleOptionViewItem(option)
        self.initStyleOption(full, index)
        style = option.widget.style() if option.widget else None
        if style:
            style.drawPrimitive(style.PrimitiveElement.PE_PanelItemViewItem, full, painter, option.widget)
        painter.save()
        painter.setPen(QPen(QColor(theme_color("line", "#3a3f47"))))
        x = option.rect.x() + self._INDENT_SUB // 2 + 4
        painter.drawLine(x, option.rect.top(), x, option.rect.bottom())
        painter.restore()
        shifted = QStyleOptionViewItem(option)
        shifted.rect = option.rect.adjusted(self._INDENT_SUB, 0, 0, 0)
        super().paint(painter, shifted, index)

    def _paint_separator_modern(self, painter: QPainter, option, index, indent: int = 0):
        """Handoff-Optik: panel2-Zeile, Farbbalken 3×14 r=2, Name links fett.
        *indent*: Unter-Trenner -- eingerückt, Balken kürzer, Name kursiv."""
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
        bar_h = 10 if indent else 14
        bar = QRect(rect.x() + 6 + indent, rect.y() + (rect.height() - bar_h) // 2, 3, bar_h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(bar_color))
        painter.drawRoundedRect(bar, theme_radius(2), theme_radius(2))

        font = painter.font()
        font.setBold(True)
        font.setItalic(bool(indent))
        painter.setFont(font)
        # Ein aus Default geteilter Trenner kommt eingefaerbt (ForegroundRole)
        vorgabe = index.data(Qt.ItemDataRole.ForegroundRole)
        farbe = (vorgabe.color() if isinstance(vorgabe, QBrush)
                 else QColor(theme_color("txt", "#e7e9ed")))
        painter.setPen(QPen(farbe))
        text_rect = QRect(rect.x() + 16 + indent, rect.y(), rect.width() - 18 - indent, rect.height())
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
    """COL_CONFLICTS: Badge „△ gewinnt" (ok) / „△ verliert" (warn)."""

    def paint(self, painter: QPainter, option, index):
        ctype = index.data(ROLE_CONFLICT_TYPE) or ""
        if index.data(ROLE_IS_SEPARATOR) or not ctype:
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
        painter.drawRoundedRect(QRect(bx, by, badge_w, badge_h),
                                theme_radius(9), theme_radius(9))

        painter.setPen(QPen(color))
        painter.drawText(
            QRect(bx + 7, by, badge_w - 10, badge_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            metrics.elidedText(label, Qt.TextElideMode.ElideRight, badge_w - 12),
        )
        painter.restore()


class CategoryPillDelegate(QStyledItemDelegate):
    """COL_CATEGORY: Kategorie als Pill (panel2, r=10, txt2)."""

    def paint(self, painter: QPainter, option, index):
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        if index.data(ROLE_IS_SEPARATOR) or index.data(ROLE_IS_SUBSEPARATOR) or not text:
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
        painter.drawRoundedRect(QRect(px, py, pill_w, pill_h),
                                theme_radius(10), theme_radius(10))

        painter.setPen(QPen(QColor(theme_color("txt2", "#9aa1ac"))))
        painter.drawText(
            QRect(px + 7, py, pill_w - 10, pill_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            metrics.elidedText(text, Qt.TextElideMode.ElideRight, pill_w - 12),
        )
        painter.restore()


class AlsoInDelegate(QStyledItemDelegate):
    """„Auch in“: andere Profile mit Priorität; wo die Mod aus ist, grau."""

    def paint(self, painter: QPainter, option, index):
        teile = index.data(ROLE_ALSO_IN) or ()
        if not teile:
            super().paint(painter, option, index)
            return
        self.initStyleOption(option, index)
        option.text = ""
        style = option.widget.style() if option.widget else None
        if style:
            style.drawControl(style.ControlElement.CE_ItemViewItem, option,
                              painter, option.widget)
        painter.save()
        painter.setFont(option.font)
        metrics = painter.fontMetrics()
        rect = option.rect.adjusted(6, 0, -4, 0)
        an_farbe = QColor(theme_color("txt", "#d6dae0"))
        aus_farbe = QColor(theme_color("txt3", "#666d78"))
        x = rect.x()
        rechts = rect.right()
        for i, (profil, platz, an) in enumerate(teile):
            stuecke = [(" · ", aus_farbe)] if i else []
            stuecke.append((f"{profil} {platz}", an_farbe if an else aus_farbe))
            for text, farbe in stuecke:
                breite = metrics.horizontalAdvance(text)
                if x + breite > rechts:
                    painter.setPen(QPen(aus_farbe))
                    painter.drawText(
                        QRect(x, rect.y(), max(0, rechts - x), rect.height()),
                        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                        metrics.elidedText(text, Qt.TextElideMode.ElideRight,
                                           max(0, rechts - x)))
                    painter.restore()
                    return
                painter.setPen(QPen(farbe))
                painter.drawText(
                    QRect(x, rect.y(), breite, rect.height()),
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
                x += breite
        painter.restore()
