"""Mod-Updates auf Nexus finden.

Ein Nexus-Eintrag hat oft mehrere Dateien (Hauptdatei, Varianten wie
„High“/„Standard Density“, Optionen). Massgeblich ist deshalb die
installierte *Datei*: Nexus fuehrt eine Kette alte Datei → neue Datei
(``file_updates``), und deren Ende ist das Update genau dieser Datei.

Ablauf einer Pruefung (``run_check``):
1. ``updated.json`` -- eine Anfrage fuer alle Mods, die sich im letzten
   Monat geaendert haben.
2. Mods ohne Nexus-Nummer, aber mit Pruefsumme: ``md5_search``.
3. Nur fuer Mods, die neu sind oder sich seit der letzten Pruefung
   geaendert haben: ``files.json``.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

API_BASE = "https://api.nexusmods.com/v1"

# Dateien, die der Autor zurueckgezogen hat. Sie sind nie das Ziel eines
# Updates; ist die installierte Datei so markiert, gibt es einen Hinweis.
ALTE_KATEGORIEN = {"OLD_VERSION", "ARCHIVED", "REMOVED", "DELETED"}

# Platzhalter "d2025.11.12.0" -- ungefaehr der Tag der Installation, keine Version
DATUMS_VERSION = re.compile(r"^d(\d{4})\.(\d{1,2})\.(\d{1,2})(?:\.0)?$")

# Nach so langer Zeit prueft Anvil eine Mod auch ohne Aenderungsmeldung
VOLLE_PRUEFUNG_TAGE = 28

# Unter diesem Rest an Anfragen pro Stunde hoert Anvil auf
MIN_ANFRAGEN = 20

_KOPIE = re.compile(r"(?:_\d+| \(\d+\))$")


@dataclass
class ModRef:
    """Eine installierte Mod, wie die Pruefung sie braucht."""

    folder: str
    mod_id: int = 0
    file_id: int = 0
    installation_file: str = ""
    md5: str = ""
    last_check: int = 0
    version: str = ""
    name: str = ""                 # Ordner- oder Anzeigename


@dataclass
class UpdateResult:
    """Was Anvil nach der Pruefung in die meta.ini schreibt."""

    folder: str
    mod_id: int = 0
    file_id: int = 0
    version: str = ""              # Version der installierten Datei ("" = unbekannt)
    newest_file_id: int = 0        # 0 = Datei unbekannt, nur Mod-Version bekannt
    newest_version: str = ""
    newest_file_name: str = ""
    file_category: str = ""        # Kategorie der installierten Datei
    nexus_updated: int = 0
    checked: int = 0
    newest_uploaded: int = 0       # Hochgeladen am (neueste Datei)
    newest_game_versions: str = ""  # Spielversionen in Name/Beschreibung der neuesten Datei

    def meta(self) -> dict[str, str]:
        daten = {
            "newestVersion": self.newest_version,
            "newestFileId": str(self.newest_file_id or ""),
            "newestFileName": self.newest_file_name,
            "fileCategory": self.file_category,
            "lastUpdateCheck": str(self.checked),
        }
        if self.mod_id:
            daten["modid"] = str(self.mod_id)
        if self.file_id:
            daten["fileid"] = str(self.file_id)
        if self.version:
            daten["version"] = self.version
        if self.nexus_updated:
            daten["nexusUpdated"] = str(self.nexus_updated)
        # Immer schreiben, damit kein Stand einer frueheren Datei stehen bleibt
        neu = bool(self.newest_file_id)
        daten["newestUploaded"] = str(self.newest_uploaded or "") if neu else ""
        daten["newestGameVersions"] = self.newest_game_versions if neu else ""
        return daten


@dataclass
class CheckStats:
    geprueft: int = 0
    fehler: list[str] = field(default_factory=list)
    abgebrochen: bool = False      # Abfragelimit fast erreicht
    gestoppt: bool = False         # Anvil wird beendet


# ── Reine Logik ──────────────────────────────────────────────────────

_VORAB = {"alpha", "beta", "rc", "pre", "preview", "dev", "wip", "test"}


def version_key(version: str) -> tuple:
    """Vergleichsschluessel fuer Updates.

    Die Version zerfaellt in Abschnitte (an ``-``, ``_``, ``+``, Leerzeichen
    und wo nach einer Zahl Buchstaben folgen); Nullen am Ende eines
    Abschnitts zaehlen nicht: ``1`` = ``1.0``, ``2.1.1-0.16`` = ``2.1.1.0-0.16``.
    Eine Vorabversion (``1.2-beta``) liegt vor der fertigen (``1.2``).
    """
    text = re.sub(r"^v(?=\d)", "", version.strip().casefold())
    abschnitte: list[list] = [[]]
    vorab: list = []
    for teil in re.findall(r"\d+|[a-z]+|[-_+ ]", text):
        if vorab:
            vorab.append((0, int(teil)) if teil.isdigit() else (1, teil))
            continue
        if teil in _VORAB:
            vorab = [(1, teil)]
            continue
        aktuell = abschnitte[-1]
        if teil in "-_+ ":
            abschnitte.append([])
        elif teil.isdigit():
            aktuell.append((0, int(teil)))
        else:
            if aktuell and aktuell[-1][0] == 0:
                abschnitte.append([])
            abschnitte[-1].append((1, teil))
    for abschnitt in abschnitte:
        while abschnitt and abschnitt[-1] == (0, 0):
            abschnitt.pop()
    basis = tuple(tuple(a) for a in abschnitte if a)
    # Fertige Fassung (1) vor jeder Vorabversion (0) derselben Basis
    return (basis, 0 if vorab else 1, tuple(vorab))


def file_md5(path: Path, stop=lambda: False) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            if stop():
                raise Stopped()
            h.update(block)
    return h.hexdigest()


def ohne_kopie(name: str) -> str:
    """``Mod-1-2.zip`` aus ``Mod-1-2_1.zip`` oder ``Mod-1-2 (1).zip``."""
    p = Path(name.replace("\\", "/")).name
    stamm, punkt, endung = p.rpartition(".")
    if not punkt:
        stamm, endung = p, ""
    stamm = _KOPIE.sub("", stamm)
    return (f"{stamm}.{endung}" if endung else stamm).casefold()


def find_own_file(files: list[dict], ref: ModRef) -> dict | None:
    """Die installierte Datei in der Dateiliste von Nexus."""
    if ref.file_id:
        for f in files:
            if f.get("file_id") == ref.file_id:
                return f
        return None
    name = (ref.installation_file or "").strip()
    if name:
        gesucht = Path(name.replace("\\", "/")).name.casefold()
        for f in files:
            if (f.get("file_name") or "").casefold() == gesucht:
                return f
        gesucht = ohne_kopie(name)
        treffer = [f for f in files if ohne_kopie(f.get("file_name") or "") == gesucht]
        if len(treffer) == 1:
            return treffer[0]
        if treffer:
            return None
    return None


def find_by_title(files: list[dict], ref: ModRef) -> dict | None:
    """Letzter Rueckfall: Dateititel auf Nexus = Ordnername, nur wenn eindeutig.

    Die Version allein reicht nicht -- Varianten einer Mod (Kopf/Koerper)
    tragen oft dieselbe.
    """
    if ref.file_id:
        return None
    titel = _schlicht(ref.name or ref.folder)
    if titel:
        treffer = [f for f in files if _schlicht(f.get("name") or "") == titel]
        if len(treffer) == 1:
            return treffer[0]
    return None


def _schlicht(text: str) -> str:
    return " ".join(re.sub(r"[_\-.]+", " ", text).casefold().split())


def hidden_own_id(file_updates: list[dict], ref: ModRef) -> int:
    """Installierte Datei, die Nexus nicht mehr auflistet (versteckt archiviert).

    Die Kette kennt sie noch -- ueber ihre Nummer oder ihren Archivnamen.
    """
    if ref.file_id:
        return ref.file_id if any(
            _als_zahl(u.get("old_file_id")) == ref.file_id for u in file_updates or []) else 0
    name = (ref.installation_file or "").strip()
    if not name:
        return 0
    gesucht = ohne_kopie(name)
    treffer = {_als_zahl(u.get("old_file_id")) for u in file_updates or []
               if ohne_kopie(u.get("old_file_name") or "") == gesucht}
    treffer.discard(0)
    return treffer.pop() if len(treffer) == 1 else 0


def _als_zahl(wert) -> int:
    try:
        return int(wert)
    except (TypeError, ValueError):
        return 0


def chain(file_updates: list[dict], file_id: int) -> list[int]:
    """Kette alte Datei → neue Datei, ab ``file_id`` (ohne sie selbst)."""
    weiter = {}
    for u in file_updates or []:
        alt, neu = _als_zahl(u.get("old_file_id")), _als_zahl(u.get("new_file_id"))
        if alt and neu:
            weiter[alt] = neu
    folge = []
    gesehen = {file_id}
    aktuell = file_id
    while aktuell in weiter:
        aktuell = weiter[aktuell]
        if aktuell in gesehen:
            break
        gesehen.add(aktuell)
        folge.append(aktuell)
    return folge


def newest_active(files: list[dict], file_updates: list[dict], file_id: int) -> dict | None:
    """Letzter Nachfolger, den Nexus noch anbietet (nicht alt, nicht versteckt)."""
    nach_id = {f.get("file_id"): f for f in files}
    bester = None
    for fid in chain(file_updates, file_id):
        f = nach_id.get(fid)
        if f is not None and f.get("category_name") not in ALTE_KATEGORIEN:
            bester = f
    return bester


def newer_same_title(files: list[dict], eigene: dict) -> dict | None:
    """Spaeter hochgeladene Datei mit demselben Titel, ohne Eintrag in der Kette.

    Autoren laden oft eine neue Hauptdatei hoch, ohne sie mit der alten zu
    verknuepfen. Gleicher Titel heisst: dieselbe Variante, keine Option.
    """
    art = eigene.get("category_name")
    if art in ("OPTIONAL", "MISCELLANEOUS"):
        return None
    titel = _schlicht(eigene.get("name") or "")
    if not titel:
        return None
    seit = eigene.get("uploaded_timestamp") or 0
    spaeter = [f for f in files
               if f.get("file_id") != eigene.get("file_id")
               and f.get("category_name") not in ALTE_KATEGORIEN
               # nur dieselbe Art: ein Patch (UPDATE) ersetzt keine Hauptdatei
               and f.get("category_name") == art
               and _schlicht(f.get("name") or "") == titel
               and (f.get("uploaded_timestamp") or 0) > seit]
    return max(spaeter, key=lambda f: f.get("uploaded_timestamp") or 0) if spaeter else None


def newest_main(files: list[dict]) -> dict | None:
    """Die zuletzt hochgeladene Hauptdatei (Ersatz, wenn die eigene unbekannt ist)."""
    def neu(f):
        return f.get("uploaded_timestamp") or 0
    haupt = [f for f in files if f.get("category_name") == "MAIN"]
    if not haupt:
        haupt = [f for f in files if f.get("category_name") not in ALTE_KATEGORIEN]
    return max(haupt, key=neu) if haupt else None


def evaluate(ref: ModRef, files_json: dict, latest_update: int, now: int) -> UpdateResult:
    """Neueste Fassung genau der installierten Datei bestimmen."""
    files = files_json.get("files") or []
    res = UpdateResult(folder=ref.folder, mod_id=ref.mod_id, checked=now)
    res.nexus_updated = latest_update or max(
        (f.get("uploaded_timestamp") or 0 for f in files), default=0)
    updates = files_json.get("file_updates") or []
    eigene = find_own_file(files, ref)
    haupt = newest_main(files)
    versteckt = 0 if eigene is not None else hidden_own_id(updates, ref)
    if eigene is None and not versteckt:
        # Erst wenn auch die Kette die Datei nicht kennt: ueber den Titel
        eigene = find_by_title(files, ref)
    if eigene is not None:
        res.file_id = int(eigene["file_id"])
        res.version = str(eigene.get("version") or "")
        res.file_category = str(eigene.get("category_name") or "")
    else:
        res.file_id = versteckt
        if not res.file_id:
            # Ohne die eigene Datei nur ein Hinweis auf die Mod-Version --
            # bei mehreren Varianten waere jede Datei geraten
            res.newest_version = str(haupt.get("version") or "") if haupt else ""
            return res
        res.file_category = "ARCHIVED"   # versteckt archiviert
    neueste = newest_active(files, updates, res.file_id)
    if neueste is None and eigene is not None:
        neueste = newer_same_title(files, eigene)
    if neueste is not None:
        res.newest_file_id = int(neueste["file_id"])
        res.newest_file_name = str(neueste.get("file_name") or "")
        res.newest_version = str(neueste.get("version") or "")
        _hochgeladen(res, neueste)
        return res
    _hochgeladen(res, eigene or {})
    res.newest_file_id = res.file_id
    res.newest_file_name = str((eigene or {}).get("file_name") or "")
    res.newest_version = res.version
    if res.file_category in ALTE_KATEGORIEN and haupt is not None:
        # Kein Nachfolger, aber vom Autor zurueckgezogen: die aktuelle
        # Hauptdatei als Hinweis (eine Variante kann anders heissen)
        res.newest_version = str(haupt.get("version") or "")
        _hochgeladen(res, haupt)
    return res


def _hochgeladen(res: UpdateResult, datei: dict) -> None:
    """Datum und genannte Spielversionen der neuesten Datei (fuer Spiel-Patches)."""
    from anvil.core.game_patch import mentioned_versions
    try:
        res.newest_uploaded = int(datei.get("uploaded_timestamp") or 0)
    except (TypeError, ValueError):
        res.newest_uploaded = 0
    res.newest_game_versions = mentioned_versions(
        str(datei.get("name") or ""), str(datei.get("description") or ""))


def needs_files(ref: ModRef, latest_update: int | None, now: int) -> bool:
    """Lohnt die Dateiliste fuer diese Mod?"""
    if not ref.last_check:
        return True
    if now - ref.last_check > VOLLE_PRUEFUNG_TAGE * 86400:
        return True
    return bool(latest_update and latest_update > ref.last_check - 60)


# ── Netz ─────────────────────────────────────────────────────────────

class RateLimitReached(Exception):
    pass


class Stopped(Exception):
    pass


class NexusClient:
    """Einfache, blockierende Abfragen -- laeuft im Hintergrund-Thread."""

    def __init__(self, api_key: str, user_agent: str):
        self._headers = {"apikey": api_key, "User-Agent": user_agent}
        self.hourly_remaining = -1
        self.daily_remaining = -1
        self.stop = False

    def get(self, path: str):
        if self.stop:
            raise Stopped()
        if 0 <= self.hourly_remaining < MIN_ANFRAGEN or 0 <= self.daily_remaining < MIN_ANFRAGEN:
            raise RateLimitReached()
        req = urllib.request.Request(API_BASE + path, headers=self._headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                self._limits(resp.getheaders())
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            self._limits(exc.headers.items() if exc.headers else [])
            if exc.code == 429:
                raise RateLimitReached() from exc
            if exc.code == 404:
                return None
            raise

    def _limits(self, headers) -> None:
        for k, v in headers:
            k = k.lower()
            try:
                if k == "x-rl-hourly-remaining":
                    self.hourly_remaining = int(v)
                elif k == "x-rl-daily-remaining":
                    self.daily_remaining = int(v)
            except ValueError:
                pass


def run_check(client: NexusClient, game: str, refs: list[ModRef],
              progress=None, now: int | None = None) -> tuple[list[UpdateResult], CheckStats]:
    """Die ganze Pruefung. ``progress(fertig, gesamt)`` wird zwischendurch gerufen."""
    now = now or int(time.time())
    stats = CheckStats()
    ergebnisse: list[UpdateResult] = []
    try:
        geaendert = {}
        liste = client.get(f"/games/{game}/mods/updated.json?period=1m") or []
        for e in liste:
            try:
                geaendert[int(e["mod_id"])] = int(e.get("latest_file_update") or 0)
            except (KeyError, TypeError, ValueError):
                continue

        # Ohne Nexus-Nummer: per Pruefsumme nachschlagen
        for ref in refs:
            if ref.mod_id or not ref.md5:
                continue
            try:
                treffer = client.get(f"/games/{game}/mods/md5_search/{ref.md5}.json") or []
            except (RateLimitReached, Stopped):
                raise
            except Exception as exc:  # noqa: BLE001
                stats.fehler.append(f"{ref.folder}: {exc}")
                continue
            if treffer and isinstance(treffer, list):
                details = treffer[0].get("file_details") or {}
                mod = treffer[0].get("mod") or {}
                ref.mod_id = int(mod.get("mod_id") or 0)
                ref.file_id = int(details.get("file_id") or 0)
            if not ref.mod_id:
                # Nicht auf Nexus -- merken, damit nicht jeden Tag gesucht wird
                ergebnisse.append(UpdateResult(folder=ref.folder, checked=now))

        nach_mod: dict[int, list[ModRef]] = {}
        for ref in refs:
            if ref.mod_id <= 0:
                continue
            if needs_files(ref, geaendert.get(ref.mod_id), now):
                nach_mod.setdefault(ref.mod_id, []).append(ref)

        gesamt = len(nach_mod)
        for i, (mod_id, gruppe) in enumerate(nach_mod.items()):
            if progress:
                progress(i, gesamt)
            try:
                daten = client.get(f"/games/{game}/mods/{mod_id}/files.json")
            except (RateLimitReached, Stopped):
                raise
            except Exception as exc:  # noqa: BLE001 -- eine Mod darf den Rest nicht stoppen
                stats.fehler.append(f"{mod_id}: {exc}")
                continue
            if not isinstance(daten, dict):
                continue
            for ref in gruppe:
                ergebnisse.append(evaluate(ref, daten, geaendert.get(mod_id, 0), now))
                stats.geprueft += 1
        if progress:
            progress(gesamt, gesamt)
    except RateLimitReached:
        stats.abgebrochen = True
    except Stopped:
        stats.gestoppt = True
    except Exception as exc:  # noqa: BLE001 -- Netzfehler melden, nicht abstuerzen
        stats.fehler.append(str(exc))
    return ergebnisse, stats
