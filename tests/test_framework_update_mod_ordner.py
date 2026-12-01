"""Framework-Update zieht den Mod-Ordner nach (Marc 01.12.2026).

ArchiveXL wurde aktualisiert, das neue landete nur im Spielordner. Im
Mod-Ordner blieb 1.26.3 -- und OverlayFS legt den Mod-Ordner ueber den
Spielordner: im Spiel lief weiter die alte Version, ohne Rueckmeldung.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

import anvil._mainwindow.frameworks as fw_mod
from anvil._mainwindow.frameworks import _FrameworksMixin
from anvil.core.mod_metadata import read_meta_ini
from anvil.plugins.framework_mod import FrameworkMod

ARCHIVEXL = FrameworkMod(name="ArchiveXL", pattern=["red4ext/plugins/ArchiveXL/"], target="",
                         description="", detect_installed=["red4ext/plugins/ArchiveXL/ArchiveXL.dll"])


class _Log:
    def __init__(self):
        self.zeilen = []

    def add_log(self, art, text):
        self.zeilen.append((art, text))


class _Fenster(_FrameworksMixin):
    def __init__(self, spiel, mods, ordner):
        self._current_game_path = spiel
        self._current_instance_path = mods.parent
        self._current_plugin = SimpleNamespace(managed_framework_mods=lambda: {"archivexl": ordner})
        self._log_panel = _Log()


@pytest.fixture
def aufbau(tmp_path, monkeypatch):
    spiel = tmp_path / "spiel"
    mods = tmp_path / "inst" / ".mods"
    monkeypatch.setattr(fw_mod, "_active_instance_paths", lambda _s: SimpleNamespace(mods=mods))
    alt = mods / "ArchiveXL"
    (alt / "red4ext/plugins/ArchiveXL/Scripts").mkdir(parents=True)
    (alt / "red4ext/plugins/ArchiveXL/ArchiveXL.dll").write_text("1.26.3")
    (alt / "red4ext/plugins/ArchiveXL/Scripts/Alt.reds").write_text("weg damit")
    (alt / "r6/config").mkdir(parents=True)
    (alt / "r6/config/eigene.toml").write_text("bleibt")
    (alt / "meta.ini").write_text("[General]\nmodid=4198\nversion=1.26.3\n")
    # Die neue Version, wie install_framework sie in den Spielordner legt
    (spiel / "red4ext/plugins/ArchiveXL/Scripts").mkdir(parents=True)
    (spiel / "red4ext/plugins/ArchiveXL/ArchiveXL.dll").write_text("1.28.13")
    (spiel / "red4ext/plugins/ArchiveXL/Scripts/Neu.reds").write_text("neu")
    dateien = ["red4ext/plugins/ArchiveXL/ArchiveXL.dll",
               "red4ext/plugins/ArchiveXL/Scripts/Neu.reds"]
    return spiel, mods, alt, dateien


def test_mod_ordner_bekommt_die_neue_version(aufbau):
    spiel, mods, alt, dateien = aufbau
    # Die alte DLL ist zugleich in der Overlay-Stufe verlinkt
    stufe = mods.parent / "stufe.dll"
    os.link(alt / "red4ext/plugins/ArchiveXL/ArchiveXL.dll", stufe)
    f = _Fenster(spiel, mods, ["ArchiveXL"])
    assert f._sync_framework_mod_folders(ARCHIVEXL, dateien, "1.28.13") == ["ArchiveXL"]
    assert (alt / "red4ext/plugins/ArchiveXL/ArchiveXL.dll").read_text() == "1.28.13"
    assert (alt / "red4ext/plugins/ArchiveXL/Scripts/Neu.reds").read_text() == "neu"
    # Was die neue Version nicht mehr hat, ist weg -- aber nur im ArchiveXL-Ordner
    assert not (alt / "red4ext/plugins/ArchiveXL/Scripts/Alt.reds").exists()
    assert (alt / "r6/config/eigene.toml").read_text() == "bleibt"
    meta = read_meta_ini(alt)
    assert meta["version"] == "1.28.13" and meta["modid"] == "4198"
    # Die Overlay-Stufe wurde nicht mitgeaendert
    assert stufe.read_text() == "1.26.3"


def test_ohne_mod_ordner_nichts_zu_tun(aufbau):
    spiel, mods, alt, dateien = aufbau
    f = _Fenster(spiel, mods, [])
    assert f._sync_framework_mod_folders(ARCHIVEXL, dateien, "1.28.13") == []
    assert (alt / "red4ext/plugins/ArchiveXL/ArchiveXL.dll").read_text() == "1.26.3"


def test_meldung_und_protokoll(aufbau):
    spiel, mods, alt, dateien = aufbau
    f = _Fenster(spiel, mods, ["ArchiveXL"])
    text = f._after_framework_install(
        ARCHIVEXL, {"name": "ArchiveXL", "files": dateien, "version": "1.28.13"}, True)
    from anvil.core.translator import tr
    assert text == tr("toast.framework_updated", name="ArchiveXL") + " (1.28.13)"
    assert f._log_panel.zeilen and "ArchiveXL" in f._log_panel.zeilen[-1][1]
    assert tr("log.framework_mod_folder_synced", folders="ArchiveXL") in f._log_panel.zeilen[-1][1]
    # Neu installiert statt aktualisiert, ohne Version
    text2 = f._after_framework_install(ARCHIVEXL, {"name": "ArchiveXL", "files": []}, False)
    assert text2 == tr("toast.framework_installed", name="ArchiveXL")
