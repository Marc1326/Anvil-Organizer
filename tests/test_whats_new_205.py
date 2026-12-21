"""„Was ist neu“ für 2.0.5: neue Punkte, darunter 2.0 nur für Umsteiger von 1.x."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from anvil.core.whats_new import NOTES_ID, is_due, notes_2_0_due, parse_items

LOCALES = Path(__file__).resolve().parent.parent / "anvil" / "locales"
SPRACHEN = ["de", "en", "es", "fr", "it", "pt", "ru"]


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_neue_kennung():
    assert NOTES_ID == "2.0.5"
    # Wer 2.0.0/2.0.1 hat und die 2.0-Notizen sah, bekommt das Fenster
    assert is_due("2.0.1", "2.0.5", True, notes_seen="2.0.0")
    # 2.0.2 gab es nur auf beta: wer die Notizen dort sah, bekommt die neuen trotzdem
    assert is_due("2.0.1", "2.0.5", True, notes_seen="2.0.2")
    assert not is_due("2.0.5", "2.0.5", True, notes_seen="2.0.5")


@pytest.mark.parametrize("zuletzt, gesehen, erwartet", [
    ("1.9.1", "", True),          # Umsteiger von 1.x
    ("", "", True),               # alte Version ohne gemerkte Nummer
    ("2.0.1", "2.0.0", False),    # hat 2.0 schon gesehen
    ("2.0.0", "", False),         # war schon auf 2.0
    ("1.9.1", "2.0.0", False),    # gesehen ist gesehen
])
def test_2_0_block_nur_fuer_umsteiger(zuletzt, gesehen, erwartet):
    assert notes_2_0_due(zuletzt, gesehen) is erwartet


@pytest.mark.parametrize("sprache", SPRACHEN)
def test_texte_in_allen_sprachen(sprache):
    w = json.loads((LOCALES / f"{sprache}.json").read_text(encoding="utf-8"))["whats_new"]
    neu, alt = parse_items(w["items"]), parse_items(w["items_2_0"])
    assert len(neu) == 6 and all(punkte for _t, punkte in neu)
    assert len(alt) == 6
    assert "2.0" in w["title_2_0"]
    assert w["items"] != w["items_2_0"]


def test_gleich_viele_punkte_in_allen_sprachen():
    def form(sprache):
        w = json.loads((LOCALES / f"{sprache}.json").read_text(encoding="utf-8"))["whats_new"]
        return [len(p) for _t, p in parse_items(w["items"])]
    assert len({tuple(form(s)) for s in SPRACHEN}) == 1


@pytest.mark.parametrize("mit_2_0", [False, True])
def test_fenster_zeigt_2_0_nur_wenn_verlangt(app, mit_2_0):
    from anvil.core.translator import Translator, tr
    from anvil.dialogs.whats_new_dialog import WhatsNewDialog
    t = Translator.instance()
    vorher = t.current_language
    t.load("de")
    try:
        dlg = WhatsNewDialog(None, "2.0.5", mit_2_0)
        text = dlg._punkte.text()
        assert "Kleiderschrank" in text
        assert (tr("whats_new.title_2_0") in text) is mit_2_0
        assert ("AudioXL" in text) is mit_2_0
        dlg.close()
    finally:
        t.load(vorher)
