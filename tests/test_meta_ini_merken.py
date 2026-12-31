"""meta.ini wird je Mod nur einmal gelesen, solange sie gleich bleibt.

Ein Klick auf einen Körper-Knopf las sie bei gut 1000 Mods fast 5000-mal und
hielt das Fenster zwei Sekunden an.
"""

import os
import time

import pytest

from anvil.core import mod_metadata as M


@pytest.fixture
def mod(tmp_path):
    M._merker.clear()
    M.write_meta_ini(tmp_path, {"version": "1.0", "name": "Eins"})
    return tmp_path


@pytest.fixture
def gelesen(monkeypatch):
    zahl = []
    echt = M.configparser.ConfigParser.read
    monkeypatch.setattr(M.configparser.ConfigParser, "read",
                        lambda self, *a, **k: (zahl.append(1), echt(self, *a, **k))[1])
    return zahl


def _spaeter(monkeypatch, sekunden=60):
    jetzt = time.time_ns()
    monkeypatch.setattr(M.time, "time_ns", lambda: jetzt + sekunden * 10**9)


def test_nur_einmal_lesen(mod, gelesen, monkeypatch):
    _spaeter(monkeypatch)
    assert all(M.read_meta_ini(mod)["version"] == "1.0" for _ in range(5))
    assert len(gelesen) == 1


def test_wer_das_ergebnis_aendert_aendert_nicht_den_merker(mod, monkeypatch):
    _spaeter(monkeypatch)
    for _ in range(2):
        daten = M.read_meta_ini(mod)
        assert daten["version"] == "1.0"
        daten["version"] = "kaputt"


def test_aenderung_wird_sofort_gesehen(mod, monkeypatch):
    _spaeter(monkeypatch)
    M.read_meta_ini(mod)
    M.write_meta_ini(mod, {"version": "2.0"})       # gleich lang
    assert M.read_meta_ini(mod)["version"] == "2.0"
    # Ersetzt durch eine Datei mit altem Datum und gleicher Größe
    ini = mod / "meta.ini"
    alt = ini.stat()
    neu = mod / "neu.ini"
    neu.write_text(ini.read_text(encoding="utf-8").replace("2.0", "3.0"), encoding="utf-8")
    os.utime(neu, ns=(alt.st_atime_ns, alt.st_mtime_ns))
    os.replace(neu, ini)
    assert M.read_meta_ini(mod)["version"] == "3.0"
    ini.unlink()
    assert M.read_meta_ini(mod) == {}


def test_frisch_geschrieben_wird_nicht_gemerkt(mod, gelesen):
    """Zwei Schreiber im selben Augenblick: Zeit und Größe wären gleich."""
    M.read_meta_ini(mod)
    M.read_meta_ini(mod)
    assert len(gelesen) == 2
