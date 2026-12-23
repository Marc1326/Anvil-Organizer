"""Was eine Mod im Spiel ersetzt oder schreibt (Cyberpunk) -- Grundlage für „Stören sich“.

Gezählt wird nur, was einen Wert *ersetzt*, nicht was etwas anhängt:
- Tweaks (``r6/tweaks/**.yaml``): ``Record.eigenschaft`` ohne ``!append`` & Co.
- Skripte (``.reds``): Funktionen mit ``@replaceMethod`` / ``@replaceGlobal``. Steht ``@if(ModuleExists(…))``
  davor, gilt die Funktion nur unter dieser Bedingung (``effective``).
- CET-Lua: ``TweakDB:SetFlat("Record.eigenschaft", …)``; mit Variable in der Mitte
  (``"Vendors." .. name .. ".itemStock"``) mit den Namen, die in derselben Datei stehen.
  ``CreateRecord``/``CloneRecord`` legen Neues an und ``Update`` schreibt nichts Eigenes -- zählen nicht.
- ``engine/config/**.ini``: ``[Abschnitt] Schlüssel``.

Dazu die Cyberware-Plätze (``…CW``): welchen Platz eine Mod für sich *nimmt* (eigener
``EquipmentArea``-Eintrag mit ``enumName`` eines Spiel-Platzes, z. B. ein Chassis auf ``FaceCW``)
und auf welche Plätze sie eigene Cyberware *legt* (``equipArea: EquipmentArea.X`` / Lua ``area = "X"``).

Ergebnisse stehen pro Mod im Zwischenspeicher und werden nur neu gelesen, wenn sich
die Dateien der Mod ändern.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

CACHE_FILE = "overlap_cache.json"
_VERSION = 10
_MAX_FILE = 4 * 1024 * 1024        # größere Dateien sind Daten, keine Regeln

# Tweak-Markierungen, die nichts ersetzen
_NON_REPLACE = ("!append", "!append-once", "!prepend", "!prepend-once", "!remove", "!merge")
_TOP = re.compile(r"^([A-Za-z_$][^\s:#]*)\s*:(.*)$")
_CHILD = re.compile(r"^(\s+)([A-Za-z_$][\w$.]*)\s*:(.*)$")
_FLOW_MAP = re.compile(r"\{([^}]*)\}")
# „@if(…)“ mit bis zu zwei Klammern darin, vor oder nach @replaceMethod
_IF = r"(?:@if\(((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)\)\s*)?"
_REPLACE_METHOD = re.compile(
    _IF + r"@replaceMethod\(\s*(\w+)\s*\)\s*" + _IF +
    r"(?:(?:public|private|protected|final|static|cb|native|quest|exec|const|unsafe)\s+)*func\s+(\w+)")
_REPLACE_GLOBAL = re.compile(
    _IF + r"@replaceGlobal\(\s*\)\s*" + _IF +
    r"(?:(?:public|private|protected|final|static|native|exec|const|unsafe)\s+)*func\s+(\w+)")
_MODULE = re.compile(r"^\s*module\s+([\w.]+)", re.M)
_COND_TOKEN = re.compile(r"""\s*(ModuleExists\(\s*"([^"]*)"\s*\)|&&|\|\||!|\(|\)|true\b|false\b)""")
_SET_FLAT = re.compile(r"TweakDB\s*:\s*SetFlat(?:NoUpdate)?\s*\(")
_LUA_STR = re.compile(r"""^\s*(?:"([^"]*)"|'([^']*)')\s*$""")
_LUA_IDENT = re.compile(r"^\s*[A-Za-z_][\w.\[\]]*\s*$")
# Tabellen-Schlüssel wie ["Price.BaseCyberwarePrice.value"] = 1050 (Werte, die per Variable geschrieben werden)
_LUA_TABLE_KEY = re.compile(r"""\[\s*["']([A-Z][\w]*\.[\w.]+)["']\s*\]\s*=""")
_LUA_NAME = re.compile(r"""["']([a-z][a-z0-9]*_[a-z0-9_]+)["']""")
_LUA_TABLE = re.compile(r"\{[^{}]*\}", re.S)
_LUA_BLOCK_COMMENT = re.compile(r"--\[(=*)\[.*?\]\1\]", re.S)
_C_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_INI_SECTION = re.compile(r"^\s*\[([^\]]+)\]")
_INI_KEY = re.compile(r"^\s*([A-Za-z_][\w.]*)\s*=")
# Cyberware-Plätze
_ENUM_NAME = re.compile(r"""^\s+enumName\s*:\s*['"]?(\w+CW)['"]?\s*$""")
_ENUM_FLAT = re.compile(r"""^(EquipmentArea\.\w+)\.enumName\s*:\s*['"]?(\w+CW)['"]?\s*$""")
_USE_TWEAK = re.compile(r"""['"]?equipArea['"]?\s*:\s*['"]?EquipmentArea\.(\w+CW)\b""")
# Lua: Tabellen-Eintrag „area = "FaceCW"“ oder SetFlat(…equipArea…, "EquipmentArea.FaceCW") -- bloßes Erwähnen
# (Vergleiche, Listen aller Plätze) zählt nicht
_USE_LUA_AREA = re.compile(r"""[{,]\s*area\s*=\s*["'](\w+CW)["']""")       # nur als Tabellen-Feld
_USE_LUA_FLAT = re.compile(r"""SetFlat\w*\s*\(\s*["'][^"']*\.equipArea["']\s*,\s*["']EquipmentArea\.(\w+CW)["']""")
_COMMENT = re.compile(r"\s#")


@dataclass
class Touch:
    """Was eine Mod ersetzt. Alle Mengen als sortierte Listen (für den Zwischenspeicher)."""
    tweaks: list[str] = field(default_factory=list)      # "Record.eigenschaft"
    methods: list[str] = field(default_factory=list)     # "Klasse.funktion"
    lua: list[str] = field(default_factory=list)         # "Record.eigenschaft" per SetFlat
    ini: list[str] = field(default_factory=list)         # "Abschnitt|Schlüssel"
    claims: list[str] = field(default_factory=list)      # Cyberware-Platz, den die Mod für sich nimmt
    uses: list[str] = field(default_factory=list)        # Cyberware-Plätze, auf die sie eigene Teile legt
    slot_records: list[str] = field(default_factory=list)  # "Platz|Record" -- woher ein belegter Platz kommt
    slot_lua: list[str] = field(default_factory=list)    # "Platz|Datei" (CET-Lua, Pfad in der Mod)
    lua_files: list[str] = field(default_factory=list)   # alle CET-Lua-Dateien (gleicher Pfad ersetzt die Datei)
    guarded: list[str] = field(default_factory=list)     # "Klasse.funktion|Bedingung" -- gilt nur unter @if
    modules: list[str] = field(default_factory=list)     # Skript-Module, die die Mod mitbringt
    values: dict[str, str] = field(default_factory=dict)  # geschriebener Wert je Tweak, nur wenn er sicher lesbar ist

    def empty(self) -> bool:
        return not (self.tweaks or self.methods or self.guarded or self.lua or self.ini or self.claims or self.uses)


# ── Tweaks ────────────────────────────────────────────────────────────

def _flow_map(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in text.split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip()] = v.strip().strip("'\"")
    return out


def _is_marker(value: str) -> bool:
    v = value.strip()
    return any(v == m or v.startswith(m + " ") for m in _NON_REPLACE)


def _expand(name: str, instances: list[dict[str, str]]) -> list[str]:
    if "$(" not in name:
        return [name]
    out = []
    for inst in instances:
        n = name
        for k, v in inst.items():
            n = n.replace(f"$({k})", v)
        if "$(" not in n:
            out.append(n)
    return out


def _appending_anchors(lines: list[str]) -> set[str]:
    """Anker (``&name``), deren Inhalt nur anhängt: ``&x !append-once`` oder eine Liste mit ``- !append …``."""
    out: set[str] = set()
    for i, line in enumerate(lines):
        for m in re.finditer(r"&([\w-]+)", line):
            after = line[m.end():].split(" #")[0].strip()
            if not after:
                after = next((ln.strip() for ln in lines[i + 1:] if ln.strip() and not ln.lstrip().startswith("#")), "")
                after = after[1:].strip() if after.startswith("-") else after
            if _is_marker(after):
                out.add(m.group(1))
    return out


def _plain(value: str) -> str:
    """Einfacher Wert in einheitlicher Schreibweise; "" wenn er nicht sicher vergleichbar ist
    (Anker, Platzhalter, mehrzeilig, Untereinträge)."""
    v = " ".join(value.split())
    if not v or v[0] in "&*!|>{" or "$" in v or v.count("[") != v.count("]"):
        return ""
    if v[0] == "[":
        if v[-1] != "]" or v.count("[") != 1:
            return ""
        items = [_plain(x) for x in v[1:-1].split(",") if x.strip()]
        return "[" + ",".join(items) + "]" if all(items) else ""
    if v[0] in "'\"":
        # Text in Anführungszeichen: nur ganz und ohne Zeichen, die sonst eine Bedeutung haben
        inner = v[1:-1]
        return inner if len(v) > 2 and v[-1] == v[0] and not any(c in "'\"[],#\\" for c in inner) else ""
    return v


def _plain_list(below: list[str]) -> str:
    """Wie ``_plain`` für eine Liste aus Zeilen „- Wert“."""
    rows = [b.split(" #")[0].strip() for b in below if not b.startswith("#")]
    items = [_plain(r[1:]) if r.startswith("-") else "" for r in rows]
    if not items or any(not x or ":" in x or x[0] == "[" for x in items):
        return ""
    return "[" + ",".join(items) + "]"


def parse_tweak(text: str) -> set[str]:
    """Ersetzte Werte einer TweakXL-YAML als ``Record.eigenschaft``."""
    return set(parse_tweak_values(text))


def parse_tweak_values(text: str) -> dict[str, str]:
    """Wie ``parse_tweak``, dazu der geschriebene Wert ("" = nicht sicher lesbar)."""
    lines = [ln.rstrip() for ln in text.splitlines()]
    out: dict[str, str] = {}

    def put(key: str, value: str = "") -> None:
        out[key] = value if out.get(key, value) == value else ""     # zweimal verschieden: offen

    appending = _appending_anchors(lines)
    anchors: dict[str, list[dict[str, str]]] = {}
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        m = _TOP.match(line)
        if not m or line.lstrip().startswith("#"):
            i += 1
            continue
        name, rest = m.group(1), m.group(2).split(" #")[0].strip()
        i += 1
        nxt = next((ln.strip() for ln in lines[i:] if ln.strip() and not ln.lstrip().startswith("#")), "")
        anchor_only = rest.startswith("&") and len(rest.split()) == 1
        if (not rest or anchor_only) and nxt.startswith("-") and lines[i:] and "." in name and not name.startswith("$"):
            # flache Liste „Record.eigenschaft:“ mit „- …“ darunter ersetzt die ganze Liste
            if not _is_marker(nxt[1:]):
                put(name)
            while i < n and (lines[i].strip() == "" or lines[i][:1].isspace() or lines[i].lstrip().startswith("-")):
                i += 1
            continue
        if "${" in name:
            # ${…}: Fassungen neuer Gegenstände (Farben o. Ä.) -- eigene Einträge der Mod, nie fremde
            while i < n and (lines[i].strip() == "" or lines[i][:1].isspace()):
                i += 1
            continue
        if rest.startswith("&") and len(rest.split(None, 1)) == 2:
            rest = rest.split(None, 1)[1]         # „Record.eigenschaft: &anker Wert“
        elif rest.startswith("*") and name.count(".") >= 2:
            # „Record.eigenschaft: *anker“ ersetzt den Wert -- außer der Anker hängt nur an (!append …)
            if rest[1:].strip() not in appending:
                put(name)
            continue
        if rest and not rest.startswith(("&", "*")):
            # flache Zuweisung „Record.eigenschaft: Wert“
            if not _is_marker(rest) and "." in name and not name.startswith("$"):
                more = i < n and lines[i][:1].isspace() and not lines[i].lstrip().startswith("#")
                put(name, "" if more else _plain(rest))
            continue
        props: list[tuple[str, str]] = []
        base = ""
        instances: list[dict[str, str]] = []
        indent = None
        while i < n:
            cur = lines[i]
            if cur.strip() == "" or cur.lstrip().startswith("#"):
                i += 1
                continue
            if not cur[:1].isspace():
                break
            cm = _CHILD.match(cur)
            if cm is None or (indent is not None and len(cm.group(1)) > indent):
                i += 1
                continue
            if indent is None:
                indent = len(cm.group(1))
            if len(cm.group(1)) != indent:
                i += 1
                continue
            prop, value = cm.group(2), cm.group(3).split(" #")[0].strip()
            i += 1
            # die ersten Zeilen darunter entscheiden über Liste mit !append
            below: list[str] = []
            while i < n and (lines[i].strip() == "" or len(lines[i]) - len(lines[i].lstrip()) > indent):
                if lines[i].strip():
                    below.append(lines[i].strip())
                i += 1
            if prop == "$instances":
                anchor = ""
                if value.startswith("*"):
                    instances = list(anchors.get(value[1:].strip(), []))
                    continue
                if value.startswith("&"):
                    anchor = value[1:].split()[0]
                for b in below:
                    fm = _FLOW_MAP.search(b)
                    if b.startswith("-") and fm:
                        instances.append(_flow_map(fm.group(1)))
                    elif b.startswith("- ") and ":" in b:
                        instances.append(_flow_map(b[2:]))
                    elif instances and ":" in b and not b.startswith("-"):
                        instances[-1].update(_flow_map(b))
                if anchor:
                    anchors[anchor] = list(instances)
                continue
            if prop.startswith("$"):
                if prop == "$base":
                    base = _plain(value) or "?"
                continue
            if value.startswith("*") and value[1:].strip() in appending:
                continue
            if value.startswith("&"):
                value = value.split(None, 1)[1] if len(value.split(None, 1)) == 2 else ""   # Anker weg
            if _is_marker(value) or (not value and below and _is_marker(below[0].lstrip("- ").strip())):
                continue
            props.append((prop, _plain_list(below) if below and not value else "" if below else _plain(value)))
        for rec in _expand(name, instances):
            for p, value in props:
                # Vorlage mit vergleichen: gleicher Wert auf anderer Vorlage ist nicht dasselbe
                put(f"{rec}.{p}", "" if base == "?" or not value else f"{base}|{value}" if base else value)
    return out


# ── Skripte ───────────────────────────────────────────────────────────

def _strip_line_comments(text: str, marker: str) -> str:
    """Schneidet Zeilen-Kommentare ab, aber nicht innerhalb von Anführungszeichen."""
    out = []
    for line in text.splitlines():
        quote = ""
        cut = len(line)
        for j, c in enumerate(line):
            if quote:
                if c == quote and line[j - 1:j] != "\\":
                    quote = ""
            elif c in "\"'":
                quote = c
            elif line.startswith(marker, j):
                cut = j
                break
        out.append(line[:cut])
    return "\n".join(out)


def parse_reds_full(text: str) -> tuple[set[str], set[str], set[str]]:
    """(immer ersetzte Funktionen, „Funktion|Bedingung“, Module der Datei)."""
    text = _strip_line_comments(_C_BLOCK_COMMENT.sub("", text), "//")
    always: set[str] = set()
    guarded: set[str] = set()
    hits = [(f"{c}.{f}", i, j) for i, c, j, f in _REPLACE_METHOD.findall(text)]
    hits += [(f"global.{f}", i, j) for i, j, f in _REPLACE_GLOBAL.findall(text)]
    for spot, before, after in hits:
        cond = " && ".join(f"({' '.join(c.split())})" for c in (before, after) if c.strip())
        if cond:
            guarded.add(f"{spot}|{cond}")
        else:
            always.add(spot)
    return always, guarded, set(_MODULE.findall(text))


def parse_reds(text: str) -> set[str]:
    return parse_reds_full(text)[0]


def condition_off(cond: str, modules: set[str]) -> bool:
    """Ist die ``@if``-Bedingung sicher falsch? *modules*: Module der eingeschalteten Mods.
    Ein unbekanntes Modul kann aus einem Framework kommen -- dann bleibt es offen (nicht sicher falsch)."""
    tokens: list[tuple[str, str]] = []
    i = 0
    cond = cond.strip()
    while i < len(cond):
        m = _COND_TOKEN.match(cond, i)
        if m is None:
            return False        # unbekannte Schreibweise: lieber melden
        tokens.append((m.group(1), m.group(2) or ""))
        i = m.end()
    pos = 0

    def peek() -> str:
        return tokens[pos][0] if pos < len(tokens) else ""

    def atom():
        nonlocal pos
        if pos >= len(tokens):
            raise ValueError(cond)
        tok, name = tokens[pos]
        pos += 1
        if tok == "!":
            v = atom()
            return None if v is None else not v
        if tok == "(":
            v = either()
            if peek() != ")":
                raise ValueError(cond)
            pos += 1
            return v
        if tok in ("true", "false"):
            return tok == "true"
        if tok.startswith("ModuleExists"):
            return True if name in modules else None
        raise ValueError(cond)

    def both():
        nonlocal pos
        v = atom()
        while peek() == "&&":
            pos += 1
            w = atom()
            v = False if v is False or w is False else None if v is None or w is None else True
        return v

    def either():
        nonlocal pos
        v = both()
        while peek() == "||":
            pos += 1
            w = both()
            v = True if v is True or w is True else None if v is None or w is None else False
        return v

    try:
        result = either()
    except ValueError:
        return False
    return pos == len(tokens) and result is False


def effective(touch: dict[str, Touch]) -> dict[str, Touch]:
    """Bedingte Funktionen auflösen: Eine Mod, die mit ``@if(!ModuleExists("X"))`` Platz macht,
    ersetzt die Stelle nicht, wenn X mit an ist. *touch*: alle eingeschalteten Mods."""
    if not any(t.guarded for t in touch.values()):
        return touch
    modules = {m for t in touch.values() for m in t.modules}
    out = {}
    for name, t in touch.items():
        if t.guarded:
            live = {g.split("|", 1)[0] for g in t.guarded if not condition_off(g.split("|", 1)[1], modules)}
            t = replace(t, methods=sorted(set(t.methods) | live), guarded=[])
        out[name] = t
    return out


# ── Lua ───────────────────────────────────────────────────────────────

def _first_arg(text: str, start: int) -> str:
    depth, i = 0, start
    quote = ""
    while i < len(text):
        c = text[i]
        if quote:
            if c == quote:
                quote = ""
        elif c in "\"'":
            quote = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0:
                return text[start:i]
            depth -= 1
        elif c == "," and depth == 0:
            return text[start:i]
        i += 1
    return ""


def parse_lua(text: str) -> tuple[set[str], set[str], bool]:
    """(geschriebene Werte, Tabellen-Schlüssel, schreibt per Variable)."""
    text = _strip_line_comments(_LUA_BLOCK_COMMENT.sub("", text), "--")
    exact: set[str] = set()
    wild: set[tuple[str, str]] = set()
    by_variable = False
    for m in _SET_FLAT.finditer(text):
        parts = _first_arg(text, m.end()).split("..")
        if len(parts) == 1 and _LUA_IDENT.match(parts[0]):
            by_variable = True
        lits = []
        for p in parts:
            s = _LUA_STR.match(p)
            if s:
                lits.append(s.group(1) if s.group(1) is not None else s.group(2))
            elif _LUA_IDENT.match(p):
                lits.append(None)
            else:
                lits = []
                break
        if not lits:
            continue
        if all(x is not None for x in lits):
            key = "".join(lits)
            if key.count(".") >= 2:
                exact.add(key)
        elif len(lits) == 3 and lits[0] and lits[2] and lits[1] is None:
            # "Vendors." .. name .. ".itemStock" -- Anfang mit Namensraum, Ende mit Eigenschaft
            if lits[0].endswith(".") and lits[2].startswith(".") and len(lits[2]) > 1:
                wild.add((lits[0], lits[2]))
    table = {k for k in _LUA_TABLE_KEY.findall(text) if k.count(".") >= 2}
    if wild:
        # Muster nur mit Namen aus Listen derselben Datei wie { "hey_spr_ripperdoc_01", … } --
        # sonst passte „Vendors.*.itemStock“ auf jeden Laden jeder Mod
        names = {n for tbl in _LUA_TABLE.findall(text) for n in _LUA_NAME.findall(tbl)}
        exact |= {f"{pre}{n}{end}" for pre, end in wild for n in names}
    return exact, table, by_variable


# ── ini ───────────────────────────────────────────────────────────────

def parse_ini(text: str) -> set[str]:
    """``Abschnitt|Schlüssel`` -- das Spiel liest alle ini-Dateien zusammen, der Dateiname zählt nicht."""
    out: set[str] = set()
    section = ""
    for line in text.splitlines():
        if line.lstrip().startswith((";", "#")):
            continue
        s = _INI_SECTION.match(line)
        if s:
            section = s.group(1).strip()
            continue
        k = _INI_KEY.match(line)
        if k and section:
            out.add(f"{section}|{k.group(1)}")
    return out


# ── Cyberware-Plätze ─────────────────────────────────────────────────

def parse_slots_tweak(text: str) -> tuple[set[str], set[str]]:
    """(genommene Plätze, belegte Plätze als ``Platz|Record``) einer TweakXL-YAML.

    Genommen: ein *eigener* ``EquipmentArea.<Name>`` mit ``enumName: XxxCW`` -- der Spiel-Eintrag
    ``EquipmentArea.FaceCW`` selbst zählt nicht, nur ein fremder Name auf diesem Platz."""
    claims: set[str] = set()
    uses: set[str] = set()
    record = ""
    for raw in text.splitlines():
        if raw.lstrip().startswith("#"):
            continue
        line = _COMMENT.split(raw)[0].rstrip()
        top = _TOP.match(line)
        if top:
            record = top.group(1)
            if record.endswith(".equipArea"):
                record = record.removesuffix(".equipArea")
            flat = _ENUM_FLAT.match(line)
            if flat and flat.group(1).split(".")[-1] != flat.group(2):
                claims.add(flat.group(2))
        else:
            em = _ENUM_NAME.match(line)
            if em and record.startswith("EquipmentArea.") and "${" not in record \
                    and record.split(".")[-1] != em.group(1):
                claims.add(em.group(1))
        uses.update(f"{slot}|{record}" for slot in _USE_TWEAK.findall(line))
    return claims, uses


def parse_slots_lua(text: str) -> set[str]:
    """Plätze, auf die ein CET-Skript eigene Teile legt."""
    text = _strip_line_comments(_LUA_BLOCK_COMMENT.sub("", text), "--")
    return set(_USE_LUA_AREA.findall(text)) | set(_USE_LUA_FLAT.findall(text))


# ── Mod lesen ─────────────────────────────────────────────────────────

def _relevant(rel: str) -> str:
    low = rel.lower().replace("\\", "/")
    if low.endswith((".yaml", ".yml")) and "r6/tweaks/" in low:
        return "tweak"
    if low.endswith(".reds"):
        return "reds"
    if low.endswith(".lua") and "cyber_engine_tweaks/mods/" in low:
        return "lua"
    if low.endswith(".ini") and low.startswith("engine/config/"):
        return "ini"
    return ""


def _files(mod_dir: Path) -> list[tuple[Path, str, str]]:
    out = []
    for root, _dirs, names in os.walk(mod_dir):
        for nm in names:
            p = Path(root) / nm
            rel = p.relative_to(mod_dir).as_posix()
            kind = _relevant(rel)
            if kind:
                out.append((p, rel, kind))
    return out


def signature(files: list[tuple[Path, str, str]]) -> str:
    parts = []
    for p, rel, _k in sorted(files, key=lambda x: x[1]):
        try:
            st = p.stat()
        except OSError:
            continue
        parts.append(f"{rel}:{st.st_size}:{int(st.st_mtime)}")
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16] + f"-{len(parts)}"


def scan_files(files: list[tuple[Path, str, str]]) -> Touch:
    tweaks: dict[str, str] = {}
    methods: set[str] = set()
    lua: set[str] = set()
    ini: set[str] = set()
    table: set[str] = set()
    claims: set[str] = set()
    slot_records: set[str] = set()
    slot_lua: set[str] = set()
    lua_files: set[str] = set()
    guarded: set[str] = set()
    modules: set[str] = set()
    by_variable = False
    for p, rel, kind in files:
        try:
            if p.stat().st_size > _MAX_FILE:
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if kind == "tweak":
            for key, value in parse_tweak_values(text).items():
                tweaks[key] = value if tweaks.get(key, value) == value else ""
            c, u = parse_slots_tweak(text)
            claims |= c
            slot_records |= u
        elif kind == "reds":
            always, cond, mods = parse_reds_full(text)
            methods |= always
            guarded |= cond
            modules |= mods
        elif kind == "lua":
            e, tk, bv = parse_lua(text)
            lua |= e
            table |= tk
            by_variable = by_variable or bv
            lua_files.add(rel)
            slot_lua |= {f"{slot}|{rel}" for slot in parse_slots_lua(text)}
        elif kind == "ini":
            ini |= parse_ini(text)
    if by_variable:
        # die Mod schreibt Werte aus Tabellen -- deren Schlüssel sind die geschriebenen Stellen
        lua |= table
    # eigene Teile auf dem selbst genommenen Platz sind kein Belegen
    slot_records = {x for x in slot_records if x.split("|", 1)[0] not in claims}
    slot_lua = {x for x in slot_lua if x.split("|", 1)[0] not in claims}
    uses = {x.split("|", 1)[0] for x in slot_records | slot_lua}
    return Touch(sorted(tweaks), sorted(methods), sorted(lua), sorted(ini), sorted(claims), sorted(uses),
                 sorted(slot_records), sorted(slot_lua), sorted(lua_files), sorted(guarded), sorted(modules),
                 {k: v for k, v in sorted(tweaks.items()) if v})


def scan_mod(mod_dir: Path) -> Touch:
    return scan_files(_files(mod_dir))


def load_cache(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("v") != _VERSION or not isinstance(data.get("mods"), dict):
        return {}
    return data["mods"]


def save_cache(path: Path, mods: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # eigener Name je Aufruf: zwei Auswertungen gleichzeitig dürfen sich nicht zerschneiden
        tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps({"v": _VERSION, "mods": mods}), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except (OSError, NameError):
            pass


def touches(mods_dir: Path, names: list[str], cache_path: Path | None, stop=lambda: False) -> dict[str, Touch]:
    """Touch pro Mod; liest nur Mods neu, deren Dateien sich geändert haben."""
    cache = load_cache(cache_path) if cache_path is not None else {}
    out: dict[str, Touch] = {}
    changed = False
    for name in names:
        if stop():
            break
        files = _files(mods_dir / name)
        sig = signature(files)
        hit = cache.get(name)
        if isinstance(hit, dict) and hit.get("sig") == sig and isinstance(hit.get("t"), dict):
            try:
                out[name] = Touch(**hit["t"])
                continue
            except TypeError:
                pass
        t = scan_files(files)
        out[name] = t
        cache[name] = {"sig": sig, "t": asdict(t)}
        changed = True
    else:
        # gelöschte Mods fliegen raus, damit der Speicher nicht endlos wächst
        gone = [k for k in cache if not (mods_dir / k).is_dir()]
        for k in gone:
            del cache[k]
        changed = changed or bool(gone)
    if changed and cache_path is not None:
        save_cache(cache_path, cache)
    return out


def cached(cache_path: Path, names: list[str]) -> dict[str, Touch]:
    """Nur aus dem Zwischenspeicher (für schnelle Prüfungen im Hauptfenster)."""
    cache = load_cache(cache_path)
    out = {}
    for name in names:
        hit = cache.get(name)
        if isinstance(hit, dict) and isinstance(hit.get("t"), dict):
            try:
                out[name] = Touch(**hit["t"])
            except TypeError:
                continue
    return out
