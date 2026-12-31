"""Fenster „Was ist neu“: einmal nach einem Update.

Der Text steht in den Sprachdateien (``whats_new.items``). Wer ihn fuer ein
Release neu schreibt, setzt auch ``NOTES_ID`` neu. Bleibt die Kennung gleich,
geht das Fenster nach dem Update nicht auf -- lieber kein Fenster als eines
mit den Neuerungen vom letzten Mal.

Aufbau des Textes, eine Zeile je Eintrag::

    # Gruppe
    - Name | kurze Beschreibung
    - Punkt ohne Namen
"""

from __future__ import annotations

from itertools import combinations

NOTES_ID = "2.1.5"
# Wer von vor 2.0 kommt, sieht darunter auch die Neuerungen von 2.0
# (``whats_new.items_2_0``) -- sonst gingen die großen Änderungen verloren.
NOTES_ID_2_0 = "2.0.0"
SETTINGS_KEY = "General/last_seen_version"
NOTES_KEY = "General/last_seen_notes"
CHANGELOG_URL = "https://github.com/Marc1326/Anvil-Organizer/blob/main/CHANGELOG.md"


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


def notes_2_0_due(last_seen: str, notes_seen: str = "") -> bool:
    """Auch die 2.0-Neuerungen zeigen? Nur wer sie noch nicht gesehen hat
    und von einer Version vor 2.0 kommt (oder von einer, die sich nichts merkte)."""
    if str(notes_seen or "") == NOTES_ID_2_0:
        return False
    zuletzt = str(last_seen or "").strip()
    return not zuletzt or _teile(zuletzt) < (2, 0, 0)


def parse_items(text: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """Text aus der Sprachdatei in Gruppen zerlegen.

    ``# Gruppe`` beginnt eine Gruppe, ``- Name | Beschreibung`` ist ein Punkt,
    ``- Text`` ein Punkt ohne Namen. Andere Zeilen (etwa ``• Text``) werden zu
    Punkten ohne Namen, damit nichts verloren geht. Leere ``#``/``-`` zählen nicht.
    """
    gruppen: list[tuple[str, list[tuple[str, str]]]] = []
    for zeile in str(text or "").splitlines():
        zeile = zeile.strip()
        if not zeile:
            continue
        if zeile.startswith("#"):
            titel = zeile.lstrip("#").strip()
            if titel:
                gruppen.append((titel, []))
            continue
        if zeile.startswith("-"):
            zeile = zeile[1:].strip()
            name, trenner, beschreibung = zeile.partition("|")
            punkt = (name.strip(), beschreibung.strip()) if trenner else ("", zeile)
        else:
            punkt = ("", zeile.lstrip("•*").strip())
        if not any(punkt):
            continue
        if not gruppen:
            gruppen.append(("", []))
        gruppen[-1][1].append(punkt)
    return gruppen


def no_lonely_marks(text: str) -> str:
    """Satzzeichen mit Leerzeichen davor (… « » : ; —) nicht allein umbrechen."""
    text = text.replace("« ", "«\u00a0")
    for zeichen in ("…", "»", ":", ";", "—"):
        text = text.replace(" " + zeichen, "\u00a0" + zeichen)
    return text


def split_columns(gruppen: list, anzahl: int = 3) -> list[list]:
    """Gruppen in ihrer Reihenfolge so auf Spalten verteilen, dass die längste
    Spalte möglichst kurz wird."""
    def hoehe(spalte) -> int:
        # In Zeilen geschätzt: Überschrift 2, Name 1, Beschreibung je 40 Zeichen
        return sum(2 + sum(bool(name) + 1 + len(text) // 40 for name, text in punkte)
                   for _titel, punkte in spalte)

    anzahl = min(anzahl, len(gruppen))
    if anzahl < 1:
        return []
    beste = None
    for schnitte in combinations(range(1, len(gruppen)), anzahl - 1):
        grenzen = (0, *schnitte, len(gruppen))
        spalten = [gruppen[a:b] for a, b in zip(grenzen, grenzen[1:])]
        hoehen = [hoehe(s) for s in spalten]
        wert = (max(hoehen), -min(hoehen))
        if beste is None or wert < beste[0]:
            beste = (wert, spalten)
    return beste[1]
