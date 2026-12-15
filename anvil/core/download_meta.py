"""Download-Archive: Vermerke in ihrer .meta, die auf eine installierte Mod zeigen."""

from __future__ import annotations

import configparser
from pathlib import Path


def _metas_of(downloads: Path, mod_name: str):
    """(Datei, Inhalt) jeder .meta, deren Archiv *mod_name* installiert hat."""
    if not mod_name or not downloads.is_dir():
        return
    for meta_file in downloads.glob("*.meta"):
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str  # CamelCase-Keys beibehalten
        try:
            cp.read(str(meta_file), encoding="utf-8")
        except (configparser.Error, OSError, ValueError):
            continue
        if cp.get("General", "installationFile", fallback="") == mod_name:
            yield meta_file, cp


def _write(meta_file: Path, cp: configparser.ConfigParser) -> None:
    try:
        with open(meta_file, "w", encoding="utf-8") as f:
            cp.write(f)
    except OSError:
        pass


def mark_not_installed(downloads: Path, mod_name: str, unhide: bool = False) -> None:
    """Jede .meta, deren Archiv *mod_name* installiert hat: installed=false.
    *unhide*: ein nach dem Installieren ausgeblendetes Archiv wieder zeigen
    (nur wo installed=true stand -- selbst versteckte bleiben versteckt)."""
    for meta_file, cp in list(_metas_of(downloads, mod_name)):
        if unhide and cp.get("General", "installed", fallback="") == "true":
            cp.remove_option("General", "removed")
        cp.set("General", "installed", "false")
        _write(meta_file, cp)


def rename_installed(downloads: Path, old_name: str, new_name: str) -> None:
    """Mod umbenannt: jede .meta, die auf *old_name* zeigt, zeigt auf *new_name*."""
    for meta_file, cp in list(_metas_of(downloads, old_name)):
        cp.set("General", "installationFile", new_name)
        _write(meta_file, cp)
