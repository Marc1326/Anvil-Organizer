"""Haupt-Profil: die Liste, die ins Spiel geht.

Jedes Profil lässt sich fürs Spiel aktivieren, auch mehrere zugleich. Das
Haupt-Profil fasst sie zusammen: Default zuerst (gewinnt immer), dann die
aktivierten Profile in der Reihenfolge der Profil-Leiste – das obere gewinnt.
Je Profil kommen nur die eingeschalteten Mods, mit den Trennern, unter denen
etwas an ist. Eine Mod, die schon ein höheres Profil bringt, kommt nicht noch
einmal.

Das Haupt-Profil ist kein echtes Profil: es liegt neben ``.profiles`` in
``.haupt/`` und wird nur von hier geschrieben. Die anderen Profile fasst
dieses Modul nie an. Ausgerollt wird es über den Profilnamen ``../.haupt``
(alle Ausroll-Wege lesen ``profiles_dir / profile_name``).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from anvil.core.mod_list_io import (
    _write_list,
    read_active_mods,
    read_profile_modlist,
    write_active_mods,
)

DEFAULT_PROFILE = "Default"
MAIN_DIR = ".haupt"
MAIN_PROFILE_NAME = "../" + MAIN_DIR
STATE_FILE = "main_profile.json"
ORDER_FILE = "profiles_order.json"


def _state(profiles_dir: Path) -> Path:
    """Liegt in Default – so kommt es mit in die Sicherung."""
    return profiles_dir / DEFAULT_PROFILE / STATE_FILE


def main_dir(profiles_dir: Path) -> Path:
    return profiles_dir.parent / MAIN_DIR


def is_main_name(name: str) -> bool:
    return name == MAIN_PROFILE_NAME


def _is_separator(name: str) -> bool:
    return name.endswith("_separator") and not name.endswith("_subseparator")


# ── Welche Profile spielen mit ───────────────────────────────────────

def _real_profiles(profiles_dir: Path) -> list[str]:
    try:
        return sorted(p.name for p in profiles_dir.iterdir()
                      if p.is_dir() and not p.is_symlink())
    except OSError:
        return []


def load_active(profiles_dir: Path) -> list[str] | None:
    """Aktivierte Profile; None = noch nie eingestellt."""
    try:
        data = json.loads(_state(profiles_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    roh = data.get("active") if isinstance(data, dict) else None
    if not isinstance(roh, list):
        return None
    vorhanden = set(_real_profiles(profiles_dir))
    return [p for p in roh if isinstance(p, str) and p in vorhanden]


def save_active(profiles_dir: Path, active: list[str]) -> bool:
    ziel = _state(profiles_dir)
    tmp = ziel.with_name(ziel.name + ".anvil_tmp")
    try:
        tmp.write_text(json.dumps({"version": 1, "active": sorted(set(active))},
                                  indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, ziel)
    except OSError:
        tmp.unlink(missing_ok=True)
        return False
    return True


def ensure_active(profiles_dir: Path, start: list[str]) -> list[str]:
    """Beim ersten Mal: *start* (z. B. Default + das gekoppelte Profil)."""
    active = load_active(profiles_dir)
    if active is not None:
        return active
    vorhanden = set(_real_profiles(profiles_dir))
    active = [p for p in dict.fromkeys(start) if p in vorhanden]
    save_active(profiles_dir, active)
    return active


def set_profile_active(profiles_dir: Path, profile: str, on: bool) -> list[str]:
    active = load_active(profiles_dir) or []
    if on and profile not in active:
        active.append(profile)
    elif not on and profile in active:
        active.remove(profile)
    save_active(profiles_dir, active)
    return active


WARDROBE_PROFILE = "Kleiderschrank"


def wardrobe_last(names: list[str]) -> list[str]:
    """Das Profil „Kleiderschrank“ steht immer ganz unten (niedrigste Priorität)."""
    return [n for n in names if n != WARDROBE_PROFILE] + (
        [WARDROBE_PROFILE] if WARDROBE_PROFILE in names else [])


def profile_order(profiles_dir: Path) -> list[str]:
    """Reihenfolge der Profil-Leiste (oben = höchste Priorität)."""
    vorhanden = _real_profiles(profiles_dir)
    try:
        gespeichert = json.loads((profiles_dir / ORDER_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        gespeichert = []
    if not isinstance(gespeichert, list):
        gespeichert = []
    order = [p for p in gespeichert if isinstance(p, str) and p in vorhanden]
    return wardrobe_last(order + [p for p in vorhanden if p not in order])


def ranked(profiles_dir: Path, active: list[str] | None = None) -> list[str]:
    """Aktivierte Profile nach Priorität: Default immer zuerst."""
    if active is None:
        active = load_active(profiles_dir) or []
    aktiv = set(active)
    rest = [p for p in profile_order(profiles_dir)
            if p in aktiv and p != DEFAULT_PROFILE]
    return ([DEFAULT_PROFILE] if DEFAULT_PROFILE in aktiv else []) + rest


# ── Die Liste ────────────────────────────────────────────────────────

@dataclass
class Block:
    profile: str
    names: list[str] = field(default_factory=list)   # Trenner + Mods, oben zuerst


def _block(order: list[str], on: set[str], seen: set[str],
           fremd: set[str] = frozenset()) -> list[str]:
    """Eingeschaltete Mods eines Profils, mit den Trennern darüber, unter
    denen etwas kommt. Schon Gesehenes fällt weg. *fremd*: Trenner anderer
    Profile -- sie stehen hier nicht, ihre Mods hängen am Profil-Kopf."""
    out: list[str] = []
    trenner: str | None = None
    unter: list[str] = []          # Unter-Trenner seit dem letzten Trenner, noch ohne Mod
    for name in order:
        if _is_separator(name):
            trenner, unter = (None if name in fremd else name), []
            continue
        if name.endswith("_subseparator"):
            if name not in fremd:
                unter.append(name)
            continue
        if name not in on or name in seen:
            continue
        if trenner is not None and trenner not in out:
            out.append(trenner)
        for u in unter:
            if u not in out:
                out.append(u)
        unter = []
        out.append(name)
        seen.add(name)
    return out


def compute(profiles_dir: Path, active: list[str] | None = None,
            skip: set[str] | None = None) -> list[Block]:
    """Blöcke des Haupt-Profils. *skip*: Namen, die nie hineinkommen
    (z. B. Frameworks, die eigene Wege gehen)."""
    from anvil.core import mod_owners
    seen: set[str] = set(skip or ())
    owners = mod_owners.load_owners(profiles_dir)
    from anvil.core import shared_mods
    geteilt = shared_mods.load_shared(profiles_dir).mods
    blocks = []
    for profil in ranked(profiles_dir, active):
        pfad = profiles_dir / profil
        order = read_profile_modlist(pfad, profiles_dir)
        # Nur, was dem Profil gehört (Profile sind getrennt) -- oder was
        # Default ihm ausdrücklich teilt
        on = {n for n in read_active_mods(pfad)
              if mod_owners.owner_of(n, owners) == profil or profil in geteilt.get(n, ())}
        fremd = set() if profil == DEFAULT_PROFILE else {
            n for n in order if (_is_separator(n) or n.endswith("_subseparator"))
            and mod_owners.owner_of(n, owners) != profil}
        blocks.append(Block(profil, _block(order, on, seen, fremd)))
    return blocks


def flat(blocks: list[Block]) -> list[str]:
    """Die Ausroll-Liste. Mods stehen je nur einmal (``compute``); ein Trenner,
    den zwei Profile haben, steht in beiden Blöcken – sonst lägen die Mods des
    späteren Blocks unter einem fremden Trenner (und dessen Zielpfad)."""
    return [n for b in blocks for n in b.names]


def write(profiles_dir: Path, blocks: list[Block]) -> bool:
    """``.haupt/modlist.txt`` und ``active_mods.json`` schreiben."""
    ziel = main_dir(profiles_dir)
    namen = flat(blocks)
    ok = _write_list(ziel / "modlist.txt", namen)
    if ok:
        try:
            write_active_mods(ziel, {n for n in namen if not n.endswith("separator")})
        except OSError:
            return False
    return ok


def rebuild(profiles_dir: Path, skip: set[str] | None = None) -> list[Block]:
    blocks = compute(profiles_dir, skip=skip)
    write(profiles_dir, blocks)
    return blocks


def read_main(profiles_dir: Path) -> tuple[list[str], set[str]]:
    ziel = main_dir(profiles_dir)
    return read_profile_modlist(ziel, profiles_dir), read_active_mods(ziel)


# Kopf-Trenner der Ansicht (je Profil einer); nie in einer Datei
HEAD_SUFFIX = "__haupt_kopf_separator"


def rename_profile(profiles_dir: Path, old: str, new: str) -> None:
    roh = _raw_active(profiles_dir)
    if roh is not None and old in roh:
        save_active(profiles_dir, [new if p == old else p for p in roh])


def remove_profile(profiles_dir: Path, name: str) -> None:
    roh = _raw_active(profiles_dir)
    if roh is not None and name in roh:
        save_active(profiles_dir, [p for p in roh if p != name])


def _raw_active(profiles_dir: Path) -> list[str] | None:
    """Ungefiltert – beim Umbenennen ist der alte Ordner schon weg."""
    try:
        data = json.loads(_state(profiles_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    roh = data.get("active") if isinstance(data, dict) else None
    return [p for p in roh if isinstance(p, str)] if isinstance(roh, list) else None
