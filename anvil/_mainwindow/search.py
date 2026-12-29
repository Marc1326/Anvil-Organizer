"""Suche mit Auswahl: wo gesucht wird, Trefferbox, Sprung ins Profil.

Nur bei getrennten Profilen gibt es die Auswahl -- vorn im Suchfeld, wie die
Adressleiste im Browser (``#modSearchBox`` umrahmt Knopf, Strich und Feld). „Dieses
Profil“ filtert die Liste, „Überall“ dazu den Kleiderschrank; was woanders liegt,
steht als „Auch in: …“ in der Leiste darüber (``search_places.py``). „Kleiderschrank: …“
filtert nur den Kleiderschrank. Was so in keiner Liste steht (Weitergeleitetes,
Presets), zeigt eine Box unter dem Suchfeld
(``anvil/core/mod_search.py`` rechnet, ``SearchPopup`` zeigt).

„In Mod-Liste zeigen“ in der Box wechselt ins Profil der gewählten Zeile und
filtert dort die Liste nach dem Suchtext (``_search_in_list``), bis das ✕ über
der Liste oder ein leeres Suchfeld es aufhebt. Nur Anzeige: modlist.txt bleibt.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QActionGroup, QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QToolButton

from anvil.core import mod_owners, mod_search as ms, shared_mods, wardrobe_groups
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths, _main
from anvil.widgets.toast import Toast

_SCOPE_KEY = "ModList/search_scope"
_MAX_ROWS = 150         # mehr Zeilen machen die Box beim Tippen zäh
_DELAY_MS = 150
_FIELD_MIN = 150        # so breit bleibt das Suchfeld mindestens, der Knopf gibt nach
_LIST_UPDATES = (ms.SCOPE_UPDATES_ALL, ms.SCOPE_UPDATES_LIST)          # filtern die Mod-Liste
# Text filtert Mod-Liste und/oder Kleiderschrank gleich beim Tippen, ohne Box
_LIVE = (ms.SCOPE_ALL,) + ms.WARDROBE_SCOPES
_WARDROBE_UPDATES = (ms.SCOPE_UPDATES_ALL, ms.SCOPE_UPDATES_WARDROBE)  # filtern den Schrank


class _SearchKeys(QObject):
    """Pfeiltasten, Enter und Esc im Suchfeld, solange die Box offen ist."""

    def __init__(self, window):
        super().__init__(window)
        self._w = window

    def eventFilter(self, obj, event):
        art = event.type()
        feld = self._w._mod_search
        knopf = getattr(self._w, "_search_scope_btn", None)
        if art in (QEvent.Type.FocusIn, QEvent.Type.FocusOut) and obj in (feld, knopf):
            # Erst danach steht fest, wer den Fokus hat (offenes Menü: Feld behält ihn)
            QTimer.singleShot(0, self._w._search_box_focus)
        if obj is knopf:
            return False
        if art in (QEvent.Type.Resize, QEvent.Type.Move):
            if obj is not feld and art == QEvent.Type.Resize:
                self._w._search_scope_relabel()   # Knopftext an die Breite anpassen
            # Fenster, Filter-Leiste, Trennlinie: die Box bleibt unter dem Suchrahmen
            box = self._w._search_popup
            if not box.isHidden():
                box.place(self._w._search_anchor())
            return False
        if obj is not feld:
            return False
        if art == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_K \
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            # Das Textfeld will Strg+K selbst (bis Zeilenende löschen) -- hier gilt das Kürzel
            event.ignore()
            return True
        if art == QEvent.Type.KeyPress:
            strg = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            return self._w._search_key(event.key(), strg)
        if art == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            # Text steht noch drin: die Treffer wieder zeigen
            QTimer.singleShot(0, self._w._search_reopen)
        if art == QEvent.Type.FocusOut:
            QTimer.singleShot(0, self._w._search_maybe_hide)
        return False

    def watch(self, feld) -> None:
        """Auch die Eltern des Feldes beobachten -- sie verschieben es mit."""
        w = feld.parentWidget()
        while w is not None and w is not self._w:
            if not w.property("searchWatched"):
                w.setProperty("searchWatched", True)
                w.installEventFilter(self)
            w = w.parentWidget()


class _SearchMixin:

    # ── Aufbau ────────────────────────────────────────────────────

    def _search_setup(self) -> QFrame:
        """Rahmen mit Auswahlknopf und Suchfeld, Box und Tastenkürzel.

        Nach dem Suchfeld anlegen; zurück kommt der Rahmen für die Such-Zeile.
        """
        from anvil.widgets.search_popup import SearchPopup

        self._search_src = None
        self._search_bodies: dict = {}      # Mods in Körper-Listen, siehe _bl_places
        self._search_hits: list = []
        self._search_places: list = []      # „Auch in: …“, siehe search_places.py
        self._search_in_list = False
        self._search_popup = SearchPopup(self)
        self._search_popup.chosen.connect(self._search_choose)
        self._search_popup.to_list.connect(self._search_to_list)
        self._search_keys = _SearchKeys(self)
        self._mod_search.installEventFilter(self._search_keys)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(_DELAY_MS)
        self._search_timer.timeout.connect(self._search_run)
        self._mod_search.textChanged.connect(self._search_text_changed)

        knopf = QToolButton()
        knopf.setObjectName("modSearchScope")
        knopf.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        knopf.setToolTip(tr("search.scope_tooltip"))
        knopf.setCursor(Qt.CursorShape.PointingHandCursor)
        menu = QMenu(knopf)
        gruppe = QActionGroup(menu)
        gruppe.setExclusive(True)
        self._search_scope_actions = {}
        for scope in ms.SCOPES:
            if scope == ms.UPDATE_SCOPES[0]:
                menu.addSeparator()
            act = menu.addAction(tr(f"search.scope_{scope}"))
            act.setCheckable(True)
            act.setData(scope)
            gruppe.addAction(act)
            act.triggered.connect(lambda _c=False, s=scope: self._search_set_scope(s))
            self._search_scope_actions[scope] = act
        knopf.setMenu(menu)
        knopf.setVisible(False)
        self._search_scope_btn = knopf
        knopf.installEventFilter(self._search_keys)

        rahmen = QFrame()
        rahmen.setObjectName("modSearchBox")
        reihe = QHBoxLayout(rahmen)
        reihe.setContentsMargins(0, 0, 0, 0)
        reihe.setSpacing(0)
        strich = QFrame()
        strich.setObjectName("modSearchDivider")
        strich.setFixedWidth(1)
        strich.setVisible(False)
        reihe.addWidget(knopf)
        reihe.addWidget(strich)
        reihe.addWidget(self._mod_search, 1)
        self._search_box = rahmen
        self._search_divider = strich
        gespeichert = str(self._settings().value(_SCOPE_KEY, ms.SCOPE_PROFILE) or "")
        # „Mit Update“ ist ein Filter -- nach dem Start sähe die Liste sonst leer aus
        self._search_scope = gespeichert if gespeichert in ms.SCOPES \
            and gespeichert not in ms.UPDATE_SCOPES else ms.SCOPE_PROFILE
        self._search_scope_label()

        self._search_shortcuts = (
            QShortcut(QKeySequence("Ctrl+K"), self, activated=self._search_focus),
            QShortcut(QKeySequence("Ctrl+Shift+K"), self,
                      activated=lambda: self._search_focus(everywhere=True)),
        )
        return rahmen

    def _search_anchor(self):
        """Darunter liegt die Trefferbox: der ganze Rahmen, nicht nur das Feld."""
        return getattr(self, "_search_box", None) or self._mod_search

    def _search_box_focus(self) -> None:
        """Rahmen zeigt den Fokus, solange Feld oder Knopf ihn haben."""
        rahmen = getattr(self, "_search_box", None)
        if rahmen is None:
            return
        an = self._mod_search.hasFocus() or self._search_scope_btn.hasFocus()
        if rahmen.property("fieldFocus") == an:
            return
        rahmen.setProperty("fieldFocus", an)
        rahmen.style().unpolish(rahmen)
        rahmen.style().polish(rahmen)

    def _search_available(self) -> dict[str, bool]:
        """Welche Wahlen es im geladenen Spiel gibt."""
        an = self._separation_on()
        plugin = getattr(self, "_current_plugin", None)
        return {
            ms.SCOPE_ALL: an, ms.SCOPE_PROFILE: True, ms.SCOPE_SHARED: an,
            ms.SCOPE_WARDROBE_PLACE: an and self._wardrobe_on(),
            ms.SCOPE_WARDROBE_TARGETS: an and self._wardrobe_on(),
            ms.SCOPE_PRESETS: an and bool(plugin and self._preset_kinds(plugin)),
            ms.SCOPE_UPDATES_ALL: an, ms.SCOPE_UPDATES_LIST: an,
            ms.SCOPE_UPDATES_WARDROBE: an and self._wardrobe_on(),
        }

    def _search_reset(self) -> None:
        """Nach dem Laden einer Liste: Daten neu holen, Auswahl anpassen."""
        if getattr(self, "_search_scope_btn", None) is None:
            return
        vorher = self._search_scope_now()
        self._search_timer.stop()
        self._search_keys.watch(self._mod_search)
        self._search_src = None
        self._search_popup.hide()
        da = self._search_available()
        for scope, act in self._search_scope_actions.items():
            act.setVisible(da.get(scope, False))
        self._search_scope_btn.setVisible(da[ms.SCOPE_ALL])
        self._search_divider.setVisible(da[ms.SCOPE_ALL])
        self._search_scope_label()
        if self._search_scope_now() != vorher:
            self._on_filter_changed()   # Liste filtert jetzt (nicht mehr) selbst
        self._search_places = []
        self._search_update_hint()
        self._search_places_later()

    def _search_scope_now(self) -> str:
        """Die Wahl, die gerade gilt (ohne Auswahlknopf: „Dieses Profil“)."""
        btn = getattr(self, "_search_scope_btn", None)
        if btn is None or btn.isHidden():
            return ms.SCOPE_PROFILE
        scope = getattr(self, "_search_scope", ms.SCOPE_PROFILE)
        act = self._search_scope_actions.get(scope)
        return scope if act is not None and act.isVisible() else ms.SCOPE_PROFILE

    def _search_scope_relabel(self) -> None:
        # Erst nach dem Neu-Legen der Zeile rechnen, und nur einmal je Runde
        if not getattr(self, "_search_relabel_due", False):
            self._search_relabel_due = True
            QTimer.singleShot(0, self._search_scope_relabel_now)

    def _search_scope_relabel_now(self) -> None:
        self._search_relabel_due = False
        if getattr(self, "_search_scope_btn", None) is not None:
            self._search_scope_label()

    def _search_scope_label(self) -> None:
        scope = self._search_scope_now() if not self._search_scope_btn.isHidden() \
            else self._search_scope
        self._search_scope_actions[scope].setChecked(True)
        name = tr(f"search.scope_{scope}")
        btn = self._search_scope_btn
        btn.setText(self._search_scope_text(name))
        btn.setToolTip(f"{tr('search.scope_tooltip')}: {name}")
        btn.setAccessibleName(f"{tr('search.scope_tooltip')}: {name}")

    def _search_scope_text(self, name: str) -> str:
        """Text für den Knopf. Schmales Fenster: das Suchfeld braucht den Platz
        mehr als der volle Name (voller Name im Tooltip).

        Gerechnet wird nur mit der Breite der ganzen Such-Zeile, den festen
        Nachbarn, Rahmenkanten und Strich -- nie mit Rahmen, Knopf oder Feld
        selbst, die der Text ja verändert.
        """
        btn = self._search_scope_btn
        zeile = getattr(self, "_search_row", None)
        rahmen = self._search_box
        fm = btn.fontMetrics()
        lupe, pfeil = "⌕  ", "  ▾"
        if zeile is None or not btn.isVisible() or zeile.geometry().width() <= 0:
            return lupe + name + pfeil
        andere = 0
        for nr in range(zeile.count()):
            w = zeile.itemAt(nr).widget()
            if w is not None and w is not rahmen and not w.isHidden():
                andere += w.sizeHint().width() + zeile.spacing()
        r = rahmen.contentsMargins()
        innen = r.left() + r.right() + self._search_divider.width()
        # So misst auch der Knopf selbst -- mit horizontalAdvance schwankt der Rand
        # je nach Text um 1-2 px und der gekürzte Text wechselt bei jedem Aufruf
        rand = btn.sizeHint().width() - fm.size(Qt.TextFlag.TextShowMnemonic, btn.text()).width()
        platz = (zeile.geometry().width() - andere - innen - _FIELD_MIN
                 - rand - fm.horizontalAdvance(lupe + pfeil))
        if fm.horizontalAdvance(name) <= platz:
            return lupe + name + pfeil
        if platz < 30:
            return lupe.strip() + "▾"      # ganz eng: Lupe und Pfeil
        return lupe + fm.elidedText(name, Qt.TextElideMode.ElideRight, platz) + pfeil

    def _search_set_scope(self, scope: str) -> None:
        self._search_scope = scope
        self._search_in_list = False
        self._settings().setValue(_SCOPE_KEY, scope)
        self._search_src = None
        self._search_scope_label()
        self._on_filter_changed()
        pane = getattr(getattr(self, "_mod_list_view", None), "wardrobe", None)
        # Mit Haupt-Profil deckt der offene Schrank die ganze Liste zu: bei „alle“
        # bliebe vom Listenfilter nichts zu sehen, dort geht er nur bei „nur Schrank“ auf
        bedeckt = bool(_main(self, "_wm_on", default=False))
        oeffnen = ms.WARDROBE_SCOPES + ((ms.SCOPE_UPDATES_WARDROBE,) if bedeckt
                                        else _WARDROBE_UPDATES)
        if scope in oeffnen and pane is not None and not pane.isHidden() \
                and pane.bar.collapsed:     # versteckt (Spiel ohne Schrank): Zustand nicht ändern
            pane.bar.expand()       # sonst sähe man vom Filter im Schrank nichts
        self._search_run()
        self._mod_search.setFocus()

    def _search_list_text(self) -> str:
        """Text, nach dem die Liste selbst gefiltert wird."""
        scope = self._search_scope_now()
        if scope not in (ms.SCOPE_PROFILE, ms.SCOPE_ALL) + _LIST_UPDATES \
                and not getattr(self, "_search_in_list", False):
            return ""       # die Treffer stehen in der Box (oder nur im Kleiderschrank)
        return self._mod_search.text().strip()

    def _search_apply_updates(self) -> None:
        """„Mit Update“: Mod-Liste und/oder Kleiderschrank zeigen nur, was ein Update hat.
        Bei „Überall“ und „Kleiderschrank: …“ filtert der Text auch den Kleiderschrank."""
        scope = self._search_scope_now()
        view = getattr(self, "_mod_list_view", None)
        if view is None:
            return
        view._proxy_model.set_only_updates(scope in _LIST_UPDATES)
        pane = getattr(view, "wardrobe", None)
        if pane is not None:
            # bekannte Namen: heißt eine Mod „-4x- …“, gilt das Minus nicht (wie in der Liste)
            # (die Liste hat sie in _on_filter_changed schon geholt -- nicht noch mal lesen)
            text = self._mod_search.text().strip()
            nach_text = scope in _LIVE and bool(text)
            pane.set_search(ms.parse_query(text, view._proxy_model._known_names)
                            if nach_text or scope in _WARDROBE_UPDATES else None,
                            text if nach_text else "")

    def _search_translation_names(self) -> dict[str, list[str]]:
        """Original -> Namen und Ordner seiner verknüpften Übersetzungen (für den Listenfilter).

        Nur Übersetzungen, die wirklich in der Zeile ihres Originals stehen: das Original
        ist in der Liste, sie selbst nicht; nicht fremd, nicht aus einem anderen Profil,
        keine Kette (dieselben Regeln wie ``_translation_links``)."""
        proxy = self._mod_list_view._proxy_model
        in_liste = {e.name for e in proxy._mod_entries}
        # Schlafende Körper-Mods liegen hier, nicht in einem anderen Profil
        anderswo = getattr(self, "_owner_hidden", set()) - getattr(self, "_sleep_hidden", set())
        eintraege = getattr(self, "_current_mod_entries", None) or []
        ziel_von = {e.name: getattr(e, "translation_of", "") for e in eintraege}
        namen: dict[str, list[str]] = {}
        for e in eintraege:
            original = ziel_von[e.name]
            if original and original != e.name and original in in_liste \
                    and e.name not in in_liste and e.name not in anderswo \
                    and not getattr(e, "is_foreign", False) and not ziel_von.get(original):
                namen.setdefault(original, []).extend(
                    n for n in dict.fromkeys((e.display_name or e.name, e.name)))
        return namen

    def _search_known_names(self) -> list[str]:
        """Namen, die in der Box ein Minus aufheben -- nur nötig, wenn eins im Text steht."""
        feld = getattr(self, "_mod_search", None)
        if feld is None or "-" not in feld.text():
            return []
        src = self._search_source()
        return ms.all_names(src) if src is not None else []

    def _search_entries_changed(self) -> None:
        """Liste neu geladen: Übersetzungen neu zuordnen, gefiltert neu prüfen, Leiste."""
        proxy = self._mod_list_view._proxy_model
        proxy.set_translations(self._search_translation_names())
        proxy.set_known_names(self._search_known_names())
        if proxy.has_filter():
            proxy.invalidateFilter()      # z. B. nach Ziehen: Trenner leer oder wieder voll
        self._search_update_hint()
        self._search_places_later()

    def _search_update_hint(self) -> None:
        """Leiste über der Liste: wonach gefiltert wird, und ob etwas genau so heißt."""
        view = getattr(self, "_mod_list_view", None)
        if view is None or getattr(view, "filter_hint", None) is None:
            return
        text = self._search_list_text()
        view.filter_hint.set_places([(o.label, len(o.hits)) for o in self._search_places])
        if self._search_scope_now() in ms.WARDROBE_SCOPES and self._mod_search.text().strip():
            view.filter_hint.set_text(
                f"{tr('search.wardrobe')}: „{self._mod_search.text().strip()}“")
            return
        proxy = view._proxy_model
        teile = [tr("search.list_updates")] if proxy.only_updates() else []
        if teile and (weitere := _main(self, "_bl_hidden_updates", default=0)):
            teile.append(tr("body_lists.hidden_updates", count=weitere))
        if not text:
            view.filter_hint.set_text(" · ".join(teile))
            return
        teile.append(tr("search.list_hint", text=text))
        if proxy._text_query().words:
            genau = proxy.exact_names()
            if genau:
                teile.append(tr("search.list_exact", name=genau[0]))
            elif not self._search_places:       # sonst heißt vielleicht dort etwas so
                teile.append(tr("search.list_no_exact"))
        view.filter_hint.set_text(" · ".join(teile))

    def _search_list_off(self) -> None:
        """✕ über der Liste: Filter aufheben (bei „Dieses Profil“ das Suchfeld leeren)."""
        if self._search_scope_now() in ms.UPDATE_SCOPES:
            self._mod_search.clear()
            self._search_set_scope(ms.SCOPE_PROFILE)
            return
        if self._search_in_list and self._search_scope_now() != ms.SCOPE_PROFILE:
            self._search_in_list = False
            self._on_filter_changed()
            return
        self._search_in_list = False
        self._mod_search.clear()

    def _search_focus(self, everywhere: bool = False) -> None:
        if everywhere and self._search_available()[ms.SCOPE_ALL]:
            self._search_set_scope(ms.SCOPE_ALL)
        self._mod_search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self._mod_search.selectAll()

    # ── Treffer ───────────────────────────────────────────────────

    def _search_source(self) -> ms.Source | None:
        """Was die Suche braucht. Die Mods selbst ändern sich nur beim Laden
        (dann leert ``_search_reset`` den Zwischenspeicher); Reihenfolge, an/aus
        und Weiterleitungen werden bei jedem Tippen frisch gelesen."""
        if self._current_profile_path is None or self._current_instance_path is None:
            return None
        if self._search_src is None:
            eintraege = [e for e in self._current_mod_entries if not e.is_separator]
            plugin = self._current_plugin
            skip = {e.name for e in eintraege if e.is_direct_install or e.is_foreign}
            kleiderschrank = self._wardrobe_separator()
            if kleiderschrank:
                skip.add(kleiderschrank)
            self._search_src = ms.Source(
                profiles=[], orders={}, active={},
                labels={e.name: e.display_name or e.name for e in eintraege},
                authors={e.name: e.author for e in eintraege if e.author},
                presets=self._preset_mod_names(plugin, self._current_mod_entries)
                if plugin is not None else set(),
                skip=skip,
            )
        src = self._search_src
        profiles_dir = _active_instance_paths(self).profiles
        default = mod_owners.DEFAULT_PROFILE
        src.profiles = [default] + [p for p in self._get_profile_list() if p != default]
        src.orders = {p: read_profile_modlist(profiles_dir / p, profiles_dir)
                      for p in src.profiles}
        src.active = {p: read_active_mods(profiles_dir / p) for p in src.profiles}
        src.owners = mod_owners.load_owners(profiles_dir)
        src.also = mod_owners.load_also(profiles_dir, src.owners)
        src.wardrobe, src.subgroups, src.addons = {}, {}, {}
        if self._wardrobe_on():
            einstellungen = self._wardrobe_settings()
            src.wardrobe = dict(einstellungen.get("mods", {}))
            src.addons = dict(einstellungen.get("addons", {}))
            src.subgroups = {h: list(u) for h, u in wardrobe_groups.tree(einstellungen) if u}
        geteilt = shared_mods.load_shared(profiles_dir)
        src.shared = {}
        for p in src.profiles[1:]:
            for name in shared_mods.shared_names(geteilt, p, src.orders[default],
                                                 exclude=set(src.owners)):
                src.shared.setdefault(name, []).append(p)
        return src

    def _search_text_changed(self, text: str) -> None:
        """Erst suchen, wenn kurz nicht getippt wurde."""
        if not text.strip() and self._search_in_list:
            self._search_in_list = False
            self._search_update_hint()
        if self._search_scope_now() in _LIVE:
            self._search_popup.hide()
            if not text.strip():
                self._search_places = []
                self._search_update_hint()
            self._search_places_later()
            return
        if not self._search_box_scope() or not text.strip() \
                or self._search_in_list:     # die Liste zeigt die Treffer schon
            self._search_timer.stop()
            self._search_popup.hide()
            return
        self._search_timer.start()

    def _search_run(self) -> None:
        text = self._mod_search.text()
        scope = self._search_scope_now()
        self._search_find_places(text if scope in _LIVE else "", scope)
        if not self._search_box_scope() or not text.strip():
            self._search_popup.hide()
            return
        src = self._search_source()
        if src is None:
            self._search_popup.hide()
            return
        self._search_hits = []
        self._search_bodies = _main(self, "_bl_places", default={})
        zeilen = []
        weitere = 0
        treffer = ms.search(src, text, scope)
        hinweis = tr("search.no_exact") if treffer and not ms.has_exact(treffer) else ""
        for hit in treffer:
            for nr, h in enumerate([hit] + hit.children):
                if len(zeilen) >= _MAX_ROWS:
                    weitere += 1
                    continue
                self._search_hits.append(h)
                zeilen.append((h.label, self._search_place(h, scope, child=nr > 0), nr > 0,
                               h.exact))
        self._search_keys.watch(self._mod_search)
        # Knopf „in die Liste“; die Mods eines Trenner-Treffers zeigt die gefilterte Liste mit
        knopf = [tr("search.to_list_in", profile=self._search_where(h))
                 if scope == ms.SCOPE_SHARED and h.profile else ""
                 for h in self._search_hits]
        self._search_popup.list_btn.setToolTip(tr("search.to_list_tip"))
        self._search_popup.show_rows(
            zeilen, self._search_anchor(), tr("search.no_hits"),
            tr("search.more", count=weitere) if weitere else "",
            note_text=hinweis, list_texts=knopf, exact_text=tr("search.exact"))

    def _search_profile_label(self, name: str) -> str:
        return _main(self, "_main_profile_label", name, default=name)

    def _search_body(self, hit: ms.Hit) -> tuple[list[str], bool | None] | None:
        """(Körper, an/aus), wenn die Mod in Körper-Listen statt in Default steht."""
        if hit.kind != ms.KIND_MOD or hit.group or hit.profile != mod_owners.DEFAULT_PROFILE:
            return None
        return self._search_bodies.get(hit.folder)

    def _search_where(self, hit: ms.Hit) -> str:
        koerper = self._search_body(hit)
        return ", ".join(koerper[0]) if koerper else self._search_profile_label(hit.profile)

    def _search_place(self, hit: ms.Hit, scope: str, child: bool = False) -> str:
        """Grauer Fundort hinter dem Namen."""
        teile: list[str] = []
        ziel = "→ " + (", ".join(hit.targets) if hit.targets else tr("search.forward_none"))
        koerper = self._search_body(hit)
        if not child or koerper:
            teile.append(self._search_where(hit))
        if hit.kind == ms.KIND_SEPARATOR:
            if hit.separator and hit.separator != hit.folder:
                teile.append(ms.separator_label(hit.separator))   # Unter-Trenner: sein Trenner
            teile.append(self._search_count("search.separator_count", len(hit.children)))
        elif hit.kind == ms.KIND_PRESET:
            teile.append(tr("search.presets"))
        elif hit.separator and not child and not koerper:
            teile.append(ms.separator_label(hit.separator))
        an = koerper[1] if koerper else hit.enabled
        if an is not None:
            teile.append(tr("search.on") if an else tr("search.off"))
        if hit.targets or scope == ms.SCOPE_SHARED:
            teile.append(ziel)
        return " · ".join(teile)

    def _search_box_scope(self) -> bool:
        """Zeigt die gültige Wahl ihre Treffer in der Box? (Die anderen
        filtern Liste und Kleiderschrank selbst.)"""
        scope = self._search_scope_now()
        return scope != ms.SCOPE_PROFILE and scope not in ms.UPDATE_SCOPES + _LIVE

    @staticmethod
    def _search_count(key: str, anzahl: int) -> str:
        return tr(key + "_one") if anzahl == 1 else tr(key, count=anzahl)

    # ── Tasten ────────────────────────────────────────────────────

    def _search_key(self, key: int, ctrl: bool = False) -> bool:
        if key == Qt.Key.Key_Escape and self._search_box_scope():
            self._search_timer.stop()   # sonst springt die Box gleich wieder auf
        if self._search_timer.isActive() and key in (
                Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._search_timer.stop()
            self._search_run()      # erst die Treffer zum neuen Text, dann wählen
        box = self._search_popup
        if box.isHidden():
            return False
        if ctrl and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            box.choose_list()       # Strg+Enter: in die Mod-Liste
        elif key == Qt.Key.Key_Down:
            box.move_current(1)
        elif key == Qt.Key.Key_Up:
            box.move_current(-1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            box.choose_current()
        elif key == Qt.Key.Key_Escape:
            box.hide()
        else:
            return False
        return True

    def _search_reopen(self) -> None:
        if self._search_popup.isHidden() and self._search_box_scope() \
                and self._mod_search.text().strip():
            self._search_timer.stop()
            self._search_run()

    def _search_maybe_hide(self) -> None:
        if not self._mod_search.hasFocus() and self._search_box_scope():
            self._search_timer.stop()
            self._search_popup.hide()

    # ── Sprung ────────────────────────────────────────────────────

    def _search_choose(self, nr: int) -> None:
        if not 0 <= nr < len(self._search_hits):
            return
        hit = self._search_hits[nr]
        scope = self._search_scope_now()
        self._search_timer.stop()
        self._search_popup.hide()
        if self._search_in_list:
            # Zeile gewählt: normaler Sprung -- die gefilterte Liste verdeckte sie sonst
            self._search_in_list = False
            self._on_filter_changed()
        self._search_show_in_profile(hit)
        if scope == ms.SCOPE_SHARED:
            self._search_forwarding(hit)

    def _search_open_profile(self, profile: str) -> bool:
        """Ins Profil wechseln. False: Wechsel abgelehnt (Meldung kam schon)."""
        if self._current_profile_path is None or self._current_profile_path.name != profile:
            self._profile_bar.set_profiles(self._get_profile_list(), active=profile)
            self._profile_bar.profile_changed.emit(profile)
            if self._current_profile_path is None \
                    or self._current_profile_path.name != profile:
                return False    # Speicherort fehlt o. ä.
        return True

    def _search_to_list(self) -> None:
        """Knopf in der Box: ins Profil der (per Tastatur) gewählten Zeile, Liste dort filtern."""
        nr = self._search_popup.list_row()
        if not 0 <= nr < len(self._search_hits):
            return
        hit = self._search_hits[nr]
        self._search_timer.stop()
        self._search_popup.hide()
        if _main(self, "_wm_search", hit, default=False):
            return
        if not self._search_open_profile(hit.profile):
            return
        if hit.kind == ms.KIND_MOD and _main(self, "_bl_reveal", hit.folder, default=False):
            return      # steht bei einem anderen Körper: der Hinweis sagt, wo
        self._search_in_list = True
        self._on_filter_changed()
        if hit.kind in (ms.KIND_MOD, ms.KIND_SEPARATOR) and not self._search_reveal(hit):
            # z. B. eine Übersetzung, deren Original nicht zum Text passt
            Toast(self, tr("search.not_visible", name=hit.label))

    def _search_show_in_profile(self, hit: ms.Hit) -> None:
        if not hit.profile:
            return
        if _main(self, "_wm_search", hit, default=False):
            return
        if not self._search_open_profile(hit.profile):
            return
        if hit.kind == ms.KIND_PRESET:
            self._mod_list_view.select_preset(hit.folder)
            return
        if not self._search_reveal(hit):
            Toast(self, tr("search.not_visible", name=hit.label))

    def _search_reveal(self, hit: ms.Hit) -> bool:
        view = self._mod_list_view
        if _main(self, "_bl_reveal", hit.folder, default=False):
            return True
        if view.reveal_mod(hit.folder):
            return True
        # Verknüpfte Übersetzung: steht in der Zeile ihres Originals
        eintrag = next((e for e in self._current_mod_entries if e.name == hit.folder), None)
        original = getattr(eintrag, "translation_of", "") if eintrag else ""
        return bool(original) and view.reveal_mod(original)

    def _search_show_wardrobe(self, hit: ms.Hit) -> None:
        pane = self._mod_list_view.wardrobe
        if not pane.select(hit.folder, hit.group):
            # Liegt nicht im gewählten Profil: alle zeigen, dann noch einmal
            pane.show_all.setChecked(True)
            pane.select(hit.folder, hit.group)

    def _search_forwarding(self, hit: ms.Hit) -> None:
        from anvil.dialogs.forwarding_dialog import ForwardingDialog

        dlg = ForwardingDialog(self, tr("search.forward_head", name=hit.label),
                               ms.forwarding_rows(hit))
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dlg.open()
