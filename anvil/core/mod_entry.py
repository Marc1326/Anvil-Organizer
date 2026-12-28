"""ModEntry dataclass and filesystem scanner.

A ``ModEntry`` holds all metadata for a single mod.  The
:func:`scan_mods_directory` function builds a list of entries by
merging data from three sources:

1. ``modlist.txt`` — load order of the profile (``.profiles/<Profil>/``)
2. ``active_mods.json`` — profile-specific enabled state
3. ``meta.ini``   — display name, version, author, etc.
4. Filesystem     — file count and total size (via ModIndex cache)
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from anvil.core.mod_list_io import (
    catch_all_position,
    read_active_mods,
    read_profile_modlist,
)
from anvil.core.mod_markers import META_KEY, parse_marker
from anvil.core.mod_metadata import read_meta_ini

if TYPE_CHECKING:
    from anvil.core.modindex import ModIndex


@dataclass
class ModEntry:
    """Complete metadata for a single mod."""

    name: str                              # Folder name under .mods/
    enabled: bool = True
    priority: int = 0                      # 0 = lowest (top of modlist.txt)
    install_path: Path | None = None       # .mods/<name>/

    # From meta.ini
    display_name: str = ""                 # May differ from folder name
    version: str = ""
    category: str = ""                     # Comma-separated IDs (primary first)
    primary_category: int = 0              # First ID in category list
    category_ids: list[int] = field(default_factory=list)  # Parsed IDs
    property_ids: list[int] = field(default_factory=list)  # Eigene Eigenschaften
    nexus_id: int = 0
    author: str = ""
    nexus_author: str = ""                 # Modder laut Nexus (nexusAuthor)
    description: str = ""
    url: str = ""
    install_date: str = ""                 # ISO format
    newest_version: str = ""               # Letzte Version auf Nexus (Abfrage)
    ignored_version: str = ""              # Diese Nexus-Version nicht melden
    nexus_updated: int = 0                 # Letzte Aenderung auf Nexus, Unix-Sekunden
    installation_file: str = ""            # Archivname, aus dem die Mod installiert wurde
    file_id: int = 0                       # Installierte Nexus-Datei
    newest_file_id: int = 0                # Neueste Fassung dieser Datei (0 = unbekannt)
    newest_file_name: str = ""             # Ihr Archivname auf Nexus
    file_category: str = ""                # Kategorie der installierten Datei (MAIN, OLD_VERSION ...)
    last_update_check: int = 0             # Letzte Update-Pruefung, Unix-Sekunden
    newest_uploaded: int = 0               # Hochgeladen am (neueste Datei), Unix-Sekunden
    newest_game_versions: str = ""         # Spielversionen, die die neueste Datei nennt
    waits_for_game: str = ""               # Lief nicht mit dieser Spielversion
    waits_reason: str = ""                 # "dll" oder "script"
    waits_since: int = 0                   # Datum dieses Patches, Unix-Sekunden
    waits_file: int = 0                    # Datei-Nummer, die nicht lief

    # Special types
    is_separator: bool = False             # True for _separator dirs
    is_subseparator: bool = False          # Unter-Trenner (_subseparator), fuer Block-Regeln eine Mod
    is_direct_install: bool = False        # True for framework mods (copy, not symlink)
    is_data_override: bool = False         # True for BG3 data-override mods (loose files in Data/)

    # Von Hand in den Spielordner kopiert, nicht von Anvil verwaltet.
    # Solche Eintraege gehoeren NICHT in modlist.txt oder active_mods.json --
    # sie liegen ausserhalb und werden ueber ihren Dateinamen geschaltet.
    is_foreign: bool = False
    foreign_path: Path | None = None       # Die Datei im Spielordner

    # Enthaelt eine Preset-Datei an einer Stelle, an der das Spiel nicht
    # danach sucht. Wird beim Aufbau der Liste gesetzt, nicht beim Scan.
    has_stray_preset: bool = False

    # Separator color (from meta.ini, compatible with common meta.ini format)
    color: str = ""                        # Hex color e.g. "#FF0000", empty = no custom color

    # Custom deploy path (from meta.ini, only for separators)
    deploy_path: str = ""                  # Absolute path or empty = use global game path

    # Von der Durchnummerierung der Archive ausgenommen (aus meta.ini).
    # Fuer Mods, deren Loader ihre Dateien am exakten Namen sucht.
    keep_file_names: bool = False

    # Eigene Markierung (Symbol in der Spalte „Markierungen“, aus meta.ini)
    marker: str = ""

    # Übersetzung einer anderen Mod (aus meta.ini, ``mod_translations``)
    translation_of: str = ""
    translation_lang: str = ""
    translation_seen: str = ""
    translation_auto: str = ""             # "off": nie automatisch verknüpfen
    # Am Original berechnet (nicht aus meta.ini): „DE“, „DE FR ⚠“, Tooltip
    lang_badge: str = ""
    lang_tip: str = ""
    # Kleiderschrank-Profil: Körper der Kleidung, Erklärung, passt nicht zum Körper
    wr_badge: str = ""
    wr_tip: str = ""
    wr_misfit: bool = False
    wr_fit: bool = False
    wr_other: bool = False

    # Group membership (set by GroupManager, NOT from meta.ini)
    group: str = ""                        # Group name this mod belongs to

    # Nexus metadata
    nexus_category: int = 0                # Nexus category ID from meta.ini

    # Computed from filesystem
    file_count: int = 0
    total_size: int = 0                    # Bytes


def _count_files(path: Path) -> tuple[int, int]:
    """Count files and total size under *path* (recursive).

    Returns:
        ``(file_count, total_bytes)``
    """
    count = 0
    total = 0
    try:
        for entry in path.rglob("*"):
            if entry.is_file():
                count += 1
                try:
                    total += entry.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return count, total


def _build_entry(
    name: str,
    enabled: bool,
    priority: int,
    mods_dir: Path,
    mod_index: ModIndex | None = None,
) -> ModEntry:
    """Build a ModEntry from filesystem + meta.ini.

    When *mod_index* is provided, file_count and total_size are read
    from the cache instead of scanning the filesystem.
    """
    mod_path = mods_dir / name
    meta = read_meta_ini(mod_path)

    if mod_index is not None:
        file_count, total_size = mod_index.get_stats(name)
    else:
        file_count, total_size = _count_files(mod_path)

    nexus_id = 0
    raw_id = meta.get("modid", "0")
    try:
        nexus_id = int(raw_id)
    except (ValueError, TypeError):
        pass

    is_sep = name.endswith("_separator")
    is_sub = name.endswith("_subseparator")
    display = meta.get("name", "")
    if (is_sep or is_sub) and not display:
        from anvil.core.mod_list_io import separator_label
        display = separator_label(name)

    # Parse comma-separated category IDs (primary first)
    raw_cat = meta.get("category", "")
    cat_ids: list[int] = []
    if raw_cat:
        for part in raw_cat.split(","):
            part = part.strip()
            if part:
                try:
                    cid = int(part)
                    if cid > 0:
                        cat_ids.append(cid)
                except ValueError:
                    pass
    primary_cat = cat_ids[0] if cat_ids else 0

    # Benutzerdefinierte Eigenschaften (Komma-Liste wie category)
    prop_ids: list[int] = []
    raw_props = meta.get("properties", "")
    if raw_props:
        for part in raw_props.split(","):
            part = part.strip()
            if part:
                try:
                    pid = int(part)
                    if pid > 0:
                        prop_ids.append(pid)
                except ValueError:
                    pass

    # Read separator color from meta.ini (compatible with common meta.ini format)
    sep_color = ""
    sep_deploy_path = ""
    if is_sep or is_sub:
        raw_color = meta.get("color", "")
        if raw_color:
            sep_color = raw_color
        raw_deploy = meta.get("deploy_path", "") if is_sep else ""
        if raw_deploy:
            sep_deploy_path = raw_deploy

    # Umgekehrt zur Trennerfarbe: der Merker gilt nur fuer echte Mods.
    keep_names = False
    if not is_sep and not is_sub:
        keep_names = str(
            meta.get("keep_file_names", "")
        ).strip().lower() in ("1", "true", "yes")

    marker = "" if is_sep or is_sub else parse_marker(meta.get(META_KEY, ""))

    # Parse Nexus category ID
    nexus_cat = 0
    raw_ncat = meta.get("nexuscategory", meta.get("nexusCategory", "0"))
    try:
        nexus_cat = int(raw_ncat)
    except (ValueError, TypeError):
        pass

    return ModEntry(
        name=name,
        enabled=enabled,
        priority=priority,
        install_path=mod_path,
        display_name=display,
        version=meta.get("version", ""),
        category=raw_cat,
        primary_category=primary_cat,
        category_ids=cat_ids,
        property_ids=prop_ids,
        nexus_id=nexus_id,
        author=meta.get("author", ""),
        nexus_author=meta.get("nexusAuthor", ""),
        description=meta.get("description", ""),
        url=meta.get("url", ""),
        install_date=meta.get("installDate", ""),
        newest_version=meta.get("newestVersion", ""),
        ignored_version=meta.get("ignoredVersion", ""),
        nexus_updated=_als_int(meta.get("nexusUpdated", "")),
        installation_file=meta.get("installationFile", ""),
        file_id=_als_int(meta.get("fileid", "")),
        newest_file_id=_als_int(meta.get("newestFileId", "")),
        newest_file_name=meta.get("newestFileName", ""),
        file_category=meta.get("fileCategory", ""),
        last_update_check=_als_int(meta.get("lastUpdateCheck", "")),
        newest_uploaded=_als_int(meta.get("newestUploaded", "")),
        newest_game_versions=meta.get("newestGameVersions", "").strip(),
        waits_for_game="" if is_sep or is_sub else meta.get("waitsForGame", "").strip(),
        waits_reason=meta.get("waitsReason", "").strip(),
        waits_since=_als_int(meta.get("waitsSince", "")),
        waits_file=_als_int(meta.get("waitsFile", "")),
        is_separator=is_sep,
        is_subseparator=is_sub,
        color=sep_color,
        deploy_path=sep_deploy_path,
        keep_file_names=keep_names,
        marker=marker,
        translation_of="" if is_sep or is_sub else meta.get("translationOf", "").strip(),
        translation_lang=meta.get("translationLang", "").strip().lower(),
        translation_seen=meta.get("translationSeen", ""),
        translation_auto=meta.get("translationAuto", "").strip().lower(),
        nexus_category=nexus_cat,
        file_count=file_count,
        total_size=total_size,
    )


def _als_int(wert) -> int:
    try:
        return int(str(wert).strip() or 0)
    except ValueError:
        return 0


def scan_mods_directory(
    instance_path: Path,
    profile_path: Path,
    include_external: bool = True,
    mod_index: ModIndex | None = None,
    *,
    mods_path: Path | None = None,
    profiles_path: Path | None = None,
    catch_all: str = "",
    hidden: set[str] | frozenset[str] = frozenset(),
) -> list[ModEntry]:
    """Scan an instance's mods and return a sorted list of ModEntry.

    *hidden*: Ordner, die keine Zugänge sind (gehören einer anderen Profil-Gruppe).

    Merge logic:

    1. Read the profile's ``modlist.txt`` for load order.
    2. Read ``active_mods.json`` from *profile_path* for enabled state.
    3. Scan ``.mods/`` under *instance_path* for actual mod folders.
    4. For each mod in ``modlist.txt`` that exists on disk: build entry.
    5. For each mod on disk **not** in ``modlist.txt``: insert behind the
       catch-all separator, or append at end when there is none
       (newly installed, enabled by default).  Skipped when
       *include_external* is ``False``.
    6. Mods in ``modlist.txt`` but **not** on disk are skipped (deleted).

    Args:
        instance_path: Root of the instance
                       (e.g. ``~/.anvil-organizer/instances/Cyberpunk 2077/``).
        profile_path: Profile folder
                      (e.g. ``instance_path/.profiles/Default/``).
        include_external: When ``False``, mods on disk but not in
                          ``modlist.txt`` are excluded from the result.
        mod_index: Optional :class:`ModIndex` instance for cached
                   file counts and sizes.
        catch_all: Folder name of the catch-all separator. Mods on disk
                   without a modlist entry land behind it instead of at
                   the very end. Empty = old behaviour.

    Returns:
        List of :class:`ModEntry`, ordered by priority
        (index 0 = lowest priority).
    """
    mods_dir = mods_path if mods_path is not None else instance_path / ".mods"
    profiles_dir = profiles_path if profiles_path is not None else instance_path / ".profiles"

    # 1. Reihenfolge + aktive Mods des Profils
    mod_order = read_profile_modlist(profile_path, profiles_dir)
    active_mods = read_active_mods(profile_path)

    # 2. Discover actual mod folders on disk
    on_disk: set[str] = set()
    if mods_dir.is_dir():
        try:
            for child in mods_dir.iterdir():
                if child.is_dir():
                    on_disk.add(child.name)
        except OSError as exc:
            print(
                f"mod_entry: failed to scan {mods_dir}: {exc}",
                file=sys.stderr,
            )

    # 3. Reihenfolge aus der Liste, alles Geloeschte faellt raus
    order: list[str] = []
    seen: set[str] = set()
    for name in mod_order:
        if name not in on_disk or name in seen:
            continue  # von der Platte weg oder Doppeleintrag
        seen.add(name)
        order.append(name)

    # 4. Zugaenge einsortieren (auf der Platte, aber nicht in der Liste).
    # Ohne Auffang-Trenner ans Ende -- wie bisher.
    # Mit include_external=False bleiben sie ganz aussen vor.
    new_mods: set[str] = set()
    if include_external:
        zugaenge = sorted(on_disk - seen - set(hidden))
        if zugaenge:
            new_mods = set(zugaenge)
            pos = catch_all_position(order, catch_all)
            order[pos:pos] = zugaenge

    # 5. Eintraege bauen -- Zugaenge sind standardmaessig aktiv
    result: list[ModEntry] = []
    for priority, name in enumerate(order):
        enabled = True if name in new_mods else name in active_mods
        result.append(
            _build_entry(name, enabled, priority, mods_dir, mod_index),
        )

    return result
