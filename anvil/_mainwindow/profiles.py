"""Hauptfenster: Profile."""

from __future__ import annotations

from pathlib import Path

import json
import shutil

from PySide6.QtWidgets import QMessageBox
from anvil.widgets.toast import Toast
from anvil.core.profile_name import is_valid_profile_name, safe_profile_directory
from anvil.core.profile_settings import (
    clear_owner,
    local_inis_enabled,
    rename_owner,
    switch_profile_settings,
)
from anvil.core import mod_owners, shared_mods
from anvil.core.mod_list_io import read_active_mods, write_active_mods
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths


class _ProfilesMixin:
    def _on_profile_create_rejected(self, message_key: str, name: str) -> None:
        """Show why the profile bar refused a name."""
        Toast(self, tr(message_key, name=name))

    def _profile_creation_failed(self, name: str, reason: str) -> None:
        """Report a failed creation and drop the tab the bar added early.

        The profile bar inserts the new tab before this handler runs, so
        on failure the bar would keep showing a profile that does not
        exist on disk.
        """
        print(f"[Profiles] Could not create profile {name!r}: {reason}")
        # Longer than the default so the technical reason stays readable.
        Toast(self, tr("toast.profile_create_failed", error=reason), duration=8000)
        active = self._current_profile_path.name if self._current_profile_path else "Default"
        self._profile_bar.set_profiles(self._get_profile_list(), active=active)

    def _on_profile_created(self, name: str) -> None:
        """Handle new profile creation - create folder and copy Default's active_mods."""
        if not self._current_instance_path:
            self._profile_creation_failed(name, tr("toast.profile_no_instance"))
            return
        if not is_valid_profile_name(name):
            self._profile_creation_failed(name, tr("toast.profile_invalid_name"))
            return

        profiles_dir = _active_instance_paths(self).profiles
        try:
            new_profile_dir = safe_profile_directory(
                self._current_instance_path, name,
                profiles_root=profiles_dir,
            )
            new_profile_dir.mkdir(parents=True, exist_ok=True)
        except (ValueError, OSError) as exc:
            self._profile_creation_failed(name, str(exc))
            return

        # ── BG3-Weiche: bg3_modstate.json kopieren statt active_mods.json ──
        if self._bg3_installer is not None:
            try:
                state_src = self._bg3_installer._state_file_path()
                if state_src and state_src.is_file():
                    shutil.copy2(state_src, new_profile_dir / "bg3_modstate.json")
                # Copy separators too
                if self._current_profile_path:
                    sep_src = self._current_profile_path / "bg3_separators.json"
                    if sep_src.is_file():
                        shutil.copy2(sep_src, new_profile_dir / "bg3_separators.json")
            except OSError as exc:
                self._profile_creation_failed(name, str(exc))
                return
            self._on_profile_changed(name)
            Toast(self, tr("toast.profile_created", name=name))
            return

        # ── Standard path ──
        # Ein frueheres Profil gleichen Namens (geloescht, aus einer Sicherung)
        # soll dem neuen keine geteilten Mods vererben.
        shared_mods.remove_profile(profiles_dir, name)
        mod_owners.remove_profile(profiles_dir, name)
        # Copy active_mods.json from Default profile (basis template)
        default_profile = profiles_dir / "Default"
        default_active = default_profile / "active_mods.json"
        try:
            if default_active.exists():
                shutil.copy(default_active, new_profile_dir / "active_mods.json")
            else:
                # If Default has no active_mods.json yet, create one with current state
                active_mods = {e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}
                write_active_mods(new_profile_dir, active_mods)

            # Plugin activation and order are profile-specific too.
            default_plugins = default_profile / "plugins.txt"
            if default_plugins.is_file():
                shutil.copy2(default_plugins, new_profile_dir / "plugins.txt")
        except OSError as exc:
            self._profile_creation_failed(name, str(exc))
            return

        # Switch to new profile
        self._on_profile_changed(name)
        Toast(self, tr("toast.profile_created", name=name))

    def _on_profile_renamed(self, old_name: str, new_name: str) -> None:
        """Handle profile rename - rename folder on disk."""
        if (
            not self._current_instance_path
            or not is_valid_profile_name(old_name)
            or not is_valid_profile_name(new_name)
        ):
            return

        profiles_dir = _active_instance_paths(self).profiles
        try:
            old_path = safe_profile_directory(
                self._current_instance_path, old_name,
                profiles_root=profiles_dir,
            )
            new_path = safe_profile_directory(
                self._current_instance_path, new_name,
                profiles_root=profiles_dir,
            )
        except ValueError:
            return

        def reject_rename(message: str) -> None:
            names = [tab.text() for tab in self._profile_bar._tabs]
            restored = [
                old_name if name == new_name else name for name in names
            ]
            active = (
                old_name
                if self._profile_bar._active_profile == new_name
                else self._profile_bar._active_profile
            )
            self._profile_bar.set_profiles(restored, active=active)
            QMessageBox.warning(
                self, tr("error.rename_failed_title"), message
            )

        if not old_path.exists() or new_path.exists():
            reject_rename(tr("error.rename_failed_title"))
            return
        try:
            old_path.rename(new_path)
        except OSError as exc:
            reject_rename(str(exc))
            return
        rename_owner(self._profile_settings_files(), old_path, new_path)
        # Ziele eines frueheren Profils gleichen Namens nicht erben
        shared_mods.remove_profile(profiles_dir, new_name)
        shared_mods.rename_profile(profiles_dir, old_name, new_name)
        mod_owners.rename_profile(profiles_dir, old_name, new_name)

        # Update every active-profile consumer together.
        if self._current_profile_path and self._current_profile_path.name == old_name:
            self._current_profile_path = new_path
            current_instance = self.instance_manager.current_instance()
            if current_instance:
                data = self.instance_manager.load_instance(current_instance)
                if data:
                    data["selected_profile"] = new_name
                    self.instance_manager.save_instance(current_instance, data)
            self._game_panel.set_instance_path(
                self._current_instance_path, profile_name=new_name
            )

        Toast(self, tr("toast.profile_renamed", old=old_name, new=new_name))

    def _on_profile_changed(self, name: str) -> None:
        """Handle profile switch - update checkboxes only, keep order.

        The global modlist.txt (load order) is shared across profiles.
        Only active_mods.json differs per profile.
        """
        if not self._current_instance_path or not is_valid_profile_name(name):
            return

        profiles_dir = _active_instance_paths(self).profiles
        try:
            new_profile_path = safe_profile_directory(
                self._current_instance_path, name,
                profiles_root=profiles_dir,
            )
        except ValueError:
            return
        new_profile_path.mkdir(parents=True, exist_ok=True)
        # The active profile was just deleted — nothing left to save into
        if self._current_profile_path and not self._current_profile_path.is_dir():
            self._current_profile_path = None

        # ── BG3-Weiche: bg3_modstate.json pro Profil ──
        if self._bg3_installer is not None:
            # Save current state to OLD profile
            if self._current_profile_path and self._current_profile_path != new_profile_path:
                self._bg3_save_separators()
                state_src = self._bg3_installer._state_file_path()
                if state_src and state_src.is_file():
                    shutil.copy2(state_src, self._current_profile_path / "bg3_modstate.json")
            self._swap_profile_settings(self._current_profile_path, new_profile_path)

            # Update profile path
            self._current_profile_path = new_profile_path

            # Restore state from NEW profile (if it has one)
            saved_state = new_profile_path / "bg3_modstate.json"
            state_dst = self._bg3_installer._state_file_path()
            if saved_state.is_file() and state_dst:
                shutil.copy2(saved_state, state_dst)

            # Save selected profile
            current_instance = self.instance_manager.current_instance()
            if current_instance:
                data = self.instance_manager.load_instance(current_instance)
                if data:
                    data["selected_profile"] = name
                    self.instance_manager.save_instance(current_instance, data)

            self._bg3_reload_mod_list()
            self._game_panel.set_instance_path(self._current_instance_path, profile_name=name)
            return

        # ── Standard path ──
        # 1. Save current active mods to OLD profile before switching
        if self._current_profile_path and self._current_profile_path != new_profile_path:
            active_mods = {e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}
            write_active_mods(self._current_profile_path, active_mods)

        # 1b. Save collapsed separators to OLD profile before switching
        s = self._settings()
        if s.value("ModList/collapse_per_profile", False, type=bool) and self._current_profile_path:
            collapsed_list = sorted(self._mod_list_view._tree._collapsed_separators)
            old_ui_state = self._current_profile_path / "ui_state.json"
            try:
                old_ui_state.write_text(json.dumps({"collapsed_separators": collapsed_list}))
            except OSError:
                pass

        # 2. Update profile path
        old_profile_path = self._current_profile_path
        self._current_profile_path = new_profile_path

        # 2b. Load groups for new profile
        self._group_manager.load(self._current_profile_path)
        if self._current_instance_path:
            mods_dir = _active_instance_paths(self).mods
            if mods_dir.is_dir():
                existing_folders = {d.name for d in mods_dir.iterdir() if d.is_dir()}
                self._group_manager.cleanup_orphans(existing_folders)

        # 3. Save selected profile to instance data
        current_instance = self.instance_manager.current_instance()
        if current_instance:
            data = self.instance_manager.load_instance(current_instance)
            if data:
                data["selected_profile"] = name
                self.instance_manager.save_instance(current_instance, data)

        # 4. Load active mods from new profile and update checkboxes only.
        # Vorher die geteilten Mods aus Default eintragen.
        if self._sync_all_profiles():
            self._refresh_profile_counts()
        new_active = read_active_mods(self._current_profile_path)
        self._apply_active_state(new_active)
        # In Default stehen alle Mods in der Liste, anderswo fehlen die
        # geteilten -- dann muss die Liste neu aufgebaut werden. Ebenso,
        # wenn Frameworks im Bereich stehen: deren Haken ist je Profil anders.
        if self._shared_view_stale() or (self._shared_namen - self._shared_geteilt):
            self._refresh_shared_view()

        # 5. Collapsed separators für neues Profil laden
        if s.value("ModList/collapse_per_profile", False, type=bool) and self._current_profile_path:
            ui_state_file = self._current_profile_path / "ui_state.json"
            if ui_state_file.is_file():
                try:
                    ui_state = json.loads(ui_state_file.read_text())
                    saved_collapsed = ui_state.get("collapsed_separators", [])
                except (json.JSONDecodeError, OSError):
                    saved_collapsed = []
            else:
                saved_collapsed = []
            tree = self._mod_list_view._tree
            if isinstance(saved_collapsed, list) and saved_collapsed:
                tree._collapsed_separators = set(str(x) for x in saved_collapsed)
            else:
                tree._collapsed_separators.clear()
            tree._apply_separator_filter()

        # 6. Clean up the old profile's deployment — the new one goes out on game start
        self._redeploy_timer.stop()
        if self._game_running or self._game_panel.is_game_running():
            print("[PURGE] profile switch while the game may run — "
                  "deployment kept", flush=True)
        else:
            purge = self._game_panel.silent_purge()
            self._swap_profile_settings(old_profile_path, new_profile_path,
                                        purge=purge)
        self._game_panel.set_instance_path(self._current_instance_path, profile_name=name)
        self._sync_separator_deploy_paths()
        self._sync_keep_file_name_mods()
        # The new profile has to reach the game directory now: with
        # keep-deployed on, the user may never launch through Anvil again.
        # Runs after the separator routes are synced, or it would deploy
        # the new profile along the old paths.
        if self.keeps_mods_deployed() and not (
                self._game_running or self._game_panel.is_game_running()):
            print("[PURGE] keep-deployed is on — deploying the new profile",
                  flush=True)
            self._game_panel.silent_deploy()

    def _purge_left_clean_settings(self, purge) -> bool:
        if purge is not None and not getattr(purge, "success", False):
            print("[PROFILE] purge failed — game settings not swapped",
                  flush=True)
            return False
        # The custom INI only holds the user's own values after a clean purge
        if not self._game_panel.ini_restored():
            print("[PROFILE] custom INI still holds Anvil entries — "
                  "game settings not swapped", flush=True)
            return False
        return True

    def _profile_settings_files(self) -> list[Path]:
        if self._current_plugin is None:
            return []
        try:
            return self._current_plugin.profileSettingsFiles()
        except OSError:
            return []

    def _swap_profile_settings(self, old_profile: Path | None,
                               new_profile: Path, purge=None) -> None:
        """Hand the game the new profile's own settings files.

        *purge* is the result of the purge that ran just before, if any.
        """
        if self._game_running or self._game_panel.is_game_running():
            print("[PROFILE] game may run — game settings not swapped",
                  flush=True)
            return
        files = self._profile_settings_files()
        if not files:
            return
        current_instance = self.instance_manager.current_instance()
        idata = (self.instance_manager.load_instance(current_instance)
                 if current_instance else None)
        if not local_inis_enabled(idata):
            # The live files are global now — a stale owner would get
            # them filed under its name once the option is back on
            clear_owner(files)
            return
        if not self._purge_left_clean_settings(purge):
            self.statusBar().showMessage(
                tr("status.profile_settings_failed"), 8000)
            return
        errors = switch_profile_settings(files, old_profile, new_profile)
        for err in errors:
            print(f"[PROFILE] game settings: {err}", flush=True)
        if errors:
            self.statusBar().showMessage(
                tr("status.profile_settings_failed"), 8000)

    def _apply_active_state(self, active_mods: set[str]) -> None:
        """Update checkbox state for all mods without reloading.

        Args:
            active_mods: Set of mod names that should be enabled.
        """
        # Update internal entries
        for entry in self._current_mod_entries:
            entry.enabled = entry.name in active_mods

        # Update model rows to reflect new state
        model = self._mod_list_view.source_model()
        for i, row_data in enumerate(model._rows):
            folder = row_data.folder_name
            new_enabled = folder in active_mods
            if row_data.enabled != new_enabled:
                row_data.enabled = new_enabled

        # Notify view that data changed
        model.dataChanged.emit(
            model.index(0, 0),
            model.index(model.rowCount() - 1, model.columnCount() - 1),
        )

        self._update_active_count()

    def _on_profile_deleted(self, name: str) -> None:
        """Handle profile deletion request."""
        if not self._current_instance_path or not is_valid_profile_name(name):
            return

        profiles_dir = _active_instance_paths(self).profiles
        try:
            profile_path = safe_profile_directory(
                self._current_instance_path, name,
                profiles_root=profiles_dir,
            )
        except ValueError:
            return

        # Profil-Ordner löschen
        if profile_path.exists():
            try:
                shutil.rmtree(profile_path)
            except OSError as e:
                Toast(self, tr("toast.delete_error", error=e.strerror))
                return

        shared_mods.remove_profile(profiles_dir, name)
        # Seine Mods gehen nach Default -- verloren geht nichts
        mod_owners.remove_profile(profiles_dir, name)

        # Gelöschtes Profil aus Order-Datei entfernen
        order_file = profiles_dir / "profiles_order.json"
        if order_file.exists():
            try:
                saved_order = json.loads(order_file.read_text())
                if name in saved_order:
                    saved_order.remove(name)
                    order_file.write_text(json.dumps(saved_order, indent=2))
            except (json.JSONDecodeError, TypeError):
                pass

        # Profile neu laden
        profile_folders = sorted([d.name for d in profiles_dir.iterdir() if d.is_dir() and not d.is_symlink()])
        if not profile_folders:
            (profiles_dir / "Default").mkdir(exist_ok=True)
            profile_folders = ["Default"]

        # Gespeicherte Reihenfolge anwenden
        if order_file.exists():
            try:
                saved_order = json.loads(order_file.read_text())
                ordered = [p for p in saved_order if p in profile_folders]
                ordered += [p for p in profile_folders if p not in saved_order]
                profile_folders = ordered
            except (json.JSONDecodeError, TypeError):
                pass

        # Wenn gelöschtes Profil aktiv war → erstes verbleibendes wählen
        was_active = self._current_profile_path and self._current_profile_path.name == name
        new_active = profile_folders[0] if was_active else self._profile_bar._active_profile

        self._profile_bar.set_profiles(profile_folders, active=new_active)

        if was_active:
            self._on_profile_changed(new_active)
        elif self._separation_on():
            # Die Mods des geloeschten Profils gehoeren jetzt Default
            self._refresh_shared_view()

        Toast(self, tr("toast.profile_deleted", name=name))

    def _get_profile_list(self) -> list[str]:
        """Profil-Liste von Disk lesen (mit gespeicherter Reihenfolge)."""
        if not self._current_instance_path:
            return ["Default"]
        profiles_dir = _active_instance_paths(self).profiles
        if not profiles_dir.is_dir():
            return ["Default"]
        profile_folders = sorted([d.name for d in profiles_dir.iterdir() if d.is_dir() and not d.is_symlink()])
        if not profile_folders:
            return ["Default"]
        order_file = profiles_dir / "profiles_order.json"
        if order_file.exists():
            try:
                saved_order = json.loads(order_file.read_text())
                ordered = [p for p in saved_order if p in profile_folders]
                ordered += [p for p in profile_folders if p not in saved_order]
                profile_folders = ordered
            except (json.JSONDecodeError, TypeError):
                pass
        return profile_folders

    def _on_profiles_reordered(self, order: list[str]) -> None:
        """Handle profile reorder via drag & drop."""
        if not self._current_instance_path:
            return

        profiles_dir = _active_instance_paths(self).profiles
        order_file = profiles_dir / "profiles_order.json"
        order_file.write_text(json.dumps(order, indent=2))
