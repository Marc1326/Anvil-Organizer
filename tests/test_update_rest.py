"""Nach „Alle Updates holen“: Liste der offenen Mods mit Weg zur Nexus-Seite."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from PySide6.QtWidgets import QApplication

from anvil.core.translator import tr
from tests.test_update_batch import (  # noqa: F401  (Fixtures)
    _ECHT, _STAPEL_LAUF, _fenster, _laden_und_installieren, _mod, _stapel, app, sofort,
)


# ── Ablauf im Hauptfenster (ohne echtes Fenster) ─────────────────────

def _zeilen(box):
    """Die Zeilen, mit denen die Liste geoeffnet wurde."""
    args = box.rest.call_args[0]
    return args[1], [(i.folder, i.section, i.reason, i.direct) for i in args[2]]


def test_fehler_und_uebersprungen_kommen_in_die_liste(tmp_path, sofort):
    box, _ = sofort
    mods = [_mod("A"), _mod("BB"), _mod("CCC")]
    w, dm = _fenster(mods)
    st = _stapel(w, ["A", "BB", "CCC"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    _laden_und_installieren(w, tmp_path, gelingt=False)          # A: nicht ersetzt
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[1].nexus_id, file_id=2)
    _laden_und_installieren(w, tmp_path)                         # BB: klappt
    w._update_batch_stop_clicked()                               # CCC: angehalten
    assert w._update_batch is None and st.erledigt == ["BB"]
    text, zeilen = _zeilen(box)
    assert zeilen == [("A", "failed", tr("updates.batch_reason_not_replaced"), True),
                      ("CCC", "skipped", "", True)]
    assert text.startswith(tr("updates.batch_stopped"))
    box.assert_not_called()                                      # keine Meldung mehr
    box.rest.return_value.show.assert_called_once()
    box.rest.return_value.exec.assert_not_called()               # blockiert nicht
    # Die Glocke bekommt einen Klick, der die Liste wieder oeffnet
    kw = w._notification_center.add.call_args.kwargs
    assert w._notification_center.add.call_args[0][0] == "warning"
    assert tr("updates.rest_bell_hint") in w._notification_center.add.call_args[0][2]
    kw["action"]()
    assert box.rest.return_value.show.call_count == 2


def test_graue_mods_stehen_mit_drin_frameworks_und_abgewaehlte_nicht(tmp_path, sofort):
    box, _ = sofort
    mods = [_mod("A"), _mod("Grau", newest=0), _mod("Fw", newest=0), _mod("Aus")]
    w, dm = _fenster(mods)
    w._updates_is_framework = lambda e: e.name == "Fw"
    _stapel(w, ["A"])                                            # „Aus“ abgewaehlt
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    _laden_und_installieren(w, tmp_path)
    w._current_mod_entries[0] = _mod("A", file_id=2)             # jetzt aktuell
    w._update_batch_next()
    _, zeilen = _zeilen(box)
    assert zeilen == [("Grau", "page", "", False)]


def test_alles_geklappt_nur_die_meldung(tmp_path, sofort):
    box, _ = sofort
    mods = [_mod("A")]
    w, dm = _fenster(mods)
    _stapel(w, ["A"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    _laden_und_installieren(w, tmp_path)
    w._current_mod_entries[0] = _mod("A", file_id=2)
    w._update_batch_next()
    box.rest.assert_not_called()
    box.return_value.exec.assert_called_once()
    assert "action" not in w._notification_center.add.call_args.kwargs


def test_alte_meldung_in_der_glocke_oeffnet_keine_neue_liste(sofort):
    box, _ = sofort
    w, _ = _fenster([_mod("A"), _mod("BB")])
    _stapel(w, ["A"])
    w._update_batch_stop_clicked()
    alt = w._notification_center.add.call_args.kwargs["action"]
    _stapel(w, ["BB"])
    w._update_batch_stop_clicked()
    box.rest.return_value.show.reset_mock()
    alt()
    box.rest.return_value.show.assert_not_called()
    w.statusBar().showMessage.assert_called_with(tr("updates.rest_gone"), 8000)


def test_auf_nexus_oeffnet_die_dateiseite_und_merkt_die_mod(sofort):
    _, browser = sofort
    w, _ = _fenster([_mod("Kleid")])
    w._update_open_page = mock.Mock()
    w._update_rest_link("Kleid")
    w._update_open_page.assert_called_once_with(w._current_mod_entries[0])
    w._update_rest_link("Weg")
    w.statusBar().showMessage.assert_called_with(tr("updates.rest_missing"), 8000)


def test_dateiseite_merkt_die_mod(sofort):
    from anvil._mainwindow.updates import _UpdatesMixin
    _, browser = sofort
    w, _ = _fenster([_mod("Kleid")])
    _UpdatesMixin._update_open_page(w, w._current_mod_entries[0])
    nid = w._current_mod_entries[0].nexus_id
    assert "Kleid" in w._update_mod_requests[nid]
    browser.assert_called_once_with(
        f"https://www.nexusmods.com/cyberpunk2077/mods/{nid}?tab=files")


def test_nochmal_versuchen_nur_was_anvil_selbst_holen_kann(sofort):
    w, _ = _fenster([_mod("A"), _mod("Grau", newest=0)])
    w._nexus_api = mock.Mock()
    w._update_batch_start = mock.Mock()
    dlg = mock.Mock()
    w._update_rest_dlg = dlg
    w._update_rest_retry(["A", "Grau", "Weg"])
    w._update_batch_start.assert_called_once_with(["A"])
    dlg.deleteLater.assert_called_once()
    assert w._update_rest_dlg is None


@pytest.mark.parametrize("hindernis", ["stapel", "spiel"])
def test_nochmal_versuchen_wartet(sofort, hindernis):
    w, _ = _fenster([_mod("A")])
    w._nexus_api = mock.Mock()
    w._update_batch_start = mock.Mock()
    if hindernis == "stapel":
        w._update_batch = object()
    else:
        w._game_running = True
    w._update_rest_retry(["A"])
    w._update_batch_start.assert_not_called()
    w.statusBar().showMessage.assert_called_once()


def test_instanzwechsel_schliesst_die_liste(sofort):
    w, _ = _fenster([])
    dlg = mock.Mock()
    w._update_rest_dlg = dlg
    w._update_batch_abort()
    dlg.deleteLater.assert_called_once()
    assert w._update_rest_dlg is None


def test_nach_dem_ersetzen_bekommt_die_zeile_den_haken(tmp_path):
    from anvil._mainwindow.updates import _UpdatesMixin
    w = SimpleNamespace(_update_backup=None, _update_pending=None, _update_found_ids=(0, 0),
                        _update_requests={}, _update_mod_requests={},
                        _clear_install_meta=mock.Mock(), _update_rest_mark=mock.Mock())
    w._update_request_done = _UpdatesMixin._update_request_done.__get__(w)
    (tmp_path / "Kleid").mkdir()
    _UpdatesMixin._update_after_success(w, tmp_path / "Kleid", tmp_path / "k.zip")
    w._update_rest_mark.assert_called_once_with("Kleid")


# ── Das Fenster selbst ───────────────────────────────────────────────

def _dlg(app):
    from anvil.dialogs.update_rest_dialog import RestItem, UpdateRestDialog
    items = [RestItem("a", "Alpha", "1.0", "2.0", "failed", "kein Platz", direct=True),
             RestItem("b", "Beta", "1.0", "1.1", "skipped", direct=True),
             RestItem("g", "Grau", "3", "4", "page")]
    return UpdateRestDialog(None, "1 aktualisiert, 1 nicht geklappt, 1 übersprungen.", items)


def test_fenster_abschnitte_und_knoepfe(app):
    d = _dlg(app)
    assert not d.isModal()
    liste = d._liste
    titel = [liste.topLevelItem(i).text(0) for i in range(liste.topLevelItemCount())]
    assert titel == [tr("updates.rest_section_failed"), tr("updates.rest_section_skipped"),
                     tr("updates.rest_section_page")]
    a = d._zeilen["a"]
    assert (a.text(0), a.text(1), a.text(2)) == ("Alpha", "1.0  →  2.0", "kein Platz")
    gesendet = []
    d.link_requested.connect(gesendet.append)
    for ordner in ("a", "b", "g"):
        liste.itemWidget(d._zeilen[ordner], 3).click()
    assert gesendet == ["a", "b", "g"]                # jede Zeile hat ihren Link
    assert d._nochmal.text() == tr("updates.rest_retry", count=2)
    d.deleteLater()


def test_haken_nimmt_den_knopf_weg_und_zaehlt_runter(app):
    d = _dlg(app)
    d.show()
    wieder = []
    d.retry_requested.connect(wieder.append)
    knopf = d._liste.itemWidget(d._zeilen["a"], 3)
    d.mark_done("a")
    assert knopf.isHidden()                           # sofort weg, nicht erst spaeter
    d.mark_done("a")                                  # zweimal schadet nicht
    d.mark_done("unbekannt")
    a = d._zeilen["a"]
    assert a.text(0) == "✓  Alpha" and a.text(2) == tr("updates.rest_done")
    assert d._liste.itemWidget(a, 3) is None
    assert d._nochmal.text() == tr("updates.rest_retry", count=1)
    d._nochmal.click()
    assert wieder == [["b"]]                          # Grau kann Anvil nicht selbst holen
    d.mark_done("b")
    assert d._nochmal.isHidden()
    assert d.done_folders() == {"a", "b"}
    d.close()
    d.deleteLater()


def test_fenster_als_text(app):
    d = _dlg(app)
    text = d.as_text()
    assert text.splitlines()[0] == d.summary_text()
    assert f"{tr('updates.rest_section_failed')}:\n  Alpha: kein Platz" in text
    assert f"{tr('updates.rest_section_page')}:\n  Grau" in text
    d.deleteLater()


def test_kein_eigenes_stylesheet():
    quelle = (Path(__file__).parent.parent / "anvil" / "dialogs"
              / "update_rest_dialog.py").read_text(encoding="utf-8")
    assert "setStyleSheet" not in quelle


# ── Glocke ───────────────────────────────────────────────────────────

def test_klick_auf_meldung_in_der_glocke(app):
    from PySide6.QtCore import QCoreApplication
    from anvil.core.notification_center import NotificationCenter
    from anvil.widgets.notification_panel import NotificationPanel
    center = NotificationCenter()
    aufgerufen = []
    center.add("info", "ohne")
    center.add("warning", "mit", "x", action=lambda: aufgerufen.append(1))
    panel = NotificationPanel(center)
    panel.show()
    panel._list.itemClicked.emit(panel._list.item(1))          # „ohne“: nichts
    QCoreApplication.processEvents()
    assert not aufgerufen and panel.isVisible()
    panel._list.itemClicked.emit(panel._list.item(0))          # „mit“
    QCoreApplication.processEvents()
    from shiboken6 import isValid
    assert aufgerufen == [1]
    assert not isValid(panel) or not panel.isVisible()      # Panel ist zu


# ── Im echten Hauptfenster ───────────────────────────────────────────

def test_echt_liste_nach_fehler_und_von_hand_ersetzen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_ECHT + """
VERHALTEN = {"Beta": "fehler"}
""" + _STAPEL_LAUF + """
from PySide6.QtWidgets import QMessageBox
zeile = REST._zeilen["Beta"]
with mock.patch("anvil._mainwindow.updates.host_open_url") as browser:
    REST._liste.itemWidget(zeile, 3).click()
ergebnis["url"] = browser.call_args[0][0] if browser.call_args else ""
ergebnis["nochmal_vorher"] = REST._nochmal.isVisible()
# Auf Nexus „Mod Manager Download“: die neue Datei kommt ohne Auftrag an
archiv = dl / "Beta-von-hand-502-22.zip"
with zipfile.ZipFile(archiv, "w") as z:
    z.writestr("archive/pc/mod/beta.archive", "von hand")
Path(str(archiv) + ".meta").write_text("[General]\\nmodID=502\\nfileID=22\\n")
with mock.patch("anvil._mainwindow.updates.QMessageBox.question",
                return_value=QMessageBox.StandardButton.Yes):
    fenster._install_archives([archiv])
app.processEvents()
ergebnis["beta_neu"] = (mods / "Beta" / "archive" / "pc" / "mod" / "beta.archive").read_text()
ergebnis["haken"] = sorted(REST.done_folders())
ergebnis["knopf_weg"] = REST._liste.itemWidget(zeile, 3) is None
ergebnis["nochmal_nachher"] = REST._nochmal.isVisible()
# Glocke: schliessen und wieder oeffnen
REST.close()
ergebnis["zu"] = not REST.isVisible()
meldung = fenster._notification_center.items()[0]
meldung.action()
ergebnis["wieder_offen"] = REST.isVisible()
""")
    assert ergebnis["fertig"], ergebnis
    assert ergebnis["rest_sichtbar"]
    assert ergebnis["fortschritt_offen"] == [False]
    assert ergebnis["url"] == "https://www.nexusmods.com/cyberpunk2077/mods/502?tab=files"
    assert ergebnis["nochmal_vorher"]
    assert ergebnis["beta_neu"] == "von hand"
    assert ergebnis["haken"] == ["Beta"] and ergebnis["knopf_weg"]
    assert not ergebnis["nochmal_nachher"]
    assert ergebnis["zu"] and ergebnis["wieder_offen"]


def test_enter_schliesst_und_oeffnet_kein_nexus(app):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    d = _dlg(app)
    d.show()
    QApplication.processEvents()
    gesendet = []
    d.link_requested.connect(gesendet.append)
    QTest.keyClick(d, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert gesendet == [] and not d.isVisible()
    d.deleteLater()


def test_nochmal_versuchen_ohne_api_schluessel(sofort):
    w, _ = _fenster([_mod("A")])
    w._nexus_api = mock.Mock()
    w._nexus_api.has_api_key.return_value = False
    w._update_batch_start = mock.Mock()
    with mock.patch("anvil._mainwindow.updates_batch.QMessageBox") as box:
        w._update_rest_retry(["A"])
    box.warning.assert_called_once()
    w._update_batch_start.assert_not_called()


def test_namen_des_erledigten_im_log_wenn_die_liste_kommt(tmp_path, sofort):
    mods = [_mod("A"), _mod("Grau", newest=0)]
    w, dm = _fenster(mods)
    _stapel(w, ["A"])
    dm.get_task.return_value = SimpleNamespace(mod_id=mods[0].nexus_id, file_id=2)
    w._update_batch_next()
    _laden_und_installieren(w, tmp_path)
    w._current_mod_entries[0] = _mod("A", file_id=2)
    w._update_batch_next()
    logs = [c[0][1] for c in w._log_panel.add_log.call_args_list]
    assert tr("updates.rest_updated_log", names="A") in logs
