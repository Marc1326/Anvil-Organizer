"""Ergebnis eines Deploy- oder Purge-Laufs."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DeployResult:
    """Result of a deploy or purge operation."""

    success: bool = True
    links_created: int = 0
    links_removed: int = 0
    files_copied: int = 0
    dirs_created: int = 0
    dirs_removed: int = 0
    skipped_real_files: list[str] = field(default_factory=list)
    # Mods, deren Dateiliste veraltet war und neu eingelesen werden musste.
    stale_index_mods: list[str] = field(default_factory=list)
    # Pfade, die es nicht mehr gibt -- meist eine Umbenennung, kein Ausfall.
    changed_sources: list[str] = field(default_factory=list)
    # Echte Ausfaelle: Ordner fehlt, ist unlesbar, oder liefert nichts mehr.
    missing_sources: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    # Overlay: die Schicht hängt nach dem Abräumen noch am Spielordner.
    overlay_still_mounted: bool = False
