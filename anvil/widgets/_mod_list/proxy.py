"""Proxy-Modell der Mod-Liste: Filter und Sortierung."""

from PySide6.QtCore import Qt, QSortFilterProxyModel, QTimer, Signal

from anvil.core import mod_search
from anvil.models.mod_list_model import (
    COL_PRIORITY,
    MIME_MOD_ROWS,
    ROLE_IS_SEPARATOR,
    ROLE_FOLDER_NAME,
    ROLE_GROUP_NAME,
    ROLE_IS_GROUP_HEAD,
)


class ModListProxyModel(QSortFilterProxyModel):
    """Proxy-Model für Mod-Liste. Qt leitet DnD automatisch ans Source-Model weiter.
    Supports hiding mods under collapsed separators and chip-based filtering."""

    entries_changed = Signal()  # andere Einträge -- „genau so“ neu prüfen

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hidden_rows: set[int] = set()
        # Filter state (set by FilterPanel via MainWindow)
        self._filter_text: str = ""
        self._filter_prop_ids: set[int] = set()
        self._filter_cat_ids: set[int] = set()
        self._filter_nexus_cat_ids: set[int] = set()
        self._mod_entries: list = []  # Reference to MainWindow._current_mod_entries
        self._query_cache: tuple = (None, None, mod_search.Query())
        # Original -> Namen seiner verknüpften Übersetzungen (stehen in seiner Zeile)
        self._translations: dict[str, list[str]] = {}
        # Namen aus der Suche (alle Profile, Schrank): Box und Liste zerlegen gleich
        self._known_names: tuple[str, ...] = ()
        self._category_manager = None
        self._group_manager = None  # Set by MainWindow for group-head visibility
        # Rang je Quellzeile fuer die aktuelle Sortierung (None = neu bauen)
        self._ranks: list[int] | None = None
        self._ranks_desc = False
        self._resort_timer = QTimer(self)
        self._resort_timer.setSingleShot(True)
        self._resort_timer.setInterval(0)
        self._resort_timer.timeout.connect(self._resort)

    # ── Sortierung ────────────────────────────────────────────────
    #
    # Priorität aufsteigend ist die natuerliche Reihenfolge (sortColumn -1).
    # Alles andere sortiert nur die Abbildung: Trenner bleiben stehen,
    # sortiert wird innerhalb ihrer Bloecke. Das Quellmodell bleibt unberuehrt.

    def setSourceModel(self, model):
        old = self.sourceModel()
        if old is not None:
            for signal in (old.modelAboutToBeReset, old.layoutAboutToBeChanged,
                           old.rowsAboutToBeMoved, old.rowsAboutToBeInserted,
                           old.rowsAboutToBeRemoved):
                try:
                    signal.disconnect(self._drop_ranks)
                except (RuntimeError, TypeError):
                    pass
            try:
                old.dataChanged.disconnect(self._on_source_data_changed)
            except (RuntimeError, TypeError):
                pass
        if model is not None:
            # Vor super() verbinden: diese Slots laufen vor der eigenen
            # Umsortierung des Proxys.
            model.modelAboutToBeReset.connect(self._drop_ranks)
            model.layoutAboutToBeChanged.connect(self._drop_ranks)
            model.rowsAboutToBeMoved.connect(self._drop_ranks)
            model.rowsAboutToBeInserted.connect(self._drop_ranks)
            model.rowsAboutToBeRemoved.connect(self._drop_ranks)
            model.dataChanged.connect(self._on_source_data_changed)
        self._ranks = None
        super().setSourceModel(model)

    def _drop_ranks(self, *args) -> None:
        self._ranks = None

    def _on_source_data_changed(self, top_left, bottom_right, roles=()) -> None:
        if self.is_priority_order():
            return
        col = self.sortColumn()
        if not (top_left.column() <= col <= bottom_right.column()):
            return
        if roles:
            werte = {getattr(r, "value", r) for r in roles}
            if not werte & {Qt.ItemDataRole.DisplayRole.value, Qt.ItemDataRole.CheckStateRole.value}:
                return
        self._ranks = None
        self._resort_timer.start()

    def _resort(self) -> None:
        # Qt hat die geaenderten Zeilen schon einsortiert. Neu sortieren nur,
        # wenn dabei etwas liegen blieb (z. B. Gruppenmitglieder hinter ihrem Kopf).
        if self.is_priority_order():
            return
        source = self.sourceModel()
        ranks = self._ranks
        if ranks is None or source is None or len(ranks) != source.rowCount():
            ranks = self._ranks = self._build_ranks()
        vorher = -1
        for row in range(self.rowCount()):
            rang = ranks[self.mapToSource(self.index(row, 0)).row()]
            if rang <= vorher:
                self.invalidate()
                return
            vorher = rang

    def sort(self, column, order=Qt.SortOrder.AscendingOrder):
        if column == COL_PRIORITY and order == Qt.SortOrder.AscendingOrder:
            column = -1
        if column < 0:
            order = Qt.SortOrder.AscendingOrder
        self._ranks = None
        super().sort(column, order)

    def is_priority_order(self) -> bool:
        """True, solange die Liste in ihrer echten Reihenfolge steht."""
        return self.sortColumn() < 0

    def has_text_filter(self) -> bool:
        return bool(self._filter_text.strip())

    def set_translations(self, names: dict[str, list[str]]) -> None:
        if names != self._translations:
            self._translations = names
            self._query_cache = (None, None, mod_search.Query())

    def set_known_names(self, names) -> None:
        names = tuple(names)
        if names != self._known_names:
            self._known_names = names
            self._query_cache = (None, None, mod_search.Query())

    def _mod_names(self, entry) -> tuple[str, str]:
        if getattr(entry, "is_separator", False) or getattr(entry, "is_subseparator", False):
            # Trenner heißen in der Liste ohne „_separator“ (die Box vergleicht genauso)
            return (mod_search.separator_label(entry.name), entry.name)
        return (entry.display_name or entry.name, entry.name)

    def _text_query(self) -> mod_search.Query:
        """Suchtext zerlegt (Minus-Wörter); neu nur, wenn Text oder Liste wechseln."""
        text, liste, q = self._query_cache
        if text != self._filter_text or liste is not self._mod_entries:
            namen = [n for e in self._mod_entries for n in self._mod_names(e)]
            namen += self._known_names
            namen += [n for liste in self._translations.values() for n in liste]
            q = mod_search.parse_query(self._filter_text, namen if "-" in self._filter_text else ())
            self._query_cache = (self._filter_text, self._mod_entries, q)
        return q

    def exact_names(self) -> list[str]:
        """Sichtbare Mods und Trenner dieser Liste, die genau wie der Suchtext heißen."""
        if not self.has_text_filter():
            return []
        q = self._text_query()
        # Nur was auch zu sehen ist (andere Filter, z. B. „nur aktive“, blenden aus)
        trenner = ("is_separator", "is_subseparator")
        treffer = []
        for i, e in enumerate(self._mod_entries):
            # Trenner stehen bei jedem Filter in der Liste, Mods nur, wenn sie passen
            if not (any(getattr(e, t, False) for t in trenner) or self._entry_matches_filter(i)):
                continue
            namen = self._mod_names(e)
            if mod_search.same_name(q, *namen):
                treffer.append(namen[0])
            treffer += [n for n in self._translations.get(e.name, ())
                        if mod_search.same_name(q, n)]
        return treffer

    def lessThan(self, left, right):
        ranks = self._ranks
        if ranks is None or left.row() >= len(ranks) or right.row() >= len(ranks):
            ranks = self._ranks = self._build_ranks()
        # Qt vertauscht die Argumente beim absteigenden Sortieren. Der Rang
        # gilt schon fuer die gewuenschte Richtung.
        if self._ranks_desc:
            return ranks[left.row()] > ranks[right.row()]
        return ranks[left.row()] < ranks[right.row()]

    def _build_ranks(self) -> list[int]:
        source = self.sourceModel()
        rows = getattr(source, "_rows", None) or []
        col = self.sortColumn()
        desc = self.sortOrder() == Qt.SortOrder.DescendingOrder
        self._ranks_desc = desc

        # Bloecke: ein Trenner beginnt einen neuen, Mods davor bilden Block 0.
        # Ein Unter-Trenner beginnt ebenso einen (Unter-)Block und bleibt stehen.
        blocks: list[tuple[int | None, list[int]]] = []
        sep_row: int | None = None
        members: list[int] = []
        for i, r in enumerate(rows):
            if r.is_separator or getattr(r, "is_subseparator", False):
                if sep_row is not None or members:
                    blocks.append((sep_row, members))
                sep_row, members = i, []
            else:
                members.append(i)
        if sep_row is not None or members:
            blocks.append((sep_row, members))

        ranks = [0] * len(rows)
        pos = 0
        for sep_row, block in blocks:
            if sep_row is not None:
                ranks[sep_row] = pos
                pos += 1
            # Gruppen bleiben zusammen, wenn ihr Kopf im selben Block steht
            heads: dict[str, int] = {}
            for i in block:
                r = rows[i]
                if r.is_group_head and r.group_name and r.group_name not in heads:
                    heads[r.group_name] = i
            followers: dict[int, list[int]] = {}
            leads: list[int] = []
            for i in block:
                r = rows[i]
                head = heads.get(r.group_name) if r.group_name else None
                if head is not None and head != i:
                    followers.setdefault(head, []).append(i)
                else:
                    leads.append(i)
            mit_wert = []
            ohne_wert = []
            for lead in leads:
                hat_wert, wert = source.sort_value(lead, col)
                if hat_wert:
                    mit_wert.append((wert, lead))
                else:
                    ohne_wert.append(lead)
            mit_wert.sort(key=lambda t: t[0], reverse=desc)
            # Leere Werte stehen in beiden Richtungen unten
            for lead in [t[1] for t in mit_wert] + ohne_wert:
                ranks[lead] = pos
                pos += 1
                for i in followers.get(lead, ()):
                    ranks[i] = pos
                    pos += 1
        return ranks

    def canDropMimeData(self, data, action, row, column, parent):
        if data.hasFormat(MIME_MOD_ROWS) and not self.is_priority_order():
            return False
        return super().canDropMimeData(data, action, row, column, parent)

    def dropMimeData(self, data, action, row, column, parent):
        if data.hasFormat(MIME_MOD_ROWS) and not self.is_priority_order():
            return False
        return super().dropMimeData(data, action, row, column, parent)

    def set_group_manager(self, manager):
        """Set GroupManager reference for group-head filter logic."""
        self._group_manager = manager

    def set_hidden_rows(self, rows: set[int]):
        """Set which source rows should be hidden (collapsed under a separator)."""
        self.beginResetModel()
        self._hidden_rows = rows
        self.endResetModel()

    def set_filter_state(self, text: str, prop_ids: set[int], cat_ids: set[int],
                         nexus_cat_ids: set[int] | None = None):
        """Update filter criteria from FilterPanel and re-filter."""
        self._filter_text = text
        self._filter_prop_ids = prop_ids
        self._filter_cat_ids = cat_ids
        self._filter_nexus_cat_ids = nexus_cat_ids or set()
        self.invalidateFilter()

    def set_mod_entries(self, entries: list):
        """Set reference to the current mod entries for filter logic."""
        self._mod_entries = entries
        self._query_cache = (None, None, mod_search.Query())   # Liste kann dieselbe sein, aber geändert
        self.entries_changed.emit()

    def set_category_manager(self, manager):
        """Set CategoryManager reference for category name lookup."""
        self._category_manager = manager

    def filterAcceptsRow(self, source_row, source_parent):
        has_filter = (self._filter_text or self._filter_prop_ids
                      or self._filter_cat_ids or self._filter_nexus_cat_ids)
        if source_row in self._hidden_rows:
            # When search/filter is active, show mods even in collapsed separators
            if not has_filter:
                return False

        # If no filters active, accept all
        if not has_filter:
            return True

        # Separators always visible (they structure the list)
        source = self.sourceModel()
        if source:
            from anvil.models.mod_list_model import (
                ROLE_IS_SEPARATOR, ROLE_IS_SUBSEPARATOR, ROLE_IS_GROUP_HEAD, ROLE_GROUP_NAME)
            idx = source.index(source_row, 0)
            if source.data(idx, ROLE_IS_SEPARATOR) or source.data(idx, ROLE_IS_SUBSEPARATOR):
                return True

            # Group-head: visible if ANY member passes the filter
            if source.data(idx, ROLE_IS_GROUP_HEAD) and self._group_manager:
                group_name = source.data(idx, ROLE_GROUP_NAME) or ""
                if group_name:
                    members = self._group_manager.get_members(group_name)
                    for member_folder in members:
                        for sr in range(source.rowCount()):
                            sr_idx = source.index(sr, 0)
                            if source.data(sr_idx, ROLE_FOLDER_NAME) == member_folder:
                                if sr != source_row and self._entry_matches_filter(sr):
                                    return True
                                break

        # Get corresponding ModEntry (visible_entries index = source_row)
        return self._entry_matches_filter(source_row)

    def _entry_matches_filter(self, source_row: int) -> bool:
        """Check if the entry at source_row matches current filters."""
        source = self.sourceModel()

        if source_row >= len(self._mod_entries):
            return True
        entry = self._mod_entries[source_row]

        # Text filter (AND: all words must match name, author, or category; -wort schließt aus)
        if self._filter_text:
            search_name = (entry.display_name or entry.name).lower()
            search_author = (entry.author or "").lower()
            # Resolve category name for text search
            cat_name = ""
            if self._category_manager and entry.primary_category:
                cat_name = self._category_manager.get_name(entry.primary_category).lower()
            # Auch der Ordnername: eine Mod heißt in der Liste oft anders
            # Verknüpfte Übersetzungen stehen in dieser Zeile -- ihr Name findet sie mit
            uebersetzt = " ".join(self._translations.get(entry.name, ())).lower()
            eigen = f"{search_name} {entry.name.lower()} {search_author}"
            # Minus-Wörter nur gegen die eigene Zeile -- wie die Trefferbox
            if not mod_search.query_fits(self._text_query(),
                                         f"{eigen} {cat_name} {uebersetzt}", eigen):
                return False

        # Property filters (OR within properties: show if ANY checked property matches)
        if self._filter_prop_ids:
            from anvil.widgets.filter_panel import (
                PROP_ENABLED, PROP_DISABLED, PROP_HAS_NOTES,
                PROP_HAS_CATEGORY, PROP_NO_CATEGORY,
                PROP_CONFLICT_WIN, PROP_CONFLICT_LOSE, PROP_HAS_UPDATE,
            )
            match = False
            if PROP_ENABLED in self._filter_prop_ids and entry.enabled:
                match = True
            if PROP_DISABLED in self._filter_prop_ids and not entry.enabled:
                match = True
            if PROP_HAS_NOTES in self._filter_prop_ids and getattr(entry, "notes", ""):
                match = True
            if PROP_HAS_CATEGORY in self._filter_prop_ids and entry.category_ids:
                match = True
            if PROP_NO_CATEGORY in self._filter_prop_ids and not entry.category_ids:
                match = True
            # Benutzerdefinierte Eigenschaften (positive IDs aus properties.json)
            custom_ids = {p for p in self._filter_prop_ids if p > 0}
            if custom_ids and custom_ids.intersection(
                    getattr(entry, "property_ids", []) or []):
                match = True
            # Conflict filters need conflict data from model row
            if source and source_row < source.rowCount():
                row_data = source._rows[source_row] if source_row < len(source._rows) else None
                if (row_data and PROP_HAS_UPDATE in self._filter_prop_ids
                        and getattr(row_data, "update_info", ())):
                    match = True
                if row_data and isinstance(row_data.conflicts, dict):
                    ctype = row_data.conflicts.get("type", "")
                    if PROP_CONFLICT_WIN in self._filter_prop_ids and ctype in ("win", "both"):
                        match = True
                    if PROP_CONFLICT_LOSE in self._filter_prop_ids and ctype in ("lose", "both"):
                        match = True
            if not match:
                return False

        # Category filters (OR: show if mod has ANY of the checked categories)
        if self._filter_cat_ids:
            mod_cats = set(entry.category_ids)
            if not mod_cats.intersection(self._filter_cat_ids):
                return False

        # Nexus category filters (OR: show if mod's nexus_category matches ANY chip)
        if self._filter_nexus_cat_ids:
            if entry.nexus_category not in self._filter_nexus_cat_ids:
                return False

        return True
