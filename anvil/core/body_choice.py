"""Körper wählen: ein Profil mit mehreren Körper-Mods einer Familie.

An ist immer nur eine Körper-Mod. Beim Wechsel schaltet Anvil die Kleidung
im Kleiderschrank passend zum neuen Körper und Mods, die den Körper betreffen
(Haut, Tattoos, Füße …), so, wie sie für diesen Körper zuletzt standen.

„Betrifft den Körper“: die Mod ändert eine Datei, die auch eine Körper-Mod
ändert. Mods, die dieselbe Datei ändern, bilden eine Gruppe -- in einer
Gruppe ist höchstens eine an.
"""

from __future__ import annotations

from anvil.core import wardrobe as W


def _hashes(name: str, get_archives) -> set[int]:
    archive = get_archives(name) or {}
    return set().union(*archive.values()) if archive else set()


def related_groups(names: list[str], body_names: list[str], get_archives) -> list[list[str]]:
    """Gruppen der Mods aus *names*, die den Körper betreffen (ohne die
    Körper-Mods selbst). Reihenfolge wie in *names*."""
    from anvil.core.crash.order_rules import KEY_BY_HASH
    # Kopf und Augen gehören nicht zum Körper (gleicher Kopf bei EBB und EBB RB)
    kopf = {h for h, (bereich, _t) in KEY_BY_HASH.items() if bereich in ("head", "eyes")}
    koerper = set()
    for b in body_names:
        koerper |= _hashes(b, get_archives)
    koerper -= kopf
    if not koerper:
        return []
    betroffen: dict[str, set[int]] = {}
    for n in names:
        if n in body_names:
            continue
        h = _hashes(n, get_archives)
        if h & koerper:
            betroffen[n] = h
    # Zusammen, was sich eine Datei teilt
    gruppe_von: dict[str, int] = {}
    gruppen: list[list[str]] = []
    for n, h in betroffen.items():
        treffer = sorted({gruppe_von[m] for m in gruppe_von if betroffen[m] & h})
        if not treffer:
            gruppe_von[n] = len(gruppen)
            gruppen.append([n])
            continue
        ziel = treffer[0]
        for andere in treffer[1:]:
            for m in gruppen[andere]:
                gruppe_von[m] = ziel
            gruppen[ziel].extend(gruppen[andere])
            gruppen[andere] = []
        gruppen[ziel].append(n)
        gruppe_von[n] = ziel
    rang = {n: i for i, n in enumerate(names)}
    return [sorted(g, key=rang.__getitem__) for g in gruppen if g]


def clashes(names: list[str], get_archives) -> dict[str, set[str]]:
    """{Mod: Mods, mit denen sie sich wirklich eine Datei teilt} -- nur diese
    schließen sich im Fenster aus (eine Gruppe kann über eine Kette entstehen)."""
    from anvil.core.crash.order_rules import KEY_BY_HASH
    kopf = {h for h, (bereich, _t) in KEY_BY_HASH.items() if bereich in ("head", "eyes")}
    h = {n: _hashes(n, get_archives) - kopf for n in names}
    return {n: {m for m in names if m != n and h[n] & h[m]} for n in names}


def active_body(on: set[str], bodies: list[tuple[str, str]]) -> str:
    """Die eingeschaltete Körper-Mod ("" wenn keine)."""
    return next((m for m, _t in bodies if m in on), "")


def switch(on: set[str], bodies: list[tuple[str, str]], chosen: str,
           related: list[str], clothing: dict[str, set[str]],
           saved: dict[str, bool] | None = None,
           wanted: dict[str, bool] | None = None) -> set[str]:
    """Eingeschaltete Mods nach dem Wechsel auf die Körper-Mod *chosen*.

    *related*: Mods, die den Körper betreffen. *clothing*: {Kleidung: Körper}.
    *saved*: was für *chosen* zuletzt gewählt war. *wanted*: im Fenster
    gewählt (gilt vor *saved*). Kleidung, die nicht passt, ist immer aus.
    """
    tag = dict(bodies).get(chosen, "")
    # Ist *chosen* schon an (gerade in der Liste angeschaltet), war der andere der alte
    vorher = active_body(set(on) - {chosen}, bodies) or (chosen if chosen in on else "")
    alt = dict(bodies).get(vorher, "")
    neu = set(on) - {m for m, _t in bodies}
    neu.add(chosen)
    for m, tags in clothing.items():
        jetzt = W.fits(tag, tags)
        if jetzt is False:
            neu.discard(m)
        elif jetzt is True and (not alt or W.fits(alt, tags) is False):
            # War aus, weil sie zum alten (oder keinem) Körper nicht passte
            neu.add(m)
    for quelle in (saved or {}, wanted or {}):
        for m, an in quelle.items():
            if m in clothing or m in related:
                if an:
                    neu.add(m)
                else:
                    neu.discard(m)
    for m, tags in clothing.items():
        if W.fits(tag, tags) is False:
            neu.discard(m)
    return neu


def remember(on: set[str], related: list[str], clothing) -> dict[str, bool]:
    """Stand der Schalter, den sich Anvil für den jetzigen Körper merkt."""
    return {m: m in on for m in list(related) + list(clothing)}
