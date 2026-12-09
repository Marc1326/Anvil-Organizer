"""Fenster (Dialoge) haben 14 px Schrift, das Hauptfenster bleibt bei 12 px.

Dazu: Links in der Akzentfarbe, „&“ im ReShade-Reiter sichtbar, der
Menüpunkt „Ausführbare Programme“ öffnet den echten Editor.
"""

from __future__ import annotations

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMainWindow, QPushButton

from anvil.styles import dark_theme, layout_mode
from anvil.styles.dark_theme import (MODERN_THEME_CYBER, MODERN_THEME_DARK,
                                     MODERN_THEME_LIGHT)

DESIGNS = [MODERN_THEME_DARK, MODERN_THEME_LIGHT, MODERN_THEME_CYBER]


@pytest.fixture
def app():
    a = QApplication.instance() or QApplication([])
    yield a
    a.setStyleSheet("")
    a.setPalette(a.style().standardPalette())


def _schrift(app, design, eltern_klasse, kind_klasse=QLabel):
    layout_mode.set_active_layout(layout_mode.layout_for_theme(design))
    dark_theme.apply_theme(app, design, pair="night")
    eltern = eltern_klasse()
    kind = kind_klasse("x", eltern)
    eltern.show()
    app.processEvents()
    try:
        return kind.font().pixelSize()
    finally:
        eltern.close()


@pytest.mark.parametrize("design", DESIGNS)
def test_fenster_haben_14px(app, design):
    assert _schrift(app, design, QDialog) == 14
    assert _schrift(app, design, QDialog, QPushButton) == 14


@pytest.mark.parametrize("design", DESIGNS)
def test_hauptfenster_bleibt_12px(app, design):
    assert _schrift(app, design, QMainWindow) == 12


@pytest.mark.parametrize("design", DESIGNS)
def test_rechtsklick_menues_haben_14px(app, design):
    """Menüs im Hauptfenster (Rechtsklick, ☰, ?) wie die Fenster (Marc, 08.12.)."""
    from PySide6.QtWidgets import QMenu
    layout_mode.set_active_layout(layout_mode.layout_for_theme(design))
    dark_theme.apply_theme(app, design, pair="night")
    haupt = QMainWindow()
    menue = QMenu(haupt)
    unter = menue.addMenu("Alle Mods")
    unter.addAction("Erstelle Trenner…")
    # „Andere Kategorien“: Schalter als Knöpfe in einer QWidgetAction
    from PySide6.QtWidgets import QWidgetAction
    kat = menue.addMenu("Andere Kategorien")
    aktion = QWidgetAction(kat)
    knopf = QPushButton("Waffen")
    aktion.setDefaultWidget(knopf)
    kat.addAction(aktion)
    menue.popup(haupt.pos())
    kat.popup(haupt.pos())
    app.processEvents()
    try:
        assert menue.font().pixelSize() == 14
        assert unter.font().pixelSize() == 14
        assert knopf.font().pixelSize() == 14
        kat.close()
    finally:
        menue.close()
        haupt.close()


@pytest.mark.parametrize("design", DESIGNS)
def test_links_in_akzentfarbe(app, design):
    layout_mode.set_active_layout(layout_mode.layout_for_theme(design))
    dark_theme.apply_theme(app, design, pair="night")
    akzent = QColor(dark_theme.theme_color("accent"))
    assert app.palette().color(QPalette.ColorRole.Link) == akzent
    assert app.palette().color(QPalette.ColorRole.LinkVisited) == akzent


def test_keine_eigenen_schriftgroessen_in_den_einstellungen():
    """Sprach-Hinweis und Nexus-Protokoll stehen im Design, nicht im Code."""
    from pathlib import Path
    ordner = Path(__file__).resolve().parent.parent / "anvil" / "widgets" / "_settings_dialog"
    for datei in ("general.py", "nexus.py"):
        assert "font-size" not in (ordner / datei).read_text(encoding="utf-8"), datei


def test_reshade_reiter_zeigt_und_zeichen(app, tmp_path):
    """„Status & Installation“ – ohne Verdopplung wird „&“ zum Unterstrich."""
    from anvil.core.translator import Translator
    from anvil.dialogs.reshade_wizard import ReshadeWizard
    t = Translator.instance()
    vorher = t.current_language
    t.load("de")
    spiel = tmp_path / "Spiel" / "bin" / "x64"
    spiel.mkdir(parents=True)
    (spiel / "Spiel.exe").write_bytes(b"MZ")
    try:
        dlg = ReshadeWizard(tmp_path / "Spiel", "bin/x64/Spiel.exe", "Spiel")
        assert dlg._btn_status.text() == "Status && Installation"
        dlg.close()
    finally:
        t.load(vorher)


def test_menue_programme_oeffnet_echten_editor():
    from anvil._mainwindow import menus

    aufrufe = []

    class _Panel:
        def _on_edit_executables(self):
            aufrufe.append(True)

    meldungen = []

    class _Leiste:
        def showMessage(self, text, *_a):
            meldungen.append(text)

    class _Instanzen:
        name = "Cyberpunk 2077"

        def current_instance(self):
            return self.name

    class _Fenster:
        _game_panel = _Panel()
        instance_manager = _Instanzen()

        def statusBar(self):
            return _Leiste()

    fenster = _Fenster()
    menus._MenusMixin._on_menu_executables(fenster)
    assert aufrufe == [True]

    # Ohne Spiel: Hinweis statt Stille
    fenster.instance_manager.name = None
    menus._MenusMixin._on_menu_executables(fenster)
    assert aufrufe == [True] and len(meldungen) == 1


class _Bildschirm:
    def __init__(self, breite, hoehe):
        from PySide6.QtCore import QRect
        self._frei = QRect(0, 0, breite, hoehe)

    def availableGeometry(self):
        return self._frei


class _Eltern:
    def __init__(self, breite, hoehe):
        self._b = _Bildschirm(breite, hoehe)

    def screen(self):
        return self._b


@pytest.mark.parametrize("frei, erwartet", [
    ((1366, 724), (1320, 684)),     # 1366×768 mit Leiste
    ((1280, 800), (1240, 760)),     # Steam Deck
    ((2194, 1234), (1320, 820)),    # 4K bei 1,75
])
def test_feste_fenster_passen_auf_den_bildschirm(app, frei, erwartet):
    from anvil.core.ui_helpers import fixed_size_on_screen
    dlg = QDialog()
    fixed_size_on_screen(dlg, 1320, 820, _Eltern(*frei))
    assert (dlg.width(), dlg.height()) == erwartet
    assert dlg.minimumSize() == dlg.maximumSize()


def test_grosse_fenster_nutzen_die_anpassung():
    from pathlib import Path
    basis = Path(__file__).resolve().parent.parent / "anvil"
    for datei in ("widgets/settings_dialog.py", "dialogs/fomod_dialog.py",
                  "widgets/instance_manager_dialog.py"):
        text = (basis / datei).read_text(encoding="utf-8")
        assert "fixed_size_on_screen(self," in text, datei
        assert "self.setFixedSize(" not in text, datei


def test_links_ohne_feste_farbe():
    from pathlib import Path
    basis = Path(__file__).resolve().parent.parent / "anvil"
    for datei in ("widgets/_settings_dialog/plugins.py", "dialogs/_mod_detail_dialog/nexus.py"):
        text = (basis / datei).read_text(encoding="utf-8")
        assert "<a href" in text and "style=\"color" not in text and "style='color" not in text, datei


def test_kategorie_chip_zeigt_und_zeichen():
    from anvil.dialogs._mod_detail_dialog.categories import _chip_text
    assert _chip_text("Armor & Clothing") == "Armor && Clothing"
    assert _chip_text("★ Waffen") == "★ Waffen"


def test_kategorie_chips_im_mod_detail_zeigen_und_zeichen(app, tmp_path):
    from types import SimpleNamespace
    from anvil.dialogs._mod_detail_dialog.categories import _build_categories_tab

    class _Kategorien:
        _alle = {1: "Armor & Clothing", 2: "Waffen & Rüstung"}

        def all_categories(self):
            return [{"id": i, "name": n} for i, n in self._alle.items()]

        def get_name(self, cat_id):
            return self._alle.get(cat_id, "")

    eintrag = SimpleNamespace(category_ids=[1], primary_category=1)
    seite = _build_categories_tab(_Kategorien(), eintrag, tmp_path)
    texte = {i: c.text() for i, c in seite._chips.items()}
    assert texte[1] == "★ Armor && Clothing"     # Primär, nach dem Stil-Update
    assert texte[2] == "Waffen && Rüstung"         # nicht primär


@pytest.mark.parametrize("zentrieren", [False, True])
def test_eingabefenster_ist_560_breit(app, tmp_path, monkeypatch, zentrieren):
    """Auch mit „Dialoge zentrieren“ (adjustSize) bleibt es 560 breit."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QInputDialog, QWidget
    from anvil.core import ui_helpers

    monkeypatch.setenv("HOME", str(tmp_path))
    conf = tmp_path / ".config" / "AnvilOrganizer"
    conf.mkdir(parents=True)
    (conf / "AnvilOrganizer.conf").write_text(
        f"[Interface]\ncenter_dialogs={'true' if zentrieren else 'false'}\n", encoding="utf-8")
    eltern = QWidget()
    eltern.resize(1200, 800)
    eltern.show()
    breiten = []

    def zu():
        for w in QApplication.topLevelWidgets():
            if isinstance(w, QInputDialog) and w.isVisible():
                breiten.append(w.width())
                w.reject()

    QTimer.singleShot(50, zu)
    _text, ok = ui_helpers.get_text_input(eltern, "Trenner erstellen", "Name des Trenners:")
    eltern.close()
    assert not ok
    assert breiten and breiten[0] >= 560


def test_kategorien_im_rechtsklick_menue_zeigen_und_zeichen():
    from pathlib import Path
    from anvil._mainwindow.mod_context_menu import _menu_text
    assert _menu_text("Rüstung & Kleidung") == "Rüstung && Kleidung"
    ordner = Path(__file__).resolve().parent.parent / "anvil" / "_mainwindow"
    quelle = (ordner / "mod_context_menu.py").read_text(encoding="utf-8")
    verschieben = (ordner / "move_menu.py").read_text(encoding="utf-8")
    # Kategorie-, Mod-, Gruppen- und Trennernamen (10 Stellen), Profil- und
    # Trennernamen beim Verschieben (2 Stellen + Funktion)
    assert quelle.count("_menu_text(") == 10
    assert verschieben.count("_menu_text(") == 3
