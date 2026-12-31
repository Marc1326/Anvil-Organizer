"""Fenster „Was ist neu“: Gruppen, fette Namen, größere Schrift."""

import json
from pathlib import Path

import pytest

from anvil.core.whats_new import no_lonely_marks, parse_items, split_columns

LOCALES = Path(__file__).resolve().parent.parent / "anvil" / "locales"
SPRACHEN = ("de", "en", "es", "fr", "it", "pt", "ru")


def _items(lang: str) -> str:
    return json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))["whats_new"]["items"]


def test_text_wird_in_gruppen_zerlegt():
    text = "# Profile\n- Profile trennen | Jedes Profil zeigt nur seine Mods.\n# Fehler behoben\n- Ein Trenner bleibt ein Trenner."
    assert parse_items(text) == [
        ("Profile", [("Profile trennen", "Jedes Profil zeigt nur seine Mods.")]),
        ("Fehler behoben", [("", "Ein Trenner bleibt ein Trenner.")]),
    ]


def test_punkt_ohne_gruppe_geht_nicht_verloren():
    assert parse_items("- Nur ein Punkt") == [("", [("", "Nur ein Punkt")])]


@pytest.mark.parametrize("lang", SPRACHEN)
def test_jede_sprache_hat_gruppen_mit_namen(lang):
    gruppen = parse_items(_items(lang))
    assert len(gruppen) >= 3
    for titel, punkte in gruppen:
        assert titel, f"{lang}: Gruppe ohne Überschrift"
        assert punkte, f"{lang}: leere Gruppe {titel}"
    # keine alten Aufzählungspunkte mehr
    assert "•" not in _items(lang)


def test_alle_sprachen_gleich_gegliedert():
    def form(lang):
        return [[bool(name) for name, _ in punkte] for _, punkte in parse_items(_items(lang))]

    vorlage = form("de")
    for lang in SPRACHEN:
        assert form(lang) == vorlage, lang


def test_strich_im_text_bleibt_in_der_beschreibung():
    assert parse_items("# G\n- Name | a | b") == [("G", [("Name", "a | b")])]


def test_leere_und_fremde_zeilen():
    text = "#\n-\n\n# G\n• alter Punkt\n- -\nfreier Text"
    assert parse_items(text) == [("G", [("", "alter Punkt"), ("", "-"), ("", "freier Text")])]


def test_altes_format_gibt_kein_leeres_fenster():
    gruppen = parse_items("• Eins\n• Zwei")
    assert gruppen == [("", [("", "Eins"), ("", "Zwei")])]


def test_satzzeichen_brechen_nicht_allein_um():
    assert "holen\u00a0…" in no_lonely_marks("„Alle Updates holen …“ holt alle.")
    text = no_lonely_marks("ReShade : onglet ; « Récupérer toutes » verrouillés — tout")
    assert text == "ReShade\u00a0: onglet\u00a0; «\u00a0Récupérer toutes\u00a0» verrouillés\u00a0— tout"


@pytest.mark.parametrize("anzahl, spalten", [(0, 0), (1, 1), (2, 2), (4, 3), (6, 3)])
def test_spalten_behalten_reihenfolge(anzahl, spalten):
    gruppen = [(f"G{i}", [("N", "Text")]) for i in range(anzahl)]
    ergebnis = split_columns(gruppen)
    assert len(ergebnis) == spalten and all(ergebnis)
    assert [g for s in ergebnis for g in s] == gruppen


def test_lange_gruppe_steht_allein():
    lang = ("Lang", [("N", "x" * 200)] * 3)
    kurz = [(f"K{i}", [("N", "kurz")]) for i in range(3)]
    assert [lang] in split_columns([kurz[0], kurz[1], lang, kurz[2]])


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Hell", "Anvil Cyberpunk"])
def test_schrift_ist_in_jedem_design_groesser(design):
    from PySide6.QtWidgets import QApplication, QLabel

    from anvil.dialogs.whats_new_dialog import WhatsNewDialog
    from anvil.styles import layout_mode
    from anvil.styles.dark_theme import load_theme

    app = QApplication.instance() or QApplication([])
    vorher = app.styleSheet()
    # Wie im Programm: das Design bringt seinen Aufbau mit (Cyberpunk = Kästen)
    layout_mode.set_active_layout(layout_mode.layout_for_theme(design))
    try:
        app.setStyleSheet(load_theme(design))
        dlg = WhatsNewDialog(None, "9.9.9")
        dlg.ensurePolished()
        for label in dlg.findChildren(QLabel):
            label.ensurePolished()
            assert label.font().pixelSize() >= 14, (design, label.text()[:30])
        dlg.deleteLater()
    finally:
        app.setStyleSheet(vorher)
        layout_mode.set_active_layout(layout_mode.LAYOUT_CLASSIC)


def _dialog(mit_2_0=False):
    from PySide6.QtWidgets import QApplication

    from anvil.dialogs.whats_new_dialog import WhatsNewDialog

    app = QApplication.instance() or QApplication([])
    return app, WhatsNewDialog(None, "9.9.9", mit_2_0)


def test_dialog_ist_quer_und_zeigt_version_im_balken():
    from PySide6.QtWidgets import QLabel

    _app, dlg = _dialog()
    assert dlg.objectName() == "whatsNewDialog"
    assert dlg.width() > dlg.height()
    assert dlg.findChild(QLabel, "whatsNewVersion").text() == "9.9.9"
    dlg.deleteLater()


def test_dialog_zeigt_jeden_punkt_und_maskiert_nichts():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel, QScrollArea

    from anvil.core.translator import tr

    _app, dlg = _dialog()
    flaeche = dlg.findChild(QScrollArea, "whatsNewScroll")
    label = flaeche.findChildren(QLabel)
    texte = [x.text() for x in label]
    for _titel, punkte in parse_items(tr("whats_new.items")):
        for name, beschreibung in punkte:
            assert no_lonely_marks(name) in texte
            assert no_lonely_marks(beschreibung) in texte
    # Spitze Klammern in Texten bleiben Text
    assert all(x.textFormat() == Qt.TextFormat.PlainText for x in label)
    dlg.deleteLater()


@pytest.mark.parametrize("lang", SPRACHEN)
@pytest.mark.parametrize("mit_2_0", [False, True])
def test_kein_text_abgeschnitten(lang, mit_2_0):
    from PySide6.QtWidgets import QLabel

    from anvil.core.translator import Translator

    t = Translator.instance()
    vorher = t.current_language
    t.load(lang)
    try:
        app, dlg = _dialog(mit_2_0)
        dlg.show()
        app.processEvents()
        for x in dlg.findChildren(QLabel):
            hoehe = x.heightForWidth(x.width()) if x.wordWrap() else x.sizeHint().height()
            assert x.height() >= hoehe, x.text()
            assert x.width() >= x.minimumSizeHint().width(), x.text()
        dlg.close()
        dlg.deleteLater()
    finally:
        t.load(vorher)
