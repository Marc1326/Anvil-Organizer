"""Fenster „Neue Kleidung – wohin?“: kurzer Text, Mod-Name fett und als Nexus-Link."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _fenster(pages):
    from anvil.dialogs.wardrobe_ask_dialog import WardrobeAskDialog
    return WardrobeAskDialog(None, [("Diva <Outfit>", "scripts", "Oberteile", False, set()),
                                    ("Ohne Seite", "body", "Oberteile", True, set())],
                             [("Oberteile", "Oberteile")], [("ebb", "EBB")], pages=pages)


def test_name_ist_fetter_link_zur_nexus_seite(app):
    import anvil.dialogs.wardrobe_addon_dialog as D
    geoeffnet = []
    alt = D.host_open_url
    D.host_open_url = lambda url, parent=None: geoeffnet.append(url) or True
    try:
        dlg = _fenster({"Diva <Outfit>": "https://www.nexusmods.com/cyberpunk2077/mods/33120"})
        mit, ohne = dlg._namen["Diva <Outfit>"], dlg._namen["Ohne Seite"]
        assert mit.text() == ('<a href="https://www.nexusmods.com/cyberpunk2077/mods/33120">'
                              '<b>Diva &lt;Outfit&gt;</b></a>')
        mit.linkActivated.emit("https://www.nexusmods.com/cyberpunk2077/mods/33120")
        assert geoeffnet == ["https://www.nexusmods.com/cyberpunk2077/mods/33120"]
        # Ohne Seite: kein Link, aber fett und in der Linkfarbe
        from PySide6.QtGui import QPalette
        farbe = ohne.palette().color(QPalette.ColorRole.Link).name()
        assert ohne.text() == f'<b><span style="color:{farbe}">Ohne Seite</span></b>'
        for lab in (mit, ohne):
            assert lab.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
        dlg.deleteLater()
    finally:
        D.host_open_url = alt


def test_wenig_text_und_keine_kopplung(app):
    from anvil.core.translator import Translator
    t = Translator.instance()
    vorher = t.current_language
    t.load("de")
    try:
        dlg = _fenster({})
        namen = set(dlg._namen.values())
        texte = [lab.text() for lab in dlg.findChildren(QLabel) if lab not in namen]
        hinweise = [x for x in texte if len(x) > 60]
        # Kopf + ein kurzer Hinweis, kein langer Absatz über Kopplung oder Abbrechen
        assert len(hinweise) == 2 and all(len(x) < 120 for x in hinweise), hinweise
        assert not any("gekoppelt" in x for x in texte)
        dlg.deleteLater()
    finally:
        t.load(vorher)


def test_eine_mod_einzahl_und_hinweis_ohne_haupt_profil(app):
    from anvil.core.translator import Translator, tr
    from anvil.dialogs.wardrobe_ask_dialog import WardrobeAskDialog
    t = Translator.instance()
    vorher = t.current_language
    t.load("de")
    try:
        dlg = WardrobeAskDialog(None, [("Top", "body", "Oberteile", True, set())],
                                [("Oberteile", "Oberteile")], [("ebb", "EBB")],
                                note=tr("wardrobe.ask_note_coupled"))
        texte = [lab.text() for lab in dlg.findChildren(QLabel)]
        assert tr("wardrobe.ask_header_one") in texte
        assert not any("1 neuen Mods" in x for x in texte)
        # Ohne Haupt-Profil sagt der Hinweis, wohin unbekannte Kleidung kommt
        assert tr("wardrobe.ask_note_coupled") in texte and tr("wardrobe.ask_note") not in texte
        dlg.deleteLater()
    finally:
        t.load(vorher)
