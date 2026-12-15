"""Suche über alle Profile, den Kleiderschrank und das aus Default Geteilte.

Nur bei getrennten Profilen: dort sieht jedes Profil nur seine eigenen Mods,
und man weiß oft nicht mehr, wo eine Mod liegt. Gefunden wird nach dem Namen
in der Liste, dem Ordnernamen und dem Autor. Ein Trenner (im Kleiderschrank:
ein Fach) kommt als Treffer mit allen seinen Mods.

Hier wird nur gerechnet -- was von der Platte kommt, sammelt das Hauptfenster
in einer ``Source``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from anvil.core import mod_owners
from anvil.core.subseparators import display_name as subseparator_label, is_subseparator

SCOPE_ALL = "all"
SCOPE_PROFILE = "profile"
SCOPE_WARDROBE_PLACE = "wardrobe_place"
SCOPE_WARDROBE_TARGETS = "wardrobe_targets"
SCOPE_SHARED = "shared"
SCOPE_PRESETS = "presets"
SCOPES = (SCOPE_ALL, SCOPE_PROFILE, SCOPE_WARDROBE_PLACE, SCOPE_WARDROBE_TARGETS,
          SCOPE_SHARED, SCOPE_PRESETS)
WARDROBE_SCOPES = (SCOPE_WARDROBE_PLACE, SCOPE_WARDROBE_TARGETS)

KIND_MOD = "mod"
KIND_SEPARATOR = "separator"
KIND_GROUP = "group"
KIND_PRESET = "preset"

_SEP = "_separator"


@dataclass
class Source:
    profiles: list[str]                              # Default zuerst
    orders: dict[str, list[str]]                     # Reihenfolge je Profil
    active: dict[str, set[str]]                      # was je Profil an ist
    labels: dict[str, str]                           # Ordner -> Name in der Liste
    authors: dict[str, str] = field(default_factory=dict)
    owners: dict[str, str] = field(default_factory=dict)
    also: dict[str, list[str]] = field(default_factory=dict)
    wardrobe: dict[str, str] = field(default_factory=dict)       # Kleidung -> Fach
    subgroups: dict[str, list[str]] = field(default_factory=dict)  # Hauptfach -> Unterfächer
    addons: dict[str, str] = field(default_factory=dict)         # Zusatz -> Haupt-Mod
    presets: set[str] = field(default_factory=set)
    shared: dict[str, list[str]] = field(default_factory=dict)   # aus Default -> Profile
    skip: set[str] = field(default_factory=set)      # Frameworks, fremde Einträge


@dataclass
class Hit:
    folder: str
    label: str
    kind: str = KIND_MOD
    profile: str = ""            # wohin der Sprung geht ("" = Kleiderschrank)
    separator: str = ""          # Trenner darüber (Ordnername)
    group: str = ""              # Fach im Kleiderschrank
    enabled: bool | None = None
    targets: list[str] = field(default_factory=list)   # weitergeleitet an
    children: list[Hit] = field(default_factory=list)  # Mods im Trenner / Fach


def separator_label(name: str) -> str:
    if is_subseparator(name):
        return subseparator_label(name)
    return name[:-len(_SEP)] if name.endswith(_SEP) else name


def _words(text: str) -> list[str]:
    return text.lower().split()


def _fits(words: list[str], *texte: str) -> bool:
    ziel = " ".join(t for t in texte if t).lower()
    return all(w in ziel for w in words)


def _mod_fits(src: Source, words: list[str], folder: str) -> bool:
    return _fits(words, src.labels.get(folder, folder), folder, src.authors.get(folder, ""))


def _is_mod(src: Source, name: str) -> bool:
    return (not mod_owners.is_separator(name) and not is_subseparator(name)
            and name in src.labels and name not in src.skip)


def _own_mods(src: Source, profile: str) -> list[str]:
    """Was *profile* in seiner Liste zeigt -- ohne Kleidung und Presets."""
    return [n for n in src.orders.get(profile, [])
            if _is_mod(src, n) and n not in src.wardrobe and n not in src.presets
            and mod_owners.owns(n, profile, src.owners, src.also)]


def _mod_hit(src: Source, folder: str, profile: str, separator: str) -> Hit:
    return Hit(folder=folder, label=src.labels.get(folder, folder), profile=profile,
               separator=separator, enabled=folder in src.active.get(profile, set()),
               targets=list(src.shared.get(folder, [])) if profile == mod_owners.DEFAULT_PROFILE
               else [])


def _profile_hits(src: Source, words: list[str]) -> list[Hit]:
    treffer: list[Hit] = []
    for profil in src.profiles:
        eigen = set(_own_mods(src, profil))
        sichtbar = _visible_separators(src, profil, eigen)
        geteilt = src.shared if profil == mod_owners.DEFAULT_PROFILE else {}
        trenner = ""
        sep_hit: Hit | None = None
        sub_hit: Hit | None = None
        for name in src.orders.get(profil, []):
            if mod_owners.is_separator(name) or is_subseparator(name):
                haupt = mod_owners.is_separator(name)
                if haupt:
                    trenner, sep_hit = name, None
                sub_hit = None
                if (name in src.skip or (not haupt and sep_hit is not None)
                        or not _fits(words, separator_label(name))
                        or not (mod_owners.owner_of(name, src.owners) == profil
                                or name in sichtbar)):
                    continue
                hit = Hit(folder=name, label=separator_label(name), kind=KIND_SEPARATOR,
                          profile=profil, separator=trenner,
                          targets=list(geteilt.get(name, [])))
                treffer.append(hit)
                if haupt:
                    sep_hit = hit
                else:
                    sub_hit = hit
                continue
            if name not in eigen:
                continue
            behaelter = sep_hit or sub_hit
            if behaelter is not None:
                behaelter.children.append(_mod_hit(src, name, profil, trenner))
            elif _mod_fits(src, words, name):
                treffer.append(_mod_hit(src, name, profil, trenner))
    return treffer


def _visible_separators(src: Source, profile: str, eigen: set[str]) -> set[str]:
    """(Unter-)Trenner, unter denen *profile* eigene Mods zeigt."""
    sichtbar: set[str] = set()
    trenner = unter = ""
    for name in src.orders.get(profile, []):
        if mod_owners.is_separator(name):
            trenner, unter = name, ""
        elif is_subseparator(name):
            unter = name
        elif name in eigen:
            sichtbar.update(n for n in (trenner, unter) if n)
    return sichtbar


def _wardrobe_targets(src: Source, folder: str) -> list[str]:
    ziele = mod_owners.profiles_of(folder, src.owners, src.also)
    return [p for p in src.profiles if p in ziele]


def _wardrobe_hits(src: Source, words: list[str]) -> list[Hit]:
    faecher: dict[str, list[str]] = {}
    for folder, fach in src.wardrobe.items():
        if folder in src.labels and folder not in src.skip:
            faecher.setdefault(fach, []).append(folder)

    # Zusätze stehen bei ihrer Haupt-Mod, nicht in ihrem eigenen Fach
    zusaetze: dict[str, list[str]] = {}
    for z, k in src.addons.items():
        if (z in src.wardrobe and k in src.wardrobe and z in src.labels and k in src.labels
                and z not in src.skip and k not in src.skip):
            zusaetze.setdefault(k, []).append(z)
    haengt = {z for liste in zusaetze.values() for z in liste}

    def nach_name(namen) -> list[str]:
        return sorted(namen, key=lambda f: src.labels.get(f, f).lower())

    def kleid(f: str) -> Hit:
        return Hit(folder=f, label=src.labels.get(f, f), group=src.wardrobe.get(f, ""),
                   targets=_wardrobe_targets(src, f))

    def eigene(fach: str) -> list[str]:
        return nach_name(f for f in faecher.get(fach, []) if f not in haengt)

    def kleider(fach: str) -> list[Hit]:
        hits = []
        for f in eigene(fach):
            hits.append(kleid(f))
            hits += [kleid(z) for z in nach_name(zusaetze.get(f, []))]
        return hits

    def einzeln(fach: str) -> list[Hit]:
        """Passende Kleidung; eine Haupt-Mod bringt ihre Zusätze als Zeilen mit."""
        hits = []
        for f in eigene(fach):
            mit = [kleid(z) for z in nach_name(zusaetze.get(f, []))]
            if _mod_fits(src, words, f):
                h = kleid(f)
                h.children = mit
                hits.append(h)
            else:
                hits += [z for z in mit if _mod_fits(src, words, z.folder)]
        return hits

    unter_von = {u: h for h, unter in src.subgroups.items() for u in unter}
    # Ein Hauptfach wie „Kopf & Gesicht“ hat oft nur Unterfächer, keine eigene Kleidung
    alle = set(faecher) | set(src.subgroups) | set(unter_von)
    treffer: list[Hit] = []
    for fach in sorted(alle, key=str.lower):
        if unter_von.get(fach) in alle and _fits(words, unter_von[fach]):
            continue        # kommt schon mit seinem Hauptfach
        hits = kleider(fach)
        for unter in src.subgroups.get(fach, []):
            hits += kleider(unter)
        if _fits(words, fach):
            if hits:
                treffer.append(Hit(folder=fach, label=fach, kind=KIND_GROUP, group=fach,
                                   children=hits))
        else:
            treffer.extend(einzeln(fach))
    return treffer


def _shared_hits(src: Source, words: list[str]) -> list[Hit]:
    default = mod_owners.DEFAULT_PROFILE
    treffer: list[Hit] = []
    trenner = ""
    sep_hit: Hit | None = None
    for name in src.orders.get(default, []):
        if mod_owners.is_separator(name):
            trenner = name
            sep_hit = None
            if (name in src.shared and name not in src.skip
                    and _fits(words, separator_label(name))):
                sep_hit = Hit(folder=name, label=separator_label(name), kind=KIND_SEPARATOR,
                              profile=default, separator=name,
                              targets=list(src.shared[name]))
                treffer.append(sep_hit)
            continue
        if name not in src.shared or not _is_mod(src, name):
            continue
        hit = _mod_hit(src, name, default, trenner)
        if sep_hit is not None:
            sep_hit.children.append(hit)
        elif _mod_fits(src, words, name):
            treffer.append(hit)
    return treffer


def _preset_hits(src: Source, words: list[str]) -> list[Hit]:
    treffer: list[Hit] = []
    for profil in src.profiles:
        for name in src.orders.get(profil, []):
            if (name in src.presets and name in src.labels and name not in src.skip
                    and mod_owners.owns(name, profil, src.owners, src.also)
                    and _mod_fits(src, words, name)):
                treffer.append(Hit(folder=name, label=src.labels[name], kind=KIND_PRESET,
                                   profile=profil,
                                   enabled=name in src.active.get(profil, set())))
    return treffer


def search(src: Source, text: str, scope: str) -> list[Hit]:
    """Treffer für *text* in *scope* (``SCOPE_PROFILE`` sucht die Liste selbst)."""
    words = _words(text)
    if not words:
        return []
    if scope == SCOPE_ALL:
        treffer = _profile_hits(src, words) + _wardrobe_hits(src, words)
    elif scope in WARDROBE_SCOPES:
        treffer = _wardrobe_hits(src, words)
    elif scope == SCOPE_SHARED:
        treffer = _shared_hits(src, words)
    elif scope == SCOPE_PRESETS:
        treffer = _preset_hits(src, words)
    else:
        return []
    return treffer


def row_limits(hits: list[Hit], total: int) -> dict[str, int]:
    """Zeilen je Bereich ("p" Profile, "w" Kleiderschrank): Reicht der Platz nicht
    für beide, bekommt jeder mindestens ein Drittel -- den Rest der andere."""
    zeilen = {"p": 0, "w": 0}
    for hit in hits:
        zeilen["w" if hit.group else "p"] += 1 + len(hit.children)
    if zeilen["p"] + zeilen["w"] <= total:
        return zeilen
    schrank = min(zeilen["w"], max(total // 3, total - zeilen["p"]))
    return {"p": total - schrank, "w": schrank}


def forwarding_rows(hit: Hit) -> list[tuple[str, list[str]]]:
    """Zeilen für das Fenster „Wohin weitergeleitet?“: (Name, Profile)."""
    if hit.kind in (KIND_SEPARATOR, KIND_GROUP):
        return [(h.label, list(h.targets)) for h in hit.children]
    # Haupt-Mod im Kleiderschrank: ihre Zusätze mit
    return [(hit.label, list(hit.targets))] + [(h.label, list(h.targets)) for h in hit.children]
