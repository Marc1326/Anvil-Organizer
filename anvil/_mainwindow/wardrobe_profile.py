"""Haupt-Profil: der Kleiderschrank ist ein eigenes, festes Profil ganz unten.

Alle Kleidung gehört dem Profil „Kleiderschrank“ (je Mod genau ein Profil).
Welche an ist, richtet sich nach dem Körper, der in Default an ist; beim
Körperwechsel kommt zurück, was bei diesem Körper zuletzt an war.
"""

from __future__ import annotations

import json

from anvil.core import main_profile, mod_owners
from anvil.core import body_choice as C
from anvil.core import wardrobe as W
from anvil.core import wardrobe_places as P
from anvil.core.mod_list_io import (
    read_active_mods, read_profile_modlist, write_active_mods, write_profile_modlist)
from anvil._mainwindow.helpers import _main, _active_instance_paths

WARDROBE = main_profile.WARDROBE_PROFILE
DEFAULT = mod_owners.DEFAULT_PROFILE


class _WardrobeProfileMixin:

    def _wp_on(self) -> bool:
        return bool(_main(self, "_main_on", default=False)) and self._wardrobe_on()

    def _wp_body(self) -> str:
        """Körper (Tag) des Kleiderschranks = der in Default eingeschaltete."""
        return _main(self, "_body_active_in_default", default="") or ""

    # ── Anlegen und Besitz ───────────────────────────────────────────

    def _wp_ensure(self) -> None:
        """Profil anlegen (einmal, mit Sicherung) und jede Kleidung ihm geben."""
        if not self._wp_on() or self._wardrobe_game_running():
            return
        paths = _active_instance_paths(self)
        s = self._wardrobe_settings()
        kleidung = [n for n in s["mods"] if (paths.mods / n).is_dir()]
        if not kleidung:
            return
        ordner = paths.profiles / WARDROBE
        neu = not ordner.is_dir()
        if neu:
            if getattr(self, "_wr_backup_for", None) != self._current_instance_path:
                fehler = self._wardrobe_backup()
                if fehler:
                    self._log_panel.add_log("warning", f"[WARDROBE] {fehler}")
                    return
                self._wr_backup_for = self._current_instance_path
            self._wp_create(paths, s, kleidung)
        owners = mod_owners.load_owners(paths.profiles)
        dazu = [n for n in kleidung + ([s["separator"]] if s["separator"] else [])
                if owners.get(n) != WARDROBE]
        if dazu:
            for n in dazu:
                owners[n] = WARDROBE
            mod_owners.save_owners(paths.profiles, owners)
            print(f"[WARDROBE] {len(dazu)} in Profil {WARDROBE}", flush=True)
        if neu or not self._wp_has_layout(paths):
            self._wp_layout(paths, s)
            if self._current_profile_path is not None and self._current_profile_path.name == WARDROBE:
                self._wp_marks_refresh()
        else:
            frisch = [n for n in dazu if n in s["mods"]]
            if self._wp_sync(paths, s, frisch) and self._current_profile_path is not None \
                    and self._current_profile_path.name == WARDROBE:
                self._wp_marks_refresh()
        if neu:
            self._profile_bar.set_profiles(self._get_profile_list(),
                                           active=self._current_profile_path.name)
            _main(self, "_main_rebuild")

    def _wp_create(self, paths, s: dict, kleidung: list[str]) -> None:
        ordner = paths.profiles / WARDROBE
        ordner.mkdir(parents=True, exist_ok=True)
        reihe = read_profile_modlist(paths.profiles / DEFAULT, paths.profiles)
        write_profile_modlist(ordner, reihe, paths.profiles, propagate=False)
        # An: wie bisher im gekoppelten Profil (eve) -- gibt es keins: was zum
        # Körper passt, Unbekanntes, wenn es irgendwo im Spiel an war
        daten = self.instance_manager.load_instance(self._current_instance_path.name) or {}
        kopplung = str(daten.get("default_coupling", "") or "")
        if kopplung and (paths.profiles / kopplung).is_dir():
            an = read_active_mods(paths.profiles / kopplung) & set(kleidung)
            self._wp_create_finish(paths, ordner, kleidung, an)
            return
        body = self._wp_body()
        im_spiel = set()
        for p in main_profile.ranked(paths.profiles):
            im_spiel |= read_active_mods(paths.profiles / p)
        an = set()
        for n in kleidung:
            passt = W.fits(body, self._wardrobe_tags(n, s)[0])
            if passt or (passt is None and n in im_spiel):
                an.add(n)
        self._wp_create_finish(paths, ordner, kleidung, an)

    def _wp_create_finish(self, paths, ordner, kleidung: list[str], an: set[str]) -> None:
        write_active_mods(ordner, an)
        reihenfolge = main_profile.profile_order(paths.profiles)
        (paths.profiles / main_profile.ORDER_FILE).write_text(
            json.dumps(main_profile.wardrobe_last(reihenfolge + [WARDROBE]), indent=2),
            encoding="utf-8")
        aktiv = main_profile.load_active(paths.profiles) or [DEFAULT]
        main_profile.save_active(paths.profiles, list(aktiv) + [WARDROBE])
        print(f"[WARDROBE] Profil {WARDROBE} angelegt: {len(kleidung)} Kleidung, {len(an)} an",
              flush=True)

    # ── Körperwechsel ────────────────────────────────────────────────

    def _wp_body_switched(self, alt: str, chosen: str, bodies) -> None:
        """Körper in Default gewechselt: Kleidung im Kleiderschrank mit."""
        if not self._wp_on():
            return
        paths = _active_instance_paths(self)
        ordner = paths.profiles / WARDROBE
        if not ordner.is_dir():
            return
        if self._current_profile_path is not None and self._current_profile_path.name == WARDROBE:
            self._write_current_modlist()
        s = W.load_settings(paths.profiles)
        owners = mod_owners.load_owners(paths.profiles)
        kleidung = {n: self._wardrobe_tags(n, s)[0] for n in s["mods"]
                    if owners.get(n) == WARDROBE}
        an = read_active_mods(ordner)
        koerper = {m for m, _t in bodies}
        from anvil._mainwindow.body_choice import _ProfileBodies
        d = _ProfileBodies(on=an | ({alt} if alt else set()), bodies=list(bodies),
                           clothing=kleidung)
        je = s["choices"].setdefault(WARDROBE, {})
        if alt and alt != chosen:
            je[alt] = C.remember(an, kleidung)
        neu = self._body_switch(d, chosen, je.get(chosen) if alt != chosen else None) - koerper
        je[chosen] = C.remember(neu, kleidung)
        W.save_settings(paths.profiles, s)
        if neu != an:
            write_active_mods(ordner, neu)
            print(f"[WARDROBE] {chosen}: +{len(neu - an)} -{len(an - neu)}", flush=True)
            if self._current_profile_path is not None and self._current_profile_path.name == WARDROBE:
                for e in self._current_mod_entries:
                    if not e.is_foreign:
                        e.enabled = e.name in neu

    # ── Fächer = Trenner im Profil ───────────────────────────────────

    def _wp_here(self) -> bool:
        return (self._wp_on() and self._current_profile_path is not None
                and self._current_profile_path.name == WARDROBE)

    @staticmethod
    def _wp_prefix() -> str:
        from anvil.core.translator import tr
        return f"{tr('wardrobe.title')} - "

    @staticmethod
    def _wp_folder_part(gruppe: str) -> str:
        return P.folder_part(gruppe)

    @staticmethod
    def _wp_parts(s: dict) -> dict[str, str]:
        return P.parts(s)

    @staticmethod
    def _wp_group_of(sep: str, s: dict | None = None) -> str:
        """Fach eines Trenners im Kleiderschrank ("" bei anderen)."""
        return P.group_of(sep, s)

    def _wp_sep_name(self, paths, owners: dict, gruppe: str, unter: bool,
                     s: dict | None = None) -> str:
        """Ordnername des Trenners für ein Fach -- gehört ein gleichnamiger
        einem anderen Profil, bekommt er einen eigenen Namen. "" bei Fehler."""
        endung = "_subseparator" if unter else "_separator"
        teil = (self._wp_parts(s).get(gruppe) if s is not None else None) \
            or self._wp_folder_part(gruppe)
        name = f"{teil}{endung}"
        if (paths.mods / name).is_dir() and owners.get(name, DEFAULT) != WARDROBE:
            name = f"{self._wp_prefix()}{teil}{endung}"
        try:
            (paths.mods / name).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            print(f"[WARDROBE] Trenner {name!r} nicht angelegt: {exc}", flush=True)
            return ""
        owners[name] = WARDROBE
        return name

    def _wp_layout(self, paths, s: dict) -> None:
        """Reihenfolge des Profils: je Fach ein Trenner, Unter-Fächer als
        Unter-Trenner, Zusätze direkt unter ihrer Haupt-Mod."""
        from anvil.core import wardrobe_addons as A
        from anvil.core import wardrobe_groups as G
        ordner = paths.profiles / WARDROBE
        owners = mod_owners.load_owners(paths.profiles)
        je_fach: dict[str, list[str]] = {}
        for gruppe, name in W.ordered_mods(s):
            kern = A.core_of(s, name)
            if (paths.mods / name).is_dir() and not (kern and (paths.mods / kern).is_dir()):
                je_fach.setdefault(gruppe, []).append(name)
        reihe: list[str] = []
        trenner = 0

        def mods(gruppe: str) -> None:
            for n in je_fach.get(gruppe, []):
                if n not in reihe:
                    reihe.append(n)
                reihe.extend(z for z in A.addons_of(s, n)
                             if (paths.mods / z).is_dir() and z not in reihe)

        for haupt, unter in G.tree(s):
            if not je_fach.get(haupt) and not any(je_fach.get(u) for u in unter):
                continue
            sep = self._wp_sep_name(paths, owners, haupt, False, s)
            if sep:
                reihe.append(sep)
                trenner += 1
            mods(haupt)
            for u in unter:
                if je_fach.get(u):
                    sub = self._wp_sep_name(paths, owners, u, True, s)
                    if sub:
                        reihe.append(sub)
                        trenner += 1
                    mods(u)
        reihe += [n for n in s["mods"] if (paths.mods / n).is_dir() and n not in reihe]
        rest = [n for n in read_profile_modlist(ordner, paths.profiles) if n not in reihe
                and n != s["separator"]]
        write_profile_modlist(ordner, reihe + rest, paths.profiles, propagate=False)
        mod_owners.save_owners(paths.profiles, owners)
        self._wp_known_set(paths, s)
        print(f"[WARDROBE] Fächer als Trenner: {trenner}", flush=True)

    def _wp_has_layout(self, paths) -> bool:
        owners = mod_owners.load_owners(paths.profiles)
        alt = self._wardrobe_settings()["separator"]
        reihe = read_profile_modlist(paths.profiles / WARDROBE, paths.profiles)
        return any(self._wp_group_of(n) and owners.get(n) == WARDROBE and n != alt
                   for n in reihe)

    @staticmethod
    def _wp_known_set(paths, s: dict) -> None:
        """Fächer, wie Liste und Daten sie zuletzt gemeinsam hatten (auf der
        Platte -- übersteht einen Neustart)."""
        P.save(paths.profiles, s["mods"])

    @staticmethod
    def _wp_known_get(paths) -> dict | None:
        return P.load(paths.profiles)

    def _wp_rename_blocked(self, old: str, new: str) -> bool:
        """Fach-Trenner umbenennen: gibt es das Fach schon, abbrechen (wie beim
        Umbenennen im alten Bereich). Sonst das alte Fach merken (Filter)."""
        self._wp_rename_from = None
        if not self._wp_on() or not P.is_sep(old):
            return False
        paths = _active_instance_paths(self)
        if mod_owners.load_owners(paths.profiles).get(old) != WARDROBE:
            return False
        s = self._wardrobe_settings()
        alt, neu = P.group_of(old, s), P.bare(new)
        if alt not in s["groups"] or not neu or neu == alt:
            return False
        if neu in s["groups"]:
            from anvil.core.translator import tr
            from anvil.widgets.toast import Toast
            Toast(self, tr("wardrobe.rename_exists", name=neu))
            return True
        self._wp_rename_from = (old, alt)
        return False

    def _wp_renamed(self, old: str, new: str) -> None:
        von = getattr(self, "_wp_rename_from", None)
        self._wp_rename_from = None
        if von and von[0] == old:
            self._wp_filter_rename(von[1], P.bare(new))

    @staticmethod
    def _wp_filter_rename(alt: str, neu: str) -> None:
        """Ein Fach heißt jetzt anders: der Filter zieht mit."""
        from anvil.widgets._mod_list import wardrobe_filter as WF
        f = WF.load()
        if WF.rename_group(f, alt, neu):
            WF.save(f)

    def _wp_after_write(self) -> None:
        if self._wp_here():
            paths = _active_instance_paths(self)
            if self._wp_sync(paths, self._wardrobe_settings(), []):
                self._wp_marks_refresh()

    def _wp_positions(self, reihe: list[str], owners: dict, s: dict) -> dict[str, str]:
        """Fach je Zeile nach ihrer Stelle in der Liste ("" = unter keinem
        Trenner des Kleiderschranks)."""
        fach = ""
        raus = {}
        for n in reihe:
            if n == s["separator"]:
                fach = ""
            elif n.endswith("_separator") or n.endswith("_subseparator"):
                fach = self._wp_group_of(n, s) if owners.get(n) == WARDROBE else ""
            else:
                raus[n] = fach
        return raus

    @staticmethod
    def _wp_is_sep(n: str) -> bool:
        return n.endswith("_separator") or n.endswith("_subseparator")

    def _wp_sync(self, paths, s: dict, neu: list[str]) -> bool:
        """Liste ↔ Fächer. Gezogen unter einen anderen Trenner → anderes Fach;
        per Rechtsklick anderes Fach → die Zeile wandert mit; neue Kleidung
        kommt unter ihr Fach (an, wenn sie zum Körper passt). True: geändert."""
        from anvil.core import wardrobe_addons as A
        from anvil.core import wardrobe_groups as G
        ordner = paths.profiles / WARDROBE
        owners = mod_owners.load_owners(paths.profiles)
        reihe = read_profile_modlist(ordner, paths.profiles)
        vorher = (list(reihe), json.dumps(s, sort_keys=True, default=sorted))
        owners_vorher = dict(owners)
        bekannt = self._wp_known_get(paths)
        stelle = self._wp_positions(reihe, owners, s)
        mit_trenner = {self._wp_group_of(n, s) for n in reihe
                       if owners.get(n) == WARDROBE and n != s["separator"] and self._wp_is_sep(n)}
        # Trenner des Kleiderschranks, deren Fach es nicht gibt: umbenannt oder neu
        for g in sorted(mit_trenner - set(s["groups"])):
            drunter = [n for n in s["mods"] if stelle.get(n) == g and not A.core_of(s, n)]
            if not drunter:
                continue            # leerer Trenner: (noch) kein Fach
            alt = {s["mods"][n] for n in drunter}
            x = next(iter(alt))
            if len(alt) == 1 and x not in mit_trenner and G.rename_group(s, x, g):
                self._wp_filter_rename(x, g)
                if bekannt is not None:
                    bekannt = {m: (g if f == x else f) for m, f in bekannt.items()}
                mit_trenner.discard(x)
            else:
                s["groups"].append(g)
        neu = set(neu)
        platzieren = []
        for n in s["mods"]:
            if not (paths.mods / n).is_dir():
                continue
            hier = stelle.get(n)
            if n in neu or hier is None or (bekannt is not None and n not in bekannt):
                platzieren.append(n)
            elif bekannt is not None and bekannt.get(n) != s["mods"][n]:
                platzieren.append(n)            # Fach per Rechtsklick geändert
            elif A.core_of(s, n):
                if not hier:
                    platzieren.append(n)
            elif hier and hier != s["mods"][n]:
                if s["mods"][n] not in mit_trenner:
                    platzieren.append(n)        # Trenner des Fachs fehlt: neu anlegen
                else:
                    s["mods"][n] = hier         # in der Liste umgezogen
                    if n in s.get("auto", []):
                        s["auto"].remove(n)
            elif not hier:
                platzieren.append(n)
        an = read_active_mods(ordner)
        an_vorher = set(an)
        body = self._wp_body()
        # Haupt-Mods zuerst, damit Zusätze darunter Platz finden
        for n in sorted(platzieren, key=lambda m: bool(A.core_of(s, m))):
            if n in reihe:
                reihe.remove(n)
            self._wp_insert(paths, reihe, owners, s, n)
            if n in neu or (bekannt is not None and n not in bekannt):
                passt = W.fits(body, self._wardrobe_tags(n, s)[0])
                if passt:
                    an.add(n)
                elif passt is False:
                    an.discard(n)
        reihe = self._wp_addons_follow(reihe, s)
        geaendert = (reihe, json.dumps(s, sort_keys=True, default=sorted)) != vorher
        if json.dumps(s, sort_keys=True, default=sorted) != vorher[1]:
            W.save_settings(paths.profiles, s)
        if owners != owners_vorher:
            mod_owners.save_owners(paths.profiles, owners)
        if reihe != vorher[0]:
            write_profile_modlist(ordner, reihe, paths.profiles, propagate=False)
        if an != an_vorher:
            write_active_mods(ordner, an)
            geaendert = True
        self._wp_known_set(paths, s)
        return geaendert

    @staticmethod
    def _wp_addons_follow(reihe: list[str], s: dict) -> list[str]:
        """Zusätze stehen direkt unter ihrer Haupt-Mod (auch wenn die umzog)."""
        from anvil.core import wardrobe_addons as A
        da = set(reihe)
        raus: list[str] = []
        gesehen: set[str] = set()

        def mit(n: str) -> None:
            if n in gesehen:
                return
            gesehen.add(n)
            raus.append(n)
            for z in A.addons_of(s, n):
                if z in da:
                    mit(z)
        for n in reihe:
            kern = A.core_of(s, n)
            if kern and kern in da and kern != n:
                continue
            mit(n)
        raus += [n for n in reihe if n not in gesehen]
        return raus

    def _wp_insert(self, paths, reihe: list[str], owners: dict, s: dict, n: str) -> None:
        """*n* an seinen Platz: unter seine Haupt-Mod (Zusatz), sonst ans Ende
        seines Fachs. Fehlt der Trenner des Fachs, entsteht er an der Stelle,
        an der das Fach in der Reihenfolge der Fächer steht."""
        from anvil.core import wardrobe_addons as A
        from anvil.core import wardrobe_groups as G
        kern = A.core_of(s, n)
        if kern and kern in reihe:
            i = reihe.index(kern) + 1
            while i < len(reihe) and A.core_of(s, reihe[i]) == kern:
                i += 1
            reihe.insert(i, n)
            return
        gruppe = s["mods"].get(n, "")
        stelle = None
        for i, m in enumerate(reihe):
            if owners.get(m) == WARDROBE and m != s["separator"] \
                    and self._wp_group_of(m, s) == gruppe \
                    and (m.endswith("_separator") or m.endswith("_subseparator")):
                stelle = i
                break
        if stelle is None:
            folge = []
            unter_von = {}
            for haupt, unter in G.tree(s):
                folge.append(haupt)
                for u in unter:
                    folge.append(u)
                    unter_von[u] = haupt
            sep = self._wp_sep_name(paths, owners, gruppe or self._wp_prefix().rstrip(" -"),
                                    gruppe in unter_von, s)
            if not sep:
                reihe.append(n)
                return
            spaeter = set(folge[folge.index(gruppe) + 1:]) if gruppe in folge else set()
            stelle = next((i for i, m in enumerate(reihe)
                           if owners.get(m) == WARDROBE and self._wp_group_of(m, s) in spaeter
                           and (m.endswith("_separator") or m.endswith("_subseparator"))),
                          None)
            if stelle is None:
                # hinter das letzte Fach des Kleiderschranks
                stelle = 0
                for i, m in enumerate(reihe):
                    if m in s["mods"] or (owners.get(m) == WARDROBE and self._wp_group_of(m, s)):
                        stelle = i + 1
            reihe.insert(stelle, sep)
        ende = stelle + 1
        while ende < len(reihe) and not (reihe[ende].endswith("_separator")
                                         or reihe[ende].endswith("_subseparator")):
            ende += 1
        reihe.insert(ende, n)

    # ── Liste: Markierungen, Filter ──────────────────────────────────

    def _wp_split(self, visible: list) -> list:
        """Kleidung bleibt in der Liste -- nur im Profil „Kleiderschrank“
        (anderswo liegt keine). Markierungen, Farbe, Filter."""
        s = self._wardrobe_settings()
        kleidung = set(s["mods"])
        for e in self._current_mod_entries:
            e.wr_badge, e.wr_tip, e.wr_misfit, e.wr_fit = "", "", False, False
        if not self._wp_here():
            weg = kleidung | ({s["separator"]} if s["separator"] else set())
            self._wp_buttons_refresh()
            return [e for e in visible if e.name not in weg]
        from anvil.widgets._mod_list import wardrobe_filter as WF
        # der alte Sammel-Trenner hat hier nichts mehr zu tun
        visible = [e for e in visible if e.name != s["separator"]]
        baum, profil, body, hier_tags, pins = self._wardrobe_data(False)
        self._wp_tree = baum
        zeilen = {}
        for z in WF._all_rows(baum):
            zeilen[z["folder"]] = z
        for e in self._current_mod_entries:
            z = zeilen.get(e.name)
            if z is None:
                continue
            e.wr_badge = z.get("bodies") or ""
            teile = [z.get("bodies_tip") or "", z.get("fit_text") or ""]
            e.wr_tip = "\n".join(t for t in teile if t)
            e.wr_misfit = z.get("fit") is False
            e.wr_fit = z.get("fit") is True
        self._wr_misfit = W.unfitting(profil, body, hier_tags, pins)
        f = WF.load()
        if WF.count(f):
            bleibt = {z["folder"] for z in WF._all_rows(WF.apply(baum, f))}
            visible = [e for e in visible if e.name not in kleidung or e.name in bleibt]
            visible = self._wp_drop_empty_seps(visible)
        self._wp_buttons_refresh()
        self._wardrobe_scan()
        return visible

    @staticmethod
    def _wp_drop_empty_seps(visible: list) -> list:
        """Trenner ohne sichtbare Mods darunter weglassen (Filter aktiv):
        erst leere Unter-Trenner, dann leere Trenner."""
        def leer(liste, i, ende) -> bool:
            return i + 1 >= len(liste) or ende(liste[i + 1])

        def ist_trenner(e) -> bool:
            return e.is_separator or getattr(e, "is_subseparator", False)
        ohne_unter = [e for i, e in enumerate(visible)
                      if not (getattr(e, "is_subseparator", False)
                              and leer(visible, i, ist_trenner))]
        def ist_kopf(e) -> bool:
            return e.is_separator and not getattr(e, "is_subseparator", False)
        return [e for i, e in enumerate(ohne_unter)
                if not (ist_kopf(e) and leer(ohne_unter, i, ist_kopf))]

    def _wp_marks_refresh(self) -> None:
        if self._wp_here() and not getattr(self, "_wp_reload_wait", False):
            from PySide6.QtCore import QTimer
            self._wp_reload_wait = True

            def neu():
                self._wp_reload_wait = False
                self._reload_mod_list()
            QTimer.singleShot(0, neu)

    # ── Knöpfe oben (nur im Profil „Kleiderschrank“) ────────────────

    def _wp_buttons(self):
        knoepfe = getattr(self, "_wp_btns", None)
        kopf = getattr(self, "_mods_tool_row_layout", None)
        if knoepfe is None and kopf is not None:
            from PySide6.QtWidgets import QPushButton
            from anvil.core.translator import tr
            neu = QPushButton(tr("wardrobe.rescan"))
            neu.setToolTip(tr("wardrobe.rescan_tip"))
            neu.clicked.connect(lambda _c=False: self._wardrobe_scan(force=True))
            weg = QPushButton()
            weg.setToolTip(tr("wardrobe.unfitting_tip"))
            weg.clicked.connect(lambda _c=False: self._wp_here() and self._wardrobe_unfitting_off())
            filt = QPushButton(tr("wardrobe.filter"))
            filt.setToolTip(tr("wardrobe.filter_tip"))
            filt.setCheckable(True)
            filt.clicked.connect(lambda _c=False: self._wp_open_filter())
            knoepfe = (neu, weg, filt)
            for k in knoepfe:
                k.setObjectName("bodyBtn")
                k.setVisible(False)
                kopf.insertWidget(kopf.count() - 1, k)
            self._wp_btns = knoepfe
        return knoepfe

    def _wp_buttons_refresh(self) -> None:
        knoepfe = self._wp_buttons()
        if knoepfe is None:
            return
        from anvil.core.translator import tr
        from anvil.widgets._mod_list import wardrobe_filter as WF
        hier = self._wp_here() and not getattr(self, "_main_view", False)
        neu, weg, filt = knoepfe
        neu.setVisible(hier)
        neu.setEnabled(getattr(self, "_wr_worker", None) is None)
        anzahl = len(self._wardrobe_unfitting_now()) if hier else 0
        weg.setText(tr("wardrobe.unfitting_button", count=anzahl))
        weg.setVisible(hier and anzahl > 0)
        aktiv = WF.count(WF.load())
        filt.setText(tr("wardrobe.filter_count", count=aktiv) if aktiv else tr("wardrobe.filter"))
        filt.setChecked(bool(aktiv))
        filt.setVisible(hier)
        self._wp_spint_refresh()

    # ── Knopf „Spint“ hinter den Körpern: öffnet das Profil Kleiderschrank ──

    def _wp_spint(self):
        knopf = getattr(self, "_wp_spint_btn", None)
        kopf = getattr(self, "_body_buttons_head", None)
        if knopf is None and kopf is not None:
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QPushButton
            from anvil.core.translator import tr
            knopf = QPushButton(tr("wardrobe.locker"))
            knopf.setObjectName("bodyBtn")
            knopf.setFlat(True)
            knopf.setCheckable(True)
            knopf.setCursor(Qt.CursorShape.PointingHandCursor)
            knopf.setToolTip(tr("wardrobe.locker_tip"))
            knopf.clicked.connect(lambda _c=False: self._wp_spint_open())
            knopf.setVisible(False)
            kopf.addWidget(knopf)
            self._wp_spint_btn = knopf
        return knopf

    def _wp_spint_refresh(self) -> None:
        knopf = self._wp_spint()
        if knopf is None:
            return
        da = (self._wp_on() and self._current_instance_path is not None
              and (_active_instance_paths(self).profiles / WARDROBE).is_dir())
        kopf = self._body_buttons_head
        from PySide6.QtWidgets import QSizePolicy, QSpacerItem
        fest = QSizePolicy.Policy.Fixed
        luecke = getattr(self, "_wp_spint_gap", None)
        if luecke is None:
            luecke = self._wp_spint_gap = QSpacerItem(0, 0, fest, fest)
        # immer gleich hinter den Körpern (und „Alle zeigen“), mit etwas Abstand
        hinter = 2 + len(getattr(self, "_body_buttons", {})) + 1
        if kopf.indexOf(knopf) != hinter + 1 or kopf.indexOf(luecke) != hinter:
            kopf.removeItem(luecke)
            kopf.removeWidget(knopf)
            kopf.insertItem(hinter, luecke)
            kopf.insertWidget(hinter + 1, knopf)
        luecke.changeSize(24 if da else 0, 0, fest, fest)
        kopf.invalidate()
        knopf.setVisible(da)
        knopf.setChecked(da and self._wp_here() and not getattr(self, "_main_view", False))
        bar = getattr(self, "_profile_bar", None)
        if bar is not None and hasattr(bar, "set_hidden_profiles"):
            bar.set_hidden_profiles({WARDROBE} if da else set())

    def _wp_spint_open(self) -> None:
        bar = getattr(self, "_profile_bar", None)
        if self._wp_here() and not getattr(self, "_main_view", False) or bar is None:
            self._wp_spint_refresh()
            return
        bar._select_profile(WARDROBE)
        bar.profile_changed.emit(WARDROBE)
        self._wp_spint_refresh()

    def _wp_open_filter(self) -> None:
        from anvil.widgets._mod_list import wardrobe_filter as WF
        filt = self._wp_buttons()[2]
        f = WF.load()
        filt.setChecked(WF.count(f) > 0)

        def geaendert():
            WF.save(f)
            self._refresh_shared_view()
        menu = WF.build_menu(self, f, WF.options(getattr(self, "_wp_tree", [])), geaendert)
        menu.exec(filt.mapToGlobal(filt.rect().bottomLeft()))
        menu.deleteLater()
        self._wp_buttons_refresh()

    # ── Schalten und Rechtsklick ─────────────────────────────────────

    def _wp_after_toggle(self, names, enabled: bool) -> None:
        """Haupt-Mod aus → ihre Zusätze auch (wie im Kleiderschrank)."""
        if not self._wp_here() or getattr(self, "_wp_toggling", False):
            return
        kleidung = self._wardrobe_settings()["mods"]
        mit = []
        for n in names:
            if n in kleidung:
                mit += self._wardrobe_addons_switch(n, enabled)
        if not mit:
            return
        self._wp_toggling = True
        try:
            self._write_current_modlist()
            self._schedule_redeploy()
            self._wp_marks_refresh()
        finally:
            self._wp_toggling = False

    def _wp_context(self, menu, rows: list[int]) -> bool:
        """Rechtsklick im Profil „Kleiderschrank“: die Einträge des
        Kleiderschranks für die markierte Kleidung. True: erledigt."""
        if not self._wp_here():
            return False
        kleidung = self._wardrobe_settings()["mods"]
        eintraege = [e for e in (self._entry_for_row(r) for r in rows) if e is not None]
        namen = [e.name for e in eintraege if e.name in kleidung]
        if not namen:
            # Trenner hier sind Fächer: „Alles in den Kleiderschrank“ gibt es nicht
            return any(e.is_separator or getattr(e, "is_subseparator", False)
                       for e in eintraege)
        from anvil.core.translator import tr
        menu.addSeparator()
        self._wardrobe_context_fill(menu.addMenu(tr("wardrobe.title")), namen)
        return True
