"""Eine Mod in mehreren Profilen, jeweils mit eigener Priorität (Cyberpunk).

Marc 06.12.2026: Kopf-, Augen- und Refit-Mods braucht man in mehreren
Body-Profilen, jeweils mit eigener Reihenfolge. Default bleibt, wie es ist.
"""

import json

import pytest

from anvil.core import mod_owners as mo
from anvil.core.mod_list_io import (
    read_active_mods, write_active_mods, write_global_modlist,
)

ORDER = [
    "Allgemein_separator", "Gemeinsam",
    "Vanilla_separator", "Kopf", "V2",
    "EBB_separator", "E1",
]


@pytest.fixture
def profiles(tmp_path):
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla", "EBB", "EVE"):
        (d / name).mkdir(parents=True)
    write_global_modlist(d, ORDER)
    write_active_mods(d / "Vanilla", {"Kopf", "V2"})
    write_active_mods(d / "EBB", {"E1"})
    mo.auto_sort(d, ORDER)
    assert mo.load_owners(d)["Kopf"] == "Vanilla"
    return d


def _datei(profiles):
    return json.loads((profiles / "Default" / mo.OWNERS_FILE).read_text())


# ── Lesen und Sichtbarkeit ───────────────────────────────────────────

def test_ohne_eintrag_nur_ein_profil(profiles):
    owners = mo.load_owners(profiles)
    assert mo.load_also(profiles) == {}
    assert mo.profiles_of("Kopf", owners) == {"Vanilla"}


def test_auch_in_ebb(profiles):
    assert mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    owners = mo.load_owners(profiles)
    also = mo.load_also(profiles)
    assert owners["Kopf"] == "Vanilla"
    assert also == {"Kopf": ["EBB"]}
    assert mo.owns("Kopf", "EBB", owners, also)
    assert "Kopf" in mo.visible_names(owners, "EBB", ORDER, also)
    assert "Kopf" in mo.visible_names(owners, "Vanilla", ORDER, also)
    assert "Kopf" not in mo.visible_names(owners, "EVE", ORDER, also)
    # Default bleibt, wie es ist: zeigt nur seine eigenen Mods
    assert "Kopf" not in mo.visible_names(owners, "Default", ORDER, also)


def test_load_also_filtert_unsinn(profiles):
    daten = _datei(profiles)
    daten["also"] = {
        "Kopf": ["EBB", "Vanilla", "Default", "Gibtsnicht", 3],
        "Gemeinsam": ["EBB"],          # gehoert Default: nie mehrfach
        "Unbekannt": ["EBB"],
        "V2": "EBB",
    }
    (profiles / "Default" / mo.OWNERS_FILE).write_text(json.dumps(daten))
    assert mo.load_also(profiles) == {"Kopf": ["EBB"]}


def test_jedes_profil_hat_eigenen_schalter(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    # Neu dazu: dort noch aus, eingeschaltet wird vom Aufrufer
    assert "Kopf" not in read_active_mods(profiles / "EBB")
    write_active_mods(profiles / "EBB", {"E1", "Kopf"})
    assert mo.enforce_owners(profiles, ORDER) == set()
    assert "Kopf" in read_active_mods(profiles / "EBB")
    assert "Kopf" in read_active_mods(profiles / "Vanilla")
    # In EBB aus, in Vanilla bleibt sie an
    write_active_mods(profiles / "EBB", {"E1"})
    mo.enforce_owners(profiles, ORDER)
    assert "Kopf" in read_active_mods(profiles / "Vanilla")


def test_fremdes_profil_bleibt_gesperrt(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    write_active_mods(profiles / "EVE", {"Kopf"})
    assert mo.enforce_owners(profiles, ORDER) == {"EVE"}
    assert "Kopf" not in read_active_mods(profiles / "EVE")


# ── Ändern ───────────────────────────────────────────────────────────

def test_abwaehlen_schaltet_dort_aus(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    write_active_mods(profiles / "EBB", {"E1", "Kopf"})
    assert mo.set_profiles(profiles, "Kopf", {"Vanilla"})
    assert mo.load_also(profiles) == {}
    assert "Kopf" not in read_active_mods(profiles / "EBB")
    assert "Kopf" in read_active_mods(profiles / "Vanilla")


def test_besitzer_abwaehlen_gibt_weiter(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    assert mo.set_profiles(profiles, "Kopf", {"EBB"})
    assert mo.load_owners(profiles)["Kopf"] == "EBB"
    assert mo.load_also(profiles) == {}
    assert "Kopf" not in read_active_mods(profiles / "Vanilla")


def test_nie_ohne_profil_und_nie_default(profiles):
    assert not mo.set_profiles(profiles, "Kopf", set())
    assert not mo.set_profiles(profiles, "Kopf", {"Default"})
    assert not mo.set_profiles(profiles, "Gemeinsam", {"Vanilla", "EBB"})
    assert mo.load_owners(profiles)["Kopf"] == "Vanilla"


def test_aus_einem_profil_nehmen(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB", "EVE"})
    assert mo.remove_from_profile(profiles, "Kopf", "EBB")
    assert mo.profiles_of("Kopf", mo.load_owners(profiles),
                          mo.load_also(profiles)) == {"Vanilla", "EVE"}
    # Nur noch in zwei, dann in einem: dann ist es echtes Löschen
    assert mo.remove_from_profile(profiles, "Kopf", "Vanilla")
    assert not mo.remove_from_profile(profiles, "Kopf", "EVE")
    assert mo.load_owners(profiles)["Kopf"] == "EVE"


def test_andere_schreiber_behalten_also(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    # neu installierte Mod, Speichern ohne also-Angabe
    mo.adopt_new(profiles, ORDER + ["Neu"], "EVE")
    assert mo.load_also(profiles) == {"Kopf": ["EBB"]}
    mo.auto_sort(profiles, ORDER)
    assert mo.load_also(profiles) == {"Kopf": ["EBB"]}


# ── Verschieben ──────────────────────────────────────────────────────

def test_aus_ebb_nach_eve_verschieben(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    write_active_mods(profiles / "EBB", {"E1", "Kopf"})
    assert mo.move(profiles, ["Kopf"], "EVE", ORDER, from_profile="EBB") == ["Kopf"]
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert mo.profiles_of("Kopf", owners, also) == {"Vanilla", "EVE"}
    assert owners["Kopf"] == "Vanilla"
    assert "Kopf" in read_active_mods(profiles / "EVE")
    assert "Kopf" not in read_active_mods(profiles / "EBB")
    assert "Kopf" in read_active_mods(profiles / "Vanilla")


def test_besitzer_verschiebt_weiter(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    mo.move(profiles, ["Kopf"], "EVE", ORDER, from_profile="Vanilla")
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert owners["Kopf"] == "EVE"
    assert also == {"Kopf": ["EBB"]}


def test_ins_profil_wo_sie_schon_liegt(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    write_active_mods(profiles / "EBB", {"E1"})
    mo.move(profiles, ["Kopf"], "Vanilla", ORDER, from_profile="EBB")
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert mo.profiles_of("Kopf", owners, also) == {"Vanilla"}
    # dort bleibt der Schalter, wie er war
    assert "Kopf" in read_active_mods(profiles / "Vanilla")


def test_nach_default_erst_abwaehlen(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    assert mo.move(profiles, ["Kopf"], "Default", ORDER, from_profile="EBB") == []
    assert mo.load_owners(profiles)["Kopf"] == "Vanilla"


def test_einfache_mods_verschieben_wie_bisher(profiles):
    mo.move(profiles, ["V2"], "EBB", ORDER, from_profile="Vanilla")
    assert mo.load_owners(profiles)["V2"] == "EBB"
    assert mo.load_also(profiles) == {}


def test_nach_default_verschieben_raeumt_also_weg(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    mo.set_profiles(profiles, "Kopf", {"Vanilla"})
    mo.move(profiles, ["Kopf"], "Default", ORDER, from_profile="Vanilla")
    assert "Kopf" not in mo.load_owners(profiles)
    assert "also" not in _datei(profiles)


# ── Umbenennen, Löschen ──────────────────────────────────────────────

def test_mod_umbenennen(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    mo.rename_mod(profiles, "Kopf", "Kopf 2")
    assert mo.load_also(profiles) == {"Kopf 2": ["EBB"]}


def test_mod_loeschen(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    mo.remove_mod(profiles, "Kopf")
    assert "also" not in _datei(profiles)


def test_profil_umbenennen(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    (profiles / "EBB").rename(profiles / "EBB neu")
    mo.rename_profile(profiles, "EBB", "EBB neu")
    assert mo.load_also(profiles) == {"Kopf": ["EBB neu"]}


def test_besitzer_profil_geloescht_anderes_uebernimmt(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    mo.remove_profile(profiles, "Vanilla")
    assert mo.load_owners(profiles, raw=True)["Kopf"] == "EBB"
    assert "Kopf" not in _datei(profiles).get("also", {})
    # Mods nur in Vanilla gehen wie bisher nach Default
    assert "V2" not in mo.load_owners(profiles, raw=True)


def test_weiteres_profil_geloescht(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    mo.remove_profile(profiles, "EBB")
    assert mo.load_owners(profiles)["Kopf"] == "Vanilla"
    assert "also" not in _datei(profiles)


def test_ausschalten_der_trennung_behaelt_also(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    mo.forget_known(profiles, ORDER)
    assert mo.load_also(profiles) == {"Kopf": ["EBB"]}


# ── Trennung aus und wieder an / Sicherung zurückgespielt ────────────

def _neu_sortieren(profiles):
    """Wie nach Trennung aus/an oder Sicherung: known fehlt, auto_sort läuft."""
    daten = _datei(profiles)
    daten.pop("known", None)
    (profiles / "Default" / mo.OWNERS_FILE).write_text(json.dumps(daten))
    mo.auto_sort(profiles, ORDER)


def test_neu_sortieren_ueberall_an_bleibt_in_beiden(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    write_active_mods(profiles / "EBB", {"E1", "Kopf"})
    _neu_sortieren(profiles)
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert owners["Kopf"] == "Vanilla"
    assert also == {"Kopf": ["EBB"]}
    # nicht zur geteilten Default-Mod geworden
    daten = json.loads((profiles / "Default" / "shared_mods.json").read_text()) \
        if (profiles / "Default" / "shared_mods.json").exists() else {}
    assert "Kopf" not in json.dumps(daten)


def test_neu_sortieren_nur_im_weiteren_profil_an(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    write_active_mods(profiles / "Vanilla", {"V2"})
    write_active_mods(profiles / "EBB", {"E1", "Kopf"})
    _neu_sortieren(profiles)
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert mo.profiles_of("Kopf", owners, also) == {"Vanilla", "EBB"}


# ── Nachbesserungen Runde 1 (Code-Prüfer) ────────────────────────────

def test_verschieben_wo_sie_aus_liegt_bleibt_an(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    write_active_mods(profiles / "Vanilla", {"V2"})          # dort aus
    write_active_mods(profiles / "EBB", {"E1", "Kopf"})      # hier an
    mo.move(profiles, ["Kopf"], "Vanilla", ORDER, from_profile="EBB")
    assert "Kopf" in read_active_mods(profiles / "Vanilla")
    assert "Kopf" not in read_active_mods(profiles / "EBB")


def test_kaputtes_also_stuerzt_beim_speichern_nicht_ab(profiles):
    daten = _datei(profiles)
    daten["also"] = {"Kopf": ["EBB", 3, ["x"]]}
    (profiles / "Default" / mo.OWNERS_FILE).write_text(json.dumps(daten))
    mo.adopt_new(profiles, ORDER + ["Neu"], "EVE")
    assert mo.load_also(profiles) == {"Kopf": ["EBB"]}


def test_profil_loeschen_nimmt_kein_verschwundenes_profil(profiles):
    daten = _datei(profiles)
    daten["also"] = {"Kopf": ["AAA_weg", "EBB"]}
    (profiles / "Default" / mo.OWNERS_FILE).write_text(json.dumps(daten))
    mo.remove_profile(profiles, "Vanilla")
    assert mo.load_owners(profiles, raw=True)["Kopf"] == "EBB"


# ── Nachbesserungen Runde 2 ──────────────────────────────────────────

def test_neuer_besitzer_beim_sortieren_ohne_altes_also(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    write_active_mods(profiles / "Vanilla", {"V2"})
    write_active_mods(profiles / "EVE", {"Kopf"})
    _neu_sortieren(profiles)
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert owners["Kopf"] == "EVE"
    assert mo.profiles_of("Kopf", owners, also) == {"EVE"}


def test_besitzerprofil_von_aussen_geloescht(profiles):
    import shutil
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    write_active_mods(profiles / "EBB", {"E1", "Kopf"})
    shutil.rmtree(profiles / "Vanilla")
    owners = mo.load_owners(profiles)
    assert owners["Kopf"] == "EBB"
    assert mo.enforce_owners(profiles, ORDER) == set()
    assert "Kopf" in read_active_mods(profiles / "EBB")
