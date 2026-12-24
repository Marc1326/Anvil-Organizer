"""Menüs: kein Strich unter den Einträgen, einer zwischen den Gruppen -- in jedem Design."""

import re
from pathlib import Path

from anvil.styles import dark_theme as dt


def _block(qss: str, selector: str) -> str:
    m = re.search(rf"{re.escape(selector)}\s*\{{([^}}]*)\}}", qss)
    return m.group(1) if m else ""


def test_only_groups_have_a_line_in_every_theme():
    for name in dt.MODERN_THEMES:
        qss = dt.load_theme(name)
        assert "border-bottom" not in _block(qss, "QMenu::item"), name
        assert "height: 3px" in _block(qss, "QMenu::separator"), name


def test_move_menu_adds_no_own_lines():
    src = Path("anvil/_mainwindow/move_menu.py").read_text(encoding="utf-8")
    assert "addSeparator" not in src
