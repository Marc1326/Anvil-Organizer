"""Startet das Flug-Programm von V's DRONE direkt unter Linux. Die Dateien der Mod bleiben, wie sie sind.
Aufruf (durch nativ.py): drohne.py …/VDrone/companion/drone_overlay.py [Optionen]"""
import ctypes
import fcntl
import glob
import importlib.util
import os
import struct
import sys
import threading
import time
from types import SimpleNamespace

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
sys.dont_write_bytecode = True
UMGEBUNG = {"QT_QPA_PLATFORM": "wayland", "QT_WAYLAND_SHELL_INTEGRATION": "layer-shell"}


# ---------- Maus ----------
def bewegung(roh):
    """(dx, dy) aus einem Roh-Ereignis von XInput2, ohne Beschleunigung."""
    laenge = int.from_bytes(roh[12:14], "little") * 4
    maske, werte = int.from_bytes(roh[22:22 + laenge], "little"), roh[22 + laenge:]
    achsen = [i for i in range(laenge * 8) if maske >> i & 1]
    zahlen = [g + b / 2 ** 32 for g, b in struct.iter_unpack("<iI", werte[:len(achsen) * 16])]
    ohne = dict(zip(achsen, zahlen[len(achsen):]))
    return ohne.get(0, 0.0), ohne.get(1, 0.0)


class Maus:
    """Bewegung und Tasten der Maus, auch wenn das Spiel sie festhält (XWayland)."""

    def __init__(self):
        self.an, self.geht = False, False
        self.unten, self.weg = set(), [0.0, 0.0]
        self._sperre, bereit = threading.Lock(), threading.Event()
        threading.Thread(target=self._lauf, args=(bereit,), daemon=True).start()
        bereit.wait(3)

    def _lauf(self, bereit):
        try:
            from Xlib import display
            from Xlib.ext import xinput
            d = display.Display()
            # Erst ab 2.1 kommen Roh-Ereignisse auch, wenn das Spiel die Maus festhält
            xinput.XIQueryVersion(display=d.display, opcode=d.display.get_extension_major(xinput.extname),
                                  major_version=2, minor_version=2)
            maske = xinput.RawMotionMask | xinput.RawButtonPressMask | xinput.RawButtonReleaseMask
            d.screen().root.xinput_select_events([(xinput.AllMasterDevices, maske)])
            d.sync()
            self.geht = True
            bereit.set()
            relativ = {}
            while True:
                e = d.next_event()
                art = getattr(e, "evtype", None)
                if art not in (xinput.RawMotion, xinput.RawButtonPress, xinput.RawButtonRelease):
                    continue
                if not self.an:  # nur im Flug
                    continue
                roh = bytes(e.data)
                if art == xinput.RawMotion:
                    quelle = int.from_bytes(roh[10:12], "little")
                    if quelle not in relativ:
                        relativ[quelle] = self._relativ(d, quelle)
                    if relativ[quelle]:  # sonst Orte statt Wege
                        dx, dy = bewegung(roh)
                        with self._sperre:
                            self.weg[0] += dx
                            self.weg[1] += dy
                    continue
                taste = {1: 0x01, 2: 0x04, 3: 0x02}.get(int.from_bytes(roh[6:10], "little"))
                (self.unten.add if art == xinput.RawButtonPress else self.unten.discard)(taste)
        except Exception as x:
            self.geht = False
            print("Mouse look is not available:", repr(x), flush=True)
        finally:
            bereit.set()

    @staticmethod
    def _relativ(d, quelle):
        for g in d.xinput_query_device(quelle).devices:
            for k in g.classes:
                if k.type == 2 and k.number == 0:  # Achse X
                    return k.mode == 0
        return True

    def nimm(self):
        """Ganze Punkte seit dem letzten Mal, der Rest bleibt für später."""
        with self._sperre:
            ganz = [int(w) for w in self.weg]
            self.weg = [w - g for w, g in zip(self.weg, ganz)]
        return tuple(ganz)


# ---------- Gamepad ----------
def _frage(nummer, laenge):
    return 2 << 30 | laenge << 16 | ord("E") << 8 | nummer


SONY = 0x054C
KNOEPFE = {0x130: 0x1000, 0x131: 0x2000, 0x133: 0x4000, 0x134: 0x8000, 0x136: 0x0100, 0x137: 0x0200,
           0x13A: 0x0020, 0x13B: 0x0010, 0x13D: 0x0040, 0x13E: 0x0080,
           0x220: 0x0001, 0x221: 0x0002, 0x222: 0x0004, 0x223: 0x0008}


class Pad:
    def __init__(self, pfad):
        self.fd = os.open(pfad, os.O_RDONLY | os.O_NONBLOCK)
        try:
            tasten = self._bits(0x21, 96)  # EVIOCGBIT(EV_KEY)
            achsen = self._bits(0x23, 8)  # EVIOCGBIT(EV_ABS)
            # Ein Gamepad hat Knopf A und zwei Sticks
            if not (tasten >> 0x130 & 1 and all(achsen >> a & 1 for a in (0, 1, 3, 4))):
                raise OSError("kein Gamepad")
            sony = struct.unpack("4H", fcntl.ioctl(self.fd, _frage(0x02, 8), bytes(8)))[1] == SONY
            self.knoepfe = {**KNOEPFE, **({0x133: 0x8000, 0x134: 0x4000} if sony else {})}
            self.achsen = [a for a in (0, 1, 2, 3, 4, 5, 0x10, 0x11) if achsen >> a & 1]
        except OSError:
            self.zu()
            raise

    def zu(self):
        os.close(self.fd)

    def _bits(self, nummer, laenge):
        return int.from_bytes(fcntl.ioctl(self.fd, _frage(nummer, laenge), bytes(laenge)), "little")

    def _achse(self, a):
        """0 … 1 zwischen kleinstem und größtem Wert."""
        wert, klein, gross = struct.unpack("6i", fcntl.ioctl(self.fd, _frage(0x40 + a, 24), bytes(24)))[:3]
        return (wert - klein) / (gross - klein) if gross > klein else 0.0

    def lies(self):
        unten = self._bits(0x18, 96)  # EVIOCGKEY
        a = {n: self._achse(n) for n in self.achsen}
        if not unten and not any(a[n] for n in (0, 1, 3, 4)):
            return None  # noch nie gerührt, oder eine Tastatur, die sich als Gamepad ausgibt
        b = 0
        for code, x in self.knoepfe.items():
            if unten >> code & 1:
                b |= x
        quer, hoch = a.get(0x10, 0.5), a.get(0x11, 0.5)
        b |= (4 if quer < 0.25 else 8 if quer > 0.75 else 0) | (1 if hoch < 0.25 else 2 if hoch > 0.75 else 0)

        def stick(n, richtung=1):
            return round((a[n] * 2 - 1) * 32767 * richtung)
        return {"lx": stick(0), "ly": stick(1, -1), "rx": stick(3), "ry": stick(4, -1),
                "lt": a.get(2, 0.0), "rt": a.get(5, 0.0), "buttons": b}


class Pads:
    def __init__(self, muster="/dev/input/event*"):
        self.muster, self.offen, self.zuletzt = muster, {}, 0.0

    def suchen(self):
        for pfad in sorted(glob.glob(self.muster)):
            if pfad not in self.offen:
                try:
                    self.offen[pfad] = Pad(pfad)
                except OSError:
                    pass  # kein Gamepad oder nicht für uns lesbar

    def lies(self, suchen):
        jetzt = time.monotonic()
        if suchen or not self.offen and jetzt - self.zuletzt > 1:  # auch im Flug wieder angesteckt
            self.zuletzt = jetzt
            self.suchen()
        erster = None
        for pfad, pad in list(self.offen.items()):
            try:
                wert = pad.lies()
            except OSError:  # abgezogen
                pad.zu()
                del self.offen[pfad]
                continue
            if wert is None:
                continue
            # Steam legt ein zweites, gleiches Gamepad an: das nehmen, das sich rührt
            if wert["buttons"] or max(wert["lt"], wert["rt"]) > 0.1 or any(
                    abs(wert[s]) > 8000 for s in ("lx", "ly", "rx", "ry")):
                return wert
            erster = erster or wert
        return erster


# ---------- Einbau ----------
def umleiten(befehl):
    """Das Programm der Drohne startet über diese Datei, alle anderen bleiben, wie sie sind."""
    teile = str(befehl[1]).split("/")[-3:] if len(befehl) > 1 else []
    if [t.lower() for t in teile] == ["vdrone", "companion", "drone_overlay.py"]:
        return [befehl[0], os.path.join(HIER, "drohne.py"), *befehl[1:]]
    return befehl


class Leer:
    """Steht für Windows-Aufrufe, die wir ersetzen: nimmt alles an und tut nichts."""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        wert = SimpleNamespace() if name != "XInputGetState" else None
        setattr(self, name, wert)
        return wert


def laden(skript):
    """Das Programm der Mod als Modul, ohne es zu starten."""
    ctypes.windll = SimpleNamespace(user32=Leer(), xinput1_4=Leer())
    spec = importlib.util.spec_from_file_location("drone_overlay", skript)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def lebt(pid):
    return os.path.exists(f"/proc/{int(pid)}")


def einbauen(m, lage, schirm, taste, maus, pads, ebene, loslassen):
    """Ersetzt im Programm der Mod alles, was Windows fragt."""
    from uebersetzer import FREMD, SPIEL

    def vorne():
        return lage.vorne == SPIEL

    def gedrueckt(vk):
        return vorne() and (vk in maus.unten if vk in (1, 2, 4) else taste(vk))

    m.user32 = SimpleNamespace(GetAsyncKeyState=lambda vk: 0x8000 if gedrueckt(vk) else 0)
    m._xinput_get = lambda *_: 1

    def read_pad(full=True):
        w = pads.lies(suchen=not full)
        leer = {"connected": w is not None, "lx": 0.0, "ly": 0.0, "rx": 0.0, "ry": 0.0, "lt": 0.0, "rt": 0.0, "buttons": 0}
        if w and full:
            leer.update(w, **{s: m.stick(w[s]) for s in ("lx", "ly", "rx", "ry")})
        return leer

    class RawMouse(m.QAbstractNativeEventFilter):
        def __init__(self):
            super().__init__()
            self.enabled = False

        def register(self, _fenster):
            return maus.geht

        def take(self):
            weg = maus.nimm()
            fliegt, maus.an = maus.an, self.enabled
            if not maus.an:
                maus.unten.clear()
            return weg if fliegt else (0, 0)

        def nativeEventFilter(self, _art, _nachricht):
            return False, 0

    def follow_game(self):
        da = bool(lage.pid and lage.schirm)
        fg = da and vorne()
        if not fg:  # Loslassen käme jetzt nicht mehr an
            loslassen()
            maus.unten.clear()
        if fg != self._fg:
            self._fg = fg
            self._js("window.__fg && window.__fg(%s)" % ("true" if fg else "false"))
        # Das Handy hat zwar die Tasten, die Drohne bleibt dahinter aber zu sehen
        if not da or lage.vorne == FREMD or (self._mode == "off" and time.time() >= self._linger_until):
            self.hide()
        elif not self.isVisible():
            s = schirm()
            self.resize(s.geometry().size())
            ebene.machen(self.windowHandle(), s)
            self.show()

    m.read_pad, m.RawMouse, m.process_alive = read_pad, RawMouse, lebt
    m.Overlay.follow_game = follow_game


def main(skript):
    vorher = {k: os.environ.get(k) for k in UMGEBUNG}
    os.environ.update(UMGEBUNG)
    try:
        import PyQt6.QtWebEngineWidgets  # noqa: F401
    except ImportError as x:
        sys.exit("V's DRONE needs one more package on Linux: PyQt6-WebEngine "
                 f"(Arch: python-pyqt6-webengine, Fedora: python3-pyqt6-webengine, Debian: python3-pyqt6.qtwebengine) [{x}]")
    import ebene
    import uebersetzer
    m = laden(skript)
    lage, x, roh = uebersetzer.Lage(), uebersetzer.X11Tasten(), uebersetzer.RohTasten()

    def taste(vk):
        ks = uebersetzer.keysym(vk)
        return x.gedrueckt(ks) or roh.gedrueckt(x.code(ks))

    einbauen(m, lage, lambda: uebersetzer.schirm_von(lage), taste, Maus(), Pads(), ebene,
             roh.unten.clear)
    gebaut = m.Overlay.__init__

    def init(self):
        gebaut(self)
        for k, v in vorher.items():  # gilt nur für dieses Fenster
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    m.Overlay.__init__ = init
    sys.argv = [skript, *sys.argv[2:]]
    m.main()


if __name__ == "__main__":
    main(sys.argv[1])
