"""Kleiderschrank: neu installierte Mods -- Kleidung oder nicht?

Sicher Kleidung kommt beim Installieren gleich in den Kleiderschrank. Ist
etwas nicht eindeutig, fragt Anvil (``ASK`` mit Grund). Keine Kleidung
bleibt still in der Mod-Liste.
"""

from __future__ import annotations

import re
from pathlib import Path

from anvil.core import mod_translations as T
from anvil.core import wardrobe as W
from anvil.core import wardrobe_kind as K
from anvil.core import wardrobe_scan as S
from anvil.core.crash.order_rules import BODY_MESH

SURE = "sure"
ASK = "ask"
NO = "no"

# Gründe für die Frage (Schlüssel unter wardrobe.new_reason_…)
WHY_NAME = "name"          # Art nur aus dem Namen
WHY_SCRIPTS = "scripts"    # bringt Skripte mit
WHY_BODY = "body"          # Körper nicht erkannt
WHY_BODY_NAME = "body_name"  # Körper nur am Namen erraten, nicht im Archiv
WHY_KIND = "kind"          # ausdrücklich in den Kleiderschrank, aber nicht als Kleidung erkannt
WHY_PARTS = "parts"        # nur Körperteile im Archiv, aber als Kleidung eingetragen

# Körper, Köpfe, Haare liegen hier -- das ist keine Kleidung
_COMMON = re.compile(r"(?:^|/)characters/common/")
# Spiel-Kürzel 0 ist der Körper selbst (t0 Rumpf, l0 Beine, s0 Füße, h0 Kopf; auch mit Vorsilbe)
_KOERPERTEIL = re.compile(r"^(?:[a-z]+_)?[tlsh]0_")
_SKRIPTE = (".reds", ".lua", ".dll")


def _clothing_paths(paths) -> list[str]:
    raus = []
    for p in paths:
        pfad = str(p).replace("\\", "/").lower()
        if not (_COMMON.search(pfad) or _KOERPERTEIL.match(pfad.rsplit("/", 1)[-1])):
            raus.append(p)
    return raus


# Daten für andere CET-Mods (AMM-Requisiten und -Aussehen, entSpawner) -- keine Skripte
_FREMDE_DATEN = re.compile(
    r"cyber_engine_tweaks/mods/(?:appearancemenumod/(?!init\.lua$)|entspawner/data/)")


def _has_scripts(mod_dir: Path) -> bool:
    try:
        for p in mod_dir.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in _SKRIPTE:
                continue
            pfad = p.relative_to(mod_dir).as_posix().lower()
            if p.suffix.lower() == ".lua" and _FREMDE_DATEN.search(pfad):
                continue
            return True
    except OSError:
        pass
    return False


def judge(mod_dir: Path, name: str, paths, hashes, tags) -> tuple[str, str, str]:
    """(Urteil, Art, Grund). *paths*: Mesh-Pfade (WolvenKit + .xl), *hashes*:
    Prüfsummen der Archive, *tags*: erkannte Körper."""
    if (not W.archives_of(mod_dir) or BODY_MESH["f"] in hashes or BODY_MESH["m"] in hashes
            or T.looks_like_translation(name)):
        return NO, "", ""
    kleidung = _clothing_paths(paths)
    nur_teile = bool(paths) and not kleidung
    art = K.kind_from_places(K.places_from_yaml(mod_dir))
    if nur_teile:
        # Nur Körperteile, Haare … im Archiv: keine Kleidung -- steht trotzdem
        # Kleidung in der .yaml (Nippel als „Oberteil“), fragen
        return (ASK, art, WHY_PARTS) if art else (NO, "", "")
    art = art or K.kind_from_places(K.places_from_paths(kleidung))
    if not art:
        art = K.kind_from_places(K.places_from_name(name))
        return (ASK, art, WHY_NAME) if art else (NO, "", "")
    if _has_scripts(mod_dir):
        return ASK, art, WHY_SCRIPTS
    if not tags:
        return ASK, art, WHY_BODY
    # Körper nur aus dem Namen geraten (nicht in den Dateien): nicht selbst ablegen
    if not W.bodies_from_meshes(paths):
        return ASK, art, WHY_BODY_NAME
    return SURE, art, ""


def judge_chosen(urteil: tuple[str, str, str], paths, tags) -> tuple[str, str, str]:
    """Das Fach hat der Nutzer gewählt: offen ist höchstens noch der Körper."""
    if urteil[0] == SURE or (tags and W.bodies_from_meshes(paths)):
        return SURE, urteil[1], ""
    return ASK, urteil[1], WHY_BODY_NAME if tags else WHY_BODY


def check_new(mods_dir: Path, names: list[str], tool: str | None, cancelled=lambda: False,
              chosen=frozenset()
              ) -> tuple[dict, dict[str, tuple[str, str, str]]]:
    """Läuft im Hintergrund. (Ergebnis für ``wardrobe_scan.store``,
    {Mod: (Urteil, Art, Grund)}). *chosen*: Mods, deren Fach schon feststeht."""
    found: dict = {}
    ergebnis = S.scan_mods(mods_dir, names, tool, cancelled, found=found)
    urteile: dict[str, tuple[str, str, str]] = {}
    for name in names:
        if name not in ergebnis or name not in found:
            continue
        pfade, hashes, _gelesen = found[name]
        # Einsortiert wird nach der gemerkten Art (wie „Automatisch einsortieren“),
        # die Art hier ist nur der Vorschlag im Frage-Fenster
        urteile[name] = judge(mods_dir / name, name, pfade, hashes, ergebnis[name][0])
        if name in chosen:
            urteile[name] = judge_chosen(urteile[name], pfade, ergebnis[name][0])
    return ergebnis, urteile
