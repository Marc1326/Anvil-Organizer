"""Sicherung und Wiederherstellen muessen die Ladereihenfolge mitnehmen.

Die Reihenfolge steht in ``.profiles/modlist.txt`` (fuer alle Profile
gemeinsam), welche Mods an sind in ``.profiles/<Profil>/active_mods.json``.
Gesichert wurde bisher nur die alte ``modlist.txt`` im Profilordner, die
seit dem Umbau auf die gemeinsame Liste niemand mehr liest.
"""

from __future__ import annotations

import json
import zipfile
from types import MethodType, SimpleNamespace
from unittest import mock

import pytest

from tests.kopplung_attrappe import ohne_kopplung

import anvil.mainwindow as mw
import anvil._mainwindow.backup as mw_backup
from anvil.core.instance_paths import resolve_instance_paths
from anvil.core.mod_list_io import (
    read_active_mods, read_global_modlist, write_active_mods,
    write_global_modlist,
)


@pytest.fixture
def instanz(tmp_path):
    inst = tmp_path / "Spiel"
    profiles = inst / ".profiles"
    mods = inst / ".mods"
    for name in ("Mod A", "Mod B", "Mod C"):
        (mods / name).mkdir(parents=True)
        (mods / name / "meta.ini").write_text(f"[General]\nname={name}\n")
    (profiles / "Default").mkdir(parents=True)
    (profiles / "Zweit").mkdir(parents=True)
    write_global_modlist(profiles, ["Mod A", "Mod B", "Mod C"])
    write_active_mods(profiles / "Default", {"Mod A", "Mod C"})
    write_active_mods(profiles / "Zweit", {"Mod B"})
    (inst / "categories.json").write_text("[]")
    # Ueberbleibsel aus alter Zeit, das niemand mehr liest
    (profiles / "Default" / "modlist.txt").write_text("+Mod C\n+Mod B\n")
    return inst


def _fenster(inst, plugin=None, idata=None):
    paths = resolve_instance_paths(inst, {})
    status = mock.Mock()
    fenster = SimpleNamespace(
        _current_instance_path=inst,
        _current_profile_path=paths.profiles / "Default",
        _current_instance_paths=paths,
        _current_plugin=plugin,
        _separation_on=lambda: False,
        _crash_help_backup_restored=lambda: None,
        _game_running=False,
        _game_panel=mock.Mock(**{
            "is_game_running.return_value": False,
            "silent_purge.return_value": None,
            "ini_restored.return_value": True,
        }),
        instance_manager=mock.Mock(**{
            "current_instance.return_value": "Spiel",
            "load_instance.return_value": idata or {},
        }),
        statusBar=lambda: status,
        _status=status,
        _reload_mod_list=mock.Mock(),
        _do_redeploy=mock.Mock(),
        _category_manager=mock.Mock(),
        _property_manager=mock.Mock(),
        _group_manager=mock.Mock(),
        _filter_panel=mock.Mock(),
        _sync_separator_deploy_paths=mock.Mock(),
        _sync_keep_file_name_mods=mock.Mock(),
        _bg3_installer=None,
        keeps_mods_deployed=mock.Mock(return_value=False),
    )
    for name in ("_profile_settings_files", "_purge_left_clean_settings",
                 "_restore_live_settings"):
        setattr(fenster, name, MethodType(getattr(mw.MainWindow, name), fenster))
    return ohne_kopplung(fenster)


def _sichern(fenster):
    with mock.patch.object(mw_backup, "Toast"):
        mw.MainWindow._create_backup(fenster)
    return sorted(fenster._current_instance_paths.backups.glob("backup_*.zip"))[-1]


def _wiederherstellen(fenster, zip_path):
    dialog = mock.Mock()
    dialog.exec.return_value = mw_backup.QDialog.DialogCode.Accepted
    dialog.selected_backup.return_value = zip_path
    with mock.patch("anvil.dialogs.backup_dialog.BackupDialog", return_value=dialog), \
            mock.patch.object(mw_backup, "_center_on_parent"), \
            mock.patch.object(mw_backup, "Toast") as toast:
        mw.MainWindow._restore_backup(fenster)
    return toast


def test_sicherung_enthaelt_reihenfolge_und_aktive_mods(instanz) -> None:
    zip_path = _sichern(_fenster(instanz))
    with zipfile.ZipFile(zip_path) as zf:
        namen = set(zf.namelist())
        assert "profiles/modlist.txt" in namen, namen
        assert "profiles/Default/active_mods.json" in namen, namen
        assert "profiles/Zweit/active_mods.json" in namen, namen
        assert json.loads(zf.read("profiles/Zweit/active_mods.json")) == ["Mod B"]


def test_wiederherstellen_bringt_reihenfolge_und_aktive_mods_zurueck(instanz) -> None:
    fenster = _fenster(instanz)
    zip_path = _sichern(fenster)
    profiles = fenster._current_instance_paths.profiles

    write_global_modlist(profiles, ["Mod C", "Mod A", "Mod B"])
    write_active_mods(profiles / "Default", set())
    write_active_mods(profiles / "Zweit", {"Mod A", "Mod C"})

    _wiederherstellen(fenster, zip_path)

    assert read_global_modlist(profiles) == ["Mod A", "Mod B", "Mod C"]
    assert read_active_mods(profiles / "Default") == {"Mod A", "Mod C"}
    assert read_active_mods(profiles / "Zweit") == {"Mod B"}
    fenster._reload_mod_list.assert_called_once()
    fenster._do_redeploy.assert_called_once()


def test_alte_sicherung_schreibt_keine_alte_profil_liste(instanz) -> None:
    """Alte Sicherungen enthalten nur die tote Profil-Liste. Die darf
    nicht zurueck in den Profilordner -- und der Benutzer erfaehrt,
    dass die Reihenfolge nicht dabei war."""
    fenster = _fenster(instanz)
    profiles = fenster._current_instance_paths.profiles
    (profiles / "Default" / "modlist.txt").unlink()
    alt = fenster._current_instance_paths.backups / "backup_2026_01_01_00_00_00.zip"
    alt.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(alt, "w") as zf:
        zf.writestr("modlist.txt", "+Mod C\n")
        zf.writestr("categories.json", "[]")

    toast = _wiederherstellen(fenster, alt)

    assert not (profiles / "Default" / "modlist.txt").exists()
    assert read_global_modlist(profiles) == ["Mod A", "Mod B", "Mod C"]
    text = toast.call_args.args[1]
    assert text == mw.tr("toast.backup_restored_no_order", name=alt.name)


def test_profil_das_es_nicht_mehr_gibt_wird_uebersprungen(instanz) -> None:
    fenster = _fenster(instanz)
    zip_path = _sichern(fenster)
    profiles = fenster._current_instance_paths.profiles
    import shutil
    shutil.rmtree(profiles / "Zweit")

    _wiederherstellen(fenster, zip_path)

    assert not (profiles / "Zweit").exists()


def test_manipulierte_sicherung_schreibt_nicht_ausserhalb(instanz, tmp_path) -> None:
    from anvil.core.backup_io import restore_backup_zip
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    boese = tmp_path / "boese.zip"
    with zipfile.ZipFile(boese, "w") as zf:
        zf.writestr("profiles/../active_mods.json", "[]")
        zf.writestr("mods/../meta.ini", "x")
    restore_backup_zip(boese, instanz, paths.profiles, paths.mods)
    assert not (instanz / "active_mods.json").exists()
    assert not (instanz / "meta.ini").exists()



def test_spaeter_installierte_mods_behalten_platz_und_zustand(instanz) -> None:
    """Mod D kam nach der Sicherung: in Default an, in Zweit aus."""
    fenster = _fenster(instanz)
    zip_path = _sichern(fenster)
    paths = fenster._current_instance_paths
    profiles = paths.profiles
    (paths.mods / "Mod D").mkdir()
    write_global_modlist(profiles, ["Mod C", "Mod A", "Mod D", "Mod B"])
    write_active_mods(profiles / "Default", {"Mod D"})
    write_active_mods(profiles / "Zweit", {"Mod A"})

    _wiederherstellen(fenster, zip_path)

    # Gesicherte Reihenfolge, Mod D bleibt hinter seinem Vorgaenger Mod A
    assert read_global_modlist(profiles) == ["Mod A", "Mod D", "Mod B", "Mod C"]
    assert read_active_mods(profiles / "Default") == {"Mod A", "Mod C", "Mod D"}
    assert read_active_mods(profiles / "Zweit") == {"Mod B"}


def test_kategorien_und_zielpfade_werden_neu_geladen(instanz) -> None:
    fenster = _fenster(instanz)
    zip_path = _sichern(fenster)
    _wiederherstellen(fenster, zip_path)
    fenster._category_manager.load.assert_called_once_with(instanz)
    fenster._filter_panel.set_categories.assert_called_once()
    fenster._sync_separator_deploy_paths.assert_called_once()
    fenster._sync_keep_file_name_mods.assert_called_once()


def test_kaputte_sicherung_aendert_nichts(instanz, tmp_path) -> None:
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    zip_path = _sichern(fenster)
    write_global_modlist(paths.profiles, ["Mod C", "Mod B", "Mod A"])
    # Die Daten des letzten Eintrags beschaedigen: alles davor waere lesbar
    kaputt = paths.backups / "backup_2099_01_01_00_00_00.zip"
    kaputt.write_bytes(zip_path.read_bytes())
    with zipfile.ZipFile(kaputt) as zf:
        letzter = zf.infolist()[-1]
    roh = bytearray(kaputt.read_bytes())
    start = (letzter.header_offset + 30 + len(letzter.filename.encode())
             + len(letzter.extra))
    for i in range(start, start + max(1, letzter.compress_size)):
        roh[i] ^= 0xFF
    kaputt.write_bytes(bytes(roh))

    toast = _wiederherstellen(fenster, kaputt)

    assert read_global_modlist(paths.profiles) == ["Mod C", "Mod B", "Mod A"]
    fenster._reload_mod_list.assert_not_called()
    assert toast.call_args.args[1].startswith(
        mw.tr("toast.backup_restore_failed", name=kaputt.name, error="")[:20])


def test_neue_instanz_ohne_reihenfolge_ist_keine_alte_sicherung(instanz) -> None:
    fenster = _fenster(instanz)
    (fenster._current_instance_paths.profiles / "modlist.txt").unlink()
    zip_path = _sichern(fenster)
    toast = _wiederherstellen(fenster, zip_path)
    assert toast.call_args.args[1] == mw.tr("toast.backup_restored", name=zip_path.name)


def test_verlinkter_profilordner_wird_nicht_beschrieben(instanz, tmp_path) -> None:
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    zip_path = _sichern(fenster)
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    import shutil
    shutil.rmtree(paths.profiles / "Zweit")
    (paths.profiles / "Zweit").symlink_to(fremd, target_is_directory=True)

    _wiederherstellen(fenster, zip_path)

    assert not (fremd / "active_mods.json").exists()


def test_geloeschte_und_umbenannte_mods_kommen_nicht_zurueck(instanz) -> None:
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    zip_path = _sichern(fenster)
    import shutil
    shutil.rmtree(paths.mods / "Mod B")                     # geloescht
    (paths.mods / "Mod A").rename(paths.mods / "Mod A2")     # umbenannt
    write_global_modlist(paths.profiles, ["Mod A2", "Mod C"])
    write_active_mods(paths.profiles / "Default", {"Mod A2"})

    _wiederherstellen(fenster, zip_path)

    assert read_global_modlist(paths.profiles) == ["Mod A2", "Mod C"]
    assert read_active_mods(paths.profiles / "Default") == {"Mod A2", "Mod C"}
    assert read_active_mods(paths.profiles / "Zweit") == set()


def test_schreibfehler_laedt_trotzdem_neu_und_sagt_es(instanz) -> None:
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    zip_path = _sichern(fenster)
    gesperrt = paths.mods / "Mod C" / "meta.ini"
    gesperrt.chmod(0o444)
    try:
        toast = _wiederherstellen(fenster, zip_path)
    finally:
        gesperrt.chmod(0o644)
    fenster._reload_mod_list.assert_called_once()
    assert toast.call_args.args[1].startswith(
        mw.tr("toast.backup_restore_partial", name=zip_path.name, error="")[:20])


def test_kategorie_filter_wird_zurueckgesetzt(instanz) -> None:
    fenster = _fenster(instanz)
    _wiederherstellen(fenster, _sichern(fenster))
    fenster._filter_panel.reset_all.assert_called_once()


def test_kaputte_kategorien_aendern_nichts(instanz, tmp_path) -> None:
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    boese = paths.backups / "backup_2099_02_02_00_00_00.zip"
    paths.backups.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(boese, "w") as zf:
        zf.writestr("anvil-backup.json", '{"version": 2}')
        zf.writestr("profiles/modlist.txt", "+Mod C\n+Mod B\n+Mod A\n")
        zf.writestr("categories.json", "{kaputt")
    toast = _wiederherstellen(fenster, boese)
    assert read_global_modlist(paths.profiles) == ["Mod A", "Mod B", "Mod C"]
    fenster._reload_mod_list.assert_not_called()
    assert toast.call_args.args[1].startswith(
        mw.tr("toast.backup_restore_failed", name=boese.name, error="")[:20])


def test_schreibgeschuetzte_reihenfolge_wird_gemeldet(instanz) -> None:
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    zip_path = _sichern(fenster)
    write_global_modlist(paths.profiles, ["Mod C", "Mod B", "Mod A"])
    # Geschrieben wird ueber eine Zwischendatei -- gesperrt sein muss der Ordner
    gesperrt = paths.profiles
    gesperrt.chmod(0o555)
    try:
        toast = _wiederherstellen(fenster, zip_path)
    finally:
        gesperrt.chmod(0o755)
    assert toast.call_args.args[1].startswith(
        mw.tr("toast.backup_restore_partial", name=zip_path.name, error="")[:20])


def test_kaputte_aktuelle_aktivliste_aendert_nichts(instanz) -> None:
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    zip_path = _sichern(fenster)
    write_global_modlist(paths.profiles, ["Mod C", "Mod B", "Mod A"])
    (paths.profiles / "Zweit" / "active_mods.json").write_bytes(b"\xff\xfe\x00kaputt")
    toast = _wiederherstellen(fenster, zip_path)
    assert read_global_modlist(paths.profiles) == ["Mod C", "Mod B", "Mod A"]
    assert toast.call_args.args[1].startswith(
        mw.tr("toast.backup_restore_failed", name=zip_path.name, error="")[:20])


def test_sicherung_ohne_reihenfolge_behaelt_spaeter_aktivierte_mods(instanz) -> None:
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    (paths.profiles / "modlist.txt").unlink()
    zip_path = _sichern(fenster)
    write_global_modlist(paths.profiles, ["Mod A", "Mod B", "Mod C"])
    write_active_mods(paths.profiles / "Zweit", {"Mod B", "Mod C"})
    _wiederherstellen(fenster, zip_path)
    assert read_active_mods(paths.profiles / "Zweit") == {"Mod B", "Mod C"}


def test_schreibgeschuetzte_aktivliste_wird_gemeldet(instanz) -> None:
    fenster = _fenster(instanz)
    paths = fenster._current_instance_paths
    zip_path = _sichern(fenster)
    write_active_mods(paths.profiles / "Zweit", {"Mod A"})
    gesperrt = paths.profiles / "Zweit" / "active_mods.json"
    gesperrt.chmod(0o444)
    try:
        toast = _wiederherstellen(fenster, zip_path)
    finally:
        gesperrt.chmod(0o644)
    assert toast.call_args.args[1].startswith(
        mw.tr("toast.backup_restore_partial", name=zip_path.name, error="")[:20])
