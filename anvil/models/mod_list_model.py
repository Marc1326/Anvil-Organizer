"""QAbstractItemModel für Mod-Liste."""

from PySide6.QtCore import QAbstractItemModel, QModelIndex, Qt, QSize, Signal
from PySide6.QtGui import QColor, QBrush, QFont, QIcon

from anvil.core.mod_markers import MARKERS, label_key as marker_label_key
from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.models._mod_list_model.constants import (  # noqa: F401
    COL_ALSO_IN,
    COL_ARCHIVE_SIZE,
    COL_CATEGORY,
    COL_CHECK,
    COL_CONFLICTS,
    COL_COUNT,
    COL_DOWNLOAD_DATE,
    COL_INSTALLED_AT,
    COL_MARKERS,
    COL_NAME,
    COL_PRIORITY,
    COL_SIZE,
    COL_VERSION,
    _CONFLICT_RANK,
    HEADERS,
    MIME_MOD_ROWS,
    ROLE_CONFLICT_TYPE,
    ROLE_FOLDER_NAME,
    ROLE_GROUP_NAME,
    ROLE_IS_COLLAPSED,
    ROLE_IS_DATA_OVERRIDE,
    ROLE_IS_GROUP_HEAD,
    ROLE_IS_SEPARATOR,
    ROLE_SEP_COLOR,
    ROLE_ALSO_IN,
    ROLE_IS_SUBSEPARATOR,
    ROLE_SUB_PARENT,
    ROLE_SORT_VALUE,
    _SIZE_COLUMNS,
)
from anvil.models._mod_list_model.rows import (  # noqa: F401
    _CONFLICT_ICONS,
    _format_size,
    _format_timestamp,
    _get_conflict_icon,
    _get_marker_icon,
    _ICON_DIR,
    mod_entry_to_row,
    update_info,
    ModRow,
    _tinted,
    _version_key,
)
from anvil.models._mod_list_model.drag_drop import _DragDropMixin

_MONO_FONT: QFont | None = None


def _also_in_text(also) -> str:
    """„EBB 45 · Vanilla 120“ -- andere Profile mit der Prioritaet dort."""
    return " · ".join(f"{profil} {platz}" for profil, platz, _an in also)


def _shared_color() -> str:
    """Farbe fuer aus Default Geteiltes: Zweitfarbe des Themes, sonst Akzent."""
    return theme_color("accent2", "") or theme_color("accent", "#5b8def")


def _mono_font() -> QFont:
    global _MONO_FONT
    if _MONO_FONT is None:
        _MONO_FONT = QFont("monospace")
        _MONO_FONT.setStyleHint(QFont.StyleHint.TypeWriter)
    return _MONO_FONT


_UPDATE_ICON: QIcon | None = None


def _update_icon() -> QIcon:
    global _UPDATE_ICON
    if _UPDATE_ICON is None:
        from anvil.core.resource_path import get_anvil_base
        _UPDATE_ICON = QIcon.fromTheme(
            "software-update-available",
            QIcon(str(get_anvil_base() / "styles" / "icons" / "refresh.svg")))
    return _UPDATE_ICON


_GAME_WAIT_ICON: QIcon | None = None


def _game_wait_icon() -> QIcon:
    global _GAME_WAIT_ICON
    if _GAME_WAIT_ICON is None:
        from anvil.core.resource_path import get_anvil_base
        _GAME_WAIT_ICON = QIcon(str(get_anvil_base() / "styles" / "icons" / "game_wait.svg"))
    return _GAME_WAIT_ICON


def _game_wait_tooltip(r) -> str:
    bereit = getattr(r, "game_wait_ready", "")
    if bereit == "update":
        return tr("gamepatch.wait_tip_ready", version=r.game_wait)
    if bereit == "installed":
        return tr("gamepatch.wait_tip_installed", version=r.game_wait)
    schluessel = ("gamepatch.wait_tip_script" if getattr(r, "game_wait_reason", "") == "script"
                  else "gamepatch.wait_tip_dll")
    return tr(schluessel, version=r.game_wait)


def _update_tooltip(info: tuple) -> str:
    if info[0] == "version":
        return tr("tooltip.update_newer_version", current=info[1], newest=info[2])
    if info[0] == "old":
        return tr("tooltip.update_file_old", current=info[1], newest=info[2])
    datum = _format_timestamp(info[1])[:10]
    return tr("tooltip.update_changed_on_nexus", date=datum)


class ModListModel(_DragDropMixin, QAbstractItemModel):
    mod_toggled = Signal(int, bool)   # (source_row, enabled)
    mods_reordered = Signal()         # after drag & drop

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[ModRow] = []
        self._drop_in_progress = False
        # Trenner fallen nur zwischen Bloecke, nie mitten in fremde Mods
        # (BG3 speichert seine Bloecke anders, dort aus)
        self.whole_blocks = True
        self._category_manager = None  # Set by MainWindow
        self._load_order_plugin = None  # Set by MainWindow

        # ── Settings flags (set by mainwindow._apply_modlist_settings) ──
        self._conflicts_on_separator: bool = False    # Setting 5
        self._symbol_conflicts: bool = False           # Setting 7
        self._symbol_flags: bool = False               # Setting 8
        self._symbol_content: bool = False             # Setting 9
        self._symbol_version: bool = False             # Setting 10

        # ── Highlighting for "Konflikte VON Trenner" (Setting 6) ──
        self._highlighted_rows: set[int] = set()       # Source row indices to highlight

        # ── Conflict highlighting for selected mod ──
        self._conflict_win_rows: set[int] = set()       # Green (selected wins)
        self._conflict_lose_rows: set[int] = set()      # Red (selected loses)

        # ── Collapsed separators reference (set by view) ──
        self._collapsed_separators: set[str] = set()

        # Archivdaten aus dem Downloads-Scan: Name -> (Groesse, mtime).
        # Haengen am Modell, nicht an den Zeilen, und ueberleben set_mods.
        self._archive_by_file: dict = {}
        self._archive_by_mod: dict = {}

    def set_category_manager(self, manager) -> None:
        """Set CategoryManager reference for resolving category names."""
        self._category_manager = manager

    def set_highlighted_rows(self, rows: set[int]) -> None:
        """Set which source rows should be highlighted (Setting 6: conflicts from separator).

        Emits dataChanged for the full range so the view repaints.
        """
        old = self._highlighted_rows
        self._highlighted_rows = rows
        # Notify view about changed rows (union of old and new)
        changed = old | rows
        if changed and self._rows:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._rows) - 1, COL_COUNT - 1),
                [Qt.ItemDataRole.BackgroundRole],
            )

    def set_conflict_highlight(self, win_rows: set[int], lose_rows: set[int]) -> None:
        """Highlight conflict partners of the selected mod."""
        old = self._conflict_win_rows | self._conflict_lose_rows
        self._conflict_win_rows = win_rows
        self._conflict_lose_rows = lose_rows
        changed = old | win_rows | lose_rows
        if changed and self._rows:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._rows) - 1, COL_COUNT - 1),
                [Qt.ItemDataRole.BackgroundRole],
            )

    def set_archive_stats(self, by_file: dict, by_mod: dict) -> None:
        """Archivgroesse und -datum aus dem Downloads-Tab uebernehmen."""
        self._archive_by_file = dict(by_file or {})
        self._archive_by_mod = dict(by_mod or {})
        if self._rows:
            self.dataChanged.emit(
                self.index(0, COL_DOWNLOAD_DATE),
                self.index(len(self._rows) - 1, COL_ARCHIVE_SIZE),
                [Qt.ItemDataRole.DisplayRole],
            )

    def archive_info(self, r: ModRow):
        """(Groesse, mtime) des Archivs, aus dem die Mod stammt -- oder None."""
        if r.is_separator:
            return None
        info = None
        if r.archive_key:
            info = self._archive_by_file.get(r.archive_key)
        if info is None and r.folder_name:
            info = self._archive_by_mod.get(r.folder_name.casefold())
        return info

    def sort_value(self, row: int, col: int) -> tuple[bool, object]:
        """Sortierwert einer Zeile: (hat_wert, wert). Ohne Plattenzugriff."""
        if row < 0 or row >= len(self._rows):
            return False, None
        r = self._rows[row]
        if col == COL_NAME:
            return True, r.name.casefold()
        if col == COL_CONFLICTS:
            ctype = r.conflicts.get("type", "") if isinstance(r.conflicts, dict) else ""
            rang = _CONFLICT_RANK.get(ctype)
            return rang is not None, rang
        if col == COL_MARKERS:
            # Eigene Markierungen in Menue-Reihenfolge, „≡“ allein dahinter
            eigen = getattr(r, "marker", "")
            if eigen:
                return True, MARKERS.index(eigen)
            if r.markers and self._keep_names_wirkt():
                return True, len(MARKERS)
            return False, None
        if col == COL_CATEGORY:
            name = self._resolve_category_name(r.category)
            return bool(name), name.casefold()
        if col == COL_VERSION:
            if not r.version:
                return False, None
            return True, _version_key(r.version)
        if col == COL_PRIORITY:
            return True, row
        if col == COL_INSTALLED_AT:
            return bool(r.install_ts), r.install_ts
        if col == COL_SIZE:
            return not (r.is_separator or r.is_subseparator), r.total_size
        if col in (COL_DOWNLOAD_DATE, COL_ARCHIVE_SIZE):
            info = self.archive_info(r)
            if info is None:
                return False, None
            return True, info[1] if col == COL_DOWNLOAD_DATE else info[0]
        if col == COL_ALSO_IN:
            also = getattr(r, "also_in", ())
            return bool(also), (len(also), _also_in_text(also).casefold())
        return False, None

    @staticmethod
    def _is_head(r: ModRow) -> bool:
        """Trenner oder Unter-Trenner -- Zeilen ohne Schalter und ohne Dateien."""
        return r.is_separator or getattr(r, "is_subseparator", False)

    def _is_separator_collapsed(self, folder_name: str) -> bool:
        """Check if a separator is currently collapsed."""
        return folder_name in self._collapsed_separators

    def _get_separator_children(self, sep_row: int) -> list[int]:
        """Return list of source row indices that belong to the separator at sep_row.

        Uses child_count to limit the children — only the mods the user
        explicitly placed under this separator, not everything until the
        next separator.
        """
        head = self._rows[sep_row]
        children = []
        if head.is_subseparator:
            # Unter-Trenner: bis zum naechsten Trenner oder Unter-Trenner
            for i in range(sep_row + 1, len(self._rows)):
                if (self._rows[i].is_separator or self._rows[i].is_subseparator
                        or self._rows[i].is_foreign):
                    break
                children.append(i)
            return children
        limit = head.child_count
        for i in range(sep_row + 1, len(self._rows)):
            if self._rows[i].is_separator or len(children) >= limit:
                break
            children.append(i)
        return children

    def _block_insert_row(self, row: int) -> int:
        """Zeile „ans Ende“ eines (Unter-)Trenners. Beim Trenner vor seinen
        ersten Unter-Trenner -- Neues gehoert keinem Unterblock."""
        ende = row + 1
        for i in self._get_separator_children(row):
            if self._rows[i].is_subseparator and not self._rows[row].is_subseparator:
                break
            ende = i + 1
        return ende

    def _aggregate_separator_conflicts(self, sep_row: int) -> int:
        """Count total conflicts among children of separator at sep_row."""
        count = 0
        for child_row in self._get_separator_children(sep_row):
            r = self._rows[child_row]
            if isinstance(r.conflicts, dict) and r.conflicts.get("type", ""):
                count += 1
        return count

    def _any_child_has_conflicts(self, sep_row: int) -> bool:
        """Check if any child of separator has conflicts."""
        for child_row in self._get_separator_children(sep_row):
            r = self._rows[child_row]
            if isinstance(r.conflicts, dict) and r.conflicts.get("type", ""):
                return True
        return False

    def _any_child_has_markers(self, sep_row: int) -> bool:
        """Check if any child of separator has markers/flags."""
        for child_row in self._get_separator_children(sep_row):
            r = self._rows[child_row]
            if getattr(r, "marker", "") or (r.markers and self._keep_names_wirkt()):
                return True
        return False

    def _any_child_has_update(self, sep_row: int) -> bool:
        """Hat eine Mod unter dem Trenner ein Update auf Nexus?"""
        for child_row in self._get_separator_children(sep_row):
            if getattr(self._rows[child_row], "update_info", ()):
                return True
        return False

    def clear(self) -> None:
        """Remove all mods from the model."""
        self.beginResetModel()
        self._rows.clear()
        self.endResetModel()

    def set_mods(self, mods: list[ModRow]) -> None:
        """Replace all mods with *mods*."""
        self.beginResetModel()
        self._rows = list(mods)
        self._recalculate_child_counts()
        self.endResetModel()

    def _recalculate_child_counts(self) -> None:
        """Calculate child_count for each separator from current row positions."""
        last_sep_idx: int | None = None
        for i, row in enumerate(self._rows):
            if row.is_separator:
                if last_sep_idx is not None:
                    self._rows[last_sep_idx].child_count = i - last_sep_idx - 1
                last_sep_idx = i
        # Last separator: count remaining non-separator rows
        if last_sep_idx is not None:
            count = 0
            for j in range(last_sep_idx + 1, len(self._rows)):
                if not self._rows[j].is_separator and not self._rows[j].is_foreign:
                    count += 1
                else:
                    break
            self._rows[last_sep_idx].child_count = count
        self._recalculate_sub_parents()

    def _recalculate_sub_parents(self) -> None:
        """Jede Zeile merkt sich den Unter-Trenner ueber ihr (bis zum naechsten Trenner)."""
        sub = ""
        for row in self._rows:
            if row.is_separator:
                sub = ""
                row.sub_parent = ""
            elif row.is_subseparator:
                sub = row.folder_name
                row.sub_parent = ""
            else:
                row.sub_parent = sub

    def rowCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        return COL_COUNT

    def index(self, row, column, parent=QModelIndex()):
        if parent.isValid() or row < 0 or row >= len(self._rows):
            return QModelIndex()
        return self.createIndex(row, column)

    def parent(self, index):
        return QModelIndex()

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        r = self._rows[index.row()]
        c = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if c == COL_CHECK:
                return ""
            if c == COL_NAME:
                return r.name
            if c == COL_CONFLICTS:
                # Setting 5: Show aggregated conflict count on collapsed separators
                if self._is_head(r) and self._conflicts_on_separator and self._is_separator_collapsed(r.folder_name):
                    count = self._aggregate_separator_conflicts(index.row())
                    if count > 0:
                        return str(count)
                return ""  # Icon only, no text
            if c == COL_MARKERS:
                zeichen = r.markers if (r.markers and self._keep_names_wirkt()) else ""
                sprache = getattr(r, "lang_badge", "")
                return " ".join(t for t in (getattr(r, "wr_badge", ""), sprache, zeichen) if t)
            if c == COL_CATEGORY:
                return self._resolve_category_name(r.category)
            if c == COL_VERSION:
                return r.version
            if c == COL_PRIORITY:
                return str(r.priority)
            if c == COL_INSTALLED_AT:
                return _format_timestamp(r.install_ts) if r.install_ts else ""
            if c == COL_SIZE:
                return "" if self._is_head(r) else _format_size(r.total_size)
            if c in (COL_DOWNLOAD_DATE, COL_ARCHIVE_SIZE):
                info = self.archive_info(r)
                if info is None:
                    return ""
                if c == COL_DOWNLOAD_DATE:
                    return _format_timestamp(info[1])
                return _format_size(info[0])
            if c == COL_ALSO_IN:
                return _also_in_text(getattr(r, "also_in", ()))
        if role == Qt.ItemDataRole.DecorationRole:
            if c == COL_VERSION and getattr(r, "update_info", ()):
                return _update_icon()
            if c == COL_VERSION and getattr(r, "game_wait", ""):
                return _game_wait_icon()
            if c == COL_MARKERS and getattr(r, "marker", ""):
                return _get_marker_icon(r.marker)
            # Normal mod conflict icons
            if c == COL_CONFLICTS and not r.is_separator:
                if isinstance(r.conflicts, dict):
                    return _get_conflict_icon(r.conflicts.get("type", ""))
            # Separator symbol icons (only when collapsed)
            if self._is_head(r) and self._is_separator_collapsed(r.folder_name):
                row_idx = index.row()
                # Setting 5 + 7: Conflict symbol on separator
                if c == COL_CONFLICTS:
                    if (self._conflicts_on_separator or self._symbol_conflicts) and self._any_child_has_conflicts(row_idx):
                        return _get_conflict_icon("both")  # Generic warning icon
                # Setting 8: Flags/markers symbol on separator
                if c == COL_MARKERS and self._symbol_flags:
                    if self._any_child_has_markers(row_idx):
                        return QIcon.fromTheme("flag")  # System theme fallback
                # Setting 9: Content symbol on separator — kein Icon (visuell entfernt)
                # if c == COL_CATEGORY and self._symbol_content:
                # Setting 10: Version symbol on separator
                if c == COL_VERSION and self._symbol_version:
                    if self._any_child_has_update(row_idx):
                        return _update_icon()
        if role == Qt.ItemDataRole.SizeHintRole:
            # Zeilendichte aus dem Theme (Kompakt 26 / Komfortabel 32)
            try:
                h = int(theme_color("row_height", "28"))
            except ValueError:
                h = 28
            return QSize(0, h)
        if role == Qt.ItemDataRole.CheckStateRole and c == COL_CHECK:
            if self._is_head(r):
                return None  # No checkbox for separators
            return Qt.CheckState.Checked if r.enabled else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if r.is_separator and c == COL_NAME:
                return Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
            if c == COL_PRIORITY:
                return Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
            if c in _SIZE_COLUMNS:
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.FontRole:
            if self._is_head(r) and c == COL_NAME:
                font = QFont()
                font.setBold(True)
                font.setItalic(r.is_subseparator)
                return font
            if c in (COL_VERSION, COL_PRIORITY, COL_ALSO_IN) and theme_color("mono", ""):
                return _mono_font()
        if role == Qt.ItemDataRole.ForegroundRole:
            if c == COL_VERSION and getattr(r, "update_info", ()):
                return QBrush(QColor(theme_color("warn", "#b8923f")))
            if c == COL_NAME and getattr(r, "wr_misfit", False):
                # Kleidung passt nicht zum Körper
                return QBrush(QColor(theme_color("bad", "#d0574f")))
            if c == COL_NAME and getattr(r, "wr_other", False):
                # Spint, „Alle zeigen“: gehört nicht zu diesem Körper
                return QBrush(QColor(theme_color("txt3", "#666d78")))
            if c == COL_MARKERS and getattr(r, "wr_fit", False):
                # Kleidung passt zum Körper: wie früher die Spalte „Passt“
                return QBrush(QColor(theme_color("ok", "#4cae7d")))
            if c == COL_NAME and not self._is_head(r) and not r.enabled:
                # Deaktivierte Mods gedämpft (Handoff: txt3)
                return QBrush(QColor(theme_color("txt3", "#666d78")))
            if c == COL_NAME and self._is_head(r) and getattr(r, "is_shared", False):
                # Aus Default geteilt: eigene Farbe statt grau (Mods: Hintergrund)
                return QBrush(QColor(_shared_color()))
        if role == Qt.ItemDataRole.ToolTipRole:
            if c == COL_CONFLICTS:
                # Setting 5: Tooltip for separator showing aggregated conflict count
                if self._is_head(r) and self._conflicts_on_separator and self._is_separator_collapsed(r.folder_name):
                    count = self._aggregate_separator_conflicts(index.row())
                    if count > 0:
                        return f"{count} Mod(s) with conflicts"
                # Normal mod conflict tooltip
                if isinstance(r.conflicts, dict):
                    ctype = r.conflicts.get("type", "")
                    wins = r.conflicts.get("wins", 0)
                    losses = r.conflicts.get("losses", 0)
                    win_mods = r.conflicts.get("win_mods", 0)
                    lose_mods = r.conflicts.get("lose_mods", 0)
                    if ctype == "win":
                        return tr("tooltip.conflict_overwrites", wins=wins, win_mods=win_mods)
                    if ctype == "lose":
                        return tr("tooltip.conflict_overwritten", losses=losses, lose_mods=lose_mods)
                    if ctype == "both":
                        return tr("tooltip.conflict_both", wins=wins, losses=losses)
            if c == COL_VERSION and getattr(r, "update_info", ()):
                text = _update_tooltip(r.update_info) + "\n" + tr("tooltip.update_click")
                if getattr(r, "game_wait", ""):
                    text = _game_wait_tooltip(r) + "\n\n" + text
                return text
            if c == COL_VERSION and getattr(r, "game_wait", ""):
                return _game_wait_tooltip(r)
            if c == COL_ALSO_IN and getattr(r, "also_in", ()):
                return "\n".join(
                    tr("tooltip.also_in_on" if an else "tooltip.also_in_off",
                       profile=profil, priority=platz)
                    for profil, platz, an in r.also_in)
            if r.is_framework and c == COL_NAME:
                return tr("tooltip.direct_install")
            if getattr(r, "is_foreign", False) and c == COL_NAME:
                return tr("foreign.tooltip")
            if getattr(r, "is_shared", False) and c in (COL_CHECK, COL_NAME):
                return tr("tooltip.shared_separator_from_default"
                          if self._is_head(r) else "tooltip.shared_from_default")
            if getattr(r, "has_stray_preset", False) and c == COL_NAME:
                return tr("tooltip.stray_preset")
            if c == COL_MARKERS and (getattr(r, "marker", "") or getattr(r, "lang_tip", "")
                                     or getattr(r, "wr_tip", "")):
                zeilen = [tr(marker_label_key(r.marker))] if getattr(r, "marker", "") else []
                if getattr(r, "wr_tip", ""):
                    zeilen.append(r.wr_tip)
                if getattr(r, "lang_tip", ""):
                    zeilen.append(r.lang_tip)
                if getattr(r, "keep_file_names", False) and self._keep_names_wirkt():
                    zeilen.append(tr("tooltip.keep_file_names"))
                return "\n".join(zeilen)
            if (getattr(r, "keep_file_names", False)
                    and c in (COL_NAME, COL_MARKERS)
                    and self._keep_names_wirkt()):
                return tr("tooltip.keep_file_names")
            if c == COL_NAME and getattr(r, "wr_tip", ""):
                return r.wr_tip
            # Separator with custom deploy path shows path as tooltip
            if r.is_separator and c == COL_NAME and getattr(r, "deploy_path", ""):
                return f"Deploy \u2192 {r.deploy_path}"
        if role == Qt.ItemDataRole.BackgroundRole:
            row_idx = index.row()
            # Conflict highlighting (highest priority for temp highlights)
            # Lose (rot/warn) hat Vorrang vor Win (grün/ok) — Warnung > Erfolg
            if row_idx in self._conflict_lose_rows:
                return _tinted(theme_color("warn", "#b8923f"), 50)
            if row_idx in self._conflict_win_rows:
                return _tinted(theme_color("ok", "#4cae7d"), 45)
            # Setting 6: Highlight mods that conflict with selected separator's children
            if row_idx in self._highlighted_rows:
                return _tinted(theme_color("warn", "#b8923f"), 32)
            # Separator: neutrale panel2-Zeile bzw. gedämpfte Custom-Farbe
            if r.is_separator:
                if r.color:
                    c = QColor(r.color)
                    if c.isValid():
                        c.setAlpha(60)
                        return QBrush(c)
                return QBrush(QColor(theme_color("panel2", "#20242a")))
            if r.is_subseparator:
                # Leiser als ein Trenner: Farbe schwaecher, sonst halbe panel2-Flaeche
                c = QColor(r.color) if r.color else QColor(theme_color("panel2", "#20242a"))
                if c.isValid():
                    c.setAlpha(35 if r.color else 140)
                    return QBrush(c)
            if r.is_error:
                return _tinted(theme_color("warn", "#b8923f"), 60)
            if getattr(r, "is_shared", False):
                return _tinted(_shared_color(), 55)
            if r.is_framework:
                return _tinted(theme_color("ok", "#4cae7d"), 28)
            # Fremde Mods gehoeren Anvil nicht -- sie sollen sich auch so
            # lesen und nicht mit den verwalteten verschwimmen.
            if getattr(r, "is_foreign", False):
                return _tinted(theme_color("warn", "#b8923f"), 40)
        if role == ROLE_IS_SEPARATOR:
            return r.is_separator
        if role == ROLE_FOLDER_NAME:
            return r.folder_name
        if role == ROLE_SEP_COLOR:
            return r.color if self._is_head(r) else ""
        if role == ROLE_IS_SUBSEPARATOR:
            return r.is_subseparator
        if role == ROLE_SUB_PARENT:
            return r.sub_parent
        if role == ROLE_IS_DATA_OVERRIDE:
            return r.is_data_override
        if role == ROLE_GROUP_NAME:
            return r.group_name
        if role == ROLE_IS_GROUP_HEAD:
            return r.is_group_head
        if role == ROLE_CONFLICT_TYPE:
            if isinstance(r.conflicts, dict):
                return r.conflicts.get("type", "")
            return ""
        if role == ROLE_SORT_VALUE:
            return self.sort_value(index.row(), c)
        if role == ROLE_ALSO_IN:
            return getattr(r, "also_in", ())
        return None

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if not index.isValid() or index.row() >= len(self._rows):
            return False
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == COL_CHECK:
            new_enabled = value == Qt.CheckState.Checked.value
            self._rows[index.row()].enabled = new_enabled
            self.dataChanged.emit(index, index, [Qt.ItemDataRole.CheckStateRole])
            self.mod_toggled.emit(index.row(), new_enabled)
            return True
        return False

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.ItemIsDropEnabled
        f = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled
        r = self._rows[index.row()]
        if index.column() == COL_CHECK and not self._is_head(r):
            f |= Qt.ItemFlag.ItemIsUserCheckable
        return f

    def removeRows(self, row, count, parent=QModelIndex()):
        """No-Op nach DnD — beginMoveRows hat die Zeile bereits verschoben.

        MUST return False so QSortFilterProxyModel does NOT call
        beginRemoveRows/endRemoveRows (which would hide rows from the view
        even though the source model still contains them).
        """
        if self._drop_in_progress:
            self._drop_in_progress = False
        return False

    def _keep_names_wirkt(self) -> bool:
        """True, wenn „Dateinamen nicht aendern" bei diesem Spiel etwas tut.

        Eine aus einer anderen Instanz kopierte ``meta.ini`` kann den
        Merker mitbringen -- ihn dann anzuzeigen waere eine Falschaussage.
        """
        from anvil.core.load_order_scope import scope_for

        return scope_for(
            getattr(self, "_load_order_plugin", None),
        ).archive_folgen_der_liste

    def set_load_order_plugin(self, plugin) -> None:
        """Spiel-Plugin, aus dem der Prioritaets-Tooltip gebaut wird."""
        self._load_order_plugin = plugin
        if self.columnCount():
            self.headerDataChanged.emit(
                Qt.Orientation.Horizontal, COL_PRIORITY, COL_PRIORITY,
            )

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal:
            return None
        # Der Spaltenkopf sagt, wofuer die Reihenfolge im Spiel gilt --
        # bei manchen Spielen naemlich nur fuer lose Dateien.
        if role == Qt.ItemDataRole.ToolTipRole:
            if section == COL_PRIORITY:
                from anvil.core.load_order_scope import scope_tooltip
                return scope_tooltip(getattr(self, "_load_order_plugin", None))
            if section == COL_ALSO_IN:
                return tr("tooltip.header_also_in")
            return None
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        # Headers mit tr() zur Laufzeit übersetzen
        headers = [
            "",
            tr("label.header_mod_name"),
            tr("label.header_conflicts"),
            tr("label.header_markers"),
            tr("label.header_category"),
            tr("label.header_version"),
            tr("label.header_priority"),
            tr("label.header_installed_at"),
            tr("label.header_mod_size"),
            tr("label.header_download_date"),
            tr("label.header_archive_size"),
            tr("label.header_also_in"),
        ]
        if 0 <= section < len(headers):
            # Spaltenköpfe in VERSALIEN (Handoff-Typografie)
            return headers[section].upper()
        return None

    def _resolve_category_name(self, raw_category: str) -> str:
        """Resolve comma-separated category IDs to primary category name."""
        if not raw_category or not self._category_manager:
            return ""
        # Primary category = first ID in list
        first = raw_category.split(",")[0].strip()
        try:
            cat_id = int(first)
            if cat_id <= 0:
                return ""  # Keine Kategorie zugewiesen
            name = self._category_manager.get_name(cat_id)
            return name if name else ""
        except ValueError:
            return ""

    def get_all_separators(self) -> list[tuple[int, str, str]]:
        """Return list of (source_row, folder_name, display_name) for all separators.
        Unter-Trenner stehen eingerueckt unter ihrem Trenner."""
        result = []
        for i, row in enumerate(self._rows):
            if row.is_separator:
                result.append((i, row.folder_name, row.name))
            elif row.is_subseparator:
                result.append((i, row.folder_name, "\u2003" + row.name))
        return result
