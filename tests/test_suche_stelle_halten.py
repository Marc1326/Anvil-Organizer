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
