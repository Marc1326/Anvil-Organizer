"""Kommt jede eingeschaltete Mod im Spiel an?

Advanced Crash Reporter schreibt bei jedem Spielstart ``mod-inventory.txt``:
was in den Mod-Ordnern des Spiels wirklich liegt, je Ordner nur die oberste
Ebene. Hier wird die Datei gelesen und mit den Dateien verglichen, die Anvil
zu jeder Mod kennt.

Aufbau eines Abschnitts::

    ==== archive/pc/mod (.archive)  (503)
         S:\\steamapps\\common\\Cyberpunk 2077\\archive\\pc\\mod

      000_scorpion_zenitex_armor_pads.archive          6819840  2026-12-07 16:20
      Anrui_SilverSixStore                             <DIR>    no mod files

Steht in Klammern eine Endung, listet der Abschnitt nur solche Dateien direkt
im Ordner. Archive bekommen beim Ausrollen einen Zaehler vor den Namen
(``267_NightShift.archive``, siehe ``pak_load_order_name``) -- nur in den
Ordnern und mit den Endungen, die das Spiel-Plugin dafuer nennt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

FILE_NAME = "mod-inventory.txt"
ACR_FOLDER = "bin/x64/plugins/AdvancedCrashReporter"

_CAPTURED = re.compile(r"^Captured:\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", re.MULTILINE)
_SECTION = re.compile(r"^==== (\S+?)(?: \(([^)]*)\))?\s+\((\d+)\)\s*$")
_ENTRY = re.compile(r"^  (\S.*?)\s{2,}(<DIR>|\d+)\s+(.*?)\s*$")
_NO_FILES = "no mod files"
# Zaehler, den Anvil beim Ausrollen vor Archivnamen setzt
_COUNTER = re.compile(r"^\d+_")
# Hoechstens so viele fehlende Dateien je Mod werden genannt
_EXAMPLES = 3


@dataclass
class Inventory:
    captured: float = 0.0
    # Ordner (klein, mit /) -> Endungen, die er listet (leer = alles)
    filters: dict[str, set[str]] = field(default_factory=dict)
    # Ordner -> Namen der obersten Ebene (klein)
    entries: dict[str, set[str]] = field(default_factory=dict)
    # Reste entfernter Mods: Ordner ohne Mod-Dateien, als "ordner/name"
    leftovers: list[str] = field(default_factory=list)


@dataclass
class Arrival:
    mod: str
    expected: int               # gepruefte Dateien/Ordner der Mod
    missing: list[str]          # Spielpfade, die das Spiel nicht gesehen hat

    @property
    def none_arrived(self) -> bool:
        return len(self.missing) == self.expected


def parse(text: str) -> Inventory | None:
    """None, wenn die Datei nicht wie eine Liste von ACR aussieht.

    Jeder Abschnitt nennt seine Zahl der Eintraege. Passt die nicht zu dem, was
    gelesen wurde, hat sich der Aufbau geaendert -- dann lieber gar keine Liste
    als lauter falsche „nicht angekommen“.
    """
    m = _CAPTURED.search(text)
    if not m or "==== " not in text:
        return None
    try:
        captured = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
    except ValueError:
        return None
    inv = Inventory(captured=captured)
    folder = ""
    counts: list[list[int]] = []   # je Abschnitt [angekuendigt, gelesen]
    for line in text.splitlines():
        sec = _SECTION.match(line)
        if line.startswith("====") and not sec:
            return None
        if sec:
            counts.append([int(sec.group(3)), 0])
            folder = sec.group(1).strip("/").lower()
            ext = (sec.group(2) or "").strip().lower()
            inv.entries.setdefault(folder, set())
            filt = inv.filters.setdefault(folder, set())
            if ext.startswith("."):
                filt.add(ext)
            continue
        if not folder:
            continue
        ent = _ENTRY.match(line)
        if not ent:
            continue
        counts[-1][1] += 1
        name = ent.group(1).lower()
        inv.entries[folder].add(name)
        if ent.group(3).lower() == _NO_FILES:
            inv.leftovers.append(f"{folder}/{ent.group(1)}")
    if not inv.entries or any(said != got for said, got in counts):
        return None
    return inv


def read(path: Path) -> Inventory | None:
    try:
        return parse(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None


def find(roots: list[Path]) -> Path | None:
    """Die juengste Liste in Spielordner oder Schreibschicht."""
    found = [p for p in (r / ACR_FOLDER / FILE_NAME for r in roots) if p.is_file()]
    if not found:
        return None
    return max(found, key=lambda p: p.stat().st_mtime)


def _expected(rel: str, inv: Inventory) -> tuple[str, str, str] | None:
    """(Ordner, Name der obersten Ebene klein, Spielpfad wie in der Mod), wenn ACR
    diese Datei auflisten wuerde."""
    path = rel.replace("\\", "/").strip("/")
    low = path.lower()
    folder = max((f for f in inv.entries if low.startswith(f + "/")), key=len, default="")
    if not folder:
        return None
    rest = low[len(folder) + 1:]
    top = rest.split("/", 1)[0]
    shown = path[:len(folder) + 1 + len(top)]
    filt = inv.filters.get(folder) or set()
    if filt:
        # nur Dateien direkt im Ordner mit passender Endung
        if "/" in rest or not any(top.endswith(e) for e in filt):
            return None
    return folder, top, shown


def _seen(folder: str, top: str, inv: Inventory, numbered: dict[str, set[str]]) -> bool:
    names = inv.entries.get(folder, set())
    if top in names:
        return True
    if not any(top.endswith(e) for e in numbered.get(folder, ())):
        return False
    return any(_COUNTER.sub("", n, count=1) == top for n in names if _COUNTER.match(n))


def numbering(dirs, extensions) -> dict[str, set[str]]:
    """Wo Anvil beim Ausrollen nummeriert (Angaben des Spiel-Plugins)."""
    exts = {str(e).lower() for e in extensions or ()}
    return {str(d).replace("\\", "/").strip("/").lower(): exts for d in dirs or ()}


def compare(inv: Inventory, mod_files: dict[str, list[str]], active,
            numbered: dict[str, set[str]] | None = None) -> list[Arrival]:
    """Eingeschaltete Mods, von denen das Spiel Dateien nicht gesehen hat.

    *numbered*: Ordner -> Endungen, denen Anvil einen Zaehler voranstellt.
    """
    numbered = numbered or {}
    out: list[Arrival] = []
    for mod in sorted(active):
        wanted: dict[tuple[str, str], str] = {}
        for rel in mod_files.get(mod, []):
            hit = _expected(rel, inv)
            if hit is not None:
                wanted.setdefault(hit[:2], hit[2])
        if not wanted:
            continue
        missing = sorted(p for key, p in wanted.items() if not _seen(*key, inv, numbered))
        if missing:
            out.append(Arrival(mod, len(wanted), missing))
    return out


def leftovers(inv: Inventory, mod_files: dict[str, list[str]], active) -> list[str]:
    """Ordner ohne Mod-Dateien, die keiner eingeschalteten Mod gehoeren.

    ACR zaehlt z. B. eine reine .json nicht als Mod-Datei -- so ein Ordner einer
    laufenden Mod ist kein Rest.
    """
    owned = {hit[:2] for mod in active for rel in mod_files.get(mod, [])
             if (hit := _expected(rel, inv)) is not None}
    out = []
    for entry in inv.leftovers:
        folder, _sep, name = entry.rpartition("/")
        if (folder.lower(), name.lower()) not in owned:
            out.append(entry)
    return out


def examples(arrival: Arrival) -> str:
    shown = ", ".join(arrival.missing[:_EXAMPLES])
    more = len(arrival.missing) - _EXAMPLES
    return f"{shown} (+{more})" if more > 0 else shown
