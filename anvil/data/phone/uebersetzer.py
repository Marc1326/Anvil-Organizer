"""Linux-Antworten auf die Windows-Fragen des Handys (Ersatz für die leeren Platzhalter in vao_winapi)."""
import ctypes
import json
import os
import socket
import threading
import time

from handy import SPIEL_APP, spiel_pid

SPIEL, FREMD = -1, -3  # negativ: so heißt kein echtes Fenster
_ZEICHEN = {0xC0: "`", 0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".", 0xBF: "/"}
_SATZ = {ord(z) for z in _ZEICHEN.values()}


class X11Tasten:
    """Tasten lesen, solange das Spiel (XWayland) vorne ist."""

    def __init__(self):
        self.x = self.d = None
        try:
            x = ctypes.CDLL("libX11.so.6")
            x.XOpenDisplay.restype = ctypes.c_void_p
            x.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            x.XKeysymToKeycode.restype = ctypes.c_ubyte
            x.XKeycodeToKeysym.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int]
            x.XKeycodeToKeysym.restype = ctypes.c_ulong
            self.d = x.XOpenDisplay(None)
            self.x = x if self.d else None
        except OSError:
            pass
        self.buf, self.zeit = ctypes.create_string_buffer(32), 0.0

    def code(self, keysym):
        if not self.x or not keysym:
            return 0
        c = self.x.XKeysymToKeycode(self.d, keysym)
        # „/“ liegt auf deutschen Tastaturen über der 7: Satzzeichen nur, wenn sie ohne Umschalt kommen
        return 0 if keysym in _SATZ and self.x.XKeycodeToKeysym(self.d, c, 0) != keysym else c

    def gedrueckt(self, keysym):
        if not self.x or not keysym:
            return False
        jetzt = time.monotonic()
        if jetzt - self.zeit > 0.01:
            self.x.XQueryKeymap(self.d, self.buf)
            self.zeit = jetzt
        c = self.code(keysym)
        return bool(c and self.buf.raw[c // 8] & (1 << c % 8))


class RohTasten:
    """Tastendrücke als Roh-Ereignisse: kommen auch an, wenn das Spiel die Tastatur für sich beansprucht."""

    def __init__(self):
        self.unten = {}
        threading.Thread(target=self._lauf, daemon=True).start()

    def _lauf(self):
        try:
            from Xlib import display
            from Xlib.ext import xinput
            d = display.Display()
            d.screen().root.xinput_select_events(
                [(xinput.AllMasterDevices, xinput.RawKeyPressMask | xinput.RawKeyReleaseMask)])
            d.sync()
            while True:
                e = d.next_event()
                if getattr(e, "evtype", None) not in (xinput.RawKeyPress, xinput.RawKeyRelease):
                    continue  # z. B. Wechsel des Tastatur-Layouts
                roh = bytes(e.data)
                code = int.from_bytes(roh[6:10], "little")
                if e.evtype == xinput.RawKeyPress:
                    self.unten[code] = time.monotonic()
                else:
                    self.unten.pop(code, None)
        except Exception as x:  # python-xlib fehlt oft, dann reicht X11Tasten
            print("Roh-Tasten gehen nicht:", repr(x), flush=True)

    def gedrueckt(self, code):
        t = self.unten.get(code)
        return t is not None and time.monotonic() - t < 5  # verpasstes Loslassen


def keysym(vk):
    if 0x70 <= vk <= 0x87:
        return 0xFFBE + vk - 0x70  # F1…
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return vk + (32 if vk >= 0x41 else 0)
    if 0x60 <= vk <= 0x69:
        return 0xFFB0 + vk - 0x60  # Ziffernblock
    if vk in _ZEICHEN:
        return ord(_ZEICHEN[vk])
    return {0x08: 0xFF08, 0x09: 0xFF09, 0x0D: 0xFF0D, 0x10: 0xFFE1, 0x11: 0xFFE3, 0x12: 0xFFE9, 0x13: 0xFF13, 0x1B: 0xFF1B,
            0x20: 0x20, 0x21: 0xFF55, 0x22: 0xFF56, 0x23: 0xFF57, 0x24: 0xFF50, 0x25: 0xFF51, 0x26: 0xFF52,
            0x27: 0xFF53, 0x28: 0xFF54, 0x2D: 0xFF63, 0x2E: 0xFFFF,
            0xA0: 0xFFE1, 0xA1: 0xFFE2, 0xA2: 0xFFE3, 0xA3: 0xFFE4, 0xA4: 0xFFE9, 0xA5: 0xFFEA}.get(vk, 0)


class Lage:
    """Fragt im Hintergrund, ob das Spiel läuft, vorne ist und auf welchem Bildschirm."""

    def __init__(self):
        self.pid, self.vorne, self.schirm = spiel_pid() or 0, 0, ""
        threading.Thread(target=self._lauf, daemon=True).start()

    def _frag(self, was):
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(1)
            s.connect(os.environ["NIRI_SOCKET"])
            s.sendall(json.dumps(was).encode() + b"\n")
            return next(iter(json.loads(s.makefile().readline())["Ok"].values()))

    def _lauf(self):
        n, weg = 0, False
        while True:
            try:
                if n % 10 == 0 and not (self.pid and os.path.exists(f"/proc/{self.pid}")):
                    self.pid = spiel_pid() or 0
                fenster = self._frag("Windows")
                f = next((w for w in fenster if w["is_focused"]), None)
                # weg: der Nutzer ist auf einer anderen Arbeitsfläche
                self.vorne = FREMD if weg else 0 if f is None else SPIEL if f["app_id"] == SPIEL_APP else FREMD
                if n % 10 == 0:
                    g = next((w for w in fenster if w["app_id"] == SPIEL_APP), None)
                    if g:
                        ort = next(w for w in self._frag("Workspaces") if w["id"] == g["workspace_id"])
                        self.schirm, weg = ort["output"], not ort["is_active"]
            except (OSError, ValueError, KeyError, StopIteration):
                pass  # niri antwortet gerade nicht, nächste Runde
            n += 1
            time.sleep(0.1)


def schirm_von(lage):
    from PyQt6.QtGui import QGuiApplication
    return next((s for s in QGuiApplication.screens() if s.name() == lage.schirm), QGuiApplication.primaryScreen())


def einbauen(winapi, tasten_qt):
    """tasten_qt: Menge der VK-Codes, die das Handy selbst gerade gedrückt sieht."""
    lage, x = Lage(), X11Tasten()
    roh = RohTasten()

    def schirm():
        return schirm_von(lage)

    def rect(_h=0):
        g = schirm().geometry()
        return (0, 0, g.width(), g.height())

    winapi.find_game_window = lambda *a, **k: SPIEL if lage.pid and lage.schirm else None
    winapi.is_window = lambda h: h != SPIEL or bool(lage.pid)
    winapi.client_rect = winapi.monitor_rect = winapi.window_rect = rect
    winapi.pid_of = lambda h: lage.pid if h == SPIEL else 0
    winapi.exe_of = lambda h: {SPIEL: "cyberpunk2077.exe", FREMD: "anderes programm"}.get(h, "")
    winapi.title_of = lambda h: "Cyberpunk 2077" if h == SPIEL else ""
    winapi.window_dpi = lambda h: 96
    # 0 = keins: dann hat das Handy (eine Ebene, kein Fenster) die Tasten
    winapi.foreground = lambda: lage.vorne or SPIEL

    zuletzt = {}

    def key_down(vk):
        # Wechselt die Tastatur zwischen Spiel und Handy, fehlt eine gehaltene Taste kurz und käme als zweiter Druck an
        jetzt = time.monotonic()
        if gerade(vk):
            zuletzt[vk] = jetzt
            return True
        return jetzt - zuletzt.get(vk, 0) < 0.25

    def gerade(vk):
        if vk in tasten_qt:
            return True
        if lage.vorne != SPIEL:  # das Handy hat die Tasten: Loslassen käme hier nicht mehr an
            roh.unten.clear()
            return False
        ks = keysym(vk)
        return x.gedrueckt(ks) or roh.gedrueckt(x.code(ks))

    winapi.key_down = key_down
    return lage, schirm
