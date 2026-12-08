"""Mod-Detail-Dialog: gemeinsame Helfer der Reiter."""

from PySide6.QtGui import QFont, QFontDatabase


def _path_edit_style(state: str = "dim") -> str:
    """Pfadzeilen-Style (dim/ok/error) aus der Palette."""
    from anvil.styles.dark_theme import theme_color
    colors = {"dim": theme_color("txt3"), "ok": theme_color("ok"),
              "error": "#F44336"}
    return f"color: {colors[state]}; background: transparent; border: none;"


def _dim_info_style() -> str:
    """Kleiner grauer Hinweistext."""
    from anvil.styles.dark_theme import theme_color
    return f"color: {theme_color('txt3')}; font-size: 13px;"


def _icon_path(name):
    """Pfad zu Icon in anvil/styles/icons/files/."""
    from anvil.core.resource_path import get_anvil_base
    return str(get_anvil_base() / "styles" / "icons" / "files" / name)


def _code_font():
    """Fira Code oder Source Code Pro mit Fallback auf System-Monospace."""
    for name in ("Fira Code", "Source Code Pro"):
        if QFontDatabase.hasFamily(name):
            return QFont(name, 12)
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    if f.pointSize() <= 0:
        f.setPointSize(12)
    return f
