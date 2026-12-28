"""Mod-Updates mit einem Klick: Symbol anklicken und „Alle Updates holen“."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication

from anvil.core.mod_entry import ModEntry
from anvil.core.translator import tr

NOW = 1_800_000_000


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    from PySide6.QtCore import QSettings
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope,
                      str(tmp_path_factory.mktemp("qsettings")))
    return QApplication.instance() or QApplication([])


# ── Auswahlfenster ───────────────────────────────────────────────────

def _items():
    from anvil.dialogs.update_all_dialog import UpdateItem
    return [
        ("Basis", [UpdateItem("ArchiveXL", "ArchiveXL", "1.0", "1.1", framework=True),
                   UpdateItem("Codeware", "Codeware", "1.18", "1.19")]),
        ("Kleidung", [UpdateItem("Kleid", "Kleid", "1", "2", fomod=True),
                      UpdateItem("Alt", "Alt", "1", "2", direct=False)]),
        ("Nur Seite", [UpdateItem("Seite", "Seite", "1", "2", direct=False)]),
    ]


@pytest.fixture
def dialog(app):
    from anvil.dialogs.update_all_dialog import UpdateAllDialog
    d = UpdateAllDialog(None, _items())
    yield d
    d.deleteLater()


def _kopf(d, i):
    return d._liste.topLevelItem(i)


def test_anfangs_alles_an_ausser_nur_seite_und_framework(dialog):
    assert dialog.auswahl() == ["Codeware", "Kleid"]
    assert "2" in dialog._los.text() and dialog._los.isEnabled()
    # Frameworks laufen bei der Installation durch eine eigene Weiche: nur einzeln
    archivexl = _kopf(dialog, 0).child(0)
    assert not archivexl.flags() & Qt.ItemFlag.ItemIsUserCheckable
    # Trenner als Ueberschrift, Mods darunter
    assert _kopf(dialog, 0).text(1) == "Basis"
    assert _kopf(dialog, 1).child(1).text(1).startswith("Alt")
    assert not _kopf(dialog, 1).child(1).flags() & Qt.ItemFlag.ItemIsEnabled
    # Gruppe ohne direkt ladbare Mod: kein Schalter, Ueberschrift grau
    assert not _kopf(dialog, 2).flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert not _kopf(dialog, 2).flags() & Qt.ItemFlag.ItemIsEnabled
    assert "1.18" in _kopf(dialog, 0).child(1).text(2)
    assert _kopf(dialog, 0).child(0).toolTip(1)        # Framework-Hinweis
    kleid = _kopf(dialog, 1).child(0)                   # Installer fragt unterwegs
    assert tr("updates.batch_fomod") in kleid.text(1) and kleid.toolTip(1)


def test_alt_neu_und_ohne_trenner(app):
    from PySide6.QtTest import QTest
    from anvil.dialogs.update_all_dialog import UpdateAllDialog, UpdateItem
    d = UpdateAllDialog(None, [("", [UpdateItem("Lose", "Lose", "1.0", "2.0"),
                                     UpdateItem("Auch", "Auch", "3", "4")])])
    kopf = _kopf(d, 0)
    assert kopf.text(1) == tr("updates.batch_no_group")     # Mods vor dem ersten Trenner
    assert kopf.child(0).text(2) == "1.0  →  2.0"           # alt links, neu rechts
    # Leertaste schaltet die aktuelle Zeile
    d.show()
    d._liste.setCurrentItem(kopf.child(1))
    QTest.keyClick(d._liste, Qt.Key.Key_Space)
    assert d.auswahl() == ["Lose"]
    QTest.keyClick(d._liste, Qt.Key.Key_Space)
    assert d.auswahl() == ["Lose", "Auch"]
    d.deleteLater()


def test_ueberschrift_schaltet_die_gruppe(dialog):
    _kopf(dialog, 0).setCheckState(0, Qt.CheckState.Unchecked)
    assert dialog.auswahl() == ["Kleid"]
    assert dialog._los.text() == tr("updates.batch_start_one")      # Einzahl
    _kopf(dialog, 0).setCheckState(0, Qt.CheckState.Checked)
    assert dialog.auswahl() == ["Codeware", "Kleid"]


def test_eine_mod_aus_zieht_die_ueberschrift_mit(dialog):
    kopf = _kopf(dialog, 1)
    kopf.child(0).setCheckState(0, Qt.CheckState.Unchecked)
    assert kopf.checkState(0) == Qt.CheckState.Unchecked
    assert dialog.auswahl() == ["Codeware"]                   # nur die eine aus
    kopf.child(0).setCheckState(0, Qt.CheckState.Checked)
    assert kopf.checkState(0) == Qt.CheckState.Checked


def test_alle_aus_sperrt_den_knopf(dialog):
    dialog._alle(False)
    assert dialog.auswahl() == []
    assert not dialog._los.isEnabled()
    dialog._alle(True)
    assert dialog.auswahl() == ["Codeware", "Kleid"]


def test_gesperrte_zeile_laesst_sich_nicht_einschalten(dialog):
    alt = _kopf(dialog, 1).child(1)
    alt.setData(0, Qt.ItemDataRole.CheckStateRole, Qt.CheckState.Checked)
    assert alt.data(0, Qt.ItemDataRole.CheckStateRole) is None
    assert "Alt" not in dialog.auswahl()


def test_gesperrte_zeilen_ohne_schalter(dialog):
    """Ein grauer Aus-Schalter saehe aus wie ein normaler -- dort steht keiner."""
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QStyleOptionViewItem
    delegat = dialog._liste.itemDelegateForColumn(0)
    dialog.resize(600, 400)
    dialog.show()
    QApplication.processEvents()

    def farben(item):
        idx = dialog._liste.indexFromItem(item, 0)
        bild = QImage(46, 28, QImage.Format.Format_ARGB32)
        bild.fill(0)
        maler = QPainter(bild)
        opt = QStyleOptionViewItem()
        opt.rect = bild.rect()
        opt.widget = dialog._liste
        delegat.paint(maler, opt, idx)
        maler.end()
        return {bild.pixel(x, 14) for x in range(8, 42)}

    assert len(farben(_kopf(dialog, 0).child(1))) > 1          # Schalter gemalt
    assert len(farben(_kopf(dialog, 1).child(1))) == 1         # nur Hintergrund
    assert len(farben(_kopf(dialog, 2))) == 1                  # Ueberschrift ohne Wahl
    dialog.hide()


def test_kein_eigenes_stylesheet():
    quelle = (Path(__file__).parent.parent / "anvil" / "dialogs"
              / "update_all_dialog.py").read_text(encoding="utf-8")
    assert "setStyleSheet" not in quelle


# ── Abarbeiten ───────────────────────────────────────────────────────

def _mod(name, file_id=1, newest=2, **k) -> ModEntry:
    werte = dict(name=name, nexus_id=10 + len(name), version="1.0", newest_version="2.0",
                 last_update_check=NOW, file_id=file_id, newest_file_id=newest)
    werte.update(k)
    return ModEntry(**werte)


def _fenster(entries):
    from anvil._mainwindow.updates import _UpdatesMixin
    from anvil._mainwindow.updates_batch import _UpdatesBatchMixin
    dm = mock.Mock()
    dm.active_downloads.return_value = []
    w = SimpleNamespace(
        _current_mod_entries=list(entries), _update_requests={}, _update_mod_requests={},
        _pending_nxm_links={}, _owner_hidden=set(), _update_batch=None,
        _log_panel=mock.Mock(), _notification_center=mock.Mock(), statusBar=mock.Mock(),
        _game_running=False, _game_panel=mock.Mock(), _handle_nxm_link=mock.Mock(),
        _updates_slug=lambda: "cyberpunk2077", _install_archives=mock.Mock(),
        _current_plugin=None, _collection_link_failed=lambda _tag, _msg: False,
        _fw_update_download_failed=lambda _tag, _msg: False,
        _collection_active=lambda: False, _downloads_ready=lambda: True,
        _game_patch_active=lambda: False, _game_patch_update_ok=lambda _e: True,
        _game_patch_refresh=lambda *a, **k: None, _update_ask=mock.Mock(return_value=True),
    )
    from anvil._mainwindow.storage_missing import _StorageMissingMixin
    w._nexus_download_ready = _StorageMissingMixin._nexus_download_ready.__get__(w)
    w._game_panel.is_game_running.return_value = False
    w._game_panel.download_manager.return_value = dm
    for name in ("_update_get_entry", "_update_download_failed", "_update_install_later",
                 "_update_mod_request_add", "_update_is_loading"):
        setattr(w, name, getattr(_UpdatesMixin, name).__get__(w))
    for name in dir(_UpdatesBatchMixin):
        if name.startswith("_update"):
            setattr(w, name, getattr(_UpdatesBatchMixin, name).__get__(w))
    return w, dm


def _stapel(w, ordner):
    from anvil._mainwindow.updates_batch import _Stapel
    st = _Stapel(offen=list(ordner), gesamt=len(ordner), wache=mock.Mock())
    w._update_batch = st
    return st


@pytest.fixture
def sofort():
    """Zeitgeber sofort ausfuehren; Meldungen abfangen."""
    with mock.patch("anvil._mainwindow.updates_batch.QTimer.singleShot",
                    side_effect=lambda _ms, f: f()), \
            mock.patch("anvil._mainwindow.updates_batch.QMessageBox") as box, \
            mock.patch("anvil._mainwindow.updates.host_open_url") as browser, \
            mock.patch("anvil._mainwindow.updates.QMessageBox"), \
            mock.patch("anvil.dialogs.update_rest_dialog.UpdateRestDialog") as rest:
        box.rest = rest       # Liste der offenen Mods statt Meldung
        yield box, browser


def _archiv(tmp_path, mod_id, file_id):
    a = tmp_path / f"dl-{mod_id}-{file_id}.zip"
    a.write_text("x")
    Path(str(a) + ".meta").write_text(f"[General]\nmodID = {mod_id}\nfileID = {file_id}\n")
    return a


def _laden_und_installieren(w, tmp_path, gelingt=True):
    """Was Download-Manager und Installation sonst tun."""
    ordner, _, schluessel = w._update_batch.aktuell
    w._update_batch_dl_started(7)
    if gelingt:
        w._install_archives.side_effect = lambda _a: w._update_requests.pop(schluessel)
    else:
        w._install_archives.side_effect = None
    with mock.patch("anvil._mainwindow.updates.QApplication") as app:
        app.activeModalWidget.return_value = None
        w._update_install_later(_archiv(tmp_path, *schluessel))
    return ordner


def test_nacheinander_und_zusammenfassung(tmp_path, sofort):
    box, _ = sofort
    a, b = _mod("Kleid"), _mod("Hose", file_id=5, newest=6)
    w, dm = _fenster([a, b])
    dm.get_task.return_value = SimpleNamespace(mod_id=a.nexus_id, file_id=2)
    st = _stapel(w, ["Kleid", "Hose"])
    w._update_batch_next()
    # Erst die erste: Auftrag + Download ueber den nxm-Weg
    assert w._update_requests == {(a.nexus_id, 2): "Kleid"}
    assert w._handle_nxm_link.call_count == 1
    assert _laden_und_installieren(w, tmp_path) == "Kleid"
    # Dann die zweite
    assert st.aktuell[0] == "Hose"
    dm.get_task.return_value = SimpleNamespace(mod_id=b.nexus_id, file_id=6)
    _laden_und_installieren(w, tmp_path)
    assert w._update_batch is None
    assert st.erledigt == ["Kleid", "Hose"] and not st.fehler
    text = box.call_args[0][2]
    assert text.startswith("2 ")
    w._notification_center.add.assert_called_once()                # auch in der Glocke
    assert w._notification_center.add.call_args[0][:2] == ("info", tr("updates.batch_title"))


def test_nicht_ersetzt_zaehlt_als_fehler_und_es_geht_weiter(tmp_path, sofort):
    a, b = _mod("Kleid"), _mod("Hose", file_id=5, newest=6)
    w, dm = _fenster([a, b])
    dm.get_task.return_value = SimpleNamespace(mod_id=a.nexus_id, file_id=2)
    st = _stapel(w, ["Kleid", "Hose"])
    w._update_batch_next()
    _laden_und_installieren(w, tmp_path, gelingt=False)
    assert st.fehler and st.fehler[0][0] == "Kleid"
    assert (a.nexus_id, 2) not in w._update_requests       # Auftrag aufgeraeumt
    assert st.aktuell[0] == "Hose"
    w._update_batch_stop_clicked()
    assert w._notification_center.add.call_args[0][0] == "warning"


def test_ohne_direkte_datei_uebersprungen(sofort):
    a = _mod("Kleid", file_id=0, newest=0)
    w, _ = _fenster([a])
    st = _stapel(w, ["Kleid", "Weg"])
    w._update_batch_next()
    assert st.uebersprungen == ["Kleid", "Weg"]
    w._handle_nxm_link.assert_not_called()
    assert w._update_batch is None


def test_ohne_premium_haelt_nach_zwei_an_und_oeffnet_keinen_browser(sofort):
    _, browser = sofort
    mods = [_mod("A"), _mod("BB"), _mod("CCC")]
    w, _ = _fenster(mods)
    st = _stapel(w, ["A", "BB", "CCC"])
    w._update_batch_next()
    for m in mods[:2]:
        tag = f"download_link:cyberpunk2077:{m.nexus_id}:2"
        assert w._update_download_failed(tag, "HTTP 403 Forbidden")
    browser.assert_not_called()
    assert "Premium" in st.grund
    assert [n for n, _ in st.fehler] == ["A", "BB"]
    assert st.uebersprungen == ["CCC"]
    assert w._update_batch is None


def test_nach_einem_erfolg_haelt_403_nicht_an(tmp_path, sofort):
    mods = [_mod("A"), _mod("BB"), _mod("CCC"), _mod("DDDD")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB", "CCC", "DDDD"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    _laden_und_installieren(w, tmp_path)                  # A klappt: Premium ist da
    for m in mods[1:3]:                                    # zwei nur manuell
        w._update_download_failed(f"download_link:cyberpunk2077:{m.nexus_id}:2", "403")
    assert not st.grund and st.erledigt == ["A"]
    assert [n for n, _ in st.fehler] == ["BB", "CCC"] and st.aktuell[0] == "DDDD"


def test_anderer_linkfehler_naechste(sofort):
    mods = [_mod("A"), _mod("BB")]
    w, _ = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    w._update_batch_next()
    assert w._update_download_failed(f"download_link:cyberpunk2077:{mods[0].nexus_id}:2",
                                     "HTTP 500")
    assert st.fehler == [("A", "HTTP 500")] and st.aktuell[0] == "BB" and not st.grund


def test_abfragelimit_haelt_an(sofort):
    mods = [_mod("A"), _mod("BB")]
    w, _ = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    w._update_batch_next()
    w._update_download_failed(f"download_link:cyberpunk2077:{mods[0].nexus_id}:2",
                              "Rate Limit erreicht. Bitte warten.")
    assert st.grund == tr("updates.batch_stopped_rate_limit") and st.uebersprungen == ["BB"]
    assert w._update_batch is None


def test_spiel_laeuft_vor_der_naechsten(sofort):
    mods = [_mod("A")]
    w, _ = _fenster(mods)
    st = _stapel(w, ["A"])
    w._game_running = True
    w._update_batch_next()
    w._handle_nxm_link.assert_not_called()
    assert st.grund == tr("updates.batch_stopped_game_now") and st.uebersprungen == ["A"]


def test_download_ordner_weg_beendet_den_stapel(sofort):
    w, _ = _fenster([_mod("A"), _mod("B")])
    st = _stapel(w, ["A", "B"])
    w._downloads_ready = mock.Mock(return_value=False)
    w._update_batch_next()
    w._handle_nxm_link.assert_not_called()
    w._downloads_ready.assert_called_once()     # nur einmal fragen, nicht je Mod
    assert st.grund == tr("status.no_downloads_folder")
    assert st.uebersprungen == ["A", "B"]


def test_schon_einzeln_angefordert_nicht_doppelt(sofort):
    a = _mod("A")
    w, dm = _fenster([a])
    w._update_requests[(a.nexus_id, 2)] = "A"
    dm.active_downloads.return_value = [SimpleNamespace(mod_id=a.nexus_id, file_id=2)]
    w._update_get_entry(a)                                # zweiter Klick aufs Symbol
    w._handle_nxm_link.assert_not_called()
    st = _stapel(w, ["A"])
    w._update_batch_next()                                # und im Stapel
    w._handle_nxm_link.assert_not_called()
    assert st.uebersprungen == ["A"]
    assert w._update_requests == {(a.nexus_id, 2): "A"}  # der erste Auftrag bleibt
    dm.active_downloads.return_value = []
    w._update_requests.clear()
    w._update_get_entry(a)
    w._handle_nxm_link.assert_called_once()


def test_link_noch_offen_nicht_doppelt(sofort):
    a = _mod("A")
    w, _ = _fenster([a])
    w._pending_nxm_links[(a.nexus_id, 2)] = object()     # Nexus antwortet noch
    w._update_get_entry(a)
    w._handle_nxm_link.assert_not_called()


def test_zwei_ordner_mit_derselben_datei(tmp_path, sofort):
    """Beide werden nacheinander geholt -- der zweite wartet nicht auf den ersten."""
    mods = [_mod("A", nexus_id=50), _mod("BB", nexus_id=50)]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    dm.get_task.return_value = SimpleNamespace(mod_id=50, file_id=2)
    w._update_batch_next()
    assert w._update_requests == {(50, 2): "A"}
    _laden_und_installieren(w, tmp_path)
    assert st.erledigt == ["A"] and st.aktuell[0] == "BB"
    assert w._update_requests == {(50, 2): "BB"}
    assert w._handle_nxm_link.call_count == 2


def test_fremdes_update_bei_laufendem_spiel_haelt_nicht_an(sofort):
    """Ein frueher per Symbol geholtes Update betrifft den Stapel nicht."""
    a = _mod("A")
    w, _ = _fenster([a])
    st = _stapel(w, ["A"])
    w._update_batch_next()
    assert not w._update_batch_game_started((999, 1))
    assert st.aktuell[0] == "A" and not st.grund and not st.uebersprungen


def test_update_nur_wenn_der_ordner_noch_da_ist(tmp_path):
    from anvil._mainwindow.updates import _UpdatesMixin
    archiv = _archiv(tmp_path, 7, 2)
    (tmp_path / "mods" / "Da").mkdir(parents=True)
    w = SimpleNamespace(_update_requests={(7, 2): "Weg"})
    with mock.patch("anvil._mainwindow.updates._active_instance_paths",
                    return_value=SimpleNamespace(mods=tmp_path / "mods")):
        assert not _UpdatesMixin._update_requested(w, archiv)
        w._update_requests[(7, 2)] = "Da"
        assert _UpdatesMixin._update_requested(w, archiv)


def test_nach_der_pruefung_kommt_das_angebot():
    from anvil._mainwindow.updates import _UpdatesMixin
    w = SimpleNamespace(_updates_count=lambda only=None: 3, statusBar=mock.Mock(),
                        _log_panel=mock.Mock(), _notification_center=mock.Mock(),
                        _updates_offer_all=mock.Mock())
    stats = SimpleNamespace(gestoppt=False, abgebrochen=False, fehler=[])
    _UpdatesMixin._updates_report(w, SimpleNamespace(only=None, quiet=False), [1], stats)
    w._updates_offer_all.assert_called_once_with(3)
    w._updates_offer_all.reset_mock()
    _UpdatesMixin._updates_report(w, SimpleNamespace(only={"A"}, quiet=True), [1], stats)
    w._updates_offer_all.assert_not_called()          # nach einer Installation nicht
    abgebrochen = SimpleNamespace(gestoppt=False, abgebrochen=True, fehler=[])
    _UpdatesMixin._updates_report(w, SimpleNamespace(only=None, quiet=False), [1], abgebrochen)
    w._updates_offer_all.assert_not_called()          # Abfragelimit: Liste unvollstaendig


def test_fremder_download_fertig_waehrend_des_stapels(tmp_path, sofort):
    """Ein anderer Download (z. B. vorher im Browser gestartet) betrifft den Stapel nicht."""
    mods = [_mod("A"), _mod("BB")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    w._update_batch_dl_started(7)
    w._update_batch_dl_finished(8, str(_archiv(tmp_path, 999, 5)))
    assert st.fehler == [] and st.aktuell[0] == "A"
    assert (mods[0].nexus_id, 2) in w._update_requests


def test_ladefortschritt_im_fenster(sofort):
    a = _mod("A")
    w, dm = _fenster([a, _mod("BB")])
    st = _stapel(w, ["A", "BB"])
    st.fenster = mock.Mock()
    w._update_batch_next()
    st.fenster.setLabelText.assert_called_with(
        tr("updates.batch_progress", done=1, total=2, name="A"))
    dm.get_task.return_value = SimpleNamespace(mod_id=a.nexus_id, file_id=2)
    w._update_batch_dl_started(7)
    st.fenster.setLabelText.reset_mock()
    w._update_batch_dl_progress(8, 50.0, "")              # fremder Download
    st.fenster.setLabelText.assert_not_called()
    w._update_batch_dl_progress(7, 42.7, "1 MB/s")
    st.fenster.setLabelText.assert_called_with(
        tr("updates.batch_loading", done=1, total=2, name="A", percent=42))


def test_app_update_meldung_oeffnet_erst_danach():
    """Der Toast raeumt sich beim Klick weg -- der Dialog kommt erst danach."""
    from anvil._mainwindow.notifications import _NotificationsMixin
    w = SimpleNamespace(_notification_center=mock.Mock(), _show_update_dialog=mock.Mock())
    with mock.patch("anvil._mainwindow.notifications.Toast") as toast, \
            mock.patch("anvil._mainwindow.notifications.QTimer.singleShot") as spaeter:
        _NotificationsMixin._on_update_available(w, 3, "log")
        klick = toast.return_value.clicked.connect.call_args[0][0]
        klick()
    w._show_update_dialog.assert_not_called()
    spaeter.call_args[0][1]()
    w._show_update_dialog.assert_called_once_with(3, "log")


def test_ausnahme_bei_der_installation_haelt_den_stapel_nicht_auf(tmp_path, sofort):
    mods = [_mod("A"), _mod("BB")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    w._update_batch_dl_started(7)
    w._install_archives.side_effect = RuntimeError("kaputt")
    with mock.patch("anvil._mainwindow.updates.QApplication") as app:
        app.activeModalWidget.return_value = None
        with pytest.raises(RuntimeError):
            w._update_install_later(_archiv(tmp_path, mods[0].nexus_id, 2))
    assert st.fehler[0][0] == "A" and st.aktuell[0] == "BB"


def test_ende_trennt_die_signale(sofort):
    w, dm = _fenster([_mod("A")])
    st = _stapel(w, ["A"])
    w._update_batch_next()
    w._update_batch_dl_started(7)
    w._update_batch_stop_clicked()
    for signal in ("download_started", "download_progress", "download_error",
                   "download_finished"):
        assert getattr(dm, signal).disconnect.called, signal


def test_wache_endet_mit_dem_download_start(sofort):
    a = _mod("A")
    w, dm = _fenster([a])
    st = _stapel(w, ["A"])
    w._update_batch_next()
    st.wache.start.assert_called_once()
    dm.get_task.return_value = SimpleNamespace(mod_id=99, file_id=2)
    w._update_batch_dl_started(5)                          # fremder Download
    st.wache.stop.assert_not_called()
    dm.get_task.return_value = SimpleNamespace(mod_id=a.nexus_id, file_id=2)
    w._update_batch_dl_started(7)
    st.wache.stop.assert_called_once()
    assert st.dl_id == 7


def test_verknuepfung_waehrend_des_stapels(sofort):
    from anvil._mainwindow.nexus import _NexusMixin
    w, _ = _fenster([_mod("A")])
    _stapel(w, ["A"])
    w.instance_manager = mock.Mock()
    w.instance_manager.list_instances.return_value = [{"name": "Skyrim"}]
    w.instance_manager.current_instance.return_value = "Cyberpunk 2077"
    w.show = w.raise_ = w.activateWindow = lambda: None
    w.switch_instance = mock.Mock()
    _NexusMixin.launch_instance_shortcut(w, "Skyrim")
    w.switch_instance.assert_not_called()
    w._game_panel.start_selected.assert_not_called()


def test_instanzwechsel_bricht_den_stapel_ab():
    from anvil.mainwindow import MainWindow
    w = SimpleNamespace(
        _redeploy_timer=mock.MagicMock(), _fw_query_queue=[], _fw_query_active=False,
        _updates_stop=mock.Mock(), _update_batch_abort=mock.Mock(),
        _update_requests={}, _update_mod_requests={}, _game_panel=mock.MagicMock(),
        _current_instance_path=None, _game_running=False,
        instance_manager=SimpleNamespace(current_instance=lambda: "A"),
        _lift_keep_deployed=mock.Mock(), _mod_list_view=mock.MagicMock(),
        _close_missing_windows=mock.Mock())
    w._game_panel.is_game_running.return_value = False
    w._purge_on_leave = lambda n, w=w: MainWindow._purge_on_leave(w, n)
    try:
        MainWindow._teardown_current_instance(w, next_instance="B")
    except AttributeError:
        pass  # spaetere Schritte brauchen mehr Fenster
    w._update_batch_abort.assert_called_once()


def test_abbruch_nimmt_den_download_mit(sofort):
    a = _mod("A")
    w, dm = _fenster([a])
    st = _stapel(w, ["A", "Rest"])
    w._update_batch_next()
    dm.get_task.return_value = SimpleNamespace(mod_id=a.nexus_id, file_id=2,
                                               status="downloading")
    w._update_batch_dl_started(7)
    w._update_batch_abort()
    dm.cancel.assert_called_once_with(7)
    assert w._update_requests == {} and w._update_batch is None


def test_fertiger_download_wird_beim_anhalten_nicht_abgebrochen(sofort):
    a = _mod("A")
    w, dm = _fenster([a])
    _stapel(w, ["A"])
    w._update_batch_next()
    dm.get_task.return_value = SimpleNamespace(mod_id=a.nexus_id, file_id=2,
                                               status="finished")
    w._update_batch_dl_started(7)
    w._update_batch_stop_clicked()
    dm.cancel.assert_not_called()


def test_spiel_startet_haelt_an_auftrag_bleibt(tmp_path, sofort):
    mods = [_mod("A"), _mod("BB")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    w._update_batch_dl_started(7)
    w._game_panel.is_game_running.return_value = True
    with mock.patch("anvil._mainwindow.updates.QApplication") as app:
        app.activeModalWidget.return_value = None
        w._update_install_later(_archiv(tmp_path, mods[0].nexus_id, 2))
    w._install_archives.assert_not_called()
    # Das geladene Archiv ersetzt die Mod spaeter aus dem Download-Reiter
    assert w._update_requests == {(mods[0].nexus_id, 2): "A"}
    assert "Spiel" in st.grund and st.uebersprungen == ["A", "BB"]
    assert w._update_batch is None


def test_anhalten_bricht_den_download_ab(sofort):
    mods = [_mod("A"), _mod("BB")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2,
                                               status="downloading")
    w._update_batch_next()
    w._update_batch_dl_started(7)
    w._update_batch_stop_clicked()
    dm.cancel.assert_called_once_with(7)
    assert w._update_requests == {}
    assert st.uebersprungen == ["A", "BB"] and w._update_batch is None
    w._handle_nxm_link.assert_called_once()               # BB nicht mehr angefangen


def test_keine_antwort_von_nexus_naechste(sofort):
    mods = [_mod("A"), _mod("BB")]
    w, _ = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    w._update_batch_next()
    w._pending_nxm_links[(mods[0].nexus_id, 2)] = {}
    w._update_batch_watch()
    assert st.fehler[0][0] == "A" and st.aktuell[0] == "BB"
    assert w._pending_nxm_links == {}


def test_in_der_download_schlange_wird_weiter_gewartet(sofort):
    mods = [_mod("A")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A"])
    w._update_batch_next()
    dm.active_downloads.return_value = [SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)]
    w._update_batch_watch()
    assert st.aktuell[0] == "A" and not st.fehler
    st.wache.start.assert_called()


def test_download_fehler_naechste(sofort):
    mods = [_mod("A"), _mod("BB")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    w._update_batch_dl_started(7)
    w._update_batch_dl_error(8, "fremder Download")       # anderer Download: egal
    assert st.aktuell[0] == "A"
    w._update_batch_dl_error(7, "Verbindung weg")
    assert st.fehler == [("A", "Verbindung weg")] and st.aktuell[0] == "BB"


def test_fortschrittsfenster_haelt_die_installation_nicht_auf(tmp_path, sofort):
    mods = [_mod("A")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A"])
    st.fenster = mock.Mock()
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    w._update_batch_dl_started(7)
    with mock.patch("anvil._mainwindow.updates.QApplication") as app:
        app.activeModalWidget.return_value = st.fenster
        w._update_install_later(_archiv(tmp_path, mods[0].nexus_id, 2))
    w._install_archives.assert_called_once()
    # Ein anderer offener Dialog laesst weiter warten
    w2, _ = _fenster(mods)
    w2._update_requests[(mods[0].nexus_id, 2)] = "A"
    with mock.patch("anvil._mainwindow.updates.QApplication") as app, \
            mock.patch("anvil._mainwindow.updates.QTimer") as timer:
        app.activeModalWidget.return_value = object()
        w2._update_install_later(_archiv(tmp_path, mods[0].nexus_id, 2))
    w2._install_archives.assert_not_called()
    timer.singleShot.assert_called_once()


def test_gruppen_nach_trenner_ohne_versteckte(sofort):
    sep = ModEntry(name="Kleidung_separator", is_separator=True)
    oben = _mod("Oben")
    kleid = _mod("Kleid")
    ohne = _mod("Ohne", last_update_check=0)              # nie geprueft: kein Update
    fremd = _mod("Fremd")
    seite = _mod("Seite", file_id=0, newest=0)
    w, _ = _fenster([oben, sep, kleid, ohne, fremd, seite])
    w._owner_hidden = {"Fremd"}
    gruppen = w._updates_batch_groups()
    assert [(t, [i.folder for i in its]) for t, its in gruppen] == [
        ("", ["Oben"]), ("Kleidung", ["Kleid", "Seite"])]
    assert gruppen[1][1][1].direct is False
    assert gruppen[1][1][0].old == "1.0" and gruppen[1][1][0].new == "2.0"


def test_presets_und_fremde_profile_nicht_im_fenster(tmp_path, sofort):
    preset = _mod("ACU-Preset - Shaundi")
    fomod = tmp_path / "Mit Installer"
    fomod.mkdir()
    (fomod / "fomod_choices.json").write_text("{}")
    w, _ = _fenster([_mod("Normal"), preset, _mod("Fremd"),
                     _mod("Mit Installer", install_path=fomod)])
    w._preset_namen = {"ACU-Preset - Shaundi"}
    w._owner_hidden = {"Fremd"}
    gruppen = w._updates_batch_groups()
    assert [i.folder for i in gruppen[0][1]] == ["Normal", "Mit Installer"]
    assert [i.fomod for i in gruppen[0][1]] == [False, True]


def test_ablehnen_gilt_nur_fuer_eine_mod(tmp_path, sofort):
    """Ein abgebrochener Installer davor macht aus einem Fehler kein „uebersprungen“."""
    mods = [_mod("A"), _mod("BB")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    w._update_user_skipped = True                         # von der Mod davor
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    _laden_und_installieren(w, tmp_path, gelingt=False)
    assert [n for n, _ in st.fehler] == ["A"] and not st.uebersprungen


def test_spiel_laeuft_kein_fenster(sofort):
    box, _ = sofort
    w, _ = _fenster([_mod("A")])
    w._nexus_api = mock.Mock()
    w._game_running = True
    with mock.patch("anvil.dialogs.update_all_dialog.UpdateAllDialog") as dlg:
        w._updates_get_all()
        dlg.assert_not_called()
    box.information.assert_called_once()


def test_menue_gesperrt_bei_spiel_oder_ohne_updates(sofort):
    w, _ = _fenster([_mod("A")])
    w._nexus_api = mock.Mock()
    w._updates_count = lambda: 5         # zaehlt auch, was nur ueber die Seite geht
    act = mock.Mock()
    w._get_all_updates_actions = [act]
    w._updates_get_all_refresh()
    act.setEnabled.assert_called_with(True)
    w._game_panel.is_game_running.return_value = True
    w._updates_get_all_refresh()
    act.setEnabled.assert_called_with(False)
    w._game_panel.is_game_running.return_value = False
    w._current_mod_entries = [_mod("A", file_id=0, newest=0)]      # nur ueber die Seite
    w._updates_get_all_refresh()
    act.setEnabled.assert_called_with(False)
    w._current_mod_entries = [_mod("A")]
    w._nexus_api.has_api_key.return_value = False                  # ohne API-Schluessel
    w._updates_get_all_refresh()
    act.setEnabled.assert_called_with(False)


def test_anhalten_waehrend_der_anzeige_holt_keine_weitere():
    """setValue() verarbeitet Ereignisse: kommt dort „Anhalten“, startet nichts mehr.

    Die Zeitgeber laufen hier wie in Qt erst danach -- nicht sofort.
    """
    schlange = []
    with mock.patch("anvil._mainwindow.updates_batch.QTimer.singleShot",
                    side_effect=lambda _ms, f: schlange.append(f)), \
            mock.patch("anvil._mainwindow.updates_batch.QMessageBox"), \
            mock.patch("anvil.dialogs.update_rest_dialog.UpdateRestDialog"):
        mods = [_mod("A"), _mod("BB")]
        w, _ = _fenster(mods)
        st = _stapel(w, ["A", "BB"])
        st.fenster = mock.Mock()
        st.fenster.setValue.side_effect = lambda _v: w._update_batch_stop_clicked()
        w._update_batch_next()
        while schlange:
            schlange.pop(0)()
    w._handle_nxm_link.assert_not_called()
    assert w._update_requests == {} and w._update_batch is None
    assert st.uebersprungen == ["A", "BB"]


def test_download_ohne_meta_naechste(tmp_path, sofort):
    mods = [_mod("A"), _mod("BB")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    w._update_batch_dl_started(7)
    ohne = tmp_path / "ohne.zip"
    ohne.write_text("x")
    w._update_batch_dl_finished(7, str(ohne))
    assert st.fehler[0][0] == "A" and st.aktuell[0] == "BB"
    assert (mods[0].nexus_id, 2) not in w._update_requests


def test_anhalten_nimmt_download_aus_der_schlange(sofort):
    mods = [_mod("A")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A"])
    w._update_batch_next()
    dm.active_downloads.return_value = [
        SimpleNamespace(mod_id=99, file_id=2, download_id=3),
        SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2, download_id=4)]
    w._update_batch_stop_clicked()
    dm.cancel.assert_called_once_with(4)
    assert w._update_batch is None and st.uebersprungen == ["A"]


def test_toast_oeffnet_das_fenster_erst_nach_dem_klick(sofort):
    w, _ = _fenster([_mod("A")])
    w._updates_get_all = mock.Mock()
    with mock.patch("anvil.widgets.toast.Toast") as toast, \
            mock.patch("anvil._mainwindow.updates_batch.QTimer") as timer:
        w._updates_offer_all(1)
        slot = toast.return_value.clicked.connect.call_args[0][0]
        slot()
    w._updates_get_all.assert_not_called()
    timer.singleShot.assert_called_once_with(0, w._updates_get_all)


def test_kein_toast_wenn_nur_frameworks(tmp_path, sofort):
    ordner = tmp_path / "ArchiveXL"
    (ordner / "red4ext" / "plugins" / "ArchiveXL").mkdir(parents=True)
    (ordner / "red4ext" / "plugins" / "ArchiveXL" / "ArchiveXL.dll").write_text("x")
    w, _ = _fenster([_mod("ArchiveXL", install_path=ordner)])
    w._current_plugin = mock.Mock()
    w._current_plugin.is_framework_mod.return_value = object()
    with mock.patch("anvil.widgets.toast.Toast") as toast:
        w._updates_offer_all(1)
    toast.assert_not_called()


def test_fenster_wird_freigegeben(sofort):
    w, _ = _fenster([_mod("A")])
    w._nexus_api = mock.Mock()
    with mock.patch("anvil.dialogs.update_all_dialog.UpdateAllDialog") as dlg:
        dlg.return_value.exec.return_value = 0
        w._updates_get_all()
    dlg.return_value.deleteLater.assert_called_once()


def test_meldung_nach_pruefung_nur_mit_direkten(sofort):
    w, _ = _fenster([_mod("A", file_id=0, newest=0)])
    with mock.patch("anvil.widgets.toast.Toast") as toast:
        w._updates_offer_all(1)
        toast.assert_not_called()
        w._current_mod_entries = [_mod("A"), _mod("BB"), _mod("C", file_id=0, newest=0)]
        w._updates_offer_all(3)
        toast.assert_called_once()
        assert tr("updates.batch_toast", count=2) == toast.call_args[0][1]   # nur holbare
        w._current_mod_entries = [_mod("A")]
        w._updates_offer_all(1)
        assert toast.call_args[0][1] == tr("updates.batch_toast_one")


def test_selbst_geladene_datei_wird_nicht_doppelt_angefordert(sofort):
    """Die neue Datei laeuft schon (von Hand ueber die Nexus-Seite): kein zweiter Link."""
    a = _mod("A")
    w, dm = _fenster([a])
    dm.active_downloads.return_value = [SimpleNamespace(mod_id=a.nexus_id, file_id=2)]
    w._update_symbol_clicked("A")
    w._handle_nxm_link.assert_not_called()
    # der laufende Download ersetzt die Mod danach
    assert w._update_requests == {(a.nexus_id, 2): "A"}
    w._update_requests.clear()
    st = _stapel(w, ["A"])
    w._update_batch_next()
    w._handle_nxm_link.assert_not_called()
    assert st.uebersprungen == ["A"] and w._update_requests == {(a.nexus_id, 2): "A"}


def test_andere_datei_derselben_seite_laedt(sofort):
    """Von derselben Nexus-Seite laeuft gerade eine ANDERE Datei: das Update holt trotzdem."""
    a = _mod("A")
    w, dm = _fenster([a])
    dm.active_downloads.return_value = [SimpleNamespace(mod_id=a.nexus_id, file_id=99)]
    w._update_symbol_clicked("A")
    w._handle_nxm_link.assert_called_once()
    assert w._update_requests == {(a.nexus_id, 2): "A"}


def test_zwei_ordner_der_erste_auftrag_bleibt(sofort):
    """Auftrag A laeuft; Klick auf B (gleiche Datei) verdraengt A nicht."""
    a, b = _mod("A"), _mod("B")
    b.nexus_id = a.nexus_id
    w, dm = _fenster([a, b])
    w._update_symbol_clicked("A")
    dm.active_downloads.return_value = [SimpleNamespace(mod_id=a.nexus_id, file_id=2)]
    w._pending_nxm_links.clear()
    w._update_symbol_clicked("B")
    assert w._update_requests == {(a.nexus_id, 2): "A"}
    w._handle_nxm_link.assert_called_once()
    st = _stapel(w, ["B"])
    w._update_batch_next()
    assert w._update_requests == {(a.nexus_id, 2): "A"} and st.uebersprungen == ["B"]


def _mit_nexus(w):
    from anvil._mainwindow.nexus import _NexusMixin
    w._drop_pending_link = _NexusMixin._drop_pending_link.__get__(w)
    return _NexusMixin


@pytest.mark.parametrize("nachricht", ["HTTP 503 Service Unavailable", "429 Rate Limit"])
def test_gescheiterter_eigener_link_sperrt_nichts(sofort, nachricht):
    """Eigener nxm-Link (ohne Auftrag) scheitert: danach holt der Klick aufs Symbol."""
    a = _mod("A")
    w, _ = _fenster([a])
    nexus = _mit_nexus(w)
    w._pending_nxm_links[(a.nexus_id, 2)] = {"nxm": None, "mod_name": "", "mod_version": ""}
    w._pending_nxm_links[(999, 1)] = {"nxm": None}            # ein anderer offener Link
    nexus._on_nexus_error(w, f"download_link:cyberpunk2077:{a.nexus_id}:2", nachricht)
    assert list(w._pending_nxm_links) == [(999, 1)]           # nur der eigene ist weg
    w.statusBar().showMessage.assert_any_call(tr("status.nexus_error", message=nachricht), 5000)
    del w._pending_nxm_links[(999, 1)]
    st = _stapel(w, ["A"])
    w._update_batch_next()
    assert st.uebersprungen == []
    w._handle_nxm_link.assert_called_once()


def test_andere_datei_derselben_mod_wird_angefragt(sofort):
    """Die Sperre gilt je Datei, nicht fuer die ganze Mod."""
    from anvil.core.nxm_handler import NxmLink
    w, _ = _fenster([])
    nexus = _mit_nexus(w)
    w._nexus_api = mock.Mock()
    w._nexus_api.has_api_key.return_value = True
    nexus._handle_nxm_link(w, NxmLink(game="cyberpunk2077", mod_id=5, file_id=7))
    nexus._handle_nxm_link(w, NxmLink(game="cyberpunk2077", mod_id=5, file_id=8))
    assert w._nexus_api.get_download_links.call_count == 2


def test_zweiter_klick_auf_denselben_link_fragt_nicht_nochmal(sofort):
    """Zwei Anfragen, ein Eintrag: scheitert die erste, faende die zweite nichts mehr."""
    from anvil.core.nxm_handler import NxmLink
    w, _ = _fenster([])
    nexus = _mit_nexus(w)
    w._nexus_api = mock.Mock()
    w._nexus_api.has_api_key.return_value = True
    link = NxmLink(game="cyberpunk2077", mod_id=5, file_id=7)
    nexus._handle_nxm_link(w, link)
    nexus._handle_nxm_link(w, link)
    w._nexus_api.get_download_links.assert_called_once()
    w.statusBar().showMessage.assert_called_with(tr("status.nexus_already_requested"), 5000)
    nexus._on_nexus_error(w, "download_link:cyberpunk2077:5:7", "HTTP 503")
    nexus._handle_nxm_link(w, link)                       # danach geht es wieder
    assert w._nexus_api.get_download_links.call_count == 2


@pytest.mark.parametrize("antwort", [[], [{"URI": ""}]])
def test_leere_antwort_sperrt_nichts(sofort, antwort):
    a = _mod("A")
    w, _ = _fenster([a])
    nexus = _mit_nexus(w)
    w._pending_nxm_links[(a.nexus_id, 2)] = {"nxm": None, "mod_name": "", "mod_version": ""}
    w._cache_known_servers = mock.Mock()
    w._select_download_server = lambda data: ""
    w._pending_nxm_links[(999, 1)] = {"nxm": None}            # ein anderer offener Link
    nexus._on_nexus_response(w, f"download_link:cyberpunk2077:{a.nexus_id}:2", antwort)
    assert list(w._pending_nxm_links) == [(999, 1)]
    del w._pending_nxm_links[(999, 1)]
    w._update_symbol_clicked("A")
    w._handle_nxm_link.assert_called_once()


def test_als_alt_markiert_ist_nicht_direkt(sofort):
    _, browser = sofort
    a = _mod("A", file_id=5, newest=5, file_category="OLD_VERSION")
    w, _ = _fenster([a])
    (gruppe,) = w._updates_batch_groups()
    assert [i.direct for i in gruppe[1]] == [False]          # grau, nur ueber die Seite
    assert w._updates_batch_count() == 0
    st = _stapel(w, ["A"])
    w._update_batch_next()
    assert st.uebersprungen == ["A"]
    browser.assert_not_called()
    w._handle_nxm_link.assert_not_called()


def test_linkfehler_einer_anderen_mod(sofort):
    _, browser = sofort
    a, x = _mod("A"), _mod("XXXXX")
    w, _ = _fenster([a, x])
    w._update_requests[(x.nexus_id, 2)] = "XXXXX"            # vorher einzeln angeklickt
    st = _stapel(w, ["A"])
    w._update_batch_next()
    assert w._update_download_failed(f"download_link:cyberpunk2077:{x.nexus_id}:2",
                                     "HTTP 403 Forbidden")
    assert st.fehler == [] and st.aktuell[0] == "A" and st.nur_manuell == 0
    assert (a.nexus_id, 2) in w._update_requests
    browser.assert_called_once()                             # Einzel-Weg wie bisher


def test_anhalten_waehrend_der_link_noch_aussteht(sofort):
    a = _mod("A")
    w, _ = _fenster([a, _mod("BB")])
    _stapel(w, ["A", "BB"])
    w._update_batch_next()
    w._pending_nxm_links[(a.nexus_id, 2)] = {"nxm": None}    # was _handle_nxm_link eintraegt
    w._update_batch_stop_clicked()
    assert w._pending_nxm_links[(a.nexus_id, 2)]["verworfen"]  # kein Download danach


def _link_antwort(w, nexus, mod_id, file_id):
    w._cache_known_servers = mock.Mock()
    w._select_download_server = lambda data: "https://cdn/x.zip"
    w._game_panel.download_manager().enqueue.return_value = 3
    nexus._on_nexus_response(w, f"download_link:cyberpunk2077:{mod_id}:{file_id}", [{"URI": "x"}])


def test_angehaltene_anfrage_startet_keinen_download(sofort):
    a = _mod("A")
    w, dm = _fenster([a, _mod("BB")])
    nexus = _mit_nexus(w)
    _stapel(w, ["A", "BB"])
    w._update_batch_next()
    w._pending_nxm_links[(a.nexus_id, 2)] = {"nxm": None, "mod_name": "", "mod_version": ""}
    w._update_batch_stop_clicked()
    _link_antwort(w, nexus, a.nexus_id, 2)
    dm.enqueue.assert_not_called()
    assert (a.nexus_id, 2) not in w._pending_nxm_links


def test_nach_anhalten_nimmt_ein_neuer_klick_die_anfrage_wieder_auf(sofort):
    """Scheitert sonst die alte Anfrage, raeumt sie den neuen Eintrag ab."""
    from anvil.core.nxm_handler import NxmLink
    a = _mod("A")
    w, dm = _fenster([a])
    nexus = _mit_nexus(w)
    w._nexus_api = mock.Mock()
    w._nexus_api.has_api_key.return_value = True
    w._handle_nxm_link = lambda link: nexus._handle_nxm_link(w, link)
    w._handle_nxm_link(NxmLink(game="cyberpunk2077", mod_id=a.nexus_id, file_id=2))
    w._pending_nxm_links[(a.nexus_id, 2)]["verworfen"] = True    # angehalten
    w._update_symbol_clicked("A")
    w._nexus_api.get_download_links.assert_called_once()        # keine zweite Anfrage
    assert not w._pending_nxm_links[(a.nexus_id, 2)]["verworfen"]
    _link_antwort(w, nexus, a.nexus_id, 2)
    dm.enqueue.assert_called_once()


def test_browser_klick_waehrend_derselbe_download_laeuft(sofort):
    from anvil.core.nxm_handler import NxmLink
    w, dm = _fenster([])
    nexus = _mit_nexus(w)
    w._nexus_api = mock.Mock()
    w._nexus_api.has_api_key.return_value = True
    dm.active_downloads.return_value = [SimpleNamespace(mod_id=5, file_id=7)]
    nexus._handle_nxm_link(w, NxmLink(game="cyberpunk2077", mod_id=5, file_id=7))
    w._nexus_api.get_download_links.assert_not_called()
    w.statusBar().showMessage.assert_called_with(tr("status.nexus_already_requested"), 5000)


def test_zusammenfassung_wird_gezeigt(sofort):
    box, _ = sofort
    w, _ = _fenster([])
    _stapel(w, ["Weg"])
    w._update_batch_next()
    assert w._update_batch is None
    box.return_value.exec.assert_called_once()


def test_anzeigenamen_von_mod_und_trenner(sofort):
    trenner = _mod("Kleid_separator", is_separator=True, nexus_id=0,
                   display_name="Kleidung & Schuhe")
    a = _mod("A-1234-1-0", display_name="Schoenes Kleid")
    w, _ = _fenster([trenner, a])
    (gruppe,) = w._updates_batch_groups()
    assert gruppe[0] == "Kleidung & Schuhe"
    assert gruppe[1][0].name == "Schoenes Kleid"


def test_kein_angebot_waehrend_des_stapels(sofort):
    w, _ = _fenster([_mod("A")])
    _stapel(w, ["A"])
    with mock.patch("anvil.widgets.toast.Toast") as toast:
        w._updates_offer_all(1)
        toast.assert_not_called()


def _dialog_zwei():
    from anvil.dialogs.update_all_dialog import UpdateAllDialog, UpdateItem
    return UpdateAllDialog(None, [("G", [UpdateItem("A", "A", "1", "2"),
                                         UpdateItem("B", "B", "1", "2"),
                                         UpdateItem("S", "S", "1", "2", direct=False)])])


def test_eine_von_zwei_aus_ueberschrift_bleibt_an(app):
    """Eine einzeln abgewaehlte Mod darf nicht aussehen, als waere die Gruppe aus."""
    d = _dialog_zwei()
    kopf = _kopf(d, 0)
    kopf.child(0).setCheckState(0, Qt.CheckState.Unchecked)
    assert kopf.checkState(0) == Qt.CheckState.Checked
    assert d.auswahl() == ["B"]
    kopf.child(1).setCheckState(0, Qt.CheckState.Unchecked)
    assert kopf.checkState(0) == Qt.CheckState.Unchecked       # jetzt ist keine mehr an
    assert d.auswahl() == []
    kopf.child(0).setCheckState(0, Qt.CheckState.Checked)
    assert kopf.checkState(0) == Qt.CheckState.Checked
    assert d.auswahl() == ["A"]
    d.deleteLater()


def test_ueberschrift_bei_teilauswahl_schaltet_alle_aus(app):
    d = _dialog_zwei()
    kopf = _kopf(d, 0)
    kopf.child(0).setCheckState(0, Qt.CheckState.Unchecked)
    kopf.setCheckState(0, Qt.CheckState.Unchecked)
    assert d.auswahl() == []
    kopf.setCheckState(0, Qt.CheckState.Checked)
    assert d.auswahl() == ["A", "B"]
    d.deleteLater()


def _maus_auf(d, item, spalte):
    from PySide6.QtTest import QTest
    liste = d._liste
    r = liste.visualItemRect(item)
    x = liste.columnViewportPosition(spalte) + liste.columnWidth(spalte) // 2
    QTest.mouseClick(liste.viewport(), Qt.MouseButton.LeftButton,
                     pos=QPoint(x, r.center().y()))
    QApplication.processEvents()


def test_echter_klick_auf_schalter_und_name(app):
    d = _dialog_zwei()
    d.show()
    QApplication.processEvents()
    kopf = _kopf(d, 0)
    _maus_auf(d, kopf.child(0), 0)                     # Schalter von A
    assert d.auswahl() == ["B"]
    assert kopf.checkState(0) == Qt.CheckState.Checked
    _maus_auf(d, kopf.child(1), 1)                     # Name von B
    assert d.auswahl() == []
    assert kopf.checkState(0) == Qt.CheckState.Unchecked
    _maus_auf(d, kopf.child(1), 2)                     # Versionsspalte von B
    assert d.auswahl() == ["B"]
    _maus_auf(d, kopf.child(2), 1)                     # grau, nur ueber die Seite
    assert d.auswahl() == ["B"]
    assert kopf.child(2).data(0, Qt.ItemDataRole.CheckStateRole) is None
    _maus_auf(d, kopf, 1)                              # Trenner-Name schaltet die Gruppe
    assert d.auswahl() == []
    _maus_auf(d, kopf, 1)
    assert d.auswahl() == ["A", "B"]
    d.deleteLater()


def _echter_doppelklick(d, item, spalte, taste=Qt.MouseButton.LeftButton):
    """Folge wie bei einer echten Maus; QTest.mouseDClick bildet sie nicht nach."""
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    liste = d._liste
    r = liste.visualItemRect(item)
    p = QPoint(liste.columnViewportPosition(spalte) + liste.columnWidth(spalte) // 2,
               r.center().y())
    for typ in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
                QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick,
                QEvent.Type.MouseButtonRelease):
        knopf = (Qt.MouseButton.NoButton if typ == QEvent.Type.MouseButtonRelease
                 else taste)
        QApplication.sendEvent(liste.viewport(), QMouseEvent(
            typ, QPointF(p), QPointF(liste.viewport().mapToGlobal(p)),
            taste, knopf, Qt.KeyboardModifier.NoModifier))
    QApplication.processEvents()


@pytest.mark.parametrize("taste", [Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton,
                                   Qt.MouseButton.MiddleButton])
@pytest.mark.parametrize("spalte", [0, 1, 2])
def test_doppelklick_aendert_nichts(app, spalte, taste):
    d = _dialog_zwei()
    d.show()
    QApplication.processEvents()
    kopf = _kopf(d, 0)
    _echter_doppelklick(d, kopf.child(0), spalte, taste)
    assert d.auswahl() == ["A", "B"]
    _echter_doppelklick(d, kopf, spalte, taste)
    assert d.auswahl() == ["A", "B"]
    d.deleteLater()


@pytest.mark.parametrize("taste", [Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton])
@pytest.mark.parametrize("spalte", [0, 1])
def test_nur_die_linke_taste_schaltet(app, taste, spalte):
    from PySide6.QtTest import QTest
    d = _dialog_zwei()
    d.show()
    QApplication.processEvents()
    liste = d._liste
    item = _kopf(d, 0).child(0)
    r = liste.visualItemRect(item)
    QTest.mouseClick(liste.viewport(), taste, pos=QPoint(
        liste.columnViewportPosition(spalte) + liste.columnWidth(spalte) // 2, r.center().y()))
    QApplication.processEvents()
    assert d.auswahl() == ["A", "B"]
    d.deleteLater()


def _fenster_auf_bildschirm(breite, hoehe):
    from unittest import mock
    from PySide6.QtCore import QRect
    from anvil.dialogs.update_all_dialog import UpdateAllDialog, UpdateItem
    bildschirm = mock.Mock()
    bildschirm.availableGeometry.return_value = QRect(0, 0, breite, hoehe)
    with mock.patch.object(UpdateAllDialog, "screen", return_value=bildschirm):
        return UpdateAllDialog(None, [("G", [UpdateItem("A", "A", "1", "2")])])


def test_fenster_passt_auf_kleinen_bildschirm(app):
    d = _fenster_auf_bildschirm(700, 500)
    assert (d.width(), d.height()) == (660, 460)
    d.deleteLater()


def test_fenster_ist_gross_genug(app):
    d = _fenster_auf_bildschirm(1920, 1080)
    assert (d.width(), d.height()) == (820, 660)
    d.deleteLater()


def test_hinweis_nur_ueber_die_seite(app):
    d = _dialog_zwei()
    assert tr("updates.batch_page_only") in _kopf(d, 0).child(2).text(1)
    d.deleteLater()


def test_los_startet(app):
    d = _dialog_zwei()
    ergebnis = []
    d.finished.connect(ergebnis.append)
    d.show()
    d._los.click()
    assert ergebnis == [1]
    d.deleteLater()


def test_abbrechen_startet_nichts(app):
    from PySide6.QtWidgets import QPushButton
    d = _dialog_zwei()
    knopf = next(b for b in d.findChildren(QPushButton) if b.text() == tr("button.cancel"))
    ergebnis = []
    d.finished.connect(ergebnis.append)
    d.show()
    knopf.click()
    assert ergebnis == [0]
    d.deleteLater()


def test_texte_in_allen_sprachen():
    schluessel = [("menu", "get_all_mod_updates"), ("tooltip", "update_click")] + [
        ("updates", k) for k in (
            "batch_title", "batch_intro", "batch_all_on", "batch_all_off", "batch_start",
            "batch_no_group", "batch_page_only", "batch_framework", "batch_framework_tip",
            "batch_none", "batch_game_running", "batch_already", "batch_progress",
            "batch_loading", "batch_stop", "batch_summary", "batch_stopped",
            "batch_stopped_game", "batch_stopped_premium", "batch_reason_no_answer",
            "batch_reason_not_replaced", "batch_reason_manual", "batch_details_ok",
            "batch_details_failed", "batch_details_skipped", "batch_toast",
            "batch_start_one", "batch_reason_no_meta", "batch_stopped_game_now",
            "batch_toast_one", "batch_fomod", "batch_fomod_tip",
            "batch_stopped_rate_limit")] + [
        ("updates", "already_loading"), ("status", "nexus_already_requested")]
    dateien = list((Path(__file__).parent.parent / "anvil" / "locales").glob("*.json"))
    assert len(dateien) == 7
    for datei in dateien:
        daten = json.loads(datei.read_text(encoding="utf-8"))
        for teil, k in schluessel:
            assert daten[teil][k], (datei.name, teil, k)
        assert "{count}" in daten["updates"]["batch_start"]
        assert "{percent}" in daten["updates"]["batch_loading"]


# ── Klick auf das Symbol ─────────────────────────────────────────────

@pytest.fixture
def liste(app):
    from anvil.models._mod_list_model.rows import ModRow
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    v.resize(900, 300)
    v.source_model().set_mods([
        ModRow(True, "Mit", folder_name="Mit", version="1.0",
               update_info=("version", "1.0", "2.0")),
        ModRow(True, "Ohne", folder_name="Ohne", version="1.0"),
        ModRow(True, "Auch", folder_name="Auch", version="1.0",
               update_info=("version", "1.0", "2.0")),
        ModRow(True, "Trenner_separator", folder_name="Trenner_separator",
               is_separator=True, update_info=("version", "1.0", "2.0")),
    ])
    v.show()
    QApplication.processEvents()
    yield v
    v.deleteLater()


def _symbol_punkt(v, row):
    from anvil.models.mod_list_model import COL_VERSION
    t = v._tree
    idx = v._proxy_model.mapFromSource(v.source_model().index(row, COL_VERSION))
    rect = t.visualRect(idx)
    return idx, rect


def test_klick_auf_das_symbol_meldet_die_zeile(liste):
    from PySide6.QtTest import QTest
    t = liste._tree
    idx, rect = _symbol_punkt(liste, 0)
    assert rect.width() > 0
    # Das Symbol sitzt links in der Zelle
    treffer = [x for x in range(rect.left(), rect.right())
               if t._update_icon_row(QPoint(x, rect.center().y())) == 0]
    assert treffer and treffer[0] - rect.left() < 12
    # Nur das Symbol (plus 3 px Rand je Seite) -- nicht bis in die Versionsnummer
    from PySide6.QtWidgets import QStyle
    symbol = t.style().pixelMetric(QStyle.PixelMetric.PM_SmallIconSize)
    assert len(treffer) <= symbol + 6
    punkt = QPoint(treffer[len(treffer) // 2], rect.center().y())
    # Gleich rechts neben dem Symbol beginnt die Versionsnummer
    zahl = QPoint(treffer[-1] + 10, rect.center().y())
    assert rect.contains(zahl)
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)          # bis nach aussen weitergereicht
    warten = QApplication.doubleClickInterval() + 100
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=punkt)
    QTest.qWait(warten)
    assert gemeldet == ["Mit"]                                # der Ordner, nicht die Zeile
    # Rechts neben dem Symbol (auf der Versionsnummer) passiert nichts
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=zahl)
    QTest.qWait(warten)
    assert gemeldet == ["Mit"]
    # Strg-Klick waehlt nur aus
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.ControlModifier, punkt)
    QTest.qWait(warten)
    assert gemeldet == ["Mit"]
    # Doppelklick oeffnet die Details -- kein Update (wie echt: erst ein Klick)
    details = []
    t.doubleClicked.connect(details.append)
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=punkt)
    QTest.mouseDClick(t.viewport(), Qt.MouseButton.LeftButton, pos=punkt)
    QTest.qWait(warten)
    assert gemeldet == ["Mit"]
    assert len(details) == 1
    # Doppelklick mit leicht verrutschtem zweiten Druck: immer noch kein Update
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(treffer[-1], punkt.y()))
    QTest.mouseDClick(t.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(treffer[-1] + 4, punkt.y()))
    QTest.qWait(warten)
    assert gemeldet == ["Mit"]
    # Auf dem Symbol druecken, auf der Versionsnummer loslassen: nichts
    QTest.mousePress(t.viewport(), Qt.MouseButton.LeftButton, pos=punkt)
    QTest.mouseRelease(t.viewport(), Qt.MouseButton.LeftButton, pos=zahl)
    QTest.qWait(warten)
    assert gemeldet == ["Mit"]


def _mitte_des_symbols(v, row):
    t = v._tree
    _, rect = _symbol_punkt(v, row)
    treffer = [x for x in range(rect.left(), rect.right())
               if t._update_icon_row(QPoint(x, rect.center().y())) == row]
    return QPoint(treffer[len(treffer) // 2], rect.center().y())


def test_zwei_symbole_schnell_nacheinander(liste):
    from PySide6.QtTest import QTest
    t = liste._tree
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=_mitte_des_symbols(liste, 0))
    QTest.qWait(100)
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=_mitte_des_symbols(liste, 2))
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    assert gemeldet == ["Mit", "Auch"]
    # Symbol, dann gleich ein Doppelklick auf eine andere Zeile: das Symbol zaehlt
    gemeldet.clear()
    _, rect = _symbol_punkt(liste, 1)
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=_mitte_des_symbols(liste, 0))
    QTest.qWait(100)
    woanders = QPoint(rect.right() - 2, rect.center().y())
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=woanders)   # wie echt:
    QTest.mouseDClick(t.viewport(), Qt.MouseButton.LeftButton, pos=woanders)  # Druck, dann Doppelklick
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    assert gemeldet == ["Mit"]


def test_doppelklick_rutscht_in_die_nachbarzeile(liste):
    """Qt zaehlt ein paar Pixel Abstand noch als Doppelklick -- auch ueber die Zeilengrenze."""
    from PySide6.QtTest import QTest
    t = liste._tree
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)
    _, rect = _symbol_punkt(liste, 0)
    x = _mitte_des_symbols(liste, 0).x()
    unten = [y for y in range(rect.top(), rect.bottom() + 1)
             if t._update_icon_row(QPoint(x, y)) == 0][-1]
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(x, unten))
    unter = QPoint(x, unten + 4)
    assert unter.y() > rect.bottom()                          # schon die naechste Zeile
    QTest.mouseDClick(t.viewport(), Qt.MouseButton.LeftButton, pos=unter)
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    assert gemeldet == []


def test_klick_unter_zugeklapptem_trenner_trifft_die_richtige_mod(app):
    """Die Zeile in der Ansicht ist nicht die Zeile in der Liste."""
    from PySide6.QtTest import QTest
    from anvil.models._mod_list_model.rows import ModRow
    from anvil.models.mod_list_model import COL_VERSION
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    v.resize(900, 300)
    u = ("version", "1.0", "2.0")
    v.source_model().set_mods([
        ModRow(True, "S1_separator", folder_name="S1_separator", is_separator=True),
        ModRow(True, "X", folder_name="X", version="1.0"),
        ModRow(True, "S2_separator", folder_name="S2_separator", is_separator=True),
        ModRow(True, "B", folder_name="B", version="1.0", update_info=u),
        ModRow(True, "C", folder_name="C", version="1.0", update_info=u),
    ])
    v.show()
    t = v._tree
    t._collapsed_separators.add("S1_separator")
    t._apply_separator_filter()
    QApplication.processEvents()
    idx = v._proxy_model.mapFromSource(v.source_model().index(4, COL_VERSION))
    assert idx.row() != 4
    gemeldet = []
    v.update_clicked.connect(gemeldet.append)
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=_mitte_des_symbols(v, 4))
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    assert gemeldet == ["C"]
    v.deleteLater()


def _fensterpunkt(v, p):
    return v._tree.viewport().mapTo(v._tree.window(), p)


@pytest.fixture
def langer_doppelklick():
    """QTest schiebt die Zeitstempel weit -- sonst erkennt Qt keinen Doppelklick."""
    alt = QApplication.doubleClickInterval()
    QApplication.setDoubleClickInterval(60000)
    yield
    QApplication.setDoubleClickInterval(alt)


@pytest.mark.parametrize("dx,dy", [(0, 0), (4, 0), (0, 4), (3, 3), (4, 4)])
def test_echter_doppelklick_verrutscht_kein_update(liste, langer_doppelklick, dx, dy):
    """Ueber das Fenster: Qt selbst entscheidet, ob es ein Doppelklick ist."""
    from PySide6.QtTest import QTest
    t = liste._tree
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)
    w = t.window().windowHandle()
    a = _fensterpunkt(liste, _mitte_des_symbols(liste, 0))
    b = a + QPoint(dx, dy)
    QTest.mouseMove(w, a)
    QTest.mousePress(w, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseRelease(w, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(w, b)
    QTest.mousePress(w, Qt.MouseButton.LeftButton, pos=b)
    QTest.mouseRelease(w, Qt.MouseButton.LeftButton, pos=b)
    assert not t._update_click_timer.isActive() and gemeldet == []


def test_echter_doppelklick_woanders_meldet_das_symbol(liste, langer_doppelklick):
    from PySide6.QtTest import QTest
    t = liste._tree
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)
    w = t.window().windowHandle()
    a = _fensterpunkt(liste, _mitte_des_symbols(liste, 0))
    _, rect = _symbol_punkt(liste, 1)
    b = _fensterpunkt(liste, rect.center())
    QTest.mouseMove(w, a)
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(w, b)
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=b)
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=b)
    assert gemeldet == ["Mit"]
    assert not t._update_click_timer.isActive()        # nicht noch einmal melden


@pytest.mark.parametrize("dx", [0, 1, 2])
def test_echter_klick_mit_zittern(liste, dx):
    """Ein Pixel Bewegung beim Klicken (Touchpad) ist noch kein Ziehen."""
    from PySide6.QtTest import QTest
    t = liste._tree
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)
    w = t.window().windowHandle()
    a = _fensterpunkt(liste, _mitte_des_symbols(liste, 0))
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    QTest.mouseMove(w, a)
    QTest.mousePress(w, Qt.MouseButton.LeftButton, pos=a)
    if dx:
        QTest.mouseMove(w, a + QPoint(dx, 0))
    QTest.mouseRelease(w, Qt.MouseButton.LeftButton, pos=a + QPoint(dx, 0))
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    assert gemeldet == ["Mit"]


def test_symbol_dann_klick_woanders_meldet_einmal(liste):
    from PySide6.QtTest import QTest
    t = liste._tree
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)
    _, rect = _symbol_punkt(liste, 1)
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=_mitte_des_symbols(liste, 0))
    QTest.qWait(50)
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert gemeldet == ["Mit"]                          # sofort beim neuen Druck
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    assert gemeldet == ["Mit"]                          # und nur einmal


def test_symbol_dann_rechtsklick_meldet_vor_dem_menue(liste):
    from PySide6.QtTest import QTest
    t = liste._tree
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)
    _, rect = _symbol_punkt(liste, 1)
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=_mitte_des_symbols(liste, 0))
    QTest.mousePress(t.viewport(), Qt.MouseButton.RightButton, pos=rect.center())
    assert gemeldet == ["Mit"]                          # noch bevor das Menue aufgeht
    QTest.mouseRelease(t.viewport(), Qt.MouseButton.RightButton, pos=rect.center())


@pytest.mark.parametrize("taste", [Qt.KeyboardModifier.NoModifier,
                                   Qt.KeyboardModifier.ControlModifier,
                                   Qt.KeyboardModifier.ShiftModifier])
def test_trenner_klappt_auch_mit_strg_und_umschalt(liste, taste):
    """Wie bisher: die Tasten aendern am Auf- und Zuklappen nichts."""
    from PySide6.QtTest import QTest
    from anvil.models.mod_list_model import COL_NAME
    t = liste._tree
    idx = liste._proxy_model.mapFromSource(liste.source_model().index(3, COL_NAME))
    punkt = t.visualRect(idx).center()
    vorher = "Trenner_separator" in t._collapsed_separators
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, taste, punkt)
    assert ("Trenner_separator" in t._collapsed_separators) != vorher


def test_zweiter_druck_im_naechsten_trenner_klappt_ihn(app, langer_doppelklick):
    """Wie bisher: Klick auf S1 klappt zu, S2 rueckt hoch, ein Druck gleich darunter klappt S2."""
    from PySide6.QtTest import QTest
    from anvil.models._mod_list_model.rows import ModRow
    from anvil.models.mod_list_model import COL_NAME
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    v.resize(900, 400)
    v.source_model().set_mods([
        ModRow(True, "S1_separator", folder_name="S1_separator", is_separator=True),
        ModRow(True, "A", folder_name="A", version="1.0"),
        ModRow(True, "S2_separator", folder_name="S2_separator", is_separator=True),
        ModRow(True, "B", folder_name="B", version="1.0"),
    ])
    v.show()
    QApplication.processEvents()
    t = v._tree
    w = t.window().windowHandle()
    r0 = t.visualRect(v._proxy_model.mapFromSource(v.source_model().index(0, COL_NAME)))
    a = t.viewport().mapTo(t.window(), QPoint(r0.center().x(), r0.bottom() - 1))
    b = a + QPoint(0, 4)
    QTest.mouseMove(w, a)
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=a)
    assert sorted(t._collapsed_separators) == ["S1_separator"]
    QTest.mouseMove(w, b)
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=b)
    assert sorted(t._collapsed_separators) == ["S1_separator", "S2_separator"]
    v.deleteLater()


def test_doppelklick_rutscht_auf_das_naechste_symbol(liste):
    """Der zweite Druck eines Doppelklicks landet auf dem Symbol einer anderen Mod."""
    from PySide6.QtTest import QTest
    t = liste._tree
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)
    b = _mitte_des_symbols(liste, 2)
    QTest.mouseClick(t.viewport(), Qt.MouseButton.LeftButton, pos=_mitte_des_symbols(liste, 0))
    QTest.mouseDClick(t.viewport(), Qt.MouseButton.LeftButton, pos=b)
    QTest.mouseRelease(t.viewport(), Qt.MouseButton.LeftButton, pos=b)
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    assert gemeldet == []


def test_ziehen_ueber_das_symbol_ist_kein_klick(liste):
    """Weiter als die Zieh-Schwelle bewegt: das war Ziehen, kein Klick."""
    from PySide6.QtTest import QTest
    t = liste._tree
    gemeldet = []
    liste.update_clicked.connect(gemeldet.append)
    _, rect = _symbol_punkt(liste, 0)
    y = rect.center().y()
    treffer = [x for x in range(rect.left(), rect.right()) if t._update_icon_row(QPoint(x, y)) == 0]
    assert treffer[-1] - treffer[0] >= QApplication.startDragDistance()
    w = t.window().windowHandle()
    a = _fensterpunkt(liste, QPoint(treffer[0], y))
    b = _fensterpunkt(liste, QPoint(treffer[-1], y))
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    QTest.mouseMove(w, a)
    QTest.mousePress(w, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(w, b)
    QTest.mouseRelease(w, Qt.MouseButton.LeftButton, pos=b)
    QTest.qWait(QApplication.doubleClickInterval() + 100)
    assert gemeldet == []


def test_hand_nur_ueber_dem_symbol(liste):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    t = liste._tree

    def bewegen(punkt):
        e = QMouseEvent(QEvent.Type.MouseMove, QPointF(punkt), QPointF(t.viewport().mapToGlobal(punkt)),
                        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(t.viewport(), e)

    hand = Qt.CursorShape.PointingHandCursor
    bewegen(_mitte_des_symbols(liste, 0))
    assert t.viewport().cursor().shape() == hand
    _, rect = _symbol_punkt(liste, 1)
    bewegen(rect.center())
    assert t.viewport().cursor().shape() != hand
    bewegen(_mitte_des_symbols(liste, 0))
    assert t.viewport().cursor().shape() == hand
    QApplication.sendEvent(t, QEvent(QEvent.Type.Leave))  # Maus verlaesst die Liste
    assert t.viewport().cursor().shape() != hand


def test_trenner_symbol_klappt_nur(liste):
    from anvil.models.mod_list_model import COL_VERSION
    t = liste._tree
    idx, rect = _symbol_punkt(liste, 3)
    assert idx.data(Qt.ItemDataRole.DecorationRole) is not None   # das Symbol ist da
    assert all(t._update_icon_row(QPoint(x, rect.center().y())) == -1
               for x in range(rect.left(), rect.right()))
    assert COL_VERSION == idx.column()


def test_ohne_update_kein_klick(liste):
    t = liste._tree
    _, rect = _symbol_punkt(liste, 1)
    assert all(t._update_icon_row(QPoint(x, rect.center().y())) == -1
               for x in range(rect.left(), rect.right()))


def test_tooltip_sagt_klicken(liste):
    from anvil.models.mod_list_model import COL_VERSION
    m = liste.source_model()
    tipp = m.data(m.index(0, COL_VERSION), Qt.ItemDataRole.ToolTipRole)
    assert "\n" in tipp and tipp.split("\n")[-1]


# ── Echtes Hauptfenster: zwei Updates laufen ganz durch ──────────────

_ECHT = """
import json, time, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QDialog
from anvil.core.mod_metadata import read_meta_ini
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
# Zusammengesetzt: sonst steht der Name in der Befehlszeile dieses Prozesses,
# und ein paralleler Test haelt ihn fuer das laufende Spiel
(spiel / "bin" / "x64" / ("Cyberpunk" + "2077" + ".exe")).write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
inst = im.create_instance(plugin, "Test")
mods = inst / ".mods"
jetzt = int(time.time())
namen = ["Kleidung_separator", "Alpha", "Beta", "Gamma"]
ids = {"Alpha": (501, 11, 12), "Beta": (502, 21, 22), "Gamma": (503, 31, 31)}
for n in namen:
    (mods / n).mkdir()
    if n in ids:
        mid, alt, neu = ids[n]
        (mods / n / "meta.ini").write_text(
            f"[General]\\nversion=1.0\\nmodid={mid}\\nfileid={alt}\\nrepository=Nexus\\n"
            f"newestVersion=2.0\\nnewestFileId={neu}\\nlastUpdateCheck={jetzt}\\n"
            f"category=7\\n", encoding="utf-8")
        (mods / n / "archive" / "pc" / "mod").mkdir(parents=True)
        (mods / n / "archive" / "pc" / "mod" / f"{n.lower()}.archive").write_text("alt")
    else:
        (mods / n / "meta.ini").write_text("[General]\\n", encoding="utf-8")
(inst / ".profiles" / "modlist.txt").write_text("".join(f"+{n}\\n" for n in namen))
(inst / ".profiles" / "Default" / "active_mods.json").write_text(json.dumps(namen[1:]))
im.set_current_instance("Test")
fenster.switch_instance("Test")
# Fremde Prozesse (andere Tests, ein echtes Spiel) zaehlen hier nicht als Spiel
fenster._game_panel.is_game_running = lambda: False
app.processEvents()
"""


def test_echtes_fenster_holt_alle_nacheinander(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_ECHT + """
gruppen = fenster._updates_batch_groups()
ergebnis["gruppen"] = [(t, [i.folder for i in its]) for t, its in gruppen]

dm = fenster._game_panel.download_manager()
from anvil._mainwindow.helpers import _active_instance_paths
dl = _active_instance_paths(fenster).downloads
dl.mkdir(exist_ok=True)
geladen = []
modal = []
def holen(link):
    geladen.append(link.mod_id)
    name = [n for n, v in ids.items() if v[0] == link.mod_id][0]
    archiv = dl / f"{name}-{link.mod_id}-2-0.zip"
    with zipfile.ZipFile(archiv, "w") as z:
        z.writestr(f"archive/pc/mod/{name.lower()}.archive", "neu")
    Path(str(archiv) + ".meta").write_text(
        f"[General]\\nmodID={link.mod_id}\\nfileID={link.file_id}\\n")
    nummer = 900 + len(geladen)
    dm._downloads[nummer] = SimpleNamespace(mod_id=link.mod_id, file_id=link.file_id,
                                            status="finished")
    def fertig():
        modal.append(type(QApplication.activeModalWidget()).__name__)
        dm.download_started.emit(nummer)
        dm.download_finished.emit(nummer, str(archiv))
    QTimer.singleShot(50, fertig)
fenster._handle_nxm_link = holen

box = mock.MagicMock()
with mock.patch("anvil._mainwindow.updates_batch.QMessageBox", box):
    fenster._update_batch_start(["Alpha", "Beta"])
    schleife = QEventLoop()
    pruefer = QTimer()
    pruefer.timeout.connect(lambda: fenster._update_batch is None and schleife.quit())
    pruefer.start(50)
    QTimer.singleShot(30000, schleife.quit)
    schleife.exec()
ergebnis["fertig"] = fenster._update_batch is None
ergebnis["geladen"] = geladen
ergebnis["modal"] = modal
ergebnis["text"] = box.call_args[0][2] if box.call_args else ""
for n in ("Alpha", "Beta", "Gamma"):
    ergebnis[n] = (mods / n / "archive" / "pc" / "mod" / f"{n.lower()}.archive").read_text()
    m = read_meta_ini(mods / n)
    ergebnis[n + "_meta"] = [m.get("fileid"), m.get("category")]
sicherung = inst / ".backups" / "Mod-Updates"
ergebnis["sicherung"] = sorted(p.name for p in sicherung.iterdir()) if sicherung.is_dir() else []
ergebnis["auftraege"] = len(fenster._update_requests)
""")
    # Gamma ist schon aktuell; Kleidung ist der Trenner
    assert ergebnis["gruppen"] == [["Kleidung", ["Alpha", "Beta"]]]
    assert ergebnis["fertig"]
    assert ergebnis["geladen"] == [501, 502]                  # nacheinander
    assert ergebnis["modal"] == ["QProgressDialog"] * 2      # Fortschritt war offen
    assert ergebnis["text"].startswith("2 ")
    assert ergebnis["Alpha"] == ergebnis["Beta"] == "neu"
    assert ergebnis["Gamma"] == "alt"
    assert ergebnis["Alpha_meta"] == ["12", "7"]             # neue Datei, Kategorie bleibt
    assert ergebnis["Beta_meta"] == ["22", "7"]
    assert ergebnis["sicherung"] == ["Alpha (1.0)", "Beta (1.0)"]
    assert ergebnis["auftraege"] == 0


_STAPEL_LAUF = """
from anvil._mainwindow.helpers import _active_instance_paths
dm = fenster._game_panel.download_manager()
dl = _active_instance_paths(fenster).downloads
dl.mkdir(exist_ok=True)
def holen(link):
    name = [n for n, v in ids.items() if v[0] == link.mod_id][0]
    archiv = dl / f"{name}-{link.mod_id}-2-0.zip"
    with zipfile.ZipFile(archiv, "w") as z:
        z.writestr(f"archive/pc/mod/{name.lower()}.archive", "neu")
        for pfad, inhalt in EXTRA.get(name, {}).items():
            z.writestr(pfad, inhalt)
    Path(str(archiv) + ".meta").write_text(
        f"[General]\\nmodID={link.mod_id}\\nfileID={link.file_id}\\n")
    nummer = 900 + link.mod_id
    dm._downloads[nummer] = SimpleNamespace(mod_id=link.mod_id, file_id=link.file_id,
                                            status="finished")
    art = VERHALTEN.get(name, "ok")
    if art == "anhalten":           # Knopf „Anhalten“ statt Download
        QTimer.singleShot(50, lambda: fenster._update_batch.fenster.canceled.emit())
        return
    if art == "fehler":
        dm._downloads[nummer].status = "failed"
        QTimer.singleShot(50, lambda: (dm.download_started.emit(nummer),
                                       dm.download_error.emit(nummer, "kaputt")))
        return
    if art == "ohne_meta":          # Archiv ohne .meta: nicht als Update erkennbar
        Path(str(archiv) + ".meta").unlink()
    if art == "langsam":            # laenger als die Wartezeit auf Nexus
        QTimer.singleShot(20, lambda: dm.download_started.emit(nummer))
        def fortschritt():
            dm.download_progress.emit(nummer, 50.0, "")
            LADE.append(fenster._update_batch.fenster.labelText())
        QTimer.singleShot(300, fortschritt)
        QTimer.singleShot(700, lambda: dm.download_finished.emit(nummer, str(archiv)))
        return
    def fertig():
        dm.download_started.emit(nummer)
        dm.download_finished.emit(nummer, str(archiv))
    QTimer.singleShot(50, fertig)
VERHALTEN = globals().get("VERHALTEN", {})
LADE = []
EXTRA = globals().get("EXTRA", {})
fenster._handle_nxm_link = holen
box = mock.MagicMock()
from PySide6.QtWidgets import QProgressDialog
SICHTBAR = []
def _box(*a, **k):
    # Steht der Fortschritt noch hinter der Zusammenfassung?
    SICHTBAR.extend(d.isVisible() for d in fenster.findChildren(QProgressDialog))
    return box.return_value
box.side_effect = _box
_rest_offen = fenster._update_rest_open
def _rest(*a, **k):
    SICHTBAR.extend(d.isVisible() for d in fenster.findChildren(QProgressDialog))
    return _rest_offen(*a, **k)
fenster._update_rest_open = _rest
with mock.patch("anvil._mainwindow.updates_batch.QMessageBox", box):
    fenster._update_batch_start(["Alpha", "Beta"])
    schleife = QEventLoop()
    pruefer = QTimer()
    pruefer.timeout.connect(lambda: fenster._update_batch is None and schleife.quit())
    pruefer.start(50)
    QTimer.singleShot(30000, schleife.quit)
    schleife.exec()
ergebnis["fertig"] = fenster._update_batch is None
ergebnis["lade"] = LADE
ergebnis["fortschritt_offen"] = SICHTBAR
ergebnis["text"] = box.call_args[0][2] if box.call_args else ""
ergebnis["details"] = box.return_value.setDetailedText.call_args[0][0] if box.return_value.setDetailedText.call_args else ""
REST = fenster._update_rest_dlg
if REST is not None:            # Liste der offenen Mods statt Meldung
    ergebnis["text"] = REST.summary_text()
    ergebnis["details"] = REST.as_text()
    ergebnis["rest_sichtbar"] = REST.isVisible()
for n in ("Alpha", "Beta"):
    ergebnis[n] = (mods / n / "archive" / "pc" / "mod" / f"{n.lower()}.archive").read_text()
ergebnis["auftraege"] = len(fenster._update_requests)
"""


def test_echt_eingemischt_nein_ueberspringt_nur_diese(hauptfenster_prozess):
    """Rueckfrage bei eingemischter Mod mit Nein: Alpha bleibt, Beta wird ersetzt."""
    ergebnis = hauptfenster_prozess(_ECHT + """
from anvil.core.mod_metadata import write_meta_ini
from PySide6.QtWidgets import QMessageBox
write_meta_ini(mods / "Alpha", {"merged": "true"})
fenster._reload_mod_list()
EXTRA = {}
gefragt = []
def frage(*a, **k):
    gefragt.append(a[1] if len(a) > 1 else "")
    return QMessageBox.StandardButton.No
schnell = []
class _Schnell:
    def __init__(self, *a, **k):
        schnell.append(1)
    def exec(self):
        return QDialog.DialogCode.Rejected
mock.patch("anvil._mainwindow.updates.QMessageBox.question", frage).start()
mock.patch("anvil._mainwindow.install.QuickInstallDialog", _Schnell).start()
""" + _STAPEL_LAUF + """
ergebnis["gefragt"] = len(gefragt)
ergebnis["schnell"] = len(schnell)
ergebnis["neue_mods"] = sorted(p.name for p in mods.iterdir())
ergebnis["merker"] = fenster._update_skip_archive
""")
    assert ergebnis["fertig"]
    assert ergebnis["gefragt"] == 1
    # Nein heisst im Stapel: auslassen -- nicht als zusaetzliche Mod anlegen
    assert ergebnis["schnell"] == 0
    assert ergebnis["neue_mods"] == ["Alpha", "Beta", "Gamma", "Kleidung_separator"]
    assert ergebnis["merker"] is False     # sonst fiele das naechste Neu-Installieren aus
    assert ergebnis["Alpha"] == "alt" and ergebnis["Beta"] == "neu"
    assert ergebnis["text"].startswith("1 ")
    # Eigene Entscheidung: uebersprungen, kein Fehler
    assert (tr("updates.rest_section_failed") + ":") not in ergebnis["details"]
    assert "Alpha" in ergebnis["details"].split((tr("updates.rest_section_skipped") + ":"))[1]
    assert ergebnis["auftraege"] == 0


_FOMOD = (
    '<config><moduleName>Beta</moduleName><installSteps order="Explicit">'
    '<installStep name="S"><optionalFileGroups order="Explicit">'
    '<group name="G" type="SelectExactlyOne"><plugins order="Explicit">'
    '<plugin name="P"><description>d</description><files>'
    '<folder source="opt" destination=""/></files>'
    '<typeDescriptor><type name="Optional"/></typeDescriptor></plugin>'
    '</plugins></group></optionalFileGroups></installStep></installSteps></config>')


def test_echt_fomod_abgebrochen_naechste_laeuft(hauptfenster_prozess):
    """FOMOD-Dialog erscheint auch im Stapel (vorbelegt); Abbruch laesst die Mod stehen."""
    ergebnis = hauptfenster_prozess(_ECHT + f"""
EXTRA = {{"Alpha": {{"fomod/ModuleConfig.xml": {_FOMOD!r},
                     "opt/archive/pc/mod/option.archive": "o"}}}}
gezeigt = []
class _Fomod:
    def __init__(self, config, temp_dir, parent=None, previous_choices=None):
        gezeigt.append(bool(config.install_steps))
    def exec(self):
        return QDialog.DialogCode.Rejected
mock.patch("anvil._mainwindow.install.FomodDialog", _Fomod).start()
""" + _STAPEL_LAUF + """
ergebnis["gezeigt"] = gezeigt
""")
    assert ergebnis["fertig"]
    assert ergebnis["gezeigt"] == [True]
    assert ergebnis["Alpha"] == "alt" and ergebnis["Beta"] == "neu"
    assert ergebnis["text"].startswith("1 ")
    assert "Alpha" in ergebnis["details"].split((tr("updates.rest_section_skipped") + ":"))[1]
    assert ergebnis["auftraege"] == 0


def test_echt_einzeln_eingemischt_nein_bleibt_wie_bisher(hauptfenster_prozess):
    """Ausserhalb des Stapels heisst Nein wie bisher: als neue Mod anbieten."""
    ergebnis = hauptfenster_prozess(_ECHT + """
from anvil.core.mod_metadata import write_meta_ini
from anvil._mainwindow.helpers import _active_instance_paths
from PySide6.QtWidgets import QMessageBox
write_meta_ini(mods / "Alpha", {"merged": "true"})
fenster._reload_mod_list()
dl = _active_instance_paths(fenster).downloads
dl.mkdir(exist_ok=True)
archiv = dl / "Alpha-501-2-0.zip"
with zipfile.ZipFile(archiv, "w") as z:
    z.writestr("archive/pc/mod/alpha.archive", "neu")
Path(str(archiv) + ".meta").write_text("[General]\\nmodID=501\\nfileID=12\\n")
fenster._update_requests[(501, 12)] = "Alpha"
schnell = []
class _Schnell:
    def __init__(self, *a, **k):
        schnell.append(1)
    def exec(self):
        return QDialog.DialogCode.Rejected
mock.patch("anvil._mainwindow.updates.QMessageBox.question",
           lambda *a, **k: QMessageBox.StandardButton.No).start()
mock.patch("anvil._mainwindow.install.QuickInstallDialog", _Schnell).start()
fenster._install_archives([archiv])
ergebnis["schnell"] = len(schnell)
ergebnis["auftrag"] = (501, 12) in fenster._update_requests
""")
    assert ergebnis["schnell"] == 1        # Name-Dialog wie bisher
    assert ergebnis["auftrag"]             # Auftrag bleibt fuer spaeter


def test_echt_update_fragt_nicht_nach_framework(hauptfenster_prozess):
    """Ein angefordertes Update einer normalen Mod geht nicht durch die Framework-Vermutung."""
    ergebnis = hauptfenster_prozess(_ECHT + """
from anvil._mainwindow.helpers import _active_instance_paths
import anvil.widgets.framework_detect_dialog as fdd
dl = _active_instance_paths(fenster).downloads
dl.mkdir(exist_ok=True)
gefragt = []
class _Frage:
    def __init__(self, *a, **k):
        gefragt.append(1)
    def exec(self):
        return QDialog.DialogCode.Rejected
mock.patch.object(fdd, "FrameworkDetectDialog", _Frage).start()
mock.patch("anvil._mainwindow.install.QuickInstallDialog", _Frage).start()
erkennung = {"score": 60, "reasons": ["dll"], "detected_files": ["red4ext/plugins/x/x.dll"]}
mock.patch.object(type(plugin), "detect_possible_framework", lambda self, f: erkennung).start()
def archiv(name, mid, fid):
    a = dl / f"{name}-{mid}-2-0.zip"
    with zipfile.ZipFile(a, "w") as z:
        z.writestr(f"archive/pc/mod/{name.lower()}.archive", "neu")
    Path(str(a) + ".meta").write_text(f"[General]\\nmodID={mid}\\nfileID={fid}\\n")
    return a
fenster._update_requests[(501, 12)] = "Alpha"
fenster._install_archives([archiv("Alpha", 501, 12)])
ergebnis["update"] = len(gefragt)
ergebnis["alpha"] = (mods / "Alpha" / "archive" / "pc" / "mod" / "alpha.archive").read_text()
fenster._install_archives([archiv("Neu", 777, 1)])   # ohne Auftrag: wie bisher
ergebnis["neu"] = len(gefragt)
""")
    assert ergebnis["update"] == 0 and ergebnis["alpha"] == "neu"
    assert ergebnis["neu"] >= 1        # Framework-Frage (danach der Name-Dialog)


def test_echt_langsamer_download_und_fehler(hauptfenster_prozess):
    """Download startet: keine „keine Antwort“-Meldung; Download-Fehler: der Stapel endet trotzdem."""
    ergebnis = hauptfenster_prozess(_ECHT + """
import anvil._mainwindow.updates_batch as ub
ub._LINK_WARTEZEIT_MS = 200
VERHALTEN = {"Alpha": "langsam", "Beta": "fehler"}
""" + _STAPEL_LAUF)
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["Alpha"] == "neu" and ergebnis["Beta"] == "alt", ergebnis
    assert ergebnis["text"].startswith("1 ")
    fehler = ergebnis["details"].split((tr("updates.rest_section_failed") + ":"))[1]
    assert "Beta: kaputt" in fehler and "Alpha" not in fehler
    assert ergebnis["lade"] == [tr("updates.batch_loading", done=1, total=2, name="Alpha",
                                   percent=50)]
    assert ergebnis["fortschritt_offen"] == [False]       # Fortschritt ist zu
    assert ergebnis["auftraege"] == 0


def test_echt_knopf_anhalten(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_ECHT + """
VERHALTEN = {"Beta": "anhalten"}
""" + _STAPEL_LAUF)
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["Alpha"] == "neu" and ergebnis["Beta"] == "alt"
    assert ergebnis["text"].startswith(tr("updates.batch_stopped"))
    assert ergebnis["auftraege"] == 0


@pytest.mark.parametrize("design", ["", "Anvil Cyberpunk"])   # beide Aufbauten
def test_echt_symbol_menue_und_rechtsklick(hauptfenster_prozess, design):
    """Die Wege ins Hauptfenster: Symbol-Klick, Menuesperre, Rechtsklick."""
    ergebnis = hauptfenster_prozess(design=design, code=_ECHT + """
from PySide6.QtCore import QPoint
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu
geholt = []
gefragt = []
fenster._update_ask = lambda entry, slug: gefragt.append(entry.name) or True
fenster._handle_nxm_link = lambda link: geholt.append(link.mod_id)
fenster._mod_list_view._tree.update_clicked.emit("Alpha")
ergebnis["symbol"], ergebnis["gefragt"] = geholt, gefragt
fenster._update_requests.clear()
getattr(fenster, "_pending_nxm_links", {}).clear()

acts = fenster._get_all_updates_actions
def menue_oeffnen():
    for a in acts:
        for m in a.associatedObjects():
            if isinstance(m, QMenu):
                m.aboutToShow.emit()
    return [a.isEnabled() for a in acts]
fenster._nexus_api.has_api_key = lambda: True
fenster._game_running = True
ergebnis["menue_spiel"] = menue_oeffnen()
class _Leer(QMenu):
    def exec(self, *a, **k):
        gesperrt.extend(x.isEnabled() for x in self.findChildren(QAction)
                        if x.text() == tr("menu.get_all_mod_updates"))
        return None
gesperrt = []
with mock.patch("anvil._mainwindow.mod_context_menu.QMenu", _Leer):
    fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["rechtsklick_spiel"] = gesperrt
fenster._game_running = False
ergebnis["menue_frei"] = menue_oeffnen()
from anvil.dialogs.update_all_dialog import UpdateAllDialog
fenster_auf = []
def zeigen(dlg):
    fenster_auf.append(1)
    return QDialog.DialogCode.Rejected
with mock.patch.object(UpdateAllDialog, "exec", zeigen):
    for a in acts:
        a.trigger()
ergebnis["menue_ausgeloest"] = len(fenster_auf)

gerufen = []
fenster._updates_get_all = lambda *a: gerufen.append(1)
class _Menue(QMenu):
    def exec(self, *a, **k):          # statt zu warten: „Alle Updates holen“ waehlen
        return next(x for x in self.findChildren(QAction)
                    if x.text() == tr("menu.get_all_mod_updates"))
with mock.patch("anvil._mainwindow.mod_context_menu.QMenu", _Menue):
    fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["rechtsklick"] = len(gerufen)
""")
    assert ergebnis["gefragt"] == ["Alpha"]
    assert ergebnis["symbol"] == [501]
    assert ergebnis["menue_spiel"] and not any(ergebnis["menue_spiel"])
    assert ergebnis["menue_frei"] and all(ergebnis["menue_frei"])
    assert ergebnis["menue_ausgeloest"] == len(ergebnis["menue_frei"])   # Menue oeffnet das Fenster
    assert ergebnis["rechtsklick_spiel"] == [False]
    assert ergebnis["rechtsklick"] == 1


def test_echt_download_ohne_meta(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_ECHT + """
class _Nein:
    def __init__(self, *a, **k):
        pass
    def exec(self):
        return QDialog.DialogCode.Rejected
mock.patch("anvil._mainwindow.install.QuickInstallDialog", _Nein).start()
VERHALTEN = {"Beta": "ohne_meta"}
""" + _STAPEL_LAUF)
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["Alpha"] == "neu" and ergebnis["Beta"] == "alt"
    fehler = ergebnis["details"].split((tr("updates.rest_section_failed") + ":"))[1]
    assert "Beta: " + tr("updates.batch_reason_no_meta") in fehler


def test_echt_neu_installieren_trotz_altem_merker(hauptfenster_prozess):
    """Ein haengengebliebener Ueberspringen-Merker darf Neu-Installieren nicht schlucken."""
    ergebnis = hauptfenster_prozess(_ECHT + """
from anvil._mainwindow.helpers import _active_instance_paths
dl = _active_instance_paths(fenster).downloads
dl.mkdir(exist_ok=True)
archiv = dl / "Alpha-neu.zip"
with zipfile.ZipFile(archiv, "w") as z:
    z.writestr("archive/pc/mod/alpha.archive", "neu")
gezeigt = []
class _Name:
    def __init__(self, *a, **k):
        gezeigt.append(1)
    def exec(self):
        return QDialog.DialogCode.Rejected
mock.patch("anvil._mainwindow.install.QuickInstallDialog", _Name).start()
fenster._update_skip_archive = True
fenster._install_archives([archiv], reinstall_mod_path=mods / "Alpha")
ergebnis["gezeigt"] = len(gezeigt)
""")
    assert ergebnis["gezeigt"] == 1        # der Name-Dialog kam, nichts still verworfen


def test_einzelnes_update_fragt_erst_im_stapel_nicht(sofort):
    a = _mod("A")
    w, _ = _fenster([a])
    w._update_ask.return_value = False
    w._update_get_entry(a)
    w._handle_nxm_link.assert_not_called()
    assert w._update_requests == {}
    w._update_ask.return_value = True
    w._update_get_entry(a)
    w._handle_nxm_link.assert_called_once()
    w._update_requests.clear()
    w._update_ask.reset_mock()
    _stapel(w, ["A"])
    w._update_batch_next()
    assert w._handle_nxm_link.call_count == 2
    w._update_ask.assert_not_called()
