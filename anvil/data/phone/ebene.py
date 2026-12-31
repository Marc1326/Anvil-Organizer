"""Das Handy-Fenster als Wayland-Ebene über dem Spiel (LayerShellQt)."""
import ctypes

from PyQt6 import sip

_L = ctypes.CDLL("libLayerShellQtInterface.so.6")
UEBER_ALLEM, KEINE, IMMER = 3, 0, 1


def _hol(name, *arten, ergebnis=None):
    f = _L["_ZN12LayerShellQt6Window" + name]
    f.restype, f.argtypes = ergebnis, arten
    return f


# Alle gleich hier: fehlt eine in einer anderen Fassung, merkt es schon die Prüfung
_get = _hol("3getEP7QWindow", ctypes.c_void_p, ergebnis=ctypes.c_void_p)
_ebene = _hol("8setLayerENS0_5LayerE", ctypes.c_void_p, ctypes.c_int)
_anker = _hol("10setAnchorsE6QFlagsINS0_6AnchorEE", ctypes.c_void_p, ctypes.c_int)
_zone = _hol("16setExclusiveZoneEi", ctypes.c_void_p, ctypes.c_int)
_tasten = _hol("24setKeyboardInteractivityENS0_21KeyboardInteractivityE", ctypes.c_void_p, ctypes.c_int)
_schirm = _hol("9setScreenEP7QScreen", ctypes.c_void_p, ctypes.c_void_p)


def machen(qwindow, schirm):
    w = _get(sip.unwrapinstance(qwindow))
    if not w:
        raise RuntimeError("keine Ebene")
    _ebene(w, UEBER_ALLEM)
    _anker(w, 15)
    _zone(w, -1)
    _tasten(w, KEINE)
    _schirm(w, sip.unwrapinstance(schirm))
    return w


def tastatur(w, an):
    _tasten(w, IMMER if an else KEINE)
