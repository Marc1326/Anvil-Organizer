"""Base class for Anvil Organizer game plugins.

Every game plugin inherits from BaseGame and sets class-level attributes
to describe the game. The store-detection logic in detectGame() works
automatically as long as the plugin provides at least one store ID.

Adapted for Linux (no Windows registry, Proton prefix support,
.exe-agnostic binary lookup).
"""

from __future__ import annotations

from pathlib import Path

from anvil.plugins._base_game.detection import _DetectionMixin, _as_list  # noqa: F401
from anvil.plugins._base_game.frameworks import _FrameworkMixin
from anvil.plugins._base_game.hooks import _HooksMixin
from anvil.plugins.framework_mod import FrameworkMod  # noqa: F401


class BaseGame(_DetectionMixin, _FrameworkMixin, _HooksMixin):
    """Base class that every game plugin must inherit from.

    Subclasses override class-level attributes to describe a game.
    The default method implementations should work for most games;
    override individual methods for game-specific behaviour.
    """

    # ── Pflicht-Attribute (Subklasse MUSS diese setzen) ──────────────

    Name: str = ""
    """Plugin display name, e.g. 'Cyberpunk 2077 Support Plugin'."""

    Author: str = ""
    """Plugin author."""

    Version: str = ""
    """Plugin version string."""

    GameName: str = ""
    """Human-readable game name, e.g. 'Cyberpunk 2077'."""

    GameShortName: str = ""
    """Unique short identifier, e.g. 'cyberpunk2077'."""

    GameBinary: str = ""
    """Main executable relative to the game directory, e.g. 'bin/x64/Cyberpunk2077.exe'."""

    GameDataPath: str = ""
    """Directory for mods relative to the game directory.  Empty string means game root."""

    # ── Optional-Attribute ────────────────────────────────────────────

    GameSteamId: int | list[int] = 0
    """One or more Steam App-IDs.  Use a list for games with multiple editions."""

    GameGogId: int | list[int] = 0
    """One or more GOG product IDs."""

    GameEpicId: str | list[str] = ""
    """One or more Epic/Legendary app name identifiers."""

    GameLauncher: str = ""
    """Alternative launcher binary relative to the game directory."""

    GameDocumentsDirectory: str = ""
    """Path to the game's documents folder.  Supports ~ for home."""

    GameSavesDirectory: str = ""
    """Path to the save-game folder.  Falls back to GameDocumentsDirectory."""

    GameSaveExtension: str = "save"
    """File extension for save-game files (without dot)."""

    GameNexusId: int = 0
    """Nexus Mods game ID."""

    GameNexusName: str = ""
    """Nexus Mods URL slug.  Falls back to GameShortName."""

    GameSupportURL: str = ""
    """Wiki or support URL for modding instructions."""

    GameLaunchArgs: list[str] = []
    """Extra arguments passed to the game binary on launch (e.g. ['--launcher-skip'])."""

    GameDirectInstallMods: list[str] = []
    """Mod name patterns for framework mods that must be copied (not symlinked) into the game directory.

    Matching is case-insensitive and uses 'contains' logic.
    These mods are NOT removed during purge.
    """

    GameLMLPath: str = ""
    """If set, mods containing install.xml are deployed as directory
    symlinks into this path (e.g. 'lml' for RDR2).  Empty = disabled."""

    GameRedmodPath: str = ""
    """If set, mods containing info.json (REDmod) are deployed as directory
    symlinks into this path (e.g. 'mods' for Cyberpunk 2077).  Empty = disabled."""

    NeedsRedmodDeploy: bool = False
    """If True, ``redMod.exe deploy`` is run before game launch to compile
    REDmod mods.  Only relevant for Cyberpunk 2077."""

    GameModsInSeveralProfiles: bool = False
    """If True and profiles are separated, a mod can belong to several
    profiles, each with its own place in the load order and its own switch
    (right-click → "Also use in profile …", column "Also in")."""

    GamePatchWatch: bool = False
    """If True, Anvil watches for new game patches (Steam news), marks mods
    that did not run with the installed game version (hourglass) and asks
    before updates or a game start that do not fit the installed version."""

    ProtonShimFiles: list[str] = []
    """DLL filenames shipped in anvil/data/shims/<GameShortName>/ that are
    copied into the game root during deploy and removed during purge.
    Only deployed when the corresponding framework is installed."""

    GameModPluginDirs: list[str] = []
    """Ordner, in denen normale Mods eigene DLLs in einem Unterordner
    mitbringen (Cyberpunk: ``red4ext/plugins/<Mod>/``). Solche DLLs machen
    ein Archiv nicht zum Framework-Verdacht."""

    GameCopyDeployPaths: list[str] = []
    """Relative paths (from game root) where files must be deployed as
    copies instead of symlinks.  Used when a tool (e.g. CET's Lua VM)
    cannot follow symlinks through Wine/Proton drive mappings.
    Files deployed this way use manifest type ``shim_copy`` and are
    removed during purge."""

    GameModDirs: list[str] = []
    """Ordner im Spiel, die ausschliesslich Mods enthalten.

    Was dort liegt und nicht im Deploy-Manifest steht, wurde von Hand
    installiert: es laedt bei jedem Start und ist ueber die Mod-Liste
    nicht abschaltbar. Anvil zeigt solche Funde als fremde Eintraege an
    (siehe ``anvil.core.foreign_mods``).

    Nur Ordner eintragen, in denen keine echten Spieldateien liegen --
    sonst wird jede Vanilla-Datei als Fund gemeldet. Leer = Pruefung aus.
    """

    # Unreal-Spiele mit ~mods-Ordner laden Paks alphabetisch nach Dateiname,
    # die zuletzt eingehaengte gewinnt. Ohne Zaehler im Namen ist die
    # Reihenfolge in Anvil fuer diese Spiele wirkungslos.
    # Achtung: viele Mod-Autoren verbieten das Umbenennen ausdruecklich --
    # Loader suchen ihre Dateien am Namen. Nur einschalten, wenn geprueft.
    # Diese Schalter benennt jede Pak-Datei um, unabhaengig vom Zielordner.
    GamePakLoadOrderPrefix: bool = False

    GamePakLoadOrderDirs: list[str] = []
    """Ordner ab Spielwurzel, in denen der Zaehler gesetzt werden darf
    (z.B. ``Stalker2/Content/Paks/~mods``).

    Leer = aus, es wird nichts umbenannt. Ordner wie ``LogicMods``, ``CNS``
    oder ``Binaries/Win64`` gehoeren nicht hinein: dort suchen die Loader
    ihre Dateien am Namen und finden sie mit Zaehler nicht mehr."""

    GamePakLoadOrderExtensions: list[str] = []
    """Dateiendungen, die den Zaehler bekommen (z.B. ``[".archive"]``).

    Leer = die Pak-Endungen der Unreal-Spiele. REDengine legt seine Mods
    nicht als Pak ab, braucht denselben Zaehler aber genauso."""

    GamePakLoadOrderFirstWins: bool = False
    """True, wenn die alphabetisch ERSTE Datei den Konflikt gewinnt.

    Unreal haengt seine Paks der Reihe nach ein und laesst das letzte
    gewinnen -- dort bekommt die niedrigste Prioritaet die kleinste Zahl.
    REDengine macht es umgekehrt (an drei Spielstarts gemessen, siehe
    ARCHITEKTUR): dort muss die hoechste Prioritaet die kleinste Zahl
    bekommen, sonst dreht der Zaehler Marcs Reihenfolge genau um."""

    GameArchiveLoadOrderFile: str = ""
    """Datei im Spielordner, in der das Spiel seine Ladereihenfolge fuer
    Archiv-Mods liest (z.B. ``archive/pc/mod/modlist.txt``).

    Ist sie gesetzt, schreibt der Deployer die Liste beim Ausrollen und
    entfernt sie beim Aufraeumen wieder. Leer = das Spiel kennt keine
    solche Datei."""

    # ── Zielverteilung innerhalb des Spielordners ──────────────────────
    # Spiele mit mehreren Mod-Arten brauchen mehr als ein Ziel. Stellar
    # Blade unterscheidet Pak-, Logic-, Movie- und CNS-Mods; jede Art
    # gehoert in einen eigenen Ordner, sonst wirkt sie nicht.

    GameDeployStripPrefixes: list[str] = []
    """Fuehrende Ordner im Mod-Archiv, die vor dem Einsortieren wegfallen
    (z.B. ``~mods``, ``LuaMod``).  Sie beschreiben die Mod-Art, gehoeren
    aber nicht in den Zielpfad."""

    GameDeployAnchors: list[str] = []
    """Ordnernamen, an denen ein Mod seine Zielstruktur bereits selbst
    mitbringt (z.B. ``Content``, ``Binaries``).  Beginnt ein Pfad damit,
    bleibt er unveraendert und wird nicht geroutet."""

    GameDeployRoutes: list[dict] = []
    """Regeln, die Dateien ohne eigene Struktur einem Ziel zuordnen.
    Jede Regel ist ein Dict mit ``dest`` und mindestens einem Kriterium:

    - ``suffixes``:     Dateiendungen, auch mehrteilig (``.dekcns.json``)
    - ``folders``:      Ordnernamen, die im Pfad vorkommen (``ue4ss``)
    - ``first_folder``: der oberste Ordner des Mods (``scripts``).  Fuer
      Pakete, denen nur der Elternordner fehlt -- ``dest`` kommt davor,
      der Rest des Pfades bleibt erhalten.

    Die erste passende Regel gewinnt; ohne Treffer bleibt der Pfad, wie
    er ist."""

    GameProtonDllOverrides: dict[str, str] = {}
    """Wine DLL overrides written to the Proton prefix user.reg during deploy.

    Keys are DLL names (without .dll), values are override modes
    (e.g. 'native,builtin'). Written under
    ``[Software\\\\Wine\\\\AppDefaults\\\\<GameBinary>\\\\DllOverrides]``
    and removed during purge.

    Example: ``{"winmm": "native,builtin", "version": "native,builtin"}``
    """

    ScriptExtenderDir: str = ""
    """Name of the Script Extender subdirectory inside Data/ (e.g. 'F4SE',
    'SFSE').  Used by the mod installer to fix archives that ship a bare
    ``Plugins/`` folder instead of ``<SE>/Plugins/``."""

    PRIMARY_PLUGINS: list[str] = []
    """Primary/DLC plugin files (.esm) that are always active.
    Only relevant for Bethesda Creation Engine games."""

    PluginLoadOrderFormat: str = ""
    """Persistence mechanism, e.g. ``asterisk`` for modern Bethesda games."""

    SupportsNativePluginSorting: bool = False
    """Whether Anvil's current parser fully supports safe native sorting."""

    PluginIndexFormat: str = ""
    """Index display mode; empty means no reliable index calculation."""

    ForcePrimaryPluginsActive: bool = True
    """Whether PRIMARY_PLUGINS are implicitly active and locked in the UI."""

    CreationClubFile: str = ""
    """Optional game-root manifest for implicitly loaded official content."""

    ImplicitPluginPrefixes: tuple[str, ...] = ()
    """Filename prefixes used when an official-content manifest is absent."""

    ImplicitPluginNames: tuple[str, ...] = ()
    """Known implicitly loaded plugin filenames outside the primary list."""


    # ── BA2-Packing (Bethesda-Spiele unter Proton) ─────────────────────

    NeedsBa2Packing: bool = False
    """If True, loose mod files are packed into BA2 archives during deploy."""

    Ba2Format: str = ""
    """BSArch format flag for general assets ('fo4', 'sse')."""

    Ba2TextureFormat: str = ""
    """BSArch format flag for textures ('fo4dds', 'sse')."""

    Ba2IniSection: str = ""
    """INI section for archive registration ('Archive')."""

    Ba2IniKey: str = ""
    """INI key for archive list ('sResourceArchive2List')."""

    Ba2IniFile: str = ""
    """Custom INI filename ('Fallout4Custom.ini')."""

    # ── Proton-Pfade (fuer automatische Aufloesung) ──────────────────

    _WIN_DOCUMENTS: str = ""
    """Windows-Pfad relativ zum Proton-Prefix fuer das Documents-Verzeichnis.

    Beispiel: 'drive_c/users/steamuser/Documents/My Games/Skyrim Special Edition'
    Wenn gesetzt und die Methode gameDocumentsDirectory() NICHT ueberschrieben wird,
    wird der Pfad automatisch aufgeloest.
    """

    _WIN_SAVES: str = ""
    """Windows-Pfad relativ zum Proton-Prefix fuer das Saves-Verzeichnis.

    Beispiel: 'drive_c/users/steamuser/Documents/My Games/Skyrim Special Edition/Saves'
    Wenn gesetzt und die Methode gameSavesDirectory() NICHT ueberschrieben wird,
    wird der Pfad automatisch aufgeloest.
    """

    # ── Beta-Markierung ───────────────────────────────────────────────

    Tested: bool = True
    """Ob das Plugin vollstaendig getestet ist.

    WIP-Plugins setzen dies auf False. Die UI zeigt dann '[Beta]' im Namen.
    """

    # ── Interner State ────────────────────────────────────────────────

    def __init__(self) -> None:
        self._game_path: Path | None = None
        self._detected_store: str | None = None
        self._mod_index = None
        self._fw_instance: Path | None = None

    # ── Heuristik: Unbekannte Frameworks erkennen ──────────────────────

    # Dateitypen die auf Framework hindeuten
    _FW_EXTENSIONS = {".dll", ".exe", ".so", ".asi"}
    # Dateitypen die auf normale Mods hindeuten
    _MOD_EXTENSIONS = {
        ".esp", ".esm", ".esl", ".pak", ".archive", ".dds",
        ".nif", ".mesh", ".gr2", ".bsa", ".ba2", ".pex",
    }
    # Keywords in Dateinamen die auf Framework hindeuten
    _FW_KEYWORDS = {
        "loader", "extender", "hook", "injector", "bridge",
        "patcher", "proxy", "launcher", "shim",
    }
    # Config-Dateitypen neben DLLs
    _CONFIG_EXTENSIONS = {".ini", ".toml", ".cfg", ".xml", ".json"}

    # Dateiendungen gepackter Archive, deren Inhalt fuer die
    # Konfliktpruefung geoeffnet werden soll. Leer = das Spiel packt
    # nichts, oder Anvil kann sein Format (noch) nicht lesen.
    GameArchiveSuffixes: list[str] = []

    # ── Repr ──────────────────────────────────────────────────────────

    def __repr__(self) -> str:
        installed = self._game_path or "not found"
        return f"<{self.__class__.__name__} '{self.GameName}' [{installed}]>"
