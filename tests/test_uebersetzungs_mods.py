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
    assert T.guess_lang("RedWindows French") == "fr"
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


def test_kuerzel_jede_sprache_einmal():
    assert T.badge(["de"]) == "DE"
    assert T.badge(["de", "de"]) == "DE"
    assert T.badge(["fr", "de"]) == "DE FR"
    assert T.badge([""]) == "?"
    assert T.is_stale("1.2", "1.1") and not T.is_stale("1.2", "1.2")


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
