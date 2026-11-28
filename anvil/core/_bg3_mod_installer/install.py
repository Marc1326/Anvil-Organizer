"""Mod-Art erkennen, Archive entpacken und nach Art installieren."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from anvil.core._bg3_mod_installer.common import MOD_TYPE_DATA_OVERRIDE, MOD_TYPE_FRAMEWORK, MOD_TYPE_PAK


class _InstallMixin:
    # ── Mod-Type Detection ─────────────────────────────────────────────

    def detect_mod_type(self, file_list: list[str]) -> tuple[str, object]:
        """Detect mod type from extracted archive contents.

        Args:
            file_list: Relative file paths in the extracted archive.

        Returns:
            Tuple of (mod_type, extra_data):
              - ("framework", FrameworkMod) if framework match found
              - ("pak", None) if .pak files present
              - ("data_override", None) otherwise
        """
        # 1. Check framework patterns
        fw = self._plugin.is_framework_mod(file_list)
        if fw is not None:
            return (MOD_TYPE_FRAMEWORK, fw)

        # 2. Check for .pak files
        has_pak = any(f.lower().endswith(".pak") for f in file_list)
        if has_pak:
            return (MOD_TYPE_PAK, None)

        # 3. Everything else is a data override
        return (MOD_TYPE_DATA_OVERRIDE, None)

    # ── Private: install dispatchers ───────────────────────────────────

    def _install_from_extracted(self, temp_dir: Path, archive_name: str) -> dict | None:
        """Detect type and dispatch to the right installer."""
        # Collect all relative paths in the extracted archive
        file_list = [
            str(f.relative_to(temp_dir))
            for f in temp_dir.rglob("*")
            if f.is_file()
        ]

        if not file_list:
            print("bg3_installer: archive is empty", file=sys.stderr)
            return None

        mod_type, extra = self.detect_mod_type(file_list)

        if mod_type == MOD_TYPE_FRAMEWORK:
            return self._install_framework(temp_dir, extra)
        elif mod_type == MOD_TYPE_PAK:
            return self._install_pak_from_dir(temp_dir)
        else:
            return self._install_data_override(temp_dir, archive_name)

    def _install_pak_single(self, pak_path: Path) -> dict | None:
        """Install a single .pak file (no extraction needed)."""
        if self._mods_path is None:
            print("bg3_installer: Mods folder not found", file=sys.stderr)
            return None

        self._mods_path.mkdir(parents=True, exist_ok=True)

        dest = self._mods_path / pak_path.name
        shutil.copy2(pak_path, dest)

        return self._register_pak_files([dest])

    def _install_pak_from_dir(self, temp_dir: Path) -> dict | None:
        """Install .pak files from an extracted archive."""
        if self._mods_path is None:
            print("bg3_installer: Mods folder not found", file=sys.stderr)
            return None

        self._mods_path.mkdir(parents=True, exist_ok=True)

        pak_files: list[Path] = []
        for pak in temp_dir.rglob("*.pak"):
            dest = self._mods_path / pak.name
            shutil.copy2(pak, dest)
            pak_files.append(dest)

        if not pak_files:
            print("bg3_installer: no .pak files found in archive", file=sys.stderr)
            return None

        result = self._register_pak_files(pak_files)
        if result:
            result["type"] = MOD_TYPE_PAK
        return result

    def _register_pak_files(self, pak_files: list[Path]) -> dict | None:
        """Read metadata from paks and register in state (inactive)."""
        result_name = ""
        result_uuid = ""
        pak_names: list[str] = []

        data = self._read_state()
        mod_order = data["mod_order"]
        mods = data["mods"]
        existing_uuids = {m["uuid"].lower() for m in mods}

        for pak in pak_files:
            pak_names.append(pak.name)
            meta = self._lspk.read_pak_metadata(pak)
            if meta is None or not meta.get("uuid"):
                continue

            result_name = result_name or meta.get("name", "")
            result_uuid = result_uuid or meta.get("uuid", "")

            # Add to Mods node if not already there
            if meta["uuid"].lower() not in existing_uuids:
                mods.append({
                    "uuid": meta["uuid"],
                    "name": meta.get("name", ""),
                    "folder": meta.get("folder", ""),
                    "md5": "",
                    "version64": meta.get("version", "0") or "0",
                    "publish_handle": "0",
                    "pak_file": pak.name,
                })
                existing_uuids.add(meta["uuid"].lower())

        # Write back — mod is in Mods but NOT in ModOrder (inactive)
        self._write_state(mod_order, mods)

        result = {
            "name": result_name or pak_names[0],
            "type": MOD_TYPE_PAK,
            "uuid": result_uuid,
            "pak_files": pak_names,
            "status": "inactive",
        }
        return result

    def _install_framework(self, temp_dir: Path, fw) -> dict | None:
        """Install a framework mod (e.g. BG3SE) into the game directory."""
        if self._game_path is None:
            print("bg3_installer: game path not set, cannot install framework", file=sys.stderr)
            return None

        target_dir = self._game_path / fw.target if fw.target else self._game_path
        target_dir.mkdir(parents=True, exist_ok=True)

        # Find the framework files using the pattern
        installed_files: list[str] = []
        for src_file in temp_dir.rglob("*"):
            if not src_file.is_file():
                continue
            # Match against framework patterns (case-insensitive)
            rel = str(src_file.relative_to(temp_dir))
            name_lower = src_file.name.lower()

            # Copy files that match the pattern or are in the same directory
            # as a matching file
            matched = any(
                pat.lower() in name_lower or name_lower == pat.lower()
                for pat in fw.pattern
            )
            if matched:
                dest = target_dir / src_file.name
                shutil.copy2(src_file, dest)
                installed_files.append(str(dest.relative_to(self._game_path)))
            else:
                # Also copy sibling files (e.g. .ini configs next to DWrite.dll)
                for pat in fw.pattern:
                    pat_files = list(temp_dir.rglob(pat))
                    if pat_files:
                        pat_parent = pat_files[0].parent
                        if src_file.parent == pat_parent:
                            dest = target_dir / src_file.name
                            shutil.copy2(src_file, dest)
                            installed_files.append(
                                str(dest.relative_to(self._game_path))
                            )
                            break

        print(f"bg3_installer: framework '{fw.name}' installed → {target_dir} "
              f"({len(installed_files)} files)")

        return {
            "name": fw.name,
            "type": MOD_TYPE_FRAMEWORK,
            "target": fw.target,
            "files": installed_files,
            "status": "installed",
        }

    def _install_data_override(self, temp_dir: Path, mod_name: str) -> dict | None:
        """Install a data-override mod: copy loose files to Data/ (or rewritten path)."""
        if self._game_path is None:
            print("bg3_installer: game path not set, cannot install data override", file=sys.stderr)
            return None

        data_dir = self._game_path / "Data"
        data_dir.mkdir(parents=True, exist_ok=True)

        # Path rewrites: some archive paths need to go to bin/ etc. instead of Data/
        rewrites = self._plugin.get_data_override_path_rewrites() if self._plugin else {}

        # Detect common root — if archive has a single top-level folder,
        # strip it so files go directly into Data/
        top_entries = list(temp_dir.iterdir())
        content_root = temp_dir
        if len(top_entries) == 1 and top_entries[0].is_dir():
            content_root = top_entries[0]

        installed_files: list[str] = []
        for src_file in content_root.rglob("*"):
            if not src_file.is_file():
                continue
            rel = src_file.relative_to(content_root)
            rel_str = str(rel)

            # Check if this path matches a rewrite rule
            rewritten = False
            for prefix, target in rewrites.items():
                if rel_str.startswith(prefix) or rel_str.replace("\\", "/").startswith(prefix):
                    dest = self._game_path / target / rel_str[len(prefix):]
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_file, dest)
                    installed_files.append(str(Path(target) / rel_str[len(prefix):]))
                    rewritten = True
                    break

            if not rewritten:
                dest = data_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dest)
                installed_files.append(str(Path("Data") / rel))

        if not installed_files:
            print("bg3_installer: no files to install as data override", file=sys.stderr)
            return None

        # Save manifest for later uninstall
        self._save_override_manifest(mod_name, installed_files)

        print(f"bg3_installer: data override '{mod_name}' installed "
              f"({len(installed_files)} files)")

        return {
            "name": mod_name,
            "type": MOD_TYPE_DATA_OVERRIDE,
            "files": installed_files,
            "status": "installed",
        }

    # ── Framework helpers ──────────────────────────────────────────────

    def _get_frameworks(self) -> list[dict]:
        """Return installed/available framework mods."""
        result: list[dict] = []
        for fw, installed in self._plugin.get_installed_frameworks():
            result.append({
                "name": fw.name,
                "type": MOD_TYPE_FRAMEWORK,
                "description": fw.description,
                "installed": installed,
                "target": fw.target,
            })
        return result

    # ── Private helpers ────────────────────────────────────────────────

    def _find_pak_metadata(self, uuid: str) -> dict | None:
        """Find metadata for a UUID by scanning .pak files in the Mods folder."""
        if self._mods_path is None or not self._mods_path.is_dir():
            return None
        for pak in self._mods_path.glob("*.pak"):
            meta = self._lspk.read_pak_metadata(pak)
            if meta and meta.get("uuid", "").lower() == uuid.lower():
                return meta
        return None
