"""Spaltenkopf: 1. Klick A–Z, 2. Klick Z–A, 3. Klick Sortierung aus.

Mod-Liste (alle Spalten außer Haken und Priorität) und Kleiderschrank
(Name, Version, Körper, Passt). Sortieren ist nur Anzeige.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from anvil.models.mod_list_model import (
    COL_CATEGORY, COL_CHECK, COL_NAME, COL_PRIORITY, COL_VERSION, ROLE_FOLDER_NAME, ModRow,
)
from anvil.widgets._mod_list import wardrobe_sort as WS
from anvil.widgets._mod_list.wardrobe import FOLDER_ROLE, GROUP_ROLE

ASC = Qt.SortOrder.AscendingOrder
DESC = Qt.SortOrder.DescendingOrder
QUELLE = ["B", "A", "Sep1", "Zeta", "Alpha", "Sep2", "F", "E"]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    a = QApplication.instance() or QApplication([])
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    QSettings().remove("wardrobe/sort")
    yield a
    QSettings().remove("wardrobe/sort")   # spätere Tests bauen den Bereich ungeschützt


def _zeilen() -> list[ModRow]:
    def mod(name, version=""):
        return ModRow(True, name, version=version, folder_name=name)

    def sep(name):
        return ModRow(True, name, is_separator=True, folder_name=name)

    zeilen = [mod("B", "1.0"), mod("A", "2.0"), sep("Sep1"), mod("Zeta", "1.10"),
              mod("Alpha", "1.9"), sep("Sep2"), mod("F"), mod("E", "1.0")]
    for i, z in enumerate(zeilen):
        z.priority = i
    return zeilen


@pytest.fixture
def ansicht(app):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    v.resize(1100, 700)
    v.source_model().set_mods(_zeilen())
    v.show()
    app.processEvents()
    yield v
    v.flush_column_widths()
    v.close()
    v.deleteLater()
    app.processEvents()


def _anzeige(v) -> list[str]:
    px = v._proxy_model
    return [px.index(r, 0).data(ROLE_FOLDER_NAME) for r in range(px.rowCount())]


def _klick(app, header, col: int) -> None:
    x = header.sectionViewportPosition(col) + header.sectionSize(col) // 2
    QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, QPoint(x, header.height() // 2))
    app.processEvents()


def _schnell(app, header, col: int) -> None:
    """Drei schnelle Klicks, wie die Maus sie schickt: der zweite ist ein Doppelklick."""
    p = QPointF(header.sectionViewportPosition(col) + header.sectionSize(col) / 2,
                header.height() / 2)
    links, keine = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    for art, knopf in ((QEvent.Type.MouseButtonPress, links), (QEvent.Type.MouseButtonRelease, keine),
                       (QEvent.Type.MouseButtonDblClick, links), (QEvent.Type.MouseButtonRelease, keine),
                       (QEvent.Type.MouseButtonPress, links), (QEvent.Type.MouseButtonRelease, keine)):
        QApplication.sendEvent(header.viewport(), QMouseEvent(
            art, p, header.viewport().mapToGlobal(p), Qt.MouseButton.LeftButton, knopf,
            Qt.KeyboardModifier.NoModifier))
        app.processEvents()


def _stand(h) -> tuple:
    return (h.sortIndicatorSection(), h.sortIndicatorOrder())


# ── Mod-Liste ────────────────────────────────────────────────────────


@pytest.mark.parametrize("col", [COL_NAME, COL_VERSION, COL_CATEGORY])
def test_dritter_klick_schaltet_die_sortierung_aus(ansicht, app, col):
    h = ansicht._tree.header()
    _klick(app, h, col)
    assert _stand(h) == (col, ASC) and not ansicht.is_priority_order()
    _klick(app, h, col)
    assert _stand(h) == (col, DESC) and not ansicht.is_priority_order()
    _klick(app, h, col)
    assert _stand(h) == (COL_PRIORITY, ASC)
    assert ansicht.is_priority_order()
    assert _anzeige(ansicht) == QUELLE
    # Und wieder von vorn
    _klick(app, h, col)
    assert _stand(h) == (col, ASC)


def test_dritter_klick_wird_gemerkt(ansicht, app):
    from anvil.widgets._mod_list.common import _view_settings
    h = ansicht._tree.header()
    for _ in range(3):
        _klick(app, h, COL_NAME)
    assert _view_settings().value("modlist/sort_column") == "priority"
    assert _view_settings().value("modlist/sort_order") == "asc"


def test_nach_dem_dritten_klick_geht_verschieben_wieder(ansicht, app):
    h = ansicht._tree.header()
    for _ in range(2):
        _klick(app, h, COL_NAME)
    assert not ansicht.is_priority_order()
    _klick(app, h, COL_NAME)
    assert ansicht.is_priority_order()
    assert ansicht._proxy_model.sortColumn() == -1


def test_prioritaet_hat_nur_zwei_schritte(ansicht, app):
    h = ansicht._tree.header()
    _klick(app, h, COL_PRIORITY)
    assert _stand(h) == (COL_PRIORITY, DESC)
    _klick(app, h, COL_PRIORITY)
    assert _stand(h) == (COL_PRIORITY, ASC) and ansicht.is_priority_order()
    _klick(app, h, COL_PRIORITY)
    assert _stand(h) == (COL_PRIORITY, DESC)


def test_drei_schnelle_klicks_schalten_aus(ansicht, app):
    h = ansicht._tree.header()
    _schnell(app, h, COL_NAME)
    assert _stand(h) == (COL_PRIORITY, ASC) and ansicht.is_priority_order()


def test_haken_spalte_sortiert_nicht(ansicht, app):
    h = ansicht._tree.header()
    _klick(app, h, COL_CHECK)
    assert _stand(h) == (COL_PRIORITY, ASC) and ansicht.is_priority_order()


def test_andere_spalte_nach_z_a_beginnt_mit_a_z(ansicht, app):
    h = ansicht._tree.header()
    _klick(app, h, COL_NAME)
    _klick(app, h, COL_NAME)
    _klick(app, h, COL_VERSION)
    assert _stand(h) == (COL_VERSION, ASC)


def test_programm_setzt_a_z_ohne_klick_bleibt_a_z(ansicht, app):
    """Nur ein echter Klick schaltet aus -- Aufrufe aus dem Programm nicht."""
    h = ansicht._tree.header()
    h.setSortIndicator(COL_NAME, DESC)
    h.setSortIndicator(COL_NAME, ASC)
    assert _stand(h) == (COL_NAME, ASC)
    assert ansicht._proxy_model.sortColumn() == COL_NAME


def test_quellmodell_bleibt_bei_allen_klicks_gleich(ansicht, app):
    vorher = [r.folder_name for r in ansicht.source_model()._rows]
    h = ansicht._tree.header()
    for _ in range(3):
        _klick(app, h, COL_NAME)
    assert [r.folder_name for r in ansicht.source_model()._rows] == vorher


# ── Kleiderschrank: Logik ───────────────────────────────────────────


def test_schritte():
    assert WS.next_state(None, WS.COL_NAME) == (WS.COL_NAME, False)
    assert WS.next_state((WS.COL_NAME, False), WS.COL_NAME) == (WS.COL_NAME, True)
    assert WS.next_state((WS.COL_NAME, True), WS.COL_NAME) is None
    assert WS.next_state((WS.COL_NAME, True), WS.COL_FIT) == (WS.COL_FIT, False)
    assert WS.next_state((WS.COL_NAME, False), 0) == (WS.COL_NAME, False)  # Schalter
    assert WS.next_state(None, 0) is None


def test_laden_und_merken_mit_spaltennamen():
    assert WS.dump((WS.COL_VERSION, True)) == ["version", 1]
    assert WS.dump(None) == []
    assert WS.load(["version", "1"]) == (WS.COL_VERSION, True)
    assert WS.load(["name", "0"]) == (WS.COL_NAME, False)
    assert WS.load(["fit", "false"]) == (WS.COL_FIT, False)
    assert WS.load([]) is None
    assert WS.load(None) is None
    assert WS.load(["2", "1"]) is None
    assert WS.load(["x", "1"]) is None


def _z(name, version="", bodies="", fit_text="", children=None, where=None):
    return {"folder": name, "name": name, "version": version, "bodies": bodies,
            "fit": None, "fit_text": fit_text, "children": children or [], "where": where}


def _gruppen():
    return [
        ("Hosen", [_z("b", "1.10"), _z("A", "1.9"), _z("c")],
         [("Kurz", [_z("z", "2"), _z("y", "1")], [])]),
        ("Kleider", [_z("Dress", "1.0", children=[_z("Zusatz b"), _z("Zusatz a")]),
                     _z("abend", "")]),
    ]


def _namen(zeilen):
    return [z["name"] for z in zeilen]


def test_faecher_bleiben_sortiert_wird_innen():
    raus = WS.sort_groups(_gruppen(), (WS.COL_NAME, False))
    assert [g[0] for g in raus] == ["Hosen", "Kleider"]
    assert _namen(raus[0][1]) == ["A", "b", "c"]
    assert raus[0][2][0][0] == "Kurz"
    assert _namen(raus[0][2][0][1]) == ["y", "z"]
    assert _namen(raus[1][1]) == ["abend", "Dress"]
    # Zusätze bleiben unter ihrer Haupt-Mod, sortiert
    assert _namen(raus[1][1][1]["children"]) == ["Zusatz a", "Zusatz b"]


def test_version_natuerlich_leere_unten_in_beiden_richtungen():
    auf = WS.sort_groups(_gruppen(), (WS.COL_VERSION, False))
    ab = WS.sort_groups(_gruppen(), (WS.COL_VERSION, True))
    assert _namen(auf[0][1]) == ["A", "b", "c"]          # 1.9 vor 1.10, leer unten
    assert _namen(ab[0][1]) == ["b", "A", "c"]
    assert _namen(ab[1][1]) == ["Dress", "abend"]


def test_aus_laesst_die_daten_unberuehrt():
    g = _gruppen()
    assert WS.sort_groups(g, None) is g
    vorher = _namen(g[1][1][0]["children"])
    WS.sort_groups(g, (WS.COL_NAME, False))
    assert _namen(g[1][1][0]["children"]) == vorher     # Original nicht verändert


def test_unbekannte_werte_stehen_unten():
    from anvil.core.translator import tr
    # Default: „–“ = liegt in keinem Profil
    g = [("F", [_z("nirgends", fit_text="–"), _z("an", where=[("romance", True)]),
                _z("auch", where=[("ebb", True)])])]
    for desc in (False, True):
        assert _namen(WS.sort_groups(g, (WS.COL_FIT, desc))[0][1])[-1] == "nirgends"
    # Im Profil: passt, passt nicht, unbekannt unten
    g = [("F", [dict(_z("unbek", fit_text="? unbekannt")),
                dict(_z("nicht", fit_text="✗ passt nicht"), fit=False),
                dict(_z("passt", fit_text="✓ passt"), fit=True)])]
    assert _namen(WS.sort_groups(g, (WS.COL_FIT, False))[0][1]) == ["passt", "nicht", "unbek"]
    assert _namen(WS.sort_groups(g, (WS.COL_FIT, True))[0][1]) == ["nicht", "passt", "unbek"]
    g = [("F", [_z("q", bodies="?"), _z("n", bodies=tr("wardrobe.not_scanned")),
                _z("w", bodies="⚠ EBB"), _z("e", bodies="EBB"), _z("a", bodies="Angel")])]
    auf = _namen(WS.sort_groups(g, (WS.COL_BODIES, False))[0][1])
    ab = _namen(WS.sort_groups(g, (WS.COL_BODIES, True))[0][1])
    assert auf[:3] == ["a", "w", "e"] and set(auf[3:]) == {"q", "n"}
    assert ab[:3] == ["w", "e", "a"] and set(ab[3:]) == {"q", "n"}


def test_passt_in_default_nach_profilen():
    g = [("F", [_z("x", where=[("romance", True), ("gameplay", False)]),
                _z("y", where=[("atelier", True)]),
                _z("w", where=[("romance", False)])])]
    raus = WS.sort_groups(g, (WS.COL_FIT, False))
    assert _namen(raus[0][1]) == ["y", "x", "w"]


# ── Kleiderschrank: Bereich ─────────────────────────────────────────


def _bereich(app):
    from anvil.widgets._mod_list.wardrobe import WardrobePane
    pane = WardrobePane()
    pane.resize(1200, 600)
    pane.show()
    pane.bar.expand()
    pane.show_data(_gruppen())
    app.processEvents()
    return pane


def _sichtbar(pane):
    hosen = pane.tree.topLevelItem(0)
    return [hosen.child(i).text(1) for i in range(hosen.childCount())
            if hosen.child(i).data(0, FOLDER_ROLE)]


def test_bereich_drei_klicks(app):
    pane = _bereich(app)
    kopf = pane.tree.header()
    assert not kopf.isSortIndicatorShown()
    assert _sichtbar(pane) == ["b", "A", "c"]
    _klick(app, kopf, WS.COL_NAME)
    assert _sichtbar(pane) == ["A", "b", "c"]
    assert kopf.isSortIndicatorShown() and _stand(kopf) == (WS.COL_NAME, ASC)
    _klick(app, kopf, WS.COL_NAME)
    assert _sichtbar(pane) == ["c", "b", "A"]
    assert _stand(kopf) == (WS.COL_NAME, DESC)
    _klick(app, kopf, WS.COL_NAME)
    assert _sichtbar(pane) == ["b", "A", "c"]
    assert not kopf.isSortIndicatorShown()
    # Fächer bleiben in ihrer Reihenfolge
    assert pane.tree.topLevelItem(1).data(0, GROUP_ROLE) == "Kleider"
    pane.deleteLater()


def test_bereich_schalter_spalte_und_merken(app):
    pane = _bereich(app)
    kopf = pane.tree.header()
    _klick(app, kopf, 0)
    assert not kopf.isSortIndicatorShown()
    assert _sichtbar(pane) == ["b", "A", "c"]
    _klick(app, kopf, WS.COL_VERSION)
    _klick(app, kopf, WS.COL_VERSION)
    _klick(app, kopf, 0)                     # Schalter: Pfeil bleibt bei Version
    assert _stand(kopf) == (WS.COL_VERSION, DESC) and kopf.isSortIndicatorShown()
    pane.deleteLater()
    neu = _bereich(app)                      # Neustart: Sortierung ist noch da
    assert _stand(neu.tree.header()) == (WS.COL_VERSION, DESC)
    assert _sichtbar(neu) == ["b", "A", "c"]
    neu.deleteLater()


def test_bereich_gewaehlte_kleidung_bleibt_gewaehlt(app):
    pane = _bereich(app)
    hosen = pane.tree.topLevelItem(0)
    pane.tree.setCurrentItem(hosen.child(hosen.childCount() - 1))   # „c“
    hosen.child(hosen.childCount() - 2).setSelected(True)            # „A“ dazu
    _klick(app, pane.tree.header(), WS.COL_NAME)
    _klick(app, pane.tree.header(), WS.COL_NAME)
    assert pane.tree.currentItem().text(1) == "c"
    assert sorted(i.text(1) for i in pane.tree.selectedItems()) == ["A", "c"]
    pane.deleteLater()


def test_bereich_drei_schnelle_klicks(app):
    pane = _bereich(app)
    _schnell(app, pane.tree.header(), WS.COL_NAME)
    assert not pane.tree.header().isSortIndicatorShown()
    assert _sichtbar(pane) == ["b", "A", "c"]
    assert QSettings().value("wardrobe/sort", []) in ([], None)
    pane.deleteLater()


def test_bereich_merkt_den_spaltennamen(app):
    pane = _bereich(app)
    _klick(app, pane.tree.header(), WS.COL_VERSION)
    assert [str(x) for x in QSettings().value("wardrobe/sort")] == ["version", "0"]
    pane.deleteLater()


def test_bereich_doppelklick_ohne_gezaehlten_klick_tut_nichts(app):
    """Am Spaltenrand zählt ein Einzelklick nicht -- dann auch der Doppelklick nicht."""
    pane = _bereich(app)
    pane._on_header_double_clicked(WS.COL_NAME)
    assert pane._sort is None
    pane.deleteLater()


def test_modliste_doppelklick_ohne_gezaehlten_klick_tut_nichts(ansicht, app):
    ansicht._on_header_double_clicked(COL_NAME)
    assert ansicht.is_priority_order()


def _viele(n=60):
    return [("Fach", [_z(f"m{i:02d}", version=str(i)) for i in range(n)]),
            ("Zweites", [_z("x")])]


def test_bereich_rollstelle_bleibt_wenn_die_zeile_im_bild_bleibt(app):
    from anvil.widgets._mod_list.wardrobe import WardrobePane
    pane = WardrobePane()
    pane.resize(900, 500)
    pane.show()
    pane.bar.expand()
    pane.show_data(_viele())
    pane.resize(900, 500)
    app.processEvents()
    assert pane.tree.viewport().height() > 100
    fach = pane.tree.topLevelItem(0)
    leiste = pane.tree.verticalScrollBar()
    leiste.setValue(20)
    app.processEvents()
    pane.tree.setCurrentItem(fach.child(25))
    app.processEvents()
    vorher = (leiste.value(), pane.tree.visualItemRect(fach.child(25)).y())
    _klick(app, pane.tree.header(), WS.COL_NAME)    # gleiche Reihenfolge wie vorher
    neu = pane.tree.currentItem()
    assert neu.text(1) == "m25"
    assert (leiste.value(), pane.tree.visualItemRect(neu).y()) == vorher
    pane.deleteLater()


def test_bereich_fach_als_aktuelle_zeile_bleibt(app):
    pane = _bereich(app)
    pane.tree.setCurrentItem(pane.tree.topLevelItem(1))       # Fach „Kleider“
    _klick(app, pane.tree.header(), WS.COL_NAME)
    assert pane.tree.currentItem().data(0, GROUP_ROLE) == "Kleider"
    pane.deleteLater()


def test_bereich_zugeklapptes_fach_bleibt_zu(app):
    pane = _bereich(app)
    hosen = pane.tree.topLevelItem(0)
    pane.tree.setCurrentItem(hosen.child(hosen.childCount() - 1))
    hosen.setExpanded(False)
    app.processEvents()
    assert "Hosen" in pane._closed
    _klick(app, pane.tree.header(), WS.COL_NAME)
    assert not pane.tree.topLevelItem(0).isExpanded()
    assert "Hosen" in pane._closed
    assert "Hosen" in (QSettings().value("wardrobe/closed_groups", []) or [])
    pane.deleteLater()
