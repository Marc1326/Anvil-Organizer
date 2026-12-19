"""Logs finden, Zeilen datieren, Fehler herausziehen.

Cyberpunk-Mods schreiben in viele Logs mit verschiedenen Zeitformaten. Manche
Logs bekommen pro Spielstart eine neue Datei (Zeitstempel im Namen), andere
wachsen ueber alle Sitzungen (scripting.log, die Logs der CET-Mods). Damit eine
Sitzung nur ihre eigenen Zeilen bekommt, wird jede Zeile datiert.
"""

from __future__ import annotations

import os
import re
import stat
from datetime import datetime, timedelta
from datetime import time as dtime
from pathlib import Path

from anvil.core.crash.knowledge import SCRIPTS_FAILED
from anvil.core.crash.model import LogLine

# Wo Logs liegen, relativ zum Spielordner (bzw. zu .overwrite)
LOG_GLOBS = (
    "red4ext/logs/*.log",
    "red4ext/plugins/*/*.log",
    "red4ext/plugins/*/logs/*.log",
    "r6/logs/*.log",
    "r6/logs/mods/*.log",
    "bin/x64/plugins/cyber_engine_tweaks/cyber_engine_tweaks.log",
    "bin/x64/plugins/cyber_engine_tweaks/scripting.log",
    "bin/x64/plugins/cyber_engine_tweaks/mods/*/*.log",
)
ACR_PROGRAM = "bin/x64/plugins/AdvancedCrashReporter.asi"
RED4EXT_LOG_RE = re.compile(r"^red4ext-(\d{4})-(\d{2})-(\d{2})-(\d{2})-(\d{2})-(\d{2})\.log$")
CLEAN_MARK = "RED4ext has been shut down"

# Groesste Datei, die gelesen wird -- danach nur das Ende
MAX_READ = 8 * 1024 * 1024

_NAME_STAMP = re.compile(r"(\d{4})-(\d{2})-(\d{2})[-_ ](\d{2})[-_:](\d{2})[-_:](\d{2})")
_FULL_TS = (
    # [2026-12-11 13:02:57.143] -- spdlog (RED4ext, ArchiveXL, TweakXL, Codeware)
    re.compile(r"^\[(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})(?:[.,]\d+)?\]"),
    # [2026-12-03 10:53:53 UTC+01:00] -- CET
    re.compile(r"^\[(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})(?:[.,]\d+)? UTC[+-]\d{2}:\d{2}\]"),
)
# [WARN - Fri, 11 Dec 2026 13:03:04 +0100] -- redscript
_REDSCRIPT_TS = re.compile(
    r"^\[(\w+) - \w{3}, (\d{1,2}) (\w{3}) (\d{4}) (\d{2}):(\d{2}):(\d{2}) [+-]\d{4}\]")
# [12:58:59.188] oder 12:58:59 -- Uhrzeit ohne Datum
_TIME_ONLY = re.compile(r"^\[?(\d{2}):(\d{2}):(\d{2})(?:[.,]\d+)?\]?\s")
_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}

_ERROR_RE = re.compile(
    r"\[(?:error|err|critical|fatal)\]|\bERROR\b|\[ERROR\b|attempt to (?:call|index|perform|compare|concatenate)"
    r"|stack traceback|\bexception\b|\bfailed\b|\bcould not\b|\bcannot\b",
    re.IGNORECASE)
_WARN_RE = re.compile(r"\[(?:warn|warning)\]|\bWARN(?:ING)?\b|\[WARN\b", re.IGNORECASE)


def stamp_from_name(name: str) -> float | None:
    """Zeitstempel aus einem Dateinamen wie ``x-2026-12-11-12-58-17.log``."""
    m = _NAME_STAMP.search(name)
    if not m:
        return None
    try:
        return datetime(*(int(g) for g in m.groups())).timestamp()
    except ValueError:
        return None


def red4ext_start(name: str) -> float | None:
    m = RED4EXT_LOG_RE.match(name)
    if not m:
        return None
    try:
        return datetime(*(int(g) for g in m.groups())).timestamp()
    except ValueError:
        return None


def stamp_text(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y%m%d-%H%M%S")


def line_time(line: str) -> float | None:
    """Zeit einer Logzeile mit vollem Datum, oder None."""
    for rx in _FULL_TS:
        m = rx.match(line)
        if m:
            try:
                return datetime(*(int(g) for g in m.groups())).timestamp()
            except ValueError:
                return None
    m = _REDSCRIPT_TS.match(line)
    if m:
        mon = _MONTHS.get(m.group(3).lower()[:3])
        if mon:
            try:
                return datetime(int(m.group(4)), mon, int(m.group(2)), int(m.group(5)),
                                int(m.group(6)), int(m.group(7))).timestamp()
            except ValueError:
                return None
    return None


def level_of(line: str) -> str:
    """"error", "warn" oder "" fuer gewoehnliche Zeilen."""
    if _WARN_RE.search(line) and not re.search(r"\[(?:error|critical)\]", line, re.I):
        # „[warning] … failed“ bleibt eine Warnung
        return "warn"
    if _ERROR_RE.search(line):
        return "error"
    return ""


_BRACKET = re.compile(r"^\[([^\]]{0,40})\]\s*")
_DROP_TAG = re.compile(
    r"^(?:\s*\d+\s*|\s*(?:info|error|err|warn|warning|debug|trace|critical|fatal)\s*"
    r"|\d{4}-\d{2}-\d{2}.*|\d{2}:\d{2}:\d{2}.*)$", re.IGNORECASE)


def message_of(line: str) -> str:
    """Zeile ohne Zeitstempel, Thread-Nummer und Stufe -- Mod-Kuerzel wie [NCAW] bleiben."""
    m = _REDSCRIPT_TS.match(line)
    if m:
        return line[m.end():].strip()
    rest = _TIME_ONLY.sub("", line, count=1)
    while True:
        m = _BRACKET.match(rest)
        if not m or not _DROP_TAG.match(m.group(1)):
            break
        rest = rest[m.end():]
    return rest.strip()


def tag_of(message: str) -> str:
    """Kuerzel am Anfang einer Meldung, z. B. ``NCAW`` aus ``[NCAW] ERROR …``."""
    m = _BRACKET.match(message)
    return m.group(1).strip() if m else ""


_HEX = re.compile(r"0x[0-9a-fA-F]+")
_NUM = re.compile(r"\d+(?:\.\d+)?")
_SPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Zahlen und Adressen weg, damit gleiche Meldungen gleich aussehen."""
    t = _HEX.sub("#", text.lower())
    t = _NUM.sub("#", t)
    return _SPACE.sub(" ", t).strip()[:240]


def source_kind(rel: str) -> str:
    """Log-Pfad ohne Zeitstempel: gleiche Quelle ueber Sitzungen hinweg."""
    return _NUM.sub("#", rel.lower())


def read_tail(path: Path, limit: int = MAX_READ) -> str:
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            if size > limit:
                fh.seek(size - limit)
                fh.readline()
            return fh.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def date_lines(text: str, anchor: float | None = None) -> list[tuple[float | None, str]]:
    """Jede Zeile mit Zeit (oder None). Reine Uhrzeiten bekommen ihr Datum
    rueckwaerts vom ``anchor`` (letzte Aenderung der Datei): springt die Uhrzeit
    beim Rueckwaertslesen nach oben, liegt Mitternacht dazwischen."""
    raws = [r for r in text.splitlines() if r.strip()]
    times: list[float | None] = [line_time(r) for r in raws]
    if anchor is not None:
        day = datetime.fromtimestamp(anchor).date()
        later: int | None = None
        for i in range(len(raws) - 1, -1, -1):
            if times[i] is not None:
                dt = datetime.fromtimestamp(times[i])
                day, later = dt.date(), dt.hour * 3600 + dt.minute * 60 + dt.second
                continue
            m = _TIME_ONLY.match(raws[i])
            if not m:
                continue
            h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if h > 23 or mi > 59 or s > 59:
                continue
            tod = h * 3600 + mi * 60 + s
            if later is not None and tod > later + 60:
                day -= timedelta(days=1)
            later = tod
            times[i] = datetime.combine(day, dtime(h, mi, s)).timestamp()
    return list(zip(times, raws))


def lines_in_window(text: str, start: float, end: float | None,
                    anchor: float | None = None) -> list[tuple[float, str]]:
    """Datierte Zeilen zwischen ``start`` und ``end``.

    Zeilen ohne eigene Zeit (Fortsetzungen, Stack-Spuren) gehoeren zur
    Zeile davor.
    """
    out: list[tuple[float, str]] = []
    last: float | None = None
    for ts, raw in date_lines(text, anchor):
        if ts is not None:
            last = ts
        if last is None:
            continue
        if last < start or (end is not None and last > end):
            continue
        out.append((last, raw))
    return out


_REDSCRIPT_LEVEL = {"ERROR": "error", "WARN": "warn", "WARNING": "warn"}


def _limit(text: str) -> int:
    # die Liste der schuldigen Mods kann lang sein -- sie soll nicht abgeschnitten werden
    return 4000 if SCRIPTS_FAILED.search(text) else 500


def problem_lines(rel: str, dated: list[tuple[float, str]]) -> list[LogLine]:
    """Nur Fehler und Warnungen, mit Vergleichsschluessel.

    redscript schreibt die eigentliche Meldung in die Zeilen nach „At <Datei>:“ --
    die gehoeren zur Meldung davor.
    """
    kind = source_kind(rel)
    redscript = rel.lower().startswith("r6/logs/redscript")
    out: list[LogLine] = []
    open_msg = False
    for ts, raw in dated:
        head = _REDSCRIPT_TS.match(raw) if redscript else None
        if redscript:
            # die Stufe steht vorn („[ERROR - …]“) -- ein „failed“ in einer INFO-Zeile ist kein Fehler
            lvl = _REDSCRIPT_LEVEL.get(head.group(1).upper(), "") if head else ""
        else:
            lvl = level_of(raw)
        if redscript and not lvl:
            if head:
                open_msg = False
            elif open_msg and out and len(out[-1].text) < (limit := _limit(out[-1].text)):
                last = out[-1]
                # Aufzählungen („- AudioXL“) bleiben eigene Zeilen, sonst verschwimmen Namen mit Bindestrich
                sep = "\n" if raw.lstrip().startswith("- ") else " "
                text = f"{last.text}{sep}{raw.strip()}"
                if len(text) > limit:
                    # nur ganze Zeilen -- ein halber Mod-Name wäre ein falscher Name
                    open_msg = False
                    continue
                out[-1] = LogLine(last.ts, rel, last.level, text, f"{kind}|{normalize(text)}")
            continue
        if not lvl:
            continue
        msg = message_of(raw)
        if not msg:
            open_msg = False
            continue
        out.append(LogLine(ts, rel, lvl, msg[:500], f"{kind}|{normalize(msg)}"))
        open_msg = True
    return out


def whiteout_time(p: Path) -> float | None:
    """Loesch-Marke der Overlay-Schreibschicht (Zeichengeraet 0,0): Zeitpunkt des Loeschens."""
    try:
        st = os.lstat(p)
    except OSError:
        return None
    if stat.S_ISCHR(st.st_mode) and st.st_rdev == 0:
        return st.st_mtime
    return None


def drop_deleted(found: dict[str, Path], deleted: dict[str, float]) -> None:
    """Dateien entfernen, die das Spiel ueber die Schreibschicht geloescht hat.

    Die Originale im Spielordner liegen dann noch da, sind fuer das Spiel aber weg.
    """
    for rel, when in deleted.items():
        p = found.get(rel)
        try:
            if p is not None and p.stat().st_mtime <= when:
                del found[rel]
        except OSError:
            found.pop(rel, None)


def find_logs(roots: list[Path]) -> dict[str, Path]:
    """{relativer Pfad: Datei}. Gibt es eine Datei in mehreren Wurzeln, gewinnt die neuere."""
    found: dict[str, Path] = {}
    deleted: dict[str, float] = {}
    for root in roots:
        if not root or not root.is_dir():
            continue
        for pattern in LOG_GLOBS:
            for p in root.glob(pattern):
                if not p.is_file():
                    gone = whiteout_time(p)
                    if gone is not None:
                        rel = p.relative_to(root).as_posix()
                        deleted[rel] = max(gone, deleted.get(rel, 0.0))
                    continue
                rel = p.relative_to(root).as_posix()
                old = found.get(rel)
                try:
                    if old is None or p.stat().st_mtime > old.stat().st_mtime:
                        found[rel] = p
                except OSError:
                    continue
    drop_deleted(found, deleted)
    return found


def red4ext_logs(logs: dict[str, Path]) -> list[tuple[float, str, Path]]:
    """Haupt-Logs von RED4ext, aelteste zuerst: (Start, relativer Pfad, Datei)."""
    out = []
    for rel, p in logs.items():
        if not rel.startswith("red4ext/logs/"):
            continue
        t = red4ext_start(p.name)
        if t is not None:
            out.append((t, rel, p))
    return sorted(out)


def ended_clean(text: str) -> bool:
    return CLEAN_MARK in text


def last_time(text: str, anchor: float | None = None) -> float | None:
    """Zeit der letzten datierten Zeile."""
    for ts, _raw in reversed(date_lines(text, anchor)):
        if ts is not None:
            return ts
    return None


def is_cumulative(rel: str) -> bool:
    """Datei waechst ueber alle Sitzungen (kein Zeitstempel im Namen)."""
    return stamp_from_name(Path(rel).name) is None
