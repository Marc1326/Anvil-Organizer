"""CET-Befehle aus den Textdateien einer Mod (Cyberpunk 2077).

Viele Kleidungs-Mods legen eine ``.txt`` bei, in der steht, wie man die
Teile mit der CET-Konsole holt, meist ``Game.AddToInventory("Items.X", 1)``.
Manche Autoren listen nur die Item-Namen (``Items.X``) -- daraus wird hier
derselbe Befehl, damit man ihn direkt einfuegen kann.

Reines Python, kein Qt.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

_MAX_DATEI = 1024 * 1024
MAX_CODES = 300

# Game.Befehl( … ) -- auch mit einer Klammer-Ebene im Inneren; nicht MyGame.…
_BEFEHL = re.compile(r"(?<![\w.])Game\.[A-Za-z_][A-Za-z0-9_]*\s*\((?:[^()\n]|\([^()\n]*\))*\)")
# Ein Item-Name fuer sich (nicht Teil eines Namens, Befehls oder Pfads)
_ITEM = re.compile(r"(?<![\w.\"'/\\])Items\.[A-Za-z0-9_](?:[A-Za-z0-9_.\-]*[A-Za-z0-9_])?")
# AddToInventory mit Item -- egal welche (oder keine) Anfuehrungszeichen
_ADD = re.compile(r"AddToInventory\s*\(\s*[\"'“”‘’„]?\s*(Items\.[A-Za-z0-9_.\-]+?)\s*[\"'“”‘’]?\s*(?:,\s*(\d+)\s*)?\)")
# Dateiendungen: r6/tweaks/Items.yaml ist kein Item
_ENDUNGEN = {"yaml", "yml", "xl", "archive", "lua", "json", "txt", "reds", "ent", "mesh",
             "xbm", "mlmask", "mi", "app", "csv", "ini", "png", "dds", "tweak"}


def text_files(mod_path: str | Path) -> list[Path]:
    """Die ``.txt``-Dateien der Mod, sortiert, ohne zu grosse."""
    wurzel = Path(mod_path)
    if not wurzel.is_dir():
        return []
    dateien: list[Path] = []
    for ordner, _unter, namen in os.walk(wurzel):
        for name in namen:
            if not name.lower().endswith(".txt"):
                continue
            pfad = Path(ordner) / name
            try:
                if pfad.stat().st_size <= _MAX_DATEI:
                    dateien.append(pfad)
            except OSError:
                continue
    return sorted(dateien, key=lambda p: str(p.relative_to(wurzel)).lower())


def read_text(pfad: Path) -> str:
    daten = pfad.read_bytes()
    if daten.startswith((b"\xff\xfe", b"\xfe\xff")):
        return daten.decode("utf-16", errors="replace")
    return daten.decode("utf-8-sig", errors="replace")


def _ist_item(name: str) -> bool:
    return name.rsplit(".", 1)[-1].lower() not in _ENDUNGEN


def _befehl(item: str, anzahl: str | None = None) -> str:
    return f'Game.AddToInventory("{item}", {anzahl or 1})'


def find_codes(text: str) -> list[str]:
    """Die CET-Befehle in *text*, in Reihenfolge, ohne Doppelte."""
    codes: list[str] = []
    gesehen: set[str] = set()

    def merken(code: str) -> None:
        code = code.strip().rstrip(";").strip()
        if code and code not in gesehen:
            gesehen.add(code)
            codes.append(code)

    for zeile in text.splitlines():
        befehle = _BEFEHL.findall(zeile)
        for befehl in befehle:
            treffer = _ADD.search(befehl)
            if treffer:
                # Sauber neu gebaut -- auch ohne oder mit krummen Anfuehrungszeichen
                if _ist_item(treffer.group(1)):
                    merken(_befehl(treffer.group(1), treffer.group(2)))
                continue
            innen = befehl[befehl.index("(") + 1:-1].strip()
            # Leere Klammern (Game.GetPlayer()) und Platzhalter taugen nicht
            if innen and "<" not in innen:
                merken(befehl)
        if befehle:
            continue
        for item in _ITEM.findall(zeile):
            if _ist_item(item):
                merken(_befehl(item))
        if len(codes) >= MAX_CODES:
            break
    return codes[:MAX_CODES]
