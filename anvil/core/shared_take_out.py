"""Geteiltes aus einzelnen Profilen wieder herausnehmen.

Eine Mod kommt auf zwei Wegen in ein Profil: einzeln geteilt (``mods``) oder
ueber ihren geteilten Trenner. Fuer den zweiten Weg merkt sich
``exceptions``, in welchen Profilen der Trenner fuer diese Mod nicht gilt.
Beide Funktionen aendern nur *data*; speichern und abgleichen macht der Aufrufer.
"""

from __future__ import annotations

from anvil.core.shared_mods import (
    DEFAULT_PROFILE, SharedMods, is_separator, separator_children, separator_of,
)


def _via_separator(data: SharedMods, name: str, profile: str, order: list[str]) -> bool:
    trenner = separator_of(name, order)
    return bool(trenner) and profile in data.separators.get(trenner, ())


def _set_exception(data: SharedMods, name: str, profile: str, on: bool) -> bool:
    alt = set(data.exceptions.get(name, ()))
    neu = alt | {profile} if on else alt - {profile}
    if neu == alt:
        return False
    if neu:
        data.exceptions[name] = sorted(neu)
    else:
        data.exceptions.pop(name, None)
    return True


def take_out(data: SharedMods, name: str, profile: str, order: list[str]) -> bool:
    """*name* kommt nicht mehr nach *profile* -- egal, auf welchem Weg.

    Ein Trenner nimmt alle Mods unter sich mit, auch die einzeln geteilten.
    True, wenn sich etwas geaendert hat.
    """
    if not profile or profile == DEFAULT_PROFILE:
        return False
    geaendert = False
    if is_separator(name):
        ziele = set(data.separators.get(name, ()))
        if profile not in ziele:
            return False
        data.set_targets(name, ziele - {profile})
        for kind in separator_children(name, order):
            _drop_own(data, kind, profile)
        return True
    geaendert |= _drop_own(data, name, profile)
    if _via_separator(data, name, profile, order):
        geaendert |= _set_exception(data, name, profile, True)
    return geaendert


def _drop_own(data: SharedMods, name: str, profile: str) -> bool:
    ziele = set(data.mods.get(name, ()))
    if profile not in ziele:
        return False
    data.set_targets(name, ziele - {profile})
    return True


def put_back(data: SharedMods, name: str, profile: str, order: list[str]) -> bool:
    """*name* kommt wieder nach *profile*. Liegt eine Mod unter einem dorthin
    geteilten Trenner, faellt nur ihre Ausnahme weg; sonst wird sie einzeln
    geteilt. Ein neu geteilter Trenner bringt die Mods darunter mit, ausser
    den einzeln herausgenommenen."""
    if not profile or profile == DEFAULT_PROFILE:
        return False
    if is_separator(name):
        ziele = set(data.separators.get(name, ()))
        if profile in ziele:
            return False
        data.set_targets(name, ziele | {profile})
        # Ab jetzt regelt der Trenner das Profil: hebt man ihn wieder auf,
        # gehen auch vorher einzeln geteilte Mods darunter aus. Ausnahmen
        # bleiben -- einzeln Herausgenommenes holt man einzeln zurück. Wer
        # einzeln geteilt war, war nicht herausgenommen: seine Ausnahme geht.
        for kind in separator_children(name, order):
            if _drop_own(data, kind, profile):
                _set_exception(data, kind, profile, False)
        return True
    if _via_separator(data, name, profile, order):
        return _set_exception(data, name, profile, False)
    ziele = set(data.mods.get(name, ()))
    if profile in ziele:
        return False
    data.set_targets(name, ziele | {profile})
    return True


def comes_in(data: SharedMods, name: str, profile: str, order: list[str]) -> bool:
    """Ist *name* fuer *profile* geteilt (einzeln oder ueber den Trenner)?"""
    if is_separator(name):
        return profile in data.separators.get(name, ())
    if profile in data.mods.get(name, ()):
        return True
    return (_via_separator(data, name, profile, order)
            and profile not in data.exceptions.get(name, ()))
