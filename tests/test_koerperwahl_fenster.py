"""Körperwahl im echten Fenster: Sperre, Wechsel, Fenster beim Profilklick."""

_INSTANZ = """
import json
from pathlib import Path
import anvil.core.wardrobe_scan as _S
_S.find_wolvenkit = lambda: None
from PySide6.QtWidgets import QMessageBox, QDialog
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
import anvil._mainwindow.body_choice as BC
toasts = []
BC.Toast = lambda parent, text, *a, **k: toasts.append(text)
from anvil.dialogs.body_choice_dialog import BodyChoiceDialog
fenster_auf = []
def _exec(self):
    fenster_auf.append((self.chosen(), self.wanted()))
    return QDialog.DialogCode.Rejected
BodyChoiceDialog.exec = _exec
from anvil.core.crash.order_rules import BODY_MESH
RUMPF = BODY_MESH["f"]
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / "Cyberpunk2077.exe").write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
inst = im.create_instance(plugin, "Test")
mods = inst / ".mods"
koerper_mods = ["Hyst EBB", "Hyst EBB RB", "Solo Body", "Haut A", "Haut B", "Tattoo"]
kleidung = ["Rock EBB", "Rock RB", "Kleid beide"]
reihe = (["Koerper_separator"] + koerper_mods + ["Kleidung_separator"] + kleidung
         + ["Waffen_separator", "Pistole"])
for n in reihe:
    (mods / n).mkdir()
for n in ("Koerper_separator", "Kleidung_separator", "Waffen_separator"):
    (mods / n / "meta.ini").write_text("[General]\\n", encoding="utf-8")
def koerper(n, tags):
    (mods / n / "meta.ini").write_text(
        f"[General]\\nwardrobeBodies={tags}\\nwardrobeSource=manual\\nwardrobeSig=\\n", encoding="utf-8")
koerper("Rock EBB", "ebb")
koerper("Rock RB", "ebbrb")
koerper("Kleid beide", "ebb,ebbrb")
archive = {"Hyst EBB": {RUMPF, 1, 2}, "Hyst EBB RB": {RUMPF, 1, 2}, "Solo Body": {RUMPF, 1},
           "Haut A": {1, 50}, "Haut B": {1, 51}, "Tattoo": {2, 60}}
fenster._body_archives = lambda: (lambda n: {"x.archive": archive[n]} if n in archive else {})
prof = inst / ".profiles"
(prof / "modlist.txt").write_text("".join(f"+{n}\\n" for n in reihe), encoding="utf-8")
(prof / "Default").mkdir(exist_ok=True)
(prof / "Default" / "active_mods.json").write_text(json.dumps(reihe))
for p in ("lx", "solo"):
    (prof / p).mkdir()
    (prof / p / "active_mods.json").write_text("[]")
# Die Kleidung ist aus Default in lx geteilt (wie bei Marc)
(prof / "Default" / "shared_mods.json").write_text(json.dumps(
    {"separators": {"Kleidung_separator": ["lx"]}}))
daten = im.load_instance("Test")
daten["separate_profiles"] = True
daten["use_wardrobe"] = True
im.save_instance("Test", daten)
im.set_current_instance("Test")
fenster.switch_instance("Test")
fenster._on_profile_changed("Default")
app.processEvents()
import time
def warten():
    ende = time.monotonic() + 20
    while getattr(fenster, "_wr_worker", None) is not None and time.monotonic() < ende:
        app.processEvents()
        time.sleep(0.02)
    for _ in range(5):
        app.processEvents()
warten()
fenster._wardrobe_backup = lambda: ""
log = []
_alt_log = fenster._log_panel.add_log
fenster._log_panel.add_log = lambda art, text: (log.append(text), _alt_log(art, text))
def zeile(name):
    rows = fenster._mod_list_view.source_model()._rows
    return next(i for i, r in enumerate(rows) if r.folder_name == name)
def an(p):
    return sorted(n for n in json.loads((prof / p / "active_mods.json").read_text())
                  if not n.endswith("separator"))
def wo(name):
    from anvil.core import mod_owners
    o = mod_owners.load_owners(prof)
    return sorted(mod_owners.profiles_of(name, o, mod_owners.load_also(prof, o))) if name in o else ["Default"]
def gehe(p):
    fenster._on_profile_changed(p)
    warten()
"""


def test_koerper_wechseln_und_sperre(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
# Körper + Haut nach lx, Solo nach solo
fenster._ctx_move_to_profile([zeile(n) for n in ("Hyst EBB", "Hyst EBB RB", "Haut A", "Haut B", "Tattoo")], "lx")
warten()
fenster._ctx_move_to_profile([zeile("Solo Body")], "solo")
warten()
ergebnis["wo"] = {n: wo(n) for n in ("Hyst EBB", "Hyst EBB RB", "Solo Body", "Haut A")}
# Sperre: Solo in lx (Hyst) -- verschieben geht nicht
gehe("solo")
toasts.clear()
fenster._ctx_move_to_profile([zeile("Solo Body")], "lx")
warten()
ergebnis["solo_gesperrt"] = wo("Solo Body")
ergebnis["toast_sperre"] = list(toasts)
# lx: EBB an, Haut A an, Kleidung (noch aus Default) an -- auch Rock RB
(prof / "lx" / "active_mods.json").write_text(json.dumps(["Hyst EBB", "Haut A"] + kleidung))
gehe("lx")
# Kleidung in den Kleiderschrank: alle drei passen zu einem Körper von lx
gehe("Default")
fenster._wardrobe_put_separator("Kleidung_separator")
warten()
ergebnis["kleidung_wo"] = {n: wo(n) for n in kleidung}
ergebnis["lx_start"] = an("lx")
# Wechsel auf EBB RB, im Fenster Haut B gewählt
ergebnis["wechsel"] = fenster._body_apply("lx", "Hyst EBB RB", {"Haut A": False, "Haut B": True})
warten()
ergebnis["lx_rb"] = an("lx")
# Zurück: wie es für EBB war
fenster._body_apply("lx", "Hyst EBB")
warten()
ergebnis["lx_ebb"] = an("lx")
gemerkt = json.loads((prof / "Default" / "wardrobe.json").read_text())["choices"]["lx"]
ergebnis["gemerkt_rb"] = gemerkt["Hyst EBB RB"]
# In der Liste angeschaltet: wie ein Wechsel
gehe("lx")
fenster._on_mod_toggled(zeile("Hyst EBB RB"), True)
warten()
ergebnis["lx_liste"] = an("lx")
# Solo von Hand in lx gelegt: anschalten gesperrt
from anvil.core import mod_owners
mod_owners.set_profiles(prof, "Solo Body", {"solo", "lx"})
gehe("lx")
toasts.clear()
fenster._on_mod_toggled(zeile("Solo Body"), True)
warten()
ergebnis["solo_an"] = "Solo Body" in an("lx")
ergebnis["toast_an"] = len(toasts)
fenster._ctx_enable_selected([zeile("Solo Body")], True)
warten()
ergebnis["solo_an_sammel"] = "Solo Body" in an("lx")
# Schon gemischt im Profil (wie Vanilla mit EVB + VHD): ist Solo aus, darf EBB an/aus
gehe("lx")
fenster._on_mod_toggled(zeile("Hyst EBB RB"), False)
warten()
fenster._on_mod_toggled(zeile("Hyst EBB RB"), True)
warten()
ergebnis["gemischt_an"] = "Hyst EBB RB" in an("lx")
mod_owners.set_profiles(prof, "Solo Body", {"solo"})
# Beide Körper auf einmal an: an bleibt der oberste
gehe("lx")
fenster._ctx_enable_selected([zeile("Hyst EBB"), zeile("Hyst EBB RB")], True)
warten()
ergebnis["beide_an"] = [n for n in an("lx") if n.startswith("Hyst")]
# Geteilter Körper aus Default ist an: Wechsel abgelehnt (sonst zwei an)
o = mod_owners.load_owners(prof)
o.pop("Hyst EBB", None)
mod_owners.save_owners(prof, o)
from anvil.core import shared_mods
geteilt = shared_mods.load_shared(prof)
geteilt.set_targets("Hyst EBB", ["lx"])
shared_mods.save_shared(prof, geteilt)
# Default ist der Hauptschalter für Geteiltes
dflt = json.loads((prof / "Default" / "active_mods.json").read_text())
(prof / "Default" / "active_mods.json").write_text(json.dumps(dflt + ["Hyst EBB"]))
(prof / "lx" / "active_mods.json").write_text(json.dumps(an("lx") + ["Hyst EBB"]))
toasts.clear()
ergebnis["geteilt_wechsel"] = fenster._body_apply("lx", "Hyst EBB RB")
ergebnis["geteilt_toast"] = [t for t in toasts if "Default" in t]
ergebnis["geteilt_an"] = [n for n in an("lx") if n.startswith("Hyst")]
# Über die Liste angeschaltet: wird zurückgenommen
gehe("lx")
toasts.clear()
fenster._on_mod_toggled(zeile("Hyst EBB RB"), True)
warten()
ergebnis["geteilt_liste"] = [n for n in an("lx") if n.startswith("Hyst")]
ergebnis["geteilt_liste_toast"] = len([t for t in toasts if "Default" in t])
# Gesammelt angeschaltet (Haut + eigener Körper): eigener Körper geht wieder aus
fenster._ctx_enable_selected([zeile("Hyst EBB RB"), zeile("Haut B")], True)
warten()
ergebnis["geteilt_sammel"] = [n for n in an("lx") if n.startswith("Hyst")]
fenster._on_mod_toggled(zeile("Haut B"), False)
warten()
# Geteilter Körper in Default aus: eigener bleibt an; in Default an: eigener geht aus
gehe("Default")
(prof / "lx" / "active_mods.json").write_text(json.dumps(an("lx") + ["Hyst EBB RB"]))
fenster._on_mod_toggled(zeile("Hyst EBB"), False)
warten()
ergebnis["hineingeteilt_aus"] = [n for n in an("lx") if n.startswith("Hyst")]
fenster._on_mod_toggled(zeile("Hyst EBB"), True)
warten()
ergebnis["hineingeteilt"] = [n for n in an("lx") if n.startswith("Hyst")]
geteilt.set_targets("Hyst EBB", [])
shared_mods.save_shared(prof, geteilt)
o = mod_owners.load_owners(prof)
o["Hyst EBB"] = "lx"
mod_owners.save_owners(prof, o)
# Fenster beim Klick aufs Profil (zwei Körper) -- nicht bei solo (einer)
fenster_auf.clear()
fenster._body_choice_on_profile("lx")
fenster._body_choice_on_profile("solo")
warten()
ergebnis["fenster"] = fenster_auf[:]
# Gekoppelt mit Default: nur über den Kleiderschrank
fenster._coupled_profile = lambda: "lx"
fenster_auf.clear()
fenster._body_choice_on_profile("lx")
warten()
ergebnis["fenster_gekoppelt"] = len(fenster_auf)
gehe("Default")
fenster._mod_list_view.wardrobe.choose_body.click()
warten()
ergebnis["fenster_knopf"] = len(fenster_auf)
""")
    assert ergebnis["wo"] == {"Hyst EBB": ["lx"], "Hyst EBB RB": ["lx"],
                              "Solo Body": ["solo"], "Haut A": ["lx"]}
    assert ergebnis["solo_gesperrt"] == ["solo"]
    assert len(ergebnis["toast_sperre"]) == 1 and "lx" in ergebnis["toast_sperre"][0]
    assert ergebnis["kleidung_wo"] == {"Rock EBB": ["lx"], "Rock RB": ["lx"], "Kleid beide": ["lx"]}
    # Nur, was zum eingeschalteten Körper passt, ist an
    assert ergebnis["lx_start"] == ["Haut A", "Hyst EBB", "Kleid beide", "Rock EBB"]
    assert ergebnis["wechsel"] is True
    assert ergebnis["lx_rb"] == ["Haut B", "Hyst EBB RB", "Kleid beide", "Rock RB"]
    assert ergebnis["lx_ebb"] == ["Haut A", "Hyst EBB", "Kleid beide", "Rock EBB"]
    assert ergebnis["gemerkt_rb"] == {"Haut A": False, "Haut B": True, "Tattoo": False,
                                      "Rock EBB": False, "Rock RB": True, "Kleid beide": True}
    assert ergebnis["lx_liste"] == ["Haut B", "Hyst EBB RB", "Kleid beide", "Rock RB"]
    assert ergebnis["solo_an"] is False and ergebnis["toast_an"] == 1
    assert ergebnis["solo_an_sammel"] is False
    assert ergebnis["beide_an"] == ["Hyst EBB"]
    assert ergebnis["gemischt_an"] is True
    assert ergebnis["geteilt_wechsel"] is False and len(ergebnis["geteilt_toast"]) == 1
    # Der eigene RB-Körper ging nicht zusätzlich an
    assert ergebnis["geteilt_an"] == ["Hyst EBB"]
    assert ergebnis["geteilt_liste"] == ["Hyst EBB"] and ergebnis["geteilt_liste_toast"] == 1
    assert ergebnis["geteilt_sammel"] == ["Hyst EBB"]
    assert ergebnis["hineingeteilt_aus"] == ["Hyst EBB RB"]
    assert ergebnis["hineingeteilt"] == ["Hyst EBB"]
    # Nach „beide an“ ist EBB an -- mit dem für EBB Gemerkten
    assert ergebnis["fenster"] == [["Hyst EBB", {"Haut A": True, "Haut B": False, "Tattoo": False}]]
    assert ergebnis["fenster_gekoppelt"] == 0
    assert ergebnis["fenster_knopf"] == 1


def test_fenster_schaltet_wie_gewollt():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from anvil.dialogs.body_choice_dialog import BodyChoiceDialog
    dlg = BodyChoiceDialog(
        None, "lx", [("Hyst EBB", "EBB – Hyst EBB"), ("Hyst EBB RB", "EBB RB – Hyst EBB RB")],
        "Hyst EBB", [[("Haut A", "Haut A"), ("Haut B", "Haut B")], [("Tattoo", "Tattoo")]],
        {"Hyst EBB": {"Haut A": True, "Haut B": False, "Tattoo": True},
         "Hyst EBB RB": {"Haut A": False, "Haut B": True, "Tattoo": False}},
        {"Haut A": {"Haut B"}, "Haut B": {"Haut A"}, "Tattoo": set()})
    items = {i.data(1, Qt.ItemDataRole.UserRole + 101): i for i in dlg._items()}
    assert dlg.chosen() == "Hyst EBB"
    assert dlg.wanted() == {"Haut A": True, "Haut B": False, "Tattoo": True}
    # Ein Körper bleibt immer an
    items["Hyst EBB"].setCheckState(0, Qt.CheckState.Unchecked)
    assert dlg.chosen() == "Hyst EBB"
    # In einer Gruppe höchstens einer
    items["Haut B"].setCheckState(0, Qt.CheckState.Checked)
    assert dlg.wanted() == {"Haut A": False, "Haut B": True, "Tattoo": True}
    items["Haut B"].setCheckState(0, Qt.CheckState.Unchecked)
    assert dlg.wanted() == {"Haut A": False, "Haut B": False, "Tattoo": True}
    # Anderer Körper: seine gemerkten Schalter
    items["Hyst EBB RB"].setCheckState(0, Qt.CheckState.Checked)
    assert dlg.chosen() == "Hyst EBB RB"
    assert items["Hyst EBB"].checkState(0) == Qt.CheckState.Unchecked
    assert dlg.wanted() == {"Haut A": False, "Haut B": True, "Tattoo": False}
    # Zurück zu EBB: was dort eben eingestellt war, ist noch da
    items["Hyst EBB"].setCheckState(0, Qt.CheckState.Checked)
    assert dlg.wanted() == {"Haut A": False, "Haut B": False, "Tattoo": True}
    dlg.deleteLater()


def test_gruppe_ueber_kette_schaltet_nur_direkte_aus():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from anvil.dialogs.body_choice_dialog import BodyChoiceDialog
    dlg = BodyChoiceDialog(
        None, "lx", [("K", "K")], "K", [[("A", "A"), ("B", "B"), ("C", "C")]],
        {"K": {"A": True, "B": False, "C": True}},
        {"A": {"B"}, "B": {"A", "C"}, "C": {"B"}})
    items = {i.data(1, Qt.ItemDataRole.UserRole + 101): i for i in dlg._items()}
    titel = [dlg.tree.topLevelItem(i).text(0) for i in range(dlg.tree.topLevelItemCount())]
    assert any("1" in t for t in titel)
    items["B"].setCheckState(0, Qt.CheckState.Checked)
    assert dlg.wanted() == {"A": False, "B": True, "C": False}
    items["A"].setCheckState(0, Qt.CheckState.Checked)
    # C teilt nichts mit A -- bleibt, wie es ist
    assert dlg.wanted() == {"A": True, "B": False, "C": False}
    dlg.deleteLater()
