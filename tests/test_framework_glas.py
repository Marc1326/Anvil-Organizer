"""Frameworks sind nur gesperrt, solange das Spiel läuft (Marc 11.12.2026).

Kein eigenes Glas mit Uhr mehr: Spiel startet -> Frameworks unter Glas,
Spiel endet -> frei, wie die Mod-Liste. Im gewohnten Aufbau liegen die
Frameworks in der Mod-Liste und unter deren Glas, im Cyberpunk-Aufbau im
eigenen Kasten mit eigenem Spiel-Glas.
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from tests.test_default_kopplung import _INSTANZ

_START = _INSTANZ + """
from anvil.core import framework_state as fs
fenster.resize(1500, 900)
fenster.show()
for _ in range(5): app.processEvents()
baum = fenster._mod_list_view._fw_tree
if DESIGN != "Anvil Cyberpunk":                  # gewohnter Aufbau: aufklappen
    fenster._mod_list_view._fw_label.expand()
    for _ in range(3): app.processEvents()
def gesperrt():
    # Liegt ein Spiel-Glas über den Frameworks, und ist es zu sehen?
    if fenster._fw_lock_overlay is not None:
        g = fenster._fw_lock_overlay
    else:
        assert fenster._mod_list_view.isAncestorOf(baum)
        g = fenster._lock_overlay
    return [g.wanted(), g.isVisible()]
"""


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_gesperrt_nur_solange_das_spiel_laeuft(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess(_START + """
ergebnis["anzahl"] = baum.topLevelItemCount()
ergebnis["eigenes_glas"] = fenster._fw_lock_overlay is not None
ergebnis["altes_glas"] = hasattr(fenster, "_fw_glass")
ergebnis["vorher"] = gesperrt()
fenster._on_game_started("Cyberpunk 2077", 0)
for _ in range(3): app.processEvents()
ergebnis["spiel"] = gesperrt()
if fenster._fw_lock_overlay is not None:
    from PySide6.QtCore import QPoint, QRect
    oben_links = fenster._fw_box.mapTo(fenster.centralWidget(), QPoint(0, 0))
    ergebnis["lage"] = fenster._fw_lock_overlay.geometry() == QRect(oben_links, fenster._fw_box.size())
    ergebnis["text"] = "Cyberpunk 2077" in fenster._fw_lock_overlay.text()
fenster._unlock_ui(stopped=True)
for _ in range(3): app.processEvents()
ergebnis["danach"] = gesperrt()
""", design=design)
    assert ergebnis["anzahl"] > 3
    assert ergebnis["eigenes_glas"] is (design == "Anvil Cyberpunk")
    assert ergebnis["altes_glas"] is False
    assert ergebnis["vorher"] == [False, False]
    assert ergebnis["spiel"] == [True, True]
    if design == "Anvil Cyberpunk":
        assert ergebnis["lage"] is True
        assert ergebnis["text"] is True
    assert ergebnis["danach"] == [False, False]


def test_rechtsklick_aufs_framework_glas_entsperrt_wie_die_mod_liste(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_START + """
fenster._on_game_started("Cyberpunk 2077", 0)
fenster._fw_lock_overlay.unlock_requested.emit()
for _ in range(3): app.processEvents()
ergebnis["frei"] = [gesperrt(), fenster._lock_overlay.wanted(), fenster._can_relock_game()]
fenster._relock_game()
for _ in range(3): app.processEvents()
ergebnis["wieder"] = [gesperrt(), fenster._lock_overlay.wanted()]
""", design="Anvil Cyberpunk")
    assert ergebnis["frei"] == [[False, False], False, True]
    assert ergebnis["wieder"] == [[True, True], True]


@pytest.mark.parametrize("wo", ["start", "spielwechsel"])
def test_alte_sperre_und_uhr_werden_frei(hauptfenster_prozess, wo):
    # Ältere Stände schrieben „locked“ und eine Uhrzeit -- beides gilt nicht mehr
    ergebnis = hauptfenster_prozess(_START + """
st = fs.load(inst)
st["RED4ext"] = {"locked": True, "active": True, "version": "1.0"}
st["_unlock_box_expires_at"] = "2026-12-11T12:00:00+00:00"
fs.save(inst, st)
if "%s" == "spielwechsel":
    zwei = im.create_instance(plugin, "Zwei")
    fs.save(zwei, dict(st))
    im.set_current_instance("Zwei")
    fenster.switch_instance("Zwei")
    ziel = zwei
else:
    fenster.switch_instance("Test")
    ziel = inst
for _ in range(3): app.processEvents()
ergebnis["stand"] = fs.load(ziel)
""" % wo, design="Anvil Cyberpunk")
    assert ergebnis["stand"] == {"RED4ext": {"locked": False, "active": True, "version": "1.0"}}


def test_leere_flaeche_bietet_updates_pruefen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_START + """
from PySide6.QtWidgets import QMenu
import anvil._mainwindow.framework_menu as fm
gesehen = []
class Menue(QMenu):
    def exec(self, *a, **k):
        gesehen.append([x.text() for x in self.actions()])
        return None
fm.QMenu = Menue
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), {})
daten = {"name": "RED4ext", "installed": True, "active": True}
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), daten)
ergebnis["leer"] = gesehen[0]
ergebnis["zeile"] = gesehen[1]
# Spiel läuft, Glas weggeklickt: oben „Wieder sperren“, wie in der Mod-Liste
fenster._on_game_started("Cyberpunk 2077", 0)
fenster._on_unlock_clicked()
gesehen.clear()
class Waehlen(QMenu):
    def exec(self, *a, **k):
        gesehen.append([x.text() for x in self.actions()])
        return self.actions()[0]
fm.QMenu = Waehlen
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), {})
ergebnis["spiel_leer"] = [gesehen[0][0], gesperrt()]
fenster._on_unlock_clicked()
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), daten)
ergebnis["spiel_zeile"] = [gesehen[1][0], gesperrt()]
""", design="Anvil Cyberpunk")
    assert ergebnis["leer"] == ["Framework installieren...", "", "Auf Updates prüfen"]
    assert ergebnis["zeile"][0] == "Framework installieren..."
    assert "Wieder sperren" not in ergebnis["zeile"]
    assert "Auf Updates prüfen" in ergebnis["zeile"]
    assert ergebnis["spiel_leer"] == ["Wieder sperren", [True, True]]
    assert ergebnis["spiel_zeile"] == ["Wieder sperren", [True, True]]


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_mod_liste_wieder_sperren(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess(_START + """
ergebnis["ohne_spiel"] = fenster._can_relock_game()
fenster._on_game_started("Cyberpunk 2077", 0)
ergebnis["gesperrt"] = [fenster._lock_overlay.wanted(), fenster._can_relock_game()]
fenster._on_unlock_clicked()
ergebnis["frei"] = [fenster._lock_overlay.wanted(), fenster._can_relock_game()]
# Der Eintrag steht oben im Rechtsklick-Menü der Mod-Liste
from PySide6.QtWidgets import QMenu
import anvil._mainwindow.mod_context_menu as mcm
gesehen = []
class Menue(QMenu):
    def exec(self, *a, **k):
        gesehen.append([x.text() for x in self.actions()])
        return None
mcm.QMenu = Menue
fenster._on_mod_context_menu(fenster.mapToGlobal(fenster.rect().center()))
ergebnis["menue"] = gesehen[0][0] if gesehen else ""
fenster._relock_game()
ergebnis["wieder"] = [fenster._lock_overlay.wanted(), fenster._lock_overlay.text()]
fenster._unlock_ui(stopped=True)
ergebnis["ende"] = fenster._can_relock_game()
""", design=design)
    assert ergebnis["ohne_spiel"] is False
    assert ergebnis["gesperrt"] == [True, False]
    assert ergebnis["frei"] == [False, True]
    assert ergebnis["menue"] == "Wieder sperren"
    assert ergebnis["wieder"][0] is True and "Cyberpunk 2077" in ergebnis["wieder"][1]
    assert ergebnis["ende"] is False


def test_rechtsklick_auf_leere_flaeche():
    from PySide6.QtCore import QPoint
    from anvil.widgets.mod_list import ModListView
    app = QApplication.instance() or QApplication([])
    v = ModListView()
    v.load_frameworks([{"name": "RED4ext", "installed": True}])
    v._fw_tree.setFixedSize(400, 200)
    v.show()
    app.processEvents()
    gesehen = []
    v.fw_context_menu_requested.connect(lambda pos, daten: gesehen.append(daten))
    v._on_fw_context_menu(QPoint(5, 190))
    assert gesehen == [{}]
    v.deleteLater()


def test_haken_schaltet_auch_mit_altem_locked():
    # Ein alter Eintrag „locked: true“ blockiert das An/Aus nicht mehr
    from PySide6.QtCore import Qt
    from anvil.widgets.mod_list import ModListView
    app = QApplication.instance() or QApplication([])
    v = ModListView()
    v.load_frameworks([{"name": "RED4ext", "installed": True, "active": True, "locked": True}])
    gesendet = []
    v.fw_active_toggle.connect(lambda daten: gesendet.append(daten["name"]))
    v._fw_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Unchecked)
    app.processEvents()
    assert gesendet == ["RED4ext"]
    v.deleteLater()


def test_installieren_schreibt_frei(tmp_path):
    from anvil.core import framework_state, framework_store
    inst = tmp_path / "inst"
    (inst / ".profiles").mkdir(parents=True)
    framework_store.record_install(inst, "RED4ext", None, stored=True)
    assert framework_state.load(inst)["RED4ext"]["locked"] is False


def test_unlock_all(tmp_path):
    from anvil.core import framework_state as fs
    inst = tmp_path / "inst"
    (inst / ".profiles").mkdir(parents=True)
    assert fs.unlock_all(inst) is False                 # nichts da, nichts geschrieben
    assert not (inst / ".profiles" / "framework_state.json").exists()
    fs.save(inst, {"A": {"locked": True, "active": False}, "B": {"locked": False},
                   "_unlock_box_expires_at": "2026-12-11T12:00:00+00:00"})
    assert fs.unlock_all(inst) is True
    assert fs.load(inst) == {"A": {"locked": False, "active": False}, "B": {"locked": False}}
    assert fs.unlock_all(inst) is False


def test_bg3_frameworks_frei(hauptfenster_prozess):
    # BG3 zeigt seine Frameworks in derselben Liste -- bg3.py bleibt unberührt
    ergebnis = hauptfenster_prozess("""
from pathlib import Path
from anvil.core import framework_state as fs
spiel = Path.home() / "bg3"
(spiel / "bin").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "bg3.exe").write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("baldursgate3")
plugin.setGamePath(spiel)
im = fenster.instance_manager
inst = im.create_instance(plugin, "BG3")
fs.save(inst, {"Script Extender": {"locked": True, "active": True, "version": ""}})
im.set_current_instance("BG3")
fenster.switch_instance("BG3")
fenster.resize(1500, 900); fenster.show()
for _ in range(6): app.processEvents()
from PySide6.QtCore import Qt
baum = fenster._mod_list_view._fw_tree
ergebnis["bg3"] = fenster._bg3_installer is not None
ergebnis["zeilen"] = baum.topLevelItemCount() > 0
ergebnis["frei"] = not any(e.get("locked") for e in fs.load(inst).values() if isinstance(e, dict))
""", design="Anvil Dunkel")
    assert ergebnis == {"bg3": True, "zeilen": True, "frei": True}


def test_spiel_endet_waehrend_das_menue_offen_ist(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_START + """
fenster._on_game_started("Cyberpunk 2077", 0)
fenster._on_unlock_clicked()
ergebnis["angeboten"] = fenster._can_relock_game()
fenster._unlock_ui(stopped=True)           # Spiel endet, das Menü ist noch offen
fenster._relock_game()                     # dann erst „Wieder sperren“ gewählt
ergebnis["danach"] = [fenster._game_running, fenster._lock_overlay.wanted(), gesperrt()]
""", design="Anvil Cyberpunk")
    assert ergebnis["angeboten"] is True
    assert ergebnis["danach"] == [False, False, [False, False]]


@pytest.mark.parametrize("wo", ["leer", "zeile"])
def test_framework_installieren_aus_datei(hauptfenster_prozess, wo):
    # Rechtsklick „Framework installieren…“: Datei wählen, dann wie beim Hineinziehen
    ergebnis = hauptfenster_prozess(_START + """
from PySide6.QtWidgets import QMenu
import anvil._mainwindow.framework_menu as fm
daten = {} if %r == "leer" else {"name": "RED4ext", "installed": True, "active": True}
class Waehlen(QMenu):
    def exec(self, *a, **k):
        return next(x for x in self.actions() if x.text() == "Framework installieren...")
fm.QMenu = Waehlen
gefragt, abgelegt = [], []
antwort = [["/tmp/red4ext_1.29.zip"]]
spiel_startet = [False]
class Dialog:
    @staticmethod
    def getOpenFileNames(parent, titel, start, filter_):
        gefragt.append([titel, filter_, start])
        if spiel_startet[0]:
            fenster._game_running = True
        return antwort[0], ""
fm.QFileDialog = Dialog
fenster._on_fw_archives_dropped = lambda pfade: abgelegt.append(list(pfade))
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), daten)
ergebnis["gefragt"] = gefragt[:]
ergebnis["abgelegt"] = abgelegt[:]
from pathlib import Path
dl = Path(fenster.instance_manager.instances_path()) / "Test" / ".downloads"
dl.mkdir(parents=True, exist_ok=True)
fenster._current_downloads_path = dl
gefragt.clear(); abgelegt.clear()
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), daten)
ergebnis["download_start"] = [gefragt[0][2] == str(dl), abgelegt[:]]
fenster._current_downloads_path = None
gefragt.clear()
# Abbrechen: nichts passiert
antwort[0] = []
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), daten)
ergebnis["nach_abbruch"] = abgelegt[:]
ergebnis["home_start"] = gefragt[0][2] == str(Path.home())
# Keine Archive: Hinweis statt still nichts
from PySide6.QtWidgets import QMessageBox
warnungen = []
QMessageBox.warning = staticmethod(lambda *a, **k: warnungen.append(a[2]))
notiz = dl / "notiz.txt"
notiz.write_text("kein Archiv")
antwort[0] = [str(notiz), "/tmp/red4ext_1.29.zip"]
abgelegt.clear()
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), daten)
ergebnis["gemischt"] = [abgelegt[:], ["notiz.txt" in w and w.startswith("Diese Dateien sind keine Archive") for w in warnungen]]
# Spiel startet, während das Dateifenster offen ist
warnungen.clear(); abgelegt.clear()
antwort[0] = ["/tmp/red4ext_1.29.zip"]
spiel_startet[0] = True
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), daten)
ergebnis["spiel_waehrend"] = [abgelegt[:], len(warnungen)]
spiel_startet[0] = False
fenster._game_running = False
# Spiel läuft: nicht installieren, kein Dateifenster
gefragt.clear()
antwort[0] = ["/tmp/red4ext_1.29.zip"]
fenster._game_running = True
fenster._on_fw_context_menu(fenster.mapToGlobal(fenster.rect().center()), daten)
ergebnis["spiel"] = [gefragt[:], abgelegt[:]]
""" % wo, design="Anvil Cyberpunk")
    assert ergebnis["gefragt"][0][:2] == ["Framework installieren",
                                          "Archive (*.7z *.rar *.zip);;Alle Dateien (*)"]
    assert ergebnis["abgelegt"] == [["/tmp/red4ext_1.29.zip"]]
    assert ergebnis["download_start"] == [True, [["/tmp/red4ext_1.29.zip"]]]
    assert ergebnis["nach_abbruch"] == [["/tmp/red4ext_1.29.zip"]]
    assert ergebnis["home_start"] is True
    assert ergebnis["gemischt"] == [[["/tmp/red4ext_1.29.zip"]], [True]]
    assert ergebnis["spiel_waehrend"] == [[], 1]
    assert ergebnis["spiel"] == [[], []]
