"""Einstellungen: Leiste links, Seiten, Suche."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from anvil.core.translator import tr
from anvil.widgets._settings_dialog.pages import SettingRow
from anvil.widgets.settings_dialog import SettingsDialog
from tests.test_dunkle_farbpaare_und_fette_knoepfe import _InstanceManager


@pytest.fixture
def make(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    pfad = tmp_path / "settings.ini"
    monkeypatch.setattr(SettingsDialog, "_settings", staticmethod(
        lambda: QSettings(str(pfad), QSettings.Format.IniFormat)))
    monkeypatch.setattr(SettingsDialog, "load_api_key", staticmethod(lambda: ""))
    monkeypatch.setattr("anvil.core.overlay_deployer.environment_problems", lambda _u, _g: [])
    offen = []

    def bauen() -> SettingsDialog:
        dlg = SettingsDialog(instance_manager=_InstanceManager(tmp_path / "inst"))
        dlg.show()
        app.processEvents()
        offen.append(dlg)
        return dlg

    yield bauen
    for dlg in offen:
        dlg.close()
        dlg.deleteLater()


def _offen(dlg):
    """Die offene Seite, None solange die Suchtreffer zu sehen sind."""
    seite = dlg._pages._stack.currentWidget()
    return None if seite is dlg._pages._hit_page else seite


def _markiert(dlg) -> list[str]:
    return [k for k, b in dlg._pages._nav_buttons.items() if b.isChecked()]


def test_startet_mit_erster_seite_und_leiste_wechselt(make):
    dlg = make()
    seiten = dlg._pages
    assert _markiert(dlg) == ["general"]
    for key, btn in seiten._nav_buttons.items():
        btn.click()
        assert _offen(dlg) is seiten.page(key)
        assert _markiert(dlg) == [key]
        btn.click()  # zweiter Klick lässt die Seite offen und markiert
        assert _markiert(dlg) == [key]


def test_oeffnet_wieder_die_letzte_seite(make):
    dlg = make()
    dlg._pages._nav_buttons["nexus"].click()
    dlg.reject()
    assert _markiert(make()) == ["nexus"]


def test_unbekannte_letzte_seite_oeffnet_die_erste(make):
    make()._settings().setValue("SettingsDialog/last_page", "cyberpunk")
    assert _markiert(make()) == ["general"]


def test_suche_findet_zeile_und_springt_hin(make):
    dlg = make()
    name = tr("settings.remember_filters")
    dlg._search.setText(name)
    treffer = dlg._pages.find_settings(name)
    assert [(s.key, n) for s, _z, n in treffer] == [("modlist", name)]
    knopf = next(b for b in dlg._pages._hit_page.findChildren(QPushButton)
                 if b.text().startswith(name))
    knopf.click()
    QApplication.processEvents()
    assert _offen(dlg) is dlg._pages.page("modlist")
    assert treffer[0][1].property("found")
    assert _markiert(dlg) == ["modlist"] and not dlg._search.text()


def test_suche_leeren_zeigt_die_seite_von_vorher(make):
    dlg = make()
    dlg._pages.open_page("paths")
    dlg._search.setText("filter")
    assert _offen(dlg) is None and not _markiert(dlg)
    dlg._search.clear()
    assert _offen(dlg) is dlg._pages.page("paths")
    assert _markiert(dlg) == ["paths"]


def test_enter_in_der_suche_speichert_nicht(make):
    dlg = make()
    dlg._search.setFocus()
    dlg._search.setText(tr("settings.slide_bars"))
    QTest.keyClick(dlg._search, Qt.Key.Key_Return)
    assert dlg.isVisible()
    assert _offen(dlg) is dlg._pages.page("modlist")


def test_suche_zeigt_nichts_verstecktes_und_meldet_keine_treffer(make):
    dlg = make()
    assert dlg._cb_game_patch.parentWidget().isHidden()
    assert not dlg._pages.find_settings(tr("gamepatch.setting"))
    dlg._search.setText("gibtesnicht")
    assert _offen(dlg) is None
    assert not dlg._pages._hit_page.findChildren(QPushButton)


def test_speichern_schreibt_alle_schalter(make):
    dlg = make()
    schalter = {"ModList/remember_filters": dlg._cb_remember_filters,
                "ModList/symbol_flags": dlg._cb_sym_flags,
                "ModList/collapsible_asc": dlg._cb_collapsible_asc,
                "ScriptMerger/check_xml": dlg._cb_sm_check_xml,
                "Nexus/hide_api_counter": dlg._cb_nexus_hide_api,
                "LoadOrder/auto_sort_on_deploy": dlg._load_order_auto_sort}
    soll = {}
    for key, cb in schalter.items():
        cb.setChecked(not cb.isChecked())
        soll[key] = cb.isChecked()
    dlg.accept()
    werte = dlg._settings()
    assert {key: werte.value(key, type=bool) for key in soll} == soll


def test_jeder_schalter_steht_auf_einer_seite(make):
    dlg = make()
    for zeile in dlg.findChildren(SettingRow):
        assert dlg._pages.isAncestorOf(zeile)
        assert zeile.title


def test_wartende_vorschau_kommt_nach_dem_schliessen_nicht_mehr(make):
    """Design anklicken und sofort abbrechen: das Design darf nicht doch noch wechseln."""
    app = QApplication.instance()
    dlg = make()
    vorher = app.styleSheet()
    next(b for b in dlg._design_buttons.values() if not b.isChecked()).click()
    dlg.reject()
    QTest.qWait(150)
    assert app.styleSheet() == vorher
