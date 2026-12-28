"""Profile als Karten in der linken Spalte.

Klick wählt (verzögert, damit ein Doppelklick umbenennen kann),
Doppelklick benennt um, Rechtsklick löscht, Ziehen sortiert.
Darunter: Neu · Umbenennen · Löschen.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anvil.core.translator import tr
from anvil.widgets._profile_cards.drag import _DragMixin
from anvil.widgets._profile_cards.inline_edit import _InlineEditMixin
from anvil.widgets._profile_cards.widgets import ProfileCard
from anvil.widgets.coupling_menu import add_coupling_actions, coupling_label


class ProfileCards(_InlineEditMixin, _DragMixin, QWidget):
    profile_changed = Signal(str)
    profile_create_confirmed = Signal(str)
    profile_create_rejected = Signal(str, str)  # Übersetzungsschlüssel, Name
    profile_renamed = Signal(str, str)  # (old_name, new_name)
    profile_delete_requested = Signal(str)
    profiles_reordered = Signal(list)
    default_coupling_requested = Signal(str)   # Profilname, leer = lösen
    main_view_requested = Signal()             # Karte „Haupt-Profil“
    game_profile_toggled = Signal(str, bool)   # Profil, im Spiel an/aus

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("profileCards")

        self._tabs: list[ProfileCard] = []
        self._active_profile: str = ""
        self._count_provider: Callable[[str], int | None] | None = None
        self._coupling_target = ""
        self._coupling_choices: list[str] | None = None   # None = kein Koppeln
        self._live_count: int | None = None
        self._main_available = False
        self._default_normal = False    # Default wie jedes andere Profil behandeln
        self._main_selected = False
        self._body_selected = False     # eine Körper-Liste ist offen
        self._game_profiles: set[str] = set()
        self._hidden: set[str] = set()   # Karten, die anderswo geöffnet werden
        self._suppress_click = False
        self._inline_input: QLineEdit | None = None
        self._scroll_before_input = 0
        self._inline_confirmed = False
        self._rename_input: QLineEdit | None = None
        self._rename_tab: ProfileCard | None = None
        self._rename_confirmed = False

        self._pending_click_profile: str | None = None
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(200)  # ms to wait for double-click
        self._click_timer.timeout.connect(self._on_click_timer_timeout)

        self._drag_active = False
        self._drag_tab: ProfileCard | None = None
        self._drag_start_pos: QPoint | None = None
        self._drag_timer = QTimer(self)
        self._drag_timer.setSingleShot(True)
        self._drag_timer.setInterval(200)
        self._drag_timer.timeout.connect(self._on_drag_timer_timeout)
        self._drag_ready = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Haupt-Profil: steht fest oben, lässt sich weder ziehen noch ändern
        self._main_card = ProfileCard(tr("main_profile.title"))
        self._main_card.setProperty("main", True)
        self._main_card.setToolTip(tr("main_profile.card_tooltip"))
        self._main_card.clicked.connect(self._on_main_clicked)
        self._main_card.setVisible(False)
        layout.addWidget(self._main_card)
        # Kleiner Knopf in der Kopfzeile „PROFILE“: Haupt-Profil-Karte aus/ein
        self._main_hidden = bool(QSettings().value("profiles/main_hidden", False, type=bool))
        self.main_toggle = self._action_button("")
        self.main_toggle.setCheckable(True)
        self.main_toggle.setVisible(False)
        self.main_toggle.toggled.connect(self._on_main_toggle)
        self._update_main_toggle()

        self._scroll_area = QScrollArea()
        self._scroll_area.setObjectName("profileCardsScroll")
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tabs_widget = QWidget()
        self._tabs_widget.setObjectName("profileCardsInner")
        self._tabs_layout = QVBoxLayout(self._tabs_widget)
        self._tabs_layout.setContentsMargins(0, 0, 0, 0)
        self._tabs_layout.setSpacing(6)
        # Unsichtbarer Anker: neue Eingabefelder kommen direkt davor
        self._btn_add = QWidget()
        self._btn_add.setFixedHeight(0)
        self._tabs_layout.addWidget(self._btn_add)
        self._tabs_layout.addStretch()
        self._scroll_area.setWidget(self._tabs_widget)
        # Die Liste ist so hoch wie ihre Karten, höchstens so hoch wie Platz da ist
        layout.addWidget(self._scroll_area, 1)

        # Direkt unter den Karten; bei wenig Platz schrumpft zuerst die Liste
        self._actions_row = QWidget()
        self._actions_row.setObjectName("profileCardsActions")
        actions = QHBoxLayout(self._actions_row)
        actions.setContentsMargins(0, 2, 0, 0)
        actions.setSpacing(4)
        self._new_btn = self._action_button("+ " + tr("profile.new"))
        self._new_btn.setToolTip(tr("tooltip.new_profile"))
        self._new_btn.clicked.connect(lambda checked=False: self._start_inline_create())
        self._rename_btn = self._action_button(tr("profile.rename"))
        self._rename_btn.clicked.connect(lambda checked=False: self._rename_active())
        self._delete_btn = self._action_button(tr("profile.delete"))
        self._delete_btn.clicked.connect(lambda checked=False: self._delete_active())
        for btn in (self._new_btn, self._rename_btn, self._delete_btn):
            actions.addWidget(btn)
        actions.addStretch(1)
        actions.addWidget(self.main_toggle)
        layout.addWidget(self._actions_row)
        layout.addStretch(0)
        self._update_action_buttons()

        # Klick irgendwo schließt ein offenes Eingabefeld
        QApplication.instance().installEventFilter(self)

    @staticmethod
    def _action_button(text: str) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("profileActionLink")
        btn.setFlat(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    # ── Daten ─────────────────────────────────────────────────────

    def set_count_provider(self, provider: Callable[[str], int | None] | None) -> None:
        """Liefert zu einem Profilnamen, wie viele Mods dort an sind."""
        self._count_provider = provider
        self._refresh_counts()

    def set_profiles(self, profiles: list[str], active: str = ""):
        """Set available profiles and optionally select one."""
        koerper = self._body_selected
        # Ein offenes Feld ohne Platz im Layout legte früher „Neu“ lahm
        for field in (self._inline_input, self._rename_input):
            if field is not None:
                field.setParent(None)
                field.deleteLater()
        self._inline_input = None
        self._rename_input = None
        self._rename_tab = None

        for tab in self._tabs:
            tab.setParent(None)
            tab.deleteLater()
        self._tabs.clear()

        for profile in profiles:
            card = ProfileCard(profile)
            card.set_game(self._main_available, profile in self._game_profiles)
            card.game_toggled.connect(
                lambda an, c=card: self.game_profile_toggled.emit(c.text(), an))
            card.clicked.connect(lambda c=card: self._on_tab_clicked(c.text()))
            card.double_clicked.connect(lambda c=card: self._start_inline_rename(c))
            card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            card.customContextMenuRequested.connect(
                lambda pos, c=card: self._show_tab_context_menu(c, pos))
            card.installEventFilter(self)
            self._tabs.append(card)
        self._relayout_cards()
        self._show_coupling()

        if active and (active in profiles or active == "Default"):   # Default kann versteckt sein
            self._select_profile(active)
        elif profiles:
            self._select_profile(profiles[0])
        else:
            self._active_profile = ""
            self._update_action_buttons()
        self.set_body_selected(koerper)
        self._live_count = None
        self._refresh_counts()

    def _relayout_cards(self) -> None:
        while self._tabs_layout.count():
            self._tabs_layout.takeAt(0)
        for card in self._tabs:
            self._tabs_layout.addWidget(card)
            card.setVisible(card.text() not in self._hidden)
        self._tabs_layout.addWidget(self._btn_add)
        self._tabs_layout.addStretch()

    def _fit_scroll_height(self) -> None:
        self._scroll_area.setMaximumHeight(
            self._tabs_widget.sizeHint().height() + 2 * self._scroll_area.frameWidth())

    def _refresh_counts(self) -> None:
        for card in self._tabs:
            if card.text() == self._active_profile and self._live_count is not None:
                card.set_count(self._live_count)
            elif self._count_provider is not None:
                card.set_count(self._count_provider(card.text()))
            else:
                card.set_count(None)

    def refresh_counts(self) -> None:
        """Zahlen der anderen Profile neu lesen -- ihre Dateien koennen sich
        geaendert haben, ohne dass hier geklickt wurde."""
        self._refresh_counts()

    def update_active_count(self, active: int, total: int | None = None) -> None:
        """Anzahl der eingeschalteten Mods des aktiven Profils (live)."""
        self._live_count = active
        for card in self._tabs:
            if card.text() == self._active_profile:
                card.set_count(active)

    def current_profile(self) -> str:
        return self._active_profile

    # ── Auswahl ───────────────────────────────────────────────────

    def _on_tab_clicked(self, profile_name: str):
        if self._suppress_click:
            # Das Loslassen nach dem Ziehen ist kein Klick
            self._suppress_click = False
            return
        if profile_name != self._active_profile or self._main_selected or self._body_selected:
            # Verzögert — ein Doppelklick soll umbenennen, nicht wechseln
            self._pending_click_profile = profile_name
            self._click_timer.start()

    def _on_click_timer_timeout(self):
        if self._pending_click_profile:
            profile_name = self._pending_click_profile
            self._pending_click_profile = None
            self._live_count = None
            self._select_profile(profile_name)
            self._refresh_counts()
            self.profile_changed.emit(profile_name)

    def _select_profile(self, profile_name: str, animate: bool = False):
        self._active_profile = profile_name
        self._body_selected = False
        self.set_main_selected(False)
        for card in self._tabs:
            card.set_active(card.text() == profile_name)
            if card.text() == profile_name:
                self._scroll_to_tab(card)
        self._update_action_buttons()

    def _scroll_to_tab(self, tab: ProfileCard):
        if self._inline_input is not None or self._rename_input is not None:
            return  # ein offenes Feld gehört ins Bild, nicht die Karte
        self._scroll_area.ensureWidgetVisible(tab, 0, 6)

    def _is_own_scroll_target(self, obj) -> bool:
        """Nur die eigenen Karten und ihre Fläche — der Filter läuft app-weit."""
        return (obj is self._tabs_widget or obj is self._scroll_area
                or obj is self._scroll_area.viewport() or obj in self._tabs)

    def _handle_scroll_key(self, event: QKeyEvent) -> bool:
        """Pos1/Ende springen an den Anfang bzw. das Ende der Liste."""
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if modifiers != Qt.KeyboardModifier.NoModifier:
            return False
        if self._inline_input is not None or self._rename_input is not None:
            return False
        scrollbar = self._scroll_area.verticalScrollBar()
        if event.key() == Qt.Key.Key_Home:
            scrollbar.setValue(scrollbar.minimum())
        elif event.key() == Qt.Key.Key_End:
            scrollbar.setValue(scrollbar.maximum())
        else:
            return False
        event.accept()
        return True

    def _active_card(self) -> ProfileCard | None:
        return next((c for c in self._tabs if c.text() == self._active_profile), None)

    def _can_delete(self, name: str) -> bool:
        return ((name != "Default" or self._default_normal)
                and sum(c.text() not in self._hidden for c in self._tabs) > 1)

    def _update_action_buttons(self) -> None:
        name = self._active_profile
        self._rename_btn.setEnabled(
            self._active_card() is not None and (name != "Default" or self._default_normal))
        self._delete_btn.setEnabled(self._active_card() is not None and self._can_delete(name))

    # ── Umbenennen / Löschen ──────────────────────────────────────

    def _rename_active(self) -> None:
        card = self._active_card()
        if card is not None:
            self._start_inline_rename(card)

    def _delete_active(self) -> None:
        name = self._active_profile
        if not self._can_delete(name):
            return
        # Der Knopf liegt offen da — ein Fehlklick darf kein Profil kosten
        answer = QMessageBox.question(
            self, tr("profile.delete"), tr("profile.delete_confirm", name=name))
        if answer == QMessageBox.StandardButton.Yes:
            self.profile_delete_requested.emit(name)

    def _show_tab_context_menu(self, tab: ProfileCard, pos):
        if tab.text() == "Default" and not self._default_normal:
            if self._coupling_choices is None:
                return
            menu = QMenu(self)
            aktionen = add_coupling_actions(menu, self._coupling_target,
                                            self._coupling_choices)
            action = menu.exec(tab.mapToGlobal(pos))
            menu.deleteLater()
            if action in aktionen:
                self.default_coupling_requested.emit(aktionen[action])
            return
        if not self._can_delete(tab.text()):
            return
        menu = QMenu(self)
        delete_action = menu.addAction(tr("context.delete_profile"))
        action = menu.exec(tab.mapToGlobal(pos))
        menu.deleteLater()
        if action == delete_action:
            self.profile_delete_requested.emit(tab.text())

    def set_default_normal(self, on: bool) -> None:
        """Default lässt sich ziehen, umbenennen und löschen."""
        self._default_normal = on
        self._update_action_buttons()

    def set_default_coupling(self, target: str, choices: list[str] | None) -> None:
        """Kopplung von Default zeigen; *choices* None = Koppeln nicht möglich."""
        self._coupling_target = target if choices is not None else ""
        self._coupling_choices = choices
        self._show_coupling()

    def coupling_text(self) -> str:
        card = next((c for c in self._tabs if c.text() == "Default"), None)
        return card.coupling_text() if card is not None else ""

    def _show_coupling(self) -> None:
        for card in self._tabs:
            if card.text() != "Default":
                continue
            ziel = self._coupling_target
            card.set_coupling(coupling_label(ziel, card),
                              tr("profile.coupled_tooltip", name=ziel) if ziel else "")
            # Koppeln geht nur bei getrennten Profilen
            card.hide_badge(self._coupling_choices is not None)

    # ── Haupt-Profil ──────────────────────────────────────────────

    def set_hidden_profiles(self, names: set[str]) -> None:
        """Diese Profile bekommen keine Karte (sie haben einen eigenen Knopf)."""
        if set(names) == self._hidden:
            return
        self._hidden = set(names)
        for card in self._tabs:
            card.setVisible(card.text() not in self._hidden)

    def _update_main_toggle(self) -> None:
        knopf = self.main_toggle
        knopf.blockSignals(True)
        knopf.setChecked(self._main_hidden)
        knopf.blockSignals(False)
        knopf.setText("▸" if self._main_hidden else "▾")
        knopf.setToolTip(tr("main_profile.show_card") if self._main_hidden
                         else tr("main_profile.hide_card"))

    def _on_main_toggle(self, versteckt: bool) -> None:
        self._main_hidden = versteckt
        QSettings().setValue("profiles/main_hidden", versteckt)
        self._update_main_toggle()
        self._main_card.setVisible(self._main_available and not versteckt)

    def set_main_available(self, an: bool) -> None:
        self._main_available = an
        self._main_card.setVisible(an and not self._main_hidden)
        self.main_toggle.setVisible(an)
        for card in self._tabs:
            card.set_game(an, card.text() in self._game_profiles)
        if not an:
            self.set_main_selected(False)

    def set_game_profiles(self, profiles: list[str], count: int | None = None) -> None:
        self._game_profiles = set(profiles)
        for card in self._tabs:
            card.set_game(self._main_available, card.text() in self._game_profiles)
        if count is not None:
            self._main_card.set_count(count)

    def game_profiles(self) -> set[str]:
        return set(self._game_profiles)

    def set_main_selected(self, an: bool) -> None:
        if an == self._main_selected:
            return
        self._main_selected = an
        self._main_card.set_active(an)
        for card in self._tabs:
            card.set_active(not an and not self._body_selected
                            and card.text() == self._active_profile)

    def set_body_selected(self, an: bool) -> None:
        """Eine Körper-Liste ist offen: keine Karte ist gewählt."""
        if an == self._body_selected:
            return
        self._body_selected = an
        for card in self._tabs:
            card.set_active(not an and not self._main_selected
                            and card.text() == self._active_profile)

    def main_selected(self) -> bool:
        return self._main_selected

    def _on_main_clicked(self) -> None:
        if not self._main_selected:
            self.main_view_requested.emit()

    def apply_theme_metrics(self) -> None:
        """Optik kommt vollständig aus dem QSS — nur neu polieren."""
        for card in [self._main_card, *self._tabs]:
            card.style().unpolish(card)
            card.style().polish(card)
