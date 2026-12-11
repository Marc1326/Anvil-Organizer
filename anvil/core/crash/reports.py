"""Absturzberichte lesen: vom Spiel selbst (ReportQueue) und von Advanced Crash Reporter.

Beide Leser orientieren sich an festen Merkmalen im Text, nicht an
Zeilennummern -- die Formate aendern sich zwischen Versionen. Was fehlt, bleibt
leer; ein Bericht, aus dem nichts zu lesen ist, wird uebersprungen.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from anvil.core.crash import logs as L
from anvil.core.crash import minidump
from anvil.core.crash.model import AcrReport, EngineReport

REPORT_QUEUE = "AppData/Local/REDEngine/ReportQueue"   # unter drive_c/users/<Benutzer>/
_FOLDER_RE = re.compile(r"^Cyberpunk2077-(\d{8})-(\d{6})-\d+-\d+$")
_KV_RE = re.compile(r'^"([^"@]+)@[^"]*":"(.*)"\s*$')


def report_queue(prefix: Path | None) -> Path | None:
    if prefix is None:
        return None
    users = Path(prefix) / "drive_c" / "users"
    # Proton nennt den Benutzer „steamuser“, Heroic/Lutris/Wine nehmen den Linux-Namen
    found = [p for p in (users.glob(f"*/{REPORT_QUEUE}") if users.is_dir() else []) if p.is_dir()]
    found.sort(key=lambda p: p.parents[3].name != "steamuser")
    return found[0] if found else None


def folder_time(name: str) -> float | None:
    m = _FOLDER_RE.match(name)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S").timestamp()
    except ValueError:
        return None


def list_engine_reports(queue: Path | None) -> list[tuple[float, Path]]:
    if queue is None or not queue.is_dir():
        return []
    out = []
    for d in queue.iterdir():
        t = folder_time(d.name)
        if t is not None and d.is_dir():
            out.append((t, d))
    return sorted(out)


def _read(path: Path, limit: int = 2_000_000) -> str:
    try:
        with path.open("rb") as fh:
            return fh.read(limit).decode("utf-8", errors="replace")
    except OSError:
        return ""


def read_engine_report(folder: Path) -> EngineReport | None:
    t = folder_time(folder.name)
    if t is None:
        return None
    rep = EngineReport(folder=folder.name, time=t)
    for line in _read(folder / "stacktrace.txt").splitlines():
        key, _, val = line.partition(":")
        val = val.strip()
        k = key.strip().lower()
        if k == "error reason":
            rep.reason = val
        elif k == "expression":
            rep.expression = val
        elif k == "message":
            rep.message = val
    for line in _read(folder / "report.txt").splitlines():
        if line.startswith("Sig[1].Value=") and not rep.reason:
            rep.reason = line.split("=", 1)[1].strip()
    dump = minidump.parse_file(folder / "Cyberpunk2077.dmp")
    if dump is not None:
        rep.fault_module = dump.fault_module
        rep.fault_offset = dump.fault_offset
        rep.stack_modules = dump.stack_modules
    attch = folder / "attch"
    if attch.is_dir():
        for meta in sorted(attch.glob("metadata*.json")):
            try:
                data = json.loads(_read(meta))["Data"]["metadata"]
            except (ValueError, KeyError, TypeError):
                continue
            if not isinstance(data, dict):
                continue
            rep.quest = str(data.get("trackedQuestEntry") or data.get("debugString") or "")
            pos = data.get("playerPosition") or {}
            try:
                if not isinstance(pos, dict):
                    raise TypeError
                rep.position = "{:.0f}, {:.0f}, {:.0f}".format(
                    float(pos["X"]), float(pos["Y"]), float(pos["Z"]))
            except (KeyError, TypeError, ValueError):
                pass
            break
        for log in attch.glob("Cyberpunk2077.exe-*.txt"):
            for line in _read(log).splitlines():
                m = _KV_RE.match(line)
                if not m:
                    continue
                name, val = m.group(1), m.group(2)
                if name == "Gpu/Device/Name":
                    rep.gpu_name = val
                elif name == "Gpu/Device/TotalMemoryMB":
                    rep.vram_total_mb = _int(val)
                elif name == "Gpu/Device/UsedMemoryMB":
                    rep.vram_used_mb = _int(val)
            break
    return rep


def _int(val: str) -> int:
    try:
        return int(float(val))
    except (ValueError, OverflowError):
        return 0


# ── Advanced Crash Reporter ──────────────────────────────────────────

ACR_REPORTS = "bin/x64/plugins/AdvancedCrashReporter/reports"
_ACR_TITLE = "# ADVANCED CRASH REPORTER"
_FAULT_RE = re.compile(
    r"Faulting code\s*:\s*(?:0x[0-9A-Fa-f]+\s+)?(\S+)\s+\+0x([0-9A-Fa-f]+)(?:\s+\(([^)]*)\))?")
_EXC_RE = re.compile(r"Exception code\s*:\s*(0x[0-9A-Fa-f]+(?:\s*\([^)]*\))?)")
_GEN_RE = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")


def list_acr_reports(roots: list[Path]) -> list[tuple[float, Path, bool]]:
    """(Zeit, Datei, ist_Momentaufnahme) aus allen Wurzeln, aelteste zuerst."""
    out: dict[str, tuple[float, Path, bool]] = {}
    deleted: dict[str, float] = {}
    for root in roots:
        base = Path(root) / ACR_REPORTS
        if not base.is_dir():
            continue
        for p in list(base.glob("*.txt")) + list(base.glob("watch/*.txt")):
            gone = L.whiteout_time(p)
            if gone is not None:
                rel = p.relative_to(root).as_posix()
                deleted[rel] = max(gone, deleted.get(rel, 0.0))
                continue
            try:
                t = p.stat().st_mtime
            except OSError:
                continue
            rel = p.relative_to(root).as_posix()
            if rel not in out or out[rel][0] < t:
                out[rel] = (t, p, p.parent.name == "watch")
    for rel, when in deleted.items():
        if rel in out and out[rel][0] <= when:
            del out[rel]
    return sorted(out.values(), key=lambda x: x[0])


_GENERATED_RE = re.compile(r"^Generated\s*:\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", re.MULTILINE)
_UPTIME_RE = re.compile(r"^Process uptime\s*:\s*(?:(\d+)h\s*)?(?:(\d+)m\s*)?([\d.]+)s", re.MULTILINE)


def acr_session_start(path: Path) -> float | None:
    """Start des Spielprozesses: „Generated“ minus „Process uptime“ aus dem Kopf des Berichts."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096).decode("utf-8", "replace")
    except OSError:
        return None
    gen, up = _GENERATED_RE.search(head), _UPTIME_RE.search(head)
    if not gen or not up:
        return None
    try:
        t = datetime.strptime(gen.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
        secs = int(up.group(1) or 0) * 3600 + int(up.group(2) or 0) * 60 + float(up.group(3))
    except ValueError:
        return None
    return t - secs


def parse_acr(text: str, path: str = "", mtime: float = 0.0) -> AcrReport | None:
    lines = text.splitlines()
    title_idx = next((i for i, ln in enumerate(lines) if ln.startswith(_ACR_TITLE)), -1)
    if title_idx < 0:
        return None
    rep = AcrReport(path=path, time=mtime)
    rep.title = lines[title_idx][len(_ACR_TITLE):].lstrip(" -").strip()
    rep.snapshot = "SNAPSHOT" in rep.title.upper()
    for ln in lines[title_idx + 1:]:
        if ln.startswith("# "):
            break
        key, sep, val = ln.partition(":")
        if not sep:
            continue
        k, val = key.strip().lower(), val.strip()
        if k == "generated":
            m = _GEN_RE.search(val)
            if m:
                try:
                    rep.time = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
                except ValueError:
                    pass
        elif k == "summary":
            rep.summary = val
        elif k == "verdict":
            rep.verdict = val
        elif k == "technical":
            rep.technical = val
    m = _EXC_RE.search(text)
    if m:
        rep.exception = m.group(1).strip()
    m = _FAULT_RE.search(text)
    if m:
        rep.fault_module = m.group(1)
        rep.fault_offset = int(m.group(2), 16)
        rep.fault_symbol = (m.group(3) or "").strip()
    section, sub = "", ""
    for ln in lines:
        if ln.startswith("# "):
            section, sub = ln[2:].strip().upper(), ""
            continue
        if section == "MOD INVOLVEMENT":
            low = ln.strip().lower()
            if low.startswith("mod code running"):
                sub = "running"
                continue
            if low.endswith(":") and not ln.startswith(" "):
                sub = ""
                continue
            if sub == "running" and ln.startswith("  ") and not ln.startswith("    "):
                name = ln.split()[0] if ln.split() else ""
                if name and name.lower() != "none" and not name.startswith("->"):
                    rep.running_mods.append(name)
        elif section.startswith("MOD LOG ERRORS JUST BEFORE"):
            if ln.strip() and not ln.startswith("="):
                rep.log_errors.append(ln.strip()[:400])
    return rep


def read_acr(path: Path) -> AcrReport | None:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    return parse_acr(_read(path, 4_000_000), path.name, mtime)
