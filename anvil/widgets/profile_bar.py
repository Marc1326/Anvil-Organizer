"""Profil-Leiste: Segmented Tabs mit Horizontal Scroll, Action-Buttons, Aktiv-Badge."""

import os

from PySide6.QtGui import QIcon, QAction, QPainter, QColor, QPixmap, QPen, QKeyEvent
from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QPushButton,
    QMenu,
    QScrollArea,
    QFrame,
    QButtonGroup,
    QLineEdit,
)
from PySide6.QtCore import QSize, Signal, Qt, QTimer, QPoint

from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.widgets._profile_bar.styles import (  # noqa: F401
    _add_button_style,
    _button_style,
    ICON_DIR,
    _inline_input_style,
    INLINE_INPUT_WIDTH,
    _tab_container_style,
    _tab_style_default_selected,
    _tab_style_normal,
    _tab_style_selected,
)
from anvil.widgets._profile_bar.widgets import FadeEdge, _FocusOutLineEdit  # noqa: F401
from anvil.widgets._profile_bar.inline_edit import _InlineEditMixin
from anvil.widgets._profile_bar.drag import _DragMixin
from anvil.widgets.coupling_menu import add_coupling_actions, coupling_label


class _ProfileTab(QPushButton):
    """Reiter eines Profils. text() liefert den echten Namen, angezeigt wird
    „&“ verdoppelt – sonst wird es zum Tastenkürzel (Unterstrich)."""

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self._game = False
        self.setText(name)

    def setText(self, name: str) -> None:  # noqa: N802
        self._name = name
        marke = "● " if self._game else ""
        super().setText(marke + name.replace("&", "&&"))

    def set_game(self, an: bool) -> None:
        """Punkt vor dem Namen: das Profil geht ins Spiel (Haupt-Profil)."""
        if an != self._game:
            self._game = an
            self.setText(self._name)

    def text(self) -> str:
        return self._name


class ProfileBar(_InlineEditMixin, _DragMixin, QWidget):
    # Existing signals
    collapse_all_requested = Signal()
    expand_all_requested = Signal()
    reload_requested = Signal()
    export_import_requested = Signal()
    install_mod_requested = Signal()
    create_separator_requested = Signal()
    enable_all_requested = Signal()
    disable_all_requested = Signal()

    # New signals for tabs
    profile_changed = Signal(str)
    profile_create_confirmed = Signal(str)  # Emits profile name
    profile_create_rejected = Signal(str, str)  # Übersetzungsschlüssel, Name
    profile_renamed = Signal(str, str)  # (old_name, new_name)
    profile_delete_requested = Signal(str)  # Profilname
    profiles_reordered = Signal(list)  # Neue Reihenfolge
    default_coupling_requested = Signal(str)  # Profilname, leer = lösen
    main_view_requested = Signal()             # Haupt-Profil ansehen
    game_profile_toggled = Signal(str, bool)   # Profil, im Spiel an/aus

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("profileBar")
        self.setFixedHeight(44)

        self._tabs: list[QPushButton] = []
        self._active_profile: str = ""
        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)
        self._inline_input: QLineEdit | None = None
        self._scroll_before_input = 0
        self._inline_confirmed = False
        self._rename_input: QLineEdit | None = None
        self._rename_tab: QPushButton | None = None
        self._rename_confirmed = False
        self._hidden: set[str] = set()
        self._default_normal = False    # Default wie jedes andere Profil behandeln
        self._main_available = False
        self._main_selected = False
        self._game_profiles: set[str] = set()

        # Double-click handling: delay single click to detect double-click
        self._pending_click_profile: str | None = None
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(200)  # ms to wait for double-click
        self._click_timer.timeout.connect(self._on_click_timer_timeout)

        # Drag & Drop state
        self._drag_active = False
        self._drag_tab: QPushButton | None = None
        self._drag_start_pos: QPoint | None = None
        self._drag_start_index = -1
        self._drag_timer = QTimer(self)
        self._drag_timer.setSingleShot(True)
        self._drag_timer.setInterval(200)
        self._drag_timer.timeout.connect(self._on_drag_timer_timeout)
        self._drag_ready = False  # Timer abgelaufen, bereit zum Drag

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(6)

        # Vorlage: graues "Profil"-Label vor der Pill-Gruppe
        bar_label = QLabel(tr("profile.bar_label"))
        bar_label.setObjectName("profileBarLabel")
        layout.addWidget(bar_label)

        # ── Tab Container ─────────────────────────────────────────────
        self._tab_container = QFrame()
        self._tab_container.setStyleSheet(_tab_container_style())
        self._tab_container.setFixedHeight(36)

        container_layout = QHBoxLayout(self._tab_container)
        container_layout.setContentsMargins(3, 3, 3, 3)
        container_layout.setSpacing(0)

        # Scroll area for tabs
        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_area.setStyleSheet("background: transparent;")
        self._scroll_area.viewport().setAutoFillBackground(False)

        # Inner widget for tabs
        self._tabs_widget = QWidget()
        self._tabs_widget.setStyleSheet("background: transparent;")
        self._tabs_layout = QHBoxLayout(self._tabs_widget)
        self._tabs_layout.setContentsMargins(0, 0, 0, 0)
        self._tabs_layout.setSpacing(4)
        self._tabs_layout.addStretch()
        self._coupling_target = ""
        self._coupling_choices: list[str] | None = None   # None = kein Koppeln
        self._coupling_lbl = QLabel("", self._tabs_widget)
        self._coupling_lbl.setObjectName("profileCoupling")
        self._coupling_lbl.setVisible(False)

        self._scroll_area.setWidget(self._tabs_widget)
        self._tabs_widget.installEventFilter(self)
        self._tab_container.installEventFilter(self)
        self._scroll_area.viewport().installEventFilter(self)
        container_layout.addWidget(self._scroll_area)

        # Fade edges
        self._fade_left = FadeEdge(self._tab_container, "left")
        self._fade_right = FadeEdge(self._tab_container, "right")
        self._fade_left.hide()
        self._fade_right.hide()

        layout.addWidget(self._tab_container, 1)
        # Gruppe wächst bis zur Inhaltsbreite (max), Rest nimmt der Stretch
        layout.addStretch(1)

        # ── Add Profile Button ────────────────────────────────────────
        self._btn_add = QPushButton()
        self._btn_add.setObjectName("profileAddButton")
        self._btn_add.setFixedSize(30, 30)
        self._btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        # Gezeichnetes Plus (Font-Zeichen wirkt wie ein dünnes Kreuz)
        pix = QPixmap(18, 18)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(theme_color("txt3", "#888888")), 2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(9, 5, 9, 13)
        painter.drawLine(5, 9, 13, 9)
        painter.end()
        self._btn_add.setIcon(QIcon(pix))
        self._btn_add.setIconSize(QSize(18, 18))
        self._btn_add.setStyleSheet(_add_button_style())
        self._btn_add.setToolTip(tr("tooltip.new_profile"))
        self._btn_add.clicked.connect(self._start_inline_create)

        # ── Action Buttons ────────────────────────────────────────────
        def _set_icon(btn, filename):
            path = os.path.join(ICON_DIR, filename)
            if os.path.exists(path):
                btn.setIcon(QIcon(path))
                btn.setIconSize(QSize(20, 20))

        menu1 = QMenu(self)
        menu1.addAction(QAction(tr("context.install_mod"), self, triggered=lambda checked: self.install_mod_requested.emit()))
        menu1.addAction(QAction(tr("context.create_separator"), self, triggered=lambda checked: self.create_separator_requested.emit()))
        menu1.addSeparator()
        menu1.addAction(QAction(tr("context.collapse_all"), self, triggered=lambda checked: self.collapse_all_requested.emit()))
        menu1.addAction(QAction(tr("context.expand_all"), self, triggered=lambda checked: self.expand_all_requested.emit()))
        menu1.addSeparator()
        menu1.addAction(QAction(tr("context.enable_all"), self, triggered=lambda checked: self.enable_all_requested.emit()))
        menu1.addAction(QAction(tr("context.disable_all"), self, triggered=lambda checked: self.disable_all_requested.emit()))
        menu1.addSeparator()
        menu1.addAction(QAction(tr("context.reload"), self, triggered=lambda checked: self.reload_requested.emit()))
        menu1.addSeparator()
        menu1.addAction(QAction(tr("export_import.menu_entry"), self, triggered=lambda checked: self.export_import_requested.emit()))

        btn_menu = QToolButton(self)
        _set_icon(btn_menu, "dots.png")
        btn_menu.setToolTip(tr("tooltip.menu"))
        btn_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        btn_menu.setMenu(menu1)
        btn_menu.setFixedSize(48, 32)

        # Ordner, Sicherung und Wiederherstellen stecken in der Werkzeug-Zeile
        # — hier bleibt nur das Menü, ganz rechts außen.
        self._action_btns = [btn_menu]
        for btn in self._action_btns:
            btn.setStyleSheet(_button_style())
            layout.addWidget(btn)

        # ── Active Badge ──────────────────────────────────────────────
        self._active = QLabel("<b>0</b>")
        self._active.setObjectName("activeCount")

        # Connect scroll for fade updates
        self._scroll_area.horizontalScrollBar().valueChanged.connect(self._update_fade_visibility)

        # Application-wide click detection: close inline input on click anywhere
        from PySide6.QtWidgets import QApplication
        QApplication.instance().installEventFilter(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_fade_edges()
        self._update_fade_visibility()
        field = self._inline_input or self._rename_input
        if field is not None:
            self._reveal_input(field)

    def _is_own_scroll_target(self, obj) -> bool:
        """Whether *obj* is the scrollable tab strip or the "+" next to it.

        The event filter also runs application-wide, so this has to stay
        strict — otherwise any wheel event anywhere would scroll the bar.
        """
        return (
            obj is self._tabs_widget
            or obj is self._tab_container
            or obj is self._scroll_area
            or obj is self._scroll_area.viewport()
            or obj is self._btn_add
            or obj in self._tabs
        )

    def _handle_scroll_key(self, event: QKeyEvent) -> bool:
        """Pos1/Ende springen an den Anfang bzw. das Ende der Leiste."""
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if modifiers != Qt.KeyboardModifier.NoModifier:
            return False
        if self._inline_input is not None or self._rename_input is not None:
            return False

        scrollbar = self._scroll_area.horizontalScrollBar()
        if event.key() == Qt.Key.Key_Home:
            scrollbar.setValue(scrollbar.minimum())
        elif event.key() == Qt.Key.Key_End:
            scrollbar.setValue(scrollbar.maximum())
        else:
            return False
        event.accept()
        return True

    def wheelEvent(self, event):
        """Handle mouse wheel for horizontal scrolling."""
        scrollbar = self._scroll_area.horizontalScrollBar()
        # Touchpads and tilt wheels report on x, regular wheels on y.
        delta = event.angleDelta().y() or event.angleDelta().x()
        scrollbar.setValue(scrollbar.value() - delta)
        event.accept()

    def _position_fade_edges(self):
        """Position fade edges at container edges."""
        h = self._tab_container.height() - 6
        self._fade_left.setFixedHeight(h)
        self._fade_right.setFixedHeight(h)
        self._fade_left.move(3, 3)
        self._fade_right.move(self._tab_container.width() - 35, 3)

    def _update_fade_visibility(self):
        """Show/hide fade edges based on scroll position."""
        scrollbar = self._scroll_area.horizontalScrollBar()
        at_start = scrollbar.value() <= scrollbar.minimum()
        at_end = scrollbar.value() >= scrollbar.maximum()

        self._fade_left.setVisible(not at_start and scrollbar.maximum() > 0)
        self._fade_right.setVisible(not at_end and scrollbar.maximum() > 0)

    def set_profiles(self, profiles: list[str], active: str = ""):
        """Set available profiles and optionally select one."""
        # Vor den Tabs aufräumen: ein Feld ohne Layout-Platz legt den
        # "+"-Knopf lahm, und tab.show() träfe sonst ein totes Objekt.
        for field in (self._inline_input, self._rename_input):
            if field is not None:
                field.setParent(None)
                field.deleteLater()
        self._inline_input = None
        self._rename_input = None
        self._rename_tab = None

        # Clear existing tabs
        for tab in self._tabs:
            self._button_group.removeButton(tab)
            tab.deleteLater()
        self._tabs.clear()

        # Remove stretch
        while self._tabs_layout.count():
            item = self._tabs_layout.takeAt(0)
            if item.widget():
                pass  # Already deleted above

        # Create new tabs
        for profile in profiles:
            tab = _ProfileTab(profile)
            tab.set_game(self._main_available and profile in self._game_profiles)
            tab.setObjectName("profileTab")
            tab.setCheckable(True)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            tab.setStyleSheet(_tab_style_normal())
            # aktueller Name: nach dem Umbenennen nicht mehr der von früher
            tab.clicked.connect(lambda checked, t=tab: self._on_tab_clicked(t.text()))
            tab.mouseDoubleClickEvent = lambda event, t=tab: self._start_inline_rename(t)
            tab.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            tab.customContextMenuRequested.connect(
                lambda pos, t=tab: self._show_tab_context_menu(t, pos)
            )
            tab.installEventFilter(self)  # Für Drag & Drop
            self._button_group.addButton(tab)
            self._tabs_layout.addWidget(tab)
            self._tabs.append(tab)
            if profile in self._hidden:
                tab.hide()      # erst nach dem Einsetzen, sonst wird er kurz ein eigenes Fenster

        self._tabs_layout.addWidget(self._btn_add)
        self._tabs_layout.addStretch()
        self._show_coupling()

        # Select active profile AFTER layout is computed
        def _delayed_select():
            if active and (active in profiles or active == "Default"):   # Default kann versteckt sein
                self._select_profile(active, animate=False, keep_main=True)
            elif profiles:
                self._select_profile(profiles[0], animate=False, keep_main=True)
            self._update_fade_visibility()
            self._update_container_width()

        QTimer.singleShot(100, _delayed_select)

    def _on_tab_clicked(self, profile_name: str):
        """Handle tab click - delayed to allow double-click detection."""
        if profile_name != self._active_profile or self._main_selected:
            # Delay profile switch to detect double-click for rename
            self._pending_click_profile = profile_name
            self._click_timer.start()

    def _on_click_timer_timeout(self):
        """Timer expired - no double-click detected, perform profile switch."""
        if self._pending_click_profile:
            profile_name = self._pending_click_profile
            self._pending_click_profile = None
            self._select_profile(profile_name, animate=True)
            self.profile_changed.emit(profile_name)

    def _show_tab_context_menu(self, tab: QPushButton, pos):
        """Show context menu for profile tab."""
        if self._main_available:
            self._show_main_menu(tab, pos)
            return
        if tab.text() == "Default" and not self._default_normal:
            # Nicht löschbar -- aber koppelbar, wenn die Profile getrennt sind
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
            return  # Letztes Profil nicht löschbar
        menu = QMenu(self)
        delete_action = menu.addAction(tr("context.delete_profile"))
        action = menu.exec(tab.mapToGlobal(pos))
        if action == delete_action:
            self.profile_delete_requested.emit(tab.text())

    def _show_main_menu(self, tab: QPushButton, pos) -> None:
        """Haupt-Profil: „Im Spiel“ und Ansehen – im Aufbau mit Kästen sitzt das auf den Karten."""
        name = tab.text()
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        im_spiel = menu.addAction(tr("main_profile.in_game"))
        im_spiel.setCheckable(True)
        im_spiel.setChecked(name in self._game_profiles)
        im_spiel.setToolTip(tr("main_profile.in_game_tooltip"))
        ansehen = menu.addAction(tr("main_profile.view"))
        loeschen = None
        if self._can_delete(name):
            menu.addSeparator()
            loeschen = menu.addAction(tr("context.delete_profile"))
        action = menu.exec(tab.mapToGlobal(pos))
        menu.deleteLater()
        if action == im_spiel:
            self.game_profile_toggled.emit(name, im_spiel.isChecked())
        elif action == ansehen:
            self.main_view_requested.emit()
        elif loeschen is not None and action == loeschen:
            self.profile_delete_requested.emit(name)

    def set_hidden_profiles(self, names: set[str]) -> None:
        """Diese Profile bekommen keinen Reiter (z. B. der Kleiderschrank)."""
        self._hidden = set(names)
        for tab in self._tabs:
            if tab is self._rename_tab:
                continue        # steckt gerade hinter dem Eingabefeld
            tab.setVisible(tab.text() not in self._hidden)
        self._update_container_width()

    def set_main_available(self, an: bool) -> None:
        self._main_available = an
        if not an:
            self.set_main_selected(False)
        self._mark_game_tabs()

    def set_game_profiles(self, profiles: list[str], count: int | None = None) -> None:
        self._game_profiles = set(profiles)
        self._mark_game_tabs()

    def _mark_game_tabs(self) -> None:
        for tab in self._tabs:
            tab.set_game(self._main_available and tab.text() in self._game_profiles)
        self._update_container_width()

    def game_profiles(self) -> set[str]:
        return set(self._game_profiles)

    def set_main_selected(self, an: bool) -> None:
        """Haupt-Profil wird gezeigt: kein Reiter ist gewählt."""
        if an == self._main_selected:
            return
        self._main_selected = an
        if not an:
            self._button_group.setExclusive(True)
            if self._active_profile:
                self._select_profile(self._active_profile, animate=False)
            return
        # Eine exklusive Gruppe lässt den gewählten Reiter nicht los
        self._button_group.setExclusive(False)
        for tab in self._tabs:
            tab.setChecked(False)
            tab.setStyleSheet(_tab_style_normal())

    def main_selected(self) -> bool:
        return self._main_selected

    def _can_delete(self, name: str) -> bool:
        return ((name != "Default" or self._default_normal)
                and sum(t.text() not in self._hidden for t in self._tabs) > 1)

    def set_default_normal(self, on: bool) -> None:
        """Default lässt sich ziehen, umbenennen und löschen."""
        self._default_normal = on

    def set_default_coupling(self, target: str, choices: list[str] | None) -> None:
        """Kopplung von Default zeigen; *choices* None = Koppeln nicht möglich."""
        self._coupling_target = target if choices is not None else ""
        self._coupling_choices = choices
        self._show_coupling()

    def _show_coupling(self) -> None:
        """„→ Profil“ direkt hinter den Default-Reiter setzen."""
        lbl = self._coupling_lbl
        idx = self._tabs_layout.indexOf(lbl)
        if idx >= 0:
            self._tabs_layout.takeAt(idx)
        default = next((t for t in self._tabs if t.text() == "Default"), None)
        ziel = self._coupling_target
        if default is None or not ziel:
            lbl.setVisible(False)
            for tab in self._tabs:
                tab.setToolTip("")
            self._update_container_width()
            self._update_fade_visibility()
            return
        lbl.setText(coupling_label(ziel, lbl))
        tip = tr("profile.coupled_tooltip", name=ziel)
        lbl.setToolTip(tip)
        default.setToolTip(tip)
        self._tabs_layout.insertWidget(self._tabs_layout.indexOf(default) + 1, lbl)
        lbl.setVisible(True)
        # Sonst schneidet die Leiste hinten den „+“-Knopf ab
        self._update_container_width()
        self._update_fade_visibility()

    def coupling_text(self) -> str:
        return self._coupling_lbl.text() if self._coupling_lbl.isVisibleTo(self) else ""

    def _select_profile(self, profile_name: str, animate: bool = True, keep_main: bool = False):
        """Select a profile tab. *keep_main*: zeigt die Liste gerade das
        Haupt-Profil, bleibt kein Reiter gewählt (nur das Profil wird gemerkt)."""
        self._active_profile = profile_name
        if self._main_selected and keep_main:
            for tab in self._tabs:
                tab.setChecked(False)
                tab.setStyleSheet(_tab_style_normal())
            return
        if self._main_selected:
            self._main_selected = False
            self._button_group.setExclusive(True)

        for tab in self._tabs:
            if tab.text() == profile_name:
                tab.setChecked(True)
                # Default-Profil bekommt dunkleres Teal
                if profile_name == "Default":
                    tab.setStyleSheet(_tab_style_default_selected())
                else:
                    tab.setStyleSheet(_tab_style_selected())
                self._scroll_to_tab(tab)
            else:
                tab.setChecked(False)
                tab.setStyleSheet(_tab_style_normal())

    def apply_theme_metrics(self) -> None:
        """Farben an das aktive Theme anpassen (Live-Theme-Wechsel)."""
        self._tab_container.setStyleSheet(_tab_container_style())
        self._btn_add.setStyleSheet(_add_button_style())
        for btn in self._action_btns:
            btn.setStyleSheet(_button_style())
        for tab in self._tabs:
            if tab.text() == self._active_profile and not self._main_selected:
                tab.setStyleSheet(
                    _tab_style_default_selected() if tab.text() == "Default"
                    else _tab_style_selected())
            else:
                tab.setStyleSheet(_tab_style_normal())
        self._fade_left.update()
        self._fade_right.update()

    def _scroll_to_tab(self, tab: QPushButton):
        """Ensure tab is visible in scroll area."""
        if self._inline_input is not None or self._rename_input is not None:
            return  # ein offenes Feld gehört ins Bild, nicht der Tab
        self._scroll_area.ensureWidgetVisible(tab, 50, 0)

    def update_active_count(self, active: int, total: int | None = None) -> None:
        """Update the active mod counter badge."""
        if total is not None:
            self._active.setText(f"<b>{active} / {total}</b>")
        else:
            self._active.setText(f"<b>{active}</b>")

    def current_profile(self) -> str:
        """Return the currently selected profile name."""
        return self._active_profile

    def _update_container_width(self) -> None:
        """Vorlage: Pill-Gruppe nur so breit wie ihr Inhalt."""
        self._tabs_widget.adjustSize()
        w = self._tabs_widget.sizeHint().width() + 8  # Container-Padding
        self._tab_container.setMaximumWidth(max(60, w))

        # Mit der Breite wandert das Sichtfenster.
        field = self._inline_input or self._rename_input
        if field is not None:
            self._reveal_input(field)
