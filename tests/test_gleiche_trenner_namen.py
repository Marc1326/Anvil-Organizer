"""Mehrere (Unter-)Trenner mit gleichem Namen, z. B. je Bereich ein „deaktiviert“ (Marc 21.12.)."""

from anvil.core import mod_list_io, mod_search, subseparators


def test_nummer_wird_nie_angezeigt():
    assert subseparators.strip_number("deaktiviert~2") == "deaktiviert"
    assert subseparators.strip_number("Teil 2") == "Teil 2"
    assert subseparators.strip_number("a~b") == "a~b"
    for label in (mod_list_io.separator_label, mod_search.separator_label):
        assert label("deaktiviert~2_subseparator") == "deaktiviert"
        assert label("HUD~13_separator") == "HUD"
        assert label("HUD_separator") == "HUD"
    assert subseparators.separator_display("deaktiviert~3_subseparator") == "deaktiviert"


def test_gleiche_namen_in_auswahl_nummeriert():
    assert subseparators.number_duplicates(["HUD", "Optik", "HUD", "HUD"]) == \
        ["HUD", "Optik", "HUD (2)", "HUD (3)"]
    assert subseparators.separator_display("Mod A") == "Mod A"
    # Ein Name, der schon wie „HUD (2)“ heißt, wird nicht doppelt vergeben
    assert subseparators.number_duplicates(["HUD", "HUD (2)", "HUD"]) == ["HUD", "HUD (2)", "HUD (3)"]


def test_freie_nummer(tmp_path):
    frei = subseparators.free_folder
    assert frei(tmp_path, "deaktiviert", "_subseparator") == "deaktiviert_subseparator"
    (tmp_path / "deaktiviert_subseparator").mkdir()
    assert frei(tmp_path, "deaktiviert", "_subseparator") == "deaktiviert~2_subseparator"
    (tmp_path / "deaktiviert~2_subseparator").mkdir()
    assert frei(tmp_path, "deaktiviert", "_subseparator") == "deaktiviert~3_subseparator"
    # Haupt-Trenner und Unter-Trenner zählen getrennt
    assert frei(tmp_path, "deaktiviert", "_separator") == "deaktiviert_separator"
    # Umbenennen auf den eigenen Namen: der eigene Ordner gilt als frei
    assert frei(tmp_path, "deaktiviert", "_subseparator",
                ausser="deaktiviert_subseparator") == "deaktiviert_subseparator"


def test_eigene_nummer_im_namen_abgelehnt():
    assert subseparators.has_number("abc~2")
    assert not subseparators.has_number("abc~")
    assert not subseparators.has_number("Teil 2")


_FENSTER = """
from PySide6.QtCore import QSettings, QItemSelectionModel
from PySide6.QtWidgets import QApplication, QMessageBox
import anvil._mainwindow.separators as sp
import anvil._mainwindow.mod_actions as ma
from anvil.core.mod_list_io import read_profile_modlist
fenster.plugin_loader.get_game = lambda kurz: None
ordner = fenster.instance_manager.instances_path() / "Spiel"
reihe = ["HUD_separator", "Mod A", "Optik_separator", "Mod B"]
for mod in reihe:
    (ordner / ".mods" / mod).mkdir(parents=True)
(ordner / ".downloads").mkdir()
(ordner / ".overwrite").mkdir()
(ordner / ".profiles" / "Default").mkdir(parents=True)
for datei in (ordner / ".profiles" / "Default" / "modlist.txt", ordner / ".profiles" / "modlist.txt"):
    datei.write_text("".join("+" + m + chr(10) for m in reihe))
(ordner / ".profiles" / "Default" / "active_mods.json").write_text(json.dumps(reihe))
ini = QSettings(str(ordner / ".anvil.ini"), QSettings.Format.IniFormat)
ini.beginGroup("General"); ini.setValue("game_name", "Spiel"); ini.setValue("game_short_name", "probe")
ini.setValue("selected_profile", "Default"); ini.endGroup(); ini.sync()
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
QApplication.processEvents()
view = fenster._mod_list_view
model = view.source_model()
warnungen = []
QMessageBox.warning = lambda *a, **k: warnungen.append(a[2] if len(a) > 2 else "")
def waehle(name):
    zeile = [r.folder_name for r in model._rows].index(name)
    idx = view._proxy_model.mapFromSource(model.index(zeile, 0))
    view._tree.selectionModel().select(
        idx, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows)
sp.get_text_input = lambda *a, **k: ("deaktiviert", True)
waehle("HUD_separator"); fenster._ctx_create_subseparator()
waehle("Optik_separator"); fenster._ctx_create_subseparator()
sp.get_text_input = lambda *a, **k: ("HUD", True)
waehle("Mod B"); fenster._ctx_create_separator()
fenster._ctx_move_to_separator([[r.folder_name for r in model._rows].index("Mod B")], "HUD~2_separator")
sp.get_text_input = lambda *a, **k: ("eigen~4", True)
fenster._ctx_create_subseparator()
QApplication.processEvents()
ergebnis["ordner"] = sorted(p.name for p in (ordner / ".mods").iterdir())
ergebnis["liste"] = read_profile_modlist(ordner / ".profiles" / "Default")
ergebnis["anzeige"] = {r.folder_name: r.name for r in model._rows}
ergebnis["warnungen"] = len(warnungen)
# Umbenennen: „deaktiviert~2“ heißt weiter „deaktiviert“ -> nichts passiert;
# der erste „deaktiviert“ wird zu „Alt“
ma.get_text_input = lambda *a, **k: ("deaktiviert", True)
fenster._rename_mod_folder("deaktiviert~2_subseparator", "deaktiviert")
ma.get_text_input = lambda *a, **k: ("Alt", True)
fenster._rename_mod_folder("deaktiviert_subseparator", "deaktiviert")
# … und wieder zurück: „deaktiviert“ ist wieder frei -> ohne Nummer
ma.get_text_input = lambda *a, **k: ("deaktiviert", True)
fenster._rename_mod_folder("Alt_subseparator", "Alt")
ergebnis["ziele"] = [a for _n, a in fenster._move_separator_targets("Default")]
ma.get_text_input = lambda *a, **k: ("Optik", True)
fenster._rename_mod_folder("HUD~2_separator", "HUD")
# Normale Mods dürfen auf ~Zahl enden; Trenner nicht -- auch nicht mit getippter Endung
w0 = len(warnungen)
ma.get_text_input = lambda *a, **k: ("Outfit~1", True)
fenster._rename_mod_folder("Mod A", "Mod A")
ma.get_text_input = lambda *a, **k: ("Foo~2_separator", True)
fenster._rename_mod_folder("Optik~2_separator", "Optik")
ergebnis["warnungen_umbenennen"] = len(warnungen) - w0
ergebnis["crash"] = [fenster._crash_help_separator_of("Mod B"),
                     fenster._crash_help_separator_of("Mod B", folder=True)]
ergebnis["nach_umbenennen"] = sorted(p.name for p in (ordner / ".mods").iterdir())
fenster._reload_mod_list()
ergebnis["anzeige2"] = sorted(r.name for r in model._rows if r.is_subseparator)
# Suche nach „deaktiviert“ zeigt beide
fenster._mod_search.setText("deaktiviert")
from PySide6.QtTest import QTest
QTest.qWait(250); QApplication.processEvents()
proxy = view._proxy_model
ergebnis["treffer"] = [model._rows[proxy.mapToSource(proxy.index(r, 0)).row()].folder_name
                       for r in range(proxy.rowCount())]
"""


def test_zwei_mal_deaktiviert_im_fenster(hauptfenster_prozess):
    e = hauptfenster_prozess(_FENSTER)
    assert "deaktiviert_subseparator" in e["ordner"]
    assert "deaktiviert~2_subseparator" in e["ordner"]
    assert "HUD~2_separator" in e["ordner"]
    assert not any("eigen" in o for o in e["ordner"])        # „eigen~4“ abgelehnt
    assert e["warnungen"] == 1
    assert e["anzeige"]["deaktiviert_subseparator"] == "deaktiviert"
    assert e["anzeige"]["deaktiviert~2_subseparator"] == "deaktiviert"
    assert e["anzeige"]["HUD~2_separator"] == "HUD"
    liste = e["liste"]
    # je einer unter HUD und unter Optik
    assert liste.index("HUD_separator") < liste.index("deaktiviert_subseparator") \
        < liste.index("Optik_separator") < liste.index("deaktiviert~2_subseparator")
    assert "deaktiviert_subseparator" in e["nach_umbenennen"]
    assert "deaktiviert~2_subseparator" in e["nach_umbenennen"]
    assert "Alt_subseparator" not in e["nach_umbenennen"]
    assert "Optik~2_separator" in e["nach_umbenennen"]      # Umbenennen auf belegten Namen
    assert "Outfit~1" in e["nach_umbenennen"]               # normale Mod: erlaubt
    assert not any(o.startswith("Foo") for o in e["nach_umbenennen"])
    assert e["warnungen_umbenennen"] == 1
    assert e["crash"] == ["Optik", "Optik~2_separator"]     # Anzeige ohne, Vergleich mit Nummer
    assert e["ziele"].count("HUD") == 1 and "HUD (2)" in e["ziele"]
    assert e["anzeige2"] == ["deaktiviert", "deaktiviert"]
    assert "deaktiviert~2_subseparator" in e["treffer"]
    assert "deaktiviert_subseparator" in e["treffer"]
