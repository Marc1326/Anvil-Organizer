"""Kleiderschrank: welche Kleidung auf welchen Körper passt (Cyberpunk).

Jedes Profil steht für einen Körper. Kleidung im Kleiderschrank ist eine Mod
in mehreren Profilen (``mod_owners``: Besitzer + ``also``) -- in allen, deren
Körper passt. In den Listen der Profile steht sie nicht, nur im Bereich
„Kleiderschrank“; in der Reihenfolge als Block ganz unten unter einem
eigenen, unsichtbaren Trenner (niedrigste Priorität).

Gespeichert wird in ``.profiles/Default/wardrobe.json``::

    {"separator": "Kleiderschrank_separator",
     "groups": ["Kleider", "Jacken"],
     "mods": {"Mod A": "Kleider"},
     "pins": {"Mod A": {"ebb": true, "eve": false}},
     "profile_bodies": {"ebb": "ebbrb", "solo": ""},
     "choices": {"ebb": {"Hyst EBB": {"Rock": false}}},
     "kinds": {"Oberteile": "top"},
     "auto": ["Mod A"],
     "origin": {"Mod A": "bekleidung - hyst"}}

``pins``: von Hand „trotzdem in diesem Profil“ (true) / „nicht“ (false).
``profile_bodies`` enthält nur, was von Hand gesetzt wurde; "" heißt „kein
Körper“. Fehlt ein Profil, gilt der erkannte Körper.
``choices``: je Profil und Körper-Mod, wie die Kleidung zuletzt stand -- beim
Wechsel zurück auf diesen Körper kommt das wieder.
``kinds``: feste Fächer und ihre Art (``wardrobe_kind.KINDS``) -- der Name ist
frei, sortiert wird nach der Art. ``auto``: von Anvil einsortierte Kleidung
(wandert mit, wenn die Art genauer erkannt wird). ``origin``: Name des Trenners,
aus dem eine Kleidung kam (Notlösung für den Körper in festen Fächern).
``addons``/``addon_none``: Zusätze an ihrer Haupt-Mod (``wardrobe_addons``).

Je Mod in der meta.ini: ``wardrobeBodies`` (Kürzel, Komma; ``*`` = von Hand jeder
Körper, auch spätere), ``wardrobeSource``
(archive, name, name_only, own, own_only, pwa, manual), ``wardrobeSig`` (Stand
der Archive), ``wardrobeKind`` (Art: top, legs … -- ``wardrobe_kind``) und
``wardrobeScan`` (Stand der Regeln -- älter: noch einmal prüfen).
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
    "vbr": "VBR",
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
    "big": "Big",
    "small": "Small",
}

# Körper, auf die Kleidung eines anderen Körpers passt: VTK Vanilla HD hat die
# Form des Vanilla-Körpers; Kleidung nur für „RB“ passt auf jeden RB-Körper
ALSO_FITS: dict[str, frozenset[str]] = {
    "vhd": frozenset({"vanilla"}), "evb": frozenset({"vanilla"}),
    "vbr": frozenset({"vanilla", "vhd", "evb"}),   # angezogen alle Vanilla-Form (Marc 23.12.)
    "ebbrb": frozenset({"rb"}), "ebbprb": frozenset({"rb"}), "ebbnrb": frozenset({"rb"}),
}

# Körper-Familien: in einem Profil nur Körper einer Familie
FAMILIES: dict[str, frozenset[str]] = {
    # Angel ist auch von Hyst: wechselbar, aber eigene Kleidung (Marc 13.12.)
    "hyst": frozenset({"ebb", "ebbp", "ebbn", "ebbrb", "ebbprb", "ebbnrb", "angel"}),
    "solo": frozenset({"solo", "solo_small"}),
    # EVB, VTK Vanilla HD und VBR tragen Vanilla-Kleidung (Marc 13.12., 23.12.)
    "vanilla": frozenset({"vanilla", "vhd", "evb", "vbr"}),
    "femv": frozenset({"big", "small"}),
}
# Hosen und Röcke: für die Beine zählt nur der Po. EBB & Co. ändern nur die
# Brust -- ihre Beine sind die von Vanilla; die RB-Körper teilen den Po von RB.
_LEGS_VANILLA = frozenset({"vanilla", "vhd", "evb", "vbr", "ebb", "ebbp", "ebbn"})
_LEGS_RB = frozenset({"rb", "ebbrb", "ebbprb", "ebbnrb"})
_SIZES = frozenset({"big", "small"})
# Oberteile: für sie zählt nur die Brust -- ein RB-Körper hat die seines Gegenstücks.
# Kleider reichen über den Po und bleiben streng.
_TOP_PAIRS: tuple[frozenset[str], ...] = (
    frozenset({"ebb", "ebbrb"}), frozenset({"ebbp", "ebbprb"}), frozenset({"ebbn", "ebbnrb"}),
)
# Was ein Trennername wie „Kleidung – hyst“ meint (ohne RB: das muss in der Mod stehen)
_GROUP_WORDS: dict[str, frozenset[str]] = {
    "hyst": frozenset({"ebb", "ebbp", "ebbn"}),
    "all": frozenset(t for t in BODIES if not t.endswith("rb")),
    "alle": frozenset(t for t in BODIES if not t.endswith("rb")),
}

# Endung eines Mesh-Namens -> Körper (…_dress_w_ebbp.mesh, …_base_body.mesh)
MESH_ALIASES: dict[str, str] = {
    "base_body": "vanilla", "basebody": "vanilla", "vanilla": "vanilla", "vnl": "vanilla",
    "vhd": "vhd", "vanillahd": "vhd", "vanilla_hd": "vhd",
    "evb": "evb", "vbr": "vbr", "eve": "eve",
    "ebb": "ebb", "ebbp": "ebbp", "ebbrb": "ebbrb", "ebbprb": "ebbprb",
    "ebbn": "ebbn", "ebbnrb": "ebbnrb", "rb": "rb",
    "solo": "solo", "solo_og": "solo", "solo_small": "solo_small", "solosmall": "solo_small",
    "angel": "angel", "lush": "lush", "solush": "solush", "uv": "uv",
    "big": "big", "small": "small",
}

_PREFIX_ALIASES = frozenset(MESH_ALIASES) - {"angel", "eve", "uv", "rb", "lush", "vanilla",
                                              "big", "small"}

# Namensmuster, die genaueren zuerst: ein Treffer wird ausgeblendet, damit
# „EBBP“ nicht zusätzlich als „EBB“ zählt. "" = nur ausblenden („Vanilla Butt“
# ist ein Po-Zusatz, „Vanilla Clothes“ Spiel-Kleidung -- kein Vanilla-Körper).
_RB = r"(?:rb|big\s*b(?:utt|ooty))"
_NAME_PATTERNS: tuple[tuple[str, re.Pattern], ...] = tuple(
    (tag, re.compile(rx, re.I)) for tag, rx in (
        ("", r"vanilla\s*(?:butt|booty|cloth(?:es|ing)|outfits?|garments?)"),
        ("vbr", r"(?<![a-z])vbr(?![a-z])|vanilla\s*body\s*redux"),
        ("ebbprb", r"ebb\s*p\s*" + _RB),
        ("ebbnrb", r"ebb\s*n\s*" + _RB),
        ("ebbrb", r"ebb\s*" + _RB),
        ("ebbp", r"ebb\s*p(?![a-z])"),
        ("ebbn", r"ebb\s*n(?![a-z])"),
        ("ebb", r"ebb(?![a-z])"),
        # So nennen manche Modder EBB („Hyst Enhanced Big Breasts“, „Big Boobs“)
        ("ebbrb", r"(?<![a-z])(?:enhanced\s*)?big\s*(?:breasts?|boob(?:s|a|ies)?)\s*" + _RB + r"(?![a-z])"),
        ("ebb", r"(?<![a-z])(?:enhanced\s*)?big\s*(?:breasts?|boob(?:s|a|ies)?)(?![a-z])"),
        ("vhd", r"vanilla\s*hd|vtk\s*vanilla|(?<![a-z])vhd(?![a-z])"),
        ("vanilla", r"(?<![a-z])vanilla(?![a-z])"),
        ("evb", r"(?<![a-z])evb(?![a-z])"),
        ("eve", r"(?<![a-z])eve(?![a-z])"),
        ("solush", r"solush"),
        ("lush", r"(?<![a-z])lush(?![a-z])"),
        ("solo_small", r"solo\s*(?:body)?\s*-?\s*small"),
        ("solo", r"(?<![a-z])solo(?![a-z])"),
        ("small", r"(?<![a-z])small(?=\s*(?:or\s*big\s*)?body)"),
        ("big", r"(?<![a-z])big\s*body"),
        ("angel", r"(?<![a-z])angel(?![a-z])"),
        ("uv", r"(?<![a-z])uv(?![a-z])"),
        ("rb", r"(?<![a-z])(?:rb|big\s*b(?:utt|ooty))(?![a-z])"),
    ))

_EBBPN = re.compile(r"ebb\s*pn\s*(" + _RB + r")?(?![a-z])", re.I)
_N_OF = {"ebb": "ebbn", "ebbp": "ebbn", "ebbrb": "ebbnrb", "ebbprb": "ebbnrb"}

_BODY_TYPES = re.compile(r"bodyTypes\s*:\s*\[([^\]]*)\]", re.I)

SOURCE_ARCHIVE = "archive"      # im Archiv gefunden (WolvenKit)
SOURCE_NAME = "name"            # Archiv gelesen, nichts gefunden -> Archiv-/Download-Dateinamen
SOURCE_NAME_ONLY = "name_only"  # ohne WolvenKit -> nur Dateinamen und .xl
SOURCE_OWN = "own"              # nur der Name, den man der Mod gegeben hat (Archiv gelesen)
SOURCE_OWN_ONLY = "own_only"    # dito ohne WolvenKit
# Stand der Erkennungsregeln: wer mit älteren geprüft wurde, wird neu geprüft
# (2: Ordnername erst nach Archiv- und Download-Dateinamen)
# (3: EBBPN, „Big Boobs“ = EBB, EBBN-Zusätze mit EBB-Meshes)
SCAN_VERSION = "3"
SOURCE_MANUAL = "manual"        # von Hand gesetzt
SOURCE_GROUP = "group"          # nichts gefunden -> Name des Fachs (nur angezeigt, nie gespeichert)
SOURCE_PWA = "pwa"              # nur ein Spiel-Mesh ohne Körper: Vanilla, wenn Fach/Trenner nichts sagt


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
        # Körper vor dem Geschlecht: suit_ebb_w.mesh, suit_base_body_w.mesh
        if len(teile) >= 2 and teile[-1] == "w":
            teile = teile[:-1]
        if not teile:
            continue
        treffer = ""
        if len(teile) >= 2 and f"{teile[-2]}_{teile[-1]}" in MESH_ALIASES:
            treffer, rest = MESH_ALIASES[f"{teile[-2]}_{teile[-1]}"], teile[:-2]
        elif teile[-1] in MESH_ALIASES:
            treffer, rest = MESH_ALIASES[teile[-1]], teile[:-1]
        # Körper vorne: ebbp_top.mesh, solo_small_upper.mesh -- nur eindeutige
        # Namen (angel_wings, eve_…, rb_… sind oft keine Körper)
        elif len(teile) >= 3 and f"{teile[0]}_{teile[1]}" in _PREFIX_ALIASES:
            treffer, rest = MESH_ALIASES[f"{teile[0]}_{teile[1]}"], teile[2:]
        elif len(teile) >= 2 and teile[0] in _PREFIX_ALIASES:
            treffer, rest = MESH_ALIASES[teile[0]], teile[1:]
        # „big“/„small“ nur als Körper-Endung (…_w_big.mesh), nicht bag_big.mesh
        if treffer in _SIZES and not (len(teile) >= 3 and teile[-2] in ("w", "pwa")):
            treffer, rest = "", teile
        if treffer:
            gefunden.add(treffer)
            # skirt.mesh + skirt_rb.mesh ist meist dieselbe Mod mit/ohne Big Butt
            # -- dann ist skirt.mesh nicht sicher Vanilla
            if not treffer.endswith("rb"):
                # top_w_ebb.mesh gehört zu top_w.mesh (oben schon ohne „w“)
                if len(rest) >= 2 and rest[-1] == "w":
                    rest = rest[:-1]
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
        rest = _EBBPN.sub(lambda m: " ebbprb ebbnrb " if m.group(1) else " ebbp ebbn ", rest)
        for tag, rx in _NAME_PATTERNS:
            if rx.search(rest):
                if tag:
                    gefunden.add(tag)
                rest = rx.sub(" ", rest)
    return gefunden


def n_variants(tags: set[str], file_tags: set[str]) -> set[str]:
    """EBBN-Zusätze behalten oft die Mesh-Namen von EBB/EBBP (``…_ebb.mesh``) --
    nennt der Dateiname EBBN, passt die Mod auch auf EBBN."""
    return {n for t, n in _N_OF.items() if t in tags and n in file_tags}


def download_name(mod_dir: Path) -> str:
    """Name der heruntergeladenen Datei (ändert man nicht wie den Ordnernamen)."""
    meta = read_meta_ini(mod_dir)
    datei = meta.get("installationFile", "")
    # Neueste Datei nur, wenn sie die installierte ist
    if not datei and meta.get("fileid") and meta.get("fileid") == meta.get("newestFileId"):
        datei = meta.get("newestFileName", "")
    return Path(datei.replace("\\", "/")).stem if datei else ""


def name_conflict(name: str, tags: set[str], source: str) -> set[str]:
    """Körper, die der eigene Name der Mod nennt, obwohl die Mod nicht für sie
    gemacht ist (falsch abgelegt?). *tags*: worauf sie passt (bei Hosen nach
    der Hosen-Regel). Leer, wenn alles passt."""
    if source in (SOURCE_MANUAL, SOURCE_OWN, SOURCE_OWN_ONLY, SOURCE_GROUP) or not tags:
        return set()
    # Verwandt zählt in beide Richtungen: „RB“ bei EBB RB, „Vanilla“ bei EVB
    return {o for o in bodies_from_name(name)
            if not fits(o, tags) and not any(fits(t, {o}) for t in tags)}


def bodies_from_group(name: str) -> set[str]:
    """Körper aus dem Namen eines Fachs (= Trenner): „bekleidung - ebb - ebbp“,
    „hyst“ (EBB, EBBP, EBBN), „all“ (alle ohne RB)."""
    from anvil.core.mod_list_io import separator_label
    text = separator_label(name) if shared_mods.is_separator(name) else (name or "")
    gefunden = bodies_from_name(text)
    for wort in re.findall(r"[a-zäöü]+", text.lower()):
        gefunden |= _GROUP_WORDS.get(wort, frozenset())
    return gefunden


def effective(tags: set[str], source: str, group: str) -> tuple[set[str], str]:
    """In der Mod nichts gefunden: der Name ihres Fachs. Von Hand Gesetztes und
    noch nicht Geprüftes bleiben, wie sie sind."""
    if source == SOURCE_PWA:
        aus_fach = bodies_from_group(group)
        return (aus_fach, SOURCE_GROUP) if aus_fach else (tags, source)
    if tags or not source or source == SOURCE_MANUAL:
        return tags, source
    aus_fach = bodies_from_group(group)
    return (aus_fach, SOURCE_GROUP) if aus_fach else (tags, source)


def family_of(tag: str) -> str:
    """Familie eines Körpers ("" wenn unbekannt). Einzelne Körper sind ihre
    eigene Familie."""
    if not tag:
        return ""
    for fam, mitglieder in FAMILIES.items():
        if tag in mitglieder:
            return fam
    return tag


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

def _tags_from(roh: str) -> set[str]:
    """„*“ = jeder Körper, auch einer, den es erst später gibt."""
    if roh.strip() == "*":
        return set(BODIES)
    return {t.strip() for t in roh.split(",") if t.strip() in BODIES}


def read_cached(mod_dir: Path) -> tuple[set[str], str, str]:
    """(Körper, Quelle, Stand) aus der meta.ini -- leer, wenn noch nie geprüft."""
    meta = read_meta_ini(mod_dir)
    tags = _tags_from(meta.get("wardrobeBodies", ""))
    return tags, meta.get("wardrobeSource", ""), meta.get("wardrobeSig", "")


def write_cached(mod_dir: Path, tags: set[str], source: str, sig: str,
                 kind: str | None = None) -> None:
    """*kind*: Art aus der Prüfung (None: bleibt, wie sie ist)."""
    werte = {
        # Von Hand „Jeder Körper“: auch spätere Körper (ein Archiv nennt nur, was drin ist)
        "wardrobeBodies": ("*" if source == SOURCE_MANUAL and set(BODIES) <= set(tags)
                           else ",".join(t for t in BODIES if t in tags)),
        "wardrobeSource": source,
        "wardrobeSig": sig,
        "wardrobeScan": SCAN_VERSION,
    }
    if kind is not None or "wardrobeKind" not in read_meta_ini(mod_dir):
        werte["wardrobeKind"] = kind or ""
    write_meta_ini(mod_dir, werte)


def read_cached_kind(mod_dir: Path) -> tuple[set[str], str, str]:
    """(Körper, Quelle, Art) mit EINEM Lesen der meta.ini -- Art "" wenn unbekannt."""
    from anvil.core import wardrobe_kind as K
    meta = read_meta_ini(mod_dir)
    tags = _tags_from(meta.get("wardrobeBodies", ""))
    art = meta.get("wardrobeKind", "")
    return tags, meta.get("wardrobeSource", ""), art if art in K.KINDS else ""


def kind_of(mod_dir: Path, name: str) -> str:
    """Art einer Kleidung: aus der Prüfung, sonst schnell aus .yaml und Name."""
    from anvil.core import wardrobe_kind as K
    return read_cached_kind(mod_dir)[2] or K.detect(mod_dir, name)


def needs_scan(mod_dir: Path, wolvenkit: bool) -> bool:
    """Noch nie geprüft, Archive geändert, oder WolvenKit ist neu da."""
    _tags, quelle, sig = read_cached(mod_dir)
    if quelle == SOURCE_MANUAL:
        return False
    if not quelle or sig != signature(mod_dir):
        return True
    # Geprüft, bevor Anvil die Art kannte, oder mit älteren Regeln
    meta = read_meta_ini(mod_dir)
    if "wardrobeKind" not in meta or meta.get("wardrobeScan") != SCAN_VERSION:
        return True
    return wolvenkit and quelle in (SOURCE_NAME_ONLY, SOURCE_OWN_ONLY)


# ── Einstellungen (wardrobe.json) ────────────────────────────────────

def _path(profiles_dir: Path) -> Path:
    return profiles_dir / shared_mods.DEFAULT_PROFILE / WARDROBE_FILE


def _empty() -> dict:
    return {"separator": "", "groups": [], "mods": {}, "pins": {}, "profile_bodies": {},
            "choices": {}, "kinds": {}, "auto": [], "origin": {}, "addons": {}, "addon_none": []}


def load_settings(profiles_dir: Path) -> dict:
    """Inhalt der wardrobe.json -- kaputte Werte fallen weg. Jede Gruppe einer
    Mod steht in ``groups`` (Reihenfolge der Anzeige)."""
    ergebnis = _empty()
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
    sep = daten.get("separator")
    if isinstance(sep, str) and shared_mods.is_separator(sep):
        ergebnis["separator"] = sep
    gruppen = daten.get("groups")
    if isinstance(gruppen, list):
        for g in gruppen:
            if isinstance(g, str) and g and g not in ergebnis["groups"]:
                ergebnis["groups"].append(g)
    mods = daten.get("mods")
    if isinstance(mods, dict):
        for m, g in mods.items():
            if isinstance(m, str) and m and isinstance(g, str) and g:
                ergebnis["mods"][m] = g
                if g not in ergebnis["groups"]:
                    ergebnis["groups"].append(g)
    pins = daten.get("pins")
    if isinstance(pins, dict):
        for m, je in pins.items():
            if isinstance(m, str) and m in ergebnis["mods"] and isinstance(je, dict):
                gut = {p: v for p, v in je.items() if isinstance(p, str) and p
                       and p != shared_mods.DEFAULT_PROFILE and isinstance(v, bool)}
                if gut:
                    ergebnis["pins"][m] = gut
    pb = daten.get("profile_bodies")
    if isinstance(pb, dict):
        ergebnis["profile_bodies"] = {
            p: b for p, b in pb.items()
            if isinstance(p, str) and p and isinstance(b, str) and (b == "" or b in BODIES)}
    wahl = daten.get("choices")
    if isinstance(wahl, dict):
        for p, je_koerper in wahl.items():
            if not (isinstance(p, str) and p and isinstance(je_koerper, dict)):
                continue
            gut = {}
            for k, schalter in je_koerper.items():
                if isinstance(k, str) and k and isinstance(schalter, dict):
                    sauber = {m: v for m, v in schalter.items()
                              if isinstance(m, str) and m and isinstance(v, bool)}
                    if sauber:
                        gut[k] = sauber
            if gut:
                ergebnis["choices"][p] = gut
    from anvil.core.wardrobe_kind import KINDS
    arten = daten.get("kinds")
    if isinstance(arten, dict):
        for g, k in arten.items():
            if (isinstance(g, str) and g and k in KINDS
                    and k not in ergebnis["kinds"].values()):
                ergebnis["kinds"][g] = k
                if g not in ergebnis["groups"]:
                    ergebnis["groups"].append(g)
    auto = daten.get("auto")
    if isinstance(auto, list):
        ergebnis["auto"] = [m for m in dict.fromkeys(auto)
                            if isinstance(m, str) and m in ergebnis["mods"]]
    herkunft = daten.get("origin")
    if isinstance(herkunft, dict):
        ergebnis["origin"] = {m: t for m, t in herkunft.items()
                              if isinstance(m, str) and m in ergebnis["mods"]
                              and isinstance(t, str) and t}
    from anvil.core.wardrobe_addons import clean
    clean(ergebnis, daten.get("addons"), daten.get("addon_none"))
    return ergebnis


def save_settings(profiles_dir: Path, settings: dict) -> bool:
    datei = _path(profiles_dir)
    mods = dict(settings.get("mods", {}))
    benutzt = set(mods.values())
    inhalt = {
        "separator": settings.get("separator", ""),
        # Leere Gruppen fallen weg -- feste Fächer (mit Art) bleiben
        "groups": [g for g in settings.get("groups", [])
                   if g in benutzt or g in settings.get("kinds", {})],
        "mods": mods,
        "pins": {m: dict(je) for m, je in settings.get("pins", {}).items() if m in mods and je},
        "profile_bodies": dict(settings.get("profile_bodies", {})),
        "choices": {p: je for p, je in settings.get("choices", {}).items() if je},
        "kinds": dict(settings.get("kinds", {})),
        "auto": [m for m in settings.get("auto", []) if m in mods],
        "origin": {m: t for m, t in settings.get("origin", {}).items() if m in mods},
        "addons": {z: k for z, k in settings.get("addons", {}).items() if z in mods and k in mods},
        "addon_none": [m for m in settings.get("addon_none", []) if m in mods],
    }
    if datei.is_symlink():
        print(f"wardrobe: {datei} is a symlink, not written", file=sys.stderr)
        return False
    try:
        datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_name(datei.name + ".tmp")
        tmp.write_text(json.dumps(inhalt, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(datei)
    except OSError as exc:
        print(f"wardrobe: failed to write {datei}: {exc}", file=sys.stderr)
        return False
    return True


def rename_mod(profiles_dir: Path, old: str, new: str) -> None:
    s = load_settings(profiles_dir)
    geaendert = False
    if old in s["mods"]:
        s["mods"] = {(new if m == old else m): g for m, g in s["mods"].items()}
        if old in s["pins"]:
            s["pins"][new] = s["pins"].pop(old)
        s["auto"] = [new if m == old else m for m in s["auto"]]
        if old in s["origin"]:
            s["origin"][new] = s["origin"].pop(old)
        from anvil.core.wardrobe_addons import rename
        rename(s, old, new)
        geaendert = True
    if s["separator"] == old:
        s["separator"] = new
        geaendert = True
    for je_koerper in s["choices"].values():
        if old in je_koerper:
            je_koerper[new] = je_koerper.pop(old)
            geaendert = True
        for schalter in je_koerper.values():
            if old in schalter:
                schalter[new] = schalter.pop(old)
                geaendert = True
    if geaendert:
        save_settings(profiles_dir, s)


def remove_mod(profiles_dir: Path, name: str) -> None:
    s = load_settings(profiles_dir)
    geaendert = False
    if name in s["mods"]:
        take_out(s, [name])
        geaendert = True
    if s["separator"] == name:
        s["separator"] = ""
        geaendert = True
    for je_koerper in s["choices"].values():
        if je_koerper.pop(name, None) is not None:
            geaendert = True
        for schalter in je_koerper.values():
            if schalter.pop(name, None) is not None:
                geaendert = True
    if geaendert:
        save_settings(profiles_dir, s)


def rename_profile(profiles_dir: Path, old: str, new: str) -> None:
    s = load_settings(profiles_dir)
    geaendert = False
    if old in s["profile_bodies"]:
        s["profile_bodies"][new] = s["profile_bodies"].pop(old)
        geaendert = True
    if old in s["choices"]:
        s["choices"][new] = s["choices"].pop(old)
        geaendert = True
    for je in s["pins"].values():
        if old in je:
            je[new] = je.pop(old)
            geaendert = True
    if geaendert:
        save_settings(profiles_dir, s)


def remove_profile(profiles_dir: Path, name: str) -> None:
    s = load_settings(profiles_dir)
    geaendert = s["profile_bodies"].pop(name, None) is not None
    geaendert = s["choices"].pop(name, None) is not None or geaendert
    for je in s["pins"].values():
        if je.pop(name, None) is not None:
            geaendert = True
    if geaendert:
        save_settings(profiles_dir, s)


def add_mods(settings: dict, names, group: str) -> None:
    """*names* in die Gruppe *group* legen (neue Gruppe kommt ans Ende)."""
    if group not in settings["groups"]:
        settings["groups"].append(group)
    for n in names:
        settings["mods"].pop(n, None)    # ans Ende der Gruppe
        settings["mods"][n] = group


def take_out(settings: dict, names) -> None:
    raus = set(names)
    for n in raus:
        settings["mods"].pop(n, None)
        settings["pins"].pop(n, None)
        settings.get("origin", {}).pop(n, None)
    if "auto" in settings:
        settings["auto"] = [m for m in settings["auto"] if m not in raus]
    from anvil.core.wardrobe_addons import forget
    forget(settings, raus)


def ordered_mods(settings: dict) -> list[tuple[str, str]]:
    """(Gruppe, Mod) in der Reihenfolge der Gruppen, darin wie eingelegt."""
    rang = {g: i for i, g in enumerate(settings["groups"])}
    return sorted(((g, m) for m, g in settings["mods"].items()),
                  key=lambda gm: rang.get(gm[0], len(rang)))


def for_kind(tags: set[str], kind: str, name: str = "") -> set[str]:
    """Körper, auf die eine Kleidung dieser Art passt. Hosen und Röcke: nur der
    Po zählt -- Vanilla-Beine passen auf EBB & Co., RB auf alle RB-Körper.
    Oberteile (keine Kleider, *name*): nur die Brust -- EBB passt auf EBB RB.
    Schuhe: auf jeden Körper (die Körper behalten die Vanilla-Füße)."""
    from anvil.core.wardrobe_kind import FEET, LEGS, TOP, is_dress
    if kind == FEET:
        return set(BODIES)
    ergebnis = set(tags)
    if kind == TOP:
        if not is_dress(name):
            for paar in _TOP_PAIRS:
                if tags & paar:
                    ergebnis |= paar
        return ergebnis
    if kind != LEGS:
        return ergebnis
    if tags & _LEGS_VANILLA:
        ergebnis |= _LEGS_VANILLA
    if tags & _LEGS_RB:
        ergebnis |= _LEGS_RB
    return ergebnis


def hint_text(settings: dict, name: str) -> str:
    """Text, aus dem der Körper einer Kleidung zur Not kommt: der Name ihres
    eigenen Fachs -- in festen Fächern der Trenner, aus dem sie kam."""
    gruppe = settings["mods"].get(name, "")
    if gruppe in settings.get("kinds", {}):
        return settings.get("origin", {}).get(name, "")
    return gruppe


def meshes_from_xl(mod_dir: Path) -> list[str]:
    """Mesh-Pfade, die in den .xl einer Mod stehen (``patch``/``link``:
    ``…_rb.mesh -> …_ebbrb.mesh`` heißt: passt auch zu EBB RB)."""
    pfade: list[str] = []
    try:
        dateien = sorted(mod_dir.rglob("*.xl"))
    except OSError:
        return pfade
    for datei in dateien:
        try:
            text = datei.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        pfade += re.findall(r"[\w\\/.\-]+\.mesh\b", text)
    return pfade


# ── Wohin eine Kleidung gehört ───────────────────────────────────────

def targets(tags: set[str], known: bool, profile_bodies: dict,
            current: set[str], pins: dict[str, bool] | None = None) -> set[str]:
    """Profile, in denen die Kleidung liegen soll.

    *profile_bodies*: {Profil: Körper} oder {Profil: {Körper, …}} (ein Profil
    mit mehreren Körpern). Erkannt: alle Profile, von deren Körpern einer passt. Passt keins oder ist nichts
    erkannt: wo sie jetzt liegt. Ein Profil ohne Körper behält, was es hat
    (es bekommt nur nichts dazu). Von Hand Gesetztes (*pins*) gilt immer.
    Leer wird es nur, wenn *current* leer ist.
    """
    ziele: set[str] = set()
    if known and tags:
        ziele = {p for p, b in profile_bodies.items()
                 if p != shared_mods.DEFAULT_PROFILE and fits_any(b, tags) is True}
    if not ziele:
        ziele = set(current)
    else:
        ziele |= {p for p in current if not profile_bodies.get(p)}
    for p, an in (pins or {}).items():
        if p in profile_bodies or p in current:
            if an:
                ziele.add(p)
            else:
                ziele.discard(p)
    return ziele or set(current)


def normalize_order(order: list[str], separator: str, mods) -> list[str]:
    """Kleidung samt ihrem Trenner als Block ans Ende (niedrigste Priorität),
    in der Reihenfolge von *mods*."""
    da = set(order)
    block = [m for m in mods if m in da]
    raus = set(block) | {separator}
    rest = [n for n in order if n not in raus]
    return rest + ([separator] if separator else []) + block


def body_of_mod(mods_dir: Path, name: str) -> str:
    """Körper einer Körper-Mod: ihre .xl, ihr Name, sonst die Namen ihrer
    Archive ("" wenn unbekannt oder sie verschiedene Körper nennen)."""
    for tag in body_types_of(mods_dir / name):
        return tag
    tags = bodies_from_name(name)
    if not tags and len(aus := bodies_from_name(*(p.stem for p in archives_of(mods_dir / name)))) == 1:
        tags = aus
    return next((t for t in BODIES if t in tags), "")


def is_body_mod(name: str, get_archives) -> bool:
    """Liefert die Mod den Rumpf von V (weiblich)?"""
    from anvil.core.crash.order_rules import BODY_MESH
    archive = get_archives(name) or {}
    return any(BODY_MESH["f"] in h for h in archive.values())


def body_mods(mods_dir: Path, order: list[str], get_archives) -> list[tuple[str, str]]:
    """Alle Körper-Mods in *order* (an oder aus): [(Mod, Körper)]."""
    return [(n, body_of_mod(mods_dir, n)) for n in order if is_body_mod(n, get_archives)]


def detect_profile_body(mods_dir: Path, active_order: list[str], get_archives) -> str:
    """Körper eines Profils: die oberste eingeschaltete Mod, die den Körper
    liefert (ihre .xl, sonst ihr Name). Ohne Körper-Mod: keiner."""
    from anvil.core.crash.order_rules import BODY_MESH
    rumpf = BODY_MESH["f"]
    for name in active_order:
        archive = get_archives(name) or {}
        if not any(rumpf in h for h in archive.values()):
            continue
        if tag := body_of_mod(mods_dir, name):
            return tag
    return ""


def fits(body: str, tags: set[str]) -> bool | None:
    """True/False, None = unbekannt (kein Körper oder nichts erkannt)."""
    if not body or not tags:
        return None
    return body in tags or bool(tags & ALSO_FITS.get(body, frozenset()))


def unfitting(profile: str, body: str, clothing: dict[str, set[str]],
              pins: dict[str, dict[str, bool]], on: set[str] | None = None) -> list[str]:
    """Kleidung, die nicht zum Körper *body* passt -- ohne die von Hand „trotzdem
    in diesem Profil“ gesetzte. *clothing*: {Mod: Körper}. *on*: nur diese."""
    return sorted(n for n, tags in clothing.items()
                  if (on is None or n in on) and fits(body, tags) is False
                  and pins.get(n, {}).get(profile) is not True)


def fits_any(bodies, tags: set[str]) -> bool | None:
    """Wie ``fits`` für ein Profil mit einem oder mehreren Körpern."""
    menge = {bodies} if isinstance(bodies, str) else set(bodies or ())
    menge.discard("")
    if not menge or not tags:
        return None
    return any(fits(b, tags) for b in menge)


def family_conflict(have: set[str], new: str) -> str:
    """Familie, die *new* im Profil sperrt ("" = erlaubt)."""
    fam = family_of(new)
    if not fam:
        return ""
    for t in have:
        andere = family_of(t)
        if andere and andere != fam:
            return andere
    return ""


def is_wardrobe_candidate(name: str) -> bool:
    """Darf in den Kleiderschrank (keine Trenner)."""
    return not shared_mods.is_separator(name) and not is_subseparator(name)
