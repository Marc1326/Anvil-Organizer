"""Kleiderschrank: Zusätze hängen an ihrer Haupt-Mod."""

import json

import pytest

from anvil.core import mod_search as ms
from anvil.core import wardrobe as W
from anvil.core import wardrobe_addons as A


def _info(name, nexus="", archive=()):
    return A.ModInfo(name, nexus, [A.archive_tokens(a) for a in archive],
                     [A.archive_numbers(a) for a in archive])


_ALLE = [
    _info("Party Dress - Core", "14966", ["xl_bc_vie-birthday-outfit"]),
    _info("Little Devil Lace Set - Core", "16550", ["xl_bc_little-devil-lace-set"]),
    _info("Military Armor Pads", "12044", ["scorpion_zenitex_armor_pads"]),
    _info("Military Accessories - Modular Armor Pads Pack", "12044", ["zenitex_pack"]),
    _info("Chain Halter - Main file", "12128", ["Cubfan82_ChainHalterTop_Main"]),
    _info("Fancy Wrinkle Dress - Vanilla Body (F)", "777", ["pinkydude_fancywrinkledress"]),
    _info("Strapped Bustier Vanilla", "555", ["bustier_vanilla"]),
    _info("Vanilla Dress", "", ["vdress"]),
    _info("Elegant Dress - Archive XL", "", ["elegant"]),
    _info("Hyst EBB", "7603", ["peachu_top"]),
    _info("Cubfan82 x LeBronze James Ruffle Corset Main", "9324", ["ruffle_corset"]),
    _info("MAIN FILE - NANCY'S JACKET", "14503", ["nancy"]),
]


@pytest.mark.parametrize("zusatz, erwartet", [
    (_info("Party Dress Mesh Replacer - EBBN", "14966", ["xl_bc_0_vie-birthday-outfit_EBBN"]),
     (A.SURE, "Party Dress - Core")),
    # Archivname passt, die Nexus-Nummer aber zu einer anderen Mod: fragen
    (_info("Mesh Replacer - EBBN", "14966", ["xl_bc_little-devil-lace-!set_ebbn"]),
     (A.ASK, "")),
    # Name passt, Nexus-Nummer nicht („Hyst EBB“ ist ein umbenanntes Top): fragen
    (_info("Hyst EBB Mesh Replacer", "9324", ["hyst_replacer"]), (A.ASK, "")),
    (_info("NANCY'S JACKET - EBB Refit", "14503", []), (A.SURE, "MAIN FILE - NANCY'S JACKET")),
    (_info("Military Armor Pads - Alt. Colors (Thigh)", "12044", ["0_scorpion_military_alt"]),
     (A.SURE, "Military Armor Pads")),
    (_info("Military Armor Pads - Garment Support (Knee)", "12044", []),
     (A.SURE, "Military Armor Pads")),
    (_info("Chain Halter - EBB", "12128", ["00_Cubfan82_ChainHalter_EBB"]),
     (A.SURE, "Chain Halter - Main file")),
    # Nur die Nexus-Nummer, eine Körper-Fassung („Mesh“) und genau eine Mod dieser
    # Nexus-Seite: sicher
    (_info("MESH - EBB (F)", "777", ["pinkydude_fancywrinkledress_mesh_ebb"]),
     (A.SURE, "Fancy Wrinkle Dress - Vanilla Body (F)")),
    (_info("Mesh Refit - EBB (FV)", "777", ["0pinkydude_fancywrinkledress_ebb"]),
     (A.SURE, "Fancy Wrinkle Dress - Vanilla Body (F)")),
    # ... aber nur, wenn der Archivname der Haupt-Mod im Archiv des Zusatzes steckt
    (_info("MESH - EBB (F)", "777", ["other"]), (A.ASK, "")),
    (_info("MESH - EBB (F)", "777", []), (A.ASK, "")),
    # ... ohne „Mesh/Replacer/Refit“ (nur Farben): weiter fragen
    (_info("Recolor - EBB (F)", "777", ["other"]), (A.ASK, "")),
    # ... zwei Mods auf derselben Nexus-Seite: fragen
    (_info("MESH - EBB", "12044", []), (A.ASK, "")),
    # ... einziger Treffer nur über den Namen, Nexus-Nummer anders: fragen
    (_info("Little Devil Lace Set Mesh Replacer - EBBN", "999", []), (A.ASK, "")),
    # ... „Replacer“ ohne „Mesh“ (Schminke auf derselben Seite): fragen
    (_info("NEW EYEBROWS REPLACER (replaces slot 01)", "777", []), (A.ASK, "")),
    # ... „Mesh“ nur mitten im Namen, kein Zusatz-Wort: nichts
    (_info("Boho Mesh Top", "777", []), ("", "")),
    # ... und neben einer Haupt-Mod derselben Seite nicht sicher (Geschwister?)
    (_info("Boho Mesh Top", "12128", []), (A.ASK, "")),
    # ... ohne Nexus-Nummer: nichts
    (_info("MESH - EBB (F)", "", []), ("", "")),
    # Geschwister (Fassung für einen anderen Körper, ohne Haupt-Mod): nichts
    (_info("Strapped Bustier EBB", "555", ["bustier_ebb"]), ("", "")),
    (_info("Vanilla Dress 1", "", ["vdress1"]), ("", "")),
    (_info("Elegant Dress v2 Archive XL", "", ["elegant_v2"]), ("", "")),
    # Eine Haupt-Mod ist nie selbst ein Zusatz
    (_info("Party Dress - Core", "14966", ["xl_bc_vie-birthday-outfit"]), ("", "")),
])
def test_erkennung(zusatz, erwartet):
    urteil, kern, _vorschlaege = A.judge(zusatz, [i for i in _ALLE if i.name != zusatz.name])
    assert (urteil, kern) == erwartet


@pytest.mark.parametrize("name", ["Mesh Shirt Recolors - Neon", "Meshes - EBB",
                                  "Fishmesh Replacer - EBB", "Boho Mesh Top Alt",
                                  "Mesh-Top Replacer", "Mesh-Shirt Recolors",
                                  "Mesh Refits - EBB", "Mesh Replacers - EBB",
                                  "Lace Top Mesh - Black"])
def test_mesh_nur_als_fassung(name):
    # „Mesh“ als Stoff oder in einem anderen Wort: die Seiten-Regel greift nicht
    assert A.is_mesh_fit(name) is False
    zusatz = _info(name, "777", ["pinkydude_fancywrinkledress_mesh_ebb"])
    assert A.judge(zusatz, _ALLE)[0] != A.SURE


def test_seiten_regel_zaehlt_alle_mods_der_seite():
    zusatz = _info("MESH - EBB", "500", ["cub_glittergloves_ebb"])
    handschuhe = _info("Glitter Gloves", "500", ["cub_glittergloves"])
    # Die echte Haupt-Mod trägt ein Zusatz-Wort und darf darum nicht Haupt-Mod sein
    kleid = _info("Glitter Dress - All Colors", "500", ["cub_glitterdress"])
    assert A.judge(zusatz, [handschuhe])[0] == A.SURE
    assert A.judge(zusatz, [handschuhe], [handschuhe, kleid])[0] == A.ASK
    # Andere Mesh-Fassungen derselben Seite stören nicht
    andere = _info("MESH - EBBPN", "500", [])
    assert A.judge(zusatz, [handschuhe], [handschuhe, andere]) == (A.SURE, "Glitter Gloves",
                                                                  ["Glitter Gloves"])
    # Nur zu einer Haupt-Mod, die schon im Kleiderschrank liegt
    assert A.judge(zusatz, [handschuhe], None, {"Glitter Gloves"})[0] == A.SURE
    assert A.judge(zusatz, [handschuhe], None, set())[0] == A.ASK


def test_seiten_regel_haupt_mod_ohne_nexus_nummer():
    # Die echte Haupt-Mod hat keine modid -- die Zählung sieht sie nicht; der
    # Archivname des Zusatzes passt aber nicht zu den Handschuhen: fragen
    zusatz = _info("MESH - EBB (F)", "500", ["cub_glitterdress_mesh_ebb"])
    handschuhe = _info("Glitter Gloves", "500", ["cub_glittergloves"])
    kleid = _info("Glitter Dress", "", ["cub_glitterdress"])
    assert A.judge(zusatz, [handschuhe, kleid])[0] == A.ASK
    # Ein Teil allein reicht nicht („cub“)
    assert A.judge(_info("MESH - EBB", "500", ["cub_ebb"]), [_info("Gloves", "500", ["cub"])])[0] == A.ASK


@pytest.mark.parametrize("kern, zusatz", [
    ("pinky_dress", "pinky_dress_long_mesh_ebb"),      # langes Kleid, nicht das kurze
    ("pinky_top", "pinky_crop_top_mesh_ebb"),
    ("v_top", "v_top_cropped_mesh_ebb"),
    # Körper-Kürzel, die auch Größen oder Namen sind, zählen nicht
    ("pinky_hoodie", "pinky_hoodie_big_mesh_ebb"),
    ("pinky_hoodie", "pinky_hoodie_small_mesh"),
    ("pinky_hoodie", "pinky_hoodie_angel_mesh"),
    ("pinky_dress", "pinky_dress_ebbtide_mesh"),
    # Nummerierte Kleider derselben Seite
    ("auth_outfit_1", "auth_outfit_2_mesh_ebb"),
    ("auth_outfit", "auth_outfit_2_mesh_ebb"),
])
def test_archiv_probe_rest_nur_mesh_und_koerper(kern, zusatz):
    assert A.judge(_info("MESH - EBB (Long)", "500", [zusatz]),
                   [_info("Pinky Dress", "500", [kern])])[0] == A.ASK


def test_archiv_probe_beispiele_die_passen():
    # Rest nur Körper-/Mesh-Wörter; „Main“ im Archiv der Haupt-Mod zählt nicht
    for kern, zusatz in [("pinkydude_bohocroptop", "pinkydude_bohocroptop_mesh_hyst"),
                         ("halk_sweetheartsweater", "halk_0sweetheartsweater_ebb"),
                         ("Cub_ChainTop_Main", "cub_chaintop_mesh_ebbpn"),
                         ("pinky_top", "pinky_top_mesh_ebbprb"),
                         ("pinky_top", "pinky_top_refit_vtk"),
                         ("auth_outfit_02", "auth_outfit_2_mesh_ebb"),
                         # echte Namen: die 0 lädt das Mesh zuerst
                         ("PinkyDude_BohoCroptop", "PinkyDude_0_BohoCroptop_Mesh_hyst"),
                         ("PinkyDude_SilkyLaceLingerie", "PinkyDude_0_SilkyLaceLingerie_Mesh_EBBN"),
                         ("HALK_SweetheartSweater", "HALK_0SweetheartSweater_EBB")]:
        assert A.judge(_info("MESH - EBB", "500", [zusatz]),
                       [_info("Top", "500", [kern])])[0] == A.SURE, kern


def test_archiv_probe_jedes_archiv_des_zusatzes():
    kleid = _info("Pinky Dress", "500", ["pinky_dress"])
    # Ein zweites Archiv für andere Kleidung (Handschuhe ohne modid): fragen
    zusatz = _info("MESH - EBB (all)", "500", ["pinky_dress_mesh_ebb", "glitter_gloves_mesh_ebb"])
    assert A.judge(zusatz, [kleid])[0] == A.ASK
    zwei = _info("MESH - EBB (all)", "500", ["pinky_dress_mesh_ebb", "pinky_dress_mesh_ebbn"])
    assert A.judge(zwei, [kleid])[0] == A.SURE


def test_seiten_regel_nur_bei_einem_treffer():
    # Zwei Treffer (Handschuhe über die Nummer, Kleid über den Namen): fragen
    zusatz = _info("Glitter Dress Mesh Replacer - EBB", "500", ["cub_glitter_ebb"])
    handschuhe = _info("Aaa Gloves", "500", ["cub_glitter"])
    kleid = _info("Glitter Dress - Core", "600", ["cub_dress"])
    assert A.judge(zusatz, [handschuhe, kleid])[0] == A.ASK


def test_frage_bietet_die_vorschlaege_an():
    urteil, _kern, vorschlaege = A.judge(_info("Recolor - EBB (F)", "777", []), _ALLE)
    assert urteil == A.ASK and vorschlaege == ["Fancy Wrinkle Dress - Vanilla Body (F)"]


def test_grundname():
    assert A.base_name("Party Dress - Core") == "Party Dress"
    assert A.base_name("MAIN FILE - NANCY'S JACKET") == "NANCY'S JACKET"
    assert A.base_name("Rocker Dress - Main File 2.0") == "Rocker Dress"
    assert A.base_name("Psycho-Killer-Belohnung - Core Files") == "Psycho-Killer-Belohnung"
    assert A.base_name("Elusive Dress - Archive XL") == "Elusive Dress"
    assert A.has_core_marker("Elusive Dress - Archive XL") is False


def test_haupt_mod_darf_sein():
    assert A.could_be_core("Party Dress - Core")
    assert not A.could_be_core("Kleidung_separator")
    assert not A.could_be_core("deaktiviert_subseparator")
    assert not A.could_be_core("Party Dress Mesh Replacer - EBBN")
    assert not A.could_be_core("Hyst EBB", lambda n: n == "Hyst EBB")


def _schrank(tmp_path, daten):
    (tmp_path / "Default").mkdir(exist_ok=True)
    (tmp_path / "Default" / "wardrobe.json").write_text(json.dumps(daten), encoding="utf-8")
    return W.load_settings(tmp_path)


def test_einstellungen_laden_prueft(tmp_path):
    s = _schrank(tmp_path, {
        "mods": {"Kern": "Kleider", "Zusatz": "Kleider", "Z2": "Kleider", "Kette": "Kleider"},
        "addons": {"Zusatz": "Kern", "Fremd": "Kern", "Z2": "weg", "Kette": "Zusatz",
                   "Kern": "Kern", 5: "Kern"},
        "addon_none": ["Z2", "weg", "Z2", 3, {"kaputt": 1}]})
    # Unbekannte Mods, sich selbst und Ketten fallen weg
    assert s["addons"] == {"Zusatz": "Kern"}
    assert s["addon_none"] == ["Z2"]
    W.save_settings(tmp_path, s)
    assert W.load_settings(tmp_path)["addons"] == {"Zusatz": "Kern"}


def test_umbenennen_entfernen_herausnehmen(tmp_path):
    _schrank(tmp_path, {"mods": {"Kern": "K", "Zusatz": "K", "Z2": "K"},
                        "addons": {"Zusatz": "Kern"}, "addon_none": ["Z2"]})
    W.rename_mod(tmp_path, "Kern", "Kern neu")
    W.rename_mod(tmp_path, "Z2", "Z3")
    s = W.load_settings(tmp_path)
    assert s["addons"] == {"Zusatz": "Kern neu"} and s["addon_none"] == ["Z3"]
    W.remove_mod(tmp_path, "Kern neu")
    s = W.load_settings(tmp_path)
    # Zusatz bleibt Kleidung, nur ohne Haupt-Mod
    assert s["addons"] == {} and "Zusatz" in s["mods"]
    W.take_out(s, ["Z3"])
    assert s["addon_none"] == []


def test_verbinden_loesen():
    s = {"mods": {"K": "a", "Z": "a", "Y": "a"}, "addons": {"Y": "Z"}, "addon_none": ["Z"]}
    A.link(s, "Z", "K")
    # Zusätze des neuen Zusatzes wandern mit (keine Ketten)
    assert s["addons"] == {"Y": "K", "Z": "K"} and s["addon_none"] == []
    assert A.with_addons(s, ["K"]) == ["K", "Y", "Z"]
    # Keine Ketten: ein Zusatz wird keine Haupt-Mod
    assert A.link(s, "K", "Y") is False and s["addons"] == {"Y": "K", "Z": "K"}
    A.unlink(s, "Z")
    assert s["addons"] == {"Y": "K"} and s["addon_none"] == ["Z"]
    assert A.restrict({"ebb", "eve"}, {"ebb", "van"}) == {"ebb"}
    # Haupt-Mod dort von Hand ausgeschlossen: der Zusatz geht mit ihr (aus, wo er nicht passt)
    assert A.restrict({"ebbn"}, {"van"}) == {"van"}
    # ... außer wo er selbst „nicht“ hat
    assert A.restrict({"ebbn"}, {"van", "ebb"}, {"van": False}) == {"ebb"}
    s = {"mods": {"A": "g", "B": "g"}, "addons": {}, "pins": {"A": {"ebb": True, "van": False}}}
    A.link(s, "A", "B")
    assert s["pins"]["A"] == {"van": False}


def test_suche_zeigt_zusaetze_unter_der_haupt_mod():
    src = ms.Source(profiles=["Default", "ebb"], orders={"Default": [], "ebb": []},
                    active={}, labels={n: n for n in ("Party Dress - Core", "Party Dress EBBN Replacer",
                                                      "Bluse")},
                    wardrobe={"Party Dress - Core": "Kleider", "Party Dress EBBN Replacer": "Oberteile",
                              "Bluse": "Oberteile"},
                    addons={"Party Dress EBBN Replacer": "Party Dress - Core"},
                    owners={"Party Dress - Core": "ebb", "Party Dress EBBN Replacer": "ebb",
                            "Bluse": "ebb"})
    treffer = ms.search(src, "party core", ms.SCOPE_WARDROBE_PLACE)
    assert [h.folder for h in treffer] == ["Party Dress - Core"]
    assert [h.folder for h in treffer[0].children] == ["Party Dress EBBN Replacer"]
    assert ms.forwarding_rows(treffer[0]) == [("Party Dress - Core", ["ebb"]),
                                              ("Party Dress EBBN Replacer", ["ebb"])]
    # Nur der Zusatz passt: er allein
    treffer = ms.search(src, "replacer", ms.SCOPE_WARDROBE_PLACE)
    assert [(h.folder, h.group) for h in treffer] == [("Party Dress EBBN Replacer", "Oberteile")]
    # Ganzes Fach: der Zusatz steht bei seiner Haupt-Mod, nicht in „Oberteile“
    treffer = ms.search(src, "oberteile", ms.SCOPE_WARDROBE_PLACE)
    assert [h.folder for h in treffer[0].children] == ["Bluse"]
    treffer = ms.search(src, "kleider", ms.SCOPE_WARDROBE_PLACE)
    assert [h.folder for h in treffer[0].children] == ["Party Dress - Core",
                                                       "Party Dress EBBN Replacer"]


# ── Im echten Fenster ────────────────────────────────────────────────

_FENSTER = """
import json, time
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
KERN = "Party Dress - Core"
ZUSATZ = "Party Dress Mesh Replacer - EBBN"
FARBE = "Party Dress - Alt. Colors"
FRAGE = "MESH - EBB (F)"
KLEID = "Fancy Wrinkle Dress - Vanilla Body (F)"
ROCK = "Rocker Dress - Main File 2.0"
ROCK_EBB = "Rocker Dress - EBB replacer"
CIS = "Cupidon's Lace Bodysuit - Vanilla Body"
CIS_Z = "MESH - SOLO (CIS)"
reihe = ["main_separator", KERN, KLEID, ROCK, CIS, "Neu_separator", ZUSATZ, FARBE, FRAGE,
         ROCK_EBB, CIS_Z]
for n in reihe:
    (mods / n).mkdir()
def meta(n, tags, quelle="manual", nexus=""):
    (mods / n / "meta.ini").write_text(
        f"[General]\\nwardrobeBodies={tags}\\nwardrobeSource={quelle}\\nwardrobeSig=\\n"
        f"wardrobeKind=top\\nmodid={nexus}\\n", encoding="utf-8")
meta(KERN, "vanilla,ebb", nexus="14966")
meta(ZUSATZ, "ebbn", nexus="14966")
meta(FARBE, "", quelle="name", nexus="14966")
meta(FRAGE, "ebb", nexus="777")
meta(KLEID, "vanilla", nexus="777")
meta(ROCK, "", quelle="name", nexus="10170")
meta(ROCK_EBB, "ebb", nexus="10170")
meta(CIS, "vanilla", nexus="888")
meta(CIS_Z, "solo", nexus="888")
(mods / CIS / "xl_cupidon_lace_bodysuit.archive").write_bytes(b"")
(mods / CIS_Z / "xl_cupidon_lace_bodysuit_solo.archive").write_bytes(b"")
prof = inst / ".profiles"
(prof / "modlist.txt").write_text("".join(f"+{n}\\n" for n in reihe), encoding="utf-8")
(prof / "Default").mkdir(exist_ok=True)
(prof / "Default" / "active_mods.json").write_text(json.dumps(reihe))
for p in ("ebb", "ebbn", "van", "eve"):
    (prof / p).mkdir()
    (prof / p / "active_mods.json").write_text("[]")
# Frisch installiert und im Profil ebb angeschaltet; das Rocker-Kleid ist in van (aus Default) an
(prof / "ebb" / "active_mods.json").write_text(json.dumps([ZUSATZ, FARBE, FRAGE, ROCK_EBB, CIS_Z]))
(prof / "van" / "active_mods.json").write_text(json.dumps([ROCK]))
(prof / "Default" / "active_mods.json").write_text(json.dumps([n for n in reihe if n != ROCK]))
(prof / "Default" / "wardrobe.json").write_text(json.dumps(
    {"profile_bodies": {"ebb": "ebb", "ebbn": "ebbn", "van": "vanilla", "eve": "eve"}}))
daten = im.load_instance("Test")
daten["separate_profiles"] = True
daten["use_main_profile"] = False
daten["use_wardrobe"] = True
im.save_instance("Test", daten)
im.set_current_instance("Test")
fenster.switch_instance("Test")
fenster._on_profile_changed("Default")
app.processEvents()
pane = fenster._mod_list_view.wardrobe
from anvil.widgets._mod_list.wardrobe import FOLDER_ROLE
from PySide6.QtWidgets import QTreeWidgetItemIterator
def warten(sek=0.3):
    ende = time.monotonic() + sek
    while time.monotonic() < ende or getattr(fenster, "_wr_worker", None) is not None:
        app.processEvents()
        time.sleep(0.02)
        if time.monotonic() > ende + 20:
            break
    app.processEvents()
def an(p):
    return sorted(n for n in json.loads((prof / p / "active_mods.json").read_text())
                  if not n.endswith("separator"))
def wo(name):
    from anvil.core import mod_owners
    o = mod_owners.load_owners(prof)
    return sorted(mod_owners.profiles_of(name, o, mod_owners.load_also(prof, o))) if name in o else ["Default"]
def schrank():
    return json.loads((prof / "Default" / "wardrobe.json").read_text())
def item(name):
    it = QTreeWidgetItemIterator(pane.tree)
    while it.value() is not None:
        if it.value().data(0, FOLDER_ROLE) == name:
            return it.value()
        it += 1
fenster._wardrobe_backup = lambda: ""
gefragt = []
links = []
import anvil.dialogs.wardrobe_addon_dialog as D
def _frage(self):
    gefragt.append([self._boxen[z].itemText(i) for z in self._boxen for i in range(self._boxen[z].count())])
    links.append({z: self._namen[z].text() for z in self._namen})
    return ANTWORT
D.AddonAskDialog.exec = _frage
ANTWORT = 1
log = []
_alt = fenster._log_panel.add_log
fenster._log_panel.add_log = lambda art, text: (log.append(text), _alt(art, text))
"""


def test_zusaetze_im_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
# Neue Kleidung (wie beim Installieren) -- die Haupt-Mod liegt noch in Default
fenster._wardrobe_put_in([ZUSATZ, FARBE, FRAGE], None, switch_on=True)
warten()
s = schrank()
ergebnis["addons"] = s.get("addons")
ergebnis["kern_drin"] = KERN in s["mods"]
ergebnis["frage"] = gefragt
ergebnis["links"] = links
ergebnis["wo"] = {n: wo(n) for n in (KERN, ZUSATZ, FARBE, FRAGE)}
ergebnis["an_ebbn"] = an("ebbn")
ergebnis["an_van"] = an("van")
ergebnis["log"] = [z for z in log if "Zusatz" in z or "Haupt-Mod" in z]
fenster._on_profile_changed("ebbn")
app.processEvents()
warten()
k = item(KERN)
ergebnis["kinder"] = sorted(k.child(i).data(0, FOLDER_ROLE) for i in range(k.childCount()))
ergebnis["tip"] = item(ZUSATZ).toolTip(3)
# Haupt-Mod aus → Zusätze hier auch
fenster._wardrobe_toggle_mod(KERN, False)
app.processEvents()
ergebnis["nach_aus"] = an("ebbn")
# Zusatz an, Haupt-Mod aus: geht, mit Hinweis
fenster._wardrobe_toggle_mod(ZUSATZ, True)
app.processEvents()
ergebnis["zusatz_an"] = an("ebbn")
# Lösen: Anvil fragt danach nicht mehr
fenster._wardrobe_addons_unlink([FARBE])
warten()
fenster._wardrobe_addons_reset()
fenster._wardrobe_addons_check(None)
warten()
s = schrank()
ergebnis["geloest"] = (s["addons"], s["addon_none"])
# Herausnehmen: Zusätze wandern mit
fenster._wardrobe_take_out([KERN])
warten()
s = schrank()
ergebnis["raus"] = sorted(n for n in (KERN, ZUSATZ, FARBE, FRAGE, KLEID) if n in s["mods"])
ergebnis["addons_raus"] = s["addons"]
""")
    assert ergebnis["addons"] == {"Party Dress Mesh Replacer - EBBN": "Party Dress - Core",
                                  "Party Dress - Alt. Colors": "Party Dress - Core",
                                  "MESH - EBB (F)": "Fancy Wrinkle Dress - Vanilla Body (F)"}
    assert ergebnis["kern_drin"] is True
    # Unsicher (nur die Nexus-Nummer) → gefragt, Vorschlag zuerst
    assert ergebnis["frage"] == [["Fancy Wrinkle Dress - Vanilla Body (F)", "Keine – eigene Mod"]]
    # Der Zusatz-Name ist ein Link zu seiner Nexus-Seite
    assert len(ergebnis["links"]) == 1
    link = ergebnis["links"][0]["MESH - EBB (F)"]
    assert link.startswith('<a href="https://www.nexusmods.com/') and '/mods/777"' in link
    assert ">MESH - EBB (F)</b></a>" in link
    wo_ = ergebnis["wo"]
    # Haupt-Mod: eigene Körper + die ihres EBBN-Zusatzes; nie EVE
    assert wo_["Party Dress - Core"] == ["ebb", "ebbn", "van"]
    assert wo_["Party Dress Mesh Replacer - EBBN"] == ["ebbn"]
    # Farben ohne eigenen Körper: wo die Haupt-Mod liegt
    assert wo_["Party Dress - Alt. Colors"] == ["ebb", "ebbn", "van"]
    assert "Party Dress - Core" in ergebnis["an_ebbn"]
    assert "Party Dress Mesh Replacer - EBBN" in ergebnis["an_ebbn"]
    assert "Party Dress Mesh Replacer - EBBN" not in ergebnis["an_van"]
    assert any("Zusatz von" in z for z in ergebnis["log"])
    assert ergebnis["kinder"] == ["Party Dress - Alt. Colors", "Party Dress Mesh Replacer - EBBN"]
    assert "Zusatz zu „Party Dress - Core“" in ergebnis["tip"]
    assert "Party Dress - Core" not in ergebnis["nach_aus"]
    assert "Party Dress Mesh Replacer - EBBN" not in ergebnis["nach_aus"]
    assert "Party Dress - Alt. Colors" not in ergebnis["nach_aus"]
    assert "Party Dress Mesh Replacer - EBBN" in ergebnis["zusatz_an"]
    addons, keine = ergebnis["geloest"]
    assert "Party Dress - Alt. Colors" not in addons and keine == ["Party Dress - Alt. Colors"]
    # Der Zusatz kam mit der Haupt-Mod heraus; die übrigen bleiben
    assert ergebnis["raus"] == ["Fancy Wrinkle Dress - Vanilla Body (F)", "MESH - EBB (F)",
                                "Party Dress - Alt. Colors"]
    assert "Party Dress - Core" not in ergebnis["addons_raus"].values()


_MESH_DATEIEN = """
(mods / KLEID / "pinkydude_fancywrinkledress.archive").write_bytes(b"")
(mods / FRAGE / "pinkydude_fancywrinkledress_mesh_ebb.archive").write_bytes(b"")
"""
_MESH_ARCHIVE = _MESH_DATEIEN + """
FARBEN = "Fancy Wrinkle Dress - All Colors"
(mods / FARBEN).mkdir()
meta(FARBEN, "", quelle="name", nexus="777")
with open(prof / "modlist.txt", "a", encoding="utf-8") as f:
    f.write(f"+{FARBEN}\\n")
fenster._reload_mod_list()
app.processEvents()
# Im Profil van an (erst nach dem Einlesen, das kennt sie dort noch nicht)
_an = json.loads((prof / "van" / "active_mods.json").read_text())
(prof / "van" / "active_mods.json").write_text(json.dumps(_an + [FARBEN]))
"""


def test_mesh_fassung_ohne_frage_wenn_haupt_mod_im_schrank(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + _MESH_ARCHIVE + """
# Die Farben-Mod derselben Seite ist schon mit dem Kleid verbunden: zählt nicht
fenster._wardrobe_put_in([KLEID, FARBEN], None, switch_on=True)
warten()
fenster._wardrobe_addons_link([(FARBEN, KLEID)])
warten()
ergebnis["vorher"] = schrank().get("addons")
fenster._wardrobe_put_in([FRAGE], None, switch_on=True)
warten(2)
ergebnis["addons"] = schrank().get("addons")
ergebnis["frage"] = [z for l in links for z in l if z == FRAGE]
""")
    assert ergebnis["vorher"] == {"Fancy Wrinkle Dress - All Colors": "Fancy Wrinkle Dress - Vanilla Body (F)"}
    # Einzige Mod der Nexus-Seite 777, schon im Kleiderschrank: gleich verbunden
    assert ergebnis["addons"]["MESH - EBB (F)"] == "Fancy Wrinkle Dress - Vanilla Body (F)"
    assert ergebnis["frage"] == []


def test_mesh_fassung_fragt_wenn_haupt_mod_nicht_im_schrank(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + _MESH_DATEIEN + """
ANTWORT = 0
# Das Kleid liegt in Default, nicht im Kleiderschrank: nie ungefragt hineinholen
fenster._wardrobe_put_in([FRAGE], None, switch_on=True)
warten(2)
ergebnis["addons"] = schrank().get("addons")
ergebnis["kleid_drin"] = KLEID in schrank()["mods"]
ergebnis["frage"] = [z for l in links for z in l if z == FRAGE]
""")
    assert ergebnis["frage"] == ["MESH - EBB (F)"]
    assert ergebnis["addons"] == {} and ergebnis["kleid_drin"] is False


def test_mesh_fassung_fragt_bei_zweiter_mod_der_seite(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + _MESH_ARCHIVE + """
# Die Farben-Mod derselben Seite liegt lose da (darf nicht Haupt-Mod sein): fragen
fenster._wardrobe_put_in([KLEID], None, switch_on=True)
warten()
fenster._wardrobe_put_in([FRAGE], None, switch_on=True)
warten(2)
ergebnis["frage"] = [z for l in links for z in l if z == FRAGE]
""")
    assert ergebnis["frage"] == ["MESH - EBB (F)"]


def test_spaeter_fragt_beim_naechsten_mal(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
ANTWORT = 0
fenster._wardrobe_put_in([FRAGE], None, switch_on=True)
warten()
ergebnis["addons"] = schrank().get("addons")
ergebnis["frage"] = len(gefragt)
# In derselben Sitzung nicht noch einmal
fenster._wardrobe_addons_check(None)
warten()
ergebnis["frage2"] = len(gefragt)
""")
    assert ergebnis["addons"] == {}
    assert ergebnis["frage"] == 1 and ergebnis["frage2"] == 1


def test_haupt_mod_folgt_ihren_zusaetzen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
# Wie bei uns: die Zusätze liegen schon im Kleiderschrank und sind in ebb an
# (der SOLO-Zusatz passt auf kein Profil und bleibt, wo er ist)
pruefen = fenster._wardrobe_addons_check
fenster._wardrobe_addons_check = lambda names: None
fenster._wardrobe_put_in([ROCK_EBB, CIS_Z], None, switch_on=True)
warten()
from anvil.core.mod_list_io import read_active_mods, write_active_mods
write_active_mods(prof / "ebb", read_active_mods(prof / "ebb") | {CIS_Z})
fenster._wardrobe_addons_check = pruefen
fenster._wardrobe_addons_check(None)
warten()
s = schrank()
ergebnis["addons"] = s.get("addons")
ergebnis["wo"] = {n: wo(n) for n in (ROCK, ROCK_EBB, CIS, CIS_Z)}
ergebnis["an"] = {p: an(p) for p in ("ebb", "van", "eve")}
fenster._on_profile_changed("ebb")
app.processEvents()
warten()
fenster._wardrobe_toggle_mod(ROCK, False)
warten()
ergebnis["haken"] = item(ROCK_EBB).checkState(0) == Qt.CheckState.Checked
ergebnis["kopf"] = [pane.tree.topLevelItem(i).text(0) for i in range(pane.tree.topLevelItemCount())]
""")
    assert ergebnis["addons"] == {"Rocker Dress - EBB replacer": "Rocker Dress - Main File 2.0",
                                  "MESH - SOLO (CIS)": "Cupidon's Lace Bodysuit - Vanilla Body"}
    wo_ = ergebnis["wo"]
    # Haupt-Mod ohne erkannten Körper: bleibt in van und kommt zu ihrem EBB-Zusatz
    assert wo_["Rocker Dress - Main File 2.0"] == ["ebb", "van"]
    assert wo_["Rocker Dress - EBB replacer"] == ["ebb"]
    # Zusatz passt auf kein Profil: bleibt, wo er ist -- die Haupt-Mod kommt dazu
    assert wo_["MESH - SOLO (CIS)"] == ["ebb"]
    assert wo_["Cupidon's Lace Bodysuit - Vanilla Body"] == ["ebb", "van"]
    for n in ("Rocker Dress - Main File 2.0", "Rocker Dress - EBB replacer",
              "Cupidon's Lace Bodysuit - Vanilla Body", "MESH - SOLO (CIS)"):
        assert n in ergebnis["an"]["ebb"], (n, ergebnis)
    assert "Rocker Dress - Main File 2.0" in ergebnis["an"]["van"]
    assert not any("Rocker" in n or "CIS" in n for n in ergebnis["an"]["eve"])
    # Haupt-Mod aus: der Schalter des Zusatzes im Bereich geht mit aus
    assert ergebnis["haken"] is False
    # Die Zahl am Fach zählt die Zusätze mit
    assert any("(4)" in k for k in ergebnis["kopf"]), ergebnis["kopf"]


def test_pins_und_mehrere_zusaetze(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
pruefen = fenster._wardrobe_addons_check
fenster._wardrobe_addons_check = lambda names: None
fenster._wardrobe_put_in([ZUSATZ, FARBE, FRAGE, ROCK_EBB, CIS_Z], None, switch_on=True)
warten()
from anvil.core import mod_owners
from anvil.core.mod_list_io import read_active_mods, write_active_mods
# Zwei Zusätze derselben Haupt-Mod aus Default in verschiedenen Profilen (eve an, ebb)
mod_owners.set_profiles(prof, FRAGE, {"eve"})
write_active_mods(prof / "eve", read_active_mods(prof / "eve") | {FRAGE})
fenster._wardrobe_addons_check = pruefen
uebernommen = {}
_alt_adopt = fenster._wardrobe_adopt
def _adopt(profiles_dir, name, heim, default_order, an=None):
    uebernommen[name] = (sorted(heim), sorted(an or ()))
    return _alt_adopt(profiles_dir, name, heim, default_order, an)
fenster._wardrobe_adopt = _adopt
ergebnis["cis_vorher"] = wo(CIS)
fenster._wardrobe_addons_link([(FRAGE, CIS), (CIS_Z, CIS), (ROCK_EBB, ROCK),
                               (ZUSATZ, KERN), (FARBE, KERN)])
warten()
ergebnis["cis"] = uebernommen.get(CIS)
ergebnis["rock"] = wo(ROCK)
ergebnis["an_ebb_vorher"] = an("ebb")
ergebnis["kern_vorher"] = wo(KERN)
ergebnis["farbe_vorher"] = wo(FARBE)
ergebnis["an_ebbn_farbe"] = an("ebbn")
fenster._on_profile_changed("ebbn")
app.processEvents()
warten()
ergebnis["farbe_unpassend"] = FARBE in getattr(fenster, "_wr_misfit", [])
# Pins: Haupt-Mod nicht in ebbn, Farben nicht in van
fenster._wardrobe_set_pin([KERN], "ebbn", False)
fenster._wardrobe_set_pin([FARBE], "van", False)
fenster._wardrobe_set_pin([FARBE, KERN], "eve", True)
warten()
ergebnis["pin_farbe"] = fenster._wardrobe_settings()["pins"].get(FARBE)
ergebnis["wo"] = {n: wo(n) for n in (KERN, ZUSATZ, FARBE)}
ergebnis["an_ebbn"] = an("ebbn")
ergebnis["an_ebb"] = an("ebb")
fenster._on_profile_changed("ebb")
app.processEvents()
warten()
from PySide6.QtWidgets import QMenu
m = QMenu()
fenster._wardrobe_context_fill(m, [FARBE])
texte = []
def sammeln(menu):
    for a in menu.actions():
        texte.append(a.text())
        if a.menu():
            sammeln(a.menu())
sammeln(m)
ergebnis["menue"] = texte
m2 = QMenu()
fenster._wardrobe_context_fill(m2, [KERN])
ergebnis["raus_text"] = [a.text() for a in m2.actions() if "nehmen" in a.text()]
""")
    # Haupt-Mod aus Default: in die Profile beider Zusätze, an, wo einer an ist
    assert ergebnis["cis_vorher"] == ["Default"]
    heim, an = ergebnis["cis"]
    assert {"ebb", "eve"} <= set(heim) and "eve" in an
    # Rocker-Haupt-Mod ohne erkannten Körper: bleibt in van, kommt zum EBB-Zusatz (an)
    assert ergebnis["rock"] == ["ebb", "van"]
    assert "Rocker Dress - Main File 2.0" in ergebnis["an_ebb_vorher"]
    assert ergebnis["farbe_vorher"] == ergebnis["kern_vorher"]
    wo_ = ergebnis["wo"]
    assert "ebbn" not in wo_["Party Dress - Core"]
    # Der EBBN-Zusatz liegt nie ohne Haupt-Mod: dort, wo sie liegt, aber aus (Körper passt nicht)
    assert "ebbn" not in wo_["Party Dress Mesh Replacer - EBBN"]
    assert "Party Dress Mesh Replacer - EBBN" not in ergebnis["an_ebbn"]
    assert "Party Dress Mesh Replacer - EBBN" not in ergebnis["an_ebb"]
    # Farben: wo die Haupt-Mod liegt, außer „nicht in van“
    assert wo_["Party Dress - Alt. Colors"] == sorted(set(wo_["Party Dress - Core"]) - {"van"})
    # Farben (ohne eigenen Körper) sind an und passen, wo die Haupt-Mod an ist
    assert "Party Dress - Alt. Colors" in ergebnis["an_ebbn_farbe"], ergebnis["an_ebbn_farbe"]
    assert ergebnis["farbe_unpassend"] is False
    # Am Zusatz gibt es kein „Trotzdem in diesem Profil“
    assert not any(t.startswith("Trotzdem") for t in ergebnis["menue"]), ergebnis["menue"]
    assert ergebnis["pin_farbe"] == {"van": False}
    # „Herausnehmen“ zählt die Zusätze mit
    assert ergebnis["raus_text"] and "(3)" in ergebnis["raus_text"][0], ergebnis["raus_text"]


def test_zusatz_nie_ohne_haupt_mod_und_koerperwahl(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
pruefen = fenster._wardrobe_addons_check
fenster._wardrobe_addons_check = lambda names: None
fenster._wardrobe_put_in([ZUSATZ, FARBE], None, switch_on=True)
warten()
fenster._wardrobe_addons_check = pruefen
fenster._wardrobe_addons_link([(ZUSATZ, KERN), (FARBE, KERN)])
warten()
ergebnis["an_ebbn_vorher"] = an("ebbn")
# Körperwahl kennt die Zusätze
d = fenster._body_data("ebbn")
ergebnis["kleidung"] = {k: sorted(v) for k, v in d.clothing.items()}
from anvil._mainwindow.body_choice import _ProfileBodies
koerper = [("EBB-Körper", "ebb"), ("EBBN-Körper", "ebbn")]
# Haupt-Mod aus: ihr EBBN-Zusatz geht beim Wechsel nicht an
probe = _ProfileBodies(on={"EBB-Körper"}, bodies=koerper)
probe.clothing = d.clothing
ergebnis["wechsel_kern_aus"] = sorted(fenster._body_switch(probe, "EBBN-Körper", None))
# Zusatz bleibt aus (gemerkt): die Haupt-Mod passt selbst nicht -- aus, ihre Farben auch
probe = _ProfileBodies(on={"EBB-Körper", KERN, FARBE}, bodies=koerper)
probe.clothing = d.clothing
ergebnis["wechsel_zusatz_aus"] = sorted(fenster._body_switch(probe, "EBBN-Körper", {ZUSATZ: False}))
# Gemerkt vor dem Verbinden: Zusatz an, Haupt-Mod aus -- jetzt beide an; beide aus bleibt aus
probe = _ProfileBodies(on={"EBB-Körper"}, bodies=koerper)
probe.clothing = d.clothing
ergebnis["wechsel_alt_gemerkt"] = sorted(fenster._body_switch(
    probe, "EBBN-Körper", {ZUSATZ: True, KERN: False, FARBE: True}))
ergebnis["wechsel_beide_aus"] = sorted(fenster._body_switch(
    probe, "EBBN-Körper", {ZUSATZ: False, KERN: False, FARBE: False}))
# Gemerkt nur „Haupt-Mod aus“, der passende Zusatz kam erst danach: beide an
ergebnis["wechsel_zusatz_neu"] = sorted(fenster._body_switch(probe, "EBBN-Körper", {KERN: False}))
# ... aber nicht, wenn der Zusatz zum neuen Körper nicht passt oder aus bleibt
probe = _ProfileBodies(on={"EBBN-Körper"}, bodies=koerper)
probe.clothing = d.clothing
ergebnis["wechsel_zusatz_passt_nicht"] = sorted(fenster._body_switch(
    probe, "EBB-Körper", {KERN: False, ZUSATZ: True}))
probe = _ProfileBodies(on={"EBBN-A"}, bodies=[("EBBN-A", "ebbn"), ("EBBN-B", "ebbn")])
probe.clothing = d.clothing
ergebnis["wechsel_zusatz_bleibt_aus"] = sorted(fenster._body_switch(probe, "EBBN-B", {KERN: False}))
# Im Bereich: Zusatz aus -- die Haupt-Mod passt in ebbn nicht mehr (gleich neu angezeigt)
fenster._on_profile_changed("ebbn")
app.processEvents()
warten()
ergebnis["misfit_vorher"] = list(getattr(fenster, "_wr_misfit", []))
fenster._wardrobe_toggle_mod(ZUSATZ, False)
warten()
ergebnis["misfit_zusatz_aus"] = list(getattr(fenster, "_wr_misfit", []))
fenster._wardrobe_toggle_mod(ZUSATZ, True)
warten()
fenster._on_profile_changed("Default")
app.processEvents()
warten()
# Haupt-Mod in ebbn von Hand aus, der EBBN-Zusatz kommt neu nach ebbn
from anvil.core import mod_owners
from anvil.core.mod_list_io import read_active_mods, write_active_mods
write_active_mods(prof / "ebbn", read_active_mods(prof / "ebbn") - {KERN, ZUSATZ, FARBE})
mod_owners.set_profiles(prof, ZUSATZ, {"ebb"})
ergebnis["zusatz_weg"] = wo(ZUSATZ)
fenster._wardrobe_set_pin([ZUSATZ], "eve", None)
warten()
ergebnis["zusatz_wieder"] = wo(ZUSATZ)
ergebnis["an_ebbn"] = an("ebbn")
""")
    assert {"Party Dress - Core", "Party Dress Mesh Replacer - EBBN",
            "Party Dress - Alt. Colors"} <= set(ergebnis["an_ebbn_vorher"])
    kleidung = ergebnis["kleidung"]
    assert "ebbn" in kleidung["Party Dress - Core"]
    assert kleidung["Party Dress - Alt. Colors"] == kleidung["Party Dress - Core"]
    from anvil.core import body_choice as C
    neu = C.switch({"Party Dress - Core", "Party Dress - Alt. Colors", "EBB-Körper"},
                   [("EBB-Körper", "ebb"), ("EBBN-Körper", "ebbn")], "EBBN-Körper",
                   {k: set(v) for k, v in kleidung.items()})
    assert {"Party Dress - Core", "Party Dress - Alt. Colors"} <= neu
    assert "Party Dress - Core" not in ergebnis["misfit_vorher"]
    assert "Party Dress - Core" in ergebnis["misfit_zusatz_aus"]
    assert ergebnis["wechsel_kern_aus"] == ["EBBN-Körper"]
    assert ergebnis["wechsel_zusatz_aus"] == ["EBBN-Körper"]
    assert ergebnis["wechsel_alt_gemerkt"] == sorted(["EBBN-Körper", "Party Dress - Core",
                                                      "Party Dress Mesh Replacer - EBBN",
                                                      "Party Dress - Alt. Colors"])
    assert ergebnis["wechsel_beide_aus"] == ["EBBN-Körper"]
    assert {"Party Dress - Core", "Party Dress Mesh Replacer - EBBN"} <= set(ergebnis["wechsel_zusatz_neu"])
    assert "Party Dress - Core" not in ergebnis["wechsel_zusatz_passt_nicht"]
    assert "Party Dress - Core" not in ergebnis["wechsel_zusatz_bleibt_aus"]
    # Der Zusatz kommt wieder nach ebbn, bleibt aber aus: seine Haupt-Mod ist dort aus
    assert "ebbn" not in ergebnis["zusatz_weg"]
    assert "ebbn" in ergebnis["zusatz_wieder"]
    assert "Party Dress Mesh Replacer - EBBN" not in ergebnis["an_ebbn"], ergebnis["an_ebbn"]


def test_frage_fenster_name_als_link_und_kopierbar():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import anvil.dialogs.wardrobe_addon_dialog as D
    geoeffnet = []
    alt = D.host_open_url
    D.host_open_url = lambda url, parent=None: geoeffnet.append(url) or True
    try:
        dlg = D.AddonAskDialog(None, [("Mesh <EBBN>", ["Kern"]), ("Ohne Seite", ["Kern"])],
                               {"Mesh <EBBN>": "https://www.nexusmods.com/cyberpunk2077/mods/5"})
        mit, ohne = dlg._namen["Mesh <EBBN>"], dlg._namen["Ohne Seite"]
        # Name bleibt lesbar (kein HTML aus dem Mod-Namen), Link führt zur Seite
        assert "Mesh &lt;EBBN&gt;</b></a>" in mit.text()
        # Echter Mausklick auf den angezeigten Namen öffnet die Seite
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        dlg.show()
        QTest.qWaitForWindowExposed(dlg)
        QTest.mouseClick(mit, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(5, mit.height() // 2))
        QApplication.processEvents()
        assert geoeffnet == ["https://www.nexusmods.com/cyberpunk2077/mods/5"]
        # Ohne Nexus-Seite: reiner Text
        assert "<a " not in ohne.text() and "<b>" in ohne.text() and ">Ohne Seite</span>" in ohne.text()
        # Beide Namen lassen sich markieren und kopieren
        for lab in (mit, ohne):
            assert lab.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
        dlg.deleteLater()
    finally:
        D.host_open_url = alt
