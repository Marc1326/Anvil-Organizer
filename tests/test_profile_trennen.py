"""Profile trennen: jedes Profil zeigt nur seine eigenen Mods."""

import zipfile

import pytest

from anvil.core import mod_owners as mo
from anvil.core import shared_mods as sm
from anvil.core.mod_list_io import (
    read_active_mods, remove_mod_globally, rename_mod_globally,
    write_active_mods, write_global_modlist,
)

ORDER = [
    "Allgemein_separator", "Gemeinsam", "Nirgends",
    "Vanilla_separator", "V1", "V2",
    "Solo_separator", "S1",
]


@pytest.fixture
def profiles(tmp_path):
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla", "Solo"):
        (d / name).mkdir(parents=True)
    write_global_modlist(d, ORDER)
    write_active_mods(d / "Vanilla", {"Gemeinsam", "V1", "V2"})
    write_active_mods(d / "Solo", {"Gemeinsam", "S1"})
    return d


# ── Einschalten: automatisch sortieren ───────────────────────────────

def test_sortieren_nach_an_und_aus(profiles):
    owners = mo.auto_sort(profiles, ORDER)
    assert owners == {"V1": "Vanilla", "V2": "Vanilla", "S1": "Solo",
                      "Vanilla_separator": "Vanilla", "Solo_separator": "Solo"}
    # In mehreren Profilen an: Default, mit beiden geteilt
    assert sm.load_shared(profiles).mods == {"Gemeinsam": ["Solo", "Vanilla"]}


def test_sortieren_aendert_im_spiel_nichts(profiles):
    vorher = {p: read_active_mods(profiles / p) for p in ("Vanilla", "Solo", "Default")}
    mo.auto_sort(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER, set(mo.load_owners(profiles)))
    mo.enforce_owners(profiles, ORDER)
    for p in ("Vanilla", "Solo"):
        assert read_active_mods(profiles / p) == vorher[p], p
    # Default ist der Hauptschalter: Geteiltes ist dort an
    assert read_active_mods(profiles / "Default") == vorher["Default"] | {"Gemeinsam"}


def test_einschalten_mit_default_aus_verliert_nichts(profiles):
    """Prueferbefund 30.11.: in mehreren Profilen an, in Default aus (Datei da)."""
    write_active_mods(profiles / "Default", set())
    mo.auto_sort(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER, set(mo.load_owners(profiles)))
    mo.enforce_owners(profiles, ORDER)
    assert "Gemeinsam" in read_active_mods(profiles / "Vanilla")
    assert "Gemeinsam" in read_active_mods(profiles / "Solo")
    assert read_active_mods(profiles / "Default") == {"Gemeinsam"}
    # Ausschalten: Default wieder wie vorher, die Profile behalten ihre Mod
    mo.forget_known(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER)
    assert read_active_mods(profiles / "Default") == set()
    assert "Gemeinsam" in read_active_mods(profiles / "Vanilla")
    assert "Gemeinsam" in read_active_mods(profiles / "Solo")


def test_auch_in_default_an_bleibt_in_default(profiles):
    write_active_mods(profiles / "Default", {"V1"})
    owners = mo.auto_sort(profiles, ORDER)
    assert "V1" not in owners
    assert sm.load_shared(profiles).mods["V1"] == ["Vanilla"]


def test_frameworks_gehoeren_niemandem(profiles):
    owners = mo.auto_sort(profiles, ORDER, keep={"S1"})
    assert "S1" not in owners
    mo.enforce_owners(profiles, ORDER, keep={"S1"})
    assert "S1" in read_active_mods(profiles / "Solo")


def test_passende_zuordnung_bleibt(profiles):
    mo.save_owners(profiles, {"Nirgends": "Solo"})
    assert mo.auto_sort(profiles, ORDER)["Nirgends"] == "Solo"


# ── Was ein Profil zeigt ─────────────────────────────────────────────

def test_sichtbar_nur_eigenes(profiles):
    owners = mo.auto_sort(profiles, ORDER)
    assert mo.visible_names(owners, "Vanilla", ORDER) == {
        "Vanilla_separator", "V1", "V2"}
    assert mo.visible_names(owners, "Default", ORDER) == {
        "Allgemein_separator", "Gemeinsam", "Nirgends"}


def test_trenner_erscheint_mit_eigener_mod():
    owners = {"S1": "Vanilla"}  # Trenner gehoert Default
    assert "Solo_separator" in mo.visible_names(owners, "Vanilla", ORDER)


def test_ausgeblendete_trenner_bilden_bloecke():
    hidden = {"Solo_separator", "S1", "Nirgends"}
    assert mo.hidden_separator_blocks(hidden, ORDER) == {"Solo_separator", "S1"}


# ── Fremdes ist aus ──────────────────────────────────────────────────

def test_fremdes_wird_ausgeschaltet(profiles):
    mo.auto_sort(profiles, ORDER)
    write_active_mods(profiles / "Vanilla", {"V1", "S1"})
    assert mo.enforce_owners(profiles, ORDER) == {"Vanilla"}
    assert read_active_mods(profiles / "Vanilla") == {"V1"}


def test_geteiltes_bleibt_an(profiles):
    mo.auto_sort(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER)
    mo.enforce_owners(profiles, ORDER)
    assert "Gemeinsam" in read_active_mods(profiles / "Vanilla")


def test_ohne_sortierung_wird_nichts_ausgeschaltet(profiles):
    """Sicherheitsgurt: sonst waeren beim Einschalten alle Profile leer."""
    assert mo.enforce_owners(profiles, ORDER) == set()
    assert read_active_mods(profiles / "Vanilla") == {"Gemeinsam", "V1", "V2"}


def test_ausschalten_vergisst_die_bekannten(profiles):
    mo.auto_sort(profiles, ORDER)
    mo.forget_known(profiles)
    assert mo.load_known(profiles) is None
    assert mo.load_owners(profiles)["V1"] == "Vanilla"
    # In der Zwischenzeit in Vanilla eingeschaltet -- darf nicht weg
    write_active_mods(profiles / "Vanilla", {"V1", "S1"})
    assert mo.enforce_owners(profiles, ORDER) == set()


# ── Neu installiert ──────────────────────────────────────────────────

def test_neue_mod_gehoert_dem_aktuellen_profil(profiles):
    mo.auto_sort(profiles, ORDER)
    neu = ORDER + ["Frisch"]
    assert mo.adopt_new(profiles, neu, "Solo") == ["Frisch"]
    assert mo.load_owners(profiles)["Frisch"] == "Solo"
    assert mo.adopt_new(profiles, neu, "Solo") == []


def test_neue_mod_in_default_bleibt_default(profiles):
    mo.auto_sort(profiles, ORDER)
    assert mo.adopt_new(profiles, ORDER + ["Frisch"], "Default") == []
    assert "Frisch" not in mo.load_owners(profiles)


def test_ohne_sortierung_wird_erst_sortiert(profiles):
    mo.adopt_new(profiles, ORDER, "Vanilla")
    assert mo.load_owners(profiles)["V1"] == "Vanilla"
    assert mo.load_known(profiles) == set(ORDER)


# ── Verschieben ──────────────────────────────────────────────────────

def test_nach_default_verschieben_nimmt_an_mit(profiles):
    mo.auto_sort(profiles, ORDER)
    mo.move(profiles, ["V1"], "Default", ORDER)
    assert "V1" not in mo.load_owners(profiles)
    assert "V1" in read_active_mods(profiles / "Default")
    assert "V1" not in read_active_mods(profiles / "Vanilla")


def test_trenner_nimmt_seine_mods_mit(profiles):
    mo.auto_sort(profiles, ORDER)
    mo.move(profiles, ["Vanilla_separator"], "Default", ORDER)
    owners = mo.load_owners(profiles)
    assert not {"Vanilla_separator", "V1", "V2"} & set(owners)
    assert {"V1", "V2"} <= read_active_mods(profiles / "Default")


def test_geteiltes_ins_profil_bleibt_dort_an(profiles):
    """Gemeinsam ist aus Default nach Vanilla geteilt und wandert ganz
    dorthin -- der naechste Abgleich darf es dort nicht ausschalten."""
    mo.auto_sort(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER)
    mo.move(profiles, ["Gemeinsam"], "Vanilla", ORDER)
    exclude = set(mo.load_owners(profiles))
    sm.sync_profiles(profiles, ORDER, exclude)
    mo.enforce_owners(profiles, ORDER)
    assert "Gemeinsam" in read_active_mods(profiles / "Vanilla")
    # Solo hatte sie nur geteilt -- jetzt nicht mehr
    assert "Gemeinsam" not in read_active_mods(profiles / "Solo")
    assert sm.load_shared(profiles).mods == {}


# ── Umbenennen, Loeschen, Sicherung ──────────────────────────────────

def test_mod_umbenennen_zieht_mit(profiles):
    mo.auto_sort(profiles, ORDER)
    rename_mod_globally(profiles, "V1", "V1 Neu")
    assert mo.load_owners(profiles)["V1 Neu"] == "Vanilla"
    assert "V1 Neu" in mo.load_known(profiles)


def test_mod_loeschen_raeumt_auf(profiles):
    mo.auto_sort(profiles, ORDER)
    remove_mod_globally(profiles, "V1")
    assert "V1" not in mo.load_owners(profiles)
    assert "V1" not in mo.load_known(profiles)


def test_geloeschtes_profil_gibt_an_default(profiles):
    mo.auto_sort(profiles, ORDER)
    mo.remove_profile(profiles, "Vanilla")
    assert "Vanilla" not in mo.load_owners(profiles).values()


def test_profil_umbenennen(profiles):
    mo.auto_sort(profiles, ORDER)
    # Anvil benennt erst den Ordner um, dann die Zuordnung
    (profiles / "Vanilla").rename(profiles / "Koerper V")
    mo.rename_profile(profiles, "Vanilla", "Koerper V")
    assert mo.load_owners(profiles)["V1"] == "Koerper V"


def test_umbenennen_erbt_nichts_von_altem_namen(profiles):
    mo.save_owners(profiles, {"S1": "Alt", "V1": "Vanilla"})
    (profiles / "Vanilla").rename(profiles / "Alt")
    mo.rename_profile(profiles, "Vanilla", "Alt")
    assert mo.load_owners(profiles) == {"V1": "Alt"}


def test_besitzer_ohne_profil_gehoert_default(profiles):
    """Etwa nach einer Sicherung, die ein geloeschtes Profil kennt."""
    mo.save_owners(profiles, {"V1": "Weg"}, known=set(ORDER))
    assert mo.load_owners(profiles) == {}
    assert "V1" in mo.visible_names(mo.load_owners(profiles), "Default", ORDER)


def test_sicherung_nimmt_zuordnung_mit(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip
    mo.auto_sort(profiles, ORDER)
    mods = tmp_path / ".mods"
    mods.mkdir()
    ziel = tmp_path / "s.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)
    with zipfile.ZipFile(ziel) as zf:
        assert "profiles/Default/mod_owners.json" in zf.namelist()


def test_kaputte_datei_bricht_nichts(profiles):
    (profiles / "Default" / mo.OWNERS_FILE).write_text("{kaputt")
    assert mo.load_owners(profiles) == {}
    assert mo.load_known(profiles) is None


def test_einstellung_wird_gespeichert(tmp_path):
    from anvil.core.instance_manager import InstanceManager
    (tmp_path / "X").mkdir()
    (tmp_path / "X" / ".anvil.ini").write_text("[General]\ngame_path=/x\n")
    im = InstanceManager.__new__(InstanceManager)
    im._base = tmp_path
    daten = im.load_instance("X")
    daten["separate_profiles"] = True
    im.save_instance("X", daten)
    assert mo.separation_enabled(im.load_instance("X"))


# ── Was ist neu ──────────────────────────────────────────────────────

def test_was_ist_neu_nach_update():
    from anvil.core.whats_new import is_due
    assert is_due("1.9.0", "2.0.0", True)
    assert is_due("1.9.0", "1.10.0", True)
    assert not is_due("2.0.0", "2.0.0", True)
    assert not is_due("2.1.0", "2.0.0", True)


def test_was_ist_neu_nicht_bei_frischer_installation():
    from anvil.core.whats_new import is_due
    assert not is_due("", "2.0.0", False)
    # Update von einer Version, die sich noch nichts merkte
    assert is_due("", "2.0.0", True)


# ── Echtes Hauptfenster ──────────────────────────────────────────────

_AUFBAU = """
from pathlib import Path
from anvil.core import mod_owners as mo, shared_mods as sm
from anvil.core.mod_list_io import (
    write_global_modlist, read_active_mods, write_active_mods, read_global_modlist,
    read_profile_modlist, write_profile_modlist)

inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["Allgemein_separator", "Gemeinsam", "Nirgends",
         "Vanilla_separator", "V1", "V2",
         "Solo_separator", "S1",
         "Vanilla2_separator", "V3"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Vanilla", {"Gemeinsam", "V1", "V2", "V3"})
write_active_mods(profiles / "Solo", {"Gemeinsam", "S1"})
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')

getrennt = [False]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()

def zeilen():
    return [r.folder_name for r in model._rows]

def bereich():
    # Aus Default Geteiltes steht ausgegraut in der Liste
    return [r.folder_name for r in model._rows
            if r.is_shared and not r.is_separator]

ergebnis["vorher"] = zeilen()
getrennt[0] = True
fenster._apply_separation_change(False)
"""


def test_einschalten_im_echten_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
ergebnis["vanilla"] = zeilen()
ergebnis["vanilla_bereich"] = bereich()
ergebnis["vanilla_aktiv"] = sorted(read_active_mods(profiles / "Vanilla"))
fenster._on_profile_changed("Solo")
ergebnis["solo"] = zeilen()
fenster._on_profile_changed("Default")
ergebnis["default"] = zeilen()
""")
    assert len(ergebnis["vorher"]) == 10
    # Gemeinsam ist jetzt aus Default geteilt -- und bleibt an seinem Platz
    assert ergebnis["vanilla"] == ["Allgemein_separator", "Gemeinsam",
                                   "Vanilla_separator", "V1", "V2",
                                   "Vanilla2_separator", "V3"]
    assert ergebnis["vanilla_bereich"] == ["Gemeinsam"]
    # Im Spiel aendert sich nichts
    assert ergebnis["vanilla_aktiv"] == ["Gemeinsam", "V1", "V2", "V3"]
    assert ergebnis["solo"] == ["Allgemein_separator", "Gemeinsam",
                                "Solo_separator", "S1"]
    assert ergebnis["default"] == ["Allgemein_separator", "Gemeinsam", "Nirgends"]


def test_alle_an_schaltet_nichts_fremdes_ein(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
from PySide6.QtWidgets import QMessageBox
QMessageBox.question = lambda *a, **k: QMessageBox.StandardButton.Yes
fenster._ctx_enable_all(True)
ergebnis["aktiv"] = sorted(read_active_mods(profiles / "Vanilla"))
""")
    assert "S1" not in ergebnis["aktiv"]
    assert "Nirgends" not in ergebnis["aktiv"]


def test_umsortieren_rutscht_nicht_in_fremden_trenner(hauptfenster_prozess):
    """V3 ans Ende von Vanilla ziehen: davor liegt der unsichtbare Solo-Block."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
assert zeilen()[5] == "Vanilla2_separator"
assert model._move_single_row(6, 5)
fenster._on_mods_reordered()
neu = read_profile_modlist(profiles / "Vanilla")
ergebnis["trenner"] = sm.separator_of("V3", neu)
ergebnis["solo_kinder"] = sm.separator_children("Solo_separator", neu)
""")
    assert ergebnis["trenner"] == "Vanilla_separator"
    assert ergebnis["solo_kinder"] == ["S1"]


def test_nach_default_verschieben_im_echten_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
zeile = zeilen().index("V1")
ergebnis["ziele"] = fenster._move_targets()
fenster._ctx_move_to_profile([zeile], "Default")
ergebnis["vanilla"] = zeilen()
ergebnis["default_aktiv"] = sorted(read_active_mods(profiles / "Default"))
ergebnis["vanilla_aktiv"] = sorted(read_active_mods(profiles / "Vanilla"))
""")
    assert ergebnis["ziele"] == ["Default", "Solo"]
    assert "V1" not in ergebnis["vanilla"]
    assert "V1" in ergebnis["default_aktiv"]
    assert "V1" not in ergebnis["vanilla_aktiv"]


def test_neu_installiert_gehoert_aktuellem_profil(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
fenster._on_profile_changed("Solo")
(inst / ".mods" / "Frisch").mkdir()
write_global_modlist(profiles, read_global_modlist(profiles) + ["Frisch"])
fenster._reload_mod_list()
ergebnis["solo"] = zeilen()
ergebnis["besitzer"] = mo.load_owners(profiles).get("Frisch")
""")
    assert "Frisch" in ergebnis["solo"]
    assert ergebnis["besitzer"] == "Solo"


def test_ausschalten_zeigt_wieder_alles(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
getrennt[0] = False
fenster._apply_separation_change(True)
ergebnis["vanilla"] = zeilen()
ergebnis["bereich"] = bereich()
ergebnis["known"] = mo.load_known(profiles)
""")
    # Wie vorher: auch das beim Einschalten Geteilte ist wieder eine
    # gewoehnliche Mod in der Liste
    assert len(ergebnis["vanilla"]) == 10
    assert ergebnis["bereich"] == []
    assert ergebnis["known"] is None


def test_was_ist_neu_im_echten_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
from anvil.core.whats_new import SETTINGS_KEY
s = fenster._settings()
s.setValue(SETTINGS_KEY, "0.1.0")
fenster._had_instances_at_start = True
fenster._maybe_show_whats_new()
dlg = getattr(fenster, "_whats_new_dialog", None)
ergebnis["offen"] = bool(dlg and dlg.isVisible())
ergebnis["gemerkt"] = str(s.value(SETTINGS_KEY))
dlg.close()
fenster._whats_new_dialog = None
fenster._maybe_show_whats_new()
ergebnis["zweimal"] = fenster._whats_new_dialog is not None
""")
    assert ergebnis["offen"]
    assert ergebnis["gemerkt"] != "0.1.0"
    assert not ergebnis["zweimal"]


def test_was_ist_neu_nicht_beim_ersten_start(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
from anvil.core.whats_new import SETTINGS_KEY
s = fenster._settings()
s.remove(SETTINGS_KEY)
fenster._had_instances_at_start = False
fenster._whats_new_dialog = None
fenster._maybe_show_whats_new()
ergebnis["offen"] = fenster._whats_new_dialog is not None
ergebnis["gemerkt"] = bool(s.value(SETTINGS_KEY))
""")
    assert not ergebnis["offen"]
    assert ergebnis["gemerkt"]


def test_speichern_schaltet_fremdes_aus(hauptfenster_prozess):
    """Direkt beim Schreiben -- nicht erst beim naechsten Abgleich."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
for e in fenster._current_mod_entries:
    e.enabled = True
fenster._write_current_modlist()
ergebnis["aktiv"] = sorted(read_active_mods(profiles / "Vanilla"))
""")
    assert "S1" not in ergebnis["aktiv"]
    assert "Nirgends" not in ergebnis["aktiv"]
    assert "V1" in ergebnis["aktiv"]


def test_installieren_rutscht_nicht_in_fremden_trenner(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
import zipfile
import anvil._mainwindow.install as inst_mod
inst_mod.QuickInstallDialog.exec = lambda self: 1
z = Path.home() / "Neu.zip"
with zipfile.ZipFile(z, "w") as zf:
    zf.writestr("Neu/data/neu.txt", "x")
ziel = zeilen().index("Vanilla2_separator")
fenster._install_archives([z], insert_at=ziel)
neu = read_profile_modlist(profiles / "Vanilla")
dazu = [n for n in neu if n not in order]
ergebnis["dazu"] = dazu
ergebnis["trenner"] = [sm.separator_of(n, neu) for n in dazu]
ergebnis["besitzer"] = [mo.load_owners(profiles).get(n) for n in dazu]
""")
    assert ergebnis["dazu"], "nichts installiert"
    assert ergebnis["trenner"] == ["Vanilla_separator"]
    assert ergebnis["besitzer"] == ["Vanilla"]


# ── Nach der ersten Pruefrunde ───────────────────────────────────────

MIX = ["Mix_separator", "V1", "S1", "V2", "Rest_separator", "R"]


@pytest.fixture
def mix(tmp_path):
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla", "Solo"):
        (d / name).mkdir(parents=True)
    write_global_modlist(d, MIX)
    write_active_mods(d / "Vanilla", {"V1", "V2"})
    write_active_mods(d / "Solo", {"S1"})
    mo.auto_sort(d, MIX)
    return d


def test_trenner_nimmt_nur_eigene_mods_mit(mix):
    """Unter dem Trenner steht auch eine Solo-Mod -- die bleibt bei Solo."""
    verschoben = mo.move(mix, ["Mix_separator"], "Default", MIX,
                         from_profile="Vanilla")
    assert set(verschoben) == {"V1", "V2"}
    assert mo.load_owners(mix).get("S1") == "Solo"
    assert read_active_mods(mix / "Solo") == {"S1"}
    assert {"V1", "V2"} <= read_active_mods(mix / "Default")


def test_wiederherstellen_vergisst_alte_bekannte(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    mo.auto_sort(profiles, ORDER)
    mods = tmp_path / ".mods"
    for n in ORDER:
        (mods / n).mkdir(parents=True)
    ziel = tmp_path / "s.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)
    restore_backup_zip(ziel, tmp_path, profiles, mods)
    assert mo.load_known(profiles) is None
    assert mo.load_owners(profiles)["V1"] == "Vanilla"
    # Spaeter installiert, nach dem Wiederherstellen nicht fuer neu gehalten
    write_active_mods(profiles / "Solo", read_active_mods(profiles / "Solo") | {"Spaet"})
    mo.adopt_new(profiles, ORDER + ["Spaet"], "Vanilla")
    assert mo.load_owners(profiles).get("Spaet") == "Solo"


def test_aus_geteiltem_trenner_verschoben_bleibt_draussen(tmp_path):
    """Optimierung ist nach Solo geteilt; eine Mod daraus wandert nach
    Vanilla. Auch nach dem Ausschalten wird sie in Solo nicht eingeschaltet."""
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla", "Solo"):
        (d / name).mkdir(parents=True)
    order = ["Opt_separator", "O1", "O2"]
    write_global_modlist(d, order)
    write_active_mods(d / "Default", {"O1", "O2"})
    data = sm.SharedMods(separators={"Opt_separator": ["Solo"]})
    sm.save_shared(d, data)
    sm.sync_profiles(d, order)
    mo.auto_sort(d, order)
    mo.move(d, ["O2"], "Vanilla", order, from_profile="Default")
    sm.sync_profiles(d, order, set(mo.load_owners(d)))
    assert "O2" not in read_active_mods(d / "Solo")
    mo.forget_known(d)
    sm.sync_profiles(d, order)
    assert "O2" not in read_active_mods(d / "Solo")
    assert "O1" in read_active_mods(d / "Solo")
    # Zurueck nach Default: der Trenner gilt wieder
    mo.save_owners(d, mo.load_owners(d), known=set(order))
    mo.move(d, ["O2"], "Default", order, from_profile="Vanilla")
    sm.sync_profiles(d, order, set(mo.load_owners(d)))
    assert "O2" in read_active_mods(d / "Solo")


def test_ausschalten_nimmt_automatisches_teilen_zurueck(profiles):
    vorher = {p: read_active_mods(profiles / p) for p in ("Vanilla", "Solo")}
    mo.auto_sort(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER)
    mo.forget_known(profiles)
    sm.sync_profiles(profiles, ORDER)
    assert sm.load_shared(profiles).mods == {}
    for p, menge in vorher.items():
        assert read_active_mods(profiles / p) == menge


def test_von_hand_geteiltes_bleibt_beim_ausschalten(profiles):
    mo.auto_sort(profiles, ORDER)
    data = sm.load_shared(profiles)
    data.set_targets("Nirgends", ["Solo"])
    sm.save_shared(profiles, data)
    mo.forget_known(profiles)
    assert sm.load_shared(profiles).mods == {"Nirgends": ["Solo"]}


def test_ziehen_bewegt_nur_das_gezogene():
    from anvil.core.mod_list_io import apply_visible_move as m
    vorher = ["A_separator", "V1", "Sh", "V2", "H", "B_separator", "S1",
              "C_separator", "V3"]
    sichtbar = ["A_separator", "V1", "V2", "C_separator", "V3"]
    # V3 ans Ende von A: vor den fremden B-Block, H bleibt stehen
    neu = m(vorher, sichtbar, ["A_separator", "V1", "V2", "V3", "C_separator"], ["V3"])
    assert neu == ["A_separator", "V1", "Sh", "V2", "V3", "H", "B_separator",
                   "S1", "C_separator"]
    # V1 hinter V2: Sh und H bleiben, wo sie waren
    neu = m(vorher, sichtbar, ["A_separator", "V2", "V1", "C_separator", "V3"], ["V1"])
    assert neu == ["A_separator", "Sh", "V2", "V1", "H", "B_separator", "S1",
                   "C_separator", "V3"]
    # Trenner C nach oben: nimmt seinen Inhalt mit
    neu = m(vorher, sichtbar, ["C_separator", "V3", "A_separator", "V1", "V2"],
            ["C_separator"])
    assert neu[:2] == ["C_separator", "V3"] and sorted(neu) == sorted(vorher)


def test_ziehen_nimmt_unsichtbare_kinder_des_trenners_mit():
    from anvil.core.mod_list_io import apply_visible_move as m
    vorher = ["A_separator", "a1", "B_separator", "b1", "fremd", "b2"]
    sichtbar = ["A_separator", "a1", "B_separator", "b1", "b2"]
    neu = m(vorher, sichtbar, ["B_separator", "b1", "b2", "A_separator", "a1"],
            ["B_separator"])
    assert neu == ["B_separator", "b1", "fremd", "b2", "A_separator", "a1"]


def test_bg3_schaltet_trennung_aus():
    from pathlib import Path
    from types import SimpleNamespace
    from anvil.mainwindow import MainWindow
    f = SimpleNamespace(
        _current_instance_path=Path("/x/BG3"), _current_profile_path=object(),
        _bg3_installer=object(),
        instance_manager=SimpleNamespace(
            current_instance=lambda: "BG3",
            load_instance=lambda _n: {"separate_profiles": "true"}))
    assert not MainWindow._separation_on(f)
    f._bg3_installer = None
    assert MainWindow._separation_on(f)


_AUFBAU_FRISCH = _AUFBAU.replace(
    "getrennt[0] = True\nfenster._apply_separation_change(False)\n", "")


def test_erstes_laden_ohne_sortierung(hauptfenster_prozess):
    """Trennung an, aber noch nie sortiert (z. B. nach einer Sicherung):
    erst sortieren, dann teilen -- nichts geht aus."""
    ergebnis = hauptfenster_prozess(_AUFBAU_FRISCH + """
getrennt[0] = True
fenster._reload_mod_list()
ergebnis["vanilla"] = zeilen()
ergebnis["bereich"] = bereich()
for e in fenster._current_mod_entries:
    if e.name == "V1":
        e.enabled = False
fenster._write_current_modlist()
ergebnis["aktiv"] = sorted(read_active_mods(profiles / "Vanilla"))
""")
    assert ergebnis["vanilla"] == ["Allgemein_separator", "Gemeinsam",
                                   "Vanilla_separator", "V1", "V2",
                                   "Vanilla2_separator", "V3"]
    assert ergebnis["bereich"] == ["Gemeinsam"]
    assert ergebnis["aktiv"] == ["Gemeinsam", "V2", "V3"]


def test_profil_aus_default_loeschen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
fenster._on_profile_changed("Default")
fenster._profile_bar.set_profiles(["Default", "Vanilla", "Solo"], active="Default")
fenster._on_profile_deleted("Solo")
ergebnis["default"] = zeilen()
""")
    assert "S1" in ergebnis["default"]


def test_profil_anlegen_und_umbenennen_im_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
fenster._profile_bar.set_profiles(["Default", "Vanilla", "Solo"], active="Vanilla")
fenster._on_profile_renamed("Vanilla", "Koerper")
ergebnis["besitzer"] = mo.load_owners(profiles).get("V1")
mo.save_owners(profiles, dict(mo.load_owners(profiles, raw=True), S1="Neu"))
fenster._on_profile_created("Neu")
ergebnis["neu_hat"] = mo.load_owners(profiles, raw=True).get("S1")
""")
    assert ergebnis["besitzer"] == "Koerper"
    assert ergebnis["neu_hat"] is None


def test_rechtsklick_verschiebt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
from PySide6.QtCore import QPoint, QItemSelectionModel
from PySide6.QtWidgets import QMenu
import anvil._mainwindow.owners as om
toasts = []
om.Toast = lambda parent, text, *a, **k: toasts.append(text)
view = fenster._mod_list_view
zeile = zeilen().index("V1")
idx = view._proxy_model.mapFromSource(model.index(zeile, 0))
view._tree.selectionModel().select(
    idx, QItemSelectionModel.SelectionFlag.ClearAndSelect
    | QItemSelectionModel.SelectionFlag.Rows)
import anvil._mainwindow.mod_context_menu as mcm
gesucht = tr("context.move_to_default")
class _Menu(QMenu):
    def exec(self, *a):
        # Default hat Trenner: ein Untermenue, dessen Titel selbst verschiebt
        from anvil._mainwindow.move_menu import ClickableSubmenus
        for act in self.actions():
            if act.text() == gesucht:
                klick = next(k for k in self.children()
                             if isinstance(k, ClickableSubmenus))
                klick.chosen = act
        return None
mcm.QMenu = _Menu
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["vanilla"] = zeilen()
ergebnis["toast"] = toasts
ergebnis["erwartet"] = tr("toast.moved_one_to_profile", profile="Default")
""")
    assert "V1" not in ergebnis["vanilla"]
    assert ergebnis["toast"] == [ergebnis["erwartet"]]
    # Ein fehlender Text kaeme als Schluessel zurueck
    assert ergebnis["erwartet"] == "1 Eintrag nach „Default“ verschoben"


def test_einstellung_schaltet_trennung(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU_FRISCH + """
import anvil.widgets.settings_dialog as sd
aufrufe = []
class _Dlg:
    class DialogCode:
        Accepted = 1
    def __init__(self, *a, **k):
        pass
    def exec(self):
        getrennt[0] = True
        return 1
    @staticmethod
    def load_api_key():
        return ""
sd.SettingsDialog = _Dlg
fenster._apply_separation_change = lambda war: aufrufe.append(war)
fenster._on_menu_settings()
ergebnis["aufrufe"] = aufrufe
""")
    assert ergebnis["aufrufe"] == [False]


def test_was_ist_neu_beim_start(hauptfenster_prozess, tmp_path):
    ergebnis = hauptfenster_prozess("""
for _ in range(5):
    app.processEvents()
dlg = getattr(fenster, "_whats_new_dialog", None)
ergebnis["offen"] = bool(dlg and dlg.isVisible())
""", vorher="""
from pathlib import Path
from PySide6.QtCore import QSettings
from anvil.core.whats_new import SETTINGS_KEY
_conf = Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf"
_s = QSettings(str(_conf), QSettings.Format.IniFormat)
_s.setValue(SETTINGS_KEY, "0.1.0")
_s.sync()
from anvil.core.instance_manager import InstanceManager
InstanceManager.list_instances = lambda self: ["Spiel"]
""")
    assert ergebnis["offen"]


def test_was_ist_neu_nicht_mit_altem_text():
    from anvil.core.whats_new import NOTES_ID, is_due
    assert is_due("1.9.0", "2.0.0", True, notes_seen="frueher")
    # Text beim Release nicht erneuert: lieber kein Fenster
    assert not is_due("1.9.0", "2.0.0", True, notes_seen=NOTES_ID)


def test_was_ist_neu_merkt_sich_den_text(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
from anvil.core.whats_new import NOTES_ID, NOTES_KEY, SETTINGS_KEY
s = fenster._settings()
s.setValue(SETTINGS_KEY, "0.1.0")
s.remove(NOTES_KEY)
fenster._had_instances_at_start = True
fenster._maybe_show_whats_new()
ergebnis["text"] = str(s.value(NOTES_KEY, ""))
ergebnis["kennung"] = NOTES_ID
""")
    assert ergebnis["text"] == ergebnis["kennung"]


def test_aufraeumen_laesst_mods_anderer_profile(profiles):
    from types import SimpleNamespace
    from anvil.mainwindow import MainWindow
    order = ["Presets_separator", "P1", "Fremd", "Mod"]
    f = SimpleNamespace(
        _current_mod_entries=[], _preset_namen={"P1"}, _stray_presets_of={},
        _shared_namen=set(), _owner_hidden={"Fremd"})
    f._sammler_kinder = lambda o, sep: MainWindow._sammler_kinder(f, o, sep)
    assert MainWindow._tidy_kandidaten(f, order, "Presets_separator") == ["Mod"]


# ── Nach der zweiten Pruefrunde ──────────────────────────────────────

def test_gezogener_trenner_nimmt_keine_fremden_mods_auf():
    from anvil.core.mod_list_io import apply_visible_move as m
    vorher = ["A_separator", "a1", "B_separator", "b1", "s1", "s2"]
    neu = m(vorher, ["A_separator", "a1", "B_separator", "b1"],
            ["B_separator", "b1", "A_separator", "a1"], ["A_separator"])
    assert neu == ["B_separator", "b1", "s1", "s2", "A_separator", "a1"]


def test_ziehen_aendert_nie_den_trenner_von_unsichtbarem():
    """Zufallsprobe: was man nicht sieht, behaelt seinen Trenner."""
    import random
    from anvil.core.mod_list_io import apply_visible_move as m

    def trenner_von(order):
        ergebnis, t = {}, ""
        for n in order:
            if n.endswith("_separator"):
                t = n
            else:
                ergebnis[n] = t
        return ergebnis

    for seed in range(800):
        rnd = random.Random(seed)
        order = []
        for k in range(rnd.randint(1, 5)):
            order.append(f"S{k}_separator")
            order += [f"m{k}_{j}" for j in range(rnd.randint(0, 4))]
        hidden = {n for n in order
                  if not n.endswith("_separator") and rnd.random() < 0.4}
        sichtbar = [n for n in order if n not in hidden]
        if len(sichtbar) < 2:
            continue
        x = rnd.choice(sichtbar)
        block = [x]
        if x.endswith("_separator"):
            for n in sichtbar[sichtbar.index(x) + 1:]:
                if n.endswith("_separator"):
                    break
                block.append(n)
        rest = [n for n in sichtbar if n not in block]
        if x.endswith("_separator"):
            pos = rnd.choice([0, len(rest)] + [i for i, n in enumerate(rest)
                                               if n.endswith("_separator")])
        else:
            pos = rnd.randint(0, len(rest))
        danach = rest[:pos] + block + rest[pos:]
        neu = m(order, sichtbar, danach, [x])
        assert sorted(neu) == sorted(order)
        assert [n for n in neu if n not in hidden] == danach
        alt_t, neu_t = trenner_von(order), trenner_von(neu)
        for h in hidden:
            if alt_t[h] != x:
                assert alt_t[h] == neu_t[h], (seed, h)


def _modell(namen, gruppe=()):
    from anvil.models.mod_list_model import ModListModel
    from anvil.models._mod_list_model.rows import ModRow
    m = ModListModel()
    m.set_mods([ModRow(True, n, folder_name=n,
                       is_separator=n.endswith("_separator"),
                       group_name="G" if n in gruppe else "",
                       is_group_head=bool(gruppe) and n == gruppe[0])
                for n in namen])
    return m


def test_modell_merkt_sich_was_gezogen_wurde(qt_widgets):
    m = _modell(["A_separator", "a1", "a2", "B_separator", "b1"])
    assert m._move_single_row(2, 1)
    assert m._last_moved == ["a2"]
    assert m._move_multiple_rows([1, 2], 5)
    assert sorted(m._last_moved) == ["a1", "a2"]
    zeile = [r.folder_name for r in m._rows].index("B_separator")
    m._last_moved = None
    assert m._move_separator_block(zeile, 0)
    assert m._last_moved == ["B_separator"]


def test_mehrere_an_eigener_stelle_bewegen_nichts(qt_widgets):
    # Auf der eigenen Auswahl losgelassen: kein Umsortieren, kein Speichern
    from PySide6.QtCore import QModelIndex, Qt
    m = _modell(["X", "A", "B", "C", "Y"])
    gefeuert = []
    m.mods_reordered.connect(lambda *a: gefeuert.append(a))
    for ziel in (1, 2, 3, 4):
        assert not m.dropMimeData(m.mimeData([m.index(r, 0) for r in (1, 2, 3)]),
                                  Qt.DropAction.MoveAction, ziel, 0, QModelIndex())
    assert gefeuert == [] and [r.folder_name for r in m._rows] == ["X", "A", "B", "C", "Y"]
    assert m._move_multiple_rows([1, 2, 3], 5)       # daneben schon
    assert [r.folder_name for r in m._rows] == ["X", "Y", "A", "B", "C"]
    assert m._move_multiple_rows([0, 3], 2)         # mit Lücke: zieht zusammen
    assert [r.folder_name for r in m._rows] == ["Y", "X", "B", "A", "C"]


def test_modell_merkt_gruppenzug(qt_widgets):
    m = _modell(["A_separator", "g1", "g2", "B_separator", "b1"], gruppe=("g1", "g2"))
    assert m._move_group_block(1, 5)
    assert m._last_moved == ["g1", "g2"]


def test_leerer_zug_hinterlaesst_nichts(qt_widgets):
    m = _modell(["A_separator", "a1", "B_separator", "b1"])
    m._last_moved = None
    assert not m._move_separator_block(0, 1)
    assert m._last_moved is None


@pytest.fixture
def qt_widgets():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    yield


def test_automatisches_teilen_ueberlebt_neues_sortieren(profiles):
    mo.auto_sort(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER)
    # Wie nach dem Wiederherstellen: known fehlt, beim Laden wird neu sortiert
    mo.save_owners(profiles, mo.load_owners(profiles), known=set())
    daten = (profiles / "Default" / mo.OWNERS_FILE)
    import json
    roh = json.loads(daten.read_text())
    roh.pop("known")
    daten.write_text(json.dumps(roh))
    mo.adopt_new(profiles, ORDER, "Vanilla")
    mo.forget_known(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER)
    assert sm.load_shared(profiles).mods == {}
    assert "Gemeinsam" in read_active_mods(profiles / "Vanilla")


def test_umbenennen_zieht_automatisches_teilen_mit(profiles):
    mo.auto_sort(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER)
    rename_mod_globally(profiles, "Gemeinsam", "Gemeinsam X")
    (profiles / "Solo").rename(profiles / "Solo Neu")
    sm.rename_profile(profiles, "Solo", "Solo Neu")
    mo.rename_profile(profiles, "Solo", "Solo Neu")
    order = [("Gemeinsam X" if n == "Gemeinsam" else n) for n in ORDER]
    mo.forget_known(profiles, order)
    assert sm.load_shared(profiles).mods == {}


def test_ausschalten_mit_fremder_mod_unter_geteiltem_trenner(tmp_path):
    """Gemischter Default-Trenner nach Solo geteilt; V1 gehoert Vanilla.
    Nach dem Ausschalten geht V1 in Solo nicht an."""
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla", "Solo"):
        (d / name).mkdir(parents=True)
    order = ["G_separator", "d1", "V1"]
    write_global_modlist(d, order)
    write_active_mods(d / "Vanilla", {"V1"})
    mo.auto_sort(d, order)
    data = sm.load_shared(d)
    data.set_targets("G_separator", ["Solo"])
    sm.save_shared(d, data)
    sm.sync_profiles(d, order, set(mo.load_owners(d)))
    mo.enforce_owners(d, order)
    assert read_active_mods(d / "Solo") == {"d1"}
    mo.forget_known(d, order)
    sm.sync_profiles(d, order)
    assert read_active_mods(d / "Solo") == {"d1"}
    assert read_active_mods(d / "Vanilla") == {"V1"}


def test_aeltere_sicherung_ohne_zuordnung(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    mods = tmp_path / ".mods"
    for n in ORDER:
        (mods / n).mkdir(parents=True)
    ziel = tmp_path / "alt.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)  # noch ohne mod_owners.json
    mo.auto_sort(profiles, ORDER)
    restore_backup_zip(ziel, tmp_path, profiles, mods)
    assert mo.load_known(profiles) is None


def test_ausnahme_wird_beim_umbenennen_mitgezogen(tmp_path):
    d = tmp_path / ".profiles"
    (d / "Default").mkdir(parents=True)
    sm.save_shared(d, sm.SharedMods(exceptions={"O2": ["Solo"]}))
    sm.rename_mod(d, "O2", "O2 Neu")
    assert sm.load_shared(d).exceptions == {"O2 Neu": ["Solo"]}


def test_ausgeschlossener_trenner_wird_nicht_geteilt():
    data = sm.SharedMods(separators={"Opt_separator": ["Solo"]})
    order = ["Opt_separator", "O1"]
    # Der Trenner gehoert nicht mehr Default -- er teilt nichts mehr
    assert sm.shared_names(data, "Solo", order, exclude={"Opt_separator"}) == []
    assert sm.shared_names(data, "Solo", order) == ["Opt_separator", "O1"]


def test_dialog_sperrt_nicht_bei_ausnahme(qt_widgets, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtCore import Qt
    from anvil.core.mod_entry import ModEntry
    from anvil.mainwindow import MainWindow
    import anvil.dialogs.share_profiles_dialog as dlg_mod
    d = tmp_path / ".profiles"
    for name in ("Default", "Solo"):
        (d / name).mkdir(parents=True)
    sm.save_shared(d, sm.SharedMods(separators={"Opt_separator": ["Solo"]},
                                    exceptions={"O1": ["Solo"]}))
    eintraege = [ModEntry(name="Opt_separator", is_separator=True), ModEntry(name="O1")]
    gesehen = {}

    class _Dlg:
        def __init__(self, parent, titel, ziele, zustand, gesperrt, **_k):
            gesehen.update(gesperrt=gesperrt, zustand=zustand)

        def exec(self):
            return 0

    monkeypatch.setattr(dlg_mod, "ShareProfilesDialog", _Dlg)
    monkeypatch.setattr("anvil._mainwindow.shared._center_on_parent", lambda x: None)
    f = SimpleNamespace(
        _current_instance_path=tmp_path, _current_profile_path=d / "Default",
        _bg3_installer=None, _current_mod_entries=eintraege,
        _entry_for_row=lambda r: eintraege[r],
        _get_profile_list=lambda: ["Default", "Solo"],
        _shared_exclude=lambda: set())
    for name in ("_shared_available", "_shared_profile", "_in_default_profile",
                 "_share_targets", "_can_share", "_share_entries", "_shared_order",
                 "_default_order"):
        setattr(f, name, getattr(MainWindow, name).__get__(f))
    MainWindow._ctx_share_to_profiles(f, [1])
    assert gesehen["gesperrt"] == set()
    assert gesehen["zustand"] == {"Solo": Qt.CheckState.Unchecked}


def test_schalter_fehlt_bei_bg3(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
from anvil.widgets.settings_dialog import SettingsDialog
im = fenster.instance_manager
im.current_instance = lambda: "BG3"
im.load_instance = lambda _n: {"game_short_name": "baldursgate3"}
dlg = SettingsDialog(fenster, fenster.plugin_loader, im)
ergebnis["bg3"] = dlg._mode_radios["normal"].parent() is not None
im.load_instance = lambda _n: {"game_short_name": "cyberpunk2077"}
dlg2 = SettingsDialog(fenster, fenster.plugin_loader, im)
ergebnis["cp"] = dlg2._mode_radios["normal"].parent() is not None
""")
    assert not ergebnis["bg3"]
    assert ergebnis["cp"]


# ── Nach der dritten Pruefrunde ──────────────────────────────────────

def test_trenner_mitten_in_gruppe_laesst_unsichtbares_dort():
    from anvil.core.mod_list_io import apply_visible_move as m, keep_hidden_in_group as k
    vorher = ["T_separator", "v2", "v3", "H", "S_separator", "s1"]
    sichtbar = ["T_separator", "v2", "v3", "S_separator", "s1"]
    neu = m(vorher, sichtbar, ["T_separator", "v2", "S_separator", "s1", "v3"],
            ["S_separator"])
    assert neu == ["T_separator", "v2", "H", "S_separator", "s1", "v3"]
    # Zusammen an mit v3: dann aenderte der Sprung die Ladereihenfolge -- bleibt
    neu = m(vorher, sichtbar, ["T_separator", "v2", "S_separator", "s1", "v3"],
            ["S_separator"], together=lambda a, b: {a, b} == {"H", "v3"})
    assert neu == ["T_separator", "v2", "S_separator", "s1", "v3", "H"]
    # Neu angelegter Trenner
    assert k(["T_separator", "v2", "N_separator", "v3", "H", "U_separator"],
             2, 3, {"H"}) == ["T_separator", "v2", "H", "N_separator", "v3", "U_separator"]


def test_default_teilt_keine_fremden_trenner(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
fenster._ctx_move_to_profile([zeilen().index("V1")], "Default")
fenster._on_profile_changed("Default")
ergebnis["zeilen"] = zeilen()
ergebnis["trenner"] = fenster._can_share([zeilen().index("Vanilla_separator")])
ergebnis["mod"] = fenster._can_share([zeilen().index("V1")])
""")
    assert "Vanilla_separator" in ergebnis["zeilen"]
    assert not ergebnis["trenner"]
    assert ergebnis["mod"]


def test_ausschalten_gibt_die_reihenfolge_mit(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
aufrufe = []
alt = mo.forget_known
mo.forget_known = lambda d, order=None: aufrufe.append(order) or alt(d, order)
getrennt[0] = False
fenster._apply_separation_change(True)
ergebnis["order"] = aufrufe[0]
""")
    assert ergebnis["order"] and "V1" in ergebnis["order"]


def test_rueckname_nach_wiederherstellen(profiles):
    mo.auto_sort(profiles, ORDER)
    sm.sync_profiles(profiles, ORDER)
    mo.undo_auto_shared(profiles)
    assert sm.load_shared(profiles).mods == {}
    assert "Gemeinsam" in read_active_mods(profiles / "Solo")


def test_kaputte_jetzige_zuordnung_bremst_wiederherstellen_nicht(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    mods = tmp_path / ".mods"
    for n in ORDER:
        (mods / n).mkdir(parents=True)
    ziel = tmp_path / "alt.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)
    (profiles / "Default" / mo.OWNERS_FILE).write_text("{kaputt")
    restore_backup_zip(ziel, tmp_path, profiles, mods)


def test_profil_umbenennen_zieht_ausnahmen_mit(tmp_path):
    d = tmp_path / ".profiles"
    (d / "Default").mkdir(parents=True)
    sm.save_shared(d, sm.SharedMods(exceptions={"O1": ["Solo"]}))
    sm.rename_profile(d, "Solo", "Solo Neu")
    assert sm.load_shared(d).exceptions == {"O1": ["Solo Neu"]}


def test_loeschen_raeumt_automatisches_teilen_auf(profiles):
    mo.auto_sort(profiles, ORDER)
    assert mo._load_auto_shared(profiles) == {"Gemeinsam": ["Solo", "Vanilla"]}
    mo.remove_profile(profiles, "Solo")
    assert mo._load_auto_shared(profiles) == {"Gemeinsam": ["Vanilla"]}
    remove_mod_globally(profiles, "Gemeinsam")
    assert mo._load_auto_shared(profiles) == {}


_NEUER_TRENNER = """
from PySide6.QtCore import QItemSelectionModel
import anvil._mainwindow.separators as sp
view = fenster._mod_list_view

def anlegen(profil, reihe, auswahl, name="Neu"):
    write_profile_modlist(profiles / profil, reihe)
    fenster._on_profile_changed(profil)
    fenster._reload_mod_list()
    view._tree.selectionModel().clearSelection()
    if auswahl:
        view.select_mod_by_folder_name(auswahl)
    sp.get_text_input = lambda *a, **k: (name, True)
    fenster._ctx_create_separator()
    return read_profile_modlist(profiles / profil), view.get_current_folder_name()
"""


def test_neuer_trenner_ist_leer(hauptfenster_prozess):
    """Mitten im Block angelegt: vor den naechsten Trenner, nimmt nichts auf."""
    ergebnis = hauptfenster_prozess(_AUFBAU + _NEUER_TRENNER + """
reihe = ["Allgemein_separator", "Gemeinsam", "Nirgends", "V1",
         "Vanilla_separator", "V2", "Solo_separator", "S1",
         "Vanilla2_separator", "V3"]
ergebnis["neu"], ergebnis["gewaehlt"] = anlegen("Default", reihe, "Gemeinsam")
""")
    neu = ergebnis["neu"]
    for mod in ("Gemeinsam", "Nirgends", "V1"):
        assert sm.separator_of(mod, neu) == "Allgemein_separator"
    assert neu[neu.index("Neu_separator") + 1] == "Vanilla_separator"
    assert ergebnis["gewaehlt"] == "Neu_separator"


def test_neuer_trenner_ist_leer_trotz_unsichtbarer_trenner(hauptfenster_prozess):
    """Der Trenner von Solo ist in Vanilla nicht zu sehen -- er zaehlt nicht
    als Ende des Blocks, sonst laege Gemeinsam im neuen Trenner."""
    ergebnis = hauptfenster_prozess(_AUFBAU + _NEUER_TRENNER + """
reihe = ["Allgemein_separator", "Nirgends", "Vanilla_separator", "V1", "V2",
         "Solo_separator", "S1", "Gemeinsam", "Vanilla2_separator", "V3"]
ergebnis["neu"], ergebnis["gewaehlt"] = anlegen("Vanilla", reihe, "V1")
ergebnis["zeilen"] = zeilen()
""")
    z = ergebnis["zeilen"]
    assert z[z.index("Neu_separator") + 1] == "Vanilla2_separator"
    assert "Solo_separator" not in z
    assert z.index("Gemeinsam") < z.index("Neu_separator")
    assert ergebnis["gewaehlt"] == "Neu_separator"


@pytest.mark.parametrize("auswahl, danach", [
    ("V3", None),                               # letzter Block: ans Ende
    ("Vanilla2_separator", "Vanilla2_separator"),   # Trenner gewaehlt: direkt davor
    ("", "Vanilla_separator"),                  # ohne Auswahl: freie Mods oben bleiben frei
])
def test_neuer_trenner_ist_leer_am_rand(hauptfenster_prozess, auswahl, danach):
    ergebnis = hauptfenster_prozess(_AUFBAU + _NEUER_TRENNER + f"""
reihe = ["Gemeinsam", "Vanilla_separator", "V1", "V2", "Vanilla2_separator", "V3"]
ergebnis["neu"], ergebnis["gewaehlt"] = anlegen("Vanilla", reihe, {auswahl!r})
ergebnis["zeilen"] = zeilen()
""")
    rest = ergebnis["zeilen"][ergebnis["zeilen"].index("Neu_separator") + 1:]
    assert (rest[0] if rest else None) == danach
    assert ergebnis["gewaehlt"] == "Neu_separator"


def test_neuer_trenner_ist_leer_aus_dem_haupt_profil(hauptfenster_prozess):
    """Das Haupt-Profil zeigt nicht die Liste des Profils -- erst zurueck."""
    ergebnis = hauptfenster_prozess(_AUFBAU + _NEUER_TRENNER + """
fenster._main_on = lambda: True
reihe = ["Vanilla_separator", "V1", "V2", "Vanilla2_separator", "V3", "Gemeinsam"]
write_profile_modlist(profiles / "Vanilla", reihe)
fenster._on_profile_changed("Vanilla")
fenster._on_main_view_requested()
ergebnis["offen"] = fenster._main_view
sp.get_text_input = lambda *a, **k: ("Neu", True)
fenster._ctx_create_separator()
ergebnis["danach"] = fenster._main_view
ergebnis["zeilen"] = zeilen()
""")
    assert ergebnis["offen"] and not ergebnis["danach"]
    z = ergebnis["zeilen"]
    assert z[z.index("Neu_separator") + 1:][:1] in ([], ["Vanilla_separator"])


def test_neuer_trenner_trotz_suche_zu_sehen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _NEUER_TRENNER + """
reihe = ["Vanilla_separator", "V1", "V2", "Vanilla2_separator", "V3"]
write_profile_modlist(profiles / "Vanilla", reihe)
fenster._on_profile_changed("Vanilla")
fenster._mod_search.setText("V1")
ergebnis["filter"] = view._proxy_model.has_text_filter()
sp.get_text_input = lambda *a, **k: ("Neu", True)
view.select_mod_by_folder_name("V1")
fenster._ctx_create_separator()
ergebnis["suche"] = fenster._mod_search.text()
ergebnis["gewaehlt"] = view.get_current_folder_name()
""")
    assert ergebnis["filter"] and ergebnis["suche"] == ""
    assert ergebnis["gewaehlt"] == "Neu_separator"


# ── Nach der vierten Pruefrunde ──────────────────────────────────────

def _geteilter_trenner_mit_fremder_mod(tmp_path):
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla", "Solo"):
        (d / name).mkdir(parents=True)
    order = ["G_separator", "D1", "V1"]
    write_global_modlist(d, order)
    write_active_mods(d / "Vanilla", {"V1"})
    mo.auto_sort(d, order)
    data = sm.load_shared(d)
    data.set_targets("G_separator", ["Solo"])
    sm.save_shared(d, data)
    mo._write(d, {"owners": mo.load_owners(d)})  # wie nach dem Wiederherstellen
    return d, order


def test_wiederherstellen_ohne_trennung_haelt_ausnahmen(tmp_path):
    d, order = _geteilter_trenner_mit_fremder_mod(tmp_path)
    mo.leave_separation(d, order)
    sm.sync_profiles(d, order)
    assert read_active_mods(d / "Solo") == {"D1"}


def test_sortieren_teilt_keine_profilmods_ueber_trenner(tmp_path):
    d, order = _geteilter_trenner_mit_fremder_mod(tmp_path)
    assert mo.auto_sort(d, order).get("V1") == "Vanilla"


def test_zusammen_an_im_echten_fenster(hauptfenster_prozess):
    """Zusammen an zaehlt nur im aktuellen Profil -- die anderen haben ihre
    eigene Reihenfolge, ein Zug hier aendert an ihnen nichts."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
z = fenster._together_fn()
ergebnis["vanilla"] = z("V1", "V2")
ergebnis["getrennt"] = z("V1", "S1")
ergebnis["nur_in_solo"] = z("Gemeinsam", "S1")
for e in fenster._current_mod_entries:
    if e.name == "V2":
        e.enabled = False
ergebnis["speicher"] = fenster._together_fn()("V1", "V2")
""")
    assert ergebnis["vanilla"]
    assert not ergebnis["getrennt"]
    assert not ergebnis["nur_in_solo"]
    # Mit dem Stand im Speicher
    assert not ergebnis["speicher"]


@pytest.mark.parametrize("getrennt", [True, False])
def test_wiederherstellen_ruft_rueckname_auf(hauptfenster_prozess, getrennt):
    """Nur eine Sicherung aus getrennter Zeit wird auf „ohne Trennung“ gebracht --
    eine andere schaltete sonst Mods aus, die in ihr an waren."""
    ergebnis = hauptfenster_prozess(f"GETRENNT = {getrennt}\n" + _AUFBAU_FRISCH + """
import anvil.core.mod_owners as mo2
import anvil._mainwindow.backup as bk
aufrufe = []
mo2.leave_separation = lambda d, order: aufrufe.append(order)
class _E:
    mit_reihenfolge = True
    einstellungen = {}
    getrennt = GETRENNT
bk.restore_backup_zip = lambda *a, **k: _E()
import anvil.dialogs.backup_dialog as bd
class _Dlg:
    def __init__(self, *a):
        pass
    def exec(self):
        return 1
    def selected_backup(self):
        return Path.home() / "x.zip"
bd.BackupDialog = _Dlg
from anvil._mainwindow.helpers import _active_instance_paths
ordner = _active_instance_paths(fenster).backups
ordner.mkdir(parents=True, exist_ok=True)
(ordner / "backup_1.zip").write_text("")
try:
    fenster._restore_backup()
except Exception as exc:
    ergebnis["fehler"] = repr(exc)
ergebnis["aufrufe"] = len(aufrufe)
""")
    assert ergebnis["aufrufe"] == (1 if getrennt else 0), ergebnis


def test_trenner_ziehen_im_fenster_haelt_ladereihenfolge(hauptfenster_prozess):
    """In Default den Trenner B nach oben ziehen: Solo hat seine eigene
    Reihenfolge und behaelt sie."""
    ergebnis = hauptfenster_prozess("""
from pathlib import Path
from anvil.core.mod_list_io import (
    write_global_modlist, write_active_mods, read_profile_modlist)
inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["A_separator", "D1", "X", "B_separator", "D2", "Y"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Solo", {"X", "Y"})
fenster._separation_on = lambda: True
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Default"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()
zeilen = [r.folder_name for r in model._rows]
ergebnis["default"] = zeilen
assert model._move_separator_block(zeilen.index("B_separator"), 0)
fenster._on_mods_reordered()
ergebnis["default_neu"] = read_profile_modlist(profiles / "Default")
ergebnis["solo"] = read_profile_modlist(profiles / "Solo")
""")
    assert ergebnis["default"] == ["A_separator", "D1", "B_separator", "D2"]
    assert ergebnis["default_neu"][0] == "B_separator"
    assert ergebnis["solo"] == ["A_separator", "D1", "X", "B_separator", "D2", "Y"]


def test_sicherung_meldet_getrennte_zeit(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    mods = tmp_path / ".mods"
    for n in ORDER:
        (mods / n).mkdir(parents=True)
    alt = tmp_path / "alt.zip"
    create_backup_zip(alt, tmp_path, profiles, mods)
    mo.auto_sort(profiles, ORDER)
    neu = tmp_path / "neu.zip"
    create_backup_zip(neu, tmp_path, profiles, mods)
    assert restore_backup_zip(neu, tmp_path, profiles, mods).getrennt
    # Die jetzige Datei (lokal) zaehlt nicht -- nur, was in der Sicherung stand
    mo.auto_sort(profiles, ORDER)
    assert not restore_backup_zip(alt, tmp_path, profiles, mods).getrennt


# ── Nach der fuenften Pruefrunde ─────────────────────────────────────

def test_zuordnung_ohne_known_ist_keine_getrennte_zeit(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    mods = tmp_path / ".mods"
    for n in ORDER:
        (mods / n).mkdir(parents=True)
    mo.auto_sort(profiles, ORDER)
    mo.forget_known(profiles, ORDER)  # Trennung wieder aus: owners ohne known
    ziel = tmp_path / "s.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)
    assert not restore_backup_zip(ziel, tmp_path, profiles, mods).getrennt


def test_teilweise_gescheitert_bringt_auch_zurueck(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU_FRISCH + """
import anvil.core.mod_owners as mo2
import anvil._mainwindow.backup as bk
from anvil.core.backup_io import RestoreError
aufrufe = []
mo2.leave_separation = lambda d, order: aufrufe.append(order)
def _wirf(*a, **k):
    raise RestoreError(OSError("x"), teilweise=True, getrennt=True)
bk.restore_backup_zip = _wirf
import anvil.dialogs.backup_dialog as bd
class _Dlg:
    def __init__(self, *a):
        pass
    def exec(self):
        return 1
    def selected_backup(self):
        return Path.home() / "x.zip"
bd.BackupDialog = _Dlg
import anvil._mainwindow.backup as bk2
bk2.QMessageBox.warning = lambda *a, **k: None
from anvil._mainwindow.helpers import _active_instance_paths
ordner = _active_instance_paths(fenster).backups
ordner.mkdir(parents=True, exist_ok=True)
(ordner / "backup_1.zip").write_text("")
try:
    fenster._restore_backup()
except Exception as exc:
    ergebnis["fehler"] = repr(exc)
ergebnis["aufrufe"] = len(aufrufe)
""")
    assert ergebnis["aufrufe"] == 1, ergebnis


def test_zug_im_zielprofil_aendert_nur_dieses_profil(hauptfenster_prozess):
    """Jedes Profil hat seine eigene Reihenfolge: ein Zug in Vanilla aendert
    weder Default noch das, was aus Default geteilt ist."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
vorher = {p: read_profile_modlist(profiles / p) for p in ("Default", "Solo")}
aktiv = {p: read_active_mods(profiles / p) for p in ("Default", "Vanilla", "Solo")}
assert model._move_single_row(zeilen().index("V3"), 0)
ergebnis["zeilen"] = zeilen()
ergebnis["vanilla"] = read_profile_modlist(profiles / "Vanilla")
ergebnis["andere_gleich"] = all(
    read_profile_modlist(profiles / p) == liste for p, liste in vorher.items())
ergebnis["aktiv_gleich"] = all(
    read_active_mods(profiles / p) == menge for p, menge in aktiv.items())
""")
    assert ergebnis["zeilen"][0] == "V3"
    assert ergebnis["vanilla"][0] == "V3"
    assert ergebnis["andere_gleich"]
    assert ergebnis["aktiv_gleich"]


def test_vorholen_dreht_aktuelles_profil_nicht():
    """m2 ist geteilt (nicht in der Liste), m1 sichtbar -- beide im aktuellen
    Profil an. S2 wird mitten in S0 gelegt: m2 darf nicht ueber m1 springen."""
    from anvil.core.mod_list_io import apply_visible_move as m
    vorher = ["S0_separator", "m1", "m2", "S2_separator", "x1"]
    sichtbar = ["S0_separator", "m1", "S2_separator", "x1"]
    neu = m(vorher, sichtbar, ["S0_separator", "S2_separator", "x1", "m1"],
            ["S2_separator"],
            together=lambda a, b: {a, b} == {"m1", "m2"})
    assert neu.index("m1") < neu.index("m2")


def test_geteiltes_zaehlt_nicht_als_fremd(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
ergebnis["fremd"] = sorted(fenster._owner_hidden)
""")
    assert "Gemeinsam" not in ergebnis["fremd"]
    assert "S1" in ergebnis["fremd"]


def test_ausgeblendetes_preset_wandert_mit_seinem_trenner():
    """Preset P (im aktuellen Profil an, nur im Presets-Bereich) steht unter dem
    gezogenen Trenner G. Das Netz zaehlt das aktuelle Profil nicht -- P
    wandert mit G, statt zurueckzubleiben."""
    from anvil.core.mod_list_io import apply_visible_move as m
    vorher = ["A_separator", "a1", "G_separator", "g1", "P"]
    sichtbar = ["A_separator", "a1", "G_separator", "g1"]
    neu = m(vorher, sichtbar, ["G_separator", "g1", "A_separator", "a1"],
            ["G_separator"],
            together=lambda a, b: {a, b} == {"P", "a1"})
    assert neu == ["G_separator", "g1", "P", "A_separator", "a1"]


_GETEILT_HINTER_V2 = _AUFBAU + """
write_profile_modlist(profiles / "Vanilla", [
    "Allgemein_separator", "Nirgends", "Vanilla_separator",
    "V1", "V2", "Gemeinsam", "Solo_separator", "S1",
    "Vanilla2_separator", "V3"])
fenster._reload_mod_list()
"""


def test_trenner_ziehen_dreht_geteiltes_im_aktuellen_profil_nicht(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_GETEILT_HINTER_V2 + """
assert zeilen() == ["Vanilla_separator", "V1", "V2", "Gemeinsam",
                    "Vanilla2_separator", "V3"]
assert model._move_separator_block(4, 2)
neu = read_profile_modlist(profiles / "Vanilla")
ergebnis["v2_vor_gemeinsam"] = neu.index("V2") < neu.index("Gemeinsam")
""")
    assert ergebnis["v2_vor_gemeinsam"]


def test_geteilte_mod_zeigt_keinen_fremden_trenner(hauptfenster_prozess):
    """Gemeinsam steht in Vanilla unter dem Trenner von Solo -- der bleibt
    in Vanilla unsichtbar."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
write_profile_modlist(profiles / "Vanilla", [
    "Allgemein_separator", "Nirgends", "Vanilla_separator", "V1", "V2",
    "Solo_separator", "S1", "Gemeinsam", "Vanilla2_separator", "V3"])
fenster._reload_mod_list()
ergebnis["zeilen"] = zeilen()
""")
    assert "Gemeinsam" in ergebnis["zeilen"]
    assert "Solo_separator" not in ergebnis["zeilen"]


def test_verschieben_nimmt_den_platz_ins_zielprofil_mit():
    from anvil.core.mod_list_io import place_like
    ziel = ["Neu", "A_separator", "a1", "B_separator", "b1", "Solo_separator"]
    quelle = ["A_separator", "a1", "Solo_separator", "s1", "s2", "B_separator", "b1"]
    neu = place_like(ziel, quelle, ["Solo_separator", "s1", "s2"])
    assert neu == ["Neu", "A_separator", "a1", "Solo_separator", "s1", "s2",
                   "B_separator", "b1"]


def test_nach_default_verschieben_steht_dort_unter_seinem_trenner(hauptfenster_prozess):
    """In Vanilla steht V3 unter Vanilla, in Default (noch) unter Vanilla2 --
    nach dem Verschieben steht V3 in Default wie in Vanilla."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
write_profile_modlist(profiles / "Vanilla", [
    "Allgemein_separator", "Gemeinsam", "Nirgends", "Vanilla_separator", "V1",
    "V3", "V2", "Solo_separator", "S1", "Vanilla2_separator"], propagate=False)
fenster._reload_mod_list()
zeile = zeilen().index("V3")
fenster._ctx_move_to_profile([zeile], "Default")
default = read_profile_modlist(profiles / "Default")
ergebnis["vorgaenger"] = default[default.index("V3") - 1]
""")
    assert ergebnis["vorgaenger"] == "V1"


def test_verschobener_trenner_zieht_keine_fremden_mods_unter_sich():
    from anvil.core.mod_list_io import place_like
    ziel = ["A_separator", "a1", "Nirgends", "N3"]
    quelle = ["A_separator", "a1", "Nirgends", "Neu_separator", "n1"]
    neu = place_like(ziel, quelle, ["Neu_separator", "n1"])
    assert neu == ["A_separator", "a1", "Nirgends", "N3", "Neu_separator", "n1"]


def test_trenner_nach_default_verschieben_nimmt_default_mods_das_teilen_nicht(hauptfenster_prozess):
    """Vanilla2 kommt in Default hinter die Gruppe Allgemein -- Nirgends bleibt
    unter dem geteilten Trenner und in Vanilla an."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
write_active_mods(profiles / "Default", read_active_mods(profiles / "Default") | {"Nirgends"})
data = sm.load_shared(profiles)
data.separators["Allgemein_separator"] = ["Vanilla"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
ergebnis["vorher"] = "Nirgends" in read_active_mods(profiles / "Vanilla")
write_profile_modlist(profiles / "Vanilla", [
    "Allgemein_separator", "Gemeinsam", "Vanilla2_separator", "V3",
    "Vanilla_separator", "V1", "V2", "Solo_separator", "S1", "Nirgends"], propagate=False)
fenster._reload_mod_list()
fenster._ctx_move_to_profile([zeilen().index("Vanilla2_separator")], "Default")
default = read_profile_modlist(profiles / "Default")
ergebnis["trenner"] = sm.separator_of("Nirgends", default)
ergebnis["nachher"] = "Nirgends" in read_active_mods(profiles / "Vanilla")
""")
    assert ergebnis["vorher"]
    assert ergebnis["trenner"] == "Allgemein_separator"
    assert ergebnis["nachher"]


def test_verschobener_trenner_behaelt_seine_mods_trotz_unsichtbarer_dazwischen():
    from anvil.core.mod_list_io import place_like
    liste = ["Allg_separator", "Gem", "VanSep_separator", "Nirgends", "V1", "V2",
             "Solo_separator", "S1"]
    neu = place_like(liste, liste, ["VanSep_separator", "V1", "V2"])
    assert sm.separator_of("V1", neu) == "VanSep_separator"
    assert sm.separator_of("V2", neu) == "VanSep_separator"
    # Nirgends stand schon unter dem Trenner und bleibt dort
    assert sm.separator_of("Nirgends", neu) == "VanSep_separator"
    assert neu == liste


# ── Nach Runde 4: Trenner samt Mods in ein anderes Profil ──────────────

_AUFBAU_GEMISCHT = """
from pathlib import Path
from anvil.core import mod_owners as mo, shared_mods as sm
from anvil.core.mod_list_io import (
    write_global_modlist, read_active_mods, write_active_mods,
    read_profile_modlist, write_profile_modlist)

inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
# Vor dem Trennen: Nirgends (nur in Default an) steht in der Gruppe von Vanilla
order = ["Allgemein_separator", "Gemeinsam",
         "Vanilla_separator", "V1", "V2",
         "Solo_separator", "S1"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"Gemeinsam"})
write_active_mods(profiles / "Vanilla", {"Gemeinsam", "V1", "V2"})
write_active_mods(profiles / "Solo", {"Gemeinsam", "S1"})
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')

getrennt = [False]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
getrennt[0] = True
fenster._apply_separation_change(False)
"""


def test_verschobener_trenner_nimmt_seine_mods_im_fenster_mit(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU_GEMISCHT + """
data = sm.load_shared(profiles)
data.separators["Allgemein_separator"] = ["Solo"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
ergebnis["owners"] = mo.load_owners(profiles)
ergebnis["vanilla_order"] = read_profile_modlist(profiles / "Vanilla")
ergebnis["zeilen"] = zeilen()
fenster._ctx_move_to_profile([zeilen().index("V1")], "Default")
ergebnis["default_1"] = read_profile_modlist(profiles / "Default")
ergebnis["zeilen_1"] = zeilen()
ergebnis["v2_solo_vorher"] = "V2" in read_active_mods(profiles / "Solo")
fenster._ctx_move_to_profile([zeilen().index("Vanilla_separator")], "Default")
ergebnis["owners2"] = mo.load_owners(profiles)
ergebnis["default"] = read_profile_modlist(profiles / "Default")
fenster._current_profile_path = profiles / "Default"
fenster._reload_mod_list()
ergebnis["solo_aktiv"] = sorted(read_active_mods(profiles / "Solo"))
ergebnis["solo_order"] = read_profile_modlist(profiles / "Solo")
""")
    d = ergebnis["default"]
    assert d.index("Vanilla_separator") < d.index("V2"), ergebnis
    assert sm.separator_of("V2", d) == "Vanilla_separator"
    assert "V2" not in ergebnis["solo_aktiv"]
    # V1 ging vorher allein nach Default und bleibt dort unter seinem Trenner
    assert sm.separator_of("V1", d) == "Vanilla_separator"
    assert "V1" not in ergebnis["solo_aktiv"]


# ── Nach Runde 4: Geteiltes nicht unter fremde Trenner ─────────────────

_AUFBAU_FREMD = """
from pathlib import Path
from anvil.core import mod_owners as mo, shared_mods as sm
from anvil.core.mod_list_io import (
    write_global_modlist, read_active_mods, write_active_mods, read_global_modlist,
    read_profile_modlist, write_profile_modlist)

inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["Allgemein_separator", "Gemeinsam", "Nirgends",
         "Vanilla_separator", "V1", "V2",
         "Solo_separator", "S1",
         "Vanilla2_separator", "V3"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Vanilla", {"Gemeinsam", "V1", "V2", "V3"})
write_active_mods(profiles / "Solo", {"Gemeinsam", "S1"})
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')

getrennt = [False]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()

def zeilen():
    return [r.folder_name for r in model._rows]

getrennt[0] = True
fenster._apply_separation_change(False)
"""


def test_geteilte_mod_unter_fremdem_schlusstrenner(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU_FREMD + """
# In Solo einen neuen Trenner anlegen: kommt in Vanilla ganz unten an
fenster._on_profile_changed("Solo")
(inst / ".mods" / "SoloNeu_separator").mkdir()
(inst / ".mods" / "s2").mkdir()
write_profile_modlist(profiles / "Solo",
    read_profile_modlist(profiles / "Solo") + ["SoloNeu_separator", "s2"])
fenster._reload_mod_list()
ergebnis["solo"] = zeilen()
ergebnis["owners"] = mo.load_owners(profiles)
# In Default „Nirgends“ einzeln an Vanilla teilen
fenster._on_profile_changed("Default")
data = sm.load_shared(profiles)
data.set_targets("Nirgends", ["Vanilla"])
sm.save_shared(profiles, data)
fenster._sync_all_profiles()
ergebnis["vanilla_datei"] = read_profile_modlist(profiles / "Vanilla")
fenster._on_profile_changed("Vanilla")
ergebnis["vanilla_zeilen"] = [(r.folder_name, r.is_separator, r.is_shared, r.enabled) for r in model._rows]
ergebnis["owner_block"] = sorted(fenster._owner_block)
ergebnis["owner_hidden"] = sorted(fenster._owner_hidden)
""")
    datei = ergebnis["vanilla_datei"]
    assert datei.index("Nirgends") < datei.index("SoloNeu_separator")
    assert "Nirgends" not in ergebnis["owner_block"]


# ── Nach Runde 5 ───────────────────────────────────────────────────────

def test_verschobener_trenner_springt_nicht_ueber_seine_mods():
    from anvil.core.mod_list_io import place_like
    q = ["Allg_separator", "Gem", "VSep_separator", "V1", "V2",
         "Solo_separator", "S1"]
    assert place_like(q, q, ["VSep_separator", "V2"]) == q
    q = ["Allg_separator", "Gem", "DSep_separator", "X", "D1", "D2",
         "Solo_separator", "S1"]
    assert place_like(q, q, ["DSep_separator", "D1", "D2"]) == q


def test_mitwandernde_mods_behalten_ihre_reihenfolge_um_bleibende():
    from anvil.core.mod_list_io import place_like
    q = ["VSep_separator", "V2", "V1", "V3", "B_separator", "b1"]
    assert place_like(q, q, ["VSep_separator", "V2", "V3"]) == q


_AUFBAU_ZIEHEN = """
from pathlib import Path
from anvil.core.mod_list_io import (
    write_global_modlist, write_active_mods, read_profile_modlist)

inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["Allgemein_separator", "Gemeinsam", "Nirgends",
         "Vanilla_separator", "V1", "V2",
         "Solo_separator", "S1",
         "Vanilla2_separator", "V3"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Vanilla", {"Gemeinsam", "V1", "V2", "V3"})
write_active_mods(profiles / "Solo", {"Gemeinsam", "S1"})
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')

getrennt = [False]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()

def zeilen():
    return [r.folder_name for r in model._rows]

getrennt[0] = True
fenster._apply_separation_change(False)
"""


def test_leerer_trenner_verschwindet_nach_dem_ziehen(hauptfenster_prozess):
    """Gemeinsam war die letzte Mod unter Allgemein -- nach dem Wegziehen ist
    der Trenner in Vanilla nicht mehr zu sehen, ohne Neuladen."""
    ergebnis = hauptfenster_prozess(_AUFBAU_ZIEHEN + """
ergebnis["vorher"] = zeilen()
z = zeilen()
model._move_single_row(z.index("Gemeinsam"), len(z))
fenster._on_mods_reordered()
ergebnis["nach_zug"] = zeilen()
fenster._refresh_shared_view()
ergebnis["neu_aufgebaut"] = zeilen()
""")
    assert "Allgemein_separator" in ergebnis["vorher"]
    assert ergebnis["nach_zug"] == ergebnis["neu_aufgebaut"]
    assert "Allgemein_separator" not in ergebnis["nach_zug"]


def test_verschobene_mod_kommt_im_ziel_unter_ihren_trenner(hauptfenster_prozess):
    """Der Vorgaenger von Nirgends (Gemeinsam) steht in Solo woanders --
    Nirgends kommt dort trotzdem unter Allgemein, wie in Default."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
# In Default: Gemeinsam nach Solo geben
fenster._on_profile_changed("Default")
ergebnis["default_zeilen"] = zeilen()
fenster._ctx_move_to_profile([zeilen().index("Gemeinsam")], "Solo")
ergebnis["solo_1"] = read_profile_modlist(profiles / "Solo")
# In Solo: Gemeinsam ans Ende (unter Solo_separator) ziehen
fenster._on_profile_changed("Solo")
ergebnis["solo_zeilen"] = zeilen()
q = zeilen().index("Gemeinsam")
assert model._move_single_row(q, len(zeilen()))
fenster._on_mods_reordered()
ergebnis["solo_2"] = read_profile_modlist(profiles / "Solo")
# Zurueck nach Default: Nirgends (unter Allgemein, direkt nach dem
# jetzt unsichtbaren Gemeinsam) nach Solo geben
fenster._on_profile_changed("Default")
ergebnis["default_zeilen2"] = zeilen()
ergebnis["default_order"] = read_profile_modlist(profiles / "Default")
fenster._ctx_move_to_profile([zeilen().index("Nirgends")], "Solo")
ergebnis["solo_3"] = read_profile_modlist(profiles / "Solo")
ergebnis["trenner_solo"] = sm.separator_of("Nirgends", ergebnis["solo_3"])
ergebnis["trenner_default"] = sm.separator_of("Nirgends", ergebnis["default_order"])
fenster._on_profile_changed("Solo")
ergebnis["solo_zeilen3"] = zeilen()
""")
    assert ergebnis["trenner_solo"] == ergebnis["trenner_default"] == "Allgemein_separator"


_ZIEHEN = """
from PySide6.QtCore import QModelIndex
from PySide6.QtCore import Qt as _Qt
def ziehen(name, ziel):
    q = zeilen().index(name)
    mime = model.mimeData([model.index(q, 0)])
    assert model.dropMimeData(mime, _Qt.DropAction.MoveAction, ziel, 0, QModelIndex())
def falsche_zaehler():
    falsch, trenner, echt = {}, None, {}
    for r in model._rows:
        if r.is_separator:
            trenner = r
            echt[r.folder_name] = 0
        elif trenner is not None:
            echt[trenner.folder_name] += 1
    return {r.folder_name: (r.child_count, echt[r.folder_name])
            for r in model._rows
            if r.is_separator and r.child_count != echt[r.folder_name]}
"""


def test_kinderzahl_stimmt_nach_dem_ziehen_bei_trennung(hauptfenster_prozess):
    """Der Neuaufbau nach dem Zug zaehlt schon richtig -- dropMimeData darf
    nicht noch einmal nachrechnen."""
    ergebnis = hauptfenster_prozess(_AUFBAU + "getrennt[0] = True\nfenster._reload_mod_list()\n" + _ZIEHEN + """
ziehen("V1", len(zeilen()))
ergebnis["falsch"] = falsche_zaehler()
ziehen("Vanilla_separator", 0)
ergebnis["v2_trenner"] = sm.separator_of("V2", read_profile_modlist(profiles / "Vanilla"))
""")
    assert ergebnis["falsch"] == {}
    assert ergebnis["v2_trenner"] == "Vanilla_separator"


def test_kinderzahl_nach_mehrfachzug_bei_trennung(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + "getrennt[0] = True\nfenster._reload_mod_list()\n" + _ZIEHEN + """
from PySide6.QtCore import QModelIndex
from PySide6.QtCore import Qt as _Qt
mime = model.mimeData([model.index(zeilen().index("V1"), 0), model.index(zeilen().index("V2"), 0)])
assert model.dropMimeData(mime, _Qt.DropAction.MoveAction, len(zeilen()), 0, QModelIndex())
ergebnis["zeilen"] = zeilen()
ergebnis["falsch"] = falsche_zaehler()
""")
    assert ergebnis["zeilen"][-2:] == ["V1", "V2"]
    assert ergebnis["falsch"] == {}


def test_fenster_gibt_together_weiter(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + "getrennt[0] = True\nfenster._reload_mod_list()\n" + _ZIEHEN + """
from anvil._mainwindow import modlist as ml
echt = ml.apply_visible_move
gesehen = []
def aufzeichnen(*a, **k):
    zusammen = a[4] if len(a) > 4 else k.get("together")
    gesehen.append(zusammen("V1", "V2") if zusammen else None)
    return echt(*a, **k)
ml.apply_visible_move = aufzeichnen
ziehen("V1", len(zeilen()))
ergebnis["gesehen"] = gesehen
""")
    assert ergebnis["gesehen"] == [True]


def test_direkt_in_ein_anderes_profil_verschieben(hauptfenster_prozess):
    """Marc 30.11.: falsch abgelegt -- von Vanilla gleich nach Solo, ohne Default."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
vorher_solo = read_profile_modlist(profiles / "Solo", profiles)
fenster._ctx_move_to_profile([zeilen().index("V1")], "Solo")
ergebnis["owner"] = mo.load_owners(profiles).get("V1")
ergebnis["vanilla"] = zeilen()
ergebnis["vanilla_aktiv"] = sorted(read_active_mods(profiles / "Vanilla"))
ergebnis["solo_aktiv"] = sorted(read_active_mods(profiles / "Solo"))
ergebnis["default_aktiv"] = sorted(read_active_mods(profiles / "Default"))
fenster._on_profile_changed("Solo")
ergebnis["solo"] = zeilen()
""")
    assert ergebnis["owner"] == "Solo"
    assert "V1" not in ergebnis["vanilla"]
    assert "V1" not in ergebnis["vanilla_aktiv"]
    assert "V1" in ergebnis["solo_aktiv"]
    assert "V1" not in ergebnis["default_aktiv"]
    assert "V1" in ergebnis["solo"]


# ── Marc 07.12.: nach Installation und Update ist „Profile trennen“ aus ──

def test_profile_trennen_ist_nach_installation_und_update_aus(hauptfenster_prozess):
    from anvil.core.mod_owners import separation_enabled

    assert separation_enabled(None) is False
    assert separation_enabled({}) is False  # frische Instanz / Instanz aus 1.9
    assert separation_enabled({"game_name": "Cyberpunk 2077"}) is False
    ergebnis = hauptfenster_prozess("""
from pathlib import Path
from anvil.core.mod_owners import separation_enabled
from anvil.widgets.settings_dialog import SettingsDialog
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / "Cyberpunk2077.exe").write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
im.create_instance(plugin, "Frisch")
daten = im.load_instance("Frisch")
ergebnis["frisch"] = separation_enabled(daten)
ergebnis["schluessel"] = "separate_profiles" in daten
im.current_instance = lambda: "CP"
im.load_instance = lambda _n: {"game_short_name": "cyberpunk2077"}
gespeichert = {}
im.save_instance = lambda _n, d: gespeichert.update(d)
dlg = SettingsDialog(fenster, fenster.plugin_loader, im)
ergebnis["haken"] = not dlg._mode_radios["normal"].isChecked()
""")
    assert ergebnis["frisch"] is False
    assert ergebnis["schluessel"] is False
    assert ergebnis["haken"] is False
