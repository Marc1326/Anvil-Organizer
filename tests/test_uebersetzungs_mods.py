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
                         "translationSeen": "1.2"}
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
