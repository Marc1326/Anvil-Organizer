"""Crash-Helper im Hauptfenster: Halbieren schaltet richtig, Glocke nur bei neuem Absturz."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from anvil._mainwindow.crash_help import _CrashHelpMixin
from anvil._mainwindow.crash_order import _CrashOrderMixin
from anvil._mainwindow.crash_scripts import _CrashScriptsMixin
from anvil.core.crash import archive, bisect
from anvil.core.crash.model import CLEAN, CRASH, Diagnosis, Result, Session, Text


def _row(name, enabled=True, **kw):
    base = dict(folder_name=name, name=name, version="1", enabled=enabled, install_ts=0,
                is_framework=False, is_foreign=False, is_separator=False)
    base.update(kw)
    return SimpleNamespace(**base)


class _Model:
    def __init__(self, rows):
        self._rows = rows


class _View:
    def __init__(self, rows):
        self._model = _Model(rows)
        self.selected = []

    def source_model(self):
        return self._model

    def select_mod_by_folder_name(self, name):
        self.selected.append(name)


class _Win(_CrashScriptsMixin, _CrashOrderMixin, _CrashHelpMixin):
    def __init__(self, tmp: Path, rows):
        self._current_instance_path = tmp / "inst"
        self._current_profile_path = tmp / "inst" / ".profiles" / "Vanilla"
        self._current_profile_path.mkdir(parents=True)
        (self._current_profile_path / "active_mods.json").write_text("[]")
        self._current_plugin = SimpleNamespace(GameShortName="cyberpunk2077")
        self._game_running = False
        self._shared_forced = {"geteilt"}
        self._mod_list_view = _View(rows)
        self._mod_index = SimpleNamespace(get_file_list=lambda _name: [])
        self.toggles = []
        self.notes = []
        self._notification_center = SimpleNamespace(add=lambda *a, **k: self.notes.append(a))

    def _ctx_enable_selected(self, rows, enabled):
        self.toggles.append((sorted(rows), enabled))
        for i in rows:
            self._mod_list_view._model._rows[i].enabled = enabled

    def state(self):
        return {r.folder_name: r.enabled for r in self._mod_list_view._model._rows if not r.is_separator}


def _rows():
    return ([_row("sep", is_separator=True)] + [_row(f"m{i}") for i in range(6)]
            + [_row("aus", enabled=False), _row("fw", is_framework=True), _row("geteilt")])


def test_bisect_round_trip_restores_everything(tmp_path):
    win = _Win(tmp_path, _rows())
    before = win.state()
    assert win._crash_help_bisect_start(["m0"]) == ""
    st = bisect.load(archive.base_dir(win._current_instance_path))
    assert "m0" not in st.suspects and "fw" not in st.suspects and "geteilt" not in st.suspects
    now = win.state()
    assert [n for n in st.current.off if now[n]] == []        # die Haelfte ist aus
    assert now["m0"] and now["fw"] and now["geteilt"] and not now["aus"]
    assert win._crash_help_bisect_mismatches() == []
    # zwei Runden: Absturz, dann kein Absturz
    assert win._crash_help_bisect_record(True, "") == ""
    assert win._crash_help_bisect_record(False, "") == ""
    st = bisect.load(archive.base_dir(win._current_instance_path))
    assert st is not None
    assert win._crash_help_bisect_stop(False) == ""
    assert win.state() == before
    assert bisect.load(archive.base_dir(win._current_instance_path)) is None
    backups = list((tmp_path / "inst" / ".backups").glob("backup_*.zip"))
    assert len(backups) == 1


def test_bisect_finish_keeps_culprit_off(tmp_path):
    win = _Win(tmp_path, _rows())
    win._crash_help_bisect_start([])
    culprit = "m4"
    base = archive.base_dir(win._current_instance_path)
    while not bisect.load(base).finished:
        win._crash_help_bisect_record(win.state()[culprit], "")
    assert bisect.load(base).culprit == culprit
    win._crash_help_bisect_stop(True)
    st = win.state()
    assert not st[culprit] and all(st[f"m{i}"] for i in range(6) if f"m{i}" != culprit)


def test_bisect_refuses_while_game_runs(tmp_path):
    win = _Win(tmp_path, _rows())
    win._game_running = True
    assert win._crash_help_bisect_start([]) != ""
    assert win.toggles == []


def test_bisect_refuses_other_profile(tmp_path):
    win = _Win(tmp_path, _rows())
    win._crash_help_bisect_start([])
    other = tmp_path / "inst" / ".profiles" / "Anderes"
    other.mkdir()
    win._current_profile_path = other
    count = len(win.toggles)
    assert win._crash_help_bisect_record(True, "") != ""
    assert len(win.toggles) == count


def test_bisect_needs_two_mods(tmp_path):
    win = _Win(tmp_path, [_row("einzeln")])
    assert win._crash_help_bisect_start([]) != ""


def _result(*sessions):
    res = Result(sessions=list(sessions))
    for s in sessions:
        if s.crashed:
            res.diagnoses[s.stamp] = Diagnosis(stamp=s.stamp, kind="engine",
                                               verdict=Text.of("crash.verdict.unknown"))
    return res


def test_bell_only_for_new_crash(tmp_path):
    win = _Win(tmp_path, _rows())
    old = Session("20261210-100000", 1.0, 2.0, CRASH)
    clean = Session("20261211-100000", 3.0, 4.0, CLEAN)
    worker = SimpleNamespace(notify=True, instance=win._current_instance_path, callbacks=[],
                             deleteLater=lambda: None)
    win._crash_active = worker
    win._crash_help_scan_done(worker, _result(old, clean), ["20261211-100000"])
    assert win.notes == []
    new = Session("20261211-120000", 5.0, 6.0, CRASH)
    win._crash_active = worker
    win._crash_help_scan_done(worker, _result(old, clean, new), ["20261211-120000"])
    assert len(win.notes) == 1 and win.notes[0][0] == "error"


def test_scan_result_for_old_instance_is_dropped(tmp_path):
    win = _Win(tmp_path, _rows())
    got = []
    worker = SimpleNamespace(notify=True, instance=tmp_path / "anderes", callbacks=[got.append],
                             deleteLater=lambda: None)
    win._crash_active = worker
    win._crash_help_scan_done(worker, _result(Session("20261211-120000", 5.0, 6.0, CRASH)),
                              ["20261211-120000"])
    assert got == [] and win.notes == []


def test_only_cyberpunk(tmp_path):
    win = _Win(tmp_path, _rows())
    assert win._crash_help_supported()
    win._current_plugin = SimpleNamespace(GameShortName="skyrimse")
    assert not win._crash_help_supported()
    assert win._crash_help_scan() is False


def test_mod_rows_mark_shared_and_skip_separators(tmp_path):
    win = _Win(tmp_path, _rows())
    rows = {r["name"]: r for r in win._crash_help_mod_rows()}
    assert "sep" not in rows
    assert rows["geteilt"]["shared"] and rows["fw"]["framework"] and not rows["aus"]["enabled"]


def test_frameworks_join_the_mod_rows(tmp_path):
    from anvil.core import framework_store
    win = _Win(tmp_path, _rows())
    lst = framework_store.list_file(win._current_instance_path)
    lst.parent.mkdir(parents=True, exist_ok=True)
    lst.write_text("+Codeware\n-TweakXL\n")
    rows = {r["name"]: r for r in win._crash_help_mod_rows()}
    assert rows["Codeware"]["framework"] and rows["Codeware"]["enabled"]
    assert not rows["TweakXL"]["enabled"]
    # Halbieren laesst Frameworks in Ruhe
    win._crash_help_bisect_start([])
    st = bisect.load(archive.base_dir(win._current_instance_path))
    assert "Codeware" not in st.suspects


def test_bisect_refuses_while_game_runs_outside_anvil(tmp_path):
    win = _Win(tmp_path, _rows())
    win._game_panel = SimpleNamespace(is_game_running=lambda: True)   # ueber Steam gestartet
    assert win._crash_help_bisect_start([]) != ""
    assert win.toggles == []


def test_bisect_without_profile_is_refused(tmp_path):
    win = _Win(tmp_path, _rows())
    win._current_profile_path = None
    assert win._crash_help_bisect_start([]) != ""
    assert win._crash_help_bisect_mismatches() == []


def test_second_scan_waits_for_the_first(tmp_path, monkeypatch):
    win = _Win(tmp_path, _rows())
    started = []
    finished_one = [None]

    class _FakeWorker:
        def __init__(self, data, parent=None):
            self.notify = False
            self.instance = None
            self.callbacks = []
            self.done = SimpleNamespace(connect=lambda f: None)
            self.finished = SimpleNamespace(connect=lambda f: None)

        def start(self):
            started.append(self)

        def deleteLater(self):
            pass

        def isRunning(self):
            return self in started and self is not finished_one[0]

        def stop(self):
            pass

    import anvil._mainwindow.crash_help as ch
    monkeypatch.setattr(ch, "_CrashScanWorker", _FakeWorker)
    monkeypatch.setattr(_Win, "_crash_help_input", lambda self, archive_now, **_k: None, raising=False)
    got = []
    assert win._crash_help_scan(got.append)
    assert win._crash_help_scan(got.append, notify=True)
    assert len(started) == 1                      # nur einer laeuft
    first = started[0]
    win._crash_help_scan_done(first, None, [])
    assert got == [None] and len(started) == 1    # Faden laeuft noch kurz weiter
    finished_one[0] = first
    win._crash_help_forget(first)                 # erst wenn er wirklich fertig ist
    assert len(started) == 2
    assert started[1].notify is True


def test_vram_sampler_is_replaced_cleanly(tmp_path):
    win = _Win(tmp_path, _rows())
    stopped = []
    win._crash_vram = SimpleNamespace(stop=lambda: stopped.append(1) or {}, launch_time=1.0)
    win._crash_help_game_ended(clean=False)
    assert stopped == [1] and win._crash_vram is None


def test_stopped_scan_is_ignored(tmp_path):
    win = _Win(tmp_path, _rows())
    got = []
    old_worker = SimpleNamespace(notify=True, instance=win._current_instance_path, callbacks=[got.append])
    win._crash_active = None   # angehalten durch Instanzwechsel
    win._crash_queued = {"callbacks": [], "archive": True, "notify": False}
    win._crash_help_scan_done(old_worker, _result(Session("20261211-120000", 5.0, 6.0, CRASH)),
                              ["20261211-120000"])
    assert got == [] and win.notes == []
    assert win._crash_queued is not None   # gehoert dem neuen Lauf


def test_bisect_follows_renames_and_deletes(tmp_path):
    win = _Win(tmp_path, _rows())
    assert win._crash_help_bisect_start([]) == ""
    base = archive.base_dir(win._current_instance_path)
    name = bisect.load(base).suspects[0]
    win._crash_help_mod_renamed(name, name + " neu")
    state = bisect.load(base)
    assert name + " neu" in state.suspects and name + " neu" in state.snapshot
    assert name not in state.snapshot
    win._crash_help_profile_renamed(state.profile, "Anders")
    assert bisect.load(base).profile == "Anders"
    win._crash_help_profile_deleted("Anders")
    assert bisect.load(base) is None


def test_answer_refused_while_mods_are_switched_by_hand(tmp_path):
    win = _Win(tmp_path, _rows())
    assert win._crash_help_bisect_start([]) == ""
    base = archive.base_dir(win._current_instance_path)
    off = bisect.load(base).current.off[0]
    rows = {r.folder_name: r for r in win._mod_list_view._model._rows}
    rows[off].enabled = True                      # von Hand wieder an
    assert win._crash_help_bisect_record(True, "") != ""
    assert not any(r.result for r in bisect.load(base).rounds)
    assert win._crash_help_bisect_reapply() == ""
    assert rows[off].enabled is False
    assert win._crash_help_bisect_record(True, "") == ""


def test_old_report_only_crash_does_not_ring(tmp_path):
    win = _Win(tmp_path, _rows())
    old = Session("20261206-100000", 1.0, 1.0, CRASH)
    old.report_only = True
    worker = SimpleNamespace(notify=True, instance=win._current_instance_path, callbacks=[])
    win._crash_active = worker
    win._crash_help_scan_done(worker, _result(old), ["20261206-100000"])
    assert win.notes == []


def test_acr_found_by_program_file_not_by_leftover_folder(tmp_path):
    from anvil._mainwindow.crash_help import _CrashScanWorker, _ScanInput
    over = tmp_path / ".overwrite"
    (over / "bin/x64/plugins/AdvancedCrashReporter/reports").mkdir(parents=True)   # Reste
    data = _ScanInput(base=tmp_path, roots=[tmp_path / "game", over], queue=None, running=False,
                      read_game_version=lambda: "", mod_files={}, fw_folders={}, mods=[], fw_versions={})
    assert _CrashScanWorker(data)._acr_installed({}) is False
    prog = tmp_path / "game" / "bin/x64/plugins/AdvancedCrashReporter.asi"
    prog.parent.mkdir(parents=True)
    prog.write_bytes(b"MZ")
    assert _CrashScanWorker(data)._acr_installed({}) is True


def test_coupled_default_is_not_bisected_and_launch_names_the_played_profile(tmp_path):
    win = _Win(tmp_path, _rows())
    played = win._current_profile_path
    default = played.parent / "Default"
    default.mkdir()
    (default / "active_mods.json").write_text("[]")
    win._current_profile_path = default
    win._deploy_profile_path = lambda p: played if p == default else p
    assert win._crash_help_bisect_start([]) != "" and win.toggles == []
    win._crash_help_game_started()
    launches = (archive.base_dir(win._current_instance_path) / "launches.json").read_text()
    assert '"Vanilla"' in launches


def test_bell_only_for_the_last_game(tmp_path):
    win = _Win(tmp_path, _rows())
    old = Session("20261210-100000", 1.0, 2.0, CRASH)
    clean = Session("20261211-100000", 3.0, 4.0, CLEAN)
    worker = SimpleNamespace(notify=True, instance=win._current_instance_path, callbacks=[])
    win._crash_active = worker
    win._crash_help_scan_done(worker, _result(old, clean), ["20261210-100000", "20261211-100000"])
    assert win.notes == []   # erstes Sichern: alter Absturz, letztes Spiel war sauber


def test_window_waiting_on_a_stopped_scan_is_served_again(tmp_path, monkeypatch):
    win = _Win(tmp_path, _rows())
    called = []
    win._crash_active = SimpleNamespace(callbacks=[lambda r: None])
    win._crash_workers = []
    win._crash_help_stop()
    window = SimpleNamespace(instance_path=win._current_instance_path,
                             rescan_later=lambda: called.append("neu"))
    win._crash_help_window = window
    win._crash_help_update_action()
    assert called == ["neu"]   # das Fenster startet selbst neu, wenn die Instanz fertig ist


def test_backup_restore_ends_bisect(tmp_path):
    win = _Win(tmp_path, _rows())
    assert win._crash_help_bisect_start([]) == ""
    win._crash_help_backup_restored()
    assert bisect.load(archive.base_dir(win._current_instance_path)) is None


def test_stop_works_after_default_got_coupled(tmp_path):
    win = _Win(tmp_path, _rows())
    assert win._crash_help_bisect_start([]) == ""
    other = win._current_profile_path.parent / "Anders"
    win._deploy_profile_path = lambda p: other   # jetzt gekoppelt
    assert win._crash_help_bisect_record(True, "") != ""
    assert win._crash_help_bisect_stop(False) == ""
    assert bisect.load(archive.base_dir(win._current_instance_path)) is None


def test_shared_mod_that_must_be_off_is_a_mismatch(tmp_path):
    win = _Win(tmp_path, _rows())
    assert win._crash_help_bisect_start([]) == ""
    off = bisect.load(archive.base_dir(win._current_instance_path)).current.off[0]
    rows = {r.folder_name: r for r in win._mod_list_view._model._rows}
    rows[off].enabled = True
    win._shared_forced = {"geteilt", off}   # in Default geteilt -> hier fest an
    assert off in win._crash_help_bisect_mismatches()
    assert win._crash_help_bisect_record(True, "") != ""


def test_deleted_mod_leaves_the_bisect(tmp_path):
    win = _Win(tmp_path, _rows())
    assert win._crash_help_bisect_start([]) == ""
    base = archive.base_dir(win._current_instance_path)
    gone = bisect.load(base).current.off[0]
    win._crash_help_mod_removed(gone)
    state = bisect.load(base)
    assert gone not in state.suspects and gone not in state.snapshot
    assert all(gone not in r.off for r in state.rounds)


def test_same_instance_reload_keeps_measuring(tmp_path):
    win = _Win(tmp_path, _rows())
    stopped = []
    win._crash_vram = SimpleNamespace(stop=lambda: stopped.append(1) or {})
    win._crash_workers = []
    win._crash_help_stop(keep_vram=True)
    assert stopped == [] and win._crash_vram is not None
    win._crash_help_stop()
    assert stopped == [1]


def test_no_scan_without_mod_list(tmp_path):
    win = _Win(tmp_path, _rows())
    win._mod_index = None   # Mod-Laufwerk nicht erreichbar
    assert win._crash_help_scan(lambda r: None) is False
    win._on_crash_help()
    assert getattr(win, "_crash_help_window", None) is None


def test_mod_taken_out_of_the_profile_blocks_the_answer(tmp_path):
    win = _Win(tmp_path, _rows())
    assert win._crash_help_bisect_start([]) == ""
    gone = bisect.load(archive.base_dir(win._current_instance_path)).suspects[0]
    model = win._mod_list_view._model
    model._rows = [r for r in model._rows if r.folder_name != gone]   # z. B. in anderes Profil verschoben
    assert gone in win._crash_help_bisect_mismatches()
    assert win._crash_help_bisect_record(False, "") != ""


def test_launch_remembers_mods_under_separators_with_their_own_target(tmp_path):
    import json
    win = _Win(tmp_path, _rows())
    profiles = win._current_profile_path.parent
    (profiles / "modlist.txt").write_text("+Frei_separator\n+A\n+Ziel_separator\n+B\n-C\n+Danach_separator\n+D\n")
    sep = win._current_instance_path / ".mods" / "Ziel_separator"
    sep.mkdir(parents=True)
    (sep / "meta.ini").write_text("[General]\ndeploy_path=/irgendwo\n")
    win._crash_help_game_started()
    launch = json.loads((archive.base_dir(win._current_instance_path) / "launches.json").read_text())[-1]
    assert launch["own_target"] == ["B", "C"]


def test_arrival_files_cover_every_mod_but_frameworks(tmp_path):
    win = _Win(tmp_path, _rows())
    files = {"A": [{"rel": "archive/pc/mod/a.archive"}], "Nur im anderen Profil": [{"rel": "r6/scripts/x"}],
             "RED4ext": [{"rel": "red4ext/RED4ext.dll"}]}
    index = SimpleNamespace(get_file_list=lambda n: files.get(n, []), mod_names=lambda: sorted(files))
    rows = [{"name": "A", "framework": False}, {"name": "RED4ext", "framework": True}]
    assert win._crash_help_arrival_files(index, rows) == {
        "A": ["archive/pc/mod/a.archive"], "Nur im anderen Profil": ["r6/scripts/x"]}
    assert win._crash_help_arrival_files(None, rows) == {}


def test_scan_reads_install_times_of_every_compared_mod(tmp_path):
    from anvil._mainwindow.crash_help import _CrashScanWorker
    mods = tmp_path / ".mods"
    for name, date in (("Nur gespielt", "2026-12-11T14:54:28.641635+00:00"), ("Ohne Datum", ""),
                       ("Kaputt", "gestern")):
        (mods / name).mkdir(parents=True)
        (mods / name / "meta.ini").write_text(f"[General]\ninstallDate = {date}\n")
    data = SimpleNamespace(mods_dir=mods, arrival_files={"Nur gespielt": [], "Ohne Datum": [],
                                                         "Kaputt": [], "Fehlt": []})
    times = _CrashScanWorker(data)._mod_meta()[0]
    from datetime import datetime
    assert times == {"Nur gespielt": datetime.fromisoformat("2026-12-11T14:54:28.641635+00:00").timestamp(),
                     "Ohne Datum": 0.0, "Fehlt": 0.0}
