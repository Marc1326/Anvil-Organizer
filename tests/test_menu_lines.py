"""Menüs: Strich unter jedem Eintrag kommt aus dem Design, in allen drei Designs."""

import re
from pathlib import Path

from anvil.styles import dark_theme as dt


def _block(qss: str, selector: str) -> str:
    m = re.search(rf"{re.escape(selector)}\s*\{{([^}}]*)\}}", qss)
    return m.group(1) if m else ""


def test_every_menu_item_has_a_line_in_every_theme():
    for name in dt.MODERN_THEMES:
        qss = dt.load_theme(name)
        assert "border-bottom: 1px solid" in _block(qss, "QMenu::item"), name
        assert "height: 2px" in _block(qss, "QMenu::separator"), name


def test_move_menu_adds_no_own_lines():
    src = Path("anvil/_mainwindow/move_menu.py").read_text(encoding="utf-8")
    assert "addSeparator" not in src
