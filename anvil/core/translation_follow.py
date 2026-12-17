"""Übersetzungen folgen ihrer Haupt-Mod: ist die Haupt-Mod aus, ist auch die
Übersetzung aus (sonst bricht sie das Spiel). Jede Übersetzung einer
ausgeschalteten Haupt-Mod merkt Anvil sich pro Profil und schaltet sie mit der
Haupt-Mod wieder an.
"""

from __future__ import annotations

import json
from pathlib import Path

RESTING_FILE = "translations_resting.json"


def read_resting(profile_path: Path) -> set[str]:
    """Übersetzungen, die in diesem Profil mit ihrer Haupt-Mod angehen."""
    try:
        daten = json.loads((profile_path / RESTING_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {n for n in daten if isinstance(n, str)} if isinstance(daten, list) else set()


def write_resting(profile_path: Path, names: set[str]) -> None:
    datei = profile_path / RESTING_FILE
    try:
        if names:
            datei.write_text(json.dumps(sorted(names), ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        elif datei.exists():
            datei.unlink()
    except OSError:
        pass


def follow(active: set[str], pairs: dict[str, str],
           resting: set[str]) -> tuple[set[str], set[str]]:
    """Neuer Stand (an, ruhend) nach der Regel.

    *pairs*: {Übersetzung: Haupt-Mod}. Haupt-Mod aus → Übersetzung aus und
    ruhend (auch wenn sie nie an war). Ruhend und Haupt-Mod an → wieder an.
    Bei eingeschalteter Haupt-Mod selbst ausgeschaltet (nicht ruhend) bleibt
    aus, bis die Haupt-Mod einmal aus und wieder an geht. Ketten (Übersetzung
    einer Übersetzung) folgen bis zum Ende.
    """
    an = set(active)
    ruht = {t for t in resting if t in pairs}
    for _runde in range(len(pairs) + 1):
        vorher = (set(an), set(ruht))
        for t, haupt in pairs.items():
            if haupt in an:
                if t in ruht:
                    an.add(t)
                    ruht.discard(t)
            else:
                an.discard(t)
                ruht.add(t)
        if (an, ruht) == vorher:
            break
    return an, ruht


def rename_resting(profile_path: Path, old: str, new: str) -> None:
    ruht = read_resting(profile_path)
    if old in ruht:
        write_resting(profile_path, (ruht - {old}) | {new})
