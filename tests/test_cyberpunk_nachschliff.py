"""Cyberpunk-Design nachgeschliffen (Marc 06.12.2026).

1. Spielauswahl in der Mitte der ganzen Leiste, Knopf kürzer.
2. Kein Pink auf Knöpfen: Ist die Zweitfarbe eines Paars pink, tragen die
   Zweitknöpfe die Hauptfarbe.
Dunkel und Hell bleiben, wie sie sind.
"""

from __future__ import annotations

import re

import pytest
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QWidget

from anvil.styles import dark_theme
from anvil.styles.dark_theme import (
    MODERN_CYBER_PAIRS,
    MODERN_THEME_CYBER as CYBER,
    MODERN_THEME_DARK,
    MODERN_THEME_LIGHT,
)

PINK = ("neon", "night")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _design_zurueck():
    from anvil.styles import layout_mode
    vorher = layout_mode.active_layout()
    # Cyberpunk hat den Aufbau mit Kästen (Knöpfe über der Mod-Liste)
    layout_mode.set_active_layout(layout_mode.LAYOUT_BOXES)
    yield
    layout_mode.set_active_layout(vorher)
    dark_theme.load_theme(MODERN_THEME_DARK)


def _regeln(qss: str, selektor: str) -> list[str]:
    ohne = re.sub(r"/\*.*?\*/", "", qss, flags=re.S)
    return [rumpf for kopf, rumpf in re.findall(r"([^{}]+)\{([^}]*)\}", ohne)
            if selektor in (t.strip() for t in kopf.split(","))]


# ── 2. Kein Pink auf Knöpfen ───────────────────────────────────────

def test_pinke_paare_werden_erkannt():
    pink = {p for p, (_h, zweit) in MODERN_CYBER_PAIRS.items()
            if dark_theme._is_pink(zweit)}
    assert pink == set(PINK)


@pytest.mark.parametrize("paar", list(MODERN_CYBER_PAIRS))
def test_zweitknoepfe_nie_pink(paar):
    qss = dark_theme.load_theme(CYBER, pair=paar)
    haupt, zweit = MODERN_CYBER_PAIRS[paar]
    erwartet = haupt if paar in PINK else zweit
    assert dark_theme.theme_color("button2") == erwartet
    for selektor in ("#setCancelBtn", "#titleNotifBtn", "#titleThemeBtn",
                     "#filterResetBtn", "QMessageBox QPushButton",
                     "#modHeadBtn", "#modFilterBtn"):
        rumpf = " ".join(_regeln(qss, selektor)).lower()
        assert rumpf, selektor
        if paar in PINK:
            assert zweit.lower() not in rumpf, (paar, selektor)
        assert erwartet.lower() in rumpf, (paar, selektor)


def test_mini_ueberschrift_behaelt_zweitfarbe():
    qss = dark_theme.load_theme(CYBER, pair="night")
    rumpf = " ".join(_regeln(qss, "#sectionMiniHeader")).lower()
    assert MODERN_CYBER_PAIRS["night"][1] in rumpf


@pytest.mark.parametrize("design", [MODERN_THEME_DARK, MODERN_THEME_LIGHT])
def test_dunkel_und_hell_ohne_knopffarbe(design):
    dark_theme.load_theme(design)
    assert dark_theme.theme_color("button2", "") == ""


# ── 1. Spielauswahl in der Mitte, kürzer ───────────────────────────

class _Instanzen:
    def __init__(self, name="Cyberpunk 2077"):
        self.name = name

    def current_instance(self):
        return self.name

    def list_instances(self):
        return [{"name": self.name, "detected_store": "steam",
                 "selected_profile": "Default"}]

    def instances_path(self):
        return None


def _ohne_cover(monkeypatch):
    monkeypatch.setattr("anvil.widgets.instance_dropdown.instance_chip",
                        lambda *a, **k: QPixmap(32, 32))


def _leiste(app, design, breite=1600, name="Cyberpunk 2077"):
    """Werkzeugleiste wie im Aufbau mit Kästen (menus._build_title_widgets)."""
    from anvil.widgets import instance_dropdown as mod
    from anvil.widgets.toolbar import create_toolbar
    app.setStyleSheet(dark_theme.load_theme(design, pair="night"))
    fenster = QMainWindow()
    bar = create_toolbar(fenster, classic=False)
    fenster.addToolBar(bar)
    auswahl = mod.InstanceDropdown(_Instanzen(name), None)
    auswahl.set_normal_min_width(200)
    for act in bar.actions():
        w = bar.widgetForAction(act)
        if w is not None and w.objectName() == "toolbarSpacer":
            act.setVisible(False)
    bar.addWidget(mod.CenteredSlot(bar, auswahl))
    rechts = QLabel("Hell  Glocke  ?")
    bar.addWidget(rechts)
    fenster.resize(breite, 700)
    fenster.show()
    for _ in range(3):
        app.processEvents()
    return fenster, bar, auswahl, rechts


def _links(w: QWidget, bezug: QWidget) -> int:
    return w.mapTo(bezug, w.rect().topLeft()).x()


def test_cyberpunk_auswahl_in_der_mitte_der_leiste(app, monkeypatch):
    _ohne_cover(monkeypatch)
    fenster, bar, auswahl, _r = _leiste(app, CYBER)
    mitte = _links(auswahl, bar) + auswahl.width() / 2
    assert abs(mitte - bar.width() / 2) <= 2
    fenster.close()


def test_cyberpunk_auswahl_kuerzer(app, monkeypatch):
    _ohne_cover(monkeypatch)
    fenster, bar, auswahl, _r = _leiste(app, CYBER)
    assert auswahl.width() == auswahl.CYBER_WIDTH
    # vorher: Mindestbreite 200, sonst so breit wie „Steam · Profil: Default“
    lay = auswahl.layout()
    m = lay.contentsMargins()
    unten = auswahl._sub_lbl.fontMetrics().horizontalAdvance("Steam · Profil: Default")
    breit = max(200, m.left() + m.right() + 32 + 2 * lay.spacing()
                + auswahl._arrow.sizeHint().width() + unten)
    assert auswahl.CYBER_WIDTH < breit
    # Name und Profil passen ganz hinein, der Store steht im Tooltip
    assert auswahl._name_lbl.text() == "Cyberpunk 2077"
    assert not auswahl._sub_lbl.text().endswith("…")
    assert "Default" in auswahl._sub_lbl.text()
    assert "Steam" in auswahl.toolTip()
    fenster.close()


def test_cyberpunk_langer_name_gekuerzt(app, monkeypatch):
    _ohne_cover(monkeypatch)
    lang = "Ein sehr sehr langer Spielname, der nie hineinpasst"
    fenster, bar, auswahl, _r = _leiste(app, CYBER, name=lang)
    assert auswahl._name_lbl.text().endswith("…")
    assert auswahl.toolTip().startswith(lang)
    fenster.close()


def test_cyberpunk_schmales_fenster_ueberdeckt_nichts(app, monkeypatch):
    _ohne_cover(monkeypatch)
    fenster, bar, auswahl, rechts = _leiste(app, CYBER, breite=1000)
    links_knoepfe = max(
        _links(w, bar) + w.width() for w in
        (bar.widgetForAction(a) for a in bar.actions() if a.isVisible())
        if w is not None and w.isVisible() and w is not rechts
        and not w.isAncestorOf(auswahl) and _links(w, bar) < bar.width() / 2)
    assert _links(auswahl, bar) >= links_knoepfe
    assert _links(auswahl, bar) + auswahl.width() <= _links(rechts, bar)
    fenster.close()


def test_dunkel_bleibt_breit(app, monkeypatch):
    _ohne_cover(monkeypatch)
    fenster, bar, auswahl, _r = _leiste(app, MODERN_THEME_DARK)
    assert auswahl.minimumWidth() == 200
    assert auswahl.maximumWidth() > 10000
    assert auswahl._sub_lbl.text().startswith("Steam")
    assert auswahl.toolTip() == ""
    fenster.close()


def test_designwechsel_stellt_breite_um(app, monkeypatch):
    _ohne_cover(monkeypatch)
    fenster, bar, auswahl, _r = _leiste(app, CYBER)
    dark_theme.load_theme(MODERN_THEME_DARK)
    auswahl.apply_theme_metrics()
    assert auswahl.minimumWidth() == 200 and auswahl.maximumWidth() > 10000
    dark_theme.load_theme(CYBER, pair="night")
    auswahl.apply_theme_metrics()
    assert auswahl.width() == auswahl.CYBER_WIDTH or auswahl.maximumWidth() == auswahl.CYBER_WIDTH
    fenster.close()
