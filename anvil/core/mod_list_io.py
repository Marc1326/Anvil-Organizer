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
    from anvil.core import mod_owners, shared_mods
    shared_mods.rename_mod(profiles_dir, old_name, new_name)
    mod_owners.rename_mod(profiles_dir, old_name, new_name)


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
    from anvil.core import mod_owners, shared_mods
    shared_mods.remove_mod(profiles_dir, mod_name)
    mod_owners.remove_mod(profiles_dir, mod_name)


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


def keep_hidden_in_group(order: list[str], sep_index: int, own_end: int,
                         hidden: set[str], together=None,
                         pulled: list[str] | None = None) -> list[str]:
    """Ein Trenner wurde mitten in eine Gruppe gesetzt -- Unsichtbares dahinter
    bleibt in seiner alten Gruppe.

    Hinter dem Trenner (ab *own_end*, davor steht sein eigener Inhalt) bis zum
    naechsten Trenner geriete alles Unsichtbare unter ihn. Es wird vor den
    Trenner geholt -- aber nur, wenn das im Spiel nichts aendert: es springt
    ueber Mods hinweg und wechselt mit ihnen die Ladereihenfolge. Das darf
    nur, wer mit keiner von ihnen in einem Profil zusammen an ist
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
    if pulled is not None:
        pulled.extend(vor)
    return order[:sep_index] + vor + block + rest + order[ende:]


def apply_visible_move(previous: list[str], visible_before: list[str],
                       visible_after: list[str],
                       moved: list[str] | None = None,
                       together=None, together_net=None) -> list[str]:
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
        together_net: dasselbe fuers Sicherheitsnetz (ohne Angabe: *together*).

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
        einheit[name] = teile
        in_einheit.update(teile)

    ergebnis = [n for n in previous if n not in in_einheit]
    sichtbar = set(visible_after)
    vorgeholt: list[str] = []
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
            if name.endswith("_separator"):
                while (pos < len(ergebnis) and ergebnis[pos] not in sichtbar
                       and not ergebnis[pos].endswith("_separator")):
                    pos += 1
            ergebnis[pos:pos] = einheit[name]
            if name.endswith("_separator"):
                versteckt = set(previous) - sichtbar
                ergebnis = keep_hidden_in_group(
                    ergebnis, pos, pos + len(einheit[name]), versteckt, together,
                    vorgeholt)
        davor = name
    # Was nirgends hinpasste (sollte nicht vorkommen), geht nicht verloren
    for name in previous:
        if name not in ergebnis:
            ergebnis.append(name)
    gezogen_sichtbar = {n for teile in einheit.values() for n in teile if n in sichtbar}
    bewegt = in_einheit | set(vorgeholt)
    netz = together_net if together_net is not None else together
    return _keep_load_order(ergebnis, previous, sichtbar, gezogen_sichtbar, netz,
                            bewegt)


def _keep_load_order(ergebnis: list[str], previous: list[str], sichtbar: set[str],
                     gezogen: set[str], together,
                     bewegt: set[str] | None = None) -> list[str]:
    """Sicherheitsnetz: die Ladereihenfolge anderer Profile bleibt, wie sie war.

    Eine unsichtbare Mod darf mit einem Trenner wandern oder vor ihn geholt
    werden -- aber nie so, dass sie mit einer Mod, mit der sie in einem
    Profil zusammen an ist, die Reihenfolge tauscht. Nur was der Nutzer
    selbst gezogen hat, darf das. Wer doch getauscht hat, kommt an seinen
    alten Platz zurueck (hinter seinen alten Vorgaenger unter dem, was
    stehen geblieben ist).
    """
    if together is None:
        return ergebnis
    alt = {n: i for i, n in enumerate(previous)}

    def ist_mod(n: str) -> bool:
        return not n.endswith("_separator")

    versteckt = [n for n in previous if n not in sichtbar and ist_mod(n)]
    pruefbar = [n for n in previous if ist_mod(n) and n not in gezogen]
    partner = {h: [x for x in pruefbar if x != h and together(h, x)]
               for h in versteckt}
    # Fest: was sicher in alter Reihenfolge steht -- alles, was nicht bewegt
    # wurde (auch Unsichtbares und Trenner), und was hier schon
    # zurueckgesetzt wurde. Zurueckgesetzt wird nur Bewegtes.
    if bewegt is None:
        bewegt = set(gezogen) | {n for n in previous if n not in sichtbar}
    fest = {n for n in previous if n not in bewegt}
    for _ in range(len(versteckt) + 1):
        pos = {n: i for i, n in enumerate(ergebnis)}
        falsch = next((h for h in versteckt if h not in fest and any(
            (alt[h] < alt[x]) != (pos[h] < pos[x]) for x in partner[h])), None)
        if falsch is None:
            break
        ergebnis.remove(falsch)
        anker = None
        for n in reversed(previous[:alt[falsch]]):
            if n in fest:
                anker = n
                break
        stelle = ergebnis.index(anker) + 1 if anker is not None else 0
        ergebnis.insert(stelle, falsch)
        fest.add(falsch)
    return ergebnis
