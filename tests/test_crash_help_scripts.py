"""Crash-Helper: redscript gescheitert -- kein Mod-Skript läuft. Wer ist schuld, was fehlt?"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from anvil.core.crash import analysis, cracks, knowledge, logs, scripts
from anvil.core.crash.locate import ModLocator
from anvil.core.crash.model import (
    CLEAN, CRASH, Crack, Diagnosis, LogLine, MissingModule, Result, ScriptFailure, Session, Text, Vram,
)

RS = "r6/logs/redscript_rCURRENT.log"
GAME = "S:\\steamapps\\common\\Cyberpunk 2077\\r6\\scripts"

# so sieht das echte Log aus (gekürzt, 11.12. und 07.12.): Leerzeilen mal da, mal nicht
LOG_RCF = f"""[INFO - Fri, 11 Dec 2026 14:59:40 +0100] Compiling files in {GAME}:
RedscriptConfigFramework\\DVRCF_Cards.reds
[INFO - Fri, 11 Dec 2026 14:59:41 +0100] Cache write failed once, retrying
[WARN - Fri, 11 Dec 2026 14:59:44 +0100] At {GAME}\\Laternen\\Laternen.reds:3:1:
    let x = 1;
unused variable
[ERROR - Fri, 11 Dec 2026 14:59:45 +0100] [UNRESOLVED_IMPORT] At {GAME}\\RedscriptConfigFramework\\DVRCF_Cards.reds:5:1:
import RedFunctions.Json.*
^^^^^^^^^^^^^^^^^^^^^^^^^^
module 'RedFunctions.Json' has no members or does not exist

[ERROR - Fri, 11 Dec 2026 14:59:45 +0100] [UNRESOLVED_IMPORT] At {GAME}\\RedscriptConfigFramework\\DVRCF_Docs.reds:4:1:
import RedFunctions.Storage.*
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
module 'RedFunctions.Storage' has no members or does not exist

[ERROR - Fri, 11 Dec 2026 14:59:45 +0100] [UNRESOLVED_TYPE] At {GAME}\\RedscriptConfigFramework\\DVRCF_Docs.reds:8:3:
  private static func Storage(gi: GameInstance) -> ref<ModStorage> {{
unresolved type 'ModStorage'

[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.
This error has been caused by mods listed below:
- RedscriptConfigFramework
- Bus-Mod - Extra

You should check if these mods are outdated and update them if possible.
"""


def ts(text: str) -> float:
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").timestamp()


def _lines(text: str = LOG_RCF) -> list[LogLine]:
    return logs.problem_lines(RS, logs.lines_in_window(text, 0, None))


def _write(root: Path, rel: str, text: str) -> str:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return rel


@pytest.fixture(autouse=True)
def _no_toast(monkeypatch):
    """Die Test-Fenster sind keine echten Fenster -- die Einblendung wird nur gezählt."""
    from anvil._mainwindow import crash_scripts

    class _Quiet:
        def __init__(self, *a, **k):
            self.clicked = SimpleNamespace(connect=lambda fn: None)

    monkeypatch.setattr(crash_scripts, "Toast", _Quiet)


@pytest.fixture
def lib(tmp_path):
    """Mods und Frameworks mit echten Skript-Köpfen."""
    mods, fws = tmp_path / ".mods", tmp_path / ".frameworks"
    files = {
        "RCF Deutsch": [_write(mods / "RCF Deutsch", "r6/scripts/RedscriptConfigFramework/DVRCF_Cards.reds",
                               "module DVRCF.Cards\n")],
        "Bus Mod": [_write(mods / "Bus Mod", "r6/scripts/Bus-Mod - Extra/Bus.reds", "// Bus\n")],
        "Laternen Mod": [_write(mods / "Laternen Mod", "r6/scripts/Laternen/Laternen.reds", "module Laternen\n")],
        "Json Helfer": [_write(mods / "Json Helfer", "r6/scripts/JsonHelfer/a.reds",
                               "// Kopf\n\nmodule JsonHelfer.Kern\nimport Codeware.*\n")],
    }
    fw_files = {
        "Redscript Config Framework": [
            _write(fws / "Redscript Config Framework", "r6/scripts/RedscriptConfigFramework/DVRCF_Cards.reds",
                   "module DVRCF.Cards\nimport RedFunctions.Json.*\n"),
            _write(fws / "Redscript Config Framework", "r6/scripts/RedscriptConfigFramework/DVRCF_Docs.reds",
                   "module DVRCF.Docs\n")],
        "RedFunctions": [_write(fws / "RedFunctions", "r6/scripts/RedFunctions/Json.reds",
                                "\ufeff// RedFunctions\nmodule RedFunctions.Json\n")],
    }
    sources = {n: (mods / n, f) for n, f in files.items()}
    sources.update({n: (fws / n, f) for n, f in fw_files.items()})
    return SimpleNamespace(tmp=tmp_path, mods=mods, fws=fws, files=files, fw_files=fw_files, sources=sources)


# ── Log lesen ────────────────────────────────────────────────────────

def test_failed_line_keeps_the_mod_list_line_by_line():
    out = _lines()
    failed = scripts.failed_line(out)
    assert failed is not None and failed.level == "error"
    assert "\n- RedscriptConfigFramework\n- Bus-Mod - Extra" in failed.text
    assert scripts.listed(failed.text) == ["RedscriptConfigFramework", "Bus-Mod - Extra"]


def test_level_comes_from_the_head_not_from_words_in_the_text():
    out = _lines()
    # „failed“ in einer INFO-Zeile ist kein Fehler; WARN bleibt Warnung
    assert not any("Cache write failed" in ln.text for ln in out)
    assert [ln.level for ln in out].count("warn") == 1
    errors = [ln for ln in out if ln.level == "error"]
    assert len(errors) == 4
    # jede Fehlerzeile ist ein Skriptfehler -- früher nur die mit „error“/„failed“ im Text
    rules = [cracks.rule_of(ln) for ln in errors]
    assert rules == ["script_error", "script_error", "script_error", ""]
    assert knowledge.match(RS, errors[-1].text, "error").id == "scripts_failed"


def test_warning_is_never_a_script_error():
    warn = next(ln for ln in _lines() if ln.level == "warn")
    assert cracks.rule_of(warn) == ""
    assert knowledge.match(RS, "irgendwas", "") is None


def test_long_mod_list_is_not_cut():
    names = [f"Mod Nummer {i:02d} mit langem Namen" for i in range(60)]
    text = ("[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.\n"
            "This error has been caused by mods listed below:\n" + "\n".join(f"- {n}" for n in names)
            + "\nYou should check if these mods are outdated.\n")
    failed = scripts.failed_line(_lines(text))
    assert scripts.listed(failed.text) == names


def test_no_failure_without_the_failed_line(lib):
    out = [ln for ln in _lines() if "compilation has failed" not in ln.text]
    assert scripts.find(out, lib.sources, set(lib.fw_files), lambda n: True) is None


# ── Schuldige und fehlende Module ────────────────────────────────────

def test_culprits_get_their_anvil_names_and_the_framework_wins_over_its_translation(lib):
    fail = scripts.find(_lines(), lib.sources, set(lib.fw_files), lambda n: True)
    assert fail.culprits == ["Redscript Config Framework", "Bus Mod"]


def test_missing_module_of_a_framework_that_is_off(lib):
    fail = scripts.find(_lines(), lib.sources, set(lib.fw_files), lambda n: n != "RedFunctions")
    assert fail.missing == [MissingModule("RedFunctions", "Redscript Config Framework", "RedFunctions",
                                            scripts.FW_OFF)]


def test_missing_module_that_is_on_but_did_not_arrive(lib):
    fail = scripts.find(_lines(), lib.sources, set(lib.fw_files), lambda n: True)
    assert [m.state for m in fail.missing] == [scripts.ON]


def test_missing_module_of_a_mod_that_is_off_in_the_profile(lib):
    sources = dict(lib.sources)
    folder, files = sources.pop("RedFunctions")
    sources["RedFunctions Mod"] = (folder, files)      # diesmal keine Framework-Ablage
    fail = scripts.find(_lines(), sources, {"Redscript Config Framework"},
                        lambda n: n != "RedFunctions Mod")
    assert fail.missing[0].state == scripts.OFF and fail.missing[0].provider == "RedFunctions Mod"


def test_module_nobody_brings_is_missing(lib):
    sources = {n: v for n, v in lib.sources.items() if n != "RedFunctions"}
    fail = scripts.find(_lines(), sources, set(lib.fw_files), lambda n: True)
    assert fail.missing == [MissingModule("RedFunctions", "Redscript Config Framework", "", scripts.MISSING)]


def test_without_mod_list_the_files_name_the_culprits(lib):
    text = LOG_RCF.split("This error has been caused")[0]
    fail = scripts.find(_lines(text), lib.sources, set(lib.fw_files), lambda n: True)
    assert fail.culprits == ["Redscript Config Framework"]


def test_unknown_folder_keeps_its_log_name(lib):
    text = LOG_RCF.replace("- Bus-Mod - Extra", "- Fremder Ordner")
    fail = scripts.find(_lines(text), lib.sources, set(lib.fw_files), lambda n: True)
    assert fail.culprits[-1] == "Fremder Ordner"


def test_unreadable_script_is_skipped(lib):
    (lib.fws / "RedFunctions" / "r6/scripts/RedFunctions/Json.reds").unlink()
    fail = scripts.find(_lines(), lib.sources, set(lib.fw_files), lambda n: True)
    assert fail.missing[0].state == scripts.MISSING


# ── Auswertung ───────────────────────────────────────────────────────

def _session(stamp, start, status, text=LOG_RCF, profile="eve", active=None):
    s = Session(stamp, ts(start), ts(start) + 600, status, profile=profile, active_mods=active)
    base = ts(start)
    s.lines = [LogLine(base + 5, ln.source, ln.level, ln.text, ln.key) for ln in _lines(text)]
    return s


def _analyzer(lib, sessions, enabled=("Bus Mod", "Laternen Mod", "RCF Deutsch", "Redscript Config Framework")):
    names = list(lib.files) + list(lib.fw_files)
    mods = [analysis.ModInfo(n, n in enabled, "1", 0, n in lib.fw_files) for n in names]
    return analysis.Analyzer(sessions, ModLocator(lib.files, lib.fw_files), mods, now=ts("2026-12-12 12:00:00"),
                             arrival_files=lib.files, mods_dir=lib.mods, fw_files=lib.fw_files,
                             fw_folders={n: lib.fws / n for n in lib.fw_files}, nexus_ids={"Bus Mod": 77})


def test_health_starts_with_the_red_finding(lib):
    res = _analyzer(lib, [_session("20261211-145940", "2026-12-11 14:59:40", CLEAN)]).run()
    f = res.health[0]
    assert f.level == "high" and f.title.key == "crash.health.scripts_failed.title"
    assert f.body.key == "crash.health.scripts_failed.body_why"
    assert f.mod == "Redscript Config Framework"
    # Frameworks schaltet man im Framework-Bereich -- kein „einschalten“-Knopf dafür
    assert f.actions == ["off:Bus Mod", "nexus:77"]
    why = dict(f.body.params)["why"]
    assert why == (Text.of("crash.scripts.fw_off", mod="Redscript Config Framework", need="RedFunctions"),)
    assert res.scripts is not None and res.cracks_stamp == "20261211-145940"
    # das „gescheitert“ ist kein zusätzlicher Riss ohne Mod
    assert all(c.rule != "scripts_failed" for c in res.cracks)


def test_red_finding_stays_even_when_the_game_before_was_the_same(lib):
    old = _session("20261210-100000", "2026-12-10 10:00:00", CLEAN)
    old2 = _session("20261210-120000", "2026-12-10 12:00:00", CLEAN)
    new = _session("20261211-145940", "2026-12-11 14:59:40", CLEAN)
    res = _analyzer(lib, [old, old2, new]).run()
    assert res.health[0].title.key == "crash.health.scripts_failed.title" and res.health[0].level == "high"


def test_mod_off_in_the_played_profile_is_named_with_the_profile(lib):
    # RedFunctions diesmal als gewöhnliche Mod: im offenen Profil an, im gespielten (eve) aus
    lib.files["RedFunctions Mod"] = [_write(lib.mods / "RedFunctions Mod", "r6/scripts/RedFunctions/Json.reds",
                                            "module RedFunctions.Json\n")]
    del lib.fw_files["RedFunctions"]
    s = _session("20261211-145940", "2026-12-11 14:59:40", CLEAN, profile="eve",
                 active=["Bus Mod", "RCF Deutsch"])
    a = _analyzer(lib, [s], enabled=("Bus Mod", "RCF Deutsch", "Redscript Config Framework", "RedFunctions Mod"))
    fail = a.script_failure(s)
    assert fail.missing[0].state == scripts.OFF    # gespielt wurde eve, dort war sie aus
    t = scripts.reason(fail.missing[0], analysis.played_profile(s))
    assert t == Text.of("crash.scripts.off", mod="Redscript Config Framework", need="RedFunctions Mod",
                        profile="eve")


def test_requirements_say_no_script_runs(lib):
    res = _analyzer(lib, [_session("20261211-145940", "2026-12-11 14:59:40", CLEAN)]).run()
    req = next(r for r in res.requirements if r.name == "redscript")
    assert req.status == "bad" and req.detail.key == "crash.req.scripts_failed"
    # die Zeile „gescheitert“ selbst ist kein eigener Fehler
    assert dict(req.detail.params) == {"count": 3, "mods": "Redscript Config Framework, Bus Mod"}


def test_clean_scripts_bring_no_red_finding(lib):
    text = "[INFO - Fri, 11 Dec 2026 14:59:40 +0100] Compilation complete\n"
    res = _analyzer(lib, [_session("20261211-145940", "2026-12-11 14:59:40", CLEAN, text=text)]).run()
    assert res.scripts is None
    assert all(f.title.key != "crash.health.scripts_failed.title" for f in res.health)


def test_reasons_stand_on_their_own_lines():
    from anvil.core.translator import tr
    from anvil.dialogs._crash_help_window.widgets import t
    why = (Text.of("crash.scripts.missing", mod="A", module="M"),
           Text.of("crash.scripts.fw_off", mod="B", need="C"))
    out = t(Text.of("crash.health.scripts_failed.body_why", mods="„A“", why=why))
    assert tr("crash.scripts.missing", mod="A", module="M") + "\n" + tr("crash.scripts.fw_off", mod="B", need="C") \
        in out
    assert "Text(" not in out


# ── Glocke ───────────────────────────────────────────────────────────

def _bell(win, result, stamp):
    worker = SimpleNamespace(notify=True, instance=win._current_instance_path, callbacks=[],
                             deleteLater=lambda: None)
    win._crash_active = worker
    win._crash_help_scan_done(worker, result, [stamp])


def _fail():
    return ScriptFailure(["Redscript Config Framework"],
                           [MissingModule("RedFunctions", "Redscript Config Framework", "RedFunctions",
                                            scripts.ON)])


def test_bell_is_red_and_names_mod_and_reason(tmp_path):
    from anvil.core.translator import tr
    from tests.test_crash_help_mixin import _Win, _row
    win = _Win(tmp_path, [_row("Bus Mod")])
    s = Session("20261211-145940", 1.0, 2.0, CLEAN, profile="eve")
    crack = Crack("script_error", "high", "Bus Mod", 3, 1.0, "x", RS, new=True)
    _bell(win, Result(sessions=[s], cracks=[crack], cracks_stamp=s.stamp, scripts=_fail()), s.stamp)
    assert len(win.notes) == 1                     # kein zusätzlicher gelber Riss
    level, title, body = win.notes[0]
    assert level == "error" and title == tr("crash.notify.scripts_title")
    assert "Redscript Config Framework" in body and "RedFunctions" in body


def test_bell_after_crash_has_both(tmp_path):
    from tests.test_crash_help_mixin import _Win, _row
    win = _Win(tmp_path, [_row("Bus Mod")])
    s = Session("20261211-145940", 1.0, 2.0, CRASH, profile="eve")
    res = Result(sessions=[s], cracks_stamp=s.stamp, scripts=_fail())
    res.diagnoses[s.stamp] = Diagnosis(stamp=s.stamp, kind="engine", verdict=Text.of("crash.verdict.unknown"))
    _bell(win, res, s.stamp)
    assert [n[0] for n in win.notes] == ["error", "error"]


def test_bell_ignores_failure_of_an_older_game(tmp_path):
    from tests.test_crash_help_mixin import _Win, _row
    win = _Win(tmp_path, [_row("Bus Mod")])
    s = Session("20261211-145940", 1.0, 2.0, CLEAN)
    _bell(win, Result(sessions=[s], cracks_stamp="20261210-100000", scripts=_fail()), s.stamp)
    assert win.notes == []


# ── Texte ────────────────────────────────────────────────────────────

KEYS = ["crash.kb.scripts_failed.title", "crash.kb.scripts_failed.says", "crash.kb.scripts_failed.do",
        "crash.health.scripts_failed.title", "crash.health.scripts_failed.body",
        "crash.health.scripts_failed.body_why", "crash.scripts.missing", "crash.scripts.off",
        "crash.scripts.off_here", "crash.scripts.fw_off", "crash.scripts.on", "crash.notify.scripts_title",
        "crash.notify.scripts_body", "crash.notify.scripts_toast", "crash.req.scripts_failed"]


@pytest.mark.parametrize("lang", ["de", "en", "es", "fr", "it", "pt", "ru"])
def test_every_language_has_the_texts(lang):
    data = json.loads((Path(__file__).parents[1] / "anvil" / "locales" / f"{lang}.json").read_text("utf-8"))
    de = json.loads((Path(__file__).parents[1] / "anvil" / "locales" / "de.json").read_text("utf-8"))
    for key in KEYS:
        node, ref = data, de
        for part in key.split("."):
            node, ref = node[part], ref[part]
        assert node.strip()
        # gleiche Platzhalter wie im Deutschen
        assert set(re.findall(r"\{(\w+)\}", node)) == set(re.findall(r"\{(\w+)\}", ref)), (lang, key)


# ── Nachträge aus der Prüfung ────────────────────────────────────────

def test_whole_names_only_when_the_list_is_too_long():
    names = [f"Mod Nummer {i:03d} mit einem recht langen Namen" for i in range(200)]
    text = ("[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.\n"
            "This error has been caused by mods listed below:\n" + "\n".join(f"- {n}" for n in names)
            + "\nYou should check if these mods are outdated.\n")
    failed = scripts.failed_line(_lines(text))
    got = scripts.listed(failed.text)
    assert len(failed.text) <= 4000
    assert 50 < len(got) < 200 and got == names[:len(got)]


def test_names_are_capped_for_display():
    assert scripts.names([]) == "?"
    assert scripts.names(list("ABCDEFGHIJ")) == "A, B, C, D, E, F, G, H (+2)"


def test_addon_with_the_same_module_name_is_not_the_provider(lib):
    """Zusätze schreiben oft ``module EquipmentEx`` -- geliefert wird das Modul trotzdem von der Haupt-Mod."""
    mods = lib.mods
    # der Zusatz hat sogar mehr Dateien mit „module EquipmentEx“ -- er liefert trotzdem nicht, er braucht
    lib.files["Addon"] = [_write(mods / "Addon", f"r6/scripts/Addon/{n}.reds", "module EquipmentEx\nimport EquipmentEx.*\n")
                          for n in "abcde"]
    lib.files["EquipmentEx DE"] = [_write(mods / "EquipmentEx DE", "r6/scripts/EquipmentEx/L.reds",
                                          "module EquipmentEx.Localization\n")]
    lib.files["Equipment-EX"] = [_write(mods / "Equipment-EX", f"r6/scripts/EquipmentEx/{n}.reds",
                                        f"module EquipmentEx\n// {n}\n") for n in ("A", "B", "C")]
    sources = {n: (mods / n, f) for n, f in lib.files.items()}
    text = (f"[ERROR - Fri, 11 Dec 2026 14:59:45 +0100] [UNRESOLVED_IMPORT] At {GAME}\\Addon\\a.reds:2:1:\n"
            "import EquipmentEx.*\nmodule 'EquipmentEx' has no members or does not exist\n"
            "[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.\n"
            "This error has been caused by mods listed below:\n- Addon\n")
    fail = scripts.find(_lines(text), sources, set(), lambda n: n in ("Addon", "EquipmentEx DE"))
    assert fail.missing == [MissingModule("EquipmentEx", "Addon", "Equipment-EX", scripts.OFF)]


def test_exact_module_wins_over_a_mod_with_only_the_same_root(lib):
    sources = dict(lib.sources)
    sources["Red Extra"] = (lib.mods / "Red Extra", [_write(lib.mods / "Red Extra", "r6/scripts/X/a.reds",
                                                             "module RedFunctions.Extra\n")] * 5)
    fail = scripts.find(_lines(), sources, set(lib.fw_files), lambda n: n != "RedFunctions")
    assert fail.missing[0].provider == "RedFunctions" and fail.missing[0].state == scripts.FW_OFF


def test_byte_order_mark_before_module_is_read(lib):
    (lib.fws / "RedFunctions" / "r6/scripts/RedFunctions/Json.reds").write_text("\ufeffmodule RedFunctions.Json\n",
                                                                                encoding="utf-8")
    fail = scripts.find(_lines(), lib.sources, set(lib.fw_files), lambda n: True)
    assert fail.missing[0].provider == "RedFunctions"


def test_red4ext_folder_names_the_culprit():
    loc = ModLocator({"Plugin X": ["red4ext/plugins/PluginX/PluginX.dll"]})
    assert loc.for_script("PluginX") == "Plugin X"


def test_without_launch_record_no_profile_is_named(lib):
    lib.files["RedFunctions Mod"] = [_write(lib.mods / "RedFunctions Mod", "r6/scripts/RedFunctions/Json.reds",
                                            "module RedFunctions.Json\n")]
    del lib.fw_files["RedFunctions"]
    s = _session("20261211-145940", "2026-12-11 14:59:40", CLEAN, profile="eve", active=None)
    res = _analyzer(lib, [s], enabled=("Bus Mod", "Redscript Config Framework")).run()
    why = dict(res.health[0].body.params)["why"]
    assert why == (Text.of("crash.scripts.off_here", mod="Redscript Config Framework", need="RedFunctions Mod"),)
    assert res.health[0].actions[0] == "on:RedFunctions Mod"


def test_red_finding_stands_above_other_red_findings(lib):
    crashes = []
    for i in range(3):
        c = _session(f"2026121{i}-100000", f"2026-12-1{i} 10:00:00", CRASH, text="")
        c.vram = Vram(peak_mb=7900, median_mb=7000, total_mb=8000)
        crashes.append(c)
    last = _session("20261214-100000", "2026-12-14 10:00:00", CLEAN)
    res = _analyzer(lib, crashes + [last]).run()
    assert any(f.title.key == "crash.health.vram.title" for f in res.health)
    assert res.health[0].title.key == "crash.health.scripts_failed.title"


def test_bell_still_warns_about_other_strong_cracks(tmp_path):
    from tests.test_crash_help_mixin import _Win, _row
    win = _Win(tmp_path, [_row("Bus Mod")])
    s = Session("20261211-145940", 1.0, 2.0, CLEAN, profile="eve")
    refused = Crack("plugin_refused", "high", "Bus Mod", 1, 1.0, "x", "red4ext/logs/red4ext-1.log", new=True)
    _bell(win, Result(sessions=[s], cracks=[refused], cracks_stamp=s.stamp, scripts=_fail()), s.stamp)
    assert [n[0] for n in win.notes] == ["error", "warning"]


def test_toast_opens_the_crash_helper(tmp_path, monkeypatch):
    from anvil._mainwindow import crash_scripts
    from tests.test_crash_help_mixin import _Win, _row
    made = []

    class _Toast:
        def __init__(self, parent, text, duration=0, clickable=False):
            made.append((parent, text, duration, clickable))
            self.clicked = SimpleNamespace(connect=lambda fn: made.append(fn))

    monkeypatch.setattr(crash_scripts, "Toast", _Toast)
    win = _Win(tmp_path, [_row("Bus Mod")])
    s = Session("20261211-145940", 1.0, 2.0, CLEAN, profile="eve")
    _bell(win, Result(sessions=[s], cracks_stamp=s.stamp, scripts=_fail()), s.stamp)
    assert made[0][0] is win and made[0][3] is True and made[0][2] == crash_scripts.TOAST_MS
    assert made[1] == win._on_crash_help


def test_switched_on_translation_gets_the_folder_when_its_framework_is_off(lib):
    fail = scripts.find(_lines(), lib.sources, set(lib.fw_files),
                        lambda n: n not in ("Redscript Config Framework", "RedFunctions"))
    assert fail.culprits[0] == "RCF Deutsch"
    assert fail.missing[0].needed_by == "RCF Deutsch"
    # das Framework mit dem Ordner ist nicht der, der importiert -- es bleibt Anbieter seiner Module
    assert fail.missing[0].provider == "RedFunctions"


def test_with_only_the_same_root_the_mod_with_the_module_folder_wins(lib):
    mods = lib.mods
    lib.files["Weave"] = [_write(mods / "Weave", f"r6/scripts/Weave/{n}.reds", "module EquipmentEx.Weave\n")
                          for n in "abcdefgh"]
    lib.files["Equipment-EX"] = [_write(mods / "Equipment-EX", "r6/scripts/EquipmentEx/A.reds",
                                        "module EquipmentEx.Core\n")]
    lib.files["Addon"] = [_write(mods / "Addon", "r6/scripts/Addon/a.reds", "import EquipmentEx.Api.*\n")]
    sources = {n: (mods / n, f) for n, f in lib.files.items()}
    text = (f"[ERROR - Fri, 11 Dec 2026 14:59:45 +0100] [UNRESOLVED_IMPORT] At {GAME}\\Addon\\a.reds:1:1:\n"
            "module 'EquipmentEx.Api' has no members or does not exist\n"
            "[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.\n")
    fail = scripts.find(_lines(text), sources, set(), lambda n: True)
    assert fail.missing[0].provider == "Equipment-EX"


def test_main_mod_not_its_translation_is_the_culprit(lib):
    """„DE - …“ steht im Alphabet vor „Mehr KI“ und legt eine Datei in denselben Ordner -- schuldig ist die Haupt-Mod."""
    mods = lib.mods
    lib.files["DE - Mehr KI Texte"] = [_write(mods / "DE - Mehr KI Texte", "r6/scripts/MehrKI/Texte.reds",
                                              "module MehrKI.Texte\n")]
    lib.files["Mehr KI"] = [_write(mods / "Mehr KI", f"r6/scripts/MehrKI/{n}.reds", "module MehrKI\n")
                            for n in ("Kern", "Kampf", "Texte")]
    sources = {n: (mods / n, f) for n, f in lib.files.items()}
    text = ("[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.\n"
            "This error has been caused by mods listed below:\n- MehrKI\n")
    assert scripts.find(_lines(text), sources, set(), lambda n: True).culprits == ["Mehr KI"]


def test_the_exact_file_in_the_log_names_the_mod(lib):
    """Ein Zusatz mit mehr Skripten im selben Ordner -- die Datei aus dem Log gehört trotzdem der Haupt-Mod."""
    mods = lib.mods
    lib.files["Mehr KI Zusatz"] = [_write(mods / "Mehr KI Zusatz", f"r6/scripts/MehrKI/Z{n}.reds", "module MehrKI.Z\n")
                                   for n in range(5)]
    lib.files["Mehr KI"] = [_write(mods / "Mehr KI", f"r6/scripts/MehrKI/{n}.reds", "module MehrKI\n")
                            for n in ("Kern", "Kampf")]
    sources = {n: (mods / n, f) for n, f in lib.files.items()}
    text = (f"[ERROR - Fri, 11 Dec 2026 14:59:45 +0100] [UNRESOLVED_TYPE] At {GAME}\\MehrKI\\Kampf.reds:3:1:\n"
            "unresolved type 'Waffe'\n"
            "[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.\n")
    assert scripts.find(_lines(text), sources, set(), lambda n: True).culprits == ["Mehr KI"]


def test_translation_with_as_many_scripts_still_loses(lib):
    mods = lib.mods
    lib.files["DE - VNS Texte"] = [_write(mods / "DE - VNS Texte", f"r6/scripts/VNS/{n}.reds", "module VNS.Texte\n")
                                   for n in ("a", "b")]
    lib.files["VNS"] = [_write(mods / "VNS", f"r6/scripts/VNS/{n}.reds", "module VNS\n") for n in ("c", "d")]
    sources = {n: (mods / n, f) for n, f in lib.files.items()}
    text = ("[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.\n"
            "This error has been caused by mods listed below:\n- VNS\n")
    assert scripts.find(_lines(text), sources, set(), lambda n: True).culprits == ["VNS"]


def test_small_addon_in_the_same_folder_loses_to_the_main_mod(lib):
    mods = lib.mods
    lib.files["Aaa Kampf Fix"] = [_write(mods / "Aaa Kampf Fix", "r6/scripts/MehrKI/Fix.reds", "module MehrKI.Fix\n")]
    lib.files["Mehr KI"] = [_write(mods / "Mehr KI", f"r6/scripts/MehrKI/{n}.reds", "module MehrKI\n")
                            for n in ("Kern", "Kampf")]
    sources = {n: (mods / n, f) for n, f in lib.files.items()}
    text = ("[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.\n"
            "This error has been caused by mods listed below:\n- MehrKI\n")
    assert scripts.find(_lines(text), sources, set(), lambda n: True).culprits == ["Mehr KI"]


def test_same_file_in_translation_and_main_mod_belongs_to_the_translation(lib):
    mods = lib.mods
    lib.files["DE - Mehr KI Texte"] = [_write(mods / "DE - Mehr KI Texte", "r6/scripts/MehrKI/Config.reds",
                                              "module MehrKI.Config\n")]
    lib.files["Mehr KI"] = [_write(mods / "Mehr KI", f"r6/scripts/MehrKI/{n}.reds", "module MehrKI\n")
                            for n in ("Kern", "Config")]
    sources = {n: (mods / n, f) for n, f in lib.files.items()}
    text = (f"[ERROR - Fri, 11 Dec 2026 14:59:45 +0100] [UNRESOLVED_TYPE] At {GAME}\\MehrKI\\Config.reds:3:1:\n"
            "unresolved type 'Text'\n"
            "[ERROR - Fri, 11 Dec 2026 14:59:50 +0100] REDScript compilation has failed.\n")
    assert scripts.find(_lines(text), sources, set(), lambda n: True).culprits == ["DE - Mehr KI Texte"]
    # ist die Übersetzung aus, kommt die Datei von der Haupt-Mod
    assert scripts.find(_lines(text), sources, set(), lambda n: n != "DE - Mehr KI Texte").culprits == ["Mehr KI"]

