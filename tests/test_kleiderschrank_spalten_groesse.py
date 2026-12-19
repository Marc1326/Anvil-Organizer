"""Kleiderschrank: Spalten ziehbar (auch „Name“) und feste Größe beim Aufklappen."""

from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHeaderView


def _app(tmp_path):
    app = QApplication.instance() or QApplication([])
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    for key in ("wardrobe/collapsed", "wardrobe/column_widths"):
        QSettings().remove(key)
    return app


def test_name_spalte_ist_ziehbar_und_breiten_bleiben(tmp_path):
    _app(tmp_path)
    from anvil.widgets._mod_list.wardrobe import COL_BODIES, COL_NAME, COL_VERSION, WardrobePane
    pane = WardrobePane()
    pane.resize(1200, 600)
    pane.show()
    pane.bar.expand()
    QApplication.processEvents()
    kopf = pane.tree.header()
    assert kopf.sectionResizeMode(COL_NAME) == QHeaderView.ResizeMode.Interactive
    # Name füllt am Anfang die Breite wie bisher, die letzte Spalte nimmt den Rest
    assert kopf.sectionSize(COL_NAME) > 500
    # Grenze Name|Version nach links ziehen: Name wird schmaler, Version bleibt gleich
    version = kopf.sectionSize(COL_VERSION)
    kopf.resizeSection(COL_NAME, 300)
    assert kopf.sectionSize(COL_NAME) == 300
    assert kopf.sectionSize(COL_VERSION) == version
    assert kopf.sectionPosition(COL_VERSION) == kopf.sectionSize(0) + 300
    kopf.resizeSection(COL_BODIES, 250)
    QTest.qWait(400)                       # gemerkt wird nach dem Ziehen
    pane.deleteLater()
    # Nach einem Neustart sind die Breiten wieder da
    neu = WardrobePane()
    neu.resize(1200, 600)
    neu.show()
    neu.bar.expand()
    QApplication.processEvents()
    assert neu.tree.header().sectionSize(COL_NAME) == 300
    assert neu.tree.header().sectionSize(COL_BODIES) == 250
    neu.deleteLater()


def test_aufklappen_immer_in_fester_groesse(tmp_path):
    _app(tmp_path)
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    v.resize(1400, 1000)
    v.show()
    wr = v._wr_container
    wr.setVisible(True)
    QApplication.processEvents()
    QApplication.processEvents()

    def anteil():
        groessen = v._splitter.sizes()
        return groessen[v._splitter.indexOf(wr)] / sum(groessen)

    assert wr.bar.collapsed
    wr.bar.expand()
    QApplication.processEvents()
    assert 0.65 <= anteil() <= 0.75
    # Klein gezogen, zu- und wieder aufgeklappt: wieder die feste Größe
    v._open_heights[wr] = 200
    wr.bar.set_collapsed(True)
    v._close_section(wr)
    QApplication.processEvents()
    wr.bar.expand()
    QApplication.processEvents()
    assert 0.65 <= anteil() <= 0.75
    v.deleteLater()


def _pane(breite):
    from anvil.widgets._mod_list.wardrobe import WardrobePane
    pane = WardrobePane()
    pane.resize(breite, 600)
    pane.show()
    pane.bar.expand()
    QApplication.processEvents()
    return pane


def _rechter_rand(pane):
    from anvil.widgets._mod_list.wardrobe import COL_BODIES
    kopf = pane.tree.header()
    return kopf.sectionPosition(COL_BODIES) + kopf.sectionSize(COL_BODIES)


def test_name_schrumpft_mit_dem_fenster(tmp_path):
    _app(tmp_path)
    from anvil.widgets._mod_list.wardrobe import COL_NAME
    pane = _pane(1600)
    breit = pane.tree.header().sectionSize(COL_NAME)
    pane.resize(900, 600)
    QApplication.processEvents()
    assert pane.tree.header().sectionSize(COL_NAME) < breit
    assert _rechter_rand(pane) < pane.tree.viewport().width()
    # Wieder breiter: Name wächst mit, solange nie von Hand gezogen
    pane.resize(1600, 600)
    QApplication.processEvents()
    assert pane.tree.header().sectionSize(COL_NAME) == breit
    pane.deleteLater()


def test_erstes_zeigen_bei_schmalem_fenster_haengt_nicht_fest(tmp_path):
    _app(tmp_path)
    from anvil.widgets._mod_list.wardrobe import COL_NAME
    pane = _pane(400)
    pane.resize(1600, 600)
    QApplication.processEvents()
    assert pane.tree.header().sectionSize(COL_NAME) > 500
    pane.deleteLater()


def test_zu_breit_gezogen_wird_gekuerzt_und_so_gemerkt(tmp_path):
    _app(tmp_path)
    from anvil.widgets._mod_list.wardrobe import COL_NAME
    pane = _pane(900)
    pane.tree.header().resizeSection(COL_NAME, 1500)
    QTest.qWait(400)
    assert _rechter_rand(pane) < pane.tree.viewport().width()
    gemerkt = [int(w) for w in QSettings().value("wardrobe/column_widths", [], type=list)]
    assert gemerkt[0] < 900
    pane.deleteLater()
    # Auch eine zu breite gemerkte Breite (alter Stand) bleibt im Bild
    QSettings().setValue("wardrobe/column_widths", [1500, 110, 220])
    neu = _pane(900)
    assert _rechter_rand(neu) < neu.tree.viewport().width()
    # Wird das Fenster breiter, kommt die gezogene Breite zurück -- höchstens bis dahin
    neu.resize(2400, 600)
    QApplication.processEvents()
    assert neu.tree.header().sectionSize(COL_NAME) == 1500
    neu.deleteLater()


def test_offener_nachbar_behaelt_seine_hoehe(tmp_path):
    _app(tmp_path)
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    v.resize(1400, 1000)
    v.show()
    wr, fw = v._wr_container, v._fw_container
    fw.setVisible(True)
    wr.setVisible(True)
    QApplication.processEvents()
    QApplication.processEvents()
    if v._fw_label.collapsed:
        v._fw_label.expand()
        QApplication.processEvents()
    groessen = v._splitter.sizes()
    i_fw = v._splitter.indexOf(fw)
    groessen[0] -= 300 - groessen[i_fw]
    groessen[i_fw] = 300
    v._splitter.setSizes(groessen)
    QApplication.processEvents()
    wr.bar.expand()
    QApplication.processEvents()
    assert v._splitter.sizes()[i_fw] == 300
    v.deleteLater()


def test_version_zu_breit_gezogen_bleibt_im_bild(tmp_path):
    _app(tmp_path)
    from anvil.widgets._mod_list.wardrobe import COL_VERSION
    pane = _pane(900)
    pane.tree.header().resizeSection(COL_VERSION, 2000)
    QTest.qWait(400)
    assert _rechter_rand(pane) < pane.tree.viewport().width()
    gemerkt = [int(w) for w in QSettings().value("wardrobe/column_widths", [], type=list)]
    assert gemerkt[1] < 900
    pane.deleteLater()
    QSettings().setValue("wardrobe/column_widths", [0, 110, 2000])   # alter, zu breiter Wert
    neu = _pane(900)
    assert _rechter_rand(neu) < neu.tree.viewport().width()
    neu.deleteLater()


def test_nur_version_gezogen_name_folgt_weiter_dem_fenster(tmp_path):
    _app(tmp_path)
    from anvil.widgets._mod_list.wardrobe import COL_NAME, COL_VERSION
    pane = _pane(900)
    pane.tree.header().resizeSection(COL_VERSION, 150)
    QTest.qWait(400)
    schmal = pane.tree.header().sectionSize(COL_NAME)
    pane.resize(1800, 600)
    QApplication.processEvents()
    assert pane.tree.header().sectionSize(COL_NAME) > schmal + 800
    assert pane.tree.header().sectionSize(COL_VERSION) == 150
    pane.deleteLater()


def test_kleines_fenster_frameworks_schrumpfen_nicht_bei_jedem_aufklappen(tmp_path):
    _app(tmp_path)
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    v.resize(1400, 560)
    v.show()
    wr, fw = v._wr_container, v._fw_container
    fw.setVisible(True)
    wr.setVisible(True)
    QApplication.processEvents()
    QApplication.processEvents()
    if v._fw_label.collapsed:
        v._fw_label.expand()
        QApplication.processEvents()
    i_fw = v._splitter.indexOf(fw)
    groessen = v._splitter.sizes()
    groessen[0] -= 250 - groessen[i_fw]
    groessen[i_fw] = 250
    v._splitter.setSizes(groessen)
    QApplication.processEvents()
    for _ in range(3):
        wr.bar.expand()
        QApplication.processEvents()
        wr.bar.set_collapsed(True)
        v._close_section(wr)
        QApplication.processEvents()
    assert v._splitter.sizes()[i_fw] == 250
    v.deleteLater()


def test_name_schmaler_als_150_macht_nichts_anderes_breiter(tmp_path):
    _app(tmp_path)
    from anvil.widgets._mod_list.wardrobe import COL_BODIES, COL_NAME, COL_VERSION
    pane = _pane(1600)
    kopf = pane.tree.header()
    vorher = (kopf.sectionSize(COL_VERSION), kopf.sectionSize(COL_BODIES))
    kopf.resizeSection(COL_NAME, 100)
    QTest.qWait(400)
    assert kopf.sectionSize(COL_NAME) == 100
    assert (kopf.sectionSize(COL_VERSION), kopf.sectionSize(COL_BODIES)) == vorher
    pane.deleteLater()


def test_schmales_fenster_kuerzt_nur_die_gezogene_spalte(tmp_path):
    _app(tmp_path)
    from anvil.widgets._mod_list.wardrobe import COL_BODIES, COL_NAME, COL_VERSION
    pane = _pane(1600)
    kopf = pane.tree.header()
    kopf.resizeSection(COL_NAME, 600)
    QTest.qWait(400)
    pane.resize(900, 600)
    QApplication.processEvents()
    kopf.resizeSection(COL_VERSION, 130)
    QTest.qWait(400)
    pane.resize(1800, 600)
    QApplication.processEvents()
    assert kopf.sectionSize(COL_NAME) == 600          # Wunsch bleibt
    assert kopf.sectionSize(COL_VERSION) == 130
    assert kopf.sectionSize(COL_BODIES) == 220
    pane.deleteLater()


def test_wenig_platz_schrank_geht_trotzdem_auf(tmp_path):
    _app(tmp_path)
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    v.resize(1400, 500)
    v.show()
    wr, fw = v._wr_container, v._fw_container
    fw.setVisible(True)
    wr.setVisible(True)
    QApplication.processEvents()
    QApplication.processEvents()
    if v._fw_label.collapsed:
        v._fw_label.expand()
        QApplication.processEvents()
    i_fw = v._splitter.indexOf(fw)
    groessen = v._splitter.sizes()
    groessen[0] -= 300 - groessen[i_fw]
    groessen[i_fw] = 300
    v._splitter.setSizes(groessen)
    QApplication.processEvents()
    wr.bar.expand()
    QApplication.processEvents()
    assert not wr.bar.collapsed
    assert v._splitter.sizes()[v._splitter.indexOf(wr)] > v._min_visible(wr)
    v.deleteLater()


def test_schmal_und_wieder_breit_ohne_ziehen_alte_breiten(tmp_path):
    _app(tmp_path)
    from anvil.widgets._mod_list.wardrobe import COL_BODIES, COL_VERSION
    pane = _pane(1600)
    pane.resize(560, 600)
    QApplication.processEvents()
    pane.resize(1600, 600)
    QApplication.processEvents()
    kopf = pane.tree.header()
    assert (kopf.sectionSize(COL_VERSION), kopf.sectionSize(COL_BODIES)) == (110, 220)
    pane.deleteLater()
