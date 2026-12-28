"""Persist active/version state for framework mods per instance."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QSettings

from anvil.core.instance_paths import resolve_instance_paths

DISABLED_SUFFIX = ".anvil-disabled"

_BOX_KEY = "_unlock_box_expires_at"
_SHARED = ("version", "installed_at")


def _state_file(instance_path: Path) -> Path:
    ini_path = instance_path / ".anvil.ini"
    data: dict[str, str] = {}
    if ini_path.is_file():
        settings = QSettings(str(ini_path), QSettings.Format.IniFormat)
        settings.beginGroup("Paths")
        data["path_profiles_directory"] = str(
            settings.value("profiles_directory", "%INSTANCE_DIR%/.profiles")
        )
        settings.endGroup()
    return resolve_instance_paths(instance_path, data).profiles / "framework_state.json"


def load(instance_path: Path) -> dict[str, dict]:
    """Return the framework state dict keyed by framework name.

    Each entry: ``{"locked": bool, "active": bool, "version": str}``.
    Missing file -> empty dict.
    """
    return _load_file(_state_file(instance_path))


def _load_file(path: Path) -> dict[str, dict]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError) as exc:
        print(f"framework_state: cannot read {path}: {exc}", file=sys.stderr)
    return {}


def save(instance_path: Path, state: dict[str, dict]) -> None:
    """Write the whole state dict."""
    path = _state_file(instance_path)
    default_profiles = instance_path.absolute() / ".profiles"
    if path.parent != default_profiles and not path.parent.is_dir():
        print(
            f"framework_state: profiles directory unavailable: {path.parent}",
            file=sys.stderr,
        )
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError as exc:
        print(f"framework_state: cannot write {path}: {exc}", file=sys.stderr)


def get(instance_path: Path, fw_name: str) -> dict:
    """Return the state of one framework (defaults filled in)."""
    entry = load(instance_path).get(fw_name, {})
    return {
        "locked": bool(entry.get("locked", False)),
        "active": bool(entry.get("active", True)),
        "version": str(entry.get("version", "")),
    }


def set_entry(instance_path: Path, fw_name: str, **fields) -> None:
    """Update one framework's entry. Only given fields are overwritten."""
    state = load(instance_path)
    entry = state.get(fw_name, {})
    entry.update({k: v for k, v in fields.items() if v is not None})
    state[fw_name] = entry
    save(instance_path, state)
    # Die Dateien gelten für alle Profil-Gruppen, also auch ihre Version
    gemeinsam = {k: fields[k] for k in _SHARED if fields.get(k) is not None}
    if gemeinsam:
        _in_other_groups(instance_path, lambda s: s.setdefault(fw_name, {}).update(gemeinsam))


def remove(instance_path: Path, fw_name: str) -> None:
    """Drop a framework entry (e.g. after uninstall)."""
    state = load(instance_path)
    if fw_name in state:
        del state[fw_name]
        save(instance_path, state)
    _in_other_groups(instance_path, lambda s: s.pop(fw_name, None))


def _in_other_groups(instance_path: Path, change) -> None:
    from anvil.core import profile_groups
    try:
        ordner = profile_groups.other_profile_dirs(instance_path)
        for profiles in ordner:
            datei = profiles / "framework_state.json"
            state = _load_file(datei)
            change(state)
            datei.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"framework_state: other groups: {exc}", file=sys.stderr)


def unlock_all(instance_path: Path) -> bool:
    """Alle Frameworks frei, alte Entsperr-Uhr weg.

    Gesperrt sind Frameworks nur noch, solange das Spiel läuft -- das macht
    das Glas über der Liste. Ältere Stände schrieben ``locked: true`` und
    eine Uhrzeit. Gibt True zurück, wenn sich etwas geändert hat.
    """
    state = load(instance_path)
    changed = state.pop(_BOX_KEY, None) is not None
    for entry in state.values():
        if isinstance(entry, dict) and entry.get("locked"):
            # Auf False, nicht löschen: der Umzug erkennt alte Anvil-Einträge
            # an locked/active/version (framework_migration._von_anvil)
            entry["locked"] = False
            changed = True
    if changed:
        save(instance_path, state)
    return changed


def read_meta_version(archive_path: Path) -> str:
    """Extract ``version`` from a Nexus ``.meta`` file next to an archive.

    Returns empty string if no meta file or no version field.
    """
    import configparser
    meta = archive_path.with_suffix(archive_path.suffix + ".meta")
    if not meta.is_file():
        return ""
    try:
        cp = configparser.ConfigParser(interpolation=None, strict=False)
        cp.read(meta, encoding="utf-8")
        if cp.has_option("General", "version"):
            return cp.get("General", "version").strip()
    except (OSError, configparser.Error):
        pass
    return ""
