"""Nexus-Collections: Link lesen, bei Nexus abfragen, Liste einlesen.

Eine Collection enthaelt keine Mod-Dateien. Nexus liefert ein kleines
.7z mit ``collection.json``: welche Datei jeder Mod, Pflicht oder optional,
die FOMOD-Auswahl des Autors (mit Namen) und Regeln „A vor B“.
Alles hier blockiert -- aufrufen nur aus einem Hintergrund-Thread.
"""

from __future__ import annotations

import html

import json
import re
import shutil
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

API_HOST = "https://api.nexusmods.com"
GRAPHQL_URL = API_HOST + "/v2/graphql"
# Die Liste selbst ist klein -- groesser ist kein Collection-Paket
MAX_BUNDLE_BYTES = 64 * 1024 * 1024

_SLUG = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

_QUERY = """query($slug:String!, $rev:Int, $domain:String){
  collectionRevision(slug:$slug, revision:$rev, domainName:$domain, viewAdultContent:true){
    revisionNumber modCount totalSize downloadLink adultContent
    collection{ name summary user{ name } game{ domainName name } }
  }
}"""


class CollectionError(Exception):
    """Mit einer Meldung fuer den Nutzer (Schluessel + Werte fuer tr())."""

    def __init__(self, key: str, **werte):
        super().__init__(key)
        self.key = key
        self.werte = werte


@dataclass
class CollectionLink:
    game: str            # Nexus-Kurzname, z. B. cyberpunk2077
    slug: str
    revision: int | None = None   # None: die neueste


@dataclass
class CollectionMod:
    name: str
    version: str
    optional: bool
    source_type: str     # nexus | direct | browse | bundle | ...
    mod_id: int = 0
    file_id: int = 0
    md5: str = ""
    size: int = 0
    logical_name: str = ""
    phase: int = 0
    choices: list | None = None   # FOMOD: [{name, groups:[{name, choices:[{name, idx}]}]}]
    url: str = ""                 # bei anderen Quellen: wo es die Datei gibt
    instructions: str = ""
    extras: list[str] = field(default_factory=list)   # patches, fileOverrides


@dataclass
class CollectionRule:
    kind: str            # before | after | requires | conflicts ...
    source: dict
    reference: dict


@dataclass
class Collection:
    name: str
    author: str
    game: str
    revision: int
    instructions: str
    mods: list[CollectionMod]
    rules: list[CollectionRule]
    summary: str = ""
    total_size: int = 0
    adult: bool = False
    has_plugin_order: bool = False


def parse_link(text: str) -> CollectionLink | None:
    """nxm://<spiel>/collections/<slug>[/revisions/<n>] oder die Nexus-Seite."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        teil = urlparse(text)
    except ValueError:
        return None
    if teil.scheme == "nxm":
        game = teil.netloc
        stuecke = [p for p in teil.path.split("/") if p]
    elif teil.scheme in ("http", "https") and (
            teil.hostname or "").lower() in ("nexusmods.com", "www.nexusmods.com", "next.nexusmods.com"):
        stuecke = [p for p in teil.path.split("/") if p]
        if stuecke[:1] == ["games"]:
            stuecke = stuecke[1:]
        if not stuecke:
            return None
        game, stuecke = stuecke[0], stuecke[1:]
    else:
        return None
    if len(stuecke) < 2 or stuecke[0] != "collections" or not _SLUG.match(stuecke[1]):
        return None
    if not re.match(r"^[a-z0-9]{1,64}$", game or ""):
        return None
    revision = None
    if len(stuecke) >= 4 and stuecke[2] == "revisions":
        try:
            revision = int(stuecke[3])
        except ValueError:
            return None
        if revision <= 0:
            return None
    return CollectionLink(game=game, slug=stuecke[1], revision=revision)


def _headers(api_key: str, user_agent: str) -> dict[str, str]:
    return {"apikey": api_key, "User-Agent": user_agent,
            "Application-Name": "Anvil Organizer"}


def _open(req: urllib.request.Request, timeout: int = 30):
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise CollectionError("collections.err_rate_limit") from exc
        if exc.code in (401, 403):
            raise CollectionError("collections.err_forbidden") from exc
        if exc.code == 404:
            raise CollectionError("collections.err_not_found") from exc
        raise CollectionError("collections.err_network", reason=f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise CollectionError("collections.err_network", reason=str(exc)) from exc


def fetch_revision(link: CollectionLink, api_key: str, user_agent: str) -> dict:
    """Name, Autor, Groesse und Download-Pfad der Revision."""
    daten = json.dumps({"query": _QUERY, "variables": {
        "slug": link.slug, "rev": link.revision, "domain": link.game}}).encode()
    req = urllib.request.Request(GRAPHQL_URL, data=daten, headers={
        **_headers(api_key, user_agent), "Content-Type": "application/json"})
    with _open(req) as resp:
        try:
            antwort = json.loads(resp.read().decode("utf-8"))
        except ValueError as exc:
            raise CollectionError("collections.err_bad_answer") from exc
    rev = ((antwort or {}).get("data") or {}).get("collectionRevision")
    if not isinstance(rev, dict) or not rev.get("downloadLink"):
        raise CollectionError("collections.err_not_found")
    return rev


def download_bundle(rev: dict, api_key: str, user_agent: str, ziel: Path) -> Path:
    """Laedt das Collection-Paket (.7z) nach *ziel*/collection.7z."""
    pfad = str(rev.get("downloadLink") or "")
    if not pfad.startswith("/v2/collections/"):
        raise CollectionError("collections.err_bad_answer")
    req = urllib.request.Request(API_HOST + pfad, headers=_headers(api_key, user_agent))
    with _open(req) as resp:
        try:
            links = json.loads(resp.read().decode("utf-8")).get("download_links") or []
        except (ValueError, AttributeError) as exc:
            raise CollectionError("collections.err_bad_answer") from exc
    uri = next((str(x.get("URI") or "") for x in links if isinstance(x, dict)), "")
    if urlparse(uri).scheme != "https":
        raise CollectionError("collections.err_bad_answer")
    datei = ziel / "collection.7z"
    # Das CDN lehnt Anfragen ohne User-Agent ab (403)
    req = urllib.request.Request(uri, headers={"User-Agent": user_agent})
    with _open(req, timeout=120) as resp, open(datei, "wb") as aus:
        gelesen = 0
        while True:
            stueck = resp.read(1024 * 1024)
            if not stueck:
                break
            gelesen += len(stueck)
            if gelesen > MAX_BUNDLE_BYTES:
                raise CollectionError("collections.err_bad_answer")
            aus.write(stueck)
    return datei


def extract_manifest(bundle: Path, ziel: Path) -> dict:
    """``collection.json`` aus dem Paket holen und lesen."""
    from anvil.core.mod_installer import ModInstaller
    entpackt = ziel / "inhalt"
    entpackt.mkdir(parents=True, exist_ok=True)
    try:
        if not ModInstaller._extract_7z(bundle, entpackt):
            raise CollectionError("collections.err_unpack")
        datei = entpackt / "collection.json"
        if not datei.is_file() or datei.is_symlink():
            raise CollectionError("collections.err_unpack")
        try:
            daten = json.loads(datei.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise CollectionError("collections.err_unpack") from exc
    finally:
        shutil.rmtree(entpackt, ignore_errors=True)
    if not isinstance(daten, dict):
        raise CollectionError("collections.err_unpack")
    return daten


def _int(wert) -> int:
    try:
        return int(wert or 0)
    except (TypeError, ValueError):
        return 0


def clean_name(text, fallback: str, limit: int = 120) -> str:
    """Namen vom Autor: nur druckbare Zeichen, Leerraum zusammengefasst, nicht zu lang."""
    sauber = " ".join("".join(c if c.isprintable() else " " for c in str(text or "")).split())
    sauber = sauber[:limit].strip()
    if sauber.casefold().endswith("_separator"):
        # Sonst haelt Anvil den Ordner fuer einen Trenner
        sauber = sauber[:-len("_separator")] + " separator"
    elif sauber.casefold().endswith("_subseparator"):
        sauber = sauber[:-len("_subseparator")] + " subseparator"
    return sauber or fallback


def plain_tooltip(text: str) -> str:
    """Text von Nexus als Tooltip, ohne dass Qt HTML darin auswertet."""
    return "<qt>" + html.escape(text).replace("\n", "<br>") + "</qt>"


def parse_manifest(daten: dict, rev: dict | None = None) -> Collection:
    """Die Liste in Anvils Form bringen; Unbekanntes wird uebersprungen."""
    info = daten.get("info") if isinstance(daten.get("info"), dict) else {}
    rev = rev or {}
    coll = rev.get("collection") if isinstance(rev.get("collection"), dict) else {}
    mods: list[CollectionMod] = []
    for roh in daten.get("mods") or []:
        if not isinstance(roh, dict):
            continue
        quelle = roh.get("source") if isinstance(roh.get("source"), dict) else {}
        art = str(quelle.get("type") or "")
        extras = [k for k in ("patches", "fileOverrides") if roh.get(k)]
        wahl = roh.get("choices") if isinstance(roh.get("choices"), dict) else {}
        mod_id = _int(quelle.get("modId"))
        mods.append(CollectionMod(
            name=clean_name(roh.get("name") or quelle.get("logicalFilename"),
                            f"Mod {mod_id}" if mod_id > 0 else f"Mod {len(mods) + 1}"),
            version=str(roh.get("version") or ""),
            optional=bool(roh.get("optional")),
            source_type=art,
            mod_id=mod_id,
            file_id=_int(quelle.get("fileId")),
            md5=str(quelle.get("md5") or "").lower(),
            size=_int(quelle.get("fileSize")),
            logical_name=str(quelle.get("logicalFilename") or ""),
            phase=_int(roh.get("phase")),
            choices=(wahl.get("options") if wahl.get("type") == "fomod"
                     and isinstance(wahl.get("options"), list) else None),
            url=str(quelle.get("url") or ""),
            instructions=str(roh.get("instructions") or ""),
            extras=extras,
        ))
    regeln = []
    for r in daten.get("modRules") or []:
        if (isinstance(r, dict) and isinstance(r.get("source"), dict)
                and isinstance(r.get("reference"), dict)):
            regeln.append(CollectionRule(str(r.get("type") or ""), r["source"], r["reference"]))
    plugin_order = bool(daten.get("loadOrder")) or any(
        isinstance(r, dict) and r.get("type") in ("before", "after")
        for r in daten.get("pluginRules") or [])
    return Collection(
        name=clean_name(coll.get("name") or info.get("name"), "Collection", 60),
        author=str((coll.get("user") or {}).get("name") or info.get("author") or ""),
        game=str(info.get("domainName") or (coll.get("game") or {}).get("domainName") or ""),
        revision=_int(rev.get("revisionNumber")),
        instructions=str(info.get("installInstructions") or ""),
        mods=mods,
        rules=regeln,
        summary=str(coll.get("summary") or info.get("description") or ""),
        total_size=_int(rev.get("totalSize")),
        adult=bool(rev.get("adultContent")),
        has_plugin_order=plugin_order,
    )
