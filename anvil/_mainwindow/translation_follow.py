"""Übersetzungen folgen ihrer Haupt-Mod (Regel in anvil/core/translation_follow.py)."""

from __future__ import annotations

from anvil.core import mod_owners, shared_mods, shared_take_out
from anvil.core import mod_translations as T
from anvil.core import translation_follow as TF
from anvil.core.mod_list_io import read_active_mods, write_active_mods
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths


class _TranslationFollowMixin:

    def _translation_needs_main(self, name: str) -> bool:
        """Anschalten ohne eingeschaltete Haupt-Mod: Hinweis, True = gesperrt."""
        return bool(self._translations_need_main([name]))

    def _translations_need_main(self, names, also_on=()) -> list[str]:
        """Übersetzungen aus *names*, deren Haupt-Mod aus ist (und nicht in
        *also_on* mit angeht) -- die lassen sich nicht anschalten; ein Hinweis."""
        paare = self._translation_pairs()
        eintraege = {x.name: x for x in self._current_mod_entries}
        # Was mit angeht (auch über eine Kette gemerkter Übersetzungen)
        pfad = getattr(self, "_current_profile_path", None)
        an = {x.name for x in self._current_mod_entries if x.enabled and not x.is_foreign}
        inst = self._current_instance_path
        # Gescheiterte Sicherung: Gemerktes geht vorerst nicht wieder an
        gescheitert = (inst in getattr(self, "_tr_backup_failed", set())
                       and getattr(self, "_tr_backup_for", None) != inst)
        ruht = set() if pfad is None or gescheitert else \
            TF.read_resting(pfad) - getattr(self, "_owner_forbidden", set())
        an, _ = TF.follow(an | set(also_on), paare, ruht)
        gesperrt = [n for n in names if paare.get(n) and paare[n] not in an]
        if gesperrt:
            name, haupt = gesperrt[0], paare[gesperrt[0]]
            e, h = eintraege.get(name), eintraege.get(haupt)
            # Gehört die Haupt-Mod einem anderen Profil, lässt sie sich hier nicht anschalten
            key = ("translation.main_elsewhere"
                   if haupt in getattr(self, "_owner_hidden", set())
                   and haupt not in getattr(self, "_sleep_hidden", set()) else "translation.main_off")
            Toast(self, tr(key, name=(e.display_name or name) if e else name,
                           main=(h.display_name or haupt) if h else haupt))
        return gesperrt

    def _translations_follow_in(self, ordner, paare: dict[str, str],
                                forbidden=frozenset(), vorher=None) -> set[str]:
        """Ein Profil: Übersetzung aus, wenn ihre Haupt-Mod aus ist; mit ihr
        wieder an. Sicherung vor dem ersten Schreiben -- nicht, wenn nur
        zurückgeht, was der Abgleich eben geschrieben hat (*vorher*: An vor dem
        Abgleich). Namen der Übersetzungen, deren An/Aus sich geändert hat."""
        aktiv = read_active_mods(ordner)
        ruht = TF.read_resting(ordner)
        an, ruht_neu = TF.follow(aktiv, paare, ruht)
        # Gehört hier einem anderen Profil: nicht neu merken, nur weil ihre
        # Haupt-Mod hier fehlt (schon Gemerktes bleibt gemerkt)
        fremd = set(forbidden) - ruht
        ruht_neu -= fremd

        def nicht_an(namen):
            # Bleiben aus und gemerkt; was an ihnen hängt (Kette), geht mit aus
            nonlocal an
            an -= namen
            ruht_neu.update(namen)
            an, extra = TF.follow(an, paare, set())
            ruht_neu.update(extra - fremd)

        # Gehört hier einem anderen Profil: nicht anschalten, weiter merken
        nicht_an((an - aktiv) & set(forbidden))
        if an == aktiv and ruht_neu == ruht:
            return set()
        uebers = set(paare)
        nur_zurueck = vorher is not None and an & uebers == vorher & uebers
        if an != aktiv and not nur_zurueck and not self._translation_follow_backup():
            # Ohne Sicherung nur ausschalten -- eine Übersetzung ohne Haupt-Mod
            # bricht das Spiel; wieder an erst nach einer gelungenen _translation_backup
            nicht_an(an - aktiv)
            if an == aktiv and ruht_neu == ruht:
                return set()
        if an != aktiv:
            write_active_mods(ordner, an)
        if ruht_neu != ruht:
            TF.write_resting(ordner, ruht_neu)
        return an ^ aktiv

    def _translation_follow_backup(self) -> bool:
        """Wie _translation_backup; ist sie gescheitert, kein neuer Versuch (und
        keine neue Warnung), bis _translation_backup gelingt (automatisches Verknüpfen,
        Reihenfolge richten beim Laden) oder Anvil neu startet."""
        if getattr(self, "_tr_backup_for", None) == self._current_instance_path:
            return True
        gescheitert = getattr(self, "_tr_backup_failed", None)
        if gescheitert is None:
            gescheitert = self._tr_backup_failed = set()
        if self._current_instance_path in gescheitert:
            return False
        if self._translation_backup("translation.backup_failed_follow"):
            return True
        gescheitert.add(self._current_instance_path)
        return False

    def _translations_unrest(self, names) -> None:
        """Diese Namen sind keine gemerkten Übersetzungen mehr (gelöscht, gelöst)."""
        weg = set(names)
        profiles = _active_instance_paths(self).profiles
        for p in self._get_profile_list():
            ruht = TF.read_resting(profiles / p)
            if ruht & weg:
                TF.write_resting(profiles / p, ruht - weg)

    def _translations_taken_out(self, namen: set[str]):
        """Funktion Profil -> Übersetzungen, die dort einzeln aus Default
        herausgenommen sind, während ihre Haupt-Mod hinkommt."""
        if not namen or not self._shared_available():
            return lambda _p: set()
        profiles = _active_instance_paths(self).profiles
        data = shared_mods.load_shared(profiles)
        paare = self._translation_pairs()
        order = self._shared_order()

        def draussen(profil: str) -> set[str]:
            return {t for t in namen if profil in data.exceptions.get(t, ())
                    and shared_take_out.comes_in(data, T.root_of(t, paare), profil, order)}
        return draussen

    def _translations_forbidden(self, namen: set[str]):
        """Funktion Profil -> Übersetzungen, die dort einem anderen Profil
        gehören (getrennte Profile) -- dieselbe Regel wie enforce_owners --
        oder dort herausgenommen sind."""
        draussen = self._translations_taken_out(namen)
        if not namen or not self._separation_on():
            return draussen
        profiles = _active_instance_paths(self).profiles
        if mod_owners.load_known(profiles) is None:
            return draussen
        owners = mod_owners.load_owners(profiles)
        also = mod_owners.load_also(profiles, owners)
        data = shared_mods.load_shared(profiles)
        order = self._default_order()
        keep = self._owner_keep()

        def verboten(profil: str) -> set[str]:
            geteilt = set(shared_mods.shared_names(data, profil, order, set(owners)))
            return {t for t in namen if t not in keep and t not in geteilt
                    and not mod_owners.owns(t, profil, owners, also)} | draussen(profil)
        return verboten

    def _translations_follow_all(self, vorher=None) -> dict[str, set[str]]:
        """Alle Profile nach der Regel (auch die, die gerade nicht offen sind).
        *vorher*: Stand vor dem Abgleich (_profile_states). {Profil: Namen der
        Übersetzungen, die der Wächter dort umgeschaltet hat}."""
        if not getattr(self, "_current_instance_path", None):
            return {}
        profiles = _active_instance_paths(self).profiles
        paare = self._translation_pairs()
        if not paare:
            # Keine Verknüpfung (mehr) oder abgeschaltet: was gemerkt war, gilt
            # nicht mehr
            for p in self._get_profile_list():
                TF.write_resting(profiles / p, set())
            return {}
        verboten = self._translations_forbidden(set(paare))
        geaendert = {}
        for p in self._get_profile_list():
            alt = (vorher or {}).get(p)
            namen = self._translations_follow_in(profiles / p, paare, verboten(p),
                                                 alt[0] if alt else None)
            if namen:
                geaendert[p] = namen
        return geaendert

    def _translations_net(self, gefolgt: dict, vorher: dict, nachher: dict) -> set[str]:
        """Profile, in denen der Wächter Übersetzungen umgeschaltet hat, die
        jetzt anders stehen als vor dem Abgleich (Abgleich an, Wächter wieder
        aus zählt nicht)."""
        leer = (frozenset(), ())
        return {p for p, namen in gefolgt.items()
                if nachher.get(p, leer)[0] & namen != vorher.get(p, leer)[0] & namen}

    def _translations_followed(self, profiles) -> None:
        """Log-Zeile je Profil, in dem der Wächter wirklich etwas geändert hat;
        Redeploy, wenn das offene dabei ist."""
        for p in sorted(profiles):
            self._log_panel.add_log("info", tr("translation.follow_fixed", profile=p))
        pfad = getattr(self, "_current_profile_path", None)
        if pfad is not None and pfad.name in profiles:
            self._schedule_redeploy()

    def _translations_follow_load(self, linked: bool = False) -> None:
        """Beim Laden ohne Teilen (dann läuft kein Abgleich, der das erledigt)
        oder wenn eben neu verknüpft wurde (der Abgleich lief schon vorher),
        nicht solange das Spiel läuft. Das offene Profil zieht im Speicher mit."""
        if not ((self._shared_available() and not linked) or self._wardrobe_game_running()):
            geaendert = self._translations_follow_all()
            pfad = getattr(self, "_current_profile_path", None)
            if pfad is not None and pfad.name in geaendert:
                self._translations_take_state(set(self._translation_pairs()))
            self._translations_followed(geaendert)
        if linked:
            # _split_shared lief vor dem Verknüpfen
            self._translations_forced()

    def _translations_follow_here(self) -> set[str]:
        """Offenes Profil nach dem Schreiben: Regel anwenden, Einträge und
        Zeilen ziehen mit. Namen der Übersetzungen, die sich geändert haben."""
        pfad = getattr(self, "_current_profile_path", None)
        paare = self._translation_pairs()
        if pfad is None or not paare:
            return set()
        namen = set()
        verboten = (getattr(self, "_owner_forbidden", set())
                    | self._translations_taken_out(set(paare))(pfad.name))
        if self._translations_follow_in(pfad, paare, verboten):
            namen = self._translations_take_state(set(paare))
        self._translations_forced()
        return namen

    def _translations_forced(self) -> None:
        """Geteilt und Haupt-Mod an: erzwungen wie jede geteilte Mod (aus nimmt
        sie heraus); Haupt-Mod aus: nicht."""
        geteilt = getattr(self, "_shared_namen", set())
        if not geteilt:
            return
        an = {e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}
        for t, haupt in self._translation_pairs().items():
            if t in geteilt and haupt in an:
                self._shared_forced.add(t)
            else:
                self._shared_forced.discard(t)

    def _translations_take_state(self, names: set[str]) -> set[str]:
        """An/Aus dieser Übersetzungen von der Platte in Einträge und Zeilen."""
        aktiv = read_active_mods(self._current_profile_path)
        namen = set()
        for e in self._current_mod_entries:
            if e.name in names and not e.is_foreign and e.enabled != (e.name in aktiv):
                e.enabled = e.name in aktiv
                namen.add(e.name)
        model = self._mod_list_view.source_model()
        zeilen = [z for z in model._rows if z.folder_name in namen]
        for z in zeilen:
            z.enabled = z.folder_name in aktiv
        if zeilen:
            model.dataChanged.emit(model.index(0, 0), model.index(
                model.rowCount() - 1, model.columnCount() - 1))
        return namen

    # ── Übersetzung zieht mit ihrer Haupt-Mod um (getrennte Profile) ──

    def _translation_owner_snapshot(self) -> dict[str, frozenset]:
        """{Haupt-Mod: ihre Profile} vor einem Umzug -- danach zieht
        _translations_follow_owner die Übersetzungen nach."""
        if not self._translations_on() or not self._separation_on():
            return {}
        paare = self._translation_pairs()
        if not paare:
            return {}
        profiles = _active_instance_paths(self).profiles
        if mod_owners.load_known(profiles) is None:
            return {}
        owners = mod_owners.load_owners(profiles)
        also = mod_owners.load_also(profiles, owners)
        return {w: frozenset(mod_owners.profiles_of(w, owners, also))
                for w in {T.root_of(t, paare) for t in paare} if w}

    def _with_translations(self, names) -> list[str]:
        """*names* und dahinter die Übersetzungen ihrer Mods -- sie gehen beim
        Teilen und Herausnehmen immer mit (Trenner nehmen sie ohnehin mit)."""
        namen = list(names)
        paare = self._translation_pairs()
        if not paare:
            return namen
        drin = set(namen)
        for t in paare:
            if t not in drin and T.root_of(t, paare) in drin:
                namen.append(t)
                drin.add(t)
        return namen

    def _translations_to_delete(self, deleting, chosen) -> list[str]:
        """Übersetzungen der Mods in *deleting*, die nicht schon gewählt sind
        (*chosen*): fragen, ob sie mit gelöscht werden (Standard: Ja). Die
        Namen, die mitgehen sollen."""
        from PySide6.QtWidgets import QMessageBox
        gewaehlt = set(chosen)
        mit = [t for t in self._with_translations(deleting) if t not in gewaehlt]
        if not mit:
            return []
        anzeige = {e.name: e.display_name or e.name for e in self._current_mod_entries}
        if len(mit) == 1:
            text = tr("dialog.remove_translation_one", name=anzeige.get(mit[0], mit[0]))
        else:
            text = tr("dialog.remove_translation_many", count=len(mit),
                      list="\n".join(f"  • {anzeige.get(t, t)}" for t in mit))
        antwort = QMessageBox.question(
            self, tr("dialog.remove_translation_title"), text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        return mit if antwort == QMessageBox.StandardButton.Yes else []

    def _translations_share_like_main(self) -> bool:
        """Default teilt jede Übersetzung genau wie ihre Haupt-Mod (Ziele und
        Ausnahmen) -- nie einzeln, egal auf welchem Weg geteilt wurde (Fenster,
        Collection, Default für neues Profil, Trennerwechsel). True, wenn sich
        etwas geändert hat (vor dem Abgleich aufrufen)."""
        paare = self._translation_pairs()
        if not paare or not self._shared_available():
            return False
        profiles = _active_instance_paths(self).profiles
        data = shared_mods.load_shared(profiles)
        exclude = self._shared_exclude()
        order = self._shared_order()
        vorher = repr((data.mods, data.exceptions, data.applied))
        for t in paare:
            w = T.root_of(t, paare)
            if not w or t in exclude or w in exclude:
                continue
            # Selbst herausgenommen (Ausnahme der Übersetzung) bleibt draußen --
            # solange ihre Haupt-Mod dorthin kommt; sonst ist die Ausnahme hinfällig
            eigen = {p for p in data.exceptions.get(t, ())
                     if shared_take_out.comes_in(data, w, p, order)}
            # Von der Haupt-Mod nur Ausnahmen, die wirklich wirken (alte bleiben
            # stehen, wenn ihr Trenner nicht mehr geteilt ist)
            wirkt = {p for p in data.exceptions.get(w, ())
                     if not shared_take_out.comes_in(data, w, p, order)}
            aus = wirkt | eigen
            data.set_targets(t, [p for p in data.targets(w) if p not in eigen])
            if aus:
                data.exceptions[t] = sorted(aus)
            else:
                data.exceptions.pop(t, None)
        # Ist die Haupt-Mod in einem Profil selbst an (nicht aus Default), gilt
        # dort auch die Übersetzung als eigen -- sonst schaltete der Abgleich sie
        # aus, sobald sie nicht mehr über ihren alten Trenner geteilt ist
        for p, gemerkt in list(data.applied.items()):
            drin = set(gemerkt)
            # (an oder aus: aus ruht sie dort mit ihr)
            weg = {t for t in paare if t in drin and T.root_of(t, paare) not in drin}
            if weg:
                rest = sorted(drin - weg)
                if rest:
                    data.applied[p] = rest
                else:
                    del data.applied[p]
        if repr((data.mods, data.exceptions, data.applied)) == vorher:
            return False
        return shared_mods.save_shared(profiles, data)

    def _translation_back_in(self, t: str) -> bool:
        """Hier einzeln herausgenommene Übersetzung wieder anschalten: ihre
        Ausnahme fällt weg, wenn ihre Haupt-Mod hierher geteilt ist."""
        paare = self._translation_pairs()
        if t not in paare or not self._shared_available():
            return False
        profil = self._shared_profile()
        profiles = _active_instance_paths(self).profiles
        data = shared_mods.load_shared(profiles)
        if profil not in data.exceptions.get(t, ()):
            return False
        if not shared_take_out.comes_in(data, T.root_of(t, paare), profil, self._shared_order()):
            return False
        rest = [p for p in data.exceptions[t] if p != profil]
        if rest:
            data.exceptions[t] = rest
        else:
            del data.exceptions[t]
        if not shared_mods.save_shared(profiles, data):
            return False
        getattr(self, "_owner_forbidden", set()).discard(t)
        self._sync_shared_mods()
        self._shared_namen = set(shared_mods.shared_names(
            data, profil, self._shared_order(), self._shared_exclude()))
        self._translations_forced()
        self._refresh_shared_view()
        return True

    def _translation_alone_hint(self, moved, profile: str) -> None:
        """Eine Übersetzung kam ohne ihre Haupt-Mod in *profile*, und die liegt
        dort nicht: Hinweis, dort bleibt sie aus."""
        paare = self._translation_pairs()
        if not paare or not self._separation_on():
            return
        anzeige = {e.name: e.display_name or e.name for e in self._current_mod_entries}
        dort = self._translation_pairs_in()(profile)
        for t in moved:
            wurzel = T.root_of(t, paare) if t in paare else ""
            # Liegt die Haupt-Mod dort (eigen oder aus Default geteilt), ist alles gut
            if wurzel and t not in dort:
                Toast(self, tr("translation.alone_main_elsewhere",
                               name=anzeige.get(t, t), main=anzeige.get(wurzel, wurzel),
                               profile=profile))
                return

    def _translations_follow_owner(self, vorher: dict) -> list[str]:
        """Haupt-Mods, die seit *vorher* (_translation_owner_snapshot) in
        andere Profile gekommen sind: ihre Übersetzungen kommen in genau
        dieselben Profile. Wo sie wegfällt, ist sie aus; wo sie neu ist, ist
        sie an, wenn sie vorher an (oder gemerkt) war und die Haupt-Mod dort an
        ist -- sonst gemerkt, damit sie mit der Haupt-Mod angeht. Danach steht
        sie dort direkt über ihr. Namen der umgezogenen Übersetzungen."""
        if not vorher:
            return []
        profiles = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles)
        also = mod_owners.load_also(profiles, owners)
        known = mod_owners.load_known(profiles)
        paare = self._translation_pairs()
        aktiv_cache: dict[str, set[str]] = {}
        ruht_cache: dict[str, set[str]] = {}

        def aktiv(p: str) -> set[str]:
            if p not in aktiv_cache:
                aktiv_cache[p] = read_active_mods(profiles / p)
            return aktiv_cache[p]

        def ruht(p: str) -> set[str]:
            if p not in ruht_cache:
                ruht_cache[p] = TF.read_resting(profiles / p)
            return ruht_cache[p]

        gezogen: list[str] = []
        for t in paare:
            wurzel = T.root_of(t, paare)
            if not wurzel or wurzel not in vorher:
                continue
            ziel = mod_owners.profiles_of(wurzel, owners, also)
            alt = mod_owners.profiles_of(t, owners, also)
            if ziel == set(vorher[wurzel]) or ziel == alt:
                continue
            gewollt = any(t in aktiv(p) or t in ruht(p) for p in alt if (profiles / p).is_dir())
            if wurzel in owners:
                owners[t] = owners[wurzel]
            else:
                owners.pop(t, None)
            if wurzel in also:
                also[t] = list(also[wurzel])
            else:
                also.pop(t, None)
            if known is not None:
                known.add(t)
            for p in alt - ziel:
                aktiv(p).discard(t)
                ruht(p).discard(t)
            for p in ziel - alt:
                if not gewollt:
                    continue
                if wurzel in aktiv(p):
                    aktiv(p).add(t)
                else:
                    ruht(p).add(t)
            gezogen.append(t)
        if not gezogen:
            return []
        if not mod_owners.save_owners(profiles, owners, known=known, also=also):
            Toast(self, tr("toast.shared_save_failed"))
            return []
        for p, namen in aktiv_cache.items():
            if namen != read_active_mods(profiles / p):
                write_active_mods(profiles / p, namen)
        for p, namen in ruht_cache.items():
            if namen != TF.read_resting(profiles / p):
                TF.write_resting(profiles / p, namen)
        # Teilen wie die Haupt-Mod (Ziele, Ausnahmen, von Default angeschaltet):
        # sonst bliebe die Übersetzung allein geteilt -- oder der Abgleich
        # schaltete sie aus, wo ihre Haupt-Mod an bleibt
        data = shared_mods.load_shared(profiles)
        vorher_json = repr((data.mods, data.exceptions, data.applied))
        for t in gezogen:
            w = T.root_of(t, paare)
            data.set_targets(t, data.targets(w))
            if w in data.exceptions:
                data.exceptions[t] = list(data.exceptions[w])
            else:
                data.exceptions.pop(t, None)
            for p, gemerkt in list(data.applied.items()):
                rest = [n for n in gemerkt if n != t] + ([t] if w in gemerkt else [])
                if rest:
                    data.applied[p] = sorted(rest)
                else:
                    del data.applied[p]
        geaendert = repr((data.mods, data.exceptions, data.applied)) != vorher_json
        if geaendert:
            shared_mods.save_shared(profiles, data)
        anzeige = {e.name: e.display_name or e.name for e in self._current_mod_entries}
        self._log_panel.add_log("info", tr(
            "translation.moved_with_main",
            names=", ".join(anzeige.get(t, t) for t in gezogen[:3]) + (" …" if len(gezogen) > 3 else "")))
        self._translations_fix_profiles()
        return gezogen
