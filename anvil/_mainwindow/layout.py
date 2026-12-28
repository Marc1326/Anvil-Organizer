"""Hauptfenster: Aufbau mit Kästen (Entwurf A, Designs Anvil Cyberpunk und Cyber-Red).

    ┌ Downloads · Spielstände · Daten · Plugins ┐┌ Frameworks ┐
    ├ Profile ┐┌Filter┐┌ Mods ────────────────────┐┌ Mod-Details ┐
    │ Einst.  ││      ││                          ││             │
    │ STARTEN ││      ││ Presets                  ││             │
    └─────────┘└──────┘└──────────────────────────┘└─────────────┘
    Log

Das GamePanel bleibt das Steuerobjekt für Spiel, Downloads und Start;
seine Reiter und der Start-Knopf ziehen nur in die neuen Kästen um.
Der gewohnte Aufbau (Anvil Dunkel/Hell) steht in layout_classic.py.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from anvil._mainwindow.helpers import (
    LAYOUT_GAP,
    PROFILE_MIN_WIDTH,
    TOP_DEFAULT_HEIGHT,
    _CenteredClearLineEdit,
    _main,
)
from anvil.core.translator import tr
from anvil.models.mod_list_model import ROLE_IS_SEPARATOR
from anvil.widgets.collapsible_bar import CollapsibleSectionBar
from anvil.widgets.filter_panel import FilterPanel
from anvil.widgets.filter_strip import FilterStrip
from anvil.widgets.game_panel import GamePanel
from anvil.widgets.glass_lock import GlassLock
from anvil.widgets.log_panel import LogPanel
from anvil.widgets.mod_details_panel import ModDetailsPanel
from anvil.widgets.mod_list import ModListView
from anvil.widgets.panel_box import PanelBox
from anvil.widgets.profile_cards import ProfileCards


def _with_shortcut(text: str, seq: str) -> str:
    """Tooltip mit Kürzel in der Schreibweise des Systems (Strg+M)."""
    native = QKeySequence(seq).toString(QKeySequence.SequenceFormat.NativeText)
    return f"{text}  ({native})"


class _LayoutMixin:
    def _build_layout(self) -> None:
        central = QWidget()
        central.setObjectName("layoutRoot")
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(LAYOUT_GAP, LAYOUT_GAP, LAYOUT_GAP, 0)
        main_layout.setSpacing(0)

        # Steuerobjekt bleibt unsichtbar im Fenster: Dialoge finden darüber
        # das Hauptfenster, die Teile wandern in die Kästen
        self._game_panel = GamePanel(central, classic=False)
        self._game_panel.hide()

        self._build_profiles_box()
        mods_box = self._build_mods_box()
        self._build_filter()
        self._filter_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._filter_splitter.addWidget(self._filter_panel)
        self._filter_splitter.addWidget(mods_box)
        self._filter_splitter.setStretchFactor(0, 0)
        self._filter_splitter.setStretchFactor(1, 1)
        self._filter_splitter.setSizes([220, 560])
        self._filter_splitter.setChildrenCollapsible(False)
        self._filter_panel.set_splitter(self._filter_splitter)

        mid = QWidget()
        mid_layout = QHBoxLayout(mid)
        mid_layout.setContentsMargins(0, 0, 0, 0)
        mid_layout.setSpacing(LAYOUT_GAP)
        mid_layout.addWidget(self._filter_strip)
        mid_layout.addWidget(self._filter_splitter, 1)

        self._details_panel = ModDetailsPanel()

        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setObjectName("mainSplitter")
        self._splitter.addWidget(self._profile_box)
        self._splitter.addWidget(mid)
        self._splitter.addWidget(self._details_panel)
        self._splitter.setSizes([260, 760, 360])

        self._build_top_boxes()

        self._v_splitter = QSplitter(Qt.Orientation.Vertical)
        self._v_splitter.setObjectName("layoutVSplitter")
        self._v_splitter.addWidget(self._top_splitter)
        self._v_splitter.addWidget(self._splitter)
        self._v_splitter.setSizes([TOP_DEFAULT_HEIGHT, 600])
        main_layout.addWidget(self._v_splitter, 1)

        self._build_lock_overlay(central)
        self._build_log(main_layout)

    # ── Oben: Reiter-Kasten + Frameworks ─────────────────────────────

    def _build_top_boxes(self) -> None:
        gp = self._game_panel
        self._tabs_box = PanelBox(name="gameTabs", margins=6)
        self._tabs_box.body.addWidget(gp._tabs)
        # Links ausgerichtet wie im Entwurf (QSS #gameTabs)
        gp._tabs.setObjectName("gameTabs")

        self._fw_box = PanelBox(tr("mods_box.frameworks"), name="frameworks")
        fw_container = self._mod_list_view.detach_frameworks()
        self._mod_list_view._fw_tree.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._fw_box.body.addWidget(fw_container, 1)
        self._fw_box.setVisible(False)
        self._mod_list_view.frameworks_changed.connect(self._on_frameworks_changed)

        self._top_splitter = QSplitter(Qt.Orientation.Horizontal)
        self._top_splitter.setObjectName("layoutTopSplitter")
        self._top_splitter.addWidget(self._tabs_box)
        self._top_splitter.addWidget(self._fw_box)
        self._top_splitter.setSizes([800, 560])

    def _on_frameworks_changed(self, count: int, status: str) -> None:
        self._fw_box.setVisible(count > 0)
        title = f"{tr('mods_box.frameworks')} · {count}"
        if status:
            title += f" · {status}"
        self._fw_box.set_title(title)

    # ── Links: Profile, Einstellungen, Starten ───────────────────────

    def _build_profiles_box(self) -> None:
        gp = self._game_panel
        self._profile_bar = ProfileCards(self)
        bar = self._profile_bar
        bar.profile_create_confirmed.connect(self._on_profile_created)
        bar.profile_create_rejected.connect(self._on_profile_create_rejected)
        bar.profile_renamed.connect(self._on_profile_renamed)
        bar.profile_changed.connect(self._on_profile_changed)
        bar.profile_changed.connect(self._body_choice_on_profile)
        bar.profile_delete_requested.connect(self._on_profile_deleted)
        bar.profiles_reordered.connect(self._on_profiles_reordered)
        bar.default_coupling_requested.connect(self._on_coupling_requested)
        bar.main_view_requested.connect(self._on_main_view_requested)
        bar.game_profile_toggled.connect(self._on_game_profile_toggled)
        bar.set_count_provider(self._profile_mod_count)

        box = self._profile_box = PanelBox(name="profiles")
        box.setMinimumWidth(PROFILE_MIN_WIDTH)
        # Die ganze Kopfzeile ist der Aufklapp-Knopf der Profil-Gruppen
        box.body.addWidget(self._pg_build_button(tr("profile.cards_title")))
        box.body.addWidget(bar, 1)

        settings_row = QHBoxLayout()
        settings_row.setSpacing(6)
        self._side_settings_btn = QPushButton(
            tr("menu.settings").rstrip(".…"))
        self._side_settings_btn.setObjectName("sideSettingsBtn")
        self._side_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._side_settings_btn.clicked.connect(
            lambda checked=False: self._on_menu_settings())
        settings_row.addWidget(self._side_settings_btn, 1)
        gp._link_btn.setFixedSize(36, 34)
        settings_row.addWidget(gp._link_btn)
        box.body.addLayout(settings_row)

        start_row = QHBoxLayout()
        start_row.setSpacing(6)
        gp._start_btn.setFixedHeight(52)
        gp._exe_btn.setFixedSize(40, 52)
        start_row.addWidget(gp._start_btn, 1)
        start_row.addWidget(gp._exe_btn)
        box.body.addLayout(start_row)

    def _profile_mod_count(self, name: str) -> int | None:
        """Eingeschaltete Mods eines Profils laut active_mods.json."""
        import json
        paths = getattr(self, "_current_instance_paths", None)
        if paths is None:
            return None
        datei = paths.profiles / name / "active_mods.json"
        try:
            namen = json.loads(datei.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(namen, list):
            return None
        listen = _main(self, "_bl_not_counted", name, default=set())
        return sum(1 for n in namen
                   if isinstance(n, str) and n not in listen and not n.endswith(("_separator", "_subseparator")))

    # ── Filter-Leiste ────────────────────────────────────────────────

    def _build_filter_panel(self) -> None:
        self._filter_panel = FilterPanel()
        self._filter_panel.filter_changed.connect(self._on_filter_changed)
        self._filter_panel.nexus_load_requested.connect(self._on_nexus_load_requested)

    def _build_filter(self) -> None:
        self._build_filter_panel()
        self._filter_strip = FilterStrip(self._filter_panel)
        self._filter_strip.toggle_requested.connect(self._on_toggle_filter_panel)

    def _sync_filter_controls(self) -> None:
        """Filter-Leiste und Filter-Knopf an das Panel angleichen."""
        if self._classic_layout:
            return
        offen = self._filter_panel.is_open()
        self._filter_strip.sync()
        self._filter_btn.blockSignals(True)
        self._filter_btn.setChecked(offen)
        self._filter_btn.blockSignals(False)

    # ── Mitte: Mod-Liste mit Kopf ────────────────────────────────────

    def _build_mods_box(self) -> PanelBox:
        box = PanelBox(tr("mods_box.title"), name="mods")
        # Mod-Zähler (stand früher rechts in der Werkzeugleiste)
        active_prefix = QLabel(tr("label.active"))
        active_prefix.setObjectName("toolbarActiveLabel")
        active_value = QLabel("0")
        active_value.setObjectName("toolbarActiveValue")
        self._toolbar.active_label = active_value

        install_btn = QPushButton("+ " + tr("menu.install_mod").rstrip(".…"))
        install_btn.setObjectName("installModBtn")
        install_btn.setToolTip(_with_shortcut(tr("menu.install_mod"), "Ctrl+M"))
        install_btn.clicked.connect(lambda checked=False: self._on_install_mod())
        nexus_btn = QPushButton(tr("mods_box.nexus") + " ↗")
        nexus_btn.setToolTip(_with_shortcut(tr("menu.visit_nexus"), "Ctrl+N"))
        nexus_btn.clicked.connect(lambda checked=False: self._on_menu_visit_nexus())
        self._sort_btn = QPushButton(tr("mods_box.sort"))
        self._sort_btn.setToolTip(tr("label.sort_by_priority"))
        self._sort_btn.clicked.connect(lambda checked=False: self._mod_list_view.show_sort_menu(
            self._sort_btn.mapToGlobal(QPoint(0, self._sort_btn.height()))))
        more_btn = QToolButton()
        more_btn.setText("⋯")
        more_btn.setToolTip(tr("tooltip.menu"))
        more_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more_btn.setMenu(self._build_mods_more_menu(more_btn))
        self._body_buttons_build(box)
        self._mods_head_buttons = (install_btn, nexus_btn, self._sort_btn, more_btn)
        for btn in self._mods_head_buttons:
            if not btn.objectName():
                btn.setObjectName("modHeadBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            box.add_head_widget(btn)

        self._mod_search = _CenteredClearLineEdit()
        self._mod_search.setObjectName("modSearch")
        self._mod_search.setPlaceholderText(tr("filter.search_placeholder"))
        self._mod_search.setClearButtonEnabled(True)
        self._mod_search.textChanged.connect(self._on_filter_changed)
        self._filter_btn = QPushButton("▼ " + tr("mods_box.filter"))
        self._filter_btn.setObjectName("modFilterBtn")
        self._filter_btn.setCheckable(True)
        self._filter_btn.setToolTip(_with_shortcut(tr("menu.filter_panel"), "Ctrl+F"))
        self._filter_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._filter_btn.clicked.connect(self._on_toggle_filter_panel)
        self._mod_search.setToolTip(_with_shortcut(tr("search.tooltip"), "Ctrl+K"))
        search_box = self._search_setup()
        search_row = QHBoxLayout()
        search_row.setSpacing(6)
        search_row.addWidget(search_box, 1)
        search_row.addWidget(active_prefix)
        search_row.addWidget(active_value)
        search_row.addWidget(self._filter_btn)
        box.body.addLayout(search_row)
        self._search_row = search_row
        # Zeile unter der Suche, über den Spalten (Knöpfe des Kleiderschranks).
        # Nur ein Layout, kein eigenes Widget: so bleibt der Hintergrund der
        # des Kastens; ohne sichtbare Knöpfe nimmt die Zeile keinen Platz.
        self._mods_tool_row_layout = QHBoxLayout()
        self._mods_tool_row_layout.setSpacing(6)
        self._mods_tool_row_layout.addStretch(1)
        box.body.addLayout(self._mods_tool_row_layout)

        self._mod_list_view = ModListView()
        self._mod_list_view._tree.doubleClicked.connect(self._on_mod_double_click)
        self._mod_list_view.context_menu_requested.connect(self._on_mod_context_menu)
        # Stacked widget: standard mod list (index 0) / BG3 mod list (index 1)
        self._mod_list_stack = QStackedWidget()
        self._mod_list_stack.addWidget(self._mod_list_view)
        box.body.addWidget(self._mod_list_stack, 1)
        box.body.addWidget(self._build_order_hint())
        return box

    def _build_mods_more_menu(self, parent) -> QMenu:
        """Das frühere „⋯“-Menü der Profil-Leiste."""
        menu = QMenu(parent)
        menu.addAction(tr("context.install_mod"), self._on_install_mod)
        menu.addAction(tr("context.create_separator"), self._ctx_create_separator)
        # BG3 hat keine Unter-Trenner; das Menue entsteht vor dem Laden des Spiels
        sub = menu.addAction(tr("context.create_subseparator"), self._ctx_create_subseparator)
        menu.aboutToShow.connect(
            lambda: sub.setVisible(getattr(self, "_bg3_installer", None) is None))
        menu.addSeparator()
        menu.addAction(tr("context.collapse_all"), self._collapse_all_separators)
        menu.addAction(tr("context.expand_all"), self._expand_all_separators)
        menu.addSeparator()
        menu.addAction(tr("context.enable_all"), lambda: self._ctx_enable_all(True))
        menu.addAction(tr("context.disable_all"), lambda: self._ctx_enable_all(False))
        menu.addSeparator()
        menu.addAction(tr("context.reload"), self._on_menu_refresh)
        menu.addSeparator()
        menu.addAction(tr("export_import.menu_entry"), self._open_export_import)
        return menu

    def _build_order_hint(self) -> QWidget:
        # Hinweis, wenn die Reihenfolge fuer gepackte Archive nichts bewirkt.
        self._order_hint = QWidget()
        self._order_hint.setObjectName("orderScopeHint")
        hint_layout = QHBoxLayout(self._order_hint)
        hint_layout.setContentsMargins(4, 0, 4, 0)
        hint_layout.setSpacing(6)
        self._order_hint_label = QLabel()
        self._order_hint_label.setWordWrap(True)
        hint_layout.addWidget(self._order_hint_label, 1)
        self._order_hint_close = QToolButton()
        self._order_hint_close.setText("×")
        self._order_hint_close.setToolTip(tr("order_scope.hide"))
        self._order_hint_close.setAutoRaise(True)
        self._order_hint_close.clicked.connect(
            lambda checked=False: self._hide_order_hint(),
        )
        hint_layout.addWidget(self._order_hint_close, 0)
        self._order_hint.setVisible(False)
        return self._order_hint

    # ── Rechts: Mod-Details folgen der Auswahl ───────────────────────

    def _connect_details_panel(self) -> None:
        self._details_panel.set_provider(self._details_args)
        self._details_timer = QTimer(self)
        self._details_timer.setSingleShot(True)
        self._details_timer.setInterval(120)
        self._details_timer.timeout.connect(self._update_mod_details)
        self._mod_list_view._tree.selectionModel().currentChanged.connect(
            lambda *_: self._details_timer.start())
        # Neu laden, Instanzwechsel, Umbenennen: Qt leert die Auswahl ohne
        # currentChanged. Der Kasten darf dann keine alte Mod mehr zeigen —
        # sonst liest er einen Ordner, den es nicht mehr gibt.
        proxy = self._mod_list_view._proxy_model
        proxy.modelReset.connect(self._reset_mod_details)
        # Filtern und Sortieren: nur nachsehen, ob die Mod noch da ist
        proxy.layoutChanged.connect(lambda *_: self._details_timer.start())
        proxy.rowsRemoved.connect(lambda *_: self._details_timer.start())
        self._mod_list_view.view_features_changed.connect(self._sort_btn.setEnabled)

    def _reset_mod_details(self, *_args) -> None:
        """Modell neu (Neu laden, Trenner klappen): alte Daten sofort weg.

        Gibt es die Mod danach noch, zeigt der Kasten sie frisch wieder —
        auch wenn Qt dabei die Auswahl verloren hat.
        """
        shown = self._details_panel.current_folder()
        # Die Instanz, zu der die Mod gehört — beim Instanzwechsel ist der Pfad
        # vor dem Neuaufbau der Liste schon umgestellt
        self._details_keep = (
            (shown, getattr(self, "_details_instance", None)) if shown else None)
        self._details_panel.show_mod(None)
        self._details_timer.start()

    def _details_args(self, name: str) -> dict | None:
        """Daten nur für Mods, die es in der geladenen Liste noch gibt."""
        return self._mod_detail_args(name) if self._details_known(name) else None

    def _details_known(self, name: str) -> bool:
        return any(e.name == name or e.display_name == name
                   for e in self._current_mod_entries
                   if not e.is_separator and not getattr(e, "is_subseparator", False))

    def _update_mod_details(self) -> None:
        """Wie der Doppelklick: Ordnername, bei BG3 der Anzeigename."""
        view = self._mod_list_view
        current = view._tree.currentIndex()
        name = None
        if current.isValid() and not current.data(ROLE_IS_SEPARATOR):
            name = (view.get_current_folder_name() if self._bg3_installer is None
                    else view.get_current_mod_name())
        keep, self._details_keep = getattr(self, "_details_keep", None), None
        if (not current.isValid() and keep is not None
                and keep[1] == self._current_instance_path):
            name = keep[0]
        if not self._current_instance_path or (name and not self._details_known(name)):
            name = None
        # Kleid im Kleiderschrank-Bereich gewählt (zuletzt angeklickt): es gilt
        name = _main(self, "_wm_details_name", default=None) or name
        if name != self._details_panel.current_folder():
            self._details_panel.show_mod(name)
            self._update_details_picture()
        self._details_instance = self._current_instance_path

    # ── Sperre und Log ───────────────────────────────────────────────

    def _build_lock_overlay(self, central: QWidget) -> None:
        # Liegt über der Mod-Liste, verschiebt nichts
        self._lock_overlay = GlassLock(self._mod_list_view, central)
        self._lock_overlay.unlock_requested.connect(self._on_unlock_clicked)
        # Stehen die Frameworks im eigenen Kasten, sperrt das Spiel sie mit
        self._fw_lock_overlay = None
        if getattr(self, "_fw_box", None) is not None:
            self._fw_lock_overlay = GlassLock(self._fw_box, central)
            self._fw_lock_overlay.unlock_requested.connect(self._on_unlock_clicked)

    def _game_glasses(self) -> list[GlassLock]:
        """Spiel-Glas der Mod-Liste und, im eigenen Kasten, der Frameworks."""
        return [g for g in (self._lock_overlay, getattr(self, "_fw_lock_overlay", None))
                if g is not None]

    def _build_log(self, main_layout: QVBoxLayout, gap: int = LAYOUT_GAP) -> None:
        self._log_container = QWidget()
        self._log_container.setMinimumHeight(28)
        self._log_container.setMaximumHeight(232)  # 28 bar + 204 LogPanel
        log_layout = QVBoxLayout(self._log_container)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_layout.setSpacing(0)
        self._log_panel = LogPanel()
        self._log_panel.setMaximumHeight(204)
        self._log_bar = CollapsibleSectionBar(
            "Log",
            "log",
            self._log_panel,
            container=self._log_container,
            default_collapsed=True,
            max_expanded_height=232,
        )
        self._log_bar.toggled.connect(self._on_log_bar_toggled)
        log_layout.addWidget(self._log_bar)
        log_layout.addWidget(self._log_panel)
        if gap:
            main_layout.addSpacing(gap)
        main_layout.addWidget(self._log_container)
