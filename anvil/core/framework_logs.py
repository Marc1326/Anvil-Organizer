"""Versionen aus den Logs lesen, die Frameworks beim Spielstart schreiben.

Das Log sagt, was im Spiel wirklich geladen wurde -- auch bei Frameworks,
die von Hand oder als gewoehnliche Mod installiert sind und deshalb nirgends
eine Versionsnummer hinterlassen haben.
"""

from __future__ import annotations

import re
from pathlib import Path

_RED4EXT_SELBST = re.compile(r"\[RED4ext\] RED4ext \(v([^)\s]+)\)")
_RED4EXT_PLUGIN = re.compile(r"\[RED4ext\] (.+?) \(version: ([^,)\s]+)")
_RED4EXT_SPIEL = re.compile(r"\[RED4ext\] Product version: (\S+)")
_CET = re.compile(r"CET version v?(\d[^\s\]]*)")

# Ein CET-Log waechst ueber Wochen; die Version steht bei jedem Start drin
_CET_REST = 2 * 1024 * 1024


def _newest(roots: list[Path], ordner: str, muster: str) -> Path | None:
    funde = []
    for root in roots:
        d = Path(root) / ordner
        try:
            funde.extend(p for p in d.glob(muster) if p.is_file())
        except OSError:
            continue
    if not funde:
        return None
    try:
        return max(funde, key=lambda p: p.stat().st_mtime)
    except OSError:
        return None


def _text(pfad: Path, rest: int = 0) -> str:
    try:
        with pfad.open("rb") as f:
            if rest:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - rest))
            return f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def red4ext_log(roots: list[Path]) -> Path | None:
    return _newest(roots, "red4ext/logs", "red4ext-*.log")


def red4ext_versions(roots: list[Path]) -> dict[str, str]:
    """{plugin name (klein): version} aus dem neuesten RED4ext-Log."""
    pfad = red4ext_log(roots)
    if pfad is None:
        return {}
    text = _text(pfad)
    ergebnis: dict[str, str] = {}
    treffer = _RED4EXT_SELBST.search(text)
    if treffer:
        ergebnis["red4ext"] = treffer.group(1)
    for name, version in _RED4EXT_PLUGIN.findall(text):
        ergebnis[name.strip().lower()] = version
    return ergebnis


def red4ext_game_version(roots: list[Path]) -> str:
    pfad = red4ext_log(roots)
    if pfad is None:
        return ""
    treffer = _RED4EXT_SPIEL.search(_text(pfad))
    return treffer.group(1) if treffer else ""


def cet_log(roots: list[Path]) -> Path | None:
    return _newest(roots, "bin/x64/plugins/cyber_engine_tweaks", "cyber_engine_tweaks.log")


def log_time(pfad: Path | None) -> float:
    try:
        return pfad.stat().st_mtime if pfad is not None else 0.0
    except OSError:
        return 0.0


def cet_version(roots: list[Path]) -> str:
    """Version aus dem letzten Start im CET-Log."""
    pfad = cet_log(roots)
    if pfad is None:
        return ""
    funde = _CET.findall(_text(pfad, _CET_REST))
    return funde[-1] if funde else ""
