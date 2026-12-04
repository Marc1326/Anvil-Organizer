"""Framework-Zeilen sind flach wie die Mod-Liste -- gesperrt zeigt das Glas über
der ganzen Liste, nicht jede Zeile (Marc 04.12.2026)."""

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
def test_zeilen_flach_ohne_eigenes_schloss(app, design):
    v = _liste(app, design)
    baum = v._fw_tree
    assert [baum.topLevelItem(i).text(1) for i in range(2)] == ["RED4ext", "Codeware"]
    baum.clearSelection()
    baum.setCurrentItem(None)
    app.processEvents()
    bild = baum.viewport().grab().toImage()
    def rechts(zeile):
        r = baum.visualItemRect(baum.topLevelItem(zeile))
        return {bild.pixel(x, y) for x in range(r.right() - 22, r.right() - 6)
                for y in range(r.top() + 1, r.bottom())}
    # Kein Schloss, kein Verlauf: rechts ist jede Zeile eine einzige Farbe,
    # gesperrt wie frei (die Zeilen wechseln sich nur in der Grundfarbe ab)
    assert len(rechts(0)) == 1
    assert len(rechts(1)) == 1
    v.deleteLater()
