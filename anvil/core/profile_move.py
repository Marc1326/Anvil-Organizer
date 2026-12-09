"""In ein anderes Profil verschieben: welche Trenner es dort gibt und
wie Mods unter einem davon landen."""

from __future__ import annotations

from anvil.core.mod_list_io import _is_separator_name
from anvil.core.mod_owners import DEFAULT_PROFILE, owner_of, visible_names


def visible_separators(owners: dict[str, str], profile: str, order: list[str],
                       also: dict[str, list[str]] | None = None, *,
                       open_names=frozenset(), shared=frozenset()) -> list[str]:
    """Trenner, die *profile* in seiner Liste zeigt -- in seiner Reihenfolge
    (*order*).

    Wie beim Anzeigen der Liste: eigene Trenner, Trenner über eigenen Mods,
    Trenner über offenen Frameworks (*open_names*) und aus Default Geteiltes
    (*shared*, mit den geteilten Trennern) -- eine geteilte Mod zeigt den
    Trenner eines anderen Profils aber nicht.
    """
    sichtbar = visible_names(owners, profile, order, also) | set(shared)
    trenner = ""
    for name in order:
        if _is_separator_name(name):
            trenner = name
        elif not trenner:
            continue
        elif name in open_names:
            sichtbar.add(trenner)
        elif name in shared and owner_of(trenner, owners) in (
                DEFAULT_PROFILE, profile):
            sichtbar.add(trenner)
    return [n for n in order if _is_separator_name(n) and n in sichtbar]


def place_in_group(target: list[str], names: list[str], separator: str) -> list[str]:
    """*names* ans Ende der Gruppe von *separator* in *target*.

    Ende heißt: vor dem nächsten Trenner, auch hinter dem, was im Profil
    unsichtbar unter ihm steht. Fehlt der Trenner, bleibt alles, wie es ist.
    """
    menge = set(names)
    rest = [n for n in target if n not in menge]
    if separator not in rest:
        return list(target)
    stelle = rest.index(separator) + 1
    while stelle < len(rest) and not _is_separator_name(rest[stelle]):
        stelle += 1
    return rest[:stelle] + list(names) + rest[stelle:]
