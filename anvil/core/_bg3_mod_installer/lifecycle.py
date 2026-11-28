"""Installieren, aktivieren, einsortieren und deaktivieren; .pak-Dateien umschalten."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from anvil.plugins.games.bg3_mod_handler import is_base_game_mod


class _LifecycleMixin:
    # ── Public API ─────────────────────────────────────────────────────

    def check_pak_duplicate(self, archive_path: Path) -> dict | None:
        """Check if a .pak (or archive containing .pak) has a UUID already installed.

        Returns dict with 'name', 'uuid', 'pak_file' of the existing mod, or None.
        """
        if archive_path.suffix.lower() == ".pak":
            meta = self._lspk.read_pak_metadata(archive_path)
            if meta and meta.get("uuid"):
                return self._find_existing_by_uuid(meta["uuid"])
            return None

        # Archive — extract, scan paks, clean up
        extracted = self._extract_archive(archive_path)
        if extracted is None:
            return None
        try:
            for pak in Path(extracted).rglob("*.pak"):
                meta = self._lspk.read_pak_metadata(pak)
                if meta and meta.get("uuid"):
                    existing = self._find_existing_by_uuid(meta["uuid"])
                    if existing:
                        return existing
        finally:
            shutil.rmtree(extracted, ignore_errors=True)
        return None

    def _find_existing_by_uuid(self, uuid: str) -> dict | None:
        """Return existing mod info if UUID is already in state, else None."""
        data = self._read_state()
        for m in data["mods"]:
            if m["uuid"].lower() == uuid.lower():
                return {"name": m.get("name", ""), "uuid": m["uuid"],
                        "pak_file": m.get("pak_file", "")}
        return None

    def install_mod(self, archive_path: Path) -> dict | None:
        """Install a mod from an archive (ZIP/RAR/7z) or a single .pak.

        Detects mod type automatically:
          - Framework (BG3SE etc.): files copied to game directory
          - Standard (pak): .pak to Mods folder + modsettings.lsx entry
          - Data-Override: loose files to Data/ directory

        Returns:
            Dict with name, type, status — or None on error.
        """
        # Single .pak — always standard pak type
        if archive_path.suffix.lower() == ".pak":
            return self._install_pak_single(archive_path)

        # Archive — extract first, then detect type
        extracted = self._extract_archive(archive_path)
        if extracted is None:
            return None

        try:
            return self._install_from_extracted(Path(extracted), archive_path.stem)
        finally:
            shutil.rmtree(extracted, ignore_errors=True)

    def activate_mod(self, uuid: str) -> bool:
        """Move a mod from inactive to active (add to ModOrder).

        Also restores the .pak file from Mods/.disabled/ back to Mods/
        so BG3 actually loads it.
        """
        if self._state_file_path() is None and self._modsettings_path is None:
            return False

        data = self._read_state()
        mod_order = data["mod_order"]
        mods = data["mods"]

        # Check mod exists in Mods node
        if not any(m["uuid"].lower() == uuid.lower() for m in mods):
            # Not in Mods node — try to find metadata from .pak file
            meta = self._find_pak_metadata(uuid)
            if meta is None:
                print(f"bg3_installer: UUID {uuid} not found in Mods or pak files",
                      file=sys.stderr)
                return False
            # Add to Mods node
            mods.append({
                "uuid": meta["uuid"],
                "name": meta.get("name", ""),
                "folder": meta.get("folder", ""),
                "md5": "",
                "version64": meta.get("version", "0") or "0",
                "publish_handle": "0",
            })
            print(f"bg3_installer: added '{meta.get('name', uuid)}' to Mods node",
                  file=sys.stderr)

        # Already active?
        if any(u.lower() == uuid.lower() for u in mod_order):
            return True

        # Restore .pak from .disabled/ back to Mods/
        self._restore_pak(uuid, mods)

        # Add to end of ModOrder
        mod_order.append(uuid)

        # Also move to end of mods list so display order matches mod_order
        entry = None
        rest = []
        for m in mods:
            if m["uuid"].lower() == uuid.lower() and entry is None:
                entry = m
            else:
                rest.append(m)
        if entry is not None:
            mods = rest + [entry]

        self._write_state(mod_order, mods)
        # Auto-deploy: immediately write modsettings.lsx
        self._write_modsettings(mod_order, mods)
        return True

    def insert_mod_at(self, uuid: str, before_uuid: str, activate: bool = True) -> bool:
        """Position a newly installed mod before a reference mod.

        If activate is True, add to ModOrder before before_uuid.
        If activate is False, reposition in the inactive section of the mods list.
        """
        data = self._read_state()
        mod_order = data["mod_order"]
        mods = data["mods"]

        if activate:
            # Ensure mod is in Mods node
            if not any(m["uuid"].lower() == uuid.lower() for m in mods):
                meta = self._find_pak_metadata(uuid)
                if meta is None:
                    return False
                mods.append({
                    "uuid": meta["uuid"],
                    "name": meta.get("name", ""),
                    "folder": meta.get("folder", ""),
                    "md5": "",
                    "version64": meta.get("version", "0") or "0",
                    "publish_handle": "0",
                })

            # Remove from mod_order if already there
            mod_order = [u for u in mod_order if u.lower() != uuid.lower()]

            # Find position of before_uuid in mod_order
            pos = len(mod_order)
            for i, u in enumerate(mod_order):
                if u.lower() == before_uuid.lower():
                    pos = i
                    break

            mod_order.insert(pos, uuid)

            # Also reposition in mods list so display order matches
            entry = None
            rest = []
            for m in mods:
                if m["uuid"].lower() == uuid.lower() and entry is None:
                    entry = m
                else:
                    rest.append(m)
            if entry is not None:
                new_mods = []
                inserted = False
                for m in rest:
                    if m["uuid"].lower() == before_uuid.lower() and not inserted:
                        new_mods.append(entry)
                        inserted = True
                    new_mods.append(m)
                if not inserted:
                    new_mods.append(entry)
                mods = new_mods

            self._write_state(mod_order, mods)
            self._write_modsettings(mod_order, mods)
        else:
            # Reposition in mods list (inactive section ordering)
            entry = None
            remaining = []
            for m in mods:
                if m["uuid"].lower() == uuid.lower() and entry is None:
                    entry = m
                else:
                    remaining.append(m)

            if entry is None:
                return False

            new_mods = []
            inserted = False
            for m in remaining:
                if m["uuid"].lower() == before_uuid.lower() and not inserted:
                    new_mods.append(entry)
                    inserted = True
                new_mods.append(m)
            if not inserted:
                new_mods.append(entry)

            self._write_state(mod_order, new_mods)

        return True

    def deactivate_mod(self, uuid: str) -> bool:
        """Move a mod from active to inactive (remove from ModOrder).

        The mod entry stays in the Mods node so it is not lost.
        The .pak file is moved to Mods/.disabled/ so BG3 cannot load it.
        """
        if self._state_file_path() is None and self._modsettings_path is None:
            return False

        if is_base_game_mod(uuid):
            print("bg3_installer: cannot deactivate Gustav/GustavDev", file=sys.stderr)
            return False

        data = self._read_state()
        mod_order = data["mod_order"]
        mods = data["mods"]

        # Remove from ModOrder (case-insensitive)
        new_order = [u for u in mod_order if u.lower() != uuid.lower()]
        if len(new_order) == len(mod_order):
            # Was not active
            return True

        # Move .pak to .disabled/ so BG3 cannot load it
        self._disable_pak(uuid, mods)

        self._write_state(new_order, mods)
        # Auto-deploy: immediately write modsettings.lsx
        self._write_modsettings(new_order, mods)
        return True

    # ── .pak file management for activate/deactivate ─────────────────

    def _disable_pak(self, uuid: str, mods: list[dict]) -> None:
        """Move .pak file from Mods/ to Mods/.disabled/."""
        if not self._mods_path:
            return
        pak_name = self._pak_name_for_uuid(uuid, mods)
        if not pak_name:
            return
        src = self._mods_path / pak_name
        if not src.exists():
            return
        disabled_dir = self._mods_path / ".disabled"
        disabled_dir.mkdir(parents=True, exist_ok=True)
        dst = disabled_dir / pak_name
        try:
            shutil.move(str(src), str(dst))
            print(f"bg3_installer: disabled — moved {pak_name} to .disabled/",
                  file=sys.stderr)
        except OSError as e:
            print(f"bg3_installer: failed to move {pak_name} to .disabled/: {e}",
                  file=sys.stderr)

    def _restore_pak(self, uuid: str, mods: list[dict]) -> None:
        """Restore .pak file from Mods/.disabled/ back to Mods/."""
        if not self._mods_path:
            return
        pak_name = self._pak_name_for_uuid(uuid, mods)
        if not pak_name:
            return
        disabled_dir = self._mods_path / ".disabled"
        src = disabled_dir / pak_name
        if not src.exists():
            return
        dst = self._mods_path / pak_name
        if dst.exists():
            # Already in Mods/ — nothing to restore
            return
        try:
            shutil.move(str(src), str(dst))
            print(f"bg3_installer: restored — moved {pak_name} from .disabled/",
                  file=sys.stderr)
        except OSError as e:
            print(f"bg3_installer: failed to restore {pak_name}: {e}",
                  file=sys.stderr)

    def _pak_name_for_uuid(self, uuid: str, mods: list[dict]) -> str | None:
        """Find the .pak filename for a given UUID from state or by scanning."""
        # First: check state data
        for m in mods:
            if m["uuid"].lower() == uuid.lower() and m.get("pak_file"):
                return m["pak_file"]
        # Fallback: scan Mods/ folder
        if self._mods_path and self._mods_path.is_dir():
            for pak in self._mods_path.glob("*.pak"):
                meta = self._lspk.read_pak_metadata(pak)
                if meta and meta.get("uuid", "").lower() == uuid.lower():
                    return pak.name
        return None
