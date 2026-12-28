"""Logs jeder Spielsitzung sichern, bevor das Spiel sie loescht.

RED4ext haelt nur die letzten Logs, die Momentaufnahmen von Advanced Crash
Reporter werden beim naechsten Start ueberschrieben. Deshalb wird nach jedem
Spiel kopiert, was zu dieser Sitzung gehoert: Logs mit Zeitstempel im Namen
ganz (ueber 8 MB nur das Ende), wachsende Logs (scripting.log, CET-Mods) nur mit den Zeilen dieser
Sitzung. Der Spielordner wird dabei nur gelesen.

Aufbau::

    <Instanz>/.crash_help/
        settings.json          Einstellungen des Crash-Helpers
        launches.json          Spielstarts aus Anvil (Profil, aktive Mods, Grafikspeicher)
        seen.json              schon Gesichertes (Ausgedünntes kommt nicht wieder)
        bisect.json            laufendes Halbieren
        sessions/<Stempel>/    eine Sitzung
            session.json
            logs/<Pfad>        Logs dieser Sitzung
            report/<Ordner>/   Absturzbericht des Spiels
            acr/<Datei>        Bericht von Advanced Crash Reporter
            mod-inventory.txt  was das Spiel beim Start in den Mod-Ordnern sah (ACR)
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from anvil.core.crash import inventory as I
from anvil.core.crash import logs as L
from anvil.core.crash import reports as R

FOLDER = ".crash_help"
KEEP_CRASHES = 30
KEEP_CLEAN = 5
_SKIP_REPORT_FILES = {"sav.dat", "screenshot.png", ".ready"}
_MAX_FILE = 8 * 1024 * 1024
_REPORT_GRACE = 120     # so lange darf ein Bericht nach dem letzten Lebenszeichen noch kommen
_START_MATCH = 30       # Prozessstart im Bericht vs. RED4ext-Start: gemessen 1-3 s
_FIRST_LOGS = 300       # Logs, die so kurz nach dem Start angelegt wurden, gehoeren sicher zur Sitzung


def _nearest(born: float, starts: list[float]) -> float | None:
    """Der Sitzungsstart, der am naechsten am Prozessstart liegt (oder keiner)."""
    best = min(starts, key=lambda s: abs(s - born), default=None)
    return best if best is not None and abs(best - born) <= _START_MATCH else None


def _belongs(t: float, born: float | None, start: float, lo: float, hi: float,
             starts: list[float]) -> bool:
    """Gehoert ein Bericht (Zeit t, Prozessstart born) zur Sitzung ab start?

    Kennt der Bericht seinen Prozessstart, entscheidet nur der (naechster Start gewinnt --
    nach einem schnellen Neustart liegen zwei Spiele dicht beieinander). Nur ohne ihn
    zaehlt das Zeitfenster lo..hi -- das darf nicht bis zum naechsten RED4ext-Log reichen,
    weil dazwischen Logs fehlen koennen.
    """
    if born is not None:
        return _nearest(born, starts) == start
    return lo <= t <= hi


def _report_ready(folder: Path, now: float) -> bool:
    """Das Spiel legt ``.ready`` ab, wenn der Bericht fertig ist. Ohne Marke
    zaehlt er erst, wenn er eine Weile nicht mehr geaendert wurde."""
    if (folder / ".ready").exists():
        return True
    try:
        return now - folder.stat().st_mtime > _REPORT_GRACE
    except OSError:
        return False


def base_dir(instance_path: Path) -> Path:
    return Path(instance_path) / FOLDER


def loaded_group(base: Path) -> str:
    """Geladene Profil-Gruppe der Instanz: andere Gruppen haben andere Mods."""
    from anvil.core import profile_groups
    from anvil.core.instance_manager import InstanceManager
    instance = Path(base).parent
    return profile_groups.current(InstanceManager(instance.parent).load_instance(instance.name))


def sessions_dir(base: Path) -> Path:
    return base / "sessions"


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=2, ensure_ascii=False))
        os.replace(tmp, path)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# ── Einstellungen ────────────────────────────────────────────────────

DEFAULT_SETTINGS = {"auto_archive": True, "vram": True}


def load_settings(base: Path) -> dict:
    data = _read_json(base / "settings.json", {})
    out = dict(DEFAULT_SETTINGS)
    if isinstance(data, dict):
        out.update({k: bool(v) for k, v in data.items() if k in DEFAULT_SETTINGS})
    return out


def save_settings(base: Path, settings: dict) -> None:
    _write_json(base / "settings.json",
                {k: bool(settings.get(k, v)) for k, v in DEFAULT_SETTINGS.items()})


# ── Spielstarts aus Anvil ────────────────────────────────────────────

def record_launch(base: Path, when: float, profile: str, active_mods: list[str],
                  own_target=()) -> None:
    """*own_target*: Mods unter Trennern mit eigenem Zielordner (landen woanders im Spiel)."""
    data = _read_json(base / "launches.json", [])
    if not isinstance(data, list):
        data = []
    data.append({"time": when, "profile": profile, "active_mods": list(active_mods),
                 "own_target": sorted(own_target), "group": loaded_group(base)})
    _write_json(base / "launches.json", data[-50:])


def record_vram(base: Path, launch_time: float, summary: dict) -> None:
    data = _read_json(base / "launches.json", [])
    if not isinstance(data, list):
        return
    for rec in reversed(data):
        try:
            same = isinstance(rec, dict) and abs(float(rec.get("time", 0)) - launch_time) < 1
        except (TypeError, ValueError):
            continue
        if same:
            rec["vram"] = summary
            _write_json(base / "launches.json", data)
            return


def _launch_for(launches: list, start: float) -> dict:
    """Der Anvil-Start, der zu einer Sitzung gehoert (bis 3 Minuten vor dem Log)."""
    best: dict = {}
    for rec in launches if isinstance(launches, list) else []:
        try:
            t = float(rec.get("time", 0))
        except (TypeError, ValueError, AttributeError):
            continue
        if start - 180 <= t <= start + 15:
            best = rec
    return best


# ── Sichern ──────────────────────────────────────────────────────────

def _copy_tail(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = src.stat()
        if st.st_size <= _MAX_FILE:
            shutil.copy2(src, dst)
            return
        dst.write_text(L.read_tail(src, _MAX_FILE), encoding="utf-8")
        # Zeit behalten: reine Uhrzeiten werden von ihr aus datiert
        os.utime(dst, (st.st_mtime, st.st_mtime))
    except OSError:
        return


def _copy_report(folder: Path, dst: Path) -> None:
    for p in folder.rglob("*"):
        if not p.is_file() or p.name in _SKIP_REPORT_FILES:
            continue
        target = dst / p.relative_to(folder)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(p, target)
        except OSError:
            continue


def _alive_until(start: float, window_end: float, r4_path: Path, r4_text: str,
                 logs: dict[str, Path], mine: list[float]) -> float:
    """Bis hier wird gesammelt: letztes Lebenszeichen + Nachlauf, hoechstens window_end.

    Lebenszeichen: RED4ext-Log, frueh angelegte Logs und ``mine`` (eigene Berichte,
    letzte Zeilen der wachsenden Logs).
    """
    alive = [L.last_time(r4_text) or start, *mine]
    for p in [r4_path, *logs.values()]:
        st = L.stamp_from_name(p.name) if p is not r4_path else start
        if st is None or not (start - 30 <= st <= start + _FIRST_LOGS):
            continue
        try:
            alive.append(p.stat().st_mtime)
        except OSError:
            continue
    return min(window_end, max(alive) + _REPORT_GRACE)


def _archive_one(target: Path, start: float, window_end: float, r4_path: Path, r4_text: str,
                 logs: dict[str, Path], engine: list[tuple[float, Path, float | None]],
                 acr_all: list[tuple[float, Path, bool, float | None]],
                 launches: list, game_version: str, now: float, starts: list[float]) -> dict:
    clean = L.ended_clean(r4_text)
    # Berichte anderer Prozesse zeigen: ab da lief schon ein anderes Spiel (dessen Log fehlt)
    others = [b for _t, _f, b in engine if b is not None and b > start + _START_MATCH] + \
             [b for _t, _p, _w, b in acr_all if b is not None and b > start + _START_MATCH]
    cap = min([window_end] + [b - 1 for b in others])
    my_engine = [(t, f) for t, f, born in engine if born is not None and _nearest(born, starts) == start]
    my_acr = [(t, p, w) for t, p, w, born in acr_all if born is not None and _nearest(born, starts) == start]
    excerpts: dict[str, list[tuple[float, str]]] = {}
    for rel, p in logs.items():
        if not L.is_cumulative(rel):
            continue
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        if mtime >= start - 15:
            dated = L.lines_in_window(L.read_tail(p), start - 5, cap, mtime)
            if dated:
                excerpts[rel] = dated
    # Ende = letztes sicheres Lebenszeichen (+ Nachlauf), auch die wachsenden Logs zaehlen
    window_end = _alive_until(start, cap, r4_path, r4_text, logs,
                              [t for t, _f in my_engine] + [t for t, _p, _w in my_acr]
                              + [d[-1][0] for d in excerpts.values()])
    # Berichte ohne Prozessstart: nur, was in dieses Fenster faellt
    until = min(window_end + 5, cap)   # nie ueber den naechsten Spielstart hinaus
    my_engine += [(t, f) for t, f, born in engine if born is None and start <= t <= until]
    my_acr += [(t, p, w) for t, p, w, born in acr_all if born is None and start <= t <= until]
    last_seen = L.last_time(r4_text) or start
    files = []
    for rel, p in sorted(logs.items()):
        dst = target / "logs" / rel
        if rel in excerpts:
            dated = excerpts[rel]
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text("\n".join(line for _t, line in dated) + "\n", encoding="utf-8")
            # Auszug traegt die Zeit seiner letzten Zeile -- daran haengen reine Uhrzeiten
            os.utime(dst, (dated[-1][0], dated[-1][0]))
            last_seen = max(last_seen, dated[-1][0])
            files.append(rel)
            continue
        if L.is_cumulative(rel):
            continue
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        if mtime < start - 15:
            continue
        st = L.stamp_from_name(p.name)
        if st is None or not (start - 30 <= st <= window_end):
            continue
        _copy_tail(p, dst)
        t = L.last_time(L.read_tail(p, 256 * 1024), mtime)
        if t is not None and t <= window_end:
            last_seen = max(last_seen, t)
        files.append(rel)
    reports = []
    for t, folder in my_engine:
        if _report_ready(folder, now):
            _copy_report(folder, target / "report" / folder.name)
            reports.append(folder.name)
            last_seen = max(last_seen, t)
    acr_files = []
    newest_watch: tuple[float, Path] | None = None
    for t, p, watch in my_acr:
        if watch:
            if newest_watch is None or t > newest_watch[0]:
                newest_watch = (t, p)
            continue
        _copy_tail(p, target / "acr" / p.name)
        acr_files.append(p.name)
        last_seen = max(last_seen, t)
    if newest_watch is not None and not clean:
        _copy_tail(newest_watch[1], target / "acr" / "watch-last.txt")
        acr_files.append("watch-last.txt")
    launch = _launch_for(launches, start)
    return {
        "stamp": target.name,
        "start": start,
        "end": last_seen,
        "ended": "clean" if clean else "crash",
        "profile": launch.get("profile", ""),
        "active_mods": launch.get("active_mods"),
        "own_target": launch.get("own_target"),
        "group": launch.get("group") or loaded_group(target.parent.parent),
        "vram": launch.get("vram"),
        "game_version": game_version,
        "files": files,
        "reports": reports,
        "acr": acr_files,
    }


def _copy_inventory(roots: list[Path], target: Path, start: float, end: float) -> str:
    """Die Liste von ACR mitnehmen, wenn sie beim Start dieser Sitzung entstand.

    "ok", "unreadable" (Datei aus dieser Sitzung, Aufbau unbekannt), "none" (keine
    Datei oder eine aeltere: ACR lief nicht) oder "" (schon von einem spaeteren Start
    ueberschrieben -- ob ACR lief, weiss niemand).
    """
    path = I.find(roots)
    if path is None:
        return "none"
    inv = I.read(path)
    try:
        when_ = inv.captured if inv is not None else path.stat().st_mtime
    except OSError:
        return ""
    if when_ > min(end, start + _FIRST_LOGS):
        return ""
    if when_ < start - _START_MATCH:
        return "none"
    if inv is None:
        return "unreadable"
    try:
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target / I.FILE_NAME)
    except OSError:
        # keine halbe Kopie liegen lassen -- die saehe spaeter wie ein neuer Aufbau aus
        try:
            (target / I.FILE_NAME).unlink(missing_ok=True)
        except OSError:
            pass
        return ""
    return "ok"


def sync(base: Path, roots: list[Path], queue: Path | None, *, running: bool,
         now: float, game_version: str = "", stop=None, game_ended: bool = False) -> list[str]:
    """Neue, abgeschlossene Sitzungen sichern. Gibt ihre Stempel zurueck.

    ``stop`` (optional) wird zwischen den Sitzungen gefragt -- True bricht ab.
    """
    stop = stop or (lambda: False)
    sdir = sessions_dir(base)
    logs = L.find_logs(roots)
    r4 = L.red4ext_logs(logs)
    engine = [(t, f, _engine_session_start(f)) for t, f in R.list_engine_reports(queue)]
    acr_all = [(t, p, w, R.acr_session_start(p)) for t, p, w in R.list_acr_reports(roots)]
    launches = _read_json(base / "launches.json", [])
    seen = _load_seen(base)
    new: list[str] = []
    windows: list[tuple[float, float]] = []   # Sitzungen ohne session.json (laufend / noch offen)
    for i, (start, _rel, path) in enumerate(r4):
        if stop():
            _save_seen(base, seen)   # schon Gesichertes nicht vergessen
            return new
        nxt = r4[i + 1][0] if i + 1 < len(r4) else None
        window_end = (nxt - 1) if nxt else now
        if nxt is None and running:
            windows.append((start, window_end))
            continue
        stamp = L.stamp_text(start)
        target = sdir / stamp
        if (target / "session.json").is_file() or stamp in seen["sessions"]:
            continue
        text = L.read_tail(path)
        if (nxt is None and not game_ended and not L.ended_clean(text)
                and _recently_written(path, now)):
            windows.append((start, window_end))
            continue   # das Spiel schreibt noch -- es laeuft, auch wenn Anvil es nicht gestartet hat
        meta = _archive_one(target, start, window_end, path, text, logs, engine, acr_all,
                            launches, game_version, now, [s for s, _rel, _p in r4])
        meta["inventory"] = _copy_inventory(roots, target, start, window_end)
        _write_json(target / "session.json", meta)
        seen["sessions"].append(stamp)
        seen["reports"].extend(meta["reports"] + [a for a in meta["acr"] if a != "watch-last.txt"])
        new.append(stamp)
    # Absturzberichte ohne Log: aeltere Abstuerze, deren Logs schon geloescht sind
    known = _known_windows(sdir) + windows
    starts = sorted({s for s, _rel, _p in r4} | {a for a, _b in known})
    live_since = r4[-1][0] - 5 if (running and r4) else None
    metas = _session_metas(sdir)
    with_log = [s for s, _rel, _p in r4] + [a for a, _b in windows] + \
        [m["start"] for _mp, m in metas if not m.get("report_only")]
    # nur Sitzungen, denen _attach_late noch etwas nachreicht (oder die noch offen sind)
    serving = windows + [(m["start"], float(m.get("end") or m["start"])) for _mp, m in metas
                         if not m.get("report_only") and m.get("ended") != "clean"]
    # ACR zuerst: er nennt immer den Prozessstart -- ein Spielbericht nur mit .dmp haengt sich dann an
    new.extend(_acr_without_log(sdir, acr_all, with_log, metas, seen, live_since, now))
    for t, folder, born in engine:
        if folder.name in seen["reports"]:
            continue
        if born is not None:
            near = _nearest(born, with_log + [m["start"] for _mp, m in metas if m.get("report_only")])
            if near is not None and near in with_log:
                continue   # gehoert zu einer Sitzung mit Log -- die nimmt ihn (auch nachgereicht)
            same = _report_only_of(metas, born)
            if same is not None:   # ACR hat fuer diesen Prozess schon eine Sitzung angelegt
                if _report_ready(folder, now):
                    mp, m = same
                    _copy_report(folder, mp.parent / "report" / folder.name)
                    m.setdefault("reports", []).append(folder.name)
                    m["end"] = max(float(m.get("end") or born), t)
                    _write_json(mp, m)
                    seen["reports"].append(folder.name)
                continue
        elif any(a - 5 <= t <= _limit(a, b, starts) for a, b in serving):
            continue   # dieselbe Grenze wie in _attach_late
        if live_since is not None and t >= live_since:
            continue   # gehoert zur laufenden Sitzung -- kommt mit ihr ins Archiv
        if not _report_ready(folder, now):
            continue
        twin = _same_crash(metas, t, "reports") if born is None else None
        if twin is not None:   # ACR hat denselben Absturz schon als Sitzung angelegt
            mp, m = twin
            _copy_report(folder, mp.parent / "report" / folder.name)
            m["reports"] = [*m.get("reports", []), folder.name]
            _write_json(mp, m)
            seen["reports"].append(folder.name)
            continue
        start = born or t
        stamp = L.stamp_text(start)
        target = sdir / stamp
        if (target / "session.json").is_file():
            continue
        _copy_report(folder, target / "report" / folder.name)
        meta = {"stamp": stamp, "start": start, "end": t, "ended": "crash",
                "report_only": True, "reports": [folder.name], "files": [], "acr": []}
        _write_json(target / "session.json", meta)
        metas.append((target / "session.json", meta))
        seen["sessions"].append(stamp)
        seen["reports"].append(folder.name)
        new.append(stamp)
    if not stop():
        seen["reports"].extend(_attach_late(sdir, engine, acr_all, now, starts))
    _save_seen(base, seen)
    if not stop():
        prune(base)
    return new


_SEEN_KEEP = 500


def _load_seen(base: Path) -> dict[str, list[str]]:
    """Was schon einmal gesichert war -- Ausgeduenntes kommt so nicht wieder."""
    data = _read_json(base / "seen.json", {})
    if not isinstance(data, dict):
        data = {}
    return {k: [str(x) for x in data.get(k, []) if isinstance(x, str)] for k in ("sessions", "reports")}


def _save_seen(base: Path, seen: dict[str, list[str]]) -> None:
    _write_json(base / "seen.json", {k: list(dict.fromkeys(v))[-_SEEN_KEEP:] for k, v in seen.items()})


def _recently_written(path: Path, now: float, seconds: float = 60) -> bool:
    try:
        return now - path.stat().st_mtime < seconds
    except OSError:
        return False


def _session_metas(sdir: Path) -> list[tuple[Path, dict]]:
    """Alle gesicherten session.json mit gueltigem Start."""
    out = []
    for mp in sorted(sdir.glob("*/session.json")) if sdir.is_dir() else []:
        m = _read_json(mp, None)
        try:
            if isinstance(m, dict):
                m["start"] = float(m["start"])
                out.append((mp, m))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _report_only_of(metas: list[tuple[Path, dict]], born: float) -> tuple[Path, dict] | None:
    near = _nearest(born, [m["start"] for _mp, m in metas])
    for mp, m in metas:
        if m.get("report_only") and m["start"] == near:
            return mp, m
    return None


def _acr_without_log(sdir: Path, acr_all: list[tuple[float, Path, bool, float | None]],
                     with_log: list[float], metas: list[tuple[Path, dict]], seen: dict,
                     live_since: float | None, now: float) -> list[str]:
    """ACR-Berichte, deren Sitzung kein RED4ext-Log mehr hat: zur Sitzung „nur Bericht“
    desselben Prozesses legen oder eine eigene anlegen."""
    new: list[str] = []
    for t, p, watch, born in acr_all:
        if watch or born is None or p.name in seen["reports"]:
            continue
        if _nearest(born, with_log + [m["start"] for _mp, m in metas]) in with_log:
            continue   # die Sitzung mit Log nimmt ihn (auch nachgereicht)
        if (live_since is not None and t >= live_since) or now - t < _REPORT_GRACE:
            continue   # vielleicht schreibt ACR noch
        same = _report_only_of(metas, born) or _same_crash(metas, t, "acr")
        target, meta = (same[0].parent, same[1]) if same else (None, None)
        if target is None:
            stamp = L.stamp_text(born)
            target = sdir / stamp
            meta = {"stamp": stamp, "start": born, "end": t, "ended": "crash",
                    "report_only": True, "reports": [], "files": [], "acr": []}
            new.append(stamp)
            seen["sessions"].append(stamp)
            metas.append((target / "session.json", meta))   # Haenger + Absturz desselben Prozesses
        _copy_tail(p, target / "acr" / p.name)
        meta.setdefault("acr", []).append(p.name)
        meta["end"] = max(float(meta.get("end") or born), t)
        _write_json(target / "session.json", meta)
        seen["reports"].append(p.name)
    return new


def _same_crash(metas: list[tuple[Path, dict]], t: float, missing: str) -> tuple[Path, dict] | None:
    """„Nur Bericht“-Sitzung desselben Absturzes (gleiche Absturzzeit), der ``missing`` noch fehlt.

    Ein Spielbericht nur mit .dmp nennt keinen Prozessstart -- dann verbindet ihn nur die Zeit
    mit dem ACR-Bericht.
    """
    for mp, m in metas:
        try:
            if m.get("report_only") and not m.get(missing) and abs(float(m.get("end") or 0) - t) <= _START_MATCH:
                return mp, m
        except (TypeError, ValueError):
            continue
    return None


def _limit(start: float, end: float, starts: list[float]) -> float:
    """Bis hier darf ein Bericht ohne Prozessstart noch zur Sitzung kommen."""
    return min([end + _REPORT_GRACE] + [s - 1 for s in starts if s > start])


def _attach_late(sdir: Path, engine: list[tuple[float, Path, float | None]],
                 acr_all: list[tuple[float, Path, bool, float | None]], now: float,
                 other_starts: list[float]) -> list[str]:
    """Berichte, die erst nach dem Sichern fertig wurden, der Sitzung nachreichen.

    ``other_starts``: alle bekannten Spielstarts (auch offene) -- dort endet das Fenster.
    """
    added: list[str] = []
    if not sdir.is_dir():
        return added
    metas = []
    for meta_path in sorted(sdir.glob("*/session.json")):
        meta = _read_json(meta_path, None)
        if not isinstance(meta, dict) or meta.get("report_only"):
            continue
        try:
            metas.append((float(meta["start"]), float(meta.get("end") or meta["start"]), meta_path, meta))
        except (KeyError, TypeError, ValueError):
            continue
    if not metas:
        return added
    every = [m["start"] for _mp, m in _session_metas(sdir)]   # auch saubere / „nur Bericht“
    starts = sorted(set(every) | set(other_starts))
    acr = [(t, p, born) for t, p, watch, born in acr_all if not watch]
    for start, end, meta_path, meta in metas:
        # sauber beendet: nur Berichte, die ihren Prozessstart nennen (Absturz beim Beenden)
        limit = start - 1 if meta.get("ended") == "clean" else _limit(start, end, starts)
        changed = False
        for t, folder, born in engine:
            if _belongs(t, born, start, start, limit, starts) and folder.name not in meta.get("reports", []) \
                    and _report_ready(folder, now):
                _copy_report(folder, meta_path.parent / "report" / folder.name)
                meta.setdefault("reports", []).append(folder.name)
                added.append(folder.name)
                changed = True
        for t, p, born in acr:
            if _belongs(t, born, start, start, limit, starts) and p.name not in meta.get("acr", []):
                _copy_tail(p, meta_path.parent / "acr" / p.name)
                meta.setdefault("acr", []).append(p.name)
                added.append(p.name)   # fuer seen.json: Ausgeduenntes kommt nicht wieder
                changed = True
        if changed:
            _write_json(meta_path, meta)
    return added


def _engine_session_start(folder: Path) -> float | None:
    """Start der Sitzung aus dem Namen des Spiel-Logs im Bericht (attch/Cyberpunk2077.exe-…txt)."""
    for p in (folder / "attch").glob("Cyberpunk2077.exe-*.txt"):
        parts = p.stem.split("-")
        if len(parts) >= 3:
            try:
                return datetime.strptime(parts[1] + parts[2], "%Y%m%d%H%M%S").timestamp()
            except ValueError:
                continue
    return None


def _known_windows(sdir: Path) -> list[tuple[float, float]]:
    out = []
    if not sdir.is_dir():
        return out
    for meta_path in sdir.glob("*/session.json"):
        meta = _read_json(meta_path, {})
        try:
            out.append((float(meta["start"]), float(meta.get("end") or meta["start"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def prune(base: Path, keep_crashes: int = KEEP_CRASHES, keep_clean: int = KEEP_CLEAN) -> list[str]:
    """Alte Sitzungen loeschen: die letzten Abstuerze und sauberen Sitzungen bleiben."""
    sdir = sessions_dir(base)
    if not sdir.is_dir():
        return []
    crashes, clean = [], []
    for d in sorted(p for p in sdir.iterdir() if p.is_dir()):
        meta = _read_json(d / "session.json", None)
        if not isinstance(meta, dict):
            continue
        (clean if meta.get("ended") == "clean" else crashes).append(d)
    gone = crashes[:-keep_crashes] if len(crashes) > keep_crashes else []
    gone += clean[:-keep_clean] if len(clean) > keep_clean else []
    for d in gone:
        if d.parent == sdir:
            shutil.rmtree(d, ignore_errors=True)
    return [d.name for d in gone]


def size_info(base: Path) -> tuple[int, int, int]:
    """(Abstuerze, saubere Sitzungen, Bytes) im Archiv."""
    sdir = sessions_dir(base)
    crashes = clean = total = 0
    if not sdir.is_dir():
        return 0, 0, 0
    for d in sdir.iterdir():
        meta = _read_json(d / "session.json", None)
        if not isinstance(meta, dict):
            continue
        if meta.get("ended") == "clean":
            clean += 1
        else:
            crashes += 1
        for p in d.rglob("*"):
            try:
                if p.is_file():
                    total += p.stat().st_size
            except OSError:
                continue
    return crashes, clean, total
