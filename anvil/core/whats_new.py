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

NOTES_ID = "2.0.5"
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


def _text(wert: str) -> str:
    # Satzzeichen mit Leerzeichen davor (… « » : ; —) nicht allein umbrechen
    from html import escape

    text = escape(wert).replace("« ", "«\u00a0")
    for zeichen in ("…", "»", ":", ";", "—"):
        text = text.replace(" " + zeichen, "\u00a0" + zeichen)
    return text


def items_html(text: str) -> str:
    """Gruppen als Rich-Text: Gruppe groß und fett, Name fett, darunter die Beschreibung."""
    teile = []
    for titel, punkte in parse_items(text):
        if titel:
            teile.append(f"<p style='margin-top:10px; margin-bottom:2px'><big><b>{_text(titel)}</b></big></p>")
        zeilen = []
        for name, beschreibung in punkte:
            if name:
                zeilen.append(f"<li style='margin-bottom:6px'><b>{_text(name)}</b><br>{_text(beschreibung)}</li>")
            else:
                zeilen.append(f"<li style='margin-bottom:6px'>{_text(beschreibung)}</li>")
        if zeilen:
            teile.append("<ul style='margin-top:0px; margin-bottom:0px'>" + "".join(zeilen) + "</ul>")
    return "".join(teile)


def title_html(titel: str) -> str:
    """Trennlinie und große Überschrift vor einem älteren Block."""
    return ("<hr><p style='margin-top:14px; margin-bottom:2px; font-size:23px'>"
            f"<b>{_text(titel)}</b></p>")
