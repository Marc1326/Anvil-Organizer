"""Haupt-Profil: die Liste, die ins Spiel geht.

Jedes Profil lässt sich fürs Spiel aktivieren, auch mehrere zugleich. Das
Haupt-Profil fasst sie zusammen: die Liste des aktiven Körpers zuerst (gewinnt
immer, siehe ``body_lists``), dann Default, dann die aktivierten Profile in der Reihenfolge der Profil-Leiste – das obere gewinnt.
Je Profil kommen nur die eingeschalteten Mods, mit den Trennern, unter denen
etwas an ist. Eine Mod, die schon ein höheres Profil bringt, kommt nicht noch
einmal.

Das Haupt-Profil ist kein echtes Profil: es liegt neben ``.profiles`` in
``.haupt/`` (``main_dir()``) und wird nur von hier geschrieben. Die anderen
Profile fasst dieses Modul nie an. Ausgerollt wird es über den Profilnamen
``../.haupt`` (``main_profile_name()``)
(alle Ausroll-Wege lesen ``profiles_dir / profile_name``).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from anvil.core.mod_list_io import (
    write_plain_modlist,
    read_active_mods,
    read_profile_modlist,
    write_active_mods,
)

DEFAULT_PROFILE = "Default"
MAIN_DIR = ".haupt"
STATE_FILE = "main_profile.json"
ORDER_FILE = "profiles_order.json"
PLACE_FILE = "default_profile.json"     # Default als normales Profil (default_profile.py)


def _state(profiles_dir: Path) -> Path:
    """Liegt in Default – so kommt es mit in die Sicherung."""
    return profiles_dir / DEFAULT_PROFILE / STATE_FILE


def in_use(profiles_dir: Path) -> bool:
    """Die Instanz spielt über das Haupt-Profil: jede Mod liegt in genau einem
    Profil. Die Datei entsteht beim ersten Einschalten; abgeschaltet ruht sie."""
    return _state(Path(profiles_dir)).is_file()


def _paused(profiles_dir: Path) -> Path:
    return _state(Path(profiles_dir)).with_name(STATE_FILE + ".off")


def pause(profiles_dir: Path) -> None:
    """Haupt-Profil abgeschaltet: der Stand ruht, „Auch in Profil“ gilt wieder."""
    state = _state(Path(profiles_dir))
    if state.is_file():
        try:
            os.replace(state, _paused(profiles_dir))
        except OSError:
            pass


def _dir_name(profiles_dir: Path) -> str:
    """Neben dem Profil-Ordner; ein eigener Profil-Ordner bekommt seinen Namen dazu,
    damit zwei Instanzen mit Profil-Ordnern im selben Ordner sich nichts teilen."""
    name = Path(profiles_dir).name
    return MAIN_DIR if name in ("", ".profiles") else f"{MAIN_DIR}-{name}"


def main_dir(profiles_dir: Path) -> Path:
    # resolve(): der Deployer öffnet „profiles/../.haupt“, das löst der Kernel am
    # echten Ordner auf – bei einem verlinkten Profil-Ordner also im Ziel des Links
    return Path(profiles_dir).resolve().parent / _dir_name(profiles_dir)


def main_profile_name(profiles_dir: Path) -> str:
    """Profilname fürs Ausrollen: ``profiles_dir / name`` ist ``main_dir()``."""
    return "../" + _dir_name(profiles_dir)


def is_separator(name: str) -> bool:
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


def save_active(profiles_dir: Path, active: list[str], datei: Path | None = None) -> bool:
    ziel = datei or _state(profiles_dir)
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
    ruht = _paused(profiles_dir)
    if not _state(profiles_dir).exists() and ruht.is_file():
        try:
            os.replace(ruht, _state(profiles_dir))   # wieder eingeschaltet
        except OSError:
            pass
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


def default_state(profiles_dir: Path) -> dict:
    """{"placed": sein Platz in der Leiste zählt, "hidden": umbenannt oder gelöscht}"""
    try:
        data = json.loads((Path(profiles_dir) / DEFAULT_PROFILE / PLACE_FILE)
                          .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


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
    order += [p for p in vorhanden if p not in order]
    if DEFAULT_PROFILE in order and not default_state(profiles_dir).get("placed"):
        order = [DEFAULT_PROFILE] + [p for p in order if p != DEFAULT_PROFILE]
    return wardrobe_last(order)


def ranked(profiles_dir: Path, active: list[str] | None = None) -> list[str]:
    """Aktivierte Profile nach ihrem Platz in der Leiste."""
    if active is None:
        active = load_active(profiles_dir) or []
    aktiv = set(active)
    return [p for p in profile_order(profiles_dir) if p in aktiv]


# ── Die Liste ────────────────────────────────────────────────────────

@dataclass
class Block:
    profile: str
    names: list[str] = field(default_factory=list)   # Trenner + Mods, oben zuerst
    body: str = ""                                   # Körper-Liste: die Körper-Mod


def _block(order: list[str], on: set[str], seen: set[str],
           fremd: set[str] = frozenset()) -> list[str]:
    """Eingeschaltete Mods eines Profils, mit den Trennern darüber, unter
    denen etwas kommt. Schon Gesehenes fällt weg. *fremd*: Trenner anderer
    Profile -- sie stehen hier nicht, ihre Mods hängen am Profil-Kopf."""
    out: list[str] = []
    trenner: str | None = None
    unter: list[str] = []          # Unter-Trenner seit dem letzten Trenner, noch ohne Mod
    for name in order:
        if is_separator(name):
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
            skip: set[str] | None = None, extra: set[str] | None = None) -> list[Block]:
    """Blöcke des Haupt-Profils. *skip*: Namen, die nie hineinkommen
    (z. B. Frameworks, die eigene Wege gehen). *extra*: so tun, als wären sie an."""
    from anvil.core import mod_owners
    seen: set[str] = set(skip or ())
    owners = mod_owners.load_owners(profiles_dir)
    from anvil.core import shared_mods
    geteilt = shared_mods.load_shared(profiles_dir).mods
    blocks = []
    reihe = ranked(profiles_dir, active)
    from anvil.core import body_lists
    listen = body_lists.load(profiles_dir)
    if listen:      # der Körper gewinnt immer und ist immer dabei
        an = read_active_mods(profiles_dir / DEFAULT_PROFILE)
        koerper = body_lists.active_body(profiles_dir, an, listen)
        an |= extra or set()
        if koerper:
            namen = [n for n in listen[koerper] if n in an and n not in seen]
            blocks.append(Block(DEFAULT_PROFILE, namen, koerper))
        # Mods anderer Körper gehen auch aus Default nicht ins Spiel
        seen |= body_lists.members(listen) - (extra or set())
        seen.update(blocks[0].names if blocks else ())
    for profil in reihe:
        pfad = profiles_dir / profil
        order = read_profile_modlist(pfad, profiles_dir)
        # Nur, was dem Profil gehört (Profile sind getrennt) -- oder was
        # Default ihm ausdrücklich teilt
        on = {n for n in read_active_mods(pfad) | (extra or set())
              if mod_owners.owner_of(n, owners) == profil or profil in geteilt.get(n, ())}
        fremd = set() if profil == DEFAULT_PROFILE else {
            n for n in order if (is_separator(n) or n.endswith("_subseparator"))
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
    ok = write_plain_modlist(ziel, namen)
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
    for datei in (_state(profiles_dir), _paused(profiles_dir)):   # auch der ruhende Stand
        roh = _raw_active(profiles_dir, datei)
        if roh is not None and old in roh:
            save_active(profiles_dir, [new if p == old else p for p in roh], datei)


def remove_profile(profiles_dir: Path, name: str) -> None:
    for datei in (_state(profiles_dir), _paused(profiles_dir)):
        roh = _raw_active(profiles_dir, datei)
        if roh is not None and name in roh:
            save_active(profiles_dir, [p for p in roh if p != name], datei)


def _raw_active(profiles_dir: Path, datei: Path | None = None) -> list[str] | None:
    """Ungefiltert – beim Umbenennen ist der alte Ordner schon weg."""
    try:
        data = json.loads((datei or _state(profiles_dir)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    roh = data.get("active") if isinstance(data, dict) else None
    return [p for p in roh if isinstance(p, str)] if isinstance(roh, list) else None
