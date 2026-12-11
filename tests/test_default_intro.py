"""Fenster „Default für neues Profil“: Rechenteil und Fenster."""

from __future__ import annotations

import json

import pytest

from anvil.core import default_intro, shared_mods, subseparators
from anvil.core.shared_mods import SharedMods

ORDER = ["Lose Mod", "Grafik_separator", "Licht", "Schatten", "Nebel", "Wetter_subseparator", "Regen",
         "Schnee", "Kleidung_separator", "Hut", "Jacke", "Leer_separator"]


def test_tree_has_subseparators_with_their_mods():
    t = subseparators.tree(ORDER)
    assert t[0] == ("", [("Lose Mod", [])])
    assert t[1] == ("Grafik_separator", [("Licht", []), ("Schatten", []), ("Nebel", []),
                                         ("Wetter_subseparator", ["Regen", "Schnee"])])
    assert t[3] == ("Leer_separator", [])
    assert subseparators.sub_children("Wetter_subseparator", ORDER) == ["Regen", "Schnee"]


def test_whole_separator_is_shared_with_exceptions():
    data = SharedMods(fresh=["Neu"])
    chosen = {"Licht", "Schatten", "Wetter_subseparator", "Regen", "Schnee"}
    default_intro.apply_choice(data, "Neu", ORDER, chosen)
    assert data.separators == {"Grafik_separator": ["Neu"]}
    assert data.exceptions == {"Nebel": ["Neu"]}
    assert data.mods == {}
    assert data.fresh == []
    got = shared_mods.shared_names(data, "Neu", ORDER, switched=False)
    assert set(got) - {"Grafik_separator"} == chosen


def test_few_mods_are_shared_one_by_one():
    data = SharedMods()
    default_intro.apply_choice(data, "Neu", ORDER, {"Hut", "Lose Mod"})
    assert data.mods == {"Hut": ["Neu"], "Lose Mod": ["Neu"]} or data.separators == {"Kleidung_separator": ["Neu"]}
    got = set(shared_mods.shared_names(data, "Neu", ORDER, switched=False))
    assert got - {"Kleidung_separator"} == {"Hut", "Lose Mod"}


def test_old_state_of_the_profile_is_replaced_and_others_stay():
    data = SharedMods(mods={"Hut": ["Neu", "Alt"]}, separators={"Grafik_separator": ["Neu"]},
                      exceptions={"Licht": ["Neu"]})
    default_intro.apply_choice(data, "Neu", ORDER, {"Licht"})
    assert data.mods == {"Hut": ["Alt"], "Licht": ["Neu"]}
    assert data.separators == {} and data.exceptions == {}


def test_mods_off_in_default_follow_their_separator():
    data = SharedMods()
    on = set(ORDER) - {"Nebel"}
    default_intro.apply_choice(data, "Neu", ORDER, {"Licht", "Schatten", "Regen", "Schnee",
                                                    "Wetter_subseparator"}, default_on=on)
    assert data.separators == {"Grafik_separator": ["Neu"]} and "Nebel" not in data.exceptions


def test_excluded_entries_are_left_alone():
    data = SharedMods()
    default_intro.apply_choice(data, "Neu", ORDER, {"Hut", "Jacke"}, exclude={"Jacke"})
    assert "Jacke" not in data.mods and "Jacke" not in data.exceptions


def test_template_reads_what_comes_from_default():
    data = SharedMods(separators={"Kleidung_separator": ["Vanilla"]}, exceptions={"Jacke": ["Vanilla"]})
    assert default_intro.template_on(data, "Vanilla", ORDER) == {"Kleidung_separator", "Hut"}
    assert default_intro.template_on(data, "", ORDER) == set()


def test_subseparator_is_on_when_a_mod_under_it_is_on():
    assert "Wetter_subseparator" in default_intro.chosen_with_subseparators(ORDER, {"Regen"})
    assert "Wetter_subseparator" not in default_intro.chosen_with_subseparators(ORDER, {"Wetter_subseparator"})


def test_nur_neu_angelegte_profile_bekommen_das_fenster(tmp_path):
    profiles = tmp_path / "profiles"
    for p in ("Default", "Alt"):
        (profiles / p).mkdir(parents=True)
    # Alte Datei ohne Eintrag: kein vorhandenes Profil bekommt das Fenster
    (profiles / "Default" / "shared_mods.json").write_text(json.dumps({"mods": {"Hut": ["Alt"]}}))
    data = shared_mods.load_shared(profiles)
    assert not default_intro.needs_intro(data, "Alt")
    shared_mods.mark_fresh(profiles, "Neu")
    data = shared_mods.load_shared(profiles)
    assert default_intro.needs_intro(data, "Neu")
    assert not default_intro.needs_intro(data, "Default")
    assert data.mods == {"Hut": ["Alt"]}


def test_ohne_datei_bekommt_ein_altes_profil_kein_fenster(tmp_path):
    profiles = tmp_path / "profiles"
    (profiles / "Alt").mkdir(parents=True)
    assert not default_intro.needs_intro(shared_mods.load_shared(profiles), "Alt")


# ── Fenster ─────────────────────────────────────────────────────────

@pytest.fixture()
def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _dialog(templates, off=frozenset()):
    from anvil.dialogs.default_intro_dialog import DefaultIntroDialog
    labels = {n: subseparators.display_name(n).replace("_separator", "") for n in ORDER}
    return DefaultIntroDialog(None, "Neu", ORDER, labels, templates, set(off))


def test_dialog_starts_with_first_template_and_switches(_app):
    from PySide6.QtCore import Qt
    dlg = _dialog([("Vanilla", {"Hut", "Jacke", "Kleidung_separator"}), ("Nichts", set())])
    assert {"Hut", "Jacke", "Kleidung_separator"} <= dlg.chosen()
    top = [dlg._tree.topLevelItem(i) for i in range(dlg._tree.topLevelItemCount())]
    kleidung = next(i for i in top if i.text(0) == "Kleidung")
    assert kleidung.checkState(0) == Qt.CheckState.Checked and not kleidung.isExpanded()
    dlg._combo.setCurrentIndex(1)
    assert dlg.chosen() == set()


def test_dialog_separator_switch_sets_all_children_and_tristate(_app):
    from PySide6.QtCore import Qt
    dlg = _dialog([("Nichts", set())])
    top = [dlg._tree.topLevelItem(i) for i in range(dlg._tree.topLevelItemCount())]
    grafik = next(i for i in top if i.text(0) == "Grafik")
    grafik.setCheckState(0, Qt.CheckState.Checked)
    assert {"Licht", "Schatten", "Nebel", "Regen", "Schnee", "Grafik_separator"} <= dlg.chosen()
    grafik.child(0).setCheckState(0, Qt.CheckState.Unchecked)
    assert grafik.checkState(0) == Qt.CheckState.PartiallyChecked
    assert "Licht" not in dlg.chosen() and "Grafik_separator" in dlg.chosen()


def test_dialog_mod_off_in_default_cannot_be_chosen(_app):
    dlg = _dialog([("Alles", set(ORDER))], off={"Nebel"})
    assert "Nebel" not in dlg.chosen()


# ── Befunde der Pruefer ──────────────────────────────────────────────


def test_neues_profil_folgt_umbenennen_und_loeschen(tmp_path):
    from anvil.core import shared_mods as sm
    profiles = tmp_path / "profiles"
    (profiles / "Default").mkdir(parents=True)
    sm.mark_fresh(profiles, "Rot")
    sm.rename_profile(profiles, "Rot", "Gruen")
    assert sm.load_shared(profiles).fresh == ["Gruen"]
    sm.remove_profile(profiles, "Gruen")
    assert sm.load_shared(profiles).fresh == []


def test_eintraege_von_in_default_ausgeschalteten_mods_bleiben():
    from anvil.core import default_intro, shared_mods as sm
    order = ["K_separator", "a", "aus1", "aus2"]
    data = sm.SharedMods()
    data.exceptions["aus1"] = ["P"]
    data.mods["aus2"] = ["P"]
    default_intro.apply_choice(data, "P", order, {"a", "K_separator"}, default_on={"a"})
    assert data.exceptions.get("aus1") == ["P"]
    assert data.mods.get("aus2") == ["P"]


def test_mods_unter_fremdem_trenner_gehoeren_nicht_zum_trenner_davor():
    from anvil.core import default_intro, shared_mods as sm
    order = ["A_separator", "a1", "B_separator", "b1"]
    data = sm.SharedMods()
    default_intro.apply_choice(data, "P", order, {"a1", "b1", "A_separator"},
                               exclude={"B_separator"})
    assert sm.shared_names(data, "P", order, {"B_separator"}, switched=False) == [
        "A_separator", "a1", "b1"]
    assert "B_separator" not in data.separators


def test_trenner_behaelt_schalter_wenn_eine_mod_in_default_aus_ist():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from anvil.dialogs.default_intro_dialog import DefaultIntroDialog
    QApplication.instance() or QApplication([])
    order = ["K_separator", "a", "aus", "S_subseparator", "s1"]
    dlg = DefaultIntroDialog(None, "P", order, {}, [("x", set())], {"aus"})
    try:
        kopf = dlg._tree.topLevelItem(0)
        kopf.setCheckState(0, Qt.CheckState.Checked)
        assert {"a", "s1", "S_subseparator", "K_separator"} <= dlg.chosen()
        assert "aus" not in dlg.chosen()
    finally:
        dlg.deleteLater()


def test_unter_trenner_ohne_eingeschaltete_mod_bekommt_keine_ausnahme():
    from anvil.core import default_intro, shared_mods as sm
    order = ["K_separator", "a", "S_subseparator", "aus"]
    data = sm.SharedMods()
    gewaehlt = default_intro.chosen_with_subseparators(order, {"a", "K_separator", "S_subseparator"})
    default_intro.apply_choice(data, "P", order, gewaehlt, default_on={"a", "S_subseparator"})
    assert data.separators == {"K_separator": ["P"]}
    assert data.exceptions == {}


def test_so_wie_jetzt_unveraendert_wird_erkannt(_app):
    from PySide6.QtCore import Qt
    dlg = _dialog([("jetzt", {"Licht"}), ("Nichts", set())])
    try:
        assert dlg.unchanged()
        dlg._leaves[0].setCheckState(0, Qt.CheckState.Checked
                                     if dlg._leaves[0].checkState(0) != Qt.CheckState.Checked
                                     else Qt.CheckState.Unchecked)
        assert not dlg.unchanged()
    finally:
        dlg.deleteLater()


def test_start_bleibt_gesperrt_wenn_koppeln_scheitert(monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QMessageBox
    from anvil._mainwindow.coupling import _CouplingMixin
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    w = SimpleNamespace(_default_is_collection=lambda: True, _coupled_profile=lambda: "",
                        _coupling_choices=lambda: ["A"], _choose_coupling=lambda: "A",
                        _set_coupling=lambda _z: False)
    assert _CouplingMixin._default_launch_blocked(w) is True
    w._set_coupling = lambda _z: True
    assert _CouplingMixin._default_launch_blocked(w) is False


def test_unter_trenner_mit_nur_ausgeschalteten_mods_fehlt_im_fenster(_app):
    from anvil.dialogs.default_intro_dialog import DefaultIntroDialog
    order = ["K_separator", "a", "S_subseparator", "aus"]
    dlg = DefaultIntroDialog(None, "P", order, {}, [("jetzt", set())], {"aus"})
    try:
        namen = [i.data(0, 0x0100) for i in dlg._separators + dlg._leaves]
        assert "S_subseparator" not in namen
    finally:
        dlg.deleteLater()
