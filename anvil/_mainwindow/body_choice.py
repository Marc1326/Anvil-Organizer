"""Körper wählen (Cyberpunk, Kleiderschrank an).

Ein Profil darf mehrere Körper-Mods einer Familie haben (EBB, EBB RB …), an
ist genau eine. Beim Wechsel schaltet Anvil die Kleidung mit
(``core/body_choice.py``). Körper anderer Familien kommen nicht ins
Profil und lassen sich dort nicht anschalten.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog

from anvil.core import body_choice as C
from anvil.core import mod_owners, shared_mods
from anvil.core import wardrobe as W
from anvil.core import wardrobe_addons as A
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist, write_active_mods
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _main, _active_instance_paths


@dataclass
class _ProfileBodies:
    on: set[str] = field(default_factory=set)
    bodies: list[tuple[str, str]] = field(default_factory=list)   # (Mod, Körper)
    clothing: dict[str, set[str]] = field(default_factory=dict)


class _BodyChoiceMixin:

    _body_choice_on_profile_off = True

    # ── Grundlagen ───────────────────────────────────────────────────

    def _body_on(self) -> bool:
        """Körper-Verwaltung: braucht den Kleiderschrank (beim Körperwechsel
        schaltet sie die Kleidung mit), in den Einstellungen abschaltbar."""
        if not self._wardrobe_on():
            return False
        idata = self.instance_manager.load_instance(self._current_instance_path.name) or {}
        return str(idata.get("use_body_management", "true")).strip().lower() in ("true", "1")

    def _body_archives(self):
        index = getattr(self, "_mod_index", None)
        return index.get_archives if index is not None else (lambda _n: {})

    def _body_target_profile(self) -> str:
        """Im Profil: dieses. In Default: das gekoppelte."""
        profil = self._wardrobe_here() or self._coupled_profile()
        return "" if profil == shared_mods.DEFAULT_PROFILE else profil

    def _body_owned(self, profil: str, shared: bool = False) -> list[str]:
        """Eigene Mods des Profils in seiner Reihenfolge (ohne Trenner).
        *shared*: auch aus Default hier eingeschaltete (zählen für Sperre und
        Kleidung, stehen aber nicht im Fenster -- dort wirkt ihr Schalter nicht)."""
        paths = _active_instance_paths(self)
        owners = mod_owners.load_owners(paths.profiles)
        also = mod_owners.load_also(paths.profiles, owners)
        an = read_active_mods(paths.profiles / profil) if shared else set()
        return [n for n in read_profile_modlist(paths.profiles / profil, paths.profiles)
                if not shared_mods.is_separator(n)
                and (mod_owners.owns(n, profil, owners, also)
                     or (n not in owners and n in an))]

    def _body_mod_names(self, profil: str, settings: dict | None = None,
                        only_on: bool = False, shared: bool = True) -> list[str]:
        """Körper-Mods des Profils (Kleidung zählt nie mit). *only_on*: nur
        eingeschaltete."""
        kleidung = (settings or self._wardrobe_settings())["mods"]
        holen = self._body_archives()
        an = read_active_mods(_active_instance_paths(self).profiles / profil) if only_on else None
        return [n for n in self._body_owned(profil, shared)
                if n not in kleidung and W.is_body_mod(n, holen)
                and (an is None or n in an)]

    def _body_same_family(self, bodies: list[tuple[str, str]], on: set[str]):
        """Nur Körper der Familie des eingeschalteten (lag schon vorher eine
        andere Familie im Profil, steht sie nicht zur Wahl)."""
        jetzt = C.active_body(on, bodies)
        fam = W.family_of(dict(bodies).get(jetzt, ""))
        if not fam:
            return bodies
        return [(m, t) for m, t in bodies if m == jetzt or W.family_of(t) in (fam, "")]

    def _body_data(self, profil: str) -> _ProfileBodies:
        paths = _active_instance_paths(self)
        if self._current_profile_path is not None and self._current_profile_path.name == profil:
            self._write_current_modlist()
        s = self._wardrobe_settings()
        holen = self._body_archives()
        reihe = self._body_owned(profil)
        eigene = [n for n in reihe if n not in s["mods"]]
        an = read_active_mods(paths.profiles / profil)
        bodies = W.body_mods(paths.mods, eigene, holen)
        if not (profil == shared_mods.DEFAULT_PROFILE and _main(self, '_main_on', default=False)):
            # Haupt-Profil: in Default liegen alle Körper, jeder ist wählbar
            bodies = self._body_same_family(bodies, an)
        d = _ProfileBodies(on=an, bodies=bodies)
        # Haupt-Mods passen auch auf die Körper ihrer Zusätze hier, Zusätze
        # ohne eigenen Körper wie ihre Haupt-Mod
        hier = set(reihe)
        for n in reihe:
            if n in s["mods"]:
                d.clothing[n] = self._wardrobe_tags_here(n, s, self._wardrobe_tags(n, s)[0], hier)
        return d

    def _body_switch(self, d: _ProfileBodies, chosen: str, saved) -> set[str]:
        """Wie ``C.switch`` -- mit den Zusätzen: eine Haupt-Mod, die selbst nicht
        passt, bleibt nur an, wenn ein passender Zusatz an ist; ein Zusatz nie
        ohne seine Haupt-Mod."""
        s = self._wardrobe_settings()
        tag = dict(d.bodies).get(chosen, "")
        umgedeutet: set[str] = set()
        if saved and s["addons"]:
            # Gemerkt „Haupt-Mod aus“ (passte allein nicht), ihr Zusatz aber an oder
            # (neu, nicht gemerkt) passend: jetzt an
            saved = dict(saved)
            for z, k in s["addons"].items():
                if saved.get(k) is not False or z not in d.clothing:
                    continue
                passt = W.fits(tag, self._wardrobe_addon_bodies(z, s))
                if (saved.get(z) is True and passt is not False) or (z not in saved and passt is True):
                    saved[k] = True
                    umgedeutet.add(k)
        neu = C.switch(d.on, d.bodies, chosen, d.clothing, saved)
        if not s["addons"]:
            return neu
        for kern in umgedeutet:
            # Nur, wenn danach auch ein Zusatz an ist
            if not any(z in neu for z in A.addons_of(s, kern)):
                neu.discard(kern)
        for kern in {k for k in s["addons"].values() if k in neu and k in d.clothing}:
            if W.fits(tag, self._wardrobe_tags(kern, s)[0]) is False and not any(
                    z in neu and W.fits(tag, self._wardrobe_addon_bodies(z, s)) is True
                    for z in A.addons_of(s, kern)):
                neu.discard(kern)
        return neu - {z for z, k in s["addons"].items()
                      if z in neu and k in d.clothing and k not in neu}

    def _body_label(self, name: str) -> str:
        e = next((x for x in self._current_mod_entries if x.name == name), None)
        return (e.display_name or e.name) if e is not None else name

    # ── Fenster ──────────────────────────────────────────────────────

    def _body_choice_on_profile(self, name: str) -> None:
        """Klick aufs Profil: hat es mehrere Körper, gleich fragen -- außer
        es ist mit Default gekoppelt (dann über den Kleiderschrank).
        Nicht, wenn es die Körper-Knöpfe über der Suche gibt."""
        if self._body_choice_on_profile_off and getattr(self, "_body_buttons_head", None) is not None:
            return
        if (not self._body_on() or name == shared_mods.DEFAULT_PROFILE
                or name == self._coupled_profile()):
            return
        paths = _active_instance_paths(self)
        namen = self._body_mod_names(name, shared=False)
        bodies = [(n, W.body_of_mod(paths.mods, n)) for n in namen]
        if len(self._body_same_family(bodies, read_active_mods(paths.profiles / name))) < 2:
            return
        QTimer.singleShot(0, lambda: self._body_choice_open(name))

    def _body_choice_open(self, profil: str = "") -> None:
        from anvil.dialogs.body_choice_dialog import BodyChoiceDialog
        profil = profil or self._body_target_profile()
        if not profil or not self._body_on():
            Toast(self, tr("body_choice.no_profile"))
            return
        if self._wardrobe_game_running():
            Toast(self, tr("body_choice.game_running"))
            return
        d = self._body_data(profil)
        if not d.bodies:
            Toast(self, tr("body_choice.no_bodies", profile=profil))
            return
        if self._body_shared_refused(profil):
            return
        jetzt = C.active_body(d.on, d.bodies) or d.bodies[0][0]
        dlg = BodyChoiceDialog(
            self, profil,
            [(m, f"{W.BODIES.get(t, '?')} – {self._body_label(m)}") for m, t in d.bodies],
            jetzt)
        from anvil.core.ui_helpers import _center_on_parent
        _center_on_parent(dlg)
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted or not dlg.chosen():
                return
            self._body_apply(profil, dlg.chosen())
        finally:
            dlg.deleteLater()

    # ── Wechseln ─────────────────────────────────────────────────────

    def _body_apply(self, profil: str, chosen: str) -> bool:
        """Körper-Mod *chosen* im Profil anschalten, die anderen Körper aus, die
        Kleidung passend dazu."""
        if self._wardrobe_game_running():
            Toast(self, tr("body_choice.game_running"))
            self._refresh_shared_view()
            return False
        d = self._body_data(profil)
        if chosen not in dict(d.bodies):
            self._refresh_shared_view()
            return False
        if self._body_shared_refused(profil):
            # Der geteilte Körper gewinnt: jeder eigene, der an ist, geht aus
            # (sonst wären zwei an -- auch nach „Aktiviere alle“)
            aus = set(self._body_mod_names(profil, only_on=True, shared=False))
            if aus:
                pfad = _active_instance_paths(self).profiles / profil
                write_active_mods(pfad, d.on - aus)
                if self._current_profile_path is not None and self._current_profile_path.name == profil:
                    for e in self._current_mod_entries:
                        if e.name in aus:
                            e.enabled = False
            self._refresh_shared_view()
            return False
        alt = C.active_body(d.on - {chosen}, d.bodies) or (chosen if chosen in d.on else "")
        gemerkt_vorher = self._wardrobe_settings()["choices"].get(profil, {})
        probe = self._body_switch(d, chosen,
                                  gemerkt_vorher.get(chosen) if alt != chosen else None)
        if probe == d.on and not _main(self, "_bl_switch_needed", profil, chosen, default=False):
            # Nichts zu tun (z. B. „Aktiviere alle“ mit dem Körper, der schon an ist)
            self._refresh_shared_view()
            return True
        if getattr(self, "_wr_backup_for", None) != self._current_instance_path:
            fehler = self._wardrobe_backup()
            if fehler:
                self._log_panel.add_log("warning", tr("wardrobe.backup_failed", error=fehler))
                Toast(self, tr("wardrobe.backup_failed", error=fehler))
                self._refresh_shared_view()
                return False
            self._wr_backup_for = self._current_instance_path
        paths = _active_instance_paths(self)
        s = W.load_settings(paths.profiles)
        je = s["choices"].setdefault(profil, {})
        # Gemerkt wird nur Kleidung (ältere Einträge für Haut & Co. fallen weg)
        for k in list(je):
            je[k] = {m: v for m, v in je[k].items() if m in d.clothing}
        if alt and alt != chosen:
            je[alt] = C.remember(d.on, d.clothing)
        gemerkt = je.get(chosen) if alt != chosen else None
        neu = self._body_switch(d, chosen, gemerkt)
        neu = _main(self, '_body_memory_switch', profil, d, alt, chosen, neu, default=neu)
        je[chosen] = C.remember(neu, d.clothing)
        W.save_settings(paths.profiles, s)
        if neu != d.on:
            write_active_mods(paths.profiles / profil, neu)
        if profil == shared_mods.DEFAULT_PROFILE:
            _main(self, "_wp_body_switched", alt, chosen, d.bodies)
        tag = dict(d.bodies)[chosen]
        self._log_panel.add_log("info", tr(
            "body_choice.log", profile=profil, body=W.BODIES.get(tag, chosen),
            on=len(neu - d.on), off=len(d.on - neu)))
        print(f"[BODY] {profil}: {chosen} +{sorted(neu - d.on)} -{sorted(d.on - neu)}", flush=True)
        if self._current_profile_path is not None and self._current_profile_path.name == profil:
            for e in self._current_mod_entries:
                if not e.is_foreign:
                    e.enabled = e.name in neu
        self._refresh_profile_counts()
        self._refresh_shared_view()
        self._schedule_redeploy()
        self._body_buttons_schedule()
        return True

    def _body_after_toggle(self, names, enabled: bool | None) -> bool:
        """Körper-Mod in der Liste angeschaltet: wie ein Wechsel im Fenster
        (der andere Körper geht aus, Kleidung schaltet mit). True: erledigt."""
        # Haupt-Profil: die Körper liegen in Default
        profil = shared_mods.DEFAULT_PROFILE if _main(self, '_body_sleep_on', default=False) else self._wardrobe_here()
        if not enabled or not profil:
            return False
        holen = self._body_archives()
        kleidung = self._wardrobe_settings()["mods"]
        koerper = [n for n in names if n not in kleidung and W.is_body_mod(n, holen)]
        if not koerper:
            return False
        # Mehrere auf einmal an („Aktiviere alle“): an bleibt die oberste
        reihe = self._body_owned(profil)
        koerper.sort(key=lambda n: reihe.index(n) if n in reihe else len(reihe))
        QTimer.singleShot(0, lambda: self._body_apply(profil, koerper[0]))
        return True

    # ── Sperre: nur eine Körper-Familie je Profil ────────────────────

    def _body_shared_refused(self, profil: str) -> bool:
        """Ist ein aus Default geteilter Körper an, muss er erst weg (in Default
        aus oder hier herausnehmen) -- ein Wechsel hier ließe zwei an.
        True: abgelehnt (mit Hinweis)."""
        eigene = set(self._body_mod_names(profil, only_on=True, shared=False))
        geteilt = [n for n in self._body_mod_names(profil, only_on=True) if n not in eigene]
        if not geteilt:
            return False
        Toast(self, tr("body_choice.shared_body", name=self._body_label(geteilt[0])))
        return True

    def _body_family_blocked(self, names, profil: str = "", only_on: bool = False) -> list[str]:
        """Körper-Mods aus *names*, die nicht ins Profil dürfen: dort liegt
        schon ein Körper einer anderen Familie (Default: keine Sperre).
        *only_on*: beim Anschalten zählen nur eingeschaltete -- was schon
        gemischt im Profil liegt, lässt sich so noch abwechselnd nutzen."""
        if not self._body_on():
            return []
        profil = profil or self._wardrobe_here()
        if not profil or profil == shared_mods.DEFAULT_PROFILE:
            return []
        holen = self._body_archives()
        kleidung = self._wardrobe_settings()["mods"]
        neu = [n for n in names if n not in kleidung and W.is_body_mod(n, holen)]
        if not neu:
            return []
        mods_dir = _active_instance_paths(self).mods
        vorhanden = self._body_mod_names(profil, only_on=only_on)
        # Beim Anschalten zählt jeder schon eingeschaltete Körper mit (auch einer,
        # der in *names* steht) -- sonst hinge das Ergebnis an der Reihenfolge
        da = {n: W.body_of_mod(mods_dir, n) for n in vorhanden if only_on or n not in neu}
        gesperrt = []
        for n in neu:
            tag = W.body_of_mod(mods_dir, n)
            andere = {t for m, t in da.items() if m != n and t}
            if W.family_conflict(andere, tag):
                gesperrt.append(n)
            elif tag:
                da[n] = tag
        return gesperrt

    def _body_allowed_on(self, names: list[str], profil: str) -> list[str]:
        """*names* ohne Körper, die im Profil nicht angehen dürfen (mit Hinweis)."""
        gesperrt = self._body_family_blocked(names, profil, only_on=True)
        if gesperrt:
            self._body_family_toast(gesperrt, profil, only_on=True)
        return [n for n in names if n not in gesperrt]

    def _body_arrived(self, profil: str, names) -> None:
        """Körper-Mods kamen ins Profil (verschoben, auch dort): ist dort schon
        ein Körper an, bleiben die neuen aus -- an ist immer nur einer."""
        if not self._body_on() or not profil or profil == shared_mods.DEFAULT_PROFILE:
            return
        neu = set(names)
        koerper = self._body_mod_names(profil, only_on=True)
        if not any(n not in neu for n in koerper):
            return
        aus = {n for n in koerper if n in neu}
        if not aus:
            return
        pfad = _active_instance_paths(self).profiles / profil
        write_active_mods(pfad, read_active_mods(pfad) - aus)
        if self._current_profile_path is not None and self._current_profile_path.name == profil:
            for e in self._current_mod_entries:
                if e.name in aus:
                    e.enabled = False

    def _body_shared_wins(self, profil: str) -> bool:
        """Ist im Profil ein aus Default geteilter Körper an, gewinnt er: eigene
        eingeschaltete Körper gehen aus (sonst wären zwei an). Nach jedem
        Abgleich der geteilten Mods. True: etwas ausgeschaltet."""
        if not self._body_on() or not profil or profil == shared_mods.DEFAULT_PROFILE:
            return False
        alle = set(self._body_mod_names(profil, only_on=True))
        eigene = set(self._body_mod_names(profil, only_on=True, shared=False))
        if not eigene or not (alle - eigene):
            return False
        pfad = _active_instance_paths(self).profiles / profil
        write_active_mods(pfad, read_active_mods(pfad) - eigene)
        self._log_panel.add_log("info", tr("body_choice.shared_in", profile=profil,
                                           names=", ".join(sorted(eigene))))
        return True

    def _body_family_toast(self, names, profil: str = "", only_on: bool = False) -> None:
        """*only_on*: gesperrt beim Anschalten -- genannt werden nur eingeschaltete."""
        profil = profil or self._wardrobe_here()
        mods_dir = _active_instance_paths(self).mods
        da = sorted({W.BODIES.get(W.body_of_mod(mods_dir, n), "?")
                     for n in self._body_mod_names(profil, only_on=only_on) if n not in names})
        Toast(self, tr("body_choice.family_blocked",
                       names=", ".join(self._body_label(n) for n in names[:3]),
                       profile=profil, bodies=", ".join(da)))
