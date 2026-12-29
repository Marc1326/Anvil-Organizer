"""Macht das Zeichnen des Mod-Handys schneller, ohne die Dateien der Mod zu ändern.

Leuchtränder kosten auf 4K fast die ganze Zeit und sehen meist jedes Mal gleich aus:
sie werden einmal gemalt und dann wiederverwendet.  Neu gezeichnet wird nur die Fläche
der offenen Menüs.  Dauert ein Bild trotzdem lange, bleibt danach eine kurze Pause,
damit Maus und Klicks durchkommen."""
import math
import time
from collections import OrderedDict

from PyQt6.QtCore import QByteArray, QDataStream, QEvent, QIODevice, QPointF, QRect, Qt
from PyQt6.QtGui import QPainter, QPixmap, QRegion

SPEICHER_MAX = 64 * 1024 * 1024
PAUSE_MAX_S = 0.1
RAND = 60  # Platz für Schatten und Ränder neben einem Menü


def schluessel(path):
    daten = QByteArray()
    QDataStream(daten, QIODevice.OpenModeFlag.WriteOnly) << path
    return daten.data()


class Leuchten:
    """Ersatz für draw_glow mit Zwischenspeicher."""

    def __init__(self, original, farbe):
        self.original, self.farbe = original, farbe
        self.bilder, self.groesse = OrderedDict(), 0

    def __call__(self, p, path, color_spec, width, glow):
        if glow <= 0:
            return
        t = p.worldTransform()
        # gedreht oder gekippt: wie bisher
        if t.m12() or t.m21() or t.m13() or t.m23() or t.m11() <= 0 or abs(t.m11() - t.m22()) > 1e-6:
            self.original(p, path, color_spec, width, glow)
            return
        s, c = t.m11(), self.farbe(color_spec)
        # Pulsieren in kleinen Stufen, sonst wäre jedes Bild neu
        glow = max(0.25, round(glow * 4) / 4)
        rgba = (c.red(), c.green(), c.blue(), c.alpha())
        rand = (float(width) + glow * 2) / 2 + 2
        r = path.boundingRect().adjusted(-rand, -rand, rand, rand)
        key = (schluessel(path), rgba, round(float(width), 2), glow, round(s, 4))
        bild = self.bilder.get(key)
        if bild is None:
            w, h = math.ceil(r.width() * s) + 1, math.ceil(r.height() * s) + 1
            if w * h * 4 > SPEICHER_MAX // 4:
                self.original(p, path, color_spec, width, glow)
                return
            bild = QPixmap(w, h)
            bild.fill(Qt.GlobalColor.transparent)
            q = QPainter(bild)
            q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            q.scale(s, s)
            q.translate(-r.x(), -r.y())
            self.original(q, path, rgba, width, glow)
            q.end()
            self.bilder[key] = bild
            self.groesse += w * h * 4
            while self.groesse > SPEICHER_MAX:
                _, alt = self.bilder.popitem(last=False)
                self.groesse -= alt.width() * alt.height() * 4
        else:
            self.bilder.move_to_end(key)
        ecke = t.map(QPointF(r.x(), r.y()))
        p.save()
        p.resetTransform()
        p.drawPixmap(round(ecke.x()), round(ecke.y()), bild)
        p.restore()


def flaeche(ctrl, w, h):
    """Wo gerade Menüs zu sehen sind; None = das ganze Fenster."""
    region = QRegion()
    for m in ctrl.render_order():
        if m.chain_alpha() <= 0.002:
            continue
        if not m.get("clip", True) or m.chain_rotation() or m.n("rotateX", 0.0) or m.n("rotateY", 0.0):
            return None
        x, y, s = m.geometry(w, h)
        rand = (RAND + 2 * m.n("glow") + m.n("borderWidth", 1.5)) * s
        region += QRect(math.floor(x - rand), math.floor(y - rand),
                        math.ceil(m.n("w", 400.0) * s + 2 * rand) + 1,
                        math.ceil(m.n("h", 300.0) * s + 2 * rand) + 1)
    return region


def einbauen(vao_render, vao_overlay):
    vao_render.draw_glow = Leuchten(vao_render.draw_glow, vao_render.qc)
    fenster = vao_overlay.Overlay
    basis_event, basis_update = fenster.event, fenster.update

    def event(self, e):
        if e.type() != QEvent.Type.UpdateRequest:
            return basis_event(self, e)
        start = time.monotonic()
        try:
            return basis_event(self, e)
        finally:
            ende = time.monotonic()
            self._naechstes_bild = ende + min(PAUSE_MAX_S, (ende - start) / 3)

    def update(self, *a):
        if time.monotonic() < getattr(self, "_naechstes_bild", 0.0):
            self._dirty = True  # die nächste Runde versucht es wieder
            return
        neu = None
        if not (a or self._test_until or float(self.cfg.get("dim_in_cursor_mode", 0.0) or 0.0) > 0):
            neu = flaeche(self.ctrl, self.width(), self.height())
        alt, self._flaeche = getattr(self, "_flaeche", None), neu
        if neu is None or alt is None:
            basis_update(self, *a)
        else:
            basis_update(self, neu + alt)  # alt: was eben noch dort war, muss weg

    fenster.event, fenster.update = event, update
