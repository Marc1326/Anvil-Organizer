"""Startet das Handy-Programm der Mod direkt unter Linux, ohne Proton. Deren Dateien bleiben, wie sie sind.
Aufruf: nativ.py ORDNER_VsAPIOverlay/companion [Optionen]
        nativ.py --pruefen      0 = dieses System kann es"""
import os
import runpy
import subprocess
import sys
import time
import traceback
import types
import webbrowser
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))
sys.dont_write_bytecode = True


def pruefen():
    from PyQt6.QtCore import QLibraryInfo
    from PyQt6.QtOpenGLWidgets import QOpenGLWidget  # noqa: F401
    import ebene  # noqa: F401
    ordner = QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)
    return bool(os.environ.get("WAYLAND_DISPLAY")
                and (Path(ordner) / "wayland-shell-integration" / "liblayer-shell.so").is_file())


if sys.argv[1:] == ["--pruefen"]:
    try:
        sys.exit(0 if pruefen() else 1)
    except (ImportError, OSError, AttributeError) as x:
        sys.exit(str(x))

comp = sys.argv[1]
sys.path.insert(0, comp)
UMGEBUNG = {"QT_QPA_PLATFORM": "wayland", "QT_WAYLAND_SHELL_INTEGRATION": "layer-shell"}
VORHER = {k: os.environ.get(k) for k in UMGEBUNG}
os.environ.update(UMGEBUNG)

import vao_util
vao_util.CONFIG_PATH = HIER / "nativ_config.json"
from PyQt6 import QtWidgets
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QSurfaceFormat
from PyQt6.QtOpenGLWidgets import QOpenGLWidget

f = QSurfaceFormat()
f.setAlphaBufferSize(8)
f.setStencilBufferSize(8)
f.setSamples(4)
f.setSwapInterval(0)
QSurfaceFormat.setDefaultFormat(f)
# Das Handy-Fenster erbt so von der Zeichenfläche der Grafikkarte
_widget, QtWidgets.QWidget = QtWidgets.QWidget, QOpenGLWidget
import vao_overlay
QtWidgets.QWidget = _widget
import vao_render
import vao_winapi

import drohne
import ebene
import schneller
import uebersetzer

O = vao_overlay.Overlay
tasten = set()
stand = {"fremd": 0}
GEMALT = HIER / "direkt-gemalt"  # daran sieht handy.py, dass es hier wirklich geht
# vor dem Handy: es merkt sich die Tasten-Abfrage beim Bauen
lage, schirm = uebersetzer.einbauen(vao_winapi, tasten)
_start, _show_at, _maus, _paint, _supervise = O.start, O._show_at, O.apply_cursor_mode, O.paintEvent, O.supervise


def start(self):
    for k, v in VORHER.items():  # gilt nur für dieses Fenster, nicht für Programme anderer Mods
        os.environ.pop(k, None)
        if v is not None:
            os.environ[k] = v
    _start(self)


def _ebene(self):
    if "ebene" not in stand:
        try:
            self.winId()
            self.windowHandle().setFlag(Qt.WindowType.WindowTransparentForInput, True)
            stand["ebene"] = ebene.machen(self.windowHandle(), schirm())
        except Exception:  # die Mod finge es ab und liefe unsichtbar weiter
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(3)


def show_at(self, rect):
    _ebene(self)
    _show_at(self, rect)


def apply_cursor_mode(self, on):
    _ebene(self)
    self.windowHandle().setFlag(Qt.WindowType.WindowTransparentForInput, not on)
    ebene.tastatur(stand["ebene"], on)
    _maus(self, on)
    self.update()


TASTEN = {getattr(Qt.Key, "Key_" + n): vk for n, vk in {
    "Escape": 0x1B, "Tab": 0x09, "Return": 0x0D, "Enter": 0x0D, "Backspace": 0x08, "Pause": 0x13, "Space": 0x20,
    "Shift": 0x10, "Control": 0x11, "Alt": 0x12, "PageUp": 0x21, "PageDown": 0x22, "End": 0x23, "Home": 0x24,
    "Left": 0x25, "Up": 0x26, "Right": 0x27, "Down": 0x28, "Insert": 0x2D, "Delete": 0x2E, "QuoteLeft": 0xC0,
    "Semicolon": 0xBA, "Equal": 0xBB, "Comma": 0xBC, "Minus": 0xBD, "Period": 0xBE, "Slash": 0xBF}.items()}


def _vk(e):
    k = e.key()
    if e.modifiers() & Qt.KeyboardModifier.KeypadModifier and 0x30 <= k <= 0x39:
        return 0x60 + k - 0x30
    if Qt.Key.Key_F1 <= k <= Qt.Key.Key_F24:
        return 0x70 + k - Qt.Key.Key_F1
    return k if 0x30 <= k <= 0x39 or 0x41 <= k <= 0x5A else TASTEN.get(k, 0)


def event(self, e):
    if e.type() == QEvent.Type.KeyPress and not e.isAutoRepeat():
        tasten.add(_vk(e))
    elif e.type() == QEvent.Type.KeyRelease and not e.isAutoRepeat():
        tasten.discard(_vk(e))
    elif e.type() == QEvent.Type.WindowDeactivate:
        tasten.clear()
    return super(O, self).event(e)


def change_event(self, e):
    # Kurz verlorener Fokus zählt nicht, nur ein anderes Fenster (siehe supervise)
    super(O, self).changeEvent(e)


def supervise(self):
    if self.cursor_mode and not self.screen_mode and lage.vorne == uebersetzer.FREMD:
        stand["fremd"] = stand["fremd"] or time.monotonic()
        if time.monotonic() - stand["fremd"] > 0.5:
            self.ctrl.set_cursor(False, "focus")
    else:
        stand["fremd"] = 0
    _supervise(self)


def malen(self):
    _paint(self, None)
    if "gemalt" not in stand:
        stand["gemalt"] = True
        GEMALT.touch()


def browser(url, *_a, **_k):
    """Ohne unsere Marke, sonst ginge der Browser mit dem Spiel zu."""
    umgebung = {k: v for k, v in os.environ.items() if k != "HANDY_DIREKT"}
    subprocess.Popen(["xdg-open", url], env=umgebung, cwd=Path.home(), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def helfer_starten(befehl, **k):
    return subprocess.Popen(drohne.umleiten(befehl), **k)


webbrowser.open = browser
try:
    import vao_helpers
    vao_helpers.subprocess = types.SimpleNamespace(**{**vars(subprocess), "Popen": helfer_starten})
except ImportError:
    pass  # vor 2.11 startete die Mod keine Programme
if "resizeEvent" in O.__dict__:
    _groesse = O.resizeEvent

    def resize_event(self, e):
        super(O, self).resizeEvent(e)  # sonst legt Qt die Zeichenfläche nicht an
        _groesse(self, e)
    O.resizeEvent = resize_event
del O.paintEvent
O.paintGL = malen
O.start, O._show_at, O.apply_cursor_mode, O.event = start, show_at, apply_cursor_mode, event
O.changeEvent, O.supervise = change_event, supervise
vao_render.draw_glow = schneller.Leuchten(vao_render.draw_glow, vao_render.qc)
sys.argv = ["vao_companion.py", *sys.argv[2:]]
runpy.run_path(os.path.join(comp, "vao_companion.py"), run_name="__main__")
