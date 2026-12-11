"""Unter-Trenner: eine Ebene unter einem Trenner, wie ein Unterordner.

Auf der Platte ein leerer Mod-Ordner ``<Name>_subseparator``. Weil der Name
nicht auf ``_separator`` endet, behandeln alle Block-Regeln ihn wie eine Mod:
ein Trenner gilt bis zum naechsten Trenner -- auch fuer die Mods unter seinen
Unter-Trennern (Teilen, Zielordner, Besitz, Konflikte).
"""

from __future__ import annotations

SUFFIX = "_subseparator"
SEP_SUFFIX = "_separator"


def is_subseparator(name: str) -> bool:
    return name.endswith(SUFFIX)


def is_any_separator(name: str) -> bool:
    return name.endswith(SEP_SUFFIX) or name.endswith(SUFFIX)


def folder_name(display: str) -> str:
    return f"{display}{SUFFIX}"


def display_name(name: str) -> str:
    return name[:-len(SUFFIX)] if is_subseparator(name) else name


def sub_children(name: str, order: list[str]) -> list[str]:
    """Was unter dem Unter-Trenner *name* steht -- bis zum naechsten Trenner oder Unter-Trenner."""
    if name not in order:
        return []
    out = []
    for entry in order[order.index(name) + 1:]:
        if is_any_separator(entry):
            break
        out.append(entry)
    return out


def sub_block(name: str, order: list[str]) -> list[str]:
    """Der Unter-Trenner samt seinen Mods."""
    return [name, *sub_children(name, order)] if name in order else []


def tree(order: list[str]) -> list[tuple[str, list[tuple[str, list[str]]]]]:
    """Reihenfolge als Baum: [(Trenner, [(Eintrag, [Mods des Unter-Trenners])])].

    Was vor dem ersten Trenner steht, haengt unter ``""``. Eine Mod hat eine
    leere Kinderliste; nur Unter-Trenner haben Kinder.
    """
    out: list[tuple[str, list[tuple[str, list[str]]]]] = []
    current: list[tuple[str, list[str]]] = []
    sub: list[str] | None = None
    for name in order:
        if name.endswith(SEP_SUFFIX):
            current = []
            out.append((name, current))
            sub = None
            continue
        if not out:
            out.append(("", current))
        if is_subseparator(name):
            sub = []
            current.append((name, sub))
        elif sub is not None:
            sub.append(name)
        else:
            current.append((name, []))
    return out


def children_map(order: list[str]) -> dict[str, list[str]]:
    """Jeder Unter-Trenner mit den Mods seines Unterblocks."""
    out: dict[str, list[str]] = {}
    sub = ""
    for name in order:
        if name.endswith(SEP_SUFFIX):
            sub = ""
        elif is_subseparator(name):
            sub = name
            out[name] = []
        elif sub:
            out[sub].append(name)
    return out


def heads_over(names: set[str], order: list[str]) -> set[str]:
    """Die Unter-Trenner, in deren Unterblock einer von *names* steht."""
    return {sub for sub, kinder in children_map(order).items()
            if any(k in names for k in kinder)}


def insert_pos(rest: list[str], start: int, name: str, sub: str) -> int:
    """Einfuegestelle im Block, der bei *start* beginnt.

    Ein Unter-Trenner kommt ans Ende des Trenner-Blocks; eine Mod aus dem
    Unterblock *sub* ans Ende dieses Unterblocks (wenn er in *rest* steht);
    jede andere Mod vor den ersten Unter-Trenner.
    """
    if sub and sub in rest:
        ende = start
        while ende < len(rest) and not rest[ende].endswith(SEP_SUFFIX):
            ende += 1
        # Nur, wenn der Unter-Trenner hier in diesem Block steht
        if start <= rest.index(sub) < ende:
            start = rest.index(sub) + 1
    halt = (SEP_SUFFIX,) if is_subseparator(name) else (SEP_SUFFIX, SUFFIX)
    while start < len(rest) and not rest[start].endswith(halt):
        start += 1
    return start


def sub_of(name: str, order: list[str]) -> str:
    """Der Unter-Trenner, in dessen Unterblock *name* steht, sonst ``""``."""
    for sub, kinder in children_map(order).items():
        if name in kinder:
            return sub
    return ""


def new_position(order: list[str], pos: int, separator_selected: bool) -> int:
    """Wohin ein neuer Unter-Trenner kommt. *pos*: vor der Auswahl. Ist ein
    Trenner gewaehlt, ans Ende seines Blocks -- direkt darunter naehme er alle
    Mods des Trenners auf."""
    if separator_selected and pos < len(order) and order[pos].endswith(SEP_SUFFIX):
        pos += 1
        while pos < len(order) and not order[pos].endswith(SEP_SUFFIX):
            pos += 1
    return pos


def place_new(liste: list[str], name: str, source: list[str]) -> list[str]:
    """Einen Unter-Trenner, der in *source* neu ist, in *liste* einreihen: ans
    Ende seines Trenners (ohne Trenner vor den ersten) -- dort faengt er keine
    Mods dieses Profils ein."""
    rest = [n for n in liste if n != name]
    if name not in source:
        return rest + [name]
    trenner = ""
    for eintrag in source[:source.index(name)]:
        if eintrag.endswith(SEP_SUFFIX):
            trenner = eintrag
    # Ohne Trenner: vor den ersten Trenner
    pos = next((i for i, n in enumerate(rest) if n.endswith(SEP_SUFFIX)), len(rest))
    if trenner and trenner in rest:
        pos = rest.index(trenner) + 1
        while pos < len(rest) and not rest[pos].endswith(SEP_SUFFIX):
            pos += 1
    return rest[:pos] + [name] + rest[pos:]


def end_of_visible(order: list[str], visible: set[str]) -> int:
    """Ende des letzten sichtbaren Blocks -- dahinter stehen oft unsichtbare
    Trenner anderer Profile, unter die ein Neuer nicht geraten soll."""
    letzte = max((i for i, n in enumerate(order) if n in visible), default=-1)
    pos = letzte + 1
    while 0 < pos < len(order) and not order[pos].endswith(SEP_SUFFIX):
        pos += 1
    return pos
