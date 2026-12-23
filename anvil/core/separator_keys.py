"""Trenner mit Rolle in der Instanz-Konfiguration (Preset- und Auffang-Trenner)."""

from __future__ import annotations

PRESET_KEY = "preset_separator"
CATCH_ALL_KEY = "catchall_separator"


def follow_rename(data: dict, old: str, new: str) -> bool:
    """Trenner *old* heißt jetzt *new*: der Preset-Trenner folgt, der
    Auffang-Trenner gibt seine Rolle ab (umbenannt ist er ein normaler
    Trenner). Ändert *data*; True, wenn sich etwas geändert hat."""
    geaendert = False
    if str(data.get(CATCH_ALL_KEY, "")) == old:
        # Leeren statt entfernen: save_instance() löscht keine Schlüssel
        data[CATCH_ALL_KEY] = ""
        geaendert = True
    if str(data.get(PRESET_KEY, "")) == old:
        data[PRESET_KEY] = new
        geaendert = True
    return geaendert
