"""Spint: jeder Körper hat eine ID -- welche Kleidung zu ihm gehört und was
davon an ist. Beim Körperwechsel wird der Stand der alten ID gemerkt und der
der neuen zurückgeholt.

Gespeichert in ``.profiles/Kleiderschrank/wardrobe_ids.json``::

    {"body": "eve",                       # zuletzt angewandte ID
     "ids": {"eve": {"in": [...],         # gehört von Hand dazu
                     "out": [...],        # gehört von Hand nicht dazu
                     "on": {"Mod": true}}},
     "ask": {"Mod": ["Profil", ...]}}     # „?“-Kleidung, nach der einmal gefragt wird

Ohne Eintrag gehört Kleidung zu jeder ID, auf deren Körper sie laut Name oder
Archiv passt. Kleidung ohne erkennbaren Körper („?“) gehört zu allen IDs,
solange sie keiner von Hand zugeordnet ist.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from anvil.core import wardrobe as W
from anvil.core.main_profile import WARDROBE_PROFILE

FILE = "wardrobe_ids.json"
VANILLA = "vanilla"


def id_of(body: str) -> str:
    """Kein Körper an = der Körper des Spiels."""
    return body or VANILLA


def _path(profiles_dir: Path) -> Path:
    return Path(profiles_dir) / WARDROBE_PROFILE / FILE


def _names(value) -> set[str]:
    return {n for n in value if isinstance(n, str) and n} if isinstance(value, list) else set()


def load(profiles_dir: Path) -> dict:
    daten = {"body": None, "ids": {}, "ask": {}}
    datei = _path(profiles_dir)
    if not datei.is_file():
        return daten
    try:
        roh = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"wardrobe_ids: failed to read {datei}: {exc}", file=sys.stderr)
        return daten
    if not isinstance(roh, dict):
        return daten
    if isinstance(roh.get("body"), str):
        daten["body"] = roh["body"]
    for tag, wert in (roh.get("ids") or {}).items():
        if not isinstance(tag, str) or not tag or not isinstance(wert, dict):
            continue
        an = wert.get("on") if isinstance(wert.get("on"), dict) else {}
        daten["ids"][tag] = {"in": _names(wert.get("in")), "out": _names(wert.get("out")),
                             "on": {m: bool(v) for m, v in an.items() if isinstance(m, str)}}
    for mod, wo in (roh.get("ask") or {}).items():
        if isinstance(mod, str) and mod:
            daten["ask"][mod] = sorted(_names(wo))
    return daten


def save(profiles_dir: Path, daten: dict) -> bool:
    datei = _path(profiles_dir)
    roh = {"body": daten.get("body"),
           "ids": {t: {"in": sorted(v["in"]), "out": sorted(v["out"]),
                       "on": dict(sorted(v["on"].items()))}
                   for t, v in sorted(daten["ids"].items())},
           "ask": dict(sorted(daten.get("ask", {}).items()))}
    try:
        datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_suffix(".tmp")
        tmp.write_text(json.dumps(roh, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(datei)
    except OSError as exc:
        print(f"wardrobe_ids: failed to write {datei}: {exc}", file=sys.stderr)
        return False
    return True


def entry(daten: dict, tag: str) -> dict:
    return daten["ids"].setdefault(tag, {"in": set(), "out": set(), "on": {}})


def assigned(daten: dict) -> set[str]:
    """Kleidung, die irgendeiner ID von Hand zugeordnet ist."""
    return set().union(*(v["in"] for v in daten["ids"].values())) if daten["ids"] else set()


def members(daten: dict, tag: str, clothing: dict[str, set[str]],
            addons: dict[str, str] | None = None,
            addon_own: dict[str, set[str]] | None = None) -> set[str]:
    """Kleidung der ID *tag*. *clothing*: {Mod: Körper, auf die sie passt}.
    *addons*: {Zusatz: Haupt-Mod}; *addon_own*: eigene Körper der Zusätze
    (leer = folgt der Haupt-Mod)."""
    addons = addons or {}
    addon_own = addon_own or {}
    e = daten["ids"].get(tag, {"in": set(), "out": set()})
    von_hand = assigned(daten)

    def selbst(m: str, tags: set[str]) -> bool:
        if m in e["in"]:
            return True
        if m in e["out"]:
            return False
        passt = W.fits(tag, tags)
        if passt is None:
            return m not in von_hand
        return passt

    drin = set()
    folgen = []
    for m, tags in clothing.items():
        if m in addons and addons[m] in clothing and not addon_own.get(m) \
                and m not in e["in"] and m not in e["out"]:
            folgen.append(m)
            continue
        if selbst(m, addon_own.get(m) or tags):
            drin.add(m)
    # Haupt-Mod passt nicht, ein eigener Zusatz schon: sie gehört mit dazu
    for z, kern in addons.items():
        if z in drin and kern in clothing and kern not in e["out"]:
            drin.add(kern)
    # Zusätze ohne eigenen Körper folgen ihrer Haupt-Mod (auch einer, die erst
    # über einen anderen Zusatz dazukam)
    for m in folgen:
        if addons[m] in drin:
            drin.add(m)
    # Ohne ihre Haupt-Mod nützt ein Zusatz nichts
    return {m for m in drin if not (m in addons and addons[m] in clothing
                                    and addons[m] not in drin)}


def switch(daten: dict, old: str | None, new: str, on: set[str],
           clothing: dict[str, set[str]], addons: dict[str, str] | None = None,
           addon_own: dict[str, set[str]] | None = None) -> set[str]:
    """Körper *old* → *new*: Stand von *old* merken, den von *new* holen.
    Gibt die eingeschaltete Kleidung danach zurück (nur Kleidung).

    Noch nie für *new* Gesehenes: was an ist, bleibt an; was aus ist, geht an,
    wenn es nicht zu *old* gehörte (es war aus, weil es dort nicht passte). Ohne
    *old* (erster Abgleich) bleibt alles, wie es ist."""
    addons = addons or {}
    on = set(on) & set(clothing)
    alt = members(daten, old, clothing, addons, addon_own) if old is not None else None
    if old is not None and old != new:
        entry(daten, old)["on"].update({m: m in on for m in alt})
    gemerkt = entry(daten, new)["on"]
    drin = members(daten, new, clothing, addons, addon_own)
    neu = set()
    for m in drin:
        if m in gemerkt:
            wert = gemerkt[m]
        elif m in on:
            wert = True
        else:
            wert = alt is not None and m not in alt
        if wert:
            neu.add(m)
    # Ein Zusatz nie ohne seine Haupt-Mod
    neu -= {z for z, k in addons.items() if z in neu and k in clothing and k not in neu}
    entry(daten, new)["on"].update({m: m in neu for m in drin})
    daten["body"] = new
    return neu


def remember(daten: dict, tag: str, on: set[str], clothing: dict[str, set[str]],
             addons=None, addon_own=None) -> None:
    """Jetzigen Stand für *tag* merken (vor dem Speichern beim Beenden u. ä.)."""
    drin = members(daten, tag, clothing, addons, addon_own)
    entry(daten, tag)["on"].update({m: m in on for m in drin})


def set_member(daten: dict, tag: str, mods, belongs: bool,
               clothing: dict[str, set[str]], addons=None, addon_own=None) -> None:
    """Rechtsklick „Gehört zu Körper …“: von Hand dazu oder heraus."""
    e = entry(daten, tag)
    for m in mods:
        e["in"].discard(m)
        e["out"].discard(m)
    automatisch = members(daten, tag, clothing, addons, addon_own)
    for m in mods:
        passt = W.fits(tag, (addon_own or {}).get(m) or clothing.get(m, set()))
        if belongs and passt is not True:
            # auch „?“: sonst gehörte sie nur, solange sie niemandem gehört
            e["in"].add(m)
        elif not belongs and m in automatisch:
            e["out"].add(m)
        daten["ask"].pop(m, None)


def import_profiles(daten: dict, sources: list[tuple[str, set[str], set[str], set[str]]],
                    clothing: dict[str, set[str]]) -> None:
    """Umzug aus den alten Körper-Profilen. *sources*: (Profil, Körper-Tags,
    Kleidung darin, dort an). Nur ein Profil mit genau einem Körper gibt seine
    Kleidung an diese ID (mit An/Aus); bei mehreren Körpern entscheidet nur die
    Mod selbst. Was danach „?“ bleibt, landet in ``ask`` (mit den Profilen)."""
    for _profil, tags, drin, an in sources:
        if len(tags) != 1:
            continue
        tag = next(iter(tags))
        e = entry(daten, tag)
        for m in drin & set(clothing):
            # Passt sie laut Mod ohnehin, braucht es keinen Eintrag von Hand
            if W.fits(tag, clothing[m]) is not True:
                e["in"].add(m)
            e["on"][m] = m in an
    von_hand = assigned(daten)
    wo: dict[str, set[str]] = {}
    for profil, _tags, drin, _an in sources:
        for m in drin:
            wo.setdefault(m, set()).add(profil)
    for m, tags in clothing.items():
        if not tags and m not in von_hand:
            daten["ask"][m] = sorted(set(daten["ask"].get(m, [])) | wo.get(m, set()))


def rename_mod(profiles_dir: Path, old: str, new: str) -> None:
    """Mod umbenannt: Zuordnung und gemerktes An/Aus ziehen mit."""
    if not _path(profiles_dir).is_file():
        return
    daten = load(profiles_dir)
    geaendert = False
    for e in daten["ids"].values():
        for menge in (e["in"], e["out"]):
            if old in menge:
                menge.discard(old)
                menge.add(new)
                geaendert = True
        if old in e["on"]:
            e["on"][new] = e["on"].pop(old)
            geaendert = True
    if old in daten["ask"]:
        daten["ask"][new] = daten["ask"].pop(old)
        geaendert = True
    if geaendert:
        save(profiles_dir, daten)


def remove_mod(profiles_dir: Path, name: str) -> None:
    """Mod gelöscht: aus allen IDs nehmen."""
    if not _path(profiles_dir).is_file():
        return
    daten = load(profiles_dir)
    geaendert = daten["ask"].pop(name, None) is not None
    for e in daten["ids"].values():
        for menge in (e["in"], e["out"]):
            if name in menge:
                menge.discard(name)
                geaendert = True
        if e["on"].pop(name, None) is not None:
            geaendert = True
    if geaendert:
        save(profiles_dir, daten)
