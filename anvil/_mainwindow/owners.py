"""Hauptfenster: Profile trennen -- jedes Profil zeigt nur seine Mods."""

from __future__ import annotations

from anvil.core import mod_owners
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths


class _ModOwnersMixin:
    def _separation_on(self) -> bool:
        if (self._current_instance_path is None
                or self._current_profile_path is None
                or self._bg3_installer is not None):
            return False
        name = self.instance_manager.current_instance()
        if not name:
            return False
        return mod_owners.separation_enabled(self.instance_manager.load_instance(name))

    def _owner_keep(self) -> set[str]:
        """Frameworks gehoeren keinem Profil -- ihr An/Aus gilt fuers Spiel."""
        return {e.name for e in self._current_mod_entries if e.is_direct_install}

    def _owner_order(self) -> list[str]:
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
            _active_instance_paths(self).profiles, self._owner_order(),
            self._owner_keep())

    def _adopt_new_mods(self) -> None:
        """Neu Installiertes dem aktuellen Profil geben; vorher nie sortiert:
        erst sortieren."""
        if not self._separation_on():
            return
        mod_owners.adopt_new(
            _active_instance_paths(self).profiles, self._owner_order(),
            self._current_profile_path.name, self._owner_keep())

    def _together_fn(self, mit_aktuellem: bool = False):
        """Sind zwei Mods in irgendeinem Profil zusammen an?

        Nur dann aendert ein Tausch ihrer Reihenfolge etwas im Spiel.
        *mit_aktuellem*: auch das aktuelle Profil (Stand im Speicher) -- fuers
        Vorholen vor einen Trenner, das ueber Mods springt, die niemand
        gezogen hat. Das Sicherheitsnetz zaehlt es nicht: dort ordnet der
        Nutzer selbst, und ein ausgeblendetes Preset soll mit seinem Trenner
        wandern.
        """
        from anvil.core.mod_list_io import read_active_mods
        profiles_dir = _active_instance_paths(self).profiles
        an: dict[str, set[str]] = {}
        aktuell = self._current_profile_path.name
        for profil in mod_owners._real_profiles(profiles_dir):
            if profil == aktuell:
                if not mit_aktuellem:
                    continue
                namen = {e.name for e in self._current_mod_entries
                         if e.enabled and not e.is_foreign}
            else:
                namen = read_active_mods(profiles_dir / profil)
            for name in namen:
                an.setdefault(name, set()).add(profil)
        return lambda a, b: bool(an.get(a, set()) & an.get(b, set()))

    def _split_owned(self, visible_entries: list) -> list:
        """Mods anderer Profile aus der Liste nehmen.

        Wie bei Presets und „Aus Default“ bleiben die Eintraege in
        ``_current_mod_entries`` -- nur so behalten sie ihren Platz in der
        modlist.txt.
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
        sichtbar = mod_owners.visible_names(owners, profil, order)
        # Offene Frameworks stehen in jedem Profil -- samt ihrem Trenner
        offen = {e.name for e in visible_entries if e.is_direct_install}
        sichtbar |= offen
        trenner = ""
        for name in order:
            if mod_owners.is_separator(name):
                trenner = name
            elif name in offen and trenner:
                sichtbar.add(trenner)
        geteilt = getattr(self, "_shared_namen", set())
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
        """Wohin Mods aus dem aktuellen Profil wandern koennen."""
        if not self._separation_on():
            return []
        aktuell = self._current_profile_path.name
        if aktuell != mod_owners.DEFAULT_PROFILE:
            return [mod_owners.DEFAULT_PROFILE]
        return [p for p in self._get_profile_list() if p != aktuell]

    def _sharing_would_change(self, vorher: list[str], nachher: list[str]) -> bool:
        """Aendert die neue Reihenfolge, was aus Default geteilt ist?

        In Default ist das gewollt (eine Mod in einen geteilten Trenner
        ziehen), in jedem anderen Profil nicht.
        """
        if self._current_profile_path.name == mod_owners.DEFAULT_PROFILE:
            return False
        from anvil.core import shared_mods
        profiles_dir = _active_instance_paths(self).profiles
        data = shared_mods.load_shared(profiles_dir)
        if not data.separators:
            return False
        ohne = self._shared_exclude()
        # Wie der Abgleich: ohne Frameworks (und fremde Mods stehen nicht drin)
        keep = self._owner_keep()
        vorher = [n for n in vorher if n not in keep]
        nachher = [n for n in nachher if n not in keep]
        for profil in mod_owners._real_profiles(profiles_dir):
            if (set(shared_mods.shared_names(data, profil, vorher, ohne))
                    != set(shared_mods.shared_names(data, profil, nachher, ohne))):
                return True
        return False

    def _keep_group_after_new_separator(self, order: list[str], name: str) -> list[str]:
        """Neuer Trenner mitten in einer Gruppe: Unsichtbares bleibt in ihr."""
        if not self._separation_on() or name not in order:
            return order
        from anvil.core.mod_list_io import keep_hidden_in_group
        pos = order.index(name)
        versteckt = (getattr(self, "_owner_hidden", set())
                     | getattr(self, "_shared_namen", set()))
        return keep_hidden_in_group(order, pos, pos + 1, versteckt,
                                    self._together_fn(mit_aktuellem=True))

    def _move_entries(self, rows: list[int]) -> list:
        return [e for e in (self._entry_for_row(r) for r in rows)
                if e is not None and not e.is_foreign and not e.is_direct_install]

    def _ctx_move_to_profile(self, rows: list[int], ziel: str) -> None:
        if ziel not in self._move_targets():
            return
        eintraege = self._move_entries(rows)
        if not eintraege:
            return
        profiles_dir = _active_instance_paths(self).profiles
        # Der aktuelle Stand muss auf der Platte sein, bevor er umzieht
        self._write_current_modlist()
        verschoben = mod_owners.move(
            profiles_dir, [e.name for e in eintraege], ziel,
            self._owner_order(), self._owner_keep(),
            from_profile=self._current_profile_path.name)
        if not verschoben:
            return
        anzeige = {e.name: e.display_name or e.name
                   for e in self._current_mod_entries}
        namen = ", ".join(anzeige.get(n, n) for n in verschoben[:3])
        if len(verschoben) > 3:
            namen += " …"
        self._log_panel.add_log(
            "info", tr("log.moved_to_profile", names=namen, profile=ziel))
        if len(verschoben) == 1:
            Toast(self, tr("toast.moved_one_to_profile", profile=ziel))
        else:
            Toast(self, tr("toast.moved_to_profile",
                           count=len(verschoben), profile=ziel))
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
            mod_owners.auto_sort(profiles_dir, self._owner_order(),
                                 self._owner_keep())
            self._log_panel.add_log("info", tr("log.profiles_separated"))
        else:
            mod_owners.forget_known(profiles_dir, self._owner_order())
            self._log_panel.add_log("info", tr("log.profiles_joined"))
        self._reload_mod_list()
        self._refresh_profile_counts()
