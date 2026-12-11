"""Frühwarnung: Fehler in den Logs, die eine Mod verraten, bevor das Spiel abstürzt.

Ein Riss ist eine Fehlerart (Regel aus ``knowledge``) bei einer Mod in einem Spiel.
Neu ist er, wenn das letzte saubere Spiel davor ihn nicht hatte -- was in jedem Spiel
steht, ist Dauerrauschen und wird nur leise gezeigt.
"""

from __future__ import annotations

import re
from pathlib import Path

from anvil.core.crash import knowledge
from anvil.core.crash.model import Crack, LogLine, Session

# Stärke je Regel; Regeln ohne Eintrag sind keine Risse (z. B. Grafiktreiber)
LEVELS = {
    "sector_mismatch": "high",
    "plugin_refused": "high",
    "script_error": "high",
    "class_missing": "high",
    "script_conflict": "medium",
    "cet_mod_load": "medium",
    "lua_nil": "low",
    "lua_other": "low",
    "resource_missing": "low",
    "tweak_error": "low",
}
_ORDER = {"high": 0, "medium": 1, "low": 2}

# redscript: „At …\r6\scripts\<mod>\<datei>.reds:2370:1: @replaceMethod(VehicleComponent) …“
_AT_FILE = re.compile(r"At (.+?\.reds):(\d+):\d+:", re.I)
_REPLACE = re.compile(r"@(replaceMethod|wrapMethod|replaceGlobal)\(\s*(\w*)\s*\)")
_FUNC = re.compile(r"\bfunc\s+(\w+)\s*\(")
_LOOKAHEAD = 12          # so viele Zeilen nach der Markierung steht die Funktion
_MAX_READ = 2 * 1024 * 1024


def rule_of(line: LogLine) -> str:
    rule = knowledge.match(line.source, line.text, line.level)
    return rule.id if rule is not None and rule.id in LEVELS else ""


def _key(rule: str, mod: str, line: LogLine) -> tuple[str, str]:
    # jeder Skript-Konflikt hat seinen eigenen Partner -- nicht unter der Mod zusammenfassen
    if rule == "script_conflict":
        return rule, line.key
    return rule, mod or line.key


def find(s: Session, baseline: Session | None, mod_of_line) -> list[Crack]:
    """Risse eines Spiels, stärkste und neue zuerst.

    *baseline*: das letzte saubere Spiel davor. Ohne gilt nichts als neu -- sonst
    meldete das erste Spiel jede alte Meldung als neuen Riss.
    *mod_of_line*: Logzeile -> Mod oder "".
    """
    known: set[tuple[str, str]] = set()
    if baseline is not None:
        for ln in baseline.lines:
            rule = rule_of(ln)
            if rule:
                known.add(_key(rule, mod_of_line(ln), ln))
    found: dict[tuple[str, str], Crack] = {}
    for ln in s.lines:
        rule = rule_of(ln)
        if not rule:
            continue
        mod = mod_of_line(ln)
        key = _key(rule, mod, ln)
        crack = found.get(key)
        if crack is None:
            found[key] = Crack(rule, LEVELS[rule], mod, 1, ln.ts, ln.text, ln.source,
                               new=baseline is not None and key not in known,
                               compared=baseline is not None)
        else:
            crack.count += 1
    return sorted(found.values(), key=lambda c: (not c.new, _ORDER[c.level], -c.count, c.first_ts))


def _game_rel(path: str) -> str:
    """Spielpfad ab ``r6/`` bzw. ``red4ext/`` aus einem Windows-Pfad im Log."""
    low = path.replace("\\", "/")
    for root in ("r6/scripts/", "red4ext/plugins/"):
        i = low.lower().find(root)
        if i >= 0:
            return low[i:]
    return ""


def _read(path: Path) -> list[str]:
    try:
        if path.stat().st_size > _MAX_READ:
            return []
        return path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


def _markers(path: Path, cache: dict | None) -> set[tuple[str, str, str]]:
    """Alle (Art, Klasse, Funktion) einer Skriptdatei; *cache* merkt nur diese, nicht den Text."""
    if cache is not None and path in cache:
        return cache[path]
    lines = _read(path)
    found = {hit for i, line in enumerate(lines) if _REPLACE.search(line)
             and (hit := _replaced_at(lines, i)) is not None}
    if cache is not None:
        cache[path] = found
    return found


def _replaced_at(lines: list[str], start: int) -> tuple[str, str, str] | None:
    """(Art, Klasse, Funktion) einer Markierung ab Zeile *start* (0-basiert)."""
    for i in range(max(0, start), min(len(lines), start + _LOOKAHEAD)):
        m = _REPLACE.search(lines[i])
        if not m:
            continue
        for j in range(i, min(len(lines), i + _LOOKAHEAD)):
            f = _FUNC.search(lines[j])
            if f:
                return m.group(1), m.group(2), f.group(1)
        return None
    return None


def conflict_partner(text: str, mod: str, mods_dir: Path | None,
                     mod_files: dict[str, list[str]], active: set[str], cache: dict | None = None) -> str:
    """Die andere eingeschaltete Mod, die dieselbe Spielfunktion ersetzt.

    redscript nennt nur die Datei, die die frühere Änderung überschreibt -- die
    andere findet man nur in den Skripten der Mods. *cache*: Markierungen schon gelesener Dateien.
    """
    m = _AT_FILE.search(text)
    if not m or mods_dir is None or not mod:
        return ""
    rel = _game_rel(m.group(1)).lower()
    own = next((f for f in mod_files.get(mod, []) if f.replace("\\", "/").lower() == rel), "")
    if not own:
        return ""
    target = _replaced_at(_read(mods_dir / mod / own), int(m.group(2)) - 1)
    if target is None:
        return ""
    for other in sorted(active):
        if other == mod:
            continue
        for f in mod_files.get(other, []):
            if f.lower().endswith(".reds") and target in _markers(mods_dir / other / f, cache):
                return other
    return ""
