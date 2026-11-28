"""AudioXL und REDGraph als Cyberpunk-Frameworks.

Die Dateilisten sind Auszuege aus den echten Nexus-Archiven (AudioXL 0.11.1,
REDGraph 0.7.1). Sound-Pakete fuer AudioXL legen ihre Dateien unter
red4ext/plugins/AudioXL/sounds/ ab -- sie duerfen nicht als AudioXL
selbst erkannt werden.
"""

from __future__ import annotations

from pathlib import Path

from anvil.core.mod_installer import ModInstaller
from anvil.plugins.games.game_cyberpunk2077 import Cyberpunk2077Game

AUDIOXL = [
    "r6/scripts/AudioXL/AudioXL.reds",
    "r6/scripts/AudioXL/AudioXL_Lua.reds",
    "r6/scripts/AudioXL/AudioXL_Api0_11_1.reds",
    "r6/storages/RedscriptConfigFramework/AudioXL.card.json",
    "r6/storages/RedscriptConfigFramework/AudioXL.docs.txt",
    "red4ext/plugins/AudioXL/AudioXL.dll",
    "red4ext/plugins/AudioXL/audioxl_routing.bnk",
    "red4ext/plugins/AudioXL/builds/AudioXL_2_31.dll",
    "red4ext/plugins/AudioXL/builds/AudioXL_2_50.dll",
    "red4ext/plugins/AudioXL/LICENSE.md",
]
REDGRAPH = [
    "bin/x64/plugins/cyber_engine_tweaks/mods/REDGraph/init.lua",
    "bin/x64/plugins/cyber_engine_tweaks/mods/REDGraph/options.lua",
    "red4ext/plugins/REDGraph/REDGraph.dll",
]
SOUNDPAKET = [
    "red4ext/plugins/AudioXL/sounds/MeinMod/sounds.json",
    "red4ext/plugins/AudioXL/sounds/MeinMod/schritt.wav",
]
ATMOS = [
    "red4ext/plugins/RainOverhaul/RainOverhaul.dll",
    "red4ext/plugins/RainOverhaulClouds/RainOverhaulClouds.dll",
    "bin/x64/plugins/cyber_engine_tweaks/mods/RainOverhaul/init.lua",
]


def _spiel() -> Cyberpunk2077Game:
    return Cyberpunk2077Game()


def test_audioxl_wird_als_framework_erkannt() -> None:
    fw = _spiel().is_framework_mod(AUDIOXL)
    assert fw is not None and fw.name == "AudioXL"


def test_redgraph_wird_als_framework_erkannt() -> None:
    fw = _spiel().is_framework_mod(REDGRAPH)
    assert fw is not None and fw.name == "REDGraph"


def test_soundpaket_ist_kein_audioxl() -> None:
    assert _spiel().is_framework_mod(SOUNDPAKET) is None


def test_atmos_ist_kein_framework() -> None:
    assert _spiel().is_framework_mod(ATMOS) is None


def test_nexus_ids_und_erkennung_im_spielordner() -> None:
    fws = {fw.name: fw for fw in _spiel().get_framework_mods()}
    assert fws["AudioXL"].nexus_id == 33442
    assert fws["REDGraph"].nexus_id == 34967
    assert fws["AudioXL"].detect_installed[0] == "red4ext/plugins/AudioXL/AudioXL.dll"
    assert fws["REDGraph"].detect_installed[0] == "red4ext/plugins/REDGraph/REDGraph.dll"


def test_deinstallieren_erfasst_skripte_aber_keine_soundpakete() -> None:
    """Das Deinstallieren loescht jeden Eintrag. Bleiben die nativen
    Skripte liegen, bricht der Spielstart ab; der Plugin-Ordner selbst
    gehoert aber auch den Sound-Paketen anderer Mods."""
    fws = {fw.name: fw for fw in _spiel().get_framework_mods()}
    audioxl = fws["AudioXL"].detect_installed
    assert "r6/scripts/AudioXL" in audioxl
    assert "red4ext/plugins/AudioXL/builds" in audioxl
    assert not any(d.rstrip("/") == "red4ext/plugins/AudioXL" for d in audioxl)
    assert not any("sounds" in d for d in audioxl)
    assert "bin/x64/plugins/cyber_engine_tweaks/mods/REDGraph" in fws["REDGraph"].detect_installed


def _installieren(tmp_path: Path, dateien: list[str], name: str) -> Path:
    temp = tmp_path / "entpackt"
    for p in dateien:
        ziel = temp / p
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text("x")
    game = tmp_path / "Cyberpunk 2077"
    game.mkdir()
    instance = tmp_path / "instanz"
    instance.mkdir()
    fw = {f.name: f for f in _spiel().get_framework_mods()}[name]
    ModInstaller(instance).install_framework(temp, fw, game)
    return game


def test_audioxl_landet_mit_allen_zweigen_im_spielordner(tmp_path: Path) -> None:
    game = _installieren(tmp_path, AUDIOXL, "AudioXL")
    for p in AUDIOXL:
        assert (game / p).is_file(), p


def test_redgraph_landet_mit_cet_teil_im_spielordner(tmp_path: Path) -> None:
    game = _installieren(tmp_path, REDGRAPH, "REDGraph")
    for p in REDGRAPH:
        assert (game / p).is_file(), p
