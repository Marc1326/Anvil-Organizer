"""Spiel finden: Stores, Proton-Prefix, Dokumente- und Saves-Ordner."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _as_list(value: Any) -> list:
    """Normalize a scalar or list value into a list.

    Falsy scalars (0, "", None) become an empty list.
    """
    if isinstance(value, list):
        return value
    if value:
        return [value]
    return []


class _DetectionMixin:
    # ── Store-Erkennung ───────────────────────────────────────────────

    def detectGame(
        self,
        steam_games: dict[str, Path],
        gog_games: dict[str, Path],
        epic_games: dict[str, Path],
    ) -> bool:
        """Try to find this game in the provided store dictionaries.

        Each dictionary maps a store ID (as string) to an install path.
        Iterates Steam -> GOG -> Epic and stops at the first match.
        Sets ``_game_path`` and ``_detected_store`` on success.

        Returns:
            True if the game was found in any store.
        """
        for steam_id in _as_list(self.GameSteamId):
            key = str(steam_id)
            if key in steam_games:
                self.setGamePath(steam_games[key], store="steam")
                return True

        for gog_id in _as_list(self.GameGogId):
            key = str(gog_id)
            if key in gog_games:
                self.setGamePath(gog_games[key], store="gog")
                return True

        for epic_id in _as_list(self.GameEpicId):
            key = str(epic_id)
            if key in epic_games:
                self.setGamePath(epic_games[key], store="epic")
                return True

        return False

    def setGamePath(self, path: Path | str, store: str | None = None) -> None:
        """Manually set the game installation path.

        Args:
            path:  Absolute path to the game directory.
            store: Which store this path came from ('steam', 'gog', 'epic')
                   or None for manual selection.
        """
        self._game_path = Path(path)
        self._detected_store = store

    def setModIndex(self, index) -> None:
        """Attach the instance's mod index for framework detection.

        Without it, only hand-installed frameworks in the game
        directory are found.
        """
        self._mod_index = index

    def setFrameworkInstance(self, instance_path) -> None:
        """Instanz, deren Framework-Ablage (``.frameworks/``) mitzählt."""
        self._fw_instance = Path(instance_path) if instance_path else None

    def looksValid(self, path: Path | str) -> bool:
        """Check whether *path* looks like a valid installation of this game.

        Tests for the presence of ``GameBinary``.  On Linux the binary may
        or may not have a .exe extension (native vs. Proton), so both
        variants are checked.

        Args:
            path: Directory to validate.

        Returns:
            True if the game binary was found.
        """
        directory = Path(path)
        binary = Path(self.GameBinary)

        if (directory / binary).exists():
            return True

        # Try without .exe suffix (native Linux build)
        if binary.suffix.lower() == ".exe":
            if (directory / binary.with_suffix("")).exists():
                return True

        return False

    # ── Getter ────────────────────────────────────────────────────────

    def gameDirectory(self) -> Path | None:
        """Return the game installation path, or None if not detected."""
        return self._game_path

    def isInstalled(self) -> bool:
        """Return True if the game has been detected and the path is set."""
        return self._game_path is not None

    def detectedStore(self) -> str | None:
        """Return which store the game was found in ('steam', 'gog', 'epic', or None)."""
        return self._detected_store

    def protonPrefix(self) -> Path | None:
        """Return the Proton prefix path for this game, or None."""
        if self._detected_store != "steam":
            return None

        from anvil.stores.steam_utils import find_steam_path
        steam_root = find_steam_path()
        if steam_root is None:
            return None

        # Alle Steam Library Folders sammeln (inkl. externe Platten)
        libraries = [steam_root]
        vdf = steam_root / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                import re
                text = vdf.read_text(encoding="utf-8")
                for match in re.finditer(r'"path"\s+"([^"]+)"', text):
                    lib = Path(match.group(1))
                    if lib.is_dir() and lib not in libraries:
                        libraries.append(lib)
            except OSError:
                pass

        # In allen Libraries nach Compatdata suchen
        for lib in libraries:
            for steam_id in _as_list(self.GameSteamId):
                prefix = lib / "steamapps" / "compatdata" / str(steam_id) / "pfx"
                if prefix.is_dir():
                    return prefix

        return None

    def findProtonRun(self) -> tuple[Path, Path, Path] | None:
        """Find the Proton runner for this Steam game.

        Locates the ``proton`` script and compat-data directory needed
        to launch arbitrary .exe files via ``proton run <exe>``.

        Returns:
            Tuple of (proton_script, compat_data_dir, steam_root) or
            None if any component is missing.  *proton_script* is the
            absolute path to the ``proton`` Python script,
            *compat_data_dir* is the game's compatdata directory
            (containing ``pfx/``), and *steam_root* is the Steam
            installation root.
        """
        if self._detected_store != "steam":
            return None

        from anvil.stores.steam_utils import find_steam_path
        steam_root = find_steam_path()
        if steam_root is None:
            return None

        # Collect all Steam library folders (including external drives)
        libraries = [steam_root]
        vdf = steam_root / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                import re as _re
                text = vdf.read_text(encoding="utf-8")
                for match in _re.finditer(r'"path"\s+"([^"]+)"', text):
                    lib = Path(match.group(1))
                    if lib.is_dir() and lib not in libraries:
                        libraries.append(lib)
            except OSError:
                pass

        # Find the compat-data directory for this game
        compat_data: Path | None = None
        for lib in libraries:
            for steam_id in _as_list(self.GameSteamId):
                candidate = lib / "steamapps" / "compatdata" / str(steam_id)
                if candidate.is_dir():
                    compat_data = candidate
                    break
            if compat_data is not None:
                break

        if compat_data is None:
            return None

        # Read config_info to find the Proton installation path.
        # Line 1 = version string, line 2 = path to fonts dir inside Proton.
        # From the fonts path we can derive the Proton root.
        config_info = compat_data / "config_info"
        proton_script: Path | None = None
        if config_info.is_file():
            try:
                lines = config_info.read_text(encoding="utf-8").splitlines()
                if len(lines) >= 2:
                    # Line 2 is e.g. /path/to/Proton - Experimental/files/share/fonts/
                    fonts_path = Path(lines[1])
                    # Walk up to the Proton root (contains the "proton" script)
                    candidate = fonts_path
                    for _ in range(6):  # max depth to search upward
                        candidate = candidate.parent
                        if (candidate / "proton").is_file():
                            proton_script = candidate / "proton"
                            break
            except OSError:
                pass

        # Fallback: search for Proton in all libraries by newest version
        if proton_script is None:
            for lib in libraries:
                common = lib / "steamapps" / "common"
                if not common.is_dir():
                    continue
                proton_dirs = sorted(
                    [d for d in common.iterdir()
                     if d.name.startswith("Proton") and (d / "proton").is_file()],
                    key=lambda d: d.name,
                    reverse=True,
                )
                if proton_dirs:
                    proton_script = proton_dirs[0] / "proton"
                    break

        if proton_script is None:
            return None

        return proton_script, compat_data, steam_root

    def icon(self) -> str | None:
        """Return path to a game icon, or None.

        Subclasses can override this to provide a custom icon.
        """
        return None

    # ── Proton-Pfad-Aufloesung (Default-Implementierungen) ───────────

    def gameDocumentsDirectory(self) -> Path | None:
        """Return the game's documents directory, or None.

        Default: Wenn ``_WIN_DOCUMENTS`` gesetzt ist, wird der Pfad
        automatisch ueber den Proton-Prefix aufgeloest.
        Subklassen koennen diese Methode ueberschreiben — der Override
        gewinnt via Python MRO.
        """
        if not self._WIN_DOCUMENTS:
            return None
        prefix = self.protonPrefix()
        if prefix is not None:
            path = prefix / self._WIN_DOCUMENTS
            if path.is_dir():
                return path
        return None

    def gameSavesDirectory(self) -> Path | None:
        """Return the save game directory, or None.

        Default: Wenn ``_WIN_SAVES`` gesetzt ist, wird der Pfad
        automatisch ueber den Proton-Prefix aufgeloest.
        Subklassen koennen diese Methode ueberschreiben — der Override
        gewinnt via Python MRO.
        """
        if not self._WIN_SAVES:
            return None
        prefix = self.protonPrefix()
        if prefix is not None:
            path = prefix / self._WIN_SAVES
            if path.is_dir():
                return path
        return None
