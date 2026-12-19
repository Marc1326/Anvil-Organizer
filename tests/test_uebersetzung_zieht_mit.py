"""Übersetzung zieht mit ihrer Haupt-Mod mit (Marc 16.12.): in einen anderen
Trenner, in ein anderes Profil, beim Teilen, Herausnehmen und Löschen."""

_GETRENNT = """
import json
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox
from anvil.core import mod_owners
from anvil.core import translation_follow as TF
from anvil.core.mod_list_io import read_active_mods, write_active_mods, read_profile_modlist
from anvil.core.mod_metadata import write_meta_ini
from anvil.core.translator import tr
import anvil.widgets.toast as _toast
antworten = []
QMessageBox.question = staticmethod(lambda *a, **k: antworten.pop(0) if antworten
                                    else QMessageBox.StandardButton.Yes)
fragen = []
_alt_question = QMessageBox.question
QMessageBox.question = staticmethod(lambda *a, **k: (fragen.append(a[2] if len(a) > 2 else ""),
                                                     _alt_question(*a, **k))[1])
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / "Cyberpunk2077.exe").write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
inst = im.create_instance(plugin, "Test")
mods = inst / ".mods"
prof = inst / ".profiles"
HAUPT, DE = "They Will Remember", "DE - They Will Remember"
reihe = ["Gameplay_separator", "Andere", "Optimierung_separator", DE, HAUPT, "Rest"]
for n in reihe:
    (mods / n).mkdir()
write_meta_ini(mods / DE, {"translationOf": HAUPT, "translationLang": "de"})
(prof / "modlist.txt").write_text("".join(f"+{n}\\n" for n in reihe), encoding="utf-8")
(prof / "Default").mkdir(exist_ok=True)
for p in ("A", "B", "C"):
    (prof / p).mkdir()
write_active_mods(prof / "Default", set())
write_active_mods(prof / "A", {HAUPT, DE, "Andere"})
EIGEN = globals().get("EIGEN", {HAUPT: "A", DE: "A", "Andere": "A", "Rest": "B"})
mod_owners.save_owners(prof, EIGEN, known=set(reihe))
daten = im.load_instance("Test")
daten["separate_profiles"] = True
daten["use_main_profile"] = False
daten["use_wardrobe"] = False
im.save_instance("Test", daten)
im.set_current_instance("Test")
fenster.switch_instance("Test")
fenster._on_profile_changed(globals().get("START", "A"))
app.processEvents()
toasts = []
class _T:
    def __init__(self, parent, text, *a, **k):
        toasts.append(text)
_toast.Toast = _T
import anvil._mainwindow.translation_follow as _tfm
_tfm.Toast = _T
fenster._wardrobe_backup = lambda: ""
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
def wo(name):
    o = mod_owners.load_owners(prof)
    return sorted(mod_owners.profiles_of(name, o, mod_owners.load_also(prof, o)))
def an(p):
    return sorted(n for n in read_active_mods(prof / p) if not n.endswith("separator"))
def ruht(p):
    return sorted(TF.read_resting(prof / p))
def ueber(p):
    r = read_profile_modlist(prof / p, prof)
    return r.index(DE) == r.index(HAUPT) - 1
"""


def test_in_anderen_trenner(hauptfenster_prozess):
    """Marcs Fall: Haupt-Mod nach „Gameplay“, die Übersetzung geht mit."""
    e = hauptfenster_prozess(_GETRENNT + """
ergebnis["sichtbar"] = DE in zeilen()
fenster._ctx_move_to_separator([zeilen().index(HAUPT)], "Gameplay_separator")
app.processEvents()
r = read_profile_modlist(prof / "A", prof)
ergebnis["reihe"] = r
""")
    assert e["sichtbar"] is False
    r = e["reihe"]
    assert r.index("Gameplay_separator") < r.index("They Will Remember") < r.index("Optimierung_separator")
    assert r.index("DE - They Will Remember") == r.index("They Will Remember") - 1


def test_in_anderes_profil(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETRENNT + """
fenster._ctx_move_to_profile([zeilen().index(HAUPT)], "B")
ergebnis["an"] = (wo(HAUPT), wo(DE), an("A"), an("B"), ueber("B"))
ergebnis["toasts"] = toasts[:]
# Haupt-Mod in B aus, Übersetzung ruht dort -- zurück nach A: sie ruht dann in A
fenster._on_profile_changed("B")
app.processEvents()
i = zeilen().index(HAUPT)
model._rows[i].enabled = False
fenster._on_mod_toggled(i, False)
ergebnis["b_aus"] = (an("B"), ruht("B"))
fenster._ctx_move_to_profile([zeilen().index(HAUPT)], "A")
ergebnis["zurueck"] = (wo(DE), an("A"), ruht("A"), ruht("B"))
# In A wieder an: die Übersetzung kommt mit
fenster._on_profile_changed("A")
app.processEvents()
i = zeilen().index(HAUPT)
model._rows[i].enabled = True
fenster._on_mod_toggled(i, True)
ergebnis["wieder_an"] = an("A")
""")
    assert tuple(e["an"]) == (["B"], ["B"], ["Andere"], ["DE - They Will Remember", "They Will Remember"], True)
    assert not any("Übersetzung von" in t for t in e["toasts"])
    assert tuple(e["b_aus"]) == ([], ["DE - They Will Remember"])
    assert tuple(e["zurueck"]) == (["A"], ["Andere"], ["DE - They Will Remember"], [])
    assert e["wieder_an"] == ["Andere", "DE - They Will Remember", "They Will Remember"]


def test_selbst_ausgeschaltet_bleibt_aus(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETRENNT + """
i = None
for x in fenster._current_mod_entries:
    if x.name == DE:
        x.enabled = False
fenster._write_current_modlist()
fenster._ctx_move_to_profile([zeilen().index(HAUPT)], "B")
ergebnis["b"] = (wo(DE), an("B"), ruht("B"))
""")
    assert tuple(e["b"]) == (["B"], ["They Will Remember"], [])


def test_nach_default(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETRENNT + """
fenster._ctx_move_to_profile([zeilen().index(HAUPT)], "Default")
ergebnis["d"] = (wo(HAUPT), wo(DE), an("Default"), an("A"))
""")
    assert tuple(e["d"]) == (["Default"], ["Default"],
                      ["DE - They Will Remember", "They Will Remember"], ["Andere"])


def test_uebersetzung_allein_verschoben(hauptfenster_prozess):
    """Gegenrichtung: die Haupt-Mod geht nicht mit -- Hinweis, wenn sie im Ziel fehlt."""
    e = hauptfenster_prozess("EIGEN = {'They Will Remember': 'B', 'DE - They Will Remember': 'A', "
                             "'Andere': 'A', 'Rest': 'B'}\n" + _GETRENNT + """
ergebnis["sichtbar"] = DE in zeilen()
fenster._ctx_move_to_profile([zeilen().index(DE)], "C")
ergebnis["c"] = (wo(HAUPT), wo(DE), list(toasts))
toasts.clear()
fenster._on_profile_changed("C")
app.processEvents()
fenster._ctx_move_to_profile([zeilen().index(DE)], "B")
ergebnis["b"] = (wo(HAUPT), wo(DE), list(toasts))
""")
    assert e["sichtbar"] is True
    haupt, de, toasts = e["c"]
    assert (haupt, de) == (["B"], ["C"])
    assert any("They Will Remember" in t and "C" in t for t in toasts)
    haupt, de, toasts = e["b"]
    assert (haupt, de) == (["B"], ["B"])
    assert not any("Übersetzung von" in t for t in toasts)


def test_auch_in_und_nur_hier_entfernen(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETRENNT + """
h = next(x for x in fenster._current_mod_entries if x.name == HAUPT)
fenster._apply_also_in([h], {"B": Qt.CheckState.Checked})
ergebnis["auch"] = (wo(HAUPT), wo(DE), an("B"), ueber("B"))
fenster._remove_from_this_profile([HAUPT])
ergebnis["nur_b"] = (wo(HAUPT), wo(DE), an("A"))
""")
    assert tuple(e["auch"]) == (["A", "B"], ["A", "B"],
                         ["DE - They Will Remember", "They Will Remember"], True)
    assert tuple(e["nur_b"]) == (["B"], ["B"], ["Andere"])


def test_loeschen_fragt_nach_der_uebersetzung(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETRENNT + """
antworten[:] = [QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No]
fragen.clear()
fenster._ctx_remove_mods([zeilen().index(HAUPT)])
ergebnis["nein"] = ((mods / HAUPT).is_dir(), (mods / DE).is_dir(), len(fragen),
                    tr("dialog.remove_translation_one", name=DE) in fragen)
""")
    assert tuple(e["nein"]) == (False, True, 2, True)


def test_loeschen_ja_loescht_die_uebersetzung(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETRENNT + """
antworten[:] = [QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.Yes]
fenster._ctx_remove_mods([zeilen().index(HAUPT)])
ergebnis["ja"] = ((mods / HAUPT).is_dir(), (mods / DE).is_dir())
# Ohne Übersetzung: nur eine Frage
fragen.clear()
fenster._ctx_remove_mods([zeilen().index("Andere")])
ergebnis["eine_frage"] = len(fragen)
""")
    assert tuple(e["ja"]) == (False, False)
    assert e["eine_frage"] == 1


_GETEILT = """
EIGEN = {"Andere": "A", "Rest": "B"}
START = "Default"
""" + _GETRENNT + """
from anvil.core import shared_mods
write_active_mods(prof / "Default", {HAUPT, DE})
fenster._on_profile_changed("Default")
app.processEvents()
import anvil.dialogs.share_profiles_dialog as _spd
class _Dlg:
    def __init__(self, *a, **k):
        pass
    def exec(self):
        return True
    def auswahl(self):
        return {"A": Qt.CheckState.Checked}
_spd.ShareProfilesDialog = _Dlg
def geteilt(p):
    data = shared_mods.load_shared(prof)
    return sorted(n for n in shared_mods.shared_names(
        data, p, fenster._shared_order(), fenster._shared_exclude()) if not n.endswith("separator"))
"""


def test_teilen_und_herausnehmen(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
ergebnis["geteilt"] = (geteilt("A"), an("A"))
fenster._on_profile_changed("A")
app.processEvents()
fenster._take_out_here([HAUPT])
ergebnis["heraus"] = (geteilt("A"), an("A"))
""")
    assert tuple(e["geteilt"]) == (["DE - They Will Remember", "They Will Remember"],
                            ["Andere", "DE - They Will Remember", "They Will Remember"])
    assert tuple(e["heraus"]) == ([], ["Andere"])


def test_with_translations_ketten_und_doppelte():
    from types import SimpleNamespace
    from anvil._mainwindow.translation_follow import _TranslationFollowMixin as M
    f = SimpleNamespace(_translation_pairs=lambda: {"T1": "A", "T2": "T1", "X": "B"})
    assert M._with_translations(f, ["A"]) == ["A", "T1", "T2"]
    assert M._with_translations(f, ["A", "T1"]) == ["A", "T1", "T2"]
    assert M._with_translations(f, ["C"]) == ["C"]


def test_kleiderschrank_nimmt_die_uebersetzung_mit(hauptfenster_prozess):
    from tests.test_kleiderschrank_fenster import _INSTANZ
    aufbau = (_INSTANZ
              .replace('reihe = ["Kleidung_separator", "Kleid A",',
                       'reihe = ["Kleidung_separator", "DE - Kleid A", "Kleid A",')
              .replace('json.dumps(["Kleidung_separator", "Kleid A",',
                       'json.dumps(["Kleidung_separator", "DE - Kleid A", "Kleid A",'))
    assert aufbau.count("DE - Kleid A") == 2
    e = hauptfenster_prozess(aufbau + """
from anvil.core.mod_metadata import write_meta_ini
from anvil.core import translation_follow as TF
write_meta_ini(mods / "DE - Kleid A", {"translationOf": "Kleid A", "translationLang": "de"})
fenster._reload_mod_list()
warten()
ergebnis["vorher"] = (wo("Kleid A"), wo("DE - Kleid A"))
fenster._wardrobe_put_in(["Kleid A"], None)
warten()
ergebnis["nachher"] = (wo("Kleid A"), wo("DE - Kleid A"))
ergebnis["an"] = {p: an(p) for p in ("ebb", "eve")}
ergebnis["ruht"] = {p: sorted(TF.read_resting(prof / p)) for p in ("ebb", "eve")}
# Stabil: zweimal neu laden und abgleichen ändert die Reihenfolge nicht mehr
eins = {p: reihe_von(p) for p in ("ebb", "eve")}
for _ in range(2):
    fenster._translations_fix_profiles()
    fenster._wardrobe_auto()
    warten()
    fenster._tr_fixed_for = None
    fenster._reload_mod_list()
    warten()
ergebnis["reihe"] = (eins, {p: reihe_von(p) for p in ("ebb", "eve")})
# Der Abgleich des Kleiderschranks holt sie nicht aus dem Block heraus
_plan, ordnen, _k = fenster._wardrobe_plan(fenster._wardrobe_settings())
ergebnis["ordnen"] = {p: r for p, r in ordnen.items() if p in ("ebb", "eve")}
""")
    assert e["vorher"] == [["Default"], ["Default"]]
    haupt, de = e["nachher"]
    assert haupt != ["Default"] and de == haupt
    for p in haupt:
        # Wo das Kleid an ist, ist die Übersetzung an; sonst wartet sie (gemerkt)
        if "Kleid A" in e["an"][p]:
            assert "DE - Kleid A" in e["an"][p]
        else:
            assert "DE - Kleid A" in e["ruht"][p]
    assert e["ordnen"] == {}
    eins, zwei = e["reihe"]
    assert eins == zwei
    for p, r in zwei.items():
        assert r.index("DE - Kleid A") == r.index("Kleid A") - 1, (p, r)


def test_geteilter_trenner_teilt_die_uebersetzung_mit(hauptfenster_prozess):
    """Mit der Haupt-Mod unter einen geteilten Trenner: die Übersetzung wird
    dorthin geteilt, wohin auch ihre Haupt-Mod geteilt ist."""
    e = hauptfenster_prozess(_GETEILT + """
data = shared_mods.load_shared(prof)
data.separators["Gameplay_separator"] = ["A"]
shared_mods.save_shared(prof, data)
fenster._sync_all_profiles()
ergebnis["vorher"] = geteilt("A")
fenster._ctx_move_to_separator([zeilen().index(HAUPT)], "Gameplay_separator")
app.processEvents()
fenster._sync_all_profiles()
ergebnis["nachher"] = (geteilt("A"), an("A"))
""")
    assert "They Will Remember" not in e["vorher"]
    geteilt, an = e["nachher"]
    assert {"DE - They Will Remember", "They Will Remember"} <= set(geteilt)
    assert {"DE - They Will Remember", "They Will Remember"} <= set(an)


def test_auch_hier_beim_installieren(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETRENNT + """
# Wie beim Installieren: offen ist B, die Mod kommt auch nach B und C
fenster._on_profile_changed("B")
app.processEvents()
fenster._also_chosen = {"B", "C"}
fenster._also_here(HAUPT)
# install.py reiht sie hier neu ein (Zielzeile/Auffang-Trenner), dann die anderen
from anvil._mainwindow.helpers import _read_order, _write_order
reihe_b = _read_order(fenster)
if HAUPT not in reihe_b:
    reihe_b.append(HAUPT)
_write_order(fenster, reihe_b)
fenster._also_place_others(HAUPT)
ergebnis["wo"] = (wo(HAUPT), wo(DE))
ergebnis["ueber"] = [ueber(p) for p in ("A", "B", "C")]
""")
    assert tuple(e["wo"]) == (["A", "B", "C"], ["A", "B", "C"])
    assert e["ueber"] == [True, True, True]


def test_teilen_hin_und_zurueck_laesst_nichts_allein(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
ergebnis["geteilt"] = geteilt("A")
fenster._ctx_move_to_profile([zeilen().index(HAUPT)], "B")
ergebnis["in_b"] = (wo(DE), geteilt("A"))
fenster._on_profile_changed("B")
app.processEvents()
fenster._ctx_move_to_profile([zeilen().index(HAUPT)], "Default")
data = shared_mods.load_shared(prof)
ergebnis["zurueck"] = (wo(DE), geteilt("A"), data.targets(DE), data.targets(HAUPT))
""")
    assert e["geteilt"] == ["DE - They Will Remember", "They Will Remember"]
    assert tuple(e["in_b"]) == (["B"], [])
    wo_de, geteilt, ziele_de, ziele_haupt = e["zurueck"]
    assert wo_de == ["Default"] and ziele_de == ziele_haupt
    assert ("DE - They Will Remember" in geteilt) == ("They Will Remember" in geteilt)


def test_allein_liegende_uebersetzung_bleibt_in_ihrem_trenner(hauptfenster_prozess):
    """Gehört die Übersetzung einem anderen Profil als ihre Haupt-Mod, zieht das
    Laden sie dort nicht unter einen fremden Trenner."""
    e = hauptfenster_prozess("EIGEN = {'They Will Remember': 'B', 'DE - They Will Remember': 'A', "
                             "'Andere': 'A', 'Rest': 'B', 'Optimierung_separator': 'B'}\n"
                             + _GETRENNT + """
from anvil.core.mod_list_io import write_profile_modlist
write_profile_modlist(prof / "A", ["Gameplay_separator", DE, "Andere", "Optimierung_separator",
                                   HAUPT, "Rest"], prof, propagate=False)
fenster._reload_mod_list()
vorher = read_profile_modlist(prof / "A", prof)
fenster._tr_fixed_for = None
fenster._reload_mod_list()
ergebnis["a"] = (vorher, read_profile_modlist(prof / "A", prof), "Optimierung_separator" in zeilen())
""")
    vorher, nachher, fremder_trenner = e["a"]
    assert nachher == vorher and not fremder_trenner


def test_hinweis_nicht_wenn_haupt_mod_geteilt_ankommt(hauptfenster_prozess):
    e = hauptfenster_prozess("EIGEN = {'DE - They Will Remember': 'A', 'Andere': 'A', 'Rest': 'B'}\n"
                             + _GETRENNT + """
from anvil.core import shared_mods
data = shared_mods.load_shared(prof)
data.set_targets(HAUPT, ["C"])
shared_mods.save_shared(prof, data)
write_active_mods(prof / "Default", {HAUPT})
fenster._sync_all_profiles()
fenster._reload_mod_list()
toasts.clear()
fenster._ctx_move_to_profile([zeilen().index(DE)], "C")
ergebnis["c"] = (wo(DE), [t for t in toasts if "Übersetzung von" in t])
""")
    assert tuple(e["c"]) == (["C"], [])


def test_default_teilt_uebersetzung_wie_haupt_mod(hauptfenster_prozess):
    """Egal auf welchem Weg (Collection, Fenster, Trennerwechsel) die Haupt-Mod
    geteilt wurde: der Abgleich teilt ihre Übersetzung genauso."""
    e = hauptfenster_prozess(_GETEILT + """
data = shared_mods.load_shared(prof)
data.set_targets(HAUPT, ["A"])
data.exceptions[HAUPT] = ["C"]
shared_mods.save_shared(prof, data)
fenster._sync_all_profiles()
data = shared_mods.load_shared(prof)
ergebnis["d"] = (data.targets(DE), data.exceptions.get(DE), geteilt("A"))
""")
    ziele, ausnahmen, in_a = e["d"]
    assert ziele == ["A"] and ausnahmen == ["C"]
    assert "DE - They Will Remember" in in_a


_OHNE = ("START = 'Default'\n" + _GETRENNT
         .replace('reihe = ["Gameplay_separator", "Andere", "Optimierung_separator", DE, HAUPT, "Rest"]',
                  'reihe = ["Gameplay_separator", HAUPT, "Andere", "Deutsch_separator", DE, "Rest"]')
         .replace('write_meta_ini(mods / DE, {"translationOf": HAUPT, "translationLang": "de"})', 'pass')
         .replace('daten["separate_profiles"] = True', 'daten["separate_profiles"] = False')
         .replace('fenster.switch_instance("Test")', 'fenster._translations_auto_link = lambda: False\nfenster.switch_instance("Test")'))


def test_ohne_trennung_bleibt_uebersetzung_an_wo_haupt_mod_eigen_an(hauptfenster_prozess):
    e = hauptfenster_prozess(_OHNE + """
from anvil.core import shared_mods
ergebnis["sep"] = fenster._separation_on()
write_active_mods(prof / "Default", {HAUPT, DE, "Andere", "Rest"})
write_active_mods(prof / "A", {HAUPT})
data = shared_mods.load_shared(prof)
data.separators["Deutsch_separator"] = ["A"]
shared_mods.save_shared(prof, data)
fenster._sync_all_profiles()
ergebnis["vorher"] = an("A")
ergebnis["d0"] = read_profile_modlist(prof / "Default", prof)
# Jetzt verknuepfen (wie automatisch) und laden -> Lade-Richten
write_meta_ini(mods / DE, {"translationOf": HAUPT, "translationLang": "de"})
fenster._wardrobe_game_running = lambda: False
fenster._tr_fixed_for = None
fenster._reload_mod_list()
app.processEvents()
fenster._sync_all_profiles()
ergebnis["default"] = read_profile_modlist(prof / "Default", prof)
ergebnis["nachher"] = an("A")
ergebnis["ruht"] = ruht("A")
""")
    assert e["nachher"] == e["vorher"]


def test_geteilte_uebersetzung_einzeln_ausschalten(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
fenster._on_profile_changed("A"); app.processEvents()
ergebnis["vorher"] = (geteilt("A"), an("A"), DE in fenster._shared_forced)
ok = fenster._translation_toggle(DE, False)
data = shared_mods.load_shared(prof)
ergebnis["nach_aus"] = (ok, an("A"), geteilt("A"), data.targets(DE), data.exceptions.get(DE), data.applied.get("A"),
                        sorted(e.name for e in fenster._current_mod_entries if e.enabled))
fenster._reload_mod_list(); app.processEvents()
ergebnis["nach_reload"] = (an("A"), sorted(e.name for e in fenster._current_mod_entries if e.enabled))
""")
    ok, an_a = e["nach_aus"][0], e["nach_aus"][1]
    assert ok and "DE - They Will Remember" not in an_a
    assert "DE - They Will Remember" not in e["nach_reload"][0]


def test_einzeln_geteilte_uebersetzung_beim_start_gleich_da(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
from anvil.core.mod_list_io import write_profile_modlist
import anvil.core.mod_translations as T
_orig = T.place_above
T.place_above = lambda order, links: list(order)
_like = fenster._translations_share_like_main
fenster._translations_share_like_main = lambda: False
alt = ["Gameplay_separator", DE, "Andere", "Optimierung_separator", HAUPT, "Rest"]
for p in ("Default", "A", "B", "C"):
    write_profile_modlist(prof / p, alt, prof, propagate=False)
data = shared_mods.load_shared(prof)
data.separators["Optimierung_separator"] = ["A"]
data.set_targets(DE, ["A"])
shared_mods.save_shared(prof, data)
fenster._reload_mod_list(); app.processEvents()
fenster._sync_all_profiles()
ergebnis["alt"] = (geteilt("A"), an("A"), read_profile_modlist(prof / "A", prof))
# Neuer Start mit der neuen Version, offen ist A
T.place_above = _orig
del fenster._translations_share_like_main
fenster._tr_fixed_for = None
fenster._on_profile_changed("A"); app.processEvents()
ergebnis["nach_start"] = (geteilt("A"), an("A"), read_profile_modlist(prof / "A", prof),
                          sorted(e.name for e in fenster._current_mod_entries if e.enabled))
fenster._reload_mod_list(); app.processEvents()
ergebnis["nach_reload"] = (geteilt("A"), an("A"), read_profile_modlist(prof / "A", prof))
""")
    assert "DE - They Will Remember" in e["nach_start"][1]
    assert "DE - They Will Remember" in e["nach_start"][3]


def test_haupt_raus_und_wieder_rein_uebersetzung_kommt_mit(hauptfenster_prozess):
    """Haupt-Mod einzeln geteilt, in A herausgenommen, in Default wieder nach A geteilt."""
    e = hauptfenster_prozess(_GETEILT + """
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
ergebnis["1_geteilt"] = (geteilt("A"), an("A"))
fenster._on_profile_changed("A"); app.processEvents()
fenster._take_out_here([HAUPT])
data = shared_mods.load_shared(prof)
ergebnis["2_raus"] = (geteilt("A"), an("A"), data.exceptions.get(HAUPT), data.exceptions.get(DE))
fenster._on_profile_changed("Default"); app.processEvents()
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
data = shared_mods.load_shared(prof)
ergebnis["3_wieder"] = (geteilt("A"), an("A"), data.targets(HAUPT), data.targets(DE), data.exceptions.get(HAUPT), data.exceptions.get(DE))
fenster._on_profile_changed("A"); app.processEvents()
ergebnis["4_in_a"] = (an("A"), sorted(x.name for x in fenster._current_mod_entries if x.enabled))
""")
    assert "DE - They Will Remember" in e["3_wieder"][0]
    assert "DE - They Will Remember" in e["4_in_a"][0]


def test_uebersetzung_einzeln_aus_erneut_teilen_holt_zurueck(hauptfenster_prozess):
    """Übersetzung einzeln aus (Reiter), dann in Default die Haupt-Mod erneut teilen."""
    e = hauptfenster_prozess(_GETEILT + """
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
fenster._on_profile_changed("A"); app.processEvents()
ok = fenster._translation_toggle(DE, False)
data = shared_mods.load_shared(prof)
ergebnis["1_aus"] = (ok, geteilt("A"), an("A"), data.exceptions.get(DE))
fenster._on_profile_changed("Default"); app.processEvents()
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
data = shared_mods.load_shared(prof)
ergebnis["2_wieder"] = (geteilt("A"), an("A"), data.targets(DE), data.exceptions.get(DE))
""")
    assert e["1_aus"][0] and "DE - They Will Remember" not in e["1_aus"][2]
    # Erneut teilen ohne Änderung holt sie nicht zurück (das geht im Profil selbst)
    assert "DE - They Will Remember" not in e["2_wieder"][1] and e["2_wieder"][3] == ["A"]


_OHNE_TRENNUNG = "START = 'Default'\n" + _GETRENNT.replace('daten["separate_profiles"] = True', 'daten["separate_profiles"] = False')


def test_ohne_trennung_haupt_selbst_aus_uebersetzung_ruht(hauptfenster_prozess):
    e = hauptfenster_prozess(_OHNE_TRENNUNG + """
from anvil.core import shared_mods
from anvil.core.mod_list_io import write_profile_modlist
import anvil.core.mod_translations as T
ergebnis["getrennt"] = fenster._separation_on()
_orig = T.place_above
T.place_above = lambda order, links: list(order)
alt = ["Gameplay_separator", DE, "Andere", "Optimierung_separator", HAUPT, "Rest"]
for p in ("Default", "A", "B", "C"):
    write_profile_modlist(prof / p, alt, prof, propagate=False)
write_active_mods(prof / "Default", {HAUPT, DE})
write_active_mods(prof / "A", {"Andere"})   # Haupt-Mod in A eigen, gerade aus
data = shared_mods.load_shared(prof)
data.separators["Gameplay_separator"] = ["A"]      # DE kommt über den Trenner
shared_mods.save_shared(prof, data)
fenster._reload_mod_list(); app.processEvents()
fenster._sync_all_profiles()
ergebnis["1_alt"] = (an("A"), ruht("A"), shared_mods.load_shared(prof).applied)
T.place_above = _orig
fenster._tr_fixed_for = None
fenster._on_profile_changed("A"); app.processEvents()
fenster._reload_mod_list(); app.processEvents()
fenster._sync_all_profiles()
ergebnis["2_neu"] = (an("A"), ruht("A"), read_profile_modlist(prof / "Default", prof))
# Haupt-Mod in A anschalten (Haken)
i = zeilen().index(HAUPT)
model._rows[i].enabled = True
fenster._on_mod_toggled(i, True)
ergebnis["3_haupt_an"] = (an("A"), ruht("A"))
# Gegenprobe ohne Lade-Richten: Haupt-Mod an -> DE kommt mit?
""")
    assert "DE - They Will Remember" in e["3_haupt_an"][0]


_TRENNER_A = """
data = shared_mods.load_shared(prof)
data.separators["Optimierung_separator"] = ["A"]
shared_mods.save_shared(prof, data)
fenster._sync_all_profiles()
d = shared_mods.load_shared(prof)
ergebnis["1_ueber_trenner"] = (geteilt("A"), an("A"), d.mods, d.exceptions)
fenster._on_profile_changed("A"); app.processEvents()
fenster._take_out_here([HAUPT])
d = shared_mods.load_shared(prof)
ergebnis["2_heraus"] = (geteilt("A"), an("A"), d.mods, d.exceptions)
fenster._on_profile_changed("Default"); app.processEvents()
"""


def test_alte_ausnahme_der_haupt_mod_haelt_uebersetzung_nicht_draussen(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + _TRENNER_A + """
# Trenner aus A nehmen (Fenster am Trenner, A aus)
_Dlg.auswahl = lambda self: {"A": Qt.CheckState.Unchecked}
fenster._ctx_share_to_profiles([zeilen().index("Optimierung_separator")])
d = shared_mods.load_shared(prof)
ergebnis["3_trenner_aus"] = (geteilt("A"), an("A"), d.mods, d.separators, d.exceptions)
# Haupt-Mod einzeln nach A teilen
_Dlg.auswahl = lambda self: {"A": Qt.CheckState.Checked}
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
d = shared_mods.load_shared(prof)
ergebnis["4_einzeln"] = (geteilt("A"), an("A"), d.mods, d.separators, d.exceptions)
fenster._reload_mod_list(); app.processEvents()
ergebnis["5_reload"] = (geteilt("A"), an("A"))
""")
    assert "DE - They Will Remember" in e["4_einzeln"][0]


def test_ok_im_fenster_holt_nur_neu_angehakte_zurueck(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
_Dlg.auswahl = lambda self: {"A": Qt.CheckState.Checked}
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
fenster._on_profile_changed("A"); app.processEvents()
ok = fenster._translation_toggle(DE, False)
d = shared_mods.load_shared(prof)
ergebnis["1_de_aus_in_A"] = (ok, an("A"), d.mods, d.exceptions)
fenster._on_profile_changed("Default"); app.processEvents()
# Fenster nur fuer B oeffnen: A bleibt wie es war (angehakt), B kommt dazu
_Dlg.auswahl = lambda self: {"A": Qt.CheckState.Checked, "B": Qt.CheckState.Checked}
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
d = shared_mods.load_shared(prof)
ergebnis["2_nur_B_dazu"] = (an("A"), an("B"), d.mods, d.exceptions)
""")
    assert "DE - They Will Remember" not in e["2_nur_B_dazu"][0]
    assert "DE - They Will Remember" in e["2_nur_B_dazu"][1]


def test_einzeln_ausgeschaltete_uebersetzung_im_profil_wieder_an(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
fenster._ctx_share_to_profiles([zeilen().index(HAUPT)])
fenster._on_profile_changed("A"); app.processEvents()
fenster._translation_toggle(DE, False)
ergebnis["aus"] = an("A")
ok = fenster._translation_toggle(DE, True)
data = shared_mods.load_shared(prof)
ergebnis["an"] = (ok, an("A"), data.exceptions.get(DE))
fenster._reload_mod_list(); app.processEvents()
ergebnis["reload"] = an("A")
""")
    assert "DE - They Will Remember" not in e["aus"]
    ok, an_a, ausnahme = e["an"]
    assert ok and "DE - They Will Remember" in an_a and ausnahme is None
    assert "DE - They Will Remember" in e["reload"]
