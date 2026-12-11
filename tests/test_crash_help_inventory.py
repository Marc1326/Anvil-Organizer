"""Crash-Helper: kommt jede eingeschaltete Mod im Spiel an? (Liste von ACR)"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from anvil.core.crash import analysis, archive, inventory, sessions
from anvil.core.crash.locate import ModLocator
from anvil.core.crash.model import CLEAN, Session


def ts(text: str) -> float:
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").timestamp()


# Ausschnitt aus einer echten Liste (Aufbau unveraendert, Eintraege gekuerzt)
INV = """Advanced Crash Reporter - mod inventory
Captured: 2026-12-11 14:09:18.920
Game root: S:\\steamapps\\common\\Cyberpunk 2077

Installed or updated in the 7 days before this session, newest first:
  2026-12-11 13:27  REDGraph  (2: red4ext/plugins, cyber_engine_tweaks/mods)
  2026-12-11 10:05  archive/pc/mod/265_UmbraFortifiedTendons.archive

==== archive/pc/mod (.archive)  (3)
     S:\\steamapps\\common\\Cyberpunk 2077\\archive\\pc\\mod

  000_scorpion_zenitex_armor_pads.archive                        6819840  2026-12-07 16:20
  267_NightShift.archive                                         1000     2026-12-11 09:54
  00_cubfan82_chainhalter_ebb.archive                            1000     2026-12-01 09:00

==== archive/pc/mod (.xl)  (2)
     S:\\steamapps\\common\\Cyberpunk 2077\\archive\\pc\\mod

  ! hotscenes_add_on.xl                                             8163  2026-12-05 14:14
  NightShift.archive.xl                                              100  2026-12-11 09:54

==== mods (REDmod)  (1)
     S:\\steamapps\\common\\Cyberpunk 2077\\mods

  NCPDPPE                                                     <DIR>       no mod files

==== bin/x64/plugins (.asi)  (1)
     S:\\steamapps\\common\\Cyberpunk 2077\\bin\\x64\\plugins

  cyber_engine_tweaks.asi                                        7665152  2026-12-01 12:59

==== r6/scripts  (1)
     S:\\steamapps\\common\\Cyberpunk 2077\\r6\\scripts

  A.G.I.S. - PUBLICNET                                        <DIR>       2026-03-17 13:49

==== bin/x64/plugins/cyber_engine_tweaks/mods  (2)
     S:\\steamapps\\common\\Cyberpunk 2077\\bin\\x64\\plugins\\cyber_engine_tweaks\\mods

  NightShift                                                  <DIR>       2026-12-11 09:54
  entSpawner                                                  <DIR>       no mod files
"""


# wie beim Cyberpunk-Plugin: nur .archive in archive/pc/mod bekommt einen Zaehler
NUMBERED = inventory.numbering(["archive/pc/mod"], [".archive"])


def _inv() -> inventory.Inventory:
    inv = inventory.parse(INV)
    assert inv is not None
    return inv


def test_parse_reads_sections_filters_and_leftovers():
    inv = _inv()
    assert inv.captured == ts("2026-12-11 14:09:18")
    assert inv.filters["archive/pc/mod"] == {".archive", ".xl"}
    assert inv.filters["r6/scripts"] == set()
    assert "! hotscenes_add_on.xl" in inv.entries["archive/pc/mod"]
    assert "a.g.i.s. - publicnet" in inv.entries["r6/scripts"]
    # Die Zeilen vor dem ersten Abschnitt sind keine Eintraege
    assert "redgraph" not in {n for names in inv.entries.values() for n in names}
    assert inv.leftovers == ["mods/NCPDPPE", "bin/x64/plugins/cyber_engine_tweaks/mods/entSpawner"]


def test_parse_refuses_other_files():
    assert inventory.parse("") is None
    assert inventory.parse("irgendein Log\n[info] nichts\n") is None
    assert inventory.parse("Captured: 2026-12-11 14:09:18\nkeine Abschnitte\n") is None


def test_changed_layout_is_unreadable_instead_of_false_alarms():
    # Spalten mit Tabs: keine Zeile passt mehr -> die Zahlen der Abschnitte stimmen nicht
    assert inventory.parse(INV.replace("  ", "\t")) is None
    # ein Abschnittskopf in neuem Aufbau
    assert inventory.parse(INV.replace("==== r6/scripts  (1)", "==== r6/scripts [1 Eintrag]")) is None
    # ein unbekannter Abschnittskopf ohne Eintraege
    assert inventory.parse(INV.replace("==== r6/scripts  (1)", "==== Neu: Shader\n\n==== r6/scripts  (1)")) is None
    # ein Eintrag zu wenig
    assert inventory.parse(INV.replace("==== r6/scripts  (1)", "==== r6/scripts  (2)")) is None


def test_numbered_and_unnumbered_archives_arrive():
    files = {"NightShift": ["archive/pc/mod/NightShift.archive", "archive/pc/mod/NightShift.archive.xl",
                            "bin/x64/plugins/cyber_engine_tweaks/mods/NightShift/init.lua",
                            "readme.txt", "archive/pc/mod/info.txt"],
             # traegt selbst eine Zahl im Namen, Anvil hat keine davor gesetzt
             "Chain Halter": ["archive/pc/mod/00_cubfan82_chainhalter_ebb.archive"],
             "Hotscenes": ["archive/pc/mod/! hotscenes_add_on.xl"],
             "AGIS": ["r6/scripts/A.G.I.S. - PUBLICNET/main.reds"]}
    assert inventory.compare(_inv(), files, files, NUMBERED) == []
    # ohne Nummerier-Regel zaehlt der Zaehler nicht
    assert [a.mod for a in inventory.compare(_inv(), files, files)] == ["NightShift"]


def test_counter_is_only_ignored_where_anvil_numbers():
    inv = inventory.parse(INV.replace("  NightShift  ", "  01_Night  ")
                          .replace("NightShift.archive.xl ", "001_Late.archive.xl "))
    files = {"CET": ["bin/x64/plugins/cyber_engine_tweaks/mods/Night/init.lua"],
             "Xl": ["archive/pc/mod/Late.archive.xl"]}
    # CET-Ordner und .xl werden nie nummeriert: "01_Night" ist eine andere Mod
    assert [a.mod for a in inventory.compare(inv, files, files, NUMBERED)] == ["CET", "Xl"]


def test_missing_mod_and_partly_arrived_mod():
    files = {"Weg": ["archive/pc/mod/weg.archive", "r6/scripts/Weg/a.reds"],
             "Halb": ["archive/pc/mod/NightShift.archive", "archive/pc/mod/halb.archive"],
             "Aus": ["archive/pc/mod/aus.archive"]}
    got = inventory.compare(_inv(), files, ["Weg", "Halb"], NUMBERED)
    assert [(a.mod, a.none_arrived, a.missing) for a in got] == [
        ("Halb", False, ["archive/pc/mod/halb.archive"]),
        ("Weg", True, ["archive/pc/mod/weg.archive", "r6/scripts/Weg"]),
    ]


def test_files_acr_does_not_list_are_not_checked():
    files = {"Dll": ["bin/x64/plugins/cyber_engine_tweaks/fonts/x.ttf", "bin/x64/plugins/foo.dll"],
             "Tief": ["archive/pc/mod/unter/ordner.archive"],
             "Fremder Ordner": ["engine/config/platform/pc/x.ini", "r6/tweaks/x.yaml"]}
    # r6/tweaks hat in dieser Liste keinen Abschnitt -> nicht pruefbar
    assert inventory.compare(_inv(), files, files, NUMBERED) == []


def test_leftover_folders_of_running_mods_are_no_leftovers():
    # ACR zaehlt eine reine .json nicht als Mod-Datei
    files = {"Native Interactions": ["bin/x64/plugins/cyber_engine_tweaks/mods/entSpawner/data.json"],
             "Aus": ["mods/NCPDPPE/info.json"]}
    assert inventory.leftovers(_inv(), files, ["Native Interactions"]) == ["mods/NCPDPPE"]
    assert len(inventory.leftovers(_inv(), files, [])) == 2


def test_examples_are_short():
    a = inventory.Arrival("M", 5, ["a", "b", "c", "d", "e"])
    assert inventory.examples(a) == "a, b, c (+2)"


# ── Sichern ──────────────────────────────────────────────────────────

def _put_inventory(root: Path, captured: str) -> Path:
    d = root / inventory.ACR_FOLDER
    d.mkdir(parents=True, exist_ok=True)
    p = d / inventory.FILE_NAME
    p.write_text(INV.replace("2026-12-11 14:09:18.920", captured + ".000"))
    t = ts(captured)
    os.utime(p, (t, t))
    return p


def _r4log(root: Path, start: str, end: str) -> None:
    d = root / "red4ext" / "logs"
    d.mkdir(parents=True, exist_ok=True)
    stamp = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
    p = d / f"red4ext-{stamp:%Y-%m-%d-%H-%M-%S}.log"
    p.write_text(f"[{start}.000] [RED4ext] [info] RED4ext is starting\n"
                 f"[{end}.000] [RED4ext] [info] RED4ext has been shut down\n")
    t = ts(end)
    os.utime(p, (t, t))


def test_sync_keeps_the_list_of_its_own_start_only(tmp_path):
    root, base = tmp_path / "game", tmp_path / "inst" / archive.FOLDER
    _r4log(root, "2026-12-11 10:00:00", "2026-12-11 10:30:00")
    _r4log(root, "2026-12-11 14:09:15", "2026-12-11 14:40:00")
    _put_inventory(root, "2026-12-11 14:09:18")
    new = archive.sync(base, [root], None, running=False, now=ts("2026-12-11 15:00:00"))
    assert new == ["20261211-100000", "20261211-140915"]
    sdir = archive.sessions_dir(base)
    # die Liste von 14:09 gehoert nicht zum Spiel von 10:00
    assert not (sdir / "20261211-100000" / inventory.FILE_NAME).exists()
    # schon vom spaeteren Start ueberschrieben: ob ACR um 10:00 lief, weiss niemand
    assert json.loads((sdir / "20261211-100000" / "session.json").read_text())["inventory"] == ""
    assert (sdir / "20261211-140915" / inventory.FILE_NAME).is_file()
    loaded = {s.stamp: s for s in sessions.load_all(base)}
    assert loaded["20261211-140915"].inventory.captured == ts("2026-12-11 14:09:18")
    assert loaded["20261211-100000"].inventory is None
    assert loaded["20261211-100000"].inventory_state == ""
    assert loaded["20261211-140915"].inventory_state == "ok"


def test_older_list_means_acr_did_not_run(tmp_path):
    root, base = tmp_path / "game", tmp_path / "inst" / archive.FOLDER
    _put_inventory(root, "2026-12-11 09:00:00")
    _r4log(root, "2026-12-11 14:09:15", "2026-12-11 14:40:00")
    archive.sync(base, [root], None, running=False, now=ts("2026-12-11 15:00:00"))
    assert sessions.load_all(base)[0].inventory_state == "none"


def test_failed_copy_is_unknown_not_acr_off(tmp_path, monkeypatch):
    root, base = tmp_path / "game", tmp_path / "inst" / archive.FOLDER
    _r4log(root, "2026-12-11 14:09:15", "2026-12-11 14:40:00")
    _put_inventory(root, "2026-12-11 14:09:18")

    def broken(*_a, **_k):
        raise OSError("voll")
    monkeypatch.setattr(archive.shutil, "copy2", broken)
    archive.sync(base, [root], None, running=False, now=ts("2026-12-11 15:00:00"))
    assert sessions.load_all(base)[0].inventory_state == ""


def test_half_copied_list_is_removed(tmp_path, monkeypatch):
    root, base = tmp_path / "game", tmp_path / "inst" / archive.FOLDER
    _r4log(root, "2026-12-11 14:09:15", "2026-12-11 14:40:00")
    _put_inventory(root, "2026-12-11 14:09:18")
    real = archive.shutil.copy2

    def half(src, dst, *a, **k):
        if Path(dst).name != inventory.FILE_NAME:
            return real(src, dst, *a, **k)
        Path(dst).write_text(Path(src).read_text()[:300])
        raise OSError("Platte voll")
    monkeypatch.setattr(archive.shutil, "copy2", half)
    archive.sync(base, [root], None, running=False, now=ts("2026-12-11 15:00:00"))
    s = sessions.load_all(base)[0]
    assert s.inventory is None and s.inventory_state == ""


def test_unreadable_list_of_this_session_is_noted(tmp_path):
    root, base = tmp_path / "game", tmp_path / "inst" / archive.FOLDER
    _r4log(root, "2026-12-11 14:09:15", "2026-12-11 14:40:00")
    p = _put_inventory(root, "2026-12-11 14:09:18")
    p.write_text("ACR v9 – ganz anderer Aufbau\n")
    t = ts("2026-12-11 14:09:20")
    os.utime(p, (t, t))
    archive.sync(base, [root], None, running=False, now=ts("2026-12-11 15:00:00"))
    s = sessions.load_all(base)[0]
    assert s.inventory is None and s.inventory_state == "unreadable"


# ── Auswerten ────────────────────────────────────────────────────────

def _session(active, inv, state=None) -> Session:
    s = Session("20261211-140915", ts("2026-12-11 14:09:15"), ts("2026-12-11 14:40:00"), CLEAN)
    s.active_mods = active
    s.profile = "Default"
    s.inventory = inv
    s.inventory_state = state if state is not None else ("ok" if inv is not None else "none")
    return s


def _run(sess, files, acr=True, installed=None):
    installed = installed or {}
    mods = [analysis.ModInfo(n, True, "1", installed.get(n, 0), False) for n in files]
    return analysis.Analyzer(sess, ModLocator(files), mods, now=ts("2026-12-12 12:00:00"),
                             acr_installed=acr, arrival_files=files, numbered=NUMBERED).run()


def test_health_and_flags_name_the_mod_that_did_not_arrive():
    files = {"Weg": ["archive/pc/mod/weg.archive"],
             "Halb": ["archive/pc/mod/NightShift.archive", "archive/pc/mod/halb.archive"],
             "Da": ["archive/pc/mod/NightShift.archive.xl"]}
    res = _run([_session(sorted(files), _inv())], files)
    keys = {(f.title.key, f.mod) for f in res.health}
    assert ("crash.health.not_arrived.title", "Weg") in keys
    assert ("crash.health.partly_arrived.title", "Halb") in keys
    assert not any(f.mod == "Da" for f in res.health)
    assert res.mod_flags["Weg"] == {analysis.FLAG_NOT_ARRIVED}
    assert res.mod_flags["Halb"] == {analysis.FLAG_PARTLY}
    assert "Da" not in res.mod_flags
    leftovers = [f for f in res.health if f.title.key == "crash.health.leftovers.title"]
    assert leftovers and leftovers[0].title.kwargs()["count"] == 2


def test_mods_installed_after_the_start_and_own_target_mods_are_skipped():
    files = {"Neu": ["archive/pc/mod/neu.archive"], "Woanders": ["archive/pc/mod/woanders.archive"],
             "Weg": ["archive/pc/mod/weg.archive"]}
    s = _session(sorted(files), _inv())
    s.own_target = ["Woanders"]
    res = _run([s], files, installed={"Neu": ts("2026-12-11 15:54:00"), "Weg": ts("2026-12-01 10:00:00")})
    assert {f.mod for f in res.health if f.mod} == {"Weg"}


def test_install_time_of_a_mod_outside_the_open_list_counts_too():
    files = {"Nur gespielt": ["archive/pc/mod/neu.archive"]}
    s = _session(sorted(files), _inv())
    res = analysis.Analyzer([s], ModLocator(files), [], now=ts("2026-12-12 12:00:00"), acr_installed=True,
                            arrival_files=files, numbered=NUMBERED,
                            install_times={"Nur gespielt": ts("2026-12-11 15:54:00")}).run()
    assert not any(f.mod for f in res.health)


def test_only_what_was_on_at_the_start_counts():
    files = {"Weg": ["archive/pc/mod/weg.archive"]}
    res = _run([_session([], _inv())], files)   # beim Start aus, heute an
    assert not any(f.title.key.startswith("crash.health.not_arrived") for f in res.health)
    assert "Weg" not in res.mod_flags


def test_many_missing_mods_are_grouped():
    files = {f"Mod{i:02d}": [f"archive/pc/mod/m{i}.archive"] for i in range(14)}
    res = _run([_session(sorted(files), _inv())], files)
    single = [f for f in res.health if f.title.key == "crash.health.not_arrived.title"]
    more = [f for f in res.health if f.title.key == "crash.health.not_arrived_more.title"]
    assert len(single) == analysis.ARRIVAL_SHOWN
    assert more and more[0].title.kwargs()["count"] == 4 and more[0].level == "medium"
    # markiert werden trotzdem alle
    assert sum(1 for f in res.mod_flags.values() if analysis.FLAG_NOT_ARRIVED in f) == 14


def test_group_of_only_partly_arrived_mods_is_low():
    files = {f"Mod{i:02d}": [f"archive/pc/mod/m{i}.archive", "r6/scripts/A.G.I.S. - PUBLICNET/x.reds"]
             for i in range(14)}
    res = _run([_session(sorted(files), _inv())], files)
    more = [f for f in res.health if f.title.key == "crash.health.not_arrived_more.title"]
    assert more and more[0].level == "low"


def test_group_points_to_the_mods_page_only_with_listed_mods():
    files = {f"Mod{i:02d}": [f"archive/pc/mod/m{i}.archive"] for i in range(12)}
    s = _session(sorted(files), _inv())
    nobody = analysis.Analyzer([s], ModLocator({}), [], now=ts("2026-12-12 12:00:00"), acr_installed=True,
                               arrival_files=files, numbered=NUMBERED).run()
    more = [f for f in nobody.health if f.title.key == "crash.health.not_arrived_more.title"]
    assert more and more[0].target == ""
    listed = _run([s], files)
    more = [f for f in listed.health if f.title.key == "crash.health.not_arrived_more.title"]
    assert more[0].target == "mods"


def test_missing_list_is_said_only_when_acr_is_installed():
    files = {"Weg": ["archive/pc/mod/weg.archive"]}
    with_acr = _run([_session(["Weg"], None)], files, acr=True)
    hint = [f for f in with_acr.health if f.title.key == "crash.health.no_inventory.title"]
    assert hint and hint[0].body.kwargs()["profile"] == "Default"
    without = _run([_session(["Weg"], None)], files, acr=False)
    assert not any(f.title.key == "crash.health.no_inventory.title" for f in without.health)
    # vor dieser Pruefung gesichert: weiss niemand, ob es eine Liste gab
    old = _run([_session(["Weg"], None, state="")], files, acr=True)
    assert not any("inventory" in f.title.key for f in old.health)
    bad = _run([_session(["Weg"], None, state="unreadable")], files, acr=True)
    assert [f.title.key for f in bad.health if "inventory" in f.title.key] == [
        "crash.health.inventory_unreadable.title"]


def test_game_not_started_by_anvil_is_not_checked():
    files = {"Weg": ["archive/pc/mod/weg.archive"]}
    res = _run([_session(None, _inv())], files)
    assert not any("arrived" in f.title.key or "inventory" in f.title.key for f in res.health)
