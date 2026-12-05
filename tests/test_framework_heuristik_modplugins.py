"""Normale Mods mit eigenen DLLs sind keine Frameworks.

Cyberpunk-Mods bringen oft ein RED4ext-Plugin mit (red4ext/plugins/<Mod>/*.dll)
neben archive/ und r6/scripts/. Fragte Anvil hier „Framework?“ und wurde das
bestaetigt, landeten nur die DLLs im Spielordner -- der Rest der Mod fehlte.
"""

from pathlib import Path

from anvil.core.mod_installer import ModInstaller
from anvil.plugins.framework_mod import FrameworkMod
from anvil.plugins.games.game_cyberpunk2077 import Cyberpunk2077Game

IDENTITY = [
    "archive/pc/mod/IdentityCharacterStudio.archive",
    "r6/scripts/IdentityCharacterStudio/Identity.Hooks.reds",
    "r6/scripts/IdentityCharacterStudio/Identity.Looks.reds",
    "red4ext/plugins/IdentityCharacterStudio/IdentityPresetImport.dll",
    "red4ext/plugins/IdentityCharacterStudio/IdentityVoice.dll",
]


def _spiel():
    return Cyberpunk2077Game.__new__(Cyberpunk2077Game)


def test_mod_mit_red4ext_plugin_ist_kein_framework():
    assert _spiel().detect_possible_framework(IDENTITY) is None


def test_nur_ein_red4ext_plugin_ist_auch_kein_framework():
    assert _spiel().detect_possible_framework(
        ["red4ext/plugins/MyHook/MyHook.dll", "red4ext/plugins/MyHook/config.json"]) is None


def test_loader_an_der_wurzel_wird_weiter_erkannt():
    """Eine DLL ausserhalb der Plugin-Ordner bleibt verdaechtig (wie bisher)."""
    got = _spiel().detect_possible_framework(["bin/x64/version.dll", "bin/x64/loader.ini"])
    assert got is not None


def test_dll_direkt_im_pluginordner_bleibt_verdaechtig():
    """Nur der eigene Unterordner macht es zur Mod -- red4ext/plugins/x.dll nicht."""
    got = _spiel().detect_possible_framework(["red4ext/plugins/hookloader.dll"])
    assert got is not None


def test_gemischt_mit_loader_an_der_wurzel_bleibt_verdaechtig():
    """Alle DLLs muessen im Plugin-Unterordner liegen -- eine an der Wurzel reicht."""
    got = _spiel().detect_possible_framework(
        ["red4ext/plugins/MyMod/MyMod.dll", "bin/x64/version.dll", "bin/x64/loader.ini"])
    assert got is not None


def test_echt_keine_framework_frage_fuer_identity(hauptfenster_prozess):
    """Ganzer Weg im Hauptfenster mit der echten Vermutung: keine Framework-Frage."""
    ergebnis = hauptfenster_prozess("""
import zipfile
from pathlib import Path
from unittest import mock
from PySide6.QtWidgets import QDialog
import anvil.widgets.framework_detect_dialog as fdd
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / ("Cyberpunk" + "2077" + ".exe")).write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
im.create_instance(plugin, "Test")
im.set_current_instance("Test")
fenster.switch_instance("Test")
fenster._game_panel.is_game_running = lambda: False
gefragt = []
class _Frage:
    def __init__(self, *a, **k):
        gefragt.append(type(self).__name__)
    def exec(self):
        return QDialog.DialogCode.Rejected
class Framework(_Frage): pass
class Name(_Frage): pass
mock.patch.object(fdd, "FrameworkDetectDialog", Framework).start()
mock.patch("anvil._mainwindow.install.QuickInstallDialog", Name).start()
a = Path.home() / "ICS.zip"
with zipfile.ZipFile(a, "w") as z:
    for p in """ + repr(IDENTITY) + """:
        z.writestr(p, "x")
fenster._install_archives([a])
ergebnis["gefragt"] = gefragt
""")
    assert ergebnis["gefragt"] == ["Name"], ergebnis       # normale Mod: nur der Name-Dialog
