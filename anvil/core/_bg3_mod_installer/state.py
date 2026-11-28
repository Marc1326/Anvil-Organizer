"""Zustandsdatei bg3_modstate.json und modsettings.lsx lesen/schreiben."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from anvil.core._bg3_mod_installer.common import _HIDDEN_UUIDS
from anvil.plugins.games.bg3_mod_handler import (
    GUSTAVX_UUID,
    ModsettingsParser,
    _xml_escape,
    is_base_game_mod,
)


class _StateMixin:
    # ── State file (bg3_modstate.json) — Master for all mod data ─────

    def _state_file_path(self) -> Path | None:
        """Return path to bg3_modstate.json in the instance directory."""
        if self._instance_path is not None:
            return self._instance_path / "bg3_modstate.json"
        return None

    def _read_state(self) -> dict:
        """Read mod state from bg3_modstate.json (auto-migrates on first use).

        Returns same format as _read_modsettings():
            {"version": {...}, "mod_order": [...], "mods": [...]}
        """
        state_path = self._state_file_path()
        if state_path is None:
            # No instance path — fall back to modsettings.lsx directly
            return self._read_modsettings()

        if not state_path.is_file():
            # First time: migrate from modsettings.lsx + pak scan
            return self._migrate_state()

        try:
            raw = json.loads(state_path.read_text(encoding="utf-8"))
            mod_order = raw.get("mod_order", [])
            mods = raw.get("mods", [])

            return {
                "version": raw.get("xml_version", {
                    "major": "4", "minor": "7", "revision": "1", "build": "3",
                }),
                "mod_order": mod_order,
                "mods": mods,
            }
        except (json.JSONDecodeError, OSError) as exc:
            print(f"bg3_installer: state read error: {exc}", file=sys.stderr)
            return self._migrate_state()

    def _write_state(
        self,
        mod_order: list[str],
        all_mods: list[dict],
    ) -> None:
        """Write mod state to bg3_modstate.json."""
        state_path = self._state_file_path()
        if state_path is None:
            # No instance path — fall back to modsettings.lsx directly
            self._write_modsettings(mod_order, all_mods)
            return

        # Preserve xml_version from existing state
        xml_version = {"major": "4", "minor": "7", "revision": "1", "build": "3"}
        if state_path.is_file():
            try:
                existing = json.loads(state_path.read_text(encoding="utf-8"))
                xml_version = existing.get("xml_version", xml_version)
            except (json.JSONDecodeError, OSError):
                pass

        state = {
            "format_version": 1,
            "xml_version": xml_version,
            "mod_order": mod_order,
            "mods": all_mods,
        }
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _migrate_state(self) -> dict:
        """Migrate from modsettings.lsx + pak scan to bg3_modstate.json.

        Called automatically on first _read_state() when no state file exists.
        Reads modsettings.lsx, scans the Mods/ folder for unregistered .pak
        files, and creates bg3_modstate.json as the new master.
        """
        # Read whatever is in modsettings.lsx
        data = self._read_modsettings()
        mod_order = list(data["mod_order"])
        mods = list(data["mods"])
        version = data["version"]

        # Build UUID lookup
        known_uuids = {m["uuid"].lower() for m in mods}

        # Build set of UUIDs already in mod_order for quick lookup
        mod_order_uuids = {u.lower() for u in mod_order}

        # Scan Mods/ folder for .pak files not yet registered
        if self._mods_path and self._mods_path.is_dir():
            uuid_to_pak: dict[str, str] = {}
            for pak in self._mods_path.glob("*.pak"):
                meta = self._lspk.read_pak_metadata(pak)
                if meta and meta.get("uuid"):
                    pak_uuid = meta["uuid"].lower()
                    uuid_to_pak[pak_uuid] = pak.name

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
                        # Also add to mod_order so the mod appears as active
                        if pak_uuid not in _HIDDEN_UUIDS and not is_base_game_mod(meta["uuid"]):
                            mod_order.append(meta["uuid"])
                            mod_order_uuids.add(pak_uuid)
                        print(
                            f"bg3_installer: migration — found unregistered pak: "
                            f"{pak.name} ({meta.get('name', '?')})",
                            file=sys.stderr,
                        )

            # Fill in pak_file for existing mods that don't have it
            for m in mods:
                if not m.get("pak_file"):
                    m["pak_file"] = uuid_to_pak.get(m["uuid"].lower(), "")

        # NOTE: Previously this block forced ALL mods into mod_order,
        # re-activating deactivated mods on every migration. Removed —
        # inactive mods must stay inactive to prevent savegame corruption.

        # Write the new state file
        self._write_state(mod_order, mods)

        count_active = len(mod_order)
        count_total = len(mods)
        print(
            f"bg3_installer: migrated to bg3_modstate.json — "
            f"{count_total} mods, {count_active} active",
            file=sys.stderr,
        )

        return {"version": version, "mod_order": mod_order, "mods": mods}

    # ── Legacy modsettings.lsx I/O (used by migration + deploy) ───────

    def _read_modsettings(self) -> dict:
        """Read modsettings.lsx, return defaults if missing."""
        if self._modsettings_path is None or not self._modsettings_path.is_file():
            return {
                "version": {"major": "4", "minor": "7", "revision": "1", "build": "3"},
                "mod_order": [],
                "mods": [],
            }
        return ModsettingsParser.read(self._modsettings_path)

    def _write_modsettings(
        self,
        mod_order: list[str],
        all_mods: list[dict],
    ) -> None:
        """Write modsettings.lsx with separate ModOrder and Mods nodes.

        Unlike ModsettingsWriter.write(), this method supports inactive
        mods: mods that are in the Mods node but NOT in ModOrder.

        Args:
            mod_order: UUIDs for ModOrder (active mods, load order).
            all_mods: ALL mod entries for the Mods node (active + inactive).
        """
        if self._modsettings_path is None:
            return

        path = self._modsettings_path

        # ── Read version from existing file ───────────────────────
        version = {"major": "4", "minor": "7", "revision": "1", "build": "3"}
        if path.is_file():
            existing = ModsettingsParser.read(path)
            version = existing["version"]

        # ── Ensure Gustav is present in ModOrder ───────────────────
        # Respect existing order (some mods like BG3AF must be before Gustav)
        has_gustav = any(is_base_game_mod(u) for u in mod_order)
        if not has_gustav:
            # No Gustav in order — prepend default
            mod_order = [GUSTAVX_UUID] + list(mod_order)

        # ── Deduplicate ModOrder ──────────────────────────────────
        final_order: list[str] = []
        seen_order: set[str] = set()
        for uuid in mod_order:
            key = uuid.strip().lower()
            if key not in seen_order:
                seen_order.add(key)
                final_order.append(uuid.strip())

        # ── Ensure Gustav is in all_mods ──────────────────────────
        all_mods_by_uuid: dict[str, dict] = {}
        for m in all_mods:
            key = m["uuid"].lower()
            if key not in all_mods_by_uuid:  # first wins, no dupes
                all_mods_by_uuid[key] = m
        for uuid in final_order:
            if is_base_game_mod(uuid) and uuid.lower() not in all_mods_by_uuid:
                entry = {
                    "uuid": uuid,
                    "name": "GustavX",
                    "folder": "GustavX",
                    "md5": "ef3fcba3f3684b3088ad1f9874d4957c",
                    "version64": "145241946983074840",
                    "publish_handle": "0",
                }
                all_mods_by_uuid[uuid.lower()] = entry

        # ── Build Mods XML (all mods: active first, then inactive) ─
        mods_lines: list[str] = []
        written_uuids: set[str] = set()

        # ── Build ModOrder XML ────────────────────────────────────
        mod_order_lines: list[str] = []
        written_order: set[str] = set()
        for uuid in final_order:
            key = uuid.strip().lower()
            if key in written_order:
                continue
            written_order.add(key)
            mod_order_lines.append(
                f'                        <node id="Module">\n'
                f'                            <attribute id="UUID" type="FixedString" '
                f'value="{_xml_escape(uuid.strip())}"/>\n'
                f'                        </node>'
            )

        # Active mods first (in load order)
        for uuid in final_order:
            key = uuid.lower()
            if key in written_uuids:
                continue
            attrs = all_mods_by_uuid.get(key)
            if attrs is None:
                attrs = {
                    "uuid": uuid, "name": uuid, "folder": "",
                    "md5": "", "version64": "0", "publish_handle": "0",
                }
            mods_lines.append(self._mod_xml(attrs))
            written_uuids.add(key)

        # ── Assemble full XML ─────────────────────────────────────
        xml = (
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<save>\n'
            f'    <version major="{version["major"]}" minor="{version["minor"]}" '
            f'revision="{version["revision"]}" build="{version["build"]}"/>\n'
            f'    <region id="ModuleSettings">\n'
            f'        <node id="root">\n'
            f'            <children>\n'
            f'                <node id="ModOrder">\n'
            f'                    <children>\n'
            f'{chr(10).join(mod_order_lines)}\n'
            f'                    </children>\n'
            f'                </node>\n'
            f'                <node id="Mods">\n'
            f'                    <children>\n'
            f'{chr(10).join(mods_lines)}\n'
            f'                    </children>\n'
            f'                </node>\n'
            f'            </children>\n'
            f'        </node>\n'
            f'    </region>\n'
            f'</save>\n'
        )

        # ── Backup ────────────────────────────────────────────────
        if path.is_file():
            backup = path.parent / "modsettings.lsx.backup"
            try:
                shutil.copy2(path, backup)
            except OSError as exc:
                print(f"bg3_installer: backup failed: {exc}", file=sys.stderr)

        # ── Write ─────────────────────────────────────────────────
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(xml, encoding="utf-8")

    @staticmethod
    def _mod_xml(attrs: dict) -> str:
        """Build XML for a single ModuleShortDesc node."""
        folder = _xml_escape(attrs.get("folder", "").strip())
        md5 = _xml_escape(attrs.get("md5", "").strip())
        name = _xml_escape(attrs.get("name", "").strip())
        pub_handle = attrs.get("publish_handle", "0") or "0"
        uuid_esc = _xml_escape(attrs.get("uuid", "").strip())
        ver64 = attrs.get("version64", "0") or "0"

        return (
            f'                        <node id="ModuleShortDesc">\n'
            f'                            <attribute id="Folder" type="LSString" value="{folder}"/>\n'
            f'                            <attribute id="MD5" type="LSString" value="{md5}"/>\n'
            f'                            <attribute id="Name" type="LSString" value="{name}"/>\n'
            f'                            <attribute id="PublishHandle" type="uint64" value="{pub_handle}"/>\n'
            f'                            <attribute id="UUID" type="guid" value="{uuid_esc}"/>\n'
            f'                            <attribute id="Version64" type="int64" value="{ver64}"/>\n'
            f'                        </node>'
        )
