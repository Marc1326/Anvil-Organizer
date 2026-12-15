"""Kleiderschrank: Zusätze hängen an ihrer Haupt-Mod.

Ein Zusatz (andere Farben, Teile, Fassung für einen anderen Körper) braucht
seine Haupt-Mod („Party Dress - Core“ ← „Party Dress Mesh Replacer - EBBN“).
In ``wardrobe.json``::

    "addons": {"Zusatz": "Haupt-Mod"},
    "addon_none": ["Zusatz"]     # von Hand gelöst oder „gehört zu keiner“

Erkannt wird am Namen (Grundname der Haupt-Mod vorn im Namen des Zusatzes),
an den Archivnamen und an der Nexus-Nummer. Sicher ist nur ein starker
Treffer; sonst fragt Anvil.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from anvil.core import shared_mods
from anvil.core.subseparators import is_subseparator

# „ - Core“, „ - Core Files“, „ - Main file 2.0“ hinten; „MAIN FILE - “ vorn
_CORE_SUFFIX = re.compile(r"\s*-\s*(?:core(?:\s+files?)?|main(?:\s+files?)?)\b.*$", re.I)
# Fällt für den Grundnamen weg, ist aber kein Zeichen für eine Haupt-Mod
_AXL_SUFFIX = re.compile(r"\s*-\s*archive\s*xl\b.*$", re.I)
_CORE_PREFIX = re.compile(r"^main\s+files?\s*-\s*", re.I)
# Wörter, die einen Zusatz verraten
_ADDON_WORDS = re.compile(
    r"(?<![a-z])(?:add-?ons?|alt\.?|alternate|colou?rs?|recolou?rs?|garment\s+support"
    r"|mesh\s+replacer|replacer|refit|variants?|textures?)(?![a-z])|^mesh\s*-", re.I)
# Kürzere Grundnamen („EBB“, „Angel“) sagen nichts
_MIN_BASE = 6
# Teile eines Archivnamens ohne Bedeutung
_ARCHIVE_SKIP = {"core", "main", "file", "files", "xl", "archive", "archivexl"}


def base_name(name: str) -> str:
    """Name ohne „ - Core“, „ - Main file“, „MAIN FILE - “ usw."""
    rest = _CORE_PREFIX.sub("", name.strip())
    rest = _AXL_SUFFIX.sub("", _CORE_SUFFIX.sub("", rest))
    return rest.strip() or name.strip()


def has_core_marker(name: str) -> bool:
    n = name.strip()
    return bool(_CORE_SUFFIX.search(n) or _CORE_PREFIX.match(n))


def has_addon_words(text: str) -> bool:
    return bool(_ADDON_WORDS.search(text))


def name_rest(addon: str, core: str) -> str | None:
    """Was am Zusatz hinter dem Grundnamen der Haupt-Mod steht (None: passt nicht)."""
    basis = base_name(core)
    if len(basis) < _MIN_BASE or addon.strip().lower() == core.strip().lower():
        return None
    a = _CORE_PREFIX.sub("", addon.strip())
    if not a.lower().startswith(basis.lower()) or len(a) <= len(basis):
        return None
    rest = a[len(basis):]
    if rest[0] not in " -(_":
        return None
    return rest.strip(" -_")


def archive_tokens(name: str) -> list[str]:
    """„0_xl_bc_vie-birthday-outfit_EBBN“ → [xl, bc, vie, birthday, outfit, ebbn]."""
    teile = re.split(r"[^a-z0-9]+", name.lower())
    return [t for t in teile if t and not t.isdigit()]


def _archive_match(addon_archives: list[list[str]], core_archives: list[list[str]]) -> bool:
    for kern in core_archives:
        k = [t for t in kern if t not in _ARCHIVE_SKIP]
        if len(k) < 3:
            continue
        for zusatz in addon_archives:
            z = [t for t in zusatz if t not in _ARCHIVE_SKIP]
            if len(z) > len(k) and z[:len(k)] == k:
                return True
    return False


@dataclass
class ModInfo:
    """Was die Erkennung über eine Mod wissen muss."""
    name: str
    nexus_id: str = ""
    archives: list[list[str]] = field(default_factory=list)   # archive_tokens je Archiv


def read_info(mods_dir: Path, name: str, archives: list[str] | None = None) -> ModInfo:
    """*archives*: Pfade der Archive (aus dem Dateiindex); None: von der Platte."""
    from anvil.core.mod_metadata import read_meta_ini
    from anvil.core.wardrobe import archives_of
    ordner = mods_dir / name
    mid = read_meta_ini(ordner).get("modid", "").strip()
    if not mid.isdigit() or int(mid) <= 0:
        mid = ""
    if archives is None:
        stems = [p.stem for p in archives_of(ordner)]
    else:
        stems = [Path(a).stem for a in archives if a.lower().endswith(".archive")]
    return ModInfo(name, mid, [archive_tokens(st) for st in stems])


SURE = "sure"
ASK = "ask"


def candidates(addon: ModInfo, others: list[ModInfo]) -> list[tuple[str, bool]]:
    """Mögliche Haupt-Mods von *addon*: [(Mod, stark)], starke zuerst."""
    treffer: list[tuple[str, bool]] = []
    if has_core_marker(addon.name):
        return treffer
    zusatzwoerter = has_addon_words(addon.name)
    for kern in others:
        if kern.name == addon.name:
            continue
        rest = name_rest(addon.name, kern.name)
        nach_name = rest is not None
        nach_archiv = _archive_match(addon.archives, kern.archives)
        nach_nummer = bool(addon.nexus_id) and addon.nexus_id == kern.nexus_id
        if not (nach_name or nach_archiv or nach_nummer):
            continue
        # Andere Nexus-Nummer: Name oder Archiv allein reicht nicht für „sicher“
        fremd = bool(addon.nexus_id and kern.nexus_id) and not nach_nummer
        # Ohne Zeichen für Haupt-Mod oder Zusatz sind es Geschwister
        # („Strapped Bustier EBB“ neben „… Vanilla“) -- eigene Mods
        if not (has_core_marker(kern.name) or zusatzwoerter):
            continue
        treffer.append((kern.name, (nach_name or nach_archiv) and not fremd))
    treffer.sort(key=lambda t: (not t[1], t[0].lower()))
    return treffer


def judge(addon: ModInfo, others: list[ModInfo]) -> tuple[str, str, list[str]]:
    """(SURE/ASK/"", Haupt-Mod bei SURE, alle Vorschläge)."""
    treffer = candidates(addon, others)
    if not treffer:
        return "", "", []
    stark = [n for n, s in treffer if s]
    namen = [n for n, _s in treffer]
    if len(stark) == 1:
        return SURE, stark[0], namen
    return ASK, "", namen


def could_be_core(name: str, is_body=lambda _n: False) -> bool:
    """Darf *name* Haupt-Mod sein? Keine Trenner, keine Körper, keine Zusätze."""
    if not name or shared_mods.is_separator(name) or is_subseparator(name):
        return False
    if has_addon_words(name):
        return False
    return not is_body(name)


# ── wardrobe.json ────────────────────────────────────────────────────

def clean(settings: dict, addons, none) -> None:
    """Gelesene Werte prüfen: beide im Kleiderschrank, keine Ketten."""
    mods = settings["mods"]
    gut: dict[str, str] = {}
    if isinstance(addons, dict):
        for z, k in addons.items():
            if (isinstance(z, str) and isinstance(k, str) and z != k
                    and z in mods and k in mods):
                gut[z] = k
    # Eine Haupt-Mod ist selbst kein Zusatz
    settings["addons"] = {z: k for z, k in gut.items() if k not in gut}
    texte = [m for m in none if isinstance(m, str)] if isinstance(none, list) else []
    settings["addon_none"] = [m for m in dict.fromkeys(texte)
                              if m in mods and m not in settings["addons"]]


def addons_of(settings: dict, core: str) -> list[str]:
    return [z for z, k in settings.get("addons", {}).items() if k == core]


def core_of(settings: dict, name: str) -> str:
    return settings.get("addons", {}).get(name, "")


def link(settings: dict, addon: str, core: str) -> bool:
    """*addon* hängt an *core* (Zusätze von *addon* wandern mit). Keine Ketten:
    ist *core* selbst ein Zusatz, bleibt alles, wie es ist (False)."""
    a = settings.setdefault("addons", {})
    if core in a or core == addon:
        return False
    mit = [addon, *addons_of(settings, addon)]
    for z in mit:
        a[z] = core
    for z in mit:
        # „Trotzdem in diesem Profil“ gibt es am Zusatz nicht
        je = settings.get("pins", {}).get(z)
        if je:
            for p in [p for p, v in je.items() if v is True]:
                del je[p]
    none = settings.setdefault("addon_none", [])
    if addon in none:
        none.remove(addon)
    return True


def unlink(settings: dict, addon: str, remember: bool = True) -> None:
    settings.setdefault("addons", {}).pop(addon, None)
    none = settings.setdefault("addon_none", [])
    if remember and addon not in none:
        none.append(addon)


def forget(settings: dict, names) -> None:
    """*names* sind weg (gelöscht, herausgenommen): ihre Verbindungen auch."""
    raus = set(names)
    a = settings.get("addons", {})
    for z in [z for z, k in a.items() if z in raus or k in raus]:
        del a[z]
    if "addon_none" in settings:
        settings["addon_none"] = [m for m in settings["addon_none"] if m not in raus]


def rename(settings: dict, old: str, new: str) -> bool:
    a = settings.get("addons", {})
    geaendert = False
    if old in a:
        a[new] = a.pop(old)
        geaendert = True
    for z, k in list(a.items()):
        if k == old:
            a[z] = new
            geaendert = True
    none = settings.get("addon_none", [])
    if old in none:
        none[none.index(old)] = new
        geaendert = True
    return geaendert


def with_addons(settings: dict, names) -> list[str]:
    """*names* samt ihren Zusätzen."""
    ergebnis = list(dict.fromkeys(names))
    for n in list(ergebnis):
        for z in addons_of(settings, n):
            if z not in ergebnis:
                ergebnis.append(z)
    return ergebnis


def restrict(addon_targets: set[str], core_targets: set[str],
             pins: dict | None = None) -> set[str]:
    """Ein Zusatz liegt nur, wo auch seine Haupt-Mod liegt. Bleibt nichts (er
    passt nirgends, oder die Haupt-Mod ist dort von Hand ausgeschlossen): wo die
    Haupt-Mod liegt, außer wo er selbst „nicht“ hat (schließt das alle aus: trotzdem
    dort; an geht er gegen sein „nicht“ nie)."""
    pins = pins or {}
    return (set(addon_targets) & set(core_targets)
            or {p for p in core_targets if pins.get(p) is not False} or set(core_targets))
