"""Spalten, Rollen und MIME-Typ des Mod-Listen-Modells."""

from PySide6.QtCore import Qt


COL_CHECK, COL_NAME, COL_CONFLICTS, COL_MARKERS, COL_CATEGORY, COL_VERSION, COL_PRIORITY = range(7)
# Zusatzspalten haengen hinten an, damit die Nummern oben stabil bleiben.
COL_INSTALLED_AT, COL_SIZE, COL_DOWNLOAD_DATE, COL_ARCHIVE_SIZE = range(7, 11)
# Weitere Profile derselben Mod samt Priorität dort (nur Cyberpunk)
COL_ALSO_IN = 11
COL_COUNT = 12
HEADERS = ["", "Mod Name", "Konflikte", "Markierungen", "Kategorie", "Version", "Priorität",
           "Installiert am", "Größe", "Download-Datum", "Archivgröße", "Auch in"]
MIME_MOD_ROWS = "application/x-anvil-mod-rows"

# Custom roles
ROLE_IS_SEPARATOR = Qt.ItemDataRole.UserRole + 1
ROLE_FOLDER_NAME = Qt.ItemDataRole.UserRole + 2
ROLE_IS_COLLAPSED = Qt.ItemDataRole.UserRole + 3  # Whether separator is collapsed (set by view)
ROLE_SEP_COLOR = Qt.ItemDataRole.UserRole + 4     # Separator color string (hex, e.g. "#FF0000")
ROLE_IS_DATA_OVERRIDE = Qt.ItemDataRole.UserRole + 5  # True for BG3 data-override mods (always active)
ROLE_GROUP_NAME = Qt.ItemDataRole.UserRole + 6    # Group name this mod belongs to (str)
ROLE_IS_GROUP_HEAD = Qt.ItemDataRole.UserRole + 7 # True if mod is the first member of its group
ROLE_CONFLICT_TYPE = Qt.ItemDataRole.UserRole + 8 # 'win' | 'lose' | 'both' | '' (für Badge-Delegate)
ROLE_SORT_VALUE = Qt.ItemDataRole.UserRole + 9    # (hat_wert, wert) wie sort_value()
ROLE_ALSO_IN = Qt.ItemDataRole.UserRole + 10      # ((profil, prioritaet, an), ...) fuer „Auch in“
ROLE_IS_SUBSEPARATOR = Qt.ItemDataRole.UserRole + 11  # Unter-Trenner
ROLE_SUB_PARENT = Qt.ItemDataRole.UserRole + 12   # Ordner des Unter-Trenners ueber der Zeile ("" = keiner)

_CONFLICT_RANK = {"win": 0, "both": 1, "lose": 2}
_SIZE_COLUMNS = (COL_SIZE, COL_ARCHIVE_SIZE)

# Köpfe der Körper-Ansicht: Zeilen wie Trenner, die Bereiche begrenzen
BODY_HEAD = "__koerper_kopf_separator"
REST_HEAD = "__default_kopf_separator"
