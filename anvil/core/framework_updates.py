"""Framework-Updates auf Nexus finden -- getrennt von den Mod-Updates.

Frameworks werden anders installiert als Mods (teils direkt in den
Spielordner). Ihre Pruefung laeuft deshalb fuer sich: pro Framework eine
Dateiliste, die neueste Hauptdatei ist das Update. Nur wenn es eins gibt,
holt Anvil noch den Aenderungstext -- darin steht meist, fuer welche
Spielversion die neue Fassung gebaut ist.
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from anvil.core.nexus_updates import (
    DATUMS_VERSION, CheckStats, NexusClient, RateLimitReached, Stopped,
    newest_main, version_key,
)

CACHE_NAME = "framework_updates.json"

# Mehr Zeilen Aenderungstext zeigt das Fenster nicht
MAX_ZEILEN = 60


@dataclass
class FwRef:
    """Ein installiertes Framework, wie die Pruefung es braucht."""

    name: str
    mod_id: int
    version: str = ""


@dataclass
class FwResult:
    """Was Nexus zu einem Framework weiss."""

    name: str
    mod_id: int
    newest: str = ""
    file_id: int = 0
    file_name: str = ""
    changelog: list[str] = field(default_factory=list)
    checked: int = 0
    uploaded: int = 0          # Hochgeladen am (neueste Hauptdatei), 0 = unbekannt
    mentions: str = ""         # Spielversionen, die die Hauptdatei nennt ("2.51")


def real_version(version: str) -> str:
    """Leer fuer Platzhalter wie "d2025.11.12.0" und Texte ohne Zahl am Anfang."""
    v = (version or "").strip()
    if v[:1] in ("v", "V") and v[1:2].isdigit():
        v = v[1:]
    # "Final", "Latest" ... sind keine Versionen -- sie laegen sonst ueber jeder Zahl
    if not v[:1].isdigit() or DATUMS_VERSION.match(v):
        return ""
    return v


def is_newer(neu: str, eigen: str) -> bool:
    neu, eigen = real_version(neu), real_version(eigen)
    return bool(neu and eigen) and version_key(neu) > version_key(eigen)


def best_version(*kandidaten: str) -> str:
    """Hoechste echte Version aus mehreren Quellen (Log, Installation, meta.ini)."""
    echte = [real_version(k) for k in kandidaten]
    echte = [k for k in echte if k]
    return max(echte, key=version_key) if echte else ""


def changelog_for(daten, neu: str, eigen: str) -> list[str]:
    """Aenderungen zwischen installierter und neuer Fassung, neueste zuerst."""
    if not isinstance(daten, dict):
        return []
    eintraege = []
    for version, zeilen in daten.items():
        v = real_version(str(version))
        if not v:
            continue
        if eigen and not is_newer(v, eigen):
            continue
        if neu and is_newer(v, neu):
            continue
        if isinstance(zeilen, str):
            zeilen = [zeilen]
        if isinstance(zeilen, list):
            eintraege.append((v, [str(z).strip() for z in zeilen if str(z).strip()]))
    eintraege.sort(key=lambda e: version_key(e[0]), reverse=True)
    ausgabe: list[str] = []
    for v, zeilen in eintraege:
        ausgabe.append(v)
        ausgabe.extend(f"  • {z}" for z in zeilen)
        if len(ausgabe) >= MAX_ZEILEN:
            return ausgabe[:MAX_ZEILEN] + ["  …"]
    return ausgabe


def evaluate(ref: FwRef, files_json, now: int) -> FwResult:
    """Neueste Hauptdatei eines Frameworks."""
    res = FwResult(name=ref.name, mod_id=ref.mod_id, checked=now)
    files = (files_json or {}).get("files") or [] if isinstance(files_json, dict) else []
    haupt = newest_main(files)
    if haupt is not None:
        res.newest = str(haupt.get("version") or "").strip()
        res.file_id = int(haupt.get("file_id") or 0)
        res.file_name = str(haupt.get("file_name") or "")
        try:
            res.uploaded = int(haupt.get("uploaded_timestamp") or 0)
        except (TypeError, ValueError):
            res.uploaded = 0
        from anvil.core.game_patch import mentioned_versions
        res.mentions = mentioned_versions(haupt.get("name"), haupt.get("file_name"),
                                          haupt.get("description"))
    return res


def run_check(client: NexusClient, game: str, refs: list[FwRef],
              now: int | None = None) -> tuple[list[FwResult], CheckStats]:
    now = now or int(time.time())
    stats = CheckStats()
    ergebnisse: list[FwResult] = []
    try:
        for ref in refs:
            try:
                daten = client.get(f"/games/{game}/mods/{ref.mod_id}/files.json")
            except (RateLimitReached, Stopped):
                raise
            except Exception as exc:  # noqa: BLE001 -- ein Framework darf den Rest nicht stoppen
                stats.fehler.append(f"{ref.name}: {exc}")
                continue
            res = evaluate(ref, daten, now)
            stats.geprueft += 1
            if is_newer(res.newest, ref.version):
                try:
                    log = client.get(f"/games/{game}/mods/{ref.mod_id}/changelogs.json")
                except (RateLimitReached, Stopped):
                    raise
                except Exception:  # noqa: BLE001 -- ohne Text geht es auch
                    log = None
                res.changelog = changelog_for(log, res.newest, ref.version)
            ergebnisse.append(res)
    except RateLimitReached:
        stats.abgebrochen = True
    except Stopped:
        stats.gestoppt = True
    except Exception as exc:  # noqa: BLE001 -- Netzfehler melden, nicht abstuerzen
        stats.fehler.append(str(exc))
    return ergebnisse, stats


# ── Ablage pro Instanz ───────────────────────────────────────────────

def load(instance_path: Path) -> dict[str, FwResult]:
    pfad = Path(instance_path) / CACHE_NAME
    if not pfad.is_file():
        return {}
    try:
        roh = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"framework_updates: cannot read {pfad}: {exc}", file=sys.stderr)
        return {}
    ergebnis: dict[str, FwResult] = {}
    alle = roh.get("frameworks") if isinstance(roh, dict) else None
    for name, eintrag in (alle.items() if isinstance(alle, dict) else []):
        if not isinstance(eintrag, dict):
            continue
        try:
            ergebnis[name] = FwResult(
                name=name, mod_id=int(eintrag.get("mod_id") or 0),
                newest=str(eintrag.get("newest") or ""),
                file_id=int(eintrag.get("file_id") or 0),
                file_name=str(eintrag.get("file_name") or ""),
                changelog=[str(z) for z in eintrag.get("changelog") or []]
                if isinstance(eintrag.get("changelog"), list) else [],
                checked=int(eintrag.get("checked") or 0),
                uploaded=int(eintrag.get("uploaded") or 0),
                mentions=str(eintrag.get("mentions") or ""),
            )
        except (TypeError, ValueError):
            continue
    return ergebnis


def save(instance_path: Path, ergebnisse: list[FwResult]) -> None:
    """Neue Ergebnisse uebernehmen; nicht gepruefte Frameworks bleiben stehen."""
    alle = load(instance_path)
    for res in ergebnisse:
        alle[res.name] = res
    daten = {"frameworks": {n: {k: v for k, v in asdict(r).items() if k != "name"}
                            for n, r in alle.items()}}
    pfad = Path(instance_path) / CACHE_NAME
    try:
        pfad.write_text(json.dumps(daten, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        print(f"framework_updates: cannot write {pfad}: {exc}", file=sys.stderr)
