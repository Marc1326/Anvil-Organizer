"""Die Mod-Liste zeigt in der Spalte Version, wenn Nexus etwas Neueres hat.

Anlass: Nach Cyberpunk 2.5 waren viele Mods veraltet, Anvil zeigte keine.
Mit eigener Version entscheidet der Versionsvergleich, ohne eigene Version
das Datum der letzten Änderung auf Nexus (``nexusUpdated``).
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from anvil.core.mod_entry import ModEntry, _build_entry
from anvil.models._mod_list_model.rows import mod_entry_to_row, update_info
from anvil.models.mod_list_model import COL_NAME, COL_VERSION, ModListModel

INSTALLIERT = "2026-03-01T10:00:00+00:00"
TS = datetime.fromisoformat(INSTALLIERT).timestamp()


def _mod(**k) -> ModEntry:
    werte = dict(name="M", nexus_id=3850, install_date=INSTALLIERT)
    werte.update(k)
    return ModEntry(**werte)


@pytest.mark.parametrize("eigen, neu, ignoriert, erwartet", [
    ("3.2.1", "4.1.8", "", ("version", "3.2.1", "4.1.8")),
    ("v1.9", "1.10", "", ("version", "v1.9", "1.10")),     # natuerliche Reihenfolge
    ("4.1.8", "4.1.8", "", ()),
    ("5.5.0", "5.4.0", "", ()),                              # eigene ist neuer
    ("3.2.1", "4.1.8", "4.1.8", ()),                         # bewusst uebergangen
    ("3.2.1", "", "", ()),                                   # nie abgefragt
])
def test_versionsvergleich(eigen, neu, ignoriert, erwartet):
    m = _mod(version=eigen, newest_version=neu, ignored_version=ignoriert)
    assert update_info(m, TS) == erwartet


def test_ohne_version_zaehlt_das_nexus_datum():
    spaeter = int(TS) + 86400
    assert update_info(_mod(nexus_updated=spaeter), TS) == ("date", spaeter)
    assert update_info(_mod(nexus_updated=int(TS) - 86400), TS) == ()
    # Eine Minute Luft zwischen den Uhren
    assert update_info(_mod(nexus_updated=int(TS) + 30), TS) == ()


def test_ohne_installationsdatum_oder_nexus_id_nichts():
    assert update_info(_mod(nexus_updated=int(TS) + 86400), 0.0) == ()
    assert update_info(_mod(nexus_id=0, version="1", newest_version="2"), TS) == ()
    assert update_info(_mod(is_separator=True, version="1", newest_version="2"), TS) == ()


def test_meta_ini_wird_gelesen(tmp_path: Path):
    d = tmp_path / "ACU"
    d.mkdir()
    (d / "meta.ini").write_text(
        "[General]\nmodid = 3850\nversion = 3.2.1\nnewestVersion = 4.1.8\n"
        "ignoredVersion = \nnexusUpdated = 1792772653\n"
        "[installed]\ninstallDate = 2026-03-01T10:00:00+00:00\n",
        encoding="utf-8")
    e = _build_entry("ACU", True, 0, tmp_path)
    assert (e.newest_version, e.nexus_updated, e.nexus_id) == ("4.1.8", 1792772653, 3850)
    assert mod_entry_to_row(e).update_info == ("version", "3.2.1", "4.1.8")


def test_kaputtes_datum_stoert_nicht(tmp_path: Path):
    d = tmp_path / "X"
    d.mkdir()
    (d / "meta.ini").write_text("[General]\nmodid = 5\nnexusUpdated = gestern\n",
                                encoding="utf-8")
    assert _build_entry("X", True, 0, tmp_path).nexus_updated == 0


# ── Anzeige in der Liste ─────────────────────────────────────────────

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _modell(*entries):
    m = ModListModel()
    m.set_mods([mod_entry_to_row(e) for e in entries])
    return m


def test_spalte_version_zeigt_symbol_farbe_und_hinweis(app):
    m = _modell(_mod(version="3.2.1", newest_version="4.1.8"))
    idx = m.index(0, COL_VERSION)
    assert m.data(idx, Qt.ItemDataRole.DecorationRole) is not None
    assert m.data(idx, Qt.ItemDataRole.ForegroundRole) is not None
    tipp = m.data(idx, Qt.ItemDataRole.ToolTipRole)
    assert "3.2.1" in tipp and "4.1.8" in tipp
    # Nur die Spalte Version, nicht der Name
    assert m.data(m.index(0, COL_NAME), Qt.ItemDataRole.DecorationRole) is None


def test_datum_im_hinweis(app):
    spaeter = int(TS) + 86400 * 3
    m = _modell(_mod(nexus_updated=spaeter))
    tipp = m.data(m.index(0, COL_VERSION), Qt.ItemDataRole.ToolTipRole)
    datum = datetime.fromtimestamp(spaeter).strftime("%Y-%m-%d")
    assert datum in tipp


def test_aktuelle_mod_unauffaellig(app):
    m = _modell(_mod(version="4.1.8", newest_version="4.1.8"))
    idx = m.index(0, COL_VERSION)
    assert m.data(idx, Qt.ItemDataRole.DecorationRole) is None
    assert m.data(idx, Qt.ItemDataRole.ToolTipRole) is None


# ── Nexus-Antwort ────────────────────────────────────────────────────

def test_nexus_zeit_wird_als_zahl_gemerkt():
    from anvil._mainwindow.nexus import _nexus_updated
    assert _nexus_updated({"updated_timestamp": 1792772653}) == "1792772653"
    assert _nexus_updated({"updated_timestamp": "1792772653"}) == "1792772653"
    assert _nexus_updated({}) == ""
    assert _nexus_updated({"updated_timestamp": "kaputt"}) == ""


def test_texte_in_allen_sprachen():
    import json
    for datei in (Path(__file__).parent.parent / "anvil" / "locales").glob("*.json"):
        teil = json.loads(datei.read_text(encoding="utf-8"))["tooltip"]
        assert "{current}" in teil["update_newer_version"], datei.name
        assert "{newest}" in teil["update_newer_version"], datei.name
        assert "{date}" in teil["update_changed_on_nexus"], datei.name


# ── Nach Runde 1 der Prüfung ─────────────────────────────────────────

@pytest.mark.parametrize("neu, eigen, neuer", [
    ("1.0", "1", False), ("1.0.0", "1.0", False), ("2.0", "v2", False),
    ("1.5.0.0", "1.5", False),
    ("1.2-beta", "1.2", False), ("1.2", "1.2-beta", True),
    ("1.2-beta2", "1.2-beta1", True), ("1.3.0d", "1.3.0c", True),
    ("1.10", "v1.9", True), ("12.0", "2.2", True), ("v0.21b", "v0.21b", False),
    # Nullen am Ende eines Abschnitts, nicht nur der ganzen Version
    ("2.1.1-0.16", "2.1.1.0-0.16", False), ("1a", "1.0a", False),
    ("1-hotfix", "1.0-hotfix", False), ("2.1.1-0.17", "2.1.1.0-0.16", True),
    ("", "1.0", False), ("Final", "Final", False),
])
def test_gleiche_versionen_sind_kein_update(neu, eigen, neuer):
    from anvil.models._mod_list_model.rows import _version_newer
    assert _version_newer(neu, eigen) is neuer


def test_zugeklappter_trenner_zeigt_nur_echte_updates(app):
    from anvil.models._mod_list_model.rows import ModRow
    m = ModListModel()
    m._symbol_version = True
    m._collapsed_separators = {"A_separator", "B_separator"}
    sep_a = ModRow(True, "A", is_separator=True, folder_name="A_separator")
    sep_b = ModRow(True, "B", is_separator=True, folder_name="B_separator")
    aktuell = mod_entry_to_row(_mod(version="4.1.8", newest_version="4.1.8"))
    alt = mod_entry_to_row(_mod(version="3.2.1", newest_version="4.1.8"))
    m.set_mods([sep_a, aktuell, sep_b, alt])
    m._is_separator_collapsed = lambda name: True
    deko = Qt.ItemDataRole.DecorationRole
    assert m.data(m.index(0, COL_VERSION), deko) is None
    assert m.data(m.index(2, COL_VERSION), deko) is not None


def test_alle_ersetzen_nimmt_die_alte_fassung_nicht_mit():
    from anvil._mainwindow.install import _NUR_ALTE_FASSUNG
    for schluessel in ("version", "newestVersion", "ignoredVersion", "nexusUpdated",
                       "installDate", "installationFile"):
        assert schluessel in _NUR_ALTE_FASSUNG


def test_nach_der_pruefung_wird_die_liste_neu_geladen():
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.install import _InstallMixin
    w = SimpleNamespace(_update_check_queue=[], _update_check_changed=True,
                        _reload_mod_list=mock.Mock())
    _InstallMixin._update_check_next(w)
    w._reload_mod_list.assert_called_once()
    _InstallMixin._update_check_next(w)
    w._reload_mod_list.assert_called_once()  # nur einmal


def test_datums_platzhalter_zaehlt_als_keine_version():
    # Aeltere meta.ini: version = d<Jahr>.<Monat>.<Tag>.0, oft ohne installDate
    tag = datetime(2025, 11, 12, tzinfo=timezone.utc).timestamp()
    alt = _mod(version="d2025.11.12.0", newest_version="1.19.0", install_date="",
               nexus_updated=int(tag) + 30 * 86400)
    assert update_info(alt, 0.0) == ("date", int(tag) + 30 * 86400)
    frisch = _mod(version="d2025.11.12.0", newest_version="1.19.0", install_date="",
                  nexus_updated=int(tag) - 86400)
    assert update_info(frisch, 0.0) == ()
    # Kaputtes Datum stuerzt nicht ab
    assert update_info(_mod(version="d2025.13.40.0", nexus_updated=int(tag)), 0.0) == ()


def test_platzhalter_vor_dem_upload_kein_fehlalarm():
    # Echter Fall "Intern Outfit - Solo": Platzhalter 08.06., Datei am 25.06.
    # hochgeladen, Seite 11 Minuten danach geaendert -- installiert ist das Neueste
    m = _mod(version="d2024.6.8.0", install_date="", newest_version="1.1",
             installation_file="Mason Intern Shirt-15168-1-2-1719286989.zip",
             nexus_updated=1719287686)
    assert update_info(m, 0.0) == ()
    # Spaeter geaendert: dann schon
    m.nexus_updated = 1719286989 + 3 * 86400
    assert update_info(m, 0.0) == ("date", 1719286989 + 3 * 86400)


def test_hochladezeit_aus_dem_dateinamen():
    from anvil.core.nexus_filename_parser import extract_upload_time
    assert extract_upload_time("Mason Intern Shirt-15168-1-2-1719286989.zip") == 1719286989
    assert extract_upload_time("RED4ext-2380-1-31-1-1773012345 (1).zip") == 1773012345
    iso = "ACU - Character Customization 3850 4.1.8 2026-11-15T18-43Z Co8doeH8P.zip"
    assert extract_upload_time(iso) == int(
        datetime(2026, 11, 15, 18, 43, tzinfo=timezone.utc).timestamp())
    assert extract_upload_time("Mod ohne Zeit.zip") == 0
