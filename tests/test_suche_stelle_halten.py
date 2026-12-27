"""Suche geleert: die Mod-Liste bleibt beim Treffer, statt nach oben zu springen."""

from __future__ import annotations

import pytest

_AUFBAU = """
from pathlib import Path
from PySide6.QtWidgets import QApplication
from anvil.core.mod_list_io import write_global_modlist, write_active_mods
inst = Path.home() / "inst"
profiles = inst / ".profiles"
(profiles / "Default").mkdir(parents=True)
order = []
for t in range(12):
    order.append(f"Trenner {t:02}_separator")
    order += [f"Mod {t:02}-{m:02}" for m in range(20)]
order[order.index("Mod 07-05")] = "Ziel"
order[order.index("Mod 09-03")] = "Ziel zwei"
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", set(order))
fenster._separation_on = lambda: False
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Default"
fenster._reload_mod_list()
fenster.resize(1200, 700); fenster.show()
QApplication.processEvents()
view = fenster._mod_list_view
tree, proxy = view._tree, view._proxy_model
def tippen(text):
    fenster._mod_search.setText(text); QApplication.processEvents()
def y(name):
    for r in range(proxy.rowCount()):
        q = proxy.mapToSource(proxy.index(r, 0)).row()
        if view.source_model()._rows[q].folder_name == name:
            return tree.visualRect(proxy.index(r, 0)).top()
    return None
def zu_sehen(name):
    wo = y(name)
    return wo is not None and 0 <= wo < tree.viewport().height() - 10
ergebnis["vorher"] = zu_sehen("Ziel") or zu_sehen("Trenner 07_separator")
"""


def _lauf(prozess, code):
    e = prozess(_AUFBAU + code)
    assert not e["vorher"]
    return e


@pytest.mark.parametrize("schritte", [[""], ["zie", "zi", "z", ""]])
def test_treffer_bleibt_stehen(hauptfenster_prozess, schritte):
    e = _lauf(hauptfenster_prozess, f"""
tippen("ziel"); alt = y("Ziel")
for s in {schritte!r}:
    tippen(s)
ergebnis["y"] = (alt, y("Ziel")); ergebnis["alle"] = proxy.rowCount() == len(order)
""")
    assert e["alle"]
    assert e["y"][0] == e["y"][1]


def test_gesuchter_trenner_bleibt_stehen(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, """
tippen("trenner 07"); tippen("")
ergebnis["da"] = zu_sehen("Trenner 07_separator")
""")
    assert e["da"]


def test_gewaehlte_zeile_geht_vor(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, """
tippen("ziel"); view.select_mod_by_folder_name("Ziel zwei"); tippen("")
ergebnis["zwei"] = zu_sehen("Ziel zwei"); ergebnis["wahl"] = view.get_current_folder_name()
""")
    assert e["zwei"] and e["wahl"] == "Ziel zwei"


def test_treffer_in_zugeklapptem_trenner(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, """
tree._collapsed_separators = {"Trenner 07_separator"}; tree._apply_separator_filter()
tippen("ziel"); tippen("")
ergebnis["mod"] = y("Ziel"); ergebnis["trenner"] = zu_sehen("Trenner 07_separator")
""")
    assert e["mod"] is None and e["trenner"]


def test_vertippt_ohne_treffer(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, """
tippen("ziel"); tippen("zielx"); ergebnis["leer"] = proxy.rowCount()
tippen("ziel"); tippen("")
ergebnis["da"] = zu_sehen("Ziel")
""")
    assert e["leer"] == 0 and e["da"]


def test_nach_leerer_suche_zurueck_zur_alten_stelle(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, """
view.reveal_mod("Mod 05-10"); QApplication.processEvents()
alt = y("Mod 05-10")
tippen("gibtsnicht"); tippen("")
ergebnis["y"] = (alt, y("Mod 05-10"))
""")
    assert e["y"][0] == e["y"][1]


_VIELE = """
reihe = ["Immer dabei", "Immersives Wetter"] + order[:150] + ["Immersive Sicht_separator", "Kamera"] + order[150:]
for n in reihe:
    (inst / ".mods" / n).mkdir(parents=True, exist_ok=True)
write_global_modlist(profiles, reihe)
write_active_mods(profiles / "Default", set(reihe))
(profiles / "Default" / "modlist.txt").unlink(missing_ok=True)
fenster._reload_mod_list(); QApplication.processEvents()
def tasten(wort):
    for i in range(1, len(wort) + 1): tippen(wort[:i])
def loeschen(wort):
    for i in range(len(wort) - 1, -1, -1): tippen(wort[:i])
"""


@pytest.mark.parametrize("wort", ["immer", "immersive", "immersive sicht"])
@pytest.mark.parametrize("einzeln", [True, False])
def test_mehrere_treffer_der_trenner_geht_vor(hauptfenster_prozess, wort, einzeln):
    e = _lauf(hauptfenster_prozess, _VIELE + f"""
tasten({wort!r}); alt = y("Immersive Sicht_separator")
loeschen({wort!r}) if {einzeln} else tippen("")
ergebnis["y"] = (alt, y("Immersive Sicht_separator")); ergebnis["alle"] = proxy.rowCount()
""")
    assert e["alle"] > 200
    assert e["y"][0] is not None and e["y"][0] == e["y"][1]


def test_angeklickte_mod_geht_vor_dem_trenner(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, _VIELE + """
tasten("immer"); view.select_mod_by_folder_name("Immersives Wetter"); loeschen("immer")
ergebnis["da"] = zu_sehen("Immersives Wetter")
""")
    assert e["da"]


@pytest.mark.parametrize("vorher", [
    'tasten("ziel"); loeschen("ziel")',                          # zweite Suche
    'tree.verticalScrollBar().setValue(3000)',                   # von Hand gerollt
    'view.select_mod_by_folder_name("Mod 03-15")',               # Mod im selben Trenner gewählt
    'tippen("kamera")',                                          # Text überschrieben
])
@pytest.mark.parametrize("einzeln", [True, False])
def test_gesuchter_trenner_steht_beim_tippen_im_bild(hauptfenster_prozess, vorher, einzeln):
    e = _lauf(hauptfenster_prozess, _VIELE + f"""
{vorher}; QApplication.processEvents()
tasten("trenner 03") if {einzeln} else tippen("trenner 03")
ergebnis["da"] = zu_sehen("Trenner 03_separator"); alt = y("Trenner 03_separator")
loeschen("trenner 03") if {einzeln} else tippen("")
ergebnis["y"] = (alt, y("Trenner 03_separator"))
""")
    assert e["da"] and e["y"][0] == e["y"][1]


def test_vorher_gewaehlte_mod_haelt_die_suche_nicht_fest(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, _VIELE + """
view.select_mod_by_folder_name("Immer dabei"); QApplication.processEvents()
tasten("immer"); alt = y("Immersive Sicht_separator"); loeschen("immer")
ergebnis["y"] = (alt, y("Immersive Sicht_separator"))
""")
    assert e["y"][0] == e["y"][1]


_KLICK = """
from PySide6.QtTest import QTest
def klick(name, spalte=1):
    for r in range(proxy.rowCount()):
        q = proxy.mapToSource(proxy.index(r, 0)).row()
        if view.source_model()._rows[q].folder_name == name:
            tree.scrollTo(proxy.index(r, 0))
            QTest.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton,
                             pos=tree.visualRect(proxy.index(r, spalte)).center())
            QApplication.processEvents()
"""


@pytest.mark.parametrize("klicks", [1, 2])
@pytest.mark.parametrize("spalte", [0, 1])          # Dreieck, Name
def test_angeklickter_trenner_bleibt_stehen(hauptfenster_prozess, klicks, spalte):
    """Der Klick klappt ihn um; dabei ging verloren, welcher es war."""
    e = _lauf(hauptfenster_prozess, _KLICK + f"""
neu = [n.replace("Trenner 09", "Weit immersive") for n in order]
stelle = neu.index("Trenner 02_separator"); neu[stelle:stelle] = ["Immersive Sicht_separator", "Kamera"]
for n in neu: (inst / ".mods" / n).mkdir(exist_ok=True)
write_global_modlist(profiles, neu); (profiles / "Default" / "modlist.txt").unlink(missing_ok=True)
fenster._reload_mod_list(); QApplication.processEvents()
for i in range(1, 10): tippen("immersive"[:i])
offen = "Weit immersive_separator" in tree._collapsed_separators
for _ in range({klicks}): klick("Weit immersive_separator", {spalte})
ergebnis["um"] = offen != ("Weit immersive_separator" in tree._collapsed_separators)
ergebnis["beide"] = zu_sehen("Immersive Sicht_separator")
alt = y("Weit immersive_separator")
for i in range(8, -1, -1): tippen("immersive"[:i])
ergebnis["y"] = (alt, y("Weit immersive_separator"))
""")
    assert e["beide"] and e["um"] == (klicks == 1)
    assert e["y"][0] is not None and e["y"][0] == e["y"][1]


@pytest.mark.parametrize("dann", [
    "tree.verticalScrollBar().setValue(100)",
    'view.reveal_mod("Mod 01-02")',
])
def test_nach_dem_leeren_gilt_was_zu_sehen_ist(hauptfenster_prozess, dann):
    e = _lauf(hauptfenster_prozess, f"""
tippen("ziel"); tippen(""); {dann}; QApplication.processEvents()
alt = tree.verticalScrollBar().value(); fenster._on_filter_changed(); QApplication.processEvents()
ergebnis["stelle"] = (alt, tree.verticalScrollBar().value())
""")
    assert e["stelle"][0] == e["stelle"][1]


def test_andere_hoehe_beim_loeschen_verschiebt_den_treffer_nicht(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, _VIELE + """
tasten("trenner 09"); alt = y("Trenner 09_separator")
for i in range(9, -1, -1):
    tippen("trenner 09"[:i]); tree.set_extra_bottom(150 if i % 2 else 0); QApplication.processEvents()
ergebnis["y"] = (alt, y("Trenner 09_separator"))
""")
    assert e["y"][0] == e["y"][1]


def test_von_hand_gerollt_gilt_beim_weiterloeschen(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, _VIELE + """
from PySide6.QtWidgets import QAbstractSlider
tasten("trenner"); tippen("trenn"); tippen("tren")
for _ in range(3):
    tree.verticalScrollBar().triggerAction(QAbstractSlider.SliderAction.SliderPageStepAdd)
QApplication.processEvents()
q = proxy.mapToSource(tree.indexAt(tree.viewport().rect().center())).row()
name = view.source_model()._rows[q].folder_name
loeschen("tren")
ergebnis["da"] = zu_sehen(name)
""")
    assert e["da"]


def test_zugeklappte_trenner_verstecken_beim_leeren_wieder_mods(hauptfenster_prozess):
    """Beim letzten Buchstaben werden es dadurch weniger Zeilen statt mehr."""
    e = _lauf(hauptfenster_prozess, _VIELE + """
for t in range(9): tree._collapsed_separators.add(f"Trenner {t:02}_separator")
tree._apply_separator_filter(); QApplication.processEvents()
tasten("trenner 10"); alt = y("Trenner 10_separator"); tippen("t"); viele = proxy.rowCount()
tippen("")
ergebnis["y"] = (alt, y("Trenner 10_separator")); ergebnis["weniger"] = proxy.rowCount() < viele
""")
    assert e["weniger"] and e["y"][0] == e["y"][1]


def test_mausrad_zaehlt_als_von_hand_gerollt(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, """
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtGui import QWheelEvent
tree.rolled = False
vp = tree.viewport(); m = QPointF(vp.rect().center())
QApplication.sendEvent(vp, QWheelEvent(m, vp.mapToGlobal(m), QPoint(), QPoint(0, -240),
    Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
ergebnis["rad"] = tree.rolled
""")
    assert e["rad"]
