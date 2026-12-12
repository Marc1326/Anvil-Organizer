"""Kleiderschrank im echten Fenster: Bereich, Ausblenden, Abgleichen."""

import pytest

_INSTANZ = """
TRENNEN = globals().get("TRENNEN", True)
import json
from pathlib import Path
import anvil.core.wardrobe_scan as _S
_S.find_wolvenkit = lambda: None
from PySide6.QtWidgets import QMessageBox
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / "Cyberpunk2077.exe").write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
inst = im.create_instance(plugin, "Test")
mods = inst / ".mods"
reihe = ["Kleidung_separator", "Kleid A", "Jacke B", "Rock C", "Waffen_separator", "Pistole"]
for n in reihe:
    (mods / n).mkdir()
def koerper(n, tags):
    (mods / n / "meta.ini").write_text(
        f"[General]\\nwardrobeBodies={tags}\\nwardrobeSource=manual\\nwardrobeSig=\\n", encoding="utf-8")
koerper("Kleid A", "ebb,eve")
with open(mods / "Kleid A" / "meta.ini", "a", encoding="utf-8") as f:
    f.write("modid=123\\nversion=1.0\\nnewestVersion=2.0\\nlastUpdateCheck=1700000000\\n")
koerper("Jacke B", "eve")
prof = inst / ".profiles"
(prof / "modlist.txt").write_text("".join(f"+{n}\\n" for n in reihe), encoding="utf-8")
(prof / "Default").mkdir(exist_ok=True)
(prof / "Default" / "active_mods.json").write_text(json.dumps(["Kleid A", "Jacke B", "Rock C", "Pistole"]))
for p in ("ebb", "eve", "Sammlung"):
    (prof / p).mkdir()
    (prof / p / "active_mods.json").write_text("[]")
(prof / "Default" / "wardrobe.json").write_text(json.dumps({"separators": ["Kleidung_separator"]}))
daten = im.load_instance("Test")
daten["separate_profiles"] = TRENNEN
im.save_instance("Test", daten)
im.set_current_instance("Test")
fenster.switch_instance("Test")
fenster._on_profile_changed("Default")
app.processEvents()
pane = fenster._mod_list_view.wardrobe
import time
def warten():
    ende = time.monotonic() + 20
    while getattr(fenster, "_wr_worker", None) is not None and time.monotonic() < ende:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
warten()
def zeilen():
    return [r.folder_name for r in fenster._mod_list_view.source_model()._rows]
def baum():
    aus = {}
    for i in range(pane.tree.topLevelItemCount()):
        kopf = pane.tree.topLevelItem(i)
        aus[kopf.text(0)] = [[kopf.child(j).text(c) for c in (0, 2, 3)] for j in range(kopf.childCount())]
    return aus
def an(p):
    return sorted(n for n in json.loads((prof / p / "active_mods.json").read_text())
                  if not n.endswith("_subseparator"))
"""


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_kleiderschrank_im_fenster(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
sicherungen = []
fenster._wardrobe_backup = lambda: sicherungen.append(1) or ""
log = []
_alt_log = fenster._log_panel.add_log
fenster._log_panel.add_log = lambda art, text: (log.append(text), _alt_log(art, text))
ergebnis["sichtbar"] = not pane.isHidden()
ergebnis["default_zeilen"] = zeilen()
ergebnis["default_baum"] = baum()
# Default ist mit nichts gekoppelt: kein Profil wird angefasst
ergebnis["vorher"] = [an("ebb"), an("eve")]
fenster._profile_bar.set_profiles(fenster._get_profile_list(), active="eve")
fenster._on_profile_changed("eve")
app.processEvents()
warten()
ergebnis["eve"] = an("eve")
ergebnis["ebb_unberuehrt"] = an("ebb")
ergebnis["eve_zeilen"] = zeilen()
ergebnis["eve_baum"] = baum()
ergebnis["eve_status"] = pane.bar._status
pane.show_all.setChecked(True)
app.processEvents()
ergebnis["eve_alle"] = baum()
fenster._on_profile_changed("ebb")
app.processEvents()
ergebnis["ebb"] = an("ebb")
# Körper von Hand: eve trägt jetzt EBB -> Jacke B geht dort aus
fenster._on_profile_changed("eve")
fenster._wardrobe_set_profile_body("eve", "ebb")
app.processEvents()
ergebnis["eve_ebb"] = an("eve")
ergebnis["eve_ebb_baum"] = baum()
ergebnis["sicherungen"] = len(sicherungen)
ergebnis["log"] = [z for z in log if "Kleiderschrank" in z or z.startswith("  ")]
""", design=design)
    assert ergebnis["sichtbar"]
    # In Default bleibt alles in der Liste, „Passt“ nennt die Profile
    assert "Kleid A" in ergebnis["default_zeilen"]
    assert ergebnis["default_baum"] == {"Kleidung (3)": [
        ["Kleid A", "EBB, EVE", "ebb, eve"],
        ["Jacke B", "EVE", "eve"],
        ["Rock C", "?", "–"]]}
    assert ergebnis["vorher"] == [[], []]
    # Profil gewählt: passende Kleidung ist an, das andere Profil bleibt, wie es ist
    assert ergebnis["eve"] == ["Jacke B", "Kleid A"]
    assert ergebnis["ebb_unberuehrt"] == []
    assert not {"Kleidung_separator", "Kleid A", "Jacke B"} & set(ergebnis["eve_zeilen"])
    assert ergebnis["eve_baum"] == {"Kleidung (2)": [
        ["Kleid A", "EBB, EVE", "✓ passt"], ["Jacke B", "EVE", "✓ passt"]]}
    assert ergebnis["eve_status"] == "Körper: EVE"
    assert ergebnis["eve_alle"]["Kleidung (3)"][2] == ["Rock C", "?", "? unbekannt"]
    assert ergebnis["ebb"] == ["Kleid A"]
    assert ergebnis["eve_ebb"] == ["Kleid A"]
    assert ergebnis["eve_ebb_baum"] == {"Kleidung (3)": [
        ["Kleid A", "EBB, EVE", "✓ passt"], ["Jacke B", "EVE", "✗ passt nicht"],
        ["Rock C", "?", "? unbekannt"]]}
    # Eine Sicherung je Sitzung, jede Änderung im Log
    assert ergebnis["sicherungen"] == 1
    assert ergebnis["log"] == [
        "Kleiderschrank eve (EVE): 2 Kleidungs-Mods an, 0 aus", "  an: Jacke B, Kleid A",
        "Kleiderschrank ebb (EBB): 1 Kleidungs-Mods an, 0 aus", "  an: Kleid A",
        "Kleiderschrank eve (EBB): 0 Kleidungs-Mods an, 1 aus", "  aus: Jacke B"]


def test_spiel_laeuft_und_sicherung_fehlt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
log = []
fenster._log_panel.add_log = lambda art, text: log.append((art, text))
fenster._game_running = True
fenster._on_profile_changed("eve")
fenster._on_profile_changed("ebb")
app.processEvents()
ergebnis["spiel"] = [an("eve"), an("ebb"), [t for a, t in log if a == "warning"]]
fenster._game_running = False
log.clear()
fenster._wardrobe_backup = lambda: "Platte voll"
fenster._on_profile_changed("eve")
app.processEvents()
ergebnis["ohne_sicherung"] = [an("eve"), [t for a, t in log if a == "warning"]]
""")
    assert ergebnis["spiel"] == [[], [], [
        "Kleiderschrank: Das Spiel läuft – die Kleidung wird angepasst, wenn das Spiel "
        "beendet ist und die Liste neu aufgebaut wird (z. B. Profilwechsel)."]]
    assert ergebnis["ohne_sicherung"] == [[], [
        "Kleiderschrank: Sicherung fehlgeschlagen, nichts geändert (Platte voll)"]]


def test_trenner_markieren(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
eintraege = {e.name: e for e in fenster._current_mod_entries}
ergebnis["kann"] = [fenster._wardrobe_can_mark(eintraege["Waffen_separator"]),
                    fenster._wardrobe_can_mark(eintraege["Pistole"])]
fenster._wardrobe_mark("Waffen_separator", True)
ergebnis["markiert"] = json.loads((prof / "Default" / "wardrobe.json").read_text())["separators"]
fenster._wardrobe_mark("Kleidung_separator", False)
fenster._wardrobe_mark("Waffen_separator", False)
app.processEvents()
ergebnis["weg"] = pane.isHidden()
fenster._on_profile_changed("ebb")
app.processEvents()
ergebnis["kann_ebb"] = fenster._wardrobe_can_mark(eintraege["Waffen_separator"])
ergebnis["ebb"] = an("ebb")
""")
    assert ergebnis["kann"] == [True, False]
    assert ergebnis["markiert"] == ["Kleidung_separator", "Waffen_separator"]
    assert ergebnis["weg"] is True
    # Markiert wird nur in Default; ohne Kleidungs-Trenner passiert nichts
    assert ergebnis["kann_ebb"] is False
    assert ergebnis["ebb"] == []


def test_default_gekoppelt_passt_das_gekoppelte_profil_an(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
fenster._wardrobe_backup = lambda: ""
log = []
fenster._log_panel.add_log = lambda art, text: log.append(text)
fenster._on_coupling_requested("eve")
app.processEvents()
fenster._on_profile_changed("Default")
app.processEvents()
ergebnis["gekoppelt"] = fenster._coupled_profile()
ergebnis["eve"] = an("eve")
ergebnis["ebb"] = an("ebb")
ergebnis["log"] = [z for z in log if z.startswith("Kleiderschrank")]
""")
    assert ergebnis["log"] == ["Kleiderschrank eve (EVE): 2 Kleidungs-Mods an, 0 aus"]
    assert ergebnis["gekoppelt"] == "eve"
    assert ergebnis["eve"] == ["Jacke B", "Kleid A"]
    assert ergebnis["ebb"] == []


def test_update_wie_in_der_mod_liste(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from PySide6.QtWidgets import QMenu
geholt = []
fenster._update_get_entry = lambda e: geholt.append(e.name)
fenster._wardrobe_backup = lambda: ""
kopf = pane.tree.topLevelItem(0)
kleid = next(kopf.child(i) for i in range(kopf.childCount()) if kopf.child(i).text(0) == "Kleid A")
jacke = next(kopf.child(i) for i in range(kopf.childCount()) if kopf.child(i).text(0) == "Jacke B")
ergebnis["spalten"] = [pane.tree.headerItem().text(c) for c in range(4)]
ergebnis["version"] = [kleid.text(1), not kleid.icon(1).isNull(), "2.0" in kleid.toolTip(1)]
ergebnis["jacke_ohne"] = jacke.icon(1).isNull()
pane._on_item_clicked(jacke, 1)
pane._on_item_clicked(kleid, 0)
pane._on_item_clicked(kleid, 1)
ergebnis["geholt"] = list(geholt)
menu = QMenu()
fenster._wardrobe_update_menu(menu, "Kleid A")
ergebnis["menue"] = [a.text() for a in menu.actions() if a.text()]
""")
    assert ergebnis["spalten"] == ["Name", "Version", "Körper", "Passt"]
    assert ergebnis["version"] == ["1.0", True, True]
    assert ergebnis["jacke_ohne"] is True
    # Nur der Klick auf das Symbol holt das Update
    assert ergebnis["geholt"] == ["Kleid A"]
    assert ergebnis["menue"][0] == "Update holen"
    assert any("2.0" in t for t in ergebnis["menue"])


def test_bereich_zeigt_die_liste(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
fenster.resize(1400, 1000)
fenster.show()
pane.bar.expand()
app.processEvents()
warten()
ergebnis["im_layout"] = pane.layout().indexOf(pane.content) >= 0
ergebnis["unter_leiste"] = pane.content.y() >= pane.bar.height()
ergebnis["liste_hoch"] = pane.tree.isVisible() and pane.tree.height() > 40
""")
    assert ergebnis == {"im_layout": True, "unter_leiste": True, "liste_hoch": True}


def test_ohne_trennung_kein_kleiderschrank(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("TRENNEN = False\n" + _INSTANZ + """
eintraege = {e.name: e for e in fenster._current_mod_entries}
fenster._wardrobe_backup = lambda: ""
fenster._on_profile_changed("eve")
app.processEvents()
ergebnis["sichtbar"] = not pane.isHidden()
ergebnis["eve"] = an("eve")
ergebnis["zeilen"] = "Kleid A" in zeilen()
ergebnis["markieren"] = fenster._wardrobe_can_mark(eintraege["Waffen_separator"])
""")
    assert ergebnis == {"sichtbar": False, "eve": [], "zeilen": True, "markieren": False}


def test_mod_eines_anderen_profils_bleibt_dort(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from anvil.core import mod_owners
fenster._wardrobe_backup = lambda: ""
mod_owners.save_owners(prof, {"Jacke B": "eve"}, known=set(reihe))
(prof / "eve" / "active_mods.json").write_text(json.dumps(["Jacke B"]))
fenster._wardrobe_set_profile_body("eve", "ebb")
fenster._on_profile_changed("eve")
app.processEvents()
ergebnis["zeilen"] = "Jacke B" in zeilen()
ergebnis["liste"] = [n for n in zeilen() if n in ("Kleidung_separator", "Jacke B", "Waffen_separator")]
ergebnis["an"] = an("eve")
ergebnis["baum"] = [z[0] for g in baum().values() for z in g]
""")
    # Gehört eve: bleibt in der Liste und an, der Kleiderschrank fasst sie nicht an
    assert ergebnis["zeilen"] is True
    # Ihr Trenner bleibt über ihr stehen
    assert ergebnis["liste"] == ["Kleidung_separator", "Jacke B", "Waffen_separator"]
    assert ergebnis["an"] == ["Jacke B", "Kleid A"]
    assert ergebnis["baum"] == ["Kleid A"]


def test_eigene_sicherung_raeumt_nichts_weg(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
import zipfile
sich = inst / ".backups"
sich.mkdir(exist_ok=True)
for i in range(12):
    (sich / f"backup_2026_01_{i + 1:02d}_00_00_00.zip").write_bytes(b"")
fenster._on_profile_changed("eve")
app.processEvents()
zips = sorted(sich.glob("backup_*.zip"))
ergebnis["anzahl"] = len(zips)
with zipfile.ZipFile(zips[-1]) as zf:
    ergebnis["kleiderschrank"] = "profiles/Default/wardrobe.json" in zf.namelist()
ergebnis["eve"] = an("eve")
""")
    # Die automatische Sicherung kommt dazu, alte bleiben
    assert ergebnis == {"anzahl": 13, "kleiderschrank": True, "eve": ["Jacke B", "Kleid A"]}


@pytest.mark.parametrize("design", ["", "Anvil Cyberpunk"])
def test_offen_gespeichert_zeigt_beim_start_die_liste(hauptfenster_prozess, design):
    # Leiste war beim letzten Mal offen: beim ersten Zeigen muss die Liste sichtbar sein
    ergebnis = hauptfenster_prozess(_INSTANZ.replace("fenster.switch_instance", "fenster.show()\nfenster.switch_instance") + """
for _ in range(5):
    app.processEvents()
ergebnis["offen"] = not pane.bar.collapsed
ergebnis["liste"] = not pane.content.isHidden()
ergebnis["hoch"] = fenster._mod_list_view._splitter.sizes()[-1] > fenster._mod_list_view._min_visible(pane)
""", design=design, vorher="""
from PySide6.QtCore import QSettings
QSettings().setValue("wardrobe/collapsed", False)
""")
    assert ergebnis == {"offen": True, "liste": True, "hoch": True}


def test_neu_pruefen_sucht_wolvenkit_neu(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
warten()
gesucht = []
_S.find_wolvenkit = lambda: gesucht.append(1)
fenster._wardrobe_scan()
fenster._wardrobe_scan(force=True)
warten()
ergebnis["gesucht"] = len(gesucht)
""")
    # Normal gemerkt, „Neu prüfen“ sucht noch einmal
    assert ergebnis["gesucht"] == 1
