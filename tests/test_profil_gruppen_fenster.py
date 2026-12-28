"""Profil-Gruppen im Hauptfenster (_mainwindow/profile_groups.py)."""

from __future__ import annotations

from tests.test_koerper_listen_fenster import _START

_GRUPPEN = _START + """
import anvil._mainwindow.profile_groups as W
from anvil.core import profile_groups as PG
from anvil.core.mod_list_io import read_global_modlist
import anvil.dialogs.profile_groups_dialog as DLG
from PySide6.QtWidgets import QApplication
live = Path.home() / "staende"
(live / "Haupt").mkdir(parents=True)
(live / "Haupt" / "sav.dat").write_text("h", encoding="utf-8")
fenster._pg_live_saves = lambda: live
fenster._pg_game_running = lambda: False
gemeldet = ergebnis["gemeldet"] = []
for art in ("warning", "critical", "information"):
    setattr(W.QMessageBox, art, staticmethod(lambda *a, **k: gemeldet.append(a[2])))
name = inst.name
def liste():
    return sorted(e.name for e in fenster._current_mod_entries if not e.is_separator)
def geladen():
    return PG.current(im.load_instance(name))
def neu(titel, **k):
    def exec_(dlg):
        dlg._name.setText(titel)
        for wahl, key in ((dlg._mods, k.get("mods", "empty")), (dlg._modes, k.get("mode", "multi")),
                          (dlg._saves, k.get("saves", "empty"))):
            wahl[key].setChecked(True)
        return QDialog.DialogCode.Accepted
    DLG.NewGroupDialog.exec = exec_
    return fenster._pg_new()
def druecke(text):
    def exec_(box):
        for b in box.buttons():
            if b.text() == tr(text):
                box.setProperty("wahl", b.text())
        return 0
    W.QMessageBox.exec = exec_
    W.QMessageBox.clickedButton = lambda box: next(
        (b for b in box.buttons() if b.text() == tr(text)), None)
from anvil.core.translator import tr
def warte():
    for _ in range(5):
        QApplication.processEvents()
"""


def test_neu_wechseln_und_zurueck(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
vorher, profile = liste(), fenster._get_profile_list()
ergebnis["zeile"] = (fenster._pg_btn.isVisibleTo(fenster), fenster._pg_name == tr("profile_groups.main_name"))
gid = neu("Corpo", mode="normal")
ergebnis["noch_alt"] = (geladen(), liste() == vorher)
ergebnis["los"] = fenster._pg_switch(gid); warte()
ergebnis["leer"] = (geladen() == gid, liste(), fenster._get_profile_list(), fenster._pg_name,
                    sorted(p.name for p in live.iterdir()),
                    str(fenster._current_profile_path).startswith(str(inst / ".gruppen" / gid)))
fenster._reload_mod_list(); warte()
ergebnis["bleibt_leer"] = liste()
(live / "Corpo").mkdir()
ergebnis["zurueck"] = fenster._pg_switch("main"); warte()
ergebnis["wie_vorher"] = (liste() == vorher, fenster._get_profile_list() == profile,
                          sorted(p.name for p in live.iterdir()), geladen())
zeilen = fenster._pg_rows()
ergebnis["zeilen"] = [(z["name"], z["mode"], z["current"]) for z in zeilen][1]
""", design="Anvil Cyberpunk")
    assert e["zeile"] == [True, True] and e["noch_alt"] == ["main", True]
    assert e["los"] and e["zurueck"] and e["gemeldet"] == []
    assert e["leer"] == [True, [], ["Default"], "Corpo", [], True]
    assert e["bleibt_leer"] == []
    assert e["wie_vorher"] == [True, True, ["Haupt"], "main"]
    assert e["zeilen"] == ["Corpo", "normal", False]


def test_wechsel_nur_bei_beendetem_spiel_und_leerem_spielordner(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
from types import SimpleNamespace
gid = neu("Corpo")
fenster._pg_game_running = lambda: True
ergebnis["laeuft"] = (fenster._pg_switch(gid), geladen())
fenster._pg_game_running = lambda: False
echt = fenster._game_panel.silent_purge
fenster._game_panel.silent_purge = lambda: SimpleNamespace(success=False, errors=["haengt"])
fenster._do_redeploy = lambda *a, **k: None
ergebnis["haengt"] = (fenster._pg_switch(gid), geladen(), liste() != [])
fenster._game_panel.silent_purge = echt
fehler = []
W.QMessageBox.exec = lambda box: fehler.append(box.text())
W.PG.swap_saves = lambda *a, **k: (_ for _ in ()).throw(OSError("voll"))
ergebnis["voll"] = (fenster._pg_switch(gid), geladen(), liste() != [], len(fehler), (live / "Haupt").is_dir())
""", design="Anvil Cyberpunk")
    assert e["laeuft"] == [False, "main"] and e["haengt"] == [False, "main", True]
    assert e["voll"] == [False, "main", True, 1, True]


def test_laedt_die_neue_nicht_kommt_die_alte_wieder(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
vorher = liste()
gid = neu("Corpo")
fehler = []
W.QMessageBox.exec = lambda box: fehler.append(box.text())
echt = fenster._apply_instance
def kaputt(n):
    if n and geladen() == gid:
        raise RuntimeError("kaputt")
    return echt(n)
fenster._apply_instance = kaputt
ergebnis["e"] = (fenster._pg_switch(gid), geladen(), liste() == vorher,
                 fehler == [tr("profile_groups.load_failed")], [p.name for p in live.iterdir()])
""", design="Anvil Cyberpunk")
    assert e["e"] == [False, "main", True, True, ["Haupt"]]


def test_mods_loeschen_installieren_umbenennen(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
gid = neu("Corpo", mods="copy")
dort = PG.paths(inst, im.load_instance(name), PG.find(PG.groups(inst), gid)).profiles
druecke("profile_groups.used_here")
ergebnis["hier"] = fenster._pg_before_delete(["Pistole"])
ergebnis["hier_weg"] = ("Pistole" in liste(), "Pistole" in PG.known_mods(dort), (mods / "Pistole").is_dir())
fenster._reload_mod_list(); warte()
ergebnis["bleibt_weg"] = "Pistole" in liste()
ergebnis["fremd"] = fenster._pg_foreign_folder("Pistole")
druecke("profile_groups.foreign_rename")
ergebnis["anders"] = fenster._pg_foreign_ask("Pistole")
druecke("profile_groups.foreign_use")
ergebnis["nehmen"] = (fenster._pg_foreign_ask("Pistole"), "Pistole" in liste(),
                      fenster._pg_foreign_folder("Pistole"))
druecke("profile_groups.used_everywhere")
ergebnis["ueberall"] = (fenster._pg_before_delete(["Tattoo"]), "Tattoo" in PG.known_mods(dort))
fenster._pg_renamed("Haut A", "Haut Z")
ergebnis["um"] = ("Haut Z" in PG.known_mods(dort), "Haut A" in PG.known_mods(dort))
ergebnis["weg"] = (fenster._pg_delete(gid), len(PG.groups(inst)))
ergebnis["solo"] = fenster._pg_before_delete(["Haut B"])
""", design="Anvil Cyberpunk")
    assert e["hier"] == [] and e["hier_weg"] == [False, True, True]
    assert e["bleibt_weg"] is False and e["fremd"] is True
    assert e["anders"] == "rename" and e["nehmen"] == ["use", True, False]
    assert e["ueberall"] == [["Tattoo"], False]
    assert e["um"] == [True, False] and e["weg"] == [True, 1] and e["solo"] == ["Haut B"]


def test_fenster_und_abgebrochener_tausch(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
gid = neu("Corpo", mods="copy", saves="copy")
ergebnis["kopie"] = (PG.saves_store(inst, gid) / "Haupt" / "sav.dat").is_file()
d = DLG.ProfileGroupsDialog(fenster, fenster._pg_rows, new=fenster._pg_new,
                            rename=fenster._pg_rename, delete=fenster._pg_delete,
                            change_mode=fenster._pg_change_mode)
ergebnis["liste"] = (len(d._data), list(d._load_btns) == [gid], list(d._delete_btns) == [gid])
d.show(); warte()
ergebnis["passt"] = d._scroll.verticalScrollBar().maximum()
d._load_btns[gid].click()
ergebnis["gewaehlt"] = d.chosen() == gid
DLG.get_text_input = lambda *a: ("Straßenkind", True)
d._on_rename(d._data["main"])
ergebnis["name"] = fenster._pg_name
n = DLG.NewGroupDialog(fenster, {"Corpo"}, "multi", False)
n.show(); warte()
ergebnis["neu"] = (n._ok.isEnabled(), n._fehler.text() == tr("profile_groups.name_missing"),
                   n._scroll.verticalScrollBar().maximum())
n._name.setText("corpo")
ergebnis["doppelt"] = (n._ok.isEnabled(), n.mode())
n._saves["copy"].click()
ergebnis["karte"] = (n.copy_saves(), n._saves["empty"].isChecked())
# Absturz mitten im Tausch: beim nächsten Laden aufgeräumt
import shutil
shutil.copytree(live, PG.saves_store(inst, "main"))
shutil.rmtree(live / "Haupt")
PG._mark_swap(inst, {"from": "main", "to": gid})
fenster.switch_instance(name); warte()
ergebnis["geheilt"] = ([p.name for p in live.iterdir()], PG.swap_pending(inst))
""", design="Anvil Cyberpunk")
    assert e["kopie"] and e["liste"] == [2, True, True] and e["gewaehlt"] and e["passt"] == 0
    assert e["name"] == "Straßenkind" and e["doppelt"] == [False, "separate"]
    assert e["neu"][:2] == [False, True] and e["karte"] == [True, False]
    assert e["geheilt"] == [["Haupt"], False] and e["gemeldet"] == []


def test_alter_aufbau_hat_den_knopf_auch(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
ergebnis["da"] = (fenster._pg_btn.isVisibleTo(fenster), fenster._pg_btn.text())
""", design="Anvil Dark")
    assert e["da"] == [True, "Hauptspiel ▾"]


def test_preset_einer_anderen_gruppe_wird_eingetragen(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
import tempfile
art = plugin.get_preset_kinds()[0]
gid = neu("Corpo", mods="empty")
d = mods / "Grace" / art.target / "female"; d.mkdir(parents=True)
(d / "Grace.preset").write_text("abc" * 50)
fenster._reload_mod_list(); warte()
fenster._write_current_modlist()
fenster._pg_switch(gid); warte()
(mods / "P_separator").mkdir()
fenster._reload_mod_list(); warte()
fenster._write_current_modlist()
fenster._preset_separator = lambda: "P_separator"
fenster._preset_wanted = lambda *a: True
t = Path(tempfile.mkdtemp()); (t / "female").mkdir()
(t / "female" / "Grace.preset").write_text("abc" * 50)
fenster._install_presets_from(t, Path("Grace-1-1.zip")); warte()
ergebnis["e"] = ("Grace" in liste(), fenster._pg_foreign_folder("Grace"),
                 len([m for m in mods.iterdir() if m.name.startswith("Grace")]))
""", design="Anvil Cyberpunk")
    assert e["e"] == [True, False, 1]


def test_fehlt_der_spielstand_ordner_wird_nicht_gewechselt(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
gid = neu("Corpo")
fenster._pg_live_saves = lambda: None
ergebnis["e"] = (fenster._pg_switch(gid), geladen(), gemeldet == [tr("profile_groups.saves_dir_missing")])
""", design="Anvil Cyberpunk")
    assert e["e"] == [False, "main", True]


def test_aufklapp_menue_wechselt(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
gid = neu("Corpo & Co")
from PySide6.QtCore import Qt as _Qt
from PySide6.QtTest import QTest as _QT
from PySide6.QtWidgets import QLabel as _QL
m = fenster._pg_popup_build(); m.open_below(fenster._pg_btn); warte()
ergebnis["texte"] = [r.findChild(_QL, "groupRowName").text() for r in m.rows] == [
    tr("profile_groups.main_name"), "Corpo & Co"]
ergebnis["haken"] = [bool(r.property("active")) for r in m.rows]
_QT.mouseClick(m.rows[1], _Qt.MouseButton.LeftButton); warte()
ergebnis["geladen"] = (geladen() == gid, fenster._pg_btn.text())
fenster.resize(1500, 850); fenster.show(); warte()
ergebnis["platz"] = (fenster._pg_btn.width() > fenster._profile_box.width() - 40,
                     fenster._pg_btn.y() < fenster._profile_bar.y())
""", design="Anvil Cyberpunk")
    assert e["texte"] and e["haken"] == [True, False]
    assert e["geladen"] == [True, "PROFILE · Corpo && Co ▾"] and e["platz"] == [True, True]


def test_spiel_einstellungen_folgen_der_gruppe(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
ini = Path.home() / "ini" / "spiel.ini"
ini.parent.mkdir(); ini.write_text("haupt")
fenster._profile_settings_files = lambda: [ini]
d = im.load_instance(name); d["local_inis"] = True; im.save_instance(name, d)
gid = neu("Corpo")
fenster._pg_switch(gid); warte()
ini.write_text("corpo")
fenster._pg_switch("main"); warte()
eins = ini.read_text()
fenster._pg_switch(gid); warte()
ergebnis["e"] = (eins, ini.read_text())
""", design="Anvil Cyberpunk")
    assert e["e"] == ["haupt", "corpo"]


def test_modus_der_geladenen_gruppe_aendern(hauptfenster_prozess):
    e = hauptfenster_prozess(_GRUPPEN + """
from anvil.core.profile_mode import profile_mode
gid = neu("Corpo", mode="normal")
modus = lambda: profile_mode(im.load_instance(name))
sicher = lambda: len(list((inst / ".backups").glob("profil-modus-*")))
fragen = []
def waehle(m, ja=True):
    def exec_(d):
        d._modes[m].setChecked(True)
        return QDialog.DialogCode.Accepted if d._ok.isEnabled() else QDialog.DialogCode.Rejected
    DLG.GroupModeDialog.exec = exec_
    B = PGW.QMessageBox
    B.question = staticmethod(lambda *a, **k: (fragen.append(a[2]), B.StandardButton.Yes if ja else B.StandardButton.Cancel)[1])
    r = fenster._pg_change_mode(); warte()
    return r, modus(), sicher(), len(fragen)
import anvil._mainwindow.profile_groups as PGW
vorher = liste()
ergebnis["gleich"] = waehle("multi")
ergebnis["nein"] = waehle("normal", False)
ergebnis["ja"] = waehle("normal")
ergebnis["zurueck"] = waehle("multi")
ergebnis["liste"] = liste() == vorher
ergebnis["andere"] = next(z["mode"] for z in fenster._pg_rows() if z["id"] == gid)
""", design="Anvil Cyberpunk")
    assert e["gleich"] == [False, "multi", 0, 0]
    assert e["nein"] == [False, "multi", 0, 1]
    assert e["ja"] == [True, "normal", 1, 2]
    assert e["zurueck"][:2] == [True, "multi"] and e["liste"] and e["andere"] == "normal"
