"""Fenster „Default für neues Profil“: was ein Profil beim ersten Koppeln aus Default bekommt.

Gespeichert wird wie beim Rechtsklick „In Profilen aktivieren“ -- kein neues Format:
ganzer Trenner an -> Trenner geteilt, einzelne Mod darunter aus -> Ausnahme,
einzelne Mod an unter nicht geteiltem Trenner -> einzeln geteilt.
"""

from __future__ import annotations

from anvil.core import shared_mods, subseparators
from anvil.core.shared_mods import SharedMods


def needs_intro(data: SharedMods, profile: str) -> bool:
    return bool(profile) and profile != shared_mods.DEFAULT_PROFILE and profile in data.fresh


def template_on(data: SharedMods, template: str, order: list[str], exclude=frozenset()) -> set[str]:
    """Was im Vorlage-Profil aus Default kommt (eingestellt, unabhängig vom Schalter in Default)."""
    if not template:
        return set()
    return set(shared_mods.shared_names(data, template, order, exclude, switched=False))


def _clear(data: SharedMods, profile: str, keep=frozenset()) -> None:
    for table in (data.mods, data.separators, data.exceptions):
        for name in list(table):
            if name in keep:
                continue
            rest = [p for p in table[name] if p != profile]
            if rest:
                table[name] = rest
            else:
                del table[name]


def _add(table: dict[str, list[str]], name: str, profile: str) -> None:
    table[name] = sorted({*table.get(name, []), profile})


def apply_choice(data: SharedMods, profile: str, order: list[str], chosen: set[str],
                 exclude=frozenset(), default_on: set[str] | None = None) -> None:
    """Schreibt die Auswahl *chosen* (Namen, die im Profil an sein sollen) für *profile*.

    Was in Default aus ist, kommt ohnehin nicht -- es folgt seinem Trenner und
    bekommt keine Ausnahme. Unter einem Trenner, bei dem mindestens die Hälfte
    an ist, wird der Trenner geteilt (Rest als Ausnahme), sonst jede Mod einzeln.
    Gleiche Wirkung, aber weniger Einträge.
    """
    def counts(name: str) -> bool:
        if default_on is None:
            return True
        if subseparators.is_subseparator(name):
            # Zaehlt nur mit, wenn darunter etwas an ist (oder er leer ist)
            kinder = subseparators.sub_children(name, order)
            return not kinder or any(k in default_on for k in kinder)
        return name in default_on

    # Was in Default aus ist, steht im Fenster gar nicht zur Wahl: seine
    # Eintraege bleiben, wie sie sind
    _clear(data, profile, {n for n in order if not shared_mods.is_separator(n) and not counts(n)})
    sep = ""
    blocks: dict[str, list[str]] = {}
    for name in order:
        if shared_mods.is_separator(name):
            # Auch ein fremder Trenner beendet den Block davor -- seine Mods
            # gehoeren nicht zum Trenner darueber
            sep = name
            blocks.setdefault(sep, [])
            continue
        if name not in exclude:
            blocks.setdefault(sep, []).append(name)

    for sep, children in blocks.items():
        relevant = [c for c in children if counts(c)]
        on = [c for c in relevant if c in chosen]
        if (sep and sep not in exclude and (on or (not relevant and sep in chosen))
                and len(on) * 2 >= len(relevant)):
            _add(data.separators, sep, profile)
            for c in relevant:
                if c not in chosen:
                    _add(data.exceptions, c, profile)
            continue
        for c in on:
            _add(data.mods, c, profile)
    data.fresh = [p for p in data.fresh if p != profile]


def chosen_with_subseparators(order: list[str], leaves: set[str]) -> set[str]:
    """Ein Unter-Trenner ist an, wenn eine seiner Mods an ist (oder er leer und gewählt ist)."""
    out = set(leaves)
    for name in order:
        if subseparators.is_subseparator(name):
            kids = subseparators.sub_children(name, order)
            if kids and any(k in leaves for k in kids):
                out.add(name)
            elif kids:
                out.discard(name)
    return out
