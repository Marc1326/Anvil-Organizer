"""Crash-Helper Frühwarnung: Risse finden, neu von alt trennen, Vorschläge, Knöpfe, Glocke."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from anvil.core.crash import analysis, cracks, knowledge, logs
from anvil.core.crash.locate import ModLocator
from anvil.core.crash.model import CLEAN, CRASH, Crack, Finding, LogLine, Result, Session, Text

XL = "red4ext/plugins/ArchiveXL/ArchiveXL.log"
RS = "r6/logs/redscript_rCURRENT.log"
WORLD = ("[WorldStreaming] ! kirschbaum_more.xl: The target node #147 has type worldCookedStaticMeshNode, "
         "but the mod expects worldEntityNode")


def ts(text: str) -> float:
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").timestamp()


def _line(t: float, text: str, src: str = XL, level: str = "warn") -> LogLine:
    return LogLine(t, src, level, text, f"{logs.source_kind(src)}|{logs.normalize(text)}")


def _session(stamp: str, start: str, minutes: int, status: str, lines=()) -> Session:
    s = Session(stamp, ts(start), ts(start) + minutes * 60, status)
    s.lines = list(lines)
    return s


FILES = {"Kirschbaum Allee": ["archive/pc/mod/kirschbaum_more.xl"],
         "Laternen Mod": ["r6/scripts/laternen/Laternen.reds"],
         "Bus Mod": ["r6/scripts/busmod/Bus.reds"],
         "Basis Mod": ["r6/scripts/basis/Basis.reds"]}


def _analyzer(sess, enabled=("Kirschbaum Allee", "Laternen Mod", "Bus Mod"), **kw) -> analysis.Analyzer:
    mods = [analysis.ModInfo(n, n in enabled, "1", 0, False) for n in FILES]
    return analysis.Analyzer(sess, ModLocator(FILES, {}), mods, now=ts("2026-12-12 12:00:00"),
                             arrival_files=FILES, **kw)


def _clean(i: int, lines=None) -> Session:
    # ein sauberes Spiel ohne Logs taugt nicht zum Vergleich -- eine harmlose Zeile gehoert dazu
    if lines is None:
        lines = [_line(ts(f"2026-12-1{i} 10:01:00"), "harmlos", src="r6/logs/mods/x.log")]
    return _session(f"2026121{i}-100000", f"2026-12-1{i} 10:00:00", 60, CLEAN, lines)


# ── Logs ─────────────────────────────────────────────────────────────

def test_redscript_message_lines_join_their_warning():
    raw = ["[WARN - Fri, 11 Dec 2026 13:03:04 +0100] At C:\\Games\\r6\\scripts\\laternen\\Laternen.reds:12:1:",
           "@replaceMethod(StreetLamp)",
           "^^^^^^^^^^^^^^^^^^^^^^^^^^",
           "this method replacement overwrites a previous annotation targeting the same method",
           "[INFO - Fri, 11 Dec 2026 13:03:05 +0100] Compilation complete",
           "freie Zeile nach INFO"]
    out = logs.problem_lines(RS, [(1.0, r) for r in raw])
    assert len(out) == 1
    assert "overwrites a previous annotation" in out[0].text
    assert "freie Zeile" not in out[0].text
    assert knowledge.match(out[0].source, out[0].text).id == "script_conflict"


def test_other_logs_keep_their_one_line_messages():
    raw = ["[2026-12-11 10:00:00.000] [error] kaputt", "    stack frame ohne Stufe"]
    out = logs.problem_lines(XL, [(1.0, r) for r in raw])
    assert [ln.text for ln in out] == ["kaputt"]


# ── Risse finden ─────────────────────────────────────────────────────

def test_new_crack_is_new_and_old_one_is_not():
    base = _clean(0, [_line(ts("2026-12-10 10:10:00"), "Laternen.reds: compile error", src="r6/logs/redscript_x.log",
                            level="error")])
    s = _session("20261211-100000", "2026-12-11 10:00:00", 60, CLEAN,
                 [_line(ts("2026-12-11 10:05:00"), WORLD), _line(ts("2026-12-11 10:06:00"), WORLD),
                  _line(ts("2026-12-11 10:07:00"), "Laternen.reds: compile error", src="r6/logs/redscript_x.log",
                        level="error")])
    loc = ModLocator(FILES, {})
    found = cracks.find(s, base, lambda ln: loc.for_line(ln.source, ln.text))
    world = next(c for c in found if c.rule == "sector_mismatch")
    script = next(c for c in found if c.rule == "script_error")
    assert world.new and world.count == 2 and world.mod == "Kirschbaum Allee" and world.level == "high"
    assert not script.new and script.mod == "Laternen Mod"
    assert found[0] is world            # neue zuerst


def test_without_clean_game_nothing_counts_as_new():
    s = _session("20261211-100000", "2026-12-11 10:00:00", 60, CLEAN, [_line(ts("2026-12-11 10:05:00"), WORLD)])
    c = cracks.find(s, None, lambda ln: "")[0]
    assert not c.new and not c.compared


def test_first_game_ever_raises_no_alarm():
    res = _analyzer([_session("20261211-100000", "2026-12-11 10:00:00", 60, CRASH,
                              [_line(ts("2026-12-11 10:50:00"), WORLD),
                               _line(ts("2026-12-11 10:51:00"), "Items.Kirsche: cannot apply",
                                     src="red4ext/plugins/TweakXL/TweakXL.log", level="error")])]).run()
    d = res.diagnoses["20261211-100000"]
    assert d.verdict.key != "crash.verdict.crack"
    f = next(f for f in res.health if f.mod == "Kirschbaum Allee" and "crack" in f.title.key)
    assert f.body.key == "crash.health.crack_nobase.body" and f.level == "low"
    keys = [f.title.key for f in res.health]
    assert "crash.health.crack_old.title" not in keys and "crash.health.crack_nobase.title" in keys


def test_redscript_warning_is_no_script_error():
    warn = _line(1.0, "At C:\\Games\\r6\\scripts\\laternen\\Laternen.reds:3:1: if failed { return; } ^^^ "
                      "unused value", src=RS, level="warn")
    assert cracks.rule_of(warn) == ""
    assert cracks.rule_of(LogLine(1.0, RS, "error", warn.text, "x")) == "script_error"


def test_old_strong_crack_is_no_suspect():
    sess = _world_crash(10)
    for s in sess[:2]:
        s.lines = [_line(s.start + 300, WORLD)]
    d = _analyzer(sess).run().diagnoses["20261212-100000"]
    assert "Kirschbaum Allee" not in d.suspects and d.verdict.key != "crash.verdict.crack"


def test_hang_verdict_stays():
    from anvil.core.crash.model import AcrReport
    sess = _world_crash(10)
    sess[-1].acr = AcrReport("acr.txt", sess[-1].end, title="THREAD 364 STALLED (25.110s)")
    d = _analyzer(sess).run().diagnoses["20261212-100000"]
    assert d.verdict.key != "crash.verdict.crack" and "Kirschbaum Allee" in d.suspects


def test_gpu_messages_are_no_cracks():
    ln = _line(1.0, "DXGI_ERROR_DEVICE_REMOVED", src="red4ext/logs/red4ext-1.log", level="error")
    assert cracks.rule_of(ln) == ""


# ── zweite Mod beim Skript-Konflikt ──────────────────────────────────

def _reds(mods_dir: Path, mod: str, rel: str, cls: str, func: str, pad: int = 0) -> None:
    p = mods_dir / mod / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n" * pad + f"@replaceMethod({cls})\nprotected func {func}() -> Void {{\n}}\n")


def test_conflict_partner_is_the_mod_with_the_same_function(tmp_path):
    _reds(tmp_path, "Laternen Mod", "r6/scripts/laternen/Laternen.reds", "StreetLamp", "TurnOn", pad=11)
    _reds(tmp_path, "Bus Mod", "r6/scripts/busmod/Bus.reds", "StreetLamp", "TurnOff")
    _reds(tmp_path, "Basis Mod", "r6/scripts/basis/Basis.reds", "StreetLamp", "TurnOn")
    text = "At C:\\Games\\Cyberpunk 2077\\r6\\scripts\\laternen\\Laternen.reds:12:1: @replaceMethod(StreetLamp) ..."
    assert cracks.conflict_partner(text, "Laternen Mod", tmp_path, FILES,
                                   {"Laternen Mod", "Bus Mod", "Basis Mod"}) == "Basis Mod"
    # ausgeschaltete Mods zählen nicht
    assert cracks.conflict_partner(text, "Laternen Mod", tmp_path, FILES, {"Laternen Mod", "Bus Mod"}) == ""


def test_conflict_partner_needs_the_named_file(tmp_path):
    text = "At C:\\Games\\r6\\scripts\\fremd\\Fremd.reds:3:1: @replaceMethod(StreetLamp)"
    assert cracks.conflict_partner(text, "Laternen Mod", tmp_path, FILES, {"Basis Mod"}) == ""


# ── Auswertung ───────────────────────────────────────────────────────

def _world_crash(minutes_before: int = 10) -> list[Session]:
    sess = [_clean(0), _clean(1)]
    c = _session("20261212-100000", "2026-12-12 10:00:00", 30, CRASH)
    c.lines = [_line(c.end - minutes_before * 60, WORLD)]
    return sess + [c]


def test_new_strong_crack_long_before_the_crash_becomes_the_suspect():
    res = _analyzer(_world_crash(10)).run()
    d = res.diagnoses["20261212-100000"]
    assert d.suspects[0] == "Kirschbaum Allee"
    assert d.verdict.key == "crash.verdict.crack"
    assert any("kirschbaum_more.xl" in e.text and e.mod == "Kirschbaum Allee" for e in d.evidence)


def test_health_shows_crack_with_off_and_nexus_buttons():
    res = _analyzer(_world_crash(), nexus_ids={"Kirschbaum Allee": 4711}).run()
    f = next(f for f in res.health if f.title.key == "crash.health.crack.title")
    assert f.level == "high" and f.mod == "Kirschbaum Allee"
    assert f.actions == ["off:Kirschbaum Allee", "nexus:4711"]
    assert analysis.FLAG_CRACK in res.mod_flags["Kirschbaum Allee"]
    assert res.cracks_stamp == "20261212-100000" and res.cracks[0].mod == "Kirschbaum Allee"


def test_switched_off_mod_gets_no_off_button():
    res = _analyzer(_world_crash(), enabled=("Laternen Mod",)).run()
    f = next(f for f in res.health if f.title.key == "crash.health.crack.title")
    assert f.actions == []


def test_required_mod_that_is_off_is_offered():
    res = _analyzer(_world_crash(), enabled=("Kirschbaum Allee",),
                    requires={"Kirschbaum Allee": ["Basis Mod"]}).run()
    f = next(f for f in res.health if f.title.key == "crash.health.crack.title")
    assert f.actions[0] == "on:Basis Mod"


def test_old_weak_cracks_are_background_noise():
    tweak = "Items.Kirsche.slotPartList: Ambiguous definition. The value type cannot be determined."
    tw = "red4ext/plugins/TweakXL/TweakXL.log"
    sess = [_clean(0, [_line(ts("2026-12-10 10:05:00"), tweak, src=tw, level="error")]),
            _clean(1, [_line(ts("2026-12-11 10:05:00"), tweak, src=tw, level="error")])]
    res = _analyzer(sess).run()
    keys = [f.title.key for f in res.health]
    assert "crash.health.crack_old.title" in keys and "crash.health.crack.title" not in keys
    assert not res.mod_flags


def test_unknown_mod_is_never_guessed():
    sess = [_clean(0), _session("20261211-100000", "2026-12-11 10:00:00", 60, CLEAN,
                                [_line(ts("2026-12-11 10:05:00"), "[WorldStreaming] ! fremd.xl: The target node #1 "
                                                                  "has type x, but the mod expects y")])]
    res = _analyzer(sess).run()
    f = next(f for f in res.health if f.title.key == "crash.health.crack_unknown.title")
    assert f.mod == "" and f.actions == ["bisect"]


def test_many_new_cracks_are_grouped():
    names = "abcdefghijkl"
    lines = [_line(ts("2026-12-11 10:05:00") + i, f"[WorldStreaming] ! fremd_{n}.xl: The target node #1 has "
                                                     f"type x, but the mod expects y") for i, n in enumerate(names)]
    sess = [_clean(0), _session("20261211-100000", "2026-12-11 10:00:00", 60, CLEAN, lines)]
    res = _analyzer(sess).run()
    keys = [f.title.key for f in res.health]
    assert keys.count("crash.health.crack_unknown.title") == analysis.CRACKS_SHOWN
    assert "crash.health.crack_more.title" in keys


def test_script_conflict_names_both_mods(tmp_path):
    _reds(tmp_path, "Laternen Mod", "r6/scripts/laternen/Laternen.reds", "StreetLamp", "TurnOn", pad=11)
    _reds(tmp_path, "Bus Mod", "r6/scripts/busmod/Bus.reds", "StreetLamp", "TurnOn")
    text = ("At C:\\Games\\Cyberpunk 2077\\r6\\scripts\\laternen\\Laternen.reds:12:1: @replaceMethod(StreetLamp) "
            "^^^ this method replacement overwrites a previous annotation targeting the same method")
    sess = [_clean(0), _session("20261211-100000", "2026-12-11 10:00:00", 60, CLEAN,
                                [_line(ts("2026-12-11 10:01:00"), text, src=RS)])]
    res = _analyzer(sess, mods_dir=tmp_path).run()
    f = next(f for f in res.health if f.title.key == "crash.health.crack_conflict.title")
    assert dict(f.title.params) == {"mod": "Laternen Mod", "other": "Bus Mod"}
    assert f.actions == ["off:Laternen Mod", "off:Bus Mod"]


# ── Text im Text ─────────────────────────────────────────────────────

def test_text_inside_text_is_translated():
    from anvil.core.translator import tr
    from anvil.dialogs._crash_help_window.widgets import t
    out = t(Text.of("crash.health.crack.title", mod="X", what=Text.of("crash.kb.sector_mismatch.title")))
    assert tr("crash.kb.sector_mismatch.title") in out and "Text(" not in out


# ── Hauptfenster: schalten und Glocke ────────────────────────────────

def _win(tmp_path, rows):
    from tests.test_crash_help_mixin import _Win
    return _Win(tmp_path, rows)


def _rows():
    from tests.test_crash_help_mixin import _row
    return [_row("Kirschbaum Allee"), _row("Basis Mod", enabled=False)]


def test_switch_makes_backup_first_then_switches(tmp_path, monkeypatch):
    win = _win(tmp_path, _rows())
    calls = []
    # gesichert wird der Stand VOR dem Schalten
    monkeypatch.setattr(type(win), "_crash_help_backup",
                        lambda self: calls.append(self.state()["Kirschbaum Allee"]) or "")
    monkeypatch.setattr(type(win), "_crash_help_game_up", lambda self: False)
    assert win._crash_help_switch("Kirschbaum Allee", False) == ""
    assert calls == [True] and win.state()["Kirschbaum Allee"] is False
    assert win._crash_help_switch("Basis Mod", True) == ""
    assert win.state()["Basis Mod"] is True
    # steht schon so: keine Sicherung
    assert win._crash_help_switch("Basis Mod", True) == ""
    assert len(calls) == 2


def test_switch_refused_while_game_runs_or_bisect_or_backup_fails(tmp_path, monkeypatch):
    from anvil.core.crash import archive, bisect
    win = _win(tmp_path, _rows())
    monkeypatch.setattr(type(win), "_crash_help_game_up", lambda self: True)
    assert win._crash_help_switch("Kirschbaum Allee", False)
    monkeypatch.setattr(type(win), "_crash_help_game_up", lambda self: False)
    assert win._crash_help_switch("Gibt es nicht", False)
    monkeypatch.setattr(type(win), "_crash_help_backup", lambda self: "kaputt")
    assert win._crash_help_switch("Kirschbaum Allee", False) == "kaputt"
    assert win.state()["Kirschbaum Allee"] is True
    monkeypatch.setattr(type(win), "_crash_help_backup", lambda self: "")
    state = bisect.start("Vanilla", [("Kirschbaum Allee", True), ("Basis Mod", True)], [], set())
    base = archive.base_dir(win._current_instance_path)
    base.mkdir(parents=True)
    bisect.save(base, state)
    assert win._crash_help_switch("Kirschbaum Allee", False)
    assert win.state()["Kirschbaum Allee"] is True


def test_switch_refused_when_default_plays_another_profile(tmp_path, monkeypatch):
    win = _win(tmp_path, _rows())
    monkeypatch.setattr(type(win), "_crash_help_game_up", lambda self: False)
    monkeypatch.setattr(type(win), "_crash_help_played_profile", lambda self: tmp_path / "ebb")
    assert win._crash_help_switch("Kirschbaum Allee", False)
    assert win.state()["Kirschbaum Allee"] is True


def _bell(win, result, stamp):
    worker = SimpleNamespace(notify=True, instance=win._current_instance_path, callbacks=[],
                             deleteLater=lambda: None)
    win._crash_active = worker
    win._crash_help_scan_done(worker, result, [stamp])


def _crack(new=True, level="high"):
    return Crack("sector_mismatch", level, "Kirschbaum Allee", 3, 1.0, WORLD, XL, new=new)


def test_bell_after_clean_game_only_for_new_strong_crack(tmp_path):
    win = _win(tmp_path, _rows())
    s = Session("20261211-100000", 1.0, 2.0, CLEAN)
    _bell(win, Result(sessions=[s], cracks=[_crack(new=False)], cracks_stamp=s.stamp), s.stamp)
    _bell(win, Result(sessions=[s], cracks=[_crack(level="medium")], cracks_stamp=s.stamp), s.stamp)
    assert win.notes == []
    _bell(win, Result(sessions=[s], cracks=[_crack()], cracks_stamp=s.stamp), s.stamp)
    assert len(win.notes) == 1 and win.notes[0][0] == "warning"
    assert "Kirschbaum Allee" in win.notes[0][2]


def test_bell_ignores_cracks_of_an_older_game(tmp_path):
    win = _win(tmp_path, _rows())
    s = Session("20261211-100000", 1.0, 2.0, CLEAN)
    _bell(win, Result(sessions=[s], cracks=[_crack()], cracks_stamp="20261210-100000"), s.stamp)
    assert win.notes == []


def test_scan_reads_nexus_ids_and_required_mods(tmp_path):
    from anvil._mainwindow.crash_help import _CrashScanWorker
    mods = tmp_path / ".mods"
    for name, mod_id in (("Kirschbaum Allee", "4711"), ("Basis Mod", "99"), ("Extra", "5"), ("Ohne", "0"),
                         ("Hart Mod", "77"), ("Leer Mod", "8")):
        (mods / name).mkdir(parents=True)
        (mods / name / "meta.ini").write_text(f"[General]\nmodid = {mod_id}\n")
    req = tmp_path / "nexus_requirements.json"
    req.write_text(json.dumps({"cyberpunk2077:4711": {"items": [
        {"mod_id": 99, "name": "Basis", "notes": "Required"},
        {"mod_id": 5, "name": "Extra", "notes": "Optional requirement for more looks"},
        {"mod_id": 8, "name": "Leer", "notes": ""},
        {"mod_id": 77, "name": "Hart", "notes": "Hard Requirement - pick one"},
        {"mod_id": 12345, "name": "Nicht installiert", "notes": ""}]}}))
    data = SimpleNamespace(mods_dir=mods, requirements_file=req, nexus_domain="cyberpunk2077",
                           arrival_files={"Kirschbaum Allee": [], "Basis Mod": [], "Extra": [], "Ohne": [],
                                          "Hart Mod": [], "Leer Mod": []})
    worker = _CrashScanWorker(data)
    _times, ids = worker._mod_meta()
    assert ids == {"Kirschbaum Allee": 4711, "Basis Mod": 99, "Extra": 5, "Hart Mod": 77, "Leer Mod": 8}
    assert worker._requires(ids) == {"Kirschbaum Allee": ["Basis Mod", "Hart Mod"]}
    # zwei Fassungen derselben Nexus-Mod: welche gemeint ist, weiss man nicht -> kein Vorschlag
    assert worker._requires(dict(ids, **{"Basis Mod Alt": 99})) == {"Kirschbaum Allee": ["Hart Mod"]}
    # anderes Spiel: die Nummern gehören nicht zu diesen Mods
    data.nexus_domain = "skyrimspecialedition"
    assert worker._requires(ids) == {}
    data.nexus_domain = "cyberpunk2077"
    req.write_text("kaputt")
    assert worker._requires(ids) == {}
    req.write_text("[1, 2]")
    assert worker._requires(ids) == {}


# ── Fenster: Knöpfe mit Rückfrage ────────────────────────────────────

@pytest.fixture()
def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _window(actions):
    from tests.test_crash_help_window import _Provider
    from anvil.dialogs.crash_help_window import CrashHelpWindow
    prov = _Provider()
    prov.switched = []
    prov.switch_mod = lambda name, on: prov.switched.append((name, on)) or ""
    prov.result.health = [Finding("high", Text.of("crash.health.crack.title", mod="A",
                                                  what=Text.of("crash.kb.sector_mismatch.title")),
                                  Text.of("crash.health.acr.body"), mod="A", actions=actions)]
    win = CrashHelpWindow(prov)
    win.refresh()
    return prov, win


def test_buttons_only_for_mods_in_the_list(_app, monkeypatch):
    from anvil.core.translator import tr
    from tests import test_crash_help_window as tw
    from tests.test_crash_help_window import _buttons
    monkeypatch.setattr(tw, "ROWS", [dict(r, enabled=r["name"] != "B") for r in tw.ROWS])
    _prov, win = _window(["off:A", "off:Nicht da", "on:B", "on:C", "off:B", "nexus:4711"])
    texts = _buttons(win.pages["health"])
    assert tr("crash.target.off", mod="A") in texts
    assert tr("crash.target.off", mod="Nicht da") not in texts
    assert tr("crash.target.on", mod="B") in texts
    # steht schon so
    assert tr("crash.target.on", mod="C") not in texts and tr("crash.target.off", mod="B") not in texts
    assert tr("crash.target.nexus") in texts
    win.close()


def test_switch_asks_first(_app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    prov, win = _window(["off:A"])
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    win.go("off:A")
    assert prov.switched == []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    win.go("off:A")
    win.go("on:B")
    assert prov.switched == [("A", False), ("B", True)]
    win.close()


def test_switch_error_is_shown(_app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    prov, win = _window(["off:A"])
    prov.switch_mod = lambda name, on: "Das Spiel läuft noch."
    shown = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: shown.append(a[2]))
    win.go("off:A")
    assert shown == ["Das Spiel läuft noch."]
    win.close()


def test_every_crack_rule_has_texts():
    from anvil.core.translator import tr
    for rule in cracks.LEVELS:
        for part in ("title", "says", "do"):
            key = f"crash.kb.{rule}.{part}"
            assert tr(key) != key


def test_two_conflicts_of_one_mod_stay_apart(tmp_path):
    p = tmp_path / "Laternen Mod" / "r6/scripts/laternen/Laternen.reds"
    p.parent.mkdir(parents=True)
    p.write_text("@replaceMethod(StreetLamp)\nfunc TurnOn() -> Void {}\n"
                 "@replaceMethod(Traffic)\nfunc Stop() -> Void {}\n")
    _reds(tmp_path, "Bus Mod", "r6/scripts/busmod/Bus.reds", "StreetLamp", "TurnOn")
    _reds(tmp_path, "Basis Mod", "r6/scripts/basis/Basis.reds", "Traffic", "Stop")
    at = "At C:\\Games\\r6\\scripts\\laternen\\Laternen.reds:{n}:1: @replaceMethod({c}) ^^^ this method " \
         "replacement overwrites a previous annotation targeting the same method"
    sess = [_clean(0), _session("20261211-100000", "2026-12-11 10:00:00", 60, CLEAN,
                                [_line(ts("2026-12-11 10:01:00"), at.format(n=1, c="StreetLamp"), src=RS),
                                 _line(ts("2026-12-11 10:01:00"), at.format(n=3, c="Traffic"), src=RS)])]
    res = _analyzer(sess, enabled=("Laternen Mod", "Bus Mod", "Basis Mod"), mods_dir=tmp_path).run()
    others = sorted(dict(f.title.params)["other"] for f in res.health
                    if f.title.key == "crash.health.crack_conflict.title")
    assert others == ["Basis Mod", "Bus Mod"]


def test_required_mod_that_is_on_is_not_offered():
    res = _analyzer(_world_crash(), enabled=("Kirschbaum Allee", "Basis Mod"),
                    requires={"Kirschbaum Allee": ["Basis Mod"]}).run()
    f = next(f for f in res.health if f.title.key == "crash.health.crack.title")
    assert not any(a.startswith("on:") for a in f.actions)


def test_old_weak_crack_of_a_known_mod_gets_no_flag():
    gone = "kirschbaum_more.xl: base\\kirsche.mesh doesn't exist"
    sess = [_clean(i, [_line(ts(f"2026-12-1{i} 10:05:00"), gone)]) for i in range(2)]
    res = _analyzer(sess).run()
    assert res.cracks and res.cracks[0].mod == "Kirschbaum Allee" and not res.cracks[0].new
    assert "Kirschbaum Allee" not in res.mod_flags


def test_switch_refused_for_mod_shared_from_default(tmp_path, monkeypatch):
    win = _win(tmp_path, _rows())
    win._shared_forced = {"Kirschbaum Allee"}
    calls = []
    monkeypatch.setattr(type(win), "_crash_help_backup", lambda self: calls.append("backup") or "")
    monkeypatch.setattr(type(win), "_crash_help_game_up", lambda self: False)
    assert win._crash_help_switch("Kirschbaum Allee", False)
    assert calls == [] and win.state()["Kirschbaum Allee"] is True


def test_no_switch_button_for_shared_mod(_app, monkeypatch):
    from anvil.core.translator import tr
    from tests import test_crash_help_window as tw
    from tests.test_crash_help_window import _buttons
    rows = [dict(r, shared=r["name"] == "A") for r in tw.ROWS]
    monkeypatch.setattr(tw, "ROWS", rows)
    _prov, win = _window(["off:A", "off:B"])
    texts = _buttons(win.pages["health"])
    assert tr("crash.target.off", mod="A") not in texts
    assert tr("crash.target.off", mod="B") in texts
    win.close()


def test_crack_mod_leads_the_suspects_when_the_verdict_names_it():
    sess = _world_crash(10)
    c = sess[-1]
    c.lines.append(_line(c.end - 30, "Laternen.reds: kaputt beim Laden", src="r6/logs/mods/laternen.log",
                         level="error"))
    files = dict(FILES, **{"Laternen Mod": ["r6/scripts/laternen/Laternen.reds", "r6/logs/mods/laternen.log"]})
    mods = [analysis.ModInfo(n, True, "1", 0, False) for n in files]
    an = analysis.Analyzer(sess, ModLocator(files, {}), mods, now=ts("2026-12-12 12:00:00"), arrival_files=files)
    d = an.run().diagnoses[c.stamp]
    assert d.verdict.key == "crash.verdict.crack"
    assert d.suspects[0] == "Kirschbaum Allee" and "Laternen Mod" in d.suspects


def test_too_many_old_strong_cracks_go_to_background_noise():
    def world(n):
        return f"[WorldStreaming] ! alt_{n}.xl: The target node #1 has type x, but the mod expects y"
    names = "abcdefghij"
    sess = [_clean(i, [_line(ts(f"2026-12-1{i} 10:05:00"), world(n)) for n in names]) for i in range(2)]
    res = _analyzer(sess).run()
    keys = [f.title.key for f in res.health]
    assert keys.count("crash.health.crack_unknown.title") == analysis.CRACKS_SHOWN
    noise = next(f for f in res.health if f.title.key == "crash.health.crack_old.title")
    assert dict(noise.title.params)["count"] == len(names) - analysis.CRACKS_SHOWN
