"""Schnelleres Zeichnen des Mod-Handys (anvil/data/phone/schneller.py)."""
import importlib.util
import sys
import types
from pathlib import Path

import PySide6
import PySide6.QtCore
import PySide6.QtGui
import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication

PHONE = Path(__file__).resolve().parents[1] / "anvil" / "data" / "phone"


@pytest.fixture
def schneller(monkeypatch):
    QApplication.instance() or QApplication([])
    # Das Handy läuft mit PyQt6, hier gibt es dieselben Klassen aus PySide6
    monkeypatch.setitem(sys.modules, "PyQt6", PySide6)
    monkeypatch.setitem(sys.modules, "PyQt6.QtCore", PySide6.QtCore)
    monkeypatch.setitem(sys.modules, "PyQt6.QtGui", PySide6.QtGui)
    spec = importlib.util.spec_from_file_location("schneller_test", PHONE / "schneller.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def farbe(spec):
    return QColor(*spec) if isinstance(spec, tuple) else QColor(spec)


def leuchten_alt(p, path, spec, width, glow):
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(4, 0, -1):
        c = farbe(spec)
        c.setAlpha(int(c.alpha() * 0.13))
        p.setPen(QPen(c, width + glow * i * 0.5))
        p.drawPath(path)
    p.restore()


def malen(zeichner, drehen=0):
    img = QImage(300, 200, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    path = QPainterPath()
    path.addRect(10, 10, 60, 30)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.translate(20, 20)
    p.rotate(drehen)
    p.scale(2, 2)
    zeichner(p, path, "#40ff80", 2.0, 8.0)
    p.end()
    return img


def test_gleiches_bild_und_nur_einmal_gemalt(schneller):
    rufe = []

    def original(*a):
        rufe.append(1)
        leuchten_alt(*a)

    neu = schneller.Leuchten(original, farbe)
    erstes, zweites = malen(neu), malen(neu)
    assert len(rufe) == 1
    assert erstes == zweites
    alt = malen(leuchten_alt)
    for x in range(0, 300, 5):
        for y in range(0, 200, 5):
            a, b = alt.pixelColor(x, y), erstes.pixelColor(x, y)
            assert abs(a.alpha() - b.alpha()) <= 3


def test_gedreht_wie_bisher(schneller):
    neu = schneller.Leuchten(leuchten_alt, farbe)
    assert malen(neu, drehen=20) == malen(leuchten_alt, drehen=20)
    assert not neu.bilder


def test_speicher_bleibt_begrenzt(schneller, monkeypatch):
    monkeypatch.setattr(schneller, "SPEICHER_MAX", 400_000)
    neu = schneller.Leuchten(leuchten_alt, farbe)
    img = QImage(400, 400, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    for i in range(40):
        path = QPainterPath()
        path.addRect(0, 0, 50 + i, 50)
        neu(p, path, "#ffffff", 1.0, 4.0)
    p.end()
    assert 0 < neu.groesse <= 400_000
    assert neu.groesse == sum(b.width() * b.height() * 4 for b in neu.bilder.values())


class Menue:
    def __init__(self, x, y, w=100, h=100, alpha=1.0, **werte):
        self.x, self.y, self.alpha = x, y, alpha
        self.werte = {"w": w, "h": h, **werte}

    def chain_alpha(self):
        return self.alpha

    def chain_rotation(self):
        return self.werte.get("rotation", 0.0)

    def geometry(self, w, h):
        return self.x, self.y, 1.0

    def get(self, k, d=None):
        return self.werte.get(k, d)

    def n(self, k, d=0.0):
        return self.werte.get(k, d)


def ctrl(*menues):
    return types.SimpleNamespace(render_order=lambda: menues)


def test_flaeche_nur_um_sichtbare_menues(schneller):
    r = schneller.flaeche(ctrl(Menue(500, 500), Menue(2000, 0, alpha=0.0)), 3840, 2160)
    b = r.boundingRect()
    assert b.contains(500, 500) and b.contains(599, 599)
    assert b.width() < 300 and b.height() < 300


@pytest.mark.parametrize("wert", [{"clip": False}, {"rotation": 90.0}, {"rotateX": 5.0}])
def test_gedrehtes_oder_offenes_menue_malt_alles(schneller, wert):
    assert schneller.flaeche(ctrl(Menue(0, 0, **wert)), 3840, 2160) is None


class Fenster:
    _test_until = 0.0

    def __init__(self, c):
        self.ctrl, self.cfg, self.gemalt = c, {}, []

    def width(self):
        return 3840

    def height(self):
        return 2160

    def event(self, e):
        return True

    def update(self, *a):
        self.gemalt.append(a)


def fenster(schneller, c):
    klasse = type("Overlay", (Fenster,), {"event": Fenster.event, "update": Fenster.update})
    schneller.einbauen(types.SimpleNamespace(draw_glow=leuchten_alt, qc=farbe),
                       types.SimpleNamespace(Overlay=klasse))
    return klasse(c)


def test_geschlossenes_menue_wird_weggewischt(schneller):
    m = Menue(500, 500)
    f = fenster(schneller, ctrl(m))
    f.update()
    assert f.gemalt[-1] == ()  # das erste Mal ganz
    m.alpha = 0.0
    f.update()
    assert f.gemalt[-1][0].boundingRect().contains(550, 550)
    f.update()
    assert f.gemalt[-1][0].isEmpty()


def test_pause_nach_langem_bild(schneller, monkeypatch):
    uhr = [100.0]
    monkeypatch.setattr(schneller.time, "monotonic", lambda: uhr[0])

    def lange(self, e):
        uhr[0] += 0.09
        return True

    basis = Fenster.event
    Fenster.event = lange
    try:
        f = fenster(schneller, ctrl())
        f.event(QEvent(QEvent.Type.UpdateRequest))
    finally:
        Fenster.event = basis
    f._dirty = False
    f.update()
    assert not f.gemalt and f._dirty
    uhr[0] += 0.04
    f.update()
    assert f.gemalt


def test_skript_kommt_mit_und_ton_ist_an():
    from anvil.core import phone_helper
    assert "schneller.py" in phone_helper._FILES
    assert "--no-audio" not in (PHONE / "handy.py").read_text(encoding="utf-8")
