"""Profil „Kleiderschrank“ (Haupt-Profil): Fach-Trenner und gemerkte Plätze.

Ein Fach ist ein Trenner im Profil. Sein Ordner heißt wie das Fach (ohne „/“),
gehört der Name schon einem anderen Profil, mit Vorsatz „<Kleiderschrank> - “.
``wardrobe_places.json`` im Profil merkt sich, in welchem Fach jede Kleidung
zuletzt stand -- so erkennt der Abgleich, ob Liste oder Rechtsklick geändert hat.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from anvil.core.main_profile import WARDROBE_PROFILE as PROFILE
from anvil.core.subseparators import strip_number

PLACES_FILE = "wardrobe_places.json"
FALLBACK_PREFIX = "Kleiderschrank - "
_ENDINGS = ("_subseparator", "_separator")


@lru_cache(maxsize=1)
def prefixes() -> tuple[str, ...]:
    """„<Kleiderschrank> - “ in allen Sprachen (ein Sprachwechsel ändert den Namen)."""
    raus = {FALLBACK_PREFIX}
    for datei in (Path(__file__).resolve().parent.parent / "locales").glob("*.json"):
        try:
            titel = json.loads(datei.read_text(encoding="utf-8"))["wardrobe"]["title"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(titel, str) and titel.strip():
            raus.add(f"{titel.strip()} - ")
    return tuple(sorted(raus, key=len, reverse=True))


def is_sep(name: str) -> bool:
    return name.endswith(_ENDINGS)


def folder_part(group: str) -> str:
    """Fachname als Teil eines Ordnernamens (kein „/“, kein führender Punkt)."""
    teil = group.replace("/", "-").replace("\\", "-").strip().lstrip(".")
    # „~2“ am Ende hielte man für die stille Nummer gleicher Trenner
    teil = re.sub(r"~(\d+)$", r"-\1", teil)
    return teil or "_"


def parts(settings: dict) -> dict[str, str]:
    """Ordner-Teil je Fach, eindeutig („A/B“ und „A-B“ nicht derselbe)."""
    raus: dict[str, str] = {}
    vergeben: set[str] = set()
    for g in settings["groups"]:
        teil = basis = folder_part(g)
        i = 2
        while teil.casefold() in vergeben:
            teil = f"{basis} ({i})"
            i += 1
        vergeben.add(teil.casefold())
        raus[g] = teil
    return raus


def bare(sep: str) -> str:
    """Name eines Trenners ohne Endung und ohne Kleiderschrank-Vorsatz."""
    for endung in _ENDINGS:
        if sep.endswith(endung):
            name = strip_number(sep[: -len(endung)])    # stille Nummer gleicher Namen
            for vorn in prefixes():
                if name.startswith(vorn):
                    return name[len(vorn):]
            return name
    return ""


def group_of(sep: str, settings: dict | None = None) -> str:
    """Fach eines Trenners ("" bei Nicht-Trennern)."""
    name = bare(sep)
    if name and settings is not None:
        for g, teil in parts(settings).items():
            if name == teil:
                return g
    return name


def load(profiles_dir: Path) -> dict | None:
    try:
        daten = json.loads((profiles_dir / PROFILE / PLACES_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return daten if isinstance(daten, dict) else None


def save(profiles_dir: Path, mods: dict) -> None:
    datei = profiles_dir / PROFILE / PLACES_FILE
    inhalt = json.dumps(mods, ensure_ascii=False, sort_keys=True)
    try:
        if datei.parent.is_dir() and (not datei.is_file()
                                      or datei.read_text(encoding="utf-8") != inhalt):
            datei.write_text(inhalt, encoding="utf-8")
    except OSError as exc:
        print(f"[WARDROBE] {datei.name} nicht geschrieben: {exc}", flush=True)


def rename_mod(profiles_dir: Path, old: str, new: str) -> None:
    """Umbenannt: Kleidung behält ihren Platz; ein Fach-Trenner benennt sein Fach um."""
    plaetze = load(profiles_dir)
    if plaetze is not None and old in plaetze:
        plaetze[new] = plaetze.pop(old)
        save(profiles_dir, plaetze)
    if not is_sep(old):
        return
    from anvil.core import mod_owners
    from anvil.core import wardrobe as W
    from anvil.core import wardrobe_groups as G
    from anvil.core import main_profile
    if not main_profile.in_use(profiles_dir):
        return
    if mod_owners.load_owners(profiles_dir).get(new) != PROFILE:
        return
    s = W.load_settings(profiles_dir)
    alt = group_of(old, s)
    neu = bare(new)
    if alt not in s["groups"] or not neu or alt == neu:
        return
    if G.rename_group(s, alt, neu):
        W.save_settings(profiles_dir, s)
        if plaetze is not None:
            save(profiles_dir, {m: (neu if g == alt else g) for m, g in plaetze.items()})
