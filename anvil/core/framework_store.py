"""Eigene Ablage und eigene Liste der Frameworks einer Instanz.

Frameworks liegen nicht in ``.mods/`` und stehen in keiner ``modlist.txt``.
Jedes hat einen Ordner unter ``.frameworks/`` -- darin die Dateien so, wie
sie im Spielordner landen. ``frameworks.txt`` (neben ``framework_state.json``)
gilt für alle Profile: ``+Name`` an, ``-Name`` aus, oben = höchste Priorität.
Beim Spielstart kommen die eingeschalteten vor allen Mods ins Spiel.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

from anvil.core.instance_paths import resolve_instance_paths

LIST_NAME = "frameworks.txt"

_HEADER = "# Frameworks — gelten für alle Profile. Oben = höchste Priorität.\n"


def _paths(instance_path: Path):
    from anvil.core.instance_manager import InstanceManager
    data = InstanceManager(instance_path.parent).load_instance(instance_path.name)
    try:
        return resolve_instance_paths(instance_path, data)
    except ValueError as exc:
        # Kaputter Eintrag in .anvil.ini: lieber die Standardorte als ein Absturz
        print(f"framework_store: {exc}", file=sys.stderr)
        return resolve_instance_paths(instance_path, {})


def store_dir(instance_path: Path) -> Path:
    """Ordner, in dem alle Frameworks der Instanz liegen."""
    return _paths(instance_path).frameworks


def list_file(instance_path: Path) -> Path:
    return _paths(instance_path).profiles / LIST_NAME


def safe_name(fw_name: str) -> str:
    """Ordnername für ein Framework -- ohne Zeichen, die kein Ordner verträgt."""
    name = re.sub(r'[/\\:*?"<>|\x00-\x1f]', "_", fw_name).strip(" .")
    return name or "_"


def folder_for(instance_path: Path, fw_name: str) -> Path:
    return store_dir(instance_path) / safe_name(fw_name)


def begin_install(store_root: Path, fw_name: str) -> tuple[Path, Path]:
    """(Ablage, Aufbauordner). Erst daneben aufbauen, dann tauschen: die neue
    Fassung ersetzt die alte ganz, ein Abbruch mittendrin lässt sie stehen."""
    ablage = store_root / safe_name(fw_name)
    neu = ablage.with_name(ablage.name + ".anvil_neu")
    shutil.rmtree(neu, ignore_errors=True)
    neu.mkdir(parents=True, exist_ok=True)
    return ablage, neu


def finish_install(ablage: Path, neu: Path) -> Path:
    alt = ablage.with_name(ablage.name + ".anvil_alt")
    shutil.rmtree(alt, ignore_errors=True)
    if ablage.exists():
        os.replace(ablage, alt)
    os.replace(neu, ablage)
    shutil.rmtree(alt, ignore_errors=True)
    return ablage


def record_install(instance_path: Path, fw_name: str, archive_path: Path | None,
                   stored: bool) -> str:
    """Zustand nach dem Installieren: Version. Gibt die Version zurück."""
    from anvil.core import framework_state
    version = framework_state.read_meta_version(archive_path) if archive_path else ""
    if not version and archive_path is not None:
        # Ohne .meta (im Browser geladen): die Version steht im Nexus-Namen
        from anvil.core.nexus_filename_parser import extract_nexus_version
        version = extract_nexus_version(Path(archive_path).name)
    # Ohne Ablage (BG3) gilt an/aus weiter aus dem Zustand
    framework_state.set_entry(instance_path, fw_name, locked=False, version=version,
                              active=None if stored else True)
    if stored:
        ensure_listed(instance_path, fw_name)
        from anvil.core.profile_groups import framework_off_elsewhere
        framework_off_elsewhere(instance_path, fw_name)
    return version


def empty_dirs(wurzel: Path) -> list[Path]:
    """Leere Unterordner eines Frameworks, relativ zu *wurzel*."""
    return sorted(p.relative_to(wurzel) for p in wurzel.rglob("*")
                  if p.is_dir() and not p.is_symlink() and not any(p.iterdir()))


def is_stored(instance_path: Path, fw_name: str) -> bool:
    """True, wenn das Framework Dateien in der Ablage hat."""
    ordner = folder_for(instance_path, fw_name)
    try:
        return ordner.is_dir() and any(p.is_file() for p in ordner.rglob("*"))
    except OSError:
        return False


def read_list(instance_path: Path) -> list[tuple[str, bool]]:
    """Einträge aus ``frameworks.txt``: (Name, an?), oben zuerst."""
    return _read_file(list_file(instance_path))


def read_list_in(profiles_dir: Path) -> list[tuple[str, bool]]:
    """Wie ``read_list``, für den Profil-Ordner einer nicht geladenen Gruppe."""
    return _read_file(profiles_dir / LIST_NAME)


def _read_file(datei: Path) -> list[tuple[str, bool]]:
    if not datei.is_file():
        return []
    try:
        text = datei.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"framework_store: cannot read {datei}: {exc}", file=sys.stderr)
        return []
    return parse_list(text)


def parse_list(text: str) -> list[tuple[str, bool]]:
    eintraege: list[tuple[str, bool]] = []
    gesehen: set[str] = set()
    for zeile in text.splitlines():
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#"):
            continue
        an = not zeile.startswith("-")
        name = zeile[1:] if zeile[0] in "+-" else zeile
        if name and name not in gesehen:
            gesehen.add(name)
            eintraege.append((name, an))
    return eintraege


def format_list(eintraege: list[tuple[str, bool]]) -> str:
    return _HEADER + "".join(f"{'+' if an else '-'}{name}\n" for name, an in eintraege)


def write_list(instance_path: Path, eintraege: list[tuple[str, bool]]) -> bool:
    datei = list_file(instance_path)
    text = format_list(eintraege)
    try:
        datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_name(datei.name + ".anvil_tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, datei)
    except OSError as exc:
        print(f"framework_store: cannot write {datei}: {exc}", file=sys.stderr)
        return False
    return True


def ensure_listed(instance_path: Path, fw_name: str, enabled: bool = True) -> None:
    """Neues Framework unten anhängen; ein vorhandener Eintrag bleibt, wie er ist."""
    eintraege = read_list(instance_path)
    if any(n == fw_name for n, _ in eintraege):
        return
    eintraege.append((fw_name, enabled))
    write_list(instance_path, eintraege)


def ensure_listed_in(profiles_dir: Path, fw_name: str, enabled: bool) -> None:
    """Wie ``ensure_listed``, für den Profil-Ordner einer nicht geladenen Gruppe."""
    datei = profiles_dir / LIST_NAME
    eintraege = parse_list(datei.read_text(encoding="utf-8")) if datei.is_file() else []
    if any(n == fw_name for n, _ in eintraege):
        return
    tmp = datei.with_name(datei.name + ".anvil_tmp")
    tmp.write_text(format_list([*eintraege, (fw_name, enabled)]), encoding="utf-8")
    os.replace(tmp, datei)


def is_enabled(instance_path: Path, fw_name: str) -> bool:
    for name, an in read_list(instance_path):
        if name == fw_name:
            return an
    # Noch nicht in der Liste: der alte Schalter aus framework_state gilt
    from anvil.core import framework_state
    return bool(framework_state.get(instance_path, fw_name).get("active", True))


def set_enabled(instance_path: Path, fw_name: str, enabled: bool) -> None:
    eintraege = read_list(instance_path)
    for i, (name, _an) in enumerate(eintraege):
        if name == fw_name:
            eintraege[i] = (name, enabled)
            break
    else:
        eintraege.append((fw_name, enabled))
    write_list(instance_path, eintraege)


def forget(instance_path: Path, fw_name: str) -> None:
    """Eintrag aus der Liste nehmen (nach dem Deinstallieren)."""
    eintraege = read_list(instance_path)
    rest = [(n, an) for n, an in eintraege if n != fw_name]
    if rest != eintraege:
        write_list(instance_path, rest)


def deploy_dirs(instance_path: Path, known: list[str]) -> list[tuple[str, Path]]:
    """Eingeschaltete Frameworks mit Dateien in der Ablage, niedrigste Priorität zuerst.

    *known*: alle Framework-Namen des Spiels. Was davon in der Ablage liegt,
    aber (noch) nicht in der Liste steht, kommt mit -- unten angehängt.
    """
    eintraege = read_list(instance_path)
    gelistet = {n for n, _ in eintraege}
    reihe = list(eintraege) + [(n, is_enabled(instance_path, n))
                               for n in known if n not in gelistet]
    bekannt = set(known)
    ergebnis: list[tuple[str, Path]] = []
    for name, an in reihe:
        if not an or name not in bekannt or not is_stored(instance_path, name):
            continue
        ergebnis.append((name, folder_for(instance_path, name)))
    ergebnis.reverse()
    return ergebnis
