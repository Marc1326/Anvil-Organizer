"""Instanz-Wizard: Spiel-Kachel in der Spieleliste."""

from __future__ import annotations

from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem
from PySide6.QtGui import QFont, QIcon, QPainter, QPainterPath, QColor
from PySide6.QtCore import Qt, QSize, QModelIndex, QRect

from anvil.styles.dark_theme import theme_color, theme_radius


def _wiz_color(role: str, fallback: str) -> QColor:
    val = (theme_color(role, fallback) or fallback).strip()
    if val.startswith("rgb"):
        inner = val[val.index("(") + 1:val.index(")")]
        parts = [x.strip() for x in inner.split(",")]
        r, g, b = (int(float(parts[i])) for i in range(3))
        a = int(float(parts[3]) * 255) if len(parts) > 3 else 255
        return QColor(r, g, b, a)
    return QColor(val)


class _GameTileDelegate(QStyledItemDelegate):
    """Vorlage-Kachel: 30px-Icon-Chip + Spielname + Store-Untertitel,
    Auswahl mit Akzent-Rahmen. 2-Spalten-Grid via IconMode."""

    TILE_H = 68

    def __init__(self, view):
        super().__init__(view)
        self._view = view

    def paint(self, painter: QPainter, option: QStyleOptionViewItem,
              index: QModelIndex) -> None:  # noqa: N802
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = option.rect.adjusted(3, 3, -3, -3)

        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        path = QPainterPath()
        path.addRoundedRect(
            rect.x() + 1, rect.y() + 1,
            rect.width() - 2, rect.height() - 2, theme_radius(11), theme_radius(11))
        painter.fillPath(path, _wiz_color("panel", "#1a1d22"))
        pen_color = (_wiz_color("accent", "#33b3a8") if selected
                     else _wiz_color("line", "#2a2e35"))
        pen = painter.pen()
        pen.setColor(pen_color)
        pen.setWidthF(2)
        painter.setPen(pen)
        painter.drawPath(path)

        short = index.data(Qt.ItemDataRole.UserRole)
        if not short:
            # „Keine Spiele gefunden"-Zeile
            painter.setPen(_wiz_color("txt3", "#666d78"))
            painter.drawText(
                rect, Qt.AlignmentFlag.AlignCenter,
                str(index.data(Qt.ItemDataRole.DisplayRole) or ""))
            painter.restore()
            return

        # Icon-Chip 30×30 (abgerundet)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        cx = rect.x() + 14
        cy = rect.y() + (rect.height() - 36) // 2
        if isinstance(icon, QIcon) and not icon.isNull():
            clip = QPainterPath()
            clip.addRoundedRect(cx, cy, 36, 36, theme_radius(7), theme_radius(7))
            painter.setClipPath(clip)
            painter.drawPixmap(cx, cy, icon.pixmap(36, 36).scaled(
                36, 36,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation))
            painter.setClipping(False)

        # Name + Untertitel
        name = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        sub = str(index.data(Qt.ItemDataRole.UserRole + 2) or "")
        tx = cx + 36 + 12
        tw = rect.right() - tx - 10
        nf = QFont()
        nf.setPixelSize(14)
        nf.setWeight(QFont.Weight.DemiBold)
        painter.setFont(nf)
        painter.setPen(_wiz_color("txt", "#e7e9ed"))
        fm_n = painter.fontMetrics()
        name_el = fm_n.elidedText(name, Qt.TextElideMode.ElideRight, tw)
        painter.drawText(
            QRect(tx, rect.y() + 14, tw, 17),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            name_el)
        sf = QFont()
        sf.setPixelSize(13)
        painter.setFont(sf)
        painter.setPen(_wiz_color("txt3", "#666d78"))
        fm_s = painter.fontMetrics()
        sub_el = fm_s.elidedText(sub, Qt.TextElideMode.ElideRight, tw)
        painter.drawText(
            QRect(tx, rect.y() + 35, tw, 15),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            sub_el)
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem,
                 index: QModelIndex) -> QSize:  # noqa: N802
        width = self._view.viewport().width() if self._view else 300
        # Platz für Scrollbar + Spacing lassen, sonst bricht das 2er-Grid um
        return QSize(max(100, width // 2 - 12), self.TILE_H)
