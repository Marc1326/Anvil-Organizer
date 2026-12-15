"""Spielstart mit REDmod darf nicht ohne Mods weiterlaufen.

Scheitert der Deploy (z. B. das Overlay laesst sich nicht einhaengen),
startete das Spiel trotzdem -- ohne Mods und ohne Meldung.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest import mock

from anvil.core import overlay_mount
from anvil.widgets.game_panel import GamePanel


def _panel(deploy_ok: bool | None, started: list) -> Any:
    ergebnis = None if deploy_ok is None else SimpleNamespace(
        success=deploy_ok, errors=[] if deploy_ok else ["mount failed"])
    return SimpleNamespace(
        _selected_exe_index=0,
        _executables=[{"binary": "bin/x64/Cyberpunk2077.exe"}],
        _current_plugin=SimpleNamespace(),
        silent_deploy=lambda: ergebnis,
        _needs_redmod_deploy=lambda _plugin: True,
        confirm_start_while_running=lambda: True,
        _run_redmod_deploy_then_launch=lambda *a: started.append(a),
    )


def test_gescheiterter_deploy_startet_redmod_und_spiel_nicht():
    started: list = []
    with mock.patch("anvil.widgets._game_panel.launch.QMessageBox.warning") as warn:
        GamePanel._on_start_clicked(_panel(False, started))
    assert started == []
    warn.assert_called_once()
    assert "mount failed" in warn.call_args.args[2]


def test_ohne_deploy_ergebnis_startet_nichts():
    started: list = []
    with mock.patch("anvil.widgets._game_panel.launch.QMessageBox.warning") as warn:
        GamePanel._on_start_clicked(_panel(None, started))
    assert started == []
    warn.assert_called_once()


def test_geglueckter_deploy_startet_weiter():
    started: list = []
    with mock.patch("anvil.widgets._game_panel.launch.QMessageBox.warning") as warn:
        GamePanel._on_start_clicked(_panel(True, started))
    assert len(started) == 1
    warn.assert_not_called()


def test_pkexec_bekommt_eine_gueltige_shell():
    # pkexec lehnt ab, wenn $SHELL nicht in /etc/shells steht (z. B. /usr/sbin/zsh)
    assert "SHELL=/bin/sh" in overlay_mount._ALS_ROOT
    assert overlay_mount._ALS_ROOT.index("SHELL=/bin/sh") < overlay_mount._ALS_ROOT.index("pkexec")
