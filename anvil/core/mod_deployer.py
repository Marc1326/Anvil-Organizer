"""Symlink-based mod deployment for Linux.

Deploys mods from ``.mods/`` into the game directory by creating
symbolic links.  A JSON manifest tracks all created links so they
can be cleanly removed (purged) afterwards.

Workflow::

    deployer = ModDeployer(instance_path, game_path)
    result   = deployer.deploy()   # before game start
    ...                             # play game
    result   = deployer.purge()    # after game ends

Safety rules:

- Real (non-symlink) game files are NEVER overwritten.
- Only symlinks pointing into ``.mods/`` are removed during purge.
- Empty directories created during deploy are tracked and cleaned up.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from anvil.core._mod_deployer.deploy import (  # noqa: F401
    _DeployMixin,
    _drop_duplicate_links,
    _index_rel_paths,
    _luecke,
)
from anvil.core._mod_deployer.load_order import _LoadOrderMixin
from anvil.core._mod_deployer.paths import framework_key  # noqa: F401
from anvil.core._mod_deployer.paths import (  # noqa: F401
    _MOUNT_MAGIC,
    _PAK_EXTENSIONS,
    _PAK_ORDER_EXTENSIONS,
    has_deploy_anchor,
    load_order_index,
    matches_direct_install,
    pak_load_order_name,
    pak_order_allows,
    route_deploy_path,
    strip_deploy_prefixes,
    unreal_mount_point,
)
from anvil.core._mod_deployer.purge import _PurgeMixin
from anvil.core._mod_deployer.result import DeployResult  # noqa: F401
from anvil.core.deploy_rules import SKIP_DIRS as _SKIP_DIRS, is_metadata_rel  # noqa: F401

if TYPE_CHECKING:
    from anvil.core.modindex import ModIndex


class ModDeployer(_DeployMixin, _LoadOrderMixin, _PurgeMixin):
    """Symlink-based mod deployer.

    Args:
        instance_path: Root of the game instance
            (e.g. ``~/.anvil-organizer/instances/Cyberpunk 2077/``).
        game_path: Path to the game installation directory
            (e.g. ``~/.local/share/Steam/steamapps/common/Cyberpunk 2077``).
    """

    MANIFEST_NAME = ".deploy_manifest.json"

    def __init__(
        self,
        instance_path: Path,
        game_path: Path,
        direct_install_patterns: list[str] | None = None,
        profile_name: str = "Default",
        data_path: str = "",
        nest_under_mod_name: bool = False,
        lml_path: str = "",
        multi_folder_routes: dict[str, str] | None = None,
        needs_ba2_packing: bool = False,
        ba2_loose_paths: list[str] | None = None,
        copy_deploy_paths: list[str] | None = None,
        mod_index: ModIndex | None = None,
        redmod_path: str = "",
        separator_deploy_paths: dict[str, str] | None = None,
        pak_load_order_prefix: bool = False,
        pak_load_order_dirs: list[str] | None = None,
        pak_load_order_extensions: list[str] | None = None,
        pak_load_order_first_wins: bool = False,
        archive_load_order_file: str = "",
        mods_path: Path | None = None,
        profiles_path: Path | None = None,
        deploy_strip_prefixes: list[str] | None = None,
        deploy_anchors: list[str] | None = None,
        deploy_routes: list[dict] | None = None,
        keep_file_name_mods: set[str] | None = None,
    ) -> None:
        self._instance_path = instance_path
        self._game_path = game_path
        self._data_path = data_path
        self._nest_under_mod_name = nest_under_mod_name
        self._lml_path = lml_path
        self._redmod_path = redmod_path
        self._multi_folder_routes = multi_folder_routes or {}
        self._deploy_strip = deploy_strip_prefixes or []
        self._deploy_anchors = deploy_anchors or []
        self._deploy_routes = deploy_routes or []
        self._mount_cache: dict[str, str] = {}
        self._explicit_mods_path = mods_path is not None
        self._explicit_profiles_path = profiles_path is not None
        self._mods_path = mods_path if mods_path is not None else instance_path / ".mods"
        self._profiles_dir = profiles_path if profiles_path is not None else instance_path / ".profiles"
        self._profile_path = self._profiles_dir / profile_name
        self._manifest_path = instance_path / self.MANIFEST_NAME
        self._direct_patterns = [p.lower() for p in (direct_install_patterns or [])]
        self._needs_ba2_packing = needs_ba2_packing
        self._ba2_loose_paths = ba2_loose_paths or []
        self._copy_deploy_paths = [p.replace("\\", "/") for p in (copy_deploy_paths or [])]
        self._mod_index = mod_index
        self._separator_deploy_paths = separator_deploy_paths or {}
        self._pak_load_order_prefix = pak_load_order_prefix
        self._pak_load_order_dirs = pak_load_order_dirs or []
        self._pak_load_order_extensions = (
            {str(e).lower() for e in pak_load_order_extensions}
            if pak_load_order_extensions else None
        )
        self._pak_load_order_first_wins = pak_load_order_first_wins
        self._archive_load_order_file = archive_load_order_file.replace("\\", "/").strip("/")
        self._skipped_mods: set[str] = set()
        # Frameworks aus der eigenen Ablage: Schluessel -> Ordner, niedrigste zuerst
        self._framework_dirs: dict[str, Path] = {}
        self._keep_file_name_mods: set[str] = {
            str(n).lower() for n in (keep_file_name_mods or set())
        }

    def set_separator_deploy_paths(self, paths: dict[str, str]) -> None:
        """Eigene Zielpfade je Trenner."""
        self._separator_deploy_paths = dict(paths or {})

    def set_skipped_mods(self, names) -> None:
        """Mod folders to leave out of the next deploy.

        Used for frameworks the user switched off — they stay in
        ``.mods/`` but never reach the game directory.
        """
        self._skipped_mods = {str(n).lower() for n in names}

    def set_frameworks(self, eintraege) -> None:
        """Frameworks aus der Ablage, niedrigste Prioritaet zuerst.

        *eintraege*: (Name, Ordner). Sie kommen vor allen Mods ins Spiel --
        bringt eine Mod dieselbe Datei mit, gewinnt die Mod.
        """
        self._framework_dirs = {
            framework_key(name): Path(ordner) for name, ordner in eintraege
        }

    def set_keep_file_name_mods(self, names) -> None:
        """Mods, deren Dateinamen unangetastet bleiben.

        Manche Mods bringen einen Loader mit, der seine Dateien am
        exakten Namen sucht. Der vorangestellte Zaehler wuerde ihn ins
        Leere laufen lassen. Der Preis: die Position dieser Mod in der
        Liste wirkt dann nicht mehr.
        """
        self._keep_file_name_mods = {str(n).lower() for n in names}

    def keeps_file_names(self, mod_name: str) -> bool:
        """True, wenn *mod_name* von der Durchnummerierung ausgenommen ist."""
        return mod_name.lower() in self._keep_file_name_mods

    def is_direct_install(self, mod_name: str) -> bool:
        """Return True if *mod_name* matches a direct-install pattern."""
        return matches_direct_install(mod_name.lower(), self._direct_patterns)

    def _mount_point_of(self, src: Path) -> str:
        """Mount-Point des Containers, zu dem *src* gehoert.

        Die drei Dateien eines Unreal-Containers tragen denselben Namen;
        die Auskunft steht nur in der ``.utoc``.  Damit landen ``.pak``
        und ``.ucas`` beim selben Ziel wie ihr Inhaltsverzeichnis.
        """
        if not self._deploy_routes or src.suffix.lower() not in _PAK_EXTENSIONS:
            return ""
        utoc = src.with_suffix(".utoc")
        schluessel = str(utoc)
        if schluessel not in self._mount_cache:
            self._mount_cache[schluessel] = (
                unreal_mount_point(utoc) if utoc.is_file() else ""
            )
        return self._mount_cache[schluessel]

    def set_ba2_packing_enabled(self, enabled: bool) -> None:
        """Choose whether packable loose files are omitted from symlink deploy."""
        self._needs_ba2_packing = enabled

    # ── Public API ─────────────────────────────────────────────────────

    def is_deployed(self) -> bool:
        """Return True if a deploy manifest exists."""
        return self._manifest_path.is_file()
