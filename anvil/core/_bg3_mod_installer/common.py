"""Gemeinsame Konstanten des BG3-Installers."""

from __future__ import annotations

from anvil.plugins.games.bg3_mod_handler import GUSTAV_UUID, GUSTAVX_UUID

# UUIDs to hide from the user
_HIDDEN_UUIDS = {GUSTAV_UUID.lower(), GUSTAVX_UUID.lower()}

# Mod types
MOD_TYPE_PAK = "pak"
MOD_TYPE_FRAMEWORK = "framework"
MOD_TYPE_DATA_OVERRIDE = "data_override"
