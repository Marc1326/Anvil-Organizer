"""Konstanten und kleine Hilfen der Mod-Liste."""

from pathlib import Path

from PySide6.QtCore import QSettings

from anvil.models.mod_list_model import (
    COL_CHECK,
    COL_NAME,
    COL_CONFLICTS,
    COL_MARKERS,
    COL_CATEGORY,
    COL_VERSION,
    COL_PRIORITY,
    COL_INSTALLED_AT,
    COL_SIZE,
    COL_DOWNLOAD_DATE,
    COL_ARCHIVE_SIZE,
    COL_ALSO_IN,
)


# Standard-Balkenfarbe für Separatoren ohne eigene Farbe (Handoff: Violett)
_SEP_BAR_DEFAULT = "#6f63b8"

# Hoehe der Leisten unter der Mod-Liste. Hoeher als der Standard, damit
# Text und Schalter nicht am Rand kleben.
_SECTION_BAR_HEIGHT = 34

# So hoch bleibt die Mod-Liste immer -- beim Ziehen, Aufklappen und
# Verkleinern des Fensters (Mindesthoehe im Splitter).
_MOD_LIST_MIN = 120

# So hoch geht ein Bereich per Klick auf, solange keine gezogene Hoehe
# gemerkt ist.
_SECTION_OPEN_HEIGHT = 220

# Erscheint ein offener Bereich zum ersten Mal (Programmstart, Einblenden),
# bekommt er nur so viel -- ein paar Zeilen, die Mod-Liste bleibt vorn.
_SECTION_AUTO_HEIGHT = 130

# Leiste (34) + Spaltenkopf (20-22) + eine Zeile (bis 32). Bei dieser
# Hoehe oder weniger ist im Bereich keine Zeile zu sehen: die Liste wird
# ausgeblendet, und offen lassen ihn weder Klick noch Ziehen.
_TREE_MIN_VISIBLE = 90

# Stabile Namen fuer die Einstellungen -- Spaltennummern koennen sich aendern.
_COLUMN_KEYS = {
    COL_NAME: "name",
    COL_CONFLICTS: "conflicts",
    COL_MARKERS: "markers",
    COL_CATEGORY: "category",
    COL_VERSION: "version",
    COL_PRIORITY: "priority",
    COL_INSTALLED_AT: "installed_at",
    COL_SIZE: "size",
    COL_DOWNLOAD_DATE: "download_date",
    COL_ARCHIVE_SIZE: "archive_size",
    COL_ALSO_IN: "also_in",
}
_KEY_COLUMNS = {key: col for col, key in _COLUMN_KEYS.items()}
_COLUMN_TITLES = {
    COL_NAME: "label.header_mod_name",
    COL_CONFLICTS: "label.header_conflicts",
    COL_MARKERS: "label.header_markers",
    COL_CATEGORY: "label.header_category",
    COL_VERSION: "label.header_version",
    COL_PRIORITY: "label.header_priority",
    COL_INSTALLED_AT: "label.header_installed_at",
    COL_SIZE: "label.header_mod_size",
    COL_DOWNLOAD_DATE: "label.header_download_date",
    COL_ARCHIVE_SIZE: "label.header_archive_size",
    COL_ALSO_IN: "label.header_also_in",
}
_DEFAULT_WIDTHS = {
    COL_NAME: 300,
    COL_CONFLICTS: 80,
    COL_MARKERS: 80,
    COL_CATEGORY: 100,
    COL_VERSION: 80,
    # Titel + Sortierpfeil brauchen in allen Sprachen etwa 90 px
    COL_PRIORITY: 90,
    COL_INSTALLED_AT: 130,
    COL_SIZE: 80,
    COL_DOWNLOAD_DATE: 130,
    COL_ARCHIVE_SIZE: 90,
    COL_ALSO_IN: 170,
}
# Ohne Priorität gäbe es keinen Weg zurück in die Ordnung, in der man ziehen kann.
_NOT_HIDEABLE = {COL_CHECK, COL_NAME, COL_PRIORITY}
_EXTRA_COLUMNS = (COL_INSTALLED_AT, COL_SIZE, COL_DOWNLOAD_DATE, COL_ARCHIVE_SIZE,
                  COL_ALSO_IN)
# Nur da, wo eine Mod in mehreren Profilen liegen kann (Cyberpunk, getrennte
# Profile, nicht in Default) -- dort von Anfang an sichtbar
_ALSO_IN_DEFAULT_VISIBLE = True
# Breitester Wert, den die Zusatzspalten anzeigen -- er soll ganz hineinpassen
_SAMPLE_VALUES = {
    COL_INSTALLED_AT: "2026-09-14 21:27",
    COL_SIZE: "1023.99 MB",
    COL_DOWNLOAD_DATE: "2026-09-14 21:27",
    COL_ARCHIVE_SIZE: "1023.99 MB",
    COL_ALSO_IN: "Vanilla 120 · EBB 45",
}


def _view_settings() -> QSettings:
    path = str(Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf")
    return QSettings(path, QSettings.Format.IniFormat)


def _check_col_width(with_grip: bool = True) -> int:
    """Breite der Schalter-Spalte (Schalter + optionaler Griff)."""
    return 62 if with_grip else 46
