"""Fenster „Was ist neu“: Gruppen, fette Namen, größere Schrift."""

import json
from pathlib import Path

import pytest

from anvil.core.whats_new import items_html, parse_items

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


def test_html_gruppe_und_name_fett_beschreibung_darunter():
    html = items_html("# Profile\n- Profile trennen | Nur eigene Mods.")
    assert "<big><b>Profile</b></big>" in html
    assert "<b>Profile trennen</b><br>Nur eigene Mods." in html


def test_html_maskiert_sonderzeichen():
    html = items_html("# A < B\n- X & Y | <script>")
    assert "<script>" not in html
    assert "A &lt; B" in html and "X &amp; Y" in html


@pytest.mark.parametrize("lang", SPRACHEN)
def test_jede_sprache_hat_gruppen_mit_namen(lang):
    gruppen = parse_items(_items(lang))
    assert len(gruppen) >= 4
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


def test_auslassung_bricht_nicht_allein_um():
    html = items_html("# G\n- Updates | „Alle Updates holen …“ holt alle.")
    assert "holen\u00a0…" in html


def test_franzoesische_anfuehrungszeichen_bleiben_beim_wort():
    html = items_html("# G\n- N | la mise à jour, « Récupérer toutes »")
    assert "«\u00a0Récupérer" in html and "toutes\u00a0»" in html


def test_satzzeichen_stehen_nicht_allein_am_zeilenanfang():
    html = items_html("# G\n- N | ReShade : onglet ; verrouillés — все сразу.")
    assert "ReShade\u00a0:" in html and "onglet\u00a0;" in html and "verrouillés\u00a0—" in html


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
            assert label.font().pixelSize() == 14, (design, label.text()[:30])
        dlg.deleteLater()
    finally:
        app.setStyleSheet(vorher)
        layout_mode.set_active_layout(layout_mode.LAYOUT_CLASSIC)


def test_dialog_zeigt_rich_text_mit_scrollen():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QScrollArea

    from anvil.core.translator import tr
    from anvil.dialogs.whats_new_dialog import WhatsNewDialog

    _app = QApplication.instance() or QApplication([])  # noqa: F841
    dlg = WhatsNewDialog(None, "9.9.9")
    assert dlg.objectName() == "whatsNewDialog"
    assert dlg._punkte.textFormat() == Qt.TextFormat.RichText
    assert dlg._punkte.text() == items_html(tr("whats_new.items"))
    assert "<b>" in dlg._punkte.text()
    assert isinstance(dlg._punkte.parent().parent(), QScrollArea)
    dlg.deleteLater()
