"""Körper-Gedächtnis (Haupt-Profil).

Alle Körper liegen in Default. Je Körper-Mod merkt sich Anvil, welche anderen
Mods in Default dabei an oder aus waren (z. B. andere Gesichter für Eve als für
Angel). Beim Wechsel kommt der Stand des neuen Körpers zurück.

Datei: ``.profiles/Default/body_memory.json`` – ``{"Körper-Mod": {"Mod": true|false}}``.
Kleidung merkt sich der Kleiderschrank selbst; sie steht hier nicht drin.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from anvil.core.main_profile import DEFAULT_PROFILE

FILE = "body_memory.json"


def _path(profile_dir: Path) -> Path:
    return profile_dir / FILE


def load(profile_dir: Path) -> dict[str, dict[str, bool]]:
    try:
        data = json.loads(_path(profile_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, dict[str, bool]] = {}
    for body, stand in data.items():
        if isinstance(body, str) and isinstance(stand, dict):
            out[body] = {m: bool(v) for m, v in stand.items()
                         if isinstance(m, str) and isinstance(v, bool)}
    return out


def save(profile_dir: Path, memory: dict[str, dict[str, bool]]) -> bool:
    ziel = _path(profile_dir)
    tmp = ziel.with_name(ziel.name + ".anvil_tmp")
    try:
        tmp.write_text(json.dumps(memory, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                       encoding="utf-8")
        os.replace(tmp, ziel)
    except OSError:
        tmp.unlink(missing_ok=True)
        return False
    return True


def remember(on: set[str], mods: list[str]) -> dict[str, bool]:
    return {m: m in on for m in mods}


def switch(on: set[str], mods: list[str], memory: dict[str, dict[str, bool]],
           old: str, new: str) -> tuple[set[str], dict[str, dict[str, bool]]]:
    """Stand von *old* merken, den von *new* zurückholen (nur *mods*).

    Mods, die *new* noch nicht kennt, bleiben, wie sie sind. Gibt das neue
    An und das neue Gedächtnis zurück."""
    memory = {k: dict(v) for k, v in memory.items()}
    if old and old != new:
        memory[old] = remember(on, mods)
    neu = set(on)
    for m, an in memory.get(new, {}).items():
        if m not in mods:
            continue
        if an:
            neu.add(m)
        else:
            neu.discard(m)
    memory[new] = remember(neu, mods)
    return neu, memory


def sleeping(on: set[str], memory: dict[str, dict[str, bool]], active_body: str) -> set[str]:
    """Mods, die gerade aus sind, bei einem anderen Körper an waren und beim
    Wechsel auf diesen Körper aus kamen – sie gehören zum anderen und schlafen,
    bis man ihn wählt. Von Hand ausgeschaltet bleibt sichtbar."""
    eigen = memory.get(active_body, {})
    fremd = {m for body, stand in memory.items() if body != active_body
             for m, an in stand.items() if an}
    return {m for m in fremd if m not in on and eigen.get(m) is False}


def rename_mod(profiles_dir: Path, old: str, new: str) -> None:
    pfad = profiles_dir / DEFAULT_PROFILE
    mem = load(pfad)
    if not mem:
        return
    neu = {(new if b == old else b): {(new if m == old else m): v for m, v in s.items()}
           for b, s in mem.items()}
    if neu != mem:
        save(pfad, neu)


def remove_mod(profiles_dir: Path, name: str) -> None:
    pfad = profiles_dir / DEFAULT_PROFILE
    mem = load(pfad)
    neu = {b: {m: v for m, v in s.items() if m != name} for b, s in mem.items() if b != name}
    if neu != mem:
        save(pfad, neu)
