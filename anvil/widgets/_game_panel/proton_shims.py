"""Game-Panel: Proton-Shims und DLL-Overrides im Prefix."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from anvil.core.resource_path import get_anvil_base
from anvil.core.mod_deployer import ModDeployer
from anvil.widgets._game_panel.helpers import _dlog, _overlay_stage_root


class _ProtonShimsMixin:
    def _deploy_proton_shims(self, shim_files: list[str]) -> None:
        """Copy Proton shim DLLs into the game root and record in manifest."""
        plugin = self._current_plugin
        short = getattr(plugin, "GameShortName", "").lower() or "unknown"
        shim_dir = get_anvil_base() / "data" / "shims" / short
        # Im Overlay-Betrieb gehen die Shims in die Mod-Schicht. Landen sie im
        # Spielordner, bleiben sie dort fuer immer liegen -- niemand raeumt sie
        # ab, weil es kein Symlink-Manifest gibt.
        game_path = _overlay_stage_root(self) or self._current_game_path

        copied = []
        for fname in shim_files:
            src = shim_dir / fname
            if not src.is_file():
                print(f"[SHIM] Source not found: {src}", flush=True)
                continue
            dst = game_path / fname
            try:
                # Liegt dort ein Verweis (Symlink oder Hardlink in der
                # Overlay-Schicht) auf eine Mod-Datei, würde copy2 die Mod
                # selbst überschreiben -- erst lösen.
                if dst.is_symlink() or (dst.is_file() and dst.stat().st_nlink > 1):
                    dst.unlink()
                shutil.copy2(src, dst)
                copied.append(fname)
                print(f"[SHIM] Deployed {fname}", flush=True)
            except OSError as exc:
                print(f"[SHIM] Error copying {fname}: {exc}", flush=True)

        # Append to manifest
        if copied and self._instance_path is not None:
            manifest_path = self._instance_path / ModDeployer.MANIFEST_NAME
            if manifest_path.is_file():
                try:
                    text = manifest_path.read_text(encoding="utf-8")
                    manifest = json.loads(text)
                    for fname in copied:
                        manifest["symlinks"].append({
                            "link": fname,
                            "target": str(shim_dir / fname),
                            "mod": "__proton_shim__",
                            "type": "shim_copy",
                        })
                    manifest_path.write_text(
                        json.dumps(manifest, indent=2, ensure_ascii=False),
                        encoding="utf-8",
                    )
                except (OSError, json.JSONDecodeError) as exc:
                    print(f"[SHIM] Manifest update error: {exc}", flush=True)

    def _apply_proton_dll_overrides(self) -> None:
        """Write Wine DLL overrides to the Proton prefix user.reg."""
        plugin = self._current_plugin
        if plugin is None:
            _dlog("[DLL-OVR] Skipped: no plugin")
            return
        overrides = getattr(plugin, "GameProtonDllOverrides", {})
        if not overrides:
            _dlog("[DLL-OVR] Skipped: no overrides defined")
            return
        prefix = plugin.protonPrefix()
        if prefix is None:
            _dlog("[DLL-OVR] Skipped: no Proton prefix found")
            return
        _dlog(f"[DLL-OVR] Prefix: {prefix}")
        _dlog(f"[DLL-OVR] Overrides to apply: {overrides}")

        user_reg = prefix / "user.reg"
        if not user_reg.is_file():
            _dlog("[DLL-OVR] user.reg not found")
            return

        # Build the registry section key from the game binary name
        binary = getattr(plugin, "GameBinary", "")
        exe_name = Path(binary).name  # e.g. "Cyberpunk2077.exe"
        if not exe_name:
            return
        section = f"[Software\\\\Wine\\\\AppDefaults\\\\{exe_name}\\\\DllOverrides]"

        try:
            text = user_reg.read_text(encoding="utf-8")
        except OSError as exc:
            _dlog(f"[DLL-OVR] Failed to read user.reg: {exc}")
            return

        # Build override lines
        override_lines = []
        for dll_name, mode in overrides.items():
            override_lines.append(f'"{dll_name}"="{mode}"')

        if section in text:
            # Section exists — add missing entries
            idx = text.index(section)
            # Find the end of the section (next empty line or next section)
            section_end = text.find("\n\n", idx)
            if section_end == -1:
                section_end = len(text)
            existing_block = text[idx:section_end]

            new_entries = []
            for line in override_lines:
                dll_key = line.split("=")[0]
                if dll_key not in existing_block:
                    new_entries.append(line)

            if new_entries:
                insert_pos = section_end
                text = text[:insert_pos] + "\n" + "\n".join(new_entries) + text[insert_pos:]
                try:
                    user_reg.write_text(text, encoding="utf-8")
                    _dlog(f"[DLL-OVR] Added {len(new_entries)} overrides to existing section")
                except OSError as exc:
                    _dlog(f"[DLL-OVR] Write failed: {exc}")
            else:
                _dlog("[DLL-OVR] All overrides already present")
        else:
            # Create new section at end of file
            timestamp = int(time.time())
            new_section = (
                f"\n{section} {timestamp}\n"
                + "\n".join(override_lines)
                + "\n"
            )
            text = text.rstrip("\n") + "\n" + new_section
            try:
                user_reg.write_text(text, encoding="utf-8")
                _dlog(f"[DLL-OVR] Created new section with {len(override_lines)} overrides")
            except OSError as exc:
                _dlog(f"[DLL-OVR] Write failed: {exc}")

    def _remove_proton_dll_overrides(self) -> None:
        """Remove Wine DLL overrides from the Proton prefix user.reg."""
        plugin = self._current_plugin
        if plugin is None:
            return
        overrides = getattr(plugin, "GameProtonDllOverrides", {})
        if not overrides:
            return
        prefix = plugin.protonPrefix()
        if prefix is None:
            return

        user_reg = prefix / "user.reg"
        if not user_reg.is_file():
            return

        binary = getattr(plugin, "GameBinary", "")
        exe_name = Path(binary).name
        if not exe_name:
            return
        section = f"[Software\\\\Wine\\\\AppDefaults\\\\{exe_name}\\\\DllOverrides]"

        try:
            text = user_reg.read_text(encoding="utf-8")
        except OSError:
            return

        if section not in text:
            return

        # Remove the override entries we manage
        changed = False
        for dll_name in overrides:
            key = f'"{dll_name}"='
            lines = text.split("\n")
            new_lines = [l for l in lines if key not in l]
            if len(new_lines) != len(lines):
                changed = True
                text = "\n".join(new_lines)

        # If the section is now empty (only header + timestamp), remove it entirely
        idx = text.index(section)
        section_end = text.find("\n\n", idx)
        if section_end == -1:
            section_end = len(text)
        section_header_end = text.find("\n", idx)
        section_body = text[section_header_end + 1:section_end].strip()
        if not section_body:
            # Remove empty section
            text = text[:idx] + text[section_end:]
            changed = True

        if changed:
            try:
                user_reg.write_text(text, encoding="utf-8")
                _dlog("[DLL-OVR] Removed overrides from user.reg")
            except OSError as exc:
                _dlog(f"[DLL-OVR] Write failed: {exc}")
