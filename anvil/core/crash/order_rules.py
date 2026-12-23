"""Was der Reihenfolge-Check ueber Cyberpunk-Mods weiss.

Jede Regel hat eine Quelle (Recherche 12.12.2026,
``docs/workflow/recherche-mod-reihenfolge-regeln.md``). Unsichere Regeln
stehen hier bewusst nicht drin.

Wichtige Spieldateien werden an der Pruefsumme ihres Pfads erkannt (FNV-1a,
64 Bit, Pfad klein mit Backslash) -- so steht es in jedem ``.archive``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


def path_hash(path: str) -> int:
    h = 0xCBF29CE484222325
    for b in path.lower().replace("/", "\\").encode():
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


_BODY = "base\\characters\\common\\player_base_bodies\\"
_HEAD = "base\\characters\\head\\player_base_heads\\"

# Bereich, Teil, Pfad. Bereiche: body, feet, head, eyes. Teil „mesh“/„morph“ gehoert zusammen.
KEY_FILES: tuple[tuple[str, str, str], ...] = (
    ("body", "f_mesh", _BODY + "player_female_average\\t0_000_pwa_base__full.mesh"),
    ("body", "f_morph", _BODY + "player_female_average\\t0_000_pwa_base__full.morphtarget"),
    ("body", "m_mesh", _BODY + "player_man_average\\t0_000_pma_base__full.mesh"),
    ("body", "f_fpp_torso", _BODY + "player_female_average\\fpp\\t0_000_pwa_fpp__torso.mesh"),
    ("feet", "f_flat", _BODY + "player_female_average\\l0_000_pwa_base__cs_flat.mesh"),
    ("feet", "f_heel", _BODY + "player_female_average\\l0_000_pwa_base__cs_heel.mesh"),
    ("feet", "app_base", _BODY + "appearances\\l0_000_base__full.app"),
    ("feet", "app_fpp", _BODY + "appearances\\l0_000_fpp__full.app"),
    ("feet", "f_fpp_flat", _BODY + "player_female_average\\fpp\\l0_000_pwa_fpp__cs_flat.mesh"),
    ("head", "f_mesh", _HEAD + "player_female_average\\h0_000_pwa_c__basehead\\h0_000_pwa_c__basehead.mesh"),
    ("head", "f_morph", _HEAD + "player_female_average\\h0_000_pwa__morphs.morphtarget"),
    ("head", "m_mesh", _HEAD + "player_man_average\\h0_000_pma_c__basehead\\h0_000_pma_c__basehead.mesh"),
    ("eyes", "f_mesh", _HEAD + "player_female_average\\h0_000_pwa_c__basehead\\he_000_pwa_c__basehead.mesh"),
    ("eyes", "m_mesh", _HEAD + "player_man_average\\h0_000_pma_c__basehead\\he_000_pma_c__basehead.mesh"),
)

KEY_BY_HASH: dict[int, tuple[str, str]] = {path_hash(p): (area, part) for area, part, p in KEY_FILES}


def key_hash(area: str, part: str) -> int:
    return next(path_hash(p) for a, t, p in KEY_FILES if a == area and t == part)


# Wer den Rumpf liefert, ist ein Koerper (R13). Pro Geschlecht nur einer (R9).
BODY_MESH = {"f": key_hash("body", "f_mesh"), "m": key_hash("body", "m_mesh")}
# Mesh und Form muessen vom selben Mod kommen (R14, R20)
PAIRED = (
    ("body", key_hash("body", "f_mesh"), key_hash("body", "f_morph")),
    ("head", key_hash("head", "f_mesh"), key_hash("head", "f_morph")),
)
# Wer die Arme liefert (Solo-Arme gibt es auch ohne den Solo-Koerper)
ARMS_MESH = path_hash(_BODY + "player_female_average\\arms_hq\\a0_000_pwa_base_hq__l.mesh")
EYE_MESH = (key_hash("eyes", "f_mesh"), key_hash("eyes", "m_mesh"))

SRC_BODY = "https://wiki.redmodding.org/cyberpunk-2077-modding/for-mod-creators-theory/references-lists-and-overviews/cheat-sheet-body"
SRC_HEAD = "https://wiki.redmodding.org/cyberpunk-2077-modding/for-mod-creators-theory/references-lists-and-overviews/cheat-sheet-head"
SRC_EBB = "https://www.cyberpunk2077mod.com/enhanced-big-breasts-ebb-body-mod/"
SRC_FEET = "https://www.cyberpunk2077mod.com/oggleable-feet-for-v-archivexl-and-equipmentex/"
SRC_REFITS = ("https://wiki.redmodding.org/cyberpunk-2077-modding/for-mod-creators-theory/core-mods-explained/"
              "archivexl/archivexl-body-mods-and-refits")
SRC_EYE_DEPTH = ("https://wiki.redmodding.org/cyberpunk-2077-modding/for-mod-creators-theory/core-mods-explained/"
                 "archivexl/archivexl-character-creator-additions/ccxl-eye-textures")

# Patch, Fix, Refit, Recolor (R3). Dazu abgeleitet: Uebersetzungen (ersetzen die Texte des Originals,
# gemessen: „!!!DarkFuture_Deutsch.archive“), Mesh-Replacer und Add-ons (Nebendateien, die Teile ersetzen).
PATCH_WORDS = re.compile(
    r"\b(?:patch|patched|hotfix|fix|fixes|compat\w*|recolou?rs?|add-?on|addon|replacer|refit|translation|translated"
    r"|deutsch|german|übersetzung|uebersetzung|français|francais|español|espanol|italiano"
    r"|português|portugues|русский)\b", re.I)

FEET_MOD = re.compile(r"toggl\w*\s*feet", re.I)
FEET_NEXUS_IDS = {7049, 36363}
UNIQUE_EYES = re.compile(r"unique\s*eyes", re.I)
LASHES = re.compile(r"\b(?:eye)?lash(?:es)?\b", re.I)
UNIQUE_EYES_FRIENDLY = re.compile(r"\b(?:eye)?lash(?:es)?\b|unique\s*eyes", re.I)
EYE_DEPTH_FIX = re.compile(r"eye\s*depth", re.I)


@dataclass(frozen=True)
class KnownPair:
    """Mod A muss ueber Mod B stehen (A gewinnt), wenn sie sich Dateien teilen."""
    id: str
    winner: re.Pattern
    loser: re.Pattern
    source: str


KNOWN_PAIRS: tuple[KnownPair, ...] = (
    # R34 (AnruiMurasaki): der Wimpern-Basiskopf muss vor Unique Eyes – Core laden
    KnownPair("lashes_over_unique_eyes", LASHES, re.compile(r"unique\s*eyes", re.I),
              "https://www.nexusmods.com/cyberpunk2077/mods/4618"),
    # R20 (Selentia): „put it above VTK“
    KnownPair("selentia_over_vtk", re.compile(r"selentia", re.I), re.compile(r"\bvtk\b", re.I),
              "https://github.com/Selentia-IX/CP77_Selentia_Head"),
    # R15: Big/Small-Koerper vor dem VTK-Vanilla-HD-Koerper
    KnownPair("vtk_size_over_vtk_body",
              re.compile(r"\b(?:small\s*(?:and|&|/)\s*big|big\s*(?:and|&|/)\s*small)\b.*\bbody\b", re.I),
              re.compile(r"vtk\s*vanilla\s*hd\s*-\s*body", re.I),
              "https://www.nexusmods.com/cyberpunk2077/mods/19286"),
)

# Koerper-Familien fuer den Hinweis „Kleidung fuer einen anderen Koerper“ (nur Namen)
BODY_FAMILIES: dict[str, re.Pattern] = {
    "ebb": re.compile(r"\b(?:ebb\w*|hyst|booba\w*|bigbreasts?)\b", re.I),
    "angel": re.compile(r"\bangel\b", re.I),
    "solo": re.compile(r"\bsolo(?:arms?|body)?\b", re.I),
    "lush": re.compile(r"\blush\b", re.I),
    "vanilla": re.compile(r"\b(?:vanilla|vtk|vbr)\b", re.I),
}
FAMILY_NAMES = {"ebb": "EBB / Hyst", "angel": "Angel", "solo": "Solo", "lush": "Lush", "vanilla": "Vanilla"}
