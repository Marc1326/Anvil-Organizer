"""Glasschicht über der Mod-Liste, solange das Spiel läuft.

Eine Fläche über der ganzen Liste: darunter die Liste weichgezeichnet, ein
zarter Schleier in der Designfarbe, mittig ein Schloss und ein kleiner
Hinweis. Ein Rechtsklick entsperrt.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QWidget

from anvil.styles.dark_theme import theme_color

# Verkleinern und wieder vergrößern zeichnet weich -- ohne teuren Filter
_BLUR_STEPS = (6, 3)


def soften(pixmap: QPixmap) -> QPixmap:
    """Weichgezeichnete Kopie des Bildes, gleiche Größe."""
    if pixmap.isNull() or pixmap.width() < 2 or pixmap.height() < 2:
        return pixmap
    size = pixmap.size()
    out = pixmap
    for factor in _BLUR_STEPS:
        w = max(1, size.width() // factor)
        h = max(1, size.height() // factor)
        small = out.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
        out = small.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
    return out


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(round(a.red() + (b.red() - a.red()) * t),
                  round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t))


def veil_color() -> QColor:
    """Farbe des Schleiers: auf dunklem Design die (hellere) Fläche, auf
    hellem ein Hauch dunkler als der Hintergrund; im Cyberpunk-Design mit
    etwas Leuchtfarbe."""
    bg = theme_color("bg", "#131519")
    if _is_light(bg):
        tint = _mix(QColor(bg), QColor(theme_color("txt", "#1b1d22")), 0.10)
    else:
        tint = QColor(theme_color("panel", bg))
    if theme_color("square", "") == "1":
        tint = _mix(tint, QColor(theme_color("accent", tint.name())), 0.12)
    return tint


def _is_light(hex_color: str) -> bool:
    c = QColor(hex_color)
    return (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) > 140


class GlassLock(QWidget):
    """Deckt *target* ganz ab und folgt seiner Lage und Größe.

    Liegt in *parent*, nicht in *target*: die Liste wird während der Sperre
    ausgeschaltet, und ein ausgeschaltetes Widget reicht keinen Klick an
    seine Kinder weiter -- der Rechtsklick käme nie an.
    """

    unlock_requested = Signal()
    # Statt gleich zu entsperren: Rechtsklick fragt nach einem Menü (globale Lage)
    menu_requested = Signal(QPoint)

    def __init__(self, target: QWidget, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("glassLock")
        self._target = target
        self._wanted = False
        self._watched: list[QWidget] = []
        self._text = ""
        self._with_menu = False
        self._backdrop = QPixmap()
        self._captured_size = QSize()
        # Neu aufnehmen erst, wenn die Größe zur Ruhe kommt -- ein
        # Maximieren schickt mehrere Resize/Move hintereinander
        self._recapture = QTimer(self)
        self._recapture.setSingleShot(True)
        self._recapture.setInterval(150)
        self._recapture.timeout.connect(self._capture_if_resized)
        # Ein-/Ausblenden erst nach dem Umschalten prüfen -- vorher steht
        # nicht fest, ob das Ziel zu sehen ist
        self._reapply = QTimer(self)
        self._reapply.setSingleShot(True)
        self._reapply.setInterval(0)
        self._reapply.timeout.connect(self._apply)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setVisible(False)
        target.installEventFilter(self)

    # ── Inhalt ─────────────────────────────────────────────────────

    def use_menu(self, on: bool = True) -> None:
        """Rechtsklick öffnet ein Menü (``menu_requested``) statt zu entsperren."""
        self._with_menu = on

    def set_text(self, text: str) -> None:
        """Die kleine Zeile unter dem Schloss."""
        self._text = text
        self.update()

    def text(self) -> str:
        return self._text

    def setVisible(self, visible: bool) -> None:  # noqa: N802 - Qt-Name
        """Gewünscht ist *visible* -- zu sehen nur, solange das Ziel zu sehen ist
        (z. B. zugeklappter Bereich: kein Glas, aufgeklappt: Glas wieder da)."""
        self._wanted = visible
        if visible:
            self._watch_chain()
        self._apply()

    def wanted(self) -> bool:
        return self._wanted

    def _target_shown(self) -> bool:
        parent = self.parentWidget()
        return parent is not None and self._target.isVisibleTo(parent)

    def _apply(self) -> None:
        if self._wanted and self._target_shown():
            war_da = self.isVisible()
            self._fit()
            self._capture()
            super().setVisible(True)
            if not war_da:
                # Nur beim Erscheinen nach oben -- sonst schöbe sich ein
                # Neuladen über ein anderes Glas, das gerade obenauf liegt
                self.raise_()
        else:
            super().setVisible(False)
            self._recapture.stop()
            self._backdrop = QPixmap()

    def _watch_chain(self) -> None:
        """Ziel und seine Eltern bis zu unserem beobachten: Verschieben,
        Größe, Ein-/Ausblenden. Erst beim Zeigen -- der Aufbau hängt das Ziel
        vorher evtl. noch um."""
        parent = self.parentWidget()
        kette = []
        w = self._target
        while w is not None and w is not parent:
            kette.append(w)
            w = w.parentWidget()
        for w in kette:
            if w not in self._watched:
                w.installEventFilter(self)
        self._watched = kette

    # ── Lage und Bild ──────────────────────────────────────────────

    def _fit(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        top_left = self._target.mapTo(parent, QPoint(0, 0))
        self.setGeometry(QRect(top_left, self._target.size()))

    def _capture(self) -> None:
        """Die Liste einmal aufnehmen -- sie ändert sich unter dem Glas nicht."""
        self._backdrop = soften(self._target.grab())
        # grab() liefert Geräte-Pixel -- verglichen wird in logischen
        self._captured_size = self._target.size()

    def _capture_if_resized(self) -> None:
        if self.isVisible() and self._captured_size != self._target.size():
            self._capture()
            self.update()

    def sync(self) -> None:
        """Lage sofort, das Bild gebündelt neu -- und nur bei neuer Größe.

        Bis dahin wird das alte Bild gestreckt; unter der Unschärfe fällt
        das nicht auf.
        """
        if self.isVisible():
            self._fit()
            self.update()
            self._recapture.start()

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self._target or obj in self._watched:
            typ = event.type()
            if typ in (QEvent.Type.Resize, QEvent.Type.Move):
                self.sync()
            elif typ in (QEvent.Type.Show, QEvent.Type.Hide) and self._wanted:
                self._reapply.start()
        return False

    def hint_font(self) -> QFont:
        """Etwas kleiner als die normale Schrift."""
        klein = QFont(self.font())
        if klein.pointSizeF() > 0:
            klein.setPointSizeF(max(7.0, klein.pointSizeF() * 0.92))
        else:
            # Das QSS setzt die Größe in Pixeln, dann gibt es keine Punkte
            klein.setPixelSize(max(9, round(klein.pixelSize() * 0.92)))
        return klein

    # ── Bedienung ──────────────────────────────────────────────────

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.RightButton:
            if self._with_menu:
                self.menu_requested.emit(event.globalPosition().toPoint())
            else:
                self.unlock_requested.emit()
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        event.accept()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        event.accept()

    def wheelEvent(self, event):  # noqa: N802
        event.accept()

    # ── Zeichnen ───────────────────────────────────────────────────

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())

        if not self._backdrop.isNull():
            painter.drawPixmap(self.rect(), self._backdrop)

        light = _is_light(theme_color("bg", "#131519"))
        # Schleier (veil_color): auf Dunkel heller, auf Hell dunkler als der
        # Hintergrund; gut halb durchsichtig, die Zeilen schimmern noch durch
        tint = veil_color()
        top, bottom = QColor(tint), QColor(tint)
        top.setAlpha(110 if light else 100)
        bottom.setAlpha(140 if light else 130)
        verlauf = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        verlauf.setColorAt(0.0, top)
        verlauf.setColorAt(1.0, bottom)
        painter.fillRect(rect, verlauf)
        # Oben ein Hauch heller, ohne Kante nach unten auslaufend
        glanz = QColor(theme_color("txt", "#e7e9ed"))
        glanz.setAlpha(12 if light else 9)
        leer = QColor(glanz)
        leer.setAlpha(0)
        schimmer = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        schimmer.setColorAt(0.0, glanz)
        schimmer.setColorAt(0.45, leer)
        painter.fillRect(rect, schimmer)

        self._paint_lock(painter, rect)
        painter.end()

    def _paint_lock(self, painter: QPainter, rect: QRectF) -> None:
        farbe = QColor(theme_color("txt3", "#8a919c"))
        akzent = QColor(theme_color("accent", farbe.name()))
        h = 30.0
        b = h * 0.78
        cx, cy = rect.center().x(), rect.center().y() - 14
        x, y = cx - b / 2, cy - h / 2
        koerper_h = h * 0.58

        # Ganz leiser Schein in der Akzentfarbe hinter dem Schloss
        schein = QColor(akzent)
        schein.setAlpha(26)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(schein)
        painter.drawEllipse(QPointF(cx, cy + 2), h * 0.95, h * 0.95)

        linie = QColor(farbe)
        linie.setAlpha(210)
        painter.setPen(QPen(linie, 1.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(x, y + h - koerper_h, b, koerper_h), 3, 3)
        buegel = QPainterPath()
        rand = b * 0.2
        buegel.moveTo(x + rand, y + h - koerper_h)
        buegel.lineTo(x + rand, y + h * 0.28)
        buegel.arcTo(QRectF(x + rand, y, b - 2 * rand, h * 0.56), 180, -180)
        buegel.lineTo(x + b - rand, y + h - koerper_h)
        painter.drawPath(buegel)
        painter.drawEllipse(QPointF(cx, y + h - koerper_h * 0.5), 1.6, 1.6)

        if self._text:
            painter.setFont(self.hint_font())
            blass = QColor(theme_color("txt2", farbe.name()))
            blass.setAlpha(200)
            painter.setPen(blass)
            painter.drawText(QRectF(rect.left() + 16, y + h + 14, rect.width() - 32, 20),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                             self._text)
