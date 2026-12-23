"""Hauptfenster: In Default ist nur ein Körper zu sehen (Haupt-Profil).

Alle Körper liegen in Default. In der Liste steht nur der eingeschaltete; die
anderen „schlafen“ und sind nur oben als Knöpfe zu sehen. Ebenso schlafen Mods,
die zu einem anderen Körper gehören (Körper-Gedächtnis). Der Knopf „Alle zeigen“
holt sie in die Liste zurück.
"""

from __future__ import annotations

from anvil.core import body_lists, body_memory, shared_mods
from anvil.core import wardrobe as W
from anvil.core.mod_list_io import read_active_mods
from anvil._mainwindow.helpers import _active_instance_paths, _main

DEFAULT = shared_mods.DEFAULT_PROFILE


class _BodySleepMixin:
    _body_show_all = False

    def _body_sleep_on(self) -> bool:
        return (self._main_on() and self._wardrobe_on()
                and self._current_profile_path is not None
                and self._current_profile_path.name == DEFAULT)

    def _body_memory_mods(self, d) -> list[str]:
        """Was das Gedächtnis merkt: Mods von Default ohne Körper, Kleidung, Trenner."""
        koerper = {m for m, _t in d.bodies}
        # Was in Körper-Listen steht, merken sich die Listen selbst
        koerper |= body_lists.members(body_lists.load(_active_instance_paths(self).profiles))
        return [n for n in self._body_owned(DEFAULT)
                if n not in koerper and n not in d.clothing
                and not n.endswith("separator")]

    def _body_memory_switch(self, profil: str, d, alt: str, chosen: str,
                            neu: set[str]) -> set[str]:
        """Nach dem Körperwechsel in Default: Stand des alten Körpers merken,
        den des neuen zurückholen."""
        if profil != DEFAULT or not self._main_on():
            return neu
        pfad = _active_instance_paths(self).profiles / DEFAULT
        mods = self._body_memory_mods(d)
        gedaechtnis = body_memory.load(pfad)
        # Gemerkt wird der Stand vor dem Wechsel (d.on), nicht der halb umgebaute
        if alt and alt != chosen:
            gedaechtnis[alt] = body_memory.remember(d.on, mods)
        neu, gedaechtnis = body_memory.switch(neu, mods, gedaechtnis, "", chosen)
        body_memory.save(pfad, gedaechtnis)
        return _main(self, "_bl_switched", profil, neu, chosen, default=neu)

    def _body_sleeping(self) -> set[str]:
        """Was in Default gerade schläft (nicht in der Liste steht)."""
        if (not self._body_sleep_on() or self._body_show_all
                or _main(self, "_bl_here", default=False)):
            return set()        # mit Körper-Listen ist alles zu sehen (Marc 23.12.)
        paths = _active_instance_paths(self)
        an = {e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}
        koerper = self._body_mod_names(DEFAULT, shared=False)
        aktiv = next((n for n in koerper if n in an), "")
        schlafend = {n for n in koerper if n not in an}
        gedaechtnis = body_memory.load(paths.profiles / DEFAULT)
        schlafend |= body_memory.sleeping(an, gedaechtnis, aktiv)
        return schlafend

    def _split_sleeping(self, visible_entries: list) -> list:
        schlafend = self._body_sleeping()
        self._sleep_hidden = schlafend
        if not schlafend:
            return visible_entries
        # Wie Mods anderer Profile: unsichtbar, behalten aber ihren Platz
        self._owner_hidden = set(getattr(self, "_owner_hidden", set())) | schlafend
        return [e for e in visible_entries if e.name not in schlafend]

    def _body_show_all_toggled(self, an: bool) -> None:
        self._body_show_all = an
        if self._current_profile_path is not None and self._current_profile_path.name == DEFAULT:
            self._write_current_modlist()
            self._reload_mod_list()

    def _body_active_in_default(self) -> str:
        """Körper (Tag), der in Default an ist."""
        paths = _active_instance_paths(self)
        an = read_active_mods(paths.profiles / DEFAULT)
        for n in self._body_mod_names(DEFAULT, shared=False):
            if n in an:
                return W.body_of_mod(paths.mods, n)
        return ""
