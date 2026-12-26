"""Trenner verschieben: nur er und seine Mods wandern, fremde Mods nimmt er nie auf."""

from __future__ import annotations

import itertools

import pytest
from PySide6.QtCore import QModelIndex, Qt

from anvil.models._mod_list_model.constants import BODY_HEAD, REST_HEAD
from tests.test_reihenfolge_runde6 import _AUFBAU_RECHTSKLICK
from tests.test_subseparators import _model

_ORDER = ["frei1", "frei2",
          "A_separator", "a1", "a2",
          "B_separator", "b1", "B1_subseparator", "b2", "B2_subseparator", "b3",
          "C_separator",
          "D_separator", "d1"]


def _namen(m):
    return [r.folder_name for r in m._rows]


def _zieh(m, namen, ziel):
    zeilen = [_namen(m).index(n) for n in namen]
    mime = m.mimeData([m.index(z, 0) for z in zeilen])
    return m.dropMimeData(mime, Qt.DropAction.MoveAction, ziel, 0, QModelIndex())


def _bloecke(namen, unter=False):
    """Kopf -> direkt darunter Liegendes."""
    d, kopf = {"": []}, ""
    for n in namen:
        if n.endswith("_separator") or (unter and n.endswith("_subseparator")):
            kopf = n
            d[kopf] = []
        else:
            d[kopf].append(n)
    return d


_TRENNER = [n for n in _ORDER if n.endswith("_separator")]


@pytest.mark.parametrize("zug", [
    list(k) for g in (1, 2, 3) for k in itertools.combinations(_TRENNER, g)])
def test_kein_zug_aendert_einen_block(zug):
    for ziel in range(len(_ORDER) + 1):
        m = _model(_ORDER)
        _zieh(m, zug, ziel)
        neu = _namen(m)
        assert _bloecke(neu) == _bloecke(_ORDER), (zug, ziel)
        andere = [n for n in _TRENNER if n not in zug]
        assert [n for n in neu if n in andere] == andere
        assert [r.child_count for r in m._rows if r.is_separator] == [
            len(b) for k, b in _bloecke(neu).items() if k]


@pytest.mark.parametrize("name", ["B1_subseparator", "B2_subseparator"])
def test_unter_trenner_nimmt_keine_fremden_mods(name):
    for ziel in range(len(_ORDER) + 1):
        m = _model(_ORDER)
        _zieh(m, [name], ziel)
        assert _bloecke(_namen(m), unter=True) == _bloecke(_ORDER, unter=True), ziel


def _trenner(m):
    return [n for n in _namen(m) if n.endswith("_separator")]


def test_nach_oben_vor_den_block_nach_unten_dahinter():
    m = _model(_ORDER)
    assert _zieh(m, ["D_separator"], _ORDER.index("a2"))
    assert _trenner(m)[0] == "D_separator" and _namen(m)[:3] == ["frei1", "frei2", "D_separator"]
    m = _model(_ORDER)
    assert _zieh(m, ["A_separator"], _ORDER.index("b2"))
    assert _trenner(m) == ["B_separator", "A_separator", "C_separator", "D_separator"]
    m = _model(_ORDER)
    assert not _zieh(m, ["A_separator"], 0)          # ist schon der oberste


def test_mehrere_trenner_wandern_zusammen():
    m = _model(_ORDER)
    assert _zieh(m, ["B_separator", "D_separator"], 0)
    assert _trenner(m) == ["B_separator", "D_separator", "A_separator", "C_separator"]
    assert m._last_moved == ["B_separator", "D_separator"]


def test_koerper_bereich_ist_eine_wand():
    order = ["Eve" + BODY_HEAD, "k1", "k2", REST_HEAD, *_ORDER]
    for ziel in range(len(order) + 1):
        m = _model(order)
        _zieh(m, ["C_separator"], ziel)
        assert _bloecke(_namen(m)) == _bloecke(order), ziel


def test_bg3_bleibt_wie_es_war():
    m = _model(_ORDER)
    m.whole_blocks = False
    assert _zieh(m, ["C_separator"], 0)
    assert _namen(m)[0] == "C_separator"


def test_knopf_ganz_nach_oben_und_unten(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_RECHTSKLICK + """
def datei(): return read_profile_modlist(profiles / "Vanilla", profiles)
def drin(name):
    z = zeilen(); i = z.index(name) + 1; out = []
    while i < len(z) and not z[i].endswith("_separator"): out.append(z[i]); i += 1
    return out
def z(n): return zeilen().index(n)
ziehen("A1", "Allgemein_separator")            # jetzt eine freie Mod ganz oben
fenster._ctx_move_to_edge([z("B_separator")], top=True)
ergebnis["oben"] = zeilen(); ergebnis["drin"] = drin("B_separator")
ergebnis["gewaehlt"] = fenster._mod_list_view.get_current_folder_name()
fenster._reload_mod_list()
ergebnis["neu_geladen"] = zeilen()
fenster._ctx_move_to_edge([z("B_separator"), z("Allgemein_separator")], top=False)
ergebnis["unten"] = zeilen()
fenster._reload_mod_list()
ergebnis["unten_neu"] = zeilen()
d = datei()
ergebnis["s1"] = sm.separator_of("S1", d)
""")
    assert e["oben"][:3] == ["A1", "B_separator", "B1"]
    assert e["drin"] == ["B1"] and e["gewaehlt"] == "B_separator"
    assert e["neu_geladen"] == e["oben"]
    assert e["unten"] == ["A1", "A_separator", "A2", "B_separator", "B1",
                          "Allgemein_separator", "Gemeinsam"]
    assert e["unten_neu"] == e["unten"]
    assert e["s1"] == "Solo_separator"


def test_von_hand_kopierte_mods_bleiben_am_ende():
    from anvil.core.mod_entry import ModEntry
    from anvil.models.mod_list_model import mod_entry_to_row
    from tests.test_subseparators import _entry

    def frisch():
        m = _model(_ORDER)
        m.set_mods([mod_entry_to_row(_entry(n)) for n in _ORDER]
                   + [mod_entry_to_row(ModEntry(name=n, enabled=True, priority=0, is_foreign=True,
                                                display_name=n)) for n in ("fr1", "fr2")])
        return m
    m = frisch()
    assert _zieh(m, ["D_separator"], 0) and _namen(m)[-2:] == ["fr1", "fr2"]
    assert _zieh(m, ["C_separator"], 0) and _trenner(m)[:2] == ["C_separator", "D_separator"]
    assert _zieh(m, ["C_separator"], len(m._rows))
    assert _trenner(m)[-1] == "C_separator" and _namen(m)[-2:] == ["fr1", "fr2"]


@pytest.mark.parametrize("zug, vor, erwartet", [
    (["C_separator", "D_separator"], "B_separator", "ACDB"),
    (["B_separator", "C_separator"], "B_separator", "ABCD"),      # eigene Stelle
    (["D_separator"], "B_separator", "ADBC"),
])
def test_ziehen_bei_filter_nicht_einen_block_zu_hoch(zug, vor, erwartet):
    from tests.test_subseparators import _entry
    from anvil.widgets._mod_list.proxy import ModListProxyModel
    order = ["A_separator", "x1", "a2", "B_separator", "x2", "b3",
             "C_separator", "x3", "D_separator", "x4"]
    m = _model(order)
    p = ModListProxyModel()
    p.setSourceModel(m)
    p.set_mod_entries([_entry(n) for n in order])
    p.set_filter_state("x", set(), set())
    sichtbar = [order[p.mapToSource(p.index(r, 0)).row()] for r in range(p.rowCount())]
    assert "a2" not in sichtbar
    mime = m.mimeData([m.index(order.index(n), 0) for n in zug])
    p.dropMimeData(mime, Qt.DropAction.MoveAction, sichtbar.index(vor), 0, QModelIndex())
    assert "".join(n[0] for n in _trenner(m)) == erwartet
    assert _bloecke(_namen(m)) == _bloecke(order)
