"""Suche mit Auswahl: Überall, Kleiderschrank, von Default weitergeleitet, Presets."""

from __future__ import annotations

from anvil.core import mod_search as ms


def _quelle(**mehr) -> ms.Source:
    orders = {
        "Default": ["Optik_separator", "Mod A", "Mod B", "Kleidung_separator", "Rock",
                    "Preset X"],
        "eve": ["Optik_separator", "Mod A", "Mod B", "Eve_separator", "Eve Mod", "Rock",
                "Preset X"],
        "Vanilla": ["Optik_separator", "Mod A", "Mod B", "Rock", "Preset X"],
    }
    werte = dict(
        profiles=["Default", "eve", "Vanilla"], orders=orders,
        active={"Default": {"Mod A"}, "eve": {"Eve Mod", "Preset X"}, "Vanilla": set()},
        labels={"Mod A": "Schöne Augen", "Mod B": "Haare", "Eve Mod": "Eve Körper",
                "Rock": "Lederrock", "Preset X": "Gesicht X"},
        authors={"Mod B": "LxRHyst"},
        owners={"Eve_separator": "eve", "Eve Mod": "eve", "Rock": "eve", "Preset X": "eve"},
        also={"Rock": ["Vanilla"]},
        wardrobe={"Rock": "Hosen & Röcke"},
        presets={"Preset X"},
        shared={"Mod A": ["eve", "Vanilla"], "Optik_separator": ["eve"]},
    )
    werte.update(mehr)
    return ms.Source(**werte)


def _namen(treffer):
    return [(t.label, t.profile) for t in treffer]


def test_ueberall_zeigt_profil_und_fundort():
    treffer = ms.search(_quelle(), "eve körper", ms.SCOPE_ALL)
    assert _namen(treffer) == [("Eve Körper", "eve")]
    assert treffer[0].separator == "Eve_separator" and treffer[0].enabled is True


def test_geteilte_mod_nur_einmal_bei_default():
    treffer = ms.search(_quelle(), "augen", ms.SCOPE_ALL)
    assert _namen(treffer) == [("Schöne Augen", "Default")]
    assert treffer[0].targets == ["eve", "Vanilla"]


def test_ordnername_und_autor_finden_mit():
    assert _namen(ms.search(_quelle(), "mod b", ms.SCOPE_ALL)) == [("Haare", "Default")]
    assert _namen(ms.search(_quelle(), "lxrhyst", ms.SCOPE_ALL)) == [("Haare", "Default")]


def test_trenner_kommt_mit_seinen_mods():
    treffer = ms.search(_quelle(), "optik", ms.SCOPE_ALL)
    assert [(t.kind, t.label, t.profile) for t in treffer] == [
        (ms.KIND_SEPARATOR, "Optik", "Default")]
    assert [k.label for k in treffer[0].children] == ["Schöne Augen", "Haare"]


def test_kleidung_und_presets_nicht_in_den_profilen():
    treffer = ms.search(_quelle(), "rock", ms.SCOPE_ALL)
    assert [(t.label, t.profile, t.group) for t in treffer] == [
        ("Lederrock", "", "Hosen & Röcke")]
    assert ms.search(_quelle(), "gesicht", ms.SCOPE_ALL) == []


def test_kleiderschrank_fach_mit_kleidern_und_zielen():
    treffer = ms.search(_quelle(), "hosen", ms.SCOPE_WARDROBE_PLACE)
    assert [(t.kind, t.label) for t in treffer] == [(ms.KIND_GROUP, "Hosen & Röcke")]
    assert [(k.label, k.targets) for k in treffer[0].children] == [
        ("Lederrock", ["eve", "Vanilla"])]
    assert ms.forwarding_rows(treffer[0]) == [("Lederrock", ["eve", "Vanilla"])]


def test_von_default_weitergeleitet():
    treffer = ms.search(_quelle(), "a", ms.SCOPE_SHARED)
    assert [(t.label, t.targets) for t in treffer] == [("Schöne Augen", ["eve", "Vanilla"])]
    trenner = ms.search(_quelle(), "optik", ms.SCOPE_SHARED)
    assert [(t.kind, t.targets) for t in trenner] == [(ms.KIND_SEPARATOR, ["eve"])]
    assert ms.forwarding_rows(trenner[0]) == [("Schöne Augen", ["eve", "Vanilla"])]


def test_presets_nur_bei_presets():
    treffer = ms.search(_quelle(), "gesicht", ms.SCOPE_PRESETS)
    assert [(t.kind, t.label, t.profile, t.enabled) for t in treffer] == [
        (ms.KIND_PRESET, "Gesicht X", "eve", True)]
    assert ms.search(_quelle(), "augen", ms.SCOPE_PRESETS) == []


def test_ohne_text_und_bei_dieses_profil_nichts():
    assert ms.search(_quelle(), "  ", ms.SCOPE_ALL) == []
    assert ms.search(_quelle(), "augen", ms.SCOPE_PROFILE) == []


def test_frameworks_werden_nicht_gesucht():
    assert ms.search(_quelle(skip={"Mod B"}), "haare", ms.SCOPE_ALL) == []


def test_versteckter_kleiderschrank_trenner_kein_treffer():
    src = _quelle(skip={"Kleidung_separator"})
    assert ms.search(src, "kleidung", ms.SCOPE_ALL) == []


def test_unter_trenner_kommt_mit_seinen_mods():
    orders = {"Default": ["Optik_separator", "Gesicht_subseparator", "Mod A",
                          "Haar_subseparator", "Mod B"]}
    src = _quelle(profiles=["Default"], orders=orders, shared={})
    treffer = ms.search(src, "gesicht", ms.SCOPE_ALL)
    assert [(t.kind, t.label, t.separator) for t in treffer] == [
        (ms.KIND_SEPARATOR, "Gesicht", "Optik_separator")]
    assert [k.label for k in treffer[0].children] == ["Schöne Augen"]
    # Passt der Haupt-Trenner, kommen die Unter-Trenner nicht extra
    assert [t.label for t in ms.search(src, "o", ms.SCOPE_ALL)
            if t.kind == ms.KIND_SEPARATOR] == ["Optik"]


# ── Mit echtem Hauptfenster ──────────────────────────────────────────

_FENSTER = """
from pathlib import Path
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

fenster.plugin_loader.get_game = lambda kurz: None
basis = fenster.instance_manager.instances_path()
ordner = basis / "Spiel"
for mod in ("Optik_separator", "Mod A", "Haare", "Eve_separator", "Eve Mod"):
    (ordner / ".mods" / mod).mkdir(parents=True)
(ordner / ".mods" / "Haare" / "meta.ini").write_text("[General]\\nauthor=LxRHyst\\n")
(ordner / ".downloads").mkdir()
(ordner / ".overwrite").mkdir()
reihe = "+Optik_separator\\n+Mod A\\n+Haare\\n+Eve_separator\\n+Eve Mod\\n"
for profil in ("Default", "eve"):
    (ordner / ".profiles" / profil).mkdir(parents=True)
    (ordner / ".profiles" / profil / "modlist.txt").write_text(reihe)
(ordner / ".profiles" / "modlist.txt").write_text(reihe)
import json
(ordner / ".profiles" / "Default" / "mod_owners.json").write_text(json.dumps(
    {"owners": {"Eve_separator": "eve", "Eve Mod": "eve"},
     "known": ["Optik_separator", "Mod A", "Haare", "Eve_separator", "Eve Mod"]}))
(ordner / ".profiles" / "Default" / "shared_mods.json").write_text(json.dumps(
    {"mods": {"Mod A": ["eve"]}, "separators": {}, "applied": {}}))
(ordner / ".profiles" / "Default" / "active_mods.json").write_text(json.dumps(["Mod A"]))
(ordner / ".profiles" / "eve" / "active_mods.json").write_text(json.dumps(["Eve Mod", "Mod A"]))
ini = QSettings(str(ordner / ".anvil.ini"), QSettings.Format.IniFormat)
ini.beginGroup("General")
ini.setValue("game_name", "Spiel")
ini.setValue("game_short_name", "probe")
ini.setValue("selected_profile", "Default")
ini.setValue("separate_profiles", TRENNEN)
ini.endGroup()
ini.sync()
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
QApplication.processEvents()

from PySide6.QtTest import QTest

def suchen(text):
    fenster._mod_search.setText(text)
    QTest.qWait(250)
    QApplication.processEvents()

def taste(key):
    QApplication.sendEvent(fenster._mod_search,
                           QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier))
    QApplication.processEvents()
"""


def test_ueberall_springt_ins_profil(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
ergebnis["knopf"] = not fenster._search_scope_btn.isHidden()
fenster._search_set_scope("all")
suchen("eve")
box = fenster._search_popup
ergebnis["box"] = not box.isHidden()
ergebnis["zeilen"] = [box.row_text(i)[0] for i in range(box.row_count())]
ergebnis["liste_gefiltert"] = fenster._mod_list_view._proxy_model._filter_text
taste(Qt.Key.Key_Down)
taste(Qt.Key.Key_Return)
ergebnis["profil"] = fenster._current_profile_path.name
ergebnis["gewaehlt"] = fenster._mod_list_view.get_current_folder_name()
ergebnis["box_zu"] = box.isHidden()
suchen("lxrhyst")
ergebnis["autor"] = [box.row_text(i)[0] for i in range(box.row_count())]
taste(Qt.Key.Key_Escape)
ergebnis["esc"] = box.isHidden()
suchen("nichtda")
ergebnis["leer"] = box.row_count()
""")
    assert ergebnis["knopf"] is True
    assert ergebnis["box"] is True
    assert ergebnis["zeilen"] == ["Eve", "Eve Mod"]
    assert ergebnis["liste_gefiltert"] == ""
    assert ergebnis["profil"] == "eve"
    assert ergebnis["gewaehlt"] == "Eve Mod"
    assert ergebnis["box_zu"] is True
    assert ergebnis["autor"] == ["Haare"]
    assert ergebnis["esc"] is True
    assert ergebnis["leer"] == 0


def test_weitergeleitet_oeffnet_tabelle(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
from anvil.dialogs.forwarding_dialog import ForwardingDialog
fenster._search_set_scope("shared")
suchen("mod a")
taste(Qt.Key.Key_Return)
dlg = fenster.findChild(ForwardingDialog)
ergebnis["tabelle"] = [(dlg.table.item(r, 0).text(), dlg.table.item(r, 1).text())
                       for r in range(dlg.table.rowCount())]
ergebnis["profil"] = fenster._current_profile_path.name
""")
    assert ergebnis == {"tabelle": [["Mod A", "eve"]], "profil": "Default"}


def test_ohne_getrennte_profile_wie_bisher(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'false'") + """
fenster._search_scope = "all"
ergebnis["knopf"] = fenster._search_scope_btn.isHidden()
suchen("haare")
ergebnis["box"] = not fenster._search_popup.isHidden()
ergebnis["filter"] = fenster._mod_list_view._proxy_model._filter_text
""")
    assert ergebnis == {"knopf": True, "box": False, "filter": "haare"}


def test_strg_k_und_gemerkte_wahl(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
fenster._search_set_scope("profile")
fenster._search_focus(everywhere=True)
ergebnis["wahl"] = fenster._search_scope_now()
ergebnis["gespeichert"] = fenster._settings().value("ModList/search_scope")
ergebnis["kuerzel"] = sorted(k.key().toString() for k in fenster._search_shortcuts)
""")
    assert ergebnis == {"wahl": "all", "gespeichert": "all",
                        "kuerzel": ["Ctrl+K", "Ctrl+Shift+K"]}


def test_dieses_profil_findet_auch_den_ordnernamen():
    from types import SimpleNamespace
    from anvil.widgets._mod_list.proxy import ModListProxyModel
    proxy = ModListProxyModel()
    eintrag = SimpleNamespace(name="HystxMel - Secretary Dress XL", display_name="Secretary Dress",
                              author="", primary_category=0)
    proxy._mod_entries = [eintrag]
    proxy._filter_text = "hystxmel"
    proxy._filter_prop_ids = proxy._filter_cat_ids = proxy._filter_nexus_cat_ids = []
    assert proxy._entry_matches_filter(0)


def test_sprung_klappt_trenner_auf_und_liest_frisch(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
tree = fenster._mod_list_view._tree
tree._collapsed_separators.add("Optik_separator")
tree._apply_separator_filter()
fenster._search_set_scope("all")
suchen("haare")
box = fenster._search_popup
ergebnis["vorher"] = box.row_text(0)[1]
# Mod im Profil einschalten -- die Box muss das ohne Neuladen zeigen
(ordner / ".profiles" / "Default" / "active_mods.json").write_text(json.dumps(["Mod A", "Haare"]))
suchen("haar")
ergebnis["nachher"] = box.row_text(0)[1]
taste(Qt.Key.Key_Return)
ergebnis["zu"] = "Optik_separator" in tree._collapsed_separators
ergebnis["gewaehlt"] = fenster._mod_list_view.get_current_folder_name()
""")
    assert ergebnis["vorher"].endswith("aus")
    assert ergebnis["nachher"].endswith("an")
    assert ergebnis["zu"] is False
    assert ergebnis["gewaehlt"] == "Haare"


def test_kleiderschrank_treffer_im_unterfach(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
from anvil.core import mod_search as ms
from anvil.widgets._mod_list.wardrobe import FOLDER_ROLE, GROUP_ROLE
pane = fenster._mod_list_view.wardrobe
hut = {"folder": "Hut", "name": "Hut", "bodies": "", "fit": None, "fit_text": "", "check": None}
pane.show_data([("Kopf & Gesicht", [], [("Kopfbedeckung", [hut], [])])])
pane.tree.topLevelItem(0).setExpanded(False)
fenster._search_show_wardrobe(ms.Hit(folder="Hut", label="Hut", group="Kopfbedeckung"))
ergebnis["kleid"] = pane.tree.currentItem().data(0, FOLDER_ROLE)
fenster._search_show_wardrobe(ms.Hit(folder="Kopfbedeckung", label="Kopfbedeckung",
                                     kind=ms.KIND_GROUP, group="Kopfbedeckung"))
ergebnis["fach"] = pane.tree.currentItem().data(0, GROUP_ROLE)
ergebnis["offen"] = pane.tree.topLevelItem(0).isExpanded()
""")
    assert ergebnis == {"kleid": "Hut", "fach": "Kopfbedeckung", "offen": True}


def test_sprung_zum_trenner_klappt_nichts_fremdes_auf(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
fenster._profile_bar.set_profiles(fenster._get_profile_list(), active="eve")
fenster._profile_bar.profile_changed.emit("eve")
QApplication.processEvents()
tree = fenster._mod_list_view._tree
tree._collapsed_separators.update({"Optik_separator", "Eve_separator"})
tree._apply_separator_filter()
ergebnis["gefunden"] = fenster._mod_list_view.reveal_mod("Eve_separator")
ergebnis["zu"] = sorted(tree._collapsed_separators)
""")
    assert ergebnis == {"gefunden": True, "zu": ["Eve_separator", "Optik_separator"]}


def test_viele_treffer_werden_begrenzt():
    labels = {f"Mod {i}": f"Mod {i}" for i in range(300)}
    src = _quelle(profiles=["Default"], orders={"Default": list(labels)}, labels=labels,
                  shared={}, wardrobe={f"Mod {i}": "Fach" for i in range(250, 300)})
    treffer = ms.search(src, "mod", ms.SCOPE_ALL)
    profil = [t for t in treffer if t.profile]
    schrank = [t for t in treffer if t.group]
    # Nichts wird still abgeschnitten -- gekürzt wird erst in der Box, mit „… N weitere“
    assert len(profil) == 250 and len(schrank) == 50
    assert ms.row_limits(treffer, 150) == {"p": 100, "w": 50}


def test_hauptfach_bringt_kleider_der_unterfaecher():
    src = _quelle(wardrobe={"Rock": "Hosen & Röcke", "Mod B": "Kopfbedeckung"},
                  subgroups={"Kopf & Gesicht": ["Kopfbedeckung", "Schmuck"]})
    treffer = ms.search(src, "gesicht", ms.SCOPE_WARDROBE_PLACE)
    assert [(t.kind, t.label) for t in treffer] == [(ms.KIND_GROUP, "Kopf & Gesicht")]
    assert [(k.label, k.group) for k in treffer[0].children] == [("Haare", "Kopfbedeckung")]
    # „kopf“ passt auf beide Fächer -- das Unterfach kommt nur einmal (im Hauptfach)
    assert [t.label for t in ms.search(src, "kopf", ms.SCOPE_WARDROBE_PLACE)] == [
        "Kopf & Gesicht"]


def test_zeilen_je_bereich():
    trenner = ms.Hit(folder="T", label="T", kind=ms.KIND_SEPARATOR,
                     children=[ms.Hit(folder=str(i), label=str(i)) for i in range(156)])
    fach = ms.Hit(folder="F", label="F", kind=ms.KIND_GROUP, group="F",
                  children=[ms.Hit(folder=f"k{i}", label="k", group="F") for i in range(30)])
    assert ms.row_limits([trenner, fach], 150) == {"p": 119, "w": 31}
    assert ms.row_limits([trenner], 150) == {"p": 150, "w": 0}
    klein = ms.Hit(folder="m", label="m")
    assert ms.row_limits([klein, fach], 150) == {"p": 1, "w": 31}


def test_enter_waehrend_der_wartezeit_nimmt_den_neuen_text(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
fenster._search_set_scope("all")
suchen("haare")
fenster._mod_search.setText("eve mod")     # Wartezeit läuft noch
taste(Qt.Key.Key_Return)
ergebnis["profil"] = fenster._current_profile_path.name
ergebnis["gewaehlt"] = fenster._mod_list_view.get_current_folder_name()
ergebnis["timer"] = fenster._search_timer.isActive()
""")
    assert ergebnis == {"profil": "eve", "gewaehlt": "Eve Mod", "timer": False}


def test_strg_k_loescht_keinen_text(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
feld = fenster._mod_search
feld.setText("hallo welt")
feld.setCursorPosition(2)
ereignis = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_K,
                     Qt.KeyboardModifier.ControlModifier)
QApplication.sendEvent(feld, ereignis)
ergebnis["angenommen"] = ereignis.isAccepted()
ergebnis["text"] = feld.text()
""")
    assert ergebnis == {"angenommen": False, "text": "hallo welt"}


def test_box_waechst_beim_weitertippen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
fenster.resize(1400, 900)
fenster.show()
QApplication.processEvents()
fenster._search_set_scope("all")
box = fenster._search_popup
suchen("eve mod")
ergebnis["eine"] = box.height()
suchen("o")                       # Box bleibt offen, mehr Zeilen
ergebnis["zeilen"] = box.row_count()
ergebnis["mehr"] = box.height()
""")
    assert ergebnis["zeilen"] > 1
    assert ergebnis["mehr"] > ergebnis["eine"] + 40


def test_esc_in_der_wartezeit_und_box_folgt_dem_feld(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
fenster.resize(1400, 900)
fenster.show()
QApplication.processEvents()
fenster._search_set_scope("all")
box = fenster._search_popup
fenster._mod_search.setText("eve")
taste(Qt.Key.Key_Escape)
QTest.qWait(250)
ergebnis["esc"] = box.isHidden()
suchen("o")
fenster.resize(1000, 900)
QTest.qWait(50)
QApplication.processEvents()
rechts = box.geometry().right()
ergebnis["drin"] = rechts <= fenster.width()
""")
    assert ergebnis == {"esc": True, "drin": True}


def test_box_folgt_wenn_die_eltern_wandern_und_knopf_bleibt_schmal(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
from PySide6.QtCore import QPoint
fenster.resize(1400, 900)
fenster.show()
QApplication.processEvents()
fenster._search_set_scope("shared")
feld = fenster._mod_search
suchen("o")
rahmen = fenster._search_box
eltern = rahmen.parentWidget()
eltern.move(eltern.x(), eltern.y() + 60)       # wie eine gezogene Trennlinie
QApplication.processEvents()
# Die Box hängt unter dem ganzen Rahmen (Knopf + Feld), nicht nur unter dem Feld
unten = rahmen.mapTo(fenster, QPoint(0, rahmen.height() + 4)).y()
ergebnis["folgt"] = fenster._search_popup.y() == unten
ergebnis["knopf"] = fenster._search_scope_btn.sizeHint().width() < 230
ergebnis["tip"] = "Von Default weitergeleitet" in fenster._search_scope_btn.toolTip()
""")
    assert ergebnis == {"folgt": True, "knopf": True, "tip": True}


def test_maus_ueber_der_box_und_lange_namen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
from PySide6.QtCore import QPointF
from PySide6.QtGui import QEnterEvent, QMouseEvent
fenster.resize(1400, 900)
fenster.show()
QApplication.processEvents()
fenster._search_set_scope("all")
box = fenster._search_popup
suchen("o")
zeile = box._rows[2]
# Box geht unter dem ruhenden Zeiger auf: nur ein Enter-Ereignis, keine Bewegung
QApplication.sendEvent(zeile, QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
ergebnis["ruhig"] = box.current()
QApplication.sendEvent(zeile, QMouseEvent(QEvent.Type.MouseMove, QPointF(6, 5), QPointF(6, 5),
                       Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
ergebnis["bewegt"] = box.current()
lang = "Ein sehr langer Mod-Name " * 6
box.show_rows([(lang, "Default · Optik · an", False)], fenster._mod_search)
QApplication.processEvents()
z = box._rows[0]
ergebnis["gekuerzt"] = z.name.text() != lang and z.name.text().endswith("…")
ergebnis["fundort"] = z.place.width() > 40
ergebnis["voll"] = box.row_text(0)[0] == lang
""")
    assert ergebnis == {"ruhig": 0, "bewegt": 2, "gekuerzt": True, "fundort": True,
                        "voll": True}


def test_schmales_fenster_suchfeld_bleibt_breit(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
fenster._search_available = lambda: dict.fromkeys(
    ("all", "profile", "shared", "wardrobe_place", "wardrobe_targets", "presets"), True)
fenster._search_reset()
fenster.resize(1600, 900)
fenster.show()
QTest.qWait(50)
fenster._search_set_scope("wardrobe_targets")
QTest.qWait(50)
ergebnis["breit_voll"] = "…" not in fenster._search_scope_btn.text()
fenster.resize(1000, 900)
QTest.qWait(50)
QApplication.processEvents()
ergebnis["feld"] = fenster._mod_search.width() >= 145
ergebnis["gekuerzt"] = "Wohin geht sie?" not in fenster._search_scope_btn.text()
""", design="Anvil Cyberpunk")
    assert ergebnis == {"breit_voll": True, "feld": True, "gekuerzt": True}


def test_knopf_und_feld_kommen_zur_ruhe(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
fenster._search_available = lambda: dict.fromkeys(
    ("all", "profile", "shared", "wardrobe_place", "wardrobe_targets", "presets"), True)
fenster._search_reset()
fenster.resize(1500, 900)
fenster.show()
QTest.qWait(50)
fenster._search_set_scope("shared")
aufrufe = {"n": 0}
alt = fenster._search_scope_label
def zaehlen():
    aufrufe["n"] += 1
    alt()
fenster._search_scope_label = zaehlen
ruhig = []
for breite in (1200, 1150, 1130):
    fenster.resize(breite, 900)
    QTest.qWait(80)
    aufrufe["n"] = 0
    QTest.qWait(200)
    ruhig.append(aufrufe["n"])
ergebnis["ruhig"] = ruhig
fenster.resize(1500, 900)
QTest.qWait(80)
ergebnis["voll"] = fenster._search_scope_btn.text()
""", design="Anvil Cyberpunk")
    assert ergebnis == {"ruhig": [0, 0, 0], "voll": "⌕  Von Default weitergeleitet  ▾"}


def test_auswahl_sitzt_im_suchfeld(hauptfenster_prozess):
    """Knopf, Strich und Feld stecken in einem Rahmen; der Rahmen zeigt den Fokus."""
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
fenster.resize(1400, 900)
fenster.show()
QApplication.processEvents()
rahmen = fenster._search_box
feld = fenster._mod_search
ergebnis["drin"] = [fenster._search_scope_btn.parentWidget() is rahmen,
                    fenster._search_divider.parentWidget() is rahmen,
                    feld.parentWidget() is rahmen]
ergebnis["strich"] = not fenster._search_divider.isHidden()
fenster.activateWindow()
feld.setFocus()
QApplication.processEvents()
ergebnis["fokus_an"] = rahmen.property("fieldFocus")
fenster._search_scope_btn.setFocus()        # Tab auf den Knopf: Rahmen bleibt markiert
QApplication.processEvents()
ergebnis["fokus_knopf"] = rahmen.property("fieldFocus")
fenster._mod_list_view._tree.setFocus()
QApplication.processEvents()
ergebnis["fokus_aus"] = rahmen.property("fieldFocus")
fenster._search_set_scope("all")
suchen("o")
ergebnis["box_links"] = fenster._search_popup.x() == rahmen.mapTo(fenster, rahmen.rect().topLeft()).x()
""")
    assert ergebnis == {"drin": [True, True, True], "strich": True, "fokus_an": True,
                        "fokus_knopf": True, "fokus_aus": False, "box_links": True}


def test_knopftext_bleibt_bei_jeder_breite_gleich(hauptfenster_prozess):
    """Zweimal rechnen gibt denselben Text -- sonst wechselt er bei jedem Aufruf."""
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
from PySide6.QtTest import QTest
fenster.resize(1700, 900)
fenster.show()
QTest.qWait(50)
fenster._search_set_scope("shared")
name = "Von Default weitergeleitet"
wechsel = []
for breite in range(1700, 990, -10):
    fenster.resize(breite, 900)
    QTest.qWait(20)
    QApplication.processEvents()
    erst = fenster._search_scope_btn.text()
    fenster._search_scope_label()
    QApplication.processEvents()
    if fenster._search_scope_btn.text() != erst:
        wechsel.append(breite)
ergebnis["wechsel"] = wechsel
ergebnis["name"] = fenster._search_scope_btn.accessibleName().endswith(name)
""", design="Anvil Cyberpunk")      # dessen Schrift rundet je nach Text anders
    assert ergebnis == {"wechsel": [], "name": True}


def test_ohne_getrennte_profile_kein_strich(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'false'") + """
ergebnis["knopf"] = fenster._search_scope_btn.isHidden()
ergebnis["strich"] = fenster._search_divider.isHidden()
""")
    assert ergebnis == {"knopf": True, "strich": True}


def test_klick_ins_feld_zeigt_die_treffer_wieder(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER.replace("TRENNEN", "'true'") + """
from PySide6.QtTest import QTest
fenster.resize(1400, 900)
fenster.show()
QApplication.processEvents()
fenster._search_set_scope("all")
box = fenster._search_popup
suchen("eve")
taste(Qt.Key.Key_Escape)
ergebnis["zu"] = box.isHidden()
QTest.mouseClick(fenster._mod_search, Qt.MouseButton.LeftButton)
QApplication.processEvents()
ergebnis["wieder_auf"] = not box.isHidden()
ergebnis["zeilen"] = [box.row_text(i)[0] for i in range(box.row_count())]
ergebnis["text"] = fenster._mod_search.text()
""")
    assert ergebnis == {"zu": True, "wieder_auf": True,
                        "zeilen": ["Eve", "Eve Mod"], "text": "eve"}
