"""Fehlt .profiles/modlist.txt, wird sie angelegt -- die alte Profil-Datei zaehlt nicht mehr."""

from __future__ import annotations

from pathlib import Path

from anvil.core.mod_entry import scan_mods_directory
from anvil.core.mod_list_io import (
    ensure_global_modlist,
    read_global_modlist,
    write_active_mods,
    write_global_modlist,
)


def _instanz(tmp_path: Path) -> tuple[Path, Path, Path]:
    instance = tmp_path / "Spiel"
    mods = instance / ".mods"
    profiles = instance / ".profiles"
    for name in ("B Mod", "A Mod", "Waffen_separator"):
        (mods / name).mkdir(parents=True)
    (mods / "lose.txt").write_text("keine Mod")
    (profiles / "Default").mkdir(parents=True)
    return instance, mods, profiles


def test_fehlende_liste_wird_aus_den_mod_ordnern_angelegt(tmp_path: Path) -> None:
    _instance, mods, profiles = _instanz(tmp_path)

    assert ensure_global_modlist(profiles, mods) is True

    assert read_global_modlist(profiles) == ["A Mod", "B Mod", "Waffen_separator"]


def test_vorhandene_liste_bleibt_unberuehrt(tmp_path: Path) -> None:
    _instance, mods, profiles = _instanz(tmp_path)
    write_global_modlist(profiles, ["B Mod"])

    assert ensure_global_modlist(profiles, mods) is False

    assert read_global_modlist(profiles) == ["B Mod"]


def test_aktive_mods_bleiben_erhalten(tmp_path: Path) -> None:
    """In einer leeren Liste galten alle Mods als neu und damit als aktiv."""
    instance, mods, profiles = _instanz(tmp_path)
    write_active_mods(profiles / "Default", {"A Mod"})

    ensure_global_modlist(profiles, mods)
    entries = scan_mods_directory(instance, profiles / "Default")

    aktiv = {e.name for e in entries if e.enabled}
    assert aktiv == {"A Mod"}


def test_alte_profil_liste_wird_nicht_mehr_gelesen(tmp_path: Path) -> None:
    instance, _mods, profiles = _instanz(tmp_path)
    (profiles / "Default" / "modlist.txt").write_text(
        "# Managed by Anvil Organizer\n-A Mod\n+B Mod\n", encoding="utf-8",
    )

    entries = scan_mods_directory(instance, profiles / "Default")

    # Die alte Datei haette "A Mod" abgeschaltet
    assert {e.name for e in entries if e.enabled} == {"A Mod", "B Mod", "Waffen_separator"}
    assert not (profiles / "modlist.txt").exists()
