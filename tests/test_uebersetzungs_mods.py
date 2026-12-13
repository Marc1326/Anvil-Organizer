"""Übersetzungs-Mods hängen an ihrer Mod (Marc 13.12.)."""

from anvil.core import mod_translations as T

KANDIDATEN = [
    ("Native Settings UI", "Native Settings UI"),
    ("NCA - Nameless Cyberpunk Additions", "NCA - Nameless Cyberpunk Additions"),
    ("RedWindows", "RedWindows"),
    ("Immersive Third Person", "Immersive Third Person"),
]


def test_sprache_aus_dem_namen():
    assert T.guess_lang("DE - NCA Einstellungen") == "de"
    assert T.guess_lang("Immersive Third Person - German Translation") == "de"
    assert T.guess_lang("RedWindows - German") == "de"
    assert T.guess_lang("Traduction française RedWindows") == ""  # „française“ unbekannt
    assert T.guess_lang("RedWindows - French") == "fr"
    # Ohne Trenner oder Übersetzungswort keine Sprache
    assert T.guess_lang("RedWindows French") == ""
    assert T.guess_lang("French Glam Atelier Store") == ""
    assert T.guess_lang("CZ Scorpion EVO 3") == ""
    assert T.guess_lang("IT Begins") == ""
    assert T.guess_lang("DEcal Pack") == "" and T.guess_lang("Desert Eagle") == ""
    assert T.guess_lang("[FR] RedWindows") == "fr"
    assert T.guess_lang("NewGamePlus 1.2.0 German Translation") == "de"
    assert T.guess_lang("RedWindows [PT-BR]") == "pt"
    assert T.guess_lang("Russian translation for NCA") == "ru"
    # Kurze Kürzel nur am Rand -- „it“ mitten im Namen ist Englisch
    assert T.guess_lang("Make it rain") == ""
    assert T.guess_lang("Kerenzikov Texte - IT") == "it"


def test_original_aus_dem_namen():
    assert T.guess_original("DE - NCA Einstellungen", KANDIDATEN) == \
        "NCA - Nameless Cyberpunk Additions"
    assert T.guess_original("RedWindows - German", KANDIDATEN) == "RedWindows"
    assert T.guess_original("DE - RedWindows Texte", KANDIDATEN) == "RedWindows"
    assert T.guess_original("Immersive Third Person - German Translation",
                            KANDIDATEN) == "Immersive Third Person"
    assert T.guess_original("DE - Etwas ganz anderes", KANDIDATEN) == ""
    # CamelCase, keine Übersetzung als Original, Gleichstand: der kürzere
    andere = [("TraumaTeamCoverage", "TraumaTeamCoverage"),
              ("They Will Remember - German", "They Will Remember - German"),
              ("They Will Remember", "They Will Remember"),
              ("NightCityAlliesGermanTranslation", "NightCityAlliesGermanTranslation"),
              ("Night City Allies - AIO", "Night City Allies - AIO")]
    assert T.guess_original("DE - TraumaTeam Coverage Texte", andere) == "TraumaTeamCoverage"
    assert T.guess_original("DE - They Will Remember Texte", andere) == "They Will Remember"
    assert T.guess_original("DE - Night City Allies Einstellungen", andere) == \
        "Night City Allies - AIO"


def test_kuerzel_jede_sprache_einmal():
    assert T.badge(["de"]) == "DE"
    assert T.badge(["de", "de"]) == "DE"
    assert T.badge(["fr", "de"]) == "DE FR"
    assert T.badge([""]) == "?"
    assert T.is_stale("1.2", "1.1") and not T.is_stale("1.2", "1.2")
    assert not T.is_stale("v1.2", "1.2") and not T.is_stale(" 1.2 ", "V1.2")
    assert not T.is_stale("1.3", "")      # beim Verknüpfen ohne Version: keine Warnung


def test_uebersetzung_direkt_ueber_das_original():
    assert T.place_above(["A", "Orig", "T1", "B", "T2"], {"T1": "Orig", "T2": "Orig"}) == \
        ["A", "T1", "T2", "Orig", "B"]
    assert T.place_above(["T", "A"], {"T": "Weg"}) == ["T", "A"]


_AUFBAU = """
from pathlib import Path
from anvil.core.mod_list_io import write_global_modlist, ensure_profile_modlists, write_active_mods
from anvil.core.mod_metadata import write_meta_ini, read_meta_ini
from anvil.models.mod_list_model import COL_MARKERS
from PySide6.QtCore import Qt
inst = Path.home() / "inst"
profiles = inst / ".profiles"
(profiles / "Default").mkdir(parents=True)
order = ["DE - RedWindows Texte", "DE - RedWindows Snap", "RedWindows", "Andere"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_meta_ini(inst / ".mods" / "RedWindows", {"version": "1.2"})
write_global_modlist(profiles, order)
ensure_profile_modlists(profiles)
write_active_mods(profiles / "Default", {"DE - RedWindows Texte", "RedWindows"})
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Default"
# Diese Tests verknüpfen von Hand (automatisch: test_automatisch_*)
fenster._translations_auto_link = lambda: False
def verknuepfe(n, lang="de", seen="1.2"):
    write_meta_ini(inst / ".mods" / n, {"translationOf": "RedWindows", "translationLang": lang,
                                        "translationSeen": seen})
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
def markierung(name):
    i = zeilen().index(name)
    idx = model.index(i, COL_MARKERS)
    return model.data(idx, Qt.ItemDataRole.DisplayRole), model.data(idx, Qt.ItemDataRole.ToolTipRole)
"""


def test_verknuepft_versteckt_kuerzel_und_update(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU + """
fenster._reload_mod_list()
ergebnis["vorher"] = zeilen()
verknuepfe("DE - RedWindows Texte")
verknuepfe("DE - RedWindows Snap", seen="1.1")
fenster._reload_mod_list()
ergebnis["nachher"] = zeilen()
ergebnis["markierung"] = markierung("RedWindows")
# Reiter im Mod-Fenster
tabs = fenster._translation_tabs("RedWindows")
ergebnis["reiter"] = [t for _w, t in tabs]
ergebnis["kein_reiter"] = fenster._translation_tabs("Andere")
# Schalten im Reiter: wie in der Mod-Liste, Reihenfolge bleibt
fenster._translation_toggle("DE - RedWindows Snap", True)
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
ergebnis["an"] = sorted(read_active_mods(profiles / "Default"))
ergebnis["datei"] = read_profile_modlist(profiles / "Default", profiles)
# „ist aktuell“ nimmt das ⚠
fenster._translation_mark_current("DE - RedWindows Snap", "RedWindows")
ergebnis["aktuell"] = markierung("RedWindows")[0]
# Lösen: steht wieder in der Liste
fenster._translation_unlink("DE - RedWindows Snap")
ergebnis["geloest"] = zeilen()
# Abgeschaltet: alles wie vorher
fenster.instance_manager.load_instance = lambda _n: {"use_translations": "false"}
fenster._reload_mod_list()
ergebnis["aus"] = (zeilen(), markierung("RedWindows")[0])
""")
    assert "DE - RedWindows Texte" in e["vorher"]
    assert e["nachher"] == ["RedWindows", "Andere"]
    text, tip = e["markierung"]
    assert text == "DE ⚠"
    assert "DE - RedWindows Snap" in tip
    assert e["reiter"] == ["Übersetzung"]
    assert e["kein_reiter"] == []
    assert e["an"] == ["DE - RedWindows Snap", "DE - RedWindows Texte", "RedWindows"]
    assert e["datei"][:3] == ["DE - RedWindows Texte", "DE - RedWindows Snap", "RedWindows"]
    assert e["aktuell"] == "DE"
    assert e["geloest"] == ["DE - RedWindows Snap", "RedWindows", "Andere"]
    assert e["aus"] == [["DE - RedWindows Texte", "DE - RedWindows Snap", "RedWindows", "Andere"], ""]


def test_verknuepfen_ueber_das_fenster(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU + """
fenster._reload_mod_list()
import anvil.dialogs.translation_link_dialog as D
gesehen = {}
class Fake(D.TranslationLinkDialog):
    def exec(self):
        gesehen["vorschlag"] = self.original.currentData()
        gesehen["sprache"] = self.lang.currentData()
        return 1
D.TranslationLinkDialog = Fake
fenster._translation_link("DE - RedWindows Texte")
ergebnis["gesehen"] = gesehen
ergebnis["meta"] = {k: v for k, v in read_meta_ini(inst / ".mods" / "DE - RedWindows Texte").items()
                    if k.startswith("translation")}
ergebnis["zeilen"] = zeilen()
""")
    assert e["gesehen"] == {"vorschlag": "RedWindows", "sprache": "de"}
    assert e["meta"] == {"translationOf": "RedWindows", "translationLang": "de",
                         "translationSeen": "1.2", "translationAuto": ""}
    assert "DE - RedWindows Texte" not in e["zeilen"]


def test_reihenfolge_getrennt_umbenennen_loeschen_teilen(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU + """
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
import anvil._mainwindow.mod_actions as MA
fenster._reload_mod_list()
verknuepfe("DE - RedWindows Texte")
verknuepfe("DE - RedWindows Snap")
fenster._reload_mod_list()
# Original ganz nach oben/unten: die Übersetzungen bleiben direkt darüber
fenster._ctx_move_to_edge([zeilen().index("RedWindows")], top=False)
ergebnis["unten"] = read_profile_modlist(profiles / "Default", profiles)
fenster._ctx_move_to_edge([zeilen().index("RedWindows")], top=True)
ergebnis["oben"] = read_profile_modlist(profiles / "Default", profiles)
# Original gehört (getrennte Profile) einem anderen Profil: nichts ausblenden
fenster._owner_hidden = {"RedWindows"}
ergebnis["fremd"] = fenster._translation_links()
fenster._owner_hidden = set()
# Aus Default geteilt: der Schalter im Reiter darf nichts ändern
fenster._shared_forced = {"DE - RedWindows Texte"}
fenster._on_shared_toggle_refused = lambda _n: None
ergebnis["geteilt"] = (fenster._translation_toggle("DE - RedWindows Texte", False),
                       "DE - RedWindows Texte" in read_active_mods(profiles / "Default"))
fenster._shared_forced = set()
# Umbenennen des Originals: die Verknüpfung zieht mit
MA.get_text_input = lambda *a, **k: ("RedWindows Neu", True)
fenster._do_redeploy = lambda: None
fenster._rename_mod_folder("RedWindows", "RedWindows")
ergebnis["umbenannt"] = (read_meta_ini(inst / ".mods" / "DE - RedWindows Texte")["translationOf"],
                         zeilen())
# Löschen des Originals: Verknüpfung gelöst, Übersetzungen wieder in der Liste
fenster._delete_mod_folders(["RedWindows Neu"])
ergebnis["geloescht"] = (read_meta_ini(inst / ".mods" / "DE - RedWindows Snap").get("translationOf", ""),
                         zeilen())
""")
    unten = e["unten"]
    assert unten[-3:] == ["DE - RedWindows Texte", "DE - RedWindows Snap", "RedWindows"]
    assert e["oben"][:3] == ["DE - RedWindows Texte", "DE - RedWindows Snap", "RedWindows"]
    assert e["fremd"] == {}
    assert e["geteilt"] == [False, True]
    assert e["umbenannt"][0] == "RedWindows Neu"
    assert "DE - RedWindows Texte" not in e["umbenannt"][1]
    assert e["geloescht"][0] == ""
    assert "DE - RedWindows Snap" in e["geloescht"][1]


def test_verknuepfen_setzt_ueber_das_original(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU + """
from anvil.core.mod_list_io import read_profile_modlist, write_global_modlist
write_global_modlist(profiles, ["RedWindows", "Andere", "DE - RedWindows Texte", "DE - RedWindows Snap"])
from anvil.core.mod_list_io import ensure_profile_modlists
(profiles / "Default" / "modlist.txt").unlink(missing_ok=True)
ensure_profile_modlists(profiles)
fenster._reload_mod_list()
import anvil.dialogs.translation_link_dialog as D
class Fake(D.TranslationLinkDialog):
    def exec(self):
        return 1
D.TranslationLinkDialog = Fake
fenster._translation_link("DE - RedWindows Texte")
ergebnis["datei"] = read_profile_modlist(profiles / "Default", profiles)
""")
    d = e["datei"]
    assert d.index("DE - RedWindows Texte") == d.index("RedWindows") - 1


def test_kette_und_kreis_verlieren_nichts():
    # Kette C→A→B: beide über das oberste Original, keiner fällt heraus
    assert T.place_above(["S_separator", "C", "X", "A", "B"], {"C": "A", "A": "B"}) == \
        ["S_separator", "X", "C", "A", "B"]
    # Kreis: alles bleibt, wo es ist
    assert T.place_above(["A", "X", "B"], {"A": "B", "B": "A"}) == ["A", "X", "B"]
    assert T.root_of("C", {"C": "A", "A": "B"}) == "B"
    assert T.root_of("A", {"A": "B", "B": "A"}) == ""


def test_kein_trennerwechsel():
    """Liegt das Original unter einem anderen Trenner, bleibt die Übersetzung
    in ihrem -- ein Wechsel könnte sie in anderen Profilen an- oder ausschalten."""
    order = ["A_separator", "T", "a", "B_separator", "Orig"]
    assert T.place_above(order, {"T": "Orig"}) == order
    # Unter-Trenner sind keine Grenze
    order = ["A_separator", "Orig", "Sub_subseparator", "T"]
    assert T.place_above(order, {"T": "Orig"}) == ["A_separator", "T", "Orig", "Sub_subseparator"]


def test_andere_profile_kette_bg3_schalter_menue(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU + """
from anvil.core.mod_list_io import read_profile_modlist, write_profile_modlist, write_active_mods
(profiles / "Vanilla").mkdir()
# Vanilla hat eine eigene Reihenfolge: Übersetzung unter dem Original
write_profile_modlist(profiles / "Vanilla", ["RedWindows", "DE - RedWindows Texte",
                      "DE - RedWindows Snap", "Andere"], profiles, propagate=False)
write_active_mods(profiles / "Vanilla", {"RedWindows"})
fenster._get_profile_list = lambda: ["Default", "Vanilla"]
verknuepfe("DE - RedWindows Texte")
fenster._tr_fixed_for = None
fenster._reload_mod_list()
v = read_profile_modlist(profiles / "Vanilla", profiles)
ergebnis["vanilla"] = v.index("DE - RedWindows Texte") == v.index("RedWindows") - 1
# Kette: Snap als Übersetzung der Übersetzung -> nicht ausgeblendet, nichts verloren
write_meta_ini(inst / ".mods" / "DE - RedWindows Snap", {"translationOf": "DE - RedWindows Texte",
                                                        "translationLang": "de"})
fenster._reload_mod_list()
ergebnis["kette"] = (zeilen(), sorted(read_profile_modlist(profiles / "Default", profiles)))
# Rechtsklick „verknüpfen“ nicht bei einer Mod, die selbst Übersetzungen hat
ergebnis["hat_eigene"] = (fenster._translation_has_own("RedWindows"),
                          fenster._translation_has_own("Andere"))
# Körper-Sperre im Reiter-Schalter
fenster._body_family_blocked = lambda names, only_on=False: True
gezeigt = []
fenster._body_family_toast = lambda names, only_on=False: gezeigt.append(names)
ergebnis["koerper"] = (fenster._translation_toggle("Andere", True), gezeigt)
# Schalter aus / BG3: nichts ausgeblendet, kein Reiter
fenster.instance_manager.load_instance = lambda _n: {"use_translations": "false"}
ergebnis["aus"] = (fenster._translations_on(), fenster._translation_tabs("RedWindows"))
fenster.instance_manager.load_instance = lambda _n: {}
fenster._bg3_installer = object()
ergebnis["bg3"] = fenster._translations_on()
fenster._bg3_installer = None
""")
    assert e["vanilla"]
    zeilen, alle = e["kette"]
    assert "DE - RedWindows Snap" in zeilen
    assert alle == sorted(["DE - RedWindows Texte", "DE - RedWindows Snap", "RedWindows", "Andere"])
    assert e["hat_eigene"] == [True, False]
    assert e["koerper"][0] is False and e["koerper"][1] == [["Andere"]]
    assert e["aus"] == [False, []]
    assert e["bg3"] is False


def test_rechtsklick_nicht_bei_trennern_und_eigenen_originalen():
    import inspect
    from anvil._mainwindow import mod_context_menu as M
    quelle = inspect.getsource(M)
    i = quelle.index("act_translation = None")
    teil = quelle[i:i + 600]
    for wort in ("is_separator", "is_subseparator", "is_foreign", "_translation_has_own"):
        assert wort in teil


def test_anderer_trenner_bleibt_sichtbar():
    links = {"DE - X": "X"}
    assert T.apart(["A_separator", "DE - X", "B_separator", "X"], links) == {"DE - X"}
    assert T.apart(["A_separator", "DE - X", "X", "B_separator"], links) == set()
    # Unter-Trenner sind keine Grenze
    assert T.apart(["A_separator", "DE - X", "U_subseparator", "X"], links) == set()


def test_anderer_trenner_warnung_und_lade_durchlauf(hauptfenster_prozess):
    e = hauptfenster_prozess("""
from pathlib import Path
from anvil.core.mod_list_io import (write_global_modlist, ensure_profile_modlists,
    write_active_mods, read_profile_modlist, write_profile_modlist)
from anvil.core.mod_metadata import write_meta_ini
from anvil.models.mod_list_model import COL_MARKERS
from PySide6.QtCore import Qt
inst = Path.home() / "inst"
profiles = inst / ".profiles"
(profiles / "Default").mkdir(parents=True)
order = ["A_separator", "DE - X", "B_separator", "X", "Y"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
ensure_profile_modlists(profiles)
write_active_mods(profiles / "Default", {"DE - X", "X"})
write_meta_ini(inst / ".mods" / "DE - X", {"translationOf": "X", "translationLang": "de"})
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Default"
fenster._get_profile_list = lambda: ["Default"]
gesichert, geplant, log = [], [], []
fenster._wardrobe_backup = lambda: gesichert.append(1) or ""
fenster._schedule_redeploy = lambda *a, **k: geplant.append(1)
fenster._log_panel.add_log = lambda lvl, text: log.append(text)
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
def markierung(name):
    idx = model.index(zeilen().index(name), COL_MARKERS)
    return model.data(idx, Qt.ItemDataRole.DisplayRole), model.data(idx, Qt.ItemDataRole.ToolTipRole)
# 1) Anderer Trenner: sichtbar, ⚠ am Original
fenster._tr_fixed_for = None
fenster._reload_mod_list()
ergebnis["getrennt"] = ("DE - X" in zeilen(), markierung("X"), gesichert[:], geplant[:])
# 2) In denselben Trenner gezogen: ausgeblendet, kein ⚠
write_profile_modlist(profiles / "Default", ["A_separator", "B_separator", "X", "DE - X", "Y"],
                      profiles, propagate=False)
fenster._reload_mod_list()
# 3) Lade-Durchlauf (neue Instanz): Spiel läuft -> nichts
fenster._tr_fixed_for = None
fenster._wardrobe_game_running = lambda: True
fenster._reload_mod_list()
ergebnis["spiel"] = (read_profile_modlist(profiles / "Default", profiles), fenster._tr_fixed_for)
# 4) Spiel aus: Sicherung, Log, Redeploy, Anzeige gleich richtig
fenster._wardrobe_game_running = lambda: False
fenster._reload_mod_list()
ergebnis["gerichtet"] = (read_profile_modlist(profiles / "Default", profiles), "DE - X" in zeilen(),
                         markierung("X")[0], len(gesichert), len(geplant) > 0, log[:],
                         zeilen())
""")
    sichtbar, (badge, tip), gesichert, _geplant = e["getrennt"]
    assert sichtbar and badge == "DE ⚠" and "anderen Trenner" in tip
    assert gesichert == []                       # nichts zu richten -> keine Sicherung
    reihe, fertig = e["spiel"]
    assert reihe.index("DE - X") > reihe.index("X") and fertig is None
    reihe, sichtbar, badge, n_sich, redeploy, log, z = e["gerichtet"]
    assert reihe.index("DE - X") == reihe.index("X") - 1
    assert not sichtbar and badge == "DE"
    assert n_sich == 1 and redeploy
    assert any("Default" in t for t in log)
    assert z.index("X") < z.index("Y")


def test_sicheres_original():
    kand = [("RedWindows", "RedWindows"), ("RedWindows Snap 1.0.1", "RedWindows Snap 1.0.1"),
            ("Cyberbane - Nomad Expansion", "Cyberbane - Nomad Expansion"),
            ("CyberBane", "CyberBane"), ("TraumaTeamCoverage", "TraumaTeamCoverage"),
            ("The Passenger", "The Passenger"), ("The Passenger Settings", "The Passenger Settings"),
            ("Add hot girls - 4K", "Add hot girls - 4K"),
            ("Add hot girls - NSFW - 4K", "Add hot girls - NSFW - 4K"),
            ("DE - Andere Texte", "DE - Andere Texte")]
    # eindeutig
    assert T.sure_original("DE - RedWindows Texte", kand) == "RedWindows"
    assert T.sure_original("DE - RedWindows Snap Einstellungen", kand) == "RedWindows Snap 1.0.1"
    assert T.sure_original("DE - CyberBane Nomad Texte", kand) == "Cyberbane - Nomad Expansion"
    assert T.sure_original("DE - TraumaTeam Coverage Texte", kand) == "TraumaTeamCoverage"
    # nicht eindeutig oder fehlt
    assert T.sure_original("DE - The Passenger Einstellungen", kand) == ""
    assert T.sure_original("DE - Add hot girls Einstellungen", kand) == ""
    assert T.sure_original("DE - CyberBane Corpo Texte", kand) == ""
    assert T.sure_original("DE - VNS Texte", [("VNS", "VNS")]) == ""      # zu kurz
    assert T.sure_original("DE - Andere", kand) == ""                     # nur Übersetzungen
    assert T.guess_lang("NightCityAlliesGermanTranslation") == "de"


def test_automatisch_verknuepfen(hauptfenster_prozess):
    e = hauptfenster_prozess("""
from pathlib import Path
from anvil.core.mod_list_io import (write_global_modlist, ensure_profile_modlists,
    write_active_mods, read_profile_modlist)
from anvil.core.mod_metadata import write_meta_ini, read_meta_ini
from anvil.models.mod_list_model import COL_MARKERS
from PySide6.QtCore import Qt
inst = Path.home() / "inst"
profiles = inst / ".profiles"
(profiles / "Default").mkdir(parents=True)
order = ["A_separator", "RedWindows", "DE - RedWindows Texte", "DE - Unklar Texte",
         "Unklar Eins", "Unklar Zwei", "Andere"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_meta_ini(inst / ".mods" / "RedWindows", {"version": "1.2"})
write_global_modlist(profiles, order)
ensure_profile_modlists(profiles)
write_active_mods(profiles / "Default", {"RedWindows", "DE - RedWindows Texte"})
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Default"
fenster._get_profile_list = lambda: ["Default"]
gesichert, log = [], []
fenster._wardrobe_backup = lambda: gesichert.append(1) or ""
fenster._schedule_redeploy = lambda *a, **k: None
fenster._log_panel.add_log = lambda lvl, text: log.append(text)
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
def markierung(name):
    idx = model.index(zeilen().index(name), COL_MARKERS)
    return model.data(idx, Qt.ItemDataRole.DisplayRole), model.data(idx, Qt.ItemDataRole.ToolTipRole)
meta = lambda n: read_meta_ini(inst / ".mods" / n)
# Spiel läuft: nichts
fenster._wardrobe_game_running = lambda: True
fenster._reload_mod_list()
ergebnis["spiel"] = (meta("DE - RedWindows Texte").get("translationOf", ""), gesichert[:])
# Spiel aus: eindeutig -> verknüpft, unklar -> sichtbar mit ⚠
fenster._wardrobe_game_running = lambda: False
fenster._reload_mod_list()
ergebnis["auto"] = (meta("DE - RedWindows Texte").get("translationOf"),
                    meta("DE - RedWindows Texte").get("translationLang"),
                    meta("DE - RedWindows Texte").get("translationSeen"),
                    zeilen(), markierung("RedWindows")[0], markierung("DE - Unklar Texte"),
                    read_profile_modlist(profiles / "Default", profiles), len(gesichert),
                    len(log))
# Gelöst bleibt gelöst
fenster._translation_unlink("DE - RedWindows Texte")
fenster._tr_auto_checked = None
fenster._reload_mod_list()
ergebnis["geloest"] = ("DE - RedWindows Texte" in zeilen(),
                       meta("DE - RedWindows Texte").get("translationOf", ""),
                       markierung("DE - RedWindows Texte")[0])
# Nach dem Installieren: neue Mod wird beim nächsten Laden geprüft
(inst / ".mods" / "Andere - German").mkdir()
order2 = read_profile_modlist(profiles / "Default", profiles) + ["Andere - German"]
from anvil.core.mod_list_io import write_profile_modlist
write_profile_modlist(profiles / "Default", order2, profiles, propagate=False)
fenster._reload_mod_list()
ergebnis["neu"] = (meta("Andere - German").get("translationOf", ""), "Andere - German" in zeilen())
# Schalter aus: keine automatische Verknüpfung
(inst / ".mods" / "RedWindows - Deutsch").mkdir()
fenster.instance_manager.load_instance = lambda _n: {"use_translations": "false"}
write_profile_modlist(profiles / "Default", order2 + ["RedWindows - Deutsch"], profiles,
                      propagate=False)
fenster._reload_mod_list()
ergebnis["aus"] = meta("RedWindows - Deutsch").get("translationOf", "")
""")
    assert e["spiel"] == ["", []]
    of, lang, seen, z, badge, (u_badge, u_tip), reihe, n_sich, n_log = e["auto"]
    assert (of, lang, seen) == ("RedWindows", "de", "1.2")
    assert "DE - RedWindows Texte" not in z and badge == "DE"
    assert u_badge == "DE ⚠" and "nicht sicher" in u_tip
    assert reihe.index("DE - RedWindows Texte") == reihe.index("RedWindows") - 1
    assert n_sich == 1 and n_log >= 1
    sichtbar, of2, badge2 = e["geloest"]
    assert sichtbar and of2 == "" and badge2 == ""
    assert e["neu"] == ["Andere", False]
    assert e["aus"] == ""


def test_version_im_namen_der_uebersetzung():
    from anvil.core import mod_translations as T
    assert T.version_in_name("NewGamePlus 1.2.0 German Translation") == "1.2.0"
    assert T.version_in_name("DE - Foo v2.1 Texte") == "2.1"
    assert T.version_in_name("DE - CyberBane Nomad Texte") == ""
    assert T.version_in_name("Mod 4K Edition") == ""
