"""Kleiderschrank: welche Art Kleidung eine Mod ist (Oberteil, Hose, Schuhe …).

Reihenfolge: Equipment-EX-Platz in der .yaml (``OutfitSlots.TorsoInner``) →
``$base: Items.Generic…Clothing`` → Pfade der Meshes im Archiv (WolvenKit:
Ordner + Dateiname) → Name der Mod. Sitzt ein Teil an mehreren Hauptstellen
(oben + Hose …), ist es ein Outfit.
"""

from __future__ import annotations

import re
from pathlib import Path

TOP, LEGS, OUTFIT, FEET = "top", "legs", "outfit", "feet"
HEAD, JEWELRY, GLASSES, HEADWEAR, OTHER = "head", "jewelry", "glasses", "headwear", "other"

# Feste Fächer in der Reihenfolge der Anzeige. HEAD ist ein Hauptfach ohne
# eigene Kleidung -- darunter liegen Schmuck, Brillen & Masken, Kopfbedeckung.
KINDS: tuple[str, ...] = (TOP, LEGS, OUTFIT, FEET, HEAD, JEWELRY, GLASSES, HEADWEAR, OTHER)
PARENT: dict[str, str] = {JEWELRY: HEAD, GLASSES: HEAD, HEADWEAR: HEAD}
KIND_KEYS: dict[str, str] = {k: f"wardrobe.kind_{k}" for k in KINDS}

# Stellen am Körper: die drei Hauptstellen und Zubehör
_MAIN = (TOP, LEGS, FEET)

# Equipment-EX: OutfitSlots.<Name> -> Stelle
_SLOT_RULES: tuple[tuple[str, str], ...] = (
    ("torso", TOP), ("shoulder", TOP), ("legs", LEGS), ("feet", FEET), ("body", OUTFIT),
    ("glasses", GLASSES), ("mask", GLASSES), ("balaclava", GLASSES), ("eye", GLASSES),
    ("head", HEADWEAR), ("wreath", JEWELRY), ("hat", HEADWEAR),
    ("neck", JEWELRY), ("ear", JEWELRY), ("finger", JEWELRY), ("wrist", JEWELRY),
    ("nose", JEWELRY), ("lip", JEWELRY), ("brow", JEWELRY), ("navel", JEWELRY),
    ("tooth", JEWELRY), ("teeth", JEWELRY), ("cheek", JEWELRY),
)
# $base: Items.<Name> -> Stelle
_BASE_RULES: dict[str, str] = {
    "genericinnerchestclothing": TOP, "genericouterchestclothing": TOP, "dress": TOP,
    "genericlegclothing": LEGS, "skirt": LEGS, "pants": LEGS, "shorts": LEGS,
    "genericfootclothing": FEET, "genericheadclothing": HEADWEAR,
    "genericfaceclothing": GLASSES, "outfit": OUTFIT, "boots": FEET, "shoes": FEET,
}
_SLOT = re.compile(r"OutfitSlots\.([A-Za-z]+)")
_BASE = re.compile(r"\$base\s*:\s*['\"]?Items\.([A-Za-z_]+)", re.I)

# Pfad im Archiv: Ordner und Spiel-Kürzel (t1_ oben, l1_ Beine, s1_ Schuhe, h1_ Kopf).
# „head“/„face“ stehen auch bei Köpfen und Gesichtern (keine Kleidung) -- nicht hier.
_FOLDERS: dict[str, str] = {
    "torso": TOP, "top": TOP, "tops": TOP, "chest": TOP, "upper": TOP,
    "legs": LEGS, "leg": LEGS, "bottom": LEGS, "bottoms": LEGS, "pants": LEGS,
    "feet": FEET, "shoes": FEET, "shoe": FEET, "boots": FEET, "footwear": FEET,
    "hats": HEADWEAR, "glasses": GLASSES,
    "jewelry": JEWELRY, "jewellery": JEWELRY, "accessories": JEWELRY,
}
# Kürzel 0 ist der Körper selbst (t0 Rumpf, l0 Beine, h0 Kopf) -- keine Kleidung
_GAME_PREFIX = re.compile(r"^(?:[a-z]+_)?([tlsh])[12]_")
_PREFIX_KIND = {"t": TOP, "l": LEGS, "s": FEET, "h": HEADWEAR}
# Wörter in Datei- und Mod-Namen (die genaueren zuerst)
_WORDS: tuple[tuple[str, str], ...] = (
    ("outfit", OUTFIT), ("bodysuit", OUTFIT), ("catsuit", OUTFIT), ("jumpsuit", OUTFIT),
    ("monokini", OUTFIT), ("swimsuit", OUTFIT), ("suit", OUTFIT),
    ("earring", JEWELRY), ("necklace", JEWELRY), ("choker", JEWELRY), ("piercing", JEWELRY),
    ("bracelet", JEWELRY), ("pendant", JEWELRY), ("rings?(?![a-z])", JEWELRY),
    ("glasses", GLASSES), ("sunglasses", GLASSES), ("visor", GLASSES), ("mask", GLASSES),
    ("hoodie", TOP),
    ("helmet", HEADWEAR), ("beanie", HEADWEAR), ("hoods?(?![a-z])", HEADWEAR), ("caps?(?![a-z])", HEADWEAR),
    ("hats?(?![a-z])", HEADWEAR),
    # Strumpf-Stiefel sind Stiefel
    (r"(?:stocking|sock)[\s_-]*boots?|boots?[\s_-]*(?:stocking|sock)", FEET),
    # Beine vor Schuhen: eine Hose mit festen Absätzen ist eine Hose
    ("pantyhose", LEGS), ("stocking", LEGS), ("tights", LEGS), ("leggings", LEGS),
    ("skirt", LEGS), ("pants", LEGS), ("jeans", LEGS), ("shorts", LEGS), ("panties", LEGS),
    ("trousers", LEGS), ("thong", LEGS),
    ("boot(?!y)", FEET), ("shoe", FEET), ("heel", FEET), ("sandal", FEET), ("sneaker", FEET),
    ("stiletto", FEET), ("loafer", FEET),
    ("dress", TOP), ("gown", TOP), ("top(?!az)", TOP), ("crop", TOP), ("shirt", TOP), ("tank", TOP),
    ("bra(?:s|lette)?(?![a-z])", TOP), ("bustier", TOP), ("corset", TOP), ("jacket", TOP), ("hoodie", TOP),
    ("coat", TOP), ("vest(?![a-z])", TOP), ("blouse", TOP), ("sweater", TOP), ("halter", TOP),
    ("bikini", OUTFIT), ("lingerie", OUTFIT),
)
_WORD_RX = tuple((re.compile(rf"(?<![a-z]){w}", re.I), k) for w, k in _WORDS)
# In Dateinamen kleben Wörter oft zusammen (cl_rufflecrop) -- dort auch mitten
# im Wort, aber nur die langen, eindeutigen
_WORD_RX_LOOSE = tuple((re.compile(w, re.I), k) for w, k in _WORDS
                       if w.isalpha() and len(w) >= 4 and w not in ("suit", "tank"))
# Kleid im Namen -- ohne Grenze vorn, damit auch „StarlightDress“ zählt
_DRESS_RX = re.compile(r"dress|gown|kleid(?!ung)", re.I)


def is_dress(name: str) -> bool:
    """Kleid: reicht über den Po (für den Körper wie ein Outfit)."""
    return bool(_DRESS_RX.search(name))


def _slot_kind(slot: str) -> str:
    s = slot.lower()
    for teil, kind in _SLOT_RULES:
        if s.startswith(teil):
            return kind
    return ""


def _records(text: str) -> list[str]:
    """Die Einträge einer TweakXL-.yaml (je Eintrag eine Zeile ohne Einrückung)."""
    eintraege: list[list[str]] = []
    for zeile in text.splitlines():
        if zeile[:1] not in ("", " ", "\t", "#", "-") and ":" in zeile:
            eintraege.append([])
        if eintraege:
            eintraege[-1].append(zeile)
    return ["\n".join(e) for e in eintraege]


def places_from_yaml(mod_dir: Path) -> set[str]:
    """Stellen aus den .yaml der Mod (``r6/tweaks``): je Eintrag der
    Equipment-EX-Platz, sonst ``$base``. Leer, wenn nichts drinsteht."""
    stellen: set[str] = set()
    try:
        dateien = [p for p in mod_dir.rglob("*") if p.suffix.lower() in (".yaml", ".yml")
                   and p.is_file()]
    except OSError:
        return set()
    for datei in dateien:
        try:
            text = datei.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for eintrag in _records(text):
            platz = {k for k in map(_slot_kind, _SLOT.findall(eintrag)) if k}
            if not platz:
                platz = {_BASE_RULES[b.lower()] for b in _BASE.findall(eintrag)
                         if b.lower() in _BASE_RULES}
            stellen |= platz
    return stellen


def _word_kind(text: str, loose: bool = False) -> str:
    for rx, kind in _WORD_RX:
        if rx.search(text):
            return kind
    if loose:
        for rx, kind in _WORD_RX_LOOSE:
            if rx.search(text):
                return kind
    return ""


def places_from_paths(paths) -> set[str]:
    """Stellen aus den Mesh-Pfaden im Archiv: Ordner, Spiel-Kürzel, Wörter."""
    gefunden: set[str] = set()
    for pfad in paths:
        teile = [t for t in re.split(r"[\\/]+", str(pfad).lower()) if t]
        if not teile or not teile[-1].endswith(".mesh"):
            continue
        datei = teile[-1][:-5]
        # Nur Hilfsdateien (Material, Schatten …) zählen nicht
        if datei.startswith(("0_", "00_", "_")) or "material" in datei:
            continue
        kind = ""
        m = _GAME_PREFIX.match(datei)
        if m:
            kind = _PREFIX_KIND[m.group(1)]
        if not kind:
            for ordner in reversed(teile[:-1]):
                if ordner in _FOLDERS:
                    kind = _FOLDERS[ordner]
                    break
                pm = _GAME_PREFIX.match(ordner + "_")
                if pm:
                    kind = _PREFIX_KIND[pm.group(1)]
                    break
        if not kind:
            kind = _word_kind(datei.replace("_", " "), loose=True)
        if kind:
            gefunden.add(kind)
    return gefunden


def places_from_name(name: str) -> set[str]:
    # „modJacket“ -> „mod Jacket“
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name or "").replace("_", " ")
    kind = _word_kind(text)
    return {kind} if kind else set()


def kind_from_places(places: set[str]) -> str:
    """Fach aus den Stellen: mehrere Hauptstellen (oben, Hose, Schuhe) →
    Outfit; sonst die Hauptstelle; nur ein Ganzkörper-Teil → Outfit; nur Zubehör → Kopfbedeckung, Brillen,
    Schmuck (in dieser Reihenfolge); nichts → ""."""
    haupt = [p for p in _MAIN if p in places]
    if len(haupt) >= 2:
        return OUTFIT
    if haupt:
        # Ganzkörper-Plätze nutzen manche Mods nur als Kniff (Aufdrucke für Schuhe)
        return haupt[0]
    if OUTFIT in places:
        return OUTFIT
    for kind in (HEADWEAR, GLASSES, JEWELRY):
        if kind in places:
            return kind
    return ""


def detect(mod_dir: Path, name: str, meshes=None) -> str:
    """Fach-Art einer Mod (``OTHER``, wenn nichts erkannt). *meshes*: Pfade im
    Archiv (WolvenKit) oder None."""
    for stellen in (places_from_yaml(mod_dir),
                    places_from_paths(meshes or ()),
                    places_from_name(name)):
        kind = kind_from_places(stellen)
        if kind:
            return kind
    return OTHER
