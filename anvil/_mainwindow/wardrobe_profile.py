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
        if neu:
            self._profile_bar.set_profiles(self._get_profile_list(),
                                           active=self._current_profile_path.name)
            _main(self, "_main_rebuild")

    def _wp_create(self, paths, s: dict, kleidung: list[str]) -> None:
        ordner = paths.profiles / WARDROBE
        ordner.mkdir(parents=True, exist_ok=True)
        reihe = read_profile_modlist(paths.profiles / DEFAULT, paths.profiles)
        write_profile_modlist(ordner, reihe, paths.profiles, propagate=False)
        # An: was zum Körper passt; Unbekanntes, wenn es irgendwo im Spiel an war
        body = self._wp_body()
        im_spiel = set()
        for p in main_profile.ranked(paths.profiles):
            im_spiel |= read_active_mods(paths.profiles / p)
        an = set()
        for n in kleidung:
            passt = W.fits(body, self._wardrobe_tags(n, s)[0])
            if passt or (passt is None and n in im_spiel):
                an.add(n)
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
