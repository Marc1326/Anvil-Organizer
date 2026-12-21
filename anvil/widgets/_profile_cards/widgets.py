"""Kleine Widgets der Profil-Karten."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from anvil.core.translator import tr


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


class ProfileCard(QFrame):
    """Eine Karte: Profilname, „AKTIV“ und wie viele Mods an sind.

    text() liefert den Profilnamen — wie beim Reiter der alten Leiste.
    Die aktive Karte trägt die Eigenschaft active=true (QSS).
    """

    clicked = Signal()
    double_clicked = Signal()
    game_toggled = Signal(bool)     # Schalter „Im Spiel“ (Haupt-Profil)

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.setObjectName("profileCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # Fokussierbar wie die Reiter vorher (Pos1/Ende)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setProperty("active", False)
        self._name = name
        self._badge_off = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(2)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self._name_lbl = QLabel(name)
        self._name_lbl.setObjectName("profileCardName")
        top.addWidget(self._name_lbl, 1)
        self._coupling = QLabel("")
        self._coupling.setObjectName("profileCoupling")
        self._coupling.setVisible(False)
        top.addWidget(self._coupling)
        self._badge = QLabel(tr("profile.active_badge"))
        self._badge.setObjectName("profileCardBadge")
        self._badge.setVisible(False)
        top.addWidget(self._badge)
        top.addSpacing(10)   # „AKTIV“ nicht direkt an „Im Spiel“
        self._game = QPushButton(tr("main_profile.in_game"))
        self._game.setObjectName("profileGameSwitch")
        self._game.setCheckable(True)
        self._game.setCursor(Qt.CursorShape.PointingHandCursor)
        self._game.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._game.setToolTip(tr("main_profile.in_game_tooltip"))
        self._game.setVisible(False)
        self._game.toggled.connect(self._on_game_toggled)
        top.addWidget(self._game)
        lay.addLayout(top)
        self._sub = QLabel("")
        self._sub.setObjectName("profileCardSub")
        lay.addWidget(self._sub)
        for lbl in (self._name_lbl, self._coupling, self._badge, self._sub):
            lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setMinimumHeight(54)

    def _on_game_toggled(self, an: bool) -> None:
        self._game.setText(tr("main_profile.in_game" if an else "main_profile.not_in_game"))
        self.game_toggled.emit(an)

    def set_game(self, available: bool, an: bool) -> None:
        """Schalter zeigen und setzen, ohne Signal."""
        self._game.setVisible(available)
        self._game.blockSignals(True)
        self._game.setChecked(an)
        self._game.setText(tr("main_profile.in_game" if an else "main_profile.not_in_game"))
        self._game.blockSignals(False)

    def game_on(self) -> bool:
        return self._game.isChecked()

    def text(self) -> str:  # noqa: D401 - Qt-Name
        return self._name

    def setText(self, name: str) -> None:  # noqa: N802 - Qt-Name
        self._name = name
        self._name_lbl.setText(name)

    def set_active(self, active: bool) -> None:
        self._badge.setVisible(active and not self._badge_off)
        if self.property("active") != active:
            self.setProperty("active", active)
            # der Name hängt im QSS am Zustand der Karte (Cyber-Red: aktiv türkis)
            for widget in (self, self._name_lbl):
                widget.style().unpolish(widget)
                widget.style().polish(widget)

    def isChecked(self) -> bool:  # noqa: N802 - wie beim Reiter
        return bool(self.property("active"))

    def set_count(self, count: int | None) -> None:
        """Anzahl der eingeschalteten Mods; None = unbekannt (leer)."""
        if count is None:
            self._sub.setText("")
        elif count == 0:
            self._sub.setText(tr("profile.no_mods_on"))
        elif count == 1:
            self._sub.setText(tr("profile.one_mod_on"))
        else:
            self._sub.setText(tr("profile.mods_on", count=count))

    def set_coupling(self, text: str, tooltip: str = "") -> None:
        """Kleiner Hinweis „→ Profil“ an Default."""
        self._coupling.setText(text)
        self._coupling.setVisible(bool(text))
        self.setToolTip(tooltip)

    def coupling_text(self) -> str:
        return self._coupling.text()

    def hide_badge(self, hide: bool) -> None:
        """Default als reine Sammlung wird nie gespielt -- kein „AKTIV“."""
        self._badge_off = hide
        self._badge.setVisible(self.isChecked() and not hide)

    def badge_visible(self) -> bool:
        return not self._badge.isHidden()

    def sub_text(self) -> str:
        return self._sub.text()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if (event.button() == Qt.MouseButton.LeftButton
                and self.rect().contains(event.position().toPoint())):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        # Wie bei den Reitern vorher: Leertaste/Enter wählt
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit()
            return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.double_clicked.emit()
