"""Leisten ACU-Presets/Kleiderschrank ziehen sich zugeklappt nach links zurück."""

import gc
import pathlib

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QEnterEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

from anvil.widgets.collapsible_bar import (
    SLIDE_KEY, CollapsibleSectionBar, _MAX_HEIGHT, slide_enabled)

_app = QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def eigenes_home(tmp_path, monkeypatch):
    """Einstellungen nie ins echte Home schreiben."""
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: tmp_path))
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path))
    yield tmp_path


def _conf():
    return QSettings(str(pathlib.Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf"),
                     QSettings.Format.IniFormat)


@pytest.fixture
def leiste():
    # Andere Tests lassen ein App-Stylesheet stehen -- hier ohne starten
    vorher = _app.styleSheet()
    # Reste anderer Tests jetzt aufräumen -- räumt der Garbage Collector sie
    # mitten im Neu-Stylen weg, stürzt Qt ab
    gc.collect()
    _app.setStyleSheet("")
    box = QWidget()
    lay = QVBoxLayout(box)
    ziel = QWidget()
    bar = CollapsibleSectionBar("Kleiderschrank", "testleiste", ziel,
                                container=box, default_collapsed=True, slide_left=True)
    knopf = QPushButton("Körper wählen")
    bar.add_tool(knopf)
    lay.addWidget(bar)
    lay.addWidget(ziel)
    box.resize(600, 200)
    box.show()
    bar._knopf = knopf
    yield bar
    box.close()
    _app.setStyleSheet(vorher)


def _fertig(bar):
    if bar._anim is not None and bar._anim.state() == bar._anim.State.Running:
        bar._anim.setCurrentTime(bar._anim.duration())


def _rein(bar):
    bar.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    _fertig(bar)


def _raus(bar):
    bar.leaveEvent(QEvent(QEvent.Type.Leave))
    _fertig(bar)


def _klick(bar):
    bar._press_y = 0
    bar._zieht = False
    ev = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(5, 5), QPointF(5, 5),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier)
    bar.mouseReleaseEvent(ev)


def test_zu_ist_schmal_nur_pfeil(leiste):
    assert leiste.maximumWidth() == leiste._stub_width() < 60
    assert leiste._label.text() == "▶"
    leiste.set_count(7)
    leiste.set_status("alles da")
    assert leiste._label.text() == "▶"


def test_hover_breit_und_zurueck(leiste):
    _rein(leiste)
    assert leiste.maximumWidth() == _MAX_HEIGHT
    assert "Kleiderschrank" in leiste._label.text()
    _raus(leiste)
    assert leiste.maximumWidth() == leiste._stub_width()


def test_schnell_rein_raus_eine_animation(leiste):
    for _ in range(20):
        leiste.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
        leiste.leaveEvent(QEvent(QEvent.Type.Leave))
    _fertig(leiste)
    assert leiste.maximumWidth() == leiste._stub_width()
    from PySide6.QtCore import QPropertyAnimation
    assert len(leiste.findChildren(QPropertyAnimation)) == 1


def test_klick_oeffnet_sofort_breit_und_knopf_nutzbar(leiste):
    _klick(leiste)
    assert not leiste.collapsed
    assert leiste.maximumWidth() == _MAX_HEIGHT  # ohne zu warten
    assert leiste._label.text().startswith("▼ Kleiderschrank")
    assert leiste._knopf.isVisible()
    _klick(leiste)
    _raus(leiste)
    assert leiste.collapsed
    assert leiste.maximumWidth() == leiste._stub_width()
    assert not leiste._knopf.isVisible()


def test_expand_ohne_hover_sofort_breit(leiste):
    leiste.expand()
    assert leiste.maximumWidth() == _MAX_HEIGHT


def test_einstellung_aus_ueber_dieselbe_datei(leiste):
    _conf().setValue(SLIDE_KEY, False)
    _conf().sync()
    assert slide_enabled() is False
    CollapsibleSectionBar.refresh_slide()
    assert leiste.maximumWidth() == _MAX_HEIGHT
    assert "Kleiderschrank" in leiste._label.text()
    _conf().setValue(SLIDE_KEY, True)
    _conf().sync()
    CollapsibleSectionBar.refresh_slide()
    assert leiste.maximumWidth() == leiste._stub_width()


def test_dialog_speichert_in_gelesene_datei():
    from anvil.widgets.settings_dialog import SettingsDialog
    s = SettingsDialog._settings()
    s.setValue(SLIDE_KEY, False)
    s.sync()
    assert slide_enabled() is False


def test_geloeschte_leiste_stoert_refresh_nicht():
    ziel = QWidget()
    bar = CollapsibleSectionBar("Weg", "testleiste3", ziel, default_collapsed=True, slide_left=True)
    import shiboken6
    shiboken6.delete(bar)
    CollapsibleSectionBar.refresh_slide()


def test_ohne_option_unveraendert():
    ziel = QWidget()
    bar = CollapsibleSectionBar("Frameworks", "testleiste2", ziel, default_collapsed=True)
    assert bar.maximumWidth() == _MAX_HEIGHT
    assert "Frameworks" in bar._label.text()


def test_breite_folgt_dem_theme(leiste):
    from anvil.styles.dark_theme import load_theme
    ohne = leiste._stub_width()
    leiste.window().setStyleSheet(load_theme("Anvil Cyberpunk"))
    _app.processEvents()
    assert leiste.maximumWidth() == leiste._stub_width()
    assert leiste._stub_width() > ohne


def test_ziehen_bleibt_breit_bis_loslassen(leiste):
    _rein(leiste)
    druck = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier)
    leiste.mousePressEvent(druck)
    zug = QMouseEvent(QEvent.Type.MouseMove, QPointF(5, -40), QPointF(5, -40),
                      Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                      Qt.KeyboardModifier.NoModifier)
    leiste.mouseMoveEvent(zug)
    _raus(leiste)
    assert leiste.maximumWidth() == _MAX_HEIGHT       # beim Ziehen nicht einfahren
    los = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(5, -40), QPointF(5, -40),
                      Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                      Qt.KeyboardModifier.NoModifier)
    leiste.mouseReleaseEvent(los)
    _fertig(leiste)
    assert leiste.collapsed
    assert leiste.maximumWidth() == leiste._stub_width()


# ── Weg a: zugeklappte Leisten schweben über der Mod-Liste ──────────


def _rund():
    for _ in range(4):
        _app.processEvents()


@pytest.fixture
def ansicht():
    vorher = _app.styleSheet()
    # Reste anderer Tests jetzt aufräumen -- räumt der Garbage Collector sie
    # mitten im Neu-Stylen weg, stürzt Qt ab
    gc.collect()
    _app.setStyleSheet("")
    from anvil.widgets.mod_list import ModListView
    from anvil.models._mod_list_model.rows import ModRow
    v = ModListView()
    v._source_model.set_mods([ModRow(True, f"Mod {i}", folder_name=f"m{i}", priority=i)
                              for i in range(40)])
    v.load_presets([{"folder": "p1", "name": "Preset A", "variant": "w", "enabled": True}])
    v.wardrobe.setVisible(True)
    v.resize(800, 500)
    v.show()
    _rund()
    yield v
    v.close()
    _app.setStyleSheet(vorher)


def _hoehe(v, container):
    return v._splitter.sizes()[v._splitter.indexOf(container)]


def test_dock_unten_links_ueber_der_liste(ansicht):
    v = ansicht
    d = v._slide_dock
    assert d.isVisible()
    assert v._ps_label.parentWidget() is d and v.wardrobe.bar.parentWidget() is d
    vp = v._tree.viewport()
    ecke = vp.mapTo(v, QPoint(0, 0))
    assert d.x() == ecke.x()
    assert d.geometry().bottom() < ecke.y() + vp.height()
    assert d.geometry().bottom() >= ecke.y() + vp.height() - 10


def test_bereiche_sind_null_hoch(ansicht):
    v = ansicht
    assert _hoehe(v, v._ps_container) == 0
    assert _hoehe(v, v.wardrobe) == 0


def test_klick_zurueck_in_den_bereich_und_wieder_ins_dock(ansicht):
    v = ansicht
    bar = v.wardrobe.bar
    _klick(bar)
    _rund()
    assert not bar.collapsed
    assert bar.parentWidget() is v.wardrobe
    assert _hoehe(v, v.wardrobe) > 100
    _klick(bar)
    _rund()
    assert bar.collapsed
    assert bar.parentWidget() is v._slide_dock
    assert _hoehe(v, v.wardrobe) == 0


def test_versteckter_bereich_hat_keinen_stummel(ansicht):
    v = ansicht
    v.load_presets([])
    _rund()
    assert v._ps_container.isHidden()
    assert v._ps_label.parentWidget() is v._ps_container
    assert v.wardrobe.bar.parentWidget() is v._slide_dock
    v.load_presets([{"folder": "p1", "name": "Preset A", "variant": "w", "enabled": True}])
    _rund()
    assert v._ps_label.parentWidget() is v._slide_dock


def test_einstellung_aus_wie_frueher(ansicht):
    v = ansicht
    _conf().setValue(SLIDE_KEY, False)
    _conf().sync()
    CollapsibleSectionBar.refresh_slide()
    _rund()
    assert v._ps_label.parentWidget() is v._ps_container
    assert v.wardrobe.bar.parentWidget() is v.wardrobe
    assert not v._slide_dock.isVisible()
    assert _hoehe(v, v._ps_container) > 0 and _hoehe(v, v.wardrobe) > 0
    assert v.wardrobe.bar.maximumWidth() == _MAX_HEIGHT


def test_klick_neben_den_stummel_erreicht_die_liste(ansicht):
    v = ansicht
    d = v._slide_dock
    neben = d.mapTo(v, QPoint(d.width() // 2, d.height() // 2))
    getroffen = v.childAt(neben)
    assert getroffen is not d and not d.isAncestorOf(getroffen)
    assert v._tree.isAncestorOf(getroffen)
    auf = d.mapTo(v, QPoint(5, 5))
    assert d.isAncestorOf(v.childAt(auf)) or v.childAt(auf) is d


def test_ziehen_am_stummel_tut_nichts(ansicht):
    v = ansicht
    vorher = v._splitter.sizes()
    v._drag_section(v.wardrobe, -150)
    v._end_section_drag()
    _rund()
    assert v.wardrobe.bar.collapsed
    assert v._splitter.sizes() == vorher


def test_letzte_mods_lassen_sich_ueber_die_stummel_rollen(ansicht):
    v = ansicht
    t, d = v._tree, v._slide_dock
    t.scrollToBottom()
    _rund()
    sb = t.verticalScrollBar()
    sb.setValue(sb.maximum())
    _rund()
    m = t.model()
    letzte = t.visualRect(m.index(m.rowCount() - 1, 0))
    dock_oben = d.mapTo(v, QPoint(0, 0)).y() - t.viewport().mapTo(v, QPoint(0, 0)).y()
    assert letzte.bottom() < dock_oben      # die letzte Mod steht über den Stummeln
    # Alles aufgeklappt (kein Dock): kein zusätzlicher Platz
    v._ps_label.expand()
    v.wardrobe.bar.expand()
    _rund()
    assert t._extra_bottom == 0


def _griff_sichtbar(v, container):
    """Sichtbar = hat Höhe im Splitter (ein flacher Griff ist 0 px hoch)."""
    griff = v._splitter.handle(v._splitter.indexOf(container))
    return griff.isVisible() and griff.height() > 0


def test_griffe_bleiben_versteckt(ansicht):
    v = ansicht
    for _ in range(3):
        # Größenänderungen lassen den Splitter neu rechnen
        v.resize(820, 520)
        _rund()
        v.resize(800, 500)
        _rund()
        assert not _griff_sichtbar(v, v._ps_container)
        assert not _griff_sichtbar(v, v.wardrobe)
    # Aufgeklappt: der Griff ist wieder da
    _klick(v.wardrobe.bar)
    _rund()
    assert _griff_sichtbar(v, v.wardrobe)


def test_rollwert_bleibt_nach_neu_layout(ansicht):
    v = ansicht
    sb = v._tree.verticalScrollBar()
    sb.setValue(sb.maximum())
    _rund()
    ganz_unten = sb.value()
    assert ganz_unten == sb.maximum() > 0
    v.resize(810, 500)
    _rund()
    v._tree.setColumnWidth(1, v._tree.columnWidth(1) + 20)
    _rund()
    assert sb.value() == sb.maximum()
    from anvil.models._mod_list_model.rows import ModRow
    v._source_model.set_mods([ModRow(True, f"Mod {i}", folder_name=f"m{i}", priority=i)
                              for i in range(40)])
    _rund()
    assert sb.value() == sb.maximum()


def _mods(v, n):
    from anvil.models._mod_list_model.rows import ModRow
    v._source_model.set_mods([ModRow(True, f"Mod {i}", folder_name=f"m{i}", priority=i)
                              for i in range(n)])
    _rund()


def test_kurze_liste(ansicht):
    v = ansicht
    sb = v._tree.verticalScrollBar()
    _mods(v, 3)     # passt weit über die Stummel: kein Rollen nötig
    assert sb.maximum() == 0
    # So viele, dass die letzten Zeilen gerade unter den Stummeln stehen
    zeile = v._tree.visualRect(v._tree.model().index(0, 0)).height()
    passt = v._tree.viewport().height() // zeile
    _mods(v, passt)
    assert sb.maximum() > 0
    sb.setValue(sb.maximum())
    _rund()
    m = v._tree.model()
    letzte = v._tree.visualRect(m.index(m.rowCount() - 1, 0))
    dock_oben = (v._slide_dock.mapTo(v, QPoint(0, 0)).y()
                 - v._tree.viewport().mapTo(v, QPoint(0, 0)).y())
    assert letzte.bottom() < dock_oben


def test_leere_liste(ansicht):
    v = ansicht
    _mods(v, 0)
    assert v._tree.verticalScrollBar().maximum() == 0


def test_einstellung_aus_kein_zusatzplatz(ansicht):
    v = ansicht
    assert v._tree._extra_bottom > 0
    _conf().setValue(SLIDE_KEY, False)
    _conf().sync()
    CollapsibleSectionBar.refresh_slide()
    _rund()
    assert v._tree._extra_bottom == 0


def test_unpassende_knopf_nur_in_offener_leiste(ansicht):
    v = ansicht
    w = v.wardrobe
    w.set_unfitting(3)
    _rund()
    assert not w.unfitting.isVisibleTo(w.bar)
    assert w.bar._label.text() == "▶"
    w.bar.expand()
    _rund()
    assert w.unfitting.isVisibleTo(w.bar)
    w.set_unfitting(0)
    assert not w.unfitting.isVisibleTo(w.bar)
    w.bar.set_collapsed(True)
    w.bar.expand()
    _rund()
    assert not w.unfitting.isVisibleTo(w.bar)   # Zähler 0: bleibt weg


def test_beim_ziehen_laesst_das_dock_die_maus_durch(ansicht):
    v = ansicht
    d = v._slide_dock
    auf = d.mapTo(v, QPoint(5, 5))
    v._tree.drag_active.emit(True)
    getroffen = v.childAt(auf)
    assert getroffen is not d and not d.isAncestorOf(getroffen)
    v._tree.drag_active.emit(False)
    getroffen = v.childAt(auf)
    assert getroffen is d or d.isAncestorOf(getroffen)


def test_haengender_druck_blockiert_nicht_ewig(ansicht, monkeypatch):
    v = ansicht
    bar = v.wardrobe.bar
    import anvil.widgets._mod_list.slide_dock as sd
    monkeypatch.setattr(sd, "_MAX_WARTEN", 2)
    bar._press_y = 10        # Loslassen kommt nie an
    bar.expand()             # will zurück in den Bereich
    import time
    ende = time.time() + 2
    while bar.parentWidget() is not v.wardrobe and time.time() < ende:
        _app.processEvents()
        time.sleep(0.02)
    assert bar.parentWidget() is v.wardrobe
    assert bar._press_y is None


def test_pfeiltaste_am_ende_behaelt_zusatzplatz(ansicht):
    from PySide6.QtTest import QTest
    v = ansicht
    t = v._tree
    m = t.model()
    t.setCurrentIndex(m.index(m.rowCount() - 2, 0))
    sb = t.verticalScrollBar()
    sb.setValue(sb.maximum())
    _rund()
    ganz = sb.maximum()
    QTest.keyClick(t, Qt.Key.Key_Down)
    _rund()
    assert sb.maximum() == ganz
    letzte = t.visualRect(m.index(m.rowCount() - 1, 0))
    assert letzte.bottom() + 1 <= t.viewport().height() - t._extra_bottom


def test_scrollto_letzte_mod_steht_ueber_den_stummeln(ansicht):
    v = ansicht
    t = v._tree
    m = t.model()
    t.scrollToTop()
    _rund()
    t.scrollTo(m.index(m.rowCount() - 1, 0))
    letzte = t.visualRect(m.index(m.rowCount() - 1, 0))
    assert letzte.bottom() + 1 <= t.viewport().height() - t._extra_bottom
    # mehrfach aufgerufen wächst der Bereich nicht weiter
    ganz = t.verticalScrollBar().maximum()
    for _ in range(3):
        t.scrollTo(m.index(m.rowCount() - 1, 0))
    assert t.verticalScrollBar().maximum() == ganz


def test_unpassende_knopf_ohne_stummel_auch_zugeklappt(ansicht):
    v = ansicht
    w = v.wardrobe
    w.set_unfitting(3)
    assert not w.unfitting.isVisible()          # Stummel: nur ▶
    _conf().setValue(SLIDE_KEY, False)
    _conf().sync()
    CollapsibleSectionBar.refresh_slide()
    _rund()
    assert w.bar.collapsed and w.unfitting.isVisible()   # wie früher
    _conf().setValue(SLIDE_KEY, True)
    _conf().sync()
    CollapsibleSectionBar.refresh_slide()
    _rund()
    assert not w.unfitting.isVisible()


def test_pfeil_hoch_ganz_unten_springt_nicht_zurueck(ansicht):
    from PySide6.QtTest import QTest
    v = ansicht
    t = v._tree
    m = t.model()
    sb = t.verticalScrollBar()
    t.setCurrentIndex(m.index(m.rowCount() - 3, 0))
    sb.setValue(sb.maximum())
    _rund()
    ganz = sb.value()
    QTest.keyClick(t, Qt.Key.Key_Up)
    _rund()
    assert sb.value() == ganz          # sichtbare Zeile: nichts verschiebt sich
    QTest.keyClick(t, Qt.Key.Key_Down)
    _rund()
    assert sb.value() == ganz


def _deckkraft(bar):
    fx = bar.graphicsEffect()
    return 1.0 if fx is None else round(fx.opacity(), 2)


def test_stummel_halb_durchsichtig_hover_voll(ansicht):
    from anvil.widgets.collapsible_bar import STUB_OPACITY
    v = ansicht
    bar = v.wardrobe.bar
    assert _deckkraft(bar) == STUB_OPACITY
    _rein(bar)
    if bar._fx_anim is not None:
        bar._fx_anim.setCurrentTime(bar._fx_anim.duration())
    assert _deckkraft(bar) == 1.0
    _raus(bar)
    if bar._fx_anim is not None:
        bar._fx_anim.setCurrentTime(bar._fx_anim.duration())
    assert _deckkraft(bar) == STUB_OPACITY
    # Offen: immer voll sichtbar
    bar.expand()
    _rund()
    assert _deckkraft(bar) == 1.0


def test_einstellung_aus_nie_durchsichtig(ansicht):
    v = ansicht
    _conf().setValue(SLIDE_KEY, False)
    _conf().sync()
    CollapsibleSectionBar.refresh_slide()
    _rund()
    assert _deckkraft(v.wardrobe.bar) == 1.0
    assert _deckkraft(v._ps_label) == 1.0


def test_stummel_ist_wirklich_durchsichtig_und_animiert(ansicht):
    from anvil.widgets.collapsible_bar import STUB_OPACITY
    assert 0 < STUB_OPACITY < 1
    bar = ansicht.wardrobe.bar
    assert _deckkraft(bar) < 1.0
    bar.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    assert bar._fx_anim.state() == bar._fx_anim.State.Running   # sanft, nicht hart
    bar._fx_anim.setCurrentTime(bar._fx_anim.duration())
    assert _deckkraft(bar) == 1.0


def test_aufklappen_und_gleich_wieder_zu_wird_wieder_durchsichtig(ansicht):
    from anvil.widgets.collapsible_bar import STUB_OPACITY
    bar = ansicht.wardrobe.bar
    bar.expand()
    _rund()
    assert _deckkraft(bar) == 1.0
    bar._hover = True            # zugeklappt per Klick: Maus stand auf der Leiste
    bar.set_collapsed(True)
    ansicht._slide_dock.update_all()
    _rund()
    assert bar.parentWidget() is ansicht._slide_dock
    assert _deckkraft(bar) == STUB_OPACITY
    assert bar.maximumWidth() == bar._stub_width()   # Maus ist nicht mehr da: schmal


def test_aufklappen_und_sofort_zu_ohne_ereignisschleife(ansicht):
    from anvil.widgets.collapsible_bar import STUB_OPACITY
    bar = ansicht.wardrobe.bar
    bar.expand()
    bar.set_collapsed(True)
    ansicht._slide_dock.update_all()
    assert _deckkraft(bar) == STUB_OPACITY


def test_echter_klick_zum_zuklappen_wird_schmal_und_durchsichtig(ansicht):
    from PySide6.QtTest import QTest
    from anvil.widgets.collapsible_bar import STUB_OPACITY
    bar = ansicht.wardrobe.bar
    bar.expand()
    _rund()
    QTest.mouseClick(bar._label, Qt.MouseButton.LeftButton)
    _rund()
    QTest.mouseMove(ansicht._tree.viewport(), QPoint(300, 20))
    _rund()
    _fertig(bar)
    if bar._fx_anim is not None:
        bar._fx_anim.setCurrentTime(bar._fx_anim.duration())
    assert bar.collapsed and bar.parentWidget() is ansicht._slide_dock
    assert bar.maximumWidth() == bar._stub_width()
    assert _deckkraft(bar) == STUB_OPACITY


def test_abbruch_der_ueberblendung_laeuft_vom_zwischenwert_zurueck(ansicht):
    bar = ansicht.wardrobe.bar
    bar.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
    bar._fx_anim.setCurrentTime(bar._fx_anim.duration() // 2)
    mitte = bar.graphicsEffect().opacity()
    assert 0.5 < mitte < 1.0
    bar.leaveEvent(QEvent(QEvent.Type.Leave))
    assert abs(bar._fx_anim.startValue() - mitte) < 0.01   # kein Sprung
