"""Experiment-Schild in der oberen Leiste: nur mit ANVIL_EXPERIMENT."""

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

from anvil.widgets.toolbar import create_toolbar


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _schild(classic):
    fenster = QMainWindow()
    bar = create_toolbar(fenster, classic=classic)
    return fenster, bar.findChild(QLabel, "experimentMark")


@pytest.mark.parametrize("classic", [True, False])
def test_schild_mit_schalter(app, monkeypatch, classic):
    monkeypatch.setenv("ANVIL_EXPERIMENT", "1")
    _fenster, mark = _schild(classic)
    assert mark is not None
    assert mark.font().bold()


@pytest.mark.parametrize("classic", [True, False])
def test_kein_schild_ohne_schalter(app, monkeypatch, classic):
    monkeypatch.delenv("ANVIL_EXPERIMENT", raising=False)
    _fenster, mark = _schild(classic)
    assert mark is None


@pytest.mark.parametrize("experiment", [True, False])
def test_experiment_startet_kein_steam(monkeypatch, experiment):
    """Ein zweites Steam mit demselben Konto meldet das echte ab."""
    from types import SimpleNamespace
    from anvil.widgets._game_panel import launch
    from anvil.widgets.game_panel import GamePanel
    if experiment:
        monkeypatch.setenv("ANVIL_EXPERIMENT", "1")
    else:
        monkeypatch.delenv("ANVIL_EXPERIMENT", raising=False)
    meldungen, ablauf = [], []
    monkeypatch.setattr(launch, "QMessageBox", SimpleNamespace(
        information=lambda *a: meldungen.append(a[2])))
    plugin = SimpleNamespace(GameSteamId=1091500, GameBinary="spiel.exe",
                             detectedStore=lambda: "steam")
    panel = SimpleNamespace(
        _selected_exe_index=0, _executables=[{"binary": "spiel.exe"}], _current_plugin=plugin,
        confirm_start_while_running=lambda: True,
        _needs_redmod_deploy=lambda _p: False,
        _predeploy_hook=lambda _g: ablauf.append("deploy") or True,
        _do_launch=lambda *a: ablauf.append("start"))
    panel._steam_blocked_in_experiment = (
        lambda *a: GamePanel._steam_blocked_in_experiment(panel, *a))
    GamePanel._on_start_clicked(panel)
    assert ablauf == ([] if experiment else ["deploy", "start"])
    assert len(meldungen) == (1 if experiment else 0)
    # Werkzeuge laufen über Proton, nicht über Steam
    assert not GamePanel._steam_blocked_in_experiment(panel, plugin, "werkzeug.exe")
