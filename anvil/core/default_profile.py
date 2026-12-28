"""Default als normales Profil (Modus „Mehrere Profile im Spiel“ und „Normal“).

Der Ordner ``Default/`` bleibt immer auf der Platte: In ihm liegen die Körper,
ihre Listen und die Verwaltungsdateien. Benennt der Nutzer Default um oder
löscht es, ziehen nur seine Mods um; der Ordner wird versteckt und trägt weiter,
was hineingehört. Bekommt er wieder eigene Mods, erscheint Default von selbst.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from anvil.core import body_lists, main_profile, mod_owners, shared_mods
from anvil.core.mod_list_io import (
    read_active_mods, read_profile_modlist, write_active_mods, write_profile_modlist,
)

DEFAULT = main_profile.DEFAULT_PROFILE
STATE_FILE = main_profile.PLACE_FILE


def _load(profiles_dir: Path) -> dict:
    return main_profile.default_state(profiles_dir)


def _save(profiles_dir: Path, data: dict) -> None:
    ziel = Path(profiles_dir) / DEFAULT / STATE_FILE
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_name(ziel.name + ".anvil_tmp")
    tmp.write_text(json.dumps({"version": 1, **data}, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    os.replace(tmp, ziel)


def is_hidden(profiles_dir: Path) -> bool:
    return bool(_load(profiles_dir).get("hidden"))


def write_order(profiles_dir: Path, order: list[str]) -> None:
    ziel = Path(profiles_dir) / main_profile.ORDER_FILE
    tmp = ziel.with_name(ziel.name + ".anvil_tmp")
    tmp.write_text(json.dumps(order, indent=2), encoding="utf-8")
    os.replace(tmp, ziel)


def place(profiles_dir: Path) -> None:
    """Ab jetzt zählt der Platz von Default in der Leiste. Bis dahin gewann es
    immer -- also steht es beim ersten Mal ganz oben."""
    data = _load(profiles_dir)
    if data.get("placed") or not (Path(profiles_dir) / DEFAULT).is_dir():
        return
    write_order(profiles_dir, main_profile.profile_order(profiles_dir))
    _save(profiles_dir, {**data, "placed": True})


def show(profiles_dir: Path) -> None:
    data = _load(profiles_dir)
    data.pop("hidden", None)
    data.pop("keep", None)
    _save(profiles_dir, {**data, "placed": True})


def own_mods(profiles_dir: Path) -> list[str]:
    """Mods von Default in seiner Reihenfolge -- ohne Trenner und ohne alles,
    was in den Körper-Listen steht."""
    owners = mod_owners.load_owners(profiles_dir)
    drin = body_lists.members(body_lists.load(profiles_dir))
    return [n for n in read_profile_modlist(Path(profiles_dir) / DEFAULT, Path(profiles_dir))
            if n not in owners and n not in drin and not n.endswith("separator")]


def returned(profiles_dir: Path, keep: set[str] = frozenset()) -> list[str]:
    """Mods, die seit dem Verstecken nach Default gekommen sind."""
    bleibt = set(_load(profiles_dir).get("keep") or ()) | set(keep)
    return [n for n in own_mods(profiles_dir) if n not in bleibt]


def shares(profiles_dir: Path) -> bool:
    """Teilt Default noch eigene Mods mit anderen Profilen? Ein geteilter Trenner
    zählt nur, wenn noch etwas von Default darunter steht."""
    data = shared_mods.load_shared(profiles_dir)
    eigen = set(own_mods(profiles_dir))
    if any(ziele for n, ziele in data.mods.items() if n in eigen):
        return True
    trenner = ""
    for n in read_profile_modlist(Path(profiles_dir) / DEFAULT, Path(profiles_dir)):
        if main_profile.is_separator(n):
            trenner = n
        elif n in eigen and data.separators.get(trenner):
            return True
    return False


def settle_shares(profiles_dir: Path) -> None:
    """Modus „Mehrere Profile“: Freigaben von früher auflösen, bevor die Mods von
    Default umziehen. Jede freigegebene Mod bekommt das Profil, durch das sie jetzt
    ins Spiel kommt -- so geht vorher und nachher dasselbe hinein."""
    profiles_dir = Path(profiles_dir)
    data = shared_mods.load_shared(profiles_dir)
    eigen = [n for n in own_mods(profiles_dir) if data.mods.get(n)]
    reihe = main_profile.ranked(profiles_dir)
    order = read_profile_modlist(profiles_dir / DEFAULT, profiles_dir)
    an = {p: read_active_mods(profiles_dir / p) for p in {DEFAULT, *reihe}}
    for n in eigen:
        ziel = next((p for p in reihe if n in an[p] and (p == DEFAULT or p in data.mods[n])),
                    DEFAULT)
        if ziel != DEFAULT:
            mod_owners.move(profiles_dir, [n], ziel, order)
        for p in data.mods[n]:
            if p != ziel and (profiles_dir / p).is_dir():
                write_active_mods(profiles_dir / p, read_active_mods(profiles_dir / p) - {n})
    if not shared_mods.save_shared(profiles_dir, shared_mods.SharedMods()):
        raise OSError("shared_mods.json")


def _blocks(order: list[str]) -> tuple[list[str], list[str]]:
    """(vor dem ersten Trenner, ab dem ersten Trenner)."""
    for i, n in enumerate(order):
        if main_profile.is_separator(n):
            return order[:i], order[i:]
    return list(order), []


def merge_order(target: list[str], moved: list[str], on_top: bool) -> list[str]:
    """*moved* (Trenner und Mods in ihrer Reihenfolge) als Block über oder unter
    die Liste des Ziels. Mods ohne Trenner bleiben über dem ersten Trenner,
    sonst rutschten sie unter einen fremden."""
    menge = set(moved)
    lose, rest = _blocks([n for n in target if n not in menge])
    neu_lose, neu_rest = _blocks(moved)
    if on_top:
        return neu_lose + lose + neu_rest + rest
    return lose + neu_lose + rest + neu_rest


def _with_heads(order: list[str], mods: set[str], owners: dict[str, str]) -> list[str]:
    """*mods* mit den eigenen Trennern darüber, unter denen eine von ihnen steht."""
    out: list[str] = []
    trenner = unter = ""
    for n in order:
        if main_profile.is_separator(n):
            trenner, unter = n, ""
        elif n.endswith("_subseparator"):
            unter = n
        elif n in mods:
            out += [k for k in (trenner, unter) if k and k not in owners and k not in out]
            out.append(n)
    return out


def hand_over(profiles_dir: Path, target: str, keep: set[str], *, rename: bool) -> list[str]:
    """Mods von Default gehen an *target*, danach ist Default versteckt.

    *rename*: *target* ist das eben angelegte Profil mit dem neuen Namen -- es
    bekommt Reihenfolge, alle Trenner, den Platz in der Leiste und „Im Spiel“
    von Default. Sonst kommen die Mods als Block in ein vorhandenes Profil.
    *keep*: bleibt liegen (Körper, Frameworks). Gibt die Mods zurück."""
    profiles_dir = Path(profiles_dir)
    place(profiles_dir)
    default = profiles_dir / DEFAULT
    ziel = profiles_dir / target
    order = read_profile_modlist(default, profiles_dir)
    owners = mod_owners.load_owners(profiles_dir)
    mods = [n for n in own_mods(profiles_dir) if n not in keep]
    leiste = main_profile.profile_order(profiles_dir)
    if rename:
        block = [n for n in order if n in set(mods)
                 or (n.endswith("separator") and n not in owners and n not in keep)]
        write_profile_modlist(ziel, order, profiles_dir, propagate=False)
    else:
        block = _with_heads(order, set(mods), owners)
        oben = DEFAULT in leiste and target in leiste and leiste.index(DEFAULT) < leiste.index(target)
        write_profile_modlist(ziel, merge_order(read_profile_modlist(ziel, profiles_dir), block, oben),
                              profiles_dir, propagate=False)
    if block:
        mod_owners.move(profiles_dir, block, target, order, set(order) - set(block))
    aktiv = main_profile.load_active(profiles_dir)
    if aktiv is not None:
        neu = [p for p in aktiv if p != DEFAULT]
        if rename and DEFAULT in aktiv:
            neu.append(target)
        main_profile.save_active(profiles_dir, neu)
    if rename:
        leiste = [target if p == DEFAULT else p for p in leiste if p != target]
    else:
        leiste = [p for p in leiste if p != DEFAULT]
    write_order(profiles_dir, leiste)
    hide(profiles_dir, keep)
    return mods


def hide(profiles_dir: Path, keep: set[str]) -> None:
    """Default verschwindet aus der Leiste. *keep* (Körper, Frameworks) darf darin
    liegen; alles andere holt Default später wieder hervor."""
    _save(profiles_dir, {"placed": True, "hidden": True,
                         "keep": [n for n in own_mods(profiles_dir) if n in keep]})


def copy_normal(profiles_dir: Path, target: str) -> None:
    """Modus „Normal“: *target* übernimmt Reihenfolge und An/Aus von Default."""
    profiles_dir = Path(profiles_dir)
    default, ziel = profiles_dir / DEFAULT, profiles_dir / target
    write_profile_modlist(ziel, read_profile_modlist(default, profiles_dir),
                          profiles_dir, propagate=False)
    write_active_mods(ziel, read_active_mods(default))


def leave_normal(profiles_dir: Path, successor: str, keep: set[str]) -> None:
    """Modus „Normal“: Default verstecken, *successor* tritt an seine Stelle. Im
    versteckten Ordner bleibt nichts eingeschaltet -- sonst gälten die Mods nach
    einem Wechsel auf „Mehrere Profile“ als von zwei Profilen benutzt."""
    profiles_dir = Path(profiles_dir)
    default = profiles_dir / DEFAULT
    write_active_mods(default, read_active_mods(default) & set(keep))
    aktiv = main_profile.load_active(profiles_dir)
    if aktiv is None or DEFAULT in aktiv:
        main_profile.save_active(
            profiles_dir, [p for p in aktiv or [] if p != DEFAULT] + [successor])
    hide(profiles_dir, keep)
