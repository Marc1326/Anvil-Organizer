"""Kleine Widgets der Profil-Leiste."""

from PySide6.QtGui import QPainter, QLinearGradient, QColor
from PySide6.QtWidgets import QWidget, QLineEdit
from PySide6.QtCore import Signal, Qt

from anvil.styles.dark_theme import theme_color


class FadeEdge(QWidget):
    """Gradient fade overlay for scroll indication."""

    def __init__(self, parent=None, direction: str = "left"):
        super().__init__(parent)
        self._direction = direction  # "left" or "right"
        self.setFixedWidth(32)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        gradient = QLinearGradient(0, 0, self.width(), 0)
        base_color = QColor(theme_color("panel2", "#141414"))

        if self._direction == "left":
            gradient.setColorAt(0.0, base_color)
            gradient.setColorAt(1.0, QColor(0, 0, 0, 0))
        else:  # right
            gradient.setColorAt(0.0, QColor(0, 0, 0, 0))
            gradient.setColorAt(1.0, base_color)

        painter.fillRect(self.rect(), gradient)


class _FocusOutLineEdit(QLineEdit):
    """QLineEdit, das focus_lost meldet, wenn der Fokus weggeht.

    Ausgenommen der Fensterwechsel — sonst ist die halb getippte Eingabe weg.
    """
    focus_lost = Signal()

    def keyPressEvent(self, event):
        # Escape bricht ab wie ein Klick daneben
        if event.key() == Qt.Key.Key_Escape:
            self.focus_lost.emit()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        # Fensterwechsel und das eigene Rechtsklick-Menü lassen das Feld offen
        if event.reason() not in (Qt.FocusReason.ActiveWindowFocusReason,
                                  Qt.FocusReason.PopupFocusReason):
            self.focus_lost.emit()
