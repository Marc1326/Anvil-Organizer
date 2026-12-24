"""Körper-Listen im echten Fenster: Einrichten, Anzeige, Ziehen, Wechsel."""

from tests.test_koerperwahl_fenster import _INSTANZ

# Wie bei Marc: Haupt-Profil an, alle Körper in Default
_START = _INSTANZ.replace('daten["use_main_profile"] = False', 'daten["use_main_profile"] = True') + """
from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtTest import QTest
import anvil._mainwindow.body_lists as BL
import anvil._mainwindow.body_buttons as BB
from anvil.core import body_lists as L, main_profile, body_memory
from anvil.core.mod_list_io import read_profile_modlist
from anvil.core.translator import tr
BL.Toast = lambda parent, text, *a, **k: toasts.append(text)
meldungen = []
class _Meldung:
    def __init__(self, parent, text, *a, **k):
        toasts.append(text); meldungen.append(self); self._f = []; self.clicked = self
    def connect(self, f): self._f.append(f)
    def klick(self): [f() for f in self._f]
BB.Toast = _Meldung
gehe("Default")
def ruhe():
    warten(); QTest.qWait(250); app.processEvents()
def zeilen():
    out = []
    for r in fenster._mod_list_view.source_model()._rows:
        out.append(r.folder_name if r.is_separator or r.enabled else "-" + r.folder_name)
    return out
def oben():
    z = zeilen()
    return z[:z.index(BL.REST_HEAD)] if BL.REST_HEAD in z else None
def im_spiel():
    return [n for n in main_profile.flat(main_profile.compute(prof)) if not n.endswith("separator")]
def ziehe(namen, ziel):
    m = fenster._mod_list_view.source_model()
    mime = m.mimeData([m.index(zeile(n), 0) for n in namen])
    m.dropMimeData(mime, Qt.DropAction.MoveAction, ziel, 0, QModelIndex())
    ruhe()
def reihenfolge():
    return [n for n in read_profile_modlist(prof / "Default", prof) if n in koerper_mods]
def schalte(name, an_):
    r = zeile(name); m = fenster._mod_list_view.source_model()
    m._rows[r].enabled = an_
    fenster._on_mod_toggled(r, an_); ruhe()
# Haut A gehört zu EBB, Haut B zu Solo; an ist EBB
(prof / "Default" / "active_mods.json").write_text(json.dumps(["Hyst EBB", "Haut A", "Tattoo", "Pistole"]))
body_memory.save(prof / "Default", {
    "Hyst EBB": {"Haut A": True, "Haut B": False, "Tattoo": True, "Pistole": True},
    "Solo Body": {"Haut A": False, "Haut B": True, "Tattoo": True, "Pistole": True}})
fenster._reload_mod_list(); ruhe()
ergebnis["vorher"] = (im_spiel(), oben(), reihenfolge())
def voll():
    # Körper-Liste und Default untereinander, wie es der Crash-Helper kurz braucht
    fenster._bl_full = True; fenster._refresh_shared_view(); ruhe()
def einrichten(ganz=True):
    fenster._bl_setup()
    d = fenster._bl_dialog
    d.accept(); ruhe()
    if ganz: voll()
_zeile = zeile
def zeile(name):
    # Steht die Mod in der anderen Ansicht, dorthin wechseln
    if name not in [r.folder_name for r in fenster._mod_list_view.source_model()._rows]:
        fenster._bl_view = not fenster._bl_view; fenster._refresh_shared_view(); ruhe()
    return _zeile(name)
"""


def test_einrichten_anzeigen_wechseln_rueckgaengig(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
fenster._bl_setup()
ergebnis["vorschlag"] = fenster._bl_dialog.chosen()
fenster._bl_dialog.reject(); ruhe()
ergebnis["spaeter"] = (L.ready(prof), im_spiel() == ergebnis["vorher"][0])
einrichten()
ergebnis["oben"] = oben()
ergebnis["zeilen"] = zeilen()
ergebnis["spiel"] = im_spiel()
ergebnis["knopf"] = not fenster._body_show_all_btn.isHidden()
ergebnis["toast"] = toasts[-1] == tr("body_lists.created")
toasts.clear()
fenster._body_button_clicked("solo"); ruhe()
ergebnis["solo"] = (oben(), im_spiel())
meldungen[-1].klick(); ruhe()
ergebnis["zurueck"] = (oben(), im_spiel())
fenster._body_button_clicked("ebbrb"); ruhe()
ergebnis["rb"] = (oben(), im_spiel())
ergebnis["reihe"] = reihenfolge()
""", design="Anvil Cyberpunk")
    spiel, oben, reihe = e["vorher"]
    assert oben is None and spiel == ["Hyst EBB", "Haut A", "Tattoo", "Pistole"]
    assert e["vorschlag"] == {"Hyst EBB": ["Hyst EBB", "Haut A"], "Hyst EBB RB": ["Hyst EBB RB"],
                              "Solo Body": ["Solo Body", "Haut B"]}
    assert e["spaeter"] == [False, True] and e["toast"]
    assert e["oben"] == ["Hyst EBB__koerper_kopf_separator", "Hyst EBB", "Haut A"]
    # Mods und Körper anderer Listen stehen grau in Default, nichts steht doppelt da
    assert e["zeilen"].count("Haut A") == 1 and "Tattoo" in e["zeilen"]
    assert {"-Haut B", "-Solo Body", "-Hyst EBB RB"} <= set(e["zeilen"]) and not e["knopf"]
    assert e["spiel"] == spiel
    assert e["solo"] == [["Solo Body__koerper_kopf_separator", "Solo Body", "Haut B"],
                         ["Solo Body", "Haut B", "Tattoo", "Pistole"]]
    assert e["zurueck"] == [e["oben"], spiel]
    assert e["rb"] == [["Hyst EBB RB__koerper_kopf_separator", "Hyst EBB RB"],
                       ["Hyst EBB RB", "Tattoo", "Pistole"]]
    assert e["reihe"] == reihe


def test_ziehen(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
einrichten()
ziehe(["Haut A"], 1)
ergebnis["umsortiert"] = (oben(), im_spiel(), reihenfolge())
ziehe(["Tattoo"], 2)
ergebnis["hinein"] = (oben(), im_spiel(), reihenfolge())
ziehe(["Tattoo"], zeile("Pistole") + 1)
ergebnis["heraus"] = (oben(), im_spiel()[-2:], L.load(prof)["Hyst EBB"])
ergebnis["voll"] = read_profile_modlist(prof / "Default", prof)[-3:]
toasts.clear()
ziehe(["Hyst EBB"], zeile("Pistole") + 1)
ergebnis["koerper"] = (oben(), toasts == [tr("body_lists.body_stays", name="Hyst EBB")])
ziehe(["Waffen_separator"], 2)
ergebnis["trenner"] = (oben(), "Waffen_separator" in zeilen()[3:])
ziehe(["Hyst EBB__koerper_kopf_separator"], 8)
ergebnis["kopf"] = zeilen()[:3]
fenster._ctx_move_to_edge([zeile("Pistole")], True); ruhe()
ergebnis["ganz_oben"] = (oben(), zeilen()[len(oben()) + 1])
fenster._ctx_move_to_edge([zeile("Hyst EBB")], True); ruhe()
ergebnis["koerper_oben"] = oben()
fenster._ctx_move_to_edge([zeile("Hyst EBB")], False); ruhe()
ergebnis["koerper_unten"] = oben()
fenster._ctx_move_to_separator([zeile("Pistole")], "Hyst EBB__koerper_kopf_separator"); ruhe()
ergebnis["per_menue"] = oben()
# dasselbe nach dem Neuladen von der Platte
fenster._reload_mod_list(); ruhe()
ergebnis["neu_geladen"] = oben()
""", design="Anvil Cyberpunk")
    kopf = "Hyst EBB__koerper_kopf_separator"
    reihe = e["vorher"][2]
    assert e["umsortiert"] == [[kopf, "Haut A", "Hyst EBB"], ["Haut A", "Hyst EBB", "Tattoo", "Pistole"], reihe]
    assert e["hinein"] == [[kopf, "Haut A", "Tattoo", "Hyst EBB"], ["Haut A", "Tattoo", "Hyst EBB", "Pistole"], reihe]
    assert e["heraus"] == [[kopf, "Haut A", "Hyst EBB"], ["Pistole", "Tattoo"], ["Haut A", "Hyst EBB"]]
    assert e["voll"] == ["Waffen_separator", "Pistole", "Tattoo"]
    gleich = [kopf, "Haut A", "Hyst EBB"]
    assert e["koerper"] == [gleich, True]
    assert e["trenner"] == [gleich, True] and e["kopf"] == gleich
    assert e["ganz_oben"] == [gleich, "Pistole"]
    assert e["koerper_oben"] == [kopf, "Hyst EBB", "Haut A"]
    assert e["koerper_unten"] == gleich
    assert e["per_menue"] == [*gleich, "Pistole"] == e["neu_geladen"]


def test_haken_mehrere_listen_und_kopieren(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
einrichten()
C, U, P = Qt.CheckState.Checked, Qt.CheckState.Unchecked, Qt.CheckState.PartiallyChecked
fenster._bl_apply(["Tattoo"], {"Hyst EBB": C, "Hyst EBB RB": U, "Solo Body": C}); ruhe()
ergebnis["beide"] = L.load(prof)
schalte("Tattoo", False)
ergebnis["aus"] = (oben(), im_spiel())
fenster._body_button_clicked("solo"); ruhe()
ergebnis["solo"] = im_spiel()
fenster._body_button_clicked("ebb"); ruhe()
ergebnis["ebb"] = im_spiel()
toasts.clear()
fenster._bl_apply(["Haut A"], {"Hyst EBB": U, "Hyst EBB RB": U, "Solo Body": C}); ruhe()
ergebnis["weg"] = (oben(), "Haut A" in im_spiel(), toasts[-1:] == [
    tr("body_lists.gone_here", body="Hyst EBB", names="Haut A")])
# Sichtbar, geht hier aber nicht an
ergebnis["alle"] = "-Haut A" in zeilen()
toasts.clear()
schalte("Haut A", True)
ergebnis["alle_an"] = ("Haut A" in im_spiel(), "Haut A" in an("Default"), len(toasts))
fenster._bl_apply(["Haut A"], {"Hyst EBB": U, "Hyst EBB RB": U, "Solo Body": U}); ruhe()
ergebnis["normal"] = ("Haut A" in L.members(L.load(prof)), "Haut A" in im_spiel(), "Haut A" in zeilen(), reihenfolge())
fenster._bl_copy("Solo Body", "Hyst EBB RB"); ruhe()
ergebnis["kopie"] = L.load(prof)["Hyst EBB RB"]
fenster._bl_copy("Solo Body", "Hyst EBB"); ruhe()
ergebnis["kopie_aktiv"] = (oben(), im_spiel())
_alt = fenster._wardrobe_settings
fenster._wardrobe_settings = lambda: {**_alt(), "mods": {"Rock EBB": {}}}
ergebnis["erlaubt"] = fenster._bl_allowed(["Rock EBB", "Hyst EBB", "Tattoo", "Waffen_separator", "Haut A"])
fenster._wardrobe_settings = _alt
# Körper per Haken aus und an
schalte("Hyst EBB", False)
ergebnis["ohne"] = (oben()[0], im_spiel())
schalte("Hyst EBB", True)
ergebnis["wieder"] = im_spiel()
# Konflikte: oben gewinnt (der Scanner bekommt die Stärkste zuletzt)
ergebnis["konflikt"] = fenster._conflict_mod_list()[-1]["name"]
# Rechtsklick auf Knopf und Kopf: Liste übernehmen; auf eine Mod: In Körper-Liste …
menues = []
class _Menue(BL.QMenu):
    def exec(self, *a):
        menues.append([(a_.text(), a_.toolTip(), a_.isEnabled()) for a_ in self.actions()
                       if a_.text() and not a_.isSeparator()])
_echt, BL.QMenu = BL.QMenu, _Menue
vorher_ = L.load(prof)
soll = [(f"{k}\\t" + (tr("body_lists.copy_new", count=n) if n else tr("body_lists.copy_nothing")), lang, bool(n))
        for b, k, lang in [("Solo Body", "Solo", "Solo Body"), ("Hyst EBB RB", "EBB RB", "Hyst EBB RB")]
        for n in [len([m_ for m_ in vorher_[b] if m_ not in vorher_ and m_ not in vorher_["Hyst EBB"]])]]
fenster._bl_button_menu("ebb", None)
kopf_zeile = fenster._bl_head_clicked([0], None)
BL.QMenu = _echt
m = _echt(fenster)
fenster._bl_menu(m, [zeile("Pistole")])
fenster._bl_menu(m, [zeile("Hyst EBB")])
ergebnis["menues"] = (menues[0] == menues[1], [list(x) for x in menues[0]] == [list(x) for x in soll], kopf_zeile, [a_.text() for a_ in m.actions()] == [tr("body_lists.menu")])
# Haupt-Profil ansehen
fenster._on_main_view_requested(); ruhe()
ergebnis["ansicht"] = [r.name for r in fenster._mod_list_view.source_model()._rows if r.is_separator][:2]
""", design="Anvil Cyberpunk")
    assert e["beide"]["Hyst EBB"] == ["Hyst EBB", "Haut A", "Tattoo"]
    assert e["beide"]["Solo Body"] == ["Solo Body", "Haut B", "Tattoo"]
    assert e["aus"][0][-1] == "-Tattoo" and "Tattoo" not in e["aus"][1]
    assert "Tattoo" in e["solo"] and "Tattoo" not in e["ebb"]
    assert e["weg"] == [["Hyst EBB__koerper_kopf_separator", "Hyst EBB", "-Tattoo"], False, True]
    assert e["alle"] and e["alle_an"] == [False, False, 1]
    assert e["normal"] == [False, True, True, e["vorher"][2]]
    assert e["kopie"] == ["Hyst EBB RB", "Haut B", "Tattoo"]
    assert e["kopie_aktiv"][0] == ["Hyst EBB__koerper_kopf_separator", "Hyst EBB", "Haut B", "-Tattoo"]
    assert e["kopie_aktiv"][1][:2] == ["Hyst EBB", "Haut B"]
    assert e["erlaubt"] == ["Tattoo", "Haut A"]
    assert e["ohne"][0] == "Hyst EBB__koerper_kopf_separator" and e["ohne"][1][0] == "Haut B"
    assert e["wieder"][:2] == ["Hyst EBB", "Haut B"]
    assert e["konflikt"] == "Hyst EBB"
    gleich, eintraege, erledigt, mod_menue = e["menues"]
    assert gleich and erledigt and mod_menue and eintraege
    assert e["ansicht"][0].endswith("Hyst EBB") and e["ansicht"][1] == "Default"


def test_wechsel_ohne_knopf_verliert_nichts(hauptfenster_prozess):
    """Per Haken oder bei ausgeschaltetem Haupt-Profil: gemerktes An/Aus bleibt."""
    e = hauptfenster_prozess(_START + """
einrichten()
schalte("Hyst EBB", False)
schalte("Solo Body", True)
ergebnis["haken"] = (im_spiel(), sorted(L.load_on(prof, "Solo Body")), sorted(L.load_on(prof, "Hyst EBB")))
# Von außen gewechselt: beim Laden nachgeholt
(prof / "Default" / "active_mods.json").write_text(json.dumps(["Hyst EBB", "Tattoo", "Pistole"]))
fenster._reload_mod_list(); ruhe()
ergebnis["nachgeholt"] = (L.stored_active(prof), im_spiel(), sorted(L.load_on(prof, "Solo Body")))
""", design="Anvil Cyberpunk")
    assert e["haken"] == [["Solo Body", "Haut B", "Tattoo", "Pistole"], ["Haut B", "Solo Body"], ["Haut A"]]
    assert e["nachgeholt"][:2] == ["Hyst EBB", ["Hyst EBB", "Haut A", "Tattoo", "Pistole"]]


def test_anderes_profil_und_zurueck(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
einrichten()
fenster._bl_apply(["Haut A"], {"Solo Body": Qt.CheckState.Checked}); ruhe()
fenster._ctx_move_to_profile([zeile("Haut A")], "lx"); ruhe()
ergebnis["weg"] = oben()
ziehe(["Tattoo"], 1)
gehe("lx"); fenster._ctx_move_to_profile([zeile("Haut A")], "Default"); ruhe()
ergebnis["platz"] = L.load(prof)["Hyst EBB"]
gehe("Default")
ergebnis["zurueck"] = (oben(), im_spiel())
""", design="Anvil Cyberpunk")
    assert e["weg"] == ["Hyst EBB__koerper_kopf_separator", "Hyst EBB"]
    assert e["platz"] == ["Tattoo", "Hyst EBB", "Haut A"]
    assert e["zurueck"][0][-1].endswith("Haut A")
    assert ("Haut A" in e["zurueck"][1]) == (e["zurueck"][0][-1] == "Haut A")


def test_sicherung_crash_helper_gruppe_trenner(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
from anvil.core.backup_io import create_backup_zip, restore_backup_zip
import shutil
import anvil._mainwindow.separators as SEP
einrichten()
toasts.clear()
ziehe(["Tattoo"], 1)
ergebnis["hinweis"] = toasts == [tr("body_lists.only_here", body="Hyst EBB", names="Tattoo")]
ergebnis["crash"] = [m.name for m in sorted(fenster._crash_help_order_mods(), key=lambda m: m.pos)] == im_spiel()
ziehe(["Tattoo"], zeile("Pistole") + 1)
# „Richtig sortieren“: bleibt bei allen Körpern im Spiel
fenster._crash_help_backup = lambda: ""
ergebnis["fehler"] = fenster._crash_help_move([("Tattoo", "Hyst EBB")]); ruhe()
ergebnis["sortiert"] = (oben(), {b: "Tattoo" in n and "Tattoo" in L.load_on(prof, b) for b, n in L.load(prof).items()})
ziehe(["Tattoo"], zeile("Pistole") + 1)
# Gruppe über beide Bereiche: ein fremder Zug lässt sie ganz
fenster._bl_apply(["Tattoo"], {b: Qt.CheckState.Unchecked for b in L.load(prof)}); ruhe()
fenster._group_manager.create_group("G", ["Haut A", "Tattoo"]); fenster._reload_mod_list(); ruhe()
ziehe(["Rock RB"], zeile("Pistole"))
ergebnis["gruppe"] = sorted(fenster._group_manager.get_members("G"))
fenster._group_manager.delete_group("G") if hasattr(fenster._group_manager, "delete_group") else None
# Trenner bei Auswahl in der Körper-Liste: kommt nach Default
SEP.get_text_input = lambda *a, **k: ("Neu", True)
fenster._bl_full = False
fenster._mod_list_view.select_mod_by_folder_name("Haut A"); ruhe()
fenster._ctx_create_separator(); ruhe()
ergebnis["trenner"] = (fenster._bl_view, "Neu_separator" in zeilen(), "Haut A" in zeilen())
voll()
# Aktiviere Ausgewählte
fenster._ctx_enable_selected([zeile("Haut B")], True); ruhe()
ergebnis["alle"] = "-Haut B" in zeilen()
# Eigener Zielordner: nicht in die Liste
(mods / "Waffen_separator").mkdir(exist_ok=True)
from anvil.core.mod_metadata import write_meta_ini
write_meta_ini(mods / "Waffen_separator", {"deploy_path": "/tmp/x"})
ergebnis["ziel"] = fenster._bl_allowed(["Pistole", "Haut A"])
# Sicherung ohne die Liste von Solo: sie verschwindet wieder
shutil.rmtree(L.folder(prof, "Solo Body")); fenster._reload_mod_list(); ruhe()
z = Path.home() / "b.zip"
create_backup_zip(z, inst, prof, mods)
L.save(prof, "Solo Body", ["Solo Body"])
fenster._bl_apply(["Tattoo"], {"Solo Body": Qt.CheckState.Checked}); ruhe()
ergebnis["vorher_weg"] = "Tattoo" in im_spiel()
restore_backup_zip(z, inst, prof, mods); fenster._reload_mod_list(); ruhe()
ergebnis["wieder_da"] = "Tattoo" in im_spiel()
""", design="Anvil Cyberpunk")
    assert e["hinweis"] and e["crash"] and e["fehler"] == ""
    assert e["sortiert"][0][1:3] == ["Tattoo", "Hyst EBB"]
    assert e["sortiert"][1] == {"Hyst EBB": True, "Hyst EBB RB": True, "Solo Body": True}
    assert e["gruppe"] == ["Haut A", "Tattoo"]
    assert e["trenner"] == [False, True, False] and e["alle"]
    assert e["ziel"] == ["Haut A"]
    assert e["vorher_weg"] is False and e["wieder_da"] is True


def test_haupt_profil_aus_gruppe_und_zielordner(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
einrichten()
def von_aussen(*namen):
    (prof / "Default" / "active_mods.json").write_text(json.dumps(list(namen)))
    fenster._reload_mod_list(); ruhe()
# Bei ausgeschaltetem Haupt-Profil gewechselt: der alte Körper behält seinen Stand
an_ebb = sorted(L.load_on(prof, "Hyst EBB"))
(prof / "Default" / "active_mods.json").write_text(json.dumps(["Solo Body", "Tattoo", "Pistole"]))
fenster._reload_mod_list(); ruhe()
ergebnis["alt"] = (L.stored_active(prof), im_spiel(), sorted(L.load_on(prof, "Hyst EBB")) == an_ebb)
fenster._body_button_clicked("ebb"); ruhe()
ergebnis["ebb"] = im_spiel()
# Ein Körper, der noch keine Liste hat
import shutil
shutil.rmtree(L.folder(prof, "Solo Body"))
von_aussen("Solo Body", "Haut A", "Tattoo", "Pistole")
ergebnis["neuer"] = (oben(), im_spiel())
fenster._body_button_clicked("ebb"); ruhe()
# Gruppe auf beiden Seiten: im Bereich umsortieren lässt sie ganz
fenster._group_manager.create_group("G", ["Haut A", "Tattoo"]); fenster._reload_mod_list(); ruhe()
ziehe(["Haut A"], 1)
ergebnis["gruppe"] = sorted(fenster._group_manager.get_members("G"))
# Trenner bekommt später einen Zielordner
import anvil._mainwindow.separators as SEP
fenster._bl_apply(["Pistole"], {"Hyst EBB": Qt.CheckState.Checked}); ruhe()
ergebnis["drin"] = "Pistole" in oben()
(mods / "Waffen_separator").mkdir(exist_ok=True)
SEP.QFileDialog.getExistingDirectory = lambda *a, **k: str(Path.home())
vorher = (oben(), im_spiel(), L.load(prof), sorted(an("Default")))
toasts.clear()
fenster._ctx_set_deploy_path(zeile("Waffen_separator")); ruhe()
ergebnis["toasts"], ergebnis["soll"] = list(toasts), tr("body_lists.target_hint", names="Pistole")
ergebnis["bleibt"] = ((oben(), im_spiel(), L.load(prof), sorted(an("Default"))) == vorher,
                      toasts == [tr("body_lists.target_hint", names="Pistole")])
# Der Weg aus dem Hinweis: auch dann noch aus der Liste zu nehmen
m = BL.QMenu(fenster); fenster._bl_menu(m, [zeile("Pistole")])
ergebnis["menue"] = len(m.actions())
""", design="Anvil Cyberpunk")
    assert e["alt"] == ["Solo Body", ["Solo Body", "Haut B", "Tattoo", "Pistole"], True]
    assert e["ebb"] == ["Hyst EBB", "Haut A", "Tattoo", "Pistole"]
    assert e["neuer"] == [["Solo Body__koerper_kopf_separator", "Solo Body"], ["Solo Body", "Tattoo", "Pistole"]]
    assert e["gruppe"] == ["Haut A", "Tattoo"]
    assert e["toasts"] == [e["soll"]]
    assert e["drin"] and e["bleibt"] == [True, True] and e["menue"] == 1


def test_alle_einschalten_wechselt_den_koerper_nicht(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
import anvil._mainwindow.mod_actions as MA
einrichten()
fenster._body_button_clicked("solo"); ruhe()
MA.QMessageBox.question = lambda *a, **k: MA.QMessageBox.StandardButton.Yes
fenster._ctx_enable_all(True); ruhe()
ergebnis["alle"] = (L.stored_active(prof), im_spiel()[:2], [n for n in an("Default") if n in archive and n.endswith(("Body", "EBB", "RB"))])
fenster._ctx_enable_separators([zeile("Koerper_separator")], True); ruhe()
ergebnis["trenner"] = (L.stored_active(prof), "Haut A" in im_spiel())
fenster._ctx_enable_selected([zeile("Hyst EBB"), zeile("Haut A")], True); ruhe()
ergebnis["auswahl"] = L.stored_active(prof)
fenster._ctx_enable_all(False); ruhe()
fenster._ctx_enable_all(True); ruhe()
ergebnis["aus_an"] = im_spiel()[:2]
fenster._ctx_enable_selected([zeile("Hyst EBB")], True); ruhe()
ergebnis["einer"] = (L.stored_active(prof), im_spiel()[:2])
""", design="Anvil Cyberpunk")
    assert e["alle"][:2] == ["Solo Body", ["Solo Body", "Haut B"]]
    assert "Hyst EBB" not in e["alle"][2]
    assert e["trenner"] == ["Solo Body", False] and e["auswahl"] == "Solo Body"
    assert e["aus_an"] == ["Solo Body", "Haut B"]
    assert e["einer"] == ["Hyst EBB", ["Hyst EBB", "Haut A"]]


def test_halbieren_mit_koerperwechsel(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
einrichten(False)
fenster._crash_help_backup = lambda: ""
fenster._crash_help_game_up = lambda: False
def stand():
    return (L.stored_active(prof), im_spiel(), {b: sorted(L.load_on(prof, b) - {b}) for b in L.load(prof)})   # der Körper selbst geht beim Wechsel immer an
ergebnis["start"] = stand()
ergebnis["los"] = fenster._crash_help_bisect_start([]); ruhe()
fenster._body_button_clicked("solo"); ruhe()
ergebnis["reapply"] = fenster._crash_help_bisect_reapply(); ruhe()
ergebnis["passt"] = fenster._crash_help_bisect_mismatches()
fenster._body_button_clicked("solo"); ruhe()
ergebnis["stop"] = fenster._crash_help_bisect_stop(False); ruhe()
ergebnis["ende"] = stand()
fenster._body_button_clicked("solo"); ruhe()
ergebnis["solo"] = im_spiel()
""", design="Anvil Cyberpunk")
    assert e["los"] == e["reapply"] == e["stop"] == "" and e["passt"] == []
    assert e["ende"] == e["start"]
    assert e["solo"] == ["Solo Body", "Haut B", "Tattoo", "Pistole"]


def test_hinweis_rueckfrage_und_geloeschter_koerper(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
import shutil
import anvil._mainwindow.mod_actions as MA
from anvil.core.mod_list_io import remove_mod_globally
einrichten()
fragen = []
MA.QMessageBox.question = lambda *a, **k: fragen.append(a[2]) or MA.QMessageBox.StandardButton.Yes
schalte("Pistole", False)
toasts.clear()
fenster._ctx_enable_selected([zeile("Solo Body"), zeile("Pistole")], True); ruhe()
ergebnis["hinweis"] = (list(toasts), [tr("body_lists.bodies_off", names="Solo Body")], "Pistole" in im_spiel())
fenster._ctx_enable_all(True); ruhe(); fragen.clear()
fenster._ctx_enable_all(True); ruhe()
ergebnis["fragen"] = fragen
C = Qt.CheckState.Checked
fenster._bl_apply(["Tattoo"], {"Hyst EBB": C, "Solo Body": C}); ruhe()
shutil.rmtree(mods / "Hyst EBB"); remove_mod_globally(prof, "Hyst EBB")
fenster._reload_mod_list(); ruhe()
ergebnis["weg"] = ("Tattoo" in im_spiel(), "-Tattoo" in zeilen())
fenster._ctx_enable_all(True); ruhe()
ergebnis["alle"] = ("Tattoo" in im_spiel(), "-Tattoo" in zeilen())
fenster._body_button_clicked("solo"); ruhe()
ergebnis["solo"] = ("Tattoo" in im_spiel(), "Tattoo" in zeilen())
""", design="Anvil Cyberpunk")
    assert e["hinweis"][0] == e["hinweis"][1] and e["hinweis"][2]
    assert e["fragen"] == []
    assert e["weg"] == e["alle"] == [False, True] and e["solo"] == [True, True]


def test_halbieren_ohne_koerper_und_sicherung_scheitert(hauptfenster_prozess):
    e = hauptfenster_prozess(_START + """
from anvil.core.crash import archive as A, bisect as BI
einrichten(False)
fenster._crash_help_backup = lambda: ""
fenster._crash_help_game_up = lambda: False
schalte("Hyst EBB", False)
ergebnis["start"] = im_spiel()
fenster._crash_help_bisect_start([]); ruhe()
fenster._body_button_clicked("solo"); ruhe()
solo = im_spiel()
echt = fenster._wardrobe_backup
fenster._wr_backup_for = None
fenster._wardrobe_backup = lambda: "Platte voll"
ergebnis["fehler"] = fenster._crash_help_bisect_stop(False); ruhe()
ergebnis["bleibt"] = (im_spiel() == solo, BI.load(A.base_dir(inst)) is not None)
fenster._wardrobe_backup = lambda: ""
ergebnis["stop"] = fenster._crash_help_bisect_stop(False); ruhe()
ergebnis["ende"] = im_spiel()
ergebnis["liste"] = "Haut B" in L.load_on(prof, "Solo Body")
""", design="Anvil Cyberpunk")
    assert "Haut A" in e["start"] and "Hyst EBB" not in e["start"]
    assert "Platte voll" in e["fehler"] and e["bleibt"] == [True, True]
    assert e["stop"] == "" and e["ende"] == e["start"] and e["liste"]


def test_koerper_kurz_weg_behaelt_an_aus(hauptfenster_prozess):
    """Ordner des aktiven Körpers fehlt beim Laden und kommt zurück."""
    e = hauptfenster_prozess(_START + """
einrichten()
C = Qt.CheckState.Checked
fenster._bl_apply(["Tattoo"], {"Hyst EBB": C, "Solo Body": C}); ruhe()
weg = Path.home() / "weg"
(mods / "Hyst EBB").rename(weg)
fenster._reload_mod_list(); ruhe()
schalte("Pistole", False)
weg.rename(mods / "Hyst EBB")
fenster._reload_mod_list(); ruhe()
fenster._body_button_clicked("ebb"); ruhe()
ergebnis["da"] = ("Tattoo" in im_spiel(), "Tattoo" in L.load_on(prof, "Hyst EBB"))
""", design="Anvil Cyberpunk")
    assert e["da"] == [True, True]
