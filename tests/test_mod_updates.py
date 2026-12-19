"""Update-Pruefung: neueste Fassung genau der installierten Datei.

Die Antworten sind echten Nexus-Antworten nachgebaut (Cyberpunk, NCA 2.3.2
mit Nachfolger-Kette und als alt markierten Dateien).
"""

from __future__ import annotations

import errno
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from anvil.core import nexus_updates as nu
from anvil.core.mod_entry import ModEntry, _build_entry
from anvil.models._mod_list_model.rows import update_info

NOW = 1_800_000_000

FILES = {
    "files": [
        {"file_id": 100, "name": "Main", "version": "1.0", "category_name": "OLD_VERSION",
         "file_name": "Mod-1-1-0-1700000000.zip", "uploaded_timestamp": 1700000000},
        {"file_id": 101, "name": "Main", "version": "1.1", "category_name": "OLD_VERSION",
         "file_name": "Mod-1-1-1-1710000000.zip", "uploaded_timestamp": 1710000000},
        {"file_id": 102, "name": "Main", "version": "1.2", "category_name": "MAIN",
         "file_name": "Mod-1-1-2-1720000000.zip", "uploaded_timestamp": 1720000000},
        {"file_id": 200, "name": "Lite", "version": "2.0", "category_name": "OLD_VERSION",
         "file_name": "Lite-1-2-0-1705000000.zip", "uploaded_timestamp": 1705000000},
        {"file_id": 300, "name": "Option", "version": "1.0", "category_name": "OPTIONAL",
         "file_name": "Option-1-1-0-1701000000.zip", "uploaded_timestamp": 1701000000},
    ],
    "file_updates": [
        {"old_file_id": 100, "new_file_id": 101},
        {"old_file_id": 101, "new_file_id": 102},
    ],
}


def _ref(**k):
    werte = dict(folder="Mod", mod_id=1)
    werte.update(k)
    return nu.ModRef(**werte)


# ── Reine Logik ──────────────────────────────────────────────────────

def test_kette_bis_zum_ende():
    assert nu.chain(FILES["file_updates"], 100) == [101, 102]
    assert nu.chain(FILES["file_updates"], 102) == []
    assert nu.chain([{"old_file_id": 1, "new_file_id": 2},
                     {"old_file_id": 2, "new_file_id": 1}], 1) == [2]


def _kette(*glieder, versteckt=()):
    files = [{"file_id": fid, "version": str(fid), "category_name": kat,
              "file_name": f"f{fid}.zip"} for fid, kat in glieder if fid not in versteckt]
    ups = [{"old_file_id": a[0], "new_file_id": b[0], "old_file_name": f"f{a[0]}.zip"}
           for a, b in zip(glieder, glieder[1:])]
    return {"files": files, "file_updates": ups}


def test_kette_endet_beim_letzten_aktiven():
    # Ende zurueckgezogen -> der Nachfolger davor gilt
    daten = _kette((1, "OLD_VERSION"), (2, "MAIN"), (3, "ARCHIVED"))
    r = nu.evaluate(_ref(file_id=1), daten, 0, NOW)
    assert (r.newest_file_id, r.newest_version) == (2, "2")
    # Ende versteckt -> ebenso
    daten = _kette((1, "OLD_VERSION"), (2, "MAIN"), (3, "MAIN"), versteckt=(3,))
    assert nu.evaluate(_ref(file_id=1), daten, 0, NOW).newest_file_id == 2


def test_versteckte_eigene_datei_ueber_die_kette():
    daten = _kette((1, "OLD_VERSION"), (2, "MAIN"), versteckt=(1,))
    r = nu.evaluate(_ref(installation_file="f1_1.zip"), daten, 0, NOW)
    assert (r.file_id, r.newest_file_id, r.file_category) == (1, 2, "ARCHIVED")
    r = nu.evaluate(_ref(file_id=1), daten, 0, NOW)
    assert (r.file_id, r.newest_file_id) == (1, 2)


@pytest.mark.parametrize("name, erwartet", [
    ("Mod-1-1-0-1700000000.zip", 100),
    ("mod-1-1-0-1700000000.ZIP", 100),
    ("Mod-1-1-0-1700000000_1.zip", 100),       # Kopie im Download-Ordner
    ("Mod-1-1-0-1700000000 (2).zip", 100),
    ("Ganz anders.zip", None),
    ("", None),
])
def test_eigene_datei_am_archivnamen(name, erwartet):
    f = nu.find_own_file(FILES["files"], _ref(installation_file=name))
    assert (f["file_id"] if f else None) == erwartet


def test_titel_nur_wenn_eindeutig_version_allein_nie():
    files = [
        {"file_id": 1, "name": "VTK Vanilla HD - Body", "version": "3.3", "category_name": "MAIN"},
        {"file_id": 2, "name": "VTK Vanilla HD - Head", "version": "3.4", "category_name": "MAIN"},
    ]
    assert nu.find_by_title(files, _ref(folder="VTK_Vanilla_HD - Head"))["file_id"] == 2
    # Gleiche Version wie die Body-Datei -- trotzdem keine Zuordnung
    assert nu.find_by_title(files, _ref(folder="Kopf", version="3.3")) is None
    # Ueber evaluate kommt der Titel ebenfalls zum Zug
    r = nu.evaluate(_ref(folder="VTK_Vanilla_HD - Head"), {"files": files}, 0, NOW)
    assert r.file_id == 2


def test_versteckte_kette_kommt_vor_dem_titel():
    # Ordner heisst wie die NEUE Datei, die installierte ist versteckt
    daten = {"files": [{"file_id": 2, "name": "SkyUI", "version": "1.1", "category_name": "MAIN",
                        "file_name": "SkyUI-12-1-1-1700.zip"}],
             "file_updates": [{"old_file_id": 1, "old_file_name": "SkyUI-12-1-0-1600.zip",
                               "new_file_id": 2}]}
    ref = _ref(folder="SkyUI", mod_id=12, installation_file="SkyUI-12-1-0-1600.zip")
    r = nu.evaluate(ref, daten, 0, NOW)
    assert (r.file_id, r.newest_file_id, r.newest_version) == (1, 2, "1.1")


def test_file_id_schlaegt_namen():
    f = nu.find_own_file(FILES["files"], _ref(file_id=300, installation_file="Mod-1-1-0-1700000000.zip"))
    assert f["file_id"] == 300


def test_update_ueber_die_kette():
    r = nu.evaluate(_ref(installation_file="Mod-1-1-0-1700000000.zip"), FILES, 0, NOW)
    assert (r.file_id, r.version, r.newest_file_id, r.newest_version) == (100, "1.0", 102, "1.2")
    assert r.newest_file_name == "Mod-1-1-2-1720000000.zip"
    assert r.meta()["fileid"] == "100" and r.meta()["lastUpdateCheck"] == str(NOW)


def test_aktuelle_datei_ist_kein_update():
    r = nu.evaluate(_ref(file_id=102), FILES, 0, NOW)
    assert r.newest_file_id == 102 and r.newest_version == "1.2"


def test_alte_datei_ohne_nachfolger_bekommt_hinweis():
    # Wie NCA 2.3.2: alt markiert, aber keine Kette zur Lite-Fassung
    r = nu.evaluate(_ref(file_id=200), FILES, 0, NOW)
    assert r.newest_file_id == 200 and r.file_category == "OLD_VERSION"
    assert r.newest_version == "1.2"


def test_unbekannte_datei_nur_mod_version():
    r = nu.evaluate(_ref(installation_file="Selbst gepackt.7z"), FILES, 0, NOW)
    assert (r.file_id, r.newest_file_id, r.version, r.newest_version) == (0, 0, "", "1.2")
    assert "fileid" not in r.meta() and "version" not in r.meta()


def test_dateiliste_nur_wenn_noetig():
    frisch = _ref(file_id=1, last_check=NOW - 3600)
    assert nu.needs_files(frisch, None, NOW) is False
    assert nu.needs_files(frisch, NOW - 60, NOW) is True       # danach geaendert
    assert nu.needs_files(frisch, NOW - 7200, NOW) is False    # davor geaendert
    assert nu.needs_files(_ref(), None, NOW) is True           # nie geprueft
    alt = _ref(file_id=1, last_check=NOW - 40 * 86400)
    assert nu.needs_files(alt, None, NOW) is True
    # Datei unbekannt, aber geprueft: nicht jeden Tag neu fragen
    assert nu.needs_files(_ref(last_check=NOW - 3600), None, NOW) is False


# ── Ablauf mit nachgebautem Nexus ────────────────────────────────────

class _FakeClient:
    def __init__(self, antworten, limit_bei=None):
        self.antworten = antworten
        self.pfade = []
        self.limit_bei = limit_bei
        self.stop = False

    def get(self, path):
        self.pfade.append(path)
        if self.limit_bei is not None and len(self.pfade) > self.limit_bei:
            raise nu.RateLimitReached()
        wert = self.antworten.get(path)
        if isinstance(wert, Exception):
            raise wert
        return wert


def test_pruefung_fragt_nur_geaenderte_mods():
    client = _FakeClient({
        "/games/g/mods/updated.json?period=1m": [{"mod_id": 1, "latest_file_update": NOW - 10}],
        "/games/g/mods/1/files.json": FILES,
    })
    refs = [
        _ref(folder="A", file_id=100, last_check=NOW - 3600),
        _ref(folder="B", mod_id=2, file_id=5, last_check=NOW - 3600),  # unveraendert
    ]
    ergebnisse, stats = nu.run_check(client, "g", refs, now=NOW)
    assert [r.folder for r in ergebnisse] == ["A"]
    assert "/games/g/mods/2/files.json" not in client.pfade
    assert stats.geprueft == 1 and not stats.fehler


def test_gleiche_mod_wird_nur_einmal_abgefragt():
    client = _FakeClient({"/games/g/mods/updated.json?period=1m": [],
                          "/games/g/mods/1/files.json": FILES})
    refs = [_ref(folder="A", file_id=100), _ref(folder="B", file_id=300)]
    ergebnisse, _ = nu.run_check(client, "g", refs, now=NOW)
    assert client.pfade.count("/games/g/mods/1/files.json") == 1
    assert {r.folder: r.newest_file_id for r in ergebnisse} == {"A": 102, "B": 300}


def test_md5_findet_mod_ohne_nummer():
    client = _FakeClient({
        "/games/g/mods/updated.json?period=1m": [],
        "/games/g/mods/md5_search/abc.json": [
            {"mod": {"mod_id": 1}, "file_details": {"file_id": 101}}],
        "/games/g/mods/md5_search/fff.json": None,
        "/games/g/mods/1/files.json": FILES,
    })
    refs = [_ref(folder="A", mod_id=0, md5="abc"), _ref(folder="B", mod_id=0, md5="fff")]
    ergebnisse, _ = nu.run_check(client, "g", refs, now=NOW)
    a = next(r for r in ergebnisse if r.folder == "A")
    b = next(r for r in ergebnisse if r.folder == "B")
    assert (a.mod_id, a.file_id, a.newest_file_id) == (1, 101, 102)
    # Nicht gefunden: nur als geprueft merken
    assert b.mod_id == 0 and b.meta()["lastUpdateCheck"] == str(NOW) and "modid" not in b.meta()


def test_fehler_bei_einer_mod_stoppt_nicht_den_rest():
    client = _FakeClient({
        "/games/g/mods/updated.json?period=1m": [],
        "/games/g/mods/1/files.json": OSError("kaputt"),
        "/games/g/mods/2/files.json": FILES,
    })
    refs = [_ref(folder="A"), _ref(folder="B", mod_id=2, file_id=102)]
    ergebnisse, stats = nu.run_check(client, "g", refs, now=NOW)
    assert [r.folder for r in ergebnisse] == ["B"]
    assert stats.fehler and not stats.abgebrochen


def test_abfragelimit_haelt_an_und_behaelt_ergebnisse():
    client = _FakeClient({
        "/games/g/mods/updated.json?period=1m": [],
        "/games/g/mods/1/files.json": FILES,
        "/games/g/mods/2/files.json": FILES,
    }, limit_bei=2)
    refs = [_ref(folder="A", file_id=100), _ref(folder="B", mod_id=2, file_id=100)]
    ergebnisse, stats = nu.run_check(client, "g", refs, now=NOW)
    assert stats.abgebrochen and [r.folder for r in ergebnisse] == ["A"]


def test_client_haelt_unter_dem_limit_an():
    c = nu.NexusClient("k", "ua")
    c.hourly_remaining = 5
    with pytest.raises(nu.RateLimitReached):
        c.get("/x")
    c.hourly_remaining = -1
    c.stop = True
    with pytest.raises(nu.Stopped):
        c.get("/x")


# ── Anzeige ──────────────────────────────────────────────────────────

def _mod(**k) -> ModEntry:
    werte = dict(name="M", nexus_id=1, version="1.0", last_update_check=NOW)
    werte.update(k)
    return ModEntry(**werte)


def test_anzeige_nach_datei():
    assert update_info(_mod(file_id=100, newest_file_id=102, newest_version="1.2"), 0.0) \
        == ("version", "1.0", "1.2")
    assert update_info(_mod(file_id=102, newest_file_id=102, newest_version="1.2"), 0.0) == ()
    # Archivname von frueher, Version schon aktuell (ArchiveXL-Fall)
    assert update_info(_mod(version="1.28.13", file_id=101, newest_file_id=102,
                            newest_version="1.28.13"), 0.0) == ()
    # Ohne eigene Version entscheidet die Datei
    assert update_info(_mod(version="", file_id=101, newest_file_id=102,
                            newest_version="1.2"), 0.0) == ("version", "?", "1.2")
    assert update_info(_mod(version="d2025.11.12.0", file_id=101, newest_file_id=102,
                            newest_version="1.2"), 0.0) == ("version", "d2025.11.12.0", "1.2")


def test_anzeige_alte_datei_und_ueberspringen():
    alt = _mod(version="2.3.2", file_id=200, newest_file_id=200,
               file_category="OLD_VERSION", newest_version="2.3.3")
    assert update_info(alt, 0.0) == ("old", "2.3.2", "2.3.3")
    alt.ignored_version = "2.3.3"
    assert update_info(alt, 0.0) == ()
    neu = _mod(file_id=100, newest_file_id=102, newest_version="1.2", ignored_version="1.2")
    assert update_info(neu, 0.0) == ()
    # Alt markiert, aber eigene Version ist schon die aktuelle
    assert update_info(_mod(version="1.97", file_id=1, newest_file_id=1,
                            file_category="ARCHIVED", newest_version="1.97"), 0.0) == ()


def test_ohne_pruefung_keine_anzeige():
    assert update_info(_mod(last_update_check=0, file_id=1, newest_file_id=2,
                            newest_version="9"), 0.0) == ()


def test_neue_felder_aus_meta_ini(tmp_path: Path):
    d = tmp_path / "M"
    d.mkdir()
    (d / "meta.ini").write_text(
        "[General]\nmodid = 1\nfileid = 100\nnewestFileId = 102\n"
        "newestFileName = Mod-1-1-2-1720000000.zip\nfileCategory = MAIN\n"
        "lastUpdateCheck = 1800000000\n", encoding="utf-8")
    e = _build_entry("M", True, 0, tmp_path)
    assert (e.file_id, e.newest_file_id, e.newest_file_name, e.file_category,
            e.last_update_check) == (100, 102, "Mod-1-1-2-1720000000.zip", "MAIN", NOW)


def test_filter_nur_updates():
    from anvil.widgets.filter_panel import PROP_HAS_UPDATE, _get_property_chips
    assert PROP_HAS_UPDATE in [c for c, _ in _get_property_chips()]


def test_texte_in_allen_sprachen():
    import json
    schluessel = [
        ("menu", "check_mod_updates"), ("context", "update_get"), ("context", "update_skip"),
        ("filter", "prop_has_update"), ("tooltip", "update_file_old"),
        ("updates", "title"), ("updates", "found"), ("updates", "replace_question"),
        ("updates", "manual_download"), ("updates", "backup_failed"),
        ("context", "update_unskip"), ("updates", "nothing_to_check"),
        ("updates", "download_failed"), ("updates", "install_after_game"),
        ("updates", "restored"), ("updates", "restore_failed"),
    ]
    dateien = list((Path(__file__).parent.parent / "anvil" / "locales").glob("*.json"))
    assert len(dateien) == 7
    for datei in dateien:
        daten = json.loads(datei.read_text(encoding="utf-8"))
        for teil, k in schluessel:
            assert daten[teil][k], (datei.name, teil, k)
        assert "{version}" in daten["context"]["update_skip"]
        assert "{count}" in daten["updates"]["found"]


# ── Ersetzen an gleicher Stelle ──────────────────────────────────────

def _fenster(tmp_path: Path, entries=()):
    from anvil._mainwindow.updates import _UpdatesMixin
    paths = SimpleNamespace(mods=tmp_path / ".mods", backups=tmp_path / ".backups",
                            downloads=tmp_path / "dl")
    for p in (paths.mods, paths.downloads):
        p.mkdir(parents=True, exist_ok=True)
    w = SimpleNamespace(
        _current_mod_entries=list(entries), _update_requests={}, _update_mod_requests={},
        _updates_touched=set(), _updates_queued=set(), _updates_stopped=[],
        _log_panel=mock.Mock(), _clear_install_meta=mock.Mock(),
        _update_md5_lookup=mock.Mock(return_value=(0, 0)), _owner_hidden=set(),
        _notification_center=mock.Mock(), statusBar=mock.Mock(),
        _reload_mod_list=mock.Mock(), _settings=mock.Mock(),
        # „Alle Updates holen“ laeuft hier nicht
        _update_batch_window=lambda: None, _update_batch_installed=lambda _k: None,
        _update_batch_game_started=lambda _k: False,
        _update_batch_link_failed=lambda _k, _m: False, _update_batch_key=lambda: None,
        _update_rest_mark=lambda _o: None, _game_patch_refresh=lambda *a, **k: None,
    )
    for name in ("_update_target_for", "_update_take_old", "_update_restore_old",
                 "_ctx_update_skip", "_update_skip_entry", "_on_updates_done", "_updates_report",
                 "_updates_count", "_updates_check", "_update_mod_requests_prune",
                 "_update_mod_request_add", "_update_after_success", "_updates_mark_touched",
                 "_updates_after_install", "_update_install_later", "_update_choose",
                 "_update_request_done"):
        setattr(w, name, getattr(_UpdatesMixin, name).__get__(w))
    return w, paths


def test_alte_fassung_wandert_in_die_sicherung(tmp_path: Path):
    w, paths = _fenster(tmp_path)
    alt = paths.mods / "NCA"
    alt.mkdir()
    (alt / "meta.ini").write_text("[General]\nversion = 2.3.2\ncategory = 5\n", encoding="utf-8")
    (alt / "datei.archive").write_text("x")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths):
        meta = w._update_take_old(alt)
        assert meta["category"] == "5"
        assert not alt.exists()
        # Erst nach gelungener Installation gilt das alte Archiv als frei
        w._clear_install_meta.assert_not_called()
        gesichert = paths.backups / "Mod-Updates" / "NCA (2.3.2)"
        assert (gesichert / "datei.archive").is_file()
        # Zweites Mal: kein Ueberschreiben
        alt.mkdir()
        (alt / "meta.ini").write_text("[General]\nversion = 2.3.2\n", encoding="utf-8")
        w._update_take_old(alt)
        assert (paths.backups / "Mod-Updates" / "NCA (2.3.2) 2").is_dir()


def test_angefordertes_update_ohne_rueckfrage(tmp_path: Path):
    w, paths = _fenster(tmp_path)
    (paths.mods / "NCA").mkdir()
    archiv = paths.downloads / "NCA-1-2-3.zip"
    archiv.write_text("x")
    Path(str(archiv) + ".meta").write_text("[General]\nmodID = 1\nfileID = 102\n")
    w._update_requests[(1, 102)] = "NCA"
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        assert w._update_target_for(archiv) == "NCA"
        box.question.assert_not_called()
    # Verbraucht erst, wenn die Installation gelingt
    assert w._update_requests == {(1, 102): "NCA"}
    w._update_request_done()
    assert w._update_requests == {}


def test_manueller_download_wird_erkannt(tmp_path: Path):
    from PySide6.QtWidgets import QMessageBox
    e = _mod(name="NCA", file_id=100, newest_file_id=102,
             newest_file_name="Mod-1-1-2-1720000000.zip", newest_version="1.2")
    w, paths = _fenster(tmp_path, [e])
    archiv = paths.downloads / "Mod-1-1-2-1720000000 (1).zip"   # vom Browser umbenannt
    archiv.write_text("x")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        box.StandardButton = QMessageBox.StandardButton
        box.question.return_value = QMessageBox.StandardButton.Yes
        assert w._update_target_for(archiv) == "NCA"
        box.question.return_value = QMessageBox.StandardButton.No
        assert w._update_target_for(archiv) is None
        fremd = paths.downloads / "Etwas anderes.zip"
        fremd.write_text("x")
        box.question.reset_mock()
        assert w._update_target_for(fremd) is None
        box.question.assert_not_called()


def test_scheitert_die_neue_kommt_die_alte_zurueck(tmp_path: Path):
    w, paths = _fenster(tmp_path)
    alt = paths.mods / "NCA"
    alt.mkdir()
    (alt / "meta.ini").write_text("[General]\nversion = 2.3.2\n", encoding="utf-8")
    (alt / "alt.archive").write_text("alt")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths):
        w._update_take_old(alt)
        alt.mkdir()                                   # halbe neue Fassung
        (alt / "halb.archive").write_text("halb")
        w._update_restore_old()
    assert (alt / "alt.archive").is_file() and not (alt / "halb.archive").exists()
    assert not (paths.backups / "Mod-Updates" / "NCA (2.3.2)").exists()
    # Ohne Sicherung tut der Rueckweg nichts
    w._update_restore_old()


def test_dateiseite_merkt_sich_die_mod(tmp_path: Path):
    from PySide6.QtWidgets import QMessageBox
    e = _mod(name="NCA", nexus_id=10395, file_id=173744, newest_file_id=173744)
    w, paths = _fenster(tmp_path, [e])
    (paths.mods / "NCA").mkdir()
    w._update_mod_requests[10395] = {"NCA": time.time()}
    # Von Hand geladen, ohne .meta -- die Nummer steht im Namen
    archiv = paths.downloads / "NCA Lite 10395 2.3.3 2026-11-20T10-00Z abc.zip"
    archiv.write_text("x")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        box.StandardButton = QMessageBox.StandardButton
        box.question.return_value = QMessageBox.StandardButton.Yes
        assert w._update_target_for(archiv) == "NCA"
    assert 10395 in w._update_mod_requests          # erst nach dem Erfolg weg
    w._update_request_done()
    assert w._update_mod_requests == {}


def test_md5_wenn_nichts_im_namen_steht(tmp_path: Path):
    from PySide6.QtWidgets import QMessageBox
    e = _mod(name="NCA", nexus_id=10395, file_id=1, newest_file_id=1)
    w, paths = _fenster(tmp_path, [e])
    (paths.mods / "NCA").mkdir()
    w._update_mod_requests[10395] = {"NCA": time.time()}
    w._update_md5_lookup.return_value = (10395, 5)
    archiv = paths.downloads / "umbenannt.zip"
    archiv.write_text("x")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        box.StandardButton = QMessageBox.StandardButton
        box.question.return_value = QMessageBox.StandardButton.Yes
        assert w._update_target_for(archiv) == "NCA"


def _pruef_ergebnis(tmp_path, meta_text, res, touched=()):
    w, paths = _fenster(tmp_path)
    d = paths.mods / "M"
    d.mkdir()
    (d / "meta.ini").write_text(meta_text, encoding="utf-8")
    worker = SimpleNamespace(instance=tmp_path, only=None, quiet=True, daily=True)
    w._updates_worker = worker
    w._current_instance_path = tmp_path
    w._updates_touched = set(touched)
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths):
        w._on_updates_done(worker, [res], nu.CheckStats())
    return w, (d / "meta.ini").read_text(encoding="utf-8")


def test_frischer_download_bekommt_die_datei_version(tmp_path: Path):
    res = nu.UpdateResult(folder="M", mod_id=1, file_id=7, version="1.9", checked=NOW,
                          newest_file_id=7, newest_version="1.9")
    _, text = _pruef_ergebnis(tmp_path, "[General]\nversion = 2.0\nfileid = 7\n", res)
    assert "version = 1.9" in text
    # Schon einmal geprueft: eingetragene Version bleibt
    _, text = _pruef_ergebnis(tmp_path / "b",
                              "[General]\nversion = 2.0\nfileid = 7\nlastUpdateCheck = 5\n", res)
    assert "version = 2.0" in text


def test_waehrend_der_pruefung_ersetzt_wird_verworfen(tmp_path: Path):
    res = nu.UpdateResult(folder="M", mod_id=1, file_id=1, checked=NOW)
    w, text = _pruef_ergebnis(tmp_path, "[General]\nfileid = 9\n", res, touched={"M"})
    assert "fileid = 9" in text and "lastUpdateCheck" not in text
    w._settings().setValue.assert_called_once()     # Tag trotzdem erledigt


def test_tag_gilt_nicht_als_erledigt_bei_abbruch(tmp_path: Path):
    w, paths = _fenster(tmp_path)
    worker = SimpleNamespace(instance=tmp_path, only=None, quiet=True, daily=True)
    w._updates_worker = worker
    w._current_instance_path = tmp_path
    stats = nu.CheckStats(abgebrochen=True)
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths):
        w._on_updates_done(worker, [], stats)
    w._settings().setValue.assert_not_called()
    w._notification_center.add.assert_called_once()


def test_veralteter_worker_wird_ignoriert(tmp_path: Path):
    w, paths = _fenster(tmp_path)
    w._updates_worker = None
    alt = SimpleNamespace(instance=tmp_path, only=None, quiet=True, daily=True)
    w._on_updates_done(alt, [nu.UpdateResult(folder="M")], nu.CheckStats())
    w._reload_mod_list.assert_not_called()


def test_zaehlt_nur_sichtbare_mods(tmp_path: Path):
    a = _mod(name="A", file_id=1, newest_file_id=2, newest_version="2")
    b = _mod(name="B", file_id=1, newest_file_id=2, newest_version="2")
    w, _ = _fenster(tmp_path, [a, b])
    w._owner_hidden = {"B"}
    assert w._updates_count() == 1
    assert w._updates_count({"B"}) == 0


def test_laufende_pruefung_merkt_neue_mods_vor(tmp_path: Path):
    w, _ = _fenster(tmp_path)
    w._updates_worker = object()
    assert w._updates_check(quiet=True, only={"Neu"}) is False
    assert w._updates_queued == {"Neu"}


def test_version_ueberspringen(tmp_path: Path):
    d = tmp_path / "NCA"
    d.mkdir()
    e = _mod(name="NCA", install_path=d, newest_version="2.3.3")
    w, _ = _fenster(tmp_path, [e])
    w._entry_for_row = lambda row: e
    w._ctx_update_skip(0)
    assert "ignoredVersion = 2.3.3" in (d / "meta.ini").read_text(encoding="utf-8")
    w._reload_mod_list.assert_called_once()
    w._ctx_update_skip(0, skip=False)
    assert "ignoredVersion = 2.3.3" not in (d / "meta.ini").read_text(encoding="utf-8")


def test_installation_merkt_sich_die_datei():
    from anvil._mainwindow.install import _NUR_ALTE_FASSUNG
    for k in ("fileid", "newestFileId", "newestFileName", "fileCategory", "lastUpdateCheck",
              "ignoredVersion"):
        assert k in _NUR_ALTE_FASSUNG
    quelle = (Path(__file__).parent.parent / "anvil" / "_mainwindow" / "install.py").read_text()
    assert 'nexus_data["fileid"] = dl_file_id' in quelle


# ── Runde-2-Befunde ──────────────────────────────────────────────────

def _box(box, antwort):
    from PySide6.QtWidgets import QMessageBox
    box.StandardButton = QMessageBox.StandardButton
    box.question.return_value = antwort


def test_nur_mod_bekannt_vorbelegt_nein(tmp_path: Path):
    from PySide6.QtWidgets import QMessageBox
    e = _mod(name="NCA", nexus_id=10395, file_id=1, newest_file_id=1)
    w, paths = _fenster(tmp_path, [e])
    (paths.mods / "NCA").mkdir()
    w._update_mod_request_add(10395, "NCA")
    archiv = paths.downloads / "NCA Option 10395 2.3.3 2026-11-20T10-00Z abc.zip"
    archiv.write_text("x")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        _box(box, QMessageBox.StandardButton.No)
        assert w._update_target_for(archiv) is None
        assert box.question.call_args.args[-1] == QMessageBox.StandardButton.No


def test_zwei_varianten_derselben_seite_fragen_welche(tmp_path: Path):
    a = _mod(name="NCA High", nexus_id=10395, file_id=1, newest_file_id=1)
    b = _mod(name="NCA Standard", nexus_id=10395, file_id=2, newest_file_id=2)
    w, paths = _fenster(tmp_path, [a, b])
    for n in ("NCA High", "NCA Standard"):
        (paths.mods / n).mkdir()
        w._update_mod_request_add(10395, n)
    archiv = paths.downloads / "NCA 10395 2.3.3 2026-11-20T10-00Z abc.zip"
    archiv.write_text("x")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box, \
            mock.patch("anvil._mainwindow.updates.QInputDialog") as dlg:
        dlg.getItem.return_value = ("NCA Standard", True)
        assert w._update_target_for(archiv) == "NCA Standard"
        box.question.assert_not_called()
        w._update_request_done()
        # Die andere Anfrage bleibt offen
        assert list(w._update_mod_requests[10395]) == ["NCA High"]
        w._update_mod_request_add(10395, "NCA Standard")
        keine = dlg.getItem.call_args.args[3][-1]
        dlg.getItem.return_value = (keine, True)
        assert w._update_target_for(archiv) is None


def test_anfragen_verfallen(tmp_path: Path):
    w, _ = _fenster(tmp_path)
    w._update_mod_requests = {1: {"A": time.time() - 2 * 86400, "B": time.time()},
                              2: {"C": time.time() - 2 * 86400}}
    w._update_mod_requests_prune()
    assert list(w._update_mod_requests) == [1] and list(w._update_mod_requests[1]) == ["B"]


def test_nach_dem_ersetzen_kennt_die_mod_ihre_datei(tmp_path: Path):
    w, paths = _fenster(tmp_path)
    neu = paths.mods / "NCA"
    neu.mkdir()
    w._update_found_ids = (10395, 5)
    w._update_backup = ("x", "y")
    w._update_after_success(neu, paths.downloads / "umbenannt.zip")
    text = (neu / "meta.ini").read_text(encoding="utf-8")
    assert "installationFile = umbenannt.zip" in text
    assert "modid = 10395" in text and "fileid = 5" in text
    w._clear_install_meta.assert_called_once_with("NCA")
    assert w._update_backup is None


def test_ersetzt_waehrend_pruefung_auch_ohne_einstellung(tmp_path: Path):
    w, _ = _fenster(tmp_path)
    w._updates_worker = object()
    w._settings().value.return_value = False          # „Nach Installation pruefen“ aus
    w._updates_after_install(["NCA"])
    assert w._updates_touched == {"NCA"} and w._updates_queued == set()
    w._updates_worker = None
    w._updates_mark_touched(["X"])                    # ohne Pruefung nichts merken
    assert w._updates_touched == {"NCA"}


def test_spaeteres_einspielen_prueft_den_auftrag(tmp_path: Path):
    w, paths = _fenster(tmp_path)
    w._install_archives = mock.Mock()
    w._game_panel = mock.Mock()
    w._game_panel.is_game_running.return_value = False
    w._game_running = False
    archiv = paths.downloads / "NCA.zip"
    archiv.write_text("x")
    Path(str(archiv) + ".meta").write_text("[General]\nmodID = 1\nfileID = 2\n")
    with mock.patch("anvil._mainwindow.updates.QApplication") as app:
        app.activeModalWidget.return_value = None
        w._update_install_later(archiv)               # kein Auftrag (mehr)
        w._install_archives.assert_not_called()
        w._update_requests[(1, 2)] = "NCA"
        w._update_install_later(archiv)
    w._install_archives.assert_called_once_with([archiv])
    w._game_panel.refresh_downloads.assert_called_once()


def test_ueber_laufwerke_halb_verschoben_bleibt_die_sicherung(tmp_path: Path):
    from anvil._mainwindow import updates as up
    w, paths = _fenster(tmp_path)
    alt = paths.mods / "NCA"
    alt.mkdir()
    (alt / "meta.ini").write_text("[General]\nversion = 1\n", encoding="utf-8")
    (alt / "a.archive").write_text("a")
    fremd = OSError(errno.EXDEV, "cross-device")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch.object(up.os, "rename", side_effect=fremd), \
            mock.patch.object(up.shutil, "rmtree", side_effect=OSError("schreibgeschuetzt")), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        assert w._update_take_old(alt) is None
        box.warning.assert_called_once()
    gesichert = paths.backups / "Mod-Updates" / "NCA (1)"
    assert (gesichert / "a.archive").is_file()        # vollstaendige Kopie bleibt
    assert w._update_backup is None


def test_ueber_laufwerke_kopie_scheitert_original_bleibt(tmp_path: Path):
    from anvil._mainwindow import updates as up
    quelle = tmp_path / "q"
    quelle.mkdir()
    (quelle / "a").write_text("a")
    ziel = tmp_path / "z"
    with mock.patch.object(up.os, "rename", side_effect=OSError(errno.EXDEV, "x")), \
            mock.patch.object(up.shutil, "copytree", side_effect=OSError("voll")):
        with pytest.raises(OSError):
            up._verschieben(quelle, ziel)
    assert (quelle / "a").is_file() and not ziel.exists()


def test_neue_texte_in_allen_sprachen():
    import json
    for datei in (Path(__file__).parent.parent / "anvil" / "locales").glob("*.json"):
        u = json.loads(datei.read_text(encoding="utf-8"))["updates"]
        for k in ("choose_none", "choose_question", "md5_checking", "backup_partial"):
            assert u[k], (datei.name, k)
        assert "{archive}" in u["choose_question"] and "{path}" in u["backup_partial"]


# ── Runde-3-Befunde ──────────────────────────────────────────────────

def test_neue_hauptdatei_gleichen_titels_ohne_kette():
    daten = {"files": [
        {"file_id": 1, "name": "NCA", "version": "1.0", "category_name": "MAIN",
         "file_name": "a.zip", "uploaded_timestamp": 10},
        {"file_id": 2, "name": "NCA", "version": "2.0", "category_name": "MAIN",
         "file_name": "b.zip", "uploaded_timestamp": 20},
        {"file_id": 3, "name": "NCA Lite", "version": "3.0", "category_name": "MAIN",
         "file_name": "c.zip", "uploaded_timestamp": 30},
        {"file_id": 4, "name": "Opt", "version": "1.0", "category_name": "OPTIONAL",
         "file_name": "d.zip", "uploaded_timestamp": 10},
        {"file_id": 5, "name": "Opt", "version": "2.0", "category_name": "OPTIONAL",
         "file_name": "e.zip", "uploaded_timestamp": 20},
    ], "file_updates": []}
    r = nu.evaluate(_ref(file_id=1, version="1.0"), daten, 0, NOW)
    # Andere Variante (Lite) zaehlt nicht, die gleichnamige neuere schon
    assert (r.newest_file_id, r.newest_version) == (2, "2.0")
    assert nu.evaluate(_ref(file_id=2, version="2.0"), daten, 0, NOW).newest_file_id == 2
    # Optionen bleiben ohne Kette still
    assert nu.evaluate(_ref(file_id=4, version="1.0"), daten, 0, NOW).newest_file_id == 4
    # Ein spaeterer Patch gleichen Titels ersetzt die Hauptdatei nicht
    daten["files"].append({"file_id": 6, "name": "NCA", "version": "2.1",
                           "category_name": "UPDATE", "file_name": "f.zip",
                           "uploaded_timestamp": 40})
    assert nu.evaluate(_ref(file_id=2, version="2.0"), daten, 0, NOW).newest_file_id == 2
    # Eigene Datei als alt markiert: bleibt der Hinweis, kein stilles Ersetzen
    daten["files"][0]["category_name"] = "OLD_VERSION"
    r = nu.evaluate(_ref(file_id=1, version="1.0"), daten, 0, NOW)
    assert (r.newest_file_id, r.file_category) == (1, "OLD_VERSION")


def test_meta_ohne_nummer_behaelt_den_archivnamen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        import zipfile
        from pathlib import Path
        import anvil._mainwindow.install as inst_mod
        from anvil.core.mod_list_io import write_global_modlist
        from anvil.core.mod_metadata import read_meta_ini

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        (inst / ".mods").mkdir(parents=True)
        write_global_modlist(profiles, [])
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        inst_mod.QuickInstallDialog.exec = lambda self: 1
        z = Path.home() / "Umbenannt.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("Umbenannt/data/a.txt", "x")
        # So legt Anvil sie selbst an (Ausblenden / installiert)
        Path(str(z) + ".meta").write_text("[General]\\ninstalled = true\\n")
        fenster._install_archives([z])
        mods = [d for d in (inst / ".mods").iterdir() if d.is_dir()]
        ergebnis["datei"] = [read_meta_ini(d).get("installationFile", "") for d in mods]
    """)
    assert ergebnis["datei"] == ["Umbenannt.zip"]


def test_wartefenster_laesst_sich_nicht_wegklicken():
    from PySide6.QtGui import QCloseEvent
    from PySide6.QtWidgets import QApplication
    from anvil._mainwindow.updates import _Wartefenster
    QApplication.instance() or QApplication([])
    w = _Wartefenster("warten")
    w.show()
    w.reject()
    ev = QCloseEvent()
    w.closeEvent(ev)
    assert w.isVisible() and not ev.isAccepted()
    w.hide()
    w.deleteLater()


def test_auftrag_bleibt_bis_zum_erfolg(tmp_path: Path):
    e = _mod(name="NCA", nexus_id=10395, file_id=1, newest_file_id=1)
    w, paths = _fenster(tmp_path, [e])
    (paths.mods / "NCA").mkdir()
    w._update_requests[(10395, 7)] = "NCA"
    w._update_mod_request_add(10395, "NCA")
    archiv = paths.downloads / "NCA.zip"
    archiv.write_text("x")
    Path(str(archiv) + ".meta").write_text("[General]\nmodID = 10395\nfileID = 7\n")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths):
        assert w._update_target_for(archiv) == "NCA"
        # FOMOD abgebrochen: der zweite Versuch findet den Auftrag noch
        assert w._update_target_for(archiv) == "NCA"
    w._update_after_success(paths.mods / "NCA", archiv)
    assert w._update_requests == {}
    assert w._update_mod_requests == {10395: {"NCA": mock.ANY}}   # Seite, nicht benutzt


def test_seiten_auftrag_erst_nach_erfolg_weg(tmp_path: Path):
    from PySide6.QtWidgets import QMessageBox
    e = _mod(name="NCA", nexus_id=10395, file_id=1, newest_file_id=2)
    w, paths = _fenster(tmp_path, [e])
    (paths.mods / "NCA").mkdir()
    w._update_mod_request_add(10395, "NCA")
    archiv = paths.downloads / "NCA 10395 2.3.3 2026-11-20T10-00Z abc.zip"
    archiv.write_text("x")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        _box(box, QMessageBox.StandardButton.Yes)
        assert w._update_target_for(archiv) == "NCA"
        assert 10395 in w._update_mod_requests
        w._update_after_success(paths.mods / "NCA", archiv)
    assert w._update_mod_requests == {}


def test_mehrere_passende_ohne_auftrag_zur_auswahl(tmp_path: Path):
    a = _mod(name="NCA 2.2", nexus_id=10395, file_id=1, newest_file_id=3)
    b = _mod(name="NCA 2.3.2", nexus_id=10395, file_id=2, newest_file_id=3)
    w, paths = _fenster(tmp_path, [a, b])
    archiv = paths.downloads / "NCA.zip"
    archiv.write_text("x")
    Path(str(archiv) + ".meta").write_text("[General]\nmodID = 10395\nfileID = 3\n")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box, \
            mock.patch("anvil._mainwindow.updates.QInputDialog") as dlg:
        dlg.getItem.return_value = ("NCA 2.3.2", True)
        assert w._update_target_for(archiv) == "NCA 2.3.2"
        box.question.assert_not_called()


def test_ausgeblendete_mod_wird_nicht_vorgeschlagen(tmp_path: Path):
    e = _mod(name="NCA", nexus_id=10395, file_id=1, newest_file_id=3)
    w, paths = _fenster(tmp_path, [e])
    w._owner_hidden = {"NCA"}
    archiv = paths.downloads / "NCA.zip"
    archiv.write_text("x")
    Path(str(archiv) + ".meta").write_text("[General]\nmodID = 10395\nfileID = 3\n")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        assert w._update_target_for(archiv) is None
        box.question.assert_not_called()


def test_zurueckholen_halb_verschoben_ist_kein_fehler(tmp_path: Path):
    from anvil._mainwindow import updates as up
    w, paths = _fenster(tmp_path)
    ziel = tmp_path / "sicherung"
    ziel.mkdir()
    w._update_backup = (ziel, paths.mods / "NCA")
    with mock.patch.object(up, "_verschieben", side_effect=up._HalbVerschoben("rest")), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        w._update_restore_old()
        box.warning.assert_not_called()


def test_pruefung_wartet_auf_die_installation(tmp_path: Path):
    w, _ = _fenster(tmp_path)
    w._install_depth = 1
    w._updates_deferred = []
    assert w._updates_check(quiet=True, daily=True) is False
    assert w._updates_deferred == [(True, None, True)]


def test_neu_installieren_fragt_nicht_nach_update(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        import zipfile
        from pathlib import Path
        from unittest import mock
        import anvil._mainwindow.install as inst_mod
        from anvil.core.mod_list_io import write_global_modlist

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        (inst / ".mods" / "Alt").mkdir(parents=True)
        write_global_modlist(profiles, ["Alt"])
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        inst_mod.QuickInstallDialog.exec = lambda self: 1
        inst_mod.QueryOverwriteDialog.exec = lambda self: 0   # Ueberschreiben abbrechen
        z = Path.home() / "Alt.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("Alt/data/a.txt", "x")
        fenster._update_target_for = mock.Mock(return_value=None)
        fenster._install_archives([z], reinstall_mod_path=inst / ".mods" / "Alt")
        ergebnis["gefragt"] = fenster._update_target_for.called
        z2 = Path.home() / "Neu.zip"
        with zipfile.ZipFile(z2, "w") as zf:
            zf.writestr("Neu/data/n.txt", "x")
        fenster._install_archives([z2])
        ergebnis["sonst"] = fenster._update_target_for.called
        ergebnis["tiefe"] = fenster._install_depth
    """)
    assert ergebnis == {"gefragt": False, "sonst": True, "tiefe": 0}


def test_eingemischte_mod_wird_nur_auf_ja_ersetzt(tmp_path: Path):
    from PySide6.QtWidgets import QMessageBox
    from anvil.core.mod_metadata import write_meta_ini
    e = _mod(name="NCA", display_name="Night City Allies", newest_version="2.3.3")
    w, paths = _fenster(tmp_path, [e])
    w._update_ask_merged = _UpdatesMixin_methode("_update_ask_merged", w)
    write_meta_ini(paths.mods / "NCA", {"merged": "true"})
    w._update_requests[(1, 102)] = "NCA"
    archiv = paths.downloads / "NCA-1-2-3.zip"
    archiv.write_text("x")
    Path(str(archiv) + ".meta").write_text("[General]\nmodID = 1\nfileID = 102\n")
    with mock.patch("anvil._mainwindow.updates._active_instance_paths", return_value=paths), \
            mock.patch("anvil._mainwindow.updates.QMessageBox") as box:
        _box(box, QMessageBox.StandardButton.No)
        assert w._update_target_for(archiv) is None
        assert box.question.call_args.args[-1] == QMessageBox.StandardButton.No
        text = box.question.call_args.args[2]
        assert "Night City Allies" in text and "2.3.3" in text
        _box(box, QMessageBox.StandardButton.Yes)
        assert w._update_target_for(archiv) == "NCA"


def _UpdatesMixin_methode(name, w):
    from anvil._mainwindow.updates import _UpdatesMixin
    return getattr(_UpdatesMixin, name).__get__(w)
