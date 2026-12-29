"""Läuft als Windows-Python neben dem Spiel und startet das Handy-Programm der Mod. Deren Dateien bleiben, wie sie sind.
Aufruf: fenster.py ORDNER_VsAPIOverlay\\companion [Optionen]"""
import os
import runpy
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
comp = sys.argv[1]
sys.path[:0] = [comp, str(HIER)]
sys.dont_write_bytecode = True
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "0")

import vao_util
vao_util.CONFIG_PATH = HIER / "handy_config.json"
import vao_overlay
import vao_render
from PyQt6.QtCore import QTimer

import schneller

_rect = vao_overlay.Overlay.target_rect
_maus = vao_overlay.Overlay.apply_cursor_mode


def target_rect(self, now):
    # Füllt es den ganzen Schirm, meldet Proton es als Vollbild und es verdeckt das Spiel
    r = _rect(self, now)
    return r and (r[0], r[1], r[2], r[3] - 2)


def fenster_neu(self):
    # Nach dem Öffnen gilt es bei KDE und anderen als normales Fenster, spätere Meldungen lägen
    # hinter dem Spiel. Ein frisches Fenster liegt wieder darüber.
    if not self.cursor_mode:
        self.hide()
        self.destroy()
        self.hwnd = 0


def apply_cursor_mode(self, on):
    # handy.py liest das und gibt dem Handy oder dem Spiel die Maus
    try:
        (HIER / "maus.txt").write_text("1" if on else "0")
    except OSError:
        pass
    war_an = self.cursor_mode
    _maus(self, on)
    if war_an and not on and os.environ.get("HANDY_FENSTER_NEU"):
        QTimer.singleShot(0, lambda: fenster_neu(self))


vao_overlay.Overlay.target_rect = target_rect
vao_overlay.Overlay.apply_cursor_mode = apply_cursor_mode
schneller.einbauen(vao_render, vao_overlay)
sys.argv = ["vao_companion.py", *sys.argv[2:]]
runpy.run_path(os.path.join(comp, "vao_companion.py"), run_name="__main__")
