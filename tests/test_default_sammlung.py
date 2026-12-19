"""Default als Mod-Sammlung: bei getrennten Profilen startet Anvil damit nicht.

Default sammelt dann alle Mods und teilt sie an die Spielprofile aus. Wer
damit spielt, lädt alles auf einmal -- Marc ist das mit Cyberpunk passiert.
Ohne getrennte Profile ist Default ein ganz normales Profil.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from anvil.mainwindow import MainWindow
from tests.kopplung_attrappe import ohne_kopplung


def _fenster(profil: str = "Default", getrennt: bool = True, keep: bool = False):
    panel = mock.MagicMock()
    panel.has_deployment.return_value = True
    panel.is_game_running.return_value = False
    panel.game_state.return_value = "stopped"
    panel.take_forced_launch.return_value = False
    panel.silent_purge.return_value = SimpleNamespace(success=True, errors=[])
    panel.silent_deploy.return_value = SimpleNamespace(success=True, errors=[])
    w = SimpleNamespace(
        _game_panel=panel,
        _game_running=False,
        _redeploy_timer=mock.MagicMock(),
        _current_instance_path=Path("/tmp/inst"),
        _current_profile_path=Path("/tmp/inst/.profiles") / profil,
        _bg3_installer=None,
        _separation_on=lambda: getrennt,
        keeps_mods_deployed=lambda: keep,
        _log_game_dir_state=lambda *_a: None,
    )
    w._default_is_collection = lambda: MainWindow._default_is_collection(w)
    w._default_launch_blocked = lambda: MainWindow._default_launch_blocked(w)
    return ohne_kopplung(w), panel


@pytest.mark.parametrize("profil, getrennt, gesperrt", [
    ("Default", True, True),
    ("Default", False, False),   # ohne Trennung ein normales Profil
    ("Vanilla", True, False),
])
def test_wann_default_die_sammlung_ist(profil, getrennt, gesperrt):
    w, _ = _fenster(profil, getrennt)
    assert MainWindow._default_is_collection(w) is gesperrt


def test_start_mit_der_sammlung_wird_verweigert():
    w, panel = _fenster()
    with mock.patch("anvil._mainwindow.game_start.QMessageBox.information") as info:
        ergebnis = MainWindow._predeploy_for_launch(w, "game_start")
    # None: Grund ist gemeldet, keine zweite Fehlermeldung
    assert ergebnis is None
    info.assert_called_once()
    panel.silent_purge.assert_not_called()
    panel.silent_deploy.assert_not_called()


def test_spielprofil_startet_wie_bisher():
    w, panel = _fenster("Vanilla")
    w._sync_separator_deploy_paths = lambda: None
    w._sync_keep_file_name_mods = lambda: None
    w._swap_profile_settings = lambda *a, **k: None
    with mock.patch("anvil._mainwindow.game_start.QMessageBox.information") as info:
        ergebnis = MainWindow._predeploy_for_launch(w, "game_start")
    assert ergebnis is True
    info.assert_not_called()
    panel.silent_deploy.assert_called_once()


# ── Start-Knopf: die Sperre greift vor REDmod und allen Deploy-Zweigen ──

def test_start_knopf_fragt_zuerst_die_sperre():
    from anvil.widgets._game_panel.launch import _LaunchMixin
    panel = SimpleNamespace(
        _selected_exe_index=0,
        _executables=[{"name": "Cyberpunk", "binary": "bin/x64/Cyberpunk2077.exe"}],
        _launch_guard=lambda: False,
        confirm_start_while_running=mock.Mock(return_value=True),
        _needs_redmod_deploy=mock.Mock(return_value=True),
        silent_deploy=mock.Mock(),
    )
    _LaunchMixin._on_start_clicked(panel)
    panel.confirm_start_while_running.assert_not_called()
    panel._needs_redmod_deploy.assert_not_called()
    panel.silent_deploy.assert_not_called()


def test_start_knopf_ohne_sperre_laeuft_weiter():
    from anvil.widgets._game_panel.launch import _LaunchMixin
    panel = SimpleNamespace(
        _selected_exe_index=0,
        _executables=[{"name": "Cyberpunk", "binary": "x.exe"}],
        _launch_guard=lambda: True,
        confirm_start_while_running=mock.Mock(return_value=False),
    )
    _LaunchMixin._on_start_clicked(panel)
    panel.confirm_start_while_running.assert_called_once()


# ── Mods im Spielordner lassen: die Sammlung kommt nicht ins Spiel ──

def test_dauer_deploy_legt_die_sammlung_nicht_aus():
    w, panel = _fenster(keep=True)
    MainWindow._do_redeploy(w)
    panel.silent_purge.assert_called_once()
    panel.silent_deploy.assert_not_called()


def test_dauer_deploy_im_spielprofil_wie_bisher():
    w, panel = _fenster("Vanilla", keep=True)
    MainWindow._do_redeploy(w)
    panel.silent_deploy.assert_called_once()


def test_schliessen_legt_die_sammlung_nicht_aus():
    w, panel = _fenster(keep=True)
    panel.has_deployment.return_value = False
    MainWindow._purge_on_close(w)
    panel.silent_deploy.assert_not_called()


def test_dauer_deploy_einschalten_in_der_sammlung(monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    w, panel = _fenster(keep=True)
    w.set_keeps_mods_deployed = mock.Mock()
    monkeypatch.setattr("anvil._mainwindow.game_start.QMessageBox.warning",
                        lambda *a, **k: QMessageBox.StandardButton.Ok)
    MainWindow._apply_keep_deployed_change(w, was_keeping=False)
    panel.silent_deploy.assert_not_called()


def test_texte_in_allen_sprachen():
    import json
    for datei in (Path(__file__).parent.parent / "anvil" / "locales").glob("*.json"):
        teil = json.loads(datei.read_text(encoding="utf-8"))["game_panel"]
        assert teil.get("default_blocked_title"), datei.name
        assert teil.get("default_blocked_text"), datei.name


def test_schliessen_in_der_sammlung_raeumt_auf():
    w, panel = _fenster(keep=True)
    panel.has_deployment.return_value = True
    MainWindow._purge_on_close(w)
    panel.silent_purge.assert_called_once()
    panel.silent_deploy.assert_not_called()


# ── Werkzeuge: erst die Sperre, dann die Frage „Spiel läuft“ ──

def test_proton_werkzeug_wird_gesperrt(tmp_path, monkeypatch):
    w, panel = _fenster()
    monkeypatch.setattr("anvil.widgets.proton_tools_dialog.load_proton_tools",
                        lambda _p: [{"exe_path": "C:/tool.exe"}])
    with mock.patch("anvil._mainwindow.game_start.QMessageBox.information") as info:
        MainWindow._run_proton_tool(w, 0)
    info.assert_called_once()
    panel.confirm_start_while_running.assert_not_called()
    panel.run_with_proton.assert_not_called()


def test_eigenes_programm_wird_gesperrt():
    w, panel = _fenster()
    with mock.patch("anvil._mainwindow.game_start.QMessageBox.information") as info:
        MainWindow._on_custom_tool_start(w, "/x/tool.exe", [], "/x", True)
    info.assert_called_once()
    panel.confirm_start_while_running.assert_not_called()
    panel.run_with_proton.assert_not_called()


# ── Dieselbe Instanz neu laden (OK in den Einstellungen) ──

def _instanz_fenster(aktuell: str, keep: bool):
    w = SimpleNamespace(
        instance_manager=SimpleNamespace(current_instance=lambda: aktuell,
                                         set_current_instance=mock.Mock()),
        keeps_mods_deployed=lambda: keep,
        _teardown_current_instance=mock.Mock(),
        _apply_instance=mock.Mock(return_value=True),
        _do_redeploy=mock.Mock(),
    )
    return w


def test_gleiche_instanz_behaelt_den_dauer_modus():
    w = _instanz_fenster("Cyberpunk 2077", keep=True)
    MainWindow.switch_instance(w, "Cyberpunk 2077")
    w._teardown_current_instance.assert_called_once_with(next_instance="Cyberpunk 2077")
    w._do_redeploy.assert_called_once()


def test_spielwechsel_rollt_nicht_neu_aus():
    w = _instanz_fenster("Cyberpunk 2077", keep=True)
    MainWindow.switch_instance(w, "Skyrim")
    w._do_redeploy.assert_not_called()


def test_abbau_hebt_dauer_modus_nur_beim_spielwechsel_auf():
    for ziel, aufgehoben in (("Cyberpunk 2077", False), ("Skyrim", True)):
        panel = mock.MagicMock()
        panel.is_game_running.return_value = False
        w = SimpleNamespace(
            _redeploy_timer=mock.MagicMock(), _fw_query_queue=[], _fw_query_active=False,
            _updates_stop=mock.Mock(), _update_batch_abort=mock.Mock(),
            _fw_updates_stop=mock.Mock(), _crash_help_stop=mock.Mock(), _game_patch_stop=mock.Mock(),
            _wardrobe_instance_changed=mock.Mock(),
            _fw_update_requests={}, _fw_update_mod_requests={},
            _collection_abort=mock.Mock(),
            _update_requests={}, _update_mod_requests={},
            _game_panel=panel,
            _current_instance_path=None, _game_running=False,
            instance_manager=SimpleNamespace(current_instance=lambda: "Cyberpunk 2077"),
            _lift_keep_deployed=mock.Mock(),
            _mod_list_view=mock.MagicMock(),
            _close_missing_windows=mock.Mock(),
        )
        w._purge_on_leave = lambda n, w=w: MainWindow._purge_on_leave(w, n)
        try:
            MainWindow._teardown_current_instance(w, next_instance=ziel)
        except AttributeError:
            pass  # spaetere Schritte brauchen mehr Fenster -- hier zaehlt Schritt 4
        assert w._lift_keep_deployed.called is aufgehoben, ziel
