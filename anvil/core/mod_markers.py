"""Eigene Markierungen für Mods: ein Symbol in der Spalte „Markierungen“.

Gespeichert in der meta.ini der Mod (``[General] marker = …``), damit sie
in allen Profilen gilt und mit der Mod umzieht.
"""

from __future__ import annotations

META_KEY = "marker"

# Reihenfolge = Reihenfolge im Menue und beim Sortieren
MARKERS = ("translation", "flag", "star", "warning")


def parse_marker(raw) -> str:
    """Wert aus der meta.ini -> bekannte Markierung oder ""."""
    wert = str(raw or "").strip().lower()
    return wert if wert in MARKERS else ""


def label_key(marker: str) -> str:
    """tr()-Schluessel fuer den Namen einer Markierung."""
    return f"context.marker_{marker}"
