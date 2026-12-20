"""Such-Auswahl „Mit Update“: Alle, Mod-Liste, Kleiderschrank -- über alle Profile."""

from __future__ import annotations

from datetime import datetime

from anvil.core import mod_search as ms
from tests.test_suche_auswahl import _FENSTER, _quelle

_UPDATES = {"Mod A": "1.0 → 1.1", "Eve Mod": "2 → 3", "Rock": "a → b", "Preset X": "1 → 2"}


def _mit(scope, text="", **mehr):
    return [(t.label, t.profile, t.group, t.kind)
            for t in ms.search(_quelle(updates=_UPDATES, **mehr), text, scope)]


def test_alle_ohne_text_zeigt_jede_mod_einmal():
    assert _mit(ms.SCOPE_UPDATES_ALL) == [
        ("Schöne Augen", "Default", "", ms.KIND_MOD),      # geteilt: nur bei Default
        ("Eve Körper", "eve", "", ms.KIND_MOD),
        ("Lederrock", "", "Hosen & Röcke", ms.KIND_MOD),   # Kleidung: in den Schrank
        ("Gesicht X", "eve", "", ms.KIND_PRESET),
    ]


def test_mod_liste_und_kleiderschrank_getrennt():
    assert [n for n, *_ in _mit(ms.SCOPE_UPDATES_LIST)] == ["Schöne Augen", "Eve Körper"]
    assert [n for n, *_ in _mit(ms.SCOPE_UPDATES_WARDROBE)] == ["Lederrock"]


def test_text_macht_es_weniger():
    assert [n for n, *_ in _mit(ms.SCOPE_UPDATES_ALL, "eve")] == ["Eve Körper"]
    assert [n for n, *_ in _mit(ms.SCOPE_UPDATES_LIST, "-augen")] == ["Eve Körper"]
    assert _mit(ms.SCOPE_UPDATES_ALL, "haare") == []     # Haare hat kein Update


def test_ohne_updates_nichts_und_frameworks_draussen():
    assert ms.search(_quelle(), "", ms.SCOPE_UPDATES_ALL) == []
    assert [n for n, *_ in _mit(ms.SCOPE_UPDATES_LIST, skip={"Eve Mod"})] == ["Schöne Augen"]


def test_mod_in_zwei_profilen_steht_beim_besitzer():
    # „Rock“ ohne Kleiderschrank: gehört Vanilla, liegt auch im früheren eve
    treffer = _mit(ms.SCOPE_UPDATES_LIST, wardrobe={},
                   owners={"Eve_separator": "eve", "Eve Mod": "eve", "Rock": "Vanilla"},
                   also={"Rock": ["eve"]})
    assert [p for n, p, *_ in treffer if n == "Lederrock"] == ["Vanilla"]


def test_preset_in_zwei_profilen_steht_beim_besitzer():
    orders = {"Default": [], "eve": ["Preset X"], "Vanilla": ["Preset X"]}
    treffer = _mit(ms.SCOPE_UPDATES_ALL, orders=orders, also={"Preset X": ["Vanilla"]}, wardrobe={},
                   profiles=["Default", "Vanilla", "eve"])
    assert treffer == [("Gesicht X", "eve", "", ms.KIND_PRESET)]


def test_andere_wahlen_brauchen_weiter_text():
    assert ms.search(_quelle(updates=_UPDATES), "", ms.SCOPE_ALL) == []


# ── Mit echtem Hauptfenster ──────────────────────────────────────────

_META = """
for mod, alt, neu in (("Mod A", "1.0", "1.1"), ("Eve Mod", "2.0", "2.5")):
    (ordner / ".mods" / mod / "meta.ini").write_text(
        "[General]\\nmodid=12\\nversion=%s\\nnewestVersion=%s\\nlastUpdateCheck=1700000000\\n"
        % (alt, neu))
fenster.switch_instance("Spiel")
QApplication.processEvents()
"""


def test_box_geht_ohne_text_auf_und_springt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + _META + """
from PySide6.QtTest import QTest
fenster.resize(1400, 900)
fenster.show()
QApplication.processEvents()
box = fenster._search_popup
fenster._search_set_scope("updates_list")
QApplication.processEvents()
ergebnis["auf"] = not box.isHidden()
ergebnis["zeilen"] = [box.row_text(i) for i in range(box.row_count())]
ergebnis["kopf"] = box.note_text()
ergebnis["knopf"] = box.list_btn.isHidden()
suchen("eve")
ergebnis["gefiltert"] = [box.row_text(i)[0] for i in range(box.row_count())]
suchen("")
ergebnis["wieder_alle"] = box.row_count()
taste(Qt.Key.Key_Escape)
ergebnis["zu"] = box.isHidden()
QTest.mouseClick(fenster._mod_search, Qt.MouseButton.LeftButton)
QApplication.processEvents()
ergebnis["klick_auf"] = not box.isHidden()
taste(Qt.Key.Key_Down)
taste(Qt.Key.Key_Return)
ergebnis["profil"] = fenster._current_profile_path.name
ergebnis["gewaehlt"] = fenster._mod_list_view.get_current_folder_name()
ergebnis["liste"] = fenster._mod_list_view._proxy_model._filter_text
ergebnis["menue"] = [a.text() for a in fenster._search_scope_btn.menu().actions()
                     if a.isVisible()]
""")
    assert ergebnis["auf"] is True
    assert ergebnis["zeilen"] == [
        ["Mod A", "Default · Optik · an · 1.0 → 1.1"],
        ["Eve Mod", "eve · Eve · an · 2.0 → 2.5"],
    ]
    assert ergebnis["kopf"] == "2 Mods mit Update"
    assert ergebnis["knopf"] is True
    assert ergebnis["gefiltert"] == ["Eve Mod"]
    assert ergebnis["wieder_alle"] == 2
    assert ergebnis["zu"] is True
    assert ergebnis["klick_auf"] is True
    assert ergebnis["profil"] == "eve"
    assert ergebnis["gewaehlt"] == "Eve Mod"
    assert ergebnis["liste"] == ""
    # Kleiderschrank aus: dessen Update-Wahl fehlt
    assert "Mit Update: Alle" in ergebnis["menue"]
    assert "Mit Update: Mod-Liste" in ergebnis["menue"]
    assert "Mit Update: Kleiderschrank" not in ergebnis["menue"]


def test_nur_nexus_datum_und_minus_in_dieses_profil(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
(ordner / ".mods" / "Haare" / "meta.ini").write_text(
    "[General]\\nmodid=7\\ninstallDate=2026-01-01T10:00:00+00:00\\n"
    "nexusUpdated=1789992000\\nlastUpdateCheck=1790000001\\n")
fenster.switch_instance("Spiel")
QApplication.processEvents()
box = fenster._search_popup
fenster._search_set_scope("profile")
suchen("-haare")            # rechnet die Namen fürs Minus -- darf nicht abbrechen
ergebnis["liste"] = fenster._mod_list_view._proxy_model._filter_text
suchen("")
fenster._search_set_scope("updates_all")
QApplication.processEvents()
ergebnis["zeilen"] = [box.row_text(i) for i in range(box.row_count())]
suchen("gibtsnicht")
ergebnis["leer"] = box._empty.text()
""")
    assert ergebnis["liste"] == "-haare"
    tag = datetime.fromtimestamp(1789992000).strftime("%Y-%m-%d")    # Ortszeit, wie die Anzeige
    assert ergebnis["zeilen"] == [["Haare", f"Default · Optik · aus · auf Nexus geändert am {tag}"]]
    assert ergebnis["leer"] == "Nichts gefunden"


def test_keine_updates_sagt_es(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
box = fenster._search_popup
fenster._search_set_scope("updates_all")
QApplication.processEvents()
ergebnis["auf"] = not box.isHidden()
ergebnis["zeilen"] = box.row_count()
ergebnis["leer"] = box._empty.text()
""")
    assert ergebnis == {"auf": True, "zeilen": 0,
                        "leer": "Keine Mods mit Update – Stand der letzten Update-Prüfung"}
