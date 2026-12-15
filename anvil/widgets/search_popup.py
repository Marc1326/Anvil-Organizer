"""Trefferbox unter dem Suchfeld -- wie im Browser.

Eine Zeile je Treffer: Lupe, Name fett, dahinter grau der Fundort, rechts ein
↵ an der gewählten Zeile. Die Box schwebt im Hauptfenster (kein eigenes
Fenster: unter Wayland ließe sich das nicht unter das Suchfeld setzen) und
nimmt nie den Fokus -- getippt wird weiter im Suchfeld.

Das Aussehen kommt aus den Theme-Dateien: ``#searchPopup``, ``#searchPopupScroll``,
``#searchPopupInner``, ``#searchHit`` (Eigenschaft ``current``), ``#searchHitIcon``,
``#searchHitName``, ``#searchHitPlace``, ``#searchHitEnter``, ``#searchPopupEmpty``.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

_MAX_HEIGHT = 380
_MIN_WIDTH = 460
_CHILD_INDENT = 22


class _HitRow(QFrame):
    clicked = Signal()
    hovered = Signal()

    def __init__(self, name: str, place: str, child: bool, parent=None):
        super().__init__(parent)
        self.setObjectName("searchHit")
        self.setProperty("current", False)
        self.setProperty("child", child)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        zeile = QHBoxLayout(self)
        zeile.setContentsMargins(10 + (_CHILD_INDENT if child else 0), 5, 10, 5)
        zeile.setSpacing(8)
        lupe = QLabel("⌕", self)
        lupe.setObjectName("searchHitIcon")
        self.full_name = name
        self.name = QLabel(name, self)
        self.name.setObjectName("searchHitName")
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        self.name.setToolTip(name)
        self.place = QLabel(place, self)
        self.place.setObjectName("searchHitPlace")
        self.place.setTextFormat(Qt.TextFormat.PlainText)
        # Lange Fundorte werden abgeschnitten, statt die Box zu verbreitern
        self.place.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.enter = QLabel("↵", self)
        self.enter.setObjectName("searchHitEnter")
        self.enter.setVisible(False)
        zeile.addWidget(lupe)
        zeile.addWidget(self.name)
        zeile.addWidget(self.place, 1)
        zeile.addWidget(self.enter)
        # Nur echte Mausbewegung wählt eine Zeile -- nicht die Box, die unter
        # dem ruhenden Zeiger aufgeht (sonst nähme Enter nicht die oberste)
        for w in (self, lupe, self.name, self.place, self.enter):
            w.setMouseTracking(True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Lange Namen kürzen, damit Fundort und ↵ sichtbar bleiben
        rand = self.layout().contentsMargins()
        frei = self.width() - rand.left() - rand.right() - 60
        breite = max(80, int(frei * 0.6))
        kurz = self.name.fontMetrics().elidedText(
            self.full_name, Qt.TextElideMode.ElideRight, breite)
        if kurz != self.name.text():
            self.name.setText(kurz)

    def set_current(self, current: bool) -> None:
        self.setProperty("current", current)
        self.enter.setVisible(current)
        for w in (self, self.name, self.place, self.enter):
            w.style().unpolish(w)
            w.style().polish(w)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        if not self.property("current"):
            self.hovered.emit()
        super().mouseMoveEvent(event)


class SearchPopup(QFrame):
    """Schwebende Box; ``chosen`` meldet die Nummer der gewählten Zeile."""

    chosen = Signal(int)

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("searchPopup")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._rows: list[_HitRow] = []
        self._current = -1
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(4, 4, 4, 4)
        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("searchPopupScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.verticalScrollBar().setFocusPolicy(Qt.FocusPolicy.NoFocus)
        aussen.addWidget(self._scroll)
        self._inner = QWidget()
        self._inner.setObjectName("searchPopupInner")
        self._list = QVBoxLayout(self._inner)
        self._list.setContentsMargins(0, 0, 0, 0)
        self._list.setSpacing(1)
        self._scroll.setWidget(self._inner)
        self._empty = QLabel(self._inner)
        self._empty.setObjectName("searchPopupEmpty")
        self._more = QLabel(self._inner)
        self._more.setObjectName("searchPopupEmpty")
        self.hide()

    # ── Inhalt ────────────────────────────────────────────────────

    def show_rows(self, rows: list[tuple[str, str, bool]], anchor: QWidget,
                  empty_text: str = "", more_text: str = "") -> None:
        """*rows*: (Name, Fundort, eingerückt). Leer: *empty_text* zeigen;
        *more_text* steht als letzte Zeile da (z. B. „… 12 weitere“)."""
        self._clear()
        for nr, (name, place, child) in enumerate(rows):
            zeile = _HitRow(name, place, child, self._inner)
            zeile.clicked.connect(lambda n=nr: self.chosen.emit(n))
            # Nur markieren, nicht scrollen -- sonst läuft die Liste am Rand von selbst
            zeile.hovered.connect(lambda n=nr: self.set_current(n, scroll=False))
            self._list.addWidget(zeile)
            zeile.show()    # bei offener Box sonst erst später sichtbar -- und zu klein gemessen
            self._rows.append(zeile)
        self._empty.setText(empty_text)
        self._empty.setVisible(not rows)
        if not rows:
            self._list.addWidget(self._empty)
        self._more.setText(more_text)
        self._more.setVisible(bool(more_text))
        if more_text:
            self._list.addWidget(self._more)
        self._list.addStretch(1)
        self.set_current(0 if rows else -1)
        self.place(anchor)
        self.show()
        self.raise_()

    def _clear(self) -> None:
        self._list.removeWidget(self._empty)
        self._list.removeWidget(self._more)
        while self._list.count():
            item = self._list.takeAt(0)
            w = item.widget()
            if w is not None and w not in (self._empty, self._more):
                w.deleteLater()
        self._rows = []
        self._current = -1

    def place(self, anchor: QWidget) -> None:
        """Unter *anchor* legen, so breit wie der Anker (mindestens 460 px)."""
        eltern = self.parentWidget()
        unten = anchor.mapTo(eltern, QPoint(0, anchor.height() + 4))
        breite = min(max(anchor.width(), _MIN_WIDTH), eltern.width() - unten.x() - 8)
        self._inner.adjustSize()
        rand = self.layout().contentsMargins()
        inhalt = self._inner.sizeHint().height() + rand.top() + rand.bottom() + 2
        platz = eltern.height() - unten.y() - 8
        self.setGeometry(unten.x(), unten.y(), max(breite, 200),
                         max(40, min(inhalt, _MAX_HEIGHT, platz)))

    # ── Auswahl ───────────────────────────────────────────────────

    def row_count(self) -> int:
        return len(self._rows)

    def current(self) -> int:
        return self._current

    def set_current(self, nr: int, scroll: bool = True) -> None:
        if not self._rows:
            self._current = -1
            return
        nr = max(0, min(nr, len(self._rows) - 1))
        if 0 <= self._current < len(self._rows) and self._current != nr:
            self._rows[self._current].set_current(False)
        self._current = nr
        self._rows[nr].set_current(True)
        if scroll:
            self._scroll.ensureWidgetVisible(self._rows[nr], 0, 4)

    def move_current(self, delta: int) -> None:
        if self._rows:
            self.set_current((self._current + delta) % len(self._rows))

    def choose_current(self) -> None:
        if 0 <= self._current < len(self._rows):
            self.chosen.emit(self._current)

    def row_text(self, nr: int) -> tuple[str, str]:
        zeile = self._rows[nr]
        return zeile.full_name, zeile.place.text()
