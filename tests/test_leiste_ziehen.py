"""Die Leiste ist der Griff: festhalten und ziehen.

So war es gedacht und so soll es sich anfuehlen:

* Linke Maustaste auf der Leiste **halten** -- dabei darf sie sich
  **nicht** zuklappen.
* Ziehen macht den Bereich groesser oder kleiner.
* Loslassen **ohne** Bewegung klappt auf oder zu, wie vorher.

Bis dahin klappte schon das Druecken um. Wer festhalten und ziehen
wollte, hatte den Bereich sofort zu.
"""

from __future__ import annotations

import pathlib

import pytest
from PySide6.QtCore import QEvent, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget

from anvil.widgets.collapsible_bar import _BAR_HEIGHT, SLIDE_KEY, CollapsibleSectionBar
from anvil.widgets.mod_list import (
    _SECTION_BAR_HEIGHT, _TREE_MIN_VISIBLE, ModListView,
)


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    # Klapp-Zustaende nicht ins echte Home schreiben
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope,
                      str(tmp_path_factory.mktemp("qsettings")))
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _eigenes_home(tmp_path, monkeypatch):
    """Eigenes Home; die Leisten bleiben hier in ihrem Bereich (Einstellung
    „nach links einklappen“ aus) -- das Schweben prüft test_leisten_einklappen."""
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: tmp_path))
    conf = tmp_path / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf"
    s = QSettings(str(conf), QSettings.Format.IniFormat)
    s.setValue(SLIDE_KEY, False)
    s.sync()
    yield tmp_path


def _maus(art, global_y):
    return QMouseEvent(
        art, QPointF(10, 5), QPointF(10, global_y),
        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )


def _ansicht(app, ps_zu=False, fw_zu=False):
    v = ModListView()
    v.resize(1200, 800)
    v.show()
    v.load_presets([
        {"folder": f"P{i}", "name": f"P{i}", "variant": "weiblich",
         "enabled": True} for i in range(7)
    ])
    v.load_frameworks([
        {"name": f"FW{i}", "description": "x", "installed": True,
         "locked": True, "active": True} for i in range(11)
    ])
    v._ps_label._collapsed = ps_zu
    v._ps_label._apply_state()
    v._fw_label._collapsed = fw_zu
    v._fw_label._apply_state()
    app.processEvents()
    return v


def _ziehen(app, leiste, von, bis):
    app.sendEvent(leiste, _maus(QEvent.Type.MouseButtonPress, von))
    app.processEvents()
    schritt = -10 if bis < von else 10
    for y in range(von, bis, schritt):
        app.sendEvent(leiste, _maus(QEvent.Type.MouseMove, y))
        app.processEvents()
    app.sendEvent(leiste, _maus(QEvent.Type.MouseButtonRelease, bis))
    app.processEvents()


# ── Halten klappt nicht ──────────────────────────────────────────────


def test_druecken_allein_klappt_nicht(app) -> None:
    """Der Kern: gedrueckt halten heisst festhalten, nicht klappen."""
    v = _ansicht(app)
    try:
        assert not v._fw_label.collapsed
        app.sendEvent(v._fw_label, _maus(QEvent.Type.MouseButtonPress, 500))
        app.processEvents()
        assert not v._fw_label.collapsed, (
            "die Leiste hat beim Druecken zugeklappt -- Festhalten unmoeglich"
        )
    finally:
        v.deleteLater()


def test_klick_ohne_bewegung_klappt_weiterhin(app) -> None:
    v = _ansicht(app)
    try:
        app.sendEvent(v._fw_label, _maus(QEvent.Type.MouseButtonPress, 500))
        app.sendEvent(v._fw_label, _maus(QEvent.Type.MouseButtonRelease, 500))
        app.processEvents()
        assert v._fw_label.collapsed, "Klick klappt nicht mehr"
    finally:
        v.deleteLater()


def test_ziehen_klappt_nicht(app) -> None:
    v = _ansicht(app)
    try:
        _ziehen(app, v._fw_label, 500, 340)
        assert not v._fw_label.collapsed, (
            "nach dem Ziehen war der Bereich zu -- das Loslassen hat "
            "zusaetzlich geklappt"
        )
    finally:
        v.deleteLater()


# ── Ziehen veraendert die Groesse ────────────────────────────────────


def test_nach_oben_ziehen_macht_groesser(app) -> None:
    v = _ansicht(app)
    try:
        vorher = list(v._splitter.sizes())
        _ziehen(app, v._fw_label, 500, 340)
        nachher = list(v._splitter.sizes())
        assert nachher[2] > vorher[2], (
            f"Frameworks nicht gewachsen: {vorher[2]} -> {nachher[2]}"
        )
    finally:
        v.deleteLater()


def test_nach_unten_ziehen_macht_kleiner(app) -> None:
    v = _ansicht(app)
    try:
        vorher = list(v._splitter.sizes())
        _ziehen(app, v._fw_label, 500, 620)
        assert v._splitter.sizes()[2] < vorher[2]
    finally:
        v.deleteLater()


def test_platz_kommt_aus_der_mod_liste(app) -> None:
    """Nicht vom Nachbarbereich -- sonst schrumpft der beim Aufziehen."""
    v = _ansicht(app)
    try:
        vorher = list(v._splitter.sizes())
        _ziehen(app, v._fw_label, 500, 340)
        nachher = list(v._splitter.sizes())
        assert nachher[1] == vorher[1], (
            f"Presets haben Platz abgegeben: {vorher[1]} -> {nachher[1]}"
        )
        assert nachher[0] < vorher[0], "die Mod-Liste hat nichts abgegeben"
    finally:
        v.deleteLater()


def test_presets_leiste_zieht_ebenso(app) -> None:
    v = _ansicht(app)
    try:
        vorher = list(v._splitter.sizes())
        _ziehen(app, v._ps_label, 400, 250)
        assert v._splitter.sizes()[1] > vorher[1]
    finally:
        v.deleteLater()


def test_zugeklappte_leiste_klappt_beim_ziehen_auf(app) -> None:
    """Wer einen zugeklappten Bereich zieht, will ihn offensichtlich sehen."""
    v = _ansicht(app, fw_zu=True)
    try:
        assert v._fw_label.collapsed
        vorher = list(v._splitter.sizes())
        _ziehen(app, v._fw_label, 700, 500)
        assert not v._fw_label.collapsed
        assert v._splitter.sizes()[2] > vorher[2]
    finally:
        v.deleteLater()


def test_mod_liste_behaelt_einen_rest(app) -> None:
    """Man darf sich die Liste nicht komplett wegziehen."""
    v = _ansicht(app)
    try:
        _ziehen(app, v._fw_label, 700, 20)
        assert v._splitter.sizes()[0] >= 100
    finally:
        v.deleteLater()


# ── Hoehe der Leisten ────────────────────────────────────────────────


def test_bereichsleisten_sind_hoeher(app) -> None:
    v = _ansicht(app)
    try:
        for name, leiste in (("Presets", v._ps_label),
                             ("Frameworks", v._fw_label)):
            assert leiste.height() >= _SECTION_BAR_HEIGHT, (
                f"{name}: nur {leiste.height()}px"
            )
        assert _SECTION_BAR_HEIGHT > 28, "das war der alte Wert"
    finally:
        v.deleteLater()


def test_andere_leisten_bleiben_wie_sie_waren(app) -> None:
    """Log-Leiste und BG3 wurden nicht mitverändert."""
    leiste = CollapsibleSectionBar("Test", "test_bar", QWidget(), style="")
    try:
        assert leiste.minimumHeight() == _BAR_HEIGHT
        assert _BAR_HEIGHT == 28
    finally:
        leiste.deleteLater()


def test_leistenhoehe_bleibt_beim_klappen_gleich(app) -> None:
    """Zugeklappt war der Bereich 28 hoch, die Leiste aber 30 -- sie sprang."""
    v = _ansicht(app)
    try:
        leiste = v._fw_label
        leiste._collapsed = False
        leiste._apply_state()
        app.processEvents()
        auf = leiste.height()

        leiste._collapsed = True
        leiste._apply_state()
        app.processEvents()
        zu = v._fw_container.maximumHeight()

        assert zu == auf, f"Leiste springt beim Klappen: auf={auf}, zu={zu}"
    finally:
        v.deleteLater()


# ── Klick zum Aufklappen gibt Platz ──────────────────────────────────


def _klick(app, leiste, y=700):
    app.sendEvent(leiste, _maus(QEvent.Type.MouseButtonPress, y))
    app.sendEvent(leiste, _maus(QEvent.Type.MouseButtonRelease, y))
    app.processEvents()


def test_klick_auf_zugeklappte_frameworks_zeigt_den_inhalt(app) -> None:
    """Aufgeklappt blieb der Bereich so hoch wie die Leiste -- die Liste
    der Frameworks war offen, aber nicht zu sehen."""
    v = _ansicht(app, ps_zu=True, fw_zu=True)
    try:
        app.processEvents()
        _klick(app, v._fw_label)
        assert not v._fw_label.collapsed
        hoehe = v._splitter.sizes()[2]
        assert hoehe > 100, f"Frameworks nach dem Aufklappen nur {hoehe}px"
        assert v._fw_tree.isVisible()
    finally:
        v.deleteLater()


def test_klick_auf_zugeklappte_presets_zeigt_den_inhalt(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=True)
    try:
        app.processEvents()
        _klick(app, v._ps_label)
        hoehe = v._splitter.sizes()[1]
        assert hoehe > 100, f"Presets nach dem Aufklappen nur {hoehe}px"
        assert v._ps_tree.isVisible()
    finally:
        v.deleteLater()


def test_aufklappen_nimmt_platz_nur_aus_der_mod_liste(app) -> None:
    v = _ansicht(app, ps_zu=False, fw_zu=True)
    try:
        app.processEvents()
        vorher = list(v._splitter.sizes())
        _klick(app, v._fw_label)
        nachher = list(v._splitter.sizes())
        assert nachher[1] == vorher[1], (
            f"Presets haben Platz abgegeben: {vorher[1]} -> {nachher[1]}"
        )
        assert nachher[0] < vorher[0]
    finally:
        v.deleteLater()


def test_aufklappen_merkt_sich_die_gezogene_hoehe(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        app.processEvents()
        _ziehen(app, v._fw_label, 500, 300)
        gezogen = v._splitter.sizes()[2]
        _klick(app, v._fw_label)
        # Dazwischen die Presets auf- und zuklappen, damit Qt die alte
        # Hoehe nicht von sich aus wiederherstellt
        _klick(app, v._ps_label)
        _klick(app, v._ps_label)
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] == gezogen
    finally:
        v.deleteLater()


def test_auf_und_zu_aendert_die_anderen_nicht(app) -> None:
    """Beide offen: Klappen darf Mod-Liste und Nachbarn nicht verschieben."""
    v = _ansicht(app, ps_zu=False, fw_zu=False)
    try:
        app.processEvents()
        _ziehen(app, v._fw_label, 500, 400)
        _ziehen(app, v._ps_label, 400, 300)
        start = list(v._splitter.sizes())
        for _ in range(5):
            _klick(app, v._fw_label)
            zu = list(v._splitter.sizes())
            assert zu[1] == start[1], f"Presets wachsen beim Zuklappen: {zu}"
            assert zu[2] == _SECTION_BAR_HEIGHT
            _klick(app, v._fw_label)
        assert v._splitter.sizes() == start
    finally:
        v.deleteLater()


def test_eingeblendete_presets_zeigen_ihren_inhalt(app) -> None:
    """Spiel ohne Presets: kommen sie spaeter dazu, ist ihr Inhalt zu sehen."""
    v = _ansicht(app, ps_zu=False, fw_zu=True)
    try:
        v.load_presets([])
        app.processEvents()
        assert v._ps_container.isHidden()
        _klick(app, v._fw_label)
        v.load_presets([
            {"folder": "P", "name": "P", "variant": "weiblich", "enabled": True}
        ])
        app.processEvents()
        assert v._splitter.sizes()[1] > _TREE_MIN_VISIBLE, v._splitter.sizes()
        assert v._ps_tree.isVisible()
    finally:
        v.deleteLater()


def test_kleines_fenster_ueberschreibt_die_gemerkte_hoehe_nicht(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        app.processEvents()
        _ziehen(app, v._fw_label, 500, 300)
        gezogen = v._splitter.sizes()[2]
        _klick(app, v._fw_label)
        v.resize(1200, 260)
        app.processEvents()
        _klick(app, v._fw_label)
        _klick(app, v._fw_label)
        v.resize(1200, 800)
        app.processEvents()
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] == gezogen
    finally:
        v.deleteLater()


def test_zu_wenig_platz_nimmt_ihn_vom_offenen_nachbarn(app) -> None:
    v = _ansicht(app, ps_zu=False, fw_zu=True)
    try:
        app.processEvents()
        # Presets so gross wie moeglich
        _ziehen(app, v._ps_label, 600, 0)
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] > _TREE_MIN_VISIBLE, v._splitter.sizes()
        assert v._fw_tree.isVisible()
    finally:
        v.deleteLater()


def test_zugeklappt_nach_unten_ziehen_bleibt_zu(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=True)
    try:
        app.processEvents()
        _ziehen(app, v._fw_label, 600, 700)
        assert v._fw_label.collapsed
        assert v._splitter.sizes()[2] == _SECTION_BAR_HEIGHT
    finally:
        v.deleteLater()


def test_nachbar_wird_nicht_leer_gedrueckt(app) -> None:
    v = _ansicht(app, ps_zu=False, fw_zu=True)
    try:
        app.processEvents()
        _ziehen(app, v._ps_label, 600, 0)
        # So eng, dass die Mod-Liste allein nicht reicht
        v.resize(1200, 330)
        app.processEvents()
        _klick(app, v._fw_label)
        groessen = v._splitter.sizes()
        assert groessen[1] > _TREE_MIN_VISIBLE, f"Presets leer gedrueckt: {groessen}"
        assert v._fw_label.collapsed or groessen[2] > _TREE_MIN_VISIBLE, groessen
    finally:
        v.deleteLater()


def test_versteckte_presets_nach_ziehen_statt_klick(app) -> None:
    v = _ansicht(app, ps_zu=False, fw_zu=False)
    try:
        v.load_presets([])
        app.processEvents()
        _ziehen(app, v._fw_label, 500, 400)
        v.load_presets([
            {"folder": "P", "name": "P", "variant": "weiblich", "enabled": True}
        ])
        app.processEvents()
        app.processEvents()
        assert v._splitter.sizes()[1] > _TREE_MIN_VISIBLE, v._splitter.sizes()
        assert v._ps_tree.isVisible()
    finally:
        v.deleteLater()


def test_liste_kommt_beim_vergroessern_zurueck(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=True)
    try:
        app.processEvents()
        _klick(app, v._fw_label)
        # Erst schrumpft die Mod-Liste, dann der Bereich
        v.resize(1200, 160)
        app.processEvents()
        assert not v._fw_tree.isVisible(), "zu eng -- die Liste muss weg"
        v.resize(1200, 900)
        app.processEvents()
        assert v._splitter.sizes()[2] > _TREE_MIN_VISIBLE
        assert v._fw_tree.isVisible()
    finally:
        v.deleteLater()


def test_kurz_hoch_und_wieder_runter_bleibt_zu(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=True)
    try:
        app.processEvents()
        leiste = v._fw_label
        app.sendEvent(leiste, _maus(QEvent.Type.MouseButtonPress, 600))
        for y in (590, 580, 590, 600, 610):
            app.sendEvent(leiste, _maus(QEvent.Type.MouseMove, y))
            app.processEvents()
        app.sendEvent(leiste, _maus(QEvent.Type.MouseButtonRelease, 610))
        app.processEvents()
        assert leiste.collapsed
        assert v._splitter.sizes()[2] == _SECTION_BAR_HEIGHT
    finally:
        v.deleteLater()


def test_ohne_platz_bleibt_der_bereich_zu(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=True)
    try:
        v.resize(1200, 200)
        app.processEvents()
        _klick(app, v._fw_label)
        assert v._fw_label.collapsed
        assert v._splitter.sizes()[2] == _SECTION_BAR_HEIGHT
    finally:
        v.deleteLater()


def test_zu_klein_gezogen_klappt_zu_und_wird_nicht_gemerkt(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        app.processEvents()
        _ziehen(app, v._fw_label, 500, 300)
        gezogen = v._splitter.sizes()[2]
        # Bis knapp ueber die Leiste herunter
        _ziehen(app, v._fw_label, 300, 300 + gezogen - 45)
        assert v._fw_label.collapsed
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] == gezogen
    finally:
        v.deleteLater()


def test_ziehen_merkt_nur_den_gezogenen_bereich(app) -> None:
    v = _ansicht(app, ps_zu=False, fw_zu=False)
    try:
        app.processEvents()
        _ziehen(app, v._fw_label, 500, 300)
        gezogen = v._splitter.sizes()[2]
        v.resize(1200, 500)
        app.processEvents()
        _ziehen(app, v._ps_label, 200, 180)
        v.resize(1200, 800)
        app.processEvents()
        _klick(app, v._fw_label)
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] == gezogen
    finally:
        v.deleteLater()


def _griff_gezogen(app, v, groessen, griff):
    """Wie ein Zug am Splittergriff, aber auf den Pixel genau:
    druecken, Groessen setzen, loslassen."""
    griff_w = v._splitter.handle(griff)
    app.sendEvent(griff_w, _maus(QEvent.Type.MouseButtonPress, 0))
    v._splitter.setSizes(groessen)
    app.processEvents()
    v._splitter.splitterMoved.emit(0, griff)
    app.sendEvent(griff_w, _maus(QEvent.Type.MouseButtonRelease, 0))
    app.processEvents()


def _griff_maus(app, v, griff, dy):
    """Echter Mauszug am Splittergriff um *dy* Pixel."""
    griff_w = v._splitter.handle(griff)
    lokal = QPointF(griff_w.width() / 2, griff_w.height() / 2)
    start = QPointF(griff_w.mapToGlobal(lokal.toPoint()))

    def ereignis(art, y, knopf):
        return QMouseEvent(art, lokal + QPointF(0, y), start + QPointF(0, y),
                           knopf, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)

    app.sendEvent(griff_w, ereignis(QEvent.Type.MouseButtonPress, 0,
                                    Qt.MouseButton.LeftButton))
    schritt = 10 if dy > 0 else -10
    for y in range(schritt, dy + schritt, schritt):
        app.sendEvent(griff_w, ereignis(QEvent.Type.MouseMove, y,
                                        Qt.MouseButton.NoButton))
        app.processEvents()
    app.sendEvent(griff_w, ereignis(QEvent.Type.MouseButtonRelease, dy,
                                    Qt.MouseButton.LeftButton))
    app.processEvents()


def test_griff_merkt_die_hoehe(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        app.processEvents()
        g = v._splitter.sizes()
        gesamt = sum(g)
        _griff_gezogen(app, v, [gesamt - g[1] - 300, g[1], 300], 2)
        _klick(app, v._fw_label)
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] == 300
    finally:
        v.deleteLater()


def test_griff_merkt_keine_hoehe_ohne_sichtbare_liste(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        app.processEvents()
        g = v._splitter.sizes()
        gesamt = sum(g)
        _griff_gezogen(app, v, [gesamt - g[1] - 300, g[1], 300], 2)
        _griff_gezogen(app, v, [gesamt - g[1] - 45, g[1], 45], 2)
        assert v._fw_label.collapsed
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] == 300
    finally:
        v.deleteLater()


def test_griff_zu_klein_gezogen_klappt_zu(app) -> None:
    """Am Griff gilt dieselbe Regel wie an der Leiste."""
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        app.processEvents()
        g = v._splitter.sizes()
        gesamt = sum(g)
        _griff_gezogen(app, v, [gesamt - g[1] - 300, g[1], 300], 2)
        # Kopf + Leiste sichtbar, aber keine Zeile
        _griff_gezogen(app, v, [gesamt - g[1] - 75, g[1], 75], 2)
        assert v._fw_label.collapsed
        assert v._splitter.sizes()[2] == _SECTION_BAR_HEIGHT
    finally:
        v.deleteLater()


def test_griff_merkt_nur_seine_nachbarn(app) -> None:
    """Der obere Griff (Mod-Liste/Presets) merkt keine Frameworks-Hoehe."""
    v = _ansicht(app, ps_zu=False, fw_zu=False)
    try:
        app.processEvents()
        _ziehen(app, v._fw_label, 500, 300)
        gezogen = v._splitter.sizes()[2]
        g = v._splitter.sizes()
        # Frameworks gestaucht, dann der obere Griff losgelassen
        _griff_gezogen(app, v, [g[0] + 100, g[1], g[2] - 100], 1)
        _klick(app, v._fw_label)
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] == gezogen
    finally:
        v.deleteLater()


def test_einblenden_vor_dem_ersten_zeigen_klappt_nichts_zu(app) -> None:
    """Start ueber einen nxm-Link: Meldung vor dem Fenster -- die Bereiche
    duerfen dabei nicht als zugeklappt gespeichert werden."""
    v = ModListView()
    try:
        v._ps_label._collapsed = False
        v._ps_label._apply_state()
        v.load_presets([
            {"folder": "P", "name": "P", "variant": "weiblich", "enabled": True}
        ])
        app.processEvents()
        assert not v._ps_label.collapsed
    finally:
        v.deleteLater()


def test_einblenden_prueft_auch_den_nachbarn(app) -> None:
    """Qt nimmt beim Einblenden auch dem offenen Nachbarn etwas weg."""
    v = _ansicht(app, ps_zu=False, fw_zu=False)
    try:
        v.resize(1200, 500)
        v.load_presets([])
        app.processEvents()
        g = v._splitter.sizes()
        knapp = _TREE_MIN_VISIBLE + 8
        _griff_gezogen(app, v, [sum(g) - knapp, 0, knapp], 2)
        v.load_presets([
            {"folder": "P", "name": "P", "variant": "weiblich", "enabled": True}
        ])
        app.processEvents()
        app.processEvents()
        groessen = v._splitter.sizes()
        assert groessen[1] > _TREE_MIN_VISIBLE, groessen
        assert groessen[2] > _TREE_MIN_VISIBLE, groessen
    finally:
        v.deleteLater()


def test_eingeblendete_frameworks_zeigen_ihren_inhalt(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        v.load_frameworks([])
        app.processEvents()
        _klick(app, v._ps_label)
        v.load_frameworks([
            {"name": "FW", "description": "x", "installed": True,
             "locked": True, "active": True}
        ])
        app.processEvents()
        app.processEvents()
        assert v._splitter.sizes()[2] > _TREE_MIN_VISIBLE, v._splitter.sizes()
        assert v._fw_tree.isVisible()
    finally:
        v.deleteLater()


def test_oberer_griff_ganz_runter_laesst_nichts_leer_offen(app) -> None:
    """Qt schiebt am oberen Griff auch die Frameworks mit."""
    v = _ansicht(app, ps_zu=False, fw_zu=False)
    try:
        app.processEvents()
        _griff_maus(app, v, 1, 700)
        for bereich, leiste in ((v._ps_container, v._ps_label),
                                (v._fw_container, v._fw_label)):
            h = v._splitter.sizes()[v._splitter.indexOf(bereich)]
            assert leiste.collapsed or h > _TREE_MIN_VISIBLE, v._splitter.sizes()
    finally:
        v.deleteLater()


def test_mitgeschobener_bereich_behaelt_seine_hoehe(app) -> None:
    v = _ansicht(app, ps_zu=False, fw_zu=False)
    try:
        app.processEvents()
        _ziehen(app, v._fw_label, 500, 300)
        gezogen = v._splitter.sizes()[2]
        _griff_maus(app, v, 1, 700)
        assert v._fw_label.collapsed
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] == gezogen
    finally:
        v.deleteLater()


def test_klick_auf_den_griff_aendert_nichts(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        app.processEvents()
        _ziehen(app, v._fw_label, 500, 300)
        gezogen = v._splitter.sizes()[2]
        v.resize(1200, 300)
        app.processEvents()
        _griff_maus(app, v, 2, 0)
        assert not v._fw_label.collapsed
        v.resize(1200, 800)
        app.processEvents()
        _klick(app, v._fw_label)
        _klick(app, v._fw_label)
        assert v._splitter.sizes()[2] == gezogen
    finally:
        v.deleteLater()


def test_oberer_griff_merkt_die_presets(app) -> None:
    v = _ansicht(app, ps_zu=False, fw_zu=True)
    try:
        app.processEvents()
        g = v._splitter.sizes()
        gesamt = sum(g)
        _griff_gezogen(app, v, [gesamt - 250 - g[2], 250, g[2]], 1)
        _klick(app, v._ps_label)
        _klick(app, v._ps_label)
        assert v._splitter.sizes()[1] == 250
    finally:
        v.deleteLater()


def test_an_der_schwelle_klappt_zu(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        app.processEvents()
        g = v._splitter.sizes()
        gesamt = sum(g)
        # 90 px ist die Sicherheitsgrenze (Leiste + Kopf + Zeile <= 88) --
        # fest eingetragen, damit der Test die Schwelle selbst prueft
        _griff_gezogen(app, v, [gesamt - g[1] - 90, g[1], 90], 2)
        assert v._fw_label.collapsed
    finally:
        v.deleteLater()


def test_start_mit_meldung_vor_dem_fenster(app) -> None:
    """nxm-Link: Presets kommen, bevor das Fenster gezeigt wird.
    Nach dem Zeigen muss ihre Liste zu sehen sein."""
    v = ModListView()
    try:
        v.resize(1200, 750)
        v._ps_label._collapsed = False
        v._ps_label._apply_state()
        v.load_presets([
            {"folder": f"P{i}", "name": f"P{i}", "variant": "weiblich",
             "enabled": True} for i in range(3)
        ])
        v.load_frameworks([
            {"name": "FW", "description": "x", "installed": True,
             "locked": True, "active": True}
        ])
        app.processEvents()
        v.show()
        app.processEvents()
        app.processEvents()
        assert v._splitter.sizes()[1] > _TREE_MIN_VISIBLE, v._splitter.sizes()
        assert v._ps_tree.isVisible()
    finally:
        v.deleteLater()


def test_unterer_griff_merkt_auch_die_presets(app) -> None:
    v = _ansicht(app, ps_zu=False, fw_zu=False)
    try:
        app.processEvents()
        g = v._splitter.sizes()
        _griff_gezogen(app, v, [g[0], 200, g[1] + g[2] - 200], 2)
        _klick(app, v._ps_label)
        _klick(app, v._ps_label)
        assert v._splitter.sizes()[1] == 200
    finally:
        v.deleteLater()


def test_maximieren_nach_dem_start_gibt_den_platz_der_mod_liste(app) -> None:
    """Start: das Fenster erscheint erst klein und wird dann maximiert.
    Die Bereiche duerfen dabei nicht mitwachsen."""
    v = ModListView()
    try:
        v.resize(1200, 511)
        for leiste in (v._ps_label, v._fw_label):
            leiste._collapsed = False
            leiste._apply_state()
        v.load_presets([
            {"folder": "P", "name": "P", "variant": "weiblich", "enabled": True}
        ])
        v.load_frameworks([
            {"name": "FW", "description": "x", "installed": True,
             "locked": True, "active": True}
        ])
        v.show()
        app.processEvents()
        app.processEvents()
        vorher = v._splitter.sizes()
        v.resize(1920, 900)
        app.processEvents()
        nachher = v._splitter.sizes()
        assert nachher[1:] == vorher[1:], f"{vorher} -> {nachher}"
        assert nachher[0] > nachher[1] and nachher[0] > nachher[2], nachher
    finally:
        v.deleteLater()


def test_von_selbst_geoeffnet_bekommt_nur_wenig_platz(app) -> None:
    v = ModListView()
    try:
        v.resize(1200, 800)
        v._fw_label._collapsed = False
        v._fw_label._apply_state()
        v.load_frameworks([
            {"name": "FW", "description": "x", "installed": True,
             "locked": True, "active": True}
        ])
        v.show()
        app.processEvents()
        app.processEvents()
        h = v._splitter.sizes()[2]
        assert _TREE_MIN_VISIBLE < h <= 130, v._splitter.sizes()
    finally:
        v.deleteLater()


def test_zugeklappter_bereich_bleibt_beim_einblenden_zu(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        v.load_presets([])
        app.processEvents()
        v.load_presets([
            {"folder": "P", "name": "P", "variant": "weiblich", "enabled": True}
        ])
        app.processEvents()
        app.processEvents()
        assert v._ps_label.collapsed
        assert v._splitter.sizes()[1] == _SECTION_BAR_HEIGHT
    finally:
        v.deleteLater()


def test_knapp_ueber_der_schwelle_bleibt_offen(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        app.processEvents()
        g = v._splitter.sizes()
        gesamt = sum(g)
        # Fest eingetragen: ab 91 px ist eine Zeile zu sehen
        _griff_gezogen(app, v, [gesamt - g[1] - 95, g[1], 95], 2)
        assert not v._fw_label.collapsed
        assert v._fw_tree.isVisible()
    finally:
        v.deleteLater()



def test_wieder_gezeigt_behaelt_die_hoehe(app) -> None:
    """Wechsel im Stapel oder Fenster wiederhergestellt: die per Klick
    gegebene Hoehe bleibt, nur das allererste Erscheinen setzt 130 px."""
    v = _ansicht(app, ps_zu=True, fw_zu=True)
    try:
        app.processEvents()
        _klick(app, v._fw_label)
        vorher = v._splitter.sizes()[2]
        v.hide()
        app.processEvents()
        v.show()
        app.processEvents()
        app.processEvents()
        assert v._splitter.sizes()[2] == vorher
    finally:
        v.deleteLater()


def test_kleineres_fenster_laesst_der_mod_liste_ihren_rest(app) -> None:
    v = _ansicht(app, ps_zu=True, fw_zu=True)
    try:
        app.processEvents()
        _klick(app, v._ps_label)
        _klick(app, v._fw_label)
        v.resize(1200, 420)
        app.processEvents()
        assert v._splitter.sizes()[0] >= 120, v._splitter.sizes()
    finally:
        v.deleteLater()


def test_zugeklappter_bereich_bleibt_beim_einblenden_angedockt(app, _eigenes_home) -> None:
    """Mit „nach links einklappen“: der zugeklappte Bereich bleibt 0 hoch."""
    conf = _eigenes_home / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf"
    s = QSettings(str(conf), QSettings.Format.IniFormat)
    s.setValue(SLIDE_KEY, True)
    s.sync()
    v = _ansicht(app, ps_zu=True, fw_zu=False)
    try:
        v.load_presets([])
        app.processEvents()
        v.load_presets([
            {"folder": "P", "name": "P", "variant": "weiblich", "enabled": True}
        ])
        for _ in range(4):
            app.processEvents()
        assert v._ps_label.collapsed
        assert v._splitter.sizes()[1] == 0
        assert v._ps_label.parentWidget() is v._slide_dock
    finally:
        v.deleteLater()
