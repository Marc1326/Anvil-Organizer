"""Kleiderschrank: welche Kleidung auf welchen Körper passt (Cyberpunk).

Kleidung für mehrere Körper liegt in Default unter Trennern, die als
„Hier liegt Kleidung“ markiert sind. Jedes Profil steht für einen Körper.
Passt ein Stück zum Körper eines Profils, kommt es über die geteilten Mods
dorthin, sonst nicht.

Gespeichert wird in ``.profiles/Default/wardrobe.json``::

    {"separators": ["Kleidung_separator"],
     "profile_bodies": {"ebb": "ebbrb", "solo": ""}}

``profile_bodies`` enthält nur, was von Hand gesetzt wurde; "" heißt „kein
Körper“. Fehlt ein Profil, gilt der erkannte Körper.

Je Mod in der meta.ini: ``wardrobeBodies`` (Kürzel, Komma), ``wardrobeSource``
(archive, name, name_only, manual) und ``wardrobeSig`` (Stand der Archive).
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from anvil.core import shared_mods
from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
from anvil.core.subseparators import is_subseparator

WARDROBE_FILE = "wardrobe.json"

# Kürzel -> Anzeige. Die Reihenfolge ist die der Knöpfe und Auswahllisten.
BODIES: dict[str, str] = {
    "vanilla": "Vanilla",
    "vhd": "VTK Vanilla HD",
    "evb": "EVB",
    "ebb": "EBB",
    "ebbp": "EBBP",
    "ebbrb": "EBB RB",
    "ebbprb": "EBBP RB",
    "ebbn": "EBBN",
    "ebbnrb": "EBBN RB",
    "rb": "RB",
    "eve": "EVE",
    "solo": "Solo",
    "solo_small": "Solo Small",
    "angel": "Angel",
    "lush": "Lush",
    "solush": "SoLush",
    "uv": "UV",
}

# Körper, auf die Kleidung eines anderen Körpers passt: VTK Vanilla HD hat die
# Form des Vanilla-Körpers
ALSO_FITS: dict[str, frozenset[str]] = {"vhd": frozenset({"vanilla"})}

# Endung eines Mesh-Namens -> Körper (…_dress_w_ebbp.mesh, …_base_body.mesh)
MESH_ALIASES: dict[str, str] = {
    "base_body": "vanilla", "basebody": "vanilla", "vanilla": "vanilla", "vnl": "vanilla",
    "vhd": "vhd", "vanillahd": "vhd", "vanilla_hd": "vhd",
    "evb": "evb", "eve": "eve",
    "ebb": "ebb", "ebbp": "ebbp", "ebbrb": "ebbrb", "ebbprb": "ebbprb",
    "ebbn": "ebbn", "ebbnrb": "ebbnrb", "rb": "rb",
    "solo": "solo", "solo_og": "solo", "solo_small": "solo_small", "solosmall": "solo_small",
    "angel": "angel", "lush": "lush", "solush": "solush", "uv": "uv",
}

# Namensmuster, die genaueren zuerst: ein Treffer wird ausgeblendet, damit
# „EBBP“ nicht zusätzlich als „EBB“ zählt. "" = nur ausblenden („Vanilla Butt“
# ist ein Po-Zusatz, kein Vanilla-Körper).
_RB = r"(?:rb|big\s*b(?:utt|ooty))"
_NAME_PATTERNS: tuple[tuple[str, re.Pattern], ...] = tuple(
    (tag, re.compile(rx, re.I)) for tag, rx in (
        ("", r"vanilla\s*(?:butt|booty)"),
        ("ebbprb", r"ebb\s*p\s*" + _RB),
        ("ebbnrb", r"ebb\s*n\s*" + _RB),
        ("ebbrb", r"ebb\s*" + _RB),
        ("ebbp", r"ebb\s*p(?![a-z])"),
        ("ebbn", r"ebb\s*n(?![a-z])"),
        ("ebb", r"ebb(?![a-z])"),
        ("vhd", r"vanilla\s*hd|vtk\s*vanilla|(?<![a-z])vhd(?![a-z])"),
        ("vanilla", r"(?<![a-z])vanilla(?![a-z])"),
        ("evb", r"(?<![a-z])evb(?![a-z])"),
        ("eve", r"(?<![a-z])eve(?![a-z])"),
        ("solush", r"solush"),
        ("lush", r"(?<![a-z])lush(?![a-z])"),
        ("solo_small", r"solo\s*(?:body)?\s*-?\s*small"),
        ("solo", r"(?<![a-z])solo(?![a-z])"),
        ("angel", r"(?<![a-z])angel(?![a-z])"),
        ("uv", r"(?<![a-z])uv(?![a-z])"),
        ("rb", r"(?<![a-z])rb(?![a-z])"),
    ))

_BODY_TYPES = re.compile(r"bodyTypes\s*:\s*\[([^\]]*)\]", re.I)

SOURCE_ARCHIVE = "archive"      # im Archiv gefunden (WolvenKit)
SOURCE_NAME = "name"            # Archiv gelesen, nichts gefunden -> Name
SOURCE_NAME_ONLY = "name_only"  # ohne WolvenKit -> nur Name
SOURCE_MANUAL = "manual"        # von Hand gesetzt


# ── Erkennen ─────────────────────────────────────────────────────────

def bodies_from_meshes(paths) -> set[str]:
    """Körper aus den Mesh-Namen eines Archivs.

    Liegt neben ``top_ebb.mesh`` ein ``top.mesh`` ohne Endung, ist das die
    Vanilla-Fassung.
    """
    gefunden: set[str] = set()
    mit_endung: set[str] = set()      # Grundnamen mit einer Körper-Endung (nicht RB)
    ohne_endung: set[str] = set()
    for pfad in paths:
        name = str(pfad).replace("/", "\\").rsplit("\\", 1)[-1].lower()
        if not name.endswith(".mesh"):
            continue
        teile = [t for t in re.split(r"[_&\-.\s]+", name[:-5]) if t]
        if not teile:
            continue
        treffer = ""
        if len(teile) >= 2 and f"{teile[-2]}_{teile[-1]}" in MESH_ALIASES:
            treffer, rest = MESH_ALIASES[f"{teile[-2]}_{teile[-1]}"], teile[:-2]
        elif teile[-1] in MESH_ALIASES:
            treffer, rest = MESH_ALIASES[teile[-1]], teile[:-1]
        if treffer:
            gefunden.add(treffer)
            # skirt.mesh + skirt_rb.mesh ist meist dieselbe Mod mit/ohne Big Butt
            # -- dann ist skirt.mesh nicht sicher Vanilla
            if not treffer.endswith("rb"):
                mit_endung.add("_".join(rest))
        else:
            ohne_endung.add("_".join(teile))
    if mit_endung & ohne_endung:
        gefunden.add("vanilla")
    return gefunden


def bodies_from_name(*texte: str) -> set[str]:
    """Körper aus Mod- oder Dateinamen („Chain Halter - EBB“, „Hyst EBB P“)."""
    gefunden: set[str] = set()
    for text in texte:
        rest = (text or "").replace("_", " ").replace("-", " ")
        for tag, rx in _NAME_PATTERNS:
            if rx.search(rest):
                if tag:
                    gefunden.add(tag)
                rest = rx.sub(" ", rest)
    return gefunden


def body_from_tag(text: str) -> str:
    """Kürzel aus einer ArchiveXL-Angabe (EVE, EBBRB, VHD …), sonst ""."""
    k = re.sub(r"[^a-z_]", "", text.lower())
    return MESH_ALIASES.get(k, k if k in BODIES else "")


def body_types_of(mod_dir: Path) -> list[str]:
    """Körper, die eine Körper-Mod in ihrer .xl anmeldet (``bodyTypes: [EVE]``)."""
    gefunden: list[str] = []
    try:
        dateien = sorted(mod_dir.rglob("*.xl"))
    except OSError:
        return gefunden
    for datei in dateien:
        try:
            text = datei.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for treffer in _BODY_TYPES.finditer(text):
            for teil in treffer.group(1).split(","):
                tag = body_from_tag(teil)
                if tag and tag not in gefunden:
                    gefunden.append(tag)
    return gefunden


def archives_of(mod_dir: Path) -> list[Path]:
    try:
        return sorted(p for p in mod_dir.rglob("*.archive") if p.is_file())
    except OSError:
        return []


def signature(mod_dir: Path) -> str:
    """Stand der Archive einer Mod -- ändert er sich, wird neu geprüft."""
    teile = []
    for p in archives_of(mod_dir):
        try:
            st = p.stat()
        except OSError:
            continue
        teile.append(f"{p.relative_to(mod_dir).as_posix()}:{st.st_size}:{int(st.st_mtime)}")
    return hashlib.sha1("\n".join(teile).encode()).hexdigest()[:16]


# ── Merken je Mod (meta.ini) ─────────────────────────────────────────

def read_cached(mod_dir: Path) -> tuple[set[str], str, str]:
    """(Körper, Quelle, Stand) aus der meta.ini -- leer, wenn noch nie geprüft."""
    meta = read_meta_ini(mod_dir)
    roh = meta.get("wardrobeBodies", "")
    tags = {t.strip() for t in roh.split(",") if t.strip() in BODIES}
    return tags, meta.get("wardrobeSource", ""), meta.get("wardrobeSig", "")


def write_cached(mod_dir: Path, tags: set[str], source: str, sig: str) -> None:
    write_meta_ini(mod_dir, {
        "wardrobeBodies": ",".join(t for t in BODIES if t in tags),
        "wardrobeSource": source,
        "wardrobeSig": sig,
    })


def needs_scan(mod_dir: Path, wolvenkit: bool) -> bool:
    """Noch nie geprüft, Archive geändert, oder WolvenKit ist neu da."""
    _tags, quelle, sig = read_cached(mod_dir)
    if quelle == SOURCE_MANUAL:
        return False
    if not quelle or sig != signature(mod_dir):
        return True
    return wolvenkit and quelle == SOURCE_NAME_ONLY


# ── Einstellungen (wardrobe.json) ────────────────────────────────────

def _path(profiles_dir: Path) -> Path:
    return profiles_dir / shared_mods.DEFAULT_PROFILE / WARDROBE_FILE


def load_settings(profiles_dir: Path) -> dict:
    """{"separators": [...], "profile_bodies": {...}} -- kaputte Werte fallen weg."""
    ergebnis = {"separators": [], "profile_bodies": {}}
    datei = _path(profiles_dir)
    if not datei.is_file():
        return ergebnis
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"wardrobe: failed to read {datei}: {exc}", file=sys.stderr)
        return ergebnis
    if not isinstance(daten, dict):
        return ergebnis
    seps = daten.get("separators")
    if isinstance(seps, list):
        ergebnis["separators"] = [s for s in seps if isinstance(s, str) and s]
    pb = daten.get("profile_bodies")
    if isinstance(pb, dict):
        ergebnis["profile_bodies"] = {
            p: b for p, b in pb.items()
            if isinstance(p, str) and p and isinstance(b, str) and (b == "" or b in BODIES)}
    return ergebnis


def save_settings(profiles_dir: Path, settings: dict) -> bool:
    datei = _path(profiles_dir)
    inhalt = {"separators": list(settings.get("separators", [])),
              "profile_bodies": dict(settings.get("profile_bodies", {}))}
    try:
        datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_name(datei.name + ".tmp")
        tmp.write_text(json.dumps(inhalt, indent=2, ensure_ascii=False, sort_keys=True),
                       encoding="utf-8")
        tmp.replace(datei)
    except OSError as exc:
        print(f"wardrobe: failed to write {datei}: {exc}", file=sys.stderr)
        return False
    return True


def rename_separator(profiles_dir: Path, old: str, new: str) -> None:
    s = load_settings(profiles_dir)
    if old in s["separators"]:
        s["separators"] = [new if x == old else x for x in s["separators"]]
        save_settings(profiles_dir, s)


def remove_separator(profiles_dir: Path, name: str) -> None:
    s = load_settings(profiles_dir)
    if name in s["separators"]:
        s["separators"] = [x for x in s["separators"] if x != name]
        save_settings(profiles_dir, s)


def rename_profile(profiles_dir: Path, old: str, new: str) -> None:
    s = load_settings(profiles_dir)
    if old in s["profile_bodies"]:
        s["profile_bodies"][new] = s["profile_bodies"].pop(old)
        save_settings(profiles_dir, s)


def remove_profile(profiles_dir: Path, name: str) -> None:
    s = load_settings(profiles_dir)
    if s["profile_bodies"].pop(name, None) is not None:
        save_settings(profiles_dir, s)


# ── Welche Mods gehören dazu ─────────────────────────────────────────

def wardrobe_mods(order: list[str], separators, exclude=frozenset()) -> list[tuple[str, str]]:
    """(Trenner, Mod) für alles unter den Kleidungs-Trennern, auch unter ihren
    Unter-Trennern, in der Reihenfolge von Default. *exclude*: was Default nicht
    gehört (Profile trennen) -- das bleibt in seinem Profil."""
    markiert = set(separators) - set(exclude)
    ergebnis: list[tuple[str, str]] = []
    trenner = ""
    for name in order:
        if shared_mods.is_separator(name):
            trenner = name if name in markiert else ""
            continue
        if not trenner or is_subseparator(name) or name in exclude:
            continue
        ergebnis.append((trenner, name))
    return ergebnis


def hidden_names(order: list[str], separators, exclude=frozenset()) -> set[str]:
    """Was in den Profilen aus der Mod-Liste wandert: Mods, Trenner, Unter-Trenner
    (nur, was Default gehört)."""
    markiert = set(separators) - set(exclude)
    weg: set[str] = set()
    drin = False
    for name in order:
        if shared_mods.is_separator(name):
            drin = name in markiert
        if drin and name not in exclude:
            weg.add(name)
    return weg


def keep_headers(order: list[str], weg: set[str]) -> set[str]:
    """*weg* ohne die Trenner und Unter-Trenner, unter denen in *order* (der
    Reihenfolge des Profils) noch eine Mod steht, die sichtbar bleibt."""
    weg = set(weg)
    oben = unter = None
    for name in order:
        if is_subseparator(name):
            unter = name
            continue
        if shared_mods.is_separator(name):
            oben, unter = name, None
            continue
        if name not in weg:
            weg.discard(oben)
            weg.discard(unter)
    return weg


# ── Umschalten über die geteilten Mods ───────────────────────────────

def apply_targets(data: shared_mods.SharedMods, order: list[str],
                  mod_bodies: dict[str, set[str]], profile_bodies: dict[str, str],
                  exclude=frozenset()) -> bool:
    """Teilt jede erkannte Kleidung mit den Profilen, deren Körper passt.

    Kommt eine Mod über ihren geteilten Trenner in ein Profil, regelt eine
    Ausnahme, dass sie dort fehlt; sonst ein eigener Eintrag. Profile ohne
    Körper und Mods ohne Körper bleiben, wie sie sind.

    Returns:
        True, wenn sich etwas geändert hat.
    """
    profile = {p: b for p, b in profile_bodies.items()
               if b and p != shared_mods.DEFAULT_PROFILE}
    geaendert = False
    for mod, tags in mod_bodies.items():
        if not tags or mod in exclude or mod not in order:
            continue
        trenner = shared_mods.separator_of(mod, order)
        ueber_trenner = set(data.separators.get(trenner, ())) if trenner else set()
        ziele = set(data.targets(mod))
        ausnahmen = set(data.exceptions.get(mod, ()))
        vorher = (set(ziele), set(ausnahmen))
        for p, body in profile.items():
            if fits(body, tags):
                if p in ueber_trenner:
                    ausnahmen.discard(p)
                else:
                    ziele.add(p)
            else:
                ziele.discard(p)
                if p in ueber_trenner:
                    ausnahmen.add(p)
                else:
                    ausnahmen.discard(p)
        if (ziele, ausnahmen) == vorher:
            continue
        geaendert = True
        data.set_targets(mod, ziele)
        if ausnahmen:
            data.exceptions[mod] = sorted(ausnahmen)
        else:
            data.exceptions.pop(mod, None)
    return geaendert


def detect_profile_body(mods_dir: Path, active_order: list[str], get_archives,
                        profile_name: str = "") -> str:
    """Körper eines Profils: die oberste eingeschaltete Mod, die den Körper
    liefert (ihre .xl, sonst ihr Name), sonst der Name des Profils."""
    from anvil.core.crash.order_rules import BODY_MESH
    rumpf = BODY_MESH["f"]
    for name in active_order:
        archive = get_archives(name) or {}
        if not any(rumpf in h for h in archive.values()):
            continue
        for tag in body_types_of(mods_dir / name):
            return tag
        tags = bodies_from_name(name)
        if tags:
            return next(t for t in BODIES if t in tags)
    if profile_name and profile_name != shared_mods.DEFAULT_PROFILE:
        tags = bodies_from_name(profile_name)
        if len(tags) == 1:
            return next(iter(tags))
    return ""


def fits(body: str, tags: set[str]) -> bool | None:
    """True/False, None = unbekannt (kein Körper oder nichts erkannt)."""
    if not body or not tags:
        return None
    return body in tags or bool(tags & ALSO_FITS.get(body, frozenset()))
