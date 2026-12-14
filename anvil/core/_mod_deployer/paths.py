"""Zielpfade und Dateinamen beim Ausrollen: Praefixe, Routen, Zaehler."""

from __future__ import annotations

import fnmatch
import re
import struct
from pathlib import Path


# Dateiendungen, die zu einer Unreal-Mod gehoeren. Alle drei muessen
# denselben Namen tragen, sonst findet das Spiel sie nicht zusammen.
_PAK_EXTENSIONS = {".pak", ".utoc", ".ucas"}

# Beim Durchnummerieren zaehlt die Signatur mit: sie wird ueber den
# Basisnamen zugeordnet und liefe sonst neben ihrem Pak ins Leere.
_PAK_ORDER_EXTENSIONS = _PAK_EXTENSIONS | {".sig"}


def strip_deploy_prefixes(rel: Path, prefixes: list[str]) -> Path:
    """Entfernt fuehrende Ordner, die nur die Mod-Art benennen.

    ``~mods/Foo_P.pak`` wird zu ``Foo_P.pak``.  Wiederholt sich der
    Praefix, faellt er mehrfach weg -- manche Archive sind doppelt
    verpackt.
    """
    if not prefixes:
        return rel
    unten = {p.strip("/").lower() for p in prefixes if p.strip("/")}
    teile = list(rel.parts)
    while len(teile) > 1 and teile[0].lower() in unten:
        teile.pop(0)
    return Path(*teile) if teile else rel


FRAMEWORK_PREFIX = "[Framework] "


def framework_key(name: str) -> str:
    """Name eines Frameworks aus der Ablage im Deploy und im Manifest.

    Der Vorsatz haelt es von einem gleichnamigen Mod-Ordner getrennt.
    """
    return FRAMEWORK_PREFIX + name


def matches_direct_install(name_lower: str, patterns: list[str]) -> bool:
    """True, wenn *name_lower* eines der Direktinstall-Muster ist.

    Der Name muss mit dem Muster **beginnen**; danach darf nichts mehr kommen
    oder es muss eine Versionsnummer folgen -- was hinter der Version steht,
    ist egal ("Codeware 1.18.1 - Main File" von Nexus). "CET NPC Body Tweaks"
    ist kein Framework, "Redscript Config Framework" kein redscript.

    Frueher stand hier ein blosses "enthaelt". Damit galt jede Mod mit
    "ArchiveXL" im Namen als Framework und wurde ausgerollt, obwohl sie im
    Profil abgeschaltet war -- sichtbar war das nirgends. Die Anzeige
    prueft laengst so wie hier; nur der Deployer war zurueckgeblieben.
    """
    for pat in patterns:
        if not name_lower.startswith(pat):
            continue
        rest = name_lower[len(pat):]
        if not rest:
            return True
        if rest[0].isalpha():
            continue
        if re.search(r"\d\.\d", pat):
            # Muster mit Version ("CET 1.37.1") ist schon eindeutig
            return True
        # Sonst darf nur eine Version folgen ("Native Settings UI 1.96",
        # "mod_settings_v0.2.21") -- "Redscript Config Framework" ist nicht
        # redscript (seit 14.12. ein eigenes Framework)
        rest = rest.lstrip(" -_.")
        if not rest or rest[0].isdigit() or (rest[0] == "v" and rest[1:2].isdigit()):
            return True
    return False


def has_deploy_anchor(rel: Path, anchors: list[str]) -> bool:
    """True, wenn der Mod seine Zielstruktur schon selbst mitbringt."""
    if not anchors or not rel.parts:
        return False
    return rel.parts[0].lower() in {a.strip("/").lower() for a in anchors}


_MOUNT_MAGIC = b"-==--==--==--==-"


def unreal_mount_point(utoc: Path) -> str:
    """Liest den Mount-Point aus einem IoStore-Container.

    Der Eintrag verraet, wofuer eine Mod gedacht ist: ``/Content/Mods/``
    kennzeichnet einen Blueprint-Mod, der in den LogicMods-Ordner gehoert,
    ``/Content/Art/`` eine gewoehnliche Textur- oder Modell-Mod.  Am
    Dateinamen ist das nicht zu erkennen.

    Liefert einen leeren Text, wenn die Datei kein Container ist oder der
    Index fehlt.
    """
    try:
        with utoc.open("rb") as f:
            kopf = f.read(144)
            if kopf[:16] != _MOUNT_MAGIC:
                return ""
            hsize, entries = struct.unpack_from("<II", kopf, 20)
            blkcnt, blksize, cmcount, cmlen, cblock, diridx = struct.unpack_from(
                "<6I", kopf, 28,
            )
            if not diridx:
                return ""
            f.seek(hsize + entries * 12 + entries * 10 + blkcnt * 12 + cmcount * cmlen)
            roh = f.read(min(diridx, 512))
    except (OSError, struct.error):
        return ""
    if len(roh) < 4:
        return ""
    laenge, = struct.unpack_from("<i", roh, 0)
    if not 0 < laenge <= len(roh) - 4:
        return ""
    return roh[4:4 + laenge].split(b"\0")[0].decode("utf-8", "replace")


def route_deploy_path(rel: Path, routes: list[dict], mount: str = "") -> Path:
    """Ordnet eine Datei ohne eigene Struktur ihrem Ziel zu.

    Die erste passende Regel gewinnt.  Ohne Treffer bleibt *rel*
    unveraendert -- der Aufrufer setzt dann sein Standardziel davor.
    """
    if not routes:
        return rel
    name = rel.name.lower()
    ordner = {t.lower() for t in rel.parts[:-1]}
    mount_unten = mount.lower().replace("\\", "/")
    for regel in routes:
        ziel = str(regel.get("dest", "")).strip("/")
        if not ziel:
            continue
        # Der Mount-Point ist das genaueste Kriterium und wird zuerst
        # geprueft -- er sagt, wofuer der Container gebaut wurde.
        marken = [str(m).lower() for m in regel.get("mount_contains", [])]
        if marken:
            if not (mount_unten and any(m in mount_unten for m in marken)):
                continue
            passt = True
        else:
            muster = [str(n).lower() for n in regel.get("names", [])]
            endungen = [str(s).lower() for s in regel.get("suffixes", [])]
            gesucht = [str(f).strip("/").lower() for f in regel.get("folders", [])]
            kopf = [str(f).strip("/").lower() for f in regel.get("first_folder", [])]
            passt = any(fnmatch.fnmatch(name, m) for m in muster)
            if not passt:
                passt = any(name.endswith(s) for s in endungen)
            if not passt and gesucht:
                passt = bool(ordner.intersection(gesucht))
            # Nur der oberste Ordner zaehlt: dem Mod fehlt genau ein
            # Elternordner. "folders" wuerde auch tief unten anschlagen
            # und den Pfad dann an der falschen Stelle verbiegen.
            if not passt and kopf:
                passt = len(rel.parts) > 1 and rel.parts[0].lower() in kopf
        if not passt:
            continue
        # Unterordner bleiben erhalten -- ein Mod, der seine Dateien
        # gruppiert (CustomNanosuitSystem/, ue4ss/Mods/), erwartet das
        # auch im Spiel. Nur mit "flatten" wird alles flachgelegt.
        if regel.get("flatten"):
            return Path(ziel) / rel.name
        return Path(ziel) / rel
    return rel


def pak_load_order_name(
    rel: Path,
    index: int,
    extensions: set[str] | None = None,
    breite: int = 3,
) -> Path:
    """Stellt dem Dateinamen einen Zaehler voran.

    Die Spiele-Engines haengen diese Dateien alphabetisch ein. Der Zaehler
    bildet die Reihenfolge aus Anvil ab. Welche Zahl die hoechste
    Prioritaet bekommt, entscheidet der Aufrufer -- die Engines sind sich
    darin nicht einig (siehe ``GamePakLoadOrderFirstWins``).

    Args:
        rel: Zielpfad im Spiel.
        index: Bereits fertig gerechnete Zahl.
        extensions: Endungen, die umbenannt werden. None = Pak-Endungen.
        breite: Stellen des Zaehlers. Zu schmal waere fatal -- "1000_"
            sortiert vor "999_" und kehrt die Reihenfolge um.
    """
    erlaubt = extensions if extensions is not None else _PAK_ORDER_EXTENSIONS
    if rel.suffix.lower() not in erlaubt:
        return rel
    return rel.with_name(f"{index:0{breite}d}_{rel.name}")


def load_order_index(load_index: int, gesamt: int, first_wins: bool) -> int:
    """Zaehler fuer eine Mod, je nachdem welche Datei gewinnt.

    Der Deploy laeuft von der niedrigsten zur hoechsten Prioritaet, also
    ist ``load_index`` 0 die schwaechste Mod. Gewinnt die alphabetisch
    letzte Datei (Unreal), passt das direkt. Gewinnt die erste
    (REDengine), muss gespiegelt werden.
    """
    if not first_wins:
        return load_index
    return max(gesamt - 1 - load_index, 0)


def pak_order_allows(rel: Path, dirs: list[str]) -> bool:
    """True, wenn fuer den Zielordner von *rel* umbenannt werden darf.

    Ohne Angabe gilt keine Begrenzung. Sonst muss die Datei unterhalb
    eines freigegebenen Ordners liegen -- LogicMods, CNS und die Loader
    suchen ihre Dateien am Namen und bleiben so unangetastet.
    """
    if not dirs:
        return True
    pfad = str(rel).replace("\\", "/").lower()
    for eintrag in dirs:
        ordner = str(eintrag).replace("\\", "/").strip("/").lower()
        if ordner and pfad.startswith(ordner + "/"):
            return True
    return False
