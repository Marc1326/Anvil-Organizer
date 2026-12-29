"""Fenster „Diese Mod könnte stören“ und die Regeln dahinter (@if, Körper-Zusätze)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from anvil.core.crash import archive, new_mod, order_check, order_rules as R, overlap, overlap_scan as S
from anvil.core.crash.order_check import OrderMod
from anvil.core.crash.overlap import OverlapMod, check
from anvil.core.crash.overlap_scan import Touch

LANGS = ("de", "en", "es", "fr", "it", "pt", "ru")

# ── @if(ModuleExists(…)) ──────────────────────────────────────────────

CHIPWARE = '''@if(!ModuleExists("CyberwareEx"))
@replaceMethod(CyberwareInventoryMiniGrid)
public final func GetSlotToEquipe(itemID: ItemID) -> Int32 { return 0; }
'''
EX = '''module CyberwareEx
@replaceMethod(CyberwareInventoryMiniGrid)
public final func GetSlotToEquipe(itemID: ItemID) -> Int32 { return 1; }
'''


def _touch(text: str) -> Touch:
    always, cond, mods = S.parse_reds_full(text)
    return Touch(methods=sorted(always), guarded=sorted(cond), modules=sorted(mods))


def test_mod_that_steps_aside_is_no_finding():
    touch = {"Chipware": _touch(CHIPWARE), "EX": _touch(EX)}
    mods = [OverlapMod("Chipware", 0), OverlapMod("EX", 1)]
    assert check(mods, touch) == []
    assert overlap.against(mods[0], touch["Chipware"], mods[1:], touch) == []
    assert overlap.against(mods[1], touch["EX"], mods[:1], touch) == []


def test_mod_steps_aside_only_for_the_named_module():
    other = _touch(EX.replace("module CyberwareEx", "module SomethingElse"))
    mods = [OverlapMod("Chipware", 0), OverlapMod("Other", 1)]
    assert [f.kind for f in check(mods, {"Chipware": _touch(CHIPWARE), "Other": other})] == ["same_spot"]


def test_guard_between_annotation_and_function_and_on_globals():
    text = ('@replaceMethod(A)\n@if(!ModuleExists("X"))\npublic func f() {}\n'
            '@if(!ModuleExists("X"))\n@replaceGlobal()\npublic func g() {}\n'
            '@replaceMethod(A)\npublic func h() {}\n')
    always, cond, _m = S.parse_reds_full(text)
    assert always == {"A.h"}
    assert cond == {'A.f|(!ModuleExists("X"))', 'global.g|(!ModuleExists("X"))'}


@pytest.mark.parametrize("cond, off", [
    ('!ModuleExists("X")', True),
    ('ModuleExists("X")', False),
    ('ModuleExists("Fremd")', False),               # kann aus einem Framework kommen
    ('!ModuleExists("Fremd")', False),
    ('ModuleExists("X") && !ModuleExists("X")', True),
    ('!ModuleExists("X") || ModuleExists("Fremd")', False),
    ('!ModuleExists("X") || !ModuleExists("X")', True),
    ('!(ModuleExists("X") || ModuleExists("Fremd"))', True),
    ('Unbekannt("X")', False),
    ('!ModuleExists("X"', False),
    ('', False),
])
def test_condition(cond, off):
    assert S.condition_off(cond, {"X"}) is off


def test_scan_stores_guard_and_module(tmp_path):
    d = tmp_path / "mods/A/r6/scripts"
    d.mkdir(parents=True)
    (d / "a.reds").write_text(CHIPWARE)
    (d / "b.reds").write_text("module My.Mod\n")
    cache = tmp_path / "c.json"
    S.touches(tmp_path / "mods", ["A"], cache)
    t = S.cached(cache, ["A"])["A"]
    assert t.methods == [] and len(t.guarded) == 1 and t.modules == ["My.Mod"] and not t.empty()


# ── Zusatz für einen Körper, der nicht an ist ─────────────────────────

BODY = frozenset({R.BODY_MESH["f"]})


def _m(name, pos, hashes, **kw):
    return OrderMod(name, pos, {f"archive/pc/mod/{name}.archive": frozenset(hashes)}, **kw)


def _dress(patch_name, body_name, extra=(), patch_pos=3):
    return [_m(body_name, 0, BODY), _m("Wrap Dress", 2, {1, 2, 3}, nexus_id=7, category="MAIN"),
            _m(patch_name, patch_pos, {1}, nexus_id=7, category="OPTIONAL"), *extra]


@pytest.mark.parametrize("name", ["Mesh Replacer - Solo 2.0 Small", "001 Wrap - SoloArms", "001 Wrap - Solo Arms"])
def test_patch_for_other_body_is_switched_off_not_moved(name):
    f, = [f for f in order_check.check(_dress(name, "VBR 2.0 - Vanilla Body Redux Mod")) if f.group != "hint"]
    assert (f.kind, f.off, f.move) == ("patch_body", [name], None)
    assert f.why.kwargs()["body"] == "Solo"


def test_patch_for_the_visible_body_still_moves_up():
    f, = order_check.check(_dress("Mesh Replacer - Solo", "1. Solo Body 2.0"))
    assert (f.kind, f.move) == ("patch_order", ("Mesh Replacer - Solo", "Wrap Dress"))


def test_solo_arms_mod_counts_as_solo():
    arms = _m("Muscular Solo Arms", 1, {R.ARMS_MESH})
    kinds = [f.kind for f in order_check.check(_dress("001 Wrap - Solo Arms", "VBR 2.0", [arms]))]
    assert "patch_order" in kinds and "patch_body" not in kinds


def test_winning_patch_for_other_body_is_reported_too():
    found = order_check.check(_dress("Mesh Replacer - Solo", "VBR 2.0", patch_pos=1))
    assert [(f.kind, f.level) for f in found if f.group != "hint"] == [("patch_body", "high")]


def test_body_word_in_the_mod_name_itself_is_no_body():
    mods = [_m("VBR 2.0", 0, BODY), _m("Angel Wings", 1, {1, 2}), _m("Angel Wings Recolor", 2, {1})]
    assert [f.kind for f in order_check.check(mods) if f.group != "hint"] == ["patch_order"]


def test_same_files_names_the_one_for_the_other_body():
    mods = [_m("VBR 2.0", 0, BODY), _m("Lingerie", 1, {1, 2}), _m("Lingerie-Solo", 2, {1, 2})]
    f, = [f for f in order_check.check(mods) if f.group != "hint"]
    assert (f.kind, f.off, f.fix.key) == ("same_files", ["Lingerie-Solo"], "crash.order.fix_body")


# ── Prüfung neuer Mods ────────────────────────────────────────────────

def _tweak(mods_dir, name, body, meta=""):
    d = mods_dir / name / "r6/tweaks"
    d.mkdir(parents=True, exist_ok=True)
    (d / "t.yaml").write_text(body.replace("[]", f"[ Items.{name} ]"))      # jede Mod setzt etwas anderes
    if meta:
        (mods_dir / name / "meta.ini").write_text("[General]\n" + meta)


SHOP = "Vendors.x:\n  itemStock: []\n"


def _input(tmp_path, new, mods, **kw):
    mods_dir = tmp_path / ".mods"
    for m in mods:
        (mods_dir / m.name).mkdir(parents=True, exist_ok=True)
    return new_mod.NewModInput(new=new, mods=mods, mods_dir=mods_dir, base=tmp_path / "base", **kw)


def test_check_reports_only_findings_with_the_new_mod(tmp_path):
    for n in ("Shop", "New"):
        _tweak(tmp_path / ".mods", n, SHOP)
    for n in ("Old1", "Old2"):
        _tweak(tmp_path / ".mods", n, "Other.y:\n  a: 1\n")
    d = _input(tmp_path, ["New"], [OrderMod(n, i) for i, n in enumerate(["Shop", "Old1", "Old2", "New"])])
    f, = new_mod.check(d)
    assert (f.kind, set(f.mods)) == ("same_spot", {"Shop", "New"})
    overlap.accept(d.base, f.key)       # „nicht mehr melden“
    assert new_mod.check(d) == []


def test_check_skips_part_of_same_nexus_mod(tmp_path):
    for n in ("Main", "Main Optional"):
        _tweak(tmp_path / ".mods", n, SHOP, "modid = 77\n")
    assert new_mod.check(_input(tmp_path, ["Main Optional"], [OrderMod("Main", 0), OrderMod("Main Optional", 1)])) == []


def test_check_finds_wrong_order_and_accepts(tmp_path):
    mods = [_m("Dress", 0, {1, 2}), _m("Dress Patch", 1, {1}), _m("Elsewhere", 2, {9}), _m("Elsewhere Fix", 3, {9, 8})]
    d = _input(tmp_path, ["Dress Patch"], mods)
    f, = new_mod.check(d)
    assert f.move == ("Dress Patch", "Dress")
    overlap.accept(d.base, f.key)
    assert new_mod.check(d) == []


def test_check_reads_an_updated_mod_fresh(tmp_path):
    _tweak(tmp_path / ".mods", "Shop", SHOP)
    _tweak(tmp_path / ".mods", "New", "Mine.z:\n  a: 1\n")
    d = _input(tmp_path, ["New"], [OrderMod("Shop", 0), OrderMod("New", 1)])
    assert new_mod.check(d) == []
    _tweak(tmp_path / ".mods", "New", SHOP + "# neu\n")
    assert [f.kind for f in new_mod.check(d)] == ["same_spot"]


def test_two_new_mods_that_clash_are_one_finding(tmp_path):
    for n in ("New", "Twin"):
        _tweak(tmp_path / ".mods", n, SHOP)
    assert len(new_mod.check(_input(tmp_path, ["New", "Twin"], [OrderMod("New", 0), OrderMod("Twin", 1)]))) == 1


def test_main_profile_reads_marks_and_own_target_from_meta(tmp_path):
    mods = [_m("A", 1, {1}), _m("B", 3, {1})]
    d = _input(tmp_path, ["B"], mods, read_meta=True, separators=[(0, "S_separator"), (2, "T_separator")])
    (d.mods_dir / "A/meta.ini").write_text("[General]\nkeep_file_names = true\n")
    (d.mods_dir / "T_separator").mkdir()
    (d.mods_dir / "T_separator/meta.ini").write_text("[General]\ndeploy_path = /anderswo\n")
    got = new_mod._fill_from_meta(d)
    assert [(m.name, m.keeps_names) for m in got] == [("A", True)]


# ── Hauptfenster ──────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QWidget
    from anvil._mainwindow import crash_new_mod as C
    from tests.test_crash_help_order import _model, _win
    base = _win(tmp_path, _model(["Shop", "Quiet", "New"]))
    w = type("W", (C._CrashNewModMixin, type(base)), {})()
    w.__dict__.update(base.__dict__)
    mods_dir = tmp_path / "inst" / ".mods"
    for name, body in (("Shop", SHOP), ("Quiet", "Other.y:\n  a: 1\n"), ("New", SHOP)):
        _tweak(mods_dir, name, body)
    monkeypatch.setattr(C, "_active_instance_paths",
                        lambda self: SimpleNamespace(mods=mods_dir, profiles=tmp_path / "inst/.profiles"))
    w._crash_help_supported = lambda: True
    w.shown = []
    w._crash_new_show_real = w._crash_new_show
    w._crash_new_show = lambda found, data, on: w.shown.append(([f.kind for f in found], on))
    w.box = QWidget()
    return w


def _wait(w):
    from PySide6.QtTest import QTest
    for _ in range(200):
        QTest.qWait(50)
        if getattr(w, "_crash_new_clock", None) is None:
            return
    raise AssertionError("Prüfung wurde nicht fertig")


def test_install_counts_the_new_mod_as_on(win):
    row = next(r for r in win._mod_list_view.source_model()._rows if r.folder_name == "New")
    row.enabled = False
    win._crash_new_after_install(["New"])
    _wait(win)
    assert win.shown == [(["same_spot"], False)]


def test_toggle_checks_wait_for_each_other_and_skip_switched_off(win):
    win._crash_new_after_toggle(["New"])
    win._crash_new_after_toggle(["Gone"])
    win._crash_new_after_toggle(["Shop"])
    _wait(win)
    assert win.shown == [(["same_spot"], True), (["same_spot"], True)]


def test_many_at_once_or_other_game_stay_quiet(win):
    win._crash_new_after_toggle(["New"] + [f"X{i}" for i in range(11)])
    win._crash_help_supported = lambda: False
    win._crash_new_after_install(["New"])
    assert getattr(win, "_crash_new_clock", None) is None and win.shown == []


def test_window_waits_behind_an_open_question(win, monkeypatch):
    from PySide6.QtTest import QTest
    from anvil._mainwindow import crash_new_mod as C
    busy = [True]
    monkeypatch.setattr(C, "QApplication", SimpleNamespace(activeModalWidget=lambda: object() if busy[0] else None))
    win._crash_new_after_toggle(["New"])
    QTest.qWait(900)
    assert win.shown == []
    busy[0] = False
    _wait(win)
    assert len(win.shown) == 1


def test_instance_switch_drops_the_result(win, tmp_path):
    win._crash_new_after_toggle(["New"])
    win._current_instance_path = tmp_path / "andere"
    _wait(win)
    assert win.shown == []


def test_main_profile_counts_mods_of_other_profiles(win, tmp_path, monkeypatch):
    from anvil._mainwindow import crash_new_mod as C
    seen = {}

    def compute(profiles, active=None, skip=None, extra=None):
        seen["extra"] = extra
        return [C.main_profile.Block("Default", ["S_separator", "Shop"]), C.main_profile.Block("Kleider", ["New"])]
    monkeypatch.setattr(C.main_profile, "compute", compute)
    win._main_on = lambda: True
    d = win._crash_new_input(["New"], switched_on=False)
    assert [(m.name, m.pos) for m in d.mods] == [("Shop", 1), ("New", 2)]
    assert d.separators == [(0, "S_separator")] and d.read_meta and seen["extra"] == {"New"}
    win._crash_new_input(["New"], switched_on=True)
    assert seen["extra"] == set()       # beim Einschalten zählt nur, was wirklich an ist


def test_compute_extra_treats_a_mod_as_on(tmp_path, monkeypatch):
    from anvil.core import main_profile, mod_owners
    from anvil.core.mod_list_io import write_active_mods
    monkeypatch.setattr(main_profile, "ranked", lambda *_a: ["Default"])
    monkeypatch.setattr(main_profile, "read_profile_modlist", lambda *_a: ["A", "New"])
    monkeypatch.setattr(mod_owners, "load_owners", lambda *_a: {})
    (tmp_path / "Default").mkdir()
    write_active_mods(tmp_path / "Default", {"A"})
    assert main_profile.flat(main_profile.compute(tmp_path)) == ["A"]
    assert main_profile.flat(main_profile.compute(tmp_path, extra={"New"})) == ["A", "New"]


# ── Das Fenster selbst ────────────────────────────────────────────────

def _dialog(app, found, on=True, can_move=lambda _m: True, names=("Dress Patch",)):
    from anvil.dialogs.new_mod_warning_dialog import NewModWarningDialog
    return NewModWarningDialog(None, list(names), found, on, can_move=can_move)


def _order_finding():
    return order_check.check([_m("Dress", 0, {1, 2}), _m("Dress Patch", 1, {1})])


def test_dialog_moves_once_and_only_when_possible(app):
    from anvil.dialogs.new_mod_warning_dialog import NewModWarningDialog
    moves, ok = [], [True]
    d = NewModWarningDialog(None, ["Dress Patch"], _order_finding(), True, can_move=lambda _m: True,
                            move=lambda m: moves.append(m) or ok[0])
    d.move_buttons[0].click()
    d.move_buttons[0].click()
    assert moves == [("Dress Patch", "Dress")]
    assert _dialog(app, _order_finding(), can_move=lambda _m: False).move_buttons == []
    ok[0] = False               # nicht geklappt: der Knopf bleibt benutzbar
    d = NewModWarningDialog(None, ["Dress Patch"], _order_finding(), True, can_move=lambda _m: True,
                            move=lambda _m: ok[0])
    d.move_buttons[0].click()
    assert d.move_buttons[0].isEnabled()


def test_page_button_never_shows_as_its_own_window(app):
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QPushButton

    class Spy(QObject):
        alone = []

        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Type.Show and isinstance(obj, QPushButton) and obj.isWindow():
                self.alone.append(obj.text())
            return False

    spy = Spy()
    app.installEventFilter(spy)
    try:
        _dialog(app, _order_finding(), on=True)
    finally:
        app.removeEventFilter(spy)
    assert spy.alone == []


def test_solution_for_mods_in_different_profiles(app):
    from anvil.dialogs.new_mod_warning_dialog import solution
    f, = _order_finding()
    assert solution(f, far=True) != solution(f)


def test_new_body_replaces_the_old_one(tmp_path):
    mods = [_m("Alter Körper", 0, BODY), _m("Neuer Körper", 1, BODY | {5})]
    assert [f.kind for f in new_mod.check(_input(tmp_path, ["Neuer Körper"], mods))] == ["two_bodies"]
    assert new_mod.check(_input(tmp_path, ["Neuer Körper"], mods, one_body=True)) == []
    # der alte liegt in einem anderen Profil: den schaltet Anvil nicht um
    d = _input(tmp_path, ["Neuer Körper"], mods, one_body=True,
               profiles={"Alter Körper": "Default", "Neuer Körper": "gameplay"})
    assert [f.kind for f in new_mod.check(d)] == ["two_bodies"]


def test_only_a_mod_that_is_still_off_replaces_the_old_body(win):
    win._wardrobe_on = lambda: True
    assert win._crash_new_input(["New"], False).one_body
    assert not win._crash_new_input(["New"], True).one_body      # an ist an
    win._wardrobe_on = lambda: False
    assert not win._crash_new_input(["New"], False).one_body


def test_hidden_mod_in_another_profile_gets_its_own_advice(app):
    from anvil.dialogs.new_mod_warning_dialog import solution
    f, = order_check.check([_m("Big", 0, {1, 2}), _m("Tiny", 1, {1})])
    assert f.kind == "hidden" and solution(f, far=True) != solution(f)


@pytest.mark.parametrize("name", ["Dress Texte (DE)", "Dress - Polish"])
def test_marked_translation_is_no_double(tmp_path, name):
    mods = [_m(name, 0, {1, 2}), _m("Dress", 1, {1, 2})]
    d = _input(tmp_path, [name], mods)
    (d.mods_dir / name / "meta.ini").write_text("[General]\ntranslationOf = Dress\n")
    assert new_mod.check(d) == []
    mods = [_m("Dress", 0, {1, 2}), _m(name, 1, {1, 2})]        # unter dem Original wirkt sie nicht
    d.mods = mods
    f, = new_mod.check(d)
    assert f.move == (name, "Dress")


def test_check_waits_for_the_wardrobe(win):
    from PySide6.QtTest import QTest
    win._wr_new_worker = object()
    win._crash_new_after_install(["New"])
    QTest.qWait(1000)
    assert win.shown == []
    win._wr_new_worker = None
    _wait(win)
    assert len(win.shown) == 1


def test_error_while_showing_does_not_block_the_next_check(win):
    def boom(*_a):
        raise RuntimeError("kaputt")
    win._crash_new_show = boom
    win._crash_new_after_toggle(["New"])
    _wait(win)
    assert win._crash_new_clock is None


def test_window_of_another_instance_closes_and_never_moves(win, tmp_path):
    closed = []
    alt = win._current_instance_path
    win._crash_new_dialogs = [(alt, SimpleNamespace(close=lambda: closed.append(1)))]
    win._crash_new_close_others()
    assert closed == []
    win._current_instance_path = tmp_path / "andere"
    win._crash_new_close_others()
    assert closed == [1]
    win._crash_help_move = lambda _m: pytest.fail("falsche Instanz")
    assert win._crash_new_move(("A", "B"), alt) is False


def test_no_move_button_in_the_view_only_list_or_when_sorted(win):
    assert win._crash_new_can_move(("New", "Shop"))
    win._main_view = True
    assert not win._crash_new_can_move(("New", "Shop"))
    win._main_view = False
    win._mod_list_view.sorted_by_priority = False
    assert not win._crash_new_can_move(("New", "Shop"))


def test_ignored_finding_does_not_ring_the_bell(win):
    f, = _order_finding()
    overlap.accept(archive.base_dir(win._current_instance_path), f.key)
    win._crash_help_order_ring(SimpleNamespace(order=[f]))
    assert win.notes == []


@pytest.mark.parametrize("how", ["ok", "esc", "close"])
def test_dialog_ignore_works_however_it_is_closed(app, how):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    d = _dialog(app, _order_finding())
    got = []
    d.ignored.connect(got.append)
    d.ignore.setChecked(True)
    d.show()
    {"ok": d.ok.click, "close": d.close, "esc": lambda: QTest.keyClick(d, Qt.Key.Key_Escape)}[how]()
    assert got == [["patch_order:Dress|Dress Patch"]]


def test_dialog_without_tick_ignores_nothing(app):
    d = _dialog(app, _order_finding())
    got = []
    d.ignored.connect(got.append)
    d.show()
    d.ok.click()
    assert got == []


def test_dialog_page_button_only_for_enabled_mods(app):
    assert not _dialog(app, _order_finding(), on=False).page.isVisibleTo(None)
    d = _dialog(app, _order_finding(), on=True)
    assert d.page.isVisibleTo(d)


def test_shown_finding_counts_as_seen_and_appears_once(win, monkeypatch):
    import anvil._mainwindow.crash_order as co
    import anvil.dialogs.new_mod_warning_dialog as D
    made = []

    class Fake:
        def __init__(self, _parent, names, found, on, can_move, move, far):
            made.append((names, [f.kind for f in found], on))
            self.finished = self.ignored = self.open_page = SimpleNamespace(connect=lambda _f: None)

        show = raise_ = lambda self: None

    monkeypatch.setattr(D, "NewModWarningDialog", Fake)
    data = win._crash_new_input(["New"], True)
    found = new_mod.check(data)
    win._crash_new_show_real(found, data, True)
    win._crash_new_show_real(found, data, True)       # aus und wieder an
    assert made == [(["New"], ["same_spot"], True)]
    seen = json.loads((archive.base_dir(win._current_instance_path) / co._SEEN_FILE).read_text())
    assert "same_spot:New|Shop" in seen


def test_check_waits_until_a_body_switch_is_done(win, monkeypatch):
    calls = []
    real = win._crash_new_input
    win._crash_new_input = lambda *a: calls.append(a) or real(*a)
    win._crash_new_after_toggle(["New"])
    assert calls == []          # der alte Körper ist jetzt vielleicht noch an
    _wait(win)
    assert len(calls) == 1


def test_solution_for_a_hidden_mod_offers_both_ways(app):
    from anvil.core.crash.model import Text
    from anvil.dialogs.new_mod_warning_dialog import _text, solution
    f, = order_check.check([_m("Big", 0, {1, 2}), _m("Tiny", 1, {1})])
    assert f.kind == "hidden" and f.move and isinstance(f.fix, Text)
    assert solution(f) == _text(f.fix)


def test_solution_has_no_page_buttons_in_its_text():
    from anvil.core.translator import Translator
    from anvil.dialogs.new_mod_warning_dialog import solution
    f, = _order_finding()
    Translator.instance().load("de") if hasattr(Translator, "instance") else None
    assert "Knopf" not in solution(f)


@pytest.mark.parametrize("lang", LANGS)
def test_texts_in_every_language(lang):
    from pathlib import Path
    d = json.loads((Path(__file__).parents[1] / f"anvil/locales/{lang}.json").read_text(encoding="utf-8"))["crash"]
    assert set(d["new"]) == {"title", "head_installed", "head_installed_one", "head_on", "head_on_one",
                             "why_same_spot", "why_same_spots", "do", "fix_move", "fix_move_far", "fix_hidden_far", "fix_same_spot", "fix_same_slot",
                             "fix_patch_body", "move_button", "more", "ignore", "open_page"}
    assert "{count}" in d["new"]["head_installed"] and "{count}" in d["new"]["head_on"]
    assert "{count}" in d["new"]["why_same_spots"]
    assert "{a}" in d["new"]["why_same_spot"] and "{b}" in d["new"]["why_same_spot"]
    assert "{a}" in d["new"]["fix_move"] and "{b}" in d["new"]["fix_move"] and "{a}" in d["new"]["fix_patch_body"]
    assert set(d["order"]["patch_body"]) == {"title", "why", "fix"} and "{body}" in d["order"]["patch_body"]["why"]
    assert "{mods}" in d["order"]["fix_body"]


def test_dialog_is_as_tall_as_its_content_and_scrolls_when_there_is_too_much(app):
    from PySide6.QtWidgets import QFrame, QLabel
    from anvil.core.crash.model import OrderFinding, Text
    spots = "gameuiInventoryGameController.RefreshPlayerCyberware()"
    same = OrderFinding(kind="same_spot", group="same_job", level="high", area="job", mods=["A", "B"],
                        why=Text.of("crash.order.same_spot.why", a="A", b="B", count=1, spots=spots),
                        fix=Text.of("crash.order.same_spot.fix", a="A", b="B"))
    for number in (1, 6):
        d = _dialog(app, [same] * number, on=False)
        d.show()
        app.processEvents()
        assert len(d.findChildren(QFrame, "newModCard")) == number
        assert d.findChild(QLabel, "newModTitle").text() == "Dress Patch"
        assert d.findChild(QLabel, "newModCode").text().replace("\u200b", "") == spots
        bar = d._area.verticalScrollBar()
        assert (bar.maximum() > 0) is (number == 6)
        if number == 1:
            assert d._area.viewport().height() - d._inner.layout().heightForWidth(d._area.viewport().width()) <= 2
        assert d.height() <= d.screen().availableGeometry().height()
        d.close()
