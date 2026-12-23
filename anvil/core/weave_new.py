"""Neue Kleidung im Kleiderschrank der Mod WEAVE als „Neu“ markieren.

WEAVE (Equipment-EX Extension) liest beim Spielstart jede Datei
``r6/storages/WEAVETags/custom_tags_*.json`` und hängt die Tags darin an die
Teile.  Anvil schreibt dort eine eigene Datei mit den Teilen frisch
installierter Kleidung.  Die Markierung läuft nach Spielstunden ab, nicht
nach Kalendertagen: wer eine Woche nicht spielt, findet sie noch.

Der Stand liegt in ``<profiles>/Default/weave_new.json``::

    {"hours": 5, "played": 12345.0, "mods": {"Mod": 100.0}}

``played`` zählt die Spielsekunden (nur mit Anvil gestartet), je Mod steht
der Zählerstand beim Installieren.

Eine zweite Datei gibt jeder Kleidung je Körper, für den sie gemacht ist,
einen Tag („Body EVB“) -- so lässt sie sich in WEAVE nach Körper filtern.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from anvil.core import shared_mods
from anvil.core.wardrobe import BODIES

STATE_FILE = "weave_new.json"
TAG_FILE = "custom_tags_anvil_neu.json"
BODY_FILE = "custom_tags_anvil_koerper.json"
TAG_DIR = Path("r6") / "storages" / "WEAVETags"
HOURS_DEFAULT = 5
HOURS_CHOICES = (1, 2, 3, 5, 10, 20, 50)

# Woran WEAVE in einem Mod-Ordner zu erkennen ist
_WEAVE_MARK = Path("r6") / "scripts" / "WEAVE"

_HEAD = re.compile(r"^(Items\.[^\s:#'\"]+)\s*:\s*(?:#.*)?$")
_SLOT = re.compile(r"\$[{(]([A-Za-z0-9_]+)[})]")
_RECORD = re.compile(r"^\s+\$(base|type|instances)\s*:", re.M)


# ── Teile einer Mod ──────────────────────────────────────────────────

def _flow(text: str) -> dict[str, str]:
    """``{ a: b, c: d }`` (oder ``a: b``) als dict -- nur einfache Werte."""
    inner = text.strip()
    if inner.startswith("{") and inner.endswith("}"):
        inner = inner[1:-1]
    werte = {}
    for teil in inner.split(","):
        key, sep, wert = teil.partition(":")
        if sep:
            werte[key.strip()] = wert.strip().strip("'\"")
    return werte


def _blocks(text: str):
    """(Schlüssel oder None, Zeilen darunter) je Eintrag ganz links."""
    kopf, zeilen = None, []
    for zeile in text.splitlines():
        if zeile and not zeile[0].isspace() and not zeile.startswith("#"):
            if kopf is not None:
                yield kopf, zeilen
            treffer = _HEAD.match(zeile.rstrip())
            kopf, zeilen = (treffer.group(1) if treffer else None), []
        elif kopf is not None:
            zeilen.append(zeile)
    if kopf is not None:
        yield kopf, zeilen


def _instances(zeilen: list[str]) -> list[dict[str, str]] | None:
    """Die ``$instances`` eines Eintrags, None ohne."""
    for i, zeile in enumerate(zeilen):
        if not zeile.strip().startswith("$instances:"):
            continue
        einzug = len(zeile) - len(zeile.lstrip())
        liste: list[dict[str, str]] = []
        aktuell = None
        for z in zeilen[i + 1:]:
            s = z.strip()
            if not s or s.startswith("#"):
                continue
            e = len(z) - len(z.lstrip())
            if e < einzug or (e == einzug and not s.startswith("-")):
                break
            if s.startswith("-"):
                rest = s[1:].strip()
                if rest.startswith("{"):
                    # dahinter steht oft ein Kommentar mit dem CET-Befehl
                    liste.append(_flow(rest[:rest.rfind("}") + 1]))
                    aktuell = None
                else:
                    rest = rest.split(" #")[0]
                    aktuell = _flow(rest) if ":" in rest else {}
                    liste.append(aktuell)
            elif aktuell is not None and ":" in s:
                aktuell.update(_flow(s.split(" #")[0]))
        return liste
    return None


def item_ids(text: str) -> list[str]:
    """Teile (``Items.…``) aus einer TweakXL-YAML-Datei, Varianten ausgeklappt."""
    ids: list[str] = []
    for kopf, zeilen in _blocks(text):
        if kopf is None or not _RECORD.search("\n".join(zeilen)):
            continue
        varianten = _instances(zeilen)
        if varianten:
            for werte in varianten:
                ids.append(_SLOT.sub(lambda m, w=werte: w.get(m.group(1), m.group(0)), kopf))
        else:
            ids.append(kopf)
    # Was offen bleibt, ist kein Teil, das es im Spiel gibt
    return [i for i in dict.fromkeys(ids) if not _SLOT.search(i)]


def mod_item_ids(mod_dir: Path) -> list[str]:
    ids: list[str] = []
    tweaks = mod_dir / "r6" / "tweaks"
    if not tweaks.is_dir():
        return ids
    for datei in sorted(tweaks.rglob("*")):
        if datei.suffix.lower() in (".yaml", ".yml") and datei.is_file():
            try:
                ids += item_ids(datei.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
    return list(dict.fromkeys(ids))


def weave_installed(mods_dir: Path) -> bool:
    try:
        return any((eintrag / _WEAVE_MARK).is_dir() for eintrag in mods_dir.iterdir())
    except OSError:
        return False


# ── Stand ────────────────────────────────────────────────────────────

def _state_path(profiles_dir: Path) -> Path:
    return profiles_dir / shared_mods.DEFAULT_PROFILE / STATE_FILE


def load(profiles_dir: Path) -> dict:
    stand = {"hours": HOURS_DEFAULT, "played": 0.0, "mods": {}}
    datei = _state_path(profiles_dir)
    if not datei.is_file():
        return stand
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"weave_new: failed to read {datei}: {exc}", file=sys.stderr)
        return stand
    if not isinstance(daten, dict):
        return stand
    stunden = daten.get("hours")
    if isinstance(stunden, int) and not isinstance(stunden, bool) and stunden > 0:
        stand["hours"] = stunden
    gespielt = daten.get("played")
    if isinstance(gespielt, (int, float)) and not isinstance(gespielt, bool) and gespielt >= 0:
        stand["played"] = float(gespielt)
    mods = daten.get("mods")
    if isinstance(mods, dict):
        # Später als der Zähler geht nicht -- dann gilt der Zähler
        stand["mods"] = {n: min(float(v), stand["played"]) for n, v in mods.items()
                         if isinstance(n, str) and n and isinstance(v, (int, float))
                         and not isinstance(v, bool) and v >= 0}
    return stand


def save(profiles_dir: Path, stand: dict) -> bool:
    datei = _state_path(profiles_dir)
    if not datei.parent.is_dir():
        return False
    tmp = datei.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps({"hours": stand["hours"], "played": stand["played"],
                                   "mods": stand["mods"]}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(tmp, datei)
    except OSError as exc:
        print(f"weave_new: failed to write {datei}: {exc}", file=sys.stderr)
        return False
    return True


def mark(stand: dict, names) -> list[str]:
    """Mods als neu merken; schon gemerkte behalten ihre Zeit."""
    neu = [n for n in names if n not in stand["mods"]]
    for name in neu:
        stand["mods"][name] = stand["played"]
    return neu


def left_seconds(stand: dict, name: str) -> float:
    return stand["mods"][name] + stand["hours"] * 3600 - stand["played"]


def expire(stand: dict) -> list[str]:
    """Abgelaufene entfernen, die Namen zurückgeben."""
    weg = [n for n in stand["mods"] if left_seconds(stand, n) <= 0]
    for name in weg:
        del stand["mods"][name]
    return weg


def forget_missing(stand: dict, mods_dir: Path) -> list[str]:
    weg = [n for n in stand["mods"] if not (mods_dir / n).is_dir()]
    for name in weg:
        del stand["mods"][name]
    return weg


def rename(stand: dict, old: str, new: str) -> bool:
    if old not in stand["mods"]:
        return False
    stand["mods"][new] = stand["mods"].pop(old)
    return True


# ── Datei für WEAVE ──────────────────────────────────────────────────

def tag_data(mods_dir: Path, names, tag: str) -> dict:
    items = []
    gesehen: set[str] = set()
    for name in sorted(names):
        for item_id in mod_item_ids(mods_dir / name):
            if item_id not in gesehen:
                gesehen.add(item_id)
                items.append({"id": item_id, "name": item_id.split(".", 1)[1],
                              "customTags": [tag]})
    return {"version": 1, "items": items}


def body_tag(body: str) -> str:
    """Tag im Spiel, in jeder Sprache gleich (nur „EVB“ oder „Small“ könnte
    schon ein Tag des Spiels oder einer Mod sein)."""
    return f"Body {BODIES[body]}"


def body_data(mods_dir: Path, clothing: dict[str, set[str]],
              on: set[str] = frozenset()) -> dict:
    """*clothing*: {Mod: Körper, die sie nennt}. Ohne Körper oder für jeden
    Körper: kein Tag. Bringen mehrere Mods dasselbe Teil (Vanilla- und
    EBB-Fassung), zählen die eingeschalteten (*on*), ohne eine davon alle."""
    teile: dict[str, dict[str, set[str]]] = {}
    for name in sorted(clothing):
        for item_id in mod_item_ids(mods_dir / name):
            teile.setdefault(item_id, {})[name] = clothing[name]
    items = []
    for item_id, mods in teile.items():
        zaehlt = [t for n, t in mods.items() if n in on] or list(mods.values())
        koerper = set().union(*(t for t in zaehlt if not set(BODIES) <= t))
        if koerper:
            items.append({"id": item_id, "name": item_id.split(".", 1)[1],
                          "customTags": [body_tag(b) for b in BODIES if b in koerper]})
    return {"version": 1, "items": items}


def targets(game_path: Path | None, overwrite: Path, overlay: bool,
            mounted) -> tuple[Path | None, list[Path]]:
    """(Ordner, in den geschrieben wird; Ordner, aus denen die Datei weg muss).

    Overlay: die Schreibschicht -- hängt sie gerade im Spiel, durch den
    Spielordner hindurch (in eine eingehängte Schicht direkt zu schreiben ist
    nicht erlaubt).  Lässt sich das nicht feststellen: gar nicht schreiben.
    Verlinken: direkt in den Spielordner (wie WEAVE selbst).
    """
    spiel = game_path / TAG_DIR if game_path is not None else None
    schicht = overwrite / TAG_DIR
    if not overlay:
        # Ein verlinkter Ordner zeigte in eine Mod: dort nichts ablegen
        if spiel is None or _linked(game_path, TAG_DIR):
            return None, []
        return spiel, [schicht]
    if game_path is None:
        return schicht, []
    haengt = mounted(game_path)
    if haengt is None:
        return None, []
    if haengt:
        return spiel, []
    return schicht, [spiel]


def _linked(root: Path, rel: Path) -> bool:
    ordner = root
    for teil in rel.parts:
        ordner = ordner / teil
        if ordner.is_symlink():
            return True
    return False


def write(target: Path, data: dict, also_remove: list[Path] = (),
          file: str = TAG_FILE) -> bool:
    """Datei schreiben (ohne Teile: entfernen); alte Kopien woanders weg."""
    ok = True
    for ordner in also_remove:
        alt = ordner / file
        try:
            if alt.is_file() and not alt.is_symlink():
                alt.unlink()
        except OSError as exc:
            print(f"weave_new: failed to remove {alt}: {exc}", file=sys.stderr)
    datei = target / file
    try:
        if not data["items"]:
            if datei.is_file() and not datei.is_symlink():
                datei.unlink()
            return True
        target.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, datei)
    except OSError as exc:
        print(f"weave_new: failed to write {datei}: {exc}", file=sys.stderr)
        ok = False
    return ok
