"""Installieren einer Mod, die schon in einem anderen Profil liegt.

Marc 09.12.2026: In EBB „VTK Vanilla HD - Head“ installiert, die schon in
Vanilla lag -- es kam nur „Mod existiert schon“, danach war sie in EBB nicht
zu sehen. Jetzt fragt ein eigenes Fenster: auch hier nutzen, ersetzen,
eigene Mod oder abbrechen.
"""

import pytest

from tests.test_profile_trennen import _AUFBAU

_INSTALL = _AUFBAU + """
import zipfile
import anvil._mainwindow.install as inst_mod
import anvil.dialogs.other_profile_mod_dialog as dmod
from PySide6.QtCore import Qt
from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
fenster._multi_profile_on = lambda: getrennt[0] and fenster._current_profile_path.name != "Default"
(profiles / "Extra").mkdir()
write_profile_modlist(profiles / "Extra", read_profile_modlist(profiles / "Vanilla"), profiles,
                      propagate=False)
write_active_mods(profiles / "Extra", set())
fenster._on_profile_changed("Solo")
inst_mod.QuickInstallDialog.exec = lambda self: 1
gesehen = []

def _exec(self):
    gesehen.append(sorted(self._knoepfe))
    if self._schalter is not None:
        for i in range(self._schalter.topLevelItemCount()):
            item = self._schalter.topLevelItem(i)
            profil = item.data(1, 256)
            ergebnis.setdefault("schalter", {})[profil] = [
                item.checkState(0) == Qt.CheckState.Checked, bool(item.flags() & Qt.ItemFlag.ItemIsEnabled)]
            if profil in SCHALTER:
                item.setCheckState(0, Qt.CheckState.Checked if SCHALTER[profil] else Qt.CheckState.Unchecked)
        ergebnis["use_aktiv"] = self._knoepfe["use"].isEnabled()
    self._wahl = WAHL
    return 1 if WAHL else 0

dmod.OtherProfileModDialog.exec = _exec
_init = dmod.OtherProfileModDialog.__init__

def _init_merken(self, *a, **k):
    ergebnis["versionen"] = [k["installed"], k["new"]]
    _init(self, *a, **k)

dmod.OtherProfileModDialog.__init__ = _init_merken
inst_mod.QueryOverwriteDialog.exec = lambda self: gesehen.append("alt") or 0
write_meta_ini(inst / ".mods" / "V1", {"version": "1.0", "category": "5", "notes": "meins"})
(inst / ".mods" / "V1" / "alt.txt").write_text("alt")
z = Path.home() / "V1.zip"
with zipfile.ZipFile(z, "w") as zf:
    zf.writestr("V1/neu.txt", "neu")
Path(str(z) + ".meta").write_text("[General]\\nmodID = 7054\\nfileID = 2\\nversion = 1.1\\n")
fenster._install_archives([z])
owners = mo.load_owners(profiles)
ergebnis["gesehen"] = gesehen
ergebnis["dateien"] = sorted(p.name for p in (inst / ".mods" / "V1").iterdir() if p.name != "meta.ini")
ergebnis["profile"] = sorted(mo.profiles_of("V1", owners, mo.load_also(profiles, owners)))
ergebnis["solo"] = "V1" in zeilen()
ergebnis["vanilla_an"] = "V1" in read_active_mods(profiles / "Vanilla")
ergebnis["version"] = read_meta_ini(inst / ".mods" / "V1").get("version", "")
ergebnis["kategorie"] = [read_meta_ini(inst / ".mods" / "V1").get(k, "") for k in ("category", "notes")]
ergebnis["ordner"] = sorted(p.name for p in (inst / ".mods").iterdir() if p.name.startswith("V1"))
liste_extra = read_profile_modlist(profiles / "Extra")
liste_solo = read_profile_modlist(profiles / "Solo")
ergebnis["trenner"] = [sm.separator_of("V1", liste_extra) if "V1" in liste_extra else None,
                       sm.separator_of("V1", read_profile_modlist(profiles / "Vanilla"))]
"""


@pytest.mark.parametrize("wahl, dateien, profile, version", [
    ("use", ["alt.txt"], ["Solo", "Vanilla"], "1.0"),
    ("replace_use", ["neu.txt"], ["Solo", "Vanilla"], "1.1"),
    ("", ["alt.txt"], ["Vanilla"], "1.0"),            # Abbrechen
])
def test_mod_aus_anderem_profil_installieren(hauptfenster_prozess, wahl, dateien, profile,
                                             version):
    ergebnis = hauptfenster_prozess(f"WAHL = {wahl!r}\nSCHALTER = {{}}\n" + _INSTALL)
    # Das neue Fenster statt „Mod existiert schon“, mit Schaltern je Profil:
    # Vanilla an und fest (liegt dort), dieses Profil an, die anderen aus
    assert ergebnis["gesehen"] == [["merge_use", "rename", "replace_use", "use"]]
    assert ergebnis["schalter"] == {"Vanilla": [True, False], "Solo": [True, True],
                                    "Extra": [False, True]}
    assert ergebnis["dateien"] == dateien
    assert ergebnis["profile"] == profile
    assert ergebnis["solo"] is (wahl != "")
    assert ergebnis["version"] == version
    assert ergebnis["vanilla_an"]   # in Vanilla bleibt sie an


def test_eigene_mod_zeigt_das_alte_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("WAHL = 'use'\nSCHALTER = {}\n" + _INSTALL.replace(
        'fenster._on_profile_changed("Solo")', 'fenster._on_profile_changed("Vanilla")'))
    assert ergebnis["gesehen"] == ["alt"]
    assert ergebnis["profile"] == ["Vanilla"]


# ── Fenster ──────────────────────────────────────────────────────────

@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("hier, neuer, knoepfe, empfohlen", [
    (True, True, ["merge_use", "rename", "replace_use", "use"], "replace_use"),
    (True, False, ["merge_use", "rename", "replace_use", "use"], "use"),
    (False, True, ["merge", "rename", "replace"], "replace"),
    (False, False, ["merge", "rename", "replace"], "rename"),
])
def test_fenster_knoepfe_und_empfehlung(app, hier, neuer, knoepfe, empfohlen):
    from anvil.dialogs.other_profile_mod_dialog import OtherProfileModDialog
    dlg = OtherProfileModDialog(None, name="Kopf", profiles=["Vanilla"], installed="3.0",
                                new="3.1", newer=neuer, can_use_here=hier,
                                all_profiles=["Vanilla", "EBB", "EBBP"], current="EBB")
    assert dlg.chosen() == ({"EBB"} if hier else set())
    assert sorted(dlg._knoepfe) == knoepfe
    assert [w for w, k in dlg._knoepfe.items() if k.isDefault()] == [empfohlen]
    dlg._knoepfe["rename"].click()
    assert dlg.choice() == "rename"


def test_texte_in_allen_sprachen():
    import json
    from pathlib import Path
    locales = Path(__file__).resolve().parents[1] / "anvil" / "locales"
    schluessel = {lang: set(json.loads((locales / f"{lang}.json").read_text("utf-8"))["otherprof"])
                  for lang in ("de", "en", "es", "fr", "it", "pt", "ru")}
    assert len({frozenset(s) for s in schluessel.values()}) == 1


def test_mehrere_profile_auf_einmal(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(
        "WAHL = 'use'\nSCHALTER = {'Extra': True}\n" + _INSTALL)
    assert ergebnis["profile"] == ["Extra", "Solo", "Vanilla"]
    assert ergebnis["solo"]
    # In Extra eingereiht wie hier -- unter dem naechsten Trenner, den Extra hat
    # (der Vanilla-Trenner gehoert nicht dazu); in Vanilla bleibt alles
    assert ergebnis["trenner"] == ["Allgemein_separator", "Vanilla_separator"]
    assert ergebnis["dateien"] == ["alt.txt"]


def test_nur_anderes_profil_ohne_dieses(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(
        "WAHL = 'use'\nSCHALTER = {'Solo': False, 'Extra': True}\n" + _INSTALL)
    assert ergebnis["profile"] == ["Extra", "Vanilla"]
    assert not ergebnis["solo"]
    # Eingereiht wie beim Besitzer Vanilla -- aber nicht unter dessen Trenner
    assert ergebnis["trenner"] == ["Allgemein_separator", "Vanilla_separator"]


def test_ohne_neues_profil_ist_nutzen_grau(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(
        "WAHL = ''\nSCHALTER = {'Solo': False}\n" + _INSTALL.replace(
            'ergebnis["use_aktiv"] = self._knoepfe["use"].isEnabled()',
            'ergebnis["use_aktiv"] = self._knoepfe["use"].isEnabled() if not SCHALTER else '
            '(self._schalter_geaendert() or self._knoepfe["use"].isEnabled())'))
    assert ergebnis["use_aktiv"] is False


def test_ersetzen_behaelt_kategorie_und_notizen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("WAHL = 'replace_use'\nSCHALTER = {}\n" + _INSTALL)
    assert ergebnis["dateien"] == ["neu.txt"]
    assert ergebnis["kategorie"] == ["5", "meins"]


def test_ohne_mehrfach_profil_nur_ersetzen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("WAHL = 'replace'\nSCHALTER = {}\n" + _INSTALL.replace(
        'fenster._multi_profile_on = lambda: getrennt[0] and fenster._current_profile_path.name != "Default"',
        'fenster._multi_profile_on = lambda: False'))
    assert ergebnis["gesehen"] == [["merge", "rename", "replace"]]
    assert ergebnis["dateien"] == ["neu.txt"]
    assert ergebnis["profile"] == ["Vanilla"]


def test_neuer_name_legt_eigene_mod_an(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("WAHL = 'rename'\nSCHALTER = {}\n" + _INSTALL.replace(
        "inst_mod.QuickInstallDialog.exec = lambda self: 1\n",
        "inst_mod.QuickInstallDialog.exec = lambda self: 1\n"
        "_namen = iter(['V1', 'V1 EBB'])\n"
        "inst_mod.QuickInstallDialog.mod_name = lambda self: next(_namen)\n"))
    assert ergebnis["gesehen"] == [["merge_use", "rename", "replace_use", "use"]]
    assert ergebnis["ordner"] == ["V1", "V1 EBB"]
    assert ergebnis["dateien"] == ["alt.txt"]
    assert ergebnis["profile"] == ["Vanilla"]


def test_alle_ersetzen_fragt_trotzdem_bei_fremder_mod(hauptfenster_prozess):
    """Erst eine eigene Mod mit „Alle ersetzen“, dann eine aus Vanilla."""
    ergebnis = hauptfenster_prozess("WAHL = 'use'\nSCHALTER = {}\n" + _INSTALL.replace(
        'inst_mod.QueryOverwriteDialog.exec = lambda self: gesehen.append("alt") or 0\n',
        'inst_mod.QueryOverwriteDialog.exec = lambda self: gesehen.append("alt") or 1\n'
        'inst_mod.QueryOverwriteDialog.action = lambda self: inst_mod.OverwriteAction.REPLACE_ALL\n'
        'z0 = Path.home() / "S1.zip"\n'
        'with zipfile.ZipFile(z0, "w") as zf:\n'
        '    zf.writestr("S1/neu.txt", "neu")\n').replace(
        "fenster._install_archives([z])", "fenster._install_archives([z0, z])"))
    assert ergebnis["gesehen"] == ["alt", ["merge_use", "rename", "replace_use", "use"]]
    assert ergebnis["dateien"] == ["alt.txt"]
    assert ergebnis["profile"] == ["Solo", "Vanilla"]


def test_zusammenfuehren_mischt_ein_und_nutzt_hier(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("WAHL = 'merge_use'\nSCHALTER = {}\n" + _INSTALL)
    assert ergebnis["dateien"] == ["alt.txt", "neu.txt"]
    assert ergebnis["profile"] == ["Solo", "Vanilla"]
    assert ergebnis["kategorie"] == ["5", "meins"]


def test_versionen_aus_den_dateinamen(hauptfenster_prozess):
    """Die .meta traegt die Version der Mod-Seite -- der Dateiname die der Datei."""
    ergebnis = hauptfenster_prozess("WAHL = ''\nSCHALTER = {}\n" + _INSTALL.replace(
        '{"version": "1.0", "category": "5", "notes": "meins"}',
        '{"version": "9.9", "installationFile": "V1-7054-1-0-1700000000.zip", '
        '"category": "5", "notes": "meins"}'))
    assert ergebnis["versionen"] == ["1.0", "1.1"]


def test_gescheiterte_installation_aendert_keine_profile(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("WAHL = 'merge_use'\nSCHALTER = {'Extra': True}\n" + _INSTALL.replace(
        "inst_mod.QuickInstallDialog.exec = lambda self: 1\n",
        "inst_mod.QuickInstallDialog.exec = lambda self: 1\n"
        "inst_mod.ModInstaller.install_from_extracted = lambda self, *a, **k: None\n"
        "inst_mod.QMessageBox.warning = lambda *a, **k: None\n"
        "vorher_solo = read_profile_modlist(profiles / 'Solo')\n").replace(
        'ergebnis["version"] =',
        'ergebnis["solo_gleich"] = read_profile_modlist(profiles / "Solo") == vorher_solo\n'
        'ergebnis["version"] ='))
    assert ergebnis["profile"] == ["Vanilla"]
    assert ergebnis["solo_gleich"]
