"""Dunkle Cyberpunk-Farbpaare und Knöpfe, deren fette Schrift nicht abgeschnitten wird."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QApplication, QPushButton

from anvil.styles import dark_theme
from anvil.styles.dark_theme import MODERN_CYBER_PAIRS, MODERN_THEME_CYBER as CYBER

SPRACHEN = ("de", "en", "es", "fr", "it", "pt", "ru")
LOCALES = Path(__file__).parents[1] / "anvil" / "locales"
# matt: Nacht, Glut, Tiefsee und seit 12.12. die matten Schwestern der leuchtenden
DUNKEL = ("night", "classic_m", "matrix_m", "blood_m", "violet_m", "ember", "deepsea")
ALT = {
    "neon": ("#00e5ff", "#ff2bd6"),
    "classic": ("#fcee0a", "#00e5ff"),
    "matrix": ("#39ff6a", "#00e5ff"),
    "blood": ("#ff2a4f", "#00e5ff"),
    "violet": ("#b26bff", "#00e5ff"),
    "night": ("#1a9aa6", "#d257aa"),
    "ember": ("#d9762b", "#1d96a2"),
    "deepsea": ("#5585e8", "#1a9a8a"),
}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _hell(farbe: str) -> float:
    def kanal(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(farbe[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * kanal(r) + 0.7152 * kanal(g) + 0.0722 * kanal(b)


# ── Farbpaare ──────────────────────────────────────────────────────

def test_matte_paare_dazu_alte_unveraendert():
    for key, werte in ALT.items():
        assert MODERN_CYBER_PAIRS[key] == werte
    assert dark_theme.MODERN_CYBER_DARK_PAIRS == DUNKEL


@pytest.mark.parametrize("paar", DUNKEL)
def test_dunkle_paare_sind_dunkler_und_lesbar(paar):
    haupt, zweit = MODERN_CYBER_PAIRS[paar]
    # deutlich gedämpfter als Neon/Klassisch/Matrix
    assert _hell(haupt) < 0.3
    assert _hell(zweit) < 0.3
    # Akzentschrift auf dem Hintergrund und dunkle Schrift auf Akzentflächen bleiben lesbar
    bg = dark_theme.MODERN_BASE[CYBER]["bg"]
    assert dark_theme._contrast(haupt, bg) >= 4.5
    assert dark_theme._contrast(haupt, "#0f1113") >= 4.5
    # die Zweitfarbe ist im Cyberpunk auch Schriftfarbe (Abbrechen, Mini-Überschriften)
    assert dark_theme._contrast(zweit, bg) >= 4.5
    # auch auf den leicht getönten Flächen (gewählte Knöpfe, Mod installieren; Menüs auf panel)
    panel = dark_theme.MODERN_BASE[CYBER]["panel"]
    for farbe in (haupt, zweit):
        for grund in (bg, panel):
            flaeche = dark_theme._mix(grund, farbe, 0.14)
            assert dark_theme._contrast(farbe, flaeche) >= 4.5, (farbe, grund)


@pytest.mark.parametrize("paar", DUNKEL)
def test_dunkles_paar_wird_geladen(paar):
    qss = dark_theme.load_theme(CYBER, pair=paar)
    assert "{{" not in qss
    assert dark_theme.theme_color("accent") == MODERN_CYBER_PAIRS[paar][0]
    assert dark_theme.theme_color("accent2") == MODERN_CYBER_PAIRS[paar][1]


def test_pair_pref_kennt_dunkle_paare(tmp_path):
    s = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.setValue("style/cyber_pair", "ember")
    assert dark_theme.pair_pref(s) == "ember"


def test_namen_in_allen_sprachen():
    for sprache in SPRACHEN:
        daten = json.loads((LOCALES / f"{sprache}.json").read_text(encoding="utf-8"))
        for key in MODERN_CYBER_PAIRS:
            name = dark_theme.pair_label_key(key)
            assert daten["settings"].get(f"pair_{name}"), f"{sprache}: pair_{name}"


# ── Einstellungsdialog ─────────────────────────────────────────────

class _InstanceManager:
    def __init__(self, root: Path):
        self._root = root
        (root / "Test").mkdir(parents=True, exist_ok=True)

    def current_instance(self):
        return "Test"

    def load_instance(self, _name):
        return {}

    def save_instance(self, _name, _data):
        pass

    def instances_path(self):
        return self._root


@pytest.fixture
def dialog(app, monkeypatch, tmp_path):
    from anvil.widgets.settings_dialog import SettingsDialog
    pfad = tmp_path / "settings.ini"
    monkeypatch.setattr(SettingsDialog, "_settings", staticmethod(
        lambda: QSettings(str(pfad), QSettings.Format.IniFormat)))
    monkeypatch.setattr(SettingsDialog, "load_api_key", staticmethod(lambda: ""))
    monkeypatch.setattr("anvil.core.overlay_deployer.environment_problems",
                        lambda _u, _g: [])
    vorher = app.styleSheet()
    # Wie bei Marc: Dunkel, Violett, Komfortabel — mit dem echten Design-QSS
    einst = QSettings(str(pfad), QSettings.Format.IniFormat)
    einst.setValue("style/accent", "violet")
    einst.setValue("style/density", "comfy")
    einst.sync()
    dark_theme.apply_theme(app, dark_theme.MODERN_THEME_DARK,
                           accent="violet", density="comfy")
    dlg = SettingsDialog(instance_manager=_InstanceManager(tmp_path / "inst"))
    yield dlg
    dlg.deleteLater()
    app.setStyleSheet(vorher)


def _platz_fuer_fett(btn: QPushButton) -> int:
    """So breit muss der Knopf sein, damit sein Text auch fett ganz hineinpasst."""
    text = btn.text()
    normal = QFontMetrics(btn.font()).horizontalAdvance(text)
    fett_font = QFont(btn.font())
    fett_font.setWeight(QFont.Weight.Bold)
    fett = QFontMetrics(fett_font).horizontalAdvance(text)
    return QPushButton.sizeHint(btn).width() - normal + fett


def _alle_knoepfe(dlg):
    return [*dlg._accent_buttons.values(), *dlg._pair_buttons.values(),
            *dlg._density_buttons.values()]


def _style_reiter(dlg, app):
    from anvil.core.translator import tr
    dlg.resize(1000, 600)
    dlg.show()
    for i in range(dlg._tabs.count()):
        if dlg._tabs.tabText(i) == tr("settings.tab_style"):
            dlg._tabs.setCurrentIndex(i)
    app.processEvents()


def test_knoepfe_planen_platz_fuer_fette_schrift_ein(app):
    """Bei normaler Grundschrift (wie bei Marc) muss der Knopf trotzdem so
    breit werden, dass der fette Text im gewählten Zustand hineinpasst."""
    from anvil.widgets._settings_dialog.style import _BoldSafeButton
    for text in ("Komfortabel", " Violett", "Кроваво-красный"):
        btn = _BoldSafeButton(text)
        f = QFont(btn.font())
        f.setWeight(QFont.Weight.Normal)
        f.setPixelSize(13)
        btn.setFont(f)
        assert btn.sizeHint().width() >= _platz_fuer_fett(btn), text
        assert btn.minimumSizeHint().width() >= (
            QPushButton.minimumSizeHint(btn).width()
            + _platz_fuer_fett(btn) - QPushButton.sizeHint(btn).width()), text


def test_alle_wahlknoepfe_planen_fett_ein(dialog):
    from anvil.widgets._settings_dialog.style import _BoldSafeButton
    for btn in _alle_knoepfe(dialog):
        assert isinstance(btn, _BoldSafeButton), btn.text()


def test_fette_schrift_passt_in_jeden_knopf(dialog, app):
    """Im echten Dialog: jeder sichtbare Knopf ist so breit, dass sein Text
    auch fett ganz hineinpasst."""
    _style_reiter(dialog, app)
    # Der Knopf misst mit normaler Schrift, sonst könnte der Test den Fehler nicht sehen
    knopf = dialog._density_buttons["comfy"]
    assert _platz_fuer_fett(knopf) > QPushButton.sizeHint(knopf).width()
    for design in (dialog._btn_design_dark, dialog._btn_design_cyber):
        design.click()
        dialog._preview_theme()
        app.processEvents()
        sichtbar = [b for b in _alle_knoepfe(dialog) if b.isVisible()]
        assert sichtbar
        for btn in sichtbar:
            assert btn.width() >= _platz_fuer_fett(btn), btn.text()


def test_knopf_bleibt_breit_wenn_er_gewaehlt_wird(dialog, app):
    _style_reiter(dialog, app)
    btn = dialog._density_buttons["comfy"]
    dialog._density_buttons["compact"].click()
    app.processEvents()
    breite = btn.width()
    btn.click()
    app.processEvents()
    assert btn.width() == breite


def test_dunkle_paare_in_eigener_zeile(dialog, app):
    _style_reiter(dialog, app)
    dialog._btn_design_cyber.click()
    dialog._preview_theme()
    app.processEvents()
    hell_y = {dialog._pair_buttons[k].y() for k in dark_theme.MODERN_CYBER_BRIGHT_PAIRS}
    dunkel_y = {dialog._pair_buttons[k].y() for k in DUNKEL}
    assert len(hell_y) == 1 and len(dunkel_y) == 1
    assert dunkel_y.pop() > hell_y.pop()


def test_dunkles_paar_wird_gespeichert(dialog):
    dialog._btn_design_cyber.click()
    dialog._pair_buttons["deepsea"].click()
    assert dialog._pair_buttons["deepsea"].isChecked()
    assert not dialog._pair_buttons["neon"].isChecked()
    dialog.accept()
    assert dialog._settings().value("style/cyber_pair") == "deepsea"
