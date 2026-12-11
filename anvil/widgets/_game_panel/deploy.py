"""Game-Panel: Deploy, Purge und Deployer-Aufbau."""

from __future__ import annotations

import json
import signal
from pathlib import Path
from typing import Any

from anvil.core.mod_deployer import ModDeployer
from anvil.core.plugins_txt_writer import PluginsTxtWriter
from anvil.widgets._game_panel.helpers import _dlog, _tune_for_overlay


class _DeployMixin:
    # ── Separator deploy paths ────────────────────────────────────────

    def set_separator_deploy_paths(self, paths: dict[str, str]) -> None:
        """Set custom deploy paths per separator.

        Args:
            paths: Mapping of separator folder names to deploy paths.
                   Empty paths are ignored (fallback to game path).
        """
        self._separator_deploy_paths = {k: v for k, v in paths.items() if v}
        # Update deployer if already initialized. Ueber die Methode, nicht ueber
        # das Feld -- der Overlay-Deployer haelt eine eigene Kopie im Staging.
        if self._deployer is not None:
            setter = getattr(self._deployer, "set_separator_deploy_paths", None)
            if callable(setter):
                setter(self._separator_deploy_paths)
            else:
                self._deployer._separator_deploy_paths = self._separator_deploy_paths

    def set_keep_file_name_mods(self, names) -> None:
        """Mods, deren Dateinamen beim Ausrollen unveraendert bleiben."""
        self._keep_file_name_mods = {str(n) for n in names}
        # Nicht jeder Deployer kennt den Merker -- Ghost Recon Breakpoint
        # bringt einen eigenen mit, der die Archive gar nicht nummeriert.
        setzen = getattr(self._deployer, "set_keep_file_name_mods", None)
        if callable(setzen):
            setzen(self._keep_file_name_mods)

    # ── Silent deploy / purge (called from MainWindow) ──────────────

    def has_deployment(self) -> bool:
        """True if mods are currently deployed into the game directory."""
        check = getattr(self._deployer, "is_deployed", None)
        return bool(check()) if callable(check) else False

    def _refresh_skipped_mods(self) -> None:
        """Tell the deployer which mod folders to leave out.

        Frameworks switched off via framework_state.json stay in
        ``.mods/`` but must not reach the game directory.
        """
        setter = getattr(self._deployer, "set_skipped_mods", None)
        if not callable(setter):
            return
        plugin = self._current_plugin
        if plugin is None or self._instance_path is None:
            setter(set())
            return
        get_managed = getattr(plugin, "managed_framework_mods", None)
        if not callable(get_managed):
            setter(set())
            return
        from anvil.core import framework_store
        from anvil.core.mod_deployer import matches_direct_install
        direct = [m.lower() for m in getattr(plugin, "GameDirectInstallMods", []) or []]
        managed = get_managed()
        skip: set[str] = set()
        inactive: list[str] = []
        namen = [fw.name for fw in plugin.all_framework_mods()]
        for name in namen:
            alle = managed.get(name.lower(), [])
            if framework_store.is_stored(self._instance_path, name):
                # Die Ablage gilt -- ein alter Framework-Ordner brächte die
                # alte Fassung; Mods, die nur passende Dateien haben, bleiben
                skip.update(o for o in alle if matches_direct_install(o.lower(), direct))
            if framework_store.is_enabled(self._instance_path, name):
                continue
            # Abgeschaltet: wie bisher jeder passende Ordner -- Spiele ohne
            # GameDirectInstallMods (F4SE als Mod) hängen daran
            inactive.append(name)
            skip.update(alle)
        if inactive:
            _dlog(f"[DEPLOY-CHAIN] inactive frameworks: {inactive} -> skip {sorted(skip)}")
        setter(skip)
        # Frameworks aus der eigenen Ablage -- immer vor allen Mods
        set_fw = getattr(self._deployer, "set_frameworks", None)
        if callable(set_fw):
            eintraege = framework_store.deploy_dirs(self._instance_path, namen)
            _dlog(f"[DEPLOY-CHAIN] frameworks: {[n for n, _ in eintraege]}")
            set_fw(eintraege)

    def silent_deploy(self) -> object | None:
        """Deploy mods silently.  Called automatically by MainWindow."""
        if getattr(self._current_plugin, "RequiresForgeDeployment", False):
            _dlog("[DEPLOY-CHAIN] GRB Forge deployment requested")
            if self._deployer is None:
                _dlog("[DEPLOY-CHAIN] GRB Forge deployer is unavailable")
                return None
            result = self._deployer.deploy()
            _dlog(
                f"[DEPLOY-CHAIN] GRB Forge deploy result: "
                f"success={result.success}, errors={len(result.errors)}"
            )
            _DeployMixin._melde_deploy_luecken(self, result)
            return result
        _dlog("[DEPLOY-CHAIN] silent_deploy() called")
        _dlog(f"[DEPLOY-CHAIN]   deployer={self._deployer is not None}")
        _dlog(f"[DEPLOY-CHAIN]   plugin={getattr(self._current_plugin, 'GameName', None)}")
        _dlog(f"[DEPLOY-CHAIN]   game_path={self._current_game_path}")
        _dlog(f"[DEPLOY-CHAIN]   instance_path={self._instance_path}")

        # Decide the deployment mode before walking any mod files.  If the
        # archive toolchain is unavailable, every loose file must be deployed
        # instead of being omitted under the assumption that it will be packed.
        needs_ba2 = bool(
            getattr(self._current_plugin, "NeedsBa2Packing", False)
        )
        packer = None
        ba2_available = False
        if (
            needs_ba2
            and self._current_plugin is not None
            and self._current_game_path is not None
            and self._instance_path is not None
        ):
            from anvil.core.ba2_packer import BA2Packer
            packer = BA2Packer(
                self._current_plugin,
                self._instance_path,
                mods_path=self._mods_path,
            )
            _tune_for_overlay(self, packer)
            ba2_available = packer.is_available()

        if self._deployer:
            set_packing = getattr(
                self._deployer,
                "set_ba2_packing_enabled",
                None,
            )
            if callable(set_packing):
                set_packing(needs_ba2 and ba2_available)
        self._refresh_skipped_mods()

        result = None
        if self._deployer:
            result = self._deployer.deploy()
            _dlog(f"[DEPLOY-CHAIN]   deploy result: success={result.success}, links={result.links_created}, errors={len(result.errors)}")
            if result.errors:
                for e in result.errors[:5]:
                    _dlog(f"[DEPLOY-CHAIN]   ERROR: {e}")
            # Files a real game file is sitting on — those mods stay inert
            skipped = getattr(result, "skipped_real_files", [])
            if skipped:
                print(
                    f"[DEPLOY] {len(skipped)} file(s) skipped, real game file in the way:",
                    flush=True,
                )
                for rel in skipped[:20]:
                    print(f"[DEPLOY]   skipped: {rel}", flush=True)

        # BA2-Packing for Bethesda games (only if deploy succeeded)
        if (
            needs_ba2
            and result is not None
            and result.success
            and self._current_plugin is not None
            and self._current_game_path is not None
            and self._instance_path is not None
        ):
            if packer is not None and ba2_available:
                # Read enabled mods from profile
                profiles_dir = (
                    self._profiles_path
                    if self._profiles_path is not None
                    else self._instance_path / ".profiles"
                )
                from anvil.core.mod_list_io import read_profile_modlist, read_active_mods
                profile_path = profiles_dir / self._current_profile_name
                profile_order = read_profile_modlist(profile_path, profiles_dir)
                active_mods = read_active_mods(profile_path)
                enabled = [n for n in profile_order if n in active_mods]

                # In sResourceArchiveList2 gewinnt der letzte Eintrag. Die
                # Mod-Liste hat die staerkste Mod oben, also von unten nach
                # oben packen — das Archiv der obersten Mod steht dann hinten.
                pack_result = packer.pack_all_mods(list(reversed(enabled)))
                if not pack_result.success:
                    packer.cleanup_ba2s()
                    result.success = False
                    result.errors.extend(pack_result.errors)
                elif pack_result.ba2_paths:
                    # Extract just filenames for INI
                    ba2_names = [Path(p).name for p in pack_result.ba2_paths]
                    packer.update_ini(ba2_names)

                    # Store BA2 info in manifest
                    if self._deployer and self._deployer.is_deployed():
                        self._update_manifest_ba2(pack_result.ba2_paths, packer)
            else:
                print(
                    "[BA2] BSArch or Wine not available — "
                    "deploying all files loose instead",
                    flush=True,
                )

        # Write plugins.txt for Bethesda games after a successful deploy
        if (
            result is not None
            and bool(getattr(result, "success", False))
            and self._current_plugin is not None
            and hasattr(self._current_plugin, "has_plugins_txt")
            and self._current_plugin.has_plugins_txt()
            and self._current_game_path is not None
            and self._instance_path is not None
        ):
            writer = PluginsTxtWriter(
                self._current_plugin,
                self._current_game_path,
                self._instance_path,
                profile_name=self._current_profile_name,
                profiles_path=self._profiles_path,
            )
            _tune_for_overlay(self, writer)
            result_path = writer.write()
            if result_path is None:
                self._record_plugin_write_failure(result, writer)
                print("[GamePanel] plugins.txt write failed or skipped", flush=True)
            elif (
                getattr(self._current_plugin, "SupportsNativePluginSorting", False)
                and self._auto_plugin_sort_enabled()
            ):
                sort_result = self._auto_plugin_sort(writer)
                sort_error = self._plugin_sort_failure_message(sort_result)
                if sort_error:
                    self._record_plugin_write_failure(
                        result, writer, sort_error
                    )

            self._refresh_plugins_tab()

        # Deploy Proton shim DLLs (e.g. F4SE version.dll)
        shim_files = getattr(self._current_plugin, "ProtonShimFiles", [])
        if (
            shim_files
            and self._current_plugin is not None
            and self._current_game_path is not None
            and self._instance_path is not None
        ):
            # Only deploy if the corresponding framework is installed
            fw_list = self._current_plugin.get_installed_frameworks()
            any_fw_installed = any(installed for _fw, installed in fw_list)
            if any_fw_installed:
                self._deploy_proton_shims(shim_files)

        # Overlay: erst jetzt einhängen, wenn alles in der Schicht liegt
        finish = getattr(self._deployer, "finish_deploy", None)
        if result is not None and result.success and callable(finish):
            ok, meldung = finish()
            if not ok:
                result.success = False
                result.errors.append(meldung)

        # Write Proton DLL overrides (e.g. winmm, version for Cyberpunk)
        _dlog("[DEPLOY-CHAIN] About to apply DLL overrides...")
        self._apply_proton_dll_overrides()
        _dlog("[DEPLOY-CHAIN] silent_deploy() DONE")
        _DeployMixin._melde_deploy_luecken(self, result)
        return result

    def _melde_deploy_luecken(self, result: object | None) -> None:
        """Reicht Mods weiter, die nicht im Spiel gelandet sind.

        Ohne diesen Weg steht so etwas nur im Log und geht dort unter.
        ``skipped_real_files`` bleibt aussen vor -- dafuer gibt es schon
        die Meldung ueber von Hand kopierte Mods.
        """
        signal = getattr(self, "deploy_gaps", None)
        if result is None or signal is None:
            return
        luecken = list(getattr(result, "missing_sources", []))
        if luecken:
            signal.emit(luecken)

    def ini_restored(self) -> bool:
        """False while the custom INI still lists Anvil's own archives."""
        plugin = self._current_plugin
        if plugin is None or not getattr(plugin, "NeedsBa2Packing", False):
            return True
        ini = plugin.ba2_ini_path()
        key = getattr(plugin, "Ba2IniKey", "").lower()
        if ini is None or not key or not ini.is_file():
            return True
        from anvil.core.ba2_packer import BA2_PREFIX
        try:
            text = ini.read_text(encoding="cp1252", errors="replace")
        except OSError:
            return False
        for line in text.splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip().lower() == key:
                if any(e.strip().startswith(BA2_PREFIX) for e in value.split(",")):
                    return False
        return True

    def silent_purge(self) -> object | None:
        """Purge deployed mods silently.  Called automatically by MainWindow."""
        if getattr(self._current_plugin, "RequiresForgeDeployment", False):
            _dlog("[DEPLOY-CHAIN] GRB Forge purge requested")
            if self._deployer is None:
                _dlog("[DEPLOY-CHAIN] GRB Forge deployer is unavailable")
                return None
            result = self._deployer.purge()
            _dlog(
                f"[DEPLOY-CHAIN] GRB Forge purge result: "
                f"success={result.success}, errors={len(result.errors)}"
            )
            return result
        _dlog(f"[DEPLOY-CHAIN] silent_purge() called, deployer={self._deployer is not None}")
        result = _DeployMixin._purge_stale_overlay(self)
        if result is not None and not result.success:
            return result
        if self._deployer:
            result = self._deployer.purge()
            if not bool(getattr(result, "success", False)):
                return result

        # BA2-Cleanup for Bethesda games
        needs_ba2 = getattr(self._current_plugin, "NeedsBa2Packing", False)
        if (
            needs_ba2
            and self._current_plugin is not None
            and self._current_game_path is not None
            and self._instance_path is not None
        ):
            from anvil.core.ba2_packer import BA2Packer
            packer = BA2Packer(
                self._current_plugin,
                self._instance_path,
                mods_path=self._mods_path,
            )
            _tune_for_overlay(self, packer)
            packer.cleanup_ba2s()
            packer.restore_ini()

        # Remove Proton DLL overrides
        self._remove_proton_dll_overrides()
        return result

    def _purge_stale_overlay(self, instance_path: Path | None = None,
                             game_path: Path | None = None,
                             unless_running: bool = False) -> object | None:
        """Symlink-Betrieb, aber eine Overlay-Schicht liegt noch: abnehmen."""
        if getattr(self, "_use_overlay", False):
            return None
        instance_path = instance_path or self._instance_path
        game_path = game_path or self._current_game_path
        if instance_path is None or game_path is None:
            return None
        from anvil.core.overlay_deployer import OverlayDeployer

        alt = OverlayDeployer(instance_path, game_path,
                              overwrite_path=getattr(self, "_overwrite_path", None))
        if not (alt.is_deployed() or alt.mount_conf_path.is_file()):
            return None
        if unless_running and self.is_game_running():
            return None
        _dlog("[OVERLAY] leftover overlay layer — removing it")
        return alt.purge()

    def _update_manifest_ba2(self, ba2_paths: list[str], packer) -> None:
        """Update the deploy manifest with BA2 archive info."""
        import json
        manifest_path = self._instance_path / ModDeployer.MANIFEST_NAME
        if not manifest_path.is_file():
            return
        try:
            text = manifest_path.read_text(encoding="utf-8")
            manifest = json.loads(text)
            manifest["ba2_archives"] = ba2_paths

            # Record INI backup info
            ini_path = self._current_plugin.ba2_ini_path()
            if ini_path is not None:
                backup_path = ini_path.parent / f"{ini_path.name}.anvil_backup"
                if backup_path.is_file():
                    manifest["ini_backup"] = {
                        "file": str(ini_path),
                        "backup_path": str(backup_path),
                    }

            manifest_path.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[BA2] Failed to update manifest: {exc}", flush=True)

    def set_mod_index(self, mod_index) -> None:
        """Set the ModIndex for cached file lists during deployment."""
        self._mod_index = mod_index

    def set_overlay_enabled(self, enabled: bool) -> None:
        """Waehlt zwischen overlayfs und Symlinks. Baut den Deployer neu."""
        enabled = bool(enabled)
        if enabled == self._use_overlay:
            return
        if not enabled and self._deployer is not None:
            # Ohne das bliebe die Schicht eingehängt, und die frisch gelegten
            # Symlinks landeten in der Schreibschicht statt im Spiel. Läuft
            # das Spiel, bleibt sie bis zum Spielende -- silent_purge räumt
            # sie dann ab (_purge_stale_overlay).
            purge = getattr(self._deployer, "purge", None)
            if callable(purge) and not self.is_game_running():
                try:
                    ergebnis = purge()
                    if not ergebnis.success:
                        _dlog(f"[OVERLAY] Abschalten unvollstaendig: {ergebnis.errors[:2]}")
                except OSError as exc:
                    _dlog(f"[OVERLAY] Abschalten unvollstaendig: {exc}")

        self._use_overlay = enabled
        if self._instance_path and self._current_game_path:
            self._deployer = self._create_deployer(
                self._instance_path,
                self._current_game_path,
                self._current_profile_name,
            )

    def _create_deployer(
        self,
        instance_path: Path,
        game_path: Path,
        profile_name: str,
    ) -> Any:
        """Create a plugin-specific deployer or Anvil's standard deployer."""
        plugin = self._current_plugin
        factory = getattr(plugin, "create_deployer", None)
        if callable(factory):
            if getattr(plugin, "RequiresForgeDeployment", False):
                return factory(
                    instance_path,
                    game_path,
                    profile_name,
                    mods_path=getattr(self, "_mods_path", None),
                    profiles_path=getattr(self, "_profiles_path", None),
                )
            return factory(instance_path, game_path, profile_name)
        direct_patterns = getattr(plugin, "GameDirectInstallMods", []) if plugin else []
        data_path = getattr(plugin, "GameDataPath", "") if plugin else ""
        nest = getattr(plugin, "GameNestModsUnderName", False) if plugin else False
        lml_path = getattr(plugin, "GameLMLPath", "") if plugin else ""
        multi_routes = getattr(plugin, "GameMultiFolderRoutes", {}) if plugin else {}
        ba2_packing = getattr(plugin, "NeedsBa2Packing", False) if plugin else False
        ba2_loose_paths = getattr(plugin, "Ba2LoosePaths", []) if plugin else []
        copy_paths = getattr(plugin, "GameCopyDeployPaths", []) if plugin else []
        redmod_path = getattr(plugin, "GameRedmodPath", "") if plugin else ""
        pak_order = getattr(plugin, "GamePakLoadOrderPrefix", False) if plugin else False
        pak_order_dirs = getattr(plugin, "GamePakLoadOrderDirs", []) if plugin else []
        pak_order_ext = (
            getattr(plugin, "GamePakLoadOrderExtensions", []) if plugin else []
        )
        pak_order_first = (
            getattr(plugin, "GamePakLoadOrderFirstWins", False) if plugin else False
        )
        archive_order_file = (
            getattr(plugin, "GameArchiveLoadOrderFile", "") if plugin else ""
        )
        deploy_strip = getattr(plugin, "GameDeployStripPrefixes", []) if plugin else []
        deploy_anchors = getattr(plugin, "GameDeployAnchors", []) if plugin else []
        deploy_routes = getattr(plugin, "GameDeployRoutes", []) if plugin else []
        stage_exclude = (
            getattr(plugin, "GameStageExcludePaths", []) if plugin else []
        )

        if getattr(self, "_use_overlay", False):
            from anvil.core.overlay_deployer import OverlayDeployer

            return OverlayDeployer(
                instance_path,
                game_path,
                direct_patterns,
                profile_name=profile_name,
                data_path=data_path,
                nest_under_mod_name=nest,
                lml_path=lml_path,
                multi_folder_routes=multi_routes,
                redmod_path=redmod_path,
                needs_ba2_packing=ba2_packing,
                ba2_loose_paths=ba2_loose_paths,
                separator_deploy_paths=self._separator_deploy_paths,
                mods_path=self._mods_path,
                profiles_path=self._profiles_path,
                overwrite_path=self._overwrite_path,
                copy_deploy_paths=copy_paths,
                keep_file_name_mods=self._keep_file_name_mods,
                pak_load_order_prefix=pak_order,
                pak_load_order_dirs=pak_order_dirs,
                pak_load_order_extensions=pak_order_ext,
                pak_load_order_first_wins=pak_order_first,
                archive_load_order_file=archive_order_file,
                deploy_strip_prefixes=deploy_strip,
                deploy_anchors=deploy_anchors,
                deploy_routes=deploy_routes,
                stage_exclude_paths=stage_exclude,
                mod_index=self._mod_index,
            )
        if not getattr(self, "_use_overlay", False):
            # Wechsel Overlay -> Symlink: ein stehender Mount wuerde den
            # Spielordner weiter ueberdecken, und der Symlink-Deploy
            # schriebe in die Schreibschicht statt ins Spiel.
            _DeployMixin._purge_stale_overlay(
                self, instance_path, game_path, unless_running=True)

        return ModDeployer(
            instance_path,
            game_path,
            direct_patterns,
            profile_name=profile_name,
            data_path=data_path,
            nest_under_mod_name=nest,
            lml_path=lml_path,
            multi_folder_routes=multi_routes,
            needs_ba2_packing=ba2_packing,
            ba2_loose_paths=ba2_loose_paths,
            copy_deploy_paths=copy_paths,
            mod_index=self._mod_index,
            redmod_path=redmod_path,
            separator_deploy_paths=self._separator_deploy_paths,
            keep_file_name_mods=self._keep_file_name_mods,
            pak_load_order_prefix=pak_order,
            pak_load_order_dirs=pak_order_dirs,
            pak_load_order_extensions=pak_order_ext,
            pak_load_order_first_wins=pak_order_first,
            archive_load_order_file=archive_order_file,
            mods_path=self._mods_path,
            profiles_path=self._profiles_path,
            deploy_strip_prefixes=deploy_strip,
            deploy_anchors=deploy_anchors,
            deploy_routes=deploy_routes,
        )

    def set_instance_path(self, instance_path: Path, profile_name: str = "Default") -> None:
        """Set instance path and initialize the deployer."""
        self._instance_path = instance_path
        self._current_profile_name = profile_name
        if self._current_game_path and instance_path:
            self._deployer = self._create_deployer(
                instance_path, self._current_game_path, profile_name
            )
        else:
            self._deployer = None
        if (
            self._current_plugin is not None
            and self._current_plugin.has_plugins_txt()
        ):
            self._refresh_plugins_tab()
