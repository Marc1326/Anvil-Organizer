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
    f._fw_store_root = lambda: None     # alter Weg (BG3): Mod-Ordner nachziehen
    text = f._after_framework_install(
        ARCHIVEXL, {"name": "ArchiveXL", "files": dateien, "version": "1.28.13"}, True)
    from anvil.core.translator import tr
    assert text == tr("toast.framework_updated", name="ArchiveXL") + " (1.28.13)"
    assert f._log_panel.zeilen and "ArchiveXL" in f._log_panel.zeilen[-1][1]
    assert tr("log.framework_mod_folder_synced", folders="ArchiveXL") in f._log_panel.zeilen[-1][1]
    # Neu installiert statt aktualisiert, ohne Version
    text2 = f._after_framework_install(ARCHIVEXL, {"name": "ArchiveXL", "files": []}, False)
    assert text2 == tr("toast.framework_installed", name="ArchiveXL")


@pytest.mark.parametrize("name, version", [
    ("RED4ext-2380-1-31-1-1773082858.zip", "1.31.1"),
    ("TweakXL-4197-1-11-3-1766690034_1.zip", "1.11.3"),
    ("TweakXL-4197-1-11-3-1766690034 (1).zip", "1.11.3"),
    ("Mod 2-1234-0-5a-1757615981.7z", "0.5a"),
    ("irgendwas.zip", ""),
])
def test_version_aus_dem_nexus_namen(name, version):
    from anvil.core.nexus_filename_parser import extract_nexus_version
    assert extract_nexus_version(name) == version


def test_framework_ohne_meta_bekommt_die_version_aus_dem_namen(tmp_path):
    """Im Browser geladen, keine .meta daneben (Marc 01.12.: RED4ext blieb
    in Anvil auf 1.30.0 stehen)."""
    from anvil.core import framework_state
    from anvil.core.mod_installer import ModInstaller
    inst = tmp_path / "inst"
    (inst / ".mods").mkdir(parents=True)
    spiel = tmp_path / "spiel"
    spiel.mkdir()
    temp = tmp_path / "temp"
    (temp / "red4ext/plugins/ArchiveXL").mkdir(parents=True)
    (temp / "red4ext/plugins/ArchiveXL/ArchiveXL.dll").write_text("neu")
    archiv = tmp_path / "ArchiveXL-4198-1-28-13-1764188150.zip"
    archiv.write_bytes(b"x")
    ergebnis = ModInstaller(inst, mods_path=inst / ".mods").install_framework(
        temp, ARCHIVEXL, spiel, archive_path=archiv)
    assert ergebnis["version"] == "1.28.13"
    assert framework_state.load(inst)["ArchiveXL"]["version"] == "1.28.13"


def test_mit_ablage_kein_mod_ordner_abgleich(aufbau):
    # Das Framework liegt in der Ablage: echte Framework-Ordner sind überholt,
    # der Deploy lässt sie aus und der Umzug räumt sie weg
    spiel, mods, alt, dateien = aufbau
    f = _Fenster(spiel, mods, ["ArchiveXL"])
    f._current_plugin.GameDirectInstallMods = ["ArchiveXL"]
    f._fw_store_root = lambda: mods.parent / ".frameworks"
    f._after_framework_install(ARCHIVEXL, {"name": "ArchiveXL", "files": dateien,
                                           "version": "1.28.13", "root": str(spiel)}, True)
    assert (alt / "red4ext/plugins/ArchiveXL/ArchiveXL.dll").read_text() == "1.26.3"


def test_mit_ablage_weiter_ausgerollter_ordner_bekommt_die_neue_version(aufbau):
    # Kennt das Spiel seine Framework-Ordner nicht (F4SE als normale Mod),
    # rollt der Deploy den alten Ordner weiter aus -- er muss mitziehen,
    # und zwar aus der Ablage, nicht aus dem Spielordner
    spiel, mods, alt, dateien = aufbau
    ablage = mods.parent / ".frameworks" / "ArchiveXL"
    for rel in dateien:
        (ablage / rel).parent.mkdir(parents=True, exist_ok=True)
        (ablage / rel).write_text("aus-der-ablage")
    f = _Fenster(spiel, mods, ["ArchiveXL"])
    f._fw_store_root = lambda: mods.parent / ".frameworks"
    f._after_framework_install(ARCHIVEXL, {"name": "ArchiveXL", "files": dateien,
                                           "version": "1.28.13", "root": str(ablage)}, True)
    assert (alt / "red4ext/plugins/ArchiveXL/ArchiveXL.dll").read_text() == "aus-der-ablage"
