"""Sicherungen einer Instanz als ZIP: Ladereihenfolge, aktive Mods pro
Profil, Kategorien und die meta.ini jeder Mod."""

from __future__ import annotations

import json
import tempfile
import zipfile
import zlib
from pathlib import Path

from anvil.core.mod_list_io import (
    read_active_mods, read_global_modlist, write_active_mods,
    write_global_modlist,
)
from anvil.core.profile_name import safe_profile_directory

# Aeltere Sicherungen enthielten nur die Profil-modlist.txt, die seit der
# gemeinsamen Liste in .profiles/ niemand mehr liest -- sie wird beim
# Wiederherstellen uebergangen.
_ORDER = "profiles/modlist.txt"
_ACTIVE = "active_mods.json"
_MARKER = "anvil-backup.json"


class RestoreError(Exception):
    """Wiederherstellen fehlgeschlagen. *teilweise*: es wurde schon
    geschrieben -- die Anzeige muss neu geladen werden."""

    def __init__(self, ursache: Exception, teilweise: bool) -> None:
        super().__init__(str(ursache))
        self.teilweise = teilweise


def _profiles(instance_path: Path, profiles_dir: Path) -> dict[str, Path]:
    """Echte Profilordner (keine Symlinks) nach Name."""
    if not profiles_dir.is_dir():
        return {}
    ergebnis = {}
    for eintrag in sorted(profiles_dir.iterdir()):
        try:
            pfad = safe_profile_directory(
                instance_path, eintrag.name, profiles_root=profiles_dir)
        except ValueError:
            continue
        if pfad.is_dir():
            ergebnis[eintrag.name] = pfad
    return ergebnis


def create_backup_zip(zip_path: Path, instance_path: Path,
                      profiles_dir: Path, mods_dir: Path) -> int:
    """Schreibt die Sicherung und gibt die Zahl der Mods zurueck."""
    mod_count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        # Markiert das neue Format, auch wenn es noch keine Reihenfolge gibt
        zf.writestr(_MARKER, json.dumps({"version": 2}))
        order = profiles_dir / "modlist.txt"
        if order.is_file():
            zf.write(order, _ORDER)
        for name, profile in _profiles(instance_path, profiles_dir).items():
            aktiv = profile / _ACTIVE
            if aktiv.is_file():
                zf.write(aktiv, f"profiles/{name}/{_ACTIVE}")

        cats = instance_path / "categories.json"
        if cats.is_file():
            zf.write(cats, "categories.json")

        for meta in mods_dir.glob("*/meta.ini"):
            zf.write(meta, f"mods/{meta.parent.name}/meta.ini")
            mod_count += 1
    return mod_count


def _merge_order(gesichert: list[str], jetzt: list[str]) -> list[str]:
    """Gesicherte Reihenfolge; Mods, die erst danach dazukamen, bleiben
    hinter ihrem bisherigen Vorgaenger (und damit unter ihrem Trenner)."""
    ergebnis = list(gesichert)
    bekannt = set(ergebnis)
    for i, mod in enumerate(jetzt):
        if mod in bekannt:
            continue
        pos = 0
        for vorher in reversed(jetzt[:i]):
            if vorher in bekannt:
                pos = ergebnis.index(vorher) + 1
                break
        ergebnis.insert(pos, mod)
        bekannt.add(mod)
    return ergebnis


def restore_backup_zip(zip_path: Path, instance_path: Path,
                       profiles_dir: Path, mods_dir: Path) -> bool:
    """Spielt die Sicherung zurueck.

    Es wird erst alles gelesen und dann geschrieben -- eine kaputte ZIP
    bricht ab, bevor etwas veraendert ist. Fehler kommen als RestoreError.
    Mods, die erst nach der Sicherung dazukamen, behalten ihren Platz und
    in jedem Profil ihren An/Aus-Zustand. Profile und Mods, die es nicht
    mehr gibt, kommen nicht zurueck.

    Gibt False zurueck, wenn die Sicherung aus einer aelteren Version
    stammt und keine Ladereihenfolge enthaelt.
    """
    try:
        plan = _read_backup(zip_path, instance_path, profiles_dir, mods_dir)
    except (zipfile.BadZipFile, zlib.error, OSError, ValueError, TypeError,
            RuntimeError, NotImplementedError) as exc:
        raise RestoreError(exc, teilweise=False) from exc
    try:
        _write_backup(plan, profiles_dir, instance_path)
    except OSError as exc:
        raise RestoreError(exc, teilweise=True) from exc
    return plan["neues_format"]


def _read_backup(zip_path: Path, instance_path: Path,
                 profiles_dir: Path, mods_dir: Path) -> dict:
    profile = _profiles(instance_path, profiles_dir)
    with zipfile.ZipFile(zip_path, "r") as zf:
        namen = zf.namelist()
        neues_format = _MARKER in namen or _ORDER in namen
        order_bytes = zf.read(_ORDER) if _ORDER in namen else None
        aktiv_neu: dict[str, set[str]] = {}
        metas: dict[Path, bytes] = {}
        for name in namen:
            teile = name.split("/")
            # Nur echte Ordnernamen -- ein ".." fuehrte aus dem Ordner hinaus
            if len(teile) != 3 or teile[1] in ("", ".", ".."):
                continue
            if teile[0] == "profiles" and teile[2] == _ACTIVE and teile[1] in profile:
                daten = json.loads(zf.read(name).decode("utf-8"))
                if not isinstance(daten, list):
                    raise ValueError(f"{name}: keine Liste")
                aktiv_neu[teile[1]] = {str(m) for m in daten}
            elif teile[0] == "mods" and teile[2] == "meta.ini":
                target = mods_dir / teile[1]
                if target.is_dir() and not target.is_symlink():
                    metas[target / "meta.ini"] = zf.read(name)
        cats = zf.read("categories.json") if "categories.json" in namen else None
    if cats is not None:
        json.loads(cats.decode("utf-8"))  # kaputt -> ValueError, nichts geschrieben

    gesichert = None
    if order_bytes is not None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "modlist.txt").write_bytes(order_bytes)
            gesichert = read_global_modlist(Path(tmp))

    # Den neuen Stand komplett ausrechnen, bevor etwas geschrieben wird --
    # auch das Lesen des jetzigen Stands kann scheitern.
    # Was es auf der Platte nicht mehr gibt (geloescht, umbenannt), kommt
    # nicht zurueck -- sonst meldet der Deployer fehlende Ordner.
    def vorhanden(mod: str) -> bool:
        return (mods_dir / mod).is_dir()

    jetzt = read_global_modlist(profiles_dir)
    reihenfolge = None
    if gesichert is not None:
        gesichert = [m for m in gesichert if vorhanden(m)]
        reihenfolge = _merge_order(gesichert, jetzt)
        neu_dazu = set(jetzt) - set(gesichert)
    else:
        # Ohne gesicherte Reihenfolge ist jeder jetzige Mod "neu"
        neu_dazu = set(jetzt)
    aktiv = {}
    for name, gesichert_aktiv in aktiv_neu.items():
        bisher = read_active_mods(profile[name])
        aktiv[profile[name]] = ({m for m in gesichert_aktiv if vorhanden(m)}
                                | (bisher & neu_dazu))
    return {"neues_format": neues_format, "reihenfolge": reihenfolge,
            "aktiv": aktiv, "metas": metas, "cats": cats}


def _write_backup(plan: dict, profiles_dir: Path, instance_path: Path) -> None:
    # mod_list_io faengt Schreibfehler selbst ab -- nachlesen, sonst kaeme
    # "wiederhergestellt", obwohl nichts zurueckgespielt ist
    if plan["reihenfolge"] is not None:
        write_global_modlist(profiles_dir, plan["reihenfolge"])
        if read_global_modlist(profiles_dir) != plan["reihenfolge"]:
            raise OSError(f"{profiles_dir / 'modlist.txt'} nicht geschrieben")
    for profile, aktiv in plan["aktiv"].items():
        write_active_mods(profile, aktiv)
        if read_active_mods(profile) != aktiv:
            raise OSError(f"{profile / _ACTIVE} nicht geschrieben")

    for pfad, daten in plan["metas"].items():
        pfad.write_bytes(daten)
    if plan["cats"] is not None:
        (instance_path / "categories.json").write_bytes(plan["cats"])
