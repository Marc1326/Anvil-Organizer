"""Crash-Helper „Stören sich“: Mods, die dieselbe Stelle ersetzen, veraltet oder unverträglich sind."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from anvil.core.crash import overlap, overlap_scan as S, superseded
from anvil.core.crash.overlap import OverlapMod, check
from anvil.core.crash.overlap_scan import Touch

# ── Tweaks ────────────────────────────────────────────────────────────

RCS = """\
Vendors.$(vendorName):
  $instances: &Rippers
    - { vendorName: hey_spr_ripperdoc_01 } # Santiago
    - { vendorName: wat_lch_ripperdoc_01 }
  itemStock:
    - Vendors.TierScaledBaseMoney
    - Vendors.AdvancedRipperDocBase_inline0

Vendors.$(vendorName)_b:
  $instances: *Rippers
  itemQueries: []
"""


def test_tweak_instances_and_alias():
    got = S.parse_tweak(RCS)
    assert "Vendors.hey_spr_ripperdoc_01.itemStock" in got
    assert "Vendors.wat_lch_ripperdoc_01.itemStock" in got
    assert "Vendors.wat_lch_ripperdoc_01_b.itemQueries" in got


def test_tweak_append_is_not_a_replace():
    text = """\
Vehicle.vehicle_list:
  list:
    - !append Vehicle.my_car
Items.MyGun:
  tags: !append-once Weapon
  buyPrice: [ Price.X ]
Vendors.shop.itemStock:
  - !append Items.MyGun
"""
    assert S.parse_tweak(text) == {"Items.MyGun.buyPrice"}


def test_tweak_flat_assignment_and_blocks():
    text = """\
Price.BaseCyberwarePrice.value: 1050
# Kommentar: Items.X:
Character.Player:
  health: 200   # mehr Leben
  $type: gamedataCharacter_Record
"""
    assert S.parse_tweak(text) == {"Price.BaseCyberwarePrice.value", "Character.Player.health"}


# ── Skripte, Lua, ini ─────────────────────────────────────────────────

def test_reds_only_replace_counts():
    text = """\
@replaceMethod(VehicleComponent)
protected cb func OnDamage(evt: ref<Event>) -> Bool { return true; }
@wrapMethod(VehicleComponent)
func Other() -> Void { wrappedMethod(); }
@replaceGlobal()
public static func GetThing() -> Int32 { return 1; }
"""
    assert S.parse_reds(text) == {"VehicleComponent.OnDamage", "global.GetThing"}


def test_lua_setflat_exact_and_pattern_with_names_from_file():
    text = """\
local rippers = { "hey_spr_ripperdoc_01", "wat_lch_ripperdoc_01" }
TweakDB:SetFlat("Vendors." .. ripperdoc .. ".itemStock", newInventory)
TweakDB:SetFlat("Items.Gun.buyPrice", 5)
TweakDB:SetFlat("RCS.Mod.is", true)
local x = TweakDB:GetFlat("Vendors.other_ripperdoc_01.itemStock")
"""
    exact, _table, by_var = S.parse_lua(text)
    assert "Vendors.hey_spr_ripperdoc_01.itemStock" in exact
    assert "Items.Gun.buyPrice" in exact
    assert "Vendors.other_ripperdoc_01.itemStock" not in exact
    assert not by_var


def test_lua_table_keys_count_when_written_by_variable(tmp_path):
    mod = tmp_path / "Eddies" / "bin/x64/plugins/cyber_engine_tweaks/mods/E"
    mod.mkdir(parents=True)
    (mod / "data.lua").write_text('return { ["Price.BaseCyberwarePrice.value"] = 1050 }\n')
    (mod / "init.lua").write_text("for key, v in pairs(t) do TweakDB:SetFlat(key, v) end\n")
    t = S.scan_mod(tmp_path / "Eddies")
    assert t.lua == ["Price.BaseCyberwarePrice.value"]


def test_ini_keys(tmp_path):
    ini = tmp_path / "Car" / "engine/config/platform/pc"
    ini.mkdir(parents=True)
    (ini / "handling.ini").write_text("; Kommentar\n[Vehicle]\nSteering = 2\n")
    assert S.scan_mod(tmp_path / "Car").ini == ["Vehicle|Steering"]


def test_cache_reuses_until_files_change(tmp_path):
    reds = tmp_path / "mods" / "A" / "r6/scripts"
    reds.mkdir(parents=True)
    f = reds / "a.reds"
    f.write_text("@replaceMethod(X)\nfunc F() -> Void {}\n")
    cache = tmp_path / "cache.json"
    assert S.touches(tmp_path / "mods", ["A"], cache)["A"].methods == ["X.F"]
    assert S.cached(cache, ["A"])["A"].methods == ["X.F"]
    f.write_text("@replaceMethod(X)\nfunc G() -> Void {}\n// länger\n")
    assert S.touches(tmp_path / "mods", ["A"], cache)["A"].methods == ["X.G"]


# ── Prüfung ───────────────────────────────────────────────────────────

def m(name, pos, **kw):
    return OverlapMod(name, pos, **kw)


def test_ripperdoc_case_tweak_against_lua():
    rcs = Touch(tweaks=["Vendors.hey_spr_ripperdoc_01.itemStock", "Vendors.wat_lch_ripperdoc_01.itemStock"])
    spec = Touch(lua=["Vendors.hey_spr_ripperdoc_01.itemStock", "Vendors.wat_lch_ripperdoc_01.itemStock"])
    found = check([m("Ripperdoc Specializations", 0), m("Specialized Ripperdocs", 1)],
                  {"Ripperdoc Specializations": rcs, "Specialized Ripperdocs": spec})
    spots = [f for f in found if f.kind == "same_spot"]
    assert len(spots) == 1 and spots[0].group == "same_job" and spots[0].level == "medium"
    assert spots[0].why.kwargs()["count"] == 2


def test_same_replaced_function_is_high():
    t = Touch(methods=["ReactionManagerComponent.OnBumpEvent"])
    found = check([m("Gang Density", 0), m("Responsive NPCs", 1)], {"Gang Density": t, "Responsive NPCs": t})
    assert [f.level for f in found] == ["high"]


@pytest.mark.parametrize("a, b, requires", [
    (dict(name="Original"), dict(name="DE - Original Texte", translation_of="Original", is_translation=True), {}),
    (dict(name="Equipment-EX"), dict(name="WEAVE - Equipment-EX Extension"), {}),
    (dict(name="Base", nexus_id=5), dict(name="Variant", nexus_id=5), {}),
    (dict(name="Framework"), dict(name="Addon"), {"Addon": ["Framework"]}),
    (dict(name="Core", nexus_id=3), dict(name="Plugin", needs=[3]), {}),
    (dict(name="Tolle Sachen"), dict(name="German Übersetzung", is_translation=True), {}),
])
def test_related_mods_are_no_finding(a, b, requires):
    t = Touch(methods=["X.F"])
    ma, mb = OverlapMod(pos=0, **a), OverlapMod(pos=1, **b)
    assert check([ma, mb], {ma.name: t, mb.name: t}, requires) == []


def test_accepted_pair_disappears(tmp_path):
    t = Touch(tweaks=["A.b.c"])
    mods, touch = [m("A", 0), m("B", 1)], {"A": t, "B": t}
    f = check(mods, touch)[0]
    overlap.accept(tmp_path, overlap.finding_key(f))
    assert check(mods, touch, accepted=overlap.load_accepted(tmp_path)) == []


def test_replaced_by_from_nexus_only_when_both_on():
    old = m("Old Mod", 0, nexus_id=17110, replaced_by=[23399])
    new = m("New Mod", 1, nexus_id=23399)
    found = check([old, new], {}, domain="cyberpunk2077")
    assert [f.kind for f in found] == ["replaced_by"]
    assert found[0].off == ["Old Mod"] and found[0].source.endswith("/mods/17110")
    assert check([old], {}) == []


def test_incompatible_from_nexus():
    a = m("Healing", 0, nexus_id=30290, incompatible=[26281])
    b = m("Immersive Healing", 1, nexus_id=26281)
    assert [f.kind for f in check([a, b], {})] == ["incompatible"]


def test_topic_hint_for_several_driving_mods():
    ini = Touch(ini=["Vehicle|A", "Vehicle|B"])
    grip = Touch(tweaks=["CarDrivingFrictionPreset.Asphalt.x", "CarDrivingFrictionPreset.Dirt.x"])
    found = check([m("Handling", 0), m("Gripped Up", 1)], {"Handling": ini, "Gripped Up": grip})
    hint = [f for f in found if f.kind == "same_topic"]
    assert len(hint) == 1 and hint[0].group == "hint"
    assert hint[0].why.key == "crash.order.same_topic.why_driving"
    assert overlap.finding_key(hint[0]) == "same_topic:driving:Gripped Up|Handling"


def test_against_finds_partner_of_new_mod():
    t = Touch(tweaks=["Vendors.x.itemStock"])
    others = [m("Shop", 0), m("DE - Shop Texte", 1, is_translation=True, translation_of="Shop"), m("Quiet", 2)]
    touch = {"Shop": t, "DE - Shop Texte": t, "Quiet": Touch(tweaks=["Other.y"])}
    hits = overlap.against(m("New", 9), t, others, touch)
    assert [h.name for h in hits] == ["Shop"]


def test_merge_puts_same_job_before_hints():
    from anvil.core.crash.model import OrderFinding, Text
    def f(group):
        return OrderFinding(kind="k", group=group, level="low", area="other", mods=["a"],
                            why=Text.of("x"), fix=Text.of("y"))
    got = overlap.merge([f("too_many"), f("order"), f("hint")], [f("same_job")])
    assert [x.group for x in got] == ["too_many", "same_job", "order", "hint"]


# ── Nexus-Beschreibung ────────────────────────────────────────────────

RCS_DESC = ("[heading]CURRENT STATUS[/heading] <br /> <br />This mod has effectively been replaced and superseded, "
            "both in function and spirit, by 2 new mods: <br />[list=1] <br />"
            "[*][url=https://www.nexusmods.com/cyberpunk2077/mods/23399]Specialized Ripperdocs[/url][/*] <br />"
            "[*][url=https://www.nexusmods.com/cyberpunk2077/mods/23180]Ripperdoc Vendor UI[/url][/*] <br />"
            "[/list] <br /> lots of text <br /> more <br /> more <br /> more <br />"
            "Requirements: [url=https://www.nexusmods.com/cyberpunk2077/mods/1511]Cyber Engine Tweaks[/url]")
HEALING_DESC = ("[url=https://www.nexusmods.com/cyberpunk2077/mods/16031]Black Chrome[/url] - patched to use "
                "Healing's implementation instead of vanilla. <br /> <br />"
                "[url=https://www.nexusmods.com/cyberpunk2077/mods/26281]Immersive Healing[/url] - not compatible. "
                "Use one or the other.")


def test_parse_replaced_and_incompatible():
    assert superseded.parse(RCS_DESC, 17110, "cyberpunk2077") == ([23399, 23180], [])
    assert superseded.parse(HEALING_DESC, 30290, "cyberpunk2077") == ([], [26281])
    assert superseded.parse("", 1, "cyberpunk2077") == ([], [])


def test_refresh_asks_only_stale_entries(tmp_path, monkeypatch):
    calls = []

    def fake(domain, ids, timeout):
        calls.append(list(ids))
        return {i: (RCS_DESC, [1511]) for i in ids if i != 5}
    monkeypatch.setattr(superseded, "_fetch", fake)
    path = tmp_path / superseded.CACHE_FILE
    cache = superseded.refresh(path, "cyberpunk2077", [17110, 5], now=1000.0)
    assert superseded.lookup(cache, 17110) == [23399, 23180]
    assert superseded.lookup(cache, 17110, "needs") == [1511]
    # Nr. 5 kennt Nexus nicht -- wird trotzdem gemerkt und nicht jedes Mal neu gefragt
    superseded.refresh(path, "cyberpunk2077", [17110, 5], now=2000.0)
    assert calls == [[5, 17110]]
    superseded.refresh(path, "cyberpunk2077", [17110], now=2000.0, versions={17110: "2.0"})
    assert calls[-1] == [17110], "neue Mod-Version fragt neu"
    superseded.refresh(path, "cyberpunk2077", [17110], now=1000.0 + superseded.MAX_AGE + 1)
    assert calls[-1] == [17110]


def test_refresh_keeps_cache_when_offline(tmp_path, monkeypatch):
    import urllib.error

    def offline(*a):
        raise urllib.error.URLError("offline")
    monkeypatch.setattr(superseded, "_fetch", offline)
    assert superseded.refresh(tmp_path / "c.json", "cyberpunk2077", [1]) == {}


def test_run_reads_meta_and_skips_translations(tmp_path, monkeypatch):
    mods_dir = tmp_path / "mods"
    for name, meta, method in (("A", "[General]\nmodid = 7\n", "X.F"),
                               ("B", "[General]\nmodid = 8\n", "X.F"),
                               ("DE - A", "[General]\nmarker = translation\ntranslationOf = A\n", "X.F")):
        d = mods_dir / name / "r6/scripts"
        d.mkdir(parents=True)
        (d / "x.reds").write_text(f"@replaceMethod({method.split('.')[0]})\nfunc {method.split('.')[1]}() -> Void {{}}\n")
        (mods_dir / name / "meta.ini").write_text(meta)
    monkeypatch.setattr(superseded, "_fetch", lambda d, ids, t: {})
    order = [SimpleNamespace(name=n, pos=i, label=n) for i, n in enumerate(["A", "B", "DE - A"])]
    found = overlap.run(order, mods_dir, tmp_path / "base", "cyberpunk2077", {})
    assert [(f.kind, f.mods) for f in found] == [("same_spot", ["A", "B"])]


# ── Seite ─────────────────────────────────────────────────────────────

@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _page(switchable=True):
    from anvil.dialogs._crash_help_window.page_order import OrderPage
    from tests.test_crash_help_window import _Provider
    prov = _Provider()
    prov.accepted, prov.started, prov.dismissed = [], [], []
    prov.overlap_accept = lambda key: prov.accepted.append(key)
    prov.bisect_start = lambda pinned, only=None: prov.started.append(only) or ""
    went = []
    ctx = SimpleNamespace(provider=prov, move=lambda mv: None, can_switch=lambda *a: switchable,
                          label_of=lambda n: n, go=lambda t, *a: went.append(t), has_mod=lambda n: False,
                          open_url=lambda u: None, mods_changed=lambda: None,
                          dismiss=lambda f: prov.dismissed.append(f), list_order=lambda names: list(names))
    return OrderPage(ctx), prov, went


def _finding():
    return check([m("A", 0), m("B", 1)], {"A": Touch(methods=["X.F"]), "B": Touch(methods=["X.F"])})[0]


def _button(page, text):
    from PySide6.QtWidgets import QPushButton
    return next(b for b in page.findChildren(QPushButton) if b.text() == text)


def test_page_accept_removes_card(app):
    from anvil.core.crash.model import Result
    from anvil.core.translator import tr
    page, prov, _went = _page()
    page.show_result(Result(order=[_finding()]))
    _button(page, tr("crash.order.accept")).click()
    assert prov.accepted == ["same_spot:A|B"] and len(prov.dismissed) == 1
    assert page._found == []


def test_page_split_test_starts_bisect_with_the_pair(app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from anvil.core.crash.model import Result
    from anvil.core.translator import tr
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    page, prov, went = _page()
    page.show_result(Result(order=[_finding()]))
    _button(page, tr("crash.order.split_test")).click()
    assert prov.started == [["A", "B"]] and went == ["bisect"]


def test_page_split_test_disabled_for_shared_mods(app):
    from anvil.core.crash.model import Result
    from anvil.core.translator import tr
    page, _prov, _went = _page(switchable=False)
    page.show_result(Result(order=[_finding()]))
    btn = _button(page, tr("crash.order.split_test"))
    assert not btn.isEnabled() and btn.toolTip() == tr("crash.order.split_test_shared")


def test_new_texts_in_every_language():
    import json
    keys = ["same_spot", "replaced_by", "incompatible", "same_slot", "same_topic"]
    for lang in ("de", "en", "es", "fr", "it", "pt", "ru"):
        d = json.loads((Path(__file__).parent.parent / "anvil/locales" / f"{lang}.json").read_text(encoding="utf-8"))
        o = d["crash"]["order"]
        for k in keys:
            assert "title" in o[k], (lang, k)
        for k in ("split_test", "accept", "split_test_shared", "split_test_confirm", "filter_same_job",
                  "group_same_job", "area_job"):
            assert o[k], (lang, k)
        for topic in ("driving", "ripperdoc_stock", "prices", "traffic"):
            assert o["same_topic"][f"why_{topic}"], (lang, topic)
        assert "{slots}" in o["same_slot"]["why"], lang


def test_cache_drops_deleted_mods(tmp_path):
    for name in ("A", "B"):
        (tmp_path / "mods" / name / "r6/tweaks").mkdir(parents=True)
    cache = tmp_path / "cache.json"
    S.touches(tmp_path / "mods", ["A", "B"], cache)
    import shutil
    shutil.rmtree(tmp_path / "mods" / "B")
    S.touches(tmp_path / "mods", ["A"], cache)
    assert set(S.load_cache(cache)) == {"A"}


# ── Nachbesserungen aus der Prüfung ───────────────────────────────────

def test_tweak_flat_list_replaces_whole_list():
    text = """\
Vendors.shop.itemStock:
  - Items.A
  - Items.B
Vendors.other.itemStock:
  - !append Items.C
Items.Gun:
  price: 5
"""
    assert S.parse_tweak(text) == {"Vendors.shop.itemStock", "Items.Gun.price"}


def test_commented_out_code_does_not_count():
    reds = """\
// @replaceMethod(A)
// func Old() -> Void {}
/* @replaceMethod(B)
func Older() -> Void {} */
@replaceMethod(C) func Live() -> Void {}
"""
    assert S.parse_reds(reds) == {"C.Live"}
    lua = """\
-- TweakDB:SetFlat("Items.A.price", 1)
--[[ TweakDB:SetFlat("Items.B.price", 1) ]]
TweakDB:SetFlat("Items.C.price", 1) -- echte Zeile
"""
    assert S.parse_lua(lua)[0] == {"Items.C.price"}


def test_lua_pattern_uses_only_names_from_lists():
    text = """\
local shops = { "hey_spr_ripperdoc_01" }
local unrelated = "some_setting_name"
TweakDB:SetFlat("Vendors." .. shop .. ".itemStock", x)
"""
    assert S.parse_lua(text)[0] == {"Vendors.hey_spr_ripperdoc_01.itemStock"}


def test_same_ini_key_in_different_files_meets(tmp_path):
    for mod, fname in (("Traffic", "traffic.ini"), ("Edgerunner", "ee.ini")):
        d = tmp_path / mod / "engine/config/platform/pc"
        d.mkdir(parents=True)
        (d / fname).write_text("[Traffic]\nUncrowdOneLaneRoads = true\n")
    a, b = S.scan_mod(tmp_path / "Traffic"), S.scan_mod(tmp_path / "Edgerunner")
    assert [f.kind for f in check([m("Traffic", 0), m("Edgerunner", 1)], {"Traffic": a, "Edgerunner": b})] \
        == ["same_spot"]


def test_single_word_name_inside_other_is_no_addon():
    t = Touch(methods=["X.F"])
    found = check([m("Healing", 0), m("Immersive Healing", 1)], {"Healing": t, "Immersive Healing": t})
    assert [f.kind for f in found] == ["same_spot"]


def test_nexus_text_must_be_about_the_mod_itself():
    socks = ("The socks of this outfit were replaced by "
             "[url=https://www.nexusmods.com/cyberpunk2077/mods/999]Tights and Socks[/url].")
    assert superseded.parse(socks, 1, "cyberpunk2077") == ([], [])


@pytest.mark.parametrize("text", [
    "No conflicts with [url=https://www.nexusmods.com/cyberpunk2077/mods/5]X[/url].",
    "This patch fixes the incompatibility with [url=https://www.nexusmods.com/cyberpunk2077/mods/5]X[/url].",
    "No longer conflicts with [url=https://www.nexusmods.com/cyberpunk2077/mods/5]X[/url].",
])
def test_nexus_negated_incompatibility_is_ignored(text):
    assert superseded.parse(text, 1, "cyberpunk2077") == ([], [])


def test_nexus_hint_skipped_for_required_mod():
    patch = m("Patch", 0, nexus_id=1, incompatible=[2], needs=[2])
    base = m("Base", 1, nexus_id=2)
    assert check([patch, base], {}) == []


def test_network_error_types_keep_cache(tmp_path, monkeypatch):
    import http.client

    def broken(*a):
        raise http.client.IncompleteRead(b"")
    monkeypatch.setattr(superseded, "_fetch", broken)
    assert superseded.refresh(tmp_path / "c.json", "cyberpunk2077", [1]) == {}


def test_run_never_breaks_the_scan(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("kaputt")
    monkeypatch.setattr(overlap, "_run", boom)
    order = [SimpleNamespace(name="A", pos=0, label="A")]
    assert overlap.run(order, tmp_path, tmp_path, "cyberpunk2077", {}) == []


def test_split_test_names_the_lower_mod_as_off(app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from anvil.core.crash.model import Result
    from anvil.core.translator import tr
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda _w, _t, text, *a: asked.append(text)
                        or QMessageBox.StandardButton.No)
    page, prov, _went = _page()
    page.show_result(Result(order=[_finding()]))
    _button(page, tr("crash.order.split_test")).click()
    assert asked == [tr("crash.order.split_test_confirm", off="B", other="A")] and prov.started == []


def test_stored_requirements_count_as_related(tmp_path):
    import json
    path = tmp_path / "nexus_requirements.json"
    from anvil.core import nexus_requirements
    nexus_requirements.save_cache(path, "cyberpunk2077", 1, [nexus_requirements.Requirement(2, "Base", "", "", False)])
    mods = overlap.with_requirements([m("Patch", 0, nexus_id=1)], path, "cyberpunk2077")
    assert mods[0].needs == [2]
    assert json.loads(path.read_text())


# ── Runde 2 ───────────────────────────────────────────────────────────

L = "[url=https://www.nexusmods.com/cyberpunk2077/mods/{}]X[/url]"


@pytest.mark.parametrize("text, by, bad", [
    # Platform Heels: nur die Socken sind veraltet, nicht die Mod
    ("the lace socks that used to be included with this mod are now obsolete and replaced by the ones "
     "included in my " + L.format(16702) + " mod.", [], []),
    ("This mod replaces the deprecated " + L.format(7) + ".", [], []),
    ("This mod is now obsolete, use " + L.format(8) + ". Compatible with " + L.format(9) + ".", [8], []),
    ("Compatible with " + L.format(5) + ". Not compatible with " + L.format(6) + ".", [], [6]),
    ("This patch is incompatible with " + L.format(6) + ".", [], [6]),
    ("Incompatible:<br />[list]<br />[*]" + L.format(11) + "[/*]<br />[*]" + L.format(12)
     + "[/*]<br />[/list]<br />Thanks to " + L.format(13) + " for help with all of this.", [], [11, 12]),
])
def test_nexus_sentences(text, by, bad):
    assert superseded.parse(text, 1, "cyberpunk2077") == (by, bad)


def test_reds_const_and_unsafe():
    text = "@replaceMethod(A)\npublic const func Get() -> Int32 { return 1; }\n" \
           "@replaceGlobal()\npublic static unsafe func G() -> Void {}\n"
    assert S.parse_reds(text) == {"A.Get", "global.G"}


def test_tweak_anchor_alias_and_variants():
    text = """\
Items.Base.price: &p 5
Items.Other.price: *p
Items.skirt_${color}:
  $instances:
    - { color: red }
  price: 1
"""
    assert S.parse_tweak(text) == {"Items.Base.price", "Items.Other.price"}


def test_accepted_pair_holds_for_every_kind():
    t = Touch(methods=["X.F"])
    a = m("A", 0, nexus_id=1, incompatible=[2])
    b = m("B", 1, nexus_id=2)
    first = check([a, b], {"A": t, "B": t})
    assert [f.kind for f in first] == ["incompatible"]
    accepted = {overlap.finding_key(first[0])}
    assert check([a, b], {"A": t, "B": t}, accepted=accepted) == []


def test_no_topic_hint_when_pair_already_reported():
    t = Touch(tweaks=["Vendors.a_ripperdoc_01.itemStock", "Vendors.b_ripperdoc_01.itemStock"])
    found = check([m("Dark Future", 0), m("Specialized Ripperdocs", 1)],
                  {"Dark Future": t, "Specialized Ripperdocs": t})
    assert [f.kind for f in found] == ["same_spot"]


# ── Runde 3 ───────────────────────────────────────────────────────────

def test_alias_to_appending_anchor_is_no_replace():
    text = """\
Vendors.a_ripperdoc.itemStock: &stock !append-once
  - Items.X
Vendors.b_ripperdoc.itemStock: *stock
Vendors.c_ripperdoc.itemStock: &plain
  - Items.Y
Vendors.d_ripperdoc.itemStock: *plain
Items.Z:
  stock: *stock
"""
    assert S.parse_tweak(text) == {"Vendors.c_ripperdoc.itemStock", "Vendors.d_ripperdoc.itemStock"}


def test_compatible_list_is_no_incompatibility():
    text = ("Incompatible with nothing known.<br />Compatible with " + L.format(5) + "<br />"
            "Incompatible:<br />[list]<br />[*]" + L.format(6) + "[/*]<br />[/list]<br />"
            "Compatible with:<br />[*]" + L.format(7) + "[/*]")
    assert superseded.parse(text, 1, "cyberpunk2077") == ([], [6])


def test_accept_covers_every_successor_and_the_install_bell():
    old = m("Old", 0, nexus_id=1, replaced_by=[2, 3])
    a, b = m("New A", 1, nexus_id=2), m("New B", 2, nexus_id=3)
    f = check([old, a, b], {})[0]
    keys = set(overlap.finding_keys(f))
    assert len(keys) == 2 and check([old, a, b], {}, accepted=keys) == []
    t = Touch(methods=["X.F"])
    accepted = {overlap._pair_key("incompatible", "New", "Shop")}
    assert overlap.against(m("New", 9), t, [m("Shop", 0)], {"Shop": t}, accepted) == []


# ── Runde 4 ───────────────────────────────────────────────────────────

def test_anchor_on_property_with_append_list():
    text = """\
Items.Mine:
  objectActions: &acts
    - !append-once Items.A
  tags: &t !append-once Weapon
  price: &p 5
"""
    assert S.parse_tweak(text) == {"Items.Mine.price"}


def test_recommended_mod_after_however_is_not_incompatible():
    text = ("Not compatible with " + L.format(5) + "; however, I highly recommend " + L.format(6) + ".")
    assert superseded.parse(text, 1, "cyberpunk2077") == ([], [5])


def test_recommended_list_after_however_is_not_incompatible():
    text = ("Not compatible with lighting mods; however, I highly recommend these:<br />"
            + L.format(5) + "<br />" + L.format(6))
    assert superseded.parse(text, 1, "cyberpunk2077") == ([], [])


def test_html_entities_do_not_split_the_sentence():
    text = (L.format(12607) + " &amp; " + L.format(10569) + " &amp; " + L.format(28954) + " – incompatible")
    assert superseded.parse(text, 1, "cyberpunk2077") == ([], [12607, 10569, 28954])


# ── gleicher Wert an derselben Stelle ─────────────────────────────────

STAT = "BaseStats.BiomonEquipped:\n  $type: Stat\n  enumName: BiomonEquipped\n  flags: [ ]\n  max: 1\n  min: 0\n"


def _spots(a: str, b: str, lua: str = "") -> list[str]:
    def touch(text):
        v = S.parse_tweak_values(text)
        return S.Touch(tweaks=sorted(v), values={k: x for k, x in v.items() if x})
    ta, tb = touch(a), touch(b)
    if lua:
        tb.lua = [lua]
    found = check([OverlapMod("Eins", 0), OverlapMod("Zwei", 1)], {"Eins": ta, "Zwei": tb})
    return [f.kind for f in found]


def test_same_value_in_both_mods_is_no_finding():
    assert _spots(STAT, STAT) == []
    assert _spots(STAT, STAT.replace("[ ]", "[]").replace("max: 1", "max: 1  # höchstens")) == []
    assert _spots("Items.A.price: 5\n", "Items.A:\n  price: 5\n") == []
    assert _spots("Items.A:\n  tags:\n    - x\n    - y\n", "Items.A:\n  tags: [ x, y ]\n") == []


def test_different_value_is_still_a_finding():
    assert _spots(STAT, STAT.replace("max: 1", "max: 2")) == ["same_spot"]
    assert _spots("Items.A.price: 5\n", "Items.A.price: 6\n") == ["same_spot"]


def test_unreadable_values_stay_a_finding():
    nested = "Items.A:\n  stats:\n    - $type: X\n      value: 1\n"
    assert _spots(nested, nested) == ["same_spot"]
    multi = "Items.A.list: [\n  a ]\n"
    assert _spots(multi, multi) == ["same_spot"]
    alias = "Items.A.price: *p\n"
    assert _spots(alias, alias) == ["same_spot"]
    assert _spots("Items.A.price: 5\nItems.A.price: 6\n", "Items.A.price: 5\n") == ["same_spot"]
    assert _spots("Items.A:\n  $base: Items.X\n  price: 5\n", "Items.A:\n  $base: Items.Y\n  price: 5\n") == ["same_spot"]
    assert _spots("Items.A.price: 5\n", "Items.A.price: 5\n", lua="Items.A.price") == ["same_spot"]


@pytest.mark.parametrize("a, b", [
    ('Items.A.name: "Level #1"\n', 'Items.A.name: "Level #2"\n'),
    ("Items.A.text: Hallo\n  Welt\n", "Items.A.text: Hallo\n  Mond\n"),
    ("Items.$(n):\n  $instances:\n    - { n: A, v: X }\n  $base: Items.$(v)\n  price: 5\n",
     "Items.$(n):\n  $instances:\n    - { n: A, v: Y }\n  $base: Items.$(v)\n  price: 5\n"),
    ("Items.A.list: [[a, b]]\n", "Items.A.list: [a, b]\n"),
    ('Items.A.list: ["a, b"]\n', "Items.A.list: [a, b]\n"),
    ('Items.A.list: "[a]"\n', "Items.A.list: [a]\n"),
])
def test_values_that_only_look_equal_stay_a_finding(a, b):
    assert _spots(a, b) == ["same_spot"]


def test_quotes_do_not_matter_for_simple_values():
    assert _spots('Items.A.name: "Kleid"\n', "Items.A.name: Kleid\n") == []


def test_values_survive_the_cache(tmp_path):
    d = tmp_path / "Mod" / "r6" / "tweaks"
    d.mkdir(parents=True)
    (d / "a.yaml").write_text(STAT)
    first = S.touches(tmp_path, ["Mod"], tmp_path / "c.json")
    assert first["Mod"].values["BaseStats.BiomonEquipped.max"] == "1"
    assert S.touches(tmp_path, ["Mod"], tmp_path / "c.json") == first
