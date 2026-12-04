"""Hängengebliebenes Overlay beim Start, sichtbare Warnung nach dem Spiel."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from anvil.core.mod_deployer import DeployResult
from anvil.core.translator import tr
from anvil.mainwindow import MainWindow


def _fenster(instances: Path, game: Path) -> Any:
    return SimpleNamespace(
        instance_manager=SimpleNamespace(
            list_instances=lambda: [{"name": "CP"}],
            instances_path=lambda: instances,
            load_instance=lambda _n: {"game_path": str(game)},
        ),
        plugin_loader=SimpleNamespace(get_game=lambda _s: None),
    )


def test_start_nimmt_eine_hängengebliebene_schicht_ab(tmp_path: Path) -> None:
    from anvil.core.overlay_deployer import OverlayDeployer

    instance, game = tmp_path / "CP", tmp_path / "Spiel"
    (instance / ".overlay").mkdir(parents=True)
    game.mkdir()
    (instance / OverlayDeployer.MANIFEST_NAME).write_text("{}", encoding="utf-8")
    gerufen: list[Path] = []

    def purge(self):
        gerufen.append(self._instance_path)
        return DeployResult()

    with mock.patch.object(OverlayDeployer, "purge", purge):
        MainWindow._crash_recovery_purge(_fenster(tmp_path, game))

    assert gerufen == [instance]


def test_ohne_overlay_reste_kein_abräumen(tmp_path: Path) -> None:
    from anvil.core.overlay_deployer import OverlayDeployer

    (tmp_path / "CP").mkdir()
    (tmp_path / "Spiel").mkdir()
    with mock.patch.object(OverlayDeployer, "purge") as purge:
        MainWindow._crash_recovery_purge(_fenster(tmp_path, tmp_path / "Spiel"))
    purge.assert_not_called()


class _Fenster:
    _purge_after_game = MainWindow._purge_after_game

    def __init__(self, overlay: bool, ergebnis):
        self._game_panel = SimpleNamespace(_use_overlay=overlay,
                                           silent_purge=lambda: ergebnis)

    def keeps_mods_deployed(self):
        return False

    def _log_game_dir_state(self, _phase):
        pass

    def _store_profile_settings(self, _purge):
        pass


def _hängt() -> DeployResult:
    ergebnis = DeployResult(success=False, overlay_still_mounted=True)
    ergebnis.errors.append("busy")
    return ergebnis


def test_warnung_wenn_die_schicht_nach_dem_spiel_hängt() -> None:
    # Auch im Symlink-Betrieb: eine Rest-Schicht vom Umschalten während des Spiels
    for overlay in (True, False):
        with mock.patch("anvil._mainwindow.game_start.QMessageBox") as box:
            _Fenster(overlay, _hängt())._purge_after_game()
        box.warning.assert_called_once()
        assert box.warning.call_args[0][2] == tr("overlay.after_game_failed", detail="busy")


def test_keine_warnung_ohne_hängende_schicht() -> None:
    anderer_fehler = DeployResult(success=False)
    anderer_fehler.errors.append("Datei gesperrt")
    with mock.patch("anvil._mainwindow.game_start.QMessageBox") as box:
        _Fenster(True, DeployResult())._purge_after_game()
        _Fenster(True, anderer_fehler)._purge_after_game()
    box.warning.assert_not_called()


def test_start_sagt_es_wenn_die_schicht_hängen_bleibt(tmp_path: Path) -> None:
    from anvil.core.overlay_deployer import OverlayDeployer

    (tmp_path / "CP" / ".overlay").mkdir(parents=True)
    (tmp_path / "Spiel").mkdir()
    (tmp_path / "CP" / OverlayDeployer.MANIFEST_NAME).write_text("{}", encoding="utf-8")
    später: list = []
    with mock.patch.object(OverlayDeployer, "purge", lambda self: _hängt()), \
            mock.patch("anvil._mainwindow.instances.QTimer") as timer, \
            mock.patch("PySide6.QtWidgets.QMessageBox") as box:
        timer.singleShot.side_effect = lambda _ms, f: später.append(f)
        MainWindow._crash_recovery_purge(_fenster(tmp_path, tmp_path / "Spiel"))
        box.warning.assert_not_called()
        assert len(später) == 1
        später[0]()
    assert box.warning.call_args[0][2] == tr("overlay.leftover_failed", name="CP", detail="busy")


def test_alter_helfer_wird_beim_start_angesagt(monkeypatch) -> None:
    from PySide6.QtWidgets import QApplication, QMessageBox, QWidget
    from anvil.core import overlay_mount
    from anvil.core._overlay_helper import HELPER_VERSION
    from anvil.widgets.overlay_helper_check import warn_old_helper

    _app = QApplication.instance() or QApplication([])
    fenster = QWidget()
    eingerichtet: list[int] = []
    monkeypatch.setattr(overlay_mount, "install_polkit_rule",
                        lambda *a: eingerichtet.append(1) or (True, ""))
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)

    for version in (None, HELPER_VERSION):
        monkeypatch.setattr(overlay_mount, "system_helper_version", lambda v=version: v)
        assert warn_old_helper(fenster) is None

    monkeypatch.setattr(overlay_mount, "system_helper_version", lambda: 0)
    box = warn_old_helper(fenster)
    assert box is not None and box.text() == tr("overlay.old_helper_warning")
    neu = next(k for k in box.buttons() if k.text() == tr("settings.overlay_polkit_renew"))
    neu.click()
    assert eingerichtet == [1]
    fenster.deleteLater()



def test_instanzwechsel_sagt_es_wenn_die_schicht_hängt() -> None:
    gehoben: list[str] = []
    fenster: Any = SimpleNamespace(
        _game_running=False,
        _game_panel=SimpleNamespace(is_game_running=lambda: False,
                                    silent_purge=lambda: _hängt()),
        instance_manager=SimpleNamespace(current_instance=lambda: "Cyberpunk"),
        _lift_keep_deployed=gehoben.append,
    )
    sofort = mock.patch("anvil._mainwindow.instances.QTimer.singleShot",
                        side_effect=lambda ms, f: f())
    with mock.patch("PySide6.QtWidgets.QMessageBox") as box, sofort:
        MainWindow._purge_on_leave(fenster, "Skyrim")
    box.warning.assert_called_once()
    assert box.warning.call_args[0][2] == tr(
        "overlay.leftover_failed", name="Cyberpunk", detail="busy")
    assert gehoben == ["Cyberpunk"]

    fenster._game_panel.silent_purge = lambda: DeployResult()
    with mock.patch("PySide6.QtWidgets.QMessageBox") as box, sofort:
        MainWindow._purge_on_leave(fenster, "Skyrim")
    box.warning.assert_not_called()
