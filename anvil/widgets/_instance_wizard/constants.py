"""Instanz-Wizard: Seitennummern und Spiel-Varianten."""

from __future__ import annotations

# Page indices
PAGE_INTRO = 0
PAGE_TYPE = 1
PAGE_GAME = 2
PAGE_VARIANTS = 3
PAGE_NAME = 4
PAGE_PROFILE = 5
PAGE_PATHS = 6
PAGE_CONFIRM = 7

# Game variants - games with multiple editions
GAME_VARIANTS = {
    "skyrimse": ["Special Edition", "VR"],
    "skyrimvr": ["Special Edition", "VR"],
    "skyrim": ["Legendary Edition", "Special Edition", "VR"],
    "fallout4": ["Standard", "VR"],
    "fallout4vr": ["Standard", "VR"],
}
