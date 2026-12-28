"""Kleiderschrank im echten Fenster: hineinlegen, verteilen, ausblenden, schalten."""

import pytest

_INSTANZ = """
TRENNEN = globals().get("TRENNEN", True)
NUTZEN = globals().get("NUTZEN", True)
import json
from pathlib import Path
import anvil.core.wardrobe_scan as _S
_S.find_wolvenkit = lambda: None
from PySide6.QtWidgets import QMessageBox
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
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
(mods / "Kleidung_separator" / "meta.ini").write_text("[General]\\n", encoding="utf-8")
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
(prof / "Default" / "active_mods.json").write_text(
    json.dumps(["Kleidung_separator", "Kleid A", "Jacke B", "Rock C", "Waffen_separator", "Pistole"]))
for p in ("ebb", "eve", "Sammlung"):
    (prof / p).mkdir()
    (prof / p / "active_mods.json").write_text("[]")
# Wie bei Marc: der Kleidungs-Trenner ist aus Default in ebb geteilt
(prof / "Default" / "shared_mods.json").write_text(json.dumps(
    {"separators": {"Kleidung_separator": ["ebb"], "Waffen_separator": ["ebb", "eve"]}}))
# Körper der Profile von Hand (Körper-Mods bräuchten echte Archive)
(prof / "Default" / "wardrobe.json").write_text(json.dumps(
    {"profile_bodies": {"ebb": "ebb", "eve": "eve"}}))
daten = im.load_instance("Test")
daten["separate_profiles"] = TRENNEN
daten["use_main_profile"] = False
daten["use_wardrobe"] = NUTZEN
im.save_instance("Test", daten)
im.set_current_instance("Test")
fenster.switch_instance("Test")
fenster._on_profile_changed("Default")
app.processEvents()
pane = fenster._mod_list_view.wardrobe
from anvil.widgets._mod_list.wardrobe import FOLDER_ROLE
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
        aus[kopf.text(0)] = [[kopf.child(j).text(c) for c in (1, 3, 4)] for j in range(kopf.childCount())]
    return aus
def item(name):
    for i in range(pane.tree.topLevelItemCount()):
        kopf = pane.tree.topLevelItem(i)
        for j in range(kopf.childCount()):
            if kopf.child(j).data(0, FOLDER_ROLE) == name:
                return kopf.child(j)
def an(p):
    return sorted(n for n in json.loads((prof / p / "active_mods.json").read_text())
                  if not n.endswith("separator"))
def reihe_von(p):
    return [l[1:].strip() for l in (prof / p / "modlist.txt").read_text(encoding="utf-8").splitlines()
            if l[:1] in "+-"]
def wo(name):
    from anvil.core import mod_owners
    o = mod_owners.load_owners(prof)
    return sorted(mod_owners.profiles_of(name, o, mod_owners.load_also(prof, o))) if name in o else ["Default"]
sicherungen = []
fenster._wardrobe_backup = lambda: sicherungen.append(1) or ""
log = []
_alt_log = fenster._log_panel.add_log
fenster._log_panel.add_log = lambda art, text: (log.append(text), _alt_log(art, text))
def hineinlegen():
    fenster._on_profile_changed("Default")
    app.processEvents()
    fenster._wardrobe_put_separator("Kleidung_separator")
    app.processEvents()
    warten()
"""


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_trenner_in_den_kleiderschrank(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
ergebnis["vorher_ebb"] = an("ebb")
ergebnis["leer_hinweis"] = pane.hint.isVisible() or not pane.hint.text() == ""
hineinlegen()
ergebnis["wo"] = {n: wo(n) for n in ("Kleid A", "Jacke B", "Rock C")}
ergebnis["ebb"] = an("ebb")
ergebnis["eve"] = an("eve")
ergebnis["sammlung"] = an("Sammlung")
ergebnis["trenner_weg"] = not (mods / "Kleidung_separator").exists()
sep = json.loads((prof / "Default" / "wardrobe.json").read_text())["separator"]
ergebnis["block_eve"] = reihe_von("eve")[-4:]
ergebnis["sep"] = sep
ergebnis["default_liste"] = [n for n in zeilen() if n in ("Kleid A", "Jacke B", "Rock C", sep)]
ergebnis["sicherungen"] = len(sicherungen)
ergebnis["log"] = [z for z in log if z.startswith("Kleiderschrank")]
ergebnis["baum_default"] = baum()
fenster._on_profile_changed("eve")
app.processEvents()
ergebnis["eve_liste"] = [n for n in zeilen() if n in ("Kleid A", "Jacke B", "Rock C", sep)]
ergebnis["baum_eve"] = baum()
ergebnis["haken"] = [item(n).checkState(0) == Qt.CheckState.Checked for n in ("Kleid A", "Jacke B")]
pane.show_all.setChecked(True)
ergebnis["alle_eve"] = baum()
item("Jacke B").setCheckState(0, Qt.CheckState.Unchecked)
app.processEvents()
ergebnis["eve_nach_haken"] = an("eve")
""", design=design)
    assert ergebnis["vorher_ebb"] == ["Jacke B", "Kleid A", "Pistole", "Rock C"]
    # Mehrere Körper → alle passenden Profile; ein Körper → nur dorthin; unbekannt → bleibt
    assert ergebnis["wo"] == {"Kleid A": ["ebb", "eve"], "Jacke B": ["eve"], "Rock C": ["ebb"]}
    assert ergebnis["ebb"] == ["Kleid A", "Pistole", "Rock C"]
    assert ergebnis["eve"] == ["Jacke B", "Kleid A", "Pistole"]
    assert ergebnis["sammlung"] == []
    assert ergebnis["trenner_weg"] is True
    assert ergebnis["sep"] == "Kleiderschrank_separator"
    assert ergebnis["block_eve"] == ["Kleiderschrank_separator", "Kleid A", "Jacke B", "Rock C"]
    assert ergebnis["default_liste"] == []
    assert ergebnis["sicherungen"] == 1
    assert "Kleiderschrank: 3 Mods in ihre Fächer einsortiert" in ergebnis["log"]
    assert "Kleiderschrank eve (EVE): 2 Kleidungs-Mods dazu, 0 weg" in ergebnis["log"]
    assert "Kleiderschrank ebb (EBB): 0 Kleidungs-Mods dazu, 1 weg" in ergebnis["log"]
    assert ergebnis["baum_default"] == {"Sonstiges (3)": [
        ["Kleid A", "EBB · EVE", "ebb, eve"], ["Jacke B", "EVE", "eve"], ["Rock C", "?", "ebb"]]}
    assert ergebnis["eve_liste"] == []
    assert ergebnis["baum_eve"] == {"Sonstiges (2)": [
        ["Kleid A", "EBB · EVE", "✓ passt"], ["Jacke B", "EVE", "✓ passt"]]}
    assert ergebnis["haken"] == [True, True]
    assert ergebnis["alle_eve"]["Sonstiges (3)"][2] == ["Rock C", "?", "? unbekannt"]
    assert ergebnis["eve_nach_haken"] == ["Kleid A", "Pistole"]


def test_koerper_wechsel_und_von_hand(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
hineinlegen()
fenster._on_profile_changed("eve")
app.processEvents()
# Nicht in diesem Profil
fenster._wardrobe_set_pin(["Kleid A"], "eve", False)
ergebnis["nicht"] = (wo("Kleid A"), an("eve"))
fenster._wardrobe_set_pin(["Kleid A"], "eve", None)
ergebnis["auto"] = wo("Kleid A")
# Trotzdem in diesem Profil (Rock C ist unbekannt, liegt in ebb)
fenster._wardrobe_set_pin(["Rock C"], "eve", True)
ergebnis["trotzdem"] = (wo("Rock C"), "Rock C" in an("eve"))
# Körper von ebb ändert sich auf EVE: Jacke B kommt dazu
fenster._wardrobe_set_profile_body("ebb", "eve")
ergebnis["ebb_eve"] = wo("Jacke B")
# Profil ohne Körper-Mod bekommt nichts
fenster._on_profile_changed("Sammlung")
app.processEvents()
ergebnis["sammlung"] = (an("Sammlung"), pane.bar._status_label.text() if hasattr(pane.bar, "_status_label") else "")
""")
    assert ergebnis["nicht"] == [["ebb"], ["Jacke B", "Pistole"]]
    assert ergebnis["auto"] == ["ebb", "eve"]
    assert ergebnis["trotzdem"] == [["ebb", "eve"], True]
    assert ergebnis["ebb_eve"] == ["ebb", "eve"]
    assert ergebnis["sammlung"][0] == []


def test_einzelne_mod_aus_dem_profil_und_herausnehmen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from anvil.core import mod_owners
(mods / "Hose E").mkdir()
koerper("Hose E", "eve")
fenster._on_profile_changed("ebb")
app.processEvents()
o = mod_owners.load_owners(prof)
o["Hose E"] = "ebb"
mod_owners.save_owners(prof, o, known=(mod_owners.load_known(prof) or set()) | {"Hose E"})
(prof / "ebb" / "active_mods.json").write_text(json.dumps(sorted(set(an("ebb")) | {"Hose E"})))
fenster._reload_mod_list()
app.processEvents()
zeilen_vorher = zeilen()
eintrag = next(e for e in fenster._current_mod_entries if e.name == "Hose E")
ergebnis["kandidat"] = fenster._wardrobe_candidates([eintrag])
fenster._wardrobe_put_in(["Hose E"], "Hosen")
app.processEvents()
ergebnis["wo"] = wo("Hose E")
ergebnis["eve_an"] = "Hose E" in an("eve")
ergebnis["ebb_liste"] = "Hose E" in zeilen()
fenster._wardrobe_take_out(["Hose E"])
app.processEvents()
ergebnis["raus"] = (wo("Hose E"), json.loads((prof / "Default" / "wardrobe.json").read_text())["mods"])
fenster._on_profile_changed("eve")
app.processEvents()
r = reihe_von("eve")
ergebnis["eve_liste"] = "Hose E" in zeilen()
ergebnis["ueber_block"] = r.index("Hose E") < r.index("Kleiderschrank_separator")
""")
    assert ergebnis["kandidat"] == ["Hose E"]
    # Kleidung für einen Körper wandert in das Profil dieses Körpers
    assert ergebnis["wo"] == ["eve"]
    assert ergebnis["eve_an"] is True
    assert ergebnis["ebb_liste"] is False
    # Herausnehmen: bleibt, wo sie liegt, und steht wieder in der Liste
    assert ergebnis["raus"] == [["eve"], {}]
    assert ergebnis["eve_liste"] is True
    assert ergebnis["ueber_block"] is True


def test_spiel_laeuft_und_sicherung_fehlt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
fenster._game_running = True
hineinlegen()
ergebnis["spiel"] = (wo("Kleid A"), (mods / "Kleidung_separator").exists())
fenster._game_running = False
fenster._wardrobe_backup = lambda: "Platte voll"
hineinlegen()
ergebnis["sicherung"] = (wo("Kleid A"), [z for z in log if "Platte voll" in z])
""")
    # Nichts geändert
    assert ergebnis["spiel"] == [["Default"], True]
    assert ergebnis["sicherung"] == [
        ["Default"], ["Kleiderschrank: Sicherung fehlgeschlagen, nichts geändert (Platte voll)"]]


def test_ohne_trennung_kein_kleiderschrank(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("TRENNEN = False\n" + _INSTANZ + """
from PySide6.QtWidgets import QMenu
ergebnis["sichtbar"] = not pane.isHidden()
menu = QMenu()
fenster._wardrobe_list_menu(menu, [0, 1])
ergebnis["menue"] = len(menu.actions())
""")
    assert ergebnis == {"sichtbar": False, "menue": 0}


def test_in_den_einstellungen_aus(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
hineinlegen()
daten = im.load_instance("Test")
daten["use_wardrobe"] = False
im.save_instance("Test", daten)
fenster._on_profile_changed("eve")
app.processEvents()
ergebnis["sichtbar"] = not pane.isHidden()
ergebnis["liste"] = [n for n in zeilen() if n in ("Kleiderschrank_separator", "Kleid A", "Jacke B")]
ergebnis["wo"] = wo("Kleid A")
""")
    # Kleidung bleibt, wo sie liegt, und steht wieder in der Liste (unter ihrem Trenner)
    assert ergebnis == {"sichtbar": False,
                        "liste": ["Kleiderschrank_separator", "Kleid A", "Jacke B"],
                        "wo": ["ebb", "eve"]}


def test_update_wie_in_der_mod_liste(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from PySide6.QtWidgets import QMenu
hineinlegen()
fenster._on_profile_changed("eve")
app.processEvents()
geholt = []
fenster._update_get_entry = lambda e: geholt.append(e.name)
kleid, jacke = item("Kleid A"), item("Jacke B")
ergebnis["spalten"] = [pane.tree.headerItem().text(c) for c in range(5)]
ergebnis["version"] = [kleid.text(2), not kleid.icon(2).isNull(), "2.0" in kleid.toolTip(2)]
ergebnis["jacke_ohne"] = jacke.icon(2).isNull()
pane._on_item_clicked(jacke, 2)
pane._on_item_clicked(kleid, 1)
pane._on_item_clicked(kleid, 2)
ergebnis["geholt"] = list(geholt)
menu = QMenu()
fenster._wardrobe_update_menu(menu, "Kleid A")
ergebnis["menue"] = [a.text() for a in menu.actions() if a.text()]
""")
    assert ergebnis["spalten"] == ["", "Name", "Version", "Markierungen", "Passt"]
    assert ergebnis["version"] == ["1.0", True, True]
    assert ergebnis["jacke_ohne"] is True
    # Nur der Klick auf das Symbol holt das Update
    assert ergebnis["geholt"] == ["Kleid A"]
    assert ergebnis["menue"][0] == "Update holen"
    assert any("2.0" in t for t in ergebnis["menue"])


def test_bereich_zeigt_die_liste(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
hineinlegen()
fenster.resize(1400, 1000)
fenster.show()
pane.bar.expand()
app.processEvents()
ergebnis["im_layout"] = pane.layout().indexOf(pane.content) >= 0
ergebnis["unter_leiste"] = pane.content.y() >= pane.bar.height()
ergebnis["liste_hoch"] = pane.tree.isVisible() and pane.tree.height() > 40
""")
    assert ergebnis == {"im_layout": True, "unter_leiste": True, "liste_hoch": True}


def test_eigene_sicherung_raeumt_nichts_weg(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
import zipfile
from anvil._mainwindow.wardrobe_sync import _WardrobeSyncMixin
fenster._wardrobe_backup = lambda: _WardrobeSyncMixin._wardrobe_backup(fenster)
sich = inst / ".backups"
sich.mkdir(exist_ok=True)
for i in range(12):
    (sich / f"backup_2026_01_{i + 1:02d}_00_00_00.zip").write_bytes(b"")
vorher = len(list(sich.glob("backup_*.zip")))
time.sleep(1.1)   # eigener Zeitstempel (Sicherungen beim Laden der Instanz)
hineinlegen()
zips = sorted(sich.glob("backup_*.zip"))
ergebnis["dazu"] = len(zips) - vorher
ergebnis["alte_da"] = all((sich / f"backup_2026_01_{i + 1:02d}_00_00_00.zip").exists() for i in range(12))
with zipfile.ZipFile(zips[-1]) as zf:
    ergebnis["shared"] = "profiles/Default/shared_mods.json" in zf.namelist()
""")
    # Die Sicherung kommt dazu, alte bleiben
    assert ergebnis == {"dazu": 1, "alte_da": True, "shared": True}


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
hineinlegen()
gesucht = []
_S.find_wolvenkit = lambda: gesucht.append(1)
fenster._wardrobe_scan()
fenster._wardrobe_scan(force=True)
warten()
ergebnis["gesucht"] = len(gesucht)
""")
    # Normal gemerkt, „Neu prüfen“ sucht noch einmal
    assert ergebnis["gesucht"] == 1


def test_schalter_in_den_einstellungen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
from anvil.widgets.settings_dialog import SettingsDialog
im = fenster.instance_manager
im.current_instance = lambda: "CP"
gespeichert = {}
im.save_instance = lambda _n, d: gespeichert.update(d)
im.load_instance = lambda _n: {"game_short_name": "cyberpunk2077", "separate_profiles": "true"}
dlg = SettingsDialog(fenster, fenster.plugin_loader, im)
cb = dlg._cb_wardrobe
ergebnis["da"] = cb.parent() is not None
ergebnis["an"] = cb.isChecked() and cb.isEnabled()
im.load_instance = lambda _n: {"game_short_name": "cyberpunk2077", "separate_profiles": "false"}
ergebnis["ohne_trennung_grau"] = not SettingsDialog(fenster, fenster.plugin_loader, im)._cb_wardrobe.isEnabled()
cb.setChecked(False)
dlg.accept()
ergebnis["gespeichert"] = gespeichert.get("use_wardrobe")
im.load_instance = lambda _n: {"game_short_name": "skyrimse"}
ergebnis["skyrim"] = SettingsDialog(fenster, fenster.plugin_loader, im)._cb_wardrobe.parent() is not None
""")
    assert ergebnis == {"da": True, "an": True, "ohne_trennung_grau": True,
                        "gespeichert": False, "skyrim": False}


@pytest.mark.parametrize("ebb_eve", [False, True])
def test_profil_geloescht_kleidung_findet_ein_neues_zuhause(hauptfenster_prozess, ebb_eve):
    ergebnis = hauptfenster_prozess(f"EBB_EVE = {ebb_eve}\n" + _INSTANZ + """
hineinlegen()
fenster._on_profile_changed("ebb")
app.processEvents()
if EBB_EVE:
    fenster._wardrobe_set_profile_body("ebb", "eve")
fenster._on_profile_deleted("eve")
app.processEvents()
fenster._refresh_shared_view()
app.processEvents()
ergebnis["wo"] = wo("Jacke B")
ergebnis["drin"] = "Jacke B" in json.loads((prof / "Default" / "wardrobe.json").read_text())["mods"]
ergebnis["an_ebb"] = "Jacke B" in an("ebb")
""")
    if ebb_eve:
        # Ein anderes Profil hat jetzt den Körper: dorthin, an
        assert ergebnis == {"wo": ["ebb"], "drin": True, "an_ebb": True}
    else:
        # Passt nirgends: aus dem Kleiderschrank, wieder in Default sichtbar
        assert ergebnis == {"wo": ["Default"], "drin": False, "an_ebb": False}


def test_koerper_kurz_weg_wahl_bleibt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
hineinlegen()
fenster._on_profile_changed("eve")
app.processEvents()
fenster._wardrobe_toggle_mod("Kleid A", False)
fenster._wardrobe_set_profile_body("eve", "")
ergebnis["ohne"] = (wo("Kleid A"), "Kleid A" in an("eve"))
fenster._wardrobe_set_profile_body("eve", "eve")
ergebnis["wieder"] = (wo("Kleid A"), "Kleid A" in an("eve"))
""")
    # Profil ohne Körper behält, was es hat; Marcs „aus“ bleibt
    assert ergebnis == {"ohne": [["ebb", "eve"], False], "wieder": [["ebb", "eve"], False]}


def test_ueberall_aus_bleibt_aus(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
# In Default ausschalten (wie Marc: Schalter in Default gilt für die geteilten Profile)
for e in fenster._current_mod_entries:
    if e.name == "Rock C":
        e.enabled = False
fenster._write_current_modlist()
fenster._after_own_toggle(["Rock C"], False)
fenster._on_profile_changed("ebb")
app.processEvents()
ergebnis["vorher"] = "Rock C" in an("ebb")
fenster._wardrobe_put_in(["Rock C"], "Röcke")
app.processEvents()
ergebnis["wo"] = wo("Rock C")
ergebnis["an"] = "Rock C" in an("ebb")
""")
    assert ergebnis == {"vorher": False, "wo": ["ebb"], "an": False}


def test_koerper_mod_schalten_baut_neu_auf(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from anvil.core.crash.order_rules import BODY_MESH
hineinlegen()
fenster._on_profile_changed("ebb")
app.processEvents()
neu = []
fenster._refresh_shared_view = lambda: neu.append(1)
alt = fenster._mod_index.get_archives
fenster._mod_index.get_archives = lambda n: ({"b.archive": frozenset({BODY_MESH["f"]})}
                                             if n == "Pistole" else alt(n))
fenster._after_own_toggle(["Rock C"], True)
app.processEvents()
ergebnis["kleidung"] = len(neu)
fenster._after_own_toggle(["Pistole"], False)
app.processEvents()
ergebnis["koerper"] = len(neu)
""")
    # Kleidung zählt nicht, die Körper-Mod schon
    assert ergebnis == {"kleidung": 0, "koerper": 1}


def test_trenner_nicht_als_ziel_und_gehoert_default(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from anvil.core import mod_owners
hineinlegen()
fenster._on_profile_changed("ebb")
app.processEvents()
ergebnis["ziele"] = [n for n, _l in fenster._move_separator_targets("eve")]
o = mod_owners.load_owners(prof)
o["Kleiderschrank_separator"] = "ebb"
mod_owners.save_owners(prof, o)
fenster._refresh_shared_view()
app.processEvents()
ergebnis["besitzer"] = mod_owners.load_owners(prof).get("Kleiderschrank_separator", "Default")
""")
    assert "Kleiderschrank_separator" not in ergebnis["ziele"]
    assert ergebnis["besitzer"] == "Default"


def test_schiebe_schalter_wie_in_der_mod_liste(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from anvil.widgets._mod_list.delegates import CheckboxDelegate
hineinlegen()
fenster._on_profile_changed("eve")
pane.show_all.setChecked(True)
fenster.resize(1400, 1000)
fenster.show()
pane.bar.expand()
app.processEvents()
ergebnis["delegate"] = isinstance(pane.tree.itemDelegateForColumn(0), CheckboxDelegate)
kopf = pane.tree.topLevelItem(0)
ergebnis["kopf_ueber_alles"] = kopf.isFirstColumnSpanned()
rock = item("Rock C")
ergebnis["rock_ohne_schalter"] = not (rock.flags() & Qt.ItemFlag.ItemIsUserCheckable)
# Klick auf den Schalter von Jacke B schaltet sie in eve aus
jacke = item("Jacke B")
rect = pane.tree.visualItemRect(jacke)
punkt = QPoint(rect.x() + 25, rect.center().y())   # Mitte des Schalters
QTest.mouseClick(pane.tree.viewport(), Qt.MouseButton.LeftButton, pos=punkt)
app.processEvents()
ergebnis["eve"] = an("eve")
# Klick in die Schaltspalte von Rock C (liegt nicht in eve) tut nichts
rect = pane.tree.visualItemRect(item("Rock C"))
punkt = QPoint(rect.x() + 25, rect.center().y())   # Mitte des Schalters
QTest.mouseClick(pane.tree.viewport(), Qt.MouseButton.LeftButton, pos=punkt)
app.processEvents()
ergebnis["eve_danach"] = an("eve")
ergebnis["passt"] = pane.tree.columnWidth(0) - rect.x() >= 46
pane.tree.grab()   # Zeichnen darf nicht abstürzen
""")
    assert ergebnis == {"delegate": True, "kopf_ueber_alles": True, "rock_ohne_schalter": True,
                        "eve": ["Kleid A", "Pistole"], "eve_danach": ["Kleid A", "Pistole"],
                        "passt": True}
