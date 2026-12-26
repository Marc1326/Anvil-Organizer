"""Mod-Listen-Modell: Ziehen und Ablegen, Verschieben von Zeilen und Bloecken."""

from PySide6.QtCore import (
    QModelIndex,
    Qt,
    QMimeData,
    QByteArray,
    QDataStream,
    QIODevice,
)

from anvil.models._mod_list_model.constants import (
    BODY_HEAD, COL_PRIORITY, MIME_MOD_ROWS, REST_HEAD,
)


class _DragDropMixin:
    def supportedDropActions(self):
        return Qt.DropAction.MoveAction | Qt.DropAction.CopyAction

    def supportedDragActions(self):
        return Qt.DropAction.MoveAction

    def mimeTypes(self):
        return [MIME_MOD_ROWS, "text/uri-list"]

    def mimeData(self, indexes):
        """Beim Drag: Mod-Indices serialisieren."""
        mime = QMimeData()
        rows = sorted(set(idx.row() for idx in indexes if idx.isValid()))
        data = QByteArray()
        stream = QDataStream(data, QIODevice.OpenModeFlag.WriteOnly)
        for row in rows:
            stream.writeInt32(row)
        mime.setData(MIME_MOD_ROWS, data)
        return mime

    def canDropMimeData(self, data, action, row, column, parent):
        if data.hasFormat(MIME_MOD_ROWS):
            return True
        if data.hasUrls():
            from anvil.core.mod_installer import is_installable_archive
            return any(
                is_installable_archive(url.toLocalFile())
                for url in data.urls() if url.isLocalFile()
            )
        return False

    def dropMimeData(self, data, action, row, column, parent):
        """Beim Drop: Zeile verschieben mit beginMoveRows/endMoveRows.

        Wenn ein Separator verschoben wird, werden Separator + child_count
        Mods als Block mitgenommen.
        """
        if action == Qt.DropAction.IgnoreAction:
            return True
        # Nur was dieses Ablegen wirklich bewegt, zaehlt
        self._last_moved = None
        if not data.hasFormat(MIME_MOD_ROWS):
            return False  # URL-Drops werden von _DropTreeView.dropEvent() behandelt

        # Source-Rows dekodieren
        raw = data.data(MIME_MOD_ROWS)
        stream = QDataStream(raw, QIODevice.OpenModeFlag.ReadOnly)
        source_rows = []
        while not stream.atEnd():
            source_rows.append(stream.readInt32())
        if not source_rows:
            return False

        # Ziel-Position bestimmen
        if row >= 0:
            target = row
        elif parent.isValid():
            target = parent.row()
        else:
            target = self.rowCount()

        # Baut der Empfaenger von mods_reordered die Liste neu auf, stimmen
        # deren Kinderzahlen schon -- dann nicht noch einmal anpassen.
        zeilen_vorher = self._rows
        if self.whole_blocks and self.moves_separators(source_rows):
            self._recalculate_child_counts()
            target = self.separator_target(source_rows, target)
            if target < 0:
                return False
            if len(source_rows) > 1:
                return self._move_separator_blocks(source_rows, target)
        if len(source_rows) == 1:
            source_row = source_rows[0]
            if self._rows[source_row].is_separator:
                return self._move_separator_block(source_row, target)
            if self._rows[source_row].is_subseparator:
                return self._move_sub_block(source_row, target)
            # Group-head: move entire group block
            if self._rows[source_row].is_group_head and self._rows[source_row].group_name:
                return self._move_group_block(source_row, target)
            # Single mod move — update child_counts of affected separators
            source_sep = self._find_parent_separator(source_row)
            result = self._move_single_row(source_row, target)
            if result and self._rows is zeilen_vorher:
                # Determine new position of the moved mod
                new_pos = (target - 1) if source_row < target else target
                target_sep = self._find_parent_separator(new_pos)
                # Adjust child counts (skip if same separator)
                if source_sep != target_sep:
                    if source_sep:
                        self._adjust_child_count(source_sep, -1)
                    if target_sep:
                        self._adjust_child_count(target_sep, +1)
            return result
        else:
            # Mehrfachauswahl: Separatoren herausfiltern, nur Mods verschieben
            mod_rows = [r for r in source_rows
                        if not self._rows[r].is_separator and not self._rows[r].is_subseparator]
            if not mod_rows:
                return False
            # Track source separators before move
            source_sep_counts: dict[str, int] = {}
            for r in mod_rows:
                src = self._find_parent_separator(r)
                if src:
                    source_sep_counts[src] = source_sep_counts.get(src, 0) + 1
            result = self._move_multiple_rows(mod_rows, target)
            if result and self._rows is zeilen_vorher:
                # Find target separator at landing position
                adjusted = target
                for r in sorted(mod_rows):
                    if r < target:
                        adjusted -= 1
                target_sep = self._find_parent_separator(adjusted)
                # Adjust child counts
                for sep_folder, count in source_sep_counts.items():
                    if sep_folder != (target_sep or ""):
                        self._adjust_child_count(sep_folder, -count)
                if target_sep:
                    gain = len(mod_rows) - source_sep_counts.get(target_sep, 0)
                    if gain > 0:
                        self._adjust_child_count(target_sep, gain)
            return result

    def _find_parent_separator(self, row: int) -> str | None:
        """Find the folder_name of the separator that owns this row, or None if free zone."""
        for i in range(row - 1, -1, -1):
            if self._rows[i].is_separator:
                # Check if row is within this separator's child_count range
                if row <= i + self._rows[i].child_count:
                    return self._rows[i].folder_name
                return None  # After separator's children = free zone
        return None

    def _adjust_child_count(self, sep_folder: str, delta: int) -> None:
        """Adjust child_count of a separator by folder_name."""
        for r in self._rows:
            if r.is_separator and r.folder_name == sep_folder:
                r.child_count = max(0, r.child_count + delta)
                return

    def _move_single_row(self, source_row: int, target: int) -> bool:
        """Verschiebt eine einzelne Zeile."""
        p = QModelIndex()
        if source_row < target:
            if not self.beginMoveRows(p, source_row, source_row, p, target):
                return False
            row_data = self._rows.pop(source_row)
            self._rows.insert(target - 1, row_data)
        else:
            if not self.beginMoveRows(p, source_row, source_row, p, target):
                return False
            row_data = self._rows.pop(source_row)
            self._rows.insert(target, row_data)
        self.endMoveRows()
        # Was gezogen wurde -- die Liste kann Eintraege ausblenden, die beim
        # Speichern an ihrem Platz bleiben muessen
        self._last_moved = [row_data.folder_name]
        self._update_priorities()
        return True

    def _move_multiple_rows(self, source_rows: list[int], target: int) -> bool:
        """Verschiebt mehrere nicht-zusammenhängende Zeilen an die Zielposition.

        Die relative Reihenfolge der selektierten Mods bleibt erhalten.
        Separatoren müssen vorher herausgefiltert worden sein.
        """
        if not source_rows:
            return False

        sorted_rows = sorted(source_rows)
        # Am Stück und in oder direkt an diesem Stück losgelassen: es ändert sich nichts
        if sorted_rows[-1] - sorted_rows[0] + 1 == len(sorted_rows) \
                and sorted_rows[0] <= target <= sorted_rows[-1] + 1:
            return False

        # Extrahiere die ModRows in Originalreihenfolge
        extracted = [self._rows[r] for r in sorted_rows]

        self.layoutAboutToBeChanged.emit()

        # Von hinten nach vorne entfernen damit Indizes stabil bleiben
        for r in reversed(sorted_rows):
            del self._rows[r]

        # Target-Position anpassen: für jeden entfernten Row < target, eins abziehen
        adjusted_target = target
        for r in sorted_rows:
            if r < target:
                adjusted_target -= 1

        # An angepasster Position einfügen (Originalreihenfolge)
        for i, row_data in enumerate(extracted):
            self._rows.insert(adjusted_target + i, row_data)

        self.layoutChanged.emit()
        self._last_moved = [r.folder_name for r in extracted]
        self._update_priorities()
        return True

    def moves_separators(self, rows: list[int]) -> bool:
        """Zug aus einem (Unter-)Trenner oder nur aus Trennern?"""
        if len(rows) == 1:
            return self._rows[rows[0]].is_separator or self._rows[rows[0]].is_subseparator
        return bool(rows) and all(self._rows[r].is_separator for r in rows)

    def separator_target(self, rows: list[int], target: int) -> int:
        """Zeile, vor die gezogene Trenner wirklich kommen: an den Rand des
        Blocks, in dem *target* liegt -- mittendrin naehmen sie fremde Mods auf.
        Nach oben vor den Block, nach unten dahinter; freie Mods ganz oben
        bleiben darueber. -1: es aendert sich nichts."""
        zeilen = self._rows

        def wand(i):
            return zeilen[i].is_foreign or zeilen[i].folder_name.endswith((BODY_HEAD, REST_HEAD))

        erste = min(rows)
        if any(wand(r) for r in rows):
            return target                 # Koepfe der Koerper-Ansicht: wie bisher
        unter = zeilen[erste].is_subseparator

        def kopf(i):
            return zeilen[i].is_separator or (unter and zeilen[i].is_subseparator)

        oben = next((i + 1 for i in range(erste, -1, -1) if wand(i)), 0)
        unten = next((i for i in range(erste, len(zeilen)) if wand(i)), len(zeilen))
        ziel = max(oben, min(target, unten))
        eigene = {k for r in rows for k in (r, *self._get_separator_children(r))}
        if ziel < unten and not kopf(ziel) and ziel not in eigene:
            davor = next((i for i in range(ziel - 1, oben - 1, -1) if kopf(i)), -1)
            if ziel < erste and davor >= 0 and not (unter and zeilen[davor].is_separator):
                ziel = davor
            else:
                ziel = next((i for i in range(ziel, unten) if kopf(i)), unten)
        rest = [i for i in range(len(zeilen)) if i not in eigene]
        schnitt = sum(1 for i in rest if i < ziel)
        neu = rest[:schnitt] + sorted(eigene) + rest[schnitt:]
        return -1 if neu == list(range(len(zeilen))) else ziel

    def _move_separator_blocks(self, source_rows: list[int], target: int) -> bool:
        """Mehrere Trenner, jeder mit seinen Mods, in ihrer Reihenfolge."""
        rows = sorted(source_rows)
        eigene = [k for r in rows for k in (r, *self._get_separator_children(r))]
        weg = set(eigene)
        self.layoutAboutToBeChanged.emit()
        block = [self._rows[i] for i in eigene]
        namen = [self._rows[r].folder_name for r in rows]
        vor = [z for i, z in enumerate(self._rows) if i < target and i not in weg]
        nach = [z for i, z in enumerate(self._rows) if i >= target and i not in weg]
        self._rows[:] = vor + block + nach
        self.layoutChanged.emit()
        self._last_moved = namen
        self._update_priorities()
        return True

    def _move_separator_block(self, source_row: int, target: int) -> bool:
        """Verschiebt einen Separator mit seinen child_count Mods als Block.

        Der Block umfasst den Separator und genau child_count Mods danach.
        """
        children = self._get_separator_children(source_row)
        end_row = (children[-1] + 1) if children else (source_row + 1)
        block_size = end_row - source_row

        # Keine Verschiebung nötig wenn Block bereits an Zielposition
        if target >= source_row and target <= end_row:
            return False

        p = QModelIndex()

        # Block extrahieren
        block = self._rows[source_row:end_row]

        if source_row < target:
            # Nach UNTEN verschieben
            # Zielposition korrigieren: Nach Entfernen des Blocks verschiebt sich alles
            adjusted_target = target - block_size

            # beginMoveRows für den gesamten Block
            if not self.beginMoveRows(p, source_row, end_row - 1, p, target):
                return False

            # Block entfernen und an neuer Position einfügen
            del self._rows[source_row:end_row]
            for i, row_data in enumerate(block):
                self._rows.insert(adjusted_target + i, row_data)
        else:
            # Nach OBEN verschieben
            if not self.beginMoveRows(p, source_row, end_row - 1, p, target):
                return False

            # Block entfernen und an neuer Position einfügen
            del self._rows[source_row:end_row]
            for i, row_data in enumerate(block):
                self._rows.insert(target + i, row_data)

        self.endMoveRows()
        self._last_moved = [block[0].folder_name]
        self._update_priorities()
        return True

    def _move_sub_block(self, source_row: int, target: int) -> bool:
        """Unter-Trenner samt seinem Unterblock verschieben."""
        children = self._get_separator_children(source_row)
        end_row = (children[-1] + 1) if children else (source_row + 1)
        if source_row <= target <= end_row:
            return False
        p = QModelIndex()
        if not self.beginMoveRows(p, source_row, end_row - 1, p, target):
            return False
        block = self._rows[source_row:end_row]
        del self._rows[source_row:end_row]
        ziel = target - len(block) if source_row < target else target
        self._rows[ziel:ziel] = block
        self.endMoveRows()
        # Der Block kann unter einen anderen Trenner gewandert sein
        self._recalculate_child_counts()
        self._last_moved = [block[0].folder_name]
        self._update_priorities()
        return True

    def _get_group_member_rows(self, group_name: str) -> list[int]:
        """Return sorted list of source row indices for all members of *group_name*."""
        rows = []
        for i, r in enumerate(self._rows):
            if r.group_name == group_name:
                rows.append(i)
        return rows

    def _move_group_block(self, source_row: int, target: int) -> bool:
        """Move a group-head with all group members as a block."""
        group_name = self._rows[source_row].group_name
        if not group_name:
            return self._move_single_row(source_row, target)

        member_rows = self._get_group_member_rows(group_name)
        if not member_rows:
            return self._move_single_row(source_row, target)

        first_row = member_rows[0]
        last_row = member_rows[-1]
        block_size = last_row - first_row + 1

        if block_size != len(member_rows):
            return self._move_multiple_rows(member_rows, target)

        if target >= first_row and target <= last_row + 1:
            return False

        p = QModelIndex()
        block = self._rows[first_row:last_row + 1]

        if first_row < target:
            adjusted_target = target - block_size
            if not self.beginMoveRows(p, first_row, last_row, p, target):
                return False
            del self._rows[first_row:last_row + 1]
            for i, row_data in enumerate(block):
                self._rows.insert(adjusted_target + i, row_data)
        else:
            if not self.beginMoveRows(p, first_row, last_row, p, target):
                return False
            del self._rows[first_row:last_row + 1]
            for i, row_data in enumerate(block):
                self._rows.insert(target + i, row_data)

        self.endMoveRows()
        self._last_moved = [r.folder_name for r in block]
        self._update_priorities()
        return True

    def _update_priorities(self) -> None:
        """Prioritäten neu durchnummerieren und Signal emittieren."""
        for i, mod in enumerate(self._rows):
            mod.priority = i
        self._recalculate_sub_parents()
        self.dataChanged.emit(
            self.index(0, COL_PRIORITY),
            self.index(len(self._rows) - 1, COL_PRIORITY),
            [Qt.ItemDataRole.DisplayRole],
        )
        self._drop_in_progress = True
        self.mods_reordered.emit()
