"""Körper-Listen: eigene Reihenfolge je Körper, über Default."""

import json

import pytest

from anvil.core import body_lists as L
from anvil.core import main_profile
from anvil.core.backup_io import create_backup_zip, restore_backup_zip
from anvil.core.mod_list_io import (
    read_active_mods, read_profile_modlist, remove_mod_globally, rename_mod_globally, write_active_mods,
)
from tests.test_haupt_profil import _profil

ORDER = ["Oben_separator", "Haar", "Refit", "Arme", "EVE", "VBR", "Rest"]


@pytest.fixture
def profiles(tmp_path):
    p = tmp_path / ".profiles"
    p.mkdir()
    (p / "profile_modlists.json").write_text('{"version": 1}', encoding="utf-8")
    _profil(p, "Default", ORDER, {"Haar", "Refit", "EVE", "Rest"})
    _profil(p, "Spiel", ["Spiel_separator", "Kampf"], {"Kampf"})
    (p / "Default" / "mod_owners.json").write_text(json.dumps(
        {"owners": {"Spiel_separator": "Spiel", "Kampf": "Spiel"}}), encoding="utf-8")
    main_profile.save_active(p, ["Default", "Spiel"])
    for n in ORDER + ["Kampf"]:
        (tmp_path / ".mods" / n).mkdir(parents=True)
    return p


def _create(p, lists=None, memory=None):
    on = read_active_mods(p / "Default")
    neu = L.create(p, lists or {"EVE": ["EVE", "Refit"], "VBR": ["Arme", "VBR"]},
                   memory if memory is not None else {"VBR": {"Arme": True}}, "EVE", on)
    write_active_mods(p / "Default", neu)


def _switch(p, body):
    write_active_mods(p / "Default", L.switch(p, read_active_mods(p / "Default"), body))


def _flat(p):
    return main_profile.flat(main_profile.compute(p))


def test_without_setup_nothing_changes(profiles):
    assert L.load(profiles) == {}
    assert _flat(profiles) == ["Oben_separator", "Haar", "Refit", "EVE", "Rest", "Spiel_separator", "Kampf"]


def test_body_list_wins_over_default_in_its_own_order(profiles):
    _create(profiles)
    assert _flat(profiles) == ["EVE", "Refit", "Oben_separator", "Haar", "Rest", "Spiel_separator", "Kampf"]
    assert main_profile.compute(profiles)[0].body == "EVE"


def test_switch_takes_the_other_list_out(profiles):
    _create(profiles)
    _switch(profiles, "VBR")
    assert _flat(profiles) == ["Arme", "VBR", "Oben_separator", "Haar", "Rest", "Spiel_separator", "Kampf"]
    _switch(profiles, "EVE")
    assert _flat(profiles)[:2] == ["EVE", "Refit"]
    # Platz in Default bleibt, wie er war
    assert read_profile_modlist(profiles / "Default", profiles) == ORDER


def test_mod_in_two_lists_with_own_place_and_switch(profiles):
    _create(profiles, {"EVE": ["Refit", "EVE", "Haar"], "VBR": ["Haar", "VBR"]}, {"VBR": {"Haar": False}})
    assert _flat(profiles)[:3] == ["Refit", "EVE", "Haar"]
    _switch(profiles, "VBR")
    assert _flat(profiles)[:2] == ["VBR", "Oben_separator"]
    assert "Haar" not in _flat(profiles)
    write_active_mods(profiles / "Default", read_active_mods(profiles / "Default") | {"Haar"})
    L.remember(profiles, read_active_mods(profiles / "Default"))
    _switch(profiles, "EVE")
    _switch(profiles, "VBR")
    assert _flat(profiles)[:2] == ["Haar", "VBR"]


def test_stray_on_state_of_another_body_never_reaches_the_game(profiles):
    _create(profiles)
    write_active_mods(profiles / "Default", read_active_mods(profiles / "Default") | {"Arme"})
    assert "Arme" not in _flat(profiles)


def test_body_switched_off_keeps_its_list(profiles):
    _create(profiles)
    write_active_mods(profiles / "Default", read_active_mods(profiles / "Default") - {"EVE"})
    assert _flat(profiles)[0] == "Refit"


def test_membership(profiles):
    _create(profiles)
    on = read_active_mods(profiles / "Default")
    # neu in beide Listen: Platz wie in Default, an wie bisher
    assert L.set_membership(profiles, "Haar", {"EVE", "VBR"}, ORDER, on) is True
    assert L.load(profiles) == {"EVE": ["Haar", "EVE", "Refit"], "VBR": ["Haar", "Arme", "VBR"]}
    assert "Haar" in L.load_on(profiles, "VBR")
    # nur noch beim anderen Körper: hier aus
    assert L.set_membership(profiles, "Haar", {"VBR"}, ORDER, on) is False
    # aus der letzten Liste: wieder in Default, an wie dort
    assert L.set_membership(profiles, "Haar", set(), ORDER, on - {"Haar"}) is True
    assert "Haar" not in L.members(L.load(profiles))
    # Der Körper bleibt in seiner eigenen Liste
    L.set_membership(profiles, "EVE", set(), ORDER, on)
    assert "EVE" in L.load(profiles)["EVE"]


def test_copy_keeps_order_and_own_mods(profiles):
    _create(profiles, {"EVE": ["Haar", "EVE", "Refit"], "VBR": ["Arme", "VBR"]})
    assert L.copy(profiles, "EVE", "VBR") == 2
    assert L.load(profiles)["VBR"] == ["Haar", "VBR", "Refit", "Arme"]
    assert {"Haar", "Refit", "Arme", "VBR"} == L.load_on(profiles, "VBR")
    assert L.load(profiles)["EVE"] == ["Haar", "EVE", "Refit"]


def test_new_body_gets_a_list_when_chosen(profiles):
    _create(profiles, {"EVE": ["EVE", "Refit"]}, {})
    _switch(profiles, "VBR")
    assert _flat(profiles)[0] == "VBR" and "Refit" not in _flat(profiles)


def test_moved_to_another_profile_leaves_the_list(profiles):
    _create(profiles)
    daten = json.loads((profiles / "Default" / "mod_owners.json").read_text())
    daten["owners"]["Refit"] = "Spiel"
    (profiles / "Default" / "mod_owners.json").write_text(json.dumps(daten))
    assert L.load(profiles)["EVE"] == ["EVE"]


def test_rename_and_remove(profiles):
    _create(profiles)
    rename_mod_globally(profiles, "EVE", "EVE 2")
    rename_mod_globally(profiles, "Refit", "Refit 2")
    assert L.load(profiles)["EVE 2"] == ["EVE 2", "Refit 2"]
    assert _flat(profiles)[:2] == ["EVE 2", "Refit 2"]
    remove_mod_globally(profiles, "EVE 2")
    assert not L.folder(profiles, "EVE 2").exists() and list(L.load(profiles)) == ["VBR"]
    assert "Refit 2" in _flat(profiles)         # steht in keiner Liste mehr: normal in Default


def test_suggest_uses_differences_only():
    memory = {"EVE": {"Refit": True, "Haar": True, "Arme": False},
              "VBR": {"Refit": False, "Haar": True, "Arme": True, "Preset": True}}
    got = L.suggest(["EVE", "VBR", "EBB"], memory, "EVE", {"EVE", "Refit", "Haar"}, ORDER + ["Preset"], {"Preset"})
    assert got == {"EVE": ["Refit", "EVE"], "VBR": ["Arme", "VBR"], "EBB": ["EBB"]}


def test_backup_roundtrip(profiles, tmp_path):
    _create(profiles)
    alt = L.load(profiles)
    zp = tmp_path / "s.zip"
    create_backup_zip(zp, tmp_path, profiles, tmp_path / ".mods")
    _switch(profiles, "VBR")
    L.save(profiles, "EVE", ["Haar", "EVE"])
    restore_backup_zip(zp, tmp_path, profiles, tmp_path / ".mods")
    assert L.load(profiles) == alt and _flat(profiles)[:2] == ["EVE", "Refit"]


def test_backup_from_before_the_lists_turns_them_off(profiles, tmp_path):
    vorher = _flat(profiles)
    zp = tmp_path / "s.zip"
    create_backup_zip(zp, tmp_path, profiles, tmp_path / ".mods")
    _create(profiles)
    restore_backup_zip(zp, tmp_path, profiles, tmp_path / ".mods")
    assert not L.ready(profiles) and _flat(profiles) == vorher


def test_backup_into_empty_instance_creates_folders(profiles, tmp_path):
    import shutil
    _create(profiles)
    zp = tmp_path / "s.zip"
    create_backup_zip(zp, tmp_path, profiles, tmp_path / ".mods")
    shutil.rmtree(L.root(profiles))
    restore_backup_zip(zp, tmp_path, profiles, tmp_path / ".mods")
    assert _flat(profiles)[:2] == ["EVE", "Refit"]


def test_vorschlag_haelt_bisherige_gewinner():
    """Stand eine Mod mit denselben Dateien über einer aus der Liste, kommt sie
    mit hinein -- und bei allen Körpern, damit sie überall im Spiel bleibt."""
    dateien = {"Textur": {1}, "Haut": {1, 2}, "Oben": {3}, "Aus": {2}, "Kleid": {2}}
    order = ["Oben", "Aus", "Kleid", "Textur", "A", "B", "Haut"]
    neu = L.keep_winners(
        {"A": ["A", "Haut"], "B": ["B"]}, {"B": {"Haut": False}}, "A",
        {"A", "Haut", "Textur", "Oben", "Kleid"}, order, {"Kleid"},
        lambda n: frozenset(dateien.get(n, ())))
    assert neu == {"A": ["Textur", "A", "Haut"], "B": ["Textur", "B"]}


def test_neue_mods_zaehlen_wie_kopieren(profiles):
    _create(profiles, {"EVE": ["Haar", "EVE", "Refit"], "VBR": ["Arme", "VBR", "Haar"]})
    listen = L.load(profiles)
    assert (L.news(listen, "EVE", "VBR"), L.news(listen, "VBR", "EVE")) == (1, 1)
    assert L.copy(profiles, "EVE", "VBR") == 1
    listen = L.load(profiles)
    assert (L.news(listen, "EVE", "VBR"), L.news(listen, "VBR", "EVE")) == (0, 1)
