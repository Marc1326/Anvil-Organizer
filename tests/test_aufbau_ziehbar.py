"""Aufbau nach Entwurf A: Kästen ziehbar, Größen bleiben gespeichert.

Vorher hieß das „Seitenleiste ziehbar“ (#112) — die Spiel-Seitenleiste
ist in die Kästen oben und links gewandert. Geblieben ist die Regel:
Griffe ziehbar, Filter-Panel-Griff fest, nichts klappt weg, und die
Größen überleben einen Neustart.

Jeder Test läuft in einem eigenen Prozess mit Temp-HOME, im Design Anvil
Cyberpunk (nur dort gibt es diesen Aufbau). Der gewohnte Aufbau steht in
test_seitenleiste_ziehbar.py.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import anvil.styles.dark_theme as dark_theme
from anvil.styles import layout_mode


@pytest.fixture
def hauptfenster_prozess(hauptfenster_prozess):
    """Der Aufbau mit Kästen gehört zum Design Anvil Cyberpunk."""
    def ausfuehren(code: str) -> dict:
        return hauptfenster_prozess(code, design="Anvil Cyberpunk")
    return ausfuehren


def test_kaesten_sitzen_an_ihrem_platz(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        ms, vs, ts = fenster._splitter, fenster._v_splitter, fenster._top_splitter
        gp = fenster._game_panel
        ergebnis["namen"] = [ms.objectName(), vs.objectName(), ts.objectName()]
        ergebnis["unten"] = [ms.widget(0) is fenster._profile_box,
                             ms.widget(2) is fenster._details_panel]
        ergebnis["oben"] = [ts.widget(0) is fenster._tabs_box,
                            ts.widget(1) is fenster._fw_box]
        ergebnis["reiter_im_kasten"] = gp._tabs.parent() is not None and fenster._tabs_box.isAncestorOf(gp._tabs)
        ergebnis["starten_links"] = fenster._profile_box.isAncestorOf(gp._start_btn)
        ergebnis["exe_links"] = fenster._profile_box.isAncestorOf(gp._exe_btn)
        ergebnis["frameworks_oben"] = fenster._fw_box.isAncestorOf(fenster._mod_list_view._fw_tree)
        ergebnis["presets_unter_liste"] = fenster._mod_list_view.isAncestorOf(
            fenster._mod_list_view._ps_tree)
        ergebnis["seitenleiste_weg"] = not gp.isVisible()
    """)
    assert ergebnis == {
        "namen": ["mainSplitter", "layoutVSplitter", "layoutTopSplitter"],
        "unten": [True, True], "oben": [True, True],
        "reiter_im_kasten": True, "starten_links": True, "exe_links": True,
        "frameworks_oben": True, "presets_unter_liste": True,
        "seitenleiste_weg": True,
    }


def test_griffe_frei_filter_griff_fest_nichts_klappt_weg(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        fenster.resize(1400, 900)
        fenster.show()
        app.processEvents()
        fenster._apply_splitter_locks()
        stand = {}
        for name, sp in (("ms", fenster._splitter), ("vs", fenster._v_splitter),
                         ("ts", fenster._top_splitter)):
            stand[name] = [sp.handleWidth(),
                           all(sp.handle(i).isEnabled() for i in range(1, sp.count())),
                           any(sp.isCollapsible(i) for i in range(sp.count()))]
        fs = fenster._filter_splitter
        stand["fs"] = [fs.handleWidth(), fs.handle(1).isEnabled()]
        ergebnis.update(stand)
    """)
    assert ergebnis == {"ms": [6, True, False], "vs": [6, True, False],
                        "ts": [6, True, False], "fs": [1, False]}


def test_mod_details_nie_schmaler_als_mindestbreite(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from anvil.widgets.mod_details_panel import DETAILS_MIN_WIDTH
        fenster.resize(1400, 900)
        fenster.show()
        app.processEvents()
        ms = fenster._splitter
        gesamt = sum(ms.sizes())
        ms.setSizes([260, gesamt - 260 - 50, 50])
        app.processEvents()
        ergebnis["breite"] = fenster._details_panel.width()
        ergebnis["min"] = DETAILS_MIN_WIDTH
    """)
    assert ergebnis["breite"] >= ergebnis["min"]


def test_vergroessern_waechst_nur_die_mod_liste(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        fenster.resize(1400, 900)
        fenster.show()
        app.processEvents()
        fenster._apply_splitter_locks()
        vorher = fenster._splitter.sizes()
        oben = fenster._v_splitter.sizes()[0]
        fenster.resize(1700, 1000)
        app.processEvents()
        nachher = fenster._splitter.sizes()
        ergebnis["profile"] = nachher[0] - vorher[0]
        ergebnis["details"] = nachher[2] - vorher[2]
        ergebnis["mitte"] = nachher[1] - vorher[1]
        ergebnis["oben"] = fenster._v_splitter.sizes()[0] - oben
    """)
    assert ergebnis["profile"] == 0 and ergebnis["details"] == 0
    assert ergebnis["oben"] == 0
    assert ergebnis["mitte"] == 300


def test_groessen_ueberleben_den_neustart(hauptfenster_prozess):
    erst = hauptfenster_prozess("""
        fenster.resize(1400, 900)
        fenster.show()
        app.processEvents()
        fenster._restore_ui_state()
        ms, vs, ts = fenster._splitter, fenster._v_splitter, fenster._top_splitter
        gesamt = sum(ms.sizes())
        ms.setSizes([300, gesamt - 300 - 420, 420])
        vs.setSizes([260, sum(vs.sizes()) - 260])
        ts.setSizes([500, sum(ts.sizes()) - 500])
        app.processEvents()
        ergebnis["ms"] = ms.sizes()
        ergebnis["vs"] = vs.sizes()
        ergebnis["ts"] = ts.sizes()
        fenster._save_ui_state()
        s = fenster._settings()
        ergebnis["keys"] = sorted(k for k in s.allKeys() if k.startswith("layout/"))
    """)
    assert erst["keys"] == ["layout/main_splitter", "layout/top_splitter",
                            "layout/v_splitter"]
    zweit = hauptfenster_prozess("""
        fenster.resize(1400, 900)
        fenster.show()
        app.processEvents()
        fenster._restore_ui_state()
        app.processEvents()
        ergebnis["ms"] = fenster._splitter.sizes()
        ergebnis["vs"] = fenster._v_splitter.sizes()
        ergebnis["ts"] = fenster._top_splitter.sizes()
    """)
    assert zweit["ms"] == erst["ms"]
    assert zweit["vs"] == erst["vs"]
    assert zweit["ts"] == erst["ts"]


def test_griffe_haben_qss_regeln_in_allen_designs():
    # Nach einem Live-Wechsel von Cyberpunk zu Dunkel/Hell bleibt der Aufbau
    # mit Kästen bis zum Neustart stehen — seine Regeln gelten in jedem Design
    layout_mode.set_active_layout(layout_mode.LAYOUT_BOXES)
    for theme in (dark_theme.MODERN_THEME_DARK, dark_theme.MODERN_THEME_LIGHT,
                  dark_theme.MODERN_THEME_CYBER):
        qss = dark_theme.load_theme(theme)
        assert "QSplitter#mainSplitter::handle:horizontal" in qss, theme
        assert "QSplitter#layoutVSplitter::handle:vertical" in qss, theme
        assert "#panelBox {" in qss, theme
        assert "#profileCard[active=\"true\"]" in qss, theme
    dark_theme.load_theme(dark_theme.MODERN_THEME_DARK)


# ── Testsuite ────────────────────────────────────────────────────────


_REST_TESTS = r"""
import os
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import Shiboken

app = QApplication.instance() or QApplication([])
REST = []
TIMER = []


def test_anlegen(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    w = QWidget()
    w.show()
    app.processEvents()
    w.close()
    w.deleteLater()
    app.processEvents()
    REST.append(w)
    # Nachzuegler: laeuft erst nach dem Test, wenn HOME wieder echt ist
    def spaet():
        TIMER.append(Shiboken.isValid(w))
        (Path.home() / "nachzuegler.txt").write_text("x")
    QTimer.singleShot(0, spaet)


def test_weg():
    assert TIMER == [True]              # erst die Timer, dann geloescht
    assert not Shiboken.isValid(REST[0])
    assert not (Path(os.environ["HOME"]) / "nachzuegler.txt").exists()
"""


def test_z1_suite_loescht_abgeraeumte_widgets(tmp_path):
    # Eigene kleine Pytest-Sitzung mit der echten conftest
    conftest = Path(__file__).with_name("conftest.py")
    (tmp_path / "conftest.py").write_text(conftest.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "test_rest.py").write_text(_REST_TESTS, encoding="utf-8")
    heim = tmp_path / "heim"
    heim.mkdir()
    env = dict(os.environ, HOME=str(heim), XDG_CONFIG_HOME=str(heim / ".config"),
               QT_QPA_PLATFORM="offscreen")
    env.pop("PYTEST_ADDOPTS", None)
    lauf = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         f"--basetemp={tmp_path / 'basis'}", "test_rest.py"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert lauf.returncode == 0, lauf.stdout[-3000:] + lauf.stderr[-2000:]
    assert "2 passed" in lauf.stdout
