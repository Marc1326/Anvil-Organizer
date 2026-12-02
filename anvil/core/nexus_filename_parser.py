"""Extract Nexus Mod-ID from archive filenames."""

import re

_NEXUS_FILENAME_RE = re.compile(
    r'^(.+?)'              # Gruppe 1: Mod-Name (non-greedy)
    r'-(\d{2,})'           # Gruppe 2: Mod-ID (mind. 2-stellig, nach Bindestrich)
    r'(?:-[\d]+)*'         # optionale Versions-/File-ID-Segmente
    r'-(\d{9,11})'         # optionale Timestamp-Gruppe (9-11 Stellen)
    r'\.(?:zip|rar|7z)$',  # Dateiendung
    re.IGNORECASE
)


# Neuere Nexus-Downloads trennen mit Leerzeichen und haengen die Zeit
# im ISO-Format plus eine kurze Kennung an:
# "ACU - Character Customization 3850 4.1.8 2026-11-15T18-43Z Co8doeH8P.zip"
_ISO_ZEIT = r'\d{4}-\d{2}-\d{2}T\d{2}-\d{2}(?:-\d{2})?Z'
_ISO_ENDE = (_ISO_ZEIT + r'(?: [A-Za-z0-9_-]+)?'
             r'(?:_\d+| ?\(\d+\))?\.(?:zip|rar|7z)$')
# Drei Regeln, in dieser Reihenfolge:
# 1. Version aus einem Teil mit Ziffer oder v ("AK 203 204 1978 2 …" ist Mod 1978)
# 2. Version aus einem Wort ("Some Mod 12345 beta …"), aber nicht, wenn der Name
#    selbst auf eine Zahl endet ("AudioXL 33442 12 beta …")
# 3. Version aus mehreren Teilen ("AudioXL 33442 1.0 beta …") oder gar keine;
#    steckt darin noch eine Zahl mit 2+ Stellen, ist nichts eindeutig
_REGEL_EIN_TEIL = re.compile(
    r'^(?P<name>.+?) (?P<id>\d{2,}) (?P<version>[vV]?\d\S*) ' + _ISO_ENDE,
    re.IGNORECASE)
_REGEL_WORT = re.compile(
    r'^(?P<name>.+?) (?P<id>\d{2,}) (?P<version>[^\s\d]\S*) ' + _ISO_ENDE,
    re.IGNORECASE)
_REGEL_MEHRTEILIG = re.compile(
    r'^(?P<name>.+?) (?P<id>\d{2,})'
    r'(?: (?P<version>[vV]?\d\S*(?: \S+)*?))? ' + _ISO_ENDE,
    re.IGNORECASE)
_ZAHL_AM_ENDE_RE = re.compile(r' \d{2,}$')
_ISO_ZEIT_RE = re.compile(r' ' + _ISO_ZEIT)
_ID_VERSION_AM_ENDE_RE = re.compile(r'^(.+?) \d{2,}(?: [vV]?\d\S*)*$')


def parse_spaced_nexus_name(filename: str) -> tuple[str, int, str] | None:
    """(Name, Mod-ID, Version) aus einem Nexus-Namen mit Leerzeichen, sonst None."""
    def ergebnis(m):
        return m.group("name").strip(), int(m.group("id")), m.group("version") or ""

    m = _REGEL_EIN_TEIL.match(filename)
    if m:
        return ergebnis(m)
    m = _REGEL_WORT.match(filename)
    if m and not _ZAHL_AM_ENDE_RE.search(m.group("name")):
        return ergebnis(m)
    m = _REGEL_MEHRTEILIG.match(filename)
    if not m:
        return None
    teile = (m.group("version") or "").split(" ")
    if len(teile) > 1 and any(t.isdigit() and len(t) >= 2 for t in teile):
        # "AK 203 204 1978 2.0 beta", "Cyberpunk 2077 v2 Overhaul 12345 beta":
        # wo Name, ID und Version liegen, ist nicht eindeutig
        return None
    return ergebnis(m)


def spaced_nexus_mod_name(filename: str) -> str | None:
    """Mod-Name, wenn der Dateiname eine ISO-Zeit traegt, sonst None.

    Passt das volle Schema nicht, zaehlt der Teil vor der Zeit -- ohne
    ID und Version am Ende. So landet das Datum nie im Namen.
    """
    spaced = parse_spaced_nexus_name(filename)
    if spaced:
        return spaced[0]
    m = _ISO_ZEIT_RE.search(filename)
    if not m:
        return None
    vorne = filename[:m.start()].strip()
    rest = _ID_VERSION_AM_ENDE_RE.match(vorne)
    return (rest.group(1) if rest else vorne).strip() or None


def extract_nexus_mod_id(filename: str) -> int | None:
    """Versuche Nexus Mod-ID aus dem Dateinamen zu extrahieren.

    Nexus-Dateinamen: ModName-ModID-version[-extra]-timestamp.ext
    oder ModName ModID Version ISO-Zeit Kennung.ext
    Returns: Mod-ID als int, oder None wenn nicht erkennbar.
    """
    spaced = parse_spaced_nexus_name(filename)
    if spaced:
        return spaced[1]
    if _ISO_ZEIT_RE.search(filename):
        # Unbekannte Spielart des neuen Schemas: lieber keine ID als eine
        # aus dem Datum
        return None
    m = _NEXUS_FILENAME_RE.match(filename)
    if m:
        try:
            return int(m.group(2))
        except ValueError:
            pass

    # Fallback: Erste Zahlengruppe >= 2 Stellen zwischen Bindestrichen
    candidates = re.findall(r'-(\d{2,})-', filename)
    if candidates:
        try:
            return int(candidates[0])
        except ValueError:
            pass

    return None


# Name-ModID-Version-Zeitstempel, die Version mit Bindestrichen statt Punkten.
# Doppelt geladen haengen Browser "_1" oder " (1)" an.
_NEXUS_VERSION_RE = re.compile(
    r'^.+?-\d{2,}-((?:[0-9a-z]+-)*[0-9a-z]+)-\d{9,11}(?:_\d+| \(\d+\))?'
    r'\.(?:zip|rar|7z)$',
    re.IGNORECASE
)


def extract_nexus_version(filename: str) -> str:
    """Version aus einem Nexus-Dateinamen (``RED4ext-2380-1-31-1-17730.zip``
    → ``1.31.1``), sonst ``""``."""
    spaced = parse_spaced_nexus_name(filename)
    if spaced:
        return spaced[2]
    m = _NEXUS_VERSION_RE.match(filename)
    return m.group(1).replace("-", ".") if m else ""


_UPLOAD_ZEIT_RE = re.compile(r'-(\d{9,11})(?:_\d+| ?\(\d+\))?\.(?:zip|rar|7z)$', re.IGNORECASE)
_ISO_TEILE_RE = re.compile(r' (\d{4})-(\d{2})-(\d{2})T(\d{2})-(\d{2})(?:-(\d{2}))?Z')


def extract_upload_time(filename: str) -> int:
    """Hochladezeit der Datei aus einem Nexus-Namen (Unix-Sekunden, 0 = keine)."""
    from datetime import datetime, timezone
    m = _UPLOAD_ZEIT_RE.search(filename)
    if m:
        return int(m.group(1))
    m = _ISO_TEILE_RE.search(filename)
    if m:
        try:
            teile = [int(t) for t in m.groups(default="0")]
            return int(datetime(*teile, tzinfo=timezone.utc).timestamp())
        except ValueError:
            return 0
    return 0
