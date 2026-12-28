"""Gesicherte Sitzungen wieder einlesen."""

from __future__ import annotations

import json
from pathlib import Path

from anvil.core.crash import inventory as I
from anvil.core.crash import logs as L
from anvil.core.crash import reports as R
from anvil.core.crash.archive import loaded_group, sessions_dir
from anvil.core.crash.model import CLEAN, CRASH, Session, Vram
from anvil.core.profile_groups import MAIN


def _vram(data) -> Vram | None:
    if not isinstance(data, dict):
        return None
    try:
        v = Vram(int(data.get("peak_mb", 0)), int(data.get("median_mb", 0)),
                 int(data.get("total_mb", 0)), int(data.get("above90_s", 0)))
    except (TypeError, ValueError):
        return None
    return v if v.total_mb else None


def load_session(folder: Path) -> Session | None:
    try:
        meta = json.loads((folder / "session.json").read_text(encoding="utf-8"))
        start = float(meta["start"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    s = Session(stamp=folder.name, start=start)
    try:
        s.end = float(meta.get("end") or 0)
    except (TypeError, ValueError):
        s.end = 0.0
    s.ended = CLEAN if meta.get("ended") == "clean" else CRASH
    s.profile = str(meta.get("profile") or "")
    mods = meta.get("active_mods")
    s.active_mods = [str(m) for m in mods] if isinstance(mods, list) else None
    s.vram = _vram(meta.get("vram"))
    s.report_only = bool(meta.get("report_only"))
    s.game_version = str(meta.get("game_version") or "")
    if (folder / I.FILE_NAME).is_file():
        s.inventory = I.read(folder / I.FILE_NAME)
        s.inventory_state = "ok" if s.inventory is not None else "unreadable"
    elif meta.get("inventory") in ("unreadable", "none"):
        s.inventory_state = meta["inventory"]
    s.group = str(meta.get("group") or MAIN)
    own = meta.get("own_target")
    s.own_target = [str(m) for m in own] if isinstance(own, list) else []

    logs_dir = folder / "logs"
    if logs_dir.is_dir():
        for p in sorted(logs_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(logs_dir).as_posix()
            try:
                anchor = p.stat().st_mtime
            except OSError:
                continue
            dated = L.lines_in_window(L.read_tail(p), start - 5, None, anchor)
            s.lines.extend(L.problem_lines(rel, dated))
        s.lines.sort(key=lambda ln: ln.ts)

    rep_dir = folder / "report"
    if rep_dir.is_dir():
        for d in sorted(rep_dir.iterdir()):
            rep = R.read_engine_report(d) if d.is_dir() else None
            if rep is not None:
                s.report = rep
                if not s.vram and rep.vram_total_mb:
                    s.vram = Vram(rep.vram_used_mb, rep.vram_used_mb, rep.vram_total_mb, 0)
                break

    acr_dir = folder / "acr"
    if acr_dir.is_dir():
        found = [r for r in (R.read_acr(p) for p in sorted(acr_dir.glob("*.txt"))) if r]
        real = [r for r in found if not r.snapshot]
        # Ein echter Bericht schlaegt die Momentaufnahme
        pick = (real or found)
        if pick:
            s.acr = max(pick, key=lambda r: r.time)
    return s


def load_all(base: Path) -> list[Session]:
    """Sitzungen der geladenen Profil-Gruppe -- die anderen spielen mit anderen
    Mods, ein Vergleich über Gruppen hinweg führte in die Irre."""
    sdir = sessions_dir(base)
    if not sdir.is_dir():
        return []
    gruppe = loaded_group(base)
    out = []
    for d in sdir.iterdir():
        if not d.is_dir():
            continue
        try:
            s = load_session(d)
        except Exception as exc:  # noqa: BLE001 -- eine kaputte Sitzung darf die anderen nicht verdecken
            print(f"[crash-help] Sitzung {d.name} uebersprungen: {exc}", flush=True)
            continue
        if s is not None and s.group == gruppe:
            out.append(s)
    return sorted(out, key=lambda s: s.start)
