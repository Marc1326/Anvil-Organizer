"""Hauptfenster, gewohnter Aufbau (Anvil Dunkel / Anvil Hell).

    ┌ Profil-Reiter ───────────────────┐┌ Spiel-Seitenleiste ┐
    │ Filter │ Suche                   ││ Cover, Starten     │
    │ Panel  │ Mod-Liste               ││ Plugins · Daten ·  │
    │        │ Presets / Frameworks    ││ Spielstände · DLs  │
    └──────────────────────────────────┘└────────────────────┘
    Log

Gleiche Logik wie der Aufbau mit Kästen (layout.py) — nur die Hüllen
und die gespeicherten Größen (``splitter/state``) sind eigene.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QSplitter, QStackedWidget, QVBoxLayout, QWidget

from anvil._mainwindow.helpers import _MAIN_HANDLE_MODERN, _CenteredClearLineEdit
from anvil._mainwindow.layout import _with_shortcut
from anvil.core.translator import tr
from anvil.widgets.game_panel import PANEL_MIN_WIDTH, GamePanel
from anvil.widgets.mod_list import ModListView
from anvil.widgets.profile_bar import ProfileBar


class _ClassicLayoutMixin:
    def _build_classic_layout(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # Profil-Leiste NUR ueber der linken Seite, nicht ueber die ganze Breite
        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setObjectName("mainSplitter")
        splitter = self._splitter
        left_pane = QWidget()
        left_layout = QVBoxLayout(left_pane)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        self._profile_bar = ProfileBar(self)
        self._profile_bar.collapse_all_requested.connect(self._collapse_all_separators)
        self._profile_bar.expand_all_requested.connect(self._expand_all_separators)
        self._profile_bar.reload_requested.connect(self._on_menu_refresh)
        self._profile_bar.export_import_requested.connect(self._open_export_import)
        self._profile_bar.install_mod_requested.connect(self._on_install_mod)
        self._profile_bar.create_separator_requested.connect(self._ctx_create_separator)
        self._profile_bar.enable_all_requested.connect(lambda: self._ctx_enable_all(True))
        self._profile_bar.disable_all_requested.connect(lambda: self._ctx_enable_all(False))
        self._profile_bar.profile_create_confirmed.connect(self._on_profile_created)
        self._profile_bar.profile_create_rejected.connect(
            self._on_profile_create_rejected
        )
        self._profile_bar.profile_renamed.connect(self._on_profile_renamed)
        self._profile_bar.profile_changed.connect(self._on_profile_changed)
        self._profile_bar.profile_changed.connect(self._body_choice_on_profile)
        self._profile_bar.profile_delete_requested.connect(self._on_profile_deleted)
        self._profile_bar.profiles_reordered.connect(self._on_profiles_reordered)
        self._profile_bar.default_coupling_requested.connect(self._on_coupling_requested)
        self._profile_bar.main_view_requested.connect(self._on_main_view_requested)
        self._profile_bar.game_profile_toggled.connect(self._on_game_profile_toggled)
        zeile = QHBoxLayout()
        zeile.setContentsMargins(0, 0, 0, 0)
        zeile.setSpacing(0)
        zeile.addWidget(self._pg_build_row(compact=True))
        zeile.addWidget(self._profile_bar, 1)
        left_layout.addLayout(zeile)

        # ── Mod-Suche ──
        self._mod_search = _CenteredClearLineEdit()
        self._mod_search.setPlaceholderText(tr("filter.search_placeholder"))
        self._mod_search.setClearButtonEnabled(True)
        self._mod_search.textChanged.connect(self._on_filter_changed)

        self._mod_list_view = ModListView()
        self._mod_list_view._tree.doubleClicked.connect(self._on_mod_double_click)
        self._mod_list_view.context_menu_requested.connect(self._on_mod_context_menu)

        # Stacked widget: standard mod list (index 0) / BG3 mod list (index 1)
        self._mod_list_stack = QStackedWidget()
        self._mod_list_stack.addWidget(self._mod_list_view)

        # Wrapper: Suche + ModList (nur über Mod-Liste, nicht über FilterPanel)
        mod_list_wrapper = QWidget()
        mod_list_layout = QVBoxLayout(mod_list_wrapper)
        mod_list_layout.setContentsMargins(0, 0, 0, 0)
        mod_list_layout.setSpacing(4)
        self._mod_search.setToolTip(_with_shortcut(tr("search.tooltip"), "Ctrl+K"))
        search_row = QHBoxLayout()
        search_row.setSpacing(6)
        search_row.addWidget(self._search_setup(), 1)
        mod_list_layout.addLayout(search_row)
        self._search_row = search_row
        mod_list_layout.addWidget(self._mod_list_stack)
        # Unter dem Stapel, also ausserhalb der Bereiche fuer Presets und
        # Frameworks -- deren Leisten zu ziehen darf die Zeile nicht zerquetschen.
        mod_list_layout.addWidget(self._build_order_hint())

        # ── FilterPanel + ModList ────────────────────────────────────
        self._build_filter_panel()
        self._filter_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._filter_splitter.addWidget(self._filter_panel)
        self._filter_splitter.addWidget(mod_list_wrapper)
        self._filter_splitter.setStretchFactor(0, 0)
        self._filter_splitter.setStretchFactor(1, 1)
        self._filter_splitter.setSizes([220, 560])
        self._filter_splitter.setChildrenCollapsible(False)
        self._filter_panel.set_splitter(self._filter_splitter)

        left_layout.addWidget(self._filter_splitter)

        splitter.addWidget(left_pane)
        self._game_panel = GamePanel()
        splitter.addWidget(self._game_panel)
        splitter.setSizes([780, 420])
        main_layout.addWidget(splitter)

        self._build_lock_overlay(central)
        self._build_log(main_layout, gap=0)

    # ── Größen ───────────────────────────────────────────────────────

    def _apply_classic_splitter_locks(self) -> None:
        """Seitenleiste ziehbar ab PANEL_MIN_WIDTH, nichts klappt weg."""
        ms = self._splitter
        ms.setHandleWidth(_MAIN_HANDLE_MODERN)
        for i in range(ms.count()):
            h = ms.handle(i)
            if i > 0 and h is not None:
                h.setEnabled(True)
            ms.setCollapsible(i, False)
        # Beim Vergroessern waechst nur die Mod-Liste
        ms.setStretchFactor(0, 1)
        ms.setStretchFactor(1, 0)
        # Kein Abstand zwischen Splittern und Log-Leiste —
        # die 1-px-Linien enden direkt an der Leiste (wie in der Vorlage)
        self.centralWidget().layout().setSpacing(0)

    def _clamp_classic_side_panel(self) -> None:
        """Seitenleiste nur nach unten klemmen (alter Stand).

        Die Konstante, nicht minimumWidth(): beim Live-Wechsel laeuft das
        hier vor GamePanel.apply_theme_metrics().
        """
        ms = self._splitter
        sizes = ms.sizes()
        if len(sizes) == 2 and sizes[1] < PANEL_MIN_WIDTH:
            total = sum(sizes)
            if total > PANEL_MIN_WIDTH:
                ms.setSizes([total - PANEL_MIN_WIDTH, PANEL_MIN_WIDTH])

    def _classic_first_start_sizes(self) -> None:
        """Erststart: Seitenleiste in Mindestbreite statt 420."""
        total = sum(self._splitter.sizes())
        if total > PANEL_MIN_WIDTH:
            self._splitter.setSizes([total - PANEL_MIN_WIDTH, PANEL_MIN_WIDTH])

    def _restore_classic_icon_size(self, s) -> None:
        # Icon size (default: 1 = medium = 32x32)
        size_idx = int(s.value("view/toolbar_icon_size", 1))
        if 0 <= size_idx < len(self._ICON_SIZES):
            self._toolbar.setIconSize(self._ICON_SIZES[size_idx])
        else:
            self._toolbar.setIconSize(self._ICON_SIZES[1])

    def _restore_classic_bars(self, s) -> None:
        """Menüleiste und Hauptleiste ein-/ausgeblendet wie gespeichert."""
        if s.value("view/menubar_visible") is not None:
            self.menuBar().setVisible(s.value("view/menubar_visible", True, type=bool))
        if s.value("view/toolbar_visible") is not None:
            self._toolbar.setVisible(s.value("view/toolbar_visible", True, type=bool))

    def _classic_safety_net(self) -> None:
        # Safety net: if both menubar AND toolbar are hidden, force menubar visible
        if not self.menuBar().isVisible() and not self._toolbar.isVisible():
            self.menuBar().setVisible(True)
            if hasattr(self, "_act_menubar"):
                self._act_menubar.setChecked(True)

    def _save_classic_bars(self, s) -> None:
        menubar_vis = self.menuBar().isVisible()
        toolbar_vis = self._toolbar.isVisible()
        # Safety net: never persist both-hidden state (dead end)
        if not menubar_vis and not toolbar_vis:
            menubar_vis = True
        s.setValue("view/menubar_visible", menubar_vis)
        s.setValue("view/toolbar_visible", toolbar_vis)

    def _save_classic_icon_size(self, s) -> None:
        # Icon size → index (0=small, 1=medium, 2=large)
        cur_size = self._toolbar.iconSize()
        size_idx = 1  # default medium
        for i, sz in enumerate(self._ICON_SIZES):
            if cur_size == sz:
                size_idx = i
                break
        s.setValue("view/toolbar_icon_size", size_idx)

    def _classic_alt_toggles_menubar(self, obj, event) -> bool:
        """Alt-key toggles menubar (robust recovery, works even when hidden)."""
        from PySide6.QtCore import QEvent
        if (obj is self
                and event.type() == QEvent.Type.KeyRelease
                and event.key() == Qt.Key.Key_Alt
                and not event.isAutoRepeat()
                and not event.modifiers() & ~Qt.KeyboardModifier.AltModifier):
            s = self._settings()
            if s.value("Interface/show_menubar_on_alt", True, type=bool):
                mb = self.menuBar()
                mb.setVisible(not mb.isVisible())
                if hasattr(self, "_act_menubar"):
                    self._act_menubar.setChecked(mb.isVisible())
                return True
        return False
