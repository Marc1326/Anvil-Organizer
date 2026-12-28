"""Spiel-Patches: Faelle, die die Pruefer am 16.12.2026 gefunden haben."""

from __future__ import annotations

import os
import time
from types import SimpleNamespace
from unittest import mock

import pytest

from anvil.core import framework_updates as fu
from anvil.core import game_patch as gp
from anvil.core import nexus_updates as nu
from anvil.core.mod_metadata import read_meta_ini
from tests.test_spiel_patch import (
    AFE_223, PATCH_251, R4_251, RS_FEHLER, VOR_251, _fenster, _fw, _logs, _mod, app,  # noqa: F401
)


@pytest.fixture
def berlin(monkeypatch):
    """RED4ext schreibt Ortszeit, redscript mit +0100 -- wie bei Marc."""
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def _nca(r4: str) -> str:
    return r4.replace("00_NCAWardrobeGuard\\NCAWardrobeGuard.dll",
                      "00_NCAWardrobeGuard\\00_NCAWardrobeGuard.dll")


def test_langes_spiel_skriptfehler_gehoert_zum_eigenen_start(tmp_path, berlin):
    """RED4ext schreibt bis zum Spielende -- es zaehlt die erste Zeile, nicht die Aenderungszeit."""
    w, inst = _fenster(tmp_path, log_version="2.51")
    afe = _mod(inst, "alwaysFirstEquip", "script")
    w._current_mod_entries = [afe]
    vorher = R4_251.replace("Product version: 2.51", "Product version: 2.50").replace(
        "2026-12-15", "2026-12-14")
    heute = R4_251.replace("2026-12-15 21:44", "2026-12-16 08:53")
    _logs(inst, {"red4ext-2026-12-14.log": vorher, "red4ext-2026-12-16.log": heute})
    ordner = inst / ".overwrite" / "red4ext" / "logs"
    rs = inst / ".overwrite" / "r6" / "logs" / "redscript_rCURRENT.log"
    rs.parent.mkdir(parents=True, exist_ok=True)
    rs.write_text(RS_FEHLER.replace("08:53:40", "08:53:50").replace("08:53:45", "08:53:52"))
    start = 1797407630.0                       # 16.12. 08:53:50
    os.utime(rs, (start, start))
    # Gespielt bis 12:00: das RED4ext-Log ist Stunden juenger als das redscript-Log
    os.utime(ordner / "red4ext-2026-12-16.log", (start + 3 * 3600, start + 3 * 3600))
    os.utime(ordner / "red4ext-2026-12-14.log", (start - 86400, start - 86400))
    w._game_patch_scan_logs()
    assert (afe.waits_for_game, afe.waits_reason) == ("2.51", "script")


def test_bereit_meldung_auf_dem_neuen_patch(tmp_path):
    """Die Sanduhren entstehen auf dem neuen Patch -- dort muss „alle bereit“ auch kommen."""
    w, inst = _fenster(tmp_path, log_version="2.51", patch=gp.Patch("2.51", PATCH_251))
    nca = _mod(inst, "NCA", "dll", waitsForGame="2.51", waitsReason="dll",
               newestUploaded=str(PATCH_251 + 99))
    nca.newest_file_id, nca.file_id, nca.newest_version, nca.version = 9, 1, "1.2", "1.1"
    nca.last_update_check = 1
    w._current_mod_entries = [nca]
    w._game_patch_refresh()
    level, _, text = w._notification_center.add.call_args[0]
    assert level == "info" and "2.51" in text


def test_mod_update_pruefung_ruft_die_bereit_meldung(tmp_path):
    from anvil._mainwindow.updates import _UpdatesMixin
    mods = tmp_path / ".mods"
    (mods / "A").mkdir(parents=True)
    w = SimpleNamespace(
        _updates_worker=None, _current_instance_path=tmp_path, _updates_touched=set(),
        _updates_queued=set(), _reload_mod_list=mock.Mock(), _settings=mock.Mock(),
        _updates_report=mock.Mock(), _game_patch_refresh=mock.Mock(),
    )
    worker = SimpleNamespace(instance=tmp_path, daily=False)
    w._updates_worker = worker
    res = nu.UpdateResult(folder="A", mod_id=1, file_id=1, newest_file_id=2, newest_version="2")
    stats = nu.CheckStats()
    with mock.patch("anvil._mainwindow.updates._active_instance_paths",
                    return_value=SimpleNamespace(mods=mods)):
        _UpdatesMixin._on_updates_done(w, worker, [res], stats)
    w._game_patch_refresh.assert_called_once()


def test_framework_pruefung_laeuft_noch_keine_meldung(tmp_path):
    w, inst = _fenster(tmp_path, frameworks=[_fw("Codeware", 7780)],
                       patch=gp.Patch("2.51", PATCH_251))
    w._fw_updates_worker = object()
    w._game_patch_refresh(announce=True)
    w._notification_center.add.assert_not_called()
    assert w._game_patch_announce_later is True
    w._fw_updates_check.assert_not_called()


def test_ohne_nexus_beobachtung_keine_framework_pruefung(tmp_path, monkeypatch):
    w, inst = _fenster(tmp_path, frameworks=[_fw("Codeware", 7780)],
                       patch=gp.Patch("2.51", PATCH_251))
    w._updates_allowed = lambda: False
    monkeypatch.setattr("anvil._mainwindow.game_patch.QTimer.singleShot", lambda ms, f: None)
    w._game_patch_refresh(announce=True)
    w._fw_updates_check.assert_not_called()
    w._notification_center.add.assert_called_once()


def test_lua_framework_ist_nie_auf_der_liste(tmp_path):
    lua = _fw("Native Settings UI", 3518,
              ["bin/x64/plugins/cyber_engine_tweaks/mods/nativeSettings/init.lua"])
    w, inst = _fenster(tmp_path, frameworks=[lua, _fw("Codeware", 7780)])
    fehlen, _ = w._game_patch_frameworks(gp.Patch("2.51", PATCH_251))
    assert fehlen == ["Codeware"]


def test_cet_lief_laut_cet_log(tmp_path):
    cet = _fw("Cyber Engine Tweaks", 107, ["bin/x64/version.dll"])
    w, inst = _fenster(tmp_path, frameworks=[cet], log_version="2.51")
    _logs(inst, {"red4ext-1.log": R4_251})
    log = inst / ".overwrite" / "bin" / "x64" / "plugins" / "cyber_engine_tweaks"
    log.mkdir(parents=True)
    (log / "cyber_engine_tweaks.log").write_text(
        "[2026-12-15 21:44:40] [info] CET version v1.38.1\n"
        "[2026-12-15 21:44:40] [info] Game version 3.0.88.65183\n")
    w._game_patch_scan_logs()
    assert gp.load(inst)["fw_ok"]["cyber engine tweaks"] == "2.51"
    assert w._game_patch_frameworks(gp.Patch("2.51", PATCH_251))[0] == []


def test_zurueckrollen_bei_steam_wird_erkannt(tmp_path):
    """15.12.: 2.51 -> per Steam zurueck auf 2.50; das Log sagt noch 2.51."""
    zurueck = {"StateFlags": "4", "buildid": "26161058", "LastUpdated": "1797300000"}
    w, inst = _fenster(tmp_path, log_version="2.51", patch=gp.Patch("2.51", PATCH_251),
                       steam=zurueck)
    gp.save(inst, {"patch": {"version": "2.51", "date": PATCH_251},
                   "builds": {"26161058": "2.50", "27201887": "2.51"},
                   "log": {"mtime": 0, "version": "2.51", "buildid": "27201887"}})
    w._fw_log_roots = lambda: []
    assert w._game_patch_versions()[0] == "2.50"
    afe = _mod(inst, "Always First Equip", "script", newestUploaded=str(AFE_223))
    w._game_patch_confirm = mock.Mock(return_value=False)
    assert w._game_patch_update_ok(afe) is False


def test_eingeschaltete_mod_bekommt_die_sanduhr(tmp_path):
    w, inst = _fenster(tmp_path, log_version="2.51")
    alt = _mod(inst, "VNS alt", "dll")
    neu = _mod(inst, "VNS", "dll")
    (neu.install_path / "red4ext" / "plugins" / "VNS").rename(
        neu.install_path / "red4ext" / "plugins" / "00_NCAWardrobeGuard")
    (neu.install_path / "red4ext" / "plugins" / "00_NCAWardrobeGuard" / "VNS.dll").rename(
        neu.install_path / "red4ext" / "plugins" / "00_NCAWardrobeGuard" / "00_NCAWardrobeGuard.dll")
    (alt.install_path / "red4ext" / "plugins" / "VNS alt").rename(
        alt.install_path / "red4ext" / "plugins" / "00_NCAWardrobeGuard")
    (alt.install_path / "red4ext" / "plugins" / "00_NCAWardrobeGuard" / "VNS alt.dll").rename(
        alt.install_path / "red4ext" / "plugins" / "00_NCAWardrobeGuard" / "00_NCAWardrobeGuard.dll")
    alt.enabled = False
    w._current_mod_entries = [alt, neu]
    _logs(inst, {"red4ext-1.log": _nca(R4_251)})
    w._game_patch_scan_logs()
    assert neu.waits_for_game == "2.51" and alt.waits_for_game == ""


def test_markiert_und_wieder_gelaufen_steht_nur_einmal(tmp_path):
    w, inst = _fenster(tmp_path, log_version="2.51")
    nca = _mod(inst, "00_NCAWardrobeGuard", "dll")
    w._current_mod_entries = [nca]
    geladen = _nca(R4_251).replace(
        "NCA Wardrobe Guard (version: 1.1.0) is incompatible with the current patch. "
        "The requested runtime of the plugin is 3.0.88.46235",
        "NCA Wardrobe Guard (version: 1.2.0, author(s): x) has been loaded")
    _logs(inst, {"red4ext-1.log": _nca(R4_251), "red4ext-2.log": geladen})
    w._game_patch_scan_logs()
    assert nca.waits_for_game == ""
    w._notification_center.add.assert_not_called()


def test_weggeraeumte_logs_werden_vergessen(tmp_path):
    w, inst = _fenster(tmp_path, log_version="2.51")
    _logs(inst, {"red4ext-1.log": R4_251, "red4ext-2.log": R4_251})
    w._game_patch_scan_logs()
    assert len(gp.load(inst)["seen"]) == 2
    (inst / ".overwrite" / "red4ext" / "logs" / "red4ext-1.log").unlink()
    w._game_patch_scan_logs()
    assert [p.rsplit("/", 1)[-1] for p in gp.load(inst)["seen"]] == ["red4ext-2.log"]


def test_framework_ohne_datum_fragt_vorsichtig(tmp_path):
    w, inst = _fenster(tmp_path, patch=gp.Patch("2.51", PATCH_251))
    w._game_patch_confirm = mock.Mock(return_value=False)
    ohne = fu.FwResult("Codeware", 7780, "1.22.0", 5)
    assert w._game_patch_fw_update_ok("Codeware", ohne) is False
    w._game_patch_confirm.assert_called_once()


def test_alte_eigene_datei_merkt_das_datum_der_neuen_hauptdatei():
    dateien = [
        {"file_id": 1, "version": "1.0", "category_name": "OLD_VERSION",
         "uploaded_timestamp": VOR_251, "description": "2.31", "file_name": "a"},
        {"file_id": 2, "version": "2.0", "category_name": "MAIN",
         "uploaded_timestamp": PATCH_251 + 10, "description": "for 2.51", "file_name": "b"},
    ]
    res = nu.evaluate(nu.ModRef(folder="A", mod_id=1, file_id=1),
                      {"files": dateien, "file_updates": []}, 0, 1797300000)
    assert res.newest_uploaded == PATCH_251 + 10 and res.newest_game_versions == "2.51"


def test_ueberschriften_vorschau_und_trailer():
    assert gp.patch_from_title("Cyberpunk 2077 2.0 Update Overview") == ""
    assert gp.patch_from_title("Update 2.3 is live – watch the trailer") == "2.3"
    assert gp.patch_from_title("Update 2.3 Trailer") == ""


def test_glocke_nennt_die_zahl_der_wartenden_mods(tmp_path, monkeypatch):
    w, inst = _fenster(tmp_path, patch=gp.Patch("2.51", PATCH_251))
    w._current_mod_entries = [_mod(inst, "VNS", "dll"), _mod(inst, "ICS", "dll"),
                              _mod(inst, "Neu", "dll", newestUploaded=str(PATCH_251 + 5)),
                              _mod(inst, "Kleid")]
    monkeypatch.setattr("anvil._mainwindow.game_patch.QTimer.singleShot", lambda ms, f: None)
    w._game_patch_refresh(announce=True)
    text = w._notification_center.add.call_args[0][2]
    assert "2 " in text or "2 deiner" in text


def test_alle_updates_holen_meldet_ausgelassene(tmp_path):
    from anvil._mainwindow.updates_batch import _UpdatesBatchMixin
    from anvil.dialogs.update_all_dialog import UpdateItem
    w = SimpleNamespace(_notification_center=mock.Mock(), _log_panel=mock.Mock())
    a = UpdateItem("AFE", "Always First Equip", "2.2.2", "2.2.3", game_risk="2.51")
    b = UpdateItem("Kleid", "Kleid", "1", "2")
    _UpdatesBatchMixin._updates_batch_game_skipped(w, [("", [a, b])], ["Kleid"])
    text = w._notification_center.add.call_args[0][2]
    assert "Always First Equip" in text and "2.51" in text
    w._notification_center.reset_mock()
    _UpdatesBatchMixin._updates_batch_game_skipped(w, [("", [a, b])], ["Kleid", "AFE"])
    w._notification_center.add.assert_not_called()


def test_steam_ohne_patch_ueberschrift_heute_nicht_nochmal(tmp_path, monkeypatch):
    w, inst = _fenster(tmp_path)
    worker = SimpleNamespace(instance=inst)
    w._game_patch_worker = worker
    monkeypatch.setattr("anvil._mainwindow.game_patch.QTimer.singleShot", lambda ms, f: None)
    w._on_game_patch_news(worker, None, "")
    assert w._einstellungen[f"GamePatch/last_check/{inst.name}"]


def test_sanduhr_klick_holt_kein_update(tmp_path):
    from anvil._mainwindow.updates_batch import _UpdatesBatchMixin
    w, inst = _fenster(tmp_path, patch=gp.Patch("2.51", PATCH_251))
    nca = _mod(inst, "NCA", "dll", waitsForGame="2.51", waitsReason="dll")
    nca.file_id = nca.newest_file_id = 3
    w._current_mod_entries = [nca]
    w._update_get_entry = mock.Mock()
    _UpdatesBatchMixin._update_symbol_clicked(w, "NCA")
    w._update_get_entry.assert_not_called()


def test_sanduhr_merkt_das_patch_datum_und_tooltip_bereit(tmp_path):
    from anvil.models.mod_list_model import _game_wait_tooltip, mod_entry_to_row
    w, inst = _fenster(tmp_path, log_version="2.51", patch=gp.Patch("2.51", PATCH_251))
    nca = _mod(inst, "00_NCAWardrobeGuard", "dll")
    w._current_mod_entries = [nca]
    _logs(inst, {"red4ext-1.log": _nca(R4_251)})
    w._game_patch_scan_logs()
    assert read_meta_ini(nca.install_path)["waitsSince"] == str(PATCH_251)
    nca.newest_file_id, nca.file_id, nca.newest_version, nca.version = 9, 1, "1.2", "1.1"
    nca.newest_uploaded, nca.last_update_check = PATCH_251 + 50, 1
    zeile = mod_entry_to_row(nca)
    assert zeile.game_wait_ready
    assert _game_wait_tooltip(zeile) != _game_wait_tooltip(
        SimpleNamespace(game_wait="2.51", game_wait_reason="dll", game_wait_ready=False))
    nca.newest_uploaded = VOR_251
    assert not mod_entry_to_row(nca).game_wait_ready


def test_meta_schreibt_leere_werte_ohne_neueste_datei():
    daten = nu.UpdateResult(folder="A", mod_id=1, nexus_updated=5).meta()
    assert daten["newestUploaded"] == "" and daten["newestGameVersions"] == ""


def test_steam_nummer_als_liste():
    assert gp.steam_appid(SimpleNamespace(GameSteamId=[1091500, 2138330])) == 1091500
    assert gp.steam_appid(SimpleNamespace(GameSteamId=None)) == 0


def test_einstellung_nur_bei_cyberpunk(app, monkeypatch, tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QWidget
    from anvil.widgets.settings_dialog import SettingsDialog
    from tests.test_dunkle_farbpaare_und_fette_knoepfe import _InstanceManager
    pfad = tmp_path / "settings.ini"
    monkeypatch.setattr(SettingsDialog, "_settings", staticmethod(
        lambda: QSettings(str(pfad), QSettings.Format.IniFormat)))
    monkeypatch.setattr(SettingsDialog, "load_api_key", staticmethod(lambda: ""))
    monkeypatch.setattr("anvil.core.overlay_deployer.environment_problems", lambda _u, _g: [])
    for watch in (True, False):
        eltern = QWidget()
        eltern._current_plugin = SimpleNamespace(GamePatchWatch=watch)
        dlg = SettingsDialog(eltern, instance_manager=_InstanceManager(tmp_path / "inst"))
        assert dlg._cb_game_patch.parentWidget().isHidden() is not watch
        dlg.deleteLater()
        eltern.deleteLater()


def test_patch_datum_wird_nachgetragen(tmp_path):
    """Sanduhr vor der ersten Steam-Antwort: das Datum kommt spaeter dazu."""
    w, inst = _fenster(tmp_path, log_version="2.51")
    nca = _mod(inst, "00_NCAWardrobeGuard", "dll")
    w._current_mod_entries = [nca]
    _logs(inst, {"red4ext-1.log": _nca(R4_251)})
    w._game_patch_scan_logs()
    assert nca.waits_since == 0
    daten = gp.load(inst)
    daten["patch"] = {"version": "2.51", "date": PATCH_251}
    gp.save(inst, daten)
    w._game_patch_refresh()
    assert nca.waits_since == PATCH_251
    assert read_meta_ini(nca.install_path)["waitsSince"] == str(PATCH_251)


def test_passendes_update_installiert_zaehlt_als_bereit(tmp_path):
    from anvil.models.mod_list_model import mod_entry_to_row
    w, inst = _fenster(tmp_path, log_version="2.51", patch=gp.Patch("2.51", PATCH_251))
    nca = _mod(inst, "00_NCAWardrobeGuard", "dll")
    nca.file_id = nca.newest_file_id = 5
    w._current_mod_entries = [nca]
    _logs(inst, {"red4ext-1.log": _nca(R4_251)})
    w._game_patch_scan_logs()
    assert read_meta_ini(nca.install_path)["waitsFile"] == "5"
    # Dieselbe Datei, nur neu hochgeladen: nicht bereit
    nca.newest_uploaded, nca.last_update_check = PATCH_251 + 9, 1
    assert mod_entry_to_row(nca).game_wait_ready == ""
    # Neue Datei installiert, ohne zu spielen
    nca.file_id = nca.newest_file_id = 6
    assert mod_entry_to_row(nca).game_wait_ready == "installed"
    w._notification_center.reset_mock()
    w._game_patch_refresh()
    assert "2.51" in w._notification_center.add.call_args[0][2]


def test_zeile_wird_ganz_erneuert(tmp_path):
    w, inst = _fenster(tmp_path, log_version="2.51", patch=gp.Patch("2.51", PATCH_251))
    nca = _mod(inst, "NCA", "dll")
    zeile = SimpleNamespace(folder_name="NCA", game_wait="2.50", game_wait_reason="dll",
                            game_wait_ready="update")
    w._mod_list_view.source_model.return_value = SimpleNamespace(
        _rows=[zeile], index=mock.Mock(), dataChanged=mock.Mock())
    nca.waits_for_game, nca.waits_reason = "2.51", "dll"
    w._game_patch_update_row(nca)
    assert (zeile.game_wait, zeile.game_wait_ready) == ("2.51", "")


CET_ABGELEHNT = """\
[2026-12-13 10:00:00] [info] CET version v1.37.1 [HEAD]
[2026-12-13 10:00:00] [info] Game version 3.0.88.65183
[2026-12-13 10:00:00] [error] Unsupported game version! Only 2.31 is supported.
"""


def test_cet_abgelehnt_zaehlt_nicht():
    assert gp.cet_game_version(CET_ABGELEHNT) == ""
    gut = CET_ABGELEHNT + "[2026-12-14 10:00:00] [info] CET version v1.38.1 [HEAD]\n" \
                          "[2026-12-14 10:00:00] [info] Game version 3.0.88.46235\n"
    assert gp.cet_game_version(gut) == "3.0.88.46235"


def test_redscript_zeit_auch_mit_deutscher_systemsprache():
    import locale
    alt = locale.setlocale(locale.LC_TIME)
    try:
        try:
            locale.setlocale(locale.LC_TIME, "de_DE.UTF-8")
        except locale.Error:
            pytest.skip("de_DE fehlt")
        lauf = gp.parse_redscript(RS_FEHLER)
    finally:
        locale.setlocale(locale.LC_TIME, alt)
    assert lauf.started == 1797407620.0      # 16.12.2026 08:53:40 +0100


def test_steam_aktualisierte_nach_dem_start_keine_falsche_zuordnung(tmp_path):
    """Steam hat vor dem Lesen des Logs schon 2.51 geholt: die neue buildid ist nicht 2.50."""
    neu = {"StateFlags": "4", "buildid": "27201887", "LastUpdated": "1797500000"}
    w, inst = _fenster(tmp_path, log_version="2.50", steam=neu)
    _logs(inst, {"red4ext-1.log": R4_251.replace("Product version: 2.51", "Product version: 2.50")})
    w._fw_game_version = lambda: "2.50"
    from anvil.core.framework_logs import red4ext_log  # noqa: F401
    w._game_patch_versions()
    assert "27201887" not in (gp.load(inst).get("builds") or {})


def test_nach_framework_pruefung_keine_zweite(tmp_path):
    from anvil._mainwindow.fw_updates import _FwUpdatesMixin
    import inspect
    quelle = inspect.getsource(_FwUpdatesMixin._on_fw_updates_done)
    assert quelle.index("_game_patch_fw_asked = True") < quelle.index("_game_patch_refresh()")


def test_hauptfenster_hat_alle_spiel_patch_methoden():
    import re
    from pathlib import Path
    from anvil.mainwindow import MainWindow
    wurzel = Path(__file__).parent.parent / "anvil"
    namen = set()
    for datei in wurzel.rglob("*.py"):
        namen |= set(re.findall(r"self\.(_game_patch_\w+|_launch_allowed)\(", datei.read_text()))
    assert namen
    assert [n for n in sorted(namen) if not hasattr(MainWindow, n)] == []


def test_spielstart_schutz():
    from anvil._mainwindow.game_patch import _GamePatchMixin
    frage = mock.Mock(return_value=False)
    w = SimpleNamespace(_default_launch_blocked=lambda: True, _game_patch_launch_ok=frage)
    assert _GamePatchMixin._launch_allowed(w) is False
    frage.assert_not_called()
    w._default_launch_blocked = lambda: False
    assert _GamePatchMixin._launch_allowed(w) is False
    frage.return_value = True
    assert _GamePatchMixin._launch_allowed(w) is True


def test_update_holen_fragt_nur_einzeln():
    from anvil._mainwindow.updates import _UpdatesMixin
    eintrag = SimpleNamespace(name="AFE", nexus_id=1, file_id=1, newest_file_id=2)
    w = SimpleNamespace(_game_patch_update_ok=mock.Mock(return_value=False),
                        _updates_slug=lambda: "cyberpunk2077", _update_is_loading=lambda k: False,
                        _update_requests={}, _handle_nxm_link=mock.Mock(), _update_ask=mock.Mock())
    _UpdatesMixin._update_get_entry(w, eintrag)
    w._update_ask.assert_not_called()        # erst die Patch-Frage
    w._handle_nxm_link.assert_not_called()
    _UpdatesMixin._update_get_entry(w, eintrag, ask_game=False)
    w._handle_nxm_link.assert_called_once()


def test_sanduhr_ist_kein_knopf(app):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication
    from anvil.models._mod_list_model.rows import ModRow
    from anvil.models.mod_list_model import COL_VERSION
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    v.resize(900, 300)
    v.source_model().set_mods([
        ModRow(True, "Wartet", folder_name="Wartet", version="1.0", game_wait="2.51",
               game_wait_reason="dll"),
        ModRow(True, "Beides", folder_name="Beides", version="1.0", game_wait="2.51",
               update_info=("version", "1.0", "2.0")),
    ])
    v.show()
    QApplication.processEvents()
    try:
        t = v._tree
        for zeile, erwartet in ((0, False), (1, True)):
            idx = v._proxy_model.mapFromSource(v.source_model().index(zeile, COL_VERSION))
            rect = t.visualRect(idx)
            treffer = [x for x in range(rect.left(), rect.right())
                       if t._update_icon_row(QPoint(x, rect.center().y())) == zeile]
            assert bool(treffer) is erwartet, zeile
    finally:
        v.deleteLater()


def test_steam_update_nach_dem_start_gilt_als_neues_spiel(tmp_path):
    neu = {"StateFlags": "4", "buildid": "27201887", "LastUpdated": str(PATCH_251 + 900000)}
    w, inst = _fenster(tmp_path, log_version="2.50", steam=neu, patch=gp.Patch("2.51", PATCH_251))
    alt = R4_251.replace("Product version: 2.51", "Product version: 2.50").replace(
        "2026-12-15 21:44", "2026-12-08 09:00")
    _logs(inst, {"red4ext-1.log": alt})
    assert w._game_patch_versions()[0] == "2.51"


def test_red4ext_abgelehnt_zaehlt_nicht_als_gelaufen(tmp_path):
    fws = [_fw("RED4ext", 2380)]
    w, inst = _fenster(tmp_path, frameworks=fws, log_version="2.51")
    _logs(inst, {"red4ext-1.log": R4_251})
    w._game_patch_scan_logs()
    assert "red4ext" not in gp.load(inst)["fw_ok"]
    bereit = R4_251.replace("Product version: 2.51\n",
                            "Product version: 2.51\n[x] [RED4ext] RED4ext has been successfully initialized\n")
    _logs(inst, {"red4ext-2.log": bereit}, zeit=50)
    w._game_patch_scan_logs()
    assert gp.load(inst)["fw_ok"]["red4ext"] == "2.51"


def test_neue_datei_laeuft_wieder_nicht(tmp_path):
    from anvil.models.mod_list_model import mod_entry_to_row
    w, inst = _fenster(tmp_path, log_version="2.51", patch=gp.Patch("2.51", PATCH_251))
    nca = _mod(inst, "00_NCAWardrobeGuard", "dll")
    nca.file_id = nca.newest_file_id = 5
    w._current_mod_entries = [nca]
    _logs(inst, {"red4ext-1.log": _nca(R4_251)})
    w._game_patch_scan_logs()
    nca.file_id = nca.newest_file_id = 6
    nca.newest_uploaded, nca.last_update_check = PATCH_251 + 9, 1
    assert mod_entry_to_row(nca).game_wait_ready == "installed"
    w._notification_center.reset_mock()
    _logs(inst, {"red4ext-2.log": _nca(R4_251)}, zeit=50)
    w._game_patch_scan_logs()
    assert read_meta_ini(nca.install_path)["waitsFile"] == "6"
    assert mod_entry_to_row(nca).game_wait_ready == ""
    w._notification_center.add.assert_not_called()


def test_spielstart_schutz_ist_angeschlossen():
    from pathlib import Path
    quelle = (Path(__file__).parent.parent / "anvil" / "mainwindow.py").read_text()
    assert "set_launch_guard(self._launch_allowed)" in quelle


def test_framework_nennt_die_spielversion(tmp_path):
    ref = fu.FwRef("Codeware", 7780, "1.21.6")
    res = fu.evaluate(ref, {"files": [{"file_id": 5, "version": "1.22.0", "category_name": "MAIN",
                                       "name": "Codeware", "description": "Support for 2.51",
                                       "uploaded_timestamp": VOR_251}]}, 1)
    assert res.mentions == "2.51"
    fu.save(tmp_path, [res])
    assert fu.load(tmp_path)["Codeware"].mentions == "2.51"
    # Spiel 2.50, neuester Patch 2.6: die Datei fuer 2.51 passt nicht -> fragen
    w, inst = _fenster(tmp_path / "w", patch=gp.Patch("2.6", PATCH_251 + 99999))
    w._game_patch_confirm = mock.Mock(return_value=False)
    assert w._game_patch_fw_update_ok("Codeware", res) is False
    # Patch 2.51: die Datei nennt ihn -> bereit, auch ohne neues Datum
    w2, _ = _fenster(tmp_path / "w2", frameworks=[_fw("Codeware", 7780)],
                     patch=gp.Patch("2.51", PATCH_251))
    w2._fw_update_results = lambda: {"Codeware": res}
    assert w2._game_patch_frameworks(gp.Patch("2.51", PATCH_251)) == ([], False)


def test_waehrend_des_spiels_installiert_ist_nicht_die_kaputte_datei(tmp_path):
    """Datei 5 lief nicht; Datei 6 kam erst nach dem Spielstart dazu."""
    from anvil.models.mod_list_model import mod_entry_to_row
    w, inst = _fenster(tmp_path, log_version="2.51", patch=gp.Patch("2.51", PATCH_251))
    nca = _mod(inst, "00_NCAWardrobeGuard", "dll")
    nca.file_id = nca.newest_file_id = 5
    nca.install_date = "2026-12-01T10:00:00"
    w._current_mod_entries = [nca]
    _logs(inst, {"red4ext-1.log": _nca(R4_251)})           # Start 15.12. 21:44
    w._game_patch_scan_logs()
    assert nca.waits_file == 5
    # Zweiter Lauf am 16.12., Datei 5 wieder abgelehnt -- Datei 6 erst danach installiert
    nca.file_id = nca.newest_file_id = 6
    nca.install_date = "2026-12-16T12:00:00"
    nca.newest_uploaded, nca.last_update_check = PATCH_251 + 9, 1
    _logs(inst, {"red4ext-2.log": _nca(R4_251).replace("2026-12-15 21:44", "2026-12-16 08:53")},
          zeit=50)
    w._game_patch_scan_logs()
    assert nca.waits_file == 5
    assert mod_entry_to_row(nca).game_wait_ready == "installed"
