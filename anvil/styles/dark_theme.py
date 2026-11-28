"""Theme-System — Anvil Dunkel/Hell aus dem Token-Template laden."""

from __future__ import annotations

from pathlib import Path


from anvil.core.resource_path import get_anvil_base


def themed_icon(path):
    """QIcon von Platte; monochrome SVGs/PNGs werden auf txt2 gefärbt.

    Ohne geladene Palette bleibt das Original.
    """
    from PySide6.QtGui import QIcon
    path = Path(path)
    if not path.exists():
        return QIcon()
    tint = theme_color("txt2", "")
    if not tint:
        return QIcon(str(path))
    try:
        from PySide6.QtCore import QByteArray, Qt
        from PySide6.QtGui import QPainter, QPixmap
        if path.suffix.lower() == ".svg":
            from PySide6.QtSvg import QSvgRenderer
            data = (path.read_text(encoding="utf-8")
                    .replace("#d3d3d3", tint)
                    .replace("#FFFFFF", tint)
                    .replace("#ffffff", tint))
            renderer = QSvgRenderer(QByteArray(data.encode()))
            pix = QPixmap(96, 96)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            renderer.render(p)
            p.end()
            return QIcon(pix)
        return QIcon(tinted_pixmap(QPixmap(str(path)), tint))
    except Exception:
        return QIcon(str(path))


def tinted_pixmap(pix, color: str):
    """Pixmap-Silhouette in *color* einfärben (Alpha bleibt erhalten)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPainter, QPixmap
    out = QPixmap(pix.size())
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, pix)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return out

_STYLES_DIR = get_anvil_base() / "styles"
_DEFAULT_THEME = "Anvil Dunkel"

# ── Moderne Themes (GUI v2) ─────────────────────────────────────────────
# Token-basierte Themes nach dem Design-Handoff (_dev/design_handoff/README.md).
# Farbwerte stammen EXAKT aus den Token-Tabellen dort — nie aus Screenshots.
MODERN_THEME_DARK = "Anvil Dunkel"
MODERN_THEME_LIGHT = "Anvil Hell"
MODERN_THEMES = [MODERN_THEME_DARK, MODERN_THEME_LIGHT]
MODERN_DEFAULT_ACCENT = "teal"
MODERN_DEFAULT_DENSITY = "compact"

# Basis-Tokens je Theme (ohne Akzent — der kommt aus MODERN_ACCENTS).
MODERN_BASE: dict[str, dict[str, str]] = {
    MODERN_THEME_DARK: {
        "bg": "#131519", "panel": "#1a1d22", "panel2": "#20242a",
        "line": "#2a2e35", "txt": "#e7e9ed", "txt2": "#9aa1ac",
        "txt3": "#666d78", "hov": "rgba(255,255,255,0.05)",
        "ok": "#4cae7d", "warn": "#b8923f", "accent_text": "#0d1113",
        "chrome": "#1a1d22",
    },
    MODERN_THEME_LIGHT: {
        "bg": "#dcdee3", "panel": "#eceef1", "panel2": "#d3d6dc",
        "line": "#c2c6cd", "txt": "#20242c", "txt2": "#5b6170",
        "txt3": "#9096a1", "hov": "rgba(20,30,50,0.05)",
        "ok": "#2e8757", "warn": "#9a7526", "accent_text": "#0d1113",
        "chrome": "#d3d6dc",
    },
}

# Akzentfarben: {accent_key: {theme: (accent, accent_soft)}}
MODERN_ACCENTS: dict[str, dict[str, tuple[str, str]]] = {
    "teal": {
        MODERN_THEME_DARK: ("#33b3a8", "rgba(51,179,168,0.16)"),
        MODERN_THEME_LIGHT: ("#0e8a80", "rgba(14,138,128,0.13)"),
    },
    "violet": {
        MODERN_THEME_DARK: ("#8b7cf6", "rgba(139,124,246,0.16)"),
        MODERN_THEME_LIGHT: ("#6a58e6", "rgba(106,88,230,0.12)"),
    },
    "blue": {
        MODERN_THEME_DARK: ("#6f92e8", "rgba(111,146,232,0.16)"),
        MODERN_THEME_LIGHT: ("#3f63c7", "rgba(63,99,199,0.12)"),
    },
}

# Zeilendichte der Mod-Liste (Handoff: Kompakt 26 px, Komfortabel 32 px).
MODERN_ROW_HEIGHTS: dict[str, str] = {"compact": "26", "comfy": "32"}

# Zur Laufzeit aktive Palette — für Delegates/Paint-Code, der nicht über QSS
# gestylt werden kann. Wird bei jedem load_theme() aktualisiert.
_current_palette: dict[str, str] = {}


def is_modern_theme(name: str) -> bool:
    return name in MODERN_THEMES


def current_palette() -> dict[str, str]:
    """Aktive Farb-Tokens des zuletzt geladenen Themes (Kopie)."""
    return dict(_current_palette)


def theme_color(role: str, fallback: str = "#000000") -> str:
    """Einzelnen Farb-Token der aktiven Palette abfragen."""
    return _current_palette.get(role, fallback)


def _shade(hex_color: str, factor: float) -> str:
    """Hellt (factor>0) bzw. dunkelt (factor<0) eine #RRGGBB-Farbe ab."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    if factor >= 0:
        r, g, b = (round(c + (255 - c) * factor) for c in (r, g, b))
    else:
        r, g, b = (round(c * (1 + factor)) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def modern_palette(name: str, accent: str | None = None) -> dict[str, str]:
    """Vollständige Token-Palette eines modernen Themes inkl. Akzent."""
    base = dict(MODERN_BASE[name])
    acc_map = MODERN_ACCENTS.get(accent or "", MODERN_ACCENTS[MODERN_DEFAULT_ACCENT])
    accent_hex, accent_soft = acc_map[name]
    base["accent"] = accent_hex
    base["accent_soft"] = accent_soft
    # Hover-/Pressed-Varianten des Akzents (im Handoff nicht definiert — abgeleitet)
    lighten = name == MODERN_THEME_DARK
    base["accent_hover"] = _shade(accent_hex, 0.12 if lighten else -0.12)
    base["accent_pressed"] = _shade(accent_hex, -0.15 if lighten else -0.25)
    return base


def style_prefs(settings) -> tuple[str, str]:
    """Liest (accent, density) aus QSettings — mit Defaults."""
    accent = settings.value("style/accent", MODERN_DEFAULT_ACCENT, type=str)
    if accent not in MODERN_ACCENTS:
        accent = MODERN_DEFAULT_ACCENT
    density = settings.value("style/density", MODERN_DEFAULT_DENSITY, type=str)
    if density not in MODERN_ROW_HEIGHTS:
        density = MODERN_DEFAULT_DENSITY
    return accent, density


def _load_modern_theme(name: str, accent: str | None, density: str | None) -> str:
    """Lädt das Modern-Template und ersetzt alle {{token}}-Platzhalter."""
    global _current_palette
    template = _STYLES_DIR / "modern" / "anvil-modern.qss"
    palette = modern_palette(name, accent)
    icons_dir = _STYLES_DIR / "modern" / (
        "dark" if name == MODERN_THEME_DARK else "light")
    tokens = dict(palette)
    tokens["row_height"] = MODERN_ROW_HEIGHTS.get(
        density or "", MODERN_ROW_HEIGHTS[MODERN_DEFAULT_DENSITY])
    tokens["icons"] = icons_dir.as_posix()
    # row_height mit in die Laufzeit-Palette — Delegates brauchen die Dichte.
    # Auch ohne Vorlage setzen, sonst malen die Delegates mit #000000.
    _current_palette = dict(palette)
    _current_palette["row_height"] = tokens["row_height"]
    if not template.is_file():
        return ""
    content = template.read_text(encoding="utf-8")
    for key, value in tokens.items():
        content = content.replace("{{" + key + "}}", value)
    return content


def get_styles_dir() -> Path:
    """Ordner der Styles (enthält modern/anvil-modern.qss)."""
    return _STYLES_DIR


def load_theme(name: str, accent: str | None = None,
               density: str | None = None) -> str:
    """Lädt ein Design und gibt das QSS zurück.

    Unbekannte Namen werden zu „Anvil Dunkel“.
    """
    if not is_modern_theme(name):
        name = _DEFAULT_THEME
    return _load_modern_theme(name, accent, density)


def apply_theme(target, theme_name: str,
                accent: str | None = None, density: str | None = None) -> str:
    """Lädt das Theme und setzt es zentral auf ``target``.

    ``target`` ist die QApplication ODER das MainWindow — beide haben setStyleSheet.
    Gibt das gesetzte QSS zurück.
    """
    qss = load_theme(theme_name, accent=accent, density=density)
    target.setStyleSheet(qss)
    return qss


def default_theme() -> str:
    """Return the default theme name."""
    return _DEFAULT_THEME


def migrate_theme_settings(settings) -> None:
    """Alte Theme-Namen auf „Anvil Dunkel“ umstellen, Altlasten löschen."""
    name = settings.value("style/theme", "", type=str)
    if name and not is_modern_theme(name):
        settings.setValue("style/theme", _DEFAULT_THEME)
    settings.remove("style/overrides")
    settings.remove("view/toolbar_button_style")
