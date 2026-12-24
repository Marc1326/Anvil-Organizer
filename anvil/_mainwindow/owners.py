"""Hauptfenster: Profile trennen -- jedes Profil zeigt nur seine Mods."""

from __future__ import annotations

from anvil.core import body_lists, mod_owners
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _main, _active_instance_paths


class _ModOwnersMixin:
    def _separation_on(self) -> bool:
        if (self._current_instance_path is None
                or self._current_profile_path is None
                or self._bg3_installer is not None):
            return False
        # Der geladene Pfad, nicht .current: beim Spielwechsel steht dort
        # noch das alte Spiel, bis das neue fertig geladen ist
        return mod_owners.separation_enabled(
            self.instance_manager.load_instance(self._current_instance_path.name))

    def _owner_keep(self) -> set[str]:
        """Frameworks gehoeren keinem Profil -- ihr An/Aus gilt fuers Spiel."""
        return {e.name for e in self._current_mod_entries if e.is_direct_install}

    def _owner_order(self) -> list[str]:
        """Reihenfolge des aktuellen Profils (was unter welchem Trenner steht)."""
        return [e.name for e in self._current_mod_entries if not e.is_foreign]

    def _shared_exclude(self) -> set[str]:
        """Was nicht mehr Default gehoert, teilt Default auch nicht."""
        if not self._separation_on():
            return set()
        return set(mod_owners.load_owners(_active_instance_paths(self).profiles))

    def _enforce_owners(self) -> set[str]:
        """Fremde Mods in allen Profilen ausschalten (nur bei Trennung)."""
        if not self._separation_on():
            return set()
        return mod_owners.enforce_owners(
            _active_instance_paths(self).profiles, self._default_order(),
            self._owner_keep())

    def _adopt_new_mods(self) -> None:
        """Neu Installiertes dem aktuellen Profil geben; vorher nie sortiert:
        erst sortieren."""
        if not self._separation_on():
            return
        mod_owners.adopt_new(
            _active_instance_paths(self).profiles, self._default_order(),
            self._current_profile_path.name, self._owner_keep())

    def _together_fn(self):
        """Sind zwei Mods im aktuellen Profil (Stand im Speicher) zusammen an?

        Nur dann aendert ein Tausch ihrer Reihenfolge etwas im Spiel. Die
        anderen Profile haben ihre eigene Reihenfolge -- ein Zug hier
        aendert an ihnen nichts.
        """
        an = {e.name for e in self._current_mod_entries
              if e.enabled and not e.is_foreign}
        return lambda a, b: a in an and b in an

    def _split_owned(self, visible_entries: list) -> list:
        """Mods anderer Profile aus der Liste nehmen.

        Wie bei Presets bleiben die Eintraege in ``_current_mod_entries`` --
        nur so behalten sie ihren Platz in der modlist.txt des Profils.
        """
        self._owner_hidden: set[str] = set()
        self._owner_block: set[str] = set()
        self._owner_forbidden: set[str] = set()
        if not self._separation_on():
            return visible_entries
        profiles_dir = _active_instance_paths(self).profiles
        order = self._owner_order()
        keep = self._owner_keep()
        profil = self._current_profile_path.name
        owners = mod_owners.load_owners(profiles_dir)
        sichtbar = mod_owners.visible_names(
            owners, profil, order, mod_owners.load_also(profiles_dir, owners))
        # Geteiltes aus Default steht in seinen Zielprofilen -- samt Trenner
        geteilt = getattr(self, "_shared_namen", set())
        trenner = ""
        for name in order:
            if mod_owners.is_separator(name):
                trenner = name
            elif not trenner:
                continue
            elif name in geteilt and mod_owners.owner_of(trenner, owners) in (
                    mod_owners.DEFAULT_PROFILE, profil):
                # Der Trenner eines anderen Profils bleibt unsichtbar
                sichtbar.add(trenner)
        if profil != mod_owners.DEFAULT_PROFILE and _main(self, "_main_on", default=False):
            # Haupt-Profil: Profile sind getrennt -- ein fremder Trenner ist
            # hier keine Überschrift, eigene Mods stehen unter eigenen Trennern
            sichtbar = {n for n in sichtbar if not mod_owners.is_separator(n)
                        or mod_owners.owner_of(n, owners) == profil}
        self._owner_hidden = {
            n for n in order if n not in sichtbar and n not in geteilt}
        self._owner_block = mod_owners.hidden_separator_blocks(
            self._owner_hidden, order)
        self._owner_forbidden = {
            n for n in self._owner_hidden
            if not mod_owners.is_separator(n) and n not in keep}
        # Die Datei kann schon stimmen, die Eintraege im Speicher noch nicht
        for e in self._current_mod_entries:
            if e.name in self._owner_forbidden:
                e.enabled = False
        return [e for e in visible_entries if e.name not in self._owner_hidden]

    # ── Verschieben per Rechtsklick ───────────────────────────────

    def _move_targets(self) -> list[str]:
        """Wohin Mods aus dem aktuellen Profil wandern koennen.

        Default zuerst -- auch aus einem anderen Profil direkt in ein drittes
        (falsch abgelegt), ohne Umweg ueber Default.
        """
        if not self._separation_on():
            return []
        aktuell = self._current_profile_path.name
        andere = [p for p in self._get_profile_list()
                  if p not in (aktuell, mod_owners.DEFAULT_PROFILE)]
        if aktuell == mod_owners.DEFAULT_PROFILE:
            return andere
        return [mod_owners.DEFAULT_PROFILE] + andere

    def _move_separator_targets(self, ziel: str) -> list[tuple[str, str]]:
        """Trenner, die im Zielprofil zu sehen sind: (Ordnername, Anzeige)."""
        from anvil.core import shared_mods
        from anvil.core.mod_list_io import read_profile_modlist, separator_label
        from anvil.core.profile_move import visible_separators
        profiles_dir = _active_instance_paths(self).profiles
        liste = read_profile_modlist(profiles_dir / ziel, profiles_dir)
        owners = mod_owners.load_owners(profiles_dir)
        geteilt: set[str] = set()
        if ziel != mod_owners.DEFAULT_PROFILE:
            geteilt = set(shared_mods.shared_names(
                shared_mods.load_shared(profiles_dir), ziel,
                self._shared_order(), self._shared_exclude()))
        namen = visible_separators(
            owners, ziel, liste, mod_owners.load_also(profiles_dir, owners),
            shared=geteilt)
        kleiderschrank = self._wardrobe_separator()
        from anvil.core.subseparators import number_duplicates
        namen = [n for n in namen if n != kleiderschrank]
        # Gleichnamige Trenner unterscheidbar: „HUD (2)“
        return list(zip(namen, number_duplicates([separator_label(n) for n in namen])))

    def _keep_group_after_new_separator(self, order: list[str], name: str) -> list[str]:
        """Neuer Trenner mitten in einer Gruppe: Unsichtbares bleibt in ihr."""
        if not self._separation_on() or name not in order:
            return order
        from anvil.core.mod_list_io import keep_hidden_in_group
        pos = order.index(name)
        return keep_hidden_in_group(order, pos, pos + 1,
                                    getattr(self, "_owner_hidden", set()),
                                    self._together_fn())

    def _move_entries(self, rows: list[int]) -> list:
        # Aus Default Geteiltes gehoert Default -- verschieben geht nur dort
        zeilen = self._mod_list_view.source_model()._rows
        geteilt = {zeilen[r].folder_name for r in rows
                   if 0 <= r < len(zeilen) and getattr(zeilen[r], "is_shared", False)}
        eintraege = [e for e in (self._entry_for_row(r) for r in rows)
                     if e is not None and not e.is_foreign and not e.is_direct_install
                     and e.name not in geteilt]
        if not eintraege or self._in_default_profile():
            return eintraege
        # Nur anbieten, was wirklich wandert: Eigenes oder ein Trenner mit
        # eigenen Mods darunter (ein Default-Trenner ueber Geteiltem nicht)
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        aktuell = self._current_profile_path.name
        kinder = mod_owners._children(self._owner_order())
        from anvil.core.subseparators import children_map
        kinder.update(children_map(self._owner_order()))

        def eigen(name):
            return mod_owners.owns(name, aktuell, owners, also)

        return [e for e in eintraege
                if eigen(e.name) or ((e.is_separator or getattr(e, "is_subseparator", False)) and any(
                    eigen(k) for k in kinder.get(e.name, ())))]

    def _body_names_in(self, names) -> set[str]:
        from anvil.core import wardrobe as W
        kleidung = self._wardrobe_settings()["mods"]
        holen = self._body_archives()
        return {n for n in names if n not in kleidung and W.is_body_mod(n, holen)}

    def _ctx_move_to_profile(self, rows: list[int], ziel: str,
                             trenner: str | None = None) -> None:
        """*trenner*: im Ziel ans Ende seiner Gruppe statt an dieselbe
        Stelle wie hier. Ein mitwandernder Trenner nimmt immer seinen Platz mit."""
        if ziel not in self._move_targets():
            return
        eintraege = self._move_entries(rows)
        if not eintraege:
            return
        if any(e.is_separator for e in eintraege):
            trenner = None
        # Körper einer anderen Familie kommen nicht ins Profil (auch nicht mit ihrem Trenner)
        mit = {e.name for e in eintraege}
        kinder_aller = mod_owners._children(self._owner_order())
        from anvil.core.subseparators import children_map
        for trenner, kinder in children_map(self._owner_order()).items():
            kinder_aller.setdefault(trenner, [])
            kinder_aller[trenner] = list(kinder_aller[trenner]) + list(kinder)
        for e in eintraege:
            if e.is_separator or getattr(e, "is_subseparator", False):
                mit.update(kinder_aller.get(e.name, ()))
        gesperrt = self._body_family_blocked(sorted(mit), ziel)
        bleibt = set()
        if ziel != mod_owners.DEFAULT_PROFILE and _main(self, "_body_sleep_on", default=False):
            # Haupt-Profil: Körper wohnen in Default und bleiben dort
            bleibt = set(gesperrt) | self._body_names_in(mit)
            # Mods aus Körper-Listen sind in Default nicht zu sehen: nur einzeln
            # gewählt ziehen sie um, nie still mit ihrem Trenner
            listen = body_lists.members(body_lists.load(_active_instance_paths(self).profiles))
            bleibt |= (listen & mit) - {e.name for e in eintraege}
            eintraege = [e for e in eintraege if e.name not in bleibt]
            if not eintraege:
                return
        elif gesperrt:
            self._body_family_toast(gesperrt, ziel)
            return
        profiles_dir = _active_instance_paths(self).profiles
        # Der aktuelle Stand muss auf der Platte sein, bevor er umzieht
        self._write_current_modlist()
        from anvil.core.mod_list_io import (
            place_like, read_active_mods, read_profile_modlist,
            write_profile_modlist)
        from anvil.core.profile_move import place_in_group
        ziel_pfad = profiles_dir / ziel
        # Was im Ziel schon an ist (z. B. aus Default geteilt), behaelt dort
        # seinen Platz -- sonst aenderte sich die Ladereihenfolge im Ziel
        an_vorher = read_active_mods(ziel_pfad)
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        # Liegt sie im Ziel schon, behaelt sie dort ihren eigenen Platz --
        # auch, wenn sie mit ihrem Trenner kommt
        schon_da = {n for n in self._owner_order()
                    if mod_owners.owns(n, ziel, owners, also)}
        # Nach Default erst, wenn sie nur noch in einem Profil liegt
        mehrfach = []
        if ziel == mod_owners.DEFAULT_PROFILE:
            kinder = mod_owners._children(self._owner_order())
            from anvil.core.subseparators import children_map
            kinder.update(children_map(self._owner_order()))
            betroffen = {e.name for e in eintraege}
            for e in eintraege:
                if e.is_separator or getattr(e, "is_subseparator", False):
                    betroffen.update(kinder.get(e.name, ()))
            anzeige = {e.name: e.display_name or e.name
                       for e in self._current_mod_entries}
            aktuell = self._current_profile_path.name
            mehrfach = [anzeige.get(n, n) for n in self._owner_order()
                        if n in betroffen and not mod_owners.is_separator(n)
                        and mod_owners.owns(n, aktuell, owners, also)
                        and len(mod_owners.profiles_of(n, owners, also)) > 1]
        # Übersetzungen ziehen mit ihrer Haupt-Mod um (nach dem Verschieben)
        tr_vorher = self._translation_owner_snapshot()
        verschoben = mod_owners.move(
            profiles_dir, [e.name for e in eintraege], ziel,
            self._owner_order(), self._owner_keep() | bleibt,
            from_profile=self._current_profile_path.name,
            shared_order=self._default_order())
        if mehrfach:
            Toast(self, tr("toast.multi_not_to_default",
                           names=", ".join(mehrfach[:3])
                           + (" …" if len(mehrfach) > 3 else "")))
        if not verschoben:
            return
        # Im Zielprofil an derselben Stelle wie hier -- sonst stuende es dort
        # oben (neu) bzw. unten (Trenner), mit anderer Ladereihenfolge und
        # ohne den Zielpfad seines Trenners
        liste = read_profile_modlist(ziel_pfad, profiles_dir)
        neu = [n for n in verschoben if n not in an_vorher and n not in schon_da]
        if trenner and trenner in liste:
            menge = set(neu)
            liste = place_in_group(
                liste, [n for n in self._owner_order() if n in menge], trenner,
                self._owner_order())
        else:
            liste = place_like(liste, self._owner_order(), neu, an_vorher)
        write_profile_modlist(ziel_pfad, liste, profiles_dir, propagate=False)
        self._translations_follow_owner(tr_vorher)
        self._translation_alone_hint(verschoben, ziel)
        self._body_arrived(ziel, verschoben)
        anzeige = {e.name: e.display_name or e.name
                   for e in self._current_mod_entries}
        namen = ", ".join(anzeige.get(n, n) for n in verschoben[:3])
        if len(verschoben) > 3:
            namen += " …"
        ziel_text = _main(self, "_main_profile_label", ziel, default=ziel)
        self._log_panel.add_log(
            "info", tr("log.moved_to_profile", names=namen, profile=ziel_text))
        if mehrfach:
            pass  # der Hinweis oben ist wichtiger
        elif len(verschoben) == 1:
            Toast(self, tr("toast.moved_one_to_profile", profile=ziel_text))
        else:
            Toast(self, tr("toast.moved_to_profile",
                           count=len(verschoben), profile=ziel_text))
        self._reload_mod_list()
        self._refresh_profile_counts()
        self._schedule_redeploy()

    # ── Schalter in den Einstellungen ─────────────────────────────

    def _apply_separation_change(self, war_an: bool) -> None:
        """Nach den Einstellungen: Trennung ein- oder ausgeschaltet."""
        jetzt = self._separation_on()
        if jetzt == war_an or self._current_instance_path is None:
            return
        profiles_dir = _active_instance_paths(self).profiles
        if jetzt:
            # Erst sichern, was gerade an ist -- danach sortieren
            self._write_current_modlist()
            mod_owners.auto_sort(profiles_dir, self._default_order(),
                                 self._owner_keep())
            self._log_panel.add_log("info", tr("log.profiles_separated"))
        else:
            mod_owners.forget_known(profiles_dir, self._default_order())
            self._log_panel.add_log("info", tr("log.profiles_joined"))
        self._reload_mod_list()
        self._refresh_profile_counts()
        self._coupling_after_separation(war_an)
