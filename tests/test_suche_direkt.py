"""Suche „Überall“: filtert Mod-Liste und Kleiderschrank gleich, „Auch in: …“ führt weiter."""

from __future__ import annotations

import pytest

from anvil.core import mod_search as ms
from anvil.widgets._mod_list import wardrobe_filter as WF
from tests.test_suche_auswahl import _FENSTER

_START = _FENSTER.replace("TRENNEN", "'true'") + """
view = fenster._mod_list_view
hint, proxy, pane = view.filter_hint, view._proxy_model, view.wardrobe
from anvil.models.mod_list_model import ROLE_FOLDER_NAME
def liste():
    return [proxy.index(r, 0).data(ROLE_FOLDER_NAME) for r in range(proxy.rowCount())]
def orte():
    return [(o.label, len(o.hits)) for o in fenster._search_places]
"""


def test_ueberall_filtert_die_liste_ohne_box(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
stand = {p: (ordner / ".profiles" / p / "modlist.txt").read_bytes() for p in ("Default", "eve")}
fenster._search_set_scope("all")
fenster._mod_search.setText("haare")
ergebnis["sofort"] = liste()
suchen("haare")
ergebnis["box"] = fenster._search_popup.isHidden()
ergebnis["orte"] = (orte(), hint.places.isHidden())
suchen("eve")
ergebnis["woanders"] = (liste(), orte(), hint.places.isVisibleTo(hint))
ergebnis["link"] = "Auch in:" in hint.places.text() and "eve (1)" in hint.places.text()
ergebnis["nicht_gelogen"] = "genau so" not in hint.text.text()
hint.places.linkActivated.emit("0")
QTest.qWait(250)
ergebnis["dort"] = (fenster._current_profile_path.name, "Eve Mod" in liste(), "Haare" in liste(),
                    view.get_current_folder_name(), orte(), fenster._mod_search.text())
ergebnis["zeile_weg"] = hint.places.isHidden()
hint.close_btn.click()
QApplication.processEvents()
ergebnis["x"] = (fenster._mod_search.text(), proxy._filter_text, hint.isVisibleTo(view), "Eve Mod" in liste())
ergebnis["reihe"] = all((ordner / ".profiles" / p / "modlist.txt").read_bytes() == s for p, s in stand.items())
""")
    assert e["sofort"] == ["Optik_separator", "Haare"]
    assert e["box"] is True and e["orte"] == [[], True]
    assert e["woanders"] == [[], [["eve", 1]], True]
    assert e["link"] and e["nicht_gelogen"]
    assert e["dort"] == ["eve", True, False, "Eve Mod", [], "eve"]
    assert e["zeile_weg"]
    assert e["x"] == ["", "", False, True] and e["reihe"]


_SCHRANK = """
kleid = lambda n: {"folder": n, "name": n, "bodies": "", "fit": None, "fit_text": "", "check": None}
fenster.resize(1400, 900)
fenster.show()
pane.setVisible(True)
QApplication.processEvents()
pane.show_data([("Hosen", [kleid("Eve Hose"), kleid("Jeans")], [])])
fenster._wardrobe_on = lambda: True
from anvil.core import wardrobe as W
fenster._wardrobe_settings = lambda: W._empty() | {"mods": {"Eve Hose": "Hosen", "Jeans": "Hosen"}}
echt = fenster._search_source
def quelle():
    src = echt()
    src.labels.update({"Eve Hose": "Eve Hose", "Jeans": "Jeans"})
    return src
fenster._search_source = quelle
from anvil.widgets._mod_list.wardrobe import FOLDER_ROLE
def kleider():
    return [pane.tree.topLevelItem(i).child(k).data(0, FOLDER_ROLE)
            for i in range(pane.tree.topLevelItemCount()) for k in range(pane.tree.topLevelItem(i).childCount())]
"""


def test_ueberall_filtert_auch_den_kleiderschrank(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + _SCHRANK + """
pane.bar.set_collapsed(True)
fenster._search_set_scope("all")
suchen("eve hose")
ergebnis["zu"] = (pane.bar.collapsed, orte(), kleider())
hint.places.linkActivated.emit("0")
QTest.qWait(250)
ergebnis["auf"] = (pane.bar.collapsed, orte(), pane.tree.currentItem().data(0, FOLDER_ROLE))
suchen("jeans")
ergebnis["weiter"] = (kleider(), orte())
fenster._mod_search.clear()
QTest.qWait(250)
ergebnis["leer"] = kleider()
suchen("eve hose")
pane.select("Eve Hose")
hint.close_btn.click()
QApplication.processEvents()
ergebnis["gewaehlt"] = pane.tree.currentItem().data(0, FOLDER_ROLE)
suchen("jeans")
pane.bar.set_collapsed(True)
pane.bar.toggled.emit(False)
QTest.qWait(250)
ergebnis["zugeklappt"] = orte()
pane.bar.expand()
QTest.qWait(250)
ergebnis["aufgeklappt"] = (orte(), hint.places.isHidden())
""")
    assert e["zu"] == [True, [["Kleiderschrank", 1]], ["Eve Hose"]]
    assert e["auf"] == [False, [], "Eve Hose"]
    assert e["weiter"] == [["Jeans"], []]
    assert e["gewaehlt"] == "Eve Hose"
    assert e["zugeklappt"] == [["Kleiderschrank", 1]] and e["aufgeklappt"] == [[], True]
    assert e["leer"] == ["Eve Hose", "Jeans"]


@pytest.mark.parametrize("scope", ms.WARDROBE_SCOPES)
def test_kleiderschrank_wahl_oeffnet_und_filtert_nur_den_schrank(hauptfenster_prozess, scope):
    e = hauptfenster_prozess(_START + _SCHRANK + f"scope = {scope!r}\n" + """
fenster._search_available = lambda: {s: True for s in ("all", "profile", scope)}
pane.bar.set_collapsed(True)
fenster._search_scope_actions[scope].setVisible(True)
fenster._search_set_scope(scope)
suchen("jeans")
ergebnis["stand"] = (pane.bar.collapsed, kleider(), "Haare" in liste(), fenster._search_popup.isHidden(),
                     hint.isVisibleTo(view))
hint.close_btn.click()
QApplication.processEvents()
ergebnis["x"] = (fenster._mod_search.text(), kleider(), hint.isVisibleTo(view))
""")
    assert e["stand"] == [False, ["Jeans"], True, True, True]
    assert e["x"] == ["", ["Eve Hose", "Jeans"], False]


def test_offener_schrank_im_haupt_profil_verdeckt_die_liste(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
offen = [True]
fenster._wm_open_now = lambda: offen[0]
fenster._wm_open = lambda auf=None: offen.__setitem__(0, bool(auf))
fenster._search_set_scope("all")
suchen("haare")
ergebnis["verdeckt"] = orte()
hint.places.linkActivated.emit("0")
QTest.qWait(250)
ergebnis["danach"] = (offen[0], orte(), view.get_current_folder_name())
""")
    assert e == {"verdeckt": [["Mod-Liste", 1]], "danach": [False, [], "Haare"]}


def test_schrank_suche_ohne_update_pflicht():
    zeile = {"folder": "Rock", "name": "Rock", "update": "", "children": []}
    daten = [("Hosen", [zeile], [])]
    assert WF.search(daten, ms.parse_query("rock")) == []
    assert [g[0] for g in WF.search(daten, ms.parse_query("rock"), only_updates=False)] == ["Hosen"]


def test_nichts_wird_verschwiegen(hauptfenster_prozess):
    e = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'").replace(
        '(ordner / ".downloads").mkdir()', """(ordner / ".downloads").mkdir()
(ordner / ".mods" / "Eve Mod" / "meta.ini").write_text("[General]\\ntranslationOf=Haare\\n")
(ordner / ".mods" / "Leerfach_separator").mkdir()""").replace(
        '+Eve Mod\\n"', '+Eve Mod\\n+Leerfach_separator\\n"').replace(
        '"Eve Mod": "eve"}', '"Eve Mod": "eve", "Leerfach_separator": "eve"}').replace(
        '"Eve_separator", "Eve Mod"]}', '"Eve_separator", "Eve Mod", "Leerfach_separator"]}') + """
proxy = fenster._mod_list_view._proxy_model
def orte():
    return [(o.label, len(o.hits)) for o in fenster._search_places]
fenster._search_set_scope("all")
suchen("eve mod")
ergebnis["uebersetzung"] = orte()      # Original in Default, sie selbst gehört eve
suchen("leerfach")
ergebnis["leerer_trenner"] = orte()
suchen("eve")
fenster._mod_search.setText("haare")
taste(Qt.Key.Key_Escape)
QTest.qWait(250)
ergebnis["esc"] = orte()
proxy._filter_cat_ids = [999]
proxy.invalidateFilter()
fenster._search_run()
ergebnis["filter"] = orte()
""")
    assert e == {"uebersetzung": [["eve", 1]], "leerer_trenner": [["eve", 1]], "esc": [],
                 "filter": [["Mod-Liste", 1]]}


def test_viele_kleider_werden_nur_einmal_durchlaufen(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + _SCHRANK + """
pane.bar.expand()
laeufe = []
echt_shown = pane.shown
pane.shown = lambda: laeufe.append(1) or echt_shown()
treffer = [ms.Hit(folder=f"K{i}", label="K", group="Hosen") for i in range(1000)]
ergebnis["anzahl"] = [len(o.hits) for o in fenster._search_group_places(treffer)]
ergebnis["laeufe"] = len(laeufe)
""".replace("treffer =", "from anvil.core import mod_search as ms\ntreffer ="))
    assert e == {"anzahl": [1000], "laeufe": 1}
