"""Einstellungen: Profil-Modus (drei Knöpfe) und der Bereich „Cyberpunk“."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from anvil.core.profile_mode import MODE_MULTI, MODE_NORMAL, MODE_SEPARATE
from anvil.widgets.settings_dialog import SettingsDialog
from tests.test_settings_overlay_options import _InstanceManager

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class _Loader:
    def __init__(self, plugin):
        self._plugin = plugin

    def get_game(self, _short):
        return self._plugin

    def all_plugins(self):
        return []

    def plugin_count(self):
        return 0

    def installed_count(self):
        return 0


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make(app, monkeypatch, tmp_path: Path):
    ini = tmp_path / "settings.ini"
    monkeypatch.setattr(SettingsDialog, "_settings",
                        staticmethod(lambda: QSettings(str(ini), QSettings.Format.IniFormat)))
    monkeypatch.setattr(SettingsDialog, "load_api_key", staticmethod(lambda: ""))
    monkeypatch.setattr("anvil.core.overlay_deployer.environment_problems", lambda _u, _g: [])
    offen = []

    def create(data: dict, plugin=None):
        (tmp_path / "game").mkdir(exist_ok=True)
        base = {"game_path": str(tmp_path / "game"), "use_overlay": True,
                "path_overwrite_directory": str(tmp_path / "ow"),
                "game_short_name": "cyberpunk2077"}
        manager = _InstanceManager(tmp_path / f"inst{len(offen)}", {**base, **data})
        loader = _Loader(plugin) if plugin is not None else None
        dlg = SettingsDialog(plugin_loader=loader, instance_manager=manager)
        offen.append(dlg)
        return dlg, manager

    yield create
    for d in offen:
        d.close()


CP = SimpleNamespace(GameModsInSeveralProfiles=True, has_plugins_txt=lambda: False)
SKY = SimpleNamespace(GameModsInSeveralProfiles=True, has_plugins_txt=lambda: True)


def test_modus_wird_angezeigt(make):
    dlg, _ = make({"separate_profiles": "true", "use_main_profile": "false"}, CP)
    assert dlg._selected_mode() == MODE_SEPARATE
    dlg, _ = make({"separate_profiles": "true"}, CP)
    assert dlg._selected_mode() == MODE_MULTI


def test_mehrere_profile_gesperrt_ohne_unterstuetzung(make):
    dlg, _ = make({"separate_profiles": "true", "game_short_name": "skyrimse"}, SKY)
    assert not dlg._mode_radios[MODE_MULTI].isEnabled()
    # Stand noch vom Standard „multi“ da: angezeigt wird „Getrennte Profile“
    assert dlg._selected_mode() == MODE_SEPARATE


def test_kleiderschrank_und_koerper_haengen_am_modus(make):
    dlg, _ = make({"separate_profiles": "false"}, CP)
    assert not dlg._cb_wardrobe.isEnabled() and not dlg._cb_body.isEnabled()
    dlg._mode_radios[MODE_MULTI].setChecked(True)
    assert dlg._cb_wardrobe.isEnabled() and dlg._cb_body.isEnabled()
    dlg._cb_wardrobe.setChecked(False)
    assert not dlg._cb_body.isEnabled()


def test_moduswechsel_fragt_sichert_und_speichert(make, monkeypatch, tmp_path):
    dlg, manager = make({"separate_profiles": "true"}, CP)
    profile = manager.instances_path() / "Test" / ".profiles" / "Default"
    profile.mkdir(parents=True)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    dlg._mode_radios[MODE_SEPARATE].setChecked(True)
    dlg._cb_body.setChecked(False)
    dlg.accept()
    assert manager.saved["separate_profiles"] is True
    assert manager.saved["use_main_profile"] is False
    assert manager.saved["use_body_management"] is False
    sicherungen = list((manager.instances_path() / "Test" / ".backups").glob("profil-modus-*"))
    assert len(sicherungen) == 1 and (sicherungen[0] / "profiles" / "Default").is_dir()


def test_abbrechen_speichert_nichts(make, monkeypatch):
    dlg, manager = make({"separate_profiles": "true"}, CP)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Cancel)
    dlg._mode_radios[MODE_NORMAL].setChecked(True)
    dlg.accept()
    assert manager.saved is None


def test_gleicher_modus_fragt_nicht(make, monkeypatch):
    dlg, manager = make({"separate_profiles": "true"}, CP)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: pytest.fail("gefragt"))
    dlg.accept()
    assert manager.saved["use_main_profile"] is True


def test_lokale_spielstaende_sind_weg(make):
    dlg, _ = make({}, CP)
    assert not hasattr(dlg, "_cb_local_saves")


def _reiter(dlg) -> list[str]:
    return [dlg._tabs.tabText(i) for i in range(dlg._tabs.count())]


def test_cyberpunk_hat_eigenen_reiter(make):
    from anvil.core.translator import tr
    dlg, _ = make({"separate_profiles": "true"}, CP)
    namen = _reiter(dlg)
    assert namen[-1] == tr("settings.cyberpunk_group")
    cp_seite = dlg._tabs.widget(len(namen) - 1)
    allgemein = dlg._tabs.widget(0)
    assert cp_seite.isAncestorOf(dlg._cb_wardrobe)
    assert cp_seite.isAncestorOf(dlg._cb_body)
    assert not allgemein.isAncestorOf(dlg._cb_wardrobe)


def test_anderes_spiel_ohne_cyberpunk_reiter(make):
    from anvil.core.translator import tr
    dlg, _ = make({"separate_profiles": "true", "game_short_name": "skyrimse"}, SKY)
    assert tr("settings.cyberpunk_group") not in _reiter(dlg)
    assert dlg._cb_wardrobe.parent() is None
