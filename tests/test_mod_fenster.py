"""Mod-Fenster: Reiter, Übersicht, Konflikte und sicheres Speichern."""

from types import SimpleNamespace

import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from anvil.dialogs import mod_detail_dialog as mdd
from anvil.dialogs._mod_detail_dialog import texts
from anvil.dialogs._mod_detail_dialog.conflicts_page import ConflictsPage, ModConflicts
from anvil.dialogs._mod_detail_dialog.files_page import FilesPage
from anvil.dialogs._mod_detail_dialog.overview import info_rows
from anvil.dialogs._mod_detail_dialog.scan import scan_mod


@pytest.fixture
def qt_widgets():
    app = QApplication.instance() or QApplication([])
    widgets = []
    yield SimpleNamespace(addWidget=widgets.append, app=app)
    for w in widgets:
        if isValid(w):
            w.deleteLater()


@pytest.fixture
def mod(tmp_path):
    ordner = tmp_path / "Meine Mod"
    (ordner / "sub").mkdir(parents=True)
    (ordner / "readme.txt").write_bytes(b"eins\r\nzwei\r\n")
    (ordner / "sub" / "info.md").write_text("tief", "utf-8")
    (ordner / "sub" / "a.ini").write_bytes("[x]\nname=Gr\u00fc\u00dfe\n".encode("cp1252"))
    QImage(8, 4, QImage.Format.Format_RGB32).save(str(ordner / "bild.png"))
    return ordner


@pytest.fixture
def fenster(qt_widgets, mod):
    def bauen(**kw):
        dlg = mdd.ModDetailDialog(None, mod_name=mod.name, mod_path=str(mod), **kw)
        qt_widgets.addWidget(dlg)
        return dlg
    return bauen


def test_reiter_mit_zahlen_und_spaet_gebaut(fenster):
    dlg = fenster()
    zahlen = {k: b.badge.text() for k, b in dlg.tabs.buttons.items()}
    assert zahlen == {"overview": "", "conflicts": "", "texts": "2", "inis": "1", "images": "1",
                      "categories": "", "files": "4"}
    assert list(dlg.pages) == ["overview"]
    for key in dlg.tabs.buttons:
        dlg.tabs.select(key)
    assert set(dlg.pages) == set(dlg.tabs.buttons)


def test_esps_nur_bei_spielen_mit_plugins(fenster):
    assert "esps" in fenster(game_plugin=SimpleNamespace(has_plugins_txt=lambda: True)).tabs.buttons
    assert "esps" not in fenster(game_plugin=SimpleNamespace(has_plugins_txt=lambda: False)).tabs.buttons


@pytest.mark.parametrize("roh", [
    b"a\r\nb\r\n", b"a\nb", "\ufeffa\r\nb".encode("utf-8"), "gr\u00fc\u00df\n".encode("cp1252"),
    b"\xff\xfe" + "a\r\nb".encode("utf-16-le"), "a\u00a0b\n".encode(), b"\x81\x8d\n", b"", b"a\rb\r",
])
def test_speichern_aendert_nur_den_text(qt_widgets, tmp_path, roh):
    datei = tmp_path / "x.ini"
    datei.write_bytes(roh)
    seite = texts.TextPage(str(tmp_path), ["x.ini"], "")
    qt_widgets.addWidget(seite)
    text, form = texts.load_text(str(datei))
    assert seite.text() == text
    seite.editor.document().setModified(True)
    assert seite.save()
    assert datei.read_bytes() == roh


def test_binaerdatei_wird_nicht_beschreibbar(qt_widgets, tmp_path):
    (tmp_path / "x.txt").write_bytes(b"a\0b")
    seite = texts.TextPage(str(tmp_path), ["x.txt"], "")
    qt_widgets.addWidget(seite)
    assert seite.editor.isReadOnly() and not seite.save()
    assert (tmp_path / "x.txt").read_bytes() == b"a\0b"


def test_nicht_darstellbares_zeichen_laesst_die_datei_heil(qt_widgets, mod, monkeypatch):
    monkeypatch.setattr(texts.QMessageBox, "warning", lambda *a: None)
    seite = texts.TextPage(str(mod), ["sub/a.ini"], "")
    qt_widgets.addWidget(seite)
    vorher = (mod / "sub" / "a.ini").read_bytes()
    seite.editor.insertPlainText("\u65e5")
    assert not seite.save() and seite.is_modified()
    assert (mod / "sub" / "a.ini").read_bytes() == vorher


@pytest.mark.parametrize("antwort, zu, inhalt", [
    ("cancel", False, b"eins\r\nzwei\r\n"), ("discard", True, b"eins\r\nzwei\r\n"),
    ("save", True, b"neu eins\r\nzwei\r\n")])
def test_ungespeichertes_fragt_auf_jedem_weg(fenster, mod, monkeypatch, antwort, zu, inhalt):
    monkeypatch.setattr(texts, "ask_unsaved", lambda *_a: antwort)
    for weg in ("accept", "reject", "weiter"):
        (mod / "readme.txt").write_bytes(b"eins\r\nzwei\r\n")
        dlg = fenster()
        ende = []
        dlg.finished.connect(ende.append)
        dlg.tabs.select("texts")
        dlg.pages["texts"].editor.insertPlainText("neu ")
        dlg.tabs.select("overview")
        dlg.done(dlg.RESULT_NEXT) if weg == "weiter" else getattr(dlg, weg)()
        assert bool(ende) is zu
        assert (mod / "readme.txt").read_bytes() == inhalt


def test_dateiwechsel_abgebrochen_bleibt_in_der_datei(fenster, qt_widgets, monkeypatch):
    fragen = []
    monkeypatch.setattr(texts, "ask_unsaved", lambda *_a: fragen.append(1) or "cancel")
    dlg = fenster()
    dlg.tabs.select("texts")
    seite = dlg.pages["texts"]
    seite.editor.insertPlainText("neu ")
    seite.list.setCurrentRow(1)
    qt_widgets.app.processEvents()
    assert seite.list.currentRow() == 0
    assert seite.path.text() == "readme.txt" and seite.text().startswith("neu ") and fragen == [1]


def test_konflikte_mit_der_eigenen_uebersetzung_sind_gewollt(qt_widgets):
    c = ModConflicts("M", wins=[{"file": "a", "mods": ["DE"]}], losses=[{"file": "b", "winner": "X"}],
                     wanted=frozenset({"DE"}), available=True)
    assert c.total == 2 and c.unwanted == 1
    seite = ConflictsPage(c, None)
    qt_widgets.addWidget(seite)
    assert seite.tree.topLevelItem(0).text(0).startswith("X")
    seite.cards["wins"].click()
    assert "✔" in seite.tree.topLevelItem(0).text(0) and seite.tree.topLevelItem(0).child(0).text(0) == "a"


def test_uebersicht_zeigt_nur_was_bekannt_ist(mod):
    werte = [v for _k, v in info_rows({"modid": "0", "version": "1.2", "nexusAuthor": "Ada",
                                       "nexusUpdated": "0"}, scan_mod(str(mod)))]
    assert werte[:2] == ["Ada", "1.2"] and len(werte) == 3


def test_dateibaum_suche_findet_und_raeumt_auf(qt_widgets, mod):
    seite = FilesPage(scan_mod(str(mod)))
    qt_widgets.addWidget(seite)

    def sichtbar():
        wurzel = seite.tree.invisibleRootItem()
        return [wurzel.child(i).text(0) for i in range(wurzel.childCount()) if not wurzel.child(i).isHidden()]
    assert sichtbar()[0] == "sub" and len(sichtbar()) == 3
    seite.search.setText("info")
    seite._filter()
    assert sichtbar() == ["sub"] and seite.tree.topLevelItem(0).child(0).isHidden()
    seite.search.setText("")
    seite._filter()
    assert len(sichtbar()) == 3 and not seite.tree.topLevelItem(0).child(0).isHidden()


def test_update_ergebnis_steht_im_fenster(fenster):
    dlg = fenster()
    dlg.update_running()
    assert not dlg.pages["overview"].check.isEnabled()
    dlg.update_done(None, ok=False)
    assert dlg.pages["overview"].check.isEnabled() and dlg.pages["overview"].update_state.text()


def test_verworfener_text_ist_weg_auch_wenn_das_fenster_bleibt(fenster, monkeypatch):
    antworten = iter(["discard", "cancel"])
    monkeypatch.setattr(texts, "ask_unsaved", lambda *_a: next(antworten))
    dlg = fenster()
    for key in ("texts", "inis"):
        dlg.tabs.select(key)
        dlg.pages[key].editor.insertPlainText("neu ")
    dlg.accept()
    assert dlg.pages["texts"].text() == "eins\nzwei\n" and dlg.pages["inis"].is_modified()


@pytest.mark.parametrize("ja, inhalt", [(False, b"fremd"), (True, b"neu eins\r\nzwei\r\n")])
def test_inzwischen_geaenderte_datei_fragt_vor_dem_ueberschreiben(qt_widgets, mod, monkeypatch, ja, inhalt):
    monkeypatch.setattr(texts, "ask_overwrite", lambda *_a: ja)
    seite = texts.TextPage(str(mod), ["readme.txt"], "")
    qt_widgets.addWidget(seite)
    seite.editor.insertPlainText("neu ")
    (mod / "readme.txt").write_bytes(b"fremd")
    assert seite.save() is ja
    assert (mod / "readme.txt").read_bytes() == inhalt


def test_unveraenderte_seite_laedt_neuen_stand(qt_widgets, mod):
    seite = texts.TextPage(str(mod), ["readme.txt"], "")
    qt_widgets.addWidget(seite)
    (mod / "readme.txt").write_bytes(b"fremd")
    seite.show()
    assert seite.text() == "fremd"


@pytest.mark.parametrize("version, ignoriert, geprueft, zeichen", [
    ("2.0", "", 1, "✔"), ("1.0", "", 1, "⬆"), ("1.0", "2.0", 1, ""), ("", "2.0", 1, ""), ("1.0", "", 0, "")])
def test_neueste_version_nur_wenn_verglichen(fenster, version, ignoriert, geprueft, zeichen):
    from anvil.core.mod_entry import ModEntry
    e = ModEntry(name="Meine Mod", version=version, nexus_id=5, newest_version="2.0",
                 ignored_version=ignoriert, last_update_check=geprueft)
    assert fenster(mod_entry=e).head.state.text()[:1] == zeichen


def test_laufende_pruefung_dann_die_eigene(qt_widgets):
    """Läuft schon eine Prüfung, wartet das Fenster auf die eigene danach."""
    from PySide6.QtCore import QObject, Signal
    from anvil._mainwindow.mod_window import _ModWindowMixin

    class Worker(QObject):
        done = Signal(object, object, object)

        def __init__(self, only):
            super().__init__()
            self.only = only

    class Dlg(QObject):
        stand = ()

        def update_running(self):
            self.stand = ("läuft",)

        def update_done(self, eintrag, ok=True):
            self.stand = ("fertig", eintrag, ok)

    f = _ModWindowMixin()
    f._current_mod_entries = [SimpleNamespace(name="M")]
    f._updates_check = lambda **_k: False
    erste, eigene, dlg = Worker(None), Worker({"M"}), Dlg()
    f._updates_worker = erste
    f._mod_window_check(dlg, "M")
    f._updates_worker = eigene
    erste.done.emit(erste, [1], None)
    qt_widgets.app.processEvents()
    assert dlg.stand == ("läuft",)
    eigene.done.emit(eigene, [1], None)
    assert dlg.stand == ("fertig", f._current_mod_entries[0], True)


def test_doppelklick_im_hauptfenster(hauptfenster_prozess):
    """Echter Weg: öffnen, weiterblättern, Übersetzung schalten, Liste neu laden, schließen."""
    e = hauptfenster_prozess("""
from pathlib import Path
from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QCheckBox
from anvil.core.mod_list_io import write_global_modlist, ensure_profile_modlists, write_active_mods, read_active_mods
from anvil.core.mod_metadata import write_meta_ini
from anvil.dialogs.mod_detail_dialog import ModDetailDialog
inst = Path.home() / "inst"
profiles = inst / ".profiles"
(profiles / "Default").mkdir(parents=True)
for n in ("DE - Eins", "Eins", "Zwei"):
    (inst / ".mods" / n).mkdir(parents=True)
    (inst / ".mods" / n / "x.lua").write_text(n)
write_meta_ini(inst / ".mods" / "Eins", {"version": "1.2"})
write_meta_ini(inst / ".mods" / "DE - Eins", {"translationOf": "Eins", "translationLang": "de", "translationSeen": "1.1"})
write_global_modlist(profiles, ["DE - Eins", "Eins", "Zwei"])
ensure_profile_modlists(profiles)
write_active_mods(profiles / "Default", {"Eins"})
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Default"
fenster._reload_mod_list()
fenster._mod_list_view.select_mod_by_folder_name("Eins")
titel = []
def offen():
    return [w for w in app.topLevelWidgets() if isinstance(w, ModDetailDialog) and w.isVisible()]
def erstes():
    dlg = offen()[0]
    titel.append(dlg.windowTitle())
    seite = dlg.pages["overview"]
    seite.findChildren(QCheckBox)[0].click()
    ergebnis["an"] = sorted(read_active_mods(profiles / "Default"))
    fenster._reload_mod_list()
    for key in dlg.tabs.buttons:
        dlg.tabs.select(key)
    QTimer.singleShot(100, zweites)
    dlg.done(dlg.RESULT_NEXT)
def zweites():
    dlg = offen()[0]
    titel.append(dlg.windowTitle())
    dlg.accept()
QTimer.singleShot(100, erstes)
fenster._on_mod_double_click()
app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
app.processEvents()
ergebnis["titel"] = titel
ergebnis["uebrig"] = len(fenster.findChildren(ModDetailDialog))
""")
    assert e == {"an": ["DE - Eins", "Eins"], "titel": ["Eins", "Zwei"], "uebrig": 0}


def test_suche_endet_immer_mit_einer_meldung(fenster):
    from anvil.core.mod_entry import ModEntry
    e = ModEntry(name="Meine Mod", version="1.0", nexus_id=5, newest_version="2.0",
                 ignored_version="2.0", last_update_check=1)
    dlg = fenster(mod_entry=e)
    dlg.update_running()
    dlg.update_done(e)
    assert dlg.pages["overview"].update_state.text() == "Geprüft"
