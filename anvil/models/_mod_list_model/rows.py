"""Zeilen der Mod-Liste und ihre Formatierung."""

import os
import re
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtGui import QColor, QBrush, QIcon

from anvil.core.mod_entry import ModEntry
from anvil.core.nexus_updates import ALTE_KATEGORIEN, DATUMS_VERSION, version_key as _update_key
from anvil.core.resource_path import get_anvil_base


def _tinted(hex_color: str, alpha: int) -> QBrush:
    c = QColor(hex_color)
    c.setAlpha(alpha)
    return QBrush(c)

# Conflict icon paths (resolved once)
_ICON_DIR = str(get_anvil_base() / "styles" / "icons" / "conflicts")
_CONFLICT_ICONS: dict[str, QIcon] = {}


_MARKER_ICONS: dict[str, QIcon] = {}


def _get_marker_icon(marker: str) -> QIcon | None:
    """Symbol einer eigenen Markierung (zwischengespeichert)."""
    if not marker:
        return None
    if marker not in _MARKER_ICONS:
        path = os.path.join(os.path.dirname(_ICON_DIR), "markers", f"{marker}.svg")
        if not os.path.isfile(path):
            return None
        _MARKER_ICONS[marker] = QIcon(path)
    return _MARKER_ICONS[marker]


def _get_conflict_icon(conflict_type: str) -> QIcon | None:
    """Return cached QIcon for conflict type ('win', 'lose', 'both')."""
    if conflict_type not in ("win", "lose", "both"):
        return None
    if conflict_type not in _CONFLICT_ICONS:
        path = os.path.join(_ICON_DIR, f"conflict_{conflict_type}.svg")
        if os.path.isfile(path):
            _CONFLICT_ICONS[conflict_type] = QIcon(path)
        else:
            return None
    return _CONFLICT_ICONS.get(conflict_type)


def _format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.2f} KB"
    if size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.2f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


def _format_timestamp(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
    except (OverflowError, OSError, ValueError):
        return ""


def _version_key(version: str) -> tuple:
    """Natuerliche Reihenfolge: 1.9 vor 1.10, "v1.6" wie "1.6"."""
    teile = re.split(r"(\d+)", re.sub(r"^v(?=\d)", "", version.strip().casefold()))
    return tuple(
        (0, int(teil)) if i % 2 else (1, teil)
        for i, teil in enumerate(teile) if teil
    )


_DATUMS_VERSION = DATUMS_VERSION


def _version_newer(neu: str, eigen: str) -> bool:
    return _update_key(neu) > _update_key(eigen)


class ModRow:
    __slots__ = ("enabled", "name", "conflicts", "markers", "category", "version", "priority", "is_framework", "is_error", "is_separator", "is_subseparator", "sub_parent", "is_data_override", "folder_name", "color", "file_count", "child_count", "group_name", "is_group_head", "deploy_path", "is_foreign", "has_stray_preset", "keep_file_names", "install_ts", "total_size", "archive_key", "is_shared", "update_info", "also_in", "marker", "lang_badge", "lang_tip", "game_wait", "game_wait_reason", "game_wait_ready", "wr_badge", "wr_tip", "wr_misfit", "wr_fit", "wr_other")

    def __init__(self, enabled, name, conflicts="", markers="", category="", version="", priority=0, is_framework=False, is_error=False, is_separator=False, is_subseparator=False, sub_parent="", is_data_override=False, folder_name="", color="", file_count=0, child_count=0, group_name="", is_group_head=False, deploy_path="", is_foreign=False, has_stray_preset=False, keep_file_names=False, install_ts=0.0, total_size=0, archive_key="", is_shared=False, update_info=(), also_in=(), marker="", lang_badge="", lang_tip="", game_wait="", game_wait_reason="", game_wait_ready="", wr_badge="", wr_tip="", wr_misfit=False, wr_fit=False, wr_other=False):
        self.enabled = enabled
        self.name = name
        self.conflicts = conflicts
        self.markers = markers
        self.category = category
        self.version = version
        self.priority = priority
        self.is_framework = is_framework
        self.is_error = is_error
        self.is_separator = is_separator
        # Unter-Trenner; *sub_parent*: Ordnername des Unter-Trenners, unter dem die Zeile steht
        self.is_subseparator = is_subseparator
        self.sub_parent = sub_parent
        self.is_data_override = is_data_override
        self.folder_name = folder_name
        self.color = color
        self.file_count = file_count
        self.child_count = child_count
        self.group_name = group_name
        self.is_group_head = is_group_head
        self.deploy_path = deploy_path
        self.is_foreign = is_foreign
        self.has_stray_preset = has_stray_preset
        self.marker = marker
        self.lang_badge = lang_badge
        self.lang_tip = lang_tip
        self.wr_badge = wr_badge
        self.wr_tip = wr_tip
        self.wr_misfit = wr_misfit
        self.wr_fit = wr_fit
        self.wr_other = wr_other
        self.keep_file_names = keep_file_names
        self.install_ts = install_ts
        self.total_size = total_size
        self.archive_key = archive_key
        # Aus Default geteilt: eingefaerbt; aus nimmt es nur hier heraus
        self.is_shared = is_shared
        # ((profil, prioritaet, an), ...) -- andere Profile derselben Mod
        self.also_in = also_in
        # () oder ("version"|"old", eigene, neueste) oder ("date", Unix-Sekunden)
        self.update_info = update_info
        # Spielversion, mit der die Mod beim letzten Start nicht lief ("" = lief)
        self.game_wait = game_wait
        self.game_wait_reason = game_wait_reason
        self.game_wait_ready = game_wait_ready


def install_timestamp(entry: ModEntry) -> float:
    """Installationszeit aus meta.ini als Zahl (0.0 = unbekannt)."""
    if getattr(entry, "install_date", ""):
        try:
            return datetime.fromisoformat(entry.install_date).timestamp()
        except (ValueError, OverflowError, OSError):
            pass
    return 0.0


def update_info(entry: ModEntry, install_ts: float) -> tuple:
    """Hat Nexus etwas Neueres als die installierte Mod?

    Zaehlt nur, was die Update-Pruefung gefunden hat. Ist die installierte
    Datei bekannt, entscheidet ihre Nachfolger-Kette auf Nexus; sonst der
    Versionsvergleich oder, ohne eigene Version, das Aenderungsdatum.
    """
    if (entry.is_separator or getattr(entry, "is_foreign", False)
            or entry.nexus_id <= 0 or not getattr(entry, "last_update_check", 0)):
        return ()
    neu = (getattr(entry, "newest_version", "") or "").strip()
    eigen = (entry.version or "").strip()
    if neu and neu == (getattr(entry, "ignored_version", "") or "").strip():
        return ()
    datei = getattr(entry, "file_id", 0) or 0
    neueste = getattr(entry, "newest_file_id", 0) or 0
    if datei and neueste:
        # Eine eingetragene Version gewinnt: der Archivname kann von einer
        # aelteren Installation stammen
        echt = "" if _DATUMS_VERSION.match(eigen) else eigen
        schon_aktuell = bool(echt and neu and not _version_newer(neu, echt))
        if neueste == datei:
            if (getattr(entry, "file_category", "") in ALTE_KATEGORIEN and neu
                    and not schon_aktuell):
                return ("old", eigen or "?", neu)
            return ()
        if schon_aktuell:
            return ()
        return ("version", eigen or "?", neu or "?")
    luft = 60  # Installation und Nexus-Zeit kommen von zwei Uhren
    datum = _DATUMS_VERSION.match(eigen)
    if datum:
        # Platzhalter "d2025.11.12.0" ist keine Version, sondern ungefaehr
        # der Tag, an dem die Mod dazukam -- dann zaehlt das Nexus-Datum
        eigen = ""
        if not install_ts:
            try:
                tag = datetime(*map(int, datum.groups()), tzinfo=timezone.utc)
                install_ts = tag.timestamp() + 86399
            except ValueError:
                install_ts = 0.0
            # Installiert kann nur sein, was schon hochgeladen war
            from anvil.core.nexus_filename_parser import extract_upload_time
            hochgeladen = extract_upload_time(
                getattr(entry, "installation_file", "") or "")
            if install_ts or hochgeladen:
                install_ts = max(install_ts, hochgeladen)
                luft = 86400  # nur geschaetzt -- ein Tag Luft
    if eigen:
        if neu and _version_newer(neu, eigen):
            return ("version", eigen, neu)
        return ()
    geaendert = getattr(entry, "nexus_updated", 0) or 0
    if geaendert and install_ts and geaendert > install_ts + luft:
        return ("date", geaendert)
    return ()


def mod_entry_to_row(entry: ModEntry, conflict_data: dict | None = None, group_manager=None) -> ModRow:
    """Convert a ModEntry (data layer) to a ModRow (view layer).

    Args:
        entry: The mod entry from the data layer.
        conflict_data: Optional dict mapping mod folder names to conflict
            info dicts with keys: type, wins, losses, win_mods, lose_mods.
        group_manager: Optional GroupManager for resolving group membership.
    """
    conflicts = ""
    if conflict_data and entry.name in conflict_data:
        conflicts = conflict_data[entry.name]

    group_name = ""
    is_group_head = False
    if group_manager is not None:
        group_name = group_manager.get_group_for_mod(entry.name)
        if group_name:
            is_group_head = group_manager.is_group_head(entry.name)

    keep_names = getattr(entry, "keep_file_names", False)
    # Einmal beim Zeilenbau umrechnen -- data() und das Sortieren sollen
    # keinen Text parsen.
    install_ts = install_timestamp(entry)
    archive_file = getattr(entry, "installation_file", "") or ""
    archive_key = Path(archive_file.replace("\\", "/")).name.casefold() if archive_file else ""
    info = update_info(entry, install_ts)
    return ModRow(
        enabled=entry.enabled,
        name=entry.display_name or entry.name,
        conflicts=conflicts,
        # Kein uebersetzter Text -- ein Zeichen, das in jeder Sprache
        # gleich aussieht.
        markers="≡" if keep_names else "",
        marker="" if entry.is_separator or getattr(entry, "is_subseparator", False) else getattr(entry, "marker", ""),
        category=entry.category,
        version=entry.version,
        priority=entry.priority,
        is_framework=entry.is_direct_install,
        is_error=False,
        is_separator=entry.is_separator,
        is_subseparator=getattr(entry, "is_subseparator", False),
        is_data_override=getattr(entry, "is_data_override", False),
        folder_name=entry.name,
        color=entry.color,
        file_count=getattr(entry, "file_count", 0),
        group_name=group_name,
        is_group_head=is_group_head,
        deploy_path=getattr(entry, "deploy_path", ""),
        is_foreign=getattr(entry, "is_foreign", False),
        has_stray_preset=getattr(entry, "has_stray_preset", False),
        keep_file_names=keep_names,
        install_ts=install_ts,
        total_size=getattr(entry, "total_size", 0) or 0,
        archive_key=archive_key,
        update_info=info,
        lang_badge=getattr(entry, "lang_badge", ""),
        lang_tip=getattr(entry, "lang_tip", ""),
        wr_badge=getattr(entry, "wr_badge", ""),
        wr_tip=getattr(entry, "wr_tip", ""),
        wr_misfit=getattr(entry, "wr_misfit", False),
        wr_fit=getattr(entry, "wr_fit", False),
        wr_other=getattr(entry, "wr_other", False),
        game_wait=getattr(entry, "waits_for_game", ""),
        game_wait_reason=getattr(entry, "waits_reason", ""),
        game_wait_ready=game_wait_ready(entry, info),
    )


def game_wait_ready(entry, info: tuple) -> str:
    """Wartet die Mod auf einen Patch und gibt es schon die passende Datei?

    "update": ein Update kam nach dem Patch. "installed": die installierte
    Datei ist eine andere als die, die nicht lief, und kam nach dem Patch.
    """
    seit = getattr(entry, "waits_since", 0) or 0
    if not getattr(entry, "waits_for_game", "") or not seit:
        return ""
    hoch = getattr(entry, "newest_uploaded", 0) or 0
    if info:
        return "update" if hoch >= seit else ""
    datei = getattr(entry, "file_id", 0) or 0
    kaputt = getattr(entry, "waits_file", 0) or 0
    if (datei and kaputt and datei != kaputt and hoch >= seit
            and (getattr(entry, "newest_file_id", 0) or 0) == datei):
        return "installed"
    return ""
