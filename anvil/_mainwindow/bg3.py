"""Hauptfenster: BG3-Zweige des Hauptfensters."""

from __future__ import annotations

from pathlib import Path

import configparser
import json
import sys

from PySide6.QtWidgets import QMessageBox, QMenu
from anvil.core.subprocess_env import host_open_path
from anvil.core.mod_entry import ModEntry
from anvil.core.lspk_parser import LSPKReader
from anvil.models.mod_list_model import mod_entry_to_row
from anvil.core import framework_state
from anvil.core.translator import tr


class _Bg3Mixin:
    def _build_bg3_file_lists(self) -> dict[str, list[dict]]:
        """Read file lists from all BG3 .pak files.

        Returns:
            Dict: UUID -> [{"rel": "path", "size": N}, ...]
            Paths are lowercase-normalized (BG3 runs under Proton/Windows).
        """
        result: dict[str, list[dict]] = {}
        if self._bg3_installer is None or self._bg3_installer._mods_path is None:
            return result
        mods_path = self._bg3_installer._mods_path
        if not mods_path.is_dir():
            return result

        reader = LSPKReader()
        for pak in mods_path.glob("*.pak"):
            metadata, file_list = reader.read_pak_full(pak)
            if metadata is None or not metadata.get("uuid"):
                continue
            uuid = metadata["uuid"].lower()
            # Normalize to lowercase for case-insensitive comparison
            normalized = [
                {"rel": f["rel"].lower(), "size": f["size"]}
                for f in file_list
            ]
            result[uuid] = normalized
        return result

    # ── BG3-specific methods ─────────────────────────────────────────

    def _ensure_bg3_mod_list(self) -> None:
        """Lazily create the BG3ModListView and add it to the stack."""
        if self._bg3_mod_list is not None:
            return
        from anvil.widgets.bg3_mod_list import BG3ModListView
        self._bg3_mod_list = BG3ModListView()
        self._mod_list_stack.addWidget(self._bg3_mod_list)

        # Connect signals
        self._bg3_mod_list.mod_activated.connect(self._on_bg3_mod_activated)
        self._bg3_mod_list.mod_deactivated.connect(self._on_bg3_mod_deactivated)
        self._bg3_mod_list.mods_reordered.connect(self._on_bg3_mods_reordered)
        self._bg3_mod_list.archives_dropped.connect(self._on_bg3_archives_dropped)
        self._bg3_mod_list.context_menu_requested.connect(self._on_bg3_context_menu)

    def _apply_bg3_instance(
        self, instance_name: str, data: dict, plugin, game_path,
    ) -> None:
        """Load a BG3 instance using the NORMAL ModListView.

        BG3 mods are converted to ModEntry objects so the standard
        mod list view, context menu, separators, and profile system
        all work automatically.  The BG3 installer handles the
        backend (bg3_modstate.json, modsettings.lsx, auto-deploy).
        """
        # Use normal mod list view — NOT the BG3-specific one
        self._mod_list_stack.setCurrentWidget(self._mod_list_view)
        # BG3 uses .pak files — tell the drop handler to accept them
        self._mod_list_view.set_extra_drop_extensions({".pak"})
        # BG3: Auto-Deploy — kein Deploy-Button noetig
        self._toolbar.deploy_sep.setVisible(False)
        self._toolbar.deploy_action.setVisible(False)
        self._toolbar.proton_action.setVisible(False)
        self._toolbar.merger_sep.setVisible(False)
        self._toolbar.merger_action.setVisible(False)
        # BG3 has no native Creation Engine plugin sorting
        self._toolbar.plugin_sort_sep.setVisible(False)
        self._toolbar.plugin_sort_action.setVisible(False)
        # Enable conflict highlighting on mod click
        s = self._settings()
        self._mod_list_view._tree._conflict_highlight_on_select = s.value(
            "ModList/conflict_highlight_on_select", True, type=bool)

        # Instance path
        instance_path = self._current_instance_path

        # Get the installer from the game plugin
        if plugin is None or not hasattr(plugin, "get_mod_installer"):
            self.statusBar().showMessage(
                "BG3: Game-Plugin nicht gefunden!", 5000,
            )
            return

        # Ensure plugin knows its store + path (may not be auto-detected
        # if the game drive is not mounted during startup)
        if not plugin.isInstalled():
            store = data.get("detected_store", "")
            if game_path and store:
                plugin.setGamePath(game_path, store=store)
            elif store:
                plugin.setGamePath(Path("/"), store=store)

        self._bg3_installer = plugin.get_mod_installer()
        self._bg3_installer._instance_path = instance_path

        # Check if Proton prefix exists
        if self._bg3_installer._mods_path is None:
            self.statusBar().showMessage(
                tr("status.bg3_proton_missing"), 8000,
            )

        # ── BG3 Profile laden (eigene, getrennt von anderen Games) ──
        profiles_dir = instance_path / ".profiles"
        profiles_dir.mkdir(parents=True, exist_ok=True)

        profile_folders = sorted(
            [d.name for d in profiles_dir.iterdir() if d.is_dir() and not d.is_symlink()],
        ) if profiles_dir.is_dir() else ["Default"]
        if not profile_folders:
            (profiles_dir / "Default").mkdir(exist_ok=True)
            profile_folders = ["Default"]

        order_file = profiles_dir / "profiles_order.json"
        if order_file.is_file():
            try:
                saved_order = json.loads(order_file.read_text())
                ordered = [p for p in saved_order if p in profile_folders]
                ordered += [p for p in profile_folders if p not in saved_order]
                profile_folders = ordered
            except (json.JSONDecodeError, TypeError):
                pass

        profile_name = data.get("selected_profile", "Default")
        if profile_name not in profile_folders:
            profile_name = profile_folders[0]

        self._profile_bar.set_profiles(profile_folders, active=profile_name)
        self._current_profile_path = instance_path / ".profiles" / profile_name

        # Load BG3 mods into the normal mod list view
        self._bg3_reload_mod_list()

        # Initial deploy: modsettings.lsx schreiben (BG3 überschreibt sie bei jedem Spielstart)
        self._bg3_installer.deploy()

        self._game_panel.set_instance_path(instance_path, profile_name=profile_name)

    def _bg3_save_separators(self, model=None) -> None:
        """Save BG3 separator positions to the current profile.

        Stores the UUID of the first mod AFTER the separator as anchor,
        so positions survive mod additions/removals.
        """
        if model is None:
            model = self._mod_list_view.source_model()
        if self._current_profile_path is None:
            return
        seps = []
        rows = model._rows
        for i, row in enumerate(rows):
            if row.is_separator:
                display = row.name  # display name
                raw_name = row.folder_name  # e.g. "My Group_separator"
                # Find the first non-separator mod after this separator
                before_uuid = ""
                for j in range(i + 1, len(rows)):
                    if not rows[j].is_separator:
                        before_uuid = rows[j].folder_name
                        break
                seps.append({
                    "name": raw_name.replace("_separator", "") if raw_name.endswith("_separator") else raw_name,
                    "display_name": display,
                    "color": row.color,
                    "before_uuid": before_uuid,
                    "child_count": row.child_count,
                })
        sep_file = self._current_profile_path / "bg3_separators.json"
        try:
            sep_file.write_text(
                json.dumps(seps, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            print(f"bg3: failed to save separators: {exc}", file=sys.stderr)

    def _bg3_mark_dirty(self) -> None:
        """Show and highlight the Deploy button (unsaved changes)."""
        from anvil.styles.dark_theme import theme_color
        self._toolbar.deploy_sep.setVisible(True)
        self._toolbar.deploy_action.setVisible(True)
        self._toolbar.deploy_btn.setStyleSheet(
            "QToolButton { color: %s; font-weight: bold; }"
            % theme_color("accent", "#4DE0D0")
        )

    def _bg3_mark_clean(self) -> None:
        """Remove highlight from Deploy button (no unsaved changes)."""
        self._toolbar.deploy_btn.setStyleSheet("")

    def _bg3_reload_mod_list(self) -> None:
        """Reload BG3 mods into the normal ModListView via ModEntry bridge."""
        print("bg3_sep: _bg3_reload_mod_list() CALLED", file=sys.stderr)
        if self._bg3_installer is None:
            print("bg3_sep: ABORT — no installer", file=sys.stderr)
            return

        # ── Capture live separator state from model before rebuild ──
        model = self._mod_list_view.source_model()
        live_seps = []
        rows = model._rows
        for i, row in enumerate(rows):
            if row.is_separator:
                before_uuid = ""
                for j in range(i + 1, len(rows)):
                    if not rows[j].is_separator:
                        before_uuid = rows[j].folder_name
                        break
                live_seps.append({
                    "name": row.folder_name.replace("_separator", "") if row.folder_name.endswith("_separator") else row.folder_name,
                    "display_name": row.name,
                    "color": getattr(row, "color", ""),
                    "before_uuid": before_uuid,
                    "child_count": row.child_count,
                })

        mod_list = self._bg3_installer.get_mod_list()

        # ── Convert BG3 mods to ModEntry objects ──
        entries: list[ModEntry] = []
        priority = 0
        for mod in mod_list["mods"]:
            entry = ModEntry(
                name=mod.get("uuid", ""),           # folder_name = UUID
                enabled=mod.get("enabled", False),
                priority=priority,
                display_name=mod.get("name", ""),
                version=mod.get("version64", mod.get("version", "")),
                author=mod.get("author", ""),
            )
            entries.append(entry)
            priority += 1

        # ── Add data-override mods BEFORE separator reinsertion ──
        # Data overrides must be in entries before separators are placed,
        # so separator anchors and "end of list" positions account for them.
        for ov in mod_list.get("data_overrides", []):
            ov_name = ov.get("name", "?")
            entry = ModEntry(
                name=ov_name,
                enabled=True,
                priority=priority,
                display_name=ov_name,
                is_direct_install=False,
                is_data_override=True,
            )
            entries.append(entry)
            priority += 1

        # ── Reinsert separators ──
        # Use live model data if available, fall back to file for initial load
        seps_to_use = live_seps
        print(f"bg3_sep: live_seps={len(live_seps)}, profile_path={self._current_profile_path}", file=sys.stderr)
        if not seps_to_use:
            sep_file = (self._current_profile_path / "bg3_separators.json") if self._current_profile_path else None
            if sep_file is not None and sep_file.is_file():
                try:
                    seps_to_use = json.loads(sep_file.read_text(encoding="utf-8"))
                except (ValueError, OSError):
                    seps_to_use = []

        if seps_to_use:
            uuid_to_idx = {e.name: i for i, e in enumerate(entries)}
            print(f"bg3_sep: {len(seps_to_use)} seps, {len(entries)} mods, source={'live' if live_seps else 'file'}", file=sys.stderr)
            offset = 0
            for sep in seps_to_use:
                sep_entry = ModEntry(
                    name=sep.get("name", "separator") + "_separator",
                    enabled=True,
                    priority=0,
                    is_separator=True,
                    display_name=sep.get("display_name", ""),
                    color=sep.get("color", ""),
                )
                anchor = sep.get("before_uuid", "")
                print(f"bg3_sep: '{sep.get('display_name')}' anchor='{anchor[:20]}' found={anchor in uuid_to_idx if anchor else 'no-anchor'}", file=sys.stderr)
                if anchor and anchor in uuid_to_idx:
                    pos = uuid_to_idx[anchor] + offset
                elif "position" in sep:
                    # Fallback for old format (absolute position)
                    pos = min(sep["position"], len(entries) + offset)
                else:
                    pos = len(entries) + offset
                entries.insert(pos, sep_entry)
                offset += 1
            for i, e in enumerate(entries):
                e.priority = i

        self._current_mod_entries = entries

        # ── Feed into normal model ──
        conflict_data = self._compute_conflict_data()
        mod_rows = [mod_entry_to_row(e, conflict_data) for e in entries]
        source_model = self._mod_list_view.source_model()
        source_model.set_mods(mod_rows)

        # ── Restore saved child_counts ──
        # set_mods() recalculates child_counts blindly (counts ALL mods
        # between separators).  Restore the user's intended grouping.
        if seps_to_use:
            sep_child_counts = {}
            for sep in seps_to_use:
                sep_name = sep.get("name", "separator") + "_separator"
                if "child_count" in sep:
                    sep_child_counts[sep_name] = sep["child_count"]
                elif not sep.get("before_uuid"):
                    # No anchor + no saved child_count = separator at end
                    # with no intended children (e.g. before data overrides)
                    sep_child_counts[sep_name] = 0
            if sep_child_counts:
                for row in source_model._rows:
                    if row.is_separator and row.folder_name in sep_child_counts:
                        row.child_count = sep_child_counts[row.folder_name]

        self._mod_list_view._proxy_model.set_mod_entries(entries)
        self._mod_list_view._tree._apply_separator_filter()
        self._update_active_count()

        # ── Update frameworks in the framework panel ──
        fw_list = mod_list.get("frameworks", [])
        # Data overrides that install into game dir (e.g. bin/NativeMods/)
        fw_items = list(fw_list)
        for ov in mod_list.get("data_override_frameworks", []):
            fw_items.append({
                "name": ov.get("name", "?"),
                "description": f"Data Override — {len(ov.get('files', []))} Dateien",
                "installed": True,
                **ov,
            })
        # Enrich with per-instance state (lock/active/version)
        if self._current_instance_path:
            for fw in fw_items:
                st = framework_state.get(
                    self._current_instance_path, fw.get("name", ""),
                )
                fw.setdefault("locked", st.get("locked", False))
                fw.setdefault("active", st.get("active", True))
                fw.setdefault("version", st.get("version", ""))
        self._mod_list_view.load_frameworks(fw_items)

    def _on_bg3_mod_activated(self, uuid: str) -> None:
        """Activate a BG3 mod (add to ModOrder + auto-deploy)."""
        if self._bg3_installer is None:
            return
        ok = self._bg3_installer.activate_mod(uuid)
        if ok:
            self._bg3_reload_mod_list()
            self.statusBar().showMessage(tr("status.mod_activated"), 3000)
        else:
            self.statusBar().showMessage(tr("status.mod_activation_failed"), 5000)

    def _on_bg3_mod_deactivated(self, uuid: str) -> None:
        """Deactivate a BG3 mod (remove from ModOrder + auto-deploy)."""
        if self._bg3_installer is None:
            return
        ok = self._bg3_installer.deactivate_mod(uuid)
        if ok:
            self._bg3_reload_mod_list()
            self.statusBar().showMessage(tr("status.mod_deactivated"), 3000)
        else:
            self.statusBar().showMessage(tr("status.mod_deactivation_failed"), 5000)

    def _on_bg3_mods_reordered(self, uuid_order: list[str]) -> None:
        """Reorder BG3 active mods (auto-deploy)."""
        if self._bg3_installer is None:
            return
        ok = self._bg3_installer.reorder_mods(uuid_order)
        if ok:
            self.statusBar().showMessage(tr("status.load_order_updated"), 3000)
        else:
            self.statusBar().showMessage(tr("status.load_order_failed"), 5000)
            self._bg3_reload_mod_list()

    def _on_bg3_archives_dropped(self, paths: list, insert_at: int | None = None) -> None:
        """Install BG3 mods from dropped archives/paks."""
        if self._bg3_installer is None:
            return

        # Capture reference entry for positioning before state changes
        ref_uuid = None
        ref_active = True
        if insert_at is not None and self._current_mod_entries:
            entries = self._current_mod_entries
            idx = insert_at
            while idx < len(entries) and getattr(entries[idx], "is_separator", False):
                idx += 1
            if idx < len(entries):
                ref_uuid = entries[idx].name  # UUID for BG3 entries
                ref_active = entries[idx].enabled

        installed = []
        for path_str in paths:
            archive_path = Path(path_str)

            # Check for duplicate (same UUID already installed)
            existing = self._bg3_installer.check_pak_duplicate(archive_path)
            if existing:
                reply = QMessageBox.question(
                    self,
                    tr("dialog.mod_exists"),
                    tr("bg3.mod_already_installed", name=existing["name"]),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if reply != QMessageBox.StandardButton.Yes:
                    continue
                # Remove old version before reinstalling
                self._bg3_installer.uninstall_mod(
                    existing["uuid"], existing.get("pak_file", ""),
                )

            result = self._bg3_installer.install_mod(archive_path)
            if result:
                mod_type = result.get("type", "pak")
                name = result.get("name", archive_path.name)
                uuid = result.get("uuid", "")
                installed.append((name, mod_type, uuid))
                # Mark download as installed in .meta file
                try:
                    meta_path = Path(str(path_str) + ".meta")
                    cp = configparser.ConfigParser()
                    cp.optionxform = str
                    if meta_path.is_file():
                        cp.read(str(meta_path), encoding="utf-8")
                    if not cp.has_section("General"):
                        cp.add_section("General")
                    cp.set("General", "installed", "true")
                    with open(meta_path, "w", encoding="utf-8") as f:
                        cp.write(f)
                except Exception as exc:
                    print(f"[BG3-META] Failed to write .meta: {exc}", flush=True)
            else:
                self.statusBar().showMessage(
                    tr("status.install_failed", name=archive_path.name), 5000,
                )

        # Position newly installed mods at drop target (always inactive)
        if ref_uuid and installed:
            for _name, mod_type, uuid in installed:
                if uuid and mod_type == "pak":
                    self._bg3_installer.insert_mod_at(uuid, ref_uuid, activate=False)

        if installed:
            self._bg3_reload_mod_list()
            names = ", ".join(n for n, _, _ in installed)
            types = set(t for _, t, _ in installed)
            if types == {"pak"}:
                self.statusBar().showMessage(tr("status.installed_inactive", names=names), 5000)
            else:
                self.statusBar().showMessage(tr("status.installed", names=names), 5000)

    def _on_bg3_deploy(self) -> None:
        """Deploy: validate and backup modsettings.lsx."""
        if self._bg3_installer is None:
            self.statusBar().showMessage(tr("status.no_bg3_installer"), 5000)
            return
        ok = self._bg3_installer.deploy()
        if ok:
            self._bg3_mark_clean()
            self.statusBar().showMessage(tr("status.modlist_exported_check"), 5000)
        else:
            self.statusBar().showMessage(tr("status.deploy_failed"), 5000)

    def _on_bg3_context_menu(self, global_pos, section: str, mod_data: dict) -> None:
        """BG3-specific context menu."""
        if self._bg3_installer is None:
            return

        # Extras section has its own menu
        if section == "extras":
            self._on_bg3_extras_context_menu(global_pos, mod_data)
            return

        has_mod = bool(mod_data.get("uuid"))
        menu = QMenu(self)

        act_activate = None
        act_deactivate = None
        if has_mod:
            # Unified list: show activate/deactivate based on mod's enabled state
            is_enabled = mod_data.get("enabled", False)
            if is_enabled:
                act_deactivate = menu.addAction(tr("context.deactivate"))
            else:
                act_activate = menu.addAction(tr("context.activate"))

            menu.addSeparator()
            act_uninstall = menu.addAction(tr("context.uninstall"))
        else:
            act_uninstall = None

        menu.addSeparator()
        act_explorer = menu.addAction(tr("context.open_file_manager"))
        act_explorer.setEnabled(has_mod)
        menu.addSeparator()
        act_reload = menu.addAction(tr("context.reload"))

        chosen = menu.exec(global_pos)
        if not chosen:
            return

        uuid = mod_data.get("uuid", "")
        filename = mod_data.get("filename", "")

        if chosen == act_reload:
            self._bg3_reload_mod_list()
            self.statusBar().showMessage(tr("status.mod_list_reloaded"), 3000)
        elif act_activate is not None and chosen == act_activate:
            self._on_bg3_mod_activated(uuid)
        elif act_deactivate is not None and chosen == act_deactivate:
            self._on_bg3_mod_deactivated(uuid)
        elif chosen == act_uninstall and uuid:
            name = mod_data.get("name", uuid)
            reply = QMessageBox.question(
                self, tr("dialog.uninstall_mod_title"),
                tr("dialog.uninstall_mod_message", name=name),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                ok = self._bg3_installer.uninstall_mod(uuid, filename)
                if ok:
                    self._bg3_reload_mod_list()
                    self.statusBar().showMessage(tr("status.uninstalled", name=name), 5000)
                else:
                    self.statusBar().showMessage(tr("status.uninstall_failed"), 5000)
        elif chosen == act_explorer:
            mods_path = self._bg3_installer._mods_path
            if mods_path and mods_path.is_dir():
                host_open_path(str(mods_path))

    def _on_bg3_extras_context_menu(self, global_pos, mod_data: dict) -> None:
        """Context menu for data-overrides and frameworks."""
        menu = QMenu(self)
        mod_type = mod_data.get("type", "")
        name = mod_data.get("name", "")

        act_uninstall = None
        if mod_type == "data_override" and name:
            act_uninstall = menu.addAction(tr("context.uninstall"))

        menu.addSeparator()
        act_reload = menu.addAction(tr("context.reload"))

        chosen = menu.exec(global_pos)
        if not chosen:
            return

        if chosen == act_reload:
            self._bg3_reload_mod_list()
            self.statusBar().showMessage(tr("status.mod_list_reloaded"), 3000)
        elif chosen == act_uninstall and name:
            reply = QMessageBox.question(
                self, tr("dialog.uninstall_data_override_title"),
                tr("dialog.uninstall_data_override_message", name=name),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                ok = self._bg3_installer.uninstall_data_override(name)
                if ok:
                    self._bg3_reload_mod_list()
                    self.statusBar().showMessage(tr("status.data_override_uninstalled", name=name), 5000)
                else:
                    self.statusBar().showMessage(tr("status.uninstall_failed"), 5000)
