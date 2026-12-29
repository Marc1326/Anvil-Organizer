"""Mod-Handy: startet nur mit Cyberpunk und nur, wenn es eingerichtet ist; Anvil meldet den Zustand."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from anvil._mainwindow import phone_helper as window_part
from anvil.core import phone_helper as core

LOCALES = Path(core.__file__).parents[1] / "locales"


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "anvil_base_paths", lambda: SimpleNamespace(base=tmp_path))
    gerufen = []
    prozess = SimpleNamespace(code=None, gewartet=[])
    prozess.poll = lambda: prozess.code
    prozess.wait = lambda timeout: prozess.gewartet.append(timeout)
    monkeypatch.setattr(core, "host_popen", lambda cmd, **k: gerufen.append(cmd) or prozess)
    (tmp_path / "handy").mkdir()
    (tmp_path / "handy" / "handy.py").write_text("")
    return SimpleNamespace(pfad=tmp_path / "handy", gerufen=gerufen, prozess=prozess)


class _Uhr:
    def __init__(self, *_):
        self.an = False
        self.timeout = SimpleNamespace(connect=lambda f: None)

    def setInterval(self, ms):
        pass

    def start(self):
        self.an = True

    def stop(self):
        self.an = False


@pytest.fixture
def fenster(ordner, tmp_path, monkeypatch):
    monkeypatch.setattr(window_part, "QTimer", _Uhr)
    monkeypatch.setattr(window_part, "tr", lambda key, **w: f"{key}|{w.get('reason', '')}")
    f = window_part._PhoneHelperMixin()
    f.toasts = []
    monkeypatch.setattr(window_part, "Toast", lambda parent, text, duration: parent.toasts.append(text))
    f._current_plugin = SimpleNamespace(GameShortName="cyberpunk2077", GameBinary="Spiel.exe", GameLauncher="Vor.exe",
                                        protonPrefix=lambda: tmp_path / "1091500" / "pfx")
    f._current_game_path = tmp_path / "Cyberpunk 2077"
    f._game_panel = SimpleNamespace(launched_binary="")
    return f


def _zustand(ordner, lauf, zustand, grund=""):
    (ordner.pfad / "status.json").write_text(json.dumps({"lauf": lauf, "zustand": zustand, "grund": grund}))


def test_start_uebergibt_spiel_und_proton_ordner(fenster, ordner, tmp_path):
    fenster._phone_game_started()
    (cmd,) = ordner.gerufen
    assert cmd[-4:] == [str(ordner.pfad / "handy.py"), "start",
                        str(tmp_path / "Cyberpunk 2077"), str(tmp_path / "1091500")]
    assert f"HANDY_LAUF={fenster._phone_run}" in cmd
    assert fenster._phone_timer.an


def test_anderes_spiel_startet_nichts(fenster, ordner):
    fenster._current_plugin.GameShortName = "skyrimspecialedition"
    fenster._phone_game_started()
    assert ordner.gerufen == []


@pytest.mark.parametrize("programm, startet", [("", 1), ("Spiel.exe", 1), ("Vor.exe", 1), ("tools/redMod.exe", 0)])
def test_werkzeug_ist_nicht_das_spiel(fenster, ordner, programm, startet):
    fenster._game_panel.launched_binary = programm
    fenster._phone_game_started()
    assert len(ordner.gerufen) == startet


@pytest.mark.parametrize("zuletzt, text", [
    ("", "toast.phone_failed"), ("wartet", "toast.phone_failed"), ("laeuft", "toast.phone_lost")])
def test_skript_weg_ohne_abschied(fenster, ordner, zuletzt, text):
    fenster._phone_game_started()
    if zuletzt:
        _zustand(ordner, fenster._phone_run, zuletzt)
        fenster._phone_poll()
    ordner.prozess.code = 127
    fenster._phone_poll()
    assert fenster.toasts[-1].startswith(text) and not fenster._phone_timer.an


def test_aufraeumen_vor_dem_abhaengen_wartet_kurz(fenster, ordner):
    fenster._phone_clean_up()
    assert ordner.gerufen[0][-1] == "zurueck" and ordner.prozess.gewartet == [window_part.CLEAN_UP_S]
    fenster._current_plugin.GameShortName = "witcher3"
    fenster._phone_clean_up()
    assert len(ordner.gerufen) == 1


def test_ohne_proton_ordner_startet_nichts(fenster, ordner):
    fenster._current_plugin.protonPrefix = lambda: None
    fenster._phone_game_started()
    assert ordner.gerufen == []


def test_nicht_eingerichtet_startet_nichts(fenster, ordner):
    (ordner.pfad / "handy.py").unlink()
    fenster._phone_game_started()
    core.clean_up()
    assert ordner.gerufen == [] and fenster.toasts == []


def test_startfehler_wird_gemeldet(fenster, monkeypatch):
    def kaputt(*a, **k):
        raise OSError("kein python3")
    monkeypatch.setattr(core, "host_popen", kaputt)
    fenster._phone_game_started()
    assert fenster.toasts == ["toast.phone_failed|kein python3"]


def test_meldungen_einmal_und_am_ende_schluss(fenster, ordner):
    fenster._phone_game_started()
    for zustand in ("wartet", "laeuft", "laeuft", "ende"):
        _zustand(ordner, fenster._phone_run, zustand)
        fenster._phone_poll()
    assert fenster.toasts == ["toast.phone_running|", "toast.phone_ended|"]
    assert not fenster._phone_timer.an


def test_fehler_nennt_den_grund(fenster, ordner):
    fenster._phone_game_started()
    _zustand(ordner, fenster._phone_run, "fehler", "Proton fehlt")
    fenster._phone_poll()
    assert fenster.toasts == ["toast.phone_failed|Proton fehlt"] and not fenster._phone_timer.an


def test_mod_aus_bleibt_still(fenster, ordner):
    fenster._phone_game_started()
    _zustand(ordner, fenster._phone_run, "aus", "Mod ist nicht an")
    fenster._phone_poll()
    assert fenster.toasts == [] and not fenster._phone_timer.an


def test_alter_zustand_und_kaputte_datei_zaehlen_nicht(fenster, ordner):
    _zustand(ordner, "gestern", "laeuft")
    fenster._phone_game_started()
    fenster._phone_poll()
    for text in ("{", "[1]"):
        (ordner.pfad / "status.json").write_text(text)
        fenster._phone_poll()
    assert fenster.toasts == [] and fenster._phone_timer.an


@pytest.mark.parametrize("datei", sorted(LOCALES.glob("*.json")), ids=lambda p: p.stem)
def test_texte_in_allen_sprachen(datei):
    toast = json.loads(datei.read_text(encoding="utf-8"))["toast"]
    assert "F10" in toast["phone_running"] and toast["phone_ended"] and toast["phone_no_answer"]
    assert "{reason}" in toast["phone_failed"] and "{reason}" in toast["phone_lost"]
