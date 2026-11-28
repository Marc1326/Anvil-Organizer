"""Data-Overrides verwalten und ihr Manifest lesen/schreiben."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path


class _OverrideMixin:
    # ── Data-Override Management ───────────────────────────────────────

    def get_data_overrides(self) -> list[dict]:
        """Return list of installed data-override mods from manifests."""
        manifest_dir = self._override_manifest_dir()
        if manifest_dir is None or not manifest_dir.is_dir():
            return []
        result: list[dict] = []
        for json_file in sorted(manifest_dir.glob("*.json")):
            manifest = self._load_override_manifest(json_file.stem)
            if manifest:
                result.append(manifest)
        return result

    def uninstall_data_override(self, mod_name: str) -> bool:
        """Remove a data-override mod: delete files from Data/ + manifest."""
        manifest = self._load_override_manifest(mod_name)
        if manifest is None:
            print(f"bg3_installer: no manifest for '{mod_name}'", file=sys.stderr)
            return False

        if self._game_path is None:
            print("bg3_installer: game path not set", file=sys.stderr)
            return False

        # Delete each file
        for rel_path in manifest.get("files", []):
            full = self._game_path / rel_path
            if full.is_file():
                full.unlink()
                print(f"bg3_installer: deleted {full}")

        # Clean up empty directories (bottom-up), stop at game_path
        for rel_path in reversed(manifest.get("files", [])):
            parent = (self._game_path / rel_path).parent
            while parent != self._game_path and parent.is_dir():
                try:
                    parent.rmdir()  # only removes if empty
                except OSError:
                    break
                parent = parent.parent

        # Delete manifest
        manifest_dir = self._override_manifest_dir()
        if manifest_dir:
            json_path = manifest_dir / f"{mod_name}.json"
            if json_path.is_file():
                json_path.unlink()
                print(f"bg3_installer: manifest deleted {json_path}")

        return True

    # ── Data-Override Manifest I/O ─────────────────────────────────────

    def _override_manifest_dir(self) -> Path | None:
        """Return the directory for data-override manifests."""
        if self._instance_path is not None:
            return self._instance_path / ".data_overrides"
        return None

    def _save_override_manifest(self, mod_name: str, files: list[str]) -> None:
        """Write a JSON manifest for a data-override mod."""
        manifest_dir = self._override_manifest_dir()
        if manifest_dir is None:
            print("bg3_installer: no instance_path, cannot save manifest", file=sys.stderr)
            return
        manifest_dir.mkdir(parents=True, exist_ok=True)
        manifest = {
            "name": mod_name,
            "files": files,
            "installed_at": str(date.today()),
        }
        json_path = manifest_dir / f"{mod_name}.json"
        json_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    def _load_override_manifest(self, mod_name: str) -> dict | None:
        """Read a JSON manifest for a data-override mod."""
        manifest_dir = self._override_manifest_dir()
        if manifest_dir is None:
            return None
        json_path = manifest_dir / f"{mod_name}.json"
        if not json_path.is_file():
            return None
        try:
            return json.loads(json_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            print(f"bg3_installer: manifest read error: {exc}", file=sys.stderr)
            return None
