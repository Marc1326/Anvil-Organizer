"""Spielsperre als Glasschicht über der Mod-Liste."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget

from anvil.styles import dark_theme
from anvil.widgets.glass_lock import GlassLock, soften, veil_color

QApplication.instance() or QApplication([])


def _klick(widget: QWidget, knopf) -> None:
    ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                     knopf, knopf, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, ev)


def _paar():
    eltern = QWidget()
    eltern.resize(400, 300)
    liste = QWidget(eltern)
    liste.setGeometry(20, 30, 200, 150)
    glas = GlassLock(liste, eltern)
    return eltern, liste, glas


def test_deckt_die_liste_ab_und_folgt_ihr():
    eltern, liste, glas = _paar()
    eltern.show()
    glas.setVisible(True)
    assert glas.geometry() == liste.geometry()
    liste.setGeometry(10, 10, 300, 250)
    assert glas.geometry() == liste.geometry()
    glas.setVisible(False)
    eltern.close()


def test_nur_rechtsklick_entsperrt():
    eltern, _, glas = _paar()
    gemeldet = []
    glas.unlock_requested.connect(lambda: gemeldet.append(1))
    _klick(glas, Qt.MouseButton.LeftButton)
    assert gemeldet == []
    _klick(glas, Qt.MouseButton.RightButton)
    assert gemeldet == [1]
    eltern.close()


def test_weichzeichnen():
    eltern, _, glas = _paar()
    from PySide6.QtGui import QColor, QPixmap
    bild = QPixmap(40, 40)
    bild.fill(QColor("#ffffff"))
    assert soften(bild).size() == bild.size()
    eltern.close()


def test_cyberpunk_schleier_traegt_die_leuchtfarbe(monkeypatch):
    dunkel = dark_theme.modern_palette(dark_theme.MODERN_THEME_DARK)
    cyber = dark_theme.modern_palette(dark_theme.MODERN_THEME_CYBER)
    monkeypatch.setattr(dark_theme, "_current_palette", dunkel)
    assert veil_color().name() == dunkel["panel"]
    monkeypatch.setattr(dark_theme, "_current_palette", cyber)
    assert veil_color().name() != cyber["panel"]


def _hell(farbe) -> float:
    return 0.299 * farbe.red() + 0.587 * farbe.green() + 0.114 * farbe.blue()


def test_schleier_hell_auf_dunkel_dunkel_auf_hell(monkeypatch):
    from PySide6.QtGui import QColor
    for name, heller in ((dark_theme.MODERN_THEME_DARK, True),
                         (dark_theme.MODERN_THEME_LIGHT, False)):
        farben = dark_theme.modern_palette(name)
        monkeypatch.setattr(dark_theme, "_current_palette", farben)
        assert (_hell(veil_color()) > _hell(QColor(farben["bg"]))) is heller, name


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_im_hauptfenster(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess("""
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        fenster.resize(1200, 800)
        fenster.show()
        app.processEvents()
        glas = fenster._lock_overlay
        liste = fenster._mod_list_view
        fenster._lock_ui("Cyberpunk 2077")
        app.processEvents()
        ergebnis["sichtbar"] = glas.isVisible()
        oben_links = liste.mapTo(glas.parentWidget(), liste.rect().topLeft())
        ergebnis["deckt"] = (glas.pos() == oben_links and glas.size() == liste.size())
        ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                         Qt.MouseButton.RightButton, Qt.MouseButton.RightButton,
                         Qt.KeyboardModifier.NoModifier)
        app.sendEvent(glas, ev)
        app.processEvents()
        ergebnis["danach"] = glas.isVisible()
        ergebnis["frei"] = fenster._toolbar.isEnabled()
    """, design=design)
    assert ergebnis == {"sichtbar": True, "deckt": True,
                        "danach": False, "frei": True}


def test_groessenaenderung_nimmt_nur_einmal_neu_auf(monkeypatch):
    import time
    eltern, liste, glas = _paar()
    eltern.show()
    glas.setVisible(True)
    aufnahmen = []
    echt = GlassLock._capture
    monkeypatch.setattr(GlassLock, "_capture",
                        lambda self: (aufnahmen.append(1), echt(self)))
    for breite in (210, 230, 260):
        liste.resize(breite, 160)
        liste.move(liste.x() + 1, liste.y())
    assert glas.geometry() == liste.geometry()     # Lage sofort
    assert aufnahmen == []                          # Bild noch nicht
    ende = time.monotonic() + 1.0
    while time.monotonic() < ende and not aufnahmen:
        QApplication.processEvents()
    assert aufnahmen == [1]
    # Nur verschoben, gleiche Größe: kein neues Bild
    liste.move(5, 5)
    ende = time.monotonic() + 0.4
    while time.monotonic() < ende:
        QApplication.processEvents()
    assert aufnahmen == [1]
    glas.setVisible(False)
    eltern.close()


_SKALIERT = """
import time
from PySide6.QtWidgets import QApplication, QWidget
from anvil.widgets.glass_lock import GlassLock
app = QApplication([])
eltern = QWidget(); eltern.resize(400, 300)
liste = QWidget(eltern); liste.setGeometry(20, 30, 200, 150)
glas = GlassLock(liste, eltern)
eltern.show(); glas.setVisible(True)
aufnahmen = []
echt = GlassLock._capture
GlassLock._capture = lambda self: (aufnahmen.append(1), echt(self))
liste.move(40, 40)
ende = time.monotonic() + 0.5
while time.monotonic() < ende:
    app.processEvents()
print("ERGEBNIS", len(aufnahmen), glas.devicePixelRatioF() > 1, flush=True)
"""


def test_skalierter_bildschirm_nur_verschoben_kein_neues_bild(tmp_path):
    import os
    import subprocess
    import sys
    repo = Path(__file__).resolve().parents[1]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="1.75",
               HOME=str(tmp_path), PYTHONPATH=str(repo))
    lauf = subprocess.run([sys.executable, "-c", _SKALIERT], cwd=repo, env=env,
                          capture_output=True, text=True, timeout=60)
    zeile = next((z for z in lauf.stdout.splitlines() if z.startswith("ERGEBNIS")), "")
    assert zeile == "ERGEBNIS 0 True", lauf.stdout[-800:] + lauf.stderr[-800:]


@pytest.mark.parametrize("design, rolle", [
    ("Anvil Dunkel", "accent"), ("Anvil Hell", "accent"),
    ("Anvil Cyberpunk", "accent"), ("Anvil Cyber-Red", "r_frame")])
def test_rahmen_um_das_schloss_in_der_farbe_des_designs(monkeypatch, design, rolle):
    from PySide6.QtGui import QColor
    farben = dark_theme.modern_palette(design)
    monkeypatch.setattr(dark_theme, "_current_palette", farben)
    eltern, _, glas = _paar()
    eltern.show()
    glas.setVisible(True)
    bild = glas.grab().toImage()
    soll = QColor(farben[rolle])
    mitte = glas.rect().center()
    # Links vom Schloss über den Rand des Kreises
    punkte = [bild.pixelColor(mitte.x() - d, mitte.y() + 2) for d in range(26, 32)]
    assert any(abs(p.red() - soll.red()) + abs(p.green() - soll.green()) + abs(p.blue() - soll.blue()) < 40
               for p in punkte), [p.name() for p in punkte]
    eltern.close()
