"""Crash-Helper „Stören sich“: gleicher Cyberware-Platz und Meldung beim Einschalten."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from anvil.core.crash import overlap, overlap_scan as S
from anvil.core.crash.overlap import OverlapMod, check
from anvil.core.crash.overlap_scan import Touch


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# ── Cyberware-Platz (EE ↔ Raven Gemini 3) ─────────────────────────────

CHASSIS = """\
# eigener Platz für das Chassis
EquipmentArea.FBC:
  $type: gamedataCyberwareArea_Record
  enumName: FaceCW
  equipSlots: [EquipmentArea.Gemini3FBCCoreSlot]
EquipmentArea.FaceCW:
  enumName: FaceCW
EquipmentArea.Other.enumName: LegsCW
# EquipmentArea.Old:
#   enumName: HandsCW
Items.Chassis:
  equipArea: EquipmentArea.FBC
"""

ORGANS = """\
Items.EE_Organ_Face:
  equipArea: EquipmentArea.FaceCW   # Gesicht
Items.EE_Organ_Arm:
  equipArea: EquipmentArea.ArmsCW
"""


def test_slot_claim_and_use_in_tweaks():
    claims, uses = S.parse_slots_tweak(CHASSIS)
    # der Spiel-Eintrag EquipmentArea.FaceCW selbst nimmt nichts, Kommentare zählen nicht
    assert claims == {"FaceCW", "LegsCW"}
    assert uses == set()
    assert S.parse_slots_tweak(ORGANS) == (set(), {"FaceCW|Items.EE_Organ_Face", "ArmsCW|Items.EE_Organ_Arm"})
    flat = "Items.A.equipArea: EquipmentArea.EyesCW\t# Tab vor dem Kommentar\nItems.B: { equipArea: EquipmentArea.LegsCW }\n"
    assert S.parse_slots_tweak(flat)[1] == {"EyesCW|Items.A", "LegsCW|Items.B"}


def test_slot_use_in_lua():
    lua = """\
local organs = {
    { key = "Face", path = "Items.EE_Organ_Face", area = "FaceCW" },
    { key = "Arm", area = 'ArmsCW' },
}
-- { area = "HandsCW" }
TweakDB:SetFlat("Items.X.equipArea", "EquipmentArea.EyesCW")
if tostring(a) == "EquipmentArea.LegsCW" then return end
local all = { "EquipmentArea.NervousSystemCW" }
"""
    assert S.parse_slots_lua(lua) == {"FaceCW", "ArmsCW", "EyesCW"}


def _slot_mods(tmp_path):
    for name, text in (("Raven", CHASSIS), ("EE", ORGANS)):
        d = tmp_path / name / "r6/tweaks"
        d.mkdir(parents=True)
        (d / "t.yaml").write_text(text)
    return {n: S.scan_mod(tmp_path / n) for n in ("Raven", "EE")}


def test_same_slot_is_a_high_finding(tmp_path):
    touch = _slot_mods(tmp_path)
    assert touch["Raven"].claims == ["FaceCW", "LegsCW"] and "FaceCW" in touch["EE"].uses
    found = check([OverlapMod("EE", 0), OverlapMod("Raven", 1)], touch)
    assert [(f.kind, f.level, f.mods) for f in found] == [("same_slot", "high", ["Raven", "EE"])]
    assert dict(found[0].why.params)["slots"] == "FaceCW"
    # „Ist gewollt“ (z. B. weil ein eigener Patch den Platz freigibt)
    assert check([OverlapMod("EE", 0), OverlapMod("Raven", 1)], touch,
                 accepted={overlap.finding_key(found[0])}) == []


def test_same_slot_only_on_the_taken_slot(tmp_path):
    touch = _slot_mods(tmp_path)
    touch["EE"] = Touch(uses=["ArmsCW"])
    assert check([OverlapMod("EE", 0), OverlapMod("Raven", 1)], touch) == []


def test_against_finds_slot_clash(tmp_path):
    touch = _slot_mods(tmp_path)
    hits = overlap.against(OverlapMod("EE", 0), touch["EE"], [OverlapMod("Raven", 1)], touch)
    assert [h.name for h in hits] == ["Raven"]


def test_split_test_offered_for_same_slot():
    from anvil.dialogs._crash_help_window import page_order
    assert "same_slot" in page_order._SPLIT_TEST


# ── Meldung beim Einschalten ──────────────────────────────────────────

def test_after_own_toggle_checks_only_when_switched_on():
    from anvil._mainwindow.shared import _SharedModsMixin
    calls = []
    w = SimpleNamespace(_crash_new_after_toggle=calls.append, _shared_available=lambda: False,
                        _current_profile_path=None)
    _SharedModsMixin._after_own_toggle(w, ["A"], True)
    _SharedModsMixin._after_own_toggle(w, ["B"], False)
    assert calls == [["A"]]


# ── Patch gibt den Platz frei (EE-Gemini3-Patch) ──────────────────────

def _patched(tmp_path, patch_lua=True):
    touch = _slot_mods(tmp_path)
    lua = tmp_path / "EE/bin/x64/plugins/cyber_engine_tweaks/mods/EE/organs.lua"
    lua.parent.mkdir(parents=True)
    lua.write_text('local o = { { key = "Face", area = "FaceCW" } }\n')
    d = tmp_path / "Patch/r6/tweaks"
    d.mkdir(parents=True)
    (d / "p.yaml").write_text("Items.EE_Organ_Face:\n  equipArea: EquipmentArea.SystemReplacementCW\n")
    if patch_lua:
        pl = tmp_path / "Patch/bin/x64/plugins/cyber_engine_tweaks/mods/EE/organs.lua"
        pl.parent.mkdir(parents=True)
        pl.write_text("local o = {}\n")
    return {n: S.scan_mod(tmp_path / n) for n in ("Raven", "EE", "Patch")}


def test_patch_that_frees_the_slot_is_no_finding(tmp_path):
    touch = _patched(tmp_path)
    assert touch["EE"].slot_lua == ["FaceCW|bin/x64/plugins/cyber_engine_tweaks/mods/EE/organs.lua"]
    mods = [OverlapMod("Patch", 0), OverlapMod("EE", 1), OverlapMod("Raven", 2)]
    # weder Raven ↔ EE noch Patch ↔ EE (der Patch ändert nur die Plätze der Teile)
    assert check(mods, touch) == []
    assert overlap.against(OverlapMod("Patch", 0), touch["Patch"], mods[1:], touch) == []
    assert overlap.against(OverlapMod("Raven", 2), touch["Raven"], mods[:2], touch) == []


def test_patch_lua_below_the_original_does_not_free_the_slot(tmp_path):
    touch = _patched(tmp_path)
    mods = [OverlapMod("EE", 0), OverlapMod("Patch", 1), OverlapMod("Raven", 2)]
    assert [f.kind for f in check(mods, touch)] == ["same_slot"]


def test_patch_without_the_lua_file_leaves_the_slot_taken(tmp_path):
    touch = _patched(tmp_path, patch_lua=False)
    mods = [OverlapMod("Patch", 0), OverlapMod("EE", 1), OverlapMod("Raven", 2)]
    assert [f.kind for f in check(mods, touch)] == ["same_slot"]



def test_bell_respects_lua_patch_position(tmp_path):
    from tests.test_crash_help_overlap_slot import _patched
    touch = _patched(tmp_path)
    mods = [OverlapMod("EE", 0), OverlapMod("Patch", 1)]
    pos = {"EE": 0, "Patch": 1, "Raven": 2}
    # Patch unter EE: EEs organs.lua gewinnt, der Platz bleibt belegt
    assert [h.name for h in overlap.against(OverlapMod("Raven", 2), touch["Raven"], mods, touch, pos=pos)] == ["EE"]


def test_replacement_that_keeps_the_slot_is_no_patch(tmp_path):
    touch = _slot_mods(tmp_path)
    d = tmp_path / "Same/r6/tweaks"
    d.mkdir(parents=True)
    (d / "s.yaml").write_text("Items.EE_Organ_Face:\n  equipArea: EquipmentArea.FaceCW\n  price: 3\n")
    touch["Same"] = S.scan_mod(tmp_path / "Same")
    found = check([OverlapMod("Same", 0), OverlapMod("EE", 1), OverlapMod("Raven", 2)], touch)
    assert ("same_slot", ["Raven", "EE"]) in [(f.kind, f.mods) for f in found]


def test_lua_local_variable_is_no_slot_use():
    assert S.parse_slots_lua('local area = "FaceCW"\nprint(area)\n') == set()
    assert S.parse_slots_tweak("Items.Q:\n  'equipArea': EquipmentArea.EyesCW\n")[1] == {"EyesCW|Items.Q"}


