"""Framework-Mods: bekannte Definitionen, JSON-Dateien und Heuristik."""

from __future__ import annotations

import fnmatch
import json
import sys
from pathlib import Path

from anvil.plugins.framework_mod import FrameworkMod


class _FrameworkMixin:
    # ── Framework-Mod-Erkennung ──────────────────────────────────────

    def get_framework_mods(self) -> list[FrameworkMod]:
        """Return the list of known framework mods for this game.

        Subclasses override this to declare their framework mods.
        Default: empty list.
        """
        return []

    def all_framework_mods(self) -> list[FrameworkMod]:
        """Kombiniert Python- und JSON-Framework-Definitionen.

        Dies ist die Methode die der Core aufrufen soll.
        Python-Defs haben Vorrang bei Namenskonflikten.
        """
        python_fws = self.get_framework_mods()
        json_fws = self._load_json_frameworks()

        # Merge: Python gewinnt bei gleichem Namen
        known_names = {fw.name.lower() for fw in python_fws}
        for jfw in json_fws:
            if jfw.name.lower() not in known_names:
                python_fws.append(jfw)
                known_names.add(jfw.name.lower())

        return python_fws

    def _load_json_frameworks(self) -> list[FrameworkMod]:
        """Laedt FrameworkMod-Eintraege aus JSON-Dateien."""
        results: list[FrameworkMod] = []
        short = self.GameShortName.lower()
        json_name = f"game_{short}.json"

        for directory in self._framework_json_dirs():
            json_path = directory / json_name
            if not json_path.is_file():
                continue
            try:
                data = json.loads(json_path.read_text(encoding="utf-8"))
                for entry in data.get("frameworks", []):
                    results.append(FrameworkMod(
                        name=entry["name"],
                        pattern=entry.get("pattern", []),
                        target=entry.get("target", ""),
                        description=entry.get("description", ""),
                        detect_installed=entry.get("detect_installed", []),
                        required_by=entry.get("required_by", []),
                        nexus_id=int(entry.get("nexus_id", 0)),
                    ))
            except Exception as exc:
                print(
                    f"plugin: failed to load {json_path}: {exc}",
                    file=sys.stderr,
                )
        return results

    def _framework_json_dirs(self) -> list[Path]:
        """Verzeichnisse in denen nach JSON-Framework-Dateien gesucht wird."""
        from anvil.core.base_dir import anvil_base_paths
        from anvil.core.resource_path import get_anvil_base
        return [
            get_anvil_base() / "plugins" / "games",
            anvil_base_paths().user_plugins,
        ]

    def is_framework_mod(self, archive_contents: list[str]) -> FrameworkMod | None:
        """Check if an archive contains a known framework mod.

        Compares the file paths in *archive_contents* against the
        patterns declared by ``all_framework_mods()``.  Returns the
        first matching FrameworkMod, or None.

        Args:
            archive_contents: List of file paths inside the archive
                              (e.g. from zipfile.namelist()).
        """
        lower_contents = [f.lower().replace("\\", "/") for f in archive_contents]
        for fw in self.all_framework_mods():
            if self._patterns_match(fw, lower_contents):
                return fw
        return None

    @staticmethod
    def _patterns_match(fw: FrameworkMod, lower_contents: list[str]) -> bool:
        """Test *fw*'s patterns against already lowercased file paths."""
        for pattern in fw.pattern:
            pat = pattern.lower().replace("\\", "/")
            if '*' in pat or '?' in pat:
                if any(
                    fnmatch.fnmatch(entry, pat)
                    or fnmatch.fnmatch(entry.split("/")[-1], pat)
                    for entry in lower_contents
                ):
                    return True
            elif any(pat in entry for entry in lower_contents):
                return True
        return False

    def detect_possible_framework(
        self, archive_contents: list[str]
    ) -> dict | None:
        """Score-based heuristic to detect if an archive might be a framework.

        Returns a dict with score, reasons, and detected files if the score
        reaches the threshold (60), or None.
        """
        lower_contents = [f.lower().replace("\\", "/") for f in archive_contents]
        score = 0
        reasons: list[str] = []
        fw_files: list[str] = []

        # Criterion 1: Contains .dll/.exe/.so/.asi (+30)
        has_fw_ext = False
        for entry in lower_contents:
            ext = Path(entry).suffix
            if ext in self._FW_EXTENSIONS:
                has_fw_ext = True
                fw_files.append(entry)
        if has_fw_ext:
            score += 30
            reasons.append("executable_files")

        if not has_fw_ext:
            return None  # No point checking further without executables

        # DLLs im eigenen Unterordner eines Mod-Plugin-Ordners gehoeren zu
        # einer normalen Mod (red4ext/plugins/<Mod>/x.dll)
        plugin_dirs = [d.lower().strip("/") + "/"
                       for d in getattr(self, "GameModPluginDirs", [])]
        if plugin_dirs and all(
            any(f.startswith(d) and "/" in f[len(d):] for d in plugin_dirs)
            for f in fw_files
        ):
            return None

        # Criterion 2: Keywords in filename (+25)
        for entry in lower_contents:
            name_lower = Path(entry).stem.lower()
            if any(kw in name_lower for kw in self._FW_KEYWORDS):
                score += 25
                reasons.append("keyword_match")
                break

        # Criterion 3: Config file next to DLL (+15)
        dll_dirs = {str(Path(e).parent) for e in lower_contents
                    if Path(e).suffix in self._FW_EXTENSIONS}
        for entry in lower_contents:
            if Path(entry).suffix in self._CONFIG_EXTENSIONS:
                if str(Path(entry).parent) in dll_dirs:
                    score += 15
                    reasons.append("config_beside_dll")
                    break

        # Criterion 4: No typical mod files (+20)
        has_mod_files = any(
            Path(e).suffix in self._MOD_EXTENSIONS for e in lower_contents
        )
        if not has_mod_files:
            score += 20
            reasons.append("no_mod_files")

        # Criterion 5: Files at root level, not in Data/ (+10)
        all_outside_data = all(
            not e.startswith("data/") for e in lower_contents
            if Path(e).suffix in self._FW_EXTENSIONS
        )
        if all_outside_data:
            score += 10
            reasons.append("outside_data_dir")

        if score >= 60:
            return {
                "score": score,
                "reasons": reasons,
                "detected_files": fw_files,
            }
        return None

    def save_framework_to_json(
        self,
        name: str,
        target: str,
        detect_installed: list[str],
        pattern: list[str] | None = None,
    ) -> None:
        """Save a new framework entry to the user's plugin JSON file."""
        from anvil.core.base_dir import anvil_base_paths

        short = self.GameShortName.lower()
        json_path = anvil_base_paths().user_plugins / f"game_{short}.json"
        json_path.parent.mkdir(parents=True, exist_ok=True)

        data: dict = {"frameworks": []}
        if json_path.is_file():
            try:
                data = json.loads(json_path.read_text(encoding="utf-8"))
            except Exception:
                data = {"frameworks": []}

        # Check if framework with same name already exists
        existing = data.get("frameworks", [])
        for entry in existing:
            if entry.get("name", "").lower() == name.lower():
                return  # Already exists, don't duplicate

        new_entry: dict = {"name": name}
        if target:
            new_entry["target"] = target
        if detect_installed:
            new_entry["detect_installed"] = detect_installed
        if pattern:
            new_entry["pattern"] = pattern

        existing.append(new_entry)
        data["frameworks"] = existing

        json_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def read_framework_versions(self, roots: list[Path]) -> dict[str, str]:
        """Versionen, die das Spiel beim letzten Start geladen hat.

        ``roots`` sind die Ordner, in denen Logs landen (Spielordner,
        Schreibschicht). Schluessel: Framework-Name klein. Standard: nichts.
        """
        return {}

    def read_framework_log_times(self, roots: list[Path]) -> dict[str, float]:
        """Wann das Log zu jeder Version aus ``read_framework_versions`` entstand."""
        return {}

    def read_game_version(self, roots: list[Path]) -> str:
        """Spielversion, soweit ein Log sie verraet. Standard: unbekannt."""
        return ""

    def get_installed_frameworks(self) -> list[tuple[FrameworkMod, bool]]:
        """Check which framework mods are present.

        Returns a list of (FrameworkMod, is_installed) tuples.  A
        framework counts as installed when it has files in the instance's
        framework storage (``.frameworks/``), an old ``.mods/`` folder from
        before the move, or its ``detect_installed`` paths in the game
        directory (installed by hand — Anvil leaves those alone).

        Files with the ``.anvil-disabled`` suffix count as installed
        (deactivated frameworks remain visible in the UI).
        """
        managed = self._managed_framework_names()
        return [
            (fw, self.is_framework_stored(fw.name) or fw.name.lower() in managed
             or self._is_in_game_dir(fw))
            for fw in self.all_framework_mods()
        ]

    def is_framework_stored(self, fw_name: str) -> bool:
        """True, wenn das Framework in der Ablage der Instanz liegt."""
        inst = getattr(self, "_fw_instance", None)
        if inst is None:
            return False
        from anvil.core import framework_store
        return framework_store.is_stored(inst, fw_name)

    def managed_framework_mods(self) -> dict[str, list[str]]:
        """Map framework name (lowercase) to the mod folders providing it.

        Detection runs on the mod index instead of the game directory,
        so it works without anything being deployed.
        """
        if self._mod_index is None:
            return {}
        frameworks = self.all_framework_mods()
        found: dict[str, list[str]] = {}
        for mod_name in self._mod_index.mod_names():
            files = [
                str(entry.get("rel", "")).lower().replace("\\", "/")
                for entry in self._mod_index.get_file_list(mod_name)
            ]
            if not files:
                continue
            for fw in frameworks:
                if self._patterns_match(fw, files):
                    found.setdefault(fw.name.lower(), []).append(mod_name)
        return found

    def _managed_framework_names(self) -> set[str]:
        """Names (lowercase) of frameworks present in the instance's ``.mods/``."""
        return set(self.managed_framework_mods())

    def _is_in_game_dir(self, fw: FrameworkMod) -> bool:
        """True if *fw* was installed into the game directory by hand."""
        if self._game_path is None:
            return False
        for det_path in fw.detect_installed:
            if '*' in det_path or '?' in det_path:
                parent = (self._game_path / det_path).parent
                pattern = Path(det_path).name
                if parent.is_dir() and any(
                    fnmatch.fnmatch(f.name, pattern)
                    or fnmatch.fnmatch(f.name, pattern + ".anvil-disabled")
                    for f in parent.iterdir()
                ):
                    return True
            else:
                p = self._game_path / det_path
                disabled = p.with_name(p.name + ".anvil-disabled")
                if p.exists() or disabled.exists():
                    return True
        return False
