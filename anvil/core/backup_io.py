"""Sicherungen einer Instanz als ZIP: Ladereihenfolge, Framework-Zustand,
pro Profil aktive Mods, Plugin-Liste, Gruppen und Spiel-Einstellungen,
dazu Kategorien, eigene Eigenschaften und pro Mod meta.ini und
FOMOD-Auswahl."""

from __future__ import annotations

import json
import os
import tempfile
import zipfile
import zlib
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from anvil.core.mod_list_io import (
    read_active_mods, read_global_modlist, write_active_mods,
    write_global_modlist,
)
from anvil.core.profile_name import safe_profile_directory
from anvil.core.profile_settings import SETTINGS_DIR

# Aeltere Sicherungen enthielten nur die Profil-modlist.txt, die seit der
# gemeinsamen Liste in .profiles/ niemand mehr liest -- sie wird beim
# Wiederherstellen uebergangen.
_ORDER = "profiles/modlist.txt"
_ACTIVE = "active_mods.json"
_MARKER = "anvil-backup.json"
_FRAMEWORKS = "framework_state.json"
_PLUGINS = "plugins.txt"
_OWNERS = "mod_owners.json"
_PROFILE_FILES = (_PLUGINS, "groups.json", "shared_mods.json", _OWNERS)
_MOD_FILES = ("meta.ini", "fomod_choices.json")
_INSTANCE_FILES = ("categories.json", "properties.json")
# Was die jeweilige Lese-Funktion erwartet -- alles andere verwirft sie
_JSON_TYPEN = {
    _ACTIVE: list, "groups.json": dict, "fomod_choices.json": dict,
    "shared_mods.json": dict, "mod_owners.json": dict,
    "categories.json": list, "properties.json": list, _FRAMEWORKS: dict,
}
# Bei diesen Dateien wird ein Symlink nicht beschrieben
_NICHT_DURCH_LINKS = {_PLUGINS, "groups.json", "fomod_choices.json",
                      "properties.json", "shared_mods.json", "mod_owners.json"}


@dataclass
class RestoreResult:
    mit_reihenfolge: bool
    # Profil -> Namen der Spiel-Einstellungen, die aus der Sicherung kamen
    einstellungen: dict[Path, list[str]] = field(default_factory=dict)
    # Sicherung aus einer Zeit mit getrennten Profilen (ihre Zuordnung
    # hatte eine Liste bekannter Mods)
    getrennt: bool = False


class RestoreError(Exception):
    """Wiederherstellen fehlgeschlagen. *teilweise*: es wurde schon
    geschrieben -- die Anzeige muss neu geladen werden. *einstellungen*
    wie bei RestoreResult."""

    def __init__(self, ursache: Exception, teilweise: bool,
                 einstellungen: dict[Path, list[str]] | None = None,
                 getrennt: bool = False) -> None:
        super().__init__(str(ursache))
        self.teilweise = teilweise
        self.einstellungen = dict(einstellungen or {})
        self.getrennt = getrennt


def _echter_name(name: str) -> bool:
    # Ein ".." fuehrte aus dem Ordner hinaus
    return name not in ("", ".", "..")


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
        frameworks = profiles_dir / _FRAMEWORKS
        if frameworks.is_file():
            zf.write(frameworks, f"profiles/{_FRAMEWORKS}")
        for name, profile in _profiles(instance_path, profiles_dir).items():
            for datei in (_ACTIVE, *_PROFILE_FILES):
                if (profile / datei).is_file():
                    zf.write(profile / datei, f"profiles/{name}/{datei}")
            store = profile / SETTINGS_DIR
            if store.is_dir():
                for ini in sorted(store.iterdir()):
                    if ini.is_file():
                        zf.write(ini, f"profiles/{name}/{SETTINGS_DIR}/{ini.name}")

        for datei in _INSTANCE_FILES:
            if (instance_path / datei).is_file():
                zf.write(instance_path / datei, datei)

        for datei in _MOD_FILES:
            for pfad in mods_dir.glob(f"*/{datei}"):
                zf.write(pfad, f"mods/{pfad.parent.name}/{datei}")
                if datei == "meta.ini":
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
                       profiles_dir: Path, mods_dir: Path,
                       frameworks: Collection[str] = ()) -> RestoreResult:
    """Spielt die Sicherung zurueck.

    Es wird erst alles gelesen und dann geschrieben -- eine kaputte ZIP
    bricht ab, bevor etwas veraendert ist. Fehler kommen als RestoreError.
    Mods, die erst nach der Sicherung dazukamen, behalten ihren Platz und
    in jedem Profil ihren An/Aus-Zustand. Profile und Mods, die es nicht
    mehr gibt, kommen nicht zurueck, ebenso Frameworks, die nicht in
    *frameworks* (den jetzt installierten) stehen. Was die Sicherung nicht
    enthaelt, bleibt, wie es ist.

    Die Spiel-Einstellungen werden nur in den Profilen ueberschrieben,
    nie geloescht -- die echten Dateien im Spiel schreibt der Aufrufer.
    Die Plugin-Liste wird wie die Reihenfolge zusammengefuehrt.
    ``mit_reihenfolge`` ist False, wenn die Sicherung aus einer aelteren
    Version stammt und keine Ladereihenfolge enthaelt.
    """
    try:
        plan = _read_backup(zip_path, instance_path, profiles_dir, mods_dir,
                            set(frameworks))
    except (zipfile.BadZipFile, zlib.error, OSError, ValueError, TypeError,
            RuntimeError, NotImplementedError) as exc:
        raise RestoreError(exc, teilweise=False) from exc
    einstellungen: dict[Path, list[str]] = {}
    try:
        _write_backup(plan, profiles_dir, instance_path, einstellungen)
    except OSError as exc:
        raise RestoreError(exc, teilweise=True, einstellungen=einstellungen,
                           getrennt=plan["getrennt"]) from exc
    return RestoreResult(plan["neues_format"], einstellungen, plan["getrennt"])


def _json_pruefen(name: str, daten: bytes):
    """Kaputt oder falscher Typ -> ValueError, bevor etwas geschrieben ist."""
    wert = json.loads(daten.decode("utf-8"))
    typ = _JSON_TYPEN.get(name)
    if typ is not None and not isinstance(wert, typ):
        raise ValueError(f"{name}: unerwarteter Inhalt")
    return wert


def _read_backup(zip_path: Path, instance_path: Path, profiles_dir: Path,
                 mods_dir: Path, frameworks: set[str]) -> dict:
    profile = _profiles(instance_path, profiles_dir)
    with zipfile.ZipFile(zip_path, "r") as zf:
        namen = zf.namelist()
        neues_format = _MARKER in namen or _ORDER in namen
        order_bytes = zf.read(_ORDER) if _ORDER in namen else None
        fw_name = f"profiles/{_FRAMEWORKS}"
        fw_bytes = zf.read(fw_name) if fw_name in namen else None
        aktiv_neu: dict[str, set[str]] = {}
        dateien: dict[Path, bytes] = {}
        einstellungen: dict[Path, dict[str, bytes]] = {}
        for name in namen:
            teile = name.split("/")
            if len(teile) not in (3, 4) or not all(map(_echter_name, teile[1:])):
                continue
            if len(teile) == 4:
                if (teile[0] == "profiles" and teile[2] == SETTINGS_DIR
                        and teile[1] in profile):
                    einstellungen.setdefault(profile[teile[1]], {})[teile[3]] = \
                        zf.read(name)
            elif teile[0] == "profiles" and teile[1] in profile:
                if teile[2] == _ACTIVE:
                    daten = _json_pruefen(_ACTIVE, zf.read(name))
                    aktiv_neu[teile[1]] = {str(m) for m in daten}
                elif teile[2] in _PROFILE_FILES:
                    dateien[profile[teile[1]] / teile[2]] = zf.read(name)
            elif teile[0] == "mods" and teile[2] in _MOD_FILES:
                target = mods_dir / teile[1]
                if target.is_dir() and not target.is_symlink():
                    dateien[target / teile[2]] = zf.read(name)
        for datei in _INSTANCE_FILES:
            if datei in namen:
                dateien[instance_path / datei] = zf.read(datei)
    # Auch eine Sicherung ohne Zuordnung (von vor dem Trennen) bringt das
    # An/Aus zurueck -- die jetzige Liste bekannter Mods passt dann nicht mehr
    getrennt = False
    besitz = profile.get("Default")
    besitz_aus_zip = True
    if besitz is not None:
        besitz = besitz / _OWNERS
        besitz_aus_zip = besitz in dateien
        if besitz not in dateien and besitz.is_file() and not besitz.is_symlink():
            try:
                if isinstance(json.loads(besitz.read_text(encoding="utf-8")), dict):
                    dateien[besitz] = besitz.read_bytes()
            except (OSError, ValueError):
                pass  # kaputt: Anvil liest sie ohnehin als leer
    for pfad in list(dateien):
        if pfad.suffix == ".json":
            _json_pruefen(pfad.name, dateien[pfad])
        if pfad.name == _OWNERS and pfad in dateien:
            # Die gesicherte Liste bekannter Mods kennt spaetere Mods nicht
            # -- die hielte Anvil sonst fuer neu installiert. Ohne sie wird
            # beim naechsten Laden passend zum An/Aus neu sortiert.
            daten = json.loads(dateien[pfad].decode("utf-8"))
            if besitz is None or pfad != besitz or besitz_aus_zip:
                getrennt = getrennt or "known" in daten
            daten.pop("known", None)
            dateien[pfad] = json.dumps(daten, indent=2, ensure_ascii=False,
                                       sort_keys=True).encode("utf-8")
        if pfad.name in _NICHT_DURCH_LINKS and pfad.is_symlink():
            del dateien[pfad]
        elif pfad.name == _PLUGINS and pfad.is_file():
            dateien[pfad] = _merge_plugins(dateien[pfad], pfad.read_bytes())
    fw_zustand = None
    fw_datei = profiles_dir / _FRAMEWORKS
    if fw_bytes is not None and not fw_datei.is_symlink():
        fw_zustand = _merge_frameworks(_json_pruefen(_FRAMEWORKS, fw_bytes),
                                       fw_datei, frameworks)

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
    return {"neues_format": neues_format, "getrennt": getrennt,
            "reihenfolge": reihenfolge,
            "aktiv": aktiv, "dateien": dateien, "einstellungen": einstellungen,
            "frameworks": fw_zustand}


def _merge_frameworks(gesichert: dict, datei: Path,
                      frameworks: set[str]) -> dict | None:
    """Jetziger Zustand mit dem gesicherten An/Aus der installierten
    Frameworks. Sperre und Version beschreiben die jetzigen Dateien und
    bleiben. None: es aendert sich nichts."""
    # Unlesbar gilt wie in framework_state.load() als leer
    try:
        jetzt = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        jetzt = {}
    if not isinstance(jetzt, dict):
        jetzt = {}
    ergebnis = dict(jetzt)
    for name, eintrag in gesichert.items():
        if name not in frameworks or not isinstance(eintrag, dict) \
                or "active" not in eintrag:
            continue
        bisher = jetzt.get(name)
        # Wie frisch installiert: gesperrt
        neu = dict(bisher) if isinstance(bisher, dict) else {"locked": True}
        neu["active"] = bool(eintrag["active"])
        ergebnis[name] = neu
    return None if ergebnis == jetzt else ergebnis


def _plugin_key(zeile: str) -> str | None:
    text = zeile.strip()
    if not text or text.startswith("#"):
        return None
    return text.lstrip("*").strip().casefold()


def _merge_plugins(gesichert: bytes, jetzt: bytes) -> bytes:
    """Gesicherte plugins.txt; Plugins, die nur jetzt drinstehen, bleiben
    hinter ihrem bisherigen Vorgaenger und behalten ihr ``*``.

    Plugins, deren Mod es nicht mehr gibt, bleiben drin -- das stellt erst
    der Abgleich beim naechsten Einlesen fest (PluginsTxtWriter.read_entries).
    Zeilen werden unveraendert uebernommen, auch BOM und Zeilenende.
    """
    bom = "\ufeff"
    text = gesichert.decode("utf-8", "surrogateescape")
    hat_bom = text.startswith(bom)
    zeilen = text.removeprefix(bom).splitlines()
    bekannt = {k for k in map(_plugin_key, zeilen) if k is not None}
    neu = jetzt.decode("utf-8", "surrogateescape").removeprefix(bom).splitlines()
    if all(_plugin_key(z) in bekannt or _plugin_key(z) is None for z in neu):
        return gesichert

    def stelle(key: str) -> int:
        return next(i for i, z in enumerate(zeilen) if _plugin_key(z) == key)

    for i, zeile in enumerate(neu):
        key = _plugin_key(zeile)
        if key is None or key in bekannt:
            continue
        pos = next((j for j, z in enumerate(zeilen) if _plugin_key(z)), len(zeilen))
        for vorher in reversed(neu[:i]):
            vkey = _plugin_key(vorher)
            if vkey in bekannt:
                pos = stelle(vkey) + 1
                break
        zeilen.insert(pos, zeile)
        bekannt.add(key)
    vorlage = text if "\n" in text else jetzt.decode("utf-8", "surrogateescape")
    umbruch = "\r\n" if "\r\n" in vorlage else "\n"
    ergebnis = umbruch.join(zeilen) + umbruch
    return ((bom if hat_bom else "") + ergebnis).encode("utf-8", "surrogateescape")


def _atomar(ziel: Path, daten: bytes) -> None:
    tmp = ziel.with_name(ziel.name + ".anvil_tmp")
    try:
        tmp.write_bytes(daten)
        os.replace(tmp, ziel)
    finally:
        tmp.unlink(missing_ok=True)


def _write_settings(profile: Path, inis: dict[str, bytes],
                    geschrieben: list[str]) -> None:
    """Ueberschreibt die Kopie der Spiel-Einstellungen im Profil. Was nicht
    in der Sicherung steht, bleibt -- geloescht wird nichts."""
    store = profile / SETTINGS_DIR
    if store.is_symlink():
        return
    store.mkdir(exist_ok=True)
    for name, daten in inis.items():
        if (store / name).is_symlink():
            continue
        _atomar(store / name, daten)
        geschrieben.append(name)


def _write_backup(plan: dict, profiles_dir: Path, instance_path: Path,
                  einstellungen: dict[Path, list[str]]) -> None:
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

    for profile, inis in plan["einstellungen"].items():
        namen: list[str] = []
        try:
            _write_settings(profile, inis, namen)
        finally:
            # Auch bei einem Fehler mittendrin: was schon in der Kopie
            # steht, soll der Aufrufer ins Spiel bringen koennen
            if namen:
                einstellungen[profile] = namen
    for pfad, daten in plan["dateien"].items():
        pfad.write_bytes(daten)
    if plan["frameworks"] is not None:
        (profiles_dir / _FRAMEWORKS).write_text(
            json.dumps(plan["frameworks"], indent=2, ensure_ascii=False),
            encoding="utf-8")
