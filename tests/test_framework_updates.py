"""Eigene Update-Pruefung fuer Frameworks (Marc 09.12.2026)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from PySide6.QtWidgets import QApplication

from anvil.core import framework_logs as fl
from anvil.core import framework_updates as fu
from anvil.core.nexus_updates import RateLimitReached

NOW = 1_800_000_000


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


# ── Versionen ────────────────────────────────────────────────────────

def test_platzhalter_und_v_praefix():
    assert fu.real_version("d2025.11.12.0") == ""
    assert fu.real_version("v1.38.1") == "1.38.1"
    assert fu.real_version(" 1.2 ") == "1.2"
    assert fu.real_version("") == ""
    for text in ("Final", "Latest", "None", "beta"):
        assert fu.real_version(text) == "", text
    assert fu.best_version("1.38.1", "Final") == "1.38.1"
    assert not fu.is_newer("Latest", "1.38.1")


def test_neuer_nur_mit_zwei_echten_versionen():
    assert fu.is_newer("1.22.0", "1.21.6")
    assert not fu.is_newer("1.21.6", "1.21.6")
    assert not fu.is_newer("1.21.6", "1.22.0")
    assert not fu.is_newer("1.22.0", "")               # installiert unbekannt: kein Update
    assert not fu.is_newer("1.22.0", "d2025.11.12.0")
    assert fu.is_newer("1.10.0", "1.9.9")              # Zahlen, nicht Text


def test_hoechste_version_aus_allen_quellen():
    assert fu.best_version("1.37.1", "v1.38.1", "") == "1.38.1"
    assert fu.best_version("d2025.11.12.0", "0.2.21") == "0.2.21"
    assert fu.best_version("", "d2025.11.12.0") == ""


# ── Aenderungstext ───────────────────────────────────────────────────

def test_aenderungen_nur_zwischen_alt_und_neu_neueste_zuerst():
    daten = {"1.20.0": ["alt"], "1.21.6": ["installiert"], "1.21.7": ["fix a"],
             "1.22.0": ["neu b", "neu c"], "1.23.0": ["zu neu"], "kaputt": ["x"]}
    zeilen = fu.changelog_for(daten, "1.22.0", "1.21.6")
    assert zeilen == ["1.22.0", "  • neu b", "  • neu c", "1.21.7", "  • fix a"]


def test_aenderungen_werden_gekuerzt():
    daten = {f"1.{i}.0": [f"z{j}" for j in range(10)] for i in range(1, 20)}
    zeilen = fu.changelog_for(daten, "1.19.0", "1.0.0")
    assert len(zeilen) == fu.MAX_ZEILEN + 1 and zeilen[-1].strip() == "…"


def test_aenderungen_ohne_daten():
    assert fu.changelog_for(None, "1", "0") == []
    assert fu.changelog_for([], "1", "0") == []


# ── Pruefung mit nachgebautem Nexus ──────────────────────────────────

FILES = {"files": [
    {"file_id": 10, "version": "1.21.6", "category_name": "MAIN", "uploaded_timestamp": 100,
     "file_name": "Codeware-1.21.6.zip"},
    {"file_id": 11, "version": "1.22.0", "category_name": "MAIN", "uploaded_timestamp": 200,
     "file_name": "Codeware-1.22.0.zip"},
    {"file_id": 12, "version": "9.9", "category_name": "OLD_VERSION", "uploaded_timestamp": 300},
]}


class _Client:
    def __init__(self, antworten, limit_bei=None):
        self.antworten = antworten
        self.pfade = []
        self.limit_bei = limit_bei
        self.stop = False

    def get(self, path):
        self.pfade.append(path)
        if self.limit_bei is not None and len(self.pfade) > self.limit_bei:
            raise RateLimitReached()
        wert = self.antworten.get(path)
        if isinstance(wert, Exception):
            raise wert
        return wert


def test_neueste_hauptdatei():
    res = fu.evaluate(fu.FwRef("Codeware", 7780, "1.21.6"), FILES, NOW)
    assert (res.newest, res.file_id, res.file_name) == ("1.22.0", 11, "Codeware-1.22.0.zip")
    assert fu.evaluate(fu.FwRef("X", 1), None, NOW).newest == ""


def test_aenderungstext_nur_bei_update():
    client = _Client({
        "/games/g/mods/1/files.json": FILES,
        "/games/g/mods/1/changelogs.json": {"1.22.0": ["Patch 2.6"]},
        "/games/g/mods/2/files.json": FILES,
    })
    ergebnisse, stats = fu.run_check(client, "g", [
        fu.FwRef("Codeware", 1, "1.21.6"), fu.FwRef("Aktuell", 2, "1.22.0")], now=NOW)
    assert [r.changelog for r in ergebnisse] == [["1.22.0", "  • Patch 2.6"], []]
    assert "/games/g/mods/2/changelogs.json" not in client.pfade
    assert stats.geprueft == 2 and not stats.fehler


def test_fehler_bei_einem_framework_stoppt_nicht_den_rest():
    client = _Client({"/games/g/mods/1/files.json": OSError("weg"),
                      "/games/g/mods/2/files.json": FILES})
    ergebnisse, stats = fu.run_check(client, "g", [
        fu.FwRef("A", 1, "1"), fu.FwRef("B", 2, "1.22.0")], now=NOW)
    assert [r.name for r in ergebnisse] == ["B"]
    assert stats.fehler and "A" in stats.fehler[0]


def test_abfragelimit_haelt_an_und_behaelt_ergebnisse():
    client = _Client({"/games/g/mods/1/files.json": FILES,
                      "/games/g/mods/2/files.json": FILES}, limit_bei=1)
    ergebnisse, stats = fu.run_check(client, "g", [
        fu.FwRef("A", 1, "1.22.0"), fu.FwRef("B", 2, "1.22.0")], now=NOW)
    assert [r.name for r in ergebnisse] == ["A"] and stats.abgebrochen


def test_ablage_behaelt_nicht_gepruefte(tmp_path):
    fu.save(tmp_path, [fu.FwResult("A", 1, "2.0", 5, "a.zip", ["x"], NOW)])
    fu.save(tmp_path, [fu.FwResult("B", 2, "3.0", 6, "", [], NOW)])
    daten = fu.load(tmp_path)
    assert set(daten) == {"A", "B"}
    assert daten["A"].changelog == ["x"] and daten["A"].file_id == 5


def test_kaputte_ablage_ist_leer(tmp_path):
    (tmp_path / fu.CACHE_NAME).write_text("{kaputt", encoding="utf-8")
    assert fu.load(tmp_path) == {}


# ── Versionen aus den Logs ───────────────────────────────────────────

RED4EXT_LOG = """\
[2026-12-09 16:33:28.700] [info    ] [   372] [RED4ext] RED4ext (v1.31.1) is initializing...
[2026-12-09 16:33:28.700] [info    ] [   372] [RED4ext] Product version: 2.50
[2026-12-09 16:33:30.185] [info    ] [   372] [RED4ext] ArchiveXL (version: 1.28.13, author(s): psiberx) has been loaded
[2026-12-09 16:33:30.318] [info    ] [   372] [RED4ext] Codeware (version: 1.21.6, author(s): psiberx) has been loaded
[2026-12-09 16:33:30.851] [info    ] [   372] [RED4ext] Mod Settings (version: 0.2.38, author(s): Jack Humbert) has been loaded
"""


def _log(root: Path, name: str, text: str, alter: int = 0) -> Path:
    pfad = root / "red4ext" / "logs" / name
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(text, encoding="utf-8")
    t = time.time() - alter
    os.utime(pfad, (t, t))
    return pfad


def test_red4ext_log_liefert_versionen_und_spielversion(tmp_path):
    _log(tmp_path, "red4ext-2026-12-09-16-33-28.log", RED4EXT_LOG)
    v = fl.red4ext_versions([tmp_path])
    assert v["red4ext"] == "1.31.1" and v["codeware"] == "1.21.6"
    assert v["mod settings"] == "0.2.38" and v["archivexl"] == "1.28.13"
    assert fl.red4ext_game_version([tmp_path]) == "2.50"


def test_neuestes_log_ueber_alle_ordner(tmp_path):
    spiel, schicht = tmp_path / "spiel", tmp_path / "overwrite"
    _log(spiel, "red4ext-alt.log", RED4EXT_LOG.replace("1.21.6", "1.19.0"), alter=3600)
    _log(schicht, "red4ext-neu.log", RED4EXT_LOG)
    assert fl.red4ext_versions([spiel, schicht])["codeware"] == "1.21.6"


def test_ohne_log_nichts(tmp_path):
    assert fl.red4ext_versions([tmp_path, tmp_path / "fehlt"]) == {}
    assert fl.cet_version([tmp_path]) == ""
    assert fl.red4ext_game_version([tmp_path]) == ""


def test_cet_letzter_start_zaehlt(tmp_path):
    pfad = tmp_path / "bin/x64/plugins/cyber_engine_tweaks/cyber_engine_tweaks.log"
    pfad.parent.mkdir(parents=True)
    pfad.write_text("[x] CET version v1.37.1 [HEAD]\n[y] Game version 3.0\n"
                    "[z] CET version v1.38.1 [HEAD]\n", encoding="utf-8")
    assert fl.cet_version([tmp_path]) == "1.38.1"


def test_cyberpunk_plugin_liest_cet_und_red4ext(tmp_path):
    from anvil.plugins.games.game_cyberpunk2077 import Cyberpunk2077Game
    _log(tmp_path, "red4ext-1.log", RED4EXT_LOG)
    pfad = tmp_path / "bin/x64/plugins/cyber_engine_tweaks/cyber_engine_tweaks.log"
    pfad.parent.mkdir(parents=True)
    pfad.write_text("CET version v1.38.1 [HEAD]\n", encoding="utf-8")
    plugin = Cyberpunk2077Game()
    v = plugin.read_framework_versions([tmp_path])
    namen = {fw.name.lower() for fw in plugin.all_framework_mods()}
    assert v["cyber engine tweaks"] == "1.38.1" and "cyber engine tweaks" in namen
    assert v["codeware"] == "1.21.6" and "codeware" in namen
    assert plugin.read_game_version([tmp_path]) == "2.50"


# ── Hauptfenster ─────────────────────────────────────────────────────

def _fw(name, nexus_id=1):
    return SimpleNamespace(name=name, nexus_id=nexus_id, description="", essential=False,
                           pattern=[], detect_installed=[])


def _fenster(tmp_path: Path, frameworks, log_versionen=None, verwaltet=None, log_zeit=None):
    from anvil._mainwindow.framework_menu import _FrameworkMenuMixin
    from anvil._mainwindow.fw_updates import _FwUpdatesMixin
    inst = tmp_path / "inst"
    (inst / ".mods").mkdir(parents=True)
    plugin = SimpleNamespace(
        all_framework_mods=lambda: list(frameworks),
        get_installed_frameworks=lambda: [(f, True) for f in frameworks],
        read_framework_versions=lambda roots: dict(log_versionen or {}),
        read_framework_log_times=lambda roots: {k: (2e9 if log_zeit is None else log_zeit)
                                                for k in (log_versionen or {})},
        read_game_version=lambda roots: "2.50",
        managed_framework_mods=lambda: dict(verwaltet or {}),
    )
    w = SimpleNamespace(
        _current_plugin=plugin, _current_instance_path=inst, _current_game_path=None,
        _current_instance_paths=SimpleNamespace(mods=inst / ".mods", overwrite=inst / ".overwrite"),
        _fw_update_requests={}, _fw_update_mod_requests={}, _fw_updates_worker=None,
        _fw_updates_stopped=[], _fw_updates_notified=set(), _game_running=False,
        _game_panel=mock.Mock(**{"is_game_running.return_value": False}),
        _log_panel=mock.Mock(), _notification_center=mock.Mock(), statusBar=mock.Mock(),
        _settings=mock.Mock(), _mod_list_view=mock.Mock(),
    )
    for name in dir(_FwUpdatesMixin):
        if name.startswith("_fw") or name.startswith("_on_fw"):
            setattr(w, name, getattr(_FwUpdatesMixin, name).__get__(w))
    w._build_fw_dict = _FrameworkMenuMixin._build_fw_dict.__get__(w)
    w._game_patch_refresh = lambda *a, **k: None
    w._game_patch_fw_update_ok = lambda *a: True
    return w, inst


def test_installierte_version_ist_das_hoechste_aus_allen_quellen(tmp_path):
    from anvil.core import framework_state
    from anvil.core.mod_metadata import write_meta_ini
    w, inst = _fenster(tmp_path, [_fw("Codeware"), _fw("RedData"), _fw("Leer")],
                       log_versionen={"codeware": "1.21.6", "reddata": "0.10.0"},
                       verwaltet={"reddata": ["RedData"], "leer": ["Leer"]}, log_zeit=0)
    # Seit dem letzten Spielstart installiert (Log nicht juenger): das Hoechste zaehlt
    framework_state.set_entry(inst, "Codeware", version="1.20.0")
    (inst / ".mods" / "RedData").mkdir()
    write_meta_ini(inst / ".mods" / "RedData", {"version": "0.11.0"})
    (inst / ".mods" / "Leer").mkdir()
    write_meta_ini(inst / ".mods" / "Leer", {"version": "d2025.11.12.0"})
    v = w._fw_installed_versions()
    assert v == {"Codeware": "1.21.6", "RedData": "0.11.0"}


def test_zeile_zeigt_update_nur_wenn_neuer(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780), _fw("TweakXL", 4197)],
                       log_versionen={"codeware": "1.21.6", "tweakxl": "1.12.2"})
    fu.save(inst, [fu.FwResult("Codeware", 7780, "1.22.0", 11, "", [], NOW),
                   fu.FwResult("TweakXL", 4197, "1.12.2", 20, "", [], NOW)])
    a = w._build_fw_dict(_fw("Codeware", 7780), True)
    b = w._build_fw_dict(_fw("TweakXL", 4197), True)
    assert (a["version"], a["update"]) == ("1.21.6", "1.22.0")
    assert (b["version"], b["update"]) == ("1.12.2", "")
    # Nicht installiert: nie ein Update
    assert w._build_fw_dict(_fw("Codeware", 7780), False)["update"] == ""


def test_pruefung_traegt_ergebnis_ein_und_meldet(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)], log_versionen={"codeware": "1.21.6"})
    worker = SimpleNamespace(instance=inst, quiet=True, daily=True)
    w._fw_updates_worker = worker
    stats = fu.CheckStats(geprueft=1)
    w._on_fw_updates_done(worker, [fu.FwResult("Codeware", 7780, "1.22.0", 11, "", [], NOW)], stats)
    assert fu.load(inst)["Codeware"].newest == "1.22.0"
    w._settings().setValue.assert_called_once()
    zusammenfassung, eintrag = w._notification_center.add.call_args_list
    assert "Codeware 1.22.0" in zusammenfassung[0][2]
    assert eintrag[0][2] == "Codeware" and eintrag.kwargs["action"]
    zeilen = w._mod_list_view.load_frameworks.call_args[0][0]
    assert zeilen[0]["update"] == "1.22.0"


def test_still_ohne_fund_keine_glocke(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)], log_versionen={"codeware": "1.22.0"})
    worker = SimpleNamespace(instance=inst, quiet=True, daily=True)
    w._fw_updates_worker = worker
    w._on_fw_updates_done(worker, [fu.FwResult("Codeware", 7780, "1.22.0", 11, "", [], NOW)],
                          fu.CheckStats(geprueft=1))
    w._notification_center.add.assert_not_called()


def test_veraltetes_ergebnis_nach_instanzwechsel_wird_verworfen(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    worker = SimpleNamespace(instance=tmp_path / "andere", quiet=True, daily=False)
    w._fw_updates_worker = worker
    w._on_fw_updates_done(worker, [fu.FwResult("Codeware", 7780, "9", 1, "", [], NOW)],
                          fu.CheckStats(geprueft=1))
    assert fu.load(inst) == {}


def test_taeglich_nur_einmal(tmp_path):
    from datetime import date
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    w._updates_allowed = lambda: True
    w._fw_updates_check = mock.Mock()
    w._settings().value.return_value = date.today().isoformat()
    w._fw_updates_daily()
    w._fw_updates_check.assert_not_called()
    w._settings().value.return_value = "2020-01-01"
    w._fw_updates_daily()
    w._fw_updates_check.assert_called_once_with(quiet=True, daily=True)


def _archiv(tmp_path: Path, mod_id: int, file_id: int) -> Path:
    archiv = tmp_path / "Codeware-1.22.0.zip"
    archiv.write_bytes(b"x")
    Path(str(archiv) + ".meta").write_text(
        f"[General]\nmodID={mod_id}\nfileID={file_id}\n", encoding="utf-8")
    return archiv


def test_geladenes_update_wird_ohne_zweite_frage_installiert(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    w._fw_update_requests[(7780, 11)] = "Codeware"
    w._try_install_as_framework = mock.Mock(return_value=True)
    archiv = _archiv(tmp_path, 7780, 11)
    with mock.patch("anvil._mainwindow.fw_updates.QApplication.activeModalWidget",
                    return_value=None):
        w._fw_update_install_later(archiv)
    w._try_install_as_framework.assert_called_once_with(archiv, expect="Codeware")
    assert w._fw_update_requests == {}


def test_waehrend_des_spiels_wird_gewartet(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    w._fw_update_requests[(7780, 11)] = "Codeware"
    w._try_install_as_framework = mock.Mock(return_value=True)
    w._game_running = True
    with mock.patch("anvil._mainwindow.fw_updates.QTimer.singleShot") as timer:
        w._fw_update_install_later(_archiv(tmp_path, 7780, 11))
    w._try_install_as_framework.assert_not_called()
    timer.assert_called_once()
    assert w._fw_update_requests  # Auftrag bleibt


def test_fremder_download_wird_nicht_angefasst(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    w._try_install_as_framework = mock.Mock()
    with mock.patch("anvil._mainwindow.fw_updates.QTimer.singleShot") as timer:
        w._on_fw_update_download_finished(1, str(_archiv(tmp_path, 1, 2)))
    timer.assert_not_called()


def test_ohne_premium_seite_auf_und_naechste_datei_gilt(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    w._fw_update_requests[(7780, 11)] = "Codeware"
    with mock.patch("anvil._mainwindow.fw_updates.host_open_url") as url, \
            mock.patch("anvil._mainwindow.fw_updates.QMessageBox.information"):
        assert w._fw_update_download_failed("download_link:g:7780:11", "HTTP 403") is True
    url.assert_called_once()
    assert (7780, 11) not in w._fw_update_requests
    # Selbst geladen, andere Datei derselben Mod: wird als Framework-Update erkannt
    assert w._fw_update_name_for(_archiv(tmp_path, 7780, 99)) == "Codeware"
    # Gehoert nicht zu uns
    assert w._fw_update_download_failed("download_link:g:5:6", "HTTP 403") is False


def test_framework_installation_ohne_rueckfrage(tmp_path, monkeypatch):
    """expect=Name: das Update-Fenster hat schon gefragt."""
    from anvil._mainwindow import frameworks as modul
    fw = SimpleNamespace(name="Codeware", detect_installed=["x.dll"])
    temp = tmp_path / "temp"
    temp.mkdir()
    (temp / "x.dll").write_bytes(b"1")

    class _Installer:
        def __init__(self, *a, **k):
            pass

        def extract_to_temp(self, archive):
            return temp

        def install_framework(self, *a, **k):
            return {"name": "Codeware", "version": "1.22.0", "files": []}

    monkeypatch.setattr(modul, "ModInstaller", _Installer)
    monkeypatch.setattr(modul, "_path_matches", lambda game, dp: True)
    monkeypatch.setattr(modul, "Toast", mock.Mock())
    frage = mock.Mock(side_effect=AssertionError("darf nicht fragen"))
    monkeypatch.setattr(modul.QMessageBox, "question", frage)
    w = SimpleNamespace(
        _current_plugin=SimpleNamespace(is_framework_mod=lambda files: fw),
        _current_game_path=tmp_path, _current_instance_path=tmp_path,
        _current_instance_paths=SimpleNamespace(mods=tmp_path),
        _storage_blocked_notice=lambda: False,
        _after_framework_install=lambda *a: "ok", statusBar=mock.Mock(),
        _reload_mod_list=mock.Mock(),
        _fw_already_installed=lambda fw: True,
        _fw_store_root=lambda: tmp_path / ".frameworks",
    )
    ergebnis = modul._FrameworksMixin._try_install_as_framework(w, tmp_path / "a.zip", expect="Codeware")
    assert ergebnis is True
    w._reload_mod_list.assert_called_once()
    frage.assert_not_called()


# ── Oberflaeche ──────────────────────────────────────────────────────

def test_bereich_zeigt_update_spalte_und_zaehler(app):
    from anvil.widgets.mod_list import ModListView
    from anvil.core.translator import tr
    v = ModListView()
    v.load_frameworks([
        {"name": "Codeware", "version": "1.21.6", "update": "1.22.0", "installed": True},
        {"name": "TweakXL", "version": "1.12.2", "update": "", "installed": True},
    ])
    baum = v._fw_tree
    assert baum.columnCount() == 5
    assert baum.topLevelItem(0).text(4) == "→ 1.22.0"
    assert baum.topLevelItem(0).toolTip(4)
    assert baum.topLevelItem(1).text(4) == ""
    assert tr("fwupd.status_count", count=1) in v._fw_label._status
    v.deleteLater()


def test_fenster_zeigt_versionen_und_aenderungen(app):
    from anvil.dialogs.framework_update_dialog import FrameworkUpdateDialog
    from PySide6.QtWidgets import QLabel
    dlg = FrameworkUpdateDialog(None, name="Codeware", installed="1.21.6", newest="1.22.0",
                                game_version="", changelog=["1.22.0", "  • Patch 2.6"],
                                page_url="https://example.invalid")
    texte = [l.text() for l in dlg.findChildren(QLabel)]
    assert "1.21.6" in texte and "1.22.0" in texte
    from anvil.core.translator import tr
    assert tr("fwupd.game_version_unknown") in texte
    assert "Patch 2.6" in dlg._aenderungen.text()
    assert tr("fwupd.warning_title", version="") in texte
    dlg.deleteLater()


def test_fenster_passt_sich_an_und_die_warnung_bleibt_sichtbar(app):
    from anvil.dialogs.framework_update_dialog import _LOG_MAX, FrameworkUpdateDialog

    def fenster(zeilen):
        dlg = FrameworkUpdateDialog(None, name="ArchiveXL", installed="1.29.4", newest="1.29.5",
                                    game_version="2.51", changelog=["1.29.5", *zeilen],
                                    page_url="https://example.invalid")
        dlg._fit()
        werte = dlg.height(), dlg._log.height()
        assert dlg._kasten.height() - dlg._log.height() < 70, "leerer Platz um die Überschrift"
        dlg.deleteLater()
        return werte

    kurz, lang = fenster(["  • Eins"]), fenster([f"  • Zeile {i}" for i in range(80)])
    assert kurz[1] < 60 and lang[1] == _LOG_MAX
    assert kurz[0] < lang[0] < 800


def test_aenderungstext_wird_nie_als_html_gelesen():
    from anvil.dialogs.framework_update_dialog import changelog_html
    html = changelog_html(["1.2", "  • <img src=x> & mehr"], "1.2")
    assert "<img" not in html and "&lt;img src=x&gt; &amp; mehr" in html
    assert "<b>1.2</b>" not in html
    mehrere = changelog_html(["1.2", "  • a", "1.1", "  • b"], "1.2")
    assert "<b>1.2</b>" in mehrere and "<b>1.1</b>" in mehrere


@pytest.mark.parametrize("annehmen", [True, False])
def test_knoepfe_im_update_fenster(app, monkeypatch, annehmen):
    from PySide6.QtWidgets import QDialog, QPushButton
    from anvil.dialogs import framework_update_dialog as modul
    offen = []
    monkeypatch.setattr(modul, "host_open_url", offen.append)
    dlg = modul.FrameworkUpdateDialog(None, name="X", installed="1", newest="2", game_version="",
                                      changelog=[], page_url="https://example.invalid")
    dlg._seite_knopf.click()
    assert offen == ["https://example.invalid"]
    (dlg._holen if annehmen else dlg.findChild(QPushButton, "setCancelBtn")).click()
    assert (dlg.result() == QDialog.DialogCode.Accepted) is annehmen
    dlg.deleteLater()


def test_texte_in_allen_sprachen():
    dateien = list((Path(__file__).parent.parent / "anvil" / "locales").glob("*.json"))
    assert len(dateien) == 7
    de = json.loads((dateien[0].parent / "de.json").read_text(encoding="utf-8"))["fwupd"]
    for datei in dateien:
        daten = json.loads(datei.read_text(encoding="utf-8"))["fwupd"]
        assert set(daten) == set(de), datei.name
        for k, wert in de.items():
            for platz in ("{count}", "{list}", "{version}", "{name}", "{reason}"):
                assert (platz in wert) == (platz in daten[k]), (datei.name, k, platz)


def test_mod_paket_mit_fremder_nummer_zaehlt_nicht(tmp_path):
    from anvil.core.mod_metadata import write_meta_ini
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)],
                       verwaltet={"codeware": ["Paket", "Codeware"]})
    for ordner, mod_id, version in (("Paket", "999", "5.0"), ("Codeware", "7780", "1.21.6")):
        (inst / ".mods" / ordner).mkdir()
        write_meta_ini(inst / ".mods" / ordner, {"modid": mod_id, "version": version})
    assert w._fw_installed_versions() == {"Codeware": "1.21.6"}


def test_nach_dem_update_steht_die_neue_version(tmp_path):
    from anvil.core import framework_state
    from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)],
                       log_versionen={"codeware": "1.21.6"}, verwaltet={"codeware": ["Codeware"]},
                       log_zeit=1000)   # Spielstart vor dem Update
    (inst / ".mods" / "Codeware").mkdir()
    write_meta_ini(inst / ".mods" / "Codeware", {"version": "1.21.6"})
    fu.save(inst, [fu.FwResult("Codeware", 7780, "1.22.0", 11, "", [], NOW)])
    w._fw_update_requests[(7780, 11)] = "Codeware"
    w._try_install_as_framework = mock.Mock(return_value=True)
    with mock.patch("anvil._mainwindow.fw_updates.QApplication.activeModalWidget",
                    return_value=None):
        w._fw_update_install_later(_archiv(tmp_path, 7780, 11))
    assert framework_state.load(inst)["Codeware"]["version"] == "1.22.0"
    assert read_meta_ini(inst / ".mods" / "Codeware")["version"] == "1.22.0"
    assert w._build_fw_dict(_fw("Codeware", 7780), True)["update"] == ""


def test_falsches_archiv_meldet_fehler(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    w._fw_update_requests[(7780, 11)] = "Codeware"
    w._try_install_as_framework = mock.Mock(return_value=False)
    with mock.patch("anvil._mainwindow.fw_updates.QApplication.activeModalWidget",
                    return_value=None), \
            mock.patch("anvil._mainwindow.fw_updates.QMessageBox.warning") as warnung:
        w._fw_update_install_later(_archiv(tmp_path, 7780, 11))
    warnung.assert_called_once()


def test_anderes_framework_im_archiv_wird_nicht_installiert(tmp_path, monkeypatch):
    from anvil._mainwindow import frameworks as modul
    temp = tmp_path / "temp"
    temp.mkdir()
    (temp / "x.dll").write_bytes(b"1")
    installer = mock.Mock()
    installer.return_value.extract_to_temp.return_value = temp
    monkeypatch.setattr(modul, "ModInstaller", installer)
    w = SimpleNamespace(
        _current_plugin=SimpleNamespace(
            is_framework_mod=lambda files: SimpleNamespace(name="TweakXL", detect_installed=[])),
        _current_game_path=tmp_path, _current_instance_path=tmp_path,
        _current_instance_paths=SimpleNamespace(mods=tmp_path),
        _storage_blocked_notice=lambda: False,
        _fw_already_installed=lambda fw: True,
        _fw_store_root=lambda: tmp_path / ".frameworks",
    )
    assert modul._FrameworksMixin._try_install_as_framework(
        w, tmp_path / "a.zip", expect="Codeware") is False
    installer.return_value.install_framework.assert_not_called()


def test_bg3_wird_nicht_geprueft(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    w._bg3_installer = object()
    assert w._fw_updates_check(quiet=False) is False
    w._fw_refresh_panel()
    w._mod_list_view.load_frameworks.assert_not_called()


def test_nach_spielstart_gilt_das_log(tmp_path):
    """Zu hohe Seiten-Version aus .meta/Altdaten verdeckt nicht die echte."""
    from anvil.core import framework_state
    w, inst = _fenster(tmp_path, [_fw("Cyber Engine Tweaks", 107)],
                       log_versionen={"cyber engine tweaks": "1.37.1"}, log_zeit=2000)
    framework_state.set_entry(inst, "Cyber Engine Tweaks", version="1.38.1", installed_at=1000)
    assert w._fw_installed_versions() == {"Cyber Engine Tweaks": "1.37.1"}
    # Alt-Eintrag ohne Zeitstempel: ebenso das Log
    framework_state.set_entry(inst, "Cyber Engine Tweaks", installed_at=0)
    w._fw_versions_memo = None
    assert w._fw_installed_versions() == {"Cyber Engine Tweaks": "1.37.1"}


def test_nach_installation_vor_spielstart_gilt_das_neueste(tmp_path):
    from anvil.core import framework_state
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)],
                       log_versionen={"codeware": "1.21.6"}, log_zeit=1000)
    framework_state.set_entry(inst, "Codeware", version="1.22.0", installed_at=2000)
    assert w._fw_installed_versions() == {"Codeware": "1.22.0"}


def test_update_schreibt_nicht_in_fremde_pakete(tmp_path):
    from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)],
                       verwaltet={"codeware": ["Paket", "Codeware"]})
    for ordner, mod_id in (("Paket", "999"), ("Codeware", "7780")):
        (inst / ".mods" / ordner).mkdir()
        write_meta_ini(inst / ".mods" / ordner, {"modid": mod_id, "version": "5.0"})
    w._fw_mark_installed("Codeware", "1.22.0")
    assert read_meta_ini(inst / ".mods" / "Paket")["version"] == "5.0"
    assert read_meta_ini(inst / ".mods" / "Codeware")["version"] == "1.22.0"


def test_andere_datei_traegt_keine_version_ein(tmp_path):
    from anvil.core import framework_state
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    fu.save(inst, [fu.FwResult("Codeware", 7780, "1.22.0", 11, "", [], NOW)])
    w._fw_update_mod_requests[7780] = ("Codeware", __import__("time").time())
    w._try_install_as_framework = mock.Mock(return_value=True)
    with mock.patch("anvil._mainwindow.fw_updates.QApplication.activeModalWidget",
                    return_value=None):
        w._fw_update_install_later(_archiv(tmp_path, 7780, 12))   # selbst geladen, andere Datei
    w._try_install_as_framework.assert_called_once()
    assert "version" not in framework_state.load(inst).get("Codeware", {})


def test_aenderungstext_als_text_statt_liste(tmp_path):
    (tmp_path / fu.CACHE_NAME).write_text(
        '{"frameworks": {"Codeware": {"newest": "1.22.0", "changelog": "Fixes"}}}',
        encoding="utf-8")
    assert fu.load(tmp_path)["Codeware"].changelog == []


def test_kaputte_ablage_mit_falschem_aufbau(tmp_path):
    (tmp_path / fu.CACHE_NAME).write_text('{"frameworks": [1, 2]}', encoding="utf-8")
    assert fu.load(tmp_path) == {}
    (tmp_path / fu.CACHE_NAME).write_text('[]', encoding="utf-8")
    assert fu.load(tmp_path) == {}


def test_teilweise_gescheitert_wird_gemeldet(tmp_path):
    from anvil.core.translator import tr
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)])
    w._fw_updates_report(SimpleNamespace(quiet=False, instance=inst),
                         fu.CheckStats(geprueft=1, fehler=["TweakXL: HTTP 500"]))
    text = w.statusBar().showMessage.call_args[0][0]
    assert tr("fwupd.some_failed", count=1) in text
    # Welches Framework scheiterte, steht im Protokoll
    assert any("TweakXL: HTTP 500" in c[0][1] for c in w._log_panel.add_log.call_args_list)


def test_glocke_oeffnet_das_update_fenster(tmp_path):
    w, inst = _fenster(tmp_path, [_fw("Codeware", 7780)], log_versionen={"codeware": "1.21.6"})
    fu.save(inst, [fu.FwResult("Codeware", 7780, "1.22.0", 11, "", [], NOW)])
    w._fw_update_get = mock.Mock()
    for _ in range(3):   # dreimal von Hand geprueft: trotzdem nur ein Eintrag
        w._fw_updates_report(SimpleNamespace(quiet=False, instance=inst), fu.CheckStats(geprueft=1))
    aktionen = [c.kwargs.get("action") for c in w._notification_center.add.call_args_list
                if c.kwargs.get("action")]
    assert len(aktionen) == 1
    aktionen[0]()
    assert w._fw_update_get.call_args[0][0]["name"] == "Codeware"
    # Inzwischen deinstalliert: kein Fenster, keine Neuinstallation
    w._fw_update_get.reset_mock()
    w._current_plugin.get_installed_frameworks = lambda: []
    aktionen[0]()
    w._fw_update_get.assert_not_called()


def test_framework_installation_leert_den_versions_merker(tmp_path):
    from anvil._mainwindow import frameworks as modul
    w = SimpleNamespace(_fw_versions_memo=("x", 0, {}), _current_instance_path=tmp_path,
                        _sync_framework_mod_folders=lambda *a: [], _log_panel=mock.Mock(),
                        _fw_store_root=lambda: tmp_path / ".frameworks")
    modul._FrameworksMixin._after_framework_install(
        w, SimpleNamespace(name="Codeware"), {"name": "Codeware", "version": "1.22.0"}, True)
    assert w._fw_versions_memo is None
    from anvil.core import framework_state
    assert framework_state.load(tmp_path)["Codeware"]["installed_at"] > 0


def test_gescheiterte_installation_mit_expect_ist_false(tmp_path, monkeypatch):
    from anvil._mainwindow import frameworks as modul
    temp = tmp_path / "temp"
    temp.mkdir()
    (temp / "x.dll").write_bytes(b"1")
    installer = mock.Mock()
    installer.return_value.extract_to_temp.return_value = temp
    installer.return_value.install_framework.return_value = None
    monkeypatch.setattr(modul, "ModInstaller", installer)
    monkeypatch.setattr(modul, "_path_matches", lambda game, dp: True)
    w = SimpleNamespace(
        _current_plugin=SimpleNamespace(
            is_framework_mod=lambda files: SimpleNamespace(name="Codeware", detect_installed=["x"])),
        _current_game_path=tmp_path, _current_instance_path=tmp_path,
        _current_instance_paths=SimpleNamespace(mods=tmp_path),
        _storage_blocked_notice=lambda: False,
        _fw_already_installed=lambda fw: True,
        _fw_store_root=lambda: tmp_path / ".frameworks",
    )
    assert modul._FrameworksMixin._try_install_as_framework(
        w, tmp_path / "a.zip", expect="Codeware") is False
