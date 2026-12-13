"""Nexus-Collections: Link, Liste, Abgleich, Reihenfolge, FOMOD, Fenster, Ablauf."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from anvil.core.collection_plan import (
    InstalledMod,
    PLATZ_FAKTOR,
    anvil_order,
    build_plan,
    deploy_order,
    fomod_selection,
    needed_bytes,
)
from anvil.core.fomod_parser import FomodConfig, FomodGroup, FomodPlugin, FomodStep
from anvil.core.nexus_collections import CollectionError, parse_link, parse_manifest
from anvil.core.translator import tr


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _mod(name, mod_id, file_id, **extra):
    return {"name": name, "version": "1.0", "optional": extra.pop("optional", False),
            "domainName": "cyberpunk2077", "phase": extra.pop("phase", 0),
            "source": {"type": extra.pop("type", "nexus"), "modId": mod_id, "fileId": file_id,
                       "md5": f"md5-{name}", "fileSize": extra.pop("size", 1000),
                       "logicalFilename": name, "updatePolicy": "exact"}, **extra}


def _manifest(mods, rules=()):
    return {"info": {"name": "Test", "author": "Jemand", "domainName": "cyberpunk2077",
                     "installInstructions": "Erst A, dann B."},
            "mods": list(mods), "modRules": list(rules), "loadOrder": []}


def _regel(art, quelle, ziel):
    return {"type": art, "source": {"fileMD5": f"md5-{quelle}"},
            "reference": {"fileMD5": f"md5-{ziel}"}}


# ── Link ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text, erwartet", [
    ("nxm://cyberpunk2077/collections/iszwwe/revisions/12", ("cyberpunk2077", "iszwwe", 12)),
    ("https://www.nexusmods.com/games/cyberpunk2077/collections/iszwwe", ("cyberpunk2077", "iszwwe", None)),
    ("https://next.nexusmods.com/cyberpunk2077/collections/iszwwe?tab=mods", ("cyberpunk2077", "iszwwe", None)),
    ("https://www.nexusmods.com/games/skyrimspecialedition/collections/abc/revisions/3",
     ("skyrimspecialedition", "abc", 3)),
])
def test_link_wird_erkannt(text, erwartet):
    link = parse_link(text)
    assert (link.game, link.slug, link.revision) == erwartet


@pytest.mark.parametrize("text", [
    "", "nxm://cyberpunk2077/mods/1/files/2", "https://evilnexusmods.com/cyberpunk2077/collections/x",
    "https://www.nexusmods.com/games/cyberpunk2077/mods/5", "nxm://cyberpunk2077/collections/../x",
    "nxm://cyberpunk2077/collections/abc/revisions/0", "file:///etc/passwd",
])
def test_fremde_links_werden_abgelehnt(text):
    assert parse_link(text) is None


# ── Liste einlesen ───────────────────────────────────────────────────────

def test_liste_wird_eingelesen():
    daten = _manifest([
        _mod("A", 1, 11),
        _mod("B", 2, 22, optional=True, phase=2,
             choices={"type": "fomod", "options": [{"name": "S", "groups": []}]}),
        _mod("C", 0, 0, type="browse"),
        "kaputt",
    ], [_regel("before", "A", "B"), {"type": "after"}])
    c = parse_manifest(daten, {"revisionNumber": 4, "totalSize": "3000",
                               "collection": {"name": "Echt", "user": {"name": "Autor"}}})
    assert (c.name, c.author, c.revision, c.total_size) == ("Echt", "Autor", 4, 3000)
    assert [m.name for m in c.mods] == ["A", "B", "C"]
    assert c.mods[1].optional and c.mods[1].phase == 2 and c.mods[1].choices == [{"name": "S", "groups": []}]
    assert c.mods[2].source_type == "browse"
    assert len(c.rules) == 1 and c.instructions == "Erst A, dann B."
    assert not c.has_plugin_order


def test_plugin_reihenfolge_wird_gemeldet():
    daten = _manifest([_mod("A", 1, 11)])
    daten["loadOrder"] = [{"id": "a.esp"}]
    assert parse_manifest(daten).has_plugin_order


# ── Abgleich ─────────────────────────────────────────────────────────────

def test_vorhandenes_neues_und_handarbeit():
    daten = _manifest([_mod("A", 1, 11), _mod("B", 2, 22, optional=True), _mod("C", 3, 33),
                       _mod("D", 0, 0, type="direct"),
                       {**_mod("E", 5, 55), "patches": {"x": "y"}}])
    c = parse_manifest(daten)
    plan = build_plan(c, [InstalledMod("Mein A", 1, 11), InstalledMod("Altes C", 3, 30)])
    assert [(p.status, p.folder, p.selected) for p in plan] == [
        ("have", "Mein A", True), ("new", "", False), ("new", "", True),
        ("manual", "", False), ("manual", "", False)]


def test_platzbedarf_nur_fuer_gewaehlte_neue():
    c = parse_manifest(_manifest([_mod("A", 1, 11, size=100), _mod("B", 2, 22, size=50, optional=True),
                                  _mod("C", 3, 33, size=7)]))
    plan = build_plan(c, [InstalledMod("C", 3, 33)])
    # Archiv + Mod je Datei, dazu einmal die groesste zum Entpacken
    assert needed_bytes(plan) == 100 * PLATZ_FAKTOR + 100
    plan[1].selected = True
    assert needed_bytes(plan) == 150 * PLATZ_FAKTOR + 100
    from anvil.core.collection_plan import minimum_bytes
    assert minimum_bytes(plan) == 150


# ── Reihenfolge ──────────────────────────────────────────────────────────

def test_phase_und_platz_ohne_regeln():
    c = parse_manifest(_manifest([_mod("A", 1, 1, phase=1), _mod("B", 2, 2), _mod("C", 3, 3, phase=1)]))
    assert [c.mods[i].name for i in deploy_order(c)] == ["B", "A", "C"]
    # In Anvil gewinnt die oberste: also die zuletzt ausgebrachte zuerst
    assert [c.mods[i].name for i in anvil_order(c)] == ["C", "A", "B"]


def test_regeln_gehen_vor():
    c = parse_manifest(_manifest(
        [_mod("A", 1, 1), _mod("B", 2, 2), _mod("C", 3, 3)],
        [_regel("before", "C", "A"), _regel("after", "A", "B")]))
    reihe = [c.mods[i].name for i in deploy_order(c)]
    assert reihe.index("C") < reihe.index("A") and reihe.index("B") < reihe.index("A")
    assert [c.mods[i].name for i in anvil_order(c)][0] == "A"      # A gewinnt


def test_widerspruechliche_regeln_verlieren_keine_mod():
    c = parse_manifest(_manifest(
        [_mod("A", 1, 1), _mod("B", 2, 2), _mod("C", 3, 3)],
        [_regel("before", "A", "B"), _regel("before", "B", "A")]))
    assert sorted(deploy_order(c)) == [0, 1, 2]


# ── FOMOD ────────────────────────────────────────────────────────────────

def _plugin(name, flags=(), art="Optional"):
    return FomodPlugin(name=name, description="", image_path=None, files=[],
                       condition_flags=list(flags), type_name=art)


def _config():
    koerper = FomodStep("Body", [FomodGroup("Which body?", "SelectExactlyOne", [
        _plugin("Vanilla", [("body", "v")]), _plugin("EBB", [("body", "e")])])])
    nur_ebb = FomodStep("EBB extras", [FomodGroup("Extras", "SelectAny", [_plugin("Glow")])],
                        visible_conditions=[("body", "e")])
    farben = FomodStep("Colors", [
        FomodGroup("Pick", "SelectAny", [_plugin("Red"), _plugin("Blue")]),
        FomodGroup("Always", "SelectAll", [_plugin("Core"), _plugin("Core2")])])
    return FomodConfig(module_name="Kleid", module_image=None, required_files=[],
                       install_steps=[koerper, nur_ebb, farben], conditional_installs=[])


def _wahl(*schritte):
    return [{"name": s, "groups": [{"name": g, "choices": [{"name": c, "idx": 0} for c in cs]}
                                   for g, cs in gruppen]} for s, gruppen in schritte]


def test_fomod_auswahl_des_autors():
    ergebnis = fomod_selection(_config(), _wahl(
        ("Body", [("Which body?", ["vanilla"])]),
        ("Colors", [("Pick", ["Blue"]), ("Always", ["Core"])])))
    assert ergebnis is not None
    auswahl, plugins, flags = ergebnis
    assert auswahl == {0: {0: [0]}, 2: {0: [1], 1: [0, 1]}}
    assert [p.name for p in plugins] == ["Vanilla", "Blue", "Core", "Core2"]
    assert flags == {"body": "v"}


def test_fomod_versteckter_schritt_wird_mit_bedingung_sichtbar():
    ergebnis = fomod_selection(_config(), _wahl(
        ("Body", [("Which body?", ["EBB"])]), ("EBB extras", [("Extras", ["Glow"])]),
        ("Colors", [("Pick", [])])))
    assert ergebnis is not None and 1 in ergebnis[0]
    assert [p.name for p in ergebnis[1]] == ["EBB", "Glow", "Core", "Core2"]


@pytest.mark.parametrize("wahl", [
    _wahl(("Body", [("Which body?", ["Solo"])])),                      # gibt es nicht mehr
    _wahl(("Body", [("Which body?", ["Vanilla", "EBB"])])),             # zwei statt einer
    _wahl(("Body", [("Which body?", [])])),                             # Pflicht leer
    _wahl(("Body", [("Which body?", ["Vanilla"])]), ("Gone", [])),      # Schritt fehlt hier
    _wahl(("Body", [("Which body?", ["Vanilla"])]), ("EBB extras", [("Extras", ["Glow"])])),
])
def test_fomod_passt_nicht_dann_selbst_waehlen(wahl):
    assert fomod_selection(_config(), wahl) is None


def test_fomod_ohne_angabe_zur_pflichtgruppe():
    assert fomod_selection(_config(), _wahl(("Colors", [("Pick", ["Red"])]))) is None


# ── Fenster ──────────────────────────────────────────────────────────────

def _fenster(app, frei=10 ** 12, profile=("Default", "Vanilla"), plan_von=None):
    from anvil.dialogs.nexus_collection_dialog import NexusCollectionDialog
    c = parse_manifest(_manifest([_mod("A", 1, 1, size=10), _mod("B", 2, 2, optional=True, size=10),
                                  _mod("C", 3, 3), _mod("D", 0, 0, type="browse")]),
                       {"collection": {"name": "Vanilla"}})
    plan = build_plan(c, plan_von or [InstalledMod("Mein C", 3, 3)])
    return NexusCollectionDialog(None, c, plan, profiles=list(profile), current_profile="Vanilla",
                                 free_bytes=frei, separation=True)


def test_fenster_pflicht_an_optional_aus(app):
    d = _fenster(app)
    assert sorted(d.selected_indices()) == [0, 2]           # A + vorhandenes C
    assert d.target_profile() == "Vanilla 2"                # Name schon vergeben
    assert d._los.isEnabled()
    kopf_optional = d._liste.topLevelItem(1)
    from PySide6.QtCore import Qt
    kopf_optional.setCheckState(0, Qt.CheckState.Checked)
    assert sorted(d.selected_indices()) == [0, 1, 2]
    d.deleteLater()


def test_fenster_sperrt_ohne_platz_und_bei_vergebenem_namen(app):
    d = _fenster(app, frei=5)
    assert not d._los.isEnabled()
    d.deleteLater()
    d = _fenster(app)
    d._name.setText("vanilla")
    assert not d._los.isEnabled()
    d._aktuell.setChecked(True)
    assert d._los.isEnabled() and d.target_profile() is None
    d.deleteLater()


def test_fenster_ohne_eigenes_stylesheet():
    quelle = Path(__file__).parent.parent / "anvil" / "dialogs" / "nexus_collection_dialog.py"
    assert "setStyleSheet" not in quelle.read_text(encoding="utf-8")


def test_texte_in_allen_sprachen():
    locales = Path(__file__).parent.parent / "anvil" / "locales"
    de = json.loads((locales / "de.json").read_text(encoding="utf-8"))["collections"]
    for datei in locales.glob("*.json"):
        daten = json.loads(datei.read_text(encoding="utf-8"))
        assert set(daten["collections"]) == set(de), datei.name
        assert daten["menu"]["install_collection"], datei.name
    quelle = "".join(p.read_text(encoding="utf-8") for p in [
        *Path(__file__).parent.parent.joinpath("anvil").rglob("collection*.py"),
        Path(__file__).parent.parent / "anvil" / "core" / "nexus_collections.py",
        Path(__file__).parent.parent / "anvil" / "dialogs" / "nexus_collection_dialog.py"])
    import re
    benutzt = set(re.findall(r'"collections\.([a-z_]+)"', quelle))
    benutzt |= {f"section_{a}" for a in ("required", "optional", "have", "manual")}
    benutzt |= {"fomod"}
    assert benutzt <= set(de), benutzt - set(de)


def test_fehlermeldung_traegt_ihren_text():
    e = CollectionError("collections.err_network", reason="weg")
    assert e.key == "collections.err_network" and e.werte == {"reason": "weg"}


# ── Echtes Fenster ───────────────────────────────────────────────────────

_ECHT = """
import json, time, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from PySide6.QtCore import QEventLoop, QTimer
from anvil.core.mod_metadata import read_meta_ini
from anvil.core.nexus_collections import parse_manifest
from anvil.core.collection_plan import build_plan
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / ("Cyberpunk" + "2077" + ".exe")).write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
inst = im.create_instance(plugin, "Test")
mods = inst / ".mods"
for n, mid, fid in (("Vorhanden", 600, 61), ("Nur Vanilla", 601, 71)):
    (mods / n / "archive" / "pc" / "mod").mkdir(parents=True)
    (mods / n / "archive" / "pc" / "mod" / f"{n}.archive").write_text("alt")
    (mods / n / "meta.ini").write_text(f"[General]\\nmodid={mid}\\nfileid={fid}\\n")
(inst / ".profiles" / "modlist.txt").write_text("+Vorhanden\\n+Nur Vanilla\\n")
(inst / ".profiles" / "Default" / "active_mods.json").write_text(json.dumps(["Vorhanden", "Nur Vanilla"]))
(inst / ".profiles" / "Vanilla").mkdir()
(inst / ".profiles" / "Vanilla" / "active_mods.json").write_text("[]")
daten = im.load_instance("Test")
daten["separate_profiles"] = GETRENNT
im.save_instance("Test", daten)
im.set_current_instance("Test")
fenster.switch_instance("Test")
fenster._game_panel.is_game_running = lambda: False
app.processEvents()
if GETRENNT:
    from anvil.core import mod_owners
    from anvil._mainwindow.helpers import _active_instance_paths
    pd = _active_instance_paths(fenster).profiles
    mod_owners.save_owners(pd, {"Nur Vanilla": "Vanilla"}, known={"Vorhanden", "Nur Vanilla"})
    fenster._reload_mod_list()

XML = '''<config><moduleName>Kleid</moduleName><installSteps order="Explicit">
<installStep name="Body"><optionalFileGroups order="Explicit">
<group name="Which body?" type="SelectExactlyOne"><plugins order="Explicit">
<plugin name="Vanilla"><description>v</description><files><folder source="vanilla" destination="" priority="0"/></files><typeDescriptor><type name="Optional"/></typeDescriptor></plugin>
<plugin name="EBB"><description>e</description><files><folder source="ebb" destination="" priority="0"/></files><typeDescriptor><type name="Optional"/></typeDescriptor></plugin>
</plugins></group></optionalFileGroups></installStep></installSteps></config>'''

def m(name, mid, fid, **x):
    return {"name": name, "version": "1.0", "optional": x.get("optional", False), "phase": x.get("phase", 0),
            "source": {"type": x.get("type", "nexus"), "modId": mid, "fileId": fid, "md5": "md5-" + name,
                       "fileSize": 10, "logicalFilename": name}, **({"choices": x["choices"]} if "choices" in x else {})}
coll = parse_manifest({"info": {"name": "Meine Sammlung", "author": "X", "domainName": "cyberpunk2077"},
    "mods": [m("Alpha", 700, 1), m("Kleid", 701, 2, phase=1, choices={"type": "fomod", "options": [
                 {"name": "Body", "groups": [{"name": "Which body?", "choices": [{"name": "Vanilla", "idx": 0}]}]}]}),
             m("Vorhanden", 600, 61), m("Nur Vanilla", 601, 71), m("Extra", 702, 3, optional=True),
             m("Woanders", 0, 0, type="browse"), m("Skript", 703, 4)],
    "modRules": [{"type": "before", "source": {"fileMD5": "md5-Kleid"}, "reference": {"fileMD5": "md5-Alpha"}}]})

from anvil._mainwindow.helpers import _active_instance_paths
dl = _active_instance_paths(fenster).downloads
dl.mkdir(exist_ok=True)
dm = fenster._game_panel.download_manager()
GELADEN = []
VERHALTEN = globals().get("VERHALTEN", {})
def holen(link):
    GELADEN.append(link.mod_id)
    art = VERHALTEN.get(link.mod_id)
    if art in ("403", "429"):
        fenster._pending_nxm_links[(link.mod_id, link.file_id)] = {"nxm": link}
        text = "HTTP 403 Forbidden" if art == "403" else "HTTP 429 Rate Limit"
        tag = f"download_link:cyberpunk2077:{link.mod_id}:{link.file_id}"
        QTimer.singleShot(30, lambda: fenster._on_nexus_error(tag, text))
        return
    if art == "stop":
        QTimer.singleShot(30, lambda: fenster._coll_lauf.fenster.canceled.emit())
        return
    if art == "instanz":
        # Instanzwechsel, waehrend die Datei laedt
        QTimer.singleShot(30, fenster._collection_abort)
        return
    if art == "spiel":
        fenster._game_panel.is_game_running = lambda: True
    archiv = dl / f"mod-{link.mod_id}-{link.file_id}.zip"
    with zipfile.ZipFile(archiv, "w") as z:
        if link.mod_id == 703:
            z.writestr("fomod/script.cs", "class Script {}")
            z.writestr("a/archive/pc/mod/x.archive", "a")
        elif link.mod_id == 701:
            z.writestr("fomod/ModuleConfig.xml", XML)
            z.writestr("vanilla/archive/pc/mod/kleid.archive", "vanilla")
            z.writestr("ebb/archive/pc/mod/kleid.archive", "ebb")
        else:
            z.writestr(f"archive/pc/mod/m{link.mod_id}.archive", "neu")
    Path(str(archiv) + ".meta").write_text(f"[General]\\nmodID={link.mod_id}\\nfileID={link.file_id}\\nname=Nexus {link.mod_id}\\nversion=1.0\\n")
    nummer = 900 + link.mod_id
    dm._downloads[nummer] = SimpleNamespace(mod_id=link.mod_id, file_id=link.file_id, status="finished")
    def fertig():
        dm.download_started.emit(nummer)
        dm.download_finished.emit(nummer, str(archiv))
    QTimer.singleShot(30, fertig)
fenster._handle_nxm_link = holen
fenster._pending_nxm_links = getattr(fenster, "_pending_nxm_links", {})
if globals().get("LOKAL"):
    # Alpha liegt schon im Download-Ordner
    archiv = dl / "Alpha-700-1.zip"
    with zipfile.ZipFile(archiv, "w") as z:
        z.writestr("archive/pc/mod/m700.archive", "lokal")
    Path(str(archiv) + ".meta").write_text("[General]\\nmodID=700\\nfileID=1\\n")

if ZIEL is None:
    fenster._on_profile_changed("Vanilla")
if KAPUTT:
    echt = fenster._collection_install_archive
    def kaputt(archiv, mod, name):
        if mod.mod_id == 700:
            raise ValueError("kaputt")
        return echt(archiv, mod, name)
    fenster._collection_install_archive = kaputt
PLAENE = []
class Fenster:
    # Das Auswahlfenster: alles wie vorgeschlagen uebernehmen
    def __init__(self, parent, coll, plan, **k):
        self.plan = plan
        PLAENE.append(plan)
    def exec(self):
        return 1
    def selected_indices(self):
        return [p.index for p in self.plan if p.status == "have" or (p.status == "new" and p.selected)]
    def target_profile(self):
        return ZIEL
    def deleteLater(self):
        pass
abruf = SimpleNamespace(fehler=None, collection=coll, wait=lambda: None, deleteLater=lambda: None)
fenster._coll_abruf = abruf
fenster._coll_abruf_instanz = fenster._current_instance_path
with mock.patch("anvil._mainwindow.collections.QMessageBox"), \
        mock.patch("anvil.dialogs.nexus_collection_dialog.NexusCollectionDialog", Fenster):
    fenster._collection_fetched(abruf)
    ergebnis["plan"] = [(p.mod.name, p.status) for p in PLAENE[0]]
    schleife = QEventLoop()
    pruefer = QTimer()
    pruefer.timeout.connect(lambda: schleife.quit() if fenster._coll_lauf is None else None)
    pruefer.start(50)
    QTimer.singleShot(20000, schleife.quit)
    schleife.exec()
app.processEvents()
ergebnis["fertig"] = fenster._coll_lauf is None
ergebnis["profil"] = fenster._current_profile_path.name
p = fenster._current_profile_path
ordnung = read_profile_modlist(p, _active_instance_paths(fenster).profiles)
ergebnis["oben"] = ordnung[:8]
ergebnis["an"] = sorted(read_active_mods(p))
ergebnis["geladen"] = GELADEN
ergebnis["kleid"] = sorted(str(x.relative_to(mods / "Kleid")) for x in (mods / "Kleid").rglob("*") if x.is_file())
kleid = mods / "Kleid" / "archive" / "pc" / "mod" / "kleid.archive"
ergebnis["kleid_inhalt"] = kleid.read_text() if kleid.is_file() else ""
alpha = mods / "Alpha" / "archive" / "pc" / "mod" / "m700.archive"
ergebnis["alpha_inhalt"] = alpha.read_text() if alpha.is_file() else ""
meta = read_meta_ini(mods / "Alpha") if (mods / "Alpha").is_dir() else {}
ergebnis["meta"] = [meta.get(k) for k in ("modid", "fileid", "collection", "nexusName")]
rest = fenster._coll_rest_dlg
ergebnis["rest"] = rest.as_text() if rest is not None else ""
ergebnis["vanilla_unberuehrt"] = sorted(read_active_mods(_active_instance_paths(fenster).profiles / "Vanilla"))
ergebnis["default_an"] = sorted(read_active_mods(_active_instance_paths(fenster).profiles / "Default"))
ergebnis["neu_kopie"] = sorted(x.name for x in mods.iterdir() if x.name.startswith("Nur Vanilla"))
ergebnis["skript_da"] = (mods / "Skript").exists()
ergebnis["trenner_da"] = (mods / "Meine Sammlung_separator").is_dir()
# Nochmal versuchen nur im Profil der Collection
if rest is not None:
    fenster._on_profile_changed("Default")
    fenster._collection_rest_retry(["coll:6"])
    ergebnis["nochmal_anderes_profil"] = (fenster._coll_lauf is None,
                                          fenster.statusBar().currentMessage())
"""


def _echt(hauptfenster_prozess, getrennt, ziel="Sammlung", kaputt=False, verhalten=None, lokal=False,
          danach=""):
    return hauptfenster_prozess(f"GETRENNT = {getrennt}\nZIEL = {ziel!r}\nKAPUTT = {kaputt}\n"
                                f"VERHALTEN = {verhalten or {}!r}\nLOKAL = {lokal}\n" + _ECHT + danach)


@pytest.mark.parametrize("getrennt", [True, False])
def test_echtes_fenster_installiert_eine_collection(hauptfenster_prozess, getrennt):
    ergebnis = _echt(hauptfenster_prozess, getrennt)
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["profil"] == "Sammlung"
    # Kleid soll vor Alpha ausgebracht werden -- also gewinnt Alpha und steht oben.
    # Im neuen Profil kommen auch die vorhandenen Mods unter den Trenner.
    kopie = "Nur Vanilla (2)" if getrennt else "Nur Vanilla"
    oben = ergebnis["oben"]
    i = oben.index("Meine Sammlung_separator")
    assert oben[i:i + 5] == ["Meine Sammlung_separator", "Alpha", "Kleid", kopie, "Vorhanden"], oben
    # Davor nur, was schon ohne Trenner oben stand (hier die Mod von Vanilla)
    assert oben[:i] == ([] if not getrennt else ["Nur Vanilla"]), oben
    assert not ergebnis["skript_da"]
    assert "Skript" in ergebnis["rest"]
    zu, meldung = ergebnis["nochmal_anderes_profil"]
    assert zu and "Sammlung" in meldung
    assert ergebnis["kleid_inhalt"] == "vanilla"
    assert "fomod_choices.json" in ergebnis["kleid"]
    assert ergebnis["meta"] == ["700", "1", "Meine Sammlung", "Nexus 700"]
    assert "Woanders" in ergebnis["rest"] and "Extra" not in ergebnis["rest"]
    assert ergebnis["vanilla_unberuehrt"] == []
    # Default bleibt, wie es war (eine Mod von Vanilla ist dort ohnehin aus)
    assert ergebnis["default_an"] == (["Vorhanden"] if getrennt else ["Nur Vanilla", "Vorhanden"])
    for n in ("Meine Sammlung_separator", "Vorhanden"):
        assert n in ergebnis["an"], ergebnis["an"]
    # Neu geladene Mods kommen aus an -- einschalten entscheidet der Nutzer
    for n in ("Alpha", "Kleid", "Nur Vanilla (2)"):
        assert n not in ergebnis["an"], ergebnis["an"]
    if getrennt:
        # Gehoert einem anderen Profil: wird neu geladen statt geteilt
        assert dict(map(tuple, ergebnis["plan"]))["Nur Vanilla"] == "new"
        assert sorted(ergebnis["geladen"]) == [601, 700, 701, 703]
        assert ergebnis["neu_kopie"] == ["Nur Vanilla", "Nur Vanilla (2)"]
    else:
        assert sorted(ergebnis["geladen"]) == [700, 701, 703]
        assert "Nur Vanilla" in ergebnis["an"]


def test_echtes_fenster_ins_aktuelle_profil_nimmt_dessen_eigene_mods(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, True, ziel=None)
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["profil"] == "Vanilla"
    # Gehoert Vanilla selbst: wird benutzt, nicht doppelt geladen
    assert sorted(ergebnis["geladen"]) == [700, 701, 703]
    assert ergebnis["neu_kopie"] == ["Nur Vanilla"]
    assert "Nur Vanilla" in ergebnis["an"]
    # Deine Ordnung bleibt: nur die neuen Mods stehen unter dem Trenner, und der
    # zieht deine Mods ohne Trenner nicht unter sich
    assert ergebnis["oben"][:5] == ["Nur Vanilla", "Vorhanden", "Meine Sammlung_separator",
                                    "Alpha", "Kleid"], ergebnis["oben"]
    assert ergebnis["default_an"] == ["Vorhanden"]


def test_echtes_fenster_fehler_beim_installieren_haelt_nicht_an(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, kaputt=True)
    assert ergebnis["fertig"], ergebnis
    assert "Alpha" in ergebnis["rest"] and "kaputt" in ergebnis["rest"]
    assert ergebnis["kleid_inhalt"] == "vanilla"      # die naechste kam trotzdem dran


def test_abruf_beim_beenden_wird_abgewartet():
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collections import _CollectionsMixin
    abruf = mock.Mock()
    abruf.isRunning.return_value = True
    w = SimpleNamespace(_coll_abruf=abruf, _updates_stopped=[], statusBar=mock.Mock())
    w._collection_fetched = mock.Mock()
    _CollectionsMixin._collection_fetch_stop(w)
    assert w._coll_abruf is None and w._updates_stopped == [abruf]
    abruf.fertig.disconnect.assert_called_once()


def test_fomod_vorbelegung_nimmt_was_noch_passt():
    from anvil.core.collection_plan import fomod_prefill
    vor = fomod_prefill(_config(), _wahl(("Body", [("Which body?", ["Solo"])]),
                                         ("Colors", [("Pick", ["Blue", "Gelb"]), ("Weg", ["x"])])))
    assert vor == {2: {0: [1]}}


# Reihenfolge beim Laden (ohne Trennung): Alpha (700), Skript (703), dann Kleid (701, Phase 1)

def test_echtes_fenster_ohne_premium_haelt_nach_zwei_absagen_an(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, verhalten={700: "403", 703: "403"})
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["geladen"] == [700, 703]            # Kleid wird gar nicht erst angefragt
    assert tr("collections.stopped_premium") in ergebnis["rest"]
    assert "Alpha" in ergebnis["rest"] and "Kleid" in ergebnis["rest"]


def test_echtes_fenster_abfragelimit_haelt_sofort_an(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, verhalten={700: "429"})
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["geladen"] == [700]
    assert tr("collections.stopped_rate_limit") in ergebnis["rest"]


def test_echtes_fenster_anhalten_mittendrin(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, verhalten={703: "stop"})
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["geladen"] == [700, 703]
    assert ergebnis["alpha_inhalt"] == "neu" and ergebnis["kleid_inhalt"] == ""
    assert "Kleid" in ergebnis["rest"]


def test_echtes_fenster_nimmt_schon_geladene_archive(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, lokal=True)
    assert ergebnis["fertig"], ergebnis
    assert 700 not in ergebnis["geladen"]
    assert ergebnis["alpha_inhalt"] == "lokal"


# ── Echte Listen (gekuerzt, Namen ersetzt) ───────────────────────────────

_DATEN = Path(__file__).parent / "data"


@pytest.mark.parametrize("datei", ["collection_cet_essentials.json", "collection_auszug.json"])
def test_echte_listen(datei):
    c = parse_manifest(json.loads((_DATEN / datei).read_text(encoding="utf-8")))
    assert c.mods and all(m.mod_id > 0 and m.file_id > 0 for m in c.mods)
    plan = build_plan(c, [])
    assert {p.status for p in plan} <= {"new", "manual"}
    reihe = deploy_order(c)
    assert sorted(reihe) == list(range(len(c.mods)))
    platz = {idx: pos for pos, idx in enumerate(reihe)}
    from anvil.core.collection_plan import _finde
    for r in c.rules:
        q, z = _finde(c.mods, r.source), _finde(c.mods, r.reference)
        if q is None or z is None:
            continue
        frueh, spaet = (q, z) if r.kind == "before" else (z, q)
        assert platz[frueh] < platz[spaet], r


def test_echte_liste_mit_regeln_hat_regeln_und_fomod():
    c = parse_manifest(json.loads((_DATEN / "collection_auszug.json").read_text(encoding="utf-8")))
    assert len(c.rules) >= 5
    assert sum(1 for m in c.mods if m.choices) >= 2
    assert any(m.optional for m in c.mods)


# ── Kleinteile ───────────────────────────────────────────────────────────

def test_namen_ohne_steuerzeichen_und_nicht_zu_lang():
    from anvil.core.nexus_collections import clean_name
    assert clean_name("Bad\nName\x00 \t x", "f") == "Bad Name x"
    assert len(clean_name("x" * 500, "f")) == 120
    assert clean_name("\n\t", "Ersatz") == "Ersatz"
    c = parse_manifest(_manifest([{**_mod("A", 5, 1), "name": "Zeile\nzwei"}]),
                       {"collection": {"name": "Neu\nZeile"}})
    assert c.mods[0].name == "Zeile zwei" and c.name == "Neu Zeile"


def test_fomod_pflicht_optionen_kommen_immer_mit():
    pflicht = FomodStep("S", [FomodGroup("G", "SelectAny",
                                         [_plugin("Muss", art="Required"), _plugin("Kann")])])
    config = FomodConfig(module_name="x", module_image=None, required_files=[],
                         install_steps=[pflicht], conditional_installs=[])
    ergebnis = fomod_selection(config, _wahl(("S", [("G", ["Kann"])])))
    assert ergebnis is not None and sorted(ergebnis[0][0][0]) == [0, 1]


def test_platz_fuer_schon_geladene_archive_geringer():
    c = parse_manifest(_manifest([_mod("A", 1, 11, size=100)]))
    plan = build_plan(c, [])
    assert needed_bytes(plan, {(1, 11)}) == 100 * (PLATZ_FAKTOR - 1) + 100
    from anvil.core.collection_plan import minimum_bytes
    assert minimum_bytes(plan) == 100          # die Mod braucht ihren Platz trotzdem


def test_fenster_nur_hand_mods_laesst_installieren_zu(app):
    from anvil.dialogs.nexus_collection_dialog import NexusCollectionDialog
    c = parse_manifest(_manifest([_mod("D", 0, 0, type="browse")]))
    d = NexusCollectionDialog(None, c, build_plan(c, []), profiles=["Default"],
                              current_profile="Default", free_bytes=10 ** 9, separation=False)
    assert d._los.isEnabled()
    d.deleteLater()


def test_skyrim_und_fallout_noch_nicht():
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collections import _CollectionsMixin
    w = SimpleNamespace(_coll_lauf=None, _coll_abruf=None, _update_batch=None,
                        _current_instance_path=Path("/x"), _bg3_installer=None,
                        _current_plugin=SimpleNamespace(PRIMARY_PLUGINS=["Skyrim.esm"]),
                        _nexus_api=mock.Mock(), statusBar=mock.Mock())
    w._collection_busy = lambda: False
    w._collection_install_open = lambda: False
    with mock.patch("anvil._mainwindow.collections.QMessageBox") as box:
        _CollectionsMixin._collection_open_link(w, "nxm://skyrimspecialedition/collections/abc")
    assert box.information.call_args[0][2] == tr("collections.err_plugin_games")
    w._nexus_api.has_api_key.assert_not_called()


def test_verknuepfung_waehrend_einer_collection_abgelehnt():
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow import nexus
    w = SimpleNamespace(_update_batch=None, statusBar=mock.Mock(), show=mock.Mock(),
                        raise_=mock.Mock(), activateWindow=mock.Mock(),
                        instance_manager=mock.Mock(), switch_instance=mock.Mock())
    w.instance_manager.list_instances.return_value = [{"name": "Skyrim"}]
    w._collection_busy = lambda: True
    with mock.patch.object(nexus, "QTimer"):
        nexus._NexusMixin.launch_instance_shortcut(w, "Skyrim")
    w.switch_instance.assert_not_called()


def test_geteilte_mod_bleibt_im_ziel_an():
    """Ohne Trennung: eine aus Default geteilte, dort ausgeschaltete Mod bleibt im Ziel an."""
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collections import _CollectionsMixin
    from anvil.core.collection_plan import PlanItem
    reihe = []
    w = SimpleNamespace(_current_profile_path=Path("/p/Vanilla"), _log_panel=mock.Mock(),
                        _separation_on=lambda: False,
                        _body_allowed_on=lambda names, profil: list(names),
                        _after_own_toggle=lambda n, an: reihe.append(("toggle", list(n), an)),
                        _sync_all_profiles=lambda: reihe.append("sync") or set())
    item = PlanItem(parse_manifest(_manifest([_mod("M", 1, 1)])).mods[0], 0, "have", "M")
    with mock.patch("anvil._mainwindow.collections._active_instance_paths") as pfade, \
            mock.patch("anvil.core.mod_list_io.read_active_mods", return_value=set()), \
            mock.patch("anvil.core.mod_list_io.write_active_mods") as schreiben:
        pfade.return_value.profiles = Path("/p")
        _CollectionsMixin._collection_reuse(w, [item])
    assert schreiben.call_args[0][1] == {"M"}
    assert reihe == [("toggle", ["M"], True), "sync"]


@pytest.mark.parametrize("vorher, nachher", [
    (["Fremd", "A_separator", "x"], ["Fremd", "C_separator", "m1", "m2", "A_separator", "x"]),
    (["Fremd", "y"], ["Fremd", "y", "C_separator", "m1", "m2"]),
    (["m2", "C_separator", "z"], ["C_separator", "m1", "m2", "z"]),
])
def test_neuer_trenner_zieht_keine_fremden_mods_unter_sich(vorher, nachher, tmp_path):
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collection_install import _CollectionInstallMixin
    geschrieben = []
    w = SimpleNamespace(_current_profile_path=None)
    with mock.patch("anvil._mainwindow.collection_install._active_instance_paths") as pfade, \
            mock.patch("anvil._mainwindow.collection_install._read_order", return_value=list(vorher)), \
            mock.patch("anvil._mainwindow.collection_install._write_order",
                       side_effect=lambda _w, o: geschrieben.append(o)):
        pfade.return_value.mods = tmp_path
        _CollectionInstallMixin._collection_place(w, "C_separator", ["m1", "m2"])
    assert geschrieben == [nachher]


def test_fenster_aktuelles_profil_zaehlt_eigene_mods_nicht_mit(app):
    from anvil.dialogs.nexus_collection_dialog import NexusCollectionDialog
    c = parse_manifest(_manifest([_mod("A", 1, 1, size=100)]))
    plan = build_plan(c, [])
    d = NexusCollectionDialog(None, c, plan, profiles=["Default", "Vanilla"],
                              current_profile="Vanilla", free_bytes=10, separation=True,
                              own_current={0})
    assert not d._los.isEnabled()          # neues Profil: muss geladen werden, Platz fehlt
    d._aktuell.setChecked(True)
    assert d._los.isEnabled()              # aktuelles Profil: hat sie schon
    d.deleteLater()


def test_fenster_nennt_andere_fassungen(app):
    from PySide6.QtWidgets import QLabel
    from anvil.dialogs.nexus_collection_dialog import NexusCollectionDialog
    c = parse_manifest(_manifest([_mod("A", 1, 2)]))
    plan = build_plan(c, [InstalledMod("Altes A", 1, 1)])
    assert plan[0].status == "new" and plan[0].other == "Altes A"
    d = NexusCollectionDialog(None, c, plan, profiles=["Default"], current_profile="Default",
                              free_bytes=10 ** 9, separation=False)
    hinweis = next(l for l in d.findChildren(QLabel)
                   if tr("collections.note_other_version", count=1) in l.text())
    assert hinweis.isHidden()                  # neues Profil: dort ist die alte nicht an
    d._aktuell.setChecked(True)
    assert not hinweis.isHidden()
    assert "Altes A" in d._liste.topLevelItem(0).child(0).toolTip(1)
    d.deleteLater()


def test_abruf_ordner_bleibt_beim_aufraeumen_liegen():
    from anvil.core import temp_space
    ordner = temp_space.make_temp_dir("anvil_collection_")
    try:
        temp_space.hold(ordner)
        assert ordner not in temp_space.temp_entries()
        temp_space.release(ordner)
        assert ordner in temp_space.temp_entries()
    finally:
        temp_space.release(ordner)
        import shutil
        shutil.rmtree(ordner, ignore_errors=True)


def test_name_auf_separator_wird_kein_trenner():
    from anvil.core.nexus_collections import clean_name
    assert clean_name("Kleid_separator", "f") == "Kleid separator"
    assert clean_name("X_SEPARATOR", "f") == "X separator"


def test_alle_updates_warten_auf_die_collection():
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.updates_batch import _UpdatesBatchMixin
    w = SimpleNamespace(_nexus_api=mock.Mock(), _update_batch=None, _game_running=False,
                        _game_panel=mock.Mock(), statusBar=mock.Mock())
    w._game_panel.is_game_running.return_value = False
    w._updates_batch_count = lambda: 3
    w._collection_active = lambda: True
    assert not _UpdatesBatchMixin._updates_get_all_allowed(w)
    _UpdatesBatchMixin._updates_get_all(w)
    w.statusBar().showMessage.assert_called_with(tr("collections.busy"), 5000)


def test_echtes_fenster_instanzwechsel_mittendrin(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, verhalten={703: "instanz"}, danach="""
dm = fenster._game_panel.download_manager()
ergebnis["signale_weg"] = dm.receivers("2download_finished(int,QString)") >= 0
from PySide6.QtWidgets import QProgressDialog
ergebnis["fortschritt"] = [d.isVisible() for d in fenster.findChildren(QProgressDialog)]
""")
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["geladen"] == [700, 703]
    assert ergebnis["kleid_inhalt"] == ""            # nach dem Abbruch nichts mehr
    assert ergebnis["rest"] == ""                    # still, keine Liste
    assert not any(ergebnis["fortschritt"])


def test_echtes_fenster_spiel_startet_mittendrin(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, verhalten={703: "spiel"})
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["geladen"] == [700, 703]
    assert tr("collections.stopped_game") in ergebnis["rest"]
    assert ergebnis["kleid_inhalt"] == ""


def test_echtes_fenster_nochmal_versuchen_bis_zum_ende(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, verhalten={701: "429"}, danach="""
# Nutzer schaltet eine installierte Mod der Collection aus, dann Nochmal versuchen
from anvil.core.mod_list_io import write_active_mods
an = read_active_mods(p); an.add("Alpha"); write_active_mods(p, an)
fenster._on_profile_changed("Sammlung")
VERHALTEN.clear()
fenster._nexus_api.has_api_key = lambda: True
with mock.patch("anvil._mainwindow.collections.QMessageBox"):
    fenster._coll_rest_dlg._nochmal.click()
    schleife = QEventLoop()
    pruefer = QTimer()
    pruefer.timeout.connect(lambda: schleife.quit() if fenster._coll_lauf is None else None)
    pruefer.start(50)
    QTimer.singleShot(20000, schleife.quit)
    schleife.exec()
p = fenster._current_profile_path
ergebnis["nochmal_fertig"] = fenster._coll_lauf is None
ergebnis["nochmal_kleid"] = kleid.read_text() if kleid.is_file() else ""
ergebnis["nochmal_an"] = sorted(read_active_mods(p))
ergebnis["nochmal_oben"] = read_profile_modlist(p, _active_instance_paths(fenster).profiles)[:4]
ergebnis["nochmal_rest"] = fenster._coll_rest_dlg.as_text() if fenster._coll_rest_dlg else ""
""")
    assert ergebnis["fertig"] and ergebnis["nochmal_fertig"], ergebnis
    assert ergebnis["nochmal_kleid"] == "vanilla"
    assert "Kleid" not in ergebnis["nochmal_an"]          # neu geladen: bleibt aus
    assert "Alpha" in ergebnis["nochmal_an"]              # von dir eingeschaltet: bleibt an
    assert ergebnis["nochmal_oben"][:3] == ["Meine Sammlung_separator", "Alpha", "Kleid"]
    # Die Hand-Mod bleibt in der neuen Liste
    assert "Woanders" in ergebnis["nochmal_rest"]


def test_echtes_fenster_prozent_im_namen(hauptfenster_prozess):
    code = _ECHT.replace('m("Alpha", 700, 1)', 'm("100% Alpha", 700, 1)')
    ergebnis = hauptfenster_prozess("GETRENNT = False\nZIEL = 'Sammlung'\nKAPUTT = False\n"
                                    "VERHALTEN = {}\nLOKAL = False\n" + code + """
ergebnis["prozent"] = (mods / "100% Alpha").is_dir()
""")
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["prozent"]
    # Zaehlt als installiert und steht unter dem Trenner
    assert "100% Alpha" in ergebnis["oben"] and "100% Alpha" not in ergebnis["rest"]
    assert ergebnis["oben"].index("100% Alpha") > ergebnis["oben"].index("Meine Sammlung_separator")


def test_zweite_kopie_des_zielprofils_wird_gefunden():
    c = parse_manifest(_manifest([_mod("X", 1, 1)]))
    plan = build_plan(c, [InstalledMod("X", 1, 1), InstalledMod("X (2)", 1, 1)])
    assert plan[0].known_all == ["X", "X (2)"]
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collections import _CollectionsMixin
    w = SimpleNamespace(_separation_on=lambda: True)
    w._collection_reusable = lambda o, ziel=None: (o == "X (2)" and ziel == "A")
    with mock.patch("anvil._mainwindow.collections._active_instance_paths"), \
            mock.patch("anvil._mainwindow.collections.mod_owners") as owners:
        owners.owner_of.side_effect = lambda o, _b: "A" if o == "X (2)" else "B"
        assert _CollectionsMixin._collection_pick(w, plan[0].known_all, "A") == "X (2)"
        assert _CollectionsMixin._collection_pick(w, plan[0].known_all, None) is None


def test_fomod_assistent_zaehlt_verborgene_schritte_nicht(app, tmp_path):
    from PySide6.QtWidgets import QRadioButton
    from anvil.core.collection_plan import fomod_prefill
    from anvil.dialogs.fomod_dialog import FomodDialog
    s0 = FomodStep("Body", [FomodGroup("Body?", "SelectExactlyOne",
                                       [_plugin("Mit", [("f", "1")]), _plugin("Ohne", [("f", "0")])])])
    s1 = FomodStep("Extras", [FomodGroup("Extra", "SelectAny", [_plugin("Zusatz")])],
                   visible_conditions=[("f", "1")])
    cfg = FomodConfig(module_name="x", module_image=None, required_files=[],
                      install_steps=[s0, s1], conditional_installs=[])
    vor = fomod_prefill(cfg, _wahl(("Body", [("Body?", ["Mit"])]), ("Extras", [("Extra", ["Zusatz"])])))
    d = FomodDialog(cfg, tmp_path, previous_choices=vor)
    for _gi, knoepfe in d._option_widgets:
        for k in knoepfe:
            if isinstance(k, QRadioButton) and k.property("plugin_index") == 1:
                k.setChecked(True)
    assert [p.name for p in d.selected_plugins()] == ["Ohne"]
    assert d.flags() == {"f": "0"} and 1 not in d.step_selections()
    d.deleteLater()


def test_fenster_offen_gilt_als_beschaeftigt():
    from types import SimpleNamespace
    from anvil._mainwindow.collections import _CollectionsMixin
    w = SimpleNamespace(_coll_lauf=None, _coll_abruf=None, _coll_fenster_offen=True, _update_batch=None)
    w._collection_active = lambda: _CollectionsMixin._collection_active(w)
    assert _CollectionsMixin._collection_busy(w)


def test_rest_liste_der_collection_spricht_nicht_von_nexus(app):
    from anvil.dialogs.update_rest_dialog import RestItem, UpdateRestDialog
    d = UpdateRestDialog(None, "x", [RestItem("coll:1", "Hand", "", "1.0", "page", "Erst Patch A", direct=False)],
                         versions_only=True,
                         texts={"rest_section_page": "collections.rest_section_manual",
                                "rest_link": "collections.rest_link",
                                "rest_link_tip": "collections.rest_link_tip"})
    text = d.as_text()
    assert tr("collections.rest_section_manual") in text and "Erst Patch A" in text
    assert "→" not in text
    d.deleteLater()


def test_vorhandene_optionale_mod_ist_abwaehlbar(app):
    from anvil.dialogs.nexus_collection_dialog import NexusCollectionDialog
    c = parse_manifest(_manifest([_mod("O", 1, 1, optional=True), _mod("P", 2, 2)]))
    plan = build_plan(c, [InstalledMod("O", 1, 1), InstalledMod("P", 2, 2)])
    d = NexusCollectionDialog(None, c, plan, profiles=["Default"], current_profile="Default",
                              free_bytes=10 ** 9, separation=False)
    assert d.selected_indices() == [1]               # optionale vorhandene: aus
    from PySide6.QtCore import Qt
    d._liste.topLevelItem(0).child(0).setCheckState(0, Qt.CheckState.Checked)
    assert sorted(d.selected_indices()) == [0, 1]
    d.deleteLater()


def test_neues_profil_setzt_vorhandenen_trenner_neu_und_schaltet_nur_neue_an(tmp_path):
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collection_install import _CollectionInstallMixin
    geschrieben, an = [], []
    w = SimpleNamespace(_current_profile_path=tmp_path / "P")
    with mock.patch("anvil._mainwindow.collection_install._active_instance_paths") as pfade, \
            mock.patch("anvil._mainwindow.collection_install._read_order",
                       return_value=["Fremd", "A_separator", "x", "C_separator", "m1"]), \
            mock.patch("anvil._mainwindow.collection_install._write_order",
                       side_effect=lambda _w, o: geschrieben.append(o)), \
            mock.patch("anvil._mainwindow.collection_install.read_active_mods", return_value=set()), \
            mock.patch("anvil._mainwindow.collection_install.write_active_mods",
                       side_effect=lambda _p, a: an.append(set(a))):
        pfade.return_value.mods = tmp_path
        _CollectionInstallMixin._collection_place(w, "C_separator", ["m1", "m2"], ["m2"], fresh=True)
    assert geschrieben == [["Fremd", "C_separator", "m1", "m2", "A_separator", "x"]]
    assert an == [{"C_separator", "m2"}]                 # m1 bleibt, wie es war


def test_doppelt_gelistete_datei_steht_nur_einmal_im_block():
    from types import SimpleNamespace
    from anvil._mainwindow.collections import _CollectionsMixin
    lauf = SimpleNamespace(fertig_ordner={0: "X", 1: "Y", 2: "X"}, rang={0: 0, 1: 1, 2: 2})
    assert _CollectionsMixin._collection_folders(lauf) == ["X", "Y"]


def test_nexus_text_im_tooltip_ist_kein_html():
    from anvil.core.nexus_collections import plain_tooltip
    t = plain_tooltip('<img src="/etc/x"> erst\nPatch')
    assert "<img" not in t and "&lt;img" in t and "<br>" in t


def test_echtes_fenster_trenner_endung_nach_dem_bereinigen(hauptfenster_prozess):
    code = _ECHT.replace('m("Alpha", 700, 1)', 'm("Body:separator", 700, 1)')
    ergebnis = hauptfenster_prozess("GETRENNT = False\nZIEL = 'Sammlung'\nKAPUTT = False\n"
                                    "VERHALTEN = {}\nLOKAL = False\n" + code + """
ergebnis["ordner"] = sorted(x.name for x in mods.iterdir() if x.name.startswith("Body"))
""")
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["ordner"] == ["Body separator"]


def test_echtes_fenster_zaehlt_wiederverwendete(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, danach="""
ergebnis["wieder"] = fenster._coll_rest_lauf.wiederverwendet if fenster._coll_rest_lauf else -1
""")
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["wieder"] == 2                        # Vorhanden + Nur Vanilla


def test_echtes_fenster_nochmal_nach_handinstallation_keine_kopie(hauptfenster_prozess):
    ergebnis = _echt(hauptfenster_prozess, False, verhalten={701: "429"}, danach="""
# Nutzer folgt dem Hinweis: Datei selbst geladen und im Download-Reiter installiert
fenster._on_profile_changed("Sammlung")
(mods / "Kleid von Hand" / "archive").mkdir(parents=True)
(mods / "Kleid von Hand" / "meta.ini").write_text("[General]\\nmodid=701\\nfileid=2\\n")
from anvil.core.mod_list_io import write_active_mods
an = read_active_mods(fenster._current_profile_path); an.add("Kleid von Hand")
write_active_mods(fenster._current_profile_path, an)
fenster._reload_mod_list()
VERHALTEN.clear()
vorher = list(GELADEN)
fenster._nexus_api.has_api_key = lambda: True
with mock.patch("anvil._mainwindow.collections.QMessageBox"):
    fenster._coll_rest_dlg._nochmal.click()
    schleife = QEventLoop()
    pruefer = QTimer()
    pruefer.timeout.connect(lambda: schleife.quit() if fenster._coll_lauf is None else None)
    pruefer.start(50)
    QTimer.singleShot(20000, schleife.quit)
    schleife.exec()
p = fenster._current_profile_path
ergebnis["kopien"] = sorted(x.name for x in mods.iterdir() if x.name.startswith("Kleid"))
ergebnis["neu_geladen"] = GELADEN[len(vorher):]
ergebnis["block"] = read_profile_modlist(p, _active_instance_paths(fenster).profiles)[:4]
""")
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["kopien"] == ["Kleid von Hand"]
    assert 701 not in ergebnis["neu_geladen"]
    assert "Kleid von Hand" in ergebnis["block"]


def test_trenner_aus_anderem_profil_zaehlt_als_neuer_block(tmp_path):
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collection_install import _CollectionInstallMixin
    geschrieben = []
    w = SimpleNamespace(_current_profile_path=tmp_path / "B")
    with mock.patch("anvil._mainwindow.collection_install._active_instance_paths") as pfade, \
            mock.patch("anvil._mainwindow.collection_install._read_order",
                       return_value=["c1", "E_separator", "e1", "C_separator"]), \
            mock.patch("anvil._mainwindow.collection_install._write_order",
                       side_effect=lambda _w, o: geschrieben.append(o)), \
            mock.patch("anvil._mainwindow.collection_install.read_active_mods", return_value={"e1"}), \
            mock.patch("anvil._mainwindow.collection_install.write_active_mods"):
        pfade.return_value.mods = tmp_path
        _CollectionInstallMixin._collection_place(w, "C_separator", ["c2"])
    # Der Trenner stand in B nur aus und ganz unten (7d) -- also wie ein neuer Block
    assert geschrieben == [["c1", "C_separator", "c2", "E_separator", "e1"]]


def test_zaehlzeile_folgt_dem_ziel(app):
    from anvil.dialogs.nexus_collection_dialog import NexusCollectionDialog
    c = parse_manifest(_manifest([_mod("A", 1, 1, size=1), _mod("B", 2, 2, size=1)]))
    plan = build_plan(c, [])
    d = NexusCollectionDialog(None, c, plan, profiles=["Default", "V"], current_profile="V",
                              free_bytes=10 ** 9, separation=True, own_current={0})
    assert d._zahlen.text() == tr("collections.counts", total=2, new=2, have=0, manual=0)
    d._aktuell.setChecked(True)
    assert d._zahlen.text() == tr("collections.counts", total=2, new=1, have=1, manual=0)
    d.deleteLater()


def test_download_reiter_liest_prozent_im_namen(tmp_path):
    import zipfile
    from anvil.widgets._game_panel.helpers import _download_archive_record
    archiv = tmp_path / "m.zip"
    with zipfile.ZipFile(archiv, "w") as z:
        z.writestr("a.txt", "x")
    Path(str(archiv) + ".meta").write_text(
        "[General]\nname=100% Mod\ninstalled=true\ninstallationFile=100% Mod\n", encoding="utf-8")
    rec = _download_archive_record(archiv)
    assert rec[0] == "100% Mod" and rec[5] is True and rec[6] == "100% Mod"


def test_namensvorschlag_mit_prozent(tmp_path):
    from anvil.core.mod_installer import ModInstaller
    archiv = tmp_path / "lore-123-1-0.zip"
    archiv.write_bytes(b"")
    Path(str(archiv) + ".meta").write_text("[General]\nmodName=100% Lore Friendly\n", encoding="utf-8")
    _beste, namen = ModInstaller(tmp_path / "mods").suggest_names(archiv)
    assert "100% Lore Friendly" in namen


def test_echtes_fenster_doppelte_datei_nur_ein_ordner(hauptfenster_prozess):
    code = _ECHT.replace('m("Alpha", 700, 1)', 'm("Alpha", 700, 1), m("Alpha", 700, 1)')
    ergebnis = hauptfenster_prozess("GETRENNT = False\nZIEL = 'Sammlung'\nKAPUTT = False\n"
                                    "VERHALTEN = {}\nLOKAL = False\n" + code + """
ergebnis["alpha"] = sorted(x.name for x in mods.iterdir() if x.name.startswith("Alpha"))
""")
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["alpha"] == ["Alpha"]


@pytest.mark.parametrize("tiefe", [0, 1])
def test_collection_wartet_auf_laufende_installation(app, tiefe):
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collections import _CollectionsMixin
    leiste = mock.Mock()
    w = SimpleNamespace(_install_depth=tiefe, _collection_busy=lambda: False,
                        statusBar=lambda: leiste, _current_instance_path=None, _bg3_installer=None,
                        _log_panel=mock.Mock())
    w._collection_install_open = lambda: _CollectionsMixin._collection_install_open(w)
    with mock.patch("anvil._mainwindow.collections.QMessageBox") as box:
        _CollectionsMixin._collection_open_link(w, "https://www.nexusmods.com/games/cyberpunk2077/collections/abc123")
    if tiefe:
        leiste.showMessage.assert_called_once_with(tr("collections.busy_install"), 8000)
        box.information.assert_not_called()
        w._log_panel.add_log.assert_called_once()     # bleibt sichtbar, auch nach 8 s
    else:                       # ohne Installation geht es weiter (hier: keine Instanz)
        box.information.assert_called_once()


def test_abfrage_ergebnis_wartet_auf_offenen_dialog():
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.collections import _CollectionsMixin
    abruf = mock.Mock()
    offen = [True]
    w = SimpleNamespace(_coll_abruf=abruf)
    w._collection_install_open = lambda: offen[0]
    w._collection_fetched = lambda a: _CollectionsMixin._collection_fetched(w, a)
    with mock.patch("anvil._mainwindow.collections.QTimer") as uhr:
        _CollectionsMixin._collection_fetched(w, abruf)
    assert w._coll_abruf is abruf                 # nicht verworfen, Anvil bleibt beschaeftigt
    abruf.wait.assert_not_called()
    assert uhr.singleShot.call_args[0][0] == 3000


def test_version_kommt_aus_der_collection_nicht_vom_download(tmp_path):
    """Der Download kennt nur die neueste Fassung der Seite (4.13), die
    Collection legt aber eine aeltere Datei fest (4.7)."""
    from types import SimpleNamespace
    from anvil._mainwindow.collection_install import _CollectionInstallMixin
    from anvil.core.mod_metadata import read_meta_ini

    archiv = tmp_path / "Zenitex-10090-4-7.zip"
    archiv.write_bytes(b"")
    Path(str(archiv) + ".meta").write_text(
        "[General]\nmodID=10090\nfileID=141023\nversion=4.13\n", encoding="utf-8")
    ordner = tmp_path / "Zenitex"
    ordner.mkdir()
    w = SimpleNamespace(_updates_slug=lambda: "cyberpunk2077")
    mod = SimpleNamespace(mod_id=10090, file_id=141023, version="4.7")
    _CollectionInstallMixin._collection_write_meta(w, ordner, archiv, mod, "C")
    meta = read_meta_ini(ordner)
    assert meta["version"] == "4.7"
    assert meta["newestVersion"] == "4.7"


def test_version_ohne_angabe_der_collection_nimmt_den_download(tmp_path):
    from types import SimpleNamespace
    from anvil._mainwindow.collection_install import _CollectionInstallMixin
    from anvil.core.mod_metadata import read_meta_ini

    archiv = tmp_path / "x.zip"
    archiv.write_bytes(b"")
    Path(str(archiv) + ".meta").write_text("[General]\nversion=2.0\n", encoding="utf-8")
    ordner = tmp_path / "X"
    ordner.mkdir()
    w = SimpleNamespace(_updates_slug=lambda: "")
    mod = SimpleNamespace(mod_id=1, file_id=2, version="")
    _CollectionInstallMixin._collection_write_meta(w, ordner, archiv, mod, "C")
    assert read_meta_ini(ordner)["version"] == "2.0"
