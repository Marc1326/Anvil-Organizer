"""Hauptfenster: Kategorien und Eigenschaften."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from anvil.core.translator import tr


class _CategoriesMixin:
    def _toggle_category(self, row: int, cat_id: int) -> None:
        """Toggle a category assignment for a mod."""
        from anvil.core.mod_metadata import write_meta_ini

        entry = self._entry_for_row(row)
        if not entry:
            return
        current_ids = list(entry.category_ids)

        if cat_id in current_ids:
            # Remove category
            current_ids.remove(cat_id)
            # If removed was primary, set new primary
            if cat_id == entry.primary_category:
                entry.primary_category = current_ids[0] if current_ids else 0
        else:
            # Add category
            current_ids.append(cat_id)
            # If first category, make it primary
            if len(current_ids) == 1:
                entry.primary_category = cat_id

        # Reorder: primary first
        ordered = []
        if entry.primary_category and entry.primary_category in current_ids:
            ordered.append(entry.primary_category)
        for cid in current_ids:
            if cid != entry.primary_category:
                ordered.append(cid)

        cat_str = ",".join(str(i) for i in ordered)

        # Update in-memory
        entry.category = cat_str
        entry.category_ids = ordered

        # Persist to meta.ini
        if entry.install_path:
            write_meta_ini(entry.install_path, {"category": cat_str})

        # Update model row
        model = self._mod_list_view.source_model()
        if row < len(model._rows):
            model._rows[row].category = cat_str
            idx = model.index(row, 4)  # COL_CATEGORY
            model.dataChanged.emit(idx, idx, [Qt.ItemDataRole.DisplayRole])

        name = self._category_manager.get_name(cat_id) or str(cat_id)
        msg = tr("status.category_added", name=name) if cat_id in ordered else tr("status.category_removed", name=name)
        self.statusBar().showMessage(msg, 3000)

    def _toggle_property(self, row: int, prop_id: int) -> None:
        """Eigene Eigenschaft für einen Mod an-/abwählen (meta.ini)."""
        from anvil.core.mod_metadata import write_meta_ini

        entry = self._entry_for_row(row)
        if not entry:
            return
        current_ids = list(entry.property_ids)
        if prop_id in current_ids:
            current_ids.remove(prop_id)
        else:
            current_ids.append(prop_id)

        entry.property_ids = current_ids
        if entry.install_path:
            write_meta_ini(entry.install_path, {
                "properties": ",".join(str(i) for i in current_ids)})

        # Aktiver Eigenschafts-Filter ggf. neu anwenden
        self._on_filter_changed()

    def _set_primary_category(self, row: int, cat_id: int) -> None:
        """Set a category as primary for a mod."""
        from anvil.core.mod_metadata import write_meta_ini

        entry = self._entry_for_row(row)
        if not entry:
            return

        if cat_id not in entry.category_ids:
            return  # Can only set assigned categories as primary

        if cat_id == entry.primary_category:
            return  # Already primary

        # Reorder: new primary first
        ordered = [cat_id]
        for cid in entry.category_ids:
            if cid != cat_id:
                ordered.append(cid)

        cat_str = ",".join(str(i) for i in ordered)

        # Update in-memory
        entry.category = cat_str
        entry.category_ids = ordered
        entry.primary_category = cat_id

        # Persist to meta.ini
        if entry.install_path:
            write_meta_ini(entry.install_path, {"category": cat_str})

        # Update model row
        model = self._mod_list_view.source_model()
        if row < len(model._rows):
            model._rows[row].category = cat_str
            idx = model.index(row, 4)  # COL_CATEGORY
            model.dataChanged.emit(idx, idx, [Qt.ItemDataRole.DisplayRole])

        name = self._category_manager.get_name(cat_id) or str(cat_id)
        self.statusBar().showMessage(tr("status.primary_category_set", name=name), 3000)

    def _load_nexus_categories(self, instance_path: Path) -> None:
        """Load Nexus categories from cache or trigger API call if expired."""
        s = self._settings()
        if not s.value("Nexus/category_mapping_enabled", True, type=bool):
            return
        if not self._nexus_api.has_api_key() or not self._current_plugin:
            return
        from anvil.core.nexus_categories import NexusCategoryCache
        cache = NexusCategoryCache(instance_path)
        if cache.load() and not cache.is_expired():
            self._populate_nexus_filter_chips(cache)
            return  # Cache valid
        nexus_slug = (
            getattr(self._current_plugin, "GameNexusName", "")
            or getattr(self._current_plugin, "GameShortName", "")
        )
        if nexus_slug:
            self._nexus_api.get_game_info(nexus_slug)

    def _populate_nexus_filter_chips(self, cache=None) -> None:
        """Build Nexus category chips from cache + current mod entries."""
        if cache is None:
            _name = self.instance_manager.current_instance()
            idata = self.instance_manager.load_instance(_name) if _name else None
            if not idata:
                return
            from anvil.core.nexus_categories import NexusCategoryCache
            inst_path = self.instance_manager.instances_path() / _name
            cache = NexusCategoryCache(inst_path)
            if not cache.load():
                return

        # Collect unique nexus_category IDs actually used by mods
        used_ids: set[int] = set()
        for entry in self._current_mod_entries:
            if entry.nexus_category > 0:
                used_ids.add(entry.nexus_category)

        # Build chip list: only categories that mods actually use
        chips: list[dict] = []
        seen: set[int] = set()
        for cid in sorted(used_ids):
            if cid in seen:
                continue
            seen.add(cid)
            name = cache.find_nexus_category(cid)
            if name:
                chips.append({"id": cid, "name": name})

        # Skip rebuild if chip set is unchanged — avoids visible re-layout flash
        new_ids = frozenset(c["id"] for c in chips)
        if getattr(self, "_last_nexus_chip_ids", None) == new_ids:
            return
        self._last_nexus_chip_ids = new_ids
        self._filter_panel.set_nexus_categories(chips)

    def _on_nexus_load_requested(self) -> None:
        """User clicked 'Laden' in filter panel — force-refresh Nexus categories."""
        if not self._nexus_api.has_api_key() or not self._current_plugin:
            self.statusBar().showMessage(tr("status.nexus_api_key_missing"), 5000)
            return
        nexus_slug = (
            getattr(self._current_plugin, "GameNexusName", "")
            or getattr(self._current_plugin, "GameShortName", "")
        )
        if nexus_slug:
            self.statusBar().showMessage(tr("status.nexus_categories_loading"), 3000)
            self._nexus_api.get_game_info(nexus_slug)

    def _ctx_reassign_category(self, row: int) -> None:
        """Assign Nexus category to mod (merge, not overwrite)."""
        entry = self._entry_for_row(row)
        if not entry or entry.nexus_id <= 0:
            return
        _name = self.instance_manager.current_instance()
        idata = self.instance_manager.load_instance(_name) if _name else None
        if not idata:
            return
        inst_path = self.instance_manager.instances_path() / _name
        from anvil.core.nexus_categories import NexusCategoryCache, assign_nexus_categories
        cache = NexusCategoryCache(inst_path)
        if not cache.load():
            self.statusBar().showMessage(
                tr("status.no_nexus_category"), 5000)
            return
        nexus_cat = entry.nexus_category
        if nexus_cat <= 0:
            self.statusBar().showMessage(
                tr("status.no_nexus_category"), 5000)
            return
        cat_mgr = self._filter_panel._category_manager
        if not cat_mgr:
            return
        added = assign_nexus_categories(entry.install_path, nexus_cat, cache, cat_mgr)
        if added:
            cat_name = cat_mgr.get_name(added[0]) if added else ""
            self.statusBar().showMessage(
                tr("status.category_assigned_single",
                   category=cat_name, name=entry.display_name or entry.name), 5000)
            self._filter_panel.set_categories(cat_mgr.all_categories())
            self._reload_mod_list()
        else:
            self.statusBar().showMessage(
                tr("status.category_assigned_single",
                   category="—", name=entry.display_name or entry.name), 5000)
