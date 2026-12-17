"""Installieren einer Mod, die Default gehört, hier aber nicht zu sehen ist.

Marc 17.12.2026: statt „Mod existiert schon“ (danach blieb sie unsichtbar)
kommt das Fenster „liegt in einem anderen Profil“ -- mit „In diesem Profil
freigeben“. Ist sie in Default aus (Hauptschalter), nur ein Hinweis.
"""

import pytest

from tests.test_profile_trennen import _AUFBAU

_INSTALL = _AUFBAU + """
import zipfile
import anvil._mainwindow.install as inst_mod
import anvil.dialogs.other_profile_mod_dialog as dmod
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel
from anvil.core.mod_metadata import write_meta_ini
VORBEREITEN()
fenster._on_profile_changed("Solo")
inst_mod.QuickInstallDialog.exec = lambda self: 1
inst_mod.QuickInstallDialog.mod_name = lambda self: MOD
gesehen = []

def _exec(self):
    gesehen.append(sorted(self._knoepfe))
    ergebnis["texte"] = [l.text() for l in self.findChildren(QLabel)]
    ergebnis["knopftexte"] = {w: k.text() for w, k in self._knoepfe.items()}
    if self._schalter is not None:
        ergebnis["schalter"] = [self._schalter.topLevelItem(i).data(1, 256)
                                for i in range(self._schalter.topLevelItemCount())]
        if SCHALTER_AUS:
            self._schalter.topLevelItem(0).setCheckState(0, Qt.CheckState.Unchecked)
    self._wahl = WAHL
    return 1 if WAHL else 0

dmod.OtherProfileModDialog.exec = _exec
inst_mod.QueryOverwriteDialog.exec = lambda self: gesehen.append("alt") or 0
(inst / ".mods" / MOD / "alt.txt").write_text("alt")
z = Path.home() / (MOD + ".zip")
with zipfile.ZipFile(z, "w") as zf:
    zf.writestr(MOD + "/neu.txt", "neu")
fenster._install_archives([z])
ergebnis["gesehen"] = gesehen
ergebnis["dateien"] = sorted(p.name for p in (inst / ".mods" / MOD).iterdir() if p.name != "meta.ini")
ergebnis["solo_zeilen"] = zeilen()
ergebnis["solo_an"] = MOD in read_active_mods(profiles / "Solo")
ergebnis["default_an"] = MOD in read_active_mods(profiles / "Default")
ergebnis["vanilla_an"] = MOD in read_active_mods(profiles / "Vanilla")
ergebnis["owners"] = mo.load_owners(profiles).get(MOD, "Default")
ergebnis["geteilt"] = sm.load_shared(profiles).mods.get(MOD, [])
"""

# Nirgends gehört Default und ist für kein Profil freigegeben
_AN_IN_DEFAULT = ("def VORBEREITEN():\n"
                  "    write_active_mods(profiles / 'Default', read_active_mods(profiles / 'Default') | {'Nirgends'})\n")
_AUS_IN_DEFAULT = ("def VORBEREITEN():\n"
                   "    write_active_mods(profiles / 'Default', read_active_mods(profiles / 'Default') - {'Nirgends'})\n")
_AUS_ABER_GETEILT = _AUS_IN_DEFAULT + (
    "    d = sm.load_shared(profiles)\n"
    "    d.set_targets('Nirgends', ['Solo', 'Vanilla'])\n"
    "    sm.save_shared(profiles, d)\n")


def _lauf(hauptfenster_prozess, vorbereiten, wahl, mod="Nirgends", schalter_aus=False):
    return hauptfenster_prozess(
        f"WAHL = {wahl!r}\nMOD = {mod!r}\nSCHALTER_AUS = {schalter_aus!r}\n"
        + vorbereiten + _INSTALL)


@pytest.mark.parametrize("wahl, dateien", [
    ("use", ["alt.txt"]),
    ("replace_use", ["neu.txt"]),
    ("merge_use", ["alt.txt", "neu.txt"]),
])
def test_default_mod_hier_freigeben(hauptfenster_prozess, wahl, dateien):
    e = _lauf(hauptfenster_prozess, _AN_IN_DEFAULT, wahl)
    # Das neue Fenster statt „Mod existiert schon“, ein Schalter: dieses Profil
    assert e["gesehen"] == [["merge_use", "rename", "replace_use", "use"]]
    assert e["schalter"] == ["Solo"]
    assert any("nicht freigegeben" in t for t in e["texte"])
    assert e["knopftexte"]["use"] == "In diesem Profil freigeben (Dateien bleiben)"
    assert e["dateien"] == dateien
    # Danach hier zu sehen und an -- sie gehört weiter Default, nur freigegeben
    assert "Nirgends" in e["solo_zeilen"]
    assert e["solo_an"] and e["default_an"]
    assert e["owners"] == "Default"
    assert e["geteilt"] == ["Solo"]
    # Andere Profile bleiben, wie sie sind
    assert not e["vanilla_an"]


def test_abbrechen_aendert_nichts(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, _AN_IN_DEFAULT, "")
    assert e["dateien"] == ["alt.txt"]
    assert "Nirgends" not in e["solo_zeilen"]
    assert e["geteilt"] == []


def test_schalter_aus_ersetzt_nur(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, _AN_IN_DEFAULT, "replace_use", schalter_aus=True)
    assert e["dateien"] == ["neu.txt"]
    assert "Nirgends" not in e["solo_zeilen"]
    assert e["geteilt"] == []


def test_in_default_aus_nur_hinweis(hauptfenster_prozess):
    """2 A: der Hauptschalter in Default bleibt unberührt, das Fenster sagt, wohin sie käme."""
    e = _lauf(hauptfenster_prozess, _AUS_ABER_GETEILT, "replace")
    assert e["gesehen"] == [["merge", "rename", "replace"]]
    assert "schalter" not in e
    assert any("ausgeschaltet" in t and "Solo, Vanilla" in t for t in e["texte"])
    assert e["dateien"] == ["neu.txt"]
    assert not e["default_an"] and not e["solo_an"] and not e["vanilla_an"]
    assert e["geteilt"] == ["Solo", "Vanilla"]


def test_in_default_aus_und_nicht_freigegeben(hauptfenster_prozess):
    e = _lauf(hauptfenster_prozess, _AUS_IN_DEFAULT, "")
    assert e["gesehen"] == [["merge", "rename", "replace"]]
    assert any("nicht freigegeben" in t and "In Profilen aktivieren" in t for t in e["texte"])
    assert not e["default_an"]


def test_hier_sichtbare_default_mod_zeigt_das_alte_fenster(hauptfenster_prozess):
    # Gemeinsam ist in Solo zu sehen (geteilt und an) -- wie bisher
    e = _lauf(hauptfenster_prozess, _AN_IN_DEFAULT, "use", mod="Gemeinsam")
    assert e["gesehen"] == ["alt"]


def test_alle_ersetzen_fragt_trotzdem(hauptfenster_prozess):
    """Erst eine eigene Mod mit „Alle ersetzen“, dann die versteckte aus Default."""
    e = hauptfenster_prozess(
        "WAHL = 'use'\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n" + _AN_IN_DEFAULT + _INSTALL.replace(
            "inst_mod.QuickInstallDialog.mod_name = lambda self: MOD\n",
            "_namen = iter(['S1', MOD])\n"
            "inst_mod.QuickInstallDialog.mod_name = lambda self: next(_namen)\n").replace(
            'inst_mod.QueryOverwriteDialog.exec = lambda self: gesehen.append("alt") or 0\n',
            'inst_mod.QueryOverwriteDialog.exec = lambda self: gesehen.append("alt") or 1\n'
            'inst_mod.QueryOverwriteDialog.action = lambda self: inst_mod.OverwriteAction.REPLACE_ALL\n'
            'z0 = Path.home() / "S1.zip"\n'
            'with zipfile.ZipFile(z0, "w") as zf:\n'
            '    zf.writestr("S1/neu.txt", "neu")\n').replace(
            "fenster._install_archives([z])", "fenster._install_archives([z0, z])"))
    assert e["gesehen"] == ["alt", ["merge_use", "rename", "replace_use", "use"]]
    assert "Nirgends" in e["solo_zeilen"]


def test_uebersetzung_kommt_mit(hauptfenster_prozess):
    """Wie beim Teilen aus Default: die Übersetzung geht mit ihrer Haupt-Mod."""
    vorbereiten = _AN_IN_DEFAULT + (
        "    from anvil.core import shared_take_out as sto\n"
        "    d = sm.load_shared(profiles)\n"
        "    sto.take_out(d, 'Gemeinsam', 'Solo', fenster._shared_order())\n"
        "    sm.save_shared(profiles, d)\n"
        "    fenster._translation_pairs = lambda: {'Gemeinsam': 'Nirgends'}\n")
    e = hauptfenster_prozess(
        "WAHL = 'use'\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n" + vorbereiten + _INSTALL.replace(
            'ergebnis["geteilt"] =',
            'ergebnis["uebersetzung"] = sm.shared_names(sm.load_shared(profiles), "Solo", '
            'fenster._shared_order(), fenster._shared_exclude())\n'
            'ergebnis["geteilt"] ='))
    assert "Nirgends" in e["solo_zeilen"]
    assert "Gemeinsam" in e["uebersetzung"]


_IN_SOLO = ('ergebnis["in_solo"] = sm.shared_names(sm.load_shared(profiles), "Solo", '
            'fenster._shared_order(), fenster._shared_exclude())\n'
            'ergebnis["geteilt"] =')


def test_uebersetzung_bringt_ihre_haupt_mod_mit(hauptfenster_prozess):
    """Eine Übersetzung folgt ihrer Haupt-Mod -- allein freigegeben käme sie nie an."""
    vorbereiten = _AN_IN_DEFAULT + (
        "    from anvil.core import shared_take_out as sto\n"
        "    d = sm.load_shared(profiles)\n"
        "    sto.take_out(d, 'Gemeinsam', 'Solo', fenster._shared_order())\n"
        "    sm.save_shared(profiles, d)\n"
        "    fenster._translation_pairs = lambda: {'Nirgends': 'Gemeinsam'}\n")
    e = hauptfenster_prozess("WAHL = 'use'\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n"
                             + vorbereiten + _INSTALL.replace('ergebnis["geteilt"] =', _IN_SOLO))
    assert any("„Gemeinsam“ wird mit freigegeben" in t for t in e["texte"])
    assert {"Nirgends", "Gemeinsam"} <= set(e["in_solo"])


def test_hier_herausgenommene_uebersetzung_kommt_zurueck(hauptfenster_prozess):
    vorbereiten = _AN_IN_DEFAULT + (
        "    fenster._translation_pairs = lambda: {'Nirgends': 'Gemeinsam'}\n"
        "    d = sm.load_shared(profiles)\n"
        "    d.exceptions['Nirgends'] = ['Solo']\n"
        "    sm.save_shared(profiles, d)\n")
    e = hauptfenster_prozess("WAHL = 'use'\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n"
                             + vorbereiten + _INSTALL.replace('ergebnis["geteilt"] =', _IN_SOLO))
    assert e["gesehen"] == [["merge_use", "rename", "replace_use", "use"]]
    assert "Nirgends" in e["in_solo"]
    # Die Haupt-Mod ist schon hier -- das Fenster sagt nicht, sie käme mit
    assert not any("mit freigegeben" in t for t in e["texte"])


def test_koerper_sperre_schon_im_fenster(hauptfenster_prozess):
    """Liegt hier ein Körper einer anderen Familie: kein Freigeben, nur der Hinweis."""
    vorbereiten = _AN_IN_DEFAULT + (
        "    fenster._body_family_blocked = lambda names, profil='', only_on=False: list(names)\n")
    e = hauptfenster_prozess("WAHL = 'replace'\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n"
                             + vorbereiten + _INSTALL)
    assert e["gesehen"] == [["merge", "rename", "replace"]]
    assert any("Körper einer anderen Familie" in t for t in e["texte"])
    assert e["dateien"] == ["neu.txt"]
    assert e["geteilt"] == [] and "Nirgends" not in e["solo_zeilen"]


def test_haupt_mod_in_default_aus_nur_hinweis(hauptfenster_prozess):
    vorbereiten = _AN_IN_DEFAULT + (
        "    write_active_mods(profiles / 'Default', read_active_mods(profiles / 'Default') - {'Gemeinsam'})\n"
        "    fenster._translation_pairs = lambda: {'Nirgends': 'Gemeinsam'}\n")
    e = hauptfenster_prozess("WAHL = ''\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n"
                             + vorbereiten + _INSTALL)
    assert e["gesehen"] == [["merge", "rename", "replace"]]


def test_uebersetzung_einer_profil_mod_zeigt_das_alte_fenster(hauptfenster_prozess):
    """Die Haupt-Mod gehört Vanilla -- Default kann die Übersetzung nicht freigeben."""
    vorbereiten = _AN_IN_DEFAULT + "    fenster._translation_pairs = lambda: {'Nirgends': 'V1'}\n"
    e = hauptfenster_prozess("WAHL = 'use'\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n"
                             + vorbereiten + _INSTALL)
    assert e["gesehen"] == ["alt"]


_DRITTE_DEFAULT_MOD = (
    "    import json\n"
    "    (inst / '.mods' / 'Nirgends2').mkdir()\n"
    "    for p in ('Default', 'Vanilla', 'Solo'):\n"
    "        r = read_profile_modlist(profiles / p, profiles)\n"
    "        r.insert(r.index('Nirgends') + 1, 'Nirgends2')\n"
    "        write_profile_modlist(profiles / p, r, profiles, propagate=False)\n"
    "    f = profiles / 'Default' / 'mod_owners.json'\n"
    "    roh = json.loads(f.read_text())\n"
    "    roh['known'] = sorted(set(roh.get('known', [])) | {'Nirgends2'})\n"
    "    f.write_text(json.dumps(roh))\n"
    "    write_active_mods(profiles / 'Default', read_active_mods(profiles / 'Default') | {'Nirgends2'})\n"
    "    fenster._reload_mod_list()\n")


def test_andere_herausgenommene_uebersetzung_bleibt_draussen(hauptfenster_prozess):
    """Haupt-Mod ist hier: nur die installierte Übersetzung kommt zurück, nicht ihre Geschwister."""
    vorbereiten = _AN_IN_DEFAULT + _DRITTE_DEFAULT_MOD + (
        "    fenster._translation_pairs = lambda: {'Nirgends': 'Gemeinsam', 'Nirgends2': 'Gemeinsam'}\n"
        "    d = sm.load_shared(profiles)\n"
        "    d.exceptions['Nirgends'] = ['Solo']\n"
        "    d.exceptions['Nirgends2'] = ['Solo']\n"
        "    sm.save_shared(profiles, d)\n")
    e = hauptfenster_prozess("WAHL = 'use'\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n"
                             + vorbereiten + _INSTALL.replace('ergebnis["geteilt"] =', _IN_SOLO))
    assert e["owners"] == "Default"
    assert "Nirgends" in e["in_solo"]
    assert "Nirgends2" not in e["in_solo"]


def test_hinweis_bei_uebersetzung_nennt_die_haupt_mod(hauptfenster_prozess):
    vorbereiten = _AN_IN_DEFAULT + (
        "    write_active_mods(profiles / 'Default', read_active_mods(profiles / 'Default') - {'Gemeinsam'})\n"
        "    fenster._translation_pairs = lambda: {'Nirgends': 'Gemeinsam'}\n")
    e = hauptfenster_prozess("WAHL = ''\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n"
                             + vorbereiten + _INSTALL)
    assert any("folgt ihrer Haupt-Mod „Gemeinsam“" in t and "Schalte „Gemeinsam“ in Default an" in t
               for t in e["texte"])


def test_gesperrt_nennt_nur_die_gesperrte_mod(hauptfenster_prozess):
    """Erst das Ersetzen macht sie zur Körper-Mod: der Hinweis nennt nur, was gesperrt ist."""
    vorbereiten = _AN_IN_DEFAULT + (
        "GESPERRT = [False]\n"
        "fenster._body_family_blocked = lambda names, profil='', only_on=False: "
        "list(names) if GESPERRT[0] else []\n"
        "fenster._body_family_toast = lambda names, profil='', only_on=False: "
        "ergebnis.setdefault('toast', []).append(list(names))\n")
    e = hauptfenster_prozess("WAHL = 'replace_use'\nMOD = 'Nirgends'\nSCHALTER_AUS = False\n"
                             + vorbereiten + _INSTALL.replace(
                                 "    self._wahl = WAHL\n", "    self._wahl = WAHL\n    GESPERRT[0] = True\n"))
    assert e["toast"] == [["Nirgends"]]
    assert e["dateien"] == ["neu.txt"] and e["geteilt"] == []
