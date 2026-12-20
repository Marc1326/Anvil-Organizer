"""Such-Wahlen „Mit Update“ filtern Mod-Liste und Kleiderschrank direkt; leere Trenner
fallen bei jedem Filter weg."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from anvil.core import mod_search as ms
from anvil.widgets._mod_list import wardrobe_filter as WF
from tests.test_suche_auswahl import _FENSTER


# ── Liste: Trenner und „nur Updates“ ─────────────────────────────────

def _e(name, sep=False, sub=False):
    label = name.removesuffix("_separator").removesuffix("_subseparator")
    return SimpleNamespace(name=name, display_name=label if (sep or sub) else name, author="",
                           primary_category=0, is_separator=sep, is_subseparator=sub,
                           enabled=True, category_ids=[], nexus_category=0)


def _proxy(text, eintraege, updates=(), nur_updates=False):
    from anvil.widgets._mod_list.proxy import ModListProxyModel
    proxy = ModListProxyModel()
    proxy._mod_entries = eintraege
    zeilen = [SimpleNamespace(update_info=("version", "1", "2") if e.name in updates else ())
              for e in eintraege]
    proxy.sourceModel = lambda: SimpleNamespace(_rows=zeilen)
    proxy._filter_text = text.lower()
    proxy._filter_prop_ids = proxy._filter_cat_ids = proxy._filter_nexus_cat_ids = set()
    proxy._only_updates = nur_updates
    return proxy


def _sichtbar(proxy):
    return [e.name for i, e in enumerate(proxy._mod_entries) if proxy._row_visible(i)]


_LISTE = [_e("Gameplay_separator", sep=True), _e("Laufen"),
          _e("Optik_separator", sep=True), _e("Gebäude_subseparator", sub=True), _e("Haus"),
          _e("Naked Crowds"),
          _e("naked_separator", sep=True), _e("NPC Topless"), _e("Lizzy"),
          _e("Kleidung_separator", sep=True), _e("Naked Extra_subseparator", sub=True), _e("Rock"),
          _e("Leer_separator", sep=True)]


def test_trenner_ohne_passende_mod_fallen_weg():
    # „Naked Crowds“ steht unter Optik (nach dem Unter-Trenner Gebäude, aber in dessen Block)
    assert _sichtbar(_proxy("crowds", _LISTE)) == [
        "Optik_separator", "Gebäude_subseparator", "Naked Crowds"]
    assert _sichtbar(_proxy("laufen", _LISTE)) == ["Gameplay_separator", "Laufen"]


def test_passender_trennername_bringt_alle_seine_mods():
    assert _sichtbar(_proxy("naked", _LISTE)) == [
        "Optik_separator", "Gebäude_subseparator", "Naked Crowds",
        "naked_separator", "NPC Topless", "Lizzy",
        "Kleidung_separator", "Naked Extra_subseparator", "Rock"]


def test_unter_trenner_haelt_seinen_haupt_trenner():
    assert _sichtbar(_proxy("extra", _LISTE)) == [
        "Kleidung_separator", "Naked Extra_subseparator", "Rock"]


def test_nur_updates_auch_ohne_text_und_mit_text_weniger():
    updates = {"Haus", "Lizzy", "Rock"}
    assert _sichtbar(_proxy("", _LISTE, updates, nur_updates=True)) == [
        "Optik_separator", "Gebäude_subseparator", "Haus",
        "naked_separator", "Lizzy",
        "Kleidung_separator", "Naked Extra_subseparator", "Rock"]
    # Trenner-Name passt, aber nur seine Mods MIT Update kommen mit
    assert _sichtbar(_proxy("naked", _LISTE, updates, nur_updates=True)) == [
        "naked_separator", "Lizzy", "Kleidung_separator", "Naked Extra_subseparator", "Rock"]
    assert _sichtbar(_proxy("laufen", _LISTE, updates, nur_updates=True)) == []


def test_genau_so_nur_was_zu_sehen_ist():
    assert _proxy("lizzy", _LISTE).exact_names() == ["Lizzy"]
    assert _proxy("lizzy", _LISTE, {"Rock"}, nur_updates=True).exact_names() == []


def test_box_zeigt_bei_mit_update_nichts():
    from tests.test_suche_auswahl import _quelle
    for scope in ms.UPDATE_SCOPES:
        assert ms.search(_quelle(), "augen", scope) == []


# ── Kleiderschrank ──────────────────────────────────────────────────

def _kleid(name, update=True, kinder=()):
    return {"folder": name, "name": name, "author": "", "update": "x" if update else "",
            "children": list(kinder), "version": "", "check": None, "here": True,
            "bodies": "", "bodies_tip": "", "fit": "", "fit_text": "", "where": "",
            "shared": False, "core": False, "body_tags": []}


_SCHRANK = [
    ("Hosen", [_kleid("Lederrock"), _kleid("Jeans", update=False)], []),
    ("Kopf", [], [("Hüte", [_kleid("Cap", update=False,
                                  kinder=[_kleid("Cap Patch")])], [])]),
    ("Schuhe", [_kleid("Stiefel", update=False)], []),
]


def _schrank(text):
    return [(h, [z["folder"] for z in zeilen],
             [(n, [(z["folder"], [k["folder"] for k in z["children"]]) for z in kz])
              for n, kz, _r in unter])
            for h, zeilen, unter in WF.search(_SCHRANK, ms.parse_query(text))]


def test_kleiderschrank_nur_mit_update():
    assert _schrank("") == [("Hosen", ["Lederrock"], []),
                            ("Kopf", [], [("Hüte", [("Cap", ["Cap Patch"])])])]
    assert _schrank("leder") == [("Hosen", ["Lederrock"], [])]
    assert _schrank("hüte") == [("Kopf", [], [("Hüte", [("Cap", ["Cap Patch"])])])]
    assert _schrank("schuhe") == []


# ── Mit echtem Hauptfenster ──────────────────────────────────────────

_META = """
for mod, alt, neu in (("Mod A", "1.0", "1.1"), ("Eve Mod", "2.0", "2.5")):
    (ordner / ".mods" / mod / "meta.ini").write_text(
        "[General]\\nmodid=12\\nversion=%s\\nnewestVersion=%s\\nlastUpdateCheck=1700000000\\n"
        % (alt, neu))
fenster.switch_instance("Spiel")
QApplication.processEvents()

def liste():
    p = fenster._mod_list_view._proxy_model
    return [p._mod_entries[p.mapToSource(p.index(r, 0)).row()].name for r in range(p.rowCount())]
"""


def test_mit_update_filtert_die_liste(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + _META + """
box = fenster._search_popup
ergebnis["vorher"] = liste()
fenster._search_set_scope("updates_list")
QApplication.processEvents()
ergebnis["box"] = box.isHidden()
ergebnis["liste"] = liste()
ergebnis["leiste"] = fenster._mod_list_view.filter_hint.text.text()
ergebnis["schrank"] = fenster._mod_list_view.wardrobe._search
suchen("haare")
ergebnis["haare"] = liste()
ergebnis["box2"] = box.isHidden()
suchen("mod")
ergebnis["mod"] = liste()
# Zugeklappter Schrank wird aufgeklappt (im kleinen Testfenster fehlt der Platz dafür --
# deshalb nur prüfen, dass es angefordert wird)
leiste = fenster._mod_list_view.wardrobe.bar
leiste.set_collapsed(True)
aufgeklappt = []
leiste.expand = lambda: aufgeklappt.append(1)
fenster._mod_list_view.wardrobe.hide()
fenster._search_set_scope("updates_all")
ergebnis["versteckt_bleibt_zu"] = aufgeklappt == []
fenster._search_set_scope("updates_list")
fenster._mod_list_view.wardrobe.show()
fenster._search_set_scope("updates_all")
ergebnis["schrank_offen"] = aufgeklappt == [1]
ergebnis["schrank_alle"] = fenster._mod_list_view.wardrobe._search is not None
fenster._profile_bar.profile_changed.emit("eve")
QApplication.processEvents()
ergebnis["eve"] = liste()
fenster._search_list_off()          # ✕ über der Liste
QApplication.processEvents()
ergebnis["aus"] = (fenster._search_scope_now(), fenster._mod_search.text(),
                   fenster._mod_list_view._proxy_model.only_updates(),
                   fenster._mod_list_view.wardrobe._search)
""")
    assert ergebnis["vorher"] == ["Optik_separator", "Mod A", "Haare"]
    assert ergebnis["box"] is True
    assert ergebnis["liste"] == ["Optik_separator", "Mod A"]
    assert ergebnis["leiste"] == "Nur Mods mit Update"
    assert ergebnis["schrank"] is None
    assert ergebnis["haare"] == []
    assert ergebnis["box2"] is True
    assert ergebnis["mod"] == ["Optik_separator", "Mod A"]
    assert ergebnis["schrank_alle"] is True
    assert ergebnis["schrank_offen"] is True
    assert ergebnis["versteckt_bleibt_zu"] is True
    assert ergebnis["eve"] == ["Optik_separator", "Mod A", "Eve_separator", "Eve Mod"]   # Mod A: von Default weitergeleitet
    assert ergebnis["aus"] == ["profile", "", False, None]


# ── Befunde der Prüfer ──────────────────────────────────────────────

@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class _Einst:
    """QSettings im Speicher -- nichts landet in der echten Einstellungsdatei."""
    speicher: dict = {}

    def value(self, k, default=None, type=None):
        return self.speicher.get(k, default)

    def setValue(self, k, v):
        self.speicher[k] = v


def test_minus_wort_gilt_auch_unter_passendem_trenner():
    assert _sichtbar(_proxy("naked -lizzy", _LISTE)) == [
        "Optik_separator", "Gebäude_subseparator", "Naked Crowds",
        "naked_separator", "NPC Topless",
        "Kleidung_separator", "Naked Extra_subseparator", "Rock"]
    # Nur Minus-Wörter: kein Trenner „passt“ -- es bleibt, was das Wort nicht enthält
    assert "Lizzy" not in _sichtbar(_proxy("-lizzy", _LISTE))
    assert "NPC Topless" in _sichtbar(_proxy("-lizzy", _LISTE))
    assert "Leer_separator" not in _sichtbar(_proxy("-lizzy", _LISTE))   # leer bleibt weg


def test_teil_von_separator_passt_auf_keinen_trenner():
    for text in ("sep", "ator", "rat", "subsep"):
        assert _sichtbar(_proxy(text, _LISTE)) == [], text


def test_geaenderte_zeile_prueft_ihren_trenner_neu(app):
    from PySide6.QtCore import QAbstractListModel, Qt
    from anvil.widgets._mod_list.proxy import ModListProxyModel

    class Quelle(QAbstractListModel):
        def __init__(self, namen):
            super().__init__()
            self._rows = [SimpleNamespace(update_info=()) for _ in namen]

        def rowCount(self, parent=None):
            return len(self._rows)

        def data(self, index, role=Qt.ItemDataRole.DisplayRole):
            return None

    eintraege = [_e("Optik_separator", sep=True), _e("Haus"), _e("Laufen")]
    quelle = Quelle(eintraege)
    proxy = ModListProxyModel()
    proxy.setSourceModel(quelle)
    proxy.set_mod_entries(eintraege)
    proxy.set_only_updates(True)
    assert proxy.rowCount() == 0
    quelle._rows[1].update_info = ("version", "1", "2")
    quelle.dataChanged.emit(quelle.index(1), quelle.index(1), [])
    app.processEvents()
    assert proxy.rowCount() == 2          # Trenner + Haus
    # Nur Aussehen geändert: kein neues Filtern nötig
    quelle.dataChanged.emit(quelle.index(1), quelle.index(1),
                            [Qt.ItemDataRole.BackgroundRole])
    assert not proxy._refilter_timer.isActive()


class _Signal:
    def __init__(self):
        self.gesehen = 0

    def emit(self):
        self.gesehen += 1


def _zieh_versuch(proxy) -> int:
    from anvil.widgets._mod_list.tree import _DropTreeView
    baum = SimpleNamespace(model=lambda: proxy, reorder_blocked=_Signal(),
                           filter_drag_blocked=_Signal())
    _DropTreeView.startDrag(baum, 0)
    return baum.filter_drag_blocked.gesehen


def test_ziehen_gesperrt_bei_jedem_filter():
    proxy = _proxy("", _LISTE)
    assert proxy.has_filter() is False
    proxy._filter_prop_ids = {1}                    # Filter-Knopf
    assert _zieh_versuch(proxy) == 1
    assert _zieh_versuch(_proxy("", _LISTE, nur_updates=True)) == 1
    assert _zieh_versuch(_proxy("haus", _LISTE)) == 1


def test_kleiderschrank_minus_wort_und_hinweis(app, monkeypatch):
    assert _schrank("hosen -leder") == []
    assert _schrank("cap -patch") == []
    # Passendes Fach bringt die Zusätze mit, auch wenn die Haupt-Mod ausgeschlossen ist
    assert _schrank("hüte -cap") == []                       # „Cap Patch“ enthält auch „cap“
    alt = _SCHRANK[1]
    _SCHRANK[1] = ("Kopf", [], [("Hüte", [_kleid("Cap", update=False,
                                                kinder=[_kleid("Schirm")])], [])])
    try:
        assert _schrank("hüte -cap") == [("Kopf", [], [("Hüte", [("Cap", ["Schirm"])])])]
    finally:
        _SCHRANK[1] = alt
    from anvil.widgets._mod_list import wardrobe as WP
    monkeypatch.setattr(_Einst, "speicher", {})
    monkeypatch.setattr(WF, "QSettings", _Einst)
    monkeypatch.setattr(WP, "QSettings", _Einst)
    pane = WP.WardrobePane()
    pane.show_data(_SCHRANK, "", "")
    pane._closed = {"Kopf", "Hüte"}
    pane.set_search(ms.parse_query(""))
    assert pane.hint.text() == "Nur Kleidung mit Update"
    kopf = pane.tree.topLevelItem(1)
    assert kopf.isExpanded() and kopf.child(0).isExpanded()    # zugeklappt, aber Treffer
    pane.set_search(ms.parse_query("schuhe"))
    assert pane.hint.text() == "Keine passende Kleidung mit Update"
    pane.set_search(None)
    assert pane.hint.isHidden()


def test_box_minus_wort_auch_fuer_mods_im_trenner():
    from tests.test_suche_auswahl import _quelle
    src = _quelle()
    mit = [k.label for h in ms.search(src, "optik", ms.SCOPE_ALL) for k in h.children]
    assert mit
    ohne = [k.label for h in ms.search(src, f"optik -{mit[0].split()[0].lower()}",
                                       ms.SCOPE_ALL) for k in h.children]
    assert mit[0] not in ohne


def test_mit_update_gilt_nach_dem_start_nicht_mehr(hauptfenster_prozess):
    # Ein Filter, der nach dem Neustart fast alles versteckt, sähe aus wie verlorene Mods
    vorher = """
from pathlib import Path
from PySide6.QtCore import QSettings
QSettings(str(Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf"),
          QSettings.Format.IniFormat).setValue("ModList/search_scope", "updates_all")
"""
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
ergebnis["wahl"] = fenster._search_scope
ergebnis["filter"] = fenster._mod_list_view._proxy_model.only_updates()
""", vorher=vorher)
    assert ergebnis == {"wahl": "profile", "filter": False}
