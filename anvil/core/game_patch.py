"""Spielversion und Spiel-Patches (Cyberpunk 2077).

Welche Version ist installiert (RED4ext-Log, Steam-buildid), welche ist die
neueste (Steam-Neuigkeiten), und welche Mods liefen beim letzten Start nicht
(RED4ext lehnt ein Plugin ab, redscript meldet einen Fehler).

Alles hier ist ohne Qt und ohne Netz testbar; nur fetch_news() geht ins Netz.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

CACHE_NAME = "game_patch.json"
NEWS_URL = ("https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
            "?appid={appid}&count=40&maxlength=1&feeds=steam_community_announcements")

META_WAITS = "waitsForGame"
META_REASON = "waitsReason"
META_SINCE = "waitsSince"     # Datum des Patches, auf den die Mod wartet
META_FILE = "waitsFile"       # Datei-Nummer, die nicht lief
BUILD_UNKNOWN = "?"           # buildid des Spielstarts unbekannt (Steam hat danach aktualisiert)
_R4_BEREIT = "RED4ext has been successfully initialized"
REASON_DLL = "dll"
REASON_SCRIPT = "script"

_VERSION = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
# "Patch 2.51 hits …", "Update 2.3 Patch Notes", "Edgerunners 2 Update (2.5) is out now!"
_TITEL = re.compile(
    r"\b(?:patch|update|hotfix)\s*\(?\s*v?(\d+\.\d+(?:\.\d+)?)\)?"
    r"|(\d+\.\d+(?:\.\d+)?)\s+(?:patch|update|hotfix)\b", re.IGNORECASE)
# Ankuendigungen, Vorschauen und Streams sind noch kein Patch
_VORAB = re.compile(r"coming|soon|preview|overview|redstream|countdown|sneak", re.IGNORECASE)
# Ein Trailer zaehlt nur, wenn der Patch schon da ist ("is live – watch the trailer")
_TRAILER = re.compile(r"trailer|teaser", re.IGNORECASE)
_DA = re.compile(r"is live|out now|is out|hits|available now|released", re.IGNORECASE)
# Spielversionen im Text einer Mod-Datei ("for 2.51", "Patch 2.5") -- keine
# Mod-Versionen wie 2.2.3 (die haben einen dritten Teil)
_ERWAEHNT = re.compile(r"(?<![\w.])(\d\.\d{1,2})(?![\d]|\.\d)")

_R4_LADEN = re.compile(r"Loading plugin from '([^']+)'")
_R4_GELADEN = re.compile(r"\[RED4ext\] .+ has been loaded")
_R4_ABGELEHNT = re.compile(r"\[RED4ext\] .+ is incompatible with the current patch")
_R4_SPIEL = re.compile(r"\[RED4ext\] Product version: (\S+)")
_R4_DATEI = re.compile(r"\[RED4ext\] File version: (\S+)")
_R4_ZEIT = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", re.MULTILINE)
# "[INFO - Wed, 16 Dec 2026 08:53:40 +0100]" -- englische Monatsnamen, egal welche Systemsprache
_RS_ZEIT = re.compile(r"^\[[A-Z]+ - [A-Z][a-z]{2}, (\d\d?) ([A-Z][a-z]{2}) (\d{4}) "
                      r"(\d\d):(\d\d):(\d\d) ([+-])(\d\d)(\d\d)\]", re.MULTILINE)
_MONATE = {m: i for i, m in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
_CET_START = "CET version"
_CET_ABGELEHNT = "Unsupported game version"
_CET_SPIEL = re.compile(r"Game version (\S+)")
_R4_NAME = re.compile(r"\[RED4ext\] (.+?) \(version:")
_RS_FEHLER = re.compile(r"^\[ERROR - [^\]]*\](?:\s*\[[A-Z_]+\])?\s*At (.+?\.reds):\d+",
                        re.MULTILINE)
_RS_FERTIG = "Compilation complete"


# ── Versionen ────────────────────────────────────────────────────────

def game_key(version: str) -> tuple | None:
    """Vergleichsschluessel: 2.5 = 2.50 < 2.51 < 2.6; 2.3 < 2.31."""
    treffer = _VERSION.search(version or "")
    if not treffer:
        return None
    try:
        bruch = Decimal("0." + treffer.group(2))
    except InvalidOperation:
        return None
    return (int(treffer.group(1)), bruch, int(treffer.group(3) or 0))


def is_newer_game(neu: str, alt: str) -> bool:
    a, b = game_key(neu), game_key(alt)
    return a is not None and b is not None and a > b


def same_game(a: str, b: str) -> bool:
    ka, kb = game_key(a), game_key(b)
    return ka is not None and ka == kb


# ── Neueste Version (Steam-Neuigkeiten) ──────────────────────────────

@dataclass
class Patch:
    version: str = ""
    date: int = 0          # erster Beitrag zu diesem Patch, Unix-Sekunden


def patch_from_title(titel: str) -> str:
    if not titel or _VORAB.search(titel):
        return ""
    if _TRAILER.search(titel) and not _DA.search(titel):
        return ""
    treffer = _TITEL.search(titel)
    if not treffer:
        return ""
    return treffer.group(1) or treffer.group(2) or ""


def patch_from_news(items) -> Patch:
    """Hoechste Version aus den Ueberschriften; Datum = ihr erster Beitrag."""
    beste = Patch()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        version = patch_from_title(str(item.get("title") or ""))
        if not version:
            continue
        try:
            datum = int(item.get("date") or 0)
        except (TypeError, ValueError):
            datum = 0
        if not beste.version or is_newer_game(version, beste.version):
            beste = Patch(version, datum)
        elif same_game(version, beste.version) and datum and (not beste.date or datum < beste.date):
            beste.date = datum
    return beste


def fetch_news(appid: int, user_agent: str, timeout: int = 15) -> list[dict]:
    req = urllib.request.Request(NEWS_URL.format(appid=int(appid)),
                                 headers={"User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        daten = json.loads(resp.read().decode("utf-8"))
    items = (daten.get("appnews") or {}).get("newsitems") if isinstance(daten, dict) else None
    return items if isinstance(items, list) else []


# ── Steam: installierte Fassung, wartendes Update ────────────────────

def read_appmanifest(game_path: Path | None, appid: int) -> dict:
    """AppState aus steamapps/appmanifest_<id>.acf ({} ohne Steam)."""
    if game_path is None or not appid:
        return {}
    acf = Path(game_path).parent.parent / f"appmanifest_{int(appid)}.acf"
    try:
        text = acf.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    from anvil.stores.steam_utils import parse_vdf
    try:
        daten = parse_vdf(text)
    except Exception:  # noqa: BLE001 -- eine kaputte Datei heisst: weiss nicht
        return {}
    staat = daten.get("AppState") if isinstance(daten, dict) else None
    return staat if isinstance(staat, dict) else {}


def steam_update_pending(state: dict) -> bool:
    """Steam hat ein Update fuer das Spiel vorgemerkt (laedt es beim Start)."""
    if not state:
        return False
    try:
        flags = int(state.get("StateFlags") or 0)
    except (TypeError, ValueError):
        flags = 0
    if flags & 2:          # "Update erforderlich"
        return True
    ziel = str(state.get("TargetBuildID") or "").strip()
    jetzt = str(state.get("buildid") or "").strip()
    return bool(ziel and ziel != "0" and jetzt and ziel != jetzt)


def installed_version(log_version: str, log_buildid: str, state: dict, patch: Patch,
                      builds: dict | None = None) -> str:
    """Spielversion: aus dem Log -- es sei denn, Steam hat seither etwas geaendert.

    Kennt Anvil die jetzige buildid schon aus einem frueheren Log (*builds*),
    gilt deren Version -- so faellt auch ein Zurueckrollen auf. Sonst: Hat sich
    die buildid seit dem Log geaendert und die Installation ist juenger als der
    neueste Patch, ist das Spiel schon auf dem neuesten Stand.
    """
    jetzt = str(state.get("buildid") or "").strip() if state else ""
    bekannt = str((builds or {}).get(jetzt) or "") if jetzt else ""
    if bekannt:
        return bekannt
    if (log_version and patch.version and log_buildid and jetzt and jetzt != log_buildid
            and is_newer_game(patch.version, log_version)):
        try:
            aktualisiert = int(state.get("LastUpdated") or 0)
        except (TypeError, ValueError):
            aktualisiert = 0
        if patch.date and aktualisiert >= patch.date:
            return patch.version
    return log_version


# ── Mods ─────────────────────────────────────────────────────────────

def _kind(ordner: Path, name: str) -> Path | None:
    """Unterordner ohne Ruecksicht auf Gross/Klein."""
    direkt = ordner / name
    if direkt.is_dir():
        return direkt
    try:
        for p in ordner.iterdir():
            if p.name.lower() == name and p.is_dir():
                return p
    except OSError:
        pass
    return None


def _hat(ordner: Path | None, teile: tuple[str, ...], endung: str) -> bool:
    for teil in teile:
        if ordner is None:
            return False
        ordner = _kind(ordner, teil)
    if ordner is None:
        return False
    try:
        return any(p.is_file() for p in ordner.rglob(f"*{endung}"))
    except OSError:
        return False


def sensitivity(mod_path: Path | None) -> str:
    """Kann die Mod bei einem Spiel-Update kaputtgehen?

    "dll": bringt ein RED4ext-Plugin mit (fast sicher), "script": redscript
    (vielleicht), "": Archive, Texturen, Lua, ... (nein).
    """
    if mod_path is None:
        return ""
    if _hat(mod_path, ("red4ext", "plugins"), ".dll"):
        return REASON_DLL
    if _hat(mod_path, ("r6", "scripts"), ".reds"):
        return REASON_SCRIPT
    return ""


_PROGRAMM = (".dll", ".asi", ".exe")


def steam_appid(plugin) -> int:
    """Steam-Nummer des Spiels (bei mehreren die erste)."""
    nummer = getattr(plugin, "GameSteamId", 0) or 0
    if isinstance(nummer, (list, tuple)):
        nummer = nummer[0] if nummer else 0
    try:
        return int(nummer)
    except (TypeError, ValueError):
        return 0


def framework_files(fw) -> list[str]:
    """Dateien eines Frameworks laut Definition (klein, mit /)."""
    pfade = list(getattr(fw, "pattern", None) or []) + list(getattr(fw, "detect_installed", None) or [])
    return [str(p).replace("\\", "/").lower() for p in pfade]


def framework_sensitive(fw) -> bool:
    """Bringt das Framework ein Programm mit (DLL/ASI/EXE)? Lua und Skripte brechen nicht."""
    return any(p.endswith(_PROGRAMM) for p in framework_files(fw))


def mentioned_versions(*texte: str) -> str:
    """Spielversionen, die eine Mod-Datei nennt, als "2.5,2.51"."""
    funde: list[str] = []
    for text in texte:
        for v in _ERWAEHNT.findall(str(text or "")):
            if v not in funde:
                funde.append(v)
    return ",".join(funde[:12])


def mentions_game(mentions: str, version: str) -> bool:
    """Nennt die Datei diese (oder eine neuere) Spielversion?"""
    return any(v.strip() and not is_newer_game(version, v.strip())
               for v in (mentions or "").split(","))


def update_risk(installed: str, patch: Patch, sensitive: bool,
                uploaded: int, mentions: str) -> bool:
    """Ist das Mod-Update wohl fuer eine neuere Spielversion gemacht?"""
    if not sensitive or not installed or not patch.version:
        return False
    if not is_newer_game(patch.version, installed):
        return False
    if uploaded and patch.date and uploaded >= patch.date:
        return True
    for v in (mentions or "").split(","):
        v = v.strip()
        if v and is_newer_game(v, installed) and not is_newer_game(v, patch.version):
            return True
    return False


# ── Logs ─────────────────────────────────────────────────────────────

def _ab(pfad: str, anfang: str) -> str:
    """Pfad ab "red4ext/plugins/" bzw. "r6/scripts/" (Schreibweise bleibt)."""
    p = pfad.replace("\\", "/")
    i = p.lower().find(anfang)
    return p[i:] if i >= 0 else ""


def _r4_start(text: str) -> float:
    treffer = _R4_ZEIT.search(text or "")
    if not treffer:
        return 0.0
    try:
        return datetime.strptime(treffer.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
    except (ValueError, OverflowError, OSError):
        return 0.0


def _rs_start(text: str) -> float:
    treffer = _RS_ZEIT.search(text or "")
    if not treffer or treffer.group(2) not in _MONATE:
        return 0.0
    tag, mon, jahr, h, m, s, vz, zh, zm = treffer.groups()
    versatz = timedelta(hours=int(zh), minutes=int(zm)) * (-1 if vz == "-" else 1)
    try:
        return datetime(int(jahr), _MONATE[mon], int(tag), int(h), int(m), int(s),
                        tzinfo=timezone(versatz)).timestamp()
    except (ValueError, OverflowError, OSError):
        return 0.0


def red4ext_started(pfad: Path | None) -> float:
    """Startzeit eines RED4ext-Logs (erste Zeile), 0 wenn unbekannt."""
    if pfad is None:
        return 0.0
    try:
        with open(pfad, "rb") as f:
            kopf = f.read(512).decode("utf-8", errors="replace")
    except OSError:
        return 0.0
    return _r4_start(kopf)


@dataclass
class Red4extRun:
    game_version: str = ""
    initialized: bool = False   # RED4ext selbst lief mit dieser Spielversion
    file_version: str = ""      # 3.0.88.46235 -- so nennt CET die Spielversion
    started: float = 0.0        # Unix-Sekunden, erste Zeile des Logs
    loaded: list[str] = field(default_factory=list)      # red4ext/plugins/...dll
    rejected: list[str] = field(default_factory=list)
    loaded_names: list[str] = field(default_factory=list)  # klein, wie im Log


def parse_red4ext(text: str) -> Red4extRun:
    lauf = Red4extRun()
    spiel = _R4_SPIEL.search(text or "")
    lauf.game_version = spiel.group(1) if spiel else ""
    datei = _R4_DATEI.search(text or "")
    lauf.file_version = datei.group(1) if datei else ""
    lauf.started = _r4_start(text)
    lauf.initialized = _R4_BEREIT in (text or "")
    letzter = ""
    for zeile in (text or "").splitlines():
        laden = _R4_LADEN.search(zeile)
        if laden:
            letzter = _ab(laden.group(1), "red4ext/plugins/")
            continue
        if not letzter:
            continue
        if _R4_ABGELEHNT.search(zeile):
            lauf.rejected.append(letzter)
            letzter = ""
        elif _R4_GELADEN.search(zeile):
            lauf.loaded.append(letzter)
            name = _R4_NAME.search(zeile)
            if name:
                lauf.loaded_names.append(name.group(1).strip().lower())
            letzter = ""
    return lauf


@dataclass
class RedscriptRun:
    finished: bool = False                     # bis zum Ende gelaufen
    started: float = 0.0                       # Unix-Sekunden, erste Zeile
    errors: list[str] = field(default_factory=list)   # r6/scripts/...reds


def parse_redscript(text: str) -> RedscriptRun:
    lauf = RedscriptRun(finished=_RS_FERTIG in (text or ""), started=_rs_start(text))
    for pfad in _RS_FEHLER.findall(text or ""):
        rel = _ab(pfad, "r6/scripts/")
        if rel and rel not in lauf.errors:
            lauf.errors.append(rel)
    return lauf


def cet_game_version(text: str) -> str:
    """Dateiversion des Spiels beim letzten CET-Start ("3.0.88.46235").

    Leer, wenn CET diese Spielversion abgelehnt hat (die Zeile steht vor der Pruefung).
    """
    text = text or ""
    start = text.rfind(_CET_START)
    abschnitt = text[start:] if start >= 0 else text
    if _CET_ABGELEHNT in abschnitt:
        return ""
    funde = _CET_SPIEL.findall(abschnitt)
    return funde[-1] if funde else ""


def _datei_ohne_case(basis: Path, rel: str) -> bool:
    ziel = basis / rel
    if ziel.is_file():
        return True
    ordner = basis
    for teil in rel.split("/"):
        gefunden = None
        try:
            for p in ordner.iterdir():
                if p.name.lower() == teil.lower():
                    gefunden = p
                    break
        except OSError:
            return False
        if gefunden is None:
            return False
        ordner = gefunden
    return ordner.is_file()


def owners(mods: list[tuple[str, Path]], rels: list[str]) -> dict[str, str]:
    """{Pfad aus dem Log: Mod-Ordner}, der diese Datei mitbringt."""
    ergebnis: dict[str, str] = {}
    for rel in rels:
        for ordner, pfad in mods:
            if pfad is not None and _datei_ohne_case(pfad, rel):
                ergebnis[rel] = ordner
                break
    return ergebnis


# ── Ablage pro Instanz ───────────────────────────────────────────────

def load(instance_path: Path | None) -> dict:
    if instance_path is None:
        return {}
    pfad = Path(instance_path) / CACHE_NAME
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        print(f"game_patch: cannot read {pfad}: {exc}", file=sys.stderr)
        return {}
    return daten if isinstance(daten, dict) else {}


def save(instance_path: Path | None, daten: dict) -> None:
    if instance_path is None:
        return
    pfad = Path(instance_path) / CACHE_NAME
    try:
        pfad.write_text(json.dumps(daten, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        print(f"game_patch: cannot write {pfad}: {exc}", file=sys.stderr)


def cached_patch(daten: dict) -> Patch:
    roh = daten.get("patch") if isinstance(daten, dict) else None
    if not isinstance(roh, dict):
        return Patch()
    try:
        return Patch(str(roh.get("version") or ""), int(roh.get("date") or 0))
    except (TypeError, ValueError):
        return Patch()
