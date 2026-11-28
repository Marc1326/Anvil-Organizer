"""Reihenfolge, Deploy, Reparatur, Mod-Liste und Deinstallation."""

from __future__ import annotations

import shutil
import sys
from datetime import datetime

from anvil.core._bg3_mod_installer.common import _HIDDEN_UUIDS
from anvil.plugins.games.bg3_mod_handler import GUSTAVX_UUID, is_base_game_mod


class _ModListMixin:
    # ── Reorder ────────────────────────────────────────────────────────

    def reorder_mods(self, uuid_order: list[str]) -> bool:
        """Set the load order of active mods.

        Preserves the "header" of the current ModOrder — everything up
        to and including the last Gustav/GustavDev entry stays fixed.
        The user-provided uuid_order replaces only the mods after that.
        """
        if self._state_file_path() is None and self._modsettings_path is None:
            return False

        data = self._read_state()
        mods = data["mods"]
        current = data["mod_order"]

        # Find the last Gustav position — everything up to there is "header"
        last_gustav_idx = -1
        for i, u in enumerate(current):
            if is_base_game_mod(u):
                last_gustav_idx = i

        header = current[:last_gustav_idx + 1] if last_gustav_idx >= 0 else []

        # User-provided order: filter out any Gustav UUIDs (safety)
        user_mods = [u for u in uuid_order if not is_base_game_mod(u)]

        final_order = header + user_mods

        # Rebuild mods list: active mods in new order first, then inactive
        active_set = {u.lower() for u in final_order}
        mods_by_uuid = {m["uuid"].lower(): m for m in mods}
        new_mods: list[dict] = []
        for uuid in final_order:
            entry = mods_by_uuid.get(uuid.lower())
            if entry:
                new_mods.append(entry)
        for m in mods:
            if m["uuid"].lower() not in active_set:
                new_mods.append(m)

        self._write_state(final_order, new_mods)
        # Auto-deploy: immediately write modsettings.lsx
        self._write_modsettings(final_order, new_mods)
        return True

    def deploy(self) -> bool:
        """Export bg3_modstate.json to modsettings.lsx for BG3.

        Reads the master state and writes a fresh modsettings.lsx that
        BG3 can read.  BG3 may overwrite it on next launch — that's OK,
        the master state in bg3_modstate.json is unaffected.
        """
        if self._modsettings_path is None:
            print("bg3_installer: modsettings.lsx path not available", file=sys.stderr)
            return False

        data = self._read_state()
        mod_order = data["mod_order"]
        mods = data["mods"]

        if not mod_order and not mods:
            print("bg3_installer: no mods in state, nothing to deploy", file=sys.stderr)
            return False

        # Validate: Gustav/GustavDev must be present in active mods
        has_gustav = any(is_base_game_mod(u) for u in mod_order)
        if not has_gustav:
            print("bg3_installer: Gustav/GustavDev not in active mods!", file=sys.stderr)
            return False

        # Validate: all ModOrder UUIDs have a Mods entry
        mods_uuids = {m["uuid"].lower() for m in mods}
        missing = [u for u in mod_order if u.lower() not in mods_uuids]
        for uuid in missing:
            print(f"bg3_installer: WARNING — UUID {uuid} in ModOrder but not in Mods",
                  file=sys.stderr)

        # Backup existing modsettings.lsx before overwriting
        if self._modsettings_path.is_file():
            backup = self._modsettings_path.parent / "modsettings.lsx.deploy_backup"
            try:
                shutil.copy2(self._modsettings_path, backup)
            except OSError as exc:
                print(f"bg3_installer: backup failed: {exc}", file=sys.stderr)

        # Write modsettings.lsx from master state
        self._write_modsettings(mod_order, mods)

        active_count = len([u for u in mod_order if not is_base_game_mod(u)])
        total_count = len(mods)
        print(
            f"bg3_installer: deploy OK — {active_count} active mods, "
            f"{total_count} total written to modsettings.lsx",
            file=sys.stderr,
        )
        return True

    def repair_modsettings(self) -> dict:
        """Repair the mod state by rescanning all .pak files.

        Reads bg3_modstate.json (or modsettings.lsx as fallback),
        scans the Mods/ folder, merges missing paks, ensures Gustav
        is present, removes duplicates, and rewrites the state.

        Returns:
            Dict with 'backup_path', 'mod_count', 'had_mod_order',
            'gustav_uuid' — or empty dict on error.
        """
        # ── Read current state ────────────────────────────────────
        data = self._read_state()
        had_mod_order = bool(data["mod_order"])
        mods = list(data["mods"])

        # ── Backup state file ────────────────────────────────────
        state_path = self._state_file_path()
        backup = ""
        if state_path and state_path.is_file():
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = state_path.parent / f"bg3_modstate.json.repair_backup_{ts}"
            shutil.copy2(state_path, backup_path)
            backup = str(backup_path)
            print(f"bg3_installer: repair backup → {backup_path}", file=sys.stderr)

        # ── Rescan all .pak files in Mods/ folder ─────────────────
        known_uuids = {m["uuid"].lower() for m in mods}
        if self._mods_path and self._mods_path.is_dir():
            for pak in self._mods_path.glob("*.pak"):
                meta = self._lspk.read_pak_metadata(pak)
                if meta and meta.get("uuid"):
                    pak_uuid = meta["uuid"].lower()
                    if pak_uuid not in known_uuids:
                        mods.append({
                            "uuid": meta["uuid"],
                            "name": meta.get("name", pak.stem),
                            "folder": meta.get("folder", ""),
                            "md5": "",
                            "version64": meta.get("version", "0") or "0",
                            "publish_handle": "0",
                            "pak_file": pak.name,
                        })
                        known_uuids.add(pak_uuid)

        # ── Deduplicate mods ──────────────────────────────────────
        unique_mods: list[dict] = []
        seen: set[str] = set()
        for m in mods:
            key = m["uuid"].lower()
            if key not in seen:
                seen.add(key)
                unique_mods.append(m)

        # ── Build ModOrder: keep only previously active mods ─────
        # Only mods that were already in mod_order stay active.
        # Reactivating all mods here would break BG3 if .paks are
        # in .disabled/ (BG3 resets modsettings.lsx when it can't
        # find referenced paks).
        old_order_set = {u.lower() for u in data["mod_order"]}
        gustav_uuid = None
        other_uuids: list[str] = []

        for m in unique_mods:
            if is_base_game_mod(m["uuid"]):
                gustav_uuid = m["uuid"]
            elif m["uuid"].lower() in old_order_set:
                other_uuids.append(m["uuid"])

        if gustav_uuid is None:
            gustav_uuid = GUSTAVX_UUID

        final_order = [gustav_uuid] + other_uuids

        # ── Write repaired state ──────────────────────────────────
        self._write_state(final_order, unique_mods)

        print(f"bg3_installer: repair done — {len(unique_mods)} mods, "
              f"ModOrder {'reconstructed' if not had_mod_order else 'deduplicated'}",
              file=sys.stderr)

        return {
            "backup_path": backup,
            "mod_count": len(unique_mods),
            "had_mod_order": had_mod_order,
            "gustav_uuid": gustav_uuid,
        }

    def get_mod_list(self) -> dict:
        """Return a unified mod list, data_overrides, and frameworks.

        Every mod has an 'enabled' field (True = in ModOrder / active).
        Active mods come first (in mod_order sequence), then inactive.

        Returns:
            Dict with 'mods' (unified list), 'active_count', 'total_count',
            'data_overrides', 'frameworks'.
        """
        data = self._read_state()
        mod_order = data["mod_order"]
        mods = data["mods"]

        # Build set of active UUIDs (from ModOrder)
        active_uuids = {u.lower() for u in mod_order}

        # Build UUID->mod-info map from state
        mods_by_uuid: dict[str, dict] = {}
        for m in mods:
            mods_by_uuid[m["uuid"].lower()] = m

        # Unified list: all mods in stored order, enabled flag from mod_order
        unified: list[dict] = []

        seen_uuids: set[str] = set()
        for m in mods:
            m_uuid = m["uuid"].lower()
            if m_uuid in _HIDDEN_UUIDS:
                continue
            seen_uuids.add(m_uuid)
            enabled = m_uuid in active_uuids
            unified.append({**m, "enabled": enabled})

        # Safety: mods in mod_order but not in mods list (shouldn't happen)
        for uuid in mod_order:
            if uuid.lower() in _HIDDEN_UUIDS or uuid.lower() in seen_uuids:
                continue
            unified.append({"uuid": uuid, "name": uuid, "enabled": True})

        active_count = len([u for u in mod_order if u.lower() not in _HIDDEN_UUIDS])
        total_count = len(unified)

        # Data overrides and frameworks
        all_overrides = self.get_data_overrides()
        frameworks = self._get_frameworks()

        # Split data overrides: files outside Data/ are framework-like
        # (e.g. bin/NativeMods/ → installed into game directory)
        data_overrides = []
        data_override_frameworks = []
        for ov in all_overrides:
            files = ov.get("files", [])
            is_fw = files and any(not f.startswith("Data/") for f in files)
            if is_fw:
                data_override_frameworks.append(ov)
            else:
                data_overrides.append(ov)

        return {
            "mods": unified,
            "active_count": active_count,
            "total_count": total_count,
            "data_overrides": data_overrides,
            "data_override_frameworks": data_override_frameworks,
            "frameworks": frameworks,
        }

    def uninstall_mod(self, uuid: str, pak_filename: str) -> bool:
        """Uninstall a mod completely.

        Removes from ModOrder, removes from Mods node, deletes .pak file
        from Mods/, Mods/.disabled/, and symlink targets.
        """
        if self._state_file_path() is None and self._modsettings_path is None:
            return False

        if is_base_game_mod(uuid):
            print("bg3_installer: cannot uninstall Gustav/GustavDev", file=sys.stderr)
            return False

        data = self._read_state()
        mod_order = data["mod_order"]
        mods = data["mods"]

        # Resolve pak filename from state if not provided
        if not pak_filename:
            pak_filename = self._pak_name_for_uuid(uuid, mods) or ""

        # Remove from ModOrder
        new_order = [u for u in mod_order if u.lower() != uuid.lower()]

        # Remove from Mods list
        new_mods = [m for m in mods if m["uuid"].lower() != uuid.lower()]

        self._write_state(new_order, new_mods)

        # Delete .pak file from all possible locations
        if self._mods_path and pak_filename:
            for search_dir in [self._mods_path, self._mods_path / ".disabled"]:
                pak_path = search_dir / pak_filename
                if not pak_path.exists():
                    continue
                # If symlink, also delete the target file
                if pak_path.is_symlink():
                    target = pak_path.resolve()
                    pak_path.unlink()
                    print(f"bg3_installer: deleted symlink {pak_path}")
                    if target.is_file():
                        target.unlink()
                        print(f"bg3_installer: deleted target {target}")
                elif pak_path.is_file():
                    pak_path.unlink()
                    print(f"bg3_installer: deleted {pak_path}")

        return True
