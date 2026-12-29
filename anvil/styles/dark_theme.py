"""Theme-System — Anvil Dunkel/Hell/Cyberpunk/Cyber-Red aus dem Token-Template laden."""

from __future__ import annotations

import colorsys
import re
from pathlib import Path


from anvil.core.resource_path import get_anvil_base
from anvil.styles.layout_mode import boxes_active


def themed_icon(path, tint: str = ""):
    """QIcon von Platte; monochrome SVGs/PNGs werden auf *tint* (sonst txt2) gefärbt.

    Ohne geladene Palette bleibt das Original.
    """
    from PySide6.QtGui import QIcon
    path = Path(path)
    if not path.exists():
        return QIcon()
    tint = tint or theme_color("txt2", "")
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

# ── Anvil Dunkel / Anvil Hell (GUI v2) ──────────────────────────────────
# Token-basierte Themes nach dem Design-Handoff (_dev/design_handoff/README.md).
# Farbwerte stammen EXAKT aus den Token-Tabellen dort — nie aus Screenshots.
MODERN_THEME_DARK = "Anvil Dunkel"
MODERN_THEME_LIGHT = "Anvil Hell"
# Gespeichert als „Anvil Cyberpunk“: „Cyberpunk“ hieß ein altes klassisches
# Theme, das migrate_theme_settings() weiter auf Anvil Dunkel umstellt.
MODERN_THEME_CYBER = "Anvil Cyberpunk"
# Aufbau und Ecken wie Cyberpunk, Farben aus cyber_red.py
MODERN_THEME_RED = "Anvil Cyber-Red"
MODERN_THEMES = [MODERN_THEME_DARK, MODERN_THEME_LIGHT, MODERN_THEME_CYBER,
                 MODERN_THEME_RED]
# Designs mit dem Aufbau aus Kästen und eckigen Ecken
BOX_THEMES = (MODERN_THEME_CYBER, MODERN_THEME_RED)
MODERN_DEFAULT_ACCENT = "teal"
MODERN_DEFAULT_DENSITY = "compact"

# Basis-Tokens je Theme (ohne Akzent — der kommt aus MODERN_ACCENTS).
MODERN_BASE: dict[str, dict[str, str]] = {
    MODERN_THEME_DARK: {
        "bg": "#131519", "panel": "#1a1d22", "panel2": "#20242a",
        "line": "#2a2e35", "txt": "#e7e9ed", "txt2": "#9aa1ac",
        "txt3": "#666d78", "hov": "rgba(255,255,255,0.05)",
        "ok": "#4cae7d", "warn": "#b8923f", "accent_text": "#0d1113",
        "chrome": "#1a1d22", "bad": "#e0605a",
    },
    MODERN_THEME_LIGHT: {
        "bg": "#dcdee3", "panel": "#eceef1", "panel2": "#d3d6dc",
        "line": "#c2c6cd", "txt": "#20242c", "txt2": "#5b6170",
        "txt3": "#9096a1", "hov": "rgba(20,30,50,0.05)",
        "ok": "#2e8757", "warn": "#9a7526", "accent_text": "#0d1113",
        "chrome": "#d3d6dc", "bad": "#c0392b",
    },
    # line und hov hängen am Farbpaar und kommen aus modern_palette()
    MODERN_THEME_CYBER: {
        "bg": "#07090e", "panel": "#0b0f16", "panel2": "#111723",
        "txt": "#dbe6f2", "txt2": "#8fa3b8",
        "txt3": "#5b6e84",
        "ok": "#3ddc84", "warn": "#ff7847", "accent_text": "#05070b",
        "chrome": "#0b0f16", "bad": "#ff3b5c",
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
    "magenta": {
        MODERN_THEME_DARK: ("#e0559f", "rgba(224,85,159,0.16)"),
        MODERN_THEME_LIGHT: ("#b8327f", "rgba(184,50,127,0.12)"),
    },
}

# Cyberpunk: Farbpaar (Hauptfarbe, Zweitfarbe) statt einzelner Akzentfarbe.
# Jede Farbe gibt es leuchtend und matt; die matte steht in den Einstellungen
# unter ihrer leuchtenden Schwester (Nacht ist das matte Neon).
MODERN_CYBER_PAIRS: dict[str, tuple[str, str]] = {
    "neon": ("#00e5ff", "#ff2bd6"),
    "classic": ("#fcee0a", "#00e5ff"),
    "matrix": ("#39ff6a", "#00e5ff"),
    "blood": ("#ff2a4f", "#00e5ff"),
    "violet": ("#b26bff", "#00e5ff"),
    "ember_bright": ("#ff8a1f", "#00e5ff"),
    "deepsea_bright": ("#4d8dff", "#00e5c8"),
    # matt (gedämpft, lesbar wie Nacht/Glut/Tiefsee)
    "night": ("#1a9aa6", "#d257aa"),
    "classic_m": ("#a38c28", "#1a9aa6"),
    "matrix_m": ("#3ea357", "#1a9aa6"),
    "blood_m": ("#da5c5c", "#1a9aa6"),
    "violet_m": ("#9e78d8", "#1a9aa6"),
    "ember": ("#d9762b", "#1d96a2"),
    "deepsea": ("#5585e8", "#1a9a8a"),
}
MODERN_CYBER_DARK_PAIRS = ("night", "classic_m", "matrix_m", "blood_m", "violet_m",
                           "ember", "deepsea")
MODERN_CYBER_BRIGHT_PAIRS = tuple(k for k in MODERN_CYBER_PAIRS
                                  if k not in MODERN_CYBER_DARK_PAIRS)
MODERN_DEFAULT_PAIR = "neon"


def pair_label_key(pair: str) -> str:
    """Name in den Sprachdateien: die Schwestern heißen gleich (settings.pair_<name>)."""
    return pair.removesuffix("_m").removesuffix("_bright")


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


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def _mix(hex_a: str, hex_b: str, t: float) -> str:
    """Mischung a→b: t=0 ergibt a, t=1 ergibt b."""
    a = [int(hex_a.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(hex_b.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    r, g, bl = (round(x + (y - x) * t) for x, y in zip(a, b))
    return f"#{r:02x}{g:02x}{bl:02x}"


def _contrast(hex_a: str, hex_b: str) -> float:
    """Kontrastverhältnis zweier Farben (WCAG)."""
    def lum(h: str) -> float:
        c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    hi, lo = sorted((lum(hex_a), lum(hex_b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# Rahmen sollen sich vom Hintergrund abheben, auch bei dunklen Hauptfarben
_CYBER_LINE_CONTRAST = 1.8


def _cyber_line(bg: str, main: str) -> str:
    t = 0.26
    line = _mix(bg, main, t)
    while _contrast(line, bg) < _CYBER_LINE_CONTRAST and t < 0.6:
        t += 0.02
        line = _mix(bg, main, t)
    return line


def _is_pink(hex_color: str) -> bool:
    """Pink/Magenta: Farbton zwischen Violett und Rot, kräftig genug."""
    r, g, b = (int(hex_color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, _light, sat = colorsys.rgb_to_hls(r, g, b)
    return 0.80 <= hue <= 0.97 and sat >= 0.35


def _add_soft(base: dict[str, str]) -> None:
    """Blasse Flächen zu den Zustandsfarben (Abzeichen der Absturz-Hilfe)."""
    for key in ("ok", "warn", "bad"):
        base[f"{key}_soft"] = _rgba(base[key], 0.16)


def _cyber_palette(pair: str | None) -> dict[str, str]:
    base = dict(MODERN_BASE[MODERN_THEME_CYBER])
    main, second = MODERN_CYBER_PAIRS.get(
        pair or "", MODERN_CYBER_PAIRS[MODERN_DEFAULT_PAIR])
    # Rahmen leicht in der Hauptfarbe, damit sie leuchten
    base["line"] = _cyber_line(base["bg"], main)
    base["hov"] = _rgba(main, 0.07)
    base["accent"] = main
    base["accent_soft"] = _rgba(main, 0.14)
    base["accent_hover"] = _shade(main, 0.25)
    base["accent_pressed"] = _shade(main, -0.25)
    base["accent2"] = second
    base["accent2_soft"] = _rgba(second, 0.14)
    # Zweitknöpfe nie pink: ist die Zweitfarbe pink, tragen sie
    # die Hauptfarbe
    knopf = main if _is_pink(second) else second
    base["button2"] = knopf
    base["button2_soft"] = _rgba(knopf, 0.14)
    # Flags für Paint-Code: eckig zeichnen (theme_radius/theme_corners),
    # Zahlen in Monospace
    base["square"] = "1"
    base["mono"] = "1"
    _add_soft(base)
    return base


def _red_palette(variant: str | None) -> dict[str, str]:
    """Cyber-Red: Grundfarben plus r_<rolle>-Tokens der Variante."""
    from anvil.styles import cyber_red

    roles = cyber_red.variant_roles(variant)
    farbe = cyber_red.variant_colors(variant)
    base = dict(cyber_red.BASE)
    # accent trägt die Schalter: auch Paint-Code (Mod-Liste, Glas) malt damit
    main = farbe["switch"]
    base["accent"] = main
    base["accent_soft"] = _rgba(main, 0.14)
    base["accent_hover"] = _shade(main, 0.25)
    base["accent_pressed"] = _shade(main, -0.25)
    base["accent_text"] = cyber_red.dark_text(roles["switch"])
    base["accent2"] = farbe["shared"]
    base["accent2_soft"] = _rgba(farbe["shared"], 0.14)
    base["hov"] = _rgba(farbe["select"], 0.07)
    # Ausgewählte Zeilen neutral hell: die Fläche in der Auswahl-Farbe wäre in
    # Klassik und Rot (leuchtend wie matt) kaum von „aus Default geteilt“ (shared) zu unterscheiden
    base["row_select"] = _rgba(cyber_red.COLORS["white"], 0.12)
    base["button2"] = farbe["button2"]
    base["button2_soft"] = _rgba(farbe["button2"], 0.14)
    base["square"] = "1"
    base["mono"] = "1"
    _add_soft(base)
    for role, name in roles.items():
        c = farbe[role]
        base[f"r_{role}"] = c
        base[f"r_{role}_soft"] = _rgba(c, 0.14)
        base[f"r_{role}_hover"] = _shade(c, 0.25)
        base[f"r_{role}_text"] = cyber_red.dark_text(name)
    base["r_divider"] = cyber_red.variant_lines(variant) or base["line"]
    base["r_profile_name"], base["r_profile_name_on"] = cyber_red.profile_name_colors(variant)
    return base


# Titel und Knöpfe der Kleiderschrank-Leiste gut lesbar (WCAG AA)
_WARDROBE_BAR_CONTRAST = 4.5


def _add_wardrobe_bar(name: str, base: dict[str, str]) -> None:
    """Kleiderschrank-Leiste in Knopf-Farbe, deckend gemischt -- sie schwebt
    zugeklappt über der Mod-Liste, durchsichtig schienen die Namen durch.
    Hell: hellere Fläche, dunklerer Akzent als Schrift (sonst kaum lesbar).
    Ausgegraut: auf der Tönung wäre txt3 kaum zu sehen, txt2 sähe aus wie an."""
    hell = name == MODERN_THEME_LIGHT
    grund = base["panel2"] if name == MODERN_THEME_DARK else base["panel"]
    base["wardrobe_bar"] = _mix(grund, base.get("r_button", base["accent"]), 0.12 if hell else 0.16)
    start = base["accent_pressed"] if hell else base["accent"]
    schrift, t = start, 0.0
    while _contrast(schrift, base["wardrobe_bar"]) < _WARDROBE_BAR_CONTRAST and t < 1:
        t = min(1.0, t + 0.05)
        schrift = _mix(start, base["txt"], t)    # Richtung Schriftfarbe: heller bzw. dunkler
    base["wardrobe_bar_text"] = schrift
    base["wardrobe_bar_off"] = _mix(base["txt3"], base["txt2"], 0.5)


def modern_palette(name: str, accent: str | None = None,
                   pair: str | None = None,
                   variant: str | None = None) -> dict[str, str]:
    """Vollständige Token-Palette eines modernen Themes inkl. Akzent.

    Cyberpunk nimmt statt *accent* das Farbpaar *pair*, Cyber-Red die
    Variante *variant*.
    """
    if name in (MODERN_THEME_CYBER, MODERN_THEME_RED):
        base = _cyber_palette(pair) if name == MODERN_THEME_CYBER else _red_palette(variant)
        _add_wardrobe_bar(name, base)
        return base
    base = dict(MODERN_BASE[name])
    acc_map = MODERN_ACCENTS.get(accent or "", MODERN_ACCENTS[MODERN_DEFAULT_ACCENT])
    accent_hex, accent_soft = acc_map[name]
    base["accent"] = accent_hex
    base["accent_soft"] = accent_soft
    # Hover-/Pressed-Varianten des Akzents (im Handoff nicht definiert — abgeleitet)
    lighten = name == MODERN_THEME_DARK
    base["accent_hover"] = _shade(accent_hex, 0.12 if lighten else -0.12)
    base["accent_pressed"] = _shade(accent_hex, -0.15 if lighten else -0.25)
    _add_soft(base)
    _add_wardrobe_bar(name, base)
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


def pair_pref(settings) -> str:
    """Liest das Cyberpunk-Farbpaar aus QSettings — mit Default."""
    pair = settings.value("style/cyber_pair", MODERN_DEFAULT_PAIR, type=str)
    return pair if pair in MODERN_CYBER_PAIRS else MODERN_DEFAULT_PAIR


_RADIUS_RE = re.compile(
    r"(border(?:-(?:top|bottom)-(?:left|right))?-radius:\s*)\d+(?:\.\d+)?px")


def _square(qss: str) -> str:
    return _RADIUS_RE.sub(r"\g<1>0", qss)


def theme_corners(qss: str) -> str:
    """Widget-eigenes QSS an das aktive Design anpassen (Cyberpunk: eckig)."""
    return _square(qss) if _current_palette.get("square") else qss


def theme_radius(radius: float) -> float:
    """Eckenradius für Paint-Code — im eckigen Design immer 0."""
    return 0 if _current_palette.get("square") else radius


def _replace_tokens(content: str, tokens: dict[str, str]) -> str:
    for key, value in tokens.items():
        content = content.replace("{{" + key + "}}", value)
    return content


_ICON_DIRS = {MODERN_THEME_DARK: "dark", MODERN_THEME_LIGHT: "light",
              MODERN_THEME_CYBER: "cyberpunk", MODERN_THEME_RED: "cyber-red"}


def _load_modern_theme(name: str, accent: str | None, density: str | None,
                       pair: str | None = None,
                       variant: str | None = None) -> str:
    """Lädt das Modern-Template und ersetzt alle {{token}}-Platzhalter."""
    global _current_palette
    template = _STYLES_DIR / "modern" / "anvil-modern.qss"
    palette = modern_palette(name, accent, pair, variant)
    icons_dir = _STYLES_DIR / "modern" / _ICON_DIRS[name]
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
    # Der Aufbau mit Kästen (Karten, Mod-Details) steht in einer eigenen
    # Datei — gleiche Selektoren dort gewinnen. Der gewohnte Aufbau braucht
    # sie nicht, ihre Regeln für Starten und Filter-Panel würden ihn ändern.
    raw = template.read_text(encoding="utf-8")
    layout = _STYLES_DIR / "modern" / "anvil-layout.qss"
    if boxes_active() and layout.is_file():
        raw += "\n" + layout.read_text(encoding="utf-8")
    content = _replace_tokens(raw, tokens)
    if name in BOX_THEMES:
        # Zusatz-QSS hinten anhängen: gleiche Selektoren gewinnen dort
        extra = _STYLES_DIR / "modern" / "anvil-cyberpunk.qss"
        content = _square(content)
        if extra.is_file():
            content += "\n" + _replace_tokens(
                extra.read_text(encoding="utf-8"), tokens)
        # Kästen-Zusätze nur im Aufbau mit Kästen (Starten-Knopf u. a.)
        extra_layout = _STYLES_DIR / "modern" / "anvil-cyberpunk-layout.qss"
        if boxes_active() and extra_layout.is_file():
            content += "\n" + _replace_tokens(
                extra_layout.read_text(encoding="utf-8"), tokens)
    if name == MODERN_THEME_RED:
        from anvil.styles import cyber_red
        # Rollen-Farben der Variante zuletzt: überschreibt die Cyberpunk-Regeln.
        # Die Kästen-Datei wie bei Cyberpunk nur im Aufbau mit Kästen,
        # die Trennlinien nur bei Varianten, die welche haben (nur B leuchtend).
        files = ["anvil-cyber-red.qss"]
        if boxes_active():
            files.append("anvil-cyber-red-layout.qss")
            if cyber_red.variant_lines(variant):
                files.append("anvil-cyber-red-lines.qss")
        for file_name in files:
            red = _STYLES_DIR / "modern" / file_name
            if red.is_file():
                content += "\n" + _replace_tokens(
                    red.read_text(encoding="utf-8"), tokens)
    return content


def get_styles_dir() -> Path:
    """Ordner der Styles (enthält modern/anvil-modern.qss)."""
    return _STYLES_DIR


def load_theme(name: str, accent: str | None = None,
               density: str | None = None, pair: str | None = None,
               variant: str | None = None) -> str:
    """Lädt ein Design und gibt das QSS zurück.

    Unbekannte Namen werden zu „Anvil Dunkel“.
    """
    if not is_modern_theme(name):
        name = _DEFAULT_THEME
    return _load_modern_theme(name, accent, density, pair, variant)


def apply_theme(target, theme_name: str,
                accent: str | None = None, density: str | None = None,
                pair: str | None = None, variant: str | None = None) -> str:
    """Lädt das Theme und setzt es zentral auf ``target``.

    ``target`` ist die QApplication ODER das MainWindow — beide haben setStyleSheet.
    Gibt das gesetzte QSS zurück.
    """
    qss = load_theme(theme_name, accent=accent, density=density, pair=pair,
                     variant=variant)
    # Schon gesetzt (z. B. von der Vorschau): nicht alle Widgets neu gestalten
    if target.styleSheet() != qss:
        target.setStyleSheet(qss)
    _apply_link_color()
    return qss


def _apply_link_color() -> None:
    """Links in Texten in der Akzentfarbe.

    QSS kennt keine Linkfarbe; ohne das bleibt das Qt-Blau, das auf
    dunklem Grund kaum lesbar ist.
    """
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return
    farbe = QColor(theme_color("accent", "#1a9aa6"))
    pal = app.palette()
    pal.setColor(QPalette.ColorRole.Link, farbe)
    pal.setColor(QPalette.ColorRole.LinkVisited, farbe)
    app.setPalette(pal)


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
