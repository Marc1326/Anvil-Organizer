"""Welcher Aufbau des Hauptfensters zu welchem Design gehört.

Anvil Dunkel und Anvil Hell behalten den gewohnten Aufbau (Menüleiste,
Profil-Reiter, Spiel-Seitenleiste rechts). Anvil Cyberpunk und Anvil
Cyber-Red haben den Aufbau mit Kästen (Profil-Karten, Mod-Details rechts). Die Farben wechseln live,
der Aufbau nur beim Start.
"""

from __future__ import annotations

LAYOUT_CLASSIC = "classic"
LAYOUT_BOXES = "boxes"

# Gilt, bis das Hauptfenster den Aufbau beim Start festlegt
_active = LAYOUT_CLASSIC


def layout_for_theme(theme: str) -> str:
    from anvil.styles.dark_theme import BOX_THEMES
    return LAYOUT_BOXES if theme in BOX_THEMES else LAYOUT_CLASSIC


def set_active_layout(layout: str) -> None:
    global _active
    _active = LAYOUT_BOXES if layout == LAYOUT_BOXES else LAYOUT_CLASSIC


def active_layout() -> str:
    return _active


def boxes_active() -> bool:
    return _active == LAYOUT_BOXES
