"""Absturz-Hilfe: Logs lesen, sichern, auswerten, halbieren."""

from __future__ import annotations

import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

from anvil.core.crash import analysis, archive, bisect, logs, minidump, reports, sessions, vram
from anvil.core.crash.locate import ModLocator
from anvil.core.crash.model import CLEAN, CRASH, KIND_ENGINE, KIND_GPU, KIND_MOD, AcrReport, LogLine, Session, Vram


def ts(text: str) -> float:
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").timestamp()


# ── Logs ─────────────────────────────────────────────────────────────

def test_line_time_formats():
    assert logs.line_time("[2026-12-11 13:02:57.143] [info] x") == ts("2026-12-11 13:02:57")
    assert logs.line_time("[2026-12-03 10:53:53 UTC+01:00] boom") == ts("2026-12-03 10:53:53")
    assert logs.line_time("[WARN - Fri, 11 Dec 2026 13:03:04 +0100] y") == ts("2026-12-11 13:03:04")
    assert logs.line_time("[12:58:59.188] nur Uhrzeit") is None


def test_date_lines_walks_back_over_midnight():
    text = "[23:59:50] a\n[00:00:10] b\n[00:05:00] c\n"
    anchor = ts("2026-12-11 00:05:00")
    dated = logs.date_lines(text, anchor)
    got = [datetime.fromtimestamp(t).strftime("%d %H:%M:%S") for t, _ in dated]
    assert got == ["10 23:59:50", "11 00:00:10", "11 00:05:00"]


def test_lines_in_window_keeps_continuations_with_their_line():
    text = ("[2026-12-11 10:00:00.000] [error] vorher\n"
            "[2026-12-11 10:05:00.000] [error] drin\n"
            "    stack frame\n"
            "[2026-12-11 10:20:00.000] [error] danach\n")
    out = logs.lines_in_window(text, ts("2026-12-11 10:01:00"), ts("2026-12-11 10:10:00"))
    assert [raw for _t, raw in out] == ["[2026-12-11 10:05:00.000] [error] drin", "    stack frame"]


def test_problem_lines_key_ignores_numbers():
    rel = "red4ext/plugins/ArchiveXL/ArchiveXL.log"
    a = logs.problem_lines(rel, [(1.0, "[2026-12-11 10:00:00.000] [error] Patch 0x12AB failed")])
    b = logs.problem_lines(rel, [(2.0, "[2026-12-11 11:00:00.000] [error] Patch 0xFFFF failed")])
    assert a and b and a[0].key == b[0].key
    assert logs.problem_lines(rel, [(1.0, "[2026-12-11 10:00:00.000] [info] alles gut")]) == []


def test_ended_clean_and_stamp():
    assert logs.ended_clean("...\n[x] [info] RED4ext has been shut down\n")
    assert not logs.ended_clean("[x] [info] Loading plugins\n")
    assert logs.stamp_text(ts("2026-12-11 12:03:04")) == "20261211-120304"


# ── Berichte ─────────────────────────────────────────────────────────

ACR_TEXT = """# ADVANCED CRASH REPORTER - CRASH REPORT
Generated : 2026-12-11 13:05:00
Summary   : Access violation
Verdict   : Likely culprit: SomeMod
Technical : read at 0x8

Exception code : 0xC0000005 (ACCESS_VIOLATION)
Faulting code  : 0x7FF6 SomeMod.dll +0x1A2B (Foo::Bar) [MOD]

# MOD INVOLVEMENT
Mod code RUNNING on this thread:
  SomeMod.dll    +0x1A2B
  OtherMod.dll   +0x10
Mod modules on the stack:
  Ignored.dll

# MOD LOG ERRORS JUST BEFORE THE CRASH
[SomeMod] failed to find record
"""


def test_parse_acr_reads_fault_and_running_mods():
    rep = reports.parse_acr(ACR_TEXT, "x.txt", 0.0)
    assert rep is not None and not rep.snapshot
    assert rep.time == ts("2026-12-11 13:05:00")
    assert (rep.fault_module, rep.fault_offset, rep.fault_symbol) == ("SomeMod.dll", 0x1A2B, "Foo::Bar")
    assert rep.running_mods == ["SomeMod.dll", "OtherMod.dll"]
    assert rep.log_errors == ["[SomeMod] failed to find record"]
    snap = reports.parse_acr(ACR_TEXT.replace("- CRASH REPORT\n", "- SNAPSHOT\n"))
    assert snap.snapshot
    assert reports.parse_acr("irgendwas") is None


def _engine_report(queue: Path, when: str, gpu: str = "Radeon", used=1000, total=24000,
                   ready: bool = True, game_log: str = "Cyberpunk2077.exe-2026-12-11-12-00-00-1.txt") -> Path:
    folder = queue / f"Cyberpunk2077-{when}-1234-5678"
    (folder / "attch").mkdir(parents=True)
    if ready:
        (folder / ".ready").write_text("")
    (folder / "stacktrace.txt").write_text(
        "Error reason: Unhandled exception\nExpression: EXCEPTION_ACCESS_VIOLATION\nMessage: read 0x8\n")
    (folder / "report.txt").write_text("LoadedModule[0]=C:\\Game\\Cyberpunk2077.exe\n")
    (folder / "attch" / "metadata.9.json").write_text(json.dumps(
        {"Data": {"metadata": {"trackedQuestEntry": "q112/industrie", "playerPosition": {"X": 1, "Y": 2, "Z": 3}}}}))
    (folder / "attch" / game_log).write_text(
        f'"Gpu/Device/Name@1":"{gpu}"\n"Gpu/Device/TotalMemoryMB@1":"{total}"\n'
        f'"Gpu/Device/UsedMemoryMB@1":"{used}"\n')
    return folder


def test_read_engine_report(tmp_path):
    folder = _engine_report(tmp_path, "20261211-121500")
    rep = reports.read_engine_report(folder)
    assert rep.expression == "EXCEPTION_ACCESS_VIOLATION"
    assert rep.quest == "q112/industrie" and rep.position == "1, 2, 3"
    assert (rep.gpu_name, rep.vram_used_mb, rep.vram_total_mb) == ("Radeon", 1000, 24000)
    assert reports.read_engine_report(tmp_path / "kein-bericht") is None


def _dump() -> bytes:
    """Kleinster Minidump: zwei Module, Ausnahme in Codeware, Stapel zeigt in beide."""
    import struct
    buf = bytearray(4096)
    struct.pack_into("<4sIII", buf, 0, b"MDMP", 0xA793, 3, 32)
    mod_rva, exc_rva, ctx_rva, mem_rva, stack_rva, names = 100, 400, 600, 1000, 1100, 1400
    struct.pack_into("<III", buf, 32, 4, 0, mod_rva)
    struct.pack_into("<III", buf, 44, 6, 0, exc_rva)
    struct.pack_into("<III", buf, 56, 5, 0, mem_rva)
    mods = [(0x140000000, 0x1000000, "C:\\Game\\Cyberpunk2077.exe"), (0x7FF800000000, 0x100000, "Codeware.dll")]
    struct.pack_into("<I", buf, mod_rva, len(mods))
    off = names
    for i, (base, size, name) in enumerate(mods):
        o = mod_rva + 4 + i * 108
        struct.pack_into("<QI", buf, o, base, size)
        struct.pack_into("<I", buf, o + 20, off)
        raw = name.encode("utf-16-le")
        struct.pack_into("<I", buf, off, len(raw))
        buf[off + 4:off + 4 + len(raw)] = raw
        off += 4 + len(raw) + 4
    struct.pack_into("<IIQQ", buf, exc_rva + 8, 0xC0000005, 0, 0, 0x7FF800000000 + 0x7BDFA)
    struct.pack_into("<II", buf, exc_rva + 8 + 152, 0x4D0, ctx_rva)
    rsp = 0x5000
    struct.pack_into("<Q", buf, ctx_rva + 0x98, rsp)
    struct.pack_into("<I", buf, mem_rva, 1)
    struct.pack_into("<QII", buf, mem_rva + 4, rsp, 64, stack_rva)
    struct.pack_into("<QQQ", buf, stack_rva, 0x7FF800000000 + 0x10, 0x1234, 0x140000000 + 0x500)
    return bytes(buf)


def test_minidump_reads_fault_and_stack():
    info = minidump.parse(_dump())
    assert info is not None and info.code == 0xC0000005
    assert (info.fault_module, info.fault_offset) == ("Codeware.dll", 0x7BDFA)
    assert info.stack_modules == ["Codeware.dll", "Cyberpunk2077.exe"]


def test_locator_finds_file_names_inside_sentences():
    loc = ModLocator({"Cool": ["archive/pc/mod/coolmod.archive"], "Mein": ["archive/pc/mod/My Mod.archive"]}, {})
    assert loc.for_text("[error] Failed to load coolmod.archive") == "Cool"
    assert loc.for_text("'coolmod.archive' doesn't exist") == "Cool"
    assert loc.for_text("Can't merge #### My Mod.archive") == "Mein"
    assert loc.for_text("nothing.archive here") == ""


def test_minidump_garbage_is_ignored(tmp_path):
    assert minidump.parse(b"") is None
    assert minidump.parse(b"MDMP" + b"\xff" * 40) is None
    bad = tmp_path / "x.dmp"
    bad.write_bytes(os.urandom(256))
    assert minidump.parse_file(bad) is None
    assert minidump.parse_file(tmp_path / "fehlt.dmp") is None


# ── Sichern ──────────────────────────────────────────────────────────

def _r4log(root: Path, start: str, lines: list[str], clean: bool) -> Path:
    d = root / "red4ext" / "logs"
    d.mkdir(parents=True, exist_ok=True)
    stamp = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
    path = d / f"red4ext-{stamp:%Y-%m-%d-%H-%M-%S}.log"
    body = [f"[{start}.000] [RED4ext] [info] RED4ext is starting"] + lines
    if clean:
        body.append(f"[{start}.999] [RED4ext] [info] RED4ext has been shut down")
    path.write_text("\n".join(body) + "\n")
    last = logs.line_time(body[-1]) or stamp.timestamp()
    os.utime(path, (last, last))
    return path


def _game(tmp_path: Path, ready: bool = True) -> tuple[Path, Path, Path]:
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    _r4log(root, "2026-12-11 10:00:00", ["[2026-12-11 10:20:00.000] [RED4ext] [info] alive"], clean=True)
    _r4log(root, "2026-12-11 11:00:00", ["[2026-12-11 11:09:00.000] [RED4ext] [info] alive"], clean=False)
    mods = root / "r6" / "logs" / "mods"
    mods.mkdir(parents=True)
    (mods / "coolmod.log").write_text(
        "[2026-12-11 10:10:00.000] [error] immer derselbe Fehler\n"
        "[2026-12-11 11:08:00.000] [error] immer derselbe Fehler\n"
        "[2026-12-11 11:09:30.000] [error] nur beim Absturz\n")
    _engine_report(queue, "20261211-111000", ready=ready)
    return root, base, queue


def test_sync_archives_finished_sessions(tmp_path):
    root, base, queue = _game(tmp_path)
    new = archive.sync(base, [root], queue, running=False, now=ts("2026-12-11 12:00:00"))
    assert len(new) == 2
    loaded = sessions.load_all(base)
    assert [s.ended for s in loaded] == [CLEAN, CRASH]
    crash = loaded[1]
    assert crash.report is not None and crash.report.quest == "q112/industrie"
    texts = [ln.text for ln in crash.lines]
    assert any("nur beim Absturz" in t for t in texts)
    assert not any(ln.ts < crash.start - 5 for ln in crash.lines)
    # nichts doppelt beim zweiten Lauf
    assert archive.sync(base, [root], queue, running=False, now=ts("2026-12-11 12:00:00")) == []


def test_late_report_is_attached_later(tmp_path):
    root, base, queue = _game(tmp_path, ready=False)
    now = ts("2026-12-11 12:00:00")
    archive.sync(base, [root], queue, running=False, now=now)
    crash = sessions.load_all(base)[1]
    assert crash.report is None          # Bericht war noch nicht fertig
    (queue / "Cyberpunk2077-20261211-111000-1234-5678" / ".ready").write_text("")
    assert archive.sync(base, [root], queue, running=False, now=now + 10) == []
    crash = sessions.load_all(base)[1]
    assert crash.report is not None and crash.report.quest == "q112/industrie"


def test_sync_stops_when_asked(tmp_path):
    root, base, queue = _game(tmp_path)
    assert archive.sync(base, [root], queue, running=False, now=time.time(), stop=lambda: True) == []


def test_sync_leaves_a_log_that_is_still_written(tmp_path):
    root, base, queue = _game(tmp_path)
    shutil.rmtree(queue)
    queue.mkdir()
    # Spiel ueber Steam gestartet: Anvil weiss nichts davon, das Log waechst noch
    new = archive.sync(base, [root], queue, running=False, now=ts("2026-12-11 11:09:30"))
    assert [sessions.load_all(base)[0].ended] == [CLEAN] and len(new) == 1


def test_pruned_reports_do_not_come_back(tmp_path):
    root, base, queue = _game(tmp_path)
    for i in range(4):
        _engine_report(queue, f"2026120{i + 1}-150000")
    now = ts("2026-12-11 12:00:00")
    archive.sync(base, [root], queue, running=False, now=now)
    archive.prune(base, keep_crashes=1, keep_clean=1)
    assert archive.sync(base, [root], queue, running=False, now=now) == []


def test_sync_skips_running_session(tmp_path):
    root, base, queue = _game(tmp_path)
    new = archive.sync(base, [root], queue, running=True, now=ts("2026-12-11 11:05:00"))
    assert len(new) == 1   # nur die fertige Sitzung um 10:00


def test_sync_report_without_logs(tmp_path):
    root, base, queue = _game(tmp_path)
    _engine_report(queue, "20261209-150000")   # Logs dazu laengst rotiert
    archive.sync(base, [root], queue, running=False, now=ts("2026-12-11 12:00:00"))
    only = [s for s in sessions.load_all(base) if s.report_only]
    assert len(only) == 1 and only[0].crashed


def test_prune_keeps_limits(tmp_path):
    base = tmp_path / archive.FOLDER
    sdir = archive.sessions_dir(base)
    for i in range(8):
        d = sdir / f"20261201-1000{i:02d}"
        d.mkdir(parents=True)
        (d / "session.json").write_text(json.dumps(
            {"start": 1000 + i, "ended": "clean" if i % 2 else "crash"}))
    archive.prune(base, keep_crashes=2, keep_clean=1)
    left = sorted(p.name for p in sdir.iterdir())
    assert left == ["20261201-100004", "20261201-100006", "20261201-100007"]


def test_settings_roundtrip(tmp_path):
    base = tmp_path / archive.FOLDER
    assert archive.load_settings(base) == {"auto_archive": True, "vram": True}
    archive.save_settings(base, {"auto_archive": False, "vram": True})
    assert archive.load_settings(base)["auto_archive"] is False


# ── Auswerten ────────────────────────────────────────────────────────

def _line(t: float, text: str, src="r6/logs/mods/coolmod.log", level="error") -> LogLine:
    return LogLine(t, src, level, text, f"x|{logs.normalize(text)}")


def _sessions() -> list[Session]:
    out = []
    for i in range(2):
        s = Session(f"2026121{i}-100000", ts(f"2026-12-1{i} 10:00:00"), ts(f"2026-12-1{i} 11:00:00"), CLEAN)
        s.lines = [_line(s.start + 60, "immer derselbe Fehler")]
        out.append(s)
    crash = Session("20261212-100000", ts("2026-12-12 10:00:00"), ts("2026-12-12 10:30:00"), CRASH)
    crash.lines = [_line(crash.end - 60, "immer derselbe Fehler"), _line(crash.end - 5, "nur beim Absturz")]
    out.append(crash)
    return out


def _analyzer(sess, **kw) -> analysis.Analyzer:
    loc = ModLocator({"Cool Mod": ["r6/scripts/coolmod/coolmod.reds"], "Plugin Mod": ["red4ext/plugins/pm/pm.dll"]},
                     {})
    mods = [analysis.ModInfo("Cool Mod", True, "1.0", 0, False), analysis.ModInfo("Plugin Mod", True, "2", 0, False)]
    return analysis.Analyzer(sess, loc, mods, now=ts("2026-12-12 12:00:00"), **kw)


def test_noise_from_clean_sessions_is_ruled_out():
    res = _analyzer(_sessions()).run()
    d = res.diagnoses["20261212-100000"]
    assert d.suspects == ["Cool Mod"]
    noisy = [e for e in d.evidence if e.noise]
    real = [e for e in d.evidence if not e.noise]
    assert any("immer derselbe" in e.text for e in noisy)
    assert any("nur beim Absturz" in e.text for e in real)


def test_without_baseline_nothing_is_noise():
    sess = _sessions()[1:]   # nur eine saubere Sitzung
    a = _analyzer(sess)
    assert not a.baseline
    assert not any(e.noise for e in a.run().diagnoses["20261212-100000"].evidence)


def test_fault_module_names_the_mod():
    sess = _sessions()
    rep = reports.EngineReport(folder="f", time=sess[-1].end)
    rep.fault_module, rep.fault_offset = "pm.dll", 0x10
    sess[-1].report = rep
    d = _analyzer(sess).diagnose(sess[-1])
    assert d.kind == KIND_MOD and d.confidence == 3 and d.suspects[0] == "Plugin Mod"
    assert d.verdict.key == "crash.verdict.mod_module"


def test_game_module_without_mod_is_engine():
    sess = _sessions()
    sess[-1].lines = []
    rep = reports.EngineReport(folder="f", time=sess[-1].end)
    rep.fault_module = "Cyberpunk2077.exe"
    sess[-1].report = rep
    d = _analyzer(sess).diagnose(sess[-1])
    assert d.kind == KIND_ENGINE and d.suspects == []


def test_known_framework_module_without_files():
    sess = _sessions()
    sess[-1].lines = []
    rep = reports.EngineReport(folder="f", time=sess[-1].end)
    rep.fault_module = "Codeware.dll"
    sess[-1].report = rep
    d = _analyzer(sess).diagnose(sess[-1])
    assert d.kind == KIND_MOD and d.suspects == ["Codeware"]


def test_gpu_crash_and_full_vram():
    sess = _sessions()
    rep = reports.EngineReport(folder="f", time=sess[-1].end)
    rep.expression = "DXGI_ERROR_DEVICE_REMOVED"
    sess[-1].report = rep
    if rep.is_gpu:
        assert _analyzer(sess).diagnose(sess[-1]).kind == KIND_GPU
    sess[-1].report = None
    sess[-1].lines = []
    sess[-1].vram = Vram(24400, 20000, 24560, 30)
    assert _analyzer(sess).diagnose(sess[-1]).kind == "vram"


def test_same_crash_is_grouped_in_health():
    sess = _sessions()
    for i, day in enumerate(("13", "14")):
        s = Session(f"202612{day}-100000", ts(f"2026-12-{day} 10:00:00"), ts(f"2026-12-{day} 10:20:00"), CRASH)
        r = reports.EngineReport(folder=f"f{i}", time=s.end)
        r.fault_module, r.fault_offset = "pm.dll", 0xBCB72
        s.report = r
        sess.append(s)
    res = _analyzer(sess, acr_installed=True).run()
    keys = [f.title.key for f in res.health]
    assert "crash.health.same_crash.title" in keys
    assert res.mod_flags.get("Plugin Mod") and analysis.FLAG_SUSPECT in res.mod_flags["Plugin Mod"]


def test_new_mods_since_last_clean():
    sess = _sessions()
    loc = ModLocator({}, {})
    mods = [analysis.ModInfo("Alt", True, "1", ts("2026-12-01 10:00:00"), False),
            analysis.ModInfo("Neu", True, "1", ts("2026-12-11 20:00:00"), False)]
    res = analysis.Analyzer(sess, loc, mods, now=ts("2026-12-12 12:00:00")).run()
    d = res.diagnoses["20261212-100000"]
    assert [n for n, _t in d.new_mods] == ["Neu"]
    assert analysis.FLAG_NEW in res.mod_flags["Neu"] and "Alt" not in res.mod_flags


def test_typical_crash_minutes():
    assert analysis.typical_crash_minutes(_sessions()) == 30


# ── Halbieren ────────────────────────────────────────────────────────

MODS = [(f"m{i}", True) for i in range(8)] + [("aus", False)]


def test_bisect_finds_the_culprit():
    culprit = "m5"
    st = bisect.start("P", MODS, ["m0"], set(), now=1.0)
    assert "m0" not in st.suspects and "aus" not in st.suspects
    while not st.finished:
        rnd = bisect.next_round(st)
        want = bisect.target_enabled(st)
        assert want["m0"] and not want["aus"]
        bisect.record(st, crashed=want[culprit], now=2.0)
        assert rnd.result
    assert st.culprit == culprit
    assert len(st.rounds) <= 3


def test_bisect_undo_restores_suspects():
    st = bisect.start("P", MODS, [], set(), now=1.0)
    bisect.next_round(st)
    before = list(st.suspects)
    bisect.record(st, crashed=True, now=2.0)
    bisect.next_round(st)
    bisect.undo_last(st)
    assert st.suspects == before
    assert st.current is not None and st.current.number == 1


def test_bisect_mismatches_and_save(tmp_path):
    st = bisect.start("P", MODS, [], set(), now=1.0)
    bisect.next_round(st)
    actual = {n: True for n, _ in MODS}
    wrong = bisect.mismatches(st, actual)
    assert set(wrong) == set(st.current.off) | {"aus"}
    bisect.save(tmp_path, st)
    again = bisect.load(tmp_path)
    assert again.suspects == st.suspects and again.current.off == st.current.off
    bisect.save(tmp_path, None)
    assert bisect.load(tmp_path) is None


# ── Grafikspeicher ───────────────────────────────────────────────────

def test_vram_summary():
    samples = [(0, 1000, 24000), (5, 23000, 24000), (10, 23500, 24000), (15, 2000, 24000)]
    out = vram.summarize(samples, interval=5)
    assert out["peak_mb"] == 23500 and out["total_mb"] == 24000
    assert out["above90_s"] == 10
    assert vram.summarize([], 5) == {}


def test_vram_reader_amd_sysfs(tmp_path):
    for card, total in (("card0", 512), ("card1", 24560)):
        dev = tmp_path / card / "device"
        dev.mkdir(parents=True)
        (dev / "mem_info_vram_total").write_text(str(total * 1024 * 1024))
        (dev / "mem_info_vram_used").write_text(str(1000 * 1024 * 1024))
    r = vram.VramReader(tmp_path)
    assert r.available and r.read() == (1000, 24560)


def test_fault_mod_comes_first_even_if_acr_lists_others():
    sess = _sessions()
    acr = AcrReport(path="a", time=sess[-1].end, fault_module="pm.dll", running_mods=["coolmod.reds", "pm.dll"])
    sess[-1].acr = acr
    d = _analyzer(sess).diagnose(sess[-1])
    assert d.suspects[0] == "Plugin Mod"
    assert d.verdict.key == "crash.verdict.mod_module" and d.verdict.kwargs()["mod"] == "Plugin Mod"


def test_enabled_mod_owns_a_shared_file():
    loc = ModLocator({"Foo neu": ["red4ext/plugins/foo/Foo.dll"], "Foo alt": ["red4ext/plugins/foo/Foo.dll"]}, {})
    assert loc.for_module("Foo.dll") == "Foo neu"   # Reihenfolge wie vom Hauptfenster: eingeschaltete zuerst


def test_game_end_known_archives_a_fresh_log(tmp_path):
    import os
    root, base, queue = _game(tmp_path)
    now = ts("2026-12-11 11:12:00")
    for log in (root / "red4ext" / "logs").glob("*.log"):
        if "shut down" not in log.read_text():
            os.utime(log, (now - 10, now - 10))   # gerade erst geschrieben
    assert len(archive.sync(base, [root], queue, running=False, now=now)) == 1   # nur die alte saubere
    new = archive.sync(base, [root], queue, running=False, now=now, game_ended=True)
    assert len(new) == 1 and sessions.load_all(base)[-1].crashed


def test_report_queue_for_any_prefix_user(tmp_path):
    q = tmp_path / "drive_c" / "users" / "marc" / reports.REPORT_QUEUE
    q.mkdir(parents=True)
    assert reports.report_queue(tmp_path) == q
    s = tmp_path / "drive_c" / "users" / "steamuser" / reports.REPORT_QUEUE
    s.mkdir(parents=True)
    assert reports.report_queue(tmp_path) == s


def test_acr_hang_gets_its_own_verdict():
    sess = _sessions()
    sess[-1].acr = AcrReport(path="a-hang-01.txt", time=sess[-1].end, title="THREAD 364 STALLED (25.110s)")
    d = _analyzer(sess).diagnose(sess[-1])
    assert d.verdict.key == "crash.verdict.hang" and d.verdict.kwargs()["seconds"] == 25


def test_removed_mod_does_not_come_back_with_undo():
    st = bisect.start("P", [(n, True) for n in "abcdef"], [], set())
    bisect.next_round(st)
    bisect.record(st, crashed=False)
    bisect.next_round(st)
    bisect.remove_mod(st, "a")
    bisect.undo_last(st)
    assert "a" not in st.suspects


def test_acr_session_start_from_uptime(tmp_path):
    p = tmp_path / "r.txt"
    p.write_text("# ADVANCED CRASH REPORTER - CRASH REPORT\nGenerated     : 2026-12-11 14:02:44.656\n"
                 "Process uptime : 1h 29m 5.5s\n")
    assert abs(reports.acr_session_start(p) - (ts("2026-12-11 14:02:44") - 5345.5)) < 1
    p.write_text("# ADVANCED CRASH REPORTER - CRASH REPORT\nGenerated : 2026-12-11 14:02:44\n")
    assert reports.acr_session_start(p) is None


def _fake_whiteouts(monkeypatch):
    """Loesch-Marken (Zeichengeraet 0,0) kann nur root anlegen -- im Test stehen FIFOs dafuer."""
    import stat as _stat

    def fake(p):
        try:
            st = os.lstat(p)
        except OSError:
            return None
        return st.st_mtime if _stat.S_ISFIFO(st.st_mode) else None
    monkeypatch.setattr(logs, "whiteout_time", fake)


def test_overlay_deleted_logs_and_reports_are_ignored(tmp_path, monkeypatch):
    _fake_whiteouts(monkeypatch)
    game, upper = tmp_path / "game", tmp_path / "overwrite"
    old = _r4log(game, "2026-08-13 20:20:00", [], clean=True)
    acr_rel = Path(reports.ACR_REPORTS) / "20260813-203000-crash-tid1-01.txt"
    (game / acr_rel).parent.mkdir(parents=True)
    (game / acr_rel).write_text(ACR_TEXT)
    os.utime(game / acr_rel, (old.stat().st_mtime, old.stat().st_mtime))
    for rel in (old.relative_to(game), acr_rel):
        (upper / rel).parent.mkdir(parents=True, exist_ok=True)
        os.mkfifo(upper / rel)     # das Spiel hat sie ueber die Schreibschicht geloescht
    assert logs.find_logs([game, upper]) == {}
    assert reports.list_acr_reports([game, upper]) == []
    # spaeter neu angelegt (ohne Schreibschicht): zaehlt wieder
    os.utime(old, (time.time() + 60, time.time() + 60))
    assert list(logs.find_logs([game, upper])) == [old.relative_to(game).as_posix()]


def test_missing_logs_do_not_hand_crashes_to_an_old_session(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    _r4log(root, "2026-08-13 20:20:00", ["[2026-08-13 20:40:00.000] [RED4ext] [info] alive"], clean=True)
    _r4log(root, "2026-12-11 14:09:00", ["[2026-12-11 14:30:00.000] [RED4ext] [info] alive"], clean=True)
    # dazwischen ein Absturz am 06.12., dessen RED4ext-Log schon geloescht ist
    _engine_report(queue, "20261206-120000", game_log="Cyberpunk2077.exe-20261206-113000-356-360.txt")
    acr = root / reports.ACR_REPORTS / "20261206-120000-crash-tid496-01.txt"
    acr.parent.mkdir(parents=True)
    acr.write_text(ACR_TEXT.replace("Generated : 2026-12-11 13:05:00",
                                    "Generated : 2026-12-06 12:00:00\nProcess uptime : 30m 0.0s"))
    os.utime(acr, (ts("2026-12-06 12:00:00"),) * 2)
    archive.sync(base, [root], queue, running=False, now=ts("2026-12-11 15:00:00"))
    by_stamp = {s.stamp: s for s in sessions.load_all(base)}
    old = by_stamp["20260813-202000"]
    assert old.ended == CLEAN and old.report is None and old.acr is None
    assert old.end < ts("2026-08-14 00:00:00")
    gap = by_stamp["20261206-113000"]
    assert gap.ended == CRASH and gap.report is not None and gap.acr is not None   # gleicher Prozess


def test_acr_hang_without_any_log_gets_its_own_session(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    _r4log(root, "2026-12-11 14:09:00", [], clean=True)
    acr = root / reports.ACR_REPORTS / "20261211-132608-hang-tid364-01.txt"
    acr.parent.mkdir(parents=True)
    acr.write_text("# ADVANCED CRASH REPORTER - THREAD 364 STALLED (25.110s)\n"
                   "Generated     : 2026-12-11 13:26:08.139\nProcess uptime : 23m 15.031s\n")
    os.utime(acr, (ts("2026-12-11 13:26:08"),) * 2)
    archive.sync(base, [root], None, running=False, now=ts("2026-12-11 15:00:00"))
    hang = {s.stamp: s for s in sessions.load_all(base)}["20261211-130252"]
    assert hang.report_only and hang.acr is not None and hang.acr.hang_seconds == 25.11
    assert archive.sync(base, [root], None, running=False, now=ts("2026-12-11 15:10:00")) == []


def _acr_file(root: Path, name: str, generated: str, uptime: str) -> Path:
    p = root / reports.ACR_REPORTS / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"# ADVANCED CRASH REPORTER - CRASH REPORT\nGenerated     : {generated}\n"
                 f"Process uptime : {uptime}\n")
    os.utime(p, (ts(generated),) * 2)
    return p


def test_pruned_session_with_acr_does_not_come_back(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    log = _r4log(root, "2026-12-11 14:09:00", ["[2026-12-11 14:30:00.000] [RED4ext] [info] alive"], clean=False)
    _acr_file(root, "20261211-143000-crash-tid1-01.txt", "2026-12-11 14:30:00", "21m 0.0s")
    assert archive.sync(base, [root], None, running=False, now=ts("2026-12-11 15:00:00")) == ["20261211-140900"]
    # ausgeduennt, danach rotiert RED4ext das Log weg
    shutil.rmtree(archive.sessions_dir(base) / "20261211-140900")
    log.unlink()
    assert archive.sync(base, [root], None, running=False, now=ts("2026-12-11 16:00:00")) == []


def test_late_game_report_joins_the_acr_session_of_its_process(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    _r4log(root, "2026-12-11 12:00:00", [], clean=True)
    _acr_file(root, "20261211-140244-crash-tid496-01.txt", "2026-12-11 14:02:44", "29m 3.0s")
    folder = _engine_report(queue, "20261211-140244", ready=False,
                            game_log="Cyberpunk2077.exe-20261211-133341-356-360.txt")
    assert archive.sync(base, [root], queue, running=False, now=ts("2026-12-11 14:03:00")) == ["20261211-120000"]
    now = ts("2026-12-11 14:10:00")
    assert archive.sync(base, [root], queue, running=False, now=now) == ["20261211-133341"]
    (folder / ".ready").write_text("")
    assert archive.sync(base, [root], queue, running=False, now=now + 60) == []
    s = {x.stamp: x for x in sessions.load_all(base)}["20261211-133341"]
    assert s.report is not None and s.acr is not None


def test_crash_without_report_keeps_the_last_log_lines(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    _r4log(root, "2026-12-11 10:00:00", [], clean=False)
    _r4log(root, "2026-12-11 12:00:00", [], clean=True)
    mods = root / "r6" / "logs" / "mods"
    mods.mkdir(parents=True)
    log = mods / "coolmod.log"
    log.write_text("[2026-12-11 10:59:00.000] [error] kurz vor dem Absturz\n")
    os.utime(log, (ts("2026-12-11 10:59:00"),) * 2)
    archive.sync(base, [root], None, running=False, now=ts("2026-12-11 13:00:00"))
    s = {x.stamp: x for x in sessions.load_all(base)}["20261211-100000"]
    assert s.end >= ts("2026-12-11 10:59:00")
    assert any("kurz vor dem Absturz" in ln.text for ln in s.lines)


def test_report_without_process_start_in_a_log_gap_gets_its_own_session(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    _r4log(root, "2026-08-13 20:20:00", ["[2026-08-13 20:40:00.000] [RED4ext] [info] alive"], clean=True)
    _r4log(root, "2026-12-11 14:09:00", [], clean=True)
    _engine_report(queue, "20261206-120000", game_log="ohne-zeit.txt")
    archive.sync(base, [root], queue, running=False, now=ts("2026-12-11 15:00:00"))
    by_stamp = {s.stamp: s for s in sessions.load_all(base)}
    assert by_stamp["20260813-202000"].report is None
    assert by_stamp["20261206-120000"].report_only


def test_quick_restart_keeps_both_crashes_apart(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    # wie am 09.12.: zwei Spiele 94 s nacheinander gestartet, beide abgestuerzt
    _engine_report(queue, "20261209-153453", game_log="Cyberpunk2077.exe-20261209-153346-1-2.txt")
    _engine_report(queue, "20261209-153626", game_log="Cyberpunk2077.exe-20261209-153520-1-2.txt")
    archive.sync(base, [root], queue, running=False, now=ts("2026-12-09 16:00:00"))
    got = {s.stamp: s for s in sessions.load_all(base)}
    assert set(got) == {"20261209-153346", "20261209-153520"}
    # mit beiden RED4ext-Logs: jeder Bericht bei seinem Spiel
    base2 = tmp_path / "inst2" / archive.FOLDER
    _r4log(root, "2026-12-09 15:33:47", [], clean=False)
    _r4log(root, "2026-12-09 15:35:21", [], clean=False)
    archive.sync(base2, [root], queue, running=False, now=ts("2026-12-09 16:00:00"))
    reps = {s.stamp: json.loads((archive.sessions_dir(base2) / s.stamp / "session.json").read_text())["reports"]
            for s in sessions.load_all(base2)}
    assert reps == {"20261209-153347": ["Cyberpunk2077-20261209-153453-1234-5678"],
                    "20261209-153521": ["Cyberpunk2077-20261209-153626-1234-5678"]}


def test_report_without_start_right_after_a_report_only_session_is_kept(tmp_path):
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    _engine_report(queue, "20261209-120000", game_log="Cyberpunk2077.exe-20261209-113000-1-2.txt")
    _engine_report(queue, "20261209-120100", game_log="ohne-zeit.txt")
    archive.sync(base, [tmp_path / "game"], queue, running=False, now=ts("2026-12-09 13:00:00"))
    assert {s.stamp for s in sessions.load_all(base)} == {"20261209-113000", "20261209-120100"}


def test_late_report_without_start_does_not_reach_back_over_a_new_game(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    # Spiel A stuerzt ohne Bericht ab, B startet 1 min spaeter und stuerzt mit Bericht (ohne attch/) ab
    _r4log(root, "2026-12-11 10:00:00", ["[2026-12-11 10:05:00.000] [RED4ext] [info] alive"], clean=False)
    _r4log(root, "2026-12-11 10:06:00", ["[2026-12-11 10:06:30.000] [RED4ext] [info] alive"], clean=False)
    rep = _engine_report(queue, "20261211-100630", game_log="ohne-zeit.txt")
    os.utime(rep, (ts("2026-12-11 10:06:30"),) * 2)
    now = ts("2026-12-11 10:07:00")   # B schreibt noch -> bleibt erst offen
    archive.sync(base, [root], queue, running=False, now=now)
    archive.sync(base, [root], queue, running=False, now=now + 600)
    got = {s.stamp: json.loads((archive.sessions_dir(base) / s.stamp / "session.json").read_text())["reports"]
           for s in sessions.load_all(base)}
    assert got == {"20261211-100000": [], "20261211-100600": [rep.name]}


def test_report_right_after_the_next_start_belongs_to_the_new_game(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    _r4log(root, "2026-12-11 10:00:00", ["[2026-12-11 10:05:30.000] [RED4ext] [info] alive"], clean=False)
    _r4log(root, "2026-12-11 10:06:00", [], clean=False)
    rep = _engine_report(queue, "20261211-100603", game_log="ohne-zeit.txt")   # 3 s nach dem Start
    os.utime(rep, (ts("2026-12-11 10:06:03"),) * 2)
    archive.sync(base, [root], queue, running=False, now=ts("2026-12-11 11:00:00"))
    got = {s.stamp: json.loads((archive.sessions_dir(base) / s.stamp / "session.json").read_text())["reports"]
           for s in sessions.load_all(base)}
    assert got == {"20261211-100000": [], "20261211-100600": [rep.name]}


def test_late_report_of_a_crash_while_quitting_is_kept(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    _r4log(root, "2026-12-11 10:00:00", [], clean=True)   # RED4ext meldet sauberes Ende ...
    rep = _engine_report(queue, "20261211-103000", ready=False,   # ... das Spiel stuerzt beim Beenden ab
                         game_log="Cyberpunk2077.exe-20261211-095959-1-2.txt")
    now = ts("2026-12-11 10:30:30")
    archive.sync(base, [root], queue, running=False, now=now)
    (rep / ".ready").write_text("")
    assert archive.sync(base, [root], queue, running=False, now=now + 10) == []
    meta = json.loads((archive.sessions_dir(base) / "20261211-100000" / "session.json").read_text())
    assert meta["reports"] == [rep.name]


def test_dmp_only_report_and_acr_of_one_crash_make_one_session(tmp_path):
    for order in ("together", "acr_first"):
        root = tmp_path / order / "game"
        base = tmp_path / order / "inst" / archive.FOLDER
        queue = tmp_path / order / "queue"
        queue.mkdir(parents=True)
        _acr_file(root, "20261211-103900-hang-tid1-01.txt", "2026-12-11 10:39:00", "38m 58.0s")
        _acr_file(root, "20261211-104002-crash-tid1-01.txt", "2026-12-11 10:40:02", "40m 0.0s")
        rep = _engine_report(queue, "20261211-104000", game_log="ohne-zeit.txt",
                             ready=(order == "together"))
        now = ts("2026-12-11 11:00:00")
        archive.sync(base, [root], queue, running=False, now=now)
        if order == "acr_first":
            (rep / ".ready").write_text("")
            archive.sync(base, [root], queue, running=False, now=now + 60)
        got = sessions.load_all(base)
        assert len(got) == 1, order
        assert got[0].report is not None and got[0].acr is not None, order
        assert (got[0].stamp, got[0].start) == ("20261211-100002", ts("2026-12-11 10:00:02")), order


def test_late_attach_respects_a_still_open_game_that_started_close_by(tmp_path):
    root = tmp_path / "game"
    base = tmp_path / "inst" / archive.FOLDER
    queue = tmp_path / "queue"
    queue.mkdir(parents=True)
    _r4log(root, "2026-12-11 10:00:00", ["[2026-12-11 10:00:10.000] [RED4ext] [info] alive"], clean=False)
    _r4log(root, "2026-12-11 10:00:25", ["[2026-12-11 10:00:40.000] [RED4ext] [info] alive"], clean=False)
    rep = _engine_report(queue, "20261211-100040", game_log="Cyberpunk2077.exe-20261211-100024-1-2.txt")
    os.utime(rep, (ts("2026-12-11 10:00:40"),) * 2)
    now = ts("2026-12-11 10:01:00")   # B schreibt noch -> erst offen
    archive.sync(base, [root], queue, running=False, now=now)
    archive.sync(base, [root], queue, running=False, now=now + 600)
    got = {s.stamp: json.loads((archive.sessions_dir(base) / s.stamp / "session.json").read_text())["reports"]
           for s in sessions.load_all(base)}
    assert got == {"20261211-100000": [], "20261211-100025": [rep.name]}


def test_stopping_mid_sync_still_remembers_what_was_saved(tmp_path):
    root, base, queue = _game(tmp_path)
    calls = iter([False, True])
    new = archive.sync(base, [root], queue, running=False, now=ts("2026-12-11 12:00:00"),
                       stop=lambda: next(calls, True))
    seen = json.loads((base / "seen.json").read_text())
    assert new and set(new) <= set(seen["sessions"])
