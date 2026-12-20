"""Collapsible section bar: QLabel that toggles tree visibility on click."""

from __future__ import annotations

import weakref
from pathlib import Path

import shiboken6

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QSettings, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QWidget


# Hoehe der Leiste. Zugeklappt ist der Bereich genau so hoch -- sonst
# springt die Leiste beim Klappen um ein paar Pixel. Der Standard bleibt
# der alte Wert; nur wer ausdruecklich mehr will, bekommt mehr.
_BAR_HEIGHT = 28
_MAX_HEIGHT = 16777215  # QWIDGETSIZE_MAX — no constraint

# Ab so vielen Pixeln gilt es als Ziehen und nicht mehr als Klick.
_DRAG_SCHWELLE = 4

# Zugeklappte Leisten ziehen sich nach links zurück (Einstellung)
SLIDE_KEY = "ModList/slide_bars"
_SLIDE_MS = 150
_SLIDE_RAND = 14  # Platz für Strich und Innenabstand neben dem ▶
# Schwebende Stummel sind halb durchsichtig, bis die Maus darüber ist
STUB_OPACITY = 0.5


def slide_enabled() -> bool:
    # Gleiche Datei wie der Einstellungsdialog (fester Pfad, auch im Flatpak)
    path = str(Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf")
    return QSettings(path, QSettings.Format.IniFormat).value(SLIDE_KEY, True, type=bool)


class CollapsibleSectionBar(QWidget):
    """A section bar that collapses/expands an associated widget on click.

    - Single click toggles the target widget's visibility.
    - Arrow indicator (▼ open / ▶ closed) is prepended to the text.
    - Collapse state is persisted via QSettings.
    - When a *container* (the QSplitter pane) is provided, its maximumHeight
      is constrained so the splitter reclaims space on collapse.
    """

    toggled = Signal(bool)  # emitted on state change; True = expanded (not collapsed)
    # Die Leiste wird bei gedrueckter Maustaste gezogen. Uebergeben wird
    # die Verschiebung in Bildpunkten seit dem Aufsetzen: negativ = nach
    # oben. Wer sie empfaengt, entscheidet was groesser wird.
    dragged = Signal(int)
    drag_finished = Signal()
    # Nach jedem Auf-/Zuklappen (auch ohne Klick, z. B. set_collapsed)
    state_applied = Signal()

    _slide_bars: "weakref.WeakSet[CollapsibleSectionBar]" = weakref.WeakSet()
    # Wer die Einstellung sonst noch hören muss (das Dock über der Mod-Liste)
    _slide_listeners: "weakref.WeakSet" = weakref.WeakSet()

    @classmethod
    def refresh_slide(cls) -> None:
        """Einstellung „Leisten nach links einklappen“ sofort anwenden."""
        for bar in list(cls._slide_bars):
            if shiboken6.isValid(bar):
                bar._apply_slide(animate=False)
        for hoerer in list(cls._slide_listeners):
            if shiboken6.isValid(hoerer):
                hoerer.slide_changed()

    def __init__(
        self,
        title: str,
        settings_key: str,
        target: QWidget,
        style: str = "",
        container: QWidget | None = None,
        parent: QWidget | None = None,
        default_collapsed: bool = False,
        max_expanded_height: int = _MAX_HEIGHT,
        bar_height: int = _BAR_HEIGHT,
        slide_left: bool = False,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._settings_key = f"{settings_key}/collapsed"
        self._target = target
        self._container = container
        self._max_expanded_height = max_expanded_height
        self._bar_height = bar_height
        self._count: int | None = None
        self._status: str = ""
        self._press_y: int | None = None
        self._zieht = False
        self._tools: list[QWidget] = []
        self._tools_off: set[int] = set()  # Knöpfe, die gerade nichts zu tun haben
        self._tools_collapsed: set[int] = set()  # dürfen auch zugeklappt stehen
        self._slide_left = slide_left
        self._hover = False
        self._anim: QPropertyAnimation | None = None
        self._slide_ziel = _MAX_HEIGHT
        self._fx: QGraphicsOpacityEffect | None = None
        self._fx_anim: QPropertyAnimation | None = None
        # Steht die Leiste schwebend über der Liste, ist ihr Bereich 0 hoch
        self._docked = False

        # Layout: [label ..................]
        hlayout = QHBoxLayout(self)
        hlayout.setContentsMargins(0, 0, 0, 0)
        hlayout.setSpacing(0)

        self._label = QLabel()
        # Optik aus Theme-QSS über objectName (``style`` wird ignoriert).
        # Ohne WA_StyledBackground malt Qt background/border aus dem QSS
        # auf eigenen QWidget-Subklassen nicht.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setObjectName("sectionBar")
        self._label.setObjectName("sectionBarLabel")
        self.apply_theme_metrics()
        self._label.setCursor(Qt.CursorShape.PointingHandCursor)
        hlayout.addWidget(self._label, 1)

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(self._bar_height)

        # Restore persisted state (falls back to default_collapsed)
        settings = QSettings()
        self._collapsed = settings.value(self._settings_key, default_collapsed, type=bool)

        self._apply_state()
        if slide_left:
            CollapsibleSectionBar._slide_bars.add(self)
            self._apply_slide(animate=False)

    # ── Public API ─────────────────────────────────────────────────

    def set_slide_left(self, an: bool) -> None:
        """Zugeklappt nach links einfahren (an) oder immer ganz stehen."""
        if self._slide_left == an:
            return
        if not an:
            if self._anim is not None:
                self._anim.stop()
            self._slide_left = False
            self.setMaximumWidth(_MAX_HEIGHT)
            self._update_text()
            self._update_tools()
            self.update_opacity(animate=False)
        else:
            self._slide_left = True
            self._apply_slide(animate=False)
        for hoerer in list(self._slide_listeners):
            if shiboken6.isValid(hoerer):
                hoerer.slide_changed()

    def apply_theme_metrics(self) -> None:
        """Leisten-Optik an das aktive Theme anpassen (Live-Theme-Wechsel)."""
        # Inline-Style entfernen, #sectionBar-QSS greift
        self._label.setStyleSheet("")
        self.setStyleSheet("")
        if getattr(self, "_slide_left", False):
            self._apply_slide(animate=False)

    def set_count(self, count: int) -> None:
        """Update the count shown in parentheses."""
        self._count = count
        self._update_text()

    def status(self) -> str:
        return self._status

    def set_status(self, status: str) -> None:
        """Status-Text hinter dem Zähler (z.B. „alle installiert")."""
        self._status = status
        self._update_text()

    def add_tool(self, widget: QWidget) -> None:
        """Knopf rechts in der Leiste -- nur sichtbar, wenn aufgeklappt. Sein
        Klick klappt nicht (er nimmt ihn selbst an)."""
        widget.setParent(self)
        widget.setCursor(Qt.CursorShape.PointingHandCursor)
        self.layout().addWidget(widget)
        self._tools.append(widget)
        widget.setVisible(not self._collapsed)

    def set_tool_allowed(self, widget: QWidget, allowed: bool,
                         when_collapsed: bool = False) -> None:
        """Knopf nur zeigen, wenn er etwas zu tun hat -- und auch dann nur
        bei offener Leiste. *when_collapsed*: auch zugeklappt, aber nur ohne
        Stummel-Betrieb (Einstellung „Leisten nach links einklappen“ aus)."""
        if allowed:
            self._tools_off.discard(id(widget))
        else:
            self._tools_off.add(id(widget))
        if when_collapsed:
            self._tools_collapsed.add(id(widget))
        else:
            self._tools_collapsed.discard(id(widget))
        self._update_tools()

    def _update_tools(self) -> None:
        stummel = (getattr(self, "_slide_left", False) and slide_enabled())
        for tool in self._tools:
            zeigen = id(tool) not in self._tools_off and (
                not self._collapsed
                or (id(tool) in self._tools_collapsed and not stummel))
            tool.setVisible(zeigen)

    def set_title(self, title: str) -> None:
        """Change the base title."""
        self._title = title
        self._update_text()

    @property
    def collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool) -> None:
        """Programmatically set collapsed state, apply and persist."""
        if self._collapsed == collapsed:
            return
        self._collapsed = collapsed
        self._apply_state()
        self._persist()

    def expand(self) -> None:
        """Klappt den Bereich auf, falls er zu ist. Offen bleibt offen."""
        if not self._collapsed:
            return
        self._collapsed = False
        self._apply_state()
        self._persist()
        self.toggled.emit(True)

    # ── Events ─────────────────────────────────────────────────────

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        anim = getattr(self, "_anim", None)
        if (getattr(self, "_slide_left", False)
                and event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange)
                and (anim is None or anim.state() != QPropertyAnimation.State.Running)):
            self._apply_slide(animate=False)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if getattr(self, "_slide_left", False):
            self._apply_slide(animate=False)  # Breite erst mit Theme richtig

    def enterEvent(self, event) -> None:
        self._hover = True
        self._apply_slide()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        if self._press_y is None:  # beim Ziehen nicht zurückfahren
            self._apply_slide()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        # Only toggle when clicking on a child (label/arrow), not empty space
        child = self.childAt(event.position().toPoint())
        if child is None:
            super().mousePressEvent(event)
            return
        if child in self._tools:
            # Rand eines Knopfs (z. B. neben dem Haken): weder klappen noch ziehen
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            # Hier NICHT klappen: der Benutzer haelt die Leiste
            # moeglicherweise fest, um sie zu ziehen. Entschieden wird
            # beim Loslassen.
            self._press_y = int(event.globalPosition().y())
            self._zieht = False
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._press_y is None:
            super().mouseMoveEvent(event)
            return
        versatz = int(event.globalPosition().y()) - self._press_y
        if not self._zieht and abs(versatz) < _DRAG_SCHWELLE:
            event.accept()
            return
        self._zieht = True
        self.dragged.emit(versatz)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._press_y is None:
            super().mouseReleaseEvent(event)
            return
        gezogen = self._zieht
        self._press_y = None
        self._zieht = False
        if gezogen:
            self.drag_finished.emit()
            if not self.underMouse():
                self._hover = False
                self._apply_slide()
        else:
            # Ein Klick ohne Bewegung -- also klappen.
            self._collapsed = not self._collapsed
            self._apply_state()
            self._persist()
            self.toggled.emit(not self._collapsed)
        event.accept()

    # ── Internals ──────────────────────────────────────────────────

    def _apply_state(self) -> None:
        """Apply collapsed/expanded state to target widget and update text."""
        self._target.setVisible(not self._collapsed)
        self._update_tools()
        if self._container is not None:
            if self._collapsed:
                self._container.setMaximumHeight(0 if self._docked else self._bar_height)
            else:
                self._container.setMaximumHeight(self._max_expanded_height)
        self._update_text()
        if self._slide_left:
            # Auf- und Zuklappen sofort; animiert wird nur beim Darüberfahren
            self._apply_slide(animate=False)
        self.state_applied.emit()

    def _slid_in(self) -> bool:
        """Steht die Leiste gerade schmal (nur Strich und ▶)?"""
        return (self._slide_left and self._collapsed and not self._hover
                and slide_enabled())

    def _stub_width(self) -> int:
        fm = self._label.fontMetrics()
        m = self._label.contentsMargins()
        return fm.horizontalAdvance("▶") + m.left() + m.right() + _SLIDE_RAND

    def _apply_slide(self, animate: bool = True) -> None:
        if not getattr(self, "_slide_left", False) or not hasattr(self, "_collapsed"):
            return  # noch im Aufbau
        self._update_text()
        self._update_tools()
        self.update_opacity(animate)
        ziel = self._stub_width() if self._slid_in() else _MAX_HEIGHT
        if self._anim is None:
            self._anim = QPropertyAnimation(self, b"maximumWidth", self)
            self._anim.setDuration(_SLIDE_MS)
            self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._anim.finished.connect(self._slide_done)
        self._anim.stop()
        self._slide_ziel = ziel
        start = min(self.maximumWidth(), max(self.width(), self._stub_width()))
        breit = (self.parentWidget().width() if self.parentWidget() is not None
                 else self.width())
        if not animate or not self.isVisible() or breit <= 0:
            self.setMaximumWidth(ziel)
            eltern = self.parentWidget()
            if eltern is not None and eltern.layout() is not None:
                eltern.layout().activate()  # Knöpfe sofort an ihrem Platz
            return
        self._anim.setStartValue(start)
        self._anim.setEndValue(min(ziel, breit))
        self._anim.start()

    def update_opacity(self, animate: bool = True) -> None:
        """Schwebender Stummel halb durchsichtig, sonst voll sichtbar."""
        ziel = (STUB_OPACITY if getattr(self, "_docked", False) and self._slid_in()
                else 1.0)
        if self._fx is None:
            if ziel >= 1.0:
                return  # nie durchsichtig gewesen: kein Effekt nötig
            self._fx = QGraphicsOpacityEffect(self)
            self._fx.setOpacity(1.0)
            self.setGraphicsEffect(self._fx)
            self._fx_anim = QPropertyAnimation(self._fx, b"opacity", self)
            self._fx_anim.setDuration(_SLIDE_MS)
            self._fx_anim.setEasingCurve(QEasingCurve.Type.OutCubic)  # wie die Breite
        self._fx_anim.stop()
        if not animate or not self.isVisible():
            self._fx.setOpacity(ziel)
            return
        self._fx_anim.setStartValue(self._fx.opacity())
        self._fx_anim.setEndValue(ziel)
        self._fx_anim.start()

    def _slide_done(self) -> None:
        # Ganz offen: danach wieder frei mit dem Fenster mitwachsen
        self.setMaximumWidth(self._slide_ziel)

    def _update_text(self) -> None:
        arrow = "▶" if self._collapsed else "▼"
        if self._slid_in():
            self._label.setText(arrow)
            return
        text = f"{arrow} {self._title}"
        if self._count is not None:
            text += f" ({self._count})"
        if self._status:
            text += f" — {self._status}"
        self._label.setText(text)

    def _persist(self) -> None:
        settings = QSettings()
        settings.setValue(self._settings_key, self._collapsed)
