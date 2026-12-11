"""Logs jeder Spielsitzung sichern, bevor das Spiel sie loescht.

RED4ext haelt nur die letzten Logs, die Momentaufnahmen von Advanced Crash
Reporter werden beim naechsten Start ueberschrieben. Deshalb wird nach jedem
Spiel kopiert, was zu dieser Sitzung gehoert: Logs mit Zeitstempel im Namen
ganz, wachsende Logs (scripting.log, CET-Mods) nur mit den Zeilen dieser
Sitzung. Der Spielordner wird dabei nur gelesen.

Aufbau::

    <Instanz>/.crash_help/
        settings.json          Einstellungen der Absturz-Hilfe
        launches.json          Spielstarts aus Anvil (Profil, aktive Mods, Grafikspeicher)
        seen.json              schon Gesichertes (Ausgedünntes kommt nicht wieder)
        bisect.json            laufendes Halbieren
        sessions/<Stempel>/    eine Sitzung
            session.json
            logs/<Pfad>        Logs dieser Sitzung
            report/<Ordner>/   Absturzbericht des Spiels
            acr/<Datei>        Bericht von Advanced Crash Reporter
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from anvil.core.crash import logs as L
from anvil.core.crash import reports as R

FOLDER = ".crash_help"
KEEP_CRASHES = 30
KEEP_CLEAN = 5
_SKIP_REPORT_FILES = {"sav.dat", "screenshot.png", ".ready"}
_MAX_FILE = 8 * 1024 * 1024
_REPORT_GRACE = 120     # so lange darf ein Bericht nach dem letzten Lebenszeichen noch kommen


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

def record_launch(base: Path, when: float, profile: str, active_mods: list[str]) -> None:
    data = _read_json(base / "launches.json", [])
    if not isinstance(data, list):
        data = []
    data.append({"time": when, "profile": profile, "active_mods": list(active_mods)})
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


def _archive_one(target: Path, start: float, window_end: float, r4_text: str,
                 logs: dict[str, Path], roots: list[Path], engine: list[tuple[float, Path]],
                 launches: list, game_version: str, now: float) -> dict:
    clean = L.ended_clean(r4_text)
    last_seen = L.last_time(r4_text) or start
    files = []
    for rel, p in sorted(logs.items()):
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        if mtime < start - 15:
            continue
        dst = target / "logs" / rel
        if L.is_cumulative(rel):
            dated = L.lines_in_window(L.read_tail(p), start - 5, window_end, mtime)
            if not dated:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text("\n".join(line for _t, line in dated) + "\n", encoding="utf-8")
            # Auszug traegt die Zeit seiner letzten Zeile -- daran haengen reine Uhrzeiten
            os.utime(dst, (dated[-1][0], dated[-1][0]))
            last_seen = max(last_seen, dated[-1][0])
        else:
            st = L.stamp_from_name(p.name)
            if st is None or not (start - 30 <= st <= window_end):
                continue
            _copy_tail(p, dst)
            t = L.last_time(L.read_tail(p, 256 * 1024), mtime)
            if t is not None and t <= window_end:
                last_seen = max(last_seen, t)
        files.append(rel)
    reports = []
    for t, folder in engine:
        if start <= t <= window_end + 5 and _report_ready(folder, now):
            _copy_report(folder, target / "report" / folder.name)
            reports.append(folder.name)
            last_seen = max(last_seen, t)
    acr_files = []
    newest_watch: tuple[float, Path] | None = None
    for t, p, watch in R.list_acr_reports(roots):
        if not start <= t <= window_end + 5:
            continue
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
        "vram": launch.get("vram"),
        "game_version": game_version,
        "files": files,
        "reports": reports,
        "acr": acr_files,
    }


def sync(base: Path, roots: list[Path], queue: Path | None, *, running: bool,
         now: float, game_version: str = "", stop=None, game_ended: bool = False) -> list[str]:
    """Neue, abgeschlossene Sitzungen sichern. Gibt ihre Stempel zurueck.

    ``stop`` (optional) wird zwischen den Sitzungen gefragt -- True bricht ab.
    """
    stop = stop or (lambda: False)
    sdir = sessions_dir(base)
    logs = L.find_logs(roots)
    r4 = L.red4ext_logs(logs)
    engine = R.list_engine_reports(queue)
    launches = _read_json(base / "launches.json", [])
    seen = _load_seen(base)
    new: list[str] = []
    windows: list[tuple[float, float]] = []
    for i, (start, _rel, path) in enumerate(r4):
        if stop():
            return new
        nxt = r4[i + 1][0] if i + 1 < len(r4) else None
        window_end = (nxt - 1) if nxt else now
        windows.append((start, window_end))
        if nxt is None and running:
            continue
        stamp = L.stamp_text(start)
        target = sdir / stamp
        if (target / "session.json").is_file() or stamp in seen["sessions"]:
            continue
        text = L.read_tail(path)
        if (nxt is None and not game_ended and not L.ended_clean(text)
                and _recently_written(path, now)):
            continue   # das Spiel schreibt noch -- es laeuft, auch wenn Anvil es nicht gestartet hat
        meta = _archive_one(target, start, window_end, text, logs, roots,
                            engine, launches, game_version, now)
        _write_json(target / "session.json", meta)
        seen["sessions"].append(stamp)
        seen["reports"].extend(meta["reports"])
        new.append(stamp)
    # Absturzberichte ohne Log: aeltere Abstuerze, deren Logs schon geloescht sind
    known = _known_windows(sdir) + windows
    live_since = r4[-1][0] - 5 if (running and r4) else None
    for t, folder in engine:
        if folder.name in seen["reports"] or any(a - 5 <= t <= b + 5 for a, b in known):
            continue
        if live_since is not None and t >= live_since:
            continue   # gehoert zur laufenden Sitzung -- kommt mit ihr ins Archiv
        if not _report_ready(folder, now):
            continue
        start = _engine_session_start(folder) or t
        stamp = L.stamp_text(start)
        target = sdir / stamp
        if (target / "session.json").is_file():
            continue
        _copy_report(folder, target / "report" / folder.name)
        _write_json(target / "session.json", {
            "stamp": stamp, "start": start, "end": t, "ended": "crash",
            "report_only": True, "reports": [folder.name], "files": [], "acr": [],
        })
        known.append((start, t))
        seen["sessions"].append(stamp)
        seen["reports"].append(folder.name)
        new.append(stamp)
    if not stop():
        seen["reports"].extend(_attach_late(sdir, engine, roots, now))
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


def _attach_late(sdir: Path, engine: list[tuple[float, Path]], roots: list[Path], now: float) -> list[str]:
    """Berichte, die erst nach dem Sichern fertig wurden, der Sitzung nachreichen."""
    added: list[str] = []
    if not sdir.is_dir():
        return added
    metas = []
    for meta_path in sorted(sdir.glob("*/session.json")):
        meta = _read_json(meta_path, None)
        if not isinstance(meta, dict) or meta.get("report_only") or meta.get("ended") == "clean":
            continue
        try:
            metas.append((float(meta["start"]), float(meta.get("end") or meta["start"]), meta_path, meta))
        except (KeyError, TypeError, ValueError):
            continue
    if not metas:
        return added
    starts = sorted(m[0] for m in metas)
    acr = [(t, p) for t, p, watch in R.list_acr_reports(roots) if not watch]
    for start, end, meta_path, meta in metas:
        later = [s for s in starts if s > start]
        limit = min([end + _REPORT_GRACE] + [s - 1 for s in later])
        changed = False
        for t, folder in engine:
            if start <= t <= limit and folder.name not in meta.get("reports", []) \
                    and _report_ready(folder, now):
                _copy_report(folder, meta_path.parent / "report" / folder.name)
                meta.setdefault("reports", []).append(folder.name)
                added.append(folder.name)
                changed = True
        for t, p in acr:
            if start <= t <= limit and p.name not in meta.get("acr", []):
                _copy_tail(p, meta_path.parent / "acr" / p.name)
                meta.setdefault("acr", []).append(p.name)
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
