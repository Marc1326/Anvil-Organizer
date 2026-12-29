"""Aussehen ändern: ohne das Spiel neu zu laden, ohne Reste im Speicher."""

import pytest


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


_START = """
from anvil.widgets.settings_dialog import SettingsDialog
import shiboken6
from PySide6.QtCore import QEvent
from anvil.core.nexus_api import NexusAPI
NexusAPI.validate_key = lambda self: None      # nie wirklich bei Nexus fragen
geladen, dialoge = [], []
fenster.instance_manager.current_instance = lambda: "Spiel"
daten = {"game_path": "/a"}
fenster.instance_manager.load_instance = lambda name: dict(daten)
fenster.switch_instance = lambda name: geladen.append(name) or True
def oeffnen(aendern, code=SettingsDialog.DialogCode.Accepted, start=lambda dlg: None):
    def ex(dlg):
        dialoge.append(dlg)
        start(dlg)
        aendern(fenster._settings())
        return code
    SettingsDialog.exec = ex
    geladen.clear()
    fenster._on_menu_settings()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return len(geladen)
"""


def test_nur_das_aussehen_laedt_das_spiel_nicht_neu(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
from anvil.styles import dark_theme
ergebnis["nichts"] = oeffnen(lambda s: None)
ergebnis["farbe"] = oeffnen(lambda s: (s.setValue("style/density", "comfy"), s.setValue("style/accent", "teal")))
ergebnis["zeile"] = dark_theme.theme_color("row_height") == dark_theme.MODERN_ROW_HEIGHTS["comfy"]
ergebnis["schalter"] = oeffnen(lambda s: s.setValue("ModList/show_external_mods", False))
ergebnis["pfad"] = oeffnen(lambda s: daten.update(game_path="/b"))
ergebnis["index"] = oeffnen(lambda s: setattr(fenster, "_modindex_cleared", True))
ergebnis["schluessel"] = oeffnen(lambda s: setattr(SettingsDialog, "load_api_key", staticmethod(lambda: "neu")))
ergebnis["abbrechen"] = oeffnen(lambda s: s.setValue("ModList/new_mods_top", True),
                                SettingsDialog.DialogCode.Rejected)
""")
    assert e == {"nichts": 0, "farbe": 0, "zeile": True, "schalter": 1, "pfad": 1,
                 "index": 1, "schluessel": 1, "abbrechen": 0}


def test_modindex_leeren_merkt_das_neuladen(hauptfenster_prozess):
    e = hauptfenster_prozess("""
from types import SimpleNamespace
fenster._mod_index = SimpleNamespace(clear=lambda: None)
fenster._modindex_cleared = False
fenster._clear_modindex_cache()
ergebnis["gemerkt"] = fenster._modindex_cleared
fenster._mod_index = None
""")
    assert e["gemerkt"] is True


def test_fenster_wird_weggeraeumt_sobald_nichts_mehr_laeuft(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
import threading, time
from types import SimpleNamespace
from PySide6.QtCore import QThread
weiter = threading.Event()
class Abfrage(QThread):
    def run(self):
        weiter.wait(20)
anmeldung = SimpleNamespace(aktiv=True)
anmeldung.is_active = lambda: anmeldung.aktiv
def lebt():
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return [shiboken6.isValid(d) for d in dialoge]
oeffnen(lambda s: None)
oeffnen(lambda s: None, SettingsDialog.DialogCode.Rejected)
oeffnen(lambda s: None, start=lambda d: Abfrage(d).start())
oeffnen(lambda s: None, start=lambda d: setattr(d, "_sso_login", anmeldung))
ergebnis["vorher"] = lebt()
weiter.set()
anmeldung.aktiv = False
ende = time.monotonic() + 8
while any(lebt()) and time.monotonic() < ende:
    app.processEvents()
    time.sleep(0.05)
ergebnis["nachher"] = lebt()
""")
    assert e == {"vorher": [False, False, True, True], "nachher": [False] * 4}


def test_gleiches_design_wird_nicht_nochmal_gesetzt():
    from anvil.styles import dark_theme

    class Ziel:
        gesetzt, text = 0, ""

        def styleSheet(self):
            return self.text

        def setStyleSheet(self, qss):
            self.gesetzt, self.text = self.gesetzt + 1, qss

    ziel = Ziel()
    for dichte in ("compact", "compact", "comfy"):
        dark_theme.apply_theme(ziel, dark_theme.MODERN_THEME_DARK, density=dichte)
    assert ziel.gesetzt == 2


def test_listenfarben_wechseln_mit_dem_design(app):
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem
    from anvil.styles import dark_theme
    from anvil.styles.live import SHARED, color_item, recolor_items

    baum, tabelle = QTreeWidget(), QTableWidget(1, 2)
    baum.setColumnCount(2)
    kopf = QTreeWidgetItem(["a", "b"])
    kind = QTreeWidgetItem(["c", "d"])
    kopf.addChild(kind)
    baum.addTopLevelItem(kopf)
    color_item(kind, "txt3", "#111111", 1)
    color_item(kopf, SHARED, "#111111", 0)
    fehler, zeile = QTableWidgetItem("x"), QTableWidgetItem("y")
    tabelle.setItem(0, 0, fehler)
    tabelle.setItem(0, 1, zeile)
    color_item(fehler, "accent", "#111111")
    color_item(fehler, "", "#F44336")          # feste Farbe überlebt den Wechsel
    color_item(zeile, "panel2", "#111111", background=True)
    gemeldet = []
    baum.itemChanged.connect(lambda *_: gemeldet.append(1))
    tabelle.itemChanged.connect(lambda *_: gemeldet.append(1))
    for design in (dark_theme.MODERN_THEME_LIGHT, dark_theme.MODERN_THEME_CYBER):
        dark_theme.load_theme(design)
        recolor_items(baum)
        recolor_items(tabelle)
        farbe = dark_theme.theme_color
        assert kind.foreground(1).color().name() == farbe("txt3").lower()
        assert kopf.foreground(0).color().name() == (farbe("accent2", "") or farbe("accent")).lower()
        assert zeile.background().color().name() == farbe("panel2").lower()
        assert fehler.foreground().color().name() == "#f44336"
    assert gemeldet == []
