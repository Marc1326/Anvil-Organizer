"""Flug-Programm von V's DRONE unter Linux (anvil/data/phone/drohne.py)."""
import importlib.util
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

PHONE = Path(__file__).resolve().parents[1] / "anvil" / "data" / "phone"
A, HOCH = 0x130, 0x11


@pytest.fixture
def drohne(monkeypatch):
    monkeypatch.syspath_prepend(str(PHONE))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    spec = importlib.util.spec_from_file_location("drohne_test", PHONE / "drohne.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_nur_die_drohne_wird_umgeleitet(drohne):
    eigen = ["python3", "/spiel/mods/VDrone/companion/drone_overlay.py", "--x"]
    assert drohne.umleiten(eigen) == ["python3", str(PHONE / "drohne.py"), *eigen[1:]]
    for fremd in (["python3", "/spiel/mods/OnlySins/companion/drone_overlay.py"], ["taskkill"]):
        assert drohne.umleiten(fremd) == fremd


def _roh(achsen, mit, ohne):
    zahl = lambda w: struct.pack("<iI", int(w // 1), int(w % 1 * 2 ** 32))
    maske = sum(1 << a for a in achsen)
    kopf = bytearray(22)
    kopf[12:14] = (1).to_bytes(2, "little")
    return bytes(kopf) + struct.pack("<I", maske) + b"".join(map(zahl, [*mit, *ohne]))


@pytest.mark.parametrize("achsen, mit, ohne, soll", [
    ([0, 1], [9, 9], [3, -2], (3, -2)), ([1], [9], [-0.5], (0, -0.5)),
    ([0, 1, 3], [9, 9, 9], [1.25, 0, 15], (1.25, 0)), ([3], [15], [15], (0, 0))])
def test_mausbewegung_ohne_beschleunigung(drohne, achsen, mit, ohne, soll):
    assert drohne.bewegung(_roh(achsen, mit, ohne)) == soll


def test_kleine_bewegungen_gehen_nicht_verloren(drohne):
    maus = drohne.Maus.__new__(drohne.Maus)
    maus.weg, maus._sperre = [0.0, 0.0], drohne.threading.Lock()
    summe = [0, 0]
    for _ in range(10):
        maus.weg = [maus.weg[0] + 0.5, maus.weg[1] - 0.5]
        dx, dy = maus.nimm()
        summe = [summe[0] + dx, summe[1] + dy]
    assert summe == [5, -5]


@pytest.fixture
def geraet(drohne, tmp_path, monkeypatch):
    """Ein Eingabegerät, das auf die Fragen an den Kernel antwortet."""
    g = SimpleNamespace(knoepfe={A, 0x133}, achsen={n: (128, 0, 255) for n in range(6)} | {HOCH: (0, -1, 1)},
                        unten=set(), hersteller=0x045E, weg=False)

    def ioctl(_fd, frage, puffer):
        nummer = frage & 0xFF
        if g.weg:
            raise OSError
        if nummer == 0x02:
            return struct.pack("4H", 3, g.hersteller, 0, 0)
        if nummer >= 0x40:
            return struct.pack("6i", *g.achsen[nummer - 0x40], 0, 0, 0)
        bits = {0x21: g.knoepfe, 0x23: g.achsen, 0x18: g.unten}[nummer]
        return sum(1 << b for b in bits).to_bytes(len(puffer), "little")

    monkeypatch.setattr(drohne.fcntl, "ioctl", ioctl)
    (tmp_path / "event1").touch()
    g.pads = drohne.Pads(str(tmp_path / "event*"))
    return g


def test_gamepad_lesen(geraet):
    ruhig = geraet.pads.lies(suchen=True)
    assert ruhig["buttons"] == 0 and abs(ruhig["lx"]) < 200 and ruhig["lt"] > 0.4
    geraet.unten, geraet.achsen[1], geraet.achsen[HOCH] = {A, 0x133}, (0, 0, 255), (-1, -1, 1)
    wert = geraet.pads.lies(suchen=False)
    assert wert["buttons"] == 0x1000 | 0x4000 | 1 and wert["ly"] == 32767  # A, X, Steuerkreuz hoch


def test_playstation_dreieck_ist_y(geraet):
    geraet.hersteller, geraet.unten = 0x054C, {0x133}
    assert geraet.pads.lies(suchen=True)["buttons"] == 0x8000


def test_tastatur_die_sich_als_gamepad_ausgibt(geraet):
    geraet.achsen.update({n: (0, 0, 510) for n in range(6)})
    assert geraet.pads.lies(suchen=True) is None


def test_ohne_sticks_kein_gamepad_und_abziehen(geraet):
    stick = geraet.achsen.pop(3)
    assert geraet.pads.lies(suchen=True) is None and not geraet.pads.offen
    geraet.achsen[3] = stick
    assert geraet.pads.lies(suchen=True)
    geraet.weg = True
    assert geraet.pads.lies(suchen=False) is None and not geraet.pads.offen


@pytest.fixture
def mod(drohne):
    """Das Programm der Mod, klein nachgebaut."""
    class Overlay:
        _fg, _mode, _linger_until, zu_sehen = None, "off", 0, False

        def _js(self, code):
            self.js = code

        def hide(self):
            self.zu_sehen = False

        def show(self):
            self.zu_sehen = True

        def isVisible(self):
            return self.zu_sehen

        def windowHandle(self):
            return "fenster"

        def resize(self, _groesse):
            pass

    m = SimpleNamespace(Overlay=Overlay, QAbstractNativeEventFilter=object, stick=lambda v: v / 32767)
    m.lage = SimpleNamespace(pid=1, vorne=-1, schirm="DP-1")
    m.maus = SimpleNamespace(unten={1}, an=False, geht=True, nimm=lambda: (4, 2))
    m.pads = SimpleNamespace(lies=lambda suchen: None)
    m.ebenen = []
    schirm = SimpleNamespace(geometry=lambda: SimpleNamespace(size=lambda: None))
    drohne.einbauen(m, m.lage, lambda: schirm, lambda vk: vk == 0x57, m.maus, m.pads,
                    SimpleNamespace(machen=lambda *a: m.ebenen.append(a)),
                    lambda: setattr(m, "los", True))
    return m


def test_tasten_nur_wenn_das_spiel_vorne_ist(mod):
    unten = mod.user32.GetAsyncKeyState
    assert unten(0x57) and unten(1) and not unten(2) and not unten(0x41)
    mod.lage.vorne = -3
    assert not unten(0x57) and not unten(1)


def test_maus_zaehlt_nur_im_flug(mod):
    roh = mod.RawMouse()
    assert roh.register(0) and roh.take() == (0, 0) and not mod.maus.an
    roh.enabled = True
    assert roh.take() == (0, 0) and mod.maus.an  # was vor dem Flug kam, zählt nicht
    assert roh.take() == (4, 2)


def test_ohne_gamepad(mod):
    assert mod.read_pad()["connected"] is False
    mod.pads.lies = lambda suchen: {"lx": 32767, "ly": 0, "rx": 0, "ry": 0, "lt": 0, "rt": 1.0, "buttons": 1}
    assert mod.read_pad()["lx"] == 1 and mod.read_pad(full=False)["connected"] is True
    assert mod.read_pad(full=False)["lx"] == 0


def test_fenster_nur_ueber_dem_spiel(mod):
    o = mod.Overlay()
    o.follow_game()
    assert not o.zu_sehen and o._fg is True
    o._mode = "fly"
    o.follow_game()
    assert o.zu_sehen and len(mod.ebenen) == 1
    mod.lage.vorne = 0  # Handy offen: weiter zu sehen, aber keine Tasten
    o.follow_game()
    assert o.zu_sehen and o._fg is False
    mod.lage.vorne = -3
    o.follow_game()
    assert not o.zu_sehen


def test_taste_haengt_nach_fensterwechsel_nicht(mod):
    o = mod.Overlay()
    o.follow_game()
    assert not hasattr(mod, "los") and mod.maus.unten
    mod.lage.vorne = 0
    o.follow_game()
    assert mod.los and not mod.maus.unten


def test_gamepad_im_flug_wieder_angesteckt(geraet, drohne, monkeypatch):
    uhr = SimpleNamespace(monotonic=lambda: uhr.jetzt, jetzt=100)
    monkeypatch.setattr(drohne, "time", uhr)
    assert geraet.pads.lies(suchen=True)
    geraet.weg = True
    assert geraet.pads.lies(suchen=False) is None
    geraet.weg = False
    assert geraet.pads.lies(suchen=False) is None  # höchstens einmal je Sekunde
    uhr.jetzt = 102
    assert geraet.pads.lies(suchen=False)
