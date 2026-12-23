"""Load order and active mods of an instance.

Each profile folder (e.g. ``.profiles/Default/``) holds its own load order
in ``modlist.txt`` and its enabled mods in ``active_mods.json``. The
order of Default is also written to ``.profiles/modlist.txt`` -- older
Anvil versions only know that one list. Until the switch to one list per
profile has run (marker file ``profile_modlists.json``), every profile
reads ``.profiles/modlist.txt``.

Format of ``modlist.txt``::

    # Managed by Anvil Organizer v2
    +FirstMod
    +Some_separator
    +AnotherMod

- Every entry carries a ``+`` prefix, the enabled state lives in
  ``active_mods.json``.
- Lines starting with ``#`` are comments, empty lines are ignored.
- Order = priority: first line = highest priority (wins conflicts),
  last line = lowest priority. The deployer reverses internally.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from anvil.core.subseparators import separator_display

_HEADER_V2 = "# Managed by Anvil Organizer v2\n"
MODLIST_FILE = "modlist.txt"
PROFILE_MODLISTS_MARKER = "profile_modlists.json"
_DEFAULT_PROFILE = "Default"
_SUB_SUFFIX = "_subseparator"


# ─────────────────────────────────────────────────────────────────────
# Profile-specific active mods (active_mods.json)
# ─────────────────────────────────────────────────────────────────────

def read_active_mods(profile_path: Path) -> set[str]:
    """Read ``active_mods.json`` from a profile folder.

    Args:
        profile_path: Path to a profile folder
                      (e.g. ``.profiles/Default/``).

    Returns:
        Set of mod names that are active in this profile.
        Empty set if file doesn't exist.
    """
    json_file = profile_path / "active_mods.json"
    if not json_file.is_file():
        return set()

    try:
        text = json_file.read_text(encoding="utf-8")
        data = json.loads(text)
        if isinstance(data, list):
            return set(data)
        return set()
    except (OSError, json.JSONDecodeError) as exc:
        print(
            f"mod_list_io: failed to read {json_file}: {exc}",
            file=sys.stderr,
        )
        return set()


def write_active_mods(profile_path: Path, active_mods: set[str]) -> None:
    """Write ``active_mods.json`` to a profile folder.

    Args:
        profile_path: Path to a profile folder.
        active_mods: Set of mod names that are active.
    """
    json_file = profile_path / "active_mods.json"

    try:
        profile_path.mkdir(parents=True, exist_ok=True)
        # Sort for consistent output
        json_file.write_text(
            json.dumps(sorted(active_mods), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError as exc:
        print(
            f"mod_list_io: failed to write {json_file}: {exc}",
            file=sys.stderr,
        )


def _read_list(modlist: Path) -> list[str]:
    if not modlist.is_file():
        return []

    result: list[str] = []

    try:
        text = modlist.read_text(encoding="utf-8")
    except OSError as exc:
        print(
            f"mod_list_io: failed to read {modlist}: {exc}",
            file=sys.stderr,
        )
        return []

    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Strip +/- prefix if present (treat all as order-only)
        if line.startswith("+") or line.startswith("-"):
            result.append(line[1:])
        else:
            result.append(line)

    return result


def _write_list(modlist: Path, mod_names: list[str]) -> bool:
    lines = [_HEADER_V2]
    for name in mod_names:
        lines.append(f"+{name}\n")
    try:
        modlist.parent.mkdir(parents=True, exist_ok=True)
        if modlist.is_symlink():
            modlist.write_text("".join(lines), encoding="utf-8")
        else:
            # Erst ganz schreiben, dann tauschen -- ein Absturz mittendrin
            # hinterlaesst nie eine halbe Liste
            tmp = modlist.with_name(modlist.name + ".anvil_tmp")
            tmp.write_text("".join(lines), encoding="utf-8")
            os.replace(tmp, modlist)
    except OSError as exc:
        print(
            f"mod_list_io: failed to write {modlist}: {exc}",
            file=sys.stderr,
        )
        return False
    return True


def write_plain_modlist(folder: Path, mod_names: list[str]) -> bool:
    """Liste schreiben, ohne Umstellung und ohne andere Profile – für das
    errechnete Haupt-Profil (``main_profile``), das kein echtes Profil ist."""
    return _write_list(Path(folder) / MODLIST_FILE, mod_names)


def read_plain_modlist(folder: Path) -> list[str]:
    """Gegenstück zu ``write_plain_modlist``; fehlt die Liste, ist sie leer."""
    return _read_list(Path(folder) / MODLIST_FILE)


def read_global_modlist(profiles_dir: Path) -> list[str]:
    """Read ``.profiles/modlist.txt`` (order of Default, for older versions).

    Args:
        profiles_dir: Path to the .profiles directory
                      (e.g. ``instance_path/.profiles/``).

    Returns:
        List of mod names in load order (first = highest priority).
    """
    return _read_list(profiles_dir / MODLIST_FILE)


def _is_separator_name(name: str) -> bool:
    """Check if a mod name represents a separator (ends with ``_separator``)."""
    return name.endswith("_separator")


def separator_label(name: str) -> str:
    """Der Trennername ohne die Endung ``_separator``.

    In der Liste steht ueberall der kurze Name -- in Meldungen darf
    nicht ploetzlich der Ordnername auftauchen.
    """
    return separator_display(name)


def catch_all_position(order: list[str], catch_all: str, top: bool = False) -> int:
    """Position, an der ein Neuzugang in *order* eingefuegt wird.

    Hinter dem Auffang-Trenner und hinter allem, was schon unter ihm
    haengt -- also vor dem naechsten Trenner. Ohne Auffang-Trenner
    bleibt es beim Listenende.

    Args:
        order: Ladereihenfolge, erster Eintrag = hoechste Prioritaet.
        catch_all: Ordnername des Auffang-Trenners, leer wenn keiner.
        top: Neues oben -- direkt unter den Auffang-Trenner (ohne ihn: Listenanfang).

    Returns:
        0-basierter Index fuer ``list.insert()``.
    """
    if not catch_all or catch_all not in order:
        return 0 if top else len(order)

    pos = order.index(catch_all) + 1
    if top:
        return pos
    # Vor dem ersten Unter-Trenner: Neues gehoert keinem Unterblock
    while (pos < len(order) and not _is_separator_name(order[pos])
           and not order[pos].endswith(_SUB_SUFFIX)):
        pos += 1
    return pos


def write_global_modlist(profiles_dir: Path, mod_names: list[str]) -> bool:
    """Write ``.profiles/modlist.txt``.

    All mods are written with '+' prefix (order-only, no enabled state).
    Anvil itself keeps it equal to the order of Default
    (``write_profile_modlist``).

    Args:
        profiles_dir: Path to the .profiles directory.
        mod_names: List of mod names in desired load order.

    Returns:
        True, wenn geschrieben wurde.
    """
    if not _write_list(profiles_dir / MODLIST_FILE, mod_names):
        return False
    if profile_modlists_active(profiles_dir):
        _remember_shared(profiles_dir, mod_names)
    return True


# ─────────────────────────────────────────────────────────────────────
# Reihenfolge pro Profil
# ─────────────────────────────────────────────────────────────────────

def profile_modlists_active(profiles_dir: Path) -> bool:
    """True, sobald jedes Profil seine eigene Reihenfolge hat."""
    return (profiles_dir / PROFILE_MODLISTS_MARKER).is_file()


def _list_hash(mod_names: list[str]) -> str:
    import hashlib
    return hashlib.sha256("\n".join(mod_names).encode("utf-8")).hexdigest()


def _write_marker(profiles_dir: Path, mod_names: list[str]) -> bool:
    try:
        (profiles_dir / PROFILE_MODLISTS_MARKER).write_text(
            json.dumps({"version": 1, "shared": _list_hash(mod_names)}),
            encoding="utf-8")
    except OSError as exc:
        print(f"mod_list_io: failed to mark {profiles_dir}: {exc}", file=sys.stderr)
        return False
    return True


def _remember_shared(profiles_dir: Path, mod_names: list[str]) -> None:
    """Merkt sich, was Anvil zuletzt in die gemeinsame Liste geschrieben hat."""
    _write_marker(profiles_dir, mod_names)


def shared_changed_elsewhere(profiles_dir: Path) -> bool:
    """Hat jemand anderes (eine aeltere Anvil-Version) die gemeinsame Liste
    geschrieben? Nur, wenn sie lesbar und nicht leer ist und von dem
    abweicht, was Anvil zuletzt selbst hineingeschrieben hat."""
    try:
        daten = json.loads((profiles_dir / PROFILE_MODLISTS_MARKER)
                           .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    gemerkt = daten.get("shared") if isinstance(daten, dict) else None
    if not isinstance(gemerkt, str):
        return False
    gemeinsam = read_global_modlist(profiles_dir)
    return bool(gemeinsam) and _list_hash(gemeinsam) != gemerkt


def fill_missing_profile_modlists(profiles_dir: Path) -> list[str]:
    """Profile ohne eigene ``modlist.txt`` (von einer aelteren Version oder
    von Hand angelegt) bekommen die Reihenfolge von Default als eigene --
    sonst folgten sie ihr dauerhaft.

    Returns:
        Die Namen der ergaenzten Profile.
    """
    if not profile_modlists_active(profiles_dir):
        return []
    vorlage = read_profile_modlist(profiles_dir / _DEFAULT_PROFILE, profiles_dir)
    ergaenzt = []
    for profil in _profile_dirs(profiles_dir):
        if not (profil / MODLIST_FILE).exists() and _write_list(
                profil / MODLIST_FILE, vorlage):
            ergaenzt.append(profil.name)
    return ergaenzt


def _profile_dirs(profiles_dir: Path) -> list[Path]:
    if not profiles_dir.is_dir():
        return []
    try:
        return sorted(p for p in profiles_dir.iterdir()
                      if p.is_dir() and not p.is_symlink())
    except OSError:
        return []


def ensure_profile_modlists(profiles_dir: Path) -> bool:
    """Umstellung: die gemeinsame Liste wird die Liste jedes Profils.

    Danach hat jedes Profil dieselbe Reihenfolge wie vorher -- im Spiel
    aendert sich nichts. Eine alte ``<Profil>/modlist.txt`` aus Versionen vor
    der gemeinsamen Liste wird nicht gelesen, sondern als
    ``modlist.txt.old`` beiseitegelegt. Die Markierung kommt erst, wenn alle
    Profile geschrieben sind; scheitert etwas, laeuft es beim naechsten
    Mal noch einmal.

    Returns:
        True, wenn umgestellt wurde.
    """
    if profile_modlists_active(profiles_dir) or not profiles_dir.is_dir():
        return False
    gemeinsam = read_global_modlist(profiles_dir)
    for profil in _profile_dirs(profiles_dir):
        datei = profil / MODLIST_FILE
        alt = profil / (MODLIST_FILE + ".old")
        try:
            if datei.is_file() and not datei.is_symlink() and not alt.exists():
                os.replace(datei, alt)
        except OSError as exc:
            print(f"mod_list_io: failed to keep {datei}: {exc}", file=sys.stderr)
            return False
        if not _write_list(datei, gemeinsam):
            return False
    if not _write_marker(profiles_dir, gemeinsam):
        return False
    print(f"mod_list_io: every profile has its own order now ({profiles_dir})",
          flush=True)
    return True


def read_profile_modlist(profile_path: Path,
                         profiles_dir: Path | None = None) -> list[str]:
    """Reihenfolge eines Profils (erster Eintrag = hoechste Prioritaet).

    Vor der Umstellung oder ohne eigene Datei gilt ``.profiles/modlist.txt``.
    """
    if profiles_dir is None:
        profiles_dir = profile_path.parent
    eigene = profile_path / MODLIST_FILE
    if profile_modlists_active(profiles_dir) and eigene.is_file():
        return _read_list(eigene)
    return read_global_modlist(profiles_dir)


def _store_profile_list(profiles_dir: Path, profile_path: Path,
                        mod_names: list[str]) -> bool:
    ok = _write_list(profile_path / MODLIST_FILE, mod_names)
    if profile_path.name == _DEFAULT_PROFILE:
        # Fuer aeltere Anvil-Versionen: die kennen nur diese Liste
        ok = write_global_modlist(profiles_dir, mod_names) and ok
    return ok


def write_profile_modlist(profile_path: Path, mod_names: list[str],
                          profiles_dir: Path | None = None, *,
                          propagate: bool = True) -> bool:
    """Reihenfolge eines Profils schreiben. False, wenn das nicht ging.

    *propagate*: Was die anderen Profile noch nicht kennen (neu installiert,
    neu angelegt), kommt dort dazu -- Mods ganz oben, Trenner ganz unten,
    damit ein neuer Trenner keine fremden Mods unter sich zieht. Dort ist es
    aus, solange es niemand einschaltet.
    """
    if profiles_dir is None:
        profiles_dir = profile_path.parent
    ensure_profile_modlists(profiles_dir)
    if not profile_modlists_active(profiles_dir):
        # Umstellung gescheitert: wie vorher die gemeinsame Liste
        return write_global_modlist(profiles_dir, mod_names)
    ok = _store_profile_list(profiles_dir, profile_path, mod_names)
    if propagate:
        _add_to_other_profiles(profiles_dir, profile_path.name, mod_names)
    return ok


def _add_to_other_profiles(profiles_dir: Path, current: str,
                           mod_names: list[str]) -> None:
    for profil in _profile_dirs(profiles_dir):
        if profil.name == current:
            continue
        liste = read_profile_modlist(profil, profiles_dir)
        da = set(liste)
        fehlt = [n for n in dict.fromkeys(mod_names) if n not in da]
        if not fehlt:
            continue
        # Neue Trenner unten -- oben wuerden sie fremde Mods einfangen. Ein
        # Unter-Trenner kommt in seinen Trenner (unten fingen ihn spaetere Neuzugaenge).
        from anvil.core.subseparators import place_new
        subs = [n for n in fehlt if n.endswith(_SUB_SUFFIX)]
        trenner = [n for n in fehlt if _is_separator_name(n)]
        mods = [n for n in fehlt if n not in trenner and n not in subs]
        neu = mods + liste + trenner
        for sub in subs:
            neu = place_new(neu, sub, mod_names)
        _store_profile_list(profiles_dir, profil, neu)


def add_to_all_profiles(profiles_dir: Path, mod_names: list[str]) -> None:
    """*mod_names* in jede Profil-Reihenfolge aufnehmen, die sie noch nicht hat."""
    _add_to_other_profiles(profiles_dir, "", mod_names)


def _each_modlist(profiles_dir: Path, aendern) -> None:
    """*aendern*(Liste) -> Liste auf jede Reihenfolge anwenden: jedes
    Profil und ``.profiles/modlist.txt``."""
    if profile_modlists_active(profiles_dir):
        for profil in _profile_dirs(profiles_dir):
            if not (profil / MODLIST_FILE).is_file():
                continue
            liste = _read_list(profil / MODLIST_FILE)
            neu = aendern(list(liste))
            if neu != liste:
                _write_list(profil / MODLIST_FILE, neu)
    gemeinsam = read_global_modlist(profiles_dir)
    neu = aendern(list(gemeinsam))
    if neu != gemeinsam:
        write_global_modlist(profiles_dir, neu)


def place_like(target: list[str], source: list[str], names,
               active=frozenset()) -> list[str]:
    """*names* in *target* so einreihen, wie sie in *source* stehen.

    Gearbeitet wird in Gruppen (Trenner + die Mods darunter), damit nichts
    seinen Trenner verliert: Was bleibt, bleibt in seiner Gruppe aus *target*.
    Ein mitwandernder Trenner nimmt seine Gruppe aus *target* mit und kommt
    hinter die Gruppe des Trenners, der in *source* vor ihm steht. Eine
    mitwandernde Mod kommt in die Gruppe ihres Trenners aus *source*, hinter
    ihren naechsten Vorgaenger dort. Steht unter einem mitwandernden Trenner
    in *target* schon etwas, das dort an ist (*active*), bleibt er an seinem
    Platz -- sonst aenderte sich die Ladereihenfolge im Zielprofil.
    """
    menge = set(names)
    wandert = [n for n in source if n in menge]
    if not wandert:
        return list(target)

    # "" = die Mods ganz oben, unter keinem Trenner
    gruppen: dict[str, list[str]] = {"": []}
    kopf = ""
    for n in target:
        if _is_separator_name(n):
            kopf = n
            gruppen[n] = []
        elif n not in menge:
            gruppen[kopf].append(n)
    bleibt = {n for n in menge if _is_separator_name(n)
              and any(m in active for m in gruppen.get(n, ()))}
    folge = [""] + [n for n in target if _is_separator_name(n)
                    and (n not in menge or n in bleibt)]
    trenner_von: dict[str, str] = {}
    kopf = ""
    for n in source:
        if _is_separator_name(n):
            kopf = n
        else:
            trenner_von[n] = kopf

    def gruppe_von(name):
        if name in folge:
            return name
        return next((k for k in folge if name in gruppen[k]), None)

    letzter_trenner = None
    letzte_mod: dict[str, str] = {}
    for name in wandert:
        stelle = source.index(name)
        if name in bleibt:
            continue
        if _is_separator_name(name):
            gruppen.setdefault(name, [])
            vor = next((v for v in reversed(source[:stelle])
                        if _is_separator_name(v) and v in folge), "")
            stelle_neu = folge.index(vor) + 1
            if letzter_trenner is not None:
                stelle_neu = max(stelle_neu, folge.index(letzter_trenner) + 1)
            folge.insert(stelle_neu, name)
            letzter_trenner = name
            continue
        kopf = trenner_von.get(name, "")
        if kopf in folge:
            beginn = source.index(kopf) + 1 if kopf else 0
            kandidaten = source[beginn:stelle]
        else:
            # Ihr Trenner fehlt hier -- hinter den naechsten Vorgaenger
            kandidaten = source[:stelle]
            anker = next((v for v in reversed(kandidaten)
                          if gruppe_von(v) is not None), None)
            kopf = gruppe_von(anker) if anker is not None else ""
        glieder = gruppen[kopf]
        pos = 0
        for v in reversed(kandidaten):
            if v in glieder:
                pos = glieder.index(v) + 1
                break
        if kopf in letzte_mod:
            pos = max(pos, glieder.index(letzte_mod[kopf]) + 1)
        glieder.insert(pos, name)
        letzte_mod[kopf] = name

    ergebnis: list[str] = []
    for k in folge:
        if k:
            ergebnis.append(k)
        ergebnis.extend(gruppen[k])
    return ergebnis


def put_first_everywhere(profiles_dir: Path, name: str) -> None:
    """*name* in jeder Reihenfolge ganz nach oben (hoechste Prioritaet)."""
    _each_modlist(profiles_dir,
                  lambda liste: [name] + [n for n in liste if n != name])


def ensure_global_modlist(profiles_dir: Path, mods_dir: Path) -> bool:
    """Lege ``modlist.txt`` an, wenn sie fehlt.

    Sie nimmt die vorhandenen Mod-Ordner auf, damit ``active_mods.json``
    weiter entscheidet, was aktiv ist -- in einer leeren Liste galten alle
    Mods als neu und damit als aktiv.

    Returns:
        True, wenn die Datei angelegt wurde.
    """
    if (profiles_dir / "modlist.txt").is_file():
        return False
    names: list[str] = []
    if mods_dir.is_dir():
        try:
            names = sorted(c.name for c in mods_dir.iterdir() if c.is_dir())
        except OSError as exc:
            print(f"mod_list_io: failed to scan {mods_dir}: {exc}", file=sys.stderr)
    write_global_modlist(profiles_dir, names)
    print(f"mod_list_io: created {profiles_dir / 'modlist.txt'} ({len(names)} mods)", flush=True)
    return True


def rename_mod_globally(
    profiles_dir: Path, old_name: str, new_name: str,
) -> None:
    """Rename a mod in every modlist.txt and active_mods.json of ALL profiles.

    Args:
        profiles_dir: Path to the .profiles directory.
        old_name: Current mod name.
        new_name: New mod name.
    """
    # 1. Jede Reihenfolge
    _each_modlist(profiles_dir, lambda liste: [
        new_name if n == old_name else n for n in liste])

    # 2. Update active_mods.json in every profile
    if not profiles_dir.is_dir():
        return
    for profile_dir in sorted(profiles_dir.iterdir()):
        if not profile_dir.is_dir():
            continue
        active = read_active_mods(profile_dir)
        if old_name in active:
            active.discard(old_name)
            active.add(new_name)
            write_active_mods(profile_dir, active)

    # 3. Geteilte Mods aus Default mitziehen (Import erst hier:
    # shared_mods importiert dieses Modul)
    from anvil.core import mod_owners, shared_mods
    shared_mods.rename_mod(profiles_dir, old_name, new_name)
    mod_owners.rename_mod(profiles_dir, old_name, new_name)
    from anvil.core import wardrobe
    wardrobe.rename_mod(profiles_dir, old_name, new_name)
    from anvil.core import body_memory
    body_memory.rename_mod(profiles_dir, old_name, new_name)
    from anvil.core import body_lists
    body_lists.rename_mod(profiles_dir, old_name, new_name)
    from anvil.core import wardrobe_places
    wardrobe_places.rename_mod(profiles_dir, old_name, new_name)
    from anvil.core import wardrobe_ids
    wardrobe_ids.rename_mod(profiles_dir, old_name, new_name)


def remove_mod_globally(profiles_dir: Path, mod_name: str) -> None:
    """Remove a mod from every modlist.txt and active_mods.json of ALL profiles.

    Args:
        profiles_dir: Path to the .profiles directory.
        mod_name: Name of the mod to remove.
    """
    # 1. Jede Reihenfolge
    _each_modlist(profiles_dir, lambda liste: [
        n for n in liste if n != mod_name])

    # 2. Update active_mods.json in every profile
    if not profiles_dir.is_dir():
        return
    for profile_dir in sorted(profiles_dir.iterdir()):
        if not profile_dir.is_dir():
            continue
        active = read_active_mods(profile_dir)
        if mod_name in active:
            active.discard(mod_name)
            write_active_mods(profile_dir, active)

    # 3. Geteilte Mods aus Default mitziehen (Import erst hier, s. o.)
    from anvil.core import mod_owners, shared_mods
    shared_mods.remove_mod(profiles_dir, mod_name)
    mod_owners.remove_mod(profiles_dir, mod_name)
    from anvil.core import wardrobe
    wardrobe.remove_mod(profiles_dir, mod_name)
    from anvil.core import body_memory
    body_memory.remove_mod(profiles_dir, mod_name)
    from anvil.core import body_lists
    body_lists.remove_mod(profiles_dir, mod_name)
    from anvil.core import wardrobe_ids
    wardrobe_ids.remove_mod(profiles_dir, mod_name)


def merge_hidden_order(
    visible: list[str], previous: list[str], hidden: set[str],
) -> list[str]:
    """Reihe ausgeblendete Eintraege wieder an ihrem alten Platz ein.

    Die Mod-Liste zeigt nicht alles, was in der ``modlist.txt`` steht --
    gesperrte Frameworks und Charakter-Presets fehlen. Nach einem Umsortieren
    per Drag & Drop steht nur die sichtbare Reihenfolge fest. Haengt man den
    Rest einfach hinten an, rutschen die Presets unter den letzten Trenner der
    Datei, und ihre Zuordnung zum Trenner darueber ist dahin.

    Deshalb wird gemerkt, hinter welchem sichtbaren Nachbarn ein
    ausgeblendeter Eintrag vorher stand, und er landet wieder dort. Stand er
    ganz oben, bleibt er ganz oben.

    Args:
        visible: Neue Reihenfolge der sichtbaren Namen.
        previous: Vollstaendige Reihenfolge vor dem Umsortieren.
        hidden: Namen, die nicht in der Liste stehen.

    Returns:
        Vollstaendige Reihenfolge, sichtbare wie ausgeblendete.
    """
    if not hidden:
        return list(visible)

    # Zu jedem sichtbaren Namen die ausgeblendeten, die ihm vorher folgten
    anhang: dict[str | None, list[str]] = {}
    vorgaenger: str | None = None
    for name in previous:
        if name in hidden:
            anhang.setdefault(vorgaenger, []).append(name)
        else:
            vorgaenger = name

    ergebnis: list[str] = list(anhang.pop(None, []))
    for name in visible:
        ergebnis.append(name)
        ergebnis.extend(anhang.pop(name, []))
    # Nachbarn, die es nicht mehr gibt: der Rest kommt ans Ende, damit
    # kein Eintrag verlorengeht.
    for uebrig in anhang.values():
        ergebnis.extend(uebrig)
    return ergebnis


def keep_hidden_in_group(order: list[str], sep_index: int, own_end: int,
                         hidden: set[str], together=None) -> list[str]:
    """Ein Trenner wurde mitten in eine Gruppe gesetzt -- Unsichtbares dahinter
    bleibt in seiner alten Gruppe.

    Hinter dem Trenner (ab *own_end*, davor steht sein eigener Inhalt) bis zum
    naechsten Trenner geriete alles Unsichtbare unter ihn. Es wird vor den
    Trenner geholt -- aber nur, wenn das im Spiel nichts aendert: es springt
    ueber Mods hinweg und wechselt mit ihnen die Ladereihenfolge. Das darf
    nur, wer mit keiner von ihnen im aktuellen Profil zusammen an ist
    (*together*(a, b) -> bool; ohne Angabe nie).
    """
    if together is None:
        def together(_a, _b):
            return False
    ende = own_end
    while ende < len(order) and not order[ende].endswith("_separator"):
        ende += 1
    block = order[sep_index:own_end]
    hindernisse = [n for n in block[1:] if not n.endswith("_separator")]
    vor: list[str] = []
    rest: list[str] = []
    for name in order[own_end:ende]:
        if name in hidden and not any(together(name, h) for h in hindernisse):
            vor.append(name)
        else:
            rest.append(name)
            hindernisse.append(name)
    if not vor:
        return list(order)
    return order[:sep_index] + vor + block + rest + order[ende:]


def apply_visible_move(previous: list[str], visible_before: list[str],
                       visible_after: list[str],
                       moved: list[str] | None = None,
                       together=None) -> list[str]:
    """Nur das Gezogene bewegen -- alles Unsichtbare bleibt, wo es ist.

    Bei getrennten Profilen stehen die Mods der anderen Profile mitten in der
    Liste. Haengt man sie an einen sichtbaren Nachbarn, wandern sie mit,
    sobald der gezogen wird. Hier wird nur bestimmt, was sich bewegt hat
    (alles ausser der laengsten unveraenderten Folge), und genau das an
    seinen neuen Platz gesetzt: direkt hinter seinen sichtbaren Vorgaenger.

    Ein gezogener Trenner nimmt alles mit, was in der Datei unter ihm steht,
    auch Unsichtbares -- sonst blieben dessen Mods unter dem Trenner davor.

    Args:
        previous: Vollstaendige Reihenfolge vor dem Ziehen.
        visible_before: Sichtbare Reihenfolge vor dem Ziehen.
        visible_after: Sichtbare Reihenfolge nach dem Ziehen.
        moved: Was wirklich gezogen wurde. Ohne Angabe wird es geschaetzt --
            bei zwei vertauschten Nachbarn ist das nicht eindeutig.
        together: siehe ``keep_hidden_in_group`` -- fuer einen Trenner, der
            mitten in eine Gruppe gezogen wird.

    Returns:
        Vollstaendige neue Reihenfolge.
    """
    from difflib import SequenceMatcher

    if visible_before == visible_after:
        return list(previous)
    if moved:
        gezogen = set(moved)
        bewegt = [n for n in visible_after if n in gezogen]
    else:
        gleich: set[str] = set()
        matcher = SequenceMatcher(None, visible_before, visible_after,
                                  autojunk=False)
        for block in matcher.get_matching_blocks():
            gleich.update(visible_after[block.b:block.b + block.size])
        bewegt = [n for n in visible_after if n not in gleich]
    if not bewegt:
        return list(previous)

    # Einheiten: ein gezogener Trenner mit allem darunter, sonst der Eintrag
    einheit: dict[str, list[str]] = {}
    in_einheit: set[str] = set()
    for name in bewegt:
        if name in in_einheit:
            continue
        teile = [name]
        if name.endswith("_separator") and name in previous:
            for folgender in previous[previous.index(name) + 1:]:
                if folgender.endswith("_separator"):
                    break
                teile.append(folgender)
        elif name.endswith(_SUB_SUFFIX) and name in previous:
            # Unter-Trenner: sein Unterblock bis zum naechsten (Unter-)Trenner
            for folgender in previous[previous.index(name) + 1:]:
                if folgender.endswith(("_separator", _SUB_SUFFIX)):
                    break
                teile.append(folgender)
        einheit[name] = teile
        in_einheit.update(teile)

    ergebnis = [n for n in previous if n not in in_einheit]
    sichtbar = set(visible_after)
    davor: str | None = None  # sichtbarer Vorgaenger in der neuen Anzeige
    for name in visible_after:
        if name in einheit:
            # Hinter den Vorgaenger, ganz oben ohne ihn. Eine Mod kommt direkt
            # dahinter -- vor einen unsichtbaren Trenner-Block, sonst geriete
            # sie unter einen fremden Trenner. Ein Trenner kommt erst hinter
            # die unsichtbaren Mods, die dem Vorgaenger folgen: die gehoeren
            # zu dessen Trenner und duerfen nicht unter den neuen rutschen.
            pos = (ergebnis.index(davor) + 1
                   if davor is not None and davor in ergebnis else 0)
            if name.endswith(("_separator", _SUB_SUFFIX)):
                # Ein Trenner ueberspringt auch unsichtbare Unter-Trenner
                # (die gehoeren zum Trenner davor), ein Unter-Trenner nicht.
                halt = ("_separator",) if name.endswith("_separator") else ("_separator", _SUB_SUFFIX)
                while (pos < len(ergebnis) and ergebnis[pos] not in sichtbar
                       and not ergebnis[pos].endswith(halt)):
                    pos += 1
            ergebnis[pos:pos] = einheit[name]
            if name.endswith("_separator"):
                versteckt = set(previous) - sichtbar
                ergebnis = keep_hidden_in_group(
                    ergebnis, pos, pos + len(einheit[name]), versteckt, together)
        davor = name
    # Was nirgends hinpasste (sollte nicht vorkommen), geht nicht verloren
    for name in previous:
        if name not in ergebnis:
            ergebnis.append(name)
    return ergebnis
