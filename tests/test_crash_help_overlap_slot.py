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

def _toggle_win(app, tmp_path, monkeypatch, extra=()):
    import anvil._mainwindow.crash_order as co
    from anvil.core.crash import archive
    from tests.test_crash_help_order import _model, _win
    w = _win(tmp_path, _model(["Shop", "Quiet", "New", *extra]))
    mods_dir = tmp_path / "inst" / ".mods"
    for name, body in (("Shop", "Vendors.x:\n  itemStock: []\n"), ("Quiet", "Other.y:\n  a: 1\n"),
                       ("New", "Vendors.x:\n  itemStock: []\n")):
        d = mods_dir / name / "r6/tweaks"
        d.mkdir(parents=True)
        (d / "t.yaml").write_text(body)
    monkeypatch.setattr("anvil._mainwindow.helpers._active_instance_paths",
                        lambda self: SimpleNamespace(mods=mods_dir))
    monkeypatch.setattr(co, "tr", lambda key, **k: f"{key}:{k.get('mods', '')}")
    w._crash_help_supported = lambda: True
    S.touches(mods_dir, ["Shop", "Quiet"], archive.base_dir(w._current_instance_path) / S.CACHE_FILE)
    return w


def test_switching_on_rings_bell_once_with_click_to_order_page(app, tmp_path, monkeypatch):
    w = _toggle_win(app, tmp_path, monkeypatch)
    opened = []
    w._crash_help_open_order = lambda *a: opened.append(True)
    w._notification_center = SimpleNamespace(add=lambda *a, **k: w.notes.append(a + (k.get("action"),)))
    w._crash_overlap_after_toggle(["New"])
    assert [n[1:3] for n in w.notes] == [("crash.notify.overlap_on_title:", "crash.notify.overlap_on_body:Shop")]
    w.notes[0][3]()
    assert opened == [True]
    # aus und wieder an: keine zweite Meldung für dasselbe Paar
    w._crash_overlap_after_toggle(["New"])
    assert len(w.notes) == 1


def test_switching_on_many_at_once_stays_quiet(app, tmp_path, monkeypatch):
    w = _toggle_win(app, tmp_path, monkeypatch)
    w._crash_overlap_after_toggle(["New"] + [f"X{i}" for i in range(11)])
    assert w.notes == []


def test_after_own_toggle_checks_only_when_switched_on():
    from anvil._mainwindow.shared import _SharedModsMixin
    calls = []
    w = SimpleNamespace(_crash_overlap_after_toggle=calls.append, _shared_available=lambda: False,
                        _current_profile_path=None)
    _SharedModsMixin._after_own_toggle(w, ["A"], True)
    _SharedModsMixin._after_own_toggle(w, ["B"], False)
    assert calls == [["A"]]


def test_switching_on_reads_an_updated_mod_fresh(app, tmp_path, monkeypatch):
    from anvil.core.crash import archive
    w = _toggle_win(app, tmp_path, monkeypatch)
    base = archive.base_dir(w._current_instance_path)
    mods_dir = tmp_path / "inst" / ".mods"
    # alter Stand von „New“ im Speicher: berührt nichts Gemeinsames
    (mods_dir / "New/r6/tweaks/t.yaml").write_text("Mine.z:\n  a: 1\n")
    S.touches(mods_dir, ["Shop", "Quiet", "New"], base / S.CACHE_FILE)
    # Update unter gleichem Namen: jetzt dieselbe Stelle wie „Shop“
    (mods_dir / "New/r6/tweaks/t.yaml").write_text("Vendors.x:\n  itemStock: []\n# neu\n")
    w._crash_overlap_after_toggle(["New"])
    assert [n[2] for n in w.notes] == ["crash.notify.overlap_on_body:Shop"]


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



def test_switching_on_two_that_clash_together_rings_once(app, tmp_path, monkeypatch):
    w = _toggle_win(app, tmp_path, monkeypatch, extra=["Twin"])
    d = tmp_path / "inst/.mods/Twin/r6/tweaks"
    d.mkdir(parents=True)
    (d / "t.yaml").write_text("Mine.q:\n  a: 1\n")
    (tmp_path / "inst/.mods/New/r6/tweaks/t.yaml").write_text("Mine.q:\n  a: 2\n")
    w._crash_overlap_after_toggle(["New", "Twin"])
    # das Paar New ↔ Twin einmal, nicht noch einmal aus Sicht von Twin
    assert [n[2] for n in w.notes] == ["crash.notify.overlap_on_body:Twin"]


def test_switch_on_bell_marks_the_finding_as_seen(app, tmp_path, monkeypatch):
    import json
    import anvil._mainwindow.crash_order as co
    from anvil.core.crash import archive
    w = _toggle_win(app, tmp_path, monkeypatch)
    w._crash_overlap_after_toggle(["New"])
    seen = json.loads((archive.base_dir(w._current_instance_path) / co._SEEN_FILE).read_text())
    assert "same_spot:New|Shop" in seen


def test_missing_cache_fills_in_the_background_then_checks(app, tmp_path, monkeypatch):
    from PySide6.QtTest import QTest
    import anvil._mainwindow.crash_order as co
    from anvil.core.crash import archive
    w = _toggle_win(app, tmp_path, monkeypatch)
    cache = archive.base_dir(w._current_instance_path) / S.CACHE_FILE
    cache.unlink()
    runs = []

    class FakeThread:
        def __init__(self, target, args, kwargs, daemon):
            self.go = lambda: runs.append(target(*args, **kwargs))

        def start(self):
            self.go()

        def is_alive(self):
            return False

    monkeypatch.setattr(co.threading, "Thread", FakeThread)
    w._crash_overlap_after_toggle(["New"])
    assert w.notes == [] and len(runs) == 1          # erst füllen …
    QTest.qWait(500)
    # … dann von selbst prüfen, ohne zweites Einschalten
    assert [n[2] for n in w.notes] == ["crash.notify.overlap_on_body:Shop"]
    assert w._crash_overlap_filling == {}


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


def test_checks_while_filling_are_caught_up_and_switched_off_mods_skipped(app, tmp_path, monkeypatch):
    from PySide6.QtTest import QTest
    import anvil._mainwindow.crash_order as co
    from anvil.core.crash import archive
    w = _toggle_win(app, tmp_path, monkeypatch)
    (archive.base_dir(w._current_instance_path) / S.CACHE_FILE).unlink()
    alive = [True]
    jobs = []

    class SlowThread:
        def __init__(self, target, args, kwargs, daemon):
            self.run = lambda: target(*args, **kwargs)

        def start(self):
            jobs.append(self.run)       # läuft erst später

        def is_alive(self):
            return alive[0]

    monkeypatch.setattr(co.threading, "Thread", SlowThread)
    w._crash_overlap_after_toggle(["New"])
    w._crash_overlap_after_toggle(["Gone"])     # nicht (mehr) in der Liste: wird übergangen
    w._crash_overlap_after_toggle(["New"])      # während des Füllens: wartet mit
    assert len(w._crash_overlap_filling[next(iter(w._crash_overlap_filling))][2]) == 2
    assert w.notes == []
    jobs.pop()()
    alive[0] = False
    QTest.qWait(500)
    assert [n[2] for n in w.notes] == ["crash.notify.overlap_on_body:Shop"]
