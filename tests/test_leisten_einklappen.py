"""Leisten ACU-Presets/Kleiderschrank ziehen sich zugeklappt nach links zurück."""

import pathlib

import pytest
from PySide6.QtCore import QEvent, QPointF, QSettings, Qt
from PySide6.QtGui import QEnterEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

from anvil.widgets.collapsible_bar import (
    SLIDE_KEY, CollapsibleSectionBar, _MAX_HEIGHT, slide_enabled)

_app = QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def eigenes_home(tmp_path, monkeypatch):
    """Einstellungen nie ins echte Home schreiben."""
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: tmp_path))
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path))
    yield tmp_path


def _conf():
    return QSettings(str(pathlib.Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf"),
                     QSettings.Format.IniFormat)


@pytest.fixture
def leiste():
    # Andere Tests lassen ein App-Stylesheet stehen -- hier ohne starten
    vorher = _app.styleSheet()
    _app.setStyleSheet("")
    box = QWidget()
    lay = QVBoxLayout(box)
    ziel = QWidget()
    bar = CollapsibleSectionBar("Kleiderschrank", "testleiste", ziel,
                                container=box, default_collapsed=True, slide_left=True)
    knopf = QPushButton("Körper wählen")
    bar.add_tool(knopf)
    lay.addWidget(bar)
    lay.addWidget(ziel)
    box.resize(600, 200)
    box.show()
    bar._knopf = knopf
    yield bar
    box.close()
    _app.setStyleSheet(vorher)


def _fertig(bar):
    if bar._anim is not None and bar._anim.state() == bar._anim.State.Running:
        bar._anim.setCurrentTime(bar._anim.duration())


def _rein(bar):
    bar.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    _fertig(bar)


def _raus(bar):
    bar.leaveEvent(QEvent(QEvent.Type.Leave))
    _fertig(bar)


def _klick(bar):
    bar._press_y = 0
    bar._zieht = False
    ev = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(5, 5), QPointF(5, 5),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier)
    bar.mouseReleaseEvent(ev)


def test_zu_ist_schmal_nur_pfeil(leiste):
    assert leiste.maximumWidth() == leiste._stub_width() < 60
    assert leiste._label.text() == "▶"
    leiste.set_count(7)
    leiste.set_status("alles da")
    assert leiste._label.text() == "▶"


def test_hover_breit_und_zurueck(leiste):
    _rein(leiste)
    assert leiste.maximumWidth() == _MAX_HEIGHT
    assert "Kleiderschrank" in leiste._label.text()
    _raus(leiste)
    assert leiste.maximumWidth() == leiste._stub_width()


def test_schnell_rein_raus_eine_animation(leiste):
    for _ in range(20):
        leiste.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
        leiste.leaveEvent(QEvent(QEvent.Type.Leave))
    _fertig(leiste)
    assert leiste.maximumWidth() == leiste._stub_width()
    from PySide6.QtCore import QPropertyAnimation
    assert len(leiste.findChildren(QPropertyAnimation)) == 1


def test_klick_oeffnet_sofort_breit_und_knopf_nutzbar(leiste):
    _klick(leiste)
    assert not leiste.collapsed
    assert leiste.maximumWidth() == _MAX_HEIGHT  # ohne zu warten
    assert leiste._label.text().startswith("▼ Kleiderschrank")
    assert leiste._knopf.isVisible()
    _klick(leiste)
    _raus(leiste)
    assert leiste.collapsed
    assert leiste.maximumWidth() == leiste._stub_width()
    assert not leiste._knopf.isVisible()


def test_expand_ohne_hover_sofort_breit(leiste):
    leiste.expand()
    assert leiste.maximumWidth() == _MAX_HEIGHT


def test_einstellung_aus_ueber_dieselbe_datei(leiste):
    _conf().setValue(SLIDE_KEY, False)
    _conf().sync()
    assert slide_enabled() is False
    CollapsibleSectionBar.refresh_slide()
    assert leiste.maximumWidth() == _MAX_HEIGHT
    assert "Kleiderschrank" in leiste._label.text()
    _conf().setValue(SLIDE_KEY, True)
    _conf().sync()
    CollapsibleSectionBar.refresh_slide()
    assert leiste.maximumWidth() == leiste._stub_width()


def test_dialog_speichert_in_gelesene_datei():
    from anvil.widgets.settings_dialog import SettingsDialog
    s = SettingsDialog._settings()
    s.setValue(SLIDE_KEY, False)
    s.sync()
    assert slide_enabled() is False


def test_geloeschte_leiste_stoert_refresh_nicht():
    ziel = QWidget()
    bar = CollapsibleSectionBar("Weg", "testleiste3", ziel, default_collapsed=True, slide_left=True)
    import shiboken6
    shiboken6.delete(bar)
    CollapsibleSectionBar.refresh_slide()


def test_ohne_option_unveraendert():
    ziel = QWidget()
    bar = CollapsibleSectionBar("Frameworks", "testleiste2", ziel, default_collapsed=True)
    assert bar.maximumWidth() == _MAX_HEIGHT
    assert "Frameworks" in bar._label.text()


def test_breite_folgt_dem_theme(leiste):
    from anvil.styles.dark_theme import load_theme
    ohne = leiste._stub_width()
    leiste.window().setStyleSheet(load_theme("Anvil Cyberpunk"))
    _app.processEvents()
    assert leiste.maximumWidth() == leiste._stub_width()
    assert leiste._stub_width() > ohne


def test_ziehen_bleibt_breit_bis_loslassen(leiste):
    _rein(leiste)
    druck = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier)
    leiste.mousePressEvent(druck)
    zug = QMouseEvent(QEvent.Type.MouseMove, QPointF(5, -40), QPointF(5, -40),
                      Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                      Qt.KeyboardModifier.NoModifier)
    leiste.mouseMoveEvent(zug)
    _raus(leiste)
    assert leiste.maximumWidth() == _MAX_HEIGHT       # beim Ziehen nicht einfahren
    los = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(5, -40), QPointF(5, -40),
                      Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                      Qt.KeyboardModifier.NoModifier)
    leiste.mouseReleaseEvent(los)
    _fertig(leiste)
    assert leiste.collapsed
    assert leiste.maximumWidth() == leiste._stub_width()
