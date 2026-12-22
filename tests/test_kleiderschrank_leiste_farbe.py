"""Die Leiste „Kleiderschrank“ hat die Knopf-Farbe des Themes -- sonst hält man
den offenen Kleiderschrank für die Mod-Liste eines Profils."""

from __future__ import annotations

import re

import pytest
from PySide6.QtWidgets import QApplication

from anvil.styles import cyber_red, dark_theme
from anvil.styles.dark_theme import (
    MODERN_THEME_CYBER, MODERN_THEME_DARK, MODERN_THEME_LIGHT, MODERN_THEME_RED as RED)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _zurueck_auf_dunkel():
    yield
    dark_theme.load_theme(MODERN_THEME_DARK)


def _regel(qss: str, kopf: str) -> list[str]:
    return re.findall(re.escape(kopf) + r" \{([^}]*)\}", qss)


def test_leiste_ist_markiert(app):
    from anvil.widgets._mod_list.wardrobe import WardrobePane
    pane = WardrobePane()
    assert pane.bar.property("wardrobe") is True
    assert pane.bar.objectName() == "sectionBar"


@pytest.mark.parametrize("theme", [MODERN_THEME_DARK, MODERN_THEME_LIGHT, MODERN_THEME_CYBER])
def test_leiste_in_akzentfarbe(app, theme):
    qss = dark_theme.load_theme(theme)
    pal = dark_theme.current_palette()
    regeln = _regel(qss, '#sectionBar[wardrobe="true"]')
    assert regeln and pal["accent"].lower() in regeln[-1].lower()
    schrift = re.search(r'#sectionBar\[wardrobe="true"\] #sectionBarLabel[^{]*\{\s*color: (#[0-9a-f]{6})', qss)
    assert schrift and schrift.group(1) == pal["wardrobe_bar_text"].lower()
    # Hell: dunklerer Akzent, sonst ist der Titel auf der Tönung kaum lesbar
    assert dark_theme._contrast(pal["wardrobe_bar"], pal["wardrobe_bar_text"]) >= 4.5


@pytest.mark.parametrize("variant", ["red_m", "red", "teal_m", "classic"])
def test_cyber_red_leiste_in_knopf_farbe(app, variant):
    qss = dark_theme.load_theme(RED, variant=variant)
    knopf = cyber_red.variant_colors(variant)["button"].lower()
    regeln = _regel(qss, '#sectionBar[wardrobe="true"]')
    assert regeln and f"border-left: 3px solid {knopf}" in regeln[-1].lower()
    assert re.search(r'#sectionBar\[wardrobe="true"\] #sectionBarLabel[^{]*\{\s*color: '
                     + re.escape(knopf), qss, re.I)


def test_rot_matt_leiste_tuerkis(app):
    assert cyber_red.variant_roles("red_m")["button"] == "teal_m"


@pytest.mark.parametrize("theme,variant", [(MODERN_THEME_DARK, None), (RED, "red_m")])
def test_filter_an_ist_gefuellt(app, theme, variant):
    """Die Leiste ist schon getönt -- der eingeschaltete Filter muss sich abheben."""
    qss = dark_theme.load_theme(theme, variant=variant)
    pal = dark_theme.current_palette()
    voll = pal["r_button"] if variant else pal["accent"]
    regeln = _regel(qss, '#sectionBar[wardrobe="true"] QPushButton#sectionBarTool:checked')
    assert regeln and f"background: {voll.lower()}" in regeln[-1].lower()


def _alle_designs():
    for theme in (MODERN_THEME_DARK, MODERN_THEME_LIGHT, MODERN_THEME_CYBER):
        yield theme, None
    for variant in cyber_red.VARIANTS:
        yield RED, variant


@pytest.mark.parametrize("theme,variant", list(_alle_designs()))
def test_flaeche_ist_deckend(app, theme, variant):
    """Zugeklappt schwebt die Leiste über der Liste -- durchsichtig schienen die Namen durch."""
    qss = dark_theme.load_theme(theme, variant=variant)
    regeln = _regel(qss, '#sectionBar[wardrobe="true"]')
    flaeche = re.search(r"background: ([^;]+);", regeln[-1]).group(1).strip()
    assert re.fullmatch(r"#[0-9a-f]{6}", flaeche), flaeche


@pytest.fixture
def _einstellungen_zurueck():
    """set_collapsed() merkt sich den Stand in QSettings -- danach wieder wie vorher."""
    from PySide6.QtCore import QSettings
    s = QSettings()
    schluessel = ("wardrobe/collapsed", "test_fw_farbe/collapsed")
    vorher = {k: s.value(k) for k in schluessel}
    yield
    for k, wert in vorher.items():
        if wert is None:
            s.remove(k)
        else:
            s.setValue(k, wert)
    s.sync()


@pytest.mark.parametrize("theme,variant,kaesten", [
    (MODERN_THEME_DARK, None, False), (MODERN_THEME_LIGHT, None, False),
    (MODERN_THEME_CYBER, None, False), (MODERN_THEME_CYBER, None, True),
    (RED, "red_m", False), (RED, "red_m", True), (RED, "classic", True)])
def test_so_wird_gezeichnet(app, _einstellungen_zurueck, theme, variant, kaesten):
    """Am echten Widget: Leiste getönt und deckend, Schrift in Knopf-Farbe,
    die Frameworks-Leiste daneben bleibt wie sie war."""
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from anvil.widgets.collapsible_bar import CollapsibleSectionBar
    from anvil.widgets._mod_list.wardrobe import WardrobePane

    from anvil.styles.layout_mode import LAYOUT_BOXES, LAYOUT_CLASSIC, set_active_layout
    set_active_layout(LAYOUT_BOXES if kaesten else LAYOUT_CLASSIC)
    qss = dark_theme.apply_theme(app, theme, variant=variant)
    pal = dark_theme.current_palette()
    knopf = (pal.get("r_button") or pal["wardrobe_bar_text"]).lower()
    flaeche = re.search(r"background: (#[0-9a-f]{6});",
                        _regel(qss, '#sectionBar[wardrobe="true"]')[-1]).group(1)
    fenster = QWidget()
    lay = QVBoxLayout(fenster)
    inhalt = QWidget()
    andere = CollapsibleSectionBar("Frameworks", "test_fw_farbe", inhalt, container=inhalt,
                                   default_collapsed=True)
    lay.addWidget(andere)
    pane = WardrobePane()
    pane.bar.set_slide_left(False)
    pane.bar.set_collapsed(False)
    pane.setVisible(True)
    lay.addWidget(pane)
    fenster.resize(700, 300)
    fenster.show()
    app.processEvents()
    try:
        bild = pane.bar.grab().toImage()
        assert bild.pixelColor(bild.width() // 2, 4).name() == flaeche
        anders = andere.grab().toImage()
        assert anders.pixelColor(anders.width() // 2, 4).name() != flaeche
        assert pane.bar._label.palette().color(pane.bar._label.foregroundRole()).name() == knopf
        assert andere._label.palette().color(andere._label.foregroundRole()).name() != knopf \
            or theme == MODERN_THEME_CYBER   # dort sind alle Leisten-Titel schon Akzent
        aus = pane.rescan
        aus.setEnabled(False)
        app.processEvents()
        assert aus.palette().color(aus.foregroundRole()).name() == pal["wardrobe_bar_off"].lower()
    finally:
        fenster.close()
        app.setStyleSheet("")
        set_active_layout(LAYOUT_CLASSIC)


def _alle_farben():
    for acc in dark_theme.MODERN_ACCENTS:
        for theme in (MODERN_THEME_DARK, MODERN_THEME_LIGHT):
            yield theme, dict(accent=acc)
    for pair in dark_theme.MODERN_CYBER_PAIRS:
        yield MODERN_THEME_CYBER, dict(pair=pair)
    for variant in cyber_red.VARIANTS:
        yield RED, dict(variant=variant)


@pytest.mark.parametrize("theme,wahl", list(_alle_farben()))
def test_titel_lesbar_in_jeder_farbe(theme, wahl):
    pal = dark_theme.modern_palette(theme, **wahl)
    schrift = pal.get("r_button") or pal["wardrobe_bar_text"]
    assert dark_theme._contrast(pal["wardrobe_bar"], schrift) >= 4.5
