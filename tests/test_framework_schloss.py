"""Gesperrte Frameworks: Glas + gezeichnetes Schloss statt Emoji (Marc 01.12.2026)."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _liste(app, design):
    from anvil.styles import dark_theme
    from anvil.widgets.mod_list import ModListView
    dark_theme.apply_theme(app, design)
    v = ModListView()
    v.load_frameworks([
        {"name": "RED4ext", "description": "x", "version": "1", "installed": True, "locked": True},
        {"name": "Codeware", "description": "x", "version": "1", "installed": True, "locked": False},
    ])
    v._fw_tree.setFixedSize(500, 120)
    v.show()
    app.processEvents()
    return v


@pytest.mark.parametrize("design", ["Anvil Cyberpunk", "Anvil Dunkel", "Anvil Hell"])
def test_kein_emoji_und_schloss_nur_bei_gesperrten(app, design):
    v = _liste(app, design)
    baum = v._fw_tree
    assert [baum.topLevelItem(i).text(1) for i in range(2)] == ["RED4ext", "Codeware"]
    bild = baum.viewport().grab().toImage()
    def rechts(zeile):
        r = baum.visualItemRect(baum.topLevelItem(zeile))
        return {bild.pixel(x, r.center().y()) for x in range(r.right() - 22, r.right() - 6)}
    # Gesperrt: am Zeilenende ist das Schloss zu sehen, offen bleibt es leer
    assert len(rechts(0)) > 1
    assert len(rechts(1)) == 1
    v.deleteLater()
