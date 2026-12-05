"""Konstanten und kleine Hilfen des Game-Panels."""

from __future__ import annotations

import configparser
from pathlib import Path
from typing import Any, Protocol

from PySide6.QtCore import QSize

from anvil.core.mod_installer import detect_archive_extension
from anvil.core.plugins_txt_writer import PluginsTxtWriter
from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color, theme_corners


GAME_RUNNING = "running"
GAME_STOPPED = "stopped"
GAME_UNKNOWN = "unknown"

# Schmaler geht die Seitenleiste nicht (deutsche Knopftexte)
PANEL_MIN_WIDTH = 340

# Reiter-Reihenfolge im Kasten oben links (Aufbau mit Kästen); die
# Seitenleiste des gewohnten Aufbaus hat Plugins zuerst (GamePanel.tab_*)
TAB_DOWNLOADS, TAB_SAVES, TAB_DATA, TAB_PLUGINS = range(4)

# Wie lange die letzte Messung des Watchers als aktuell gilt.
_GAME_STATE_TTL = 15

# Wie lange ein bestaetigtes "trotzdem starten" gilt. Grosszuegig, weil
# ein REDmod-Deploy dazwischenliegen kann (Zeitlimit dort: 300 s).
_FORCED_LAUNCH_TTL = 900

# Eigene Messungen halten kuerzer — ohne Watcher merkt sonst niemand,
# dass das Spiel inzwischen beendet wurde.
_QUERY_STATE_TTL = 3


def _state_of(pid: int | None, reliable: bool) -> str:
    if pid is not None:
        return GAME_RUNNING
    return GAME_STOPPED if reliable else GAME_UNKNOWN


def _dlog(msg: str) -> None:
    """Deploy-Ablauf ins normale Log (logs/debug.log)."""
    print(msg, flush=True)


class _Deployer(Protocol):
    _separator_deploy_paths: dict[str, str]

    def set_separator_deploy_paths(self, paths: dict[str, str]) -> None: ...
    def deploy(self) -> Any: ...
    def purge(self) -> Any: ...
    def is_deployed(self) -> bool: ...


def _overlay_stage_root(panel) -> Path | None:
    """Die Mod-Schicht, wenn diese Instanz per Overlay ausgerollt wird."""
    if not getattr(panel, "_use_overlay", False):
        return None
    stage = getattr(getattr(panel, "_deployer", None), "stage_dir", None)
    return stage if isinstance(stage, Path) else None


def _tune_for_overlay(panel, component) -> None:
    """Zeigt Archiv-Packer und Plugin-Leser auf die Mod-Schicht.

    Ohne das wuerden sie am Spielordner arbeiten, und der soll beim
    Overlay-Deploy unberuehrt bleiben. Tut nichts, solange Symlinks laufen.

    Der ReShade-Assistent laeuft bewusst nicht hierueber -- er schreibt auf
    Wunsch des Nutzers einmalig neben das Spielbinary, unabhaengig vom
    Deploy-Weg.
    """
    if not getattr(panel, "_use_overlay", False):
        return
    stage = _overlay_stage_root(panel)
    if stage is None:
        return
    for name, argument in (
        ("set_output_root", stage),
        ("set_extra_scan_roots", [stage]),
    ):
        hook = getattr(component, name, None)
        if callable(hook):
            hook(argument)


def _download_archive_record(
    entry: Path,
) -> tuple[str, int, float, Path, bool, bool, str] | None:
    """Return one Downloads-table record, accepting extensionless archives."""
    if not entry.is_file() or not detect_archive_extension(entry):
        return None
    try:
        metadata = entry.stat()
    except OSError:
        return None

    display_name = entry.name
    is_hidden = False
    meta_installed = False
    meta_install_file = ""
    meta = Path(str(entry) + ".meta")
    if meta.is_file():
        cp = configparser.ConfigParser(interpolation=None)
        try:
            cp.read(str(meta), encoding="utf-8")
            display_name = cp.get("General", "name", fallback="").strip() or entry.name
            is_hidden = cp.getboolean("General", "removed", fallback=False)
            meta_installed = cp.getboolean("General", "installed", fallback=False)
            meta_install_file = cp.get("General", "installationFile", fallback="")
        except (configparser.Error, OSError, ValueError):
            pass
    return (
        display_name,
        metadata.st_size,
        metadata.st_mtime,
        entry,
        is_hidden,
        meta_installed,
        meta_install_file,
    )


def _game_btn_style() -> str:
    """Cover-Button aus der Palette."""
    # Das Cover ist reines Bild (kein Menü) — daher auch kein Hover
    return theme_corners(
        f"QToolButton {{ background: {theme_color('panel2', '#242424')};"
        f" border: 1px solid {theme_color('line', '#3D3D3D')};"
        f" border-radius: 9px; padding: 0; margin: 0; }}"
        " QToolButton::menu-indicator { image: none; width: 0; height: 0; }"
    )


def _cover_size() -> QSize:
    """Cover-Maße 140×186 hochkant (Handoff-Maß 120×160 fürs 296er-Panel,
    proportional aufs 340er-Panel skaliert)."""
    return QSize(140, 186)


def localized_write_error(text: str, key: str) -> str:
    """Resolve a plugins.txt failure into a user-facing message.

    The core reports failures as internal English strings such as
    "plugins.txt path is unavailable".  Where it also supplies a
    translation key, resolve that instead so the user gets a localized
    message.  A missing Proton prefix additionally gets the "run the
    game once" hint, which is the fix in nearly every case.
    """
    if not key:
        return text
    resolved = tr(key)
    if key == "game_panel.plugins_no_prefix":
        resolved = f"{resolved}\n\n{tr('game_panel.proton_not_found')}"
    return resolved


def _plugin_write_error_text(writer: PluginsTxtWriter) -> str:
    """Return a user-facing message for a failed write via the writer."""
    return localized_write_error(
        writer.last_error, getattr(writer, "last_error_key", "")
    )
