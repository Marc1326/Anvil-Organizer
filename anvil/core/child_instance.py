"""Neben-Instanzen: eine zweite (dritte …) Instanz desselben Spiels, die den
Mod-Ordner der Haupt-Instanz mitbenutzt.

- Eine Neben-Instanz trägt ``parent_instance = <instance_id der Haupt-Instanz>``.
- Mod-, Download- und Framework-Ordner sind die der Haupt-Instanz. Profile,
  Overwrite und Spielstände hat sie für sich.
- Welche Mods eine Instanz kennt, steht in ihren Reihenfolgen (``modlist.txt``
  aller Profile und ``.profiles/modlist.txt``).
- Das Spiel hat nur einen Spielstand-Ordner. Wer ihn gerade „besitzt“, steht in
  ``<Haupt-Instanz>/.saves_owner.json``; die übrigen Instanzen lagern ihre
  Spielstände in ``<Instanz>/.saves``.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QSettings

from anvil.core.instance_paths import resolve_instance_paths
from anvil.core.mod_list_io import (
    add_to_all_profiles,
    profile_modlists_active,
    read_global_modlist,
    read_profile_modlist,
    write_global_modlist,
)
from anvil.core.mod_metadata import read_meta_ini

PARENT_KEY = "parent_instance"
SAVES_DIR = ".saves"
OWNER_FILE = ".saves_owner.json"

# Allgemeine Einstellungen, die eine Neben-Instanz nicht von der Haupt-Instanz erbt
_NOT_INHERITED = {"instance_id", "created", "selected_profile", PARENT_KEY,
                  "local_saves", "portable"}
# Dateien neben den Profilen, die zur Instanz gehören (Kategorien, Zwischenspeicher)
_INSTANCE_FILES = ("categories.json", "nexus_categories.json", "framework_cache.json",
                   "framework_updates.json", "game_patch.json", "nexus_requirements.json",
                   "properties.json", "proton_tools.json")
# Ordner, die eine Neben-Instanz von der Haupt-Instanz mitbenutzt
SHARED_COMPONENTS = ("mods", "downloads", "frameworks")
# Diese Dateien im Profil-Ordner gehören zu den Frameworks (gemeinsamer Ordner)
_FRAMEWORK_FILES = ("framework_state.json", "frameworks.txt")


# ── Wer gehört zu wem ────────────────────────────────────────────────

def parent_id(idata: dict | None) -> str:
    return str((idata or {}).get(PARENT_KEY, "") or "").strip()


def is_child(idata: dict | None) -> bool:
    return bool(parent_id(idata))


def _by_id(im) -> dict[str, dict]:
    return {str(d.get("instance_id", "")).strip(): d
            for d in im.list_instances() if str(d.get("instance_id", "")).strip()}


def main_name(im, name: str) -> str:
    """Name der Haupt-Instanz zu *name* (bei einer Haupt-Instanz *name* selbst).
    "" wenn die Haupt-Instanz fehlt."""
    data = im.load_instance(name) or {}
    pid = parent_id(data)
    if not pid:
        return name
    main = _by_id(im).get(pid)
    return str(main["name"]) if main else ""


def children_of(im, main: str) -> list[str]:
    data = im.load_instance(main) or {}
    mid = str(data.get("instance_id", "")).strip()
    if not mid:
        return []
    return [str(d["name"]) for d in im.list_instances() if parent_id(d) == mid]


def family(im, name: str) -> list[str]:
    """Haupt-Instanz zuerst, dann ihre Neben-Instanzen. [] ohne Neben-Instanzen."""
    main = main_name(im, name)
    if not main:
        return []
    kinder = children_of(im, main)
    return [main, *kinder] if kinder else []


def paths_of(im, name: str):
    return resolve_instance_paths(im.instances_path() / name, im.load_instance(name) or {})


# ── Welche Mods kennt eine Instanz ───────────────────────────────────

def known_mods(profiles_dir: Path) -> set[str]:
    """Alle Namen aus allen Reihenfolgen der Instanz (Trenner eingeschlossen)."""
    namen = set(read_global_modlist(profiles_dir))
    try:
        profile = [p for p in profiles_dir.iterdir() if p.is_dir() and not p.is_symlink()]
    except OSError:
        profile = []
    for profil in profile:
        # ohne eigene Reihenfolge (alte Instanz) gilt die gemeinsame -- nie eine Alt-Datei
        namen.update(read_profile_modlist(profil, profiles_dir))
    return namen


def users_of(im, names, members: list[str]) -> dict[str, list[str]]:
    """{Mod: [Instanzen aus *members*, die sie kennen]} – nur Mods mit Nutzern."""
    bekannt = {m: known_mods(paths_of(im, m).profiles) for m in members}
    result: dict[str, list[str]] = {}
    for n in names:
        wer = [m for m in members if n in bekannt[m]]
        if wer:
            result[n] = wer
    return result


def adopt_off(profiles_dir: Path, names: list[str]) -> None:
    """*names* in jede Reihenfolge der Instanz aufnehmen, ausgeschaltet --
    so taucht ein Ordner, den sonst keine Instanz mehr kennt, in der
    Haupt-Instanz nicht als neue, eingeschaltete Mod auf."""
    namen = list(dict.fromkeys(names))
    if not namen:
        return
    if profile_modlists_active(profiles_dir):
        add_to_all_profiles(profiles_dir, namen)
    gemeinsam = read_global_modlist(profiles_dir)
    fehlt = [n for n in namen if n not in set(gemeinsam)]
    if fehlt:
        write_global_modlist(profiles_dir, fehlt + gemeinsam)


def bare_separator(folder: Path) -> bool:
    """Ein Trenner-Ordner, in dem höchstens seine meta.ini liegt."""
    if not folder.name.endswith(("_separator", "_subseparator")) or not folder.is_dir():
        return False
    try:
        return all(p.name == "meta.ini" for p in folder.iterdir())
    except OSError:
        return False


def free_nexus_folders(mods_dir: Path, known: set[str]) -> dict[tuple[int, int], str]:
    """Ordner im gemeinsamen Mod-Ordner, die die Instanz nicht kennt, nach
    Nexus-Datei: {(modid, fileid): Ordner}. Trenner zählen nicht."""
    try:
        ordner = sorted(mods_dir.iterdir()) if mods_dir.is_dir() else []
    except OSError:
        return {}
    frei: dict[tuple[int, int], str] = {}
    for d in ordner:
        if (not d.is_dir() or d.name in known or d.name.endswith("_separator")
                or d.name.endswith("_subseparator")):
            continue
        meta = read_meta_ini(d)
        try:
            schluessel = (int(meta.get("modid", "0") or 0), int(meta.get("fileid", "0") or 0))
        except ValueError:
            continue
        if schluessel[0] > 0 and schluessel[1] > 0:
            frei.setdefault(schluessel, d.name)
    return frei


def framework_off_elsewhere(instance_path: Path, fw_name: str) -> None:
    """Ein neues Framework liegt in der gemeinsamen Ablage: in den anderen
    Instanzen der Familie ausgeschaltet eintragen -- sonst liefe es dort mit."""
    from anvil.core import framework_store
    from anvil.core.instance_manager import InstanceManager
    try:
        im = InstanceManager(instance_path.parent)
        for m in family(im, instance_path.name):
            if m != instance_path.name:
                framework_store.ensure_listed(im.instances_path() / m, fw_name, enabled=False)
    except (OSError, ValueError) as exc:
        print(f"child_instance: {fw_name}: {exc}", file=sys.stderr)


def follow_rename(im, member: str, old: str, new: str, mods_dir: Path,
                  skip: set[str]) -> None:
    """Mod *old* heißt jetzt *new*: in der Instanz *member* der Familie mitziehen
    (Reihenfolgen, WEAVE-Neu, ruhende Übersetzungen, Trenner-Rollen). Übersetzungen
    in der gemeinsamen meta.ini, die nur *member* kennt (nicht in *skip*), auch."""
    from anvil.core import mod_translations as T
    from anvil.core import separator_keys
    from anvil.core import translation_follow as TF
    from anvil.core import weave_new as WN
    from anvil.core.mod_list_io import rename_mod_globally
    from anvil.core.mod_metadata import write_meta_ini
    profiles = paths_of(im, member).profiles
    rename_mod_globally(profiles, old, new)
    stand = WN.load(profiles)
    if WN.rename(stand, old, new):
        WN.save(profiles, stand)
    try:
        profile = [p for p in profiles.iterdir() if p.is_dir()]
    except OSError:
        profile = []
    for profil in profile:
        TF.rename_resting(profil, old, new)
    data = im.load_instance(member) or {}
    if separator_keys.follow_rename(data, old, new):
        im.save_instance(member, data)
    for n in sorted(known_mods(profiles) - skip):
        if (mods_dir / n).is_dir() and read_meta_ini(mods_dir / n).get(T.KEY_OF, "") == old:
            write_meta_ini(mods_dir / n, {T.KEY_OF: new})


# ── Anlegen ──────────────────────────────────────────────────────────

def _copy_files(quelle: Path, ziel: Path, namen) -> None:
    for n in namen:
        if (quelle / n).is_file():
            shutil.copy2(quelle / n, ziel / n)


def create_child(im, main: str, child: str, *, copy: bool) -> Path:
    """Neue Neben-Instanz *child* zur Haupt-Instanz *main* anlegen.

    *copy*: Profile und Overwrite der Haupt-Instanz übernehmen, sonst leer
    (nur die Frameworks bleiben an). Bei einem Fehler wird nichts angelegt.
    """
    base = im.instances_path()
    ziel = base / child
    if ziel.exists():
        raise FileExistsError(ziel)
    main_dir = base / main
    main_data = im.load_instance(main) or {}
    if not main_data or is_child(main_data):
        raise ValueError(main)
    mid = im.ensure_instance_id(main)
    mp = resolve_instance_paths(main_dir, main_data)
    try:
        profiles = ziel / ".profiles"
        overwrite = ziel / ".overwrite"
        if copy:
            shutil.copytree(mp.profiles, profiles, symlinks=True)
            if mp.overwrite.is_dir():
                shutil.copytree(mp.overwrite, overwrite, symlinks=True)
        else:
            (profiles / "Default").mkdir(parents=True)
            write_global_modlist(profiles, [])
            _copy_files(mp.profiles, profiles, _FRAMEWORK_FILES)
        overwrite.mkdir(parents=True, exist_ok=True)
        (ziel / ".backups").mkdir(exist_ok=True)
        _copy_files(main_dir, ziel, _INSTANCE_FILES)

        s = QSettings(str(ziel / ".anvil.ini"), QSettings.Format.IniFormat)
        s.beginGroup("General")
        for key, value in main_data.items():
            if key.startswith("path_") or key in _NOT_INHERITED or key == "name":
                continue
            s.setValue(key, value)
        s.setValue(PARENT_KEY, mid)
        s.setValue("instance_id", str(uuid.uuid4()))
        s.setValue("created", datetime.now(timezone.utc).isoformat())
        auswahl = str(main_data.get("selected_profile", "") or "Default") if copy else "Default"
        if not (profiles / auswahl).is_dir():
            auswahl = "Default"
        s.setValue("selected_profile", auswahl)
        s.endGroup()
        s.beginGroup("Paths")
        s.setValue("mods_directory", str(mp.mods))
        s.setValue("downloads_directory", str(mp.downloads))
        s.setValue("frameworks_directory", str(mp.frameworks))
        s.setValue("profiles_directory", "%INSTANCE_DIR%/.profiles")
        s.setValue("overwrite_directory", "%INSTANCE_DIR%/.overwrite")
        s.endGroup()
        s.sync()
        if s.status() != QSettings.Status.NoError:
            raise OSError(f"QSettings status {s.status()}")
    except BaseException:
        shutil.rmtree(ziel, ignore_errors=True)
        raise
    return ziel


def release_child_mods(im, child: str) -> list[str]:
    """Vor dem Löschen einer Neben-Instanz: Mods, die nur sie kannte, nimmt die
    Haupt-Instanz ausgeschaltet auf (sonst stünden sie dort als neue, aktive Mods)."""
    main = main_name(im, child)
    if not main or main == child:
        return []
    andere = [m for m in family(im, child) if m != child]
    eigene = known_mods(paths_of(im, child).profiles)
    genutzt = users_of(im, eigene, andere)
    mods = paths_of(im, main).mods
    # Leere eigene Trenner nicht weitergeben (fingen in der Haupt-Instanz Mods ein)
    allein = sorted(n for n in eigene if n not in genutzt and not bare_separator(mods / n))
    adopt_off(paths_of(im, main).profiles, allein)
    return allein


def bare_separators_of(im, child: str) -> list[Path]:
    """Leere Trenner-Ordner, die nur die Neben-Instanz *child* kennt -- nach
    dem Löschen der Instanz wegzuräumen."""
    main = main_name(im, child)
    if not main or main == child:
        return []
    andere = [m for m in family(im, child) if m != child]
    eigene = known_mods(paths_of(im, child).profiles)
    genutzt = users_of(im, eigene, andere)
    mods = paths_of(im, main).mods
    return [mods / n for n in sorted(eigene)
            if n not in genutzt and bare_separator(mods / n)]


# ── Spielstände ──────────────────────────────────────────────────────

def saves_store(im, name: str) -> Path:
    return im.instances_path() / name / SAVES_DIR


def saves_owner(im, main: str) -> str:
    """Instanz, deren Spielstände gerade im Spielstand-Ordner liegen.
    Ohne Eintrag: die Haupt-Instanz. "" = der Besitzer ist gelöscht."""
    datei = im.instances_path() / main / OWNER_FILE
    try:
        oid = str(json.loads(datei.read_text(encoding="utf-8")).get("owner", ""))
    except FileNotFoundError:
        return main
    except (OSError, ValueError, AttributeError):
        return ""
    if not oid:
        return main
    eintrag = _by_id(im).get(oid)
    return str(eintrag["name"]) if eintrag else ""


def _set_owner(im, main: str, name: str) -> None:
    try:
        oid = im.ensure_instance_id(name)
    except ValueError as exc:
        raise OSError(str(exc)) from exc
    datei = im.instances_path() / main / OWNER_FILE
    tmp = datei.with_name(datei.name + ".tmp")
    tmp.write_text(json.dumps({"owner": oid}), encoding="utf-8")
    os.replace(tmp, datei)


def _inventory(ordner: Path) -> tuple[int, int]:
    """(Dateien, Bytes) unter *ordner* – zum Vergleich nach dem Kopieren."""
    anzahl = groesse = 0
    if not ordner.is_dir():
        return 0, 0
    for wurzel, _dirs, dateien in os.walk(ordner):
        for d in dateien:
            p = Path(wurzel) / d
            if p.is_symlink():
                continue
            anzahl += 1
            groesse += p.stat().st_size
    return anzahl, groesse


def _copy_contents(quelle: Path, ziel: Path) -> None:
    ziel.mkdir(parents=True, exist_ok=True)
    for kind in quelle.iterdir():
        if kind.is_dir() and not kind.is_symlink():
            shutil.copytree(kind, ziel / kind.name, symlinks=True)
        else:
            shutil.copy2(kind, ziel / kind.name, follow_symlinks=False)


def _clear(ordner: Path) -> None:
    if not ordner.is_dir():
        return
    for kind in ordner.iterdir():
        if kind.is_dir() and not kind.is_symlink():
            shutil.rmtree(kind)
        else:
            kind.unlink()


BACKUP_NAME = "saves-letzter-stand"


class SavesRestoreError(OSError):
    """Der alte Stand ließ sich nicht zurücklegen: die Spielstände liegen in *store*."""

    def __init__(self, store: Path, cause: OSError) -> None:
        super().__init__(str(cause))
        self.store = store


def _keep_backup(alt: Path, backup_dir: Path | None) -> None:
    """Das vorige Lager nicht wegwerfen: als „letzter Stand“ in die Sicherungen
    der Instanz (ersetzt den vorigen letzten Stand). Leer: einfach weg."""
    if not alt.exists():
        return
    if backup_dir is None or not any(alt.iterdir()):
        shutil.rmtree(alt)
        return
    ziel = backup_dir / BACKUP_NAME
    backup_dir.mkdir(parents=True, exist_ok=True)
    if ziel.exists():
        shutil.rmtree(ziel)
    shutil.move(str(alt), str(ziel))


def swap_saves(live: Path, abgeben: Path, holen: Path, *,
               backup_dir: Path | None = None, commit=None) -> None:
    """Spielstände tauschen: *live* → *abgeben* (Lager der alten Instanz),
    *holen* (Lager der neuen Instanz) → *live*.

    Erst wird kopiert und nachgezählt, dann gelöscht. *commit()* läuft, wenn
    alles im Spielstand-Ordner liegt (schreibt den neuen Besitzer); scheitert
    etwas davor oder darin, kommt der alte Stand zurück in den Spielstand-Ordner
    und der Fehler (OSError) geht weiter. Das vorige Lager von *abgeben* landet
    in *backup_dir* (letzter Stand)."""
    neu = abgeben.with_name(abgeben.name + ".neu")
    alt = abgeben.with_name(abgeben.name + ".alt")
    shutil.rmtree(neu, ignore_errors=True)
    _keep_backup(alt, backup_dir)     # Rest eines abgebrochenen Tauschs
    # 1. Spielstände der alten Instanz einlagern (Kopie, live bleibt unberührt)
    try:
        if live.is_dir():
            shutil.copytree(live, neu, symlinks=True)
        else:
            neu.mkdir(parents=True)
    except OSError:
        shutil.rmtree(neu, ignore_errors=True)    # halbe Kopie nicht liegen lassen
        raise
    if _inventory(neu) != _inventory(live):
        shutil.rmtree(neu, ignore_errors=True)
        raise OSError(f"copy of {live} is incomplete")
    if abgeben.exists():
        abgeben.rename(alt)
    neu.rename(abgeben)
    # 2. Spielstände der neuen Instanz in den Spielstand-Ordner
    try:
        _clear(live)
        if holen.is_dir():
            _copy_contents(holen, live)
        else:
            live.mkdir(parents=True, exist_ok=True)
        if _inventory(live) != _inventory(holen):
            raise OSError(f"copy of {holen} is incomplete")
        if commit is not None:
            commit()
    except OSError as fehler:
        # Alten Stand zurück in den Spielstand-Ordner, altes Lager zurück an seinen Platz
        try:
            _clear(live)
            _copy_contents(abgeben, live)
        except OSError as exc:
            raise SavesRestoreError(abgeben, exc) from fehler
        if alt.exists():
            try:
                shutil.rmtree(abgeben)
                alt.rename(abgeben)
            except OSError as exc:
                print(f"child_instance: {alt} stays: {exc}", file=sys.stderr)
        raise
    try:
        _keep_backup(alt, backup_dir)
    except OSError as exc:
        # Getauscht ist schon -- der Rest wird beim nächsten Tausch gesichert
        print(f"child_instance: cannot keep {alt}: {exc}", file=sys.stderr)
    shutil.rmtree(holen, ignore_errors=True)


def needs_swap(im, target: str) -> bool:
    """Gehören die Spielstände im Spielstand-Ordner gerade einer anderen
    Instanz der Familie von *target* (oder einer gelöschten)?"""
    main = main_name(im, target)
    if not main:
        return False
    besitzer = saves_owner(im, main)
    if besitzer == target:
        return False
    return besitzer != main or bool(children_of(im, main))


def switch_saves(im, target: str, live: Path | None) -> str:
    """Vor dem Wechsel zu *target*: Spielstände der Familie tauschen, falls sie
    gerade einer anderen Instanz gehören. Gibt den Vorbesitzer zurück
    ("" = nichts zu tun). Fehler: OSError, Besitzer und Spielstand-Ordner
    passen danach weiter zusammen."""
    if live is None or not needs_swap(im, target):
        return ""
    main = main_name(im, target)
    besitzer = saves_owner(im, main)
    if besitzer:
        abgeben = saves_store(im, besitzer)
        sicherung = paths_of(im, besitzer).backups
    else:
        # Besitzer gelöscht: seine Spielstände nicht wegwerfen, beiseitelegen
        stempel = datetime.now().strftime("%Y%m%d-%H%M%S")
        abgeben = im.instances_path() / main / f"{SAVES_DIR}-ohne-instanz-{stempel}"
        sicherung = None
        besitzer = str(abgeben)     # fürs Log: wo die Stände jetzt liegen
    swap_saves(live, abgeben, saves_store(im, target), backup_dir=sicherung,
               commit=lambda: _set_owner(im, main, target))
    return besitzer
