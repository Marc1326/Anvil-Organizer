"""Load order and active mods of an instance.

``.profiles/modlist.txt`` holds the load order shared by all profiles,
each profile folder (e.g. ``.profiles/Default/``) holds its enabled mods
in ``active_mods.json``.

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
import sys
from pathlib import Path

_HEADER_V2 = "# Managed by Anvil Organizer v2\n"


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


def read_global_modlist(profiles_dir: Path) -> list[str]:
    """Read global ``modlist.txt`` from the .profiles directory.

    The global modlist contains only the load order (all mods listed).
    Active/inactive state comes from profile-specific active_mods.json.

    Args:
        profiles_dir: Path to the .profiles directory
                      (e.g. ``instance_path/.profiles/``).

    Returns:
        List of mod names in load order (first = highest priority).
    """
    modlist = profiles_dir / "modlist.txt"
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


def _is_separator_name(name: str) -> bool:
    """Check if a mod name represents a separator (ends with ``_separator``)."""
    return name.endswith("_separator")


def separator_label(name: str) -> str:
    """Der Trennername ohne die Endung ``_separator``.

    In der Liste steht ueberall der kurze Name -- in Meldungen darf
    nicht ploetzlich der Ordnername auftauchen.
    """
    if _is_separator_name(name):
        return name[: -len("_separator")]
    return name


def catch_all_position(order: list[str], catch_all: str) -> int:
    """Position, an der ein Neuzugang in *order* eingefuegt wird.

    Hinter dem Auffang-Trenner und hinter allem, was schon unter ihm
    haengt -- also vor dem naechsten Trenner. Ohne Auffang-Trenner
    bleibt es beim Listenende.

    Args:
        order: Ladereihenfolge, erster Eintrag = hoechste Prioritaet.
        catch_all: Ordnername des Auffang-Trenners, leer wenn keiner.

    Returns:
        0-basierter Index fuer ``list.insert()``.
    """
    if not catch_all or catch_all not in order:
        return len(order)

    pos = order.index(catch_all) + 1
    while pos < len(order) and not _is_separator_name(order[pos]):
        pos += 1
    return pos


def write_global_modlist(profiles_dir: Path, mod_names: list[str]) -> None:
    """Write global ``modlist.txt`` to the .profiles directory.

    All mods are written with '+' prefix (order-only, no enabled state).
    Uses the v2 header to indicate the new separator-before-mods format.

    Args:
        profiles_dir: Path to the .profiles directory.
        mod_names: List of mod names in desired load order.
    """
    modlist = profiles_dir / "modlist.txt"

    lines = [_HEADER_V2]
    for name in mod_names:
        lines.append(f"+{name}\n")

    try:
        profiles_dir.mkdir(parents=True, exist_ok=True)
        modlist.write_text("".join(lines), encoding="utf-8")
    except OSError as exc:
        print(
            f"mod_list_io: failed to write {modlist}: {exc}",
            file=sys.stderr,
        )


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
    """Rename a mod in global modlist.txt and active_mods.json in ALL profiles.

    Args:
        profiles_dir: Path to the .profiles directory.
        old_name: Current mod name.
        new_name: New mod name.
    """
    # 1. Update global modlist.txt
    order = read_global_modlist(profiles_dir)
    updated = [new_name if n == old_name else n for n in order]
    write_global_modlist(profiles_dir, updated)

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
    from anvil.core import shared_mods
    shared_mods.rename_mod(profiles_dir, old_name, new_name)


def remove_mod_globally(profiles_dir: Path, mod_name: str) -> None:
    """Remove a mod from global modlist.txt and active_mods.json in ALL profiles.

    Args:
        profiles_dir: Path to the .profiles directory.
        mod_name: Name of the mod to remove.
    """
    # 1. Update global modlist.txt
    order = read_global_modlist(profiles_dir)
    filtered = [n for n in order if n != mod_name]
    if len(filtered) != len(order):
        write_global_modlist(profiles_dir, filtered)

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
    from anvil.core import shared_mods
    shared_mods.remove_mod(profiles_dir, mod_name)


def merge_hidden_order(
    visible: list[str], previous: list[str], hidden: set[str],
    anchor_next: set[str] = frozenset(),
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

    Eintraege in *anchor_next* haengen stattdessen am naechsten sichtbaren
    Nachbarn. Das brauchen ausgeblendete Trenner (geteilte Mods aus Default):
    hinter dem Vorgaenger eingereiht, wuerde eine dorthin gezogene Mod unter
    den unsichtbaren Trenner rutschen.

    Args:
        visible: Neue Reihenfolge der sichtbaren Namen.
        previous: Vollstaendige Reihenfolge vor dem Umsortieren.
        hidden: Namen, die nicht in der Liste stehen.
        anchor_next: Teil von *hidden*, der vor seinem Nachfolger bleibt.

    Returns:
        Vollstaendige Reihenfolge, sichtbare wie ausgeblendete.
    """
    if not hidden:
        return list(visible)

    # Zu jedem sichtbaren Namen die ausgeblendeten, die ihm vorher folgten
    # bzw. (anchor_next) ihm vorausgingen.
    anhang: dict[str | None, list[str]] = {}
    davor: dict[str, list[str]] = {}
    wartend: list[str] = []
    vorgaenger: str | None = None
    for name in previous:
        if name in hidden:
            if name in anchor_next:
                wartend.append(name)
            elif wartend:
                # Hinter einem wartenden Eintrag bleibt die Reihenfolge
                wartend.append(name)
            else:
                anhang.setdefault(vorgaenger, []).append(name)
        else:
            if wartend:
                davor.setdefault(name, []).extend(wartend)
                wartend = []
            vorgaenger = name

    ergebnis: list[str] = list(anhang.pop(None, []))
    for name in visible:
        ergebnis.extend(davor.pop(name, []))
        ergebnis.append(name)
        ergebnis.extend(anhang.pop(name, []))
    # Nachbarn, die es nicht mehr gibt: der Rest kommt ans Ende, damit
    # kein Eintrag verlorengeht.
    for uebrig in davor.values():
        ergebnis.extend(uebrig)
    for uebrig in anhang.values():
        ergebnis.extend(uebrig)
    ergebnis.extend(wartend)
    return ergebnis
