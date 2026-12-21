"""Was die Sicherung ausser Reihenfolge und Aktivliste noch mitnimmt:
Plugin-Liste, Gruppen und Spiel-Einstellungen pro Profil, den
Framework-Zustand, eigene Eigenschaften und die FOMOD-Auswahl jeder Mod.

Die Spiel-Einstellungen liegen ausserhalb von Anvil -- die echten Dateien
werden nur fuer das Profil geschrieben, dem sie gehoeren, und nie, wenn
das Spiel laeuft oder "Lokale INIs" aus ist.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from types import SimpleNamespace
from unittest import mock

import pytest

import anvil.mainwindow as mw
import anvil._mainwindow.backup as mw_backup
from anvil.core.backup_io import RestoreError, restore_backup_zip
from anvil.core.profile_settings import OWNER_MARKER
from tests.test_sicherung import _fenster, _sichern, instanz  # noqa: F401

_INIS = ("Skyrim.ini", "SkyrimPrefs.ini")


def _fw(name):
    return SimpleNamespace(name=name)


@pytest.fixture
def spiel(instanz, tmp_path):
    """Instanz mit allen neuen Dateien und echten INIs ausserhalb."""
    profiles = instanz / ".profiles"
    for name in ("Default", "Zweit"):
        prof = profiles / name
        (prof / "plugins.txt").write_text(f"*{name}.esp\n")
        (prof / "groups.json").write_text(json.dumps({"version": 1, "groups": {name: {}}}))
        store = prof / "game_settings"
        store.mkdir()
        for ini in _INIS:
            (store / ini).write_text(f"[{name}]\nwert=alt\n")
    (profiles / "framework_state.json").write_text(json.dumps({
        "SKSE": {"locked": True, "active": False, "version": "2.0"},
        "Weg": {"locked": True, "active": False, "version": "1.0"},
    }))
    (instanz / "properties.json").write_text('[{"id": 1, "name": "Gut"}]')
    (instanz / ".mods" / "Mod A" / "fomod_choices.json").write_text('{"steps": [1]}')

    live_dir = tmp_path / "MyGames"
    live_dir.mkdir()
    live = [live_dir / ini for ini in _INIS]
    for datei in live:
        datei.write_text("[Default]\nwert=alt\n")
    (live_dir / OWNER_MARKER).write_text(str((profiles / "Default").resolve()))
    return SimpleNamespace(
        inst=instanz, profiles=profiles, mods=instanz / ".mods", live=live,
        marker=live_dir / OWNER_MARKER,
        plugin=SimpleNamespace(
            profileSettingsFiles=lambda: live,
            get_installed_frameworks=lambda: [(_fw("SKSE"), True), (_fw("Weg"), False)],
        ),
    )


def _wiederherstellen(fenster, zip_path):
    dialog = mock.Mock()
    dialog.exec.return_value = mw_backup.QDialog.DialogCode.Accepted
    dialog.selected_backup.return_value = zip_path
    with mock.patch("anvil.dialogs.backup_dialog.BackupDialog", return_value=dialog), \
            mock.patch.object(mw_backup, "_center_on_parent"), \
            mock.patch.object(mw_backup, "QMessageBox") as box, \
            mock.patch.object(mw_backup, "Toast") as toast:
        mw.MainWindow._restore_backup(fenster)
    return SimpleNamespace(toast=toast, box=box)


def _alles_aendern(s):
    for name in ("Default", "Zweit"):
        prof = s.profiles / name
        (prof / "plugins.txt").write_text(f"{name}.esp\n")
        (prof / "groups.json").write_text('{"version": 1, "groups": {}}')
        for ini in _INIS:
            (prof / "game_settings" / ini).write_text("[neu]\n")
    (s.profiles / "framework_state.json").write_text(json.dumps({
        "SKSE": {"locked": False, "active": True, "version": "2.2"},
        "_unlock_box_expires_at": "2099-01-01T00:00:00+00:00",
    }))
    (s.inst / "properties.json").write_text("[]")
    (s.mods / "Mod A" / "fomod_choices.json").write_text('{"steps": [2]}')
    for datei in s.live:
        datei.write_text("[live neu]\n")


# ── Sichern ──────────────────────────────────────────────────────────

def test_sicherung_enthaelt_die_neuen_dateien(spiel) -> None:
    zip_path = _sichern(_fenster(spiel.inst, spiel.plugin))
    with zipfile.ZipFile(zip_path) as zf:
        namen = set(zf.namelist())
    for name in ("Default", "Zweit"):
        assert f"profiles/{name}/plugins.txt" in namen
        assert f"profiles/{name}/groups.json" in namen
        for ini in _INIS:
            assert f"profiles/{name}/game_settings/{ini}" in namen
    assert "profiles/framework_state.json" in namen
    assert "properties.json" in namen
    assert "mods/Mod A/fomod_choices.json" in namen


# ── Zurueckspielen ───────────────────────────────────────────────────

def test_neue_dateien_kommen_zurueck(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)

    _wiederherstellen(fenster, zip_path)

    zweit = spiel.profiles / "Zweit"
    assert (zweit / "plugins.txt").read_text() == "*Zweit.esp\n"
    assert json.loads((zweit / "groups.json").read_text())["groups"] == {"Zweit": {}}
    assert (zweit / "game_settings" / "Skyrim.ini").read_text() == "[Zweit]\nwert=alt\n"
    assert (spiel.inst / "properties.json").read_text() == '[{"id": 1, "name": "Gut"}]'
    assert (spiel.mods / "Mod A" / "fomod_choices.json").read_text() == '{"steps": [1]}'
    # Gruppen und Eigenschaften stehen auch im Speicher, sonst schriebe
    # der naechste Klick den alten Stand zurueck
    fenster._group_manager.load.assert_called_with(fenster._current_profile_path)
    fenster._property_manager.load.assert_called_with(spiel.inst)
    fenster._filter_panel.set_properties.assert_called_once()
    fenster._game_panel.set_instance_path.assert_called_once()


def test_ini_die_beim_sichern_fehlte_bleibt_in_kopie_und_spiel(spiel) -> None:
    """Spiel-INIs werden nie geloescht -- und was nicht in der Sicherung
    steht, bleibt auch im Spiel, wie es ist."""
    fenster = _fenster(spiel.inst, spiel.plugin)
    (spiel.profiles / "Default" / "game_settings" / "SkyrimPrefs.ini").unlink()
    zip_path = _sichern(fenster)
    kopie = spiel.profiles / "Default" / "game_settings" / "SkyrimPrefs.ini"
    kopie.write_text("[alte kopie]\n")
    for datei in spiel.live:
        datei.write_text("[live neu]\n")
    fremd = spiel.profiles / "Zweit" / "game_settings" / "SkyrimCustom.ini"
    fremd.write_text("[spaeter]\n")

    _wiederherstellen(fenster, zip_path)

    assert spiel.live[0].read_text() == "[Default]\nwert=alt\n"
    assert spiel.live[1].read_text() == "[live neu]\n"
    assert kopie.read_text() == "[alte kopie]\n"
    assert fremd.read_text() == "[spaeter]\n"


def test_framework_zustand_nur_fuer_vorhandene_frameworks(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)

    _wiederherstellen(fenster, zip_path)

    zustand = json.loads((spiel.profiles / "framework_state.json").read_text())
    # An/Aus kommt zurueck, Version und Sperre bleiben, wie sie jetzt sind
    assert zustand["SKSE"] == {"locked": False, "active": False, "version": "2.2"}
    assert "Weg" not in zustand
    assert zustand["_unlock_box_expires_at"] == "2099-01-01T00:00:00+00:00"


@pytest.mark.parametrize("jetzt", ["{kaputt", "[]"])
def test_kaputter_jetziger_framework_zustand_gilt_als_leer(spiel, jetzt) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    (spiel.profiles / "framework_state.json").write_text(jetzt)
    ergebnis = _wiederherstellen(fenster, zip_path)
    zustand = json.loads((spiel.profiles / "framework_state.json").read_text())
    assert zustand == {"SKSE": {"locked": False, "active": False}}
    assert ergebnis.toast.call_args.args[1] == mw.tr(
        "toast.backup_restored", name=zip_path.name)


def test_framework_ohne_jetzigen_eintrag_ist_frei(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    (spiel.profiles / "framework_state.json").write_text("{}")
    _wiederherstellen(fenster, zip_path)
    zustand = json.loads((spiel.profiles / "framework_state.json").read_text())
    assert zustand == {"SKSE": {"locked": False, "active": False}}


def test_profil_das_es_nicht_mehr_gibt_kommt_nicht_zurueck(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    shutil.rmtree(spiel.profiles / "Zweit")
    _wiederherstellen(fenster, zip_path)
    assert not (spiel.profiles / "Zweit").exists()


def test_verlinktes_profil_wird_nicht_beschrieben(spiel, tmp_path) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    shutil.rmtree(spiel.profiles / "Zweit")
    (spiel.profiles / "Zweit").symlink_to(fremd, target_is_directory=True)
    _wiederherstellen(fenster, zip_path)
    assert list(fremd.iterdir()) == []


def test_verlinkter_einstellungsordner_wird_nicht_beschrieben(spiel, tmp_path) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    fremd = tmp_path / "fremd_settings"
    fremd.mkdir()
    store = spiel.profiles / "Zweit" / "game_settings"
    shutil.rmtree(store)
    store.symlink_to(fremd, target_is_directory=True)
    _wiederherstellen(fenster, zip_path)
    assert list(fremd.iterdir()) == []


def test_verlinkte_oder_geloeschte_mod_bekommt_keine_auswahl(spiel, tmp_path) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    fremd = tmp_path / "fremd_mod"
    fremd.mkdir()
    shutil.rmtree(spiel.mods / "Mod A")
    (spiel.mods / "Mod A").symlink_to(fremd, target_is_directory=True)
    _wiederherstellen(fenster, zip_path)
    assert not (fremd / "fomod_choices.json").exists()


def test_alte_sicherung_ohne_neue_dateien_laesst_sie_stehen(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    paths = fenster._current_instance_paths
    paths.backups.mkdir(parents=True, exist_ok=True)
    alt = paths.backups / "backup_2026_01_01_00_00_00.zip"
    with zipfile.ZipFile(alt, "w") as zf:
        zf.writestr("anvil-backup.json", '{"version": 2}')
        zf.writestr("profiles/modlist.txt", "+Mod A\n+Mod B\n+Mod C\n")
        zf.writestr("profiles/Zweit/active_mods.json", '["Mod B"]')
        zf.writestr("categories.json", "[]")
    _alles_aendern(spiel)
    vorher = {p: p.read_bytes() for p in spiel.inst.rglob("*") if p.is_file()}
    vorher.update({p: p.read_bytes() for p in spiel.live})

    _wiederherstellen(fenster, alt)

    for pfad in ("plugins.txt", "groups.json", "game_settings/Skyrim.ini"):
        datei = spiel.profiles / "Zweit" / pfad
        assert datei.read_bytes() == vorher[datei], pfad
    for datei in (spiel.profiles / "framework_state.json",
                  spiel.inst / "properties.json",
                  spiel.mods / "Mod A" / "fomod_choices.json", *spiel.live):
        assert datei.read_bytes() == vorher[datei], datei
    fenster._game_panel.silent_purge.assert_not_called()


def test_kaputte_gruppen_aendern_nichts(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    paths = fenster._current_instance_paths
    paths.backups.mkdir(parents=True, exist_ok=True)
    boese = paths.backups / "backup_2099_03_03_00_00_00.zip"
    with zipfile.ZipFile(boese, "w") as zf:
        zf.writestr("anvil-backup.json", '{"version": 2}')
        zf.writestr("profiles/Zweit/plugins.txt", "*Boese.esp\n")
        zf.writestr("profiles/Zweit/groups.json", "{kaputt")
    _wiederherstellen(fenster, boese)
    assert (spiel.profiles / "Zweit" / "plugins.txt").read_text() == "*Zweit.esp\n"


@pytest.mark.parametrize("name, inhalt", [
    ("profiles/framework_state.json", "[]"),
    ("properties.json", "{kaputt"),
    ("properties.json", "{}"),
    ("categories.json", "{}"),
    ("profiles/Zweit/groups.json", "[]"),
    ("profiles/Zweit/active_mods.json", "{}"),
    ("mods/Mod A/fomod_choices.json", "{kaputt"),
    ("mods/Mod A/fomod_choices.json", "[]"),
])
def test_kaputte_json_aendert_nichts(spiel, tmp_path, name, inhalt) -> None:
    boese = tmp_path / "boese.zip"
    with zipfile.ZipFile(boese, "w") as zf:
        zf.writestr("profiles/Zweit/plugins.txt", "*Boese.esp\n")
        zf.writestr(name, inhalt)
    with pytest.raises(RestoreError) as info:
        restore_backup_zip(boese, spiel.inst, spiel.profiles, spiel.mods,
                           frameworks={"SKSE"})
    assert not info.value.teilweise
    assert (spiel.profiles / "Zweit" / "plugins.txt").read_text() == "*Zweit.esp\n"


def test_manipulierte_namen_schreiben_nicht_ausserhalb(spiel, tmp_path) -> None:
    boese = tmp_path / "boese.zip"
    with zipfile.ZipFile(boese, "w") as zf:
        zf.writestr("profiles/Zweit/game_settings/../plugins.txt", "x")
        zf.writestr("profiles/../game_settings/Skyrim.ini", "x")
        zf.writestr("profiles/Zweit/game_settings/..", "x")
        zf.writestr("mods/../fomod_choices.json", "{}")
        zf.writestr("profiles/../plugins.txt", "x")
    restore_backup_zip(boese, spiel.inst, spiel.profiles, spiel.mods)
    assert (spiel.profiles / "Zweit" / "plugins.txt").read_text() == "*Zweit.esp\n"
    assert not (spiel.profiles / "game_settings").exists()
    assert not (spiel.inst / "fomod_choices.json").exists()
    assert not (spiel.profiles / "plugins.txt").exists()


# ── Echte Spiel-Einstellungen ────────────────────────────────────────

def test_fremdes_profil_nur_kopie(spiel) -> None:
    """Die echten INIs gehoeren Default -- Zweit bekommt nur seine Kopie."""
    fenster = _fenster(spiel.inst, spiel.plugin)
    shutil.rmtree(spiel.profiles / "Default" / "game_settings")
    zip_path = _sichern(fenster)
    for datei in spiel.live:
        datei.write_text("[live neu]\n")
    (spiel.profiles / "Zweit" / "game_settings" / "Skyrim.ini").write_text("[neu]\n")

    _wiederherstellen(fenster, zip_path)

    assert (spiel.profiles / "Zweit" / "game_settings" / "Skyrim.ini").read_text() \
        == "[Zweit]\nwert=alt\n"
    for datei in spiel.live:
        assert datei.read_text() == "[live neu]\n"
    fenster._game_panel.silent_purge.assert_not_called()


def test_besitzer_profil_schreibt_echte_dateien(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)

    ergebnis = _wiederherstellen(fenster, zip_path)

    for datei in spiel.live:
        assert datei.read_text() == "[Default]\nwert=alt\n"
    assert (spiel.profiles / "Default" / "game_settings" / "Skyrim.ini").read_text() \
        == "[Default]\nwert=alt\n"
    # Wie beim Profilwechsel: erst aufraeumen, dann schreiben
    fenster._game_panel.silent_purge.assert_called_once()
    ergebnis.box.information.assert_not_called()


def test_ohne_besitzer_vermerk_gehoeren_sie_dem_aktuellen_profil(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)
    spiel.marker.unlink()
    _wiederherstellen(fenster, zip_path)
    for datei in spiel.live:
        assert datei.read_text() == "[Default]\nwert=alt\n"


def test_besitzer_profil_spiel_laeuft(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)
    fenster._game_panel.is_game_running.return_value = True

    ergebnis = _wiederherstellen(fenster, zip_path)

    for datei in spiel.live:
        assert datei.read_text() == "[live neu]\n"
    assert (spiel.profiles / "Default" / "game_settings" / "Skyrim.ini").read_text() \
        == "[Default]\nwert=alt\n"
    fenster._game_panel.silent_purge.assert_not_called()
    ergebnis.box.information.assert_called_once()
    assert ergebnis.box.information.call_args.args[2] == mw.tr(
        "dialog.backup_settings_game_running")


def test_lokale_inis_aus_echte_dateien_bleiben(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin, idata={"local_inis": "false"})
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)

    ergebnis = _wiederherstellen(fenster, zip_path)

    for datei in spiel.live:
        assert datei.read_text() == "[live neu]\n"
    assert (spiel.profiles / "Default" / "game_settings" / "Skyrim.ini").read_text() \
        == "[Default]\nwert=alt\n"
    fenster._game_panel.silent_purge.assert_not_called()
    ergebnis.box.information.assert_not_called()


def _nicht_geschrieben(ergebnis):
    ergebnis.box.information.assert_called_once()
    assert ergebnis.box.information.call_args.args[2] == mw.tr(
        "dialog.backup_settings_not_written")
    # Keine Erfolgsmeldung "wiederhergestellt"
    ergebnis.toast.assert_not_called()


def test_unsauberes_aufraeumen_laesst_echte_dateien_stehen(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)
    fenster._game_panel.silent_purge.return_value = SimpleNamespace(success=False)

    ergebnis = _wiederherstellen(fenster, zip_path)

    for datei in spiel.live:
        assert datei.read_text() == "[live neu]\n"
    _nicht_geschrieben(ergebnis)


def test_schreibfehler_im_spiel_wird_gemeldet(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)
    ordner = spiel.live[0].parent
    ordner.chmod(0o555)
    try:
        ergebnis = _wiederherstellen(fenster, zip_path)
    finally:
        ordner.chmod(0o755)
    for datei in spiel.live:
        assert datei.read_text() == "[live neu]\n"
    _nicht_geschrieben(ergebnis)


def test_besitzer_niemand_laesst_echte_dateien_stehen(spiel) -> None:
    """Marker "-": die echten Dateien gehoeren gerade keinem Profil."""
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)
    spiel.marker.write_text("-")
    ergebnis = _wiederherstellen(fenster, zip_path)
    for datei in spiel.live:
        assert datei.read_text() == "[live neu]\n"
    assert (spiel.profiles / "Default" / "game_settings" / "Skyrim.ini").read_text() \
        == "[Default]\nwert=alt\n"
    fenster._game_panel.silent_purge.assert_not_called()
    ergebnis.box.information.assert_not_called()


def test_bg3_mit_dauerhaft_ausgerollten_mods_rollt_neu_aus(spiel) -> None:
    """_do_redeploy rollt bei BG3 nie aus -- nach dem Aufraeumen fuer die
    INIs muessen die Mods wie beim Profilwechsel zurueck ins Spiel."""
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)
    fenster._bg3_installer = object()
    fenster.keeps_mods_deployed.return_value = True
    _wiederherstellen(fenster, zip_path)
    fenster._game_panel.silent_purge.assert_called_once()
    fenster._game_panel.silent_deploy.assert_called_once()


@pytest.mark.parametrize("bg3, dauerhaft, besitzer", [
    (False, True, True),     # das macht _do_redeploy
    (True, False, True),     # nichts war ausgerollt
    (True, True, False),     # nicht aufgeraeumt
])
def test_kein_zusaetzliches_ausrollen(spiel, bg3, dauerhaft, besitzer) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    if not besitzer:
        spiel.marker.write_text("-")
    zip_path = _sichern(fenster)
    fenster._bg3_installer = object() if bg3 else None
    fenster.keeps_mods_deployed.return_value = dauerhaft
    _wiederherstellen(fenster, zip_path)
    fenster._game_panel.silent_deploy.assert_not_called()


# ── plugins.txt zusammenfuehren ──────────────────────────────────────

def test_spaetere_plugins_behalten_platz_und_zustand(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    datei = spiel.profiles / "Zweit" / "plugins.txt"
    datei.write_bytes(b"*A.esp\r\nB.esp\r\n*C.esp\r\n")
    zip_path = _sichern(fenster)
    # Neu.esp kam spaeter dazu, steht hinter A und ist aus
    datei.write_bytes(b"*C.esp\r\n*A.esp\r\nNeu.esp\r\n*B.esp\r\n")
    _wiederherstellen(fenster, zip_path)
    assert datei.read_bytes() == b"*A.esp\r\nNeu.esp\r\nB.esp\r\n*C.esp\r\n"


def test_plugin_liste_behaelt_ihr_format(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    datei = spiel.profiles / "Zweit" / "plugins.txt"
    gesichert = "\ufeff# Kopf\n*Ä.esp\nb.ESP\n".encode("utf-8")
    datei.write_bytes(gesichert)
    zip_path = _sichern(fenster)
    datei.write_bytes(b"B.esp\n*\xc3\x84.esp\n")
    _wiederherstellen(fenster, zip_path)
    assert datei.read_bytes() == gesichert
    datei.write_bytes(b"*\xc3\x84.esp\nNeu.esm\n")
    _wiederherstellen(fenster, zip_path)
    assert datei.read_bytes() == "\ufeff# Kopf\n*Ä.esp\nNeu.esm\nb.ESP\n".encode("utf-8")


def test_plugin_ohne_vorgaenger_kommt_vor_den_ersten_eintrag(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    datei = spiel.profiles / "Zweit" / "plugins.txt"
    datei.write_bytes(b"# Kopf\n*A.esp\n")
    zip_path = _sichern(fenster)
    datei.write_bytes(b"*Neu.esp\n*A.esp\n")
    _wiederherstellen(fenster, zip_path)
    assert datei.read_bytes() == b"# Kopf\n*Neu.esp\n*A.esp\n"


# ── Nicht durch Symlinks schreiben ───────────────────────────────────

@pytest.mark.parametrize("ziel", [
    ".profiles/Zweit/plugins.txt",
    ".profiles/Zweit/groups.json",
    ".profiles/Zweit/game_settings/Skyrim.ini",
    ".profiles/framework_state.json",
    "properties.json",
    ".mods/Mod A/fomod_choices.json",
])
def test_verlinkte_datei_wird_nicht_beschrieben(spiel, tmp_path, ziel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)
    pfad = spiel.inst / ziel
    aussen = tmp_path / "aussen.txt"
    aussen.write_bytes(pfad.read_bytes())
    vorher = aussen.read_bytes()
    pfad.unlink()
    pfad.symlink_to(aussen)
    _wiederherstellen(fenster, zip_path)
    assert pfad.is_symlink()
    assert aussen.read_bytes() == vorher


def test_teilweise_fehlgeschlagen_schreibt_fertige_einstellungen(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)
    gesperrt = spiel.mods / "Mod C" / "meta.ini"
    gesperrt.chmod(0o444)
    try:
        ergebnis = _wiederherstellen(fenster, zip_path)
    finally:
        gesperrt.chmod(0o644)
    assert ergebnis.toast.call_args.args[1].startswith(
        mw.tr("toast.backup_restore_partial", name=zip_path.name, error="")[:20])
    for datei in spiel.live:
        assert datei.read_text() == "[Default]\nwert=alt\n"


def test_fehler_mitten_in_den_einstellungen_bringt_das_geschriebene_ins_spiel(spiel) -> None:
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    _alles_aendern(spiel)
    sperre = spiel.profiles / "Default" / "game_settings" / "SkyrimPrefs.ini"
    sperre.unlink()
    sperre.mkdir()
    ergebnis = _wiederherstellen(fenster, zip_path)
    assert ergebnis.toast.call_args.args[1].startswith(
        mw.tr("toast.backup_restore_partial", name=zip_path.name, error="")[:20])
    assert spiel.live[0].read_text() == "[Default]\nwert=alt\n"
    assert spiel.live[1].read_text() == "[live neu]\n"


def test_haupt_profil_dateien_kommen_mit_und_zurueck(spiel) -> None:
    schrank = spiel.profiles / "Zweit"
    (schrank / "wardrobe_ids.json").write_text('{"body": "eve", "ids": {}}')
    (schrank / "wardrobe_places.json").write_text('{"Kleid": "Oberteile"}')
    (spiel.profiles / "profiles_order.json").write_text('["Zweit", "Default"]')
    (spiel.profiles / "Default" / "main_profile.json.off").write_text('{"active": ["Zweit"]}')
    fenster = _fenster(spiel.inst, spiel.plugin)
    zip_path = _sichern(fenster)
    with zipfile.ZipFile(zip_path) as zf:
        namen = set(zf.namelist())
    assert "profiles/Zweit/wardrobe_ids.json" in namen
    assert "profiles/Zweit/wardrobe_places.json" in namen
    assert "profiles/profiles_order.json" in namen
    assert "profiles/Default/main_profile.json.off" in namen

    (schrank / "wardrobe_ids.json").write_text('{"body": "angel", "ids": {}}')
    (schrank / "wardrobe_places.json").write_text("{}")
    (spiel.profiles / "profiles_order.json").write_text('["Default", "Zweit"]')
    _wiederherstellen(fenster, zip_path)

    assert json.loads((schrank / "wardrobe_ids.json").read_text())["body"] == "eve"
    assert json.loads((schrank / "wardrobe_places.json").read_text()) == {"Kleid": "Oberteile"}
    assert json.loads((spiel.profiles / "profiles_order.json").read_text()) == ["Zweit", "Default"]
