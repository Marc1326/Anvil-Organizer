"""Profil-Gruppen: mehrere Sätze von Profilen für dasselbe Spiel, je Spielstand einer.

- Alle Gruppen benutzen dieselben Mod-Dateien, Downloads und Frameworks. Eigen
  hat jede ihre Profile (Reihenfolge, An/Aus, Körper-Listen, Kleiderschrank),
  den Overwrite-Ordner, die Sicherungen, den Profil-Modus und ihre Spielstände.
- Die erste Gruppe (``main``) liegt, wo die Profile schon immer lagen. Die
  anderen haben je einen Ordner ``<Instanz>/.gruppen/<id>/``.
- Welche geladen ist, steht nur in ``.anvil.ini`` (``profile_group``), zusammen
  mit ihren Pfaden und ihrem Modus -- in einem einzigen Schreibvorgang. Alles
  andere (Namen, Werte der übrigen Gruppen) steht in ``.gruppen/state.json``.
- Das Spiel hat nur einen Spielstand-Ordner. Darin liegen immer die Spielstände
  der geladenen Gruppe; die anderen lagern ihre in ``.saves``.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from anvil.core import mod_owners, profile_mode
from anvil.core.crash.logs import whiteout_time
from anvil.core.instance_paths import resolve_instance_paths
from anvil.core.mod_list_io import (
    add_to_all_profiles,
    profile_modlists_active,
    read_global_modlist,
    read_profile_modlist,
    remove_mod_globally,
    write_global_modlist,
)
from anvil.core.mod_metadata import read_meta_ini

MAIN = "main"
KEY = "profile_group"
DIR = ".gruppen"
STATE = "state.json"
SAVES_DIR = ".saves"

# Was zur Gruppe gehört und nur für die geladene in der .anvil.ini steht
GENERAL_KEYS = ("separate_profiles", "use_main_profile", "selected_profile",
                "default_coupling", "preset_separator", "catchall_separator",
                "catchall_tidy_asked")
PATH_KEYS = ("path_profiles_directory", "path_overwrite_directory", "path_backups_directory")
# Diese Dateien im Profil-Ordner gehören zu den Frameworks (gemeinsame Ablage)
_FRAMEWORK_FILES = ("framework_state.json", "frameworks.txt")


@dataclass
class Group:
    id: str
    name: str = ""              # "" bei der ersten: der übersetzte Standardname
    created: str = ""
    last_played: str = ""
    values: dict = field(default_factory=dict)      # Einträge aus der .anvil.ini


# ── Liste der Gruppen ────────────────────────────────────────────────

def _state_file(instance: Path) -> Path:
    return Path(instance) / DIR / STATE


def _read(instance: Path) -> dict:
    """Leer, wenn es noch keine Gruppen gibt. Kaputte Datei: ValueError --
    nie so tun, als gäbe es keine (sonst wären die anderen Gruppen vergessen)."""
    try:
        text = _state_file(instance).read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
        raise ValueError(f"{_state_file(instance)}: unexpected content")
    return data


def _write(instance: Path, data: dict) -> None:
    ziel = _state_file(instance)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_name(STATE + ".anvil_tmp")
    with open(tmp, "w", encoding="utf-8") as datei:
        json.dump({"version": 1, **data}, datei, ensure_ascii=False, indent=2)
        datei.flush()
        os.fsync(datei.fileno())
    os.replace(tmp, ziel)


def groups(instance: Path) -> list[Group]:
    """Alle Gruppen, die erste zuerst. Ohne Datei: nur die erste."""
    out = []
    for e in _read(instance).get("groups", []):
        if isinstance(e, dict) and isinstance(e.get("id"), str) and _valid_id(e["id"]):
            werte = e.get("values")
            out.append(Group(e["id"], str(e.get("name") or ""), str(e.get("created") or ""),
                             str(e.get("last_played") or ""),
                             dict(werte) if isinstance(werte, dict) else {}))
    if not any(g.id == MAIN for g in out):
        out.insert(0, Group(MAIN))
    return out


def first_name(instance: Path) -> str:
    """Name der ersten Gruppe, "" ohne eigenen Namen (oder unlesbar)."""
    try:
        return find(groups(instance), MAIN).name
    except (OSError, ValueError):
        return ""


def _valid_id(gid: str) -> bool:
    return gid == MAIN or (len(gid) == 8 and all(c in "0123456789abcdef" for c in gid))


def _save(instance: Path, alle: list[Group]) -> None:
    data = _read(instance)
    data["groups"] = [vars(g) for g in alle]
    _write(instance, data)


def current(idata: dict | None) -> str:
    return str((idata or {}).get(KEY, "") or "").strip() or MAIN


def find(alle: list[Group], gid: str) -> Group | None:
    return next((g for g in alle if g.id == gid), None)


def values_of(idata: dict) -> dict:
    """Einträge der geladenen Gruppe aus der .anvil.ini."""
    return {k: idata[k] for k in (*GENERAL_KEYS, *PATH_KEYS) if k in idata}


def idata_for(idata: dict, group: Group) -> dict:
    """Instanz-Daten, als wäre *group* geladen."""
    if group.id == current(idata):
        return dict(idata)
    rest = {k: v for k, v in idata.items() if k not in GENERAL_KEYS and k not in PATH_KEYS}
    return {**rest, **group.values, KEY: group.id}


def paths(instance: Path, idata: dict, group: Group):
    return resolve_instance_paths(Path(instance), idata_for(idata, group))


def mode_of(idata: dict, group: Group) -> str:
    return profile_mode.profile_mode(idata_for(idata, group))


def saves_store(instance: Path, gid: str) -> Path:
    return (Path(instance) if gid == MAIN else Path(instance) / DIR / gid) / SAVES_DIR


def others(instance: Path, idata: dict) -> list[Group]:
    """Alle Gruppen außer der geladenen."""
    if not _state_file(instance).exists():
        return []
    return [g for g in groups(instance) if g.id != current(idata)]


# ── Welche Mods kennt eine Gruppe ────────────────────────────────────

def known_mods(profiles_dir: Path) -> set[str]:
    """Alle Namen aus allen Reihenfolgen der Gruppe (Trenner eingeschlossen)."""
    namen = set(read_global_modlist(profiles_dir))
    try:
        profile = [p for p in profiles_dir.iterdir() if p.is_dir() and not p.is_symlink()]
    except OSError:
        profile = []
    for profil in profile:
        # ohne eigene Reihenfolge (alte Instanz) gilt die gemeinsame -- nie eine Alt-Datei
        namen.update(read_profile_modlist(profil, profiles_dir))
    return namen


def users_of(instance: Path, idata: dict, names, wer: list[Group]) -> dict[str, list[Group]]:
    """{Mod: [Gruppen aus *wer*, die sie kennen]} -- nur Mods mit Nutzern."""
    bekannt = [(g, known_mods(paths(instance, idata, g).profiles)) for g in wer]
    out = {n: [g for g, namen in bekannt if n in namen] for n in names}
    return {n: gs for n, gs in out.items() if gs}


def foreign_mods(instance: Path, idata: dict) -> set[str]:
    """Ordner, die nur andere Gruppen kennen: hier keine neuen Mods."""
    fremd: set[str] = set()
    for g in others(instance, idata):
        fremd |= known_mods(paths(instance, idata, g).profiles)
    if not fremd:
        return fremd
    return fremd - known_mods(paths(instance, idata, Group(current(idata))).profiles)


def _loaded_data(instance: Path) -> dict:
    from anvil.core.instance_manager import InstanceManager
    return InstanceManager(Path(instance).parent).load_instance(Path(instance).name) or {}


def other_profile_dirs(instance: Path) -> list[Path]:
    """Profil-Ordner der nicht geladenen Gruppen."""
    if not _state_file(instance).exists():
        return []
    idata = _loaded_data(instance)
    return [p for p in (paths(instance, idata, g).profiles for g in others(instance, idata))
            if p.is_dir()]


def foreign_mods_of(instance: Path) -> set[str]:
    """``foreign_mods`` ohne schon geladene Instanz-Daten."""
    return foreign_mods(instance, _loaded_data(instance)) if _state_file(instance).exists() else set()


def adopt_off(profiles_dir: Path, names: list[str]) -> None:
    """*names* in jede Reihenfolge der Gruppe aufnehmen, ausgeschaltet --
    so taucht ein Ordner, den sonst keine Gruppe mehr kennt, in der
    geladenen nicht als neue, eingeschaltete Mod auf."""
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
    """Ordner im gemeinsamen Mod-Ordner, die die Gruppe nicht kennt, nach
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


def framework_off_elsewhere(instance: Path, fw_name: str) -> None:
    """Ein neues Framework liegt in der gemeinsamen Ablage: in den anderen
    Gruppen ausgeschaltet eintragen -- sonst liefe es dort mit."""
    from anvil.core import framework_store
    try:
        for profiles in other_profile_dirs(instance):
            framework_store.ensure_listed_in(profiles, fw_name, enabled=False)
    except (OSError, ValueError) as exc:
        print(f"profile_groups: {fw_name}: {exc}", file=sys.stderr)


def follow_rename(instance: Path, idata: dict, old: str, new: str, skip: set[str]) -> None:
    """Mod *old* heißt jetzt *new*: in den anderen Gruppen mitziehen
    (Reihenfolgen, WEAVE-Neu, ruhende Übersetzungen, Trenner-Rollen). Übersetzungen
    in der gemeinsamen meta.ini, die hier keiner kennt (nicht in *skip*), auch."""
    from anvil.core import mod_translations as T
    from anvil.core import separator_keys
    from anvil.core import translation_follow as TF
    from anvil.core import weave_new as WN
    from anvil.core.mod_list_io import rename_mod_globally
    from anvil.core.mod_metadata import write_meta_ini
    if not others(instance, idata):
        return
    alle = groups(instance)
    rollen = False
    for g in alle:
        if g.id == current(idata):
            continue
        p = paths(instance, idata, g)
        rename_mod_globally(p.profiles, old, new)
        stand = WN.load(p.profiles)
        if WN.rename(stand, old, new):
            WN.save(p.profiles, stand)
        try:
            profile = [d for d in p.profiles.iterdir() if d.is_dir()]
        except OSError:
            profile = []
        for profil in profile:
            TF.rename_resting(profil, old, new)
        rollen = separator_keys.follow_rename(g.values, old, new) or rollen
        for n in sorted(known_mods(p.profiles) - skip):
            if (p.mods / n).is_dir() and read_meta_ini(p.mods / n).get(T.KEY_OF, "") == old:
                write_meta_ini(p.mods / n, {T.KEY_OF: new})
    if rollen:
        _save(instance, alle)


def forget_mod(instance: Path, idata: dict, name: str, wer: list[Group]) -> None:
    for g in wer:
        remove_mod_globally(paths(instance, idata, g).profiles, name)


def _copy_layer_file(quelle, ziel) -> None:
    """Wie ``copy2``. Lösch-Marken der Spiel-Schicht (das Spiel hat dort eine Datei
    gelöscht) sind Zeichengeräte 0,0 -- sie lassen sich nur neu anlegen."""
    if whiteout_time(Path(quelle)) is None:
        shutil.copy2(quelle, ziel, follow_symlinks=False)
        return
    try:
        os.mknod(ziel, stat.S_IFCHR | 0o600, os.makedev(0, 0))
    except OSError as exc:      # Dateisystem kann das nicht: die Datei erscheint dort wieder
        print(f"profile_groups: {ziel}: {exc}", file=sys.stderr)


# ── Anlegen, umbenennen, löschen ─────────────────────────────────────

def create(im, instance_name: str, title: str, *, copy: bool, mode: str,
           main_title: str, live: Path | None = None) -> str:
    """Neue Gruppe anlegen (geladen wird sie erst mit ``switch``). Gibt die id zurück.

    *copy*: Profile und Mod-Einstellungen der geladenen Gruppe übernehmen, sonst
    leer (nur die Frameworks bleiben an). *live*: Spielstand-Ordner, wenn die
    Gruppe mit einer Kopie der jetzigen Spielstände anfängt. Bei einem Fehler
    bleibt nichts zurück."""
    instance = im.instances_path() / instance_name
    idata = im.load_instance(instance_name) or {}
    if not idata:
        raise ValueError(instance_name)
    alle = groups(instance)
    hier = resolve_instance_paths(instance, idata)
    gid = uuid.uuid4().hex[:8]
    ziel = instance / DIR / gid
    profiles = ziel / ".profiles"
    try:
        ziel.mkdir(parents=True)
        if copy:
            shutil.copytree(hier.profiles, profiles, symlinks=True)
            if hier.overwrite.is_dir():
                shutil.copytree(hier.overwrite, ziel / ".overwrite", symlinks=True,
                                copy_function=_copy_layer_file)
        else:
            (profiles / "Default").mkdir(parents=True)
            write_global_modlist(profiles, [])
            for n in _FRAMEWORK_FILES:
                if (hier.profiles / n).is_file():
                    shutil.copy2(hier.profiles / n, profiles / n)
        (ziel / ".overwrite").mkdir(exist_ok=True)
        (ziel / ".backups").mkdir()
        if live is not None and live.is_dir():
            shutil.copytree(live, ziel / SAVES_DIR, symlinks=True)
            if _inventory(ziel / SAVES_DIR) != _inventory(live):
                raise OSError(f"copy of {live} is incomplete")
        werte = values_of(idata) if copy else {}
        war_getrennt = mod_owners.separation_enabled(werte)
        profile_mode.apply_mode(werte, mode)
        if copy and war_getrennt != mod_owners.separation_enabled(werte):
            order = read_profile_modlist(profiles / "Default", profiles)
            if war_getrennt:
                mod_owners.forget_known(profiles, order)
            else:
                mod_owners.auto_sort(profiles, order, set())
        auswahl = str(werte.get("selected_profile", "") or "Default")
        werte["selected_profile"] = auswahl if (profiles / auswahl).is_dir() else "Default"
        for key, ordner in zip(PATH_KEYS, (".profiles", ".overwrite", ".backups")):
            werte[key] = f"%INSTANCE_DIR%/{DIR}/{gid}/{ordner}"
        jetzt = datetime.now().isoformat(timespec="seconds")
        offen = find(alle, current(idata))
        if offen is not None:
            offen.values = values_of(idata)
        erste = find(alle, MAIN)
        erste.name = erste.name or main_title
        alle.append(Group(gid, title, jetzt, "", werte))
        _save(instance, alle)
    except BaseException:
        shutil.rmtree(ziel, ignore_errors=True)
        raise
    return gid


def rename(instance: Path, gid: str, title: str) -> None:
    alle = groups(instance)
    g = find(alle, gid)
    if g is None:
        raise ValueError(gid)
    g.name = title
    _save(instance, alle)


def played(instance: Path, idata: dict) -> None:
    """Spiel gestartet: Zeit bei der geladenen Gruppe merken."""
    if not _state_file(instance).exists():
        return
    alle = groups(instance)
    g = find(alle, current(idata))
    if g is not None:
        g.last_played = datetime.now().isoformat(timespec="seconds")
        _save(instance, alle)


def delete(im, instance_name: str, gid: str) -> Path:
    """Gruppe löschen -- nicht die erste, nicht die geladene. Ihr Ordner
    (Profile, Mod-Einstellungen, Spielstände) wandert in die Sicherungen der
    Instanz. Mods, die nur sie kannte, nimmt die geladene Gruppe ausgeschaltet
    auf. Gibt den Ort der Sicherung zurück."""
    instance = im.instances_path() / instance_name
    idata = im.load_instance(instance_name) or {}
    alle = groups(instance)
    g = find(alle, gid)
    if g is None or gid == MAIN or gid == current(idata):
        raise ValueError(gid)
    p = paths(instance, idata, g)
    eigene = known_mods(p.profiles)
    genutzt = users_of(instance, idata, eigene, [x for x in alle if x.id != gid])
    allein = sorted(n for n in eigene if n not in genutzt)
    trenner = [n for n in allein if bare_separator(p.mods / n)]
    # Leere eigene Trenner nicht weitergeben (fingen dort Mods ein)
    adopt_off(resolve_instance_paths(instance, idata).profiles,
              [n for n in allein if n not in trenner and (p.mods / n).is_dir()])
    sicher = "".join(c if c.isalnum() or c in " -_" else "_" for c in g.name).strip()[:60] or gid
    ziel = instance / ".backups" / f"gruppe-{sicher}-{datetime.now():%Y%m%d-%H%M%S}"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    os.rename(instance / DIR / gid, ziel)
    try:
        _save(instance, [x for x in alle if x.id != gid])
    except OSError:
        os.rename(ziel, instance / DIR / gid)
        raise
    for n in trenner:
        shutil.rmtree(p.mods / n, ignore_errors=True)
    return ziel


# ── Wechseln ─────────────────────────────────────────────────────────

def switch(im, instance_name: str, gid: str, live: Path | None) -> None:
    """Gruppe *gid* laden: Spielstände tauschen, dann die .anvil.ini umstellen.
    Vorher muss das Spiel aus sein und nichts mehr im Spielordner liegen.
    *live* None: das Spiel hat keinen bekannten Spielstand-Ordner -- nichts wird
    getauscht. Fehler (OSError, ValueError): die alte Gruppe bleibt geladen."""
    instance = im.instances_path() / instance_name
    idata = im.load_instance(instance_name) or {}
    alle = groups(instance)
    alt, neu = find(alle, current(idata)), find(alle, gid)
    if alt is None or neu is None:
        raise ValueError(gid)
    if alt.id == neu.id:
        return
    if not paths(instance, idata, neu).profiles.is_dir():
        raise FileNotFoundError(paths(instance, idata, neu).profiles)
    if live is None and any(_filled(saves_store(instance, g.id)) for g in (alt, neu)):
        # Ohne Tausch spielte die neue Gruppe mit fremden Ständen, und der
        # nächste Wechsel ordnete sie falsch zu
        raise OSError("saves folder not found")
    recover(im, instance_name, live)
    alt.values = values_of(idata)
    _save(instance, alle)

    def umstellen() -> None:
        im.set_group(instance_name, gid, neu.values, GENERAL_KEYS, PATH_KEYS)

    if live is None:
        umstellen()
        return
    abgeben, holen = saves_store(instance, alt.id), saves_store(instance, neu.id)
    sicherung = instance / ".backups"
    _keep_backup(abgeben, sicherung, alt.id)        # die geladene Gruppe hat sonst kein Lager
    _mark_swap(instance, {"from": alt.id, "to": neu.id})
    try:
        swap_saves(live, abgeben, holen, backup_dir=sicherung, commit=umstellen,
                   names=(alt.id, neu.id))
    except SavesRestoreError:
        raise                   # Merker bleibt: beim nächsten Laden noch einmal versuchen
    except OSError:
        _drop_store(abgeben, lambda: _clear_swap(instance))   # liegt wieder im Spielstand-Ordner
        raise
    _clear_swap(instance)


def _filled(ordner: Path) -> bool:
    return ordner.is_dir() and any(ordner.iterdir())


def _drop_store(lager: Path, fertig) -> None:
    """Ein Lager entfernen, dessen Inhalt wieder im Spielstand-Ordner liegt: erst
    umbenennen, dann *fertig()* (Merker weg), dann löschen. So gilt nach einem
    Abbruch nie ein halb gelöschtes Lager als vollständig."""
    weg = lager.with_name(lager.name + ".weg")
    shutil.rmtree(weg, ignore_errors=True)
    if lager.is_dir():
        lager.rename(weg)
    fertig()
    shutil.rmtree(weg, ignore_errors=True)


def _played_since(live: Path, *lager: Path) -> bool:
    """Liegt in *live* etwas, das in keinem *lager* genauso steht?"""
    for wurzel, _dirs, dateien in os.walk(live):
        for d in dateien:
            p = Path(wurzel) / d
            st = p.lstat()
            rel = p.relative_to(live)
            for ordner in lager:
                try:
                    alt = (ordner / rel).lstat()
                except OSError:
                    continue
                if (alt.st_size, int(alt.st_mtime)) == (st.st_size, int(st.st_mtime)):
                    break
            else:
                return True
    return False


def _clear_swap(instance: Path) -> None:
    try:
        _mark_swap(instance, None)
    except OSError as exc:
        # Getauscht ist schon; der Merker räumt beim nächsten Laden nur das Lager auf
        print(f"profile_groups: {exc}", file=sys.stderr)


def _mark_swap(instance: Path, wert: dict | None) -> None:
    data = _read(instance)
    data.pop("swap", None)
    if wert is not None:
        data["swap"] = wert
    _write(instance, data)


def swap_pending(instance: Path) -> bool:
    try:
        return bool(_read(instance).get("swap"))
    except (OSError, ValueError):
        return False


def recover(im, instance_name: str, live: Path | None) -> Path | None:
    """Ein Tausch wurde mittendrin unterbrochen (Absturz, Strom weg). Danach
    liegen wieder die Spielstände der geladenen Gruppe im Spielstand-Ordner.
    Wurde dort inzwischen gespielt, kommt das vorher in die Sicherungen -- der
    Ordner wird zurückgegeben, damit der Nutzer davon erfährt."""
    instance = im.instances_path() / instance_name
    tausch = _read(instance).get("swap")
    if not isinstance(tausch, dict):
        return None
    gespielt = None
    geladen = current(im.load_instance(instance_name))
    lager = saves_store(instance, geladen)
    if geladen == tausch.get("from"):
        # Vor dem Umstellen: steht das Lager schon, ist es die volle Kopie
        if lager.is_dir():
            if live is None:
                raise OSError(f"saves folder unknown, saves are in {lager}")
            if _played_since(live, lager, saves_store(instance, str(tausch.get("to")))):
                gespielt = instance / ".backups" / (
                    f"saves-unterbrochen-{datetime.now():%Y%m%d-%H%M%S}")
                shutil.copytree(live, gespielt, symlinks=True)
                _sync_tree(gespielt)
            _clear(live)
            _copy_contents(lager, live)
            if _inventory(live) != _inventory(lager):
                raise SavesRestoreError(lager, OSError(f"copy of {lager} is incomplete"))
            _sync_tree(live)
    elif lager.is_dir():
        # Umgestellt war schon, nur das Aufräumen fehlte. Inzwischen kann
        # gespielt worden sein -- das Lager wird nur beiseitegelegt
        _keep_backup(lager, instance / ".backups", geladen)
    shutil.rmtree(lager.with_name(lager.name + ".neu"), ignore_errors=True)
    _drop_store(lager, lambda: _mark_swap(instance, None))
    return gespielt


# ── Spielstände ──────────────────────────────────────────────────────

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


def _sync_tree(ordner: Path) -> None:
    """Alles unter *ordner* wirklich auf die Platte schreiben: danach wird das
    Original gelöscht, und ein Stromausfall darf die Kopie nicht mitnehmen."""
    for wurzel, _dirs, dateien in os.walk(ordner):
        for p in [Path(wurzel) / d for d in dateien] + [Path(wurzel)]:
            if p.is_symlink():
                continue
            fd = os.open(p, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)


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


def _keep_backup(alt: Path, backup_dir: Path | None, name: str = MAIN) -> None:
    """Das vorige Lager nicht wegwerfen: als „letzter Stand“ in die Sicherungen
    der Instanz (ersetzt den vorigen letzten Stand). Leer: einfach weg."""
    if not alt.exists():
        return
    if backup_dir is None or not any(alt.iterdir()):
        shutil.rmtree(alt)
        return
    ziel = backup_dir / (BACKUP_NAME if name == MAIN else f"{BACKUP_NAME}-{name}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    if ziel.exists():
        shutil.rmtree(ziel)
    shutil.move(str(alt), str(ziel))


def swap_saves(live: Path, abgeben: Path, holen: Path, *,
               backup_dir: Path | None = None, commit=None,
               names: tuple[str, str] = (MAIN, MAIN)) -> None:
    """Spielstände tauschen: *live* → *abgeben* (Lager der alten Gruppe),
    *holen* (Lager der neuen Gruppe) → *live*.

    Erst wird kopiert und nachgezählt, dann gelöscht. *commit()* läuft, wenn
    alles im Spielstand-Ordner liegt (stellt auf die neue Gruppe um); scheitert
    etwas davor oder darin, kommt der alte Stand zurück in den Spielstand-Ordner
    und der Fehler (OSError) geht weiter. Das vorige Lager von *abgeben* landet
    in *backup_dir* (letzter Stand)."""
    neu = abgeben.with_name(abgeben.name + ".neu")
    alt = abgeben.with_name(abgeben.name + ".alt")
    shutil.rmtree(neu, ignore_errors=True)
    _keep_backup(alt, backup_dir, names[0])     # Rest eines abgebrochenen Tauschs
    # 1. Spielstände der alten Gruppe einlagern (Kopie, live bleibt unberührt)
    try:
        if live.is_dir():
            shutil.copytree(live, neu, symlinks=True)
        else:
            neu.mkdir(parents=True)
        _sync_tree(neu)
    except OSError:
        shutil.rmtree(neu, ignore_errors=True)    # halbe Kopie nicht liegen lassen
        raise
    if _inventory(neu) != _inventory(live):
        shutil.rmtree(neu, ignore_errors=True)
        raise OSError(f"copy of {live} is incomplete")
    if abgeben.exists():
        abgeben.rename(alt)
    neu.rename(abgeben)
    # 2. Spielstände der neuen Gruppe in den Spielstand-Ordner
    try:
        _clear(live)
        if holen.is_dir():
            _copy_contents(holen, live)
        else:
            live.mkdir(parents=True, exist_ok=True)
        if _inventory(live) != _inventory(holen):
            raise OSError(f"copy of {holen} is incomplete")
        _sync_tree(live)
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
                print(f"profile_groups: {alt} stays: {exc}", file=sys.stderr)
        raise
    try:
        _keep_backup(alt, backup_dir, names[0])
        _keep_backup(holen, backup_dir, names[1])
    except OSError as exc:
        # Getauscht ist schon -- der Rest wird beim nächsten Tausch gesichert
        print(f"profile_groups: cannot keep {alt}: {exc}", file=sys.stderr)
