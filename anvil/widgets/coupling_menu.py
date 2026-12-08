"""Rechtsklick an Default: „Koppeln mit …“ / „Kopplung lösen“.

Gemeinsam für die Profilleiste und die Profil-Karten.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QMenu, QWidget

from anvil.core.translator import tr

# So breit darf der Name hinter dem Pfeil werden, der Rest wird „…“
NAME_WIDTH = 120


def elide(name: str, widget: QWidget, width: int = NAME_WIDTH) -> str:
    """Langen Profilnamen kürzen, endet dann mit „…“."""
    return QFontMetrics(widget.font()).elidedText(name, Qt.TextElideMode.ElideRight, width)


def coupling_label(name: str, widget: QWidget) -> str:
    return tr("profile.coupled_to", name=elide(name, widget)) if name else ""


def add_coupling_actions(menu: QMenu, target: str, choices: list[str]) -> dict:
    """Einträge anhängen; liefert {Aktion: Profilname} (leer = lösen)."""
    aktionen: dict = {}
    sub = menu.addMenu(tr("profile.couple_with"))
    sub.setEnabled(bool(choices))
    for name in choices:
        act = sub.addAction(name.replace("&", "&&"))
        act.setCheckable(True)
        act.setChecked(name == target)
        aktionen[act] = name
    if target:
        aktionen[menu.addAction(tr("profile.uncouple"))] = ""
    return aktionen
