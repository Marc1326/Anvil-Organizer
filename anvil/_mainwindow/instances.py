"""Hauptfenster: Erster Start und Instanzwechsel."""

from __future__ import annotations

from pathlib import Path

import json

from PySide6.QtCore import QTimer
from anvil.core.ui_helpers import _center_on_parent
from anvil.widgets.toast import Toast
from anvil.core.instance_paths import resolve_instance_paths
from anvil.core._mod_deployer import originals
from anvil.core.mod_entry import scan_mods_directory
from anvil.core.mod_list_io import (
    ensure_global_modlist, ensure_profile_modlists, fill_missing_profile_modlists,
    profile_modlists_active, read_global_modlist, read_profile_modlist,
    shared_changed_elsewhere, write_global_modlist, write_profile_modlist,
)
from anvil.version import APP_VERSION
from anvil.core.nxm_handler import get_nxm_arg
from anvil.core.desktop_shortcut import get_launch_instance_arg
from anvil.core.modindex import ModIndex
from anvil.models.mod_list_model import mod_entry_to_row
from anvil.widgets.instance_wizard import CreateInstanceWizard
from anvil.core import framework_state
from anvil.core.translator import tr
from anvil.core.mod_deployer import matches_direct_install as _matches_direct_install
from anvil._mainwindow.helpers import (
    _main,
    _blocking_unavailable_storage, _ensure_list, _missing_downloads,
)


class _InstancesMixin:
    # ── Instance switching ────────────────────────────────────────────

    def _check_first_start(self) -> None:
        """Open wizard on first start or load current instance.

        Also performs crash-recovery: if a stale deploy manifest
        exists from a previous session that didn't shut down cleanly,
        purge it before loading.
        """
        # Crash-recovery: purge stale deployments from previous sessions
        self._crash_recovery_purge()
        from anvil.widgets.overlay_helper_check import warn_old_helper
        QTimer.singleShot(0, lambda: warn_old_helper(self))

        if not self.instance_manager.list_instances():
            # No instances yet — open wizard directly
            wizard = CreateInstanceWizard(
                self, self.instance_manager, self.plugin_loader,
                self.icon_manager,
            )
            _center_on_parent(wizard)
            wizard.exec()
            if wizard.created_instance:
                self.switch_instance(wizard.created_instance)
                return

        # Load current instance (if any) — switch_instance kapselt Fehler selbst ab
        current = self.instance_manager.current_instance()
        if current:
            self.switch_instance(current)
        else:
            self._status_bar.clear_instance()

        # Check for nxm:// URL passed via command line (mod or collection)
        nxm_raw = get_nxm_arg()
        if nxm_raw:
            self.handle_nxm_url(nxm_raw)

        # Check for --launch-instance passed via command line (Shortcut-Button, #24)
        launch_inst = get_launch_instance_arg()
        if launch_inst:
            QTimer.singleShot(0, lambda n=launch_inst: self.launch_instance_shortcut(n))

    def _crash_recovery_purge(self) -> None:
        """Clean every game directory before anything is loaded.

        Mods only belong in the game directory while the game runs.  If
        the app crashed or was killed, links may still be sitting there
        — purge what a manifest covers, then sweep up anything an older
        run left behind without one.

        A game started from an earlier Anvil session may still be running,
        so every directory with a live deployment is checked first: the
        watch target does not survive a restart, and this purge would
        otherwise pull the files out from under it.
        """
        from anvil.core.mod_deployer import ModDeployer
        from anvil.core.game_process import find_game_process, plugin_watch_target
        from anvil.core.overlay_deployer import OverlayDeployer
        from PySide6.QtWidgets import QMessageBox
        for entry in self.instance_manager.list_instances():
            name = entry.get("name", "") if isinstance(entry, dict) else str(entry)
            if not name:
                continue
            instance_path = self.instance_manager.instances_path() / name
            data = self.instance_manager.load_instance(name)
            game_path_str = data.get("game_path", "") if data else ""
            if not game_path_str:
                continue
            game_path = Path(game_path_str)
            if not game_path.is_dir():
                continue
            short_name = data.get("game_short_name", "") if data else ""
            plugin = self.plugin_loader.get_game(short_name) if short_name else None
            # Ohne Plugin kann Anvil das Spiel gar nicht gestartet haben —
            # dann bleibt es beim Aufräumen wie bisher.
            app_id, binary = plugin_watch_target(plugin)
            if app_id or binary:
                pid, reliable = find_game_process(app_id, binary)
                if pid is not None or not reliable:
                    print(
                        f"[PURGE] {name}: game may still be running — "
                        "deployment kept",
                        flush=True,
                    )
                    continue
            paths = resolve_instance_paths(instance_path, data)
            # Ein Overlay überlebt Anvil als Kernel-Mount -- bliebe er hängen,
            # landete z. B. ein Steam-Update in .overwrite statt im Spiel.
            overlay = OverlayDeployer(instance_path, game_path,
                                      overwrite_path=paths.overwrite)
            if overlay.is_deployed() or overlay.mount_conf_path.is_file():
                weg = overlay.purge()
                print(f"[PURGE] {name}: leftover overlay removed="
                      f"{weg.success} {weg.errors[:2]}", flush=True)
                if weg.overlay_still_mounted:
                    # Erst zeigen, wenn das Fenster steht
                    text = tr("overlay.leftover_failed", name=name,
                              detail="\n".join(weg.errors[:3]))
                    QTimer.singleShot(0, lambda t=text: QMessageBox.warning(
                        self, tr("settings.deploy_overlay"), t))
            has_manifest = (instance_path / ModDeployer.MANIFEST_NAME).is_file()
            deployer = ModDeployer(
                instance_path,
                game_path,
                mods_path=paths.mods,
                profiles_path=paths.profiles,
            )
            # Auch nur der Merkzettel (abgebrochener Deploy): Originale zurück
            if has_manifest or (instance_path / originals.JOURNAL_NAME).is_file():
                deployer.purge()
            orphans = deployer.remove_orphaned_links()
            if orphans:
                print(
                    f"[PURGE] {name}: removed {orphans} leftover link(s)",
                    flush=True,
                )

    def _purge_on_leave(self, next_instance: str | None) -> None:
        """Mods aus dem Spielordner nehmen, bevor die Instanz wechselt."""
        if self._game_running or self._game_panel.is_game_running():
            print("[PURGE] instance switch while the game may run — "
                  "deployment kept", flush=True)
            return
        # Keep-deployed belongs to one game only: the mods go out and the
        # flag drops, so the choice has to be made again per game.
        leaving = self.instance_manager.current_instance()
        weg = self._game_panel.silent_purge()
        if getattr(weg, "overlay_still_mounted", False) is True:
            # Eine hängende Schicht sieht man nicht -- also sagen, aber erst
            # nach dem Wechsel (kein Dialog mitten im Abbau)
            from PySide6.QtWidgets import QMessageBox
            text = tr("overlay.leftover_failed", name=leaving or "",
                      detail="\n".join(weg.errors[:3]))
            QTimer.singleShot(0, lambda: QMessageBox.warning(
                self, tr("settings.deploy_overlay"), text))
        if leaving and leaving != next_instance:
            self._lift_keep_deployed(leaving)

    def _teardown_current_instance(self, next_instance: str | None = None) -> None:
        """Phase 1: Alten Instance-State sichern und leeren.

        *next_instance*: wohin es danach geht. Dieselbe Instanz (z. B. nach
        OK in den Einstellungen) ist kein Spielwechsel -- dann bleibt
        „Mods dauerhaft im Spielordner lassen“ an.

        Reihenfolge ist KRITISCH:
        - Timer stoppen VOR Purge (sonst deployed Timer nach Purge nochmal)
        - Async-Queues leeren VOR State-Nullung (Callbacks pruefen Queues)
        - State speichern VOR Model-Clearing (sonst werden leere Daten gespeichert)
        - Purge VOR State-Nullung (braucht _deployer und _current_plugin)
        """
        # ── Schritt 1: Timer stoppen ──
        self._redeploy_timer.stop()
        # Ein Fenster „Ordner fehlt“ gehört zum alten Stand
        self._close_missing_windows()

        # ── Schritt 2: Asynchrone Operationen abbrechen ──
        # Nexus-API Queues leeren + active-Flags auf False
        self._fw_query_queue.clear()
        self._fw_query_active = False
        if hasattr(self, "_batch_query_queue"):
            self._batch_query_queue.clear()
        if hasattr(self, "_batch_query_active"):
            self._batch_query_active = False
        self._updates_stop(wait=False)
        self._update_batch_abort()
        self._collection_abort()
        self._update_requests.clear()
        self._update_mod_requests.clear()
        self._fw_updates_stop(wait=False)
        self._game_patch_stop(wait=False)
        self._crash_help_stop(wait=False, keep_vram=(
            self._current_instance_path is not None and self._current_instance_path.name == next_instance))
        self._wardrobe_instance_changed()
        self._fw_update_requests.clear()
        self._fw_update_mod_requests.clear()
        # REDmod-Prozess abbrechen falls aktiv
        self._game_panel.cancel_redmod_if_running()

        # ── Schritt 3: State speichern (VOR Daten-Clearing!) ──
        # Nur wenn eine aktive Instanz existiert (nicht beim ersten Start)
        if self._current_instance_path is not None:
            # Mod-Reihenfolge sichern (non-BG3)
            if self._bg3_installer is None and self._current_mod_entries:
                self._write_current_modlist()
            # BG3-Trenner sichern
            if self._bg3_installer is not None:
                self._bg3_save_separators()
            # Collapsed Separators + Splitter + Filter-State sichern
            self._save_ui_state()

        # ── Schritt 4: Deploy purgen ──
        # silent_purge() braucht _deployer und _current_plugin (noch nicht None!)
        # Läuft das Spiel noch, bleibt alles liegen — der nächste Start räumt auf.
        self._purge_on_leave(next_instance)

        # ── Schritt 5: Model leeren ──
        self._mod_list_view.clear_mods()
        # Auch der Presets-Bereich, sonst stehen beim Spielwechsel die
        # Presets der alten Instanz unter der neuen Liste.
        self._mod_list_view.load_presets([])
        self._preset_namen = set()
        self._shared_namen = set()
        self._shared_forced = set()
        self._owner_hidden = set()
        self._sleep_hidden = set()
        self._main_view = self._bl_view = False
        _main(self, '_main_set_read_only', False)
        _main(self, '_bl_mark_view', False)
        self._owner_block = set()
        self._owner_forbidden = set()
        self._stray_presets_of = {}

        # Collapsed Separators leeren (KERN-FIX fuer den gemeldeten Bug)
        self._mod_list_view._tree._collapsed_separators.clear()

        # Highlighted/Conflict Rows leeren (Indices werden im neuen Game ungueltig)
        model = self._mod_list_view.source_model()
        model._highlighted_rows.clear()
        model._conflict_win_rows.clear()
        model._conflict_lose_rows.clear()

        # ── Schritt 6: Filter + Suche zuruecksetzen ──
        self._filter_panel.reset_all()
        self._mod_search.clear()

        # ── Schritt 7: State-Variablen nullen ──
        self._current_mod_entries = []
        self._mod_list_view.set_also_in_available(False)
        self._current_profile_path = None
        self._current_instance_path = None
        self._current_instance_paths = None
        self._current_downloads_path = None
        self._current_plugin = None
        self._current_game_path = None
        self._bg3_installer = None
        self._mod_index = None
        # Kopplungs-Anzeige des alten Spiels weg -- BG3 und „kein Spiel“
        # setzen sie sonst nie neu
        self._refresh_coupling_ui()
        self._search_reset()

    def switch_instance(self, instance_name: str) -> bool:
        """Switch to a different instance and update all UI components.

        Called by the toolbar after the instance manager dialog closes.
        2-phase approach: teardown old state, then apply new state.

        Args:
            instance_name: Name of the instance to switch to.
        """
        gleich = self.instance_manager.current_instance() == instance_name
        if not _main(self, "_ci_switch_saves", instance_name, default=True):
            return False    # Spielstände der Neben-Instanz ließen sich nicht tauschen
        self._teardown_current_instance(next_instance=instance_name)
        try:
            deploy_ok = self._apply_instance(instance_name)
        except Exception as e:  # noqa: BLE001 — kaputte Instanz darf die App nicht abschießen
            import traceback
            self._log_panel.add_log(
                "error",
                f"Instanz '{instance_name}' konnte nicht geladen werden: {e}",
            )
            print(
                f"[MainWindow] Instanz-Load fehlgeschlagen ({instance_name}):\n"
                f"{traceback.format_exc()}"
            )
            # Vollständiger "Kein Spiel"-Reset, damit kein halb-geladener UI-Zustand bleibt.
            try:
                self._apply_instance("")
            except Exception:  # noqa: BLE001
                self._status_bar.clear_instance()
            if hasattr(self, "_instance_dropdown"):
                self._instance_dropdown.refresh_current()
            return False
        # Erst nach erfolgreichem Laden persistieren — sonst zeigt .current bei
        # einem Fehler auf eine kaputte Instanz und die App startet nicht mehr.
        self.instance_manager.set_current_instance(instance_name)
        if hasattr(self, "_instance_dropdown"):
            self._instance_dropdown.refresh_current()
        if gleich and deploy_ok and self.keeps_mods_deployed():
            # Der Abbau hat aufgeraeumt -- im Dauer-Modus muessen die Mods
            # wieder hinaus (ausser Default ist die Sammlung)
            self._do_redeploy()
        return deploy_ok

    def _apply_instance(self, instance_name: str) -> bool:
        """Load instance data and update all widgets.

        Phase 2 of instance switching: builds new state.
        Expects _teardown_current_instance() to have been called first
        (via switch_instance) so the model/state is already clean.

        Args:
            instance_name: Name of the instance to apply.
        """
        data = self.instance_manager.load_instance(instance_name)
        if not data:
            self.setWindowTitle(f"Anvil Organizer v{APP_VERSION}")
            self._game_panel.update_game("Kein Spiel ausgewählt", None)
            self._mod_list_view.clear_mods()
            self._mod_list_view.set_also_in_available(False)
            self._current_mod_entries = []
            self._current_profile_path = None
            self._current_instance_path = None
            self._current_downloads_path = None
            self._current_plugin = None
            self._current_game_path = None
            self._mod_index = None
            self._bg3_installer = None
            self._mod_list_view.set_extra_drop_extensions(set())
            self._mod_list_view.set_view_features_enabled(True)
            # Sonst bliebe die Auskunft des vorigen Spiels stehen.
            self._mod_list_view.source_model().set_load_order_plugin(None)
            self._update_order_hint()
            self._toolbar.deploy_sep.setVisible(False)
            self._toolbar.deploy_action.setVisible(False)
            self._toolbar.proton_action.setVisible(False)
            self._toolbar.merger_sep.setVisible(False)
            self._toolbar.merger_action.setVisible(False)
            self._toolbar.plugin_sort_sep.setVisible(False)
            self._toolbar.plugin_sort_action.setVisible(False)
            self._mod_list_stack.setCurrentWidget(self._mod_list_view)
            self._update_active_count()
            self._status_bar.clear_instance()
            self._act_reshade.setEnabled(False)
            self._crash_help_update_action()
            return False

        game_name = data.get("game_name", instance_name)
        short_name = data.get("game_short_name", "")
        store = data.get("detected_store", "")
        game_path_str = data.get("game_path", "")

        # Find the game plugin and path
        game_path: Path | None = None
        if game_path_str:
            p = Path(game_path_str)
            if p.is_dir():
                game_path = p
            elif p.is_file() and p.suffix.lower() == ".exe":
                game_path = p.parent

        plugin = self.plugin_loader.get_game(short_name) if short_name else None
        self._current_plugin = plugin
        self._current_game_path = game_path
        if plugin is not None:
            # Vor der Programmliste: Script Extender aus der Ablage zählen mit
            plugin.setFrameworkInstance(self.instance_manager.instances_path() / instance_name)

        # Sync plugin game path with instance config (instance may store a
        # different path than what detectGame() found via store detection)
        if plugin is not None and game_path is not None:
            plugin.setGamePath(game_path, store=store if store else None)

        # ReShade menu item: enable when game path is available
        self._act_reshade.setEnabled(game_path is not None)

        # Spielpfad war konfiguriert, ist aber aktuell nicht verfügbar (Laufwerk
        # nicht gemountet / Spiel deinstalliert). Instanz lädt trotzdem, damit der
        # Pfad in den Einstellungen korrigiert werden kann.
        if game_path is None and game_path_str:
            Toast(self, tr("toast.game_path_missing"))

        # 1. Title
        self.setWindowTitle(f"{game_name} \u2013 Anvil Organizer v{APP_VERSION}")
        self._log_panel.add_log("info", f"Instanz geladen: {game_name}")

        # 2. Game panel — real directory contents + executables + icons
        inst_dir = self.instance_manager.instances_path() / instance_name
        self._game_panel.update_game(
            game_name, game_path, plugin, self.icon_manager, short_name,
            instance_dir=inst_dir,
            instance_cover_image=data.get("cover_image", ""),
            instance_cover_color=data.get("cover_color", ""),
        )

        # 3. Instance path
        self._current_instance_path = self.instance_manager.instances_path() / instance_name
        instance_path = self._current_instance_path
        self._current_instance_paths = resolve_instance_paths(instance_path, data)
        instance_paths = self._current_instance_paths
        unavailable_storage = _blocking_unavailable_storage(instance_paths, data)
        if unavailable_storage is not None:
            self._current_profile_path = None
            self._current_downloads_path = instance_paths.downloads
            self._current_mod_entries = []
            self._mod_list_view.set_also_in_available(False)
            self._mod_index = None
            self._crash_help_update_action(available=False)   # ohne Mods gibt es nichts auszuwerten
            self._game_panel.set_downloads_path(
                instance_paths.downloads,
                instance_paths.mods,
                instance_paths.profiles,
                instance_paths.overwrite,
            )
            # Downloads nicht im Ordner der vorigen Instanz ablegen. Fehlt der
            # Ordner, nichts anlegen -- er laege sonst unter dem Mountpunkt.
            dm = self._game_panel.download_manager()
            if instance_paths.downloads.is_dir():
                dm.set_downloads_dir(instance_paths.downloads)
            else:
                dm.clear_downloads_dir()
            self._toolbar.deploy_sep.setVisible(False)
            self._toolbar.deploy_action.setVisible(False)
            self._toolbar.proton_action.setVisible(False)
            self._toolbar.merger_sep.setVisible(False)
            self._toolbar.merger_action.setVisible(False)
            self._toolbar.plugin_sort_sep.setVisible(False)
            self._toolbar.plugin_sort_action.setVisible(False)
            message = tr(
                "toast.storage_path_unavailable",
                path=str(unavailable_storage.path),
            )
            self._log_panel.add_log("error", message)
            # Eine leere Liste sieht aus, als wäre alles gelöscht -- deutlich sagen, was fehlt
            self._storage_missing_later(instance_name, unavailable_storage)
            # Keine Reiter des vorigen Spiels: ein Klick darauf höbe die Sperre auf
            self._profile_bar.set_profiles([])
            self._profile_bar.setEnabled(False)
            self._mod_list_view.load_frameworks([])
            self._status_bar.update_instance(game_name, short_name, store)
            return False
        # Frameworks sind nur gesperrt, solange das Spiel läuft (Glas über der Liste)
        framework_state.unlock_all(instance_path)
        self._profile_bar.setEnabled(True)

        self._crash_help_update_action()
        # 4. Downloads tab — zentral aufgelöste Pfade verwenden
        downloads_dir = instance_paths.downloads
        mods_dir = instance_paths.mods

        self._current_downloads_path = downloads_dir
        self._game_panel.set_downloads_path(
            downloads_dir,
            mods_dir,
            instance_paths.profiles,
            instance_paths.overwrite,
        )
        fehlt = _missing_downloads(instance_paths, data)
        if fehlt is None:
            self._game_panel.download_manager().set_downloads_dir(downloads_dir)
        else:
            # Nicht anlegen: liegt er auf einer fehlenden Platte, landete er
            # unter dem Mountpunkt. Die Mods laden trotzdem, das Fenster fragt.
            self._game_panel.download_manager().clear_downloads_dir()
            self._log_panel.add_log(
                "warning", tr("storage.missing_downloads_log", path=str(fehlt.path)))
            self._downloads_missing_later(instance_name, fehlt.path)

        # ── BG3-specific path ─────────────────────────────────────
        if short_name == "baldursgate3":
            # BG3 sieht die Mod-Liste wie bisher: ohne Sortieren und Spaltenwahl
            self._mod_list_view.set_view_features_enabled(False)
            self._apply_bg3_instance(instance_name, data, plugin, game_path)
            self._status_bar.update_instance(game_name, short_name, store)
            self._restore_ui_state()
            return True

        # ── Standard path (non-BG3) ──────────────────────────────
        # Hide BG3 deploy button, switch to standard mod list
        self._toolbar.deploy_sep.setVisible(False)
        self._toolbar.deploy_action.setVisible(False)
        _BETHESDA_GAMES = {
            "SkyrimSE", "Fallout4", "Fallout3", "FalloutNV",
            "Starfield", "Morrowind", "OblivionRemastered",
        }
        self._toolbar.proton_action.setVisible(
            store == "steam" and short_name in _BETHESDA_GAMES
        )

        # Witcher 3: Script Merger Button einblenden
        is_witcher3 = short_name == "witcher3"
        self._toolbar.merger_sep.setVisible(is_witcher3)
        self._toolbar.merger_action.setVisible(is_witcher3)

        # Native load-order button visibility
        has_plugin_sort = (
            plugin is not None
            and hasattr(plugin, "has_plugins_txt")
            and plugin.has_plugins_txt()
            and getattr(plugin, "SupportsNativePluginSorting", False)
        )
        self._toolbar.plugin_sort_sep.setVisible(has_plugin_sort)
        self._toolbar.plugin_sort_action.setVisible(has_plugin_sort)

        self._mod_list_stack.setCurrentWidget(self._mod_list_view)
        self._bg3_installer = None
        self._mod_list_view.set_extra_drop_extensions(set())
        self._mod_list_view.set_view_features_enabled(True)

        # Load categories for this instance
        self._category_manager.load(instance_path)
        self._mod_list_view.source_model().set_load_order_plugin(
            self._current_plugin,
        )
        self._update_order_hint()
        self._mod_list_view.source_model().set_category_manager(self._category_manager)
        self._mod_list_view._proxy_model.set_category_manager(self._category_manager)

        # Eigene Eigenschaften der Instanz laden
        self._property_manager.load(instance_path)

        # Populate FilterPanel with categories
        self._filter_panel.set_categories(self._category_manager.all_categories())
        self._filter_panel.set_properties(self._property_manager.all_properties())
        self._filter_panel.reset_all()

        # Load Nexus categories cache (lazy API call if expired)
        self._load_nexus_categories(instance_path)

        # Load available profiles from disk
        profiles_dir = instance_paths.profiles
        profiles_dir.mkdir(parents=True, exist_ok=True)

        ensure_global_modlist(profiles_dir, instance_paths.mods)
        self._switch_to_profile_orders(instance_path, instance_paths)

        profile_folders = sorted([d.name for d in profiles_dir.iterdir() if d.is_dir() and not d.is_symlink()])
        if not profile_folders:
            (profiles_dir / "Default").mkdir(exist_ok=True)
            profile_folders = ["Default"]

        # Apply saved order if available
        order_file = profiles_dir / "profiles_order.json"
        if order_file.exists():
            try:
                saved_order = json.loads(order_file.read_text())
                # Sortiere nach gespeicherter Reihenfolge, neue Profile ans Ende
                ordered = [p for p in saved_order if p in profile_folders]
                ordered += [p for p in profile_folders if p not in saved_order]
                profile_folders = ordered
            except (json.JSONDecodeError, TypeError):
                pass  # Bei Fehler: Standard-Sortierung beibehalten

        profile_name = data.get("selected_profile", "Default")
        if profile_name not in profile_folders:
            profile_name = profile_folders[0]

        profile_folders = _main(self, "_main_wardrobe_last", profile_folders,
                                default=profile_folders)
        self._profile_bar.set_profiles(profile_folders, active=profile_name)
        self._current_profile_path = profiles_dir / profile_name

        # Load groups for this profile
        self._group_manager.load(self._current_profile_path)
        # Cleanup orphaned group members
        mods_dir = instance_paths.mods
        if mods_dir.is_dir():
            existing_folders = {d.name for d in mods_dir.iterdir() if d.is_dir()}
            self._group_manager.cleanup_orphans(existing_folders)

        # Rebuild mod file index (only re-scans changed mods)
        self._mod_index = ModIndex(
            instance_path, mods_path=instance_paths.mods, game_plugin=plugin,
        )
        self._mod_index.rebuild()
        if plugin is not None:
            plugin.setModIndex(self._mod_index)
            # Frameworks aus .mods/ und dem Spielordner in die eigene Ablage
            self._fw_migrate(instance_path, instance_paths, plugin, game_path,
                             configured=bool(game_path_str))

        include_ext = self._settings().value("ModList/show_external_mods", True, type=bool)
        include_ext, versteckt = _main(self, "_ci_scan_filter", include_ext,
                                       default=(include_ext, frozenset()))
        self._current_mod_entries = scan_mods_directory(
            instance_path, self._current_profile_path,
            include_external=include_ext,
            hidden=versteckt,
            mod_index=self._mod_index,
            mods_path=instance_paths.mods,
            profiles_path=instance_paths.profiles,
            catch_all=self._catch_all_separator(instance_name),
        )
        # Mark direct-install (framework) mods
        direct_patterns = getattr(plugin, "GameDirectInstallMods", []) if plugin else []
        if direct_patterns:
            lp = [p.lower() for p in direct_patterns]
            for entry in self._current_mod_entries:
                name_lower = (entry.display_name or entry.name).lower()
                if _matches_direct_install(name_lower, lp):
                    entry.is_direct_install = True
        # Von Hand in den Spielordner kopierte Mods anhaengen. Sie laden
        # bei jedem Start mit, stehen aber in keiner Liste -- deshalb
        # gehoeren sie sichtbar dorthin, wo man Mods sucht.
        self._current_mod_entries += self._scan_foreign_entries(plugin, instance_path)

        # Frameworks stehen nie in der Mod-Liste -- sie haben ihren eigenen
        # Bereich und ihre eigene Ablage. Hier bleibt nur noch ausgeblendet,
        # was der Umzug (noch) nicht holen konnte.
        visible_entries = [
            e for e in self._current_mod_entries
            if not e.is_direct_install
        ]
        # Aus Default Geteiltes wird gekennzeichnet, Presets bekommen einen
        # eigenen Bereich.
        visible_entries = self._split_shared(visible_entries)
        visible_entries = _main(self, '_split_sleeping', visible_entries, default=visible_entries)
        visible_entries = self._split_presets(plugin, visible_entries)
        visible_entries = self._split_wardrobe(visible_entries)
        visible_entries = self._split_translations(visible_entries)
        visible_entries = _main(self, "_bl_arrange", visible_entries, default=visible_entries)
        # Erst jetzt: der Abgleich mit Default kann Mods eingeschaltet haben
        conflict_data = self._compute_conflict_data()
        mod_rows = self._mark_shared_rows(
            [mod_entry_to_row(e, conflict_data, self._group_manager) for e in visible_entries])
        self._mod_list_view.source_model().set_mods(mod_rows)
        # Provide visible entries to proxy for filter logic
        self._mod_list_view._proxy_model.set_mod_entries(visible_entries)
        self._search_reset()
        self._update_active_count()

        # Log mod count
        active_count = sum(1 for e in visible_entries if e.enabled)
        self._log_panel.add_log("info", f"{len(visible_entries)} Mods geladen ({active_count} aktiv)")

        # Erst wenn das Fenster steht -- ein Dialog mitten im Laden
        # blockiert den Aufbau.
        self._tidy_timer.start(0)

        # 5. Mod deployer — mods are deployed on game start, not here
        from anvil.widgets.game_panel import _dlog
        _dlog(f"[APPLY-INSTANCE] Setting instance path: {instance_path}")
        _dlog(f"[APPLY-INSTANCE] Profile: {profile_name}")
        _dlog(f"[APPLY-INSTANCE] Plugin: {getattr(plugin, 'GameName', None)}")
        _dlog(f"[APPLY-INSTANCE] Game path: {game_path}")
        self._game_panel.set_mod_index(self._mod_index)
        self._game_panel.set_overlay_enabled(
            str(data.get("use_overlay", "")).strip().lower() in ("1", "true", "yes")
        )
        self._game_panel.set_instance_path(
            instance_path, profile_name=self._deploy_profile_name(profile_name))
        self._refresh_coupling_ui()
        self._sync_separator_deploy_paths()
        self._sync_keep_file_name_mods()
        if plugin is not None:
            detected = plugin.get_installed_frameworks()
            managed = getattr(plugin, "managed_framework_mods", lambda: {})()
            for fw, installed in detected:
                if not installed:
                    continue
                folders = managed.get(fw.name.lower(), [])
                if plugin.is_framework_stored(fw.name):
                    origin = "framework storage"
                elif folders:
                    origin = f".mods/ {folders}"
                else:
                    origin = "game directory (hand-installed)"
                print(f"[FRAMEWORK] {fw.name}: found in {origin}", flush=True)
            fw_list = [self._build_fw_dict(fw, installed) for fw, installed in detected]
            self._mod_list_view.load_frameworks(fw_list)
        else:
            self._mod_list_view.load_frameworks([])

        # 6. Status bar
        self._status_bar.update_instance(game_name, short_name, store)

        # 7. Restore saved column widths / splitter (after data is populated)
        self._restore_ui_state()

        # 8. Mod-Liste Settings anwenden
        s = self._settings()

        # Collapsible asc/dsc flags
        tree = self._mod_list_view._tree
        tree._collapsible_asc = s.value("ModList/collapsible_asc", True, type=bool)
        tree._collapsible_dsc = s.value("ModList/collapsible_dsc", True, type=bool)

        # Collapsed separators wiederherstellen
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
        else:
            saved_collapsed = _ensure_list(s.value("ModList/collapsed_separators", []))

        if isinstance(saved_collapsed, list) and saved_collapsed:
            tree._collapsed_separators = set(str(x) for x in saved_collapsed)
        else:
            tree._collapsed_separators.clear()
        tree._apply_separator_filter()

        # Apply all 10 ModList settings (scrollbar markings, flags, etc.)
        self._apply_modlist_settings()

        # Filter-Chips wiederherstellen
        if s.value("ModList/remember_filters", False, type=bool):
            saved_props = _ensure_list(s.value("ModList/saved_filter_props", []))
            saved_cats = _ensure_list(s.value("ModList/saved_filter_cats", []))
            saved_nexus = _ensure_list(s.value("ModList/saved_filter_nexus_cats", []))
            prop_set = {int(x) for x in saved_props if x != "" and x is not None}
            cat_set = {int(x) for x in saved_cats if x != "" and x is not None}
            nexus_set = {int(x) for x in saved_nexus if x != "" and x is not None}
            if prop_set or cat_set or nexus_set:
                self._filter_panel.restore_state(prop_set, cat_set, nexus_set)

        # Einmal am Tag nach Mod-Updates sehen
        QTimer.singleShot(3000, self._updates_daily)
        QTimer.singleShot(6000, self._fw_updates_daily)
        QTimer.singleShot(9000, self._game_patch_daily)
        _main(self, "_bl_offer_later")
        return True

    def _switch_to_profile_orders(self, instance_path: Path, paths) -> None:
        """Einmalig: die gemeinsame Reihenfolge wird die jedes Profils.

        Vorher legt Anvil eine Sicherung an. Scheitert die, wird trotzdem
        umgestellt -- dabei geht nichts verloren, die gemeinsame Liste bleibt.
        Danach bei jedem Laden: Hat jemand anderes (eine aeltere Anvil-Version)
        die gemeinsame Liste geschrieben, wird sie -- wieder nach einer
        Sicherung -- die Reihenfolge von Default. Weicht sie sonst ab (eben
        neu angelegt, Schreibfehler), wird sie aus Default nachgeschrieben.
        Profile ohne eigene Liste bekommen die von Default.
        """
        profiles_dir = paths.profiles
        default = profiles_dir / "Default"
        gemeinsam = read_global_modlist(profiles_dir)
        if not profile_modlists_active(profiles_dir):
            if not gemeinsam:
                # Neue oder leere Instanz: nichts zu sichern, nichts zu melden
                ensure_profile_modlists(profiles_dir)
                return
            gesichert = self._backup_before_order_change(instance_path, paths)
            if ensure_profile_modlists(profiles_dir):
                self._log_panel.add_log("info", tr(
                    "log.profile_orders_created" if gesichert
                    else "log.profile_orders_created_no_backup"))
            return
        if default.is_dir() and (default / "modlist.txt").is_file():
            eigene = read_profile_modlist(default, profiles_dir)
            if shared_changed_elsewhere(profiles_dir):
                gesichert = self._backup_before_order_change(instance_path, paths)
                write_profile_modlist(default, gemeinsam, profiles_dir)
                print("[PROFILES] shared order changed by an older version — "
                      "taken over as the order of Default", flush=True)
                self._log_panel.add_log("info", tr(
                    "log.profile_order_from_old_version" if gesichert
                    else "log.profile_order_from_old_version_no_backup"))
            elif eigene != gemeinsam:
                write_global_modlist(profiles_dir, eigene)
        for name in fill_missing_profile_modlists(profiles_dir):
            print(f"[PROFILES] {name}: own order created from Default", flush=True)

    def _backup_before_order_change(self, instance_path: Path, paths) -> bool:
        """Sicherung vor einer Umstellung der Reihenfolge. True bei Erfolg."""
        from datetime import datetime
        from anvil.core.backup_io import create_backup_zip
        stempel = datetime.now().strftime("%Y_%m_%d_%H_%M_%S")
        ziel = paths.backups / f"backup_{stempel}.zip"
        try:
            paths.backups.mkdir(parents=True, exist_ok=True)
            if not ziel.exists():
                create_backup_zip(ziel, instance_path, paths.profiles, paths.mods)
            print(f"[PROFILES] backup before changing the order: {ziel}", flush=True)
        except Exception as exc:  # zipfile wirft auch ValueError (Zeit vor 1980)
            ziel.unlink(missing_ok=True)
            print(f"[PROFILES] backup before changing the order failed: {exc}",
                  flush=True)
            return False
        return True
