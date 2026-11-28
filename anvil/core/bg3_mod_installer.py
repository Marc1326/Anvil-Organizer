"""BG3 Mod Installer — install, activate, deactivate, reorder, uninstall.

Manages the full lifecycle of BG3 mods across three types:
  - STANDARD (pak): .pak files → Mods folder + modsettings.lsx
  - FRAMEWORK: Script Extender etc. → game directory (bin/, root)
  - DATA_OVERRIDE: Loose files → Data/ directory

Uses ModsettingsParser for reading and a custom XML writer that
supports inactive mods (in Mods node but not in ModOrder).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET  # noqa: F401

from anvil.core.subprocess_env import clean_subprocess_env
import zipfile
from pathlib import Path

from anvil.core._bg3_mod_installer.common import (  # noqa: F401
    MOD_TYPE_DATA_OVERRIDE,
    MOD_TYPE_FRAMEWORK,
    MOD_TYPE_PAK,
    _HIDDEN_UUIDS,
)
from anvil.core._bg3_mod_installer.install import _InstallMixin
from anvil.core._bg3_mod_installer.lifecycle import _LifecycleMixin
from anvil.core._bg3_mod_installer.modlist import _ModListMixin
from anvil.core._bg3_mod_installer.overrides import _OverrideMixin
from anvil.core._bg3_mod_installer.state import _StateMixin
from anvil.core.lspk_parser import LSPKReader
from anvil.plugins.games.bg3_mod_handler import (  # noqa: F401
    _get_attr_value,
    _get_module_attrs,
)


class BG3ModInstaller(
    _LifecycleMixin,
    _ModListMixin,
    _OverrideMixin,
    _InstallMixin,
    _StateMixin,
):
    """Full mod lifecycle manager for Baldur's Gate 3."""

    def __init__(self, game_plugin, instance_path: Path | None = None) -> None:
        self._plugin = game_plugin
        self._mods_path: Path | None = game_plugin.pak_mods_path()
        self._modsettings_path: Path | None = game_plugin.modsettings_path()
        self._game_path: Path | None = getattr(game_plugin, "_game_path", None)
        self._instance_path = instance_path
        self._lspk = LSPKReader()

    @staticmethod
    def _validate_extracted_paths(target_dir: str, fmt: str) -> None:
        """Post-extraction validation: remove files outside target dir."""
        real_dest = os.path.realpath(target_dir)
        for root, dirs, files in os.walk(real_dest):
            for fname in files:
                fpath = os.path.join(root, fname)
                resolved = os.path.realpath(fpath)
                if not resolved.startswith(real_dest + os.sep) and resolved != real_dest:
                    print(
                        f"bg3_installer: SECURITY — removing {fmt} entry "
                        f"with path traversal: {resolved!r}",
                        file=sys.stderr,
                    )
                    try:
                        os.remove(resolved)
                    except OSError:
                        pass

    @staticmethod
    def _extract_archive(archive_path: Path) -> str | None:
        """Extract an archive to a temp directory. Returns temp dir path."""
        tmp = tempfile.mkdtemp(prefix="bg3_mod_")
        suffix = archive_path.suffix.lower()

        try:
            if suffix == ".zip":
                real_tmp = os.path.realpath(tmp)
                with zipfile.ZipFile(archive_path, "r") as zf:
                    for member in zf.infolist():
                        resolved = os.path.realpath(
                            os.path.join(real_tmp, member.filename)
                        )
                        if not resolved.startswith(real_tmp + os.sep) and resolved != real_tmp:
                            print(
                                f"bg3_installer: SECURITY — skipping zip entry "
                                f"with path traversal: {member.filename!r}",
                                file=sys.stderr,
                            )
                            continue
                        zf.extract(member, tmp)
                return tmp

            if suffix == ".rar":
                unrar = shutil.which("unrar")
                if unrar is None:
                    print("bg3_installer: 'unrar' not found — install unrar", file=sys.stderr)
                    shutil.rmtree(tmp, ignore_errors=True)
                    return None
                subprocess.run(
                    [unrar, "x", "-o+", str(archive_path), tmp + "/"],
                    check=True, capture_output=True,
                    env=clean_subprocess_env(),
                )
                BG3ModInstaller._validate_extracted_paths(tmp, "RAR")
                return tmp

            if suffix == ".7z":
                p7z = shutil.which("7z") or shutil.which("7za")
                if p7z is None:
                    print("bg3_installer: '7z' not found — install p7zip", file=sys.stderr)
                    shutil.rmtree(tmp, ignore_errors=True)
                    return None
                subprocess.run(
                    [p7z, "x", f"-o{tmp}", str(archive_path), "-y"],
                    check=True, capture_output=True,
                    env=clean_subprocess_env(),
                )
                BG3ModInstaller._validate_extracted_paths(tmp, "7z")
                return tmp

            print(f"bg3_installer: unsupported archive format: {suffix}", file=sys.stderr)
            shutil.rmtree(tmp, ignore_errors=True)
            return None

        except (zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
            print(f"bg3_installer: extraction failed: {exc}", file=sys.stderr)
            shutil.rmtree(tmp, ignore_errors=True)
            return None
