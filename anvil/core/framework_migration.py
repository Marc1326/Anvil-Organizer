"""Einmaliger Umzug der Frameworks in die eigene Ablage.

Bis 2.0.1 lagen Frameworks auf zwei Arten:
- als Mod-Ordner in ``.mods/`` (stand in jeder ``modlist.txt``), dazu meist
  eine dauerhafte Kopie im Spielordner;
- nur im Spielordner („als Framework installieren“ schrieb direkt dorthin).

Der Umzug bringt beide in ``.frameworks/<Name>/``, nimmt die Einträge aus
allen Listen und räumt die dauerhaften Kopien aus dem Spielordner. Vorher
wird alles gesichert; geht etwas schief, kommt der alte Stand zurück.

Läuft bei jedem Laden der Instanz und zieht nur, was noch umzuziehen ist --
also auch für Frameworks, die erst eine spätere Version kennt.
"""

from __future__ import annotations

import filecmp
import fnmatch
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from anvil.core import framework_state, framework_store
from anvil.core.case_paths import CaseIndex
from anvil.core.deploy_rules import is_metadata_rel, strip_root
from anvil.core.mod_deployer import matches_direct_install
from anvil.core.mod_list_io import read_global_modlist, remove_mod_globally

BACKUP_PREFIX = "frameworks-umzug-"


@dataclass
class MigrationResult:
    moved: list[str] = field(default_factory=list)       # Framework-Namen
    mod_folders: list[str] = field(default_factory=list)  # entfernte .mods-Ordner
    game_files_removed: int = 0
    backup: Path | None = None
    error: str = ""


@dataclass
class _Plan:
    aus_mods: dict[str, list[str]] = field(default_factory=dict)   # fw -> Ordner
    aus_spiel: dict[str, list[str]] = field(default_factory=dict)  # fw -> rel. Pfade
    # Schon in der Ablage, aber alte Mod-Ordner liegen noch: nur wegräumen
    nur_weg: dict[str, list[str]] = field(default_factory=dict)


def _game_matches(game: Path, eintrag: str) -> list[str]:
    """Relative Pfade im Spielordner zu einem ``detect_installed``-Eintrag."""
    namen = CaseIndex(game)
    eintrag = eintrag.replace("\\", "/").strip("/")
    if any(c in eintrag for c in "*?["):
        ordner, _, muster = eintrag.rpartition("/")
        eltern = game / namen.resolve(ordner) if ordner else game
        if not eltern.is_dir():
            return []
        return [p.relative_to(game).as_posix() for p in sorted(eltern.iterdir())
                if fnmatch.fnmatch(p.name.lower(), muster.lower())]
    pfad = game / namen.resolve(eintrag)
    return [pfad.relative_to(game).as_posix()] if pfad.exists() else []


def _von_anvil(eintrag) -> bool:
    """Von Anvil installiert: die Installation schrieb immer locked, active und
    version zusammen (seit 2.0.2 installed_at). Das fruehere Entsperren, das
    Umschalten und die alte Nexus-Abfrage schrieben jeweils nur einzelne Felder."""
    if not isinstance(eintrag, dict):
        return False
    return "installed_at" in eintrag or {"locked", "active", "version"} <= set(eintrag)


def _durch_link(game: Path, rel: str) -> bool:
    """Ein Teil des Pfads ist ein Symlink (z. B. ein verwaister Link auf .mods/)."""
    pfad = game
    for teil in Path(rel).parts:
        pfad = pfad / teil
        if pfad.is_symlink():
            return True
    return False


def _spiel_pfade(game: Path, fw, behaelter: list[str]) -> list[str]:
    """Was im Spielordner sicher zum Framework gehört: Erkennungsdateien und
    die Muster (eigene Ordner, Dateien). Ordner, in die Mods gehören (LML,
    REDmod), bleiben -- ihr Inhalt sind andere Mods."""
    rels: list[str] = []
    # Muster ohne Ordner (nur ein Dateiname, z. B. bei vermuteten Frameworks
    # mit eigenem Ziel) sagen nicht, wo die Datei im Spiel liegt
    for eintrag in [*fw.detect_installed, *(m for m in fw.pattern if "/" in m.strip("/"))]:
        for rel in _game_matches(game, eintrag):
            klein = rel.lower()
            if any(klein == b or klein.startswith(b + "/") for b in behaelter):
                continue
            if rel not in rels and not _durch_link(game, rel):
                rels.append(rel)
    # Was in einem schon genommenen Ordner liegt, nicht doppelt
    return [r for r in rels if not any(r != o and r.startswith(o + "/") for o in rels)]


def plan(instance_path: Path, plugin, mods_dir: Path, game: Path | None) -> _Plan:
    """Was umzuziehen ist. Ändert nichts."""
    p = _Plan()
    if plugin is None:
        return p
    if game is not None and not game.is_dir():
        game = None     # Laufwerk fehlt: der Spielordner bleibt außen vor
    behaelter = [str(getattr(plugin, a, "") or "").replace("\\", "/").strip("/").lower()
                 for a in ("GameLMLPath", "GameRedmodPath")]
    behaelter = [b for b in behaelter if b]
    direct = [m.lower() for m in getattr(plugin, "GameDirectInstallMods", []) or []]
    get_managed = getattr(plugin, "managed_framework_mods", None)
    managed = get_managed() if callable(get_managed) else {}
    zustand = framework_state.load(instance_path)
    for fw in plugin.all_framework_mods():
        # Nur Ordner, die heute schon als Framework ins Spiel kopiert werden --
        # andere Mods mit passenden Dateien bleiben, was sie sind
        ordner = [o for o in managed.get(fw.name.lower(), [])
                  if (mods_dir / o).is_dir() and matches_direct_install(o.lower(), direct)
                  and any(not is_metadata_rel(d.relative_to(mods_dir / o).as_posix())
                          for d in _dateien(mods_dir / o))]
        if framework_store.is_stored(instance_path, fw.name):
            if ordner:
                p.nur_weg[fw.name] = ordner
            continue
        if ordner:
            p.aus_mods[fw.name] = ordner
            continue
        # Nur im Spielordner und von Anvil installiert -- von Hand kopierte
        # Frameworks bleiben, wie sie sind
        if game is None or not _von_anvil(zustand.get(fw.name)):
            continue
        rels = _spiel_pfade(game, fw, behaelter)
        # Nur leere Ordner: nichts zu holen -- sonst stünde es bei jedem
        # Laden wieder im Plan (samt neuer Sicherung)
        if any((game / r).is_file() or ((game / r).is_dir() and _dateien(game / r))
               for r in rels):
            p.aus_spiel[fw.name] = rels
    return p


def _dateien(wurzel: Path) -> list[Path]:
    return sorted(p for p in wurzel.rglob("*") if p.is_file() and not p.is_symlink())


def _sichere(backup: Path, profiles_dir: Path) -> None:
    """Alle Listen und Zustände der Profile -- klein, reine Textdateien."""
    ziel = backup / "profiles"
    for datei in profiles_dir.rglob("*"):
        if not datei.is_file() or datei.suffix.lower() not in {".txt", ".json"}:
            continue
        rel = datei.relative_to(profiles_dir)
        if len(rel.parts) > 2:
            continue
        (ziel / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(datei, ziel / rel)


def _baue_aus_mods(instance_path: Path, mods_dir: Path, ordner: list[str],
                   reihe: list[str], game: Path | None, neu: Path) -> None:
    """Ordner aus .mods/ in *neu* zusammenführen, wie sie im Spiel liegen."""
    # Niedrigste Priorität zuerst -- die stärkere Fassung gewinnt
    # Nicht in der Reihenfolge: rollte bisher gar nicht aus -- ganz unten
    rang = {n: i for i, n in enumerate(reihe)}
    for name in sorted(ordner, key=lambda n: -rang.get(n, len(reihe))):
        quelle = mods_dir / name
        for datei in _dateien(quelle):
            rel = datei.relative_to(quelle)
            if is_metadata_rel(rel.as_posix()):
                continue
            ziel = neu / strip_root(rel)
            ziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(datei, ziel)
    if game is None:
        return
    # Updates landeten bisher im Spielordner, nicht in .mods/: ist die Datei
    # dort neuer und anders, ist sie die aktuelle Fassung
    namen = CaseIndex(game)
    for datei in _dateien(neu):
        rel = datei.relative_to(neu)
        im_spiel = game / namen.resolve(rel)
        try:
            if (im_spiel.is_file() and not im_spiel.is_symlink()
                    and im_spiel.stat().st_mtime > datei.stat().st_mtime + 1
                    and not filecmp.cmp(im_spiel, datei, shallow=False)):
                shutil.copy2(im_spiel, datei)
        except OSError:
            continue


def _baue_aus_spiel(game: Path, rels: list[str], neu: Path) -> None:
    for rel in rels:
        quelle = game / rel
        if quelle.is_symlink():
            continue
        if quelle.is_dir():
            # Links werden nicht verfolgt -- dahinter liegen fremde Dateien
            for datei in _dateien(quelle):
                ziel = neu / rel / datei.relative_to(quelle)
                ziel.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(datei, ziel)
        elif quelle.is_file():
            (neu / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(quelle, neu / rel)


def _raeume_spiel(game: Path, ablage: Path, backup: Path) -> int:
    """Dauerhafte Kopien im Spielordner löschen -- nur, was der Ablage gleicht."""
    namen = CaseIndex(game)
    geloescht = 0
    leer_kandidaten: set[Path] = set()
    for datei in _dateien(ablage):
        rel = datei.relative_to(ablage)
        if is_metadata_rel(rel.as_posix()):
            continue
        echt = namen.resolve(rel)
        im_spiel = game / echt
        if (not im_spiel.is_file() or im_spiel.is_symlink()
                or _durch_link(game, str(echt))):
            continue
        try:
            if not filecmp.cmp(im_spiel, datei, shallow=False):
                continue
            sicher = backup / "game" / im_spiel.relative_to(game)
            sicher.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(im_spiel, sicher)
            im_spiel.unlink()
        except OSError:
            continue
        geloescht += 1
        eltern = im_spiel.parent
        while eltern != game and game in eltern.parents:
            leer_kandidaten.add(eltern)
            eltern = eltern.parent
    # Nur Ordner, die erst durch das Löschen leer wurden
    for ordner in sorted(leer_kandidaten, key=lambda p: len(p.parts), reverse=True):
        try:
            if ordner.is_dir() and not any(ordner.iterdir()):
                ordner.rmdir()
        except OSError:
            pass
    return geloescht


def _zurueck(backup: Path, profiles_dir: Path, game: Path | None,
             gebaut: list[Path], geaendert: bool = True) -> None:
    for ordner in gebaut:
        shutil.rmtree(ordner, ignore_errors=True)
    profile = backup / "profiles"
    if geaendert:
        # Die eigene Liste gab es vorher nicht -- sonst steht sie in der Sicherung
        if not (profile / framework_store.LIST_NAME).is_file():
            (profiles_dir / framework_store.LIST_NAME).unlink(missing_ok=True)
        for datei in _dateien(profile) if profile.is_dir() else []:
            ziel = profiles_dir / datei.relative_to(profile)
            try:
                if ziel.is_file() and filecmp.cmp(datei, ziel, shallow=False):
                    continue
                ziel.parent.mkdir(parents=True, exist_ok=True)
                # Über eine Zwischendatei: ein Abbruch lässt die Liste ganz
                tmp = ziel.with_name(ziel.name + ".anvil_tmp")
                shutil.copy2(datei, tmp)
                os.replace(tmp, ziel)
            except OSError:
                continue
    spiel = backup / "game"
    if game is not None and spiel.is_dir():
        for datei in _dateien(spiel):
            ziel = game / datei.relative_to(spiel)
            ziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(datei, ziel)


def _version_mitnehmen(instance_path: Path, plugin, name: str, mods_dir: Path,
                       ordner: list[str], eintrag) -> None:
    """Die Version stand in der meta.ini des Mod-Ordners -- der verschwindet."""
    from anvil.core.framework_updates import best_version
    from anvil.core.mod_metadata import read_meta_ini
    fw = next((f for f in plugin.all_framework_mods() if f.name == name), None)
    kandidaten = [str(eintrag.get("version", "")) if isinstance(eintrag, dict) else ""]
    for o in ordner:
        try:
            meta = read_meta_ini(mods_dir / o)
        except OSError:
            continue
        mod_id = next((str(v).strip() for k, v in meta.items() if k.lower() == "modid"), "")
        # Ein Paket, das das Framework nur mitbringt, hat eine eigene Nummer
        if mod_id in ("", "0", str(getattr(fw, "nexus_id", ""))):
            kandidaten.append(str(meta.get("version", "")))
    version = best_version(*kandidaten)
    if version and version != kandidaten[0]:
        framework_state.set_entry(instance_path, name, version=version)


def migrate(instance_path: Path, plugin, *, mods_dir: Path, profiles_dir: Path,
            backups_dir: Path, game: Path | None, mod_index=None,
            order: list[str] | None = None, log=print) -> MigrationResult:
    """Frameworks in die Ablage holen. Der Aufrufer stellt sicher, dass das
    Spiel nicht läuft und nichts ausgerollt ist. *order*: Reihenfolge, nach
    der mehrere Mod-Ordner eines Frameworks gemischt werden (die des
    geladenen Profils; ohne sie die von Default)."""
    ergebnis = MigrationResult()
    if game is not None and not game.is_dir():
        game = None
    vorhaben = plan(instance_path, plugin, mods_dir, game)
    if not (vorhaben.aus_mods or vorhaben.aus_spiel or vorhaben.nur_weg):
        return ergebnis

    stempel = time.strftime("%Y%m%d-%H%M%S")
    backup = backups_dir / f"{BACKUP_PREFIX}{stempel}"
    ergebnis.backup = backup
    store = framework_store.store_dir(instance_path)
    gebaut: list[Path] = []
    geaendert = False   # erst ab der ersten Änderung an den Listen zurückspielen
    try:
        backup.mkdir(parents=True, exist_ok=True)
        _sichere(backup, profiles_dir)
        alle_ordner = [o for plan_teil in (vorhaben.aus_mods, vorhaben.nur_weg)
                       for liste in plan_teil.values() for o in liste]
        for ordner in alle_ordner:
            shutil.copytree(mods_dir / ordner, backup / "mods" / ordner,
                            symlinks=True, dirs_exist_ok=True)

        reihe = order if order is not None else read_global_modlist(profiles_dir)
        leer: set[str] = set()
        zustand = framework_state.load(instance_path)
        for name in [*vorhaben.aus_mods, *vorhaben.aus_spiel]:
            ablage = framework_store.folder_for(instance_path, name)
            neu = ablage.with_name(ablage.name + ".anvil_neu")
            shutil.rmtree(neu, ignore_errors=True)
            neu.mkdir(parents=True, exist_ok=True)
            gebaut.append(neu)
            if name in vorhaben.aus_mods:
                _baue_aus_mods(instance_path, mods_dir, vorhaben.aus_mods[name],
                               reihe, game, neu)
            else:
                _baue_aus_spiel(game, vorhaben.aus_spiel[name], neu)
            if not _dateien(neu):
                # Nichts zu holen (z. B. nur ein leerer Ordner): bleibt, wie es ist
                shutil.rmtree(neu, ignore_errors=True)
                gebaut.pop()
                leer.add(name)
                continue
            if ablage.exists():       # leerer Rest ohne Dateien (sonst stünde er nicht im Plan)
                shutil.rmtree(ablage)
            neu.rename(ablage)
            gebaut[-1] = ablage
            eintrag = zustand.get(name)
            an = not isinstance(eintrag, dict) or bool(eintrag.get("active", True))
            geaendert = True
            framework_store.ensure_listed(instance_path, name, enabled=an)
            if name in vorhaben.aus_mods:
                _version_mitnehmen(instance_path, plugin, name, mods_dir,
                                   vorhaben.aus_mods[name], eintrag)
            ergebnis.moved.append(name)

        for ordner in (o for n, liste in [*vorhaben.aus_mods.items(),
                                          *vorhaben.nur_weg.items()]
                       if n not in leer for o in liste):
            geaendert = True
            remove_mod_globally(profiles_dir, ordner)
            ergebnis.mod_folders.append(ordner)
    except Exception as exc:  # noqa: BLE001 -- jeder Fehler: alter Stand zurück
        ergebnis.error = str(exc)
        log(f"[FW-MIGRATION] failed, restoring: {exc}")
        _zurueck(backup, profiles_dir, game, gebaut, geaendert)
        ergebnis.moved.clear()
        ergebnis.mod_folders.clear()
        return ergebnis

    if not ergebnis.moved and not ergebnis.mod_folders:
        shutil.rmtree(backup, ignore_errors=True)   # nichts getan, nichts zu sichern
        ergebnis.backup = None
        return ergebnis

    # Ab hier steht die Ablage; was jetzt noch fehlschlägt, lässt nur Reste liegen
    for ordner in ergebnis.mod_folders:
        shutil.rmtree(mods_dir / ordner, ignore_errors=True)
        if mod_index is not None:
            try:
                mod_index.invalidate(ordner)
            except Exception:  # noqa: BLE001
                pass
    if game is not None:
        for name in ergebnis.moved:
            ergebnis.game_files_removed += _raeume_spiel(
                game, framework_store.folder_for(instance_path, name), backup)
    log(f"[FW-MIGRATION] moved {ergebnis.moved}, removed mod folders "
        f"{ergebnis.mod_folders}, game files {ergebnis.game_files_removed}, "
        f"backup {backup}")
    return ergebnis
