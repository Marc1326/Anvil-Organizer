"""Rechtsklick auf Trenner: nur dessen Mods schalten. „Aktiviere alle“ fragt vorher."""

from __future__ import annotations

_AUFBAU = """
    from pathlib import Path
    from anvil.core.mod_list_io import (
        write_global_modlist, write_active_mods, read_active_mods)
    inst = Path.home() / "inst"
    profiles = inst / ".profiles"
    (profiles / "Default").mkdir(parents=True)
    order = ["A_separator", "a1", "Sub_subseparator", "a2", "a3",
             "B_separator", "b1", "b2"]
    for n in order:
        (inst / ".mods" / n).mkdir(parents=True)
    write_global_modlist(profiles, order)
    (profiles / "profiles_order.json").write_text('["Default"]')
    write_active_mods(profiles / "Default", set())
    fenster._current_instance_path = inst
    fenster._current_profile_path = profiles / "Default"
    fenster._reload_mod_list()
    model = fenster._mod_list_view.source_model()
    def zeile(name):
        return next(i for i, r in enumerate(model._rows) if r.folder_name == name)
    def an():
        return sorted(read_active_mods(profiles / "Default"))
"""


def test_trenner_schaltet_nur_seine_mods(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
    fenster._ctx_enable_separators([zeile("A_separator")], True)
    ergebnis["trenner_an"] = an()
    fenster._ctx_enable_separators([zeile("Sub_subseparator")], False)
    ergebnis["unter_aus"] = an()
    fenster._ctx_enable_separators([zeile("B_separator"), zeile("A_separator")], True)
    ergebnis["beide_an"] = an()
    fenster._ctx_enable_separators([zeile("a1")], False)
    ergebnis["mod_zeile_nichts"] = an()
    ergebnis["status"] = fenster.statusBar().currentMessage()
    """)
    assert ergebnis["trenner_an"] == ["a1", "a2", "a3"]
    assert ergebnis["unter_aus"] == ["a1"]
    assert ergebnis["beide_an"] == ["a1", "a2", "a3", "b1", "b2"]
    assert ergebnis["mod_zeile_nichts"] == ["a1", "a2", "a3", "b1", "b2"]
    # Nur was sich wirklich aendert: a2, a3, b1, b2
    assert ergebnis["status"].startswith("4")


def test_aktiviere_alle_fragt_vorher(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
    from PySide6.QtWidgets import QMessageBox
    fragen = []
    def frage(antwort):
        def f(parent, titel, text, *a, **k):
            fragen.append(text)
            return antwort
        return f
    QMessageBox.question = frage(QMessageBox.StandardButton.No)
    fenster._ctx_enable_all(True)
    ergebnis["nein"] = an()
    QMessageBox.question = frage(QMessageBox.StandardButton.Yes)
    fenster._ctx_enable_all(True)
    ergebnis["ja"] = an()
    fenster._ctx_enable_all(False)
    ergebnis["aus"] = an()
    ergebnis["fragen"] = fragen
    """)
    assert ergebnis["nein"] == []
    assert ergebnis["ja"] == ["a1", "a2", "a3", "b1", "b2"]
    assert ergebnis["aus"] == []
    # Zwei Fragen (Nein, Ja) mit der Zahl der Mods ohne Trenner; Ausschalten fragt nicht
    assert len(ergebnis["fragen"]) == 2
    assert all("5" in t for t in ergebnis["fragen"])


def test_menue_zeigt_eintraege_nur_bei_trennern(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
    from PySide6.QtWidgets import QMenu
    from anvil.core.translator import tr
    import anvil._mainwindow.mod_context_menu as kmenu
    gezeigt = {}
    class Menue(QMenu):
        def exec(self, *a, **k):
            texte = [x.text() for x in self.actions()]
            gezeigt[aktuell] = (tr("context.enable_in_separator") in texte,
                                tr("context.disable_in_separator") in texte)
            return None
    kmenu.QMenu = Menue
    for aktuell in ("A_separator", "Sub_subseparator", "a1"):
        fenster._mod_list_view.get_selected_source_rows = lambda z=zeile(aktuell): [z]
        fenster._on_mod_context_menu(None)
    ergebnis["gezeigt"] = gezeigt
    """)
    assert ergebnis["gezeigt"] == {
        "A_separator": [True, True],
        "Sub_subseparator": [True, True],
        "a1": [False, False],
    }


def test_geteilte_mod_bleibt_und_zaehlt_nicht(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
    fenster._shared_forced = {"a2"}
    ergebnis["geschaltet"] = fenster._ctx_enable_selected(
        [zeile("a1"), zeile("a2")], True)
    fenster._ctx_enable_separators([zeile("A_separator")], True)
    ergebnis["an"] = an()
    ergebnis["status"] = fenster.statusBar().currentMessage()
    """)
    assert ergebnis["geschaltet"] == ["a1"]
    # Geteiltes ist immer an (Schalter nur in Default) -- es zaehlt nur nicht mit
    assert ergebnis["an"] == ["a1", "a2", "a3"]
    # a1 war schon an, a2 ist geteilt: nur a3 wird geschaltet
    assert ergebnis["status"].startswith("1")


def test_nach_ziehen_zaehlt_was_unter_dem_trenner_steht(hauptfenster_prozess):
    # child_count wird nach Drag & Drop erst beim Neuladen nachgezogen
    ergebnis = hauptfenster_prozess(_AUFBAU + """
    model._rows[zeile("A_separator")].child_count = 1
    fenster._ctx_enable_separators([zeile("A_separator")], True)
    ergebnis["an"] = an()
    """)
    assert ergebnis["an"] == ["a1", "a2", "a3"]


def test_leerer_trenner_meldet_null(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
    fenster._shared_forced = {"b1", "b2"}
    fenster._ctx_enable_separators([zeile("B_separator")], True)
    ergebnis["an"] = an()
    ergebnis["status"] = fenster.statusBar().currentMessage()
    """)
    # Nichts geschaltet, also nichts geschrieben
    assert ergebnis["an"] == []
    assert "0" in ergebnis["status"]


def test_alles_schon_an_fragt_nicht(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
    from PySide6.QtWidgets import QMessageBox
    fragen = []
    def frage(*a, **k):
        fragen.append(1)
        return QMessageBox.StandardButton.No
    QMessageBox.question = frage
    fenster._ctx_enable_separators([zeile("A_separator"), zeile("B_separator")], True)
    fenster._ctx_enable_all(True)
    ergebnis["fragen"] = len(fragen)
    ergebnis["an"] = an()
    """)
    assert ergebnis["fragen"] == 0
    assert ergebnis["an"] == ["a1", "a2", "a3", "b1", "b2"]
