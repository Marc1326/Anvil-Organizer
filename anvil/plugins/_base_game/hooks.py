"""Override-Punkte, die Spiel-Plugins ueberschreiben koennen."""

from __future__ import annotations

from pathlib import Path


class _HooksMixin:
    # ── Plugin-Liste (Bethesda) ──────────────────────────────────────

    def has_plugins_txt(self) -> bool:
        """Return True for games using modern asterisk plugins.txt state."""
        return self.PluginLoadOrderFormat == "asterisk"

    def plugins_txt_path(self) -> Path | None:
        """Return path to plugins.txt in the Proton prefix, or None."""
        return None

    def ba2_ini_path(self) -> Path | None:
        """Return absolute path to the BA2 registration INI file."""
        if not self.NeedsBa2Packing or not self.Ba2IniFile:
            return None
        get_docs = getattr(self, "gameDocumentsDirectory", None)
        if get_docs is not None:
            docs = get_docs()
            if docs is not None:
                return docs / self.Ba2IniFile
        return None

    # ── Konflikterkennung ───────────────────────────────────────────────

    def get_data_override_path_rewrites(self) -> dict[str, str]:
        """Return path prefix rewrites for data-override installation.

        Keys are prefixes found in archives, values are the correct
        target prefix relative to the game root.  Subclasses override
        this when some archive paths should not go into ``Data/``.

        Example: ``{"NativeMods/": "bin/NativeMods/"}`` maps
        ``NativeMods/BG3WASD.dll`` → ``bin/NativeMods/BG3WASD.dll``.
        """
        return {}

    def get_preset_kinds(self) -> list:
        """Charakter-Presets, die dieses Spiel kennt.

        Leer = das Spiel hat keine. Siehe ``anvil.core.character_presets``.
        """
        return []

    def get_default_categories(self) -> list[dict] | None:
        """Return game-specific default categories, or None to use global defaults.

        Each entry: ``{"id": int, "name": str}``.
        Subclasses override this for game-specific category sets.
        """
        return None

    def get_proton_env_overrides(self) -> dict[str, str]:
        """Return extra environment variables for Proton launch when shim DLLs are deployed.

        Subclasses override this to provide game-specific overrides
        (e.g. WINEDLLOVERRIDES for F4SE shim).  Default: empty dict.
        """
        return {}

    def get_conflict_ignores(self) -> list[str]:
        """Return glob patterns for files to ignore during conflict detection.

        Subclasses override this to declare game-specific patterns for
        files that commonly share names across mods but are harmless
        (e.g. readme files, per-mod metadata).

        Patterns use fnmatch syntax with ``**`` for directory wildcards.
        Matching is case-insensitive.

        Default: empty list (nothing ignored).
        """
        return []

    def read_archive_hashes(self, path: Path) -> frozenset[int] | None:
        """Pruefsummen der Dateien in einem gepackten Archiv.

        Zwei Archive mit derselben Pruefsumme liefern dieselbe
        Spieldatei -- damit laesst sich ein Konflikt erkennen, ohne die
        Klartextnamen zu kennen.

        Returns:
            Die Pruefsummen, oder ``None`` wenn die Datei kein lesbares
            Archiv ist. Wirft nicht -- der Aufrufer laeuft ueber hunderte
            Dateien und darf an einer kaputten nicht haengenbleiben.
        """
        return None

    # ── Override-Punkte (Subklassen können diese überschreiben) ───────

    def executables(self) -> list[dict[str, str]]:
        """Return a list of executable definitions for this game.

        Each entry is a dict with:
          - ``name``:   Display name
          - ``binary``: Path relative to the game directory

        The default implementation returns the main binary and,
        if set, the launcher.
        """
        result: list[dict[str, str]] = [
            {"name": self.GameName, "binary": self.GameBinary},
        ]
        if self.GameLauncher:
            result.append({"name": f"{self.GameName} Launcher", "binary": self.GameLauncher})
        return result

    def iniFiles(self) -> list[str]:
        """Return a list of INI/config filenames managed by this game.

        Default: empty list.
        """
        return []

    def profileSettingsFiles(self) -> list[Path]:
        """Settings files each profile keeps its own copy of ("local INIs").

        Default: none — the game opts in.
        """
        return []

    def _documents_ini_files(self) -> list[Path]:
        docs = self.gameDocumentsDirectory()
        if docs is None:
            return []
        return [docs / name for name in self.iniFiles()]

    def listSaves(self, folder: Path) -> list[Path]:
        """Find save-game files inside *folder*.

        Default: globs for ``*.{GameSaveExtension}``.

        Args:
            folder: Directory to search for saves.

        Returns:
            Sorted list of save-game file paths.
        """
        if not folder.is_dir():
            return []
        ext = self.GameSaveExtension
        return sorted(folder.glob(f"*.{ext}"), key=lambda p: p.stat().st_mtime, reverse=True)
