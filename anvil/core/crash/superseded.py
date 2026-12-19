"""Was steht auf Nexus über eine Mod? „Ersetzt durch …“, „verträgt sich nicht mit …“ und ihre
Voraussetzungen -- aus Beschreibung und Voraussetzungs-Liste, das Ergebnis wird gemerkt.

Eine Abfrage fragt bis zu 50 Mods auf einmal ab (öffentliche Nexus-GraphQL-Schnittstelle, braucht
keinen Schlüssel und kein Konto). Gemerkt wird je Mod-Version; ohne neue Version wird eine Mod
höchstens alle ``MAX_AGE`` Sekunden neu gefragt (Autoren ändern die Beschreibung auch ohne neue
Fassung). Mods, die Nexus nicht (mehr) kennt, werden ebenfalls gemerkt.
"""

from __future__ import annotations

import html
import http.client
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from anvil.core.nexus_requirements import ENDPOINT  # dieselbe öffentliche Schnittstelle
from anvil.version import APP_VERSION

CACHE_FILE = "nexus_replaced.json"
MAX_AGE = 7 * 24 * 3600
BATCH = 50
MAX_REQUESTS = 10           # pro Auswertung -- der Rest kommt beim nächsten Mal

_QUERY = """
query($ids: [CompositeDomainWithIdInput!]!) {
  legacyModsByDomain(ids: $ids, count: 50) {
    nodes { modId description modRequirements { nexusRequirements { nodes { modId } } } }
  }
}
"""

# Sätze, mit denen Autoren eine Mod für ersetzt erklären. Die Verweise stehen im selben Satz
# oder in der Liste direkt unter einer Überschrift mit Doppelpunkt.
# Es muss um die Mod selbst gehen und das Verb direkt folgen: „This mod has effectively been superseded“.
# Nicht: „the socks of this mod are now obsolete“, „This mod replaces the deprecated …“.
_REPLACED = re.compile(
    r"(?i)\bthis (mod|file|project|version|plugin)\s+((is|was|has|have|had|been|now|effectively|officially|"
    r"basically|also|completely|fully|long|since|being)\s+)*(superseded|replaced|obsolete|deprecated|discontinued)\b")
_INCOMPATIBLE = re.compile(r"(?i)(incompatib|not compatible|conflicts? with|use one or the other)")
# direkt davor verneint oder als behoben beschrieben: „no conflicts with“, „fixes the incompatibility“
_NOT_INCOMPATIBLE = re.compile(
    r"(?i)\b(no|not|never|without|longer|fix\w*|resolv\w*|solv\w*|address\w*|remov\w*)\W+(\w+\W+){0,1}$")
_SPLIT = re.compile(r"(?i)<br\s*/?>|\n|\[\*\]|\[/\*\]")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
# „Not compatible with X; however, I recommend Y“ -- Y gehört nicht dazu
_CLAUSE = re.compile(r"(?i);|\bhowever\b|\bbut\b|\binstead\b")
_TAG = re.compile(r"\[/?[a-z*]+[^\]]*\]", re.IGNORECASE)
_URL = re.compile(r"\[url=[^\]]*\].*?\[/url\]", re.IGNORECASE | re.S)
_OTHER_HEADING = re.compile(r"(?i)compatib|recommend|requir|optional|thank|credit|support|works with")
_ENTRY_VERSION = 8


def _links(segment: str, domain: str, own_id: int) -> list[int]:
    link = re.compile(rf"nexusmods\.com/{re.escape(domain)}/mods/(\d+)", re.IGNORECASE)
    return list(dict.fromkeys(n for n in (int(x) for x in link.findall(segment)) if n != own_id))


def _list_below(parts: list[str], start: int, domain: str, own_id: int) -> list[int]:
    """Verweise aus der Liste unter einer Überschrift -- nur Zeilen, die fast nur ein Verweis sind."""
    out: list[int] = []
    for seg in parts[start:]:
        found = _links(seg, domain, own_id)
        rest = _TAG.sub("", _URL.sub("", seg)).strip(" -–:,.\t")
        if _OTHER_HEADING.search(rest):
            break                                 # „Compatible with …“, „Recommended:“ -- neue Liste
        if found and len(rest) <= 25:
            out += [n for n in found if n not in out]
        elif rest:
            break
        if out and "[/list]" in seg.lower():
            break
    return out


def _incompatible_in(sentence: str) -> bool:
    return any(m.group(0).lower().startswith("not ") or not _NOT_INCOMPATIBLE.search(sentence[:m.start()])
               for m in _INCOMPATIBLE.finditer(sentence))


def parse(description: str, own_id: int, domain: str) -> tuple[list[int], list[int]]:
    """(ersetzt durch, verträgt sich nicht mit) -- Nexus-Nummern aus der Beschreibung.
    Gezählt werden Verweise im selben Satz oder in der Liste direkt unter einem Satz ohne eigenen Verweis."""
    if not description:
        return [], []
    # „&amp;“ & Co. zuerst auflösen -- ihr „;“ trennt sonst Satzteile
    parts = [p for p in _SPLIT.split(html.unescape(description)) if p.strip()]
    by: list[int] = []
    bad: list[int] = []
    for i, part in enumerate(parts):
        for sentence in _SENTENCE.split(part):
            for test, into in ((_REPLACED.search, by), (_incompatible_in, bad)):
                if not test(sentence):
                    continue
                found = _links(sentence, domain, own_id) if into is by else \
                    [n for c in _CLAUSE.split(sentence) if _incompatible_in(c) for n in _links(c, domain, own_id)]
                # Liste darunter nur nach einer Überschrift mit Doppelpunkt: „Incompatible:“, „… by 2 new mods:“
                last = _CLAUSE.split(sentence)[-1]       # der Doppelpunkt gehört zum letzten Satzteil
                if not found and _TAG.sub("", sentence).strip().endswith(":") and \
                        (into is by or _incompatible_in(last)):
                    found = _list_below(parts, i + 1, domain, own_id)
                into += [n for n in found if n not in into]
    return by, [n for n in bad if n not in by]


def load_cache(path: Path) -> dict[str, dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def _needs(node: dict) -> list[int]:
    raw = (((node.get("modRequirements") or {}).get("nexusRequirements") or {}).get("nodes")) or []
    out = []
    for r in raw:
        try:
            n = int((r or {}).get("modId") or 0)
        except (TypeError, ValueError):
            continue
        if n > 0 and n not in out:
            out.append(n)
    return out


def _fetch(domain: str, ids: list[int], timeout: float) -> dict[int, tuple[str, list[int]]]:
    body = json.dumps({"query": _QUERY, "variables": {
        "ids": [{"gameDomain": domain, "modId": int(i)} for i in ids]}}).encode("utf-8")
    req = urllib.request.Request(ENDPOINT, data=body, headers={
        "Content-Type": "application/json", "Accept": "application/json",
        "User-Agent": f"Anvil Organizer/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    nodes = (((data or {}).get("data") or {}).get("legacyModsByDomain") or {}).get("nodes") or []
    return {int(n["modId"]): (n.get("description") or "", _needs(n))
            for n in nodes if isinstance(n, dict) and "modId" in n}


def refresh(path: Path, domain: str, ids: list[int], now: float | None = None, timeout: float = 20.0,
            stop=lambda: False, versions: dict[int, str] | None = None) -> dict[str, dict]:
    """Fragt fehlende, alte oder seit einer neuen Mod-Version veraltete Einträge nach.
    Netzfehler lassen den Speicher, wie er ist."""
    now = time.time() if now is None else now
    versions = versions or {}
    cache = load_cache(path)

    def stale(i: int) -> bool:
        e = cache.get(str(i))
        return (not isinstance(e, dict) or e.get("v") != _ENTRY_VERSION
                or str(e.get("ver", "")) != versions.get(i, "")
                or now - float(e.get("at", 0) or 0) > MAX_AGE)
    todo = [i for i in sorted(set(ids)) if i > 0 and stale(i)]
    changed = False
    for start in range(0, min(len(todo), BATCH * MAX_REQUESTS), BATCH):
        if stop():
            break
        chunk = todo[start:start + BATCH]
        try:
            got = _fetch(domain, chunk, timeout)
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError, KeyError, TypeError):
            break
        for i in chunk:
            # nicht geliefert (gelöscht, versteckt): leer merken, sonst fragt jede Auswertung neu
            desc, needs = got.get(i, ("", []))
            by, bad = parse(desc, i, domain)
            cache[str(i)] = {"v": _ENTRY_VERSION, "at": now, "ver": versions.get(i, ""),
                             "by": by, "bad": bad, "needs": needs}
            changed = True
    if changed:
        _save(path, cache)
    return cache


def lookup(cache: dict[str, dict], mod_id: int, field: str = "by") -> list[int]:
    entry = cache.get(str(mod_id)) or {}
    got = entry.get(field) if isinstance(entry, dict) else None
    return [int(x) for x in got] if isinstance(got, list) else []
