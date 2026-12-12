"""Design „Anvil Cyber-Red“: warmes Schwarz-Rot mit Rot, Türkis, Gelb und Weiß.

Aufbau und eckige Ecken wie Anvil Cyberpunk. Statt eines Farbpaars gibt es
fünf Varianten, je leuchtend und matt, die jedem Teil des Fensters (Titel,
Rahmen, Knöpfe, …) eine eigene Farbe geben. Die Rollen setzt anvil-cyber-red.qss.
"""

from __future__ import annotations

# Leuchtend und matt; die Grundfarben kommen aus der Crash-Doctor-Vorlage
COLORS: dict[str, str] = {
    "red": "#ff5c5c", "red_m": "#ca626e",
    "teal": "#60f5ff", "teal_m": "#4fa9b8",
    "yellow": "#f2e600", "yellow_m": "#c9a92a",
    "white": "#f3eae8", "white_m": "#b8a0a5",
}

# Dunkle Schrift auf vollen Flächen der jeweiligen Farbe
_DARK_TEXT: dict[str, str] = {
    "red": "#2f0002", "teal": "#02181b", "yellow": "#272000", "white": "#140c11",
}

BASE: dict[str, str] = {
    "bg": "#09090b", "panel": "#140c11", "panel2": "#1a1016",
    "chrome": "#060508", "line": "#2c2227",
    "txt": "#f3eae8", "txt2": "#b8a0a5", "txt3": "#70494d",
    "ok": COLORS["teal"], "warn": COLORS["yellow"], "bad": COLORS["red"],
}

# shared = Kennfarbe „aus Default geteilt“ (nie ok/warn/Schrift, sonst
# verwechselbar mit Konflikt, Fehler oder normalem Text); badge = „AKTIV“
ROLES = ("title", "frame", "switch", "button", "button2", "start",
         "count", "select", "menu", "profile", "badge", "shared")

# Welche Farbe jede Rolle trägt (leuchtend); die matte Schwester „<name>_m“
# nimmt für jede Rolle die matte Farbe, nur „AKTIV“ bleibt leuchtend
_BRIGHT: dict[str, dict[str, str]] = {
    "classic": dict(badge="teal", shared="red", title="teal", frame="red", switch="teal", button="white",
                    button2="white_m", start="red", count="yellow",
                    select="red", menu="red", profile="red"),
    "red": dict(badge="yellow", shared="red", title="red", frame="red", switch="red", button="teal",
                button2="teal", start="red", count="teal", select="red",
                menu="red", profile="yellow"),
    "teal": dict(badge="teal", shared="red", title="teal", frame="teal", switch="teal", button="teal",
                 button2="red", start="yellow", count="yellow", select="teal",
                 menu="teal", profile="teal"),
    "calm": dict(badge="teal", shared="red", title="white_m", frame="white_m", switch="teal",
                 button="white", button2="white_m", start="red",
                 count="yellow", select="white", menu="white",
                 profile="white"),
    "yellow": dict(badge="teal", shared="red", title="yellow", frame="yellow", switch="yellow",
                   button="teal", button2="red", start="yellow", count="teal",
                   select="yellow", menu="yellow", profile="yellow"),
}


def _matt(rollen: dict[str, str]) -> dict[str, str]:
    return {rolle: name if rolle == "badge" or name.endswith("_m") else name + "_m"
            for rolle, name in rollen.items()}


VARIANTS: dict[str, dict[str, str]] = {
    **_BRIGHT, **{f"{key}_m": _matt(rollen) for key, rollen in _BRIGHT.items()}}
# Rot matt ganz ohne Gelb (Marc, 12.12.): aktives Profil und „AKTIV“ türkis
VARIANTS["red_m"].update(profile="teal_m", badge="teal")
MATTE_VARIANTS = tuple(k for k in VARIANTS if k.endswith("_m"))
# Früher eigene Variante „Matt“ — das ist heute Klassik matt
_OLD_NAMES = {"matte": "classic_m"}

# Gelbe Trennlinien zwischen den Kästen gibt es nur beim leuchtenden B („Rot“);
# die anderen (auch Rot matt) zeigen die Trennung wie Cyberpunk
LINES: dict[str, str] = {"red": "yellow"}

# Profilnamen hellrot wie die Listen im Spielmenü — nur bei Klassik, Rot und Gelb
# (leuchtend und matt), sonst Schriftfarbe. Das aktive Profil ist türkis.
PROFILE_NAMES: dict[str, str] = {
    key + suffix: "red" + suffix for key in ("classic", "red", "yellow") for suffix in ("", "_m")}
DEFAULT_VARIANT = "classic"
SETTINGS_KEY = "style/red_variant"


def variant_pref(settings) -> str:
    """Liest die Cyber-Red-Variante aus QSettings — mit Default."""
    v = settings.value(SETTINGS_KEY, DEFAULT_VARIANT, type=str)
    v = _OLD_NAMES.get(v, v)
    return v if v in VARIANTS else DEFAULT_VARIANT


def label_key(variant: str) -> str:
    """Name in den Sprachdateien: die Schwestern heißen gleich (settings.red_<name>)."""
    return variant.removesuffix("_m")


def variant_colors(variant: str | None) -> dict[str, str]:
    """Rolle → Farbe (#rrggbb) der Variante."""
    return {role: COLORS[name] for role, name in variant_roles(variant).items()}


def dark_text(name: str) -> str:
    """Dunkle Schrift für volle Flächen in der Farbe *name*."""
    return _DARK_TEXT[name.removesuffix("_m")]


def variant_lines(variant: str | None) -> str | None:
    """Farbe (#rrggbb) der Trennlinien zwischen den Kästen, oder None."""
    name = LINES.get(variant if variant in VARIANTS else DEFAULT_VARIANT)
    return COLORS[name] if name else None


def profile_name_colors(variant: str | None) -> tuple[str, str]:
    """Farben (#rrggbb) der Profilnamen: (normal, aktiv)."""
    variant = variant if variant in VARIANTS else DEFAULT_VARIANT
    matt = "_m" if variant in MATTE_VARIANTS else ""
    name = PROFILE_NAMES.get(variant)
    return (COLORS[name] if name else BASE["txt"]), COLORS["teal" + matt]


def variant_roles(variant: str | None) -> dict[str, str]:
    """Rolle → Farbname (Schlüssel in COLORS) der Variante."""
    return VARIANTS.get(variant or "", VARIANTS[DEFAULT_VARIANT])
