"""Proxy-Modell der Mod-Liste: Filter und Sortierung."""

from PySide6.QtCore import QModelIndex, Qt, QSortFilterProxyModel, QTimer, Signal

from anvil.core import mod_search
from anvil.models.mod_list_model import (
    COL_PRIORITY,
    MIME_MOD_ROWS,
    ROLE_FOLDER_NAME,
    ROLE_GROUP_NAME,
    ROLE_IS_GROUP_HEAD,
)

def _rows_in(data) -> list[int]:
    """Quellzeilen aus den Zieh-Daten (wie ``ModListModel.dropMimeData``)."""
    from PySide6.QtCore import QDataStream, QIODevice
    roh = data.data(MIME_MOD_ROWS)       # festhalten -- der Stream liest nur darin
    stream = QDataStream(roh, QIODevice.OpenModeFlag.ReadOnly)
    zeilen = []
    while not stream.atEnd():
        zeilen.append(stream.readInt32())
    return zeilen


# Rollen, die nur das Aussehen ändern -- danach muss niemand neu filtern
_LOOK_ROLES = {Qt.ItemDataRole.BackgroundRole.value, Qt.ItemDataRole.ForegroundRole.value,
               Qt.ItemDataRole.FontRole.value, Qt.ItemDataRole.ToolTipRole.value,
               Qt.ItemDataRole.DecorationRole.value}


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
        self._only_updates = False     # Suche „Mit Update“: nur Mods, für die Nexus Neueres hat
        # Je Quellzeile: (Trenner, Unter-Trenner) darüber, -1 = keiner (None = neu bauen)
        self._parents: list[tuple[int, int]] | None = None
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
        self._refilter_timer = QTimer(self)
        self._refilter_timer.setSingleShot(True)
        self._refilter_timer.setInterval(0)
        self._refilter_timer.timeout.connect(self.invalidateFilter)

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
        self._parents = None

    def _on_source_data_changed(self, top_left, bottom_right, roles=()) -> None:
        if self.has_filter() and (not roles or {getattr(r, "value", r) for r in roles}
                                   - _LOOK_ROLES):
            # Qt prüft nur die geänderte Zeile -- ihr Trenner kann jetzt leer sein
            self._refilter_timer.start()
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

    def only_updates(self) -> bool:
        return self._only_updates

    def set_only_updates(self, on: bool) -> None:
        if on != self._only_updates:
            self._only_updates = on
            self.invalidateFilter()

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
        treffer = []
        for i, e in enumerate(self._mod_entries):
            if not self._row_visible(i):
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
        if data.hasFormat(MIME_MOD_ROWS) and self.has_filter():
            gezogen = _rows_in(data)
            ziel = self._filtered_drop_row(row, parent, gezogen)
            if ziel < 0:
                return False                 # an derselben Stelle losgelassen
            ok = self.sourceModel().dropMimeData(data, action, ziel, column, QModelIndex())
            self._refilter_timer.start()     # Trenner können jetzt leer oder voll sein
            return ok
        return super().dropMimeData(data, action, row, column, parent)

    def _source_visible(self, row: int) -> bool:
        return self.mapFromSource(self.sourceModel().index(row, 0)).isValid()

    def _filtered_drop_row(self, row: int, parent, gezogen=()) -> int:
        """Quellzeile fürs Ablegen bei Filter (-1: nichts tun). Qt nähme die nächste
        sichtbare Zeile, dazwischen liegen aber versteckte -- die Mod fiele in einen
        Trenner, den man nicht sieht. Darum: direkt unter die sichtbare Zeile darüber
        (unter einem Trenner an den Anfang seines Blocks), ganz oben an den Listenanfang.
        Ein gezogener (Unter-)Trenner springt hinter die versteckten Zeilen, sonst
        schluckte er sie (auch ganz oben: freie Mods am Listenanfang); zwischen Gruppen-Kopf
        und versteckte Mitglieder kommt nichts."""
        source = self.sourceModel()
        anzahl = source.rowCount()
        if parent.isValid():
            oben = parent.row() - 1       # auf eine Zeile gefallen: darüber, wie ohne Filter
        elif 0 <= row <= self.rowCount():
            oben = row - 1
        else:
            oben = self.rowCount() - 1    # unter die letzte Zeile
        # Die gezogenen Zeilen stehen sichtbar am Stück, und losgelassen wird in oder
        # direkt an diesem Stück: es ändert sich nichts (sonst rutschten versteckte mit).
        # Bei mehreren zählen nur Mods -- mitgewählte Trenner bewegt das Modell nicht.
        bewegt = gezogen if len(gezogen) == 1 else [r for r in gezogen if not self._is_sep(r)]
        sichtbar = sorted(self.mapFromSource(source.index(r, 0)).row() for r in bewegt)
        if sichtbar and sichtbar[0] >= 0 and sichtbar[-1] - sichtbar[0] + 1 == len(sichtbar) \
                and sichtbar[0] <= oben + 1 <= sichtbar[-1] + 1:
            return -1
        ziel = 0 if oben < 0 else self.mapToSource(self.index(oben, 0)).row() + 1
        if gezogen and all(self._is_sep(r) for r in gezogen):
            haupt = getattr(self._mod_entries[gezogen[0]], "is_separator", False)
            while ziel < anzahl and not self._source_visible(ziel) and ziel not in gezogen:
                e = self._mod_entries[ziel] if ziel < len(self._mod_entries) else None
                if e is not None and (getattr(e, "is_separator", False)
                                      or (not haupt and self._is_sep(ziel))):
                    break                 # davor ist der fremde Block zu Ende
                ziel += 1
        zeilen = getattr(source, "_rows", None) or []
        gruppe = getattr(zeilen[ziel - 1], "group_name", "") if 0 < ziel <= len(zeilen) else ""
        while gruppe and ziel < len(zeilen) and not self._source_visible(ziel) \
                and getattr(zeilen[ziel], "group_name", "") == gruppe:
            ziel += 1
        return ziel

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
        self._parents = None
        self._query_cache = (None, None, mod_search.Query())   # Liste kann dieselbe sein, aber geändert
        self.entries_changed.emit()

    def set_category_manager(self, manager):
        """Set CategoryManager reference for category name lookup."""
        self._category_manager = manager

    def has_filter(self) -> bool:
        return bool(self._filter_text or self._only_updates or self._other_filters())

    def _other_filters(self) -> bool:
        """Filter außer dem Suchtext (Filter-Knopf, „Mit Update“)."""
        return bool(self._filter_prop_ids or self._filter_cat_ids
                    or self._filter_nexus_cat_ids or self._only_updates)

    def filterAcceptsRow(self, source_row, source_parent):
        has_filter = self.has_filter()
        if source_row in self._hidden_rows:
            # When search/filter is active, show mods even in collapsed separators
            if not has_filter:
                return False

        # If no filters active, accept all
        if not has_filter:
            return True
        return self._row_visible(source_row)

    def _is_sep(self, row: int) -> bool:
        e = self._mod_entries[row] if row < len(self._mod_entries) else None
        return bool(e is not None and (getattr(e, "is_separator", False)
                                       or getattr(e, "is_subseparator", False)))

    def _parent_rows(self) -> list[tuple[int, int]]:
        """Je Zeile der Trenner und der Unter-Trenner darüber (-1 = keiner)."""
        if self._parents is None or len(self._parents) != len(self._mod_entries):
            eltern, trenner, unter = [], -1, -1
            for i, e in enumerate(self._mod_entries):
                if getattr(e, "is_separator", False):
                    trenner, unter = i, -1
                    eltern.append((-1, -1))
                elif getattr(e, "is_subseparator", False):
                    unter = i
                    eltern.append((trenner, -1))
                else:
                    eltern.append((trenner, unter))
            self._parents = eltern
        return self._parents

    def _sep_name_fits(self, row: int) -> bool:
        """Passt der sichtbare Name dieses (Unter-)Trenners zum Suchtext? (Nur Minus-Wörter
        passen auf keinen Trenner.)"""
        if row < 0 or not self.has_text_filter():
            return False
        q = self._text_query()
        return bool(q.words) and mod_search.query_fits(
            q, self._mod_names(self._mod_entries[row])[0])

    def _own_text(self, entry) -> str:
        """Name, Ordner und Modder einer Mod -- dagegen gelten Minus-Wörter."""
        return f"{entry.display_name or entry.name} {entry.name} {entry.author or ''}".lower()

    def _row_visible(self, row: int) -> bool:
        """Zeile bei aktivem Filter zeigen? Trenner nur, wenn darunter etwas zu sehen ist
        (oder ihr Name passt); passt der Name eines Trenners, kommen seine Mods mit."""
        if row >= len(self._mod_entries):
            return True
        if not self._is_sep(row):
            return self._mod_visible(row)
        eltern = self._parent_rows()
        haupt = getattr(self._mod_entries[row], "is_separator", False)
        if self._sep_name_fits(row) and not self._other_filters():
            return True
        for i in range(row + 1, len(self._mod_entries)):
            e = self._mod_entries[i]
            if getattr(e, "is_separator", False) or (not haupt and self._is_sep(i)):
                break
            if self._is_sep(i):
                if self._sep_name_fits(i) and not self._other_filters():
                    return True
                continue
            if row in eltern[i] and self._mod_visible(i):
                return True
        return False

    def _mod_visible(self, row: int) -> bool:
        if self._entry_matches_filter(row):
            return True
        if self._group_head_visible(row):
            return True
        # Trenner-Treffer: seine Mods kommen mit (Minus-Wörter und die übrigen Filter
        # gelten weiter)
        trenner, unter = self._parent_rows()[row]
        if not (self._sep_name_fits(trenner) or self._sep_name_fits(unter)):
            return False
        eigen = self._own_text(self._mod_entries[row])
        return not any(w in eigen for w in self._text_query().without) \
            and self._entry_matches_filter(row, text=False)

    def _group_head_visible(self, source_row: int) -> bool:
        """Gruppen-Kopf: sichtbar, wenn eines seiner Mitglieder durch den Filter kommt."""
        source = self.sourceModel()
        if not source or not self._group_manager:
            return False
        idx = source.index(source_row, 0)
        if not source.data(idx, ROLE_IS_GROUP_HEAD):
            return False
        group_name = source.data(idx, ROLE_GROUP_NAME) or ""
        if not group_name:
            return False
        for member_folder in self._group_manager.get_members(group_name):
            for sr in range(source.rowCount()):
                sr_idx = source.index(sr, 0)
                if source.data(sr_idx, ROLE_FOLDER_NAME) == member_folder:
                    if sr != source_row and self._entry_matches_filter(sr):
                        return True
                    break
        return False

    def _entry_matches_filter(self, source_row: int, text: bool = True) -> bool:
        """Check if the entry at source_row matches current filters (*text*: auch den Suchtext)."""
        source = self.sourceModel()

        if source_row >= len(self._mod_entries):
            return True
        entry = self._mod_entries[source_row]

        if self._only_updates:
            rows = getattr(source, "_rows", None) or []
            row_data = rows[source_row] if source_row < len(rows) else None
            if not (row_data and getattr(row_data, "update_info", ())):
                return False

        # Text filter (AND: all words must match name, author, or category; -wort schließt aus)
        if text and self._filter_text:
            # Resolve category name for text search
            cat_name = ""
            if self._category_manager and entry.primary_category:
                cat_name = self._category_manager.get_name(entry.primary_category).lower()
            # Auch der Ordnername: eine Mod heißt in der Liste oft anders
            # Verknüpfte Übersetzungen stehen in dieser Zeile -- ihr Name findet sie mit
            uebersetzt = " ".join(self._translations.get(entry.name, ())).lower()
            eigen = self._own_text(entry)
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
