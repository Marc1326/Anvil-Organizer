"""Der Auffang-Trenner heißt immer „Nicht einsortiert“.

Benennt man ihn um, wird er ein normaler Trenner. Der nächste Zugang ohne
Zielzeile bekommt wieder einen Trenner „Nicht einsortiert“.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from anvil._mainwindow.separators import _SeparatorsMixin
from anvil.core.instance_manager import InstanceManager
from anvil.core.mod_list_io import read_profile_modlist, write_profile_modlist
from anvil.core.translator import Translator

INST = "Testspiel"


class _Leiste:
    def showMessage(self, *_a):
        pass


class _Fenster(_SeparatorsMixin):
    _PRESET_SEP_KEY = "preset_separator"

    def __init__(self, root: Path):
        ordner = root / INST
        (ordner / ".mods").mkdir(parents=True)
        (ordner / ".profiles" / "Default").mkdir(parents=True)
        (ordner / ".anvil.ini").write_text(
            "[General]\ngame_name=Testspiel\nselected_profile=Default\n", encoding="utf-8")
        self.instance_manager = InstanceManager(root)
        self.instance_manager.current_instance = lambda: INST
        self._current_instance_path = ordner
        self._current_instance_paths = None
        self._current_profile_path = ordner / ".profiles" / "Default"

    def statusBar(self):
        return _Leiste()

    def order(self):
        return read_profile_modlist(self._current_profile_path,
                                    self._current_instance_path / ".profiles")


@pytest.fixture(autouse=True)
def _deutsch():
    t = Translator.instance()
    vorher = t.current_language
    t.load("de")
    yield
    t.load(vorher)


def _umbenennen(f: _Fenster, alt: str, neu: str) -> None:
    mods = f._current_instance_path / ".mods"
    (mods / alt).rename(mods / neu)
    order = [neu if n == alt else n for n in f.order()]
    write_profile_modlist(f._current_profile_path, order, f._current_instance_path / ".profiles")
    f._follow_separator_rename(alt, neu)


def test_erster_zugang_legt_nicht_einsortiert_an(tmp_path):
    f = _Fenster(tmp_path)
    assert f._ensure_catch_all_separator() == "Nicht einsortiert_separator"


def test_umbenannter_trenner_ist_kein_sammler_mehr(tmp_path):
    f = _Fenster(tmp_path)
    f._ensure_catch_all_separator()
    _umbenennen(f, "Nicht einsortiert_separator", "waffen_separator")
    assert f._catch_all_separator() == ""
    assert f._ensure_catch_all_separator() == "Nicht einsortiert_separator"
    assert "waffen_separator" in f.order()  # bleibt als normaler Trenner
    # auch nach einem Neustart (frisch von der Platte gelesen)
    frisch = InstanceManager(f._current_instance_path.parent).load_instance(INST)
    assert frisch["catchall_separator"] == "Nicht einsortiert_separator"


def test_alter_umbenannter_sammler_wird_abgeloest(tmp_path):
    """So steht es heute in manchen Instanzen: der Schlüssel zeigt auf „waffen“."""
    f = _Fenster(tmp_path)
    (f._current_instance_path / ".mods" / "waffen_separator").mkdir()
    daten = f.instance_manager.load_instance(INST)
    daten["catchall_separator"] = "waffen_separator"
    f.instance_manager.save_instance(INST, daten)
    assert f._catch_all_separator() == ""
    assert f._ensure_catch_all_separator() == "Nicht einsortiert_separator"


def test_sammler_in_anderer_sprache_bleibt_gueltig(tmp_path):
    """Nach einem Sprachwechsel kein zweiter Sammler."""
    f = _Fenster(tmp_path)
    Translator.instance().load("en")
    try:
        assert f._ensure_catch_all_separator() == "Unsorted_separator"
    finally:
        Translator.instance().load("de")
    assert f._catch_all_separator() == "Unsorted_separator"


def test_preset_trenner_folgt_weiter_dem_umbenennen(tmp_path):
    f = _Fenster(tmp_path)
    daten = f.instance_manager.load_instance(INST)
    daten["preset_separator"] = "Presets_separator"
    f.instance_manager.save_instance(INST, daten)
    f._follow_separator_rename("Presets_separator", "Meine Presets_separator")
    assert f.instance_manager.load_instance(INST)["preset_separator"] == "Meine Presets_separator"


def test_umbenannt_in_anderen_sprachnamen_ist_kein_sammler(tmp_path):
    """Auch ein Name, der in einer anderen Sprache gilt, beendet die Rolle."""
    f = _Fenster(tmp_path)
    f._ensure_catch_all_separator()
    _umbenennen(f, "Nicht einsortiert_separator", "Unsorted_separator")
    assert f._catch_all_separator() == ""


def test_neue_mod_landet_nicht_mehr_unter_waffen(tmp_path):
    """Marcs Fall: der Schlüssel zeigt auf „waffen“, eine Mod kommt dazu."""
    f = _Fenster(tmp_path)
    mods = f._current_instance_path / ".mods"
    for ordner in ("waffen_separator", "Gewehr", "Pistole"):
        (mods / ordner).mkdir()
    write_profile_modlist(f._current_profile_path, ["waffen_separator", "Gewehr", "Pistole"],
                          f._current_instance_path / ".profiles")
    daten = f.instance_manager.load_instance(INST)
    daten["catchall_separator"] = "waffen_separator"
    f.instance_manager.save_instance(INST, daten)

    f._add_mod_to_order("Neue Mod")

    order = f.order()
    assert order[:3] == ["waffen_separator", "Gewehr", "Pistole"]
    assert order.count("Nicht einsortiert_separator") == 1
    assert order.index("Neue Mod") == order.index("Nicht einsortiert_separator") + 1
