"""Fenster „Was ist neu“: einmal nach einem Update.

Der Text steht in den Sprachdateien (``whats_new.items``). Wer ihn fuer ein
Release neu schreibt, setzt auch ``NOTES_ID`` neu. Bleibt die Kennung gleich,
geht das Fenster nach dem Update nicht auf -- lieber kein Fenster als eines
mit den Neuerungen vom letzten Mal.
"""

from __future__ import annotations

NOTES_ID = "2026-11-29"
SETTINGS_KEY = "General/last_seen_version"
NOTES_KEY = "General/last_seen_notes"
CHANGELOG_URL = "https://gitlab.com/Marc13261/anvil-organizer/-/blob/main/CHANGELOG.md"


def _teile(version: str) -> tuple[int, ...]:
    zahlen = []
    for teil in str(version).strip().lstrip("v").split("."):
        ziffern = "".join(z for z in teil if z.isdigit())
        zahlen.append(int(ziffern) if ziffern else 0)
    return tuple(zahlen)


def is_due(last_seen: str, current: str, has_instances: bool,
           notes_seen: str = "", notes_id: str = NOTES_ID) -> bool:
    """Soll das Fenster aufgehen?

    Nur nach einem Update und nur mit Text, den man noch nicht gesehen hat.
    Ohne gemerkte Version: Anvil lief schon, wenn es Instanzen gibt (ein
    Update von einer Version, die sich nichts merkte) -- bei einer frischen
    Installation gibt es nichts „Neues“.
    """
    if str(notes_seen or "") == notes_id:
        return False
    if not str(last_seen or "").strip():
        return has_instances
    return _teile(current) > _teile(last_seen)
