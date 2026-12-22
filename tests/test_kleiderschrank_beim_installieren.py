"""Kleidung kommt beim Installieren gleich in den Kleiderschrank.

Sicher Kleidung: ins Fach ihrer Art, in die Profile mit passendem Körper, an.
Nicht eindeutig: Anvil fragt. Keine Kleidung: bleibt in der Liste.
"""

from pathlib import Path

from anvil.core import wardrobe_new as N
from anvil.core.crash.order_rules import BODY_MESH

_TOP_YAML = "Items.MeinTop:\n  $base: Items.GenericInnerChestClothing\n"


def _mod(tmp_path: Path, name: str, archiv=True, yaml="", skript=False) -> Path:
    d = tmp_path / name
    d.mkdir()
    if archiv:
        (d / "archive" / "pc" / "mod").mkdir(parents=True)
        (d / "archive" / "pc" / "mod" / "x.archive").write_bytes(b"")
    if yaml:
        (d / "r6" / "tweaks").mkdir(parents=True)
        (d / "r6" / "tweaks" / "x.yaml").write_text(yaml, encoding="utf-8")
    if skript:
        (d / "r6" / "scripts").mkdir(parents=True, exist_ok=True)
        (d / "r6" / "scripts" / "x.reds").write_text("", encoding="utf-8")
    return d


def test_sicher_mit_yaml_und_koerper(tmp_path) -> None:
    d = _mod(tmp_path, "Mein Top", yaml=_TOP_YAML)
    assert N.judge(d, "Mein Top", ["mod\\top_ebb.mesh"], frozenset(), {"ebb"}) == (N.SURE, "top", "")


def test_sicher_aus_den_meshes(tmp_path) -> None:
    d = _mod(tmp_path, "Ohne Wort")
    pfade = [r"base\tarik\meshes\top\ebb_jack_top.mesh"]
    assert N.judge(d, "Ohne Wort", pfade, frozenset(), {"ebb"})[0] == N.SURE


def test_nur_am_namen_wird_gefragt(tmp_path) -> None:
    d = _mod(tmp_path, "Lederjacke Jacket")
    assert N.judge(d, "Lederjacke Jacket", [], frozenset(), {"ebb"}) == (N.ASK, "top", N.WHY_NAME)


def test_skripte_werden_gefragt(tmp_path) -> None:
    d = _mod(tmp_path, "Top mit Skript", yaml=_TOP_YAML, skript=True)
    assert N.judge(d, "Top mit Skript", [], frozenset(), {"ebb"}) == (N.ASK, "top", N.WHY_SCRIPTS)


def test_koerper_unbekannt_wird_gefragt(tmp_path) -> None:
    d = _mod(tmp_path, "Top", yaml=_TOP_YAML)
    assert N.judge(d, "Top", [], frozenset(), set()) == (N.ASK, "top", N.WHY_BODY)


def test_koerper_mod_ist_keine_kleidung(tmp_path) -> None:
    d = _mod(tmp_path, "Body Top", yaml=_TOP_YAML)
    for g in ("f", "m"):
        assert N.judge(d, "Body Top", [], frozenset({BODY_MESH[g]}), {"ebb"})[0] == N.NO


def test_nur_koerperteile_und_haare_sind_keine_kleidung(tmp_path) -> None:
    d = _mod(tmp_path, "Nipple Top Shapes")
    pfade = [r"base\characters\common\player_base_bodies\player_female_average\torso\t0_000_pwa.mesh",
             "base/characters/common/hair/hh_001.mesh"]
    assert N.judge(d, "Nipple Top Shapes", pfade, frozenset(), {"ebb"})[0] == N.NO
    # Kleidung daneben zählt
    pfade.append(r"base\mein\t1_001_pwa_top_ebb.mesh")
    assert N.judge(d, "Nipple Top Shapes", pfade, frozenset(), {"ebb"})[0] == N.SURE


def test_ohne_archiv_oder_ohne_art_keine_kleidung(tmp_path) -> None:
    ohne = _mod(tmp_path, "DE - Jacket Texte", archiv=False, yaml=_TOP_YAML)
    assert N.judge(ohne, "DE - Jacket Texte", [], frozenset(), {"ebb"})[0] == N.NO
    waffe = _mod(tmp_path, "Pistole Malorian")
    assert N.judge(waffe, "Pistole Malorian", [], frozenset(), set())[0] == N.NO


def test_check_new_liest_einmal(tmp_path) -> None:
    _mod(tmp_path, "Top EBB", yaml=_TOP_YAML)
    (tmp_path / "Top EBB" / "archive" / "pc" / "mod" / "x.xl").write_text("mod\\x_ebb.mesh\n")
    _mod(tmp_path, "Pistole")
    ergebnis, urteile = N.check_new(tmp_path, ["Top EBB", "Pistole"], None)
    assert set(ergebnis) == {"Top EBB", "Pistole"}
    assert urteile["Top EBB"] == (N.SURE, "top", "")
    assert urteile["Pistole"][0] == N.NO


_FENSTER = """
import json
from pathlib import Path
import anvil.core.wardrobe_scan as _S
_S.find_wolvenkit = lambda: None
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / "Cyberpunk2077.exe").write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
inst = im.create_instance(plugin, "Test")
mods = inst / ".mods"
prof = inst / ".profiles"
YAML = "Items.MeinTop:\\n  $base: Items.GenericInnerChestClothing\\n"
def neue_mod(n, yaml="", skript=False, nur_name=False):
    d = mods / n
    (d / "archive" / "pc" / "mod").mkdir(parents=True)
    (d / "archive" / "pc" / "mod" / "x.archive").write_bytes(b"")
    # Der Körper steht in den Dateien (wie ihn WolvenKit findet), nicht nur im Namen
    from anvil.core import wardrobe as _W
    koerper = _W.bodies_from_name(n) if nur_name is False else set()
    if koerper:
        (d / "archive" / "pc" / "mod" / "x.xl").write_text(
            "".join(f"mod\\\\x_{k}.mesh\\n" for k in sorted(koerper)), encoding="utf-8")
    if yaml:
        (d / "r6" / "tweaks").mkdir(parents=True)
        (d / "r6" / "tweaks" / "x.yaml").write_text(yaml, encoding="utf-8")
    if skript:
        (d / "r6" / "scripts").mkdir(parents=True, exist_ok=True)
        (d / "r6" / "scripts" / "x.reds").write_text("", encoding="utf-8")
reihe = ["Waffen_separator", "Pistole"]
for n in reihe:
    (mods / n).mkdir()
(prof / "modlist.txt").write_text("".join(f"+{n}\\n" for n in reihe), encoding="utf-8")
(prof / "Default").mkdir(exist_ok=True)
(prof / "Default" / "active_mods.json").write_text(json.dumps(reihe))
for p in ("ebb", "eve", "Sammlung"):
    (prof / p).mkdir()
    (prof / p / "active_mods.json").write_text("[]")
(prof / "Default" / "wardrobe.json").write_text(json.dumps(
    {"profile_bodies": {"ebb": "ebb", "eve": "eve"}}))
daten = im.load_instance("Test")
daten["separate_profiles"] = True
daten["use_main_profile"] = False
daten["use_wardrobe"] = True
im.save_instance("Test", daten)
im.set_current_instance("Test")
fenster.switch_instance("Test")
fenster._on_profile_changed("Default")
app.processEvents()
import time
def warten():
    ende = time.monotonic() + 20
    while ((getattr(fenster, "_wr_new_worker", None) is not None
            or getattr(fenster, "_wr_worker", None) is not None) and time.monotonic() < ende):
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
warten()
fenster._wardrobe_backup = lambda: ""
def installieren(*namen):
    # Wie der Installer: hinten in die Reihenfolge von Default, aus
    from anvil.core.mod_list_io import read_profile_modlist, write_profile_modlist
    order = read_profile_modlist(prof / "Default", prof)
    write_profile_modlist(prof / "Default", order + [n for n in namen if n not in order], prof)
    fenster._reload_mod_list()
    app.processEvents()
    fenster._wardrobe_after_install(list(namen))
    warten()
    app.processEvents()
def an(p):
    return sorted(n for n in json.loads((prof / p / "active_mods.json").read_text())
                  if not n.endswith("separator"))
def schrank():
    return json.loads((prof / "Default" / "wardrobe.json").read_text()).get("mods", {})
def wo(name):
    from anvil.core import mod_owners
    o = mod_owners.load_owners(prof)
    return sorted(mod_owners.profiles_of(name, o, mod_owners.load_also(prof, o))) if name in o else ["Default"]
gefragt = []
fenster._wardrobe_new_ask = lambda frage: gefragt.append(sorted(frage.items()))
"""


def test_sichere_kleidung_kommt_gleich_hinein(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
neue_mod("Neues Top EBB", yaml=YAML)
neue_mod("Pistole Zwei")
installieren("Neues Top EBB", "Pistole Zwei")
ergebnis["fach"] = schrank().get("Neues Top EBB")
ergebnis["wo"] = wo("Neues Top EBB")
ergebnis["an_ebb"] = "Neues Top EBB" in an("ebb")
ergebnis["an_eve"] = "Neues Top EBB" in an("eve")
ergebnis["pistole"] = "Pistole Zwei" in schrank()
ergebnis["gefragt"] = gefragt
""")
    assert ergebnis == {"fach": "Oberteile", "wo": ["ebb"], "an_ebb": True, "an_eve": False,
                        "pistole": False, "gefragt": []}


def test_nicht_eindeutig_wird_gefragt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
neue_mod("Lederjacke Jacket EBB")
neue_mod("Top ohne Koerper", yaml=YAML)
neue_mod("Top mit Skript EBB", yaml=YAML, skript=True)
installieren("Lederjacke Jacket EBB", "Top ohne Koerper", "Top mit Skript EBB")
ergebnis["gefragt"] = gefragt
ergebnis["schrank"] = sorted(schrank())
""")
    assert ergebnis == {"gefragt": [[
        ["Lederjacke Jacket EBB", ["ask", "top", "name"]],
        ["Top mit Skript EBB", ["ask", "top", "scripts"]],
        ["Top ohne Koerper", ["ask", "top", "body"]]]], "schrank": []}


def test_antworten_aus_dem_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
neue_mod("Top ohne Koerper", yaml=YAML)
neue_mod("Keine Kleidung Jacket")
from anvil.core.mod_list_io import read_profile_modlist, write_profile_modlist
write_profile_modlist(prof / "Default", read_profile_modlist(prof / "Default", prof)
                      + ["Top ohne Koerper", "Keine Kleidung Jacket"], prof)
fenster._reload_mod_list()
app.processEvents()
fenster._wardrobe_new_take({"Top ohne Koerper": ("Oberteile", {"eve"}),
                            "Keine Kleidung Jacket": ("", None)}, {})
warten()
ergebnis["fach"] = schrank().get("Top ohne Koerper")
ergebnis["wo"] = wo("Top ohne Koerper")
ergebnis["an_eve"] = "Top ohne Koerper" in an("eve")
ergebnis["nein"] = "Keine Kleidung Jacket" in schrank()
""")
    assert ergebnis == {"fach": "Oberteile", "wo": ["eve"], "an_eve": True, "nein": False}


def test_spiel_laeuft_wartet(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
fenster._game_running = True
neue_mod("Neues Top EBB", yaml=YAML)
installieren("Neues Top EBB")
ergebnis["waehrend"] = "Neues Top EBB" in schrank()
fenster._game_running = False
fenster._reload_mod_list()
app.processEvents()
warten()
ergebnis["danach"] = schrank().get("Neues Top EBB")
ergebnis["an_ebb"] = "Neues Top EBB" in an("ebb")
""")
    assert ergebnis == {"waehrend": False, "danach": "Oberteile", "an_ebb": True}


def test_ohne_kleiderschrank_passiert_nichts(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
daten = im.load_instance("Test")
daten["use_wardrobe"] = False
im.save_instance("Test", daten)
gestartet = []
fenster._wardrobe_new_next = lambda: gestartet.append(1)
neue_mod("Neues Top EBB", yaml=YAML)
installieren("Neues Top EBB")
ergebnis["drin"] = "Neues Top EBB" in schrank()
ergebnis["gestartet"] = gestartet
""")
    assert ergebnis == {"drin": False, "gestartet": []}


def test_im_profil_installiert_ist_dort_gleich_an(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from anvil.core import mod_owners
from anvil.core.mod_list_io import read_profile_modlist, write_profile_modlist
neue_mod("Neues Top EBB", yaml=YAML)
o = mod_owners.load_owners(prof)
o["Neues Top EBB"] = "ebb"
mod_owners.save_owners(prof, o)
write_profile_modlist(prof / "ebb", read_profile_modlist(prof / "ebb", prof) + ["Neues Top EBB"], prof)
fenster._on_profile_changed("ebb")
app.processEvents()
fenster._wardrobe_after_install(["Neues Top EBB"])
warten()
ergebnis["fach"] = schrank().get("Neues Top EBB")
ergebnis["an_ebb"] = "Neues Top EBB" in an("ebb")
""")
    assert ergebnis == {"fach": "Oberteile", "an_ebb": True}


def test_installer_meldet_nur_neue_ordner(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
import zipfile
import anvil._mainwindow.install as inst_mod
from anvil.dialogs.query_overwrite_dialog import OverwriteAction
from PySide6.QtWidgets import QDialog
neue_mod("Altes Top EBB", yaml=YAML)
quelle = Path.home() / "dl"
quelle.mkdir()
def archiv(name):
    pfad = quelle / f"{name}.zip"
    with zipfile.ZipFile(pfad, "w") as z:
        z.writestr("archive/pc/mod/x.archive", "")
        z.writestr("r6/tweaks/x.yaml", YAML)
    return pfad
class _Schnell:
    def __init__(self, variants, mod_name, parent, **_k):
        self._name = mod_name
    def exec(self):
        return QDialog.DialogCode.Accepted
    def mod_name(self):
        return self._name
    def category_id(self):
        return 0
class _Frage:
    def __init__(self, mod_name, parent=None, more_follow=False):
        pass
    def exec(self):
        return QDialog.DialogCode.Accepted
    def action(self):
        return OverwriteAction.REPLACE_ALL
inst_mod.QuickInstallDialog = _Schnell
inst_mod.QueryOverwriteDialog = _Frage
gemeldet = []
fenster._wardrobe_after_install = lambda namen: gemeldet.append(list(namen))
fenster._install_archives([archiv("Altes Top EBB"), archiv("Neues Top EBB")])
ergebnis["gemeldet"] = gemeldet
""")
    assert ergebnis == {"gemeldet": [["Neues Top EBB"]]}


def test_mitten_in_der_installation_wird_gewartet(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
neue_mod("Neues Top EBB", yaml=YAML)
fenster._install_depth = 1
installieren("Neues Top EBB")
ergebnis["waehrend"] = "Neues Top EBB" in schrank()
fenster._install_depth = 0
ende = time.monotonic() + 5
while "Neues Top EBB" not in schrank() and time.monotonic() < ende:
    app.processEvents()
    time.sleep(0.05)
ergebnis["danach"] = schrank().get("Neues Top EBB")
""")
    assert ergebnis == {"waehrend": False, "danach": "Oberteile"}


def test_sicherung_fehlgeschlagen_nichts_angeschaltet(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
fenster._wardrobe_backup = lambda: "Platte voll"
neue_mod("Neues Top EBB", yaml=YAML)
neue_mod("Lederjacke Jacket EBB")
installieren("Neues Top EBB", "Lederjacke Jacket EBB")
ergebnis["drin"] = "Neues Top EBB" in schrank()
ergebnis["an_ebb"] = "Neues Top EBB" in an("ebb")
ergebnis["wartet"] = sorted(fenster._wr_new_pending) == ["Lederjacke Jacket EBB", "Neues Top EBB"]
ergebnis["gefragt"] = len(gefragt)
fenster._wardrobe_backup = lambda: ""
fenster._reload_mod_list()
app.processEvents()
warten()
ergebnis["danach"] = schrank().get("Neues Top EBB")
""")
    assert ergebnis == {"drin": False, "an_ebb": False, "wartet": True, "gefragt": 0,
                        "danach": "Oberteile"}


def test_herausgenommen_kommt_nicht_wieder(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
neue_mod("Neues Top EBB", yaml=YAML)
installieren("Neues Top EBB")
fenster._wardrobe_take_out(["Neues Top EBB"])
app.processEvents()
warten()
fenster._reload_mod_list()
app.processEvents()
warten()
ergebnis["drin"] = "Neues Top EBB" in schrank()
""")
    assert ergebnis == {"drin": False}


def test_instanzwechsel_verwirft(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
fenster._game_running = True
neue_mod("Neues Top EBB", yaml=YAML)
installieren("Neues Top EBB")
ergebnis["wartet"] = bool(fenster._wr_new_pending)
fenster._wardrobe_instance_changed()
ergebnis["danach"] = fenster._wr_new_pending
""")
    assert ergebnis == {"wartet": True, "danach": {}}


def test_fenster_gibt_wahl_zurueck(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
from anvil.dialogs.wardrobe_ask_dialog import WardrobeAskDialog
dlg = WardrobeAskDialog(fenster, [("Top A", "body", "Oberteile", True, set()),
                                  ("Jacke B", "name", "", False, set()),
                                  ("Kleid C", "body_name", "Oberteile", True, {"ebb"})],
                        [("Oberteile", "Oberteile"), ("Hosen", "Hosen")], [("ebb", "EBB"), ("eve", "EVE")])
def wahl():
    return {k: [f, sorted(b) if b is not None else None] for k, (f, b) in dlg.choices().items()}
ergebnis["vorher"] = wahl()
ergebnis["knopf"] = dlg._knoepfe["Kleid C"].text()
dlg._koerper["Top A"] = {"ebb", "eve"}
dlg._koerper["Kleid C"] = set()
dlg._faecher["Jacke B"].setCurrentIndex(2)
ergebnis["nachher"] = wahl()
""")
    assert ergebnis == {
        # Unveränderter Vorschlag: None (bleibt, wie erkannt -- kein „von Hand“)
        "vorher": {"Top A": ["Oberteile", None], "Jacke B": ["", None], "Kleid C": ["Oberteile", None]},
        "knopf": "EBB",
        # Mehrere Körper; alle abgewählt heißt: unbekannt (leer, nicht der Vorschlag)
        "nachher": {"Top A": ["Oberteile", ["ebb", "eve"]], "Jacke B": ["Hosen", None],
                    "Kleid C": ["Oberteile", []]}}


def test_koerper_fenster_schiebeschalter(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
from PySide6.QtCore import Qt
from anvil.dialogs.wardrobe_ask_dialog import BodiesDialog
from anvil.widgets._mod_list.wardrobe import _SwitchDelegate
dlg = BodiesDialog(fenster, "Kleid", [("vanilla", "Vanilla"), ("ebb", "EBB"), ("lush", "Lush")], {"ebb"})
ergebnis["schalter"] = isinstance(dlg.tree.itemDelegateForColumn(0), _SwitchDelegate)
ergebnis["vorher"] = sorted(dlg.chosen())
dlg.tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Checked)
dlg.tree.topLevelItem(2).setCheckState(0, Qt.CheckState.Checked)
ergebnis["nachher"] = sorted(dlg.chosen())
""")
    # Alle Körper zur Wahl, auch nicht installierte (Lush), mehrere zugleich an
    assert ergebnis == {"schalter": True, "vorher": ["ebb"], "nachher": ["ebb", "lush", "vanilla"]}


def test_koerperteile_und_uebersetzungen(tmp_path) -> None:
    d = _mod(tmp_path, "Nipple Shapes", yaml=_TOP_YAML)
    pfade = [r"base\infrab\t0_000_pwa_nipples_ebb.mesh"]
    assert N.judge(d, "Nipple Shapes", pfade, frozenset(), {"ebb"}) == (N.ASK, "top", N.WHY_PARTS)
    ohne = _mod(tmp_path, "Nur Teile")
    assert N.judge(ohne, "Nur Teile", pfade, frozenset(), {"ebb"})[0] == N.NO
    de = _mod(tmp_path, "DE - Top Texte", yaml=_TOP_YAML)
    assert N.judge(de, "DE - Top Texte", [], frozenset(), {"ebb"})[0] == N.NO


def test_kein_passendes_profil_kein_dauerversuch(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
neue_mod("Neues Top Solo", yaml=YAML)
neue_mod("Lederjacke Jacket EBB")
installieren("Neues Top Solo", "Lederjacke Jacket EBB")
ergebnis["drin"] = "Neues Top Solo" in schrank()
ergebnis["gefragt"] = [[n for n, _u in f] for f in gefragt]
ergebnis["wartet"] = sorted(fenster._wr_new_pending)
""")
    assert ergebnis == {"drin": False, "gefragt": [["Lederjacke Jacket EBB"]], "wartet": []}


def test_nach_spielende_gleich_hinein(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
fenster._game_running = True
neue_mod("Neues Top EBB", yaml=YAML)
installieren("Neues Top EBB")
ergebnis["waehrend"] = "Neues Top EBB" in schrank()
fenster._unlock_ui(stopped=True)
app.processEvents()
warten()
ergebnis["danach"] = schrank().get("Neues Top EBB")
""")
    assert ergebnis == {"waehrend": False, "danach": "Oberteile"}


def test_sicherung_nur_einmal_und_einsetzen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
import anvil._mainwindow.wardrobe_install as WI
sicherungen, toasts, einsetzen, zaehler = [], [], [], []
fenster._wardrobe_backup = lambda: sicherungen.append(1) or ""
fenster._wr_backup_for = None
WI.Toast = lambda _p, text: toasts.append(text)
fenster._schedule_redeploy = lambda: einsetzen.append(1)
fenster._refresh_profile_counts = lambda: zaehler.append(1)
neue_mod("Neues Top EBB", yaml=YAML)
neue_mod("Neues Top Solo", yaml=YAML)
installieren("Neues Top EBB", "Neues Top Solo")
neue_mod("Zweites Top EBB", yaml=YAML)
installieren("Zweites Top EBB")
ergebnis["sicherungen"] = len(sicherungen)
ergebnis["toasts"] = toasts
ergebnis["einsetzen"] = len(einsetzen) >= 2 and len(zaehler) >= 2
ergebnis["solo"] = "Neues Top Solo" in schrank()
""")
    from anvil.core.translator import tr
    assert ergebnis == {"sicherungen": 1, "einsetzen": True, "solo": False,
                        "toasts": [tr("wardrobe.new_toast", count=1)] * 2}


def test_spiel_startet_waehrend_der_frage(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
import anvil.dialogs.wardrobe_ask_dialog as AD
from PySide6.QtWidgets import QDialog
class _Frage:
    def __init__(self, _p, zeilen, *_a, **_k):
        self._z = zeilen
    def exec(self):
        fenster._game_running = True
        return QDialog.DialogCode.Accepted
    def choices(self):
        return {z[0]: ("Oberteile", {"eve"}) for z in self._z}
    def deleteLater(self):
        pass
AD.WardrobeAskDialog = _Frage
del fenster._wardrobe_new_ask
neue_mod("Lederjacke Jacket EBB")
installieren("Lederjacke Jacket EBB")
ergebnis["drin"] = "Lederjacke Jacket EBB" in schrank()
ergebnis["wartet"] = sorted(fenster._wr_new_pending)
from anvil.core import wardrobe as W
ergebnis["koerper"] = "eve" in (W.read_cached(mods / "Lederjacke Jacket EBB")[0] or set())
""")
    # Die Antwort wird erst nach dem Spiel übernommen, auch der Körper
    assert ergebnis == {"drin": False, "wartet": ["Lederjacke Jacket EBB"], "koerper": False}


def test_antwort_bei_fehlgeschlagener_sicherung_wartet(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
fenster._wardrobe_backup = lambda: "Platte voll"
fenster._wr_backup_for = None
neue_mod("Top ohne Koerper", yaml=YAML)
frage = {"Top ohne Koerper": ("ask", "top", "body")}
fenster._wardrobe_new_take({"Top ohne Koerper": ("Oberteile", {"eve"})}, frage)
ergebnis["drin"] = "Top ohne Koerper" in schrank()
ergebnis["wartet"] = fenster._wr_new_pending
""")
    assert ergebnis == {"drin": False, "wartet": {"Top ohne Koerper": ["ask", "top", "body"]}}


def test_falsche_instanz_und_angehaltene_pruefung(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from PySide6.QtCore import QThread
from anvil.core import wardrobe_new as N
from anvil.core import wardrobe as W
neue_mod("Neues Top EBB", yaml=YAML)
W.write_cached(mods / "Neues Top EBB", {"ebb"}, W.SOURCE_MANUAL, "")
w = QThread()
fenster._wr_new_worker = w
fenster._wr_new_mods_dir = Path.home() / "anderswo"
fenster._wardrobe_new_done(w, {"Neues Top EBB": ({"ebb"}, "files", "x", "top")},
                           {"Neues Top EBB": (N.SURE, "top", "")})
ergebnis["pending"] = fenster._wr_new_pending
ergebnis["drin"] = "Neues Top EBB" in schrank()
class _Lang(QThread):
    def stop(self):
        pass
    def run(self):
        self.msleep(300)
lang = _Lang()
lang.start()
fenster._wr_new_worker = lang
fenster._wardrobe_new_stop(wait=False)
ergebnis["gemerkt"] = lang in fenster._wr_new_stopped
fenster._wardrobe_new_stop(wait=True)
ergebnis["fertig"] = not lang.isRunning()
""")
    assert ergebnis == {"pending": {}, "drin": False, "gemerkt": True, "fertig": True}


def test_im_profil_mit_fremdem_koerper_bleibt_aus(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from anvil.core import mod_owners
from anvil.core.mod_list_io import read_profile_modlist, write_profile_modlist
neue_mod("Neues Top EBB", yaml=YAML)
o = mod_owners.load_owners(prof)
o["Neues Top EBB"] = "eve"
mod_owners.save_owners(prof, o)
write_profile_modlist(prof / "eve", read_profile_modlist(prof / "eve", prof) + ["Neues Top EBB"], prof)
fenster._on_profile_changed("eve")
app.processEvents()
fenster._wardrobe_after_install(["Neues Top EBB"])
warten()
ergebnis["fach"] = schrank().get("Neues Top EBB")
ergebnis["an_eve"] = "Neues Top EBB" in an("eve")
""")
    assert ergebnis == {"fach": "Oberteile", "an_eve": False}


def test_offenes_fenster_wird_abgewartet(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from PySide6.QtWidgets import QDialog
dlg = QDialog(fenster)
dlg.setModal(True)
dlg.show()
app.processEvents()
neue_mod("Neues Top EBB", yaml=YAML)
installieren("Neues Top EBB")
ergebnis["offen"] = "Neues Top EBB" in schrank()
dlg.close()
ende = time.monotonic() + 5
while "Neues Top EBB" not in schrank() and time.monotonic() < ende:
    app.processEvents()
    time.sleep(0.05)
ergebnis["danach"] = schrank().get("Neues Top EBB")
""")
    assert ergebnis == {"offen": False, "danach": "Oberteile"}


def test_waehrend_des_spiels_einsortiert_bleibt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from anvil.core import wardrobe as W
fenster._game_running = True
neue_mod("Neues Top EBB", yaml=YAML)
installieren("Neues Top EBB")
s = fenster._wardrobe_settings()
s["mods"]["Neues Top EBB"] = "Hosen"
W.save_settings(prof, s)
fenster._game_running = False
fenster._wardrobe_new_apply()
warten()
ergebnis["fach"] = schrank().get("Neues Top EBB")
""")
    assert ergebnis == {"fach": "Hosen"}


def test_anschalten_nur_bei_passendem_koerper(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from anvil.core import mod_owners
from anvil.core import wardrobe as W
neue_mod("Neues Top EBB", yaml=YAML)
W.write_cached(mods / "Neues Top EBB", {"ebb"}, W.SOURCE_MANUAL, "")
o = mod_owners.load_owners(prof)
o["Neues Top EBB"] = "eve"
mod_owners.save_owners(prof, o)
fenster._wardrobe_switch_on(["Neues Top EBB"], fenster._wardrobe_settings())
ergebnis["an_eve"] = "Neues Top EBB" in an("eve")
o["Neues Top EBB"] = "ebb"
mod_owners.save_owners(prof, o)
fenster._wardrobe_switch_on(["Neues Top EBB"], fenster._wardrobe_settings())
ergebnis["an_ebb"] = "Neues Top EBB" in an("ebb")
""")
    assert ergebnis == {"an_eve": False, "an_ebb": True}


def test_koerperteil_mit_vorsilbe_und_ohne_archiv(tmp_path) -> None:
    d = _mod(tmp_path, "Nipple Top Shapes")
    assert N.judge(d, "Nipple Top Shapes", ["base/mod/ebb_t0_001_pwa_body.mesh"],
                   frozenset(), {"ebb"})[0] == N.NO
    ohne = _mod(tmp_path, "Jacke ohne Archiv", archiv=False, yaml=_TOP_YAML)
    assert N.judge(ohne, "Jacke ohne Archiv", [], frozenset(), {"ebb"})[0] == N.NO


def test_check_new_erkennt_koerper_mod(tmp_path, monkeypatch) -> None:
    _mod(tmp_path, "Body Top EBB", yaml=_TOP_YAML)
    # Die Prüfsummen der Archive verraten die Körper-Mod (auch ohne WolvenKit)
    monkeypatch.setattr(N.S, "_archive_hashes",
                        lambda d: [(a, frozenset({BODY_MESH["f"]})) for a in N.W.archives_of(d)])
    _ergebnis, urteile = N.check_new(tmp_path, ["Body Top EBB"], None)
    assert urteile["Body Top EBB"][0] == N.NO


def test_fenster_zeilen_und_abbrechen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
import anvil.dialogs.wardrobe_ask_dialog as AD
from PySide6.QtWidgets import QDialog
zeilen = []
ohne_koerper = []
seiten = {}
class _Frage:
    def __init__(self, _p, z, _g, _b, any_body=(), pages=None, **_k):
        zeilen.extend(z)
        ohne_koerper.extend(sorted(any_body))
        seiten.update(pages or {})
    def exec(self):
        return QDialog.DialogCode.Rejected
    def wants_removal(self):
        return True
    def choices(self):
        return {z[0]: ("Oberteile", None) for z in zeilen}
    def deleteLater(self):
        pass
AD.WardrobeAskDialog = _Frage
del fenster._wardrobe_new_ask
fenster._do_redeploy = lambda *a, **k: None
neue_mod("Top ohne Koerper", yaml=YAML)
neue_mod("Lederjacke Jacket EBB")
neue_mod("Lederstiefel Boots EBB")
# Mit Nexus-Nummer: der Name im Fenster wird ein Link zur Seite
(mods / "Lederjacke Jacket EBB" / "meta.ini").write_text("[General]\\nmodid=4711\\n")
# Nach dem Installieren ausgeblendeter Download
from anvil._mainwindow.helpers import _active_instance_paths
dl = _active_instance_paths(fenster).downloads
dl.mkdir(parents=True, exist_ok=True)
(dl / "top.zip").write_bytes(b"")
(dl / "top.zip.meta").write_text("[General]\\ninstallationFile=Top ohne Koerper\\ninstalled=true\\nremoved=true\\n")
(dl / "alt.zip").write_bytes(b"")
(dl / "alt.zip.meta").write_text("[General]\\ninstallationFile=Top ohne Koerper\\ninstalled=false\\nremoved=true\\n")
installieren("Top ohne Koerper", "Lederjacke Jacket EBB", "Lederstiefel Boots EBB")
ergebnis["meta"] = (dl / "top.zip.meta").read_text()
ergebnis["alt"] = (dl / "alt.zip.meta").read_text()
ergebnis["zeilen"] = [[n, g, f, k, sorted(v)] for n, g, f, k, v in zeilen]
ergebnis["ohne_koerper"] = ohne_koerper
ergebnis["drin"] = [n for n in ("Top ohne Koerper", "Lederjacke Jacket EBB") if n in schrank()]
ergebnis["wartet"] = fenster._wr_new_pending
ergebnis["ordner"] = [n for n in ("Top ohne Koerper", "Lederjacke Jacket EBB") if (mods / n).exists()]
from anvil.core.mod_list_io import read_profile_modlist
ergebnis["liste"] = [n for n in read_profile_modlist(prof / "Default", prof)
                     if n in ("Top ohne Koerper", "Lederjacke Jacket EBB")]
ergebnis["pistole"] = (mods / "Pistole").exists()
ergebnis["seiten"] = {n: u.rsplit("/mods/", 1)[-1] for n, u in seiten.items()}
""")
    # Nur die Mod mit Nexus-Nummer bekommt einen Link
    assert ergebnis.pop("seiten") == {"Lederjacke Jacket EBB": "4711"}
    # Abbrechen: nicht installieren -- die neuen Mods sind wieder weg, alte bleiben
    meta = ergebnis.pop("meta")
    # Ein selbst verstecktes, älteres Archiv bleibt versteckt
    assert "removed = true" in ergebnis.pop("alt")
    assert "installed = false" in meta and "removed" not in meta
    # Ohne WolvenKit ist der Körper nur geraten: er steht als Vorschlag im Fenster.
    # Im Schuh-Fach blendet das Fenster die Körperwahl aus
    assert ergebnis == {"zeilen": [["Lederjacke Jacket EBB", "name", "Oberteile", True, ["ebb"]],
                                   ["Lederstiefel Boots EBB", "name", "Schuhe", True, ["ebb"]],
                                   ["Top ohne Koerper", "body", "Oberteile", True, []]],
                        "ohne_koerper": ["Schuhe"],
                        "drin": [], "wartet": {}, "ordner": [], "liste": [], "pistole": True}


def test_fenster_nur_geschlossen_oder_mod_schon_an(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
import anvil.dialogs.wardrobe_ask_dialog as AD
from PySide6.QtWidgets import QDialog
entfernen = []
class _Frage:
    def __init__(self, _p, z, *_a, **_k):
        pass
    def exec(self):
        return QDialog.DialogCode.Rejected
    def wants_removal(self):
        return entfernen[-1]
    def choices(self):
        return {}
    def deleteLater(self):
        pass
AD.WardrobeAskDialog = _Frage
del fenster._wardrobe_new_ask
fenster._do_redeploy = lambda *a, **k: None
# Esc / Fenster-X: bleibt in der Liste
entfernen.append(False)
neue_mod("Top ohne Koerper", yaml=YAML)
installieren("Top ohne Koerper")
ergebnis["geschlossen"] = (mods / "Top ohne Koerper").exists()
# Abbrechen, aber inzwischen angeschaltet: behalten
entfernen.append(True)
neue_mod("Zweites Top", yaml=YAML)
(prof / "Default" / "active_mods.json").write_text(json.dumps(reihe + ["Zweites Top"]))
installieren("Zweites Top")
ergebnis["benutzt"] = (mods / "Zweites Top").exists()
""")
    assert ergebnis == {"geschlossen": True, "benutzt": True}


def test_abbrechen_fragt_nach(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
from PySide6.QtWidgets import QMessageBox
import anvil.dialogs.wardrobe_ask_dialog as AD
antworten = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
texte = []
def frage(_p, _t, text, *a, **k):
    texte.append(text)
    return antworten.pop(0)
AD.QMessageBox.question = staticmethod(frage)
dlg = AD.WardrobeAskDialog(fenster, [("Top A", "body", "Oberteile", True, set())],
                           [("Oberteile", "Oberteile")], [("ebb", "EBB")])
dlg.show()
dlg._cancel()
ergebnis["nein"] = [dlg.isVisible(), dlg.wants_removal()]
dlg._cancel()
ergebnis["ja"] = [dlg.isVisible(), dlg.wants_removal()]
dlg2 = AD.WardrobeAskDialog(fenster, [("Top A", "body", "Oberteile", True, set())],
                            [("Oberteile", "Oberteile")], [("ebb", "EBB")])
dlg2.show()
dlg2.reject()
ergebnis["esc"] = dlg2.wants_removal()
ergebnis["eine"] = texte[0] == tr("wardrobe.ask_remove_confirm_one")
""")
    # Eine Mod: eigener Satz (nicht „1 Mods“)
    assert ergebnis == {"nein": [True, False], "ja": [False, True], "esc": False, "eine": True}


def test_koerper_nur_am_namen_wird_gefragt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
import anvil.dialogs.wardrobe_ask_dialog as AD
from PySide6.QtWidgets import QDialog
zeilen = []
class _Frage:
    def __init__(self, _p, z, *_a, **_k):
        zeilen.extend(z)
    def exec(self):
        return QDialog.DialogCode.Accepted
    def choices(self):
        return {z[0]: ("Oberteile", {"ebb", "ebbp"}) for z in zeilen}
    def deleteLater(self):
        pass
AD.WardrobeAskDialog = _Frage
del fenster._wardrobe_new_ask
neue_mod("Vanilla Clothes - EBB PUSH ONLY", yaml=YAML, nur_name=True)
installieren("Vanilla Clothes - EBB PUSH ONLY")
ergebnis["zeilen"] = [[n, g, f, k, sorted(v)] for n, g, f, k, v in zeilen]
ergebnis["fach"] = schrank().get("Vanilla Clothes - EBB PUSH ONLY")
from anvil.core import wardrobe as W
tags, quelle, _s = W.read_cached(mods / "Vanilla Clothes - EBB PUSH ONLY")
ergebnis["koerper"] = [sorted(tags), quelle]
ergebnis["wo"] = wo("Vanilla Clothes - EBB PUSH ONLY")
""")
    # Nicht still einsortiert: gefragt, EBB (ohne Vanilla) vorgewählt; die Antwort gilt
    assert ergebnis == {"zeilen": [["Vanilla Clothes - EBB PUSH ONLY", "body_name", "Oberteile",
                                    True, ["ebb"]]],
                        "fach": "Oberteile", "koerper": [["ebb", "ebbp"], "manual"], "wo": ["ebb"]}


def test_waehrend_der_pruefung_installiert(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from anvil.core.mod_list_io import read_profile_modlist, write_profile_modlist
neue_mod("Neues Top EBB", yaml=YAML)
neue_mod("Zweites Top EBB", yaml=YAML)
write_profile_modlist(prof / "Default", read_profile_modlist(prof / "Default", prof)
                      + ["Neues Top EBB", "Zweites Top EBB"], prof)
fenster._reload_mod_list()
app.processEvents()
fenster._wardrobe_after_install(["Neues Top EBB"])
fenster._wardrobe_after_install(["Zweites Top EBB"])
warten()
ergebnis["drin"] = sorted(n for n in ("Neues Top EBB", "Zweites Top EBB") if n in schrank())
""")
    assert ergebnis == {"drin": ["Neues Top EBB", "Zweites Top EBB"]}


def test_antwort_ohne_passendes_profil_nicht_nochmal(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from anvil.core.mod_list_io import read_profile_modlist, write_profile_modlist
neue_mod("Neues Top Solo", yaml=YAML)
write_profile_modlist(prof / "Default", read_profile_modlist(prof / "Default", prof)
                      + ["Neues Top Solo"], prof)
fenster._reload_mod_list()
app.processEvents()
fenster._wardrobe_new_take({"Neues Top Solo": ("Oberteile", None)},
                           {"Neues Top Solo": ("ask", "top", "name")})
ergebnis["drin"] = "Neues Top Solo" in schrank()
ergebnis["wartet"] = fenster._wr_new_pending
""")
    assert ergebnis == {"drin": False, "wartet": {}}


def test_koerper_vor_dem_geschlecht() -> None:
    from anvil.core import wardrobe as W
    pfade = [r"veegee_tactical_pt2\mesh_stuff\tactical_pt2_suit_" + k + ".mesh"
             for k in ("angel_w", "base_body_m", "base_body_w", "ebb_w", "ebbp_w", "ebbprb_w",
                       "ebbrb_w", "gymfiend_m", "rb_w", "small")]
    assert W.bodies_from_meshes(pfade) == {"angel", "vanilla", "ebb", "ebbp", "ebbprb", "ebbrb", "rb"}
    # Wie bisher: Körper am Ende, „w“ davor
    assert W.bodies_from_meshes(["top_w_ebb.mesh", "top_w_big.mesh"]) == {"ebb", "big"}
    # Daneben ohne Körper: die Vanilla-Fassung -- in beiden Schreibweisen
    assert W.bodies_from_meshes(["top_w.mesh", "top_w_ebb.mesh"]) == {"ebb", "vanilla"}
    assert W.bodies_from_meshes(["suit_w.mesh", "suit_ebb_w.mesh"]) == {"ebb", "vanilla"}


def test_vanilla_clothes_ist_kein_koerper() -> None:
    from anvil.core import wardrobe as W
    assert W.bodies_from_name("Vanilla Clothes - EBB PUSH ONLY") == {"ebb"}
    assert W.bodies_from_name("Goth Dress - Vanilla") == {"vanilla"}


def test_koerper_kommt_spaeter_kleidung_wandert() -> None:
    from anvil.core import wardrobe as W
    # Noch kein Profil mit Lush: sie bleibt, wo sie liegt
    assert W.targets({"lush"}, True, {"Vanilla": "vanilla"}, {"Vanilla"}) == {"Vanilla"}
    # Lush kommt dazu: die Kleidung wird dorthin weitergereicht
    assert W.targets({"lush"}, True, {"Vanilla": "vanilla", "Lush": "lush"}, {"Vanilla"}) == {"Lush"}


def test_abbrechen_waehrend_das_spiel_startet(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
import anvil.dialogs.wardrobe_ask_dialog as AD
from PySide6.QtWidgets import QDialog
class _Frage:
    def __init__(self, *_a, **_k):
        pass
    def exec(self):
        fenster._game_running = True
        return QDialog.DialogCode.Rejected
    def wants_removal(self):
        return True
    def choices(self):
        return {}
    def deleteLater(self):
        pass
AD.WardrobeAskDialog = _Frage
del fenster._wardrobe_new_ask
neue_mod("Top ohne Koerper", yaml=YAML)
installieren("Top ohne Koerper")
ergebnis["da"] = (mods / "Top ohne Koerper").exists()
ergebnis["wartet"] = sorted(fenster._wr_new_pending)
""")
    # Läuft das Spiel, wird nichts gelöscht -- nach dem Spiel wird noch einmal gefragt
    assert ergebnis == {"da": True, "wartet": ["Top ohne Koerper"]}


def test_alle_koerper_abgewaehlt_ist_unbekannt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from anvil.core import wardrobe as W
neue_mod("Geraten EBB", yaml=YAML, nur_name=True)
W.write_cached(mods / "Geraten EBB", {"ebb"}, W.SOURCE_NAME_ONLY, W.signature(mods / "Geraten EBB"))
neue_mod("Geraten Zwei EBB", yaml=YAML, nur_name=True)
W.write_cached(mods / "Geraten Zwei EBB", {"ebb"}, W.SOURCE_NAME, W.signature(mods / "Geraten Zwei EBB"))
fenster._wardrobe_new_take({"Geraten EBB": ("Oberteile", set()),
                            "Geraten Zwei EBB": ("Oberteile", set())}, {})
ergebnis["ohne"] = [sorted(t) for t in [W.read_cached(mods / "Geraten EBB")[0]]] + [W.read_cached(mods / "Geraten EBB")[1]]
ergebnis["mit"] = [sorted(t) for t in [W.read_cached(mods / "Geraten Zwei EBB")[0]]] + [W.read_cached(mods / "Geraten Zwei EBB")[1]]
ergebnis["nachpruefen"] = W.needs_scan(mods / "Geraten EBB", True)
""")
    # Unbekannt statt „von Hand“; ohne WolvenKit Geprüftes wird später nachgeprüft
    assert ergebnis == {"ohne": [[], "name_only"], "mit": [[], "name"], "nachpruefen": True}


def test_download_meta_alle_passenden(tmp_path) -> None:
    from anvil.core import download_meta as D
    for n, text in (("a", "installationFile=Mod\ninstalled=true\nremoved=true\n"),
                    ("b", "installationFile=Mod\ninstalled=true\n"),
                    ("c", "installationFile=Andere\ninstalled=true\n")):
        (tmp_path / f"{n}.zip.meta").write_text("[General]\n" + text, encoding="utf-8")
    (tmp_path / "kaputt.zip.meta").write_bytes(b"\xff\xfe[General]\x00")
    D.rename_installed(tmp_path, "Mod", "Mod Neu")
    D.mark_not_installed(tmp_path, "Mod Neu", unhide=True)
    a = (tmp_path / "a.zip.meta").read_text(encoding="utf-8")
    b = (tmp_path / "b.zip.meta").read_text(encoding="utf-8")
    c = (tmp_path / "c.zip.meta").read_text(encoding="utf-8")
    # Beide umbenannt und zurückgesetzt (nicht nur die erste), die andere bleibt
    assert "Mod Neu" in a and "installed = false" in a and "removed" not in a
    assert "Mod Neu" in b and "installed = false" in b
    assert c == "[General]\ninstallationFile=Andere\ninstalled=true\n"
