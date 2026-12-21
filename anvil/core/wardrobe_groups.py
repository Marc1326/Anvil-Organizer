"""Kleiderschrank: feste Fächer nach Art der Kleidung (Oberteile, Hosen …).

Jedes feste Fach hat in ``settings["kinds"]`` eine Art; der Name ist frei
(umbenennen ändert nichts am Einsortieren). Eigene Fächer haben keine Art.
Schmuck, Brillen & Masken und Kopfbedeckung stehen unter „Kopf & Gesicht“.
"""

from __future__ import annotations

from anvil.core import wardrobe as W
from anvil.core import wardrobe_kind as K


def group_of_kind(settings: dict, kind: str) -> str:
    """Name des festen Fachs dieser Art ("" wenn es keins gibt)."""
    return next((g for g, k in settings["kinds"].items() if k == kind), "")


def ensure_fixed(settings: dict, labels: dict[str, str]) -> bool:
    """Feste Fächer anlegen, die fehlen (*labels*: {Art: Name}). Ein eigenes
    Fach mit genau diesem Namen wird zum festen. Feste Fächer stehen vorn, in
    der Reihenfolge von ``KINDS``. True: etwas geändert."""
    vorher = (list(settings["groups"]), dict(settings["kinds"]))
    for kind in K.KINDS:
        if group_of_kind(settings, kind):
            continue
        name = labels.get(kind) or kind
        if name in settings["groups"] and name not in settings["kinds"]:
            settings["kinds"][name] = kind
            continue
        basis, n = name, 2
        while name in settings["groups"] or name in settings["kinds"]:
            name, n = f"{basis} {n}", n + 1
        settings["kinds"][name] = kind
        settings["groups"].append(name)
    rang = {k: i for i, k in enumerate(K.KINDS)}
    fest = sorted((g for g in settings["groups"] if g in settings["kinds"]),
                  key=lambda g: rang[settings["kinds"][g]])
    settings["groups"] = fest + [g for g in settings["groups"] if g not in settings["kinds"]]
    return (settings["groups"], settings["kinds"]) != vorher


def place(settings: dict, names, kinds: dict[str, str], origin: str = "") -> dict[str, str]:
    """*names* ins feste Fach ihrer Art legen und als „von Anvil einsortiert“
    merken. *kinds*: {Mod: Art}. *origin*: Trenner, aus dem sie kommen.
    {Mod: Fach}."""
    ziel: dict[str, str] = {}
    for n in names:
        gruppe = group_of_kind(settings, kinds.get(n) or K.OTHER) or group_of_kind(settings, K.OTHER)
        if not gruppe:
            continue
        W.add_mods(settings, [n], gruppe)
        if n not in settings["auto"]:
            settings["auto"].append(n)
        if origin:
            settings["origin"][n] = origin
        ziel[n] = gruppe
    return ziel


def resort(settings: dict, kinds: dict[str, str]) -> list[tuple[str, str, str]]:
    """Von Anvil Einsortiertes ins Fach seiner (jetzt genauer erkannten) Art
    legen. *kinds*: {Mod: Art}. [(Mod, Fach vorher, Fach jetzt)]."""
    bewegt = []
    for n in list(settings["auto"]):
        if n not in settings["mods"] or n not in kinds:
            continue
        gruppe = group_of_kind(settings, kinds[n])
        alt = settings["mods"][n]
        if gruppe and gruppe != alt:
            W.add_mods(settings, [n], gruppe)
            bewegt.append((n, alt, gruppe))
    return bewegt


def set_by_hand(settings: dict, names) -> None:
    """Von Hand in ein Fach gelegt: Anvil verschiebt sie nicht mehr."""
    raus = set(names)
    settings["auto"] = [m for m in settings["auto"] if m not in raus]


def folder_taken(settings: dict, name: str, ausser: str = "") -> bool:
    """Ein anderes Fach hätte denselben Trenner-Ordner („A/B“ und „A-B“)."""
    from anvil.core.wardrobe_places import folder_part
    teil = folder_part(name).casefold()
    return any(folder_part(g).casefold() == teil
               for g in settings["groups"] if g not in (name, ausser))


def rename_group(settings: dict, old: str, new: str) -> bool:
    """Fach umbenennen. False, wenn *new* leer ist oder schon vergeben (auch als Ordner)."""
    new = new.strip()
    if not new or old not in settings["groups"] or (new != old and new in settings["groups"]):
        return False
    if new != old and folder_taken(settings, new, ausser=old):
        return False
    settings["groups"] = [new if g == old else g for g in settings["groups"]]
    settings["mods"] = {m: (new if g == old else g) for m, g in settings["mods"].items()}
    if old in settings["kinds"]:
        settings["kinds"] = {(new if g == old else g): k for g, k in settings["kinds"].items()}
    return True


def tree(settings: dict) -> list[tuple[str, list[str]]]:
    """Anzeige: [(Hauptfach, [Unterfächer])] in der Reihenfolge der Fächer.
    Unterfächer gibt es nur unter „Kopf & Gesicht“."""
    kopf = group_of_kind(settings, K.HEAD)
    unter = [g for g in settings["groups"]
             if kopf and settings["kinds"].get(g) in K.PARENT]
    return [(g, unter if g == kopf else []) for g in settings["groups"] if g not in unter]
