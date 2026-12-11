"""Absturz-Hilfe-Fenster: alle Seiten bauen sich auf, Halbieren-Seite folgt dem Stand."""

from __future__ import annotations

import time

from anvil.core.crash import analysis, bisect
from anvil.core.crash.locate import ModLocator
from anvil.core.crash.model import CLEAN, CRASH, LogLine, Session, Vram
from anvil.dialogs._crash_help_window.page_settings import build_report
from anvil.dialogs.crash_help_window import PAGES, CrashHelpWindow

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(autouse=True)
def _app():
    return QApplication.instance() or QApplication([])


def _result():
    now = time.time()
    sess = []
    for i in range(3):
        s = Session(f"2026121{i}-100000", now - 9000 + i * 2000, now - 8000 + i * 2000, CLEAN)
        s.lines = [LogLine(s.start + 10, "r6/logs/mods/a.log", "error", "laut", "a|laut")]
        sess.append(s)
    c = Session("20261213-100000", now - 1000, now - 400, CRASH)
    c.lines = [LogLine(c.end - 3, "r6/logs/mods/a.log", "error", "neu kaputt", "a|neu")]
    c.vram = Vram(23000, 15000, 24000, 20)
    sess.append(c)
    loc = ModLocator({"A": ["r6/scripts/a/a.reds"]}, {})
    mods = [analysis.ModInfo("A", True, "1", 0, False), analysis.ModInfo("B", True, "1", 0, False)]
    return analysis.Analyzer(sess, loc, mods, now=now).run()


ROWS = [dict(name=n, label=n, version="1", enabled=True, install_ts=0, framework=False,
             foreign=False, shared=False) for n in ("A", "B", "C")]


class _Provider:
    def __init__(self):
        self.instance_path = None
        self.state = None
        self.shown = []
        self.result = _result()

    def base(self):
        return None

    def profile_name(self):
        return "Vanilla"

    def in_default(self):
        return False

    def game_name(self):
        return "Cyberpunk 2077"

    def scan(self, callback):
        callback(self.result)
        return True

    def mods(self):
        return ROWS

    def settings(self):
        return {"auto_archive": True, "vram": False}

    def save_settings(self, values):
        self.saved = values

    def archive_info(self):
        return (1, 3, 2048)

    def open_archive_folder(self):
        pass

    def open_session_folder(self, stamp):
        pass

    def open_nexus(self, target):
        self.shown.append(target)

    def show_mod(self, name):
        self.shown.append(name)

    def bisect_state(self):
        return self.state

    def bisect_start(self, pinned):
        return ""

    def bisect_record(self, crashed, session=""):
        return ""

    def bisect_undo(self):
        return ""

    def bisect_stop(self, keep_culprit_off=False):
        return ""

    def bisect_mismatches(self):
        return []


def test_window_builds_every_page():
    prov = _Provider()
    win = CrashHelpWindow(prov)
    win.refresh()
    assert win._result is prov.result
    for key in PAGES:
        win.go(key)
        assert win.stack.currentWidget() is win.pages[key]
    diag = prov.result.diagnoses["20261213-100000"]
    assert diag.suspects == ["A"]
    assert win._nav_rows["diagnosis"].count.text() == "1"
    win.go("nexus:34403")
    assert prov.shown == ["nexus:34403"]
    win.close()


def _buttons(page):
    from PySide6.QtWidgets import QPushButton
    return [b.text() for b in page.findChildren(QPushButton)]


def test_bisect_page_follows_state():
    from anvil.core.translator import tr
    prov = _Provider()
    win = CrashHelpWindow(prov)
    win.refresh()
    page = win.pages["bisect"]
    assert tr("crash.bisect.start") in _buttons(page)
    st = bisect.start("Vanilla", [(r["name"], True) for r in ROWS], [], set(), now=time.time())
    bisect.next_round(st)
    prov.state = st
    win.reload_mods()
    got = _buttons(page)
    assert tr("crash.bisect.answer_crash") in got and tr("crash.bisect.start") not in got
    st.culprit = "A"
    win.reload_mods()
    assert tr("crash.bisect.finish_keep_off", mod="A") in _buttons(page)
    st.suspects = ["A"]
    bisect.remove_mod(st, "A")   # gefundene Mod gelöscht
    win.reload_mods()
    got = _buttons(page)
    assert tr("crash.bisect.finish_restore") in got
    assert not any("?" in b for b in got)
    # zwei Verdächtige übrig, einer gelöscht: der andere ist NICHT „gefunden“
    st2 = bisect.start("Vanilla", [(r["name"], True) for r in ROWS], [], set(), now=time.time())
    st2.suspects = ["A", "B"]
    bisect.next_round(st2)
    bisect.remove_mod(st2, "A")
    prov.state = st2
    win.reload_mods()
    got = _buttons(page)
    assert tr("crash.bisect.finish_restore") in got
    assert tr("crash.bisect.finish_keep_off", mod="B") not in got
    from PySide6.QtWidgets import QLabel
    texts = [w.text() for w in page.findChildren(QLabel)]
    texts = [x.upper() for x in texts]   # Kartentitel stehen in Großbuchstaben
    assert tr("crash.bisect.found").upper() not in texts and tr("crash.bisect.gone_title").upper() in texts
    win.close()


def test_report_text_names_the_suspect():
    from anvil.core.translator import tr
    res = _result()
    text = build_report(res, ROWS, {"Spiel": "Cyberpunk 2077"})
    assert "Spiel: Cyberpunk 2077" in text
    assert tr("crash.diag.suspects", mods="A") in text
    assert "neu kaputt" in text
    assert build_report(None, ROWS, {}) == ""


def test_show_mod_button_only_for_known_mods():
    from anvil.core.crash.model import Finding, Text
    from anvil.core.translator import tr
    prov = _Provider()
    prov.result.health = [Finding("high", Text.of("crash.health.acr.title"), Text.of("crash.health.acr.body"),
                                  mod="Codeware"),
                          Finding("high", Text.of("crash.health.acr.title"), Text.of("crash.health.acr.body"),
                                  mod="A")]
    win = CrashHelpWindow(prov)
    win.refresh()
    assert _buttons(win.pages["health"]).count(tr("crash.target.show_mod")) == 1
    win.close()


def test_menu_entry_visible_for_cyberpunk(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
import json
from pathlib import Path
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / "Cyberpunk2077.exe").write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
im.create_instance(plugin, "Test")
im.set_current_instance("Test")
fenster.switch_instance("Test")
app.processEvents()
ergebnis["sichtbar"] = [a.isVisible() for a in fenster._crash_help_actions]
""")
    assert ergebnis["sichtbar"] and all(ergebnis["sichtbar"])
