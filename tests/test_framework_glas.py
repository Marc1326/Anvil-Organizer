"""Glas über den Frameworks (Marc 04.12.2026).

Immer gesperrt; Rechtsklick aufs Glas gibt alle frei, nach 5 Minuten, beim
Spielwechsel und beim Neustart sperrt Anvil wieder; „Wieder sperren“ von Hand.
Dazu: das Glas der Mod-Liste lässt sich bei laufendem Spiel wieder einschalten.
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from tests.test_default_kopplung import _INSTANZ

_START = _INSTANZ + """
from datetime import datetime, timedelta, timezone
from anvil.core import framework_state as fs
fenster.resize(1500, 900)
fenster.show()
for _ in range(5): app.processEvents()
glas = fenster._fw_glass
baum = fenster._mod_list_view._fw_tree
def namen():
    from PySide6.QtCore import Qt
    return [baum.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)["name"]
            for i in range(baum.topLevelItemCount())]
def offen():
    st = fs.load(inst)
    return sorted(n for n in namen() if isinstance(st.get(n), dict) and not st[n].get("locked", False))
def zu_sehen():
    return [glas.wanted(), glas.isVisible()]
"""


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_sperren_entsperren_wieder_sperren(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess(_START + """
leiste = fenster._mod_list_view._fw_label
if DESIGN != "Anvil Cyberpunk":                  # gewohnter Aufbau: aufklappen
    leiste.expand()
    for _ in range(3): app.processEvents()
ergebnis["anzahl"] = len(namen())
ergebnis["anfang"] = zu_sehen() + [offen()]
from PySide6.QtCore import QPoint, QRect
oben_links = baum.mapTo(fenster.centralWidget(), QPoint(0, 0))
ergebnis["lage"] = glas.geometry() == QRect(oben_links, baum.size())
glas.unlock_requested.emit()
for _ in range(3): app.processEvents()
bis = fs.get_box_expiry(inst)
rest = (bis - datetime.now(timezone.utc)).total_seconds()
ergebnis["frei"] = zu_sehen() + [offen() == sorted(namen()), 280 < rest <= 300]
fenster._fw_lock_all()
for _ in range(3): app.processEvents()
ergebnis["wieder"] = zu_sehen() + [offen(), fs.get_box_expiry(inst)]
# Nach 5 Minuten von selbst
glas.unlock_requested.emit()
fs.set_box_expiry(inst, datetime.now(timezone.utc) - timedelta(seconds=1))
fenster._sync_fw_glass()
ergebnis["abgelaufen"] = glas.wanted()      # eine abgelaufene Uhr gilt nicht mehr
fenster._fw_relock_tick()
for _ in range(3): app.processEvents()
ergebnis["uhr"] = zu_sehen() + [offen()]
""", design=design)
    assert ergebnis["anzahl"] > 3
    assert ergebnis["anfang"] == [True, True, []]
    assert ergebnis["lage"] is True
    assert ergebnis["frei"] == [False, False, True, True]
    assert ergebnis["wieder"] == [True, True, [], None]
    assert ergebnis["abgelaufen"] is True
    assert ergebnis["uhr"] == [True, True, []]


def test_nur_die_uhr_steht_noch_da(hauptfenster_prozess):
    # Alles schon gesperrt, nur die Uhr läuft noch: nach Ablauf kommt das Glas zurück
    ergebnis = hauptfenster_prozess(_START + """
glas.unlock_requested.emit()
for _ in range(3): app.processEvents()
st = fs.load(inst)
for n in namen():
    st[n]["locked"] = True
fs.save(inst, st)
ergebnis["vorher"] = glas.wanted()
fs.set_box_expiry(inst, datetime.now(timezone.utc) - timedelta(seconds=1))
fenster._fw_relock_tick()
ergebnis["nachher"] = [glas.wanted(), fs.get_box_expiry(inst)]
""", design="Anvil Cyberpunk")
    assert ergebnis["vorher"] is False
    assert ergebnis["nachher"] == [True, None]


def test_wechsel_in_ein_spiel_mit_alter_uhr(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_START + """
zwei = im.create_instance(plugin, "Zwei")
fs.set_box_expiry(zwei, datetime.now(timezone.utc) + timedelta(minutes=4))
im.set_current_instance("Zwei")
fenster.switch_instance("Zwei")
for _ in range(3): app.processEvents()
ergebnis["uhr"] = fs.get_box_expiry(zwei)
ergebnis["glas"] = fenster._fw_glass.wanted()
""", design="Anvil Cyberpunk")
    assert ergebnis["uhr"] is None
    assert ergebnis["glas"] is True


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_zugeklappt_kein_glas_und_spiel_sperrt_vor(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess(_START + """
leiste = fenster._mod_list_view._fw_label
def zuklappen(zu):
    if DESIGN == "Anvil Cyberpunk":              # dort: Kasten aus/an
        fenster._fw_box.setVisible(not zu)
    elif zu:
        leiste.set_collapsed(True)
    else:
        leiste.expand()
    for _ in range(3): app.processEvents()
zuklappen(False)
zuklappen(True)
ergebnis["zu"] = zu_sehen()
zuklappen(False)
ergebnis["auf"] = zu_sehen()
# Spiel läuft, Oberfläche gesperrt: das Framework-Glas gibt nichts frei
fenster._on_game_started("Cyberpunk 2077", 0)
glas.unlock_requested.emit()
for _ in range(3): app.processEvents()
ergebnis["spiel"] = [glas.wanted(), offen()]
""", design=design)
    assert ergebnis["zu"] == [True, False]
    assert ergebnis["auf"] == [True, True]
    assert ergebnis["spiel"] == [True, []]


@pytest.mark.parametrize("wo", ["neustart", "spielwechsel"])
def test_uhr_ohne_offene_frameworks_wird_weggeraeumt(hauptfenster_prozess, wo):
    # Nur die Uhr steht noch da (z. B. Anvil wurde in den 5 Minuten beendet)
    ergebnis = hauptfenster_prozess(_START + """
fs.lock_all(inst)
fs.set_box_expiry(inst, datetime.now(timezone.utc) + timedelta(minutes=4))
if "%s" == "neustart":
    fenster._fw_relock_startup_scan()
else:
    fenster.switch_instance("Test")
for _ in range(3): app.processEvents()
ergebnis["uhr"] = fs.get_box_expiry(inst)
ergebnis["glas"] = glas.wanted()
""" % wo, design="Anvil Cyberpunk")
    assert ergebnis["uhr"] is None
    assert ergebnis["glas"] is True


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
    v.load_frameworks([{"name": "RED4ext", "installed": True, "locked": True}])
    v._fw_tree.setFixedSize(400, 200)
    v.show()
    app.processEvents()
    gesehen = []
    v.fw_context_menu_requested.connect(lambda pos, daten: gesehen.append(daten))
    v._on_fw_context_menu(QPoint(5, 190))
    assert gesehen == [{}]
    v.deleteLater()


def test_spielsperre_bleibt_obenauf(hauptfenster_prozess):
    # Gewohnter Aufbau: die Frameworks liegen in der Mod-Liste, beide Gläser übereinander
    ergebnis = hauptfenster_prozess(_START + """
fenster._mod_list_view._fw_label.expand()
glas.unlock_requested.emit()
for _ in range(3): app.processEvents()
fenster._on_game_started("Cyberpunk 2077", 0)
fenster._fw_lock_all()                      # wie das Sperren vor dem Spielstart
for _ in range(5): app.processEvents()
fenster._reload_mod_list()
for _ in range(5): app.processEvents()
kinder = fenster.centralWidget().children()
ergebnis["beide"] = [glas.isVisible(), fenster._lock_overlay.isVisible()]
ergebnis["oben"] = kinder.index(fenster._lock_overlay) > kinder.index(glas)
glas._apply()                  # wie beim Wiederherstellen des Fensters (Show-Ereignis)
kinder = fenster.centralWidget().children()
ergebnis["oben2"] = kinder.index(fenster._lock_overlay) > kinder.index(glas)
""", design="Anvil Dunkel")
    assert ergebnis["beide"] == [True, True]
    assert ergebnis["oben"] is True
    assert ergebnis["oben2"] is True


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_bei_offenem_bereich_installiert_ist_frei(hauptfenster_prozess, design):
    # Das Installieren schreibt immer „gesperrt“ -- bei offenem Bereich gilt das nicht
    ergebnis = hauptfenster_prozess(_START + """
glas.unlock_requested.emit()
for _ in range(3): app.processEvents()
st = fs.load(inst)
st[namen()[0]] = {"locked": True, "active": True, "version": "1.0"}
fs.save(inst, st)
fenster._reload_mod_list()
for _ in range(6): app.processEvents()
from PySide6.QtCore import Qt
zeile = baum.topLevelItem(0).data(0, Qt.ItemDataRole.UserRole)
ergebnis["frei"] = [offen() == sorted(namen()), zeile.get("locked"), glas.wanted(),
                    fs.load(inst)[namen()[0]].get("version")]
""", design=design)
    assert ergebnis["frei"] == [True, False, False, "1.0"]


def test_bg3_bekommt_das_glas_auch(hauptfenster_prozess):
    # Marc 04.12.: Glas auch bei BG3 -- bg3.py selbst bleibt unberührt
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
im.set_current_instance("BG3")
fenster.switch_instance("BG3")
fenster.resize(1500, 900); fenster.show()
for _ in range(6): app.processEvents()
glas = fenster._fw_glass
ergebnis["anfang"] = [fenster._bg3_installer is not None,
                      fenster._mod_list_view._fw_tree.topLevelItemCount() > 0, glas.wanted()]
glas.unlock_requested.emit()
for _ in range(6): app.processEvents()
ergebnis["frei"] = [glas.wanted(), fs.get_box_expiry(inst) is not None, fs.has_unlocked(inst)]
fenster._fw_lock_all()
for _ in range(6): app.processEvents()
ergebnis["zu"] = [glas.wanted(), fs.has_unlocked(inst)]
""", design="Anvil Dunkel")
    assert ergebnis["anfang"] == [True, True, True]
    assert ergebnis["frei"] == [False, True, True]
    assert ergebnis["zu"] == [True, False]


def test_nicht_schreibbar_kein_dauer_neuladen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_START + """
glas.unlock_requested.emit()
for _ in range(3): app.processEvents()
st = fs.load(inst)
st[namen()[0]]["locked"] = True
fs.save(inst, st)
fs.save = lambda *a, **k: None          # Datei lässt sich nicht mehr schreiben
geladen = []
alt = fenster._reload_mod_list
def zaehlen():
    geladen.append(1)
    alt()
fenster._reload_mod_list = zaehlen
fenster._reload_mod_list()
for _ in range(30): app.processEvents()
ergebnis["neu_geladen"] = len(geladen)
""", design="Anvil Cyberpunk")
    assert ergebnis["neu_geladen"] == 1


def test_spiel_endet_waehrend_das_menue_offen_ist(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_START + """
fenster._on_game_started("Cyberpunk 2077", 0)
fenster._on_unlock_clicked()
ergebnis["angeboten"] = fenster._can_relock_game()
fenster._unlock_ui(stopped=True)           # Spiel endet, das Menü ist noch offen
fenster._relock_game()                     # dann erst „Wieder sperren“ gewählt
ergebnis["danach"] = [fenster._game_running, fenster._lock_overlay.wanted()]
""", design="Anvil Cyberpunk")
    assert ergebnis["angeboten"] is True
    assert ergebnis["danach"] == [False, False]
