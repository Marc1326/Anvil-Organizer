"""Eigene Markierungen: Symbol in der Spalte „Markierungen“, per Rechtsklick."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from anvil.core.mod_entry import _build_entry
from anvil.core.mod_markers import MARKERS, parse_marker
from anvil.models._mod_list_model.constants import COL_MARKERS
from anvil.models._mod_list_model.rows import mod_entry_to_row
from anvil.models.mod_list_model import ModListModel

from tests.test_profile_trennen import _AUFBAU


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _mod(tmp_path, name, meta=""):
    ordner = tmp_path / name
    ordner.mkdir()
    if meta:
        (ordner / "meta.ini").write_text(meta, encoding="utf-8")
    return _build_entry(name, True, 0, tmp_path)


def test_unbekannt_oder_leer_ist_keine_markierung():
    assert parse_marker(" Star ") == "star"
    assert parse_marker("") == ""
    assert parse_marker("regenbogen") == ""
    assert parse_marker(None) == ""


def test_aus_meta_ini(tmp_path):
    assert _mod(tmp_path, "A", "[General]\nmarker = translation\n").marker == "translation"
    assert _mod(tmp_path, "B").marker == ""
    # Trenner tragen keine Markierung, auch wenn eine in der Datei steht
    assert _mod(tmp_path, "T_separator", "[General]\nmarker = star\n").marker == ""


def test_spalte_zeigt_symbol_und_namen(tmp_path, app):
    model = ModListModel()
    model.set_mods([
        mod_entry_to_row(_mod(tmp_path, "A", "[General]\nmarker = flag\n")),
        mod_entry_to_row(_mod(tmp_path, "B")),
    ])
    mit, ohne = model.index(0, COL_MARKERS), model.index(1, COL_MARKERS)
    icon = model.data(mit, Qt.ItemDataRole.DecorationRole)
    assert icon is not None and not icon.isNull()
    assert model.data(ohne, Qt.ItemDataRole.DecorationRole) is None
    from anvil.core.translator import tr
    assert model.data(mit, Qt.ItemDataRole.ToolTipRole) == tr("context.marker_flag")


def test_sortieren_nach_markierung(tmp_path, app):
    model = ModListModel()
    model.set_mods([
        mod_entry_to_row(_mod(tmp_path, "A", "[General]\nmarker = warning\n")),
        mod_entry_to_row(_mod(tmp_path, "B")),
        mod_entry_to_row(_mod(tmp_path, "C", "[General]\nmarker = translation\n")),
    ])
    werte = [model.sort_value(r, COL_MARKERS) for r in range(3)]
    assert werte[0] == (True, MARKERS.index("warning"))
    assert werte[1] == (False, None)
    assert werte[2] == (True, MARKERS.index("translation"))


def test_alle_symbole_vorhanden(app):
    from anvil.models._mod_list_model.rows import _get_marker_icon
    for key in MARKERS:
        icon = _get_marker_icon(key)
        assert icon is not None and not icon.isNull(), key


_MENUE = """
from PySide6.QtCore import QPoint, QItemSelectionModel
from PySide6.QtWidgets import QMenu
from anvil.core.mod_metadata import read_meta_ini
from anvil.models._mod_list_model.constants import COL_MARKERS
import anvil._mainwindow.mod_context_menu as mcm
view = fenster._mod_list_view

def waehlen(*namen):
    flag = QItemSelectionModel.SelectionFlag
    view._tree.selectionModel().clearSelection()
    for name in namen:
        idx = view._proxy_model.mapFromSource(model.index(zeilen().index(name), 0))
        view._tree.selectionModel().select(idx, flag.Select | flag.Rows)

class _Menu(QMenu):
    pfad = []
    gesehen = None
    def exec(self, *a):
        unter = next((a.menu() for a in self.actions()
                      if a.menu() and a.text() == tr("context.marker")), None)
        _Menu.gesehen = None if unter is None else [
            (a.text(), a.isChecked(), a.isEnabled(), a.font().bold())
            for a in unter.actions() if a.text()]
        if unter is not None and _Menu.pfad:
            act = next(a for a in unter.actions() if a.text() == _Menu.pfad[0])
            act.trigger()
        return None
mcm.QMenu = _Menu

def markierung(name):
    return model._rows[zeilen().index(name)].marker
"""


def test_rechtsklick_setzt_und_entfernt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _MENUE + """
waehlen("V1", "V2")
_Menu.pfad = [tr("context.marker_translation")]
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["menue"] = _Menu.gesehen
ergebnis["meta"] = read_meta_ini(inst / ".mods" / "V1").get("marker")
ergebnis["zeilen"] = [markierung("V1"), markierung("V2")]
# Nochmal oeffnen: Haken bei „Übersetzung“, Entfernen geht
_Menu.pfad = []
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["danach"] = _Menu.gesehen
# Neu laden: kommt aus der meta.ini
fenster._reload_mod_list()
ergebnis["neu_geladen"] = markierung("V1")
waehlen("V1")
_Menu.pfad = [tr("context.marker_remove")]
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["entfernt"] = markierung("V1")
ergebnis["v2_bleibt"] = markierung("V2")
fenster._reload_mod_list()
ergebnis["entfernt_neu"] = markierung("V1")
""")
    namen = [t for t, _, _, _ in ergebnis["menue"]]
    assert namen == ["Übersetzung", "Fahne", "Stern", "Achtung", "Markierung entfernen"]
    # Vorher nichts gesetzt: kein Haken, Entfernen aus
    assert not any(c or fett for _, c, _, fett in ergebnis["menue"])
    assert ergebnis["menue"][-1][2] is False
    assert ergebnis["meta"] == "translation"
    assert ergebnis["zeilen"] == ["translation", "translation"]
    assert ergebnis["danach"][0][1] is True
    assert ergebnis["danach"][0][3] is True
    assert ergebnis["danach"][1][3] is False
    assert ergebnis["danach"][-1][2] is True
    assert ergebnis["neu_geladen"] == "translation"
    assert ergebnis["entfernt"] == ""
    assert ergebnis["v2_bleibt"] == "translation"
    assert ergebnis["entfernt_neu"] == ""


def test_andere_eintraege_der_meta_ini_bleiben(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _MENUE + """
(inst / ".mods" / "V1" / "meta.ini").write_text(
    "[General]\\nversion = 1.2\\ncategory = 5\\n[installed]\\nname = V1\\n", encoding="utf-8")
fenster._reload_mod_list()
waehlen("V1")
_Menu.pfad = [tr("context.marker_star")]
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["meta"] = read_meta_ini(inst / ".mods" / "V1")
""")
    meta = ergebnis["meta"]
    assert meta["marker"] == "star"
    assert meta["version"] == "1.2"
    assert meta["category"] == "5"


def test_nur_trenner_kein_menue(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _MENUE + """
waehlen("Vanilla_separator")
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["menue"] = _Menu.gesehen
""")
    assert ergebnis["menue"] is None


def test_trenner_in_auswahl_wird_uebersprungen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _MENUE + """
waehlen("Vanilla_separator", "V1")
_Menu.pfad = [tr("context.marker_flag")]
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["v1"] = markierung("V1")
ergebnis["trenner"] = read_meta_ini(inst / ".mods" / "Vanilla_separator").get("marker", "")
""")
    assert ergebnis["v1"] == "flag"
    assert ergebnis["trenner"] == ""


def _modell(tmp_path, *zeilen, wirkt=True):
    model = ModListModel()
    model._keep_names_wirkt = lambda: wirkt
    rows = []
    for name, meta in zeilen:
        rows.append(mod_entry_to_row(_mod(tmp_path, name, meta)))
    model.set_mods(rows)
    return model


def test_fahne_am_trenner(tmp_path, app):
    eigen = "[General]\nmarker = star\n"
    dateinamen = "[General]\nkeep_file_names = true\n"
    model = _modell(tmp_path, ("A_separator", ""), ("A1", eigen),
                    ("B_separator", ""), ("B1", ""), ("C_separator", ""), ("C1", dateinamen))
    for zeile, kinder in ((0, 1), (2, 1), (4, 1)):
        model._rows[zeile].child_count = kinder
    assert model._any_child_has_markers(0)
    assert not model._any_child_has_markers(2)
    assert model._any_child_has_markers(4)
    # „≡“ zaehlt nur, wo es auch angezeigt wird
    model._keep_names_wirkt = lambda: False
    assert not model._any_child_has_markers(4)
    assert model._any_child_has_markers(0)


def test_dateinamen_zeichen_hinter_den_markierungen(tmp_path, app):
    model = _modell(tmp_path, ("A", "[General]\nkeep_file_names = true\n"),
                    ("B", "[General]\nmarker = warning\n"))
    assert model.sort_value(0, COL_MARKERS)[1] > model.sort_value(1, COL_MARKERS)[1]


def test_tooltip_mit_beidem(tmp_path, app):
    from anvil.core.translator import tr
    model = _modell(tmp_path, ("A", "[General]\nmarker = star\nkeep_file_names = true\n"))
    tipp = model.data(model.index(0, COL_MARKERS), Qt.ItemDataRole.ToolTipRole)
    assert tipp == tr("context.marker_star") + "\n" + tr("tooltip.keep_file_names")
    # Spiel, bei dem „≡“ nichts tut: nur die Markierung
    model._keep_names_wirkt = lambda: False
    tipp = model.data(model.index(0, COL_MARKERS), Qt.ItemDataRole.ToolTipRole)
    assert tipp == tr("context.marker_star")


def test_bg3_kein_menue(app):
    from PySide6.QtWidgets import QMenu
    from anvil._mainwindow.marker_menu import add_marker_menu

    class _Fenster:
        _bg3_installer = object()

        def _entry_for_row(self, r):  # pragma: no cover - darf nicht gefragt werden
            raise AssertionError("BG3 fragt keine Einträge ab")
    menu = QMenu()
    assert add_marker_menu(_Fenster(), menu, [0]) is None
    assert menu.actions() == []


_SORTIERT = """
from PySide6.QtCore import Qt
from anvil._mainwindow.marker_menu import set_marker
proxy = view._proxy_model
def reihenfolge():
    for _ in range(20):
        app.processEvents()
    import time; time.sleep(0.3)
    for _ in range(20):
        app.processEvents()
    return [proxy.mapToSource(proxy.index(i, 0)).row() for i in range(proxy.rowCount())]
"""


def test_sortierte_ansicht_sortiert_neu(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _MENUE + _SORTIERT + """
set_marker(fenster, ["V2"], "warning")
proxy.sort(COL_MARKERS, Qt.SortOrder.AscendingOrder)
vorher = reihenfolge()
ergebnis["vorher"] = [zeilen()[i] for i in vorher if zeilen()[i] in ("V1", "V2")]
set_marker(fenster, ["V1"], "translation")
ergebnis["nachher"] = [zeilen()[i] for i in reihenfolge() if zeilen()[i] in ("V1", "V2")]
""")
    assert ergebnis["vorher"][0] == "V2"
    # Übersetzung steht vor Achtung
    assert ergebnis["nachher"] == ["V1", "V2"]


def test_unbekannte_markierung_wird_nicht_geschrieben(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _MENUE + """
from anvil._mainwindow.marker_menu import set_marker
ergebnis["zahl"] = set_marker(fenster, ["V1"], "regenbogen")
ergebnis["datei"] = (inst / ".mods" / "V1" / "meta.ini").exists()
ergebnis["zeile"] = markierung("V1")
""")
    assert ergebnis["zahl"] == 0
    assert not ergebnis["datei"]
    assert ergebnis["zeile"] == ""


def test_menue_merkt_namen_nicht_zeilen(hauptfenster_prozess):
    """Verschiebt sich die Liste, solange das Menü offen ist, trifft es trotzdem die richtige Mod."""
    ergebnis = hauptfenster_prozess(_AUFBAU + _MENUE + """
from anvil._mainwindow.marker_menu import add_marker_menu
m = QMenu(fenster)
unter = add_marker_menu(fenster, m, [zeilen().index("V1")])
a, b = zeilen().index("V1"), zeilen().index("V2")
model._rows[a], model._rows[b] = model._rows[b], model._rows[a]
next(x for x in unter.actions() if x.text() == tr("context.marker_flag")).trigger()
ergebnis["v1"] = markierung("V1")
ergebnis["v2"] = markierung("V2")
""")
    assert ergebnis["v1"] == "flag"
    assert ergebnis["v2"] == ""
