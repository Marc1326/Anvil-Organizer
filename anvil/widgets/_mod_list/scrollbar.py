"""Scrollleiste mit Trenner-Markierungen."""

from PySide6.QtWidgets import QScrollBar, QStyleOptionSlider
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QColor, QBrush

from anvil.models.mod_list_model import ROLE_IS_SEPARATOR, ROLE_SEP_COLOR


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

        # Weiterrollen unter die letzte Zeile (schwebende Leisten): die Zeilen
        # füllen dann nur den oberen Teil der Rille
        rille = groove_rect.height()
        extra = getattr(self._tree_view, "_extra_bottom", 0)
        gesamt = self.maximum() + self.pageStep()
        if extra > 0 and gesamt > extra:
            rille = int(rille * (gesamt - extra) / gesamt)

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
            y = groove_rect.y() + int((row / total_rows) * rille)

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
