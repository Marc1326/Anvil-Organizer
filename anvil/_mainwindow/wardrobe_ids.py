"""Spint: jeder Körper hat eine ID (siehe ``anvil.core.wardrobe_ids``).

Körperwechsel → Stand der alten ID merken, den der neuen holen. Im Spint ist
nur die Kleidung der aktiven ID zu sehen („Alle zeigen“ holt den Rest)."""

from __future__ import annotations

from anvil.core import mod_owners
from anvil.core import wardrobe as W
from anvil.core import wardrobe_ids as I
from anvil.core.main_profile import WARDROBE_PROFILE as WARDROBE
from anvil.core.mod_list_io import read_active_mods, write_active_mods
from anvil._mainwindow.helpers import _active_instance_paths, _main
from PySide6.QtCore import QTimer


class _WardrobeIdsMixin:

    # ── Daten ────────────────────────────────────────────────────────

    def _wi_tag(self) -> str:
        return I.id_of(self._wp_body())

    def _wi_clothing(self, s: dict, paths=None, owners=None):
        """({Kleidung: Körper}, {Zusatz: Haupt-Mod}, {Zusatz: eigene Körper})
        -- nur Kleidung des Spints."""
        paths = paths or _active_instance_paths(self)
        owners = owners if owners is not None else mod_owners.load_owners(paths.profiles)
        kleidung = {n: self._wardrobe_tags(n, s)[0] for n in s["mods"]
                    if owners.get(n) == WARDROBE and (paths.mods / n).is_dir()}
        zusaetze = {z: k for z, k in s["addons"].items() if z in kleidung}
        eigene = {z: self._wardrobe_addon_bodies(z, s) for z in zusaetze}
        return kleidung, zusaetze, eigene

    def _wi_tags(self, daten: dict) -> list[str]:
        """IDs zur Wahl: Vanilla, jeder Körper mit Knopf, jede schon benutzte ID."""
        da = {I.VANILLA} | set(getattr(self, "_body_buttons", {})) | set(daten["ids"])
        return [t for t in W.BODIES if t in da]

    # ── Körperwechsel ────────────────────────────────────────────────

    def _wi_count_profile(self, profil: str) -> str:
        """Wo ein Körperwechsel die Kleidung schaltet (für die Meldung)."""
        if self._wp_on() and (_active_instance_paths(self).profiles / WARDROBE).is_dir():
            return WARDROBE
        return profil

    def _wi_sync(self, write_first: bool = False) -> bool:
        """Körper anders als beim letzten Mal: Kleidung umschalten. True: geändert.
        *write_first*: erst die offene Liste sichern (nur nach einem Körperwechsel
        bei offenem Spint -- mitten im Neuladen stimmt die Sperrliste noch nicht)."""
        if not self._wp_on() or not _main(self, "_body_on", default=True) \
                or self._current_instance_path is None or self._wardrobe_game_running():
            return False
        paths = _active_instance_paths(self)
        ordner = paths.profiles / WARDROBE
        if not ordner.is_dir():
            return False
        daten = I.load(paths.profiles)
        neu_tag = self._wi_tag()
        if daten["body"] == neu_tag:
            return False
        hier = self._wp_here()
        if hier and write_first:
            self._write_current_modlist()
        s = self._wardrobe_settings()
        kleidung, zusaetze, eigene = self._wi_clothing(s, paths)
        an = read_active_mods(ordner)
        alt_tag = daten["body"]
        neu = I.switch(daten, alt_tag, neu_tag, an, kleidung, zusaetze, eigene)
        jetzt = (an - set(kleidung)) | neu
        if not I.save(paths.profiles, daten):
            # Ohne gemerkten Körper würde jedes Neuladen wieder umschalten
            self._log_panel.add_log("warning", f"[WARDROBE] {I.FILE}: write failed")
            return False
        if jetzt == an:
            return False
        write_active_mods(ordner, jetzt)
        dazu, weg = len(jetzt - an), len(an - jetzt)
        print(f"[WARDROBE] ID {alt_tag} -> {neu_tag}: +{dazu} -{weg}", flush=True)
        from anvil.core.translator import tr
        self._log_panel.add_log("info", tr(
            "wardrobe.ids_log", old=W.BODIES.get(alt_tag or "", alt_tag or "–"),
            new=W.BODIES.get(neu_tag, neu_tag), on=dazu, off=weg))
        if hier:
            for e in self._current_mod_entries:
                if e.name in kleidung and not e.is_foreign:
                    e.enabled = e.name in jetzt
        self._schedule_redeploy()
        return True

    def _wi_enforce(self) -> None:
        """Kleidung, die nicht (mehr) zur aktiven ID gehört, aus."""
        self._wi_enforce_planned = False
        if not self._wp_on() or not _main(self, "_body_on", default=True) \
                or self._current_instance_path is None:
            return
        paths = _active_instance_paths(self)
        ordner = paths.profiles / WARDROBE
        if not ordner.is_dir() or self._wardrobe_game_running():
            return
        daten = I.load(paths.profiles)
        tag = self._wi_tag()
        if daten["body"] != tag:
            # Körper gewechselt, ohne dass der Spint umschaltete (Spiel lief …):
            # erst umschalten, sonst ginge der gemerkte Stand beider IDs verloren
            if self._wi_sync(True):
                if getattr(self, "_main_view", False):
                    self._refresh_shared_view()
                elif self._wp_here():
                    self._wp_marks_refresh()
            return
        if self._wp_here() and getattr(self, "_wi_show_all", False):
            return
        if self._wp_here():
            self._write_current_modlist()
        kleidung, zusaetze, eigene = self._wi_clothing(self._wardrobe_settings(), paths)
        drin = I.members(daten, tag, kleidung, zusaetze, eigene)
        an = read_active_mods(ordner)
        weg = {m for m in an if m in kleidung and m not in drin}
        I.remember(daten, tag, an - weg, kleidung, zusaetze, eigene)
        I.save(paths.profiles, daten)
        if not weg:
            return
        write_active_mods(ordner, an - weg)
        if self._wp_here():
            for e in self._current_mod_entries:
                if e.name in weg:
                    e.enabled = False
            self._update_active_count()
        print(f"[WARDROBE] ID {tag}: {len(weg)} not in this body -> off", flush=True)
        if _main(self, "_wm_on", default=False):
            QTimer.singleShot(0, self._wardrobe_fill)
        if getattr(self, "_main_view", False):
            # Ansicht „Haupt-Profil“ zeigt den Spint mit -- neu aufbauen
            self._refresh_shared_view()
        self._schedule_redeploy()

    def _wi_toggled(self, names, enabled: bool) -> None:
        """Im Spint angeschaltet, gehört aber nicht zur ID: jetzt schon (von Hand)."""
        if not enabled or not self._wp_here():
            return
        paths = _active_instance_paths(self)
        daten = I.load(paths.profiles)
        tag = self._wi_tag()
        kleidung, zusaetze, eigene = self._wi_clothing(self._wardrobe_settings(), paths)
        drin = I.members(daten, tag, kleidung, zusaetze, eigene)
        fremd = [n for n in names if n in kleidung and n not in drin]
        # Nur ein einzelner Haken (eine Mod, ggf. mit ihren Zusätzen) -- „Aktiviere
        # alle“ und Mehrfachauswahl sollen fremde Kleidung nicht zuordnen
        namen = set(names)
        wurzeln = [n for n in namen if zusaetze.get(n) not in namen]
        if fremd and len(wurzeln) == 1:
            I.set_member(daten, tag, fremd, True, kleidung, zusaetze, eigene)
            I.save(paths.profiles, daten)
            # nicht mehr grau, Zahl bei „Alle zeigen“ stimmt wieder
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self._wp_marks_refresh)

    # ── Anzeige ──────────────────────────────────────────────────────

    def _wi_split(self, visible: list) -> list:
        """Im Spint: Farben nach der ID; ohne „Alle zeigen“ nur ihre Kleidung."""
        if not _main(self, "_body_on", default=True):
            # Körper-Verwaltung aus: alle Kleidung zeigen, nichts nach Körper ausblenden
            self._wi_hidden, self._wi_hidden_names = 0, set()
            return visible
        paths = _active_instance_paths(self)
        daten = I.load(paths.profiles)
        tag = self._wi_tag()
        s = self._wardrobe_settings()
        kleidung, zusaetze, eigene = self._wi_clothing(s, paths)
        drin = I.members(daten, tag, kleidung, zusaetze, eigene)
        von_hand = daten["ids"].get(tag, {}).get("in", set())
        for e in self._current_mod_entries:
            if e.name not in kleidung:
                continue
            passt = W.fits(tag, kleidung[e.name])
            if e.name in von_hand and passt is None:
                e.wr_fit = True             # „?“, von Hand diesem Körper gegeben
            if e.name in drin and e.name not in von_hand:
                # gehört über einen passenden Zusatz dazu: nicht rot
                e.wr_misfit = False
            # „Alle zeigen“: fremde Kleidung grau (rot bleibt rot)
            e.wr_other = e.name not in drin and not e.wr_misfit
        self._wr_misfit = [n for n in getattr(self, "_wr_misfit", [])
                           if n not in drin or n in von_hand]
        fremd = {n for n in kleidung if n not in drin}
        self._wi_hidden = len(fremd)
        if not getattr(self, "_wi_show_all", False) and not getattr(self, "_wi_enforce_planned", False) \
                and any(e.enabled for e in self._current_mod_entries if e.name in fremd):
            # An, aber unsichtbar (Körper von Hand geändert, „Aktiviere alle“ …):
            # nach dem Neuladen aus -- nicht mitten darin schreiben
            from PySide6.QtCore import QTimer
            self._wi_enforce_planned = True
            QTimer.singleShot(0, self._wi_enforce)
        self._wi_hidden_names = set() if getattr(self, "_wi_show_all", False) else fremd
        if getattr(self, "_wi_show_all", False):
            return visible
        weg = {e.name for e in visible if e.name in kleidung and e.name not in drin}
        return self._wi_drop(visible, weg)

    @staticmethod
    def _wi_drop(visible: list, weg: set[str]) -> list:
        """*weg* ausblenden -- und die Trenner, unter denen dadurch nichts mehr
        steht (ein von Anfang an leerer Trenner bleibt: dort soll man hineinziehen)."""
        def trenner(e) -> bool:
            return e.is_separator or getattr(e, "is_subseparator", False)

        def unter(e) -> bool:
            return getattr(e, "is_subseparator", False)

        leer = set()
        for i, e in enumerate(visible):
            if not trenner(e):
                continue
            block = []
            for x in visible[i + 1:]:
                if trenner(x) and (not unter(e) and not unter(x) or unter(e)):
                    break
                if not trenner(x):
                    block.append(x.name)
            if block and all(n in weg for n in block):
                leer.add(id(e))
        kopf_weg = False
        for e in visible:
            if trenner(e) and not unter(e):
                kopf_weg = id(e) in leer
            elif unter(e) and kopf_weg:
                leer.add(id(e))
        return [e for e in visible if e.name not in weg and id(e) not in leer]

    def _wi_hidden_now(self) -> set[str]:
        """Versteckte Kleidung (zählt bei „aktiv / gesamt“ nicht mit)."""
        return getattr(self, "_wi_hidden_names", set()) if self._wp_here() else set()

    def _wi_show_all_btn(self):
        knopf = getattr(self, "_wi_btn", None)
        kopf = getattr(self, "_mods_tool_row_layout", None)
        if knopf is None and kopf is not None:
            from PySide6.QtWidgets import QPushButton
            from anvil.core.translator import tr
            knopf = QPushButton(tr("wardrobe.show_all"))
            knopf.setObjectName("bodyBtn")
            knopf.setCheckable(True)
            knopf.setToolTip(tr("wardrobe.ids_show_all_tip"))
            knopf.toggled.connect(self._wi_show_all_toggled)
            knopf.setVisible(False)
            kopf.insertWidget(kopf.count() - 1, knopf)
            self._wi_btn = knopf
        return knopf

    def _wi_show_all_toggled(self, on: bool) -> None:
        self._wi_show_all = bool(on)
        if self._wp_here():
            self._refresh_shared_view()

    def _wi_buttons_refresh(self, hier: bool) -> None:
        knopf = self._wi_show_all_btn()
        if knopf is None:
            return
        from anvil.core.translator import tr
        anzahl = getattr(self, "_wi_hidden", 0)
        knopf.setText(tr("wardrobe.ids_show_all", count=anzahl) if anzahl
                      else tr("wardrobe.show_all"))
        if not hier and knopf.isChecked():
            # Spint verlassen: „Alle zeigen“ lösen, graue eingeschaltete Kleidung aus
            knopf.setChecked(False)
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self._wi_enforce)
        knopf.setVisible(hier and (anzahl > 0 or knopf.isChecked()))

    # ── Rechtsklick „Gehört zu Körper …“ ─────────────────────────────

    def _wi_menu(self, menu, namen: list[str]) -> None:
        from anvil.core.translator import tr
        paths = _active_instance_paths(self)
        daten = I.load(paths.profiles)
        kleidung, zusaetze, eigene = self._wi_clothing(self._wardrobe_settings(), paths)
        namen = [n for n in namen if n in kleidung]
        if not namen:
            return
        unter = menu.addMenu(tr("wardrobe.ids_menu"))
        for tag in self._wi_tags(daten):
            drin = I.members(daten, tag, kleidung, zusaetze, eigene)
            a = unter.addAction(W.BODIES.get(tag, tag))
            a.setCheckable(True)
            a.setChecked(all(n in drin for n in namen))
            a.triggered.connect(lambda an, t=tag: self._wi_set(namen, t, an))

    def _wi_set(self, namen: list[str], tag: str, belongs: bool) -> None:
        paths = _active_instance_paths(self)
        daten = I.load(paths.profiles)
        kleidung, zusaetze, eigene = self._wi_clothing(self._wardrobe_settings(), paths)
        I.set_member(daten, tag, namen, belongs, kleidung, zusaetze, eigene)
        I.save(paths.profiles, daten)
        # Auch „gehört zu einem anderen Körper“ kann sie aus der aktiven ID nehmen
        self._wi_enforce()
        self._refresh_shared_view()

    # ── Umzug aus den alten Körper-Profilen ──────────────────────────

    def _wi_import_own(self, paths, s: dict, kleidung: list[str]) -> None:
        """Beim Anlegen des Spints: welche Kleidung lag in welchem Körper-Profil,
        was war dort an (vor dem Umzug der Besitzer)."""
        owners = mod_owners.load_owners(paths.profiles)
        also = mod_owners.load_also(paths.profiles, owners)
        koerper = self._wardrobe_profile_all_bodies(s)
        quellen = []
        for p in self._wardrobe_profiles():
            if p == WARDROBE:
                continue
            drin = {n for n in kleidung if mod_owners.owns(n, p, owners, also)}
            if not drin:
                continue
            tags = set(koerper.get(p) or ())
            if not tags:
                # Profil ohne Körper (Gameplay & Co.) sagt nichts über die Kleidung
                continue
            quellen.append((p, tags, drin, read_active_mods(paths.profiles / p)))
        daten = I.load(paths.profiles)
        tags = {n: self._wardrobe_tags(n, s)[0] for n in kleidung}
        I.import_profiles(daten, quellen, tags)
        I.save(paths.profiles, daten)
        print(f"[WARDROBE] IDs aus {len(quellen)} Profilen, {len(daten['ask'])} offen", flush=True)

    # ── Fenster „Für welchen Körper?“ ────────────────────────────────

    def _wi_spint_seen(self) -> bool:
        """Spint offen: als Profil oder als Bereich unter der Liste."""
        return self._wp_here() or bool(_main(self, "_wm_open_now", default=False))

    def _wi_ask_later(self) -> None:
        if not _main(self, "_body_on", default=True):
            return
        if getattr(self, "_wi_ask_planned", False) or getattr(self, "_wi_ask_open", False) \
                or not self._wi_spint_seen():
            return
        if not I.load(_active_instance_paths(self).profiles)["ask"]:
            return
        from PySide6.QtCore import QTimer
        self._wi_ask_planned = True
        QTimer.singleShot(600, self._wi_ask)

    def _wi_ask(self) -> None:
        self._wi_ask_planned = False
        if not self._wi_spint_seen() or self._wardrobe_game_running():
            return
        paths = _active_instance_paths(self)
        daten = I.load(paths.profiles)
        kleidung, zusaetze, eigene = self._wi_clothing(self._wardrobe_settings(), paths)
        # Inzwischen erkannte Kleidung nicht mehr fragen
        offen = {m: wo for m, wo in daten["ask"].items() if m in kleidung and not kleidung[m]}
        if not offen:
            if daten["ask"]:
                daten["ask"] = {}
                I.save(paths.profiles, daten)
            return
        from PySide6.QtWidgets import QDialog
        from anvil.core.ui_helpers import _center_on_parent
        from anvil.dialogs.wardrobe_ids_dialog import WardrobeIdsDialog
        namen = {e.name: (e.display_name or e.name) for e in self._current_mod_entries}
        zeilen = [(m, namen.get(m, m), wo) for m, wo in sorted(offen.items())]
        dlg = WardrobeIdsDialog(self, zeilen, [(t, W.BODIES.get(t, t)) for t in self._wi_tags(daten)])
        _center_on_parent(dlg)
        self._wi_ask_open = True
        try:
            ok = dlg.exec() == QDialog.DialogCode.Accepted
            wahl = dlg.choices() if ok else {}
        finally:
            self._wi_ask_open = False
            dlg.deleteLater()
        daten = I.load(paths.profiles)
        for m, tags in wahl.items():
            for t in tags:
                I.set_member(daten, t, [m], True, kleidung, zusaetze, eigene)
        # Einmal gefragt: auch Übersprungenes geht später per Rechtsklick
        daten["ask"] = {}
        I.save(paths.profiles, daten)
        if wahl:
            self._wi_enforce()
            self._refresh_shared_view()
