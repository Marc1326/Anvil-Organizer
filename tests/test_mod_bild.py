"""Vorschaubild von Nexus im Kasten Mod-Details (Marc 30.11.2026)."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

from anvil.core import nexus_picture as np_mod
from anvil.core.nexus_picture import PictureLoader, cache_file
from anvil.widgets.mod_details_panel import ModDetailsPanel
from tests.test_aufbau_details import _INSTANZ

URL = "https://staticdelivery.nexusmods.com/mods/3333/images/4711/bild.png"


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _png(pfad, breite=320, hoehe=180):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pix = QPixmap(breite, hoehe)
    pix.fill(QColor("#3fb6a8"))
    assert pix.save(str(pfad), "PNG")
    return pfad


# ── Zwischenspeicher ─────────────────────────────────────────────────

def test_dateiname_haengt_an_der_adresse(tmp_path):
    a = cache_file(tmp_path, "cyberpunk2077", 4711, URL)
    b = cache_file(tmp_path, "cyberpunk2077", 4711, URL.replace("bild", "neu"))
    assert a.parent == tmp_path and a.suffix == ".png"
    assert a.name.startswith("cyberpunk2077_4711_")
    assert a != b
    # Fremde Zeichen im Spielnamen landen nicht im Pfad
    assert "/" not in cache_file(tmp_path, "../x", 1, URL).name


def test_vorhandenes_bild_kommt_ohne_netz(app, tmp_path, monkeypatch):
    monkeypatch.setattr(np_mod.urllib.request, "urlopen",
                        lambda *a, **k: pytest.fail("kein Netz erwartet"))
    datei = _png(cache_file(tmp_path, "cyberpunk2077", 4711, URL))
    lader = PictureLoader(tmp_path)
    assert lader.picture("cyberpunk2077", 4711, URL) == datei


def test_nur_nexus_adressen_und_echte_ids(app, tmp_path, monkeypatch):
    monkeypatch.setattr(np_mod.urllib.request, "urlopen",
                        lambda *a, **k: pytest.fail("kein Netz erwartet"))
    lader = PictureLoader(tmp_path)
    assert lader.picture("g", 1, "https://example.com/bild.png") is None
    assert lader.picture("g", 1, "http://staticdelivery.nexusmods.com/b.png") is None
    assert lader.picture("g", 0, URL) is None
    assert lader.picture("g", 1, "") is None


def test_laden_und_fehlschlag(app, tmp_path, monkeypatch):
    import time
    daten = _png(tmp_path / "quelle.png").read_bytes()

    class _Antwort:
        def __init__(self, url, inhalt):
            self._url, self._inhalt = url, inhalt

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def geturl(self):
            return self._url

        def read(self, _n):
            return self._inhalt

    aufrufe = []

    def urlopen(anfrage, timeout=0):
        url = anfrage.full_url
        aufrufe.append(url)
        if "kaputt" in url:
            raise OSError("weg")
        if "seite" in url:
            return _Antwort(url, b"<html>Fehler</html>")
        if "umleitung" in url:
            return _Antwort("https://example.com/b.png", daten)
        return _Antwort(url, daten)

    monkeypatch.setattr(np_mod.urllib.request, "urlopen", urlopen)
    cache = tmp_path / "cache"
    lader = PictureLoader(cache)
    fertig = []
    lader.loaded.connect(fertig.append)
    assert lader.picture("g", 5, URL) is None
    for _ in range(200):
        app.processEvents()
        if fertig:
            break
        QApplication.processEvents()
        import time
        time.sleep(0.01)
    assert fertig and fertig[0] == str(cache_file(cache, "g", 5, URL))
    assert lader.picture("g", 5, URL) is not None
    # Gescheitert: in dieser Sitzung kein zweiter Versuch
    kaputt = URL.replace("bild", "kaputt")
    lader.picture("g", 6, kaputt)
    for _ in range(100):
        app.processEvents()
        if kaputt in aufrufe and not lader._laufend:
            break
        import time
        time.sleep(0.01)
    lader.picture("g", 6, kaputt)
    assert aufrufe.count(kaputt) == 1
    # Kein Bild (HTML-Seite) und Weiterleitung weg von Nexus: nichts gespeichert
    for teil, mid in (("seite", 7), ("umleitung", 8)):
        url = URL.replace("bild", teil)
        lader.picture("g", mid, url)
        for _ in range(100):
            app.processEvents()
            if url in aufrufe and not lader._laufend:
                break
            time.sleep(0.01)
        assert not cache_file(cache, "g", mid, url).exists(), teil
    assert len(fertig) == 1
    assert not list(cache.glob("*.part"))
    from PySide6.QtCore import QThread
    for faden in lader.findChildren(QThread):
        faden.wait(2000)


# ── Anzeige im Kasten ────────────────────────────────────────────────

def test_kasten_zeigt_bild_und_raeumt_auf(app, tmp_path):
    from anvil.core.mod_entry import ModEntry
    mod = tmp_path / "mods" / "Beta"
    mod.mkdir(parents=True)
    daten = dict(mod_name="Beta", mod_path=str(mod), all_mods=[], game_plugin=None,
                 category_manager=None, mod_entry=ModEntry(name="Beta"),
                 installed_nexus_ids={}, requirements_cache=None, mod_index=None,
                 archive_hashes={})
    panel = ModDetailsPanel()
    panel.resize(360, 600)
    panel.set_provider(lambda f: daten if f == "Beta" else None)
    panel.show()
    # Ohne Mod kein Bild
    panel.set_picture(str(_png(tmp_path / "b.png")))
    assert not panel.has_picture()
    panel.show_mod("Beta")
    assert not panel._picture.isVisibleTo(panel)
    panel.set_picture(str(tmp_path / "b.png"))
    app.processEvents()
    assert panel.has_picture() and panel._picture.isVisibleTo(panel)
    assert panel._picture.height() <= panel._picture.width() * 9 / 16 + 1
    klicks = []
    panel.picture_clicked.connect(lambda: klicks.append(1))
    from PySide6.QtTest import QTest
    QTest.mouseClick(panel._picture, Qt.MouseButton.LeftButton)
    assert klicks == [1]
    # Unlesbare Datei: kein Bild, kein Platz
    panel.set_picture(str(tmp_path / "fehlt.png"))
    assert not panel.has_picture() and not panel._picture.isVisibleTo(panel)
    panel.set_picture(str(tmp_path / "b.png"))
    panel.show_mod(None)
    assert not panel.has_picture()
    panel.deleteLater()


# ── Im Hauptfenster ──────────────────────────────────────────────────

_WARTEN = """
from PySide6.QtCore import QEventLoop, QTimer
def warten(ms=300):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
"""


def test_hauptfenster_zeigt_bild_und_fragt_einmal_nach(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + _WARTEN + f"""
from PySide6.QtGui import QPixmap, QColor
from anvil.core.base_dir import anvil_base_paths
from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
from anvil.core.nexus_picture import cache_file
URL = {URL!r}
mods = inst / ".mods"
# Beta hat Nexus-ID 4711, aber noch keine Bild-Adresse
fragen = []
fenster._nexus_api.has_api_key = lambda: True
fenster._nexus_api.picture_info = lambda g, i: fragen.append((g, i))
panel = fenster._details_panel
fenster._mod_list_view.select_mod_by_folder_name("Beta")
warten()
ergebnis["fragen"] = list(fragen)
ergebnis["bild_vorher"] = panel.has_picture()
# Noch einmal zeigen: nicht erneut fragen
fenster._mod_list_view.select_mod_by_folder_name("Alpha")
warten()
fenster._mod_list_view.select_mod_by_folder_name("Beta")
warten()
ergebnis["fragen2"] = len(fragen)
# Nexus antwortet; das Bild liegt schon im Zwischenspeicher
spiel = fragen[0][0]
pix = QPixmap(320, 180); pix.fill(QColor("#3fb6a8"))
ziel = cache_file(anvil_base_paths().nexus_pictures, spiel, 4711, URL)
ziel.parent.mkdir(parents=True, exist_ok=True)
pix.save(str(ziel), "PNG")
fenster._on_nexus_response(f"mod_picture:{{spiel}}:4711",
                           {{"mod_id": 4711, "picture_url": URL}})
warten()
ergebnis["meta"] = read_meta_ini(mods / "Beta").get("nexusPicture", "")
ergebnis["bild"] = panel.has_picture()
# Antwort fuer ein anderes Spiel (Instanz gewechselt): nichts schreiben
fenster._on_nexus_response("mod_picture:anderesspiel:4711",
                           {{"mod_id": 4711, "picture_url": URL + "?x"}})
ergebnis["meta_fremd"] = read_meta_ini(mods / "Beta").get("nexusPicture", "")
# Alpha (ohne Nexus-ID) zeigt kein Bild und fragt nicht
fenster._mod_list_view.select_mod_by_folder_name("Alpha")
warten()
ergebnis["alpha_bild"] = panel.has_picture()
ergebnis["fragen3"] = len(fragen)
# Fehler bei der Bild-Abfrage: keine Meldung in der Statuszeile
fenster.statusBar().clearMessage()
fenster._on_nexus_error(f"mod_picture:{{spiel}}:99", "404")
ergebnis["status"] = fenster.statusBar().currentMessage()
""")
    assert ergebnis["fragen"] and ergebnis["fragen"][0][1] == 4711
    assert not ergebnis["bild_vorher"]
    assert ergebnis["fragen2"] == 1
    assert ergebnis["meta"] == URL
    assert ergebnis["bild"]
    assert ergebnis["meta_fremd"] == URL
    assert not ergebnis["alpha_bild"]
    assert ergebnis["fragen3"] == 1
    assert ergebnis["status"] == ""


def test_nexus_abfrage_speichert_bild_adresse(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + f"""
from anvil.core.mod_metadata import read_meta_ini
mods = inst / ".mods"
fenster._pending_query_path = mods / "Gamma"
fenster._on_nexus_response("query_mod_info:cyberpunk2077:77",
    {{"mod_id": 77, "name": "Gamma", "version": "1", "picture_url": {URL!r}}})
ergebnis["meta"] = read_meta_ini(mods / "Gamma").get("nexusPicture", "")
""")
    assert ergebnis["meta"] == URL


@pytest.fixture
def hauptfenster_prozess(hauptfenster_prozess):
    def ausfuehren(code: str) -> dict:
        return hauptfenster_prozess(code, design="Anvil Cyberpunk")
    return ausfuehren


def test_nxm_download_merkt_sich_die_bild_adresse(tmp_path):
    from anvil.core.download_manager import DownloadManager, DownloadTask
    import configparser
    task = DownloadTask(download_id=1, url="https://x", file_name="a.zip",
                        save_path=tmp_path / "a.zip", game="cyberpunk2077",
                        mod_id=5, mod_name="A 100%", mod_picture=URL)
    DownloadManager._write_meta(None, task)
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(tmp_path / "a.zip.meta", encoding="utf-8")
    assert cp["General"]["nexusPicture"] == URL
    assert cp["General"]["name"] == "A 100%"
