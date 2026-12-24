"""Körper-Listen: jeder Körper-Knopf hat seine eigene Reihenfolge (Haupt-Profil).

In die Liste eines Körpers kommen seine Körper-Mod und die Mods aus Default,
bei denen die Reihenfolge zählt. Eine Mod darf in mehreren Listen stehen. Ins
Spiel geht nur die Liste des aktiven Körpers, und zwar über Default -- was in
irgendeiner Körper-Liste steht, geht aus Default selbst nicht mehr ins Spiel.

Ablage::

    .profiles/Default/bodies/state.json              {"version": 1, "active": "Körper-Mod"}
    .profiles/Default/bodies/<Körper-Mod>/modlist.txt
    .profiles/Default/bodies/<Körper-Mod>/active_mods.json

``modlist.txt`` von Default behält jede Mod an ihrem alten Platz; nimmt man sie
aus der letzten Liste, steht sie wieder dort. ``active_mods.json`` von Default
sagt weiter, was gerade an ist -- je Liste ist gemerkt, was dort an sein soll.
Ohne ``state.json`` sind die Listen nicht eingerichtet, alles läuft wie vorher.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from anvil.core.mod_list_io import (
    read_active_mods, read_plain_modlist, read_profile_modlist, write_active_mods,
    write_plain_modlist,
)

DEFAULT_PROFILE = "Default"
DIR = "bodies"
STATE = "state.json"


def root(profiles_dir: Path) -> Path:
    return Path(profiles_dir) / DEFAULT_PROFILE / DIR


def folder(profiles_dir: Path, body: str) -> Path:
    return root(profiles_dir) / body


def ready(profiles_dir: Path) -> bool:
    """Sind die Listen eingerichtet?"""
    return (root(profiles_dir) / STATE).is_file()


def stored_active(profiles_dir: Path) -> str:
    try:
        data = json.loads((root(profiles_dir) / STATE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    name = data.get("active") if isinstance(data, dict) else ""
    return name if isinstance(name, str) else ""


def set_active(profiles_dir: Path, body: str) -> None:
    ziel = root(profiles_dir) / STATE
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_name(STATE + ".anvil_tmp")
    tmp.write_text(json.dumps({"version": 1, "active": body}, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    os.replace(tmp, ziel)


def _raw(profiles_dir: Path) -> dict[str, list[str]]:
    try:
        ordner = sorted(p for p in root(profiles_dir).iterdir() if p.is_dir() and not p.is_symlink())
    except OSError:
        return {}
    return {p.name: read_plain_modlist(p) for p in ordner}


def _of_default(profiles_dir: Path) -> set[str]:
    """Mods, die es gibt und die gerade Default gehören."""
    from anvil.core import mod_owners
    owners = mod_owners.load_owners(profiles_dir)
    da = read_profile_modlist(Path(profiles_dir) / DEFAULT_PROFILE, Path(profiles_dir))
    return {n for n in da if n not in owners and not n.endswith("separator")}


def load(profiles_dir: Path) -> dict[str, list[str]]:
    """{Körper-Mod: Reihenfolge}. Leer, solange nichts eingerichtet ist. Es zählt
    nur, was es noch gibt und Default gehört; der Körper steht immer in seiner Liste."""
    if not ready(profiles_dir):
        return {}
    da = _of_default(profiles_dir)
    out = {}
    for body, names in _raw(profiles_dir).items():
        if body not in da:
            continue        # der Körper ist weg oder liegt in einem anderen Profil: Liste ruht
        names = [n for n in names if n in da]
        out[body] = names if body in names else [*names, body]
    return out


def save(profiles_dir: Path, body: str, names: list[str]) -> None:
    """Reihenfolge schreiben. Was gerade in einem anderen Profil liegt, behält
    seinen Platz. OSError, wenn das nicht geht."""
    names = list(names)
    da = _of_default(profiles_dir)
    vorher = ""
    for n in read_plain_modlist(folder(profiles_dir, body)):
        if n not in da and n not in names:
            names.insert(names.index(vorher) + 1 if vorher in names else 0, n)
        vorher = n
    _write(profiles_dir, body, names)


def _write(profiles_dir: Path, body: str, names: list[str]) -> None:
    names = list(dict.fromkeys(n for n in names if not n.endswith("separator")))
    if body not in names:
        names.append(body)
    ziel = folder(profiles_dir, body)
    ziel.mkdir(parents=True, exist_ok=True)
    if not write_plain_modlist(ziel, names):
        raise OSError(f"{ziel}: modlist.txt")


def load_on(profiles_dir: Path, body: str) -> set[str]:
    return read_active_mods(folder(profiles_dir, body))


def save_on(profiles_dir: Path, body: str, on: set[str]) -> None:
    """An/Aus schreiben; was gerade in einem anderen Profil liegt, bleibt gemerkt."""
    _write_on(profiles_dir, body, set(on) | (load_on(profiles_dir, body) - _of_default(profiles_dir)))


def _write_on(profiles_dir: Path, body: str, on: set[str]) -> None:
    ziel = folder(profiles_dir, body)
    ziel.mkdir(parents=True, exist_ok=True)
    write_active_mods(ziel, set(on))


def active_body(profiles_dir: Path, on: set[str], lists: dict[str, list[str]] | None = None) -> str:
    """Körper, dessen Liste gilt: der eingeschaltete, sonst der zuletzt gewählte."""
    lists = load(profiles_dir) if lists is None else lists
    gemerkt = stored_active(profiles_dir)
    an = [b for b in lists if b in on]
    if an:
        return gemerkt if gemerkt in an else an[0]
    return gemerkt if gemerkt in lists else ""


def members(lists: dict[str, list[str]]) -> set[str]:
    return {n for names in lists.values() for n in names}


def outside(lists: dict[str, list[str]], active: str) -> set[str]:
    """Was nur in Listen anderer Körper steht: jetzt nicht im Spiel."""
    return members(lists) - set(lists.get(active, ()))


def remember(profiles_dir: Path, on: set[str]) -> None:
    """An/Aus der geltenden Liste nach einer Änderung in Default merken. Ist
    schon ein anderer Körper an, gilt noch keine -- der Wechsel kommt erst."""
    lists = load(profiles_dir)
    body = active_body(profiles_dir, on, lists)
    if body and body == stored_active(profiles_dir):
        neu = on & set(lists[body])
        if neu != load_on(profiles_dir, body):
            save_on(profiles_dir, body, neu)


def switch(profiles_dir: Path, on: set[str], new: str, remember_old: bool = True) -> set[str]:
    """Liste von *new* gilt ab jetzt. Gibt das neue An von Default zurück.
    *remember_old* aus: *on* ist nicht mehr der Stand des alten Körpers."""
    lists = load(profiles_dir)
    alt = stored_active(profiles_dir)
    if remember_old and alt in lists and alt != new:
        # Was seit dem letzten Merken dazukam (z. B. aus einem anderen Profil zurück)
        save_on(profiles_dir, alt, on & set(lists[alt]))
    if new not in lists:
        save(profiles_dir, new, [new])
        save_on(profiles_dir, new, {new})
        lists[new] = [new]
    set_active(profiles_dir, new)
    an = (load_on(profiles_dir, new) & set(lists[new])) | {new}
    save_on(profiles_dir, new, an)
    return (on - members(lists)) | an


def set_membership(profiles_dir: Path, name: str, bodies: set[str], order: list[str],
                   on: set[str]) -> bool:
    """*name* steht danach genau in den Listen *bodies*. *order*: Reihenfolge von
    Default -- danach richtet sich der Platz in einer neuen Liste. *on*: An von
    Default. Gibt zurück, ob die Mod in Default danach an ist."""
    lists = load(profiles_dir)
    vorher = {b for b, names in lists.items() if name in names}
    aktiv = active_body(profiles_dir, on, lists)
    hier = not vorher or aktiv in vorher        # ihr Schalter in Default gilt
    an_vorher = name in on if hier else any(name in load_on(profiles_dir, b) for b in vorher)
    for body in lists:
        if name == body:
            continue
        if body in bodies and body not in vorher:
            save(profiles_dir, body, insert_like(lists[body], name, order))
            save_on(profiles_dir, body, load_on(profiles_dir, body) | ({name} if an_vorher else set()))
        elif body not in bodies and body in vorher:
            save(profiles_dir, body, [n for n in lists[body] if n != name])
            save_on(profiles_dir, body, load_on(profiles_dir, body) - {name})
    return an_vorher and (not bodies or aktiv in bodies)


def insert_like(names: list[str], name: str, order: list[str]) -> list[str]:
    """*name* so einfügen, wie er in *order* zu den anderen steht."""
    if name in names:
        return list(names)
    rang = {n: i for i, n in enumerate(order)}
    platz = rang.get(name, -1)
    for i, n in enumerate(names):
        if rang.get(n, len(rang)) > platz:
            return [*names[:i], name, *names[i:]]
    return [*names, name]


def news(lists: dict[str, list[str]], source: str, target: str) -> int:
    """Wie viele Mods *target* von *source* neu bekäme (siehe ``copy``)."""
    return len(set(lists.get(source, ())) - set(lists) - set(lists.get(target, ())))


def copy(profiles_dir: Path, source: str, target: str) -> int:
    """Mods von *source* in der Reihenfolge dort nach *target* übernehmen. Was
    *target* sonst noch hatte, bleibt dahinter. Gibt die Zahl der neuen zurück."""
    lists = load(profiles_dir)
    if source == target or source not in lists or target not in lists:
        return 0
    alt = lists[target]
    neu = [target if n == source else n for n in lists[source] if n not in lists or n == source]
    dazu = set(neu) - set(alt)
    neu += [n for n in alt if n not in neu]
    save(profiles_dir, target, neu)
    save_on(profiles_dir, target,
            load_on(profiles_dir, target) | (load_on(profiles_dir, source) & dazu))
    return len(dazu)


def suggest(bodies: list[str], memory: dict[str, dict[str, bool]], active: str,
            on: set[str], order: list[str], leave_out: set[str]) -> dict[str, list[str]]:
    """Vorschlag fürs Einrichten: Mods, die Anvil bei einem Körper an und bei
    einem anderen aus kennt -- je Körper die, die dort an waren."""
    staende = {b: {m for m, an in memory[b].items() if an} for b in bodies if b in memory}
    if active in bodies:
        staende[active] = set(on)
    bekannt = {b: set(memory.get(b, ())) | (set(order) if b == active else set()) for b in staende}
    out = {}
    for body in bodies:
        eigen = {m for m in staende.get(body, ())
                 if m not in bodies and m not in leave_out
                 and any(m in bekannt[b] and m not in an
                         for b, an in staende.items() if b != body)}
        out[body] = [n for n in order if n in eigen or n == body]
        if body not in out[body]:
            out[body].append(body)
    return out


def _was_on(name: str, body: str, memory: dict[str, dict[str, bool]], active: str,
            on: set[str]) -> bool:
    """Wäre *name* bisher mit *body* an? Ohne Gedächtnis bleibt beim Wechsel alles, wie es ist."""
    return name in on if body == active else memory.get(body, {}).get(name, name in on)


def keep_winners(lists: dict[str, list[str]], memory: dict[str, dict[str, bool]], active: str,
                 on: set[str], order: list[str], leave_out: set[str], files) -> dict[str, list[str]]:
    """Vorschlag ergänzen: Eine Mod, die bisher über einer aus der Liste stand
    und dieselben Dateien bringt, würde sonst plötzlich verlieren. Sie kommt in
    die Listen aller Körper -- so bleibt sie auch überall im Spiel.
    *files*: Name -> Menge von Dateien."""
    out = {b: list(n) for b, n in lists.items()}
    rang = {n: i for i, n in enumerate(order)}
    raus = set(leave_out) | set(lists)
    offen = [(b, n) for b, names in out.items() for n in names]
    while offen:
        body, name = offen.pop()
        eigene = files(name)
        if not eigene:
            continue
        for n in order[:rang.get(name, 0)]:
            if (n in raus or n in out[body] or not _was_on(n, body, memory, active, on)
                    or eigene.isdisjoint(files(n))):
                continue
            for b in out:
                if n not in out[b]:
                    out[b] = insert_like(out[b], n, order)
                    offen.append((b, n))
    return out


def create(profiles_dir: Path, lists: dict[str, list[str]], memory: dict[str, dict[str, bool]],
           active: str, on: set[str]) -> set[str]:
    """Listen anlegen. Gibt das neue An von Default zurück."""
    for body in _raw(profiles_dir):
        if body not in lists:       # Rest von früher
            shutil.rmtree(folder(profiles_dir, body), ignore_errors=True)
    for body, names in lists.items():
        _write(profiles_dir, body, names)
        # An ist in einer Liste, was bei ihrem Körper an war; der Körper immer
        _write_on(profiles_dir, body,
                  {n for n in names if _was_on(n, body, memory, active, on)} | {body})
    set_active(profiles_dir, active)        # zuletzt: erst jetzt gelten sie
    if active not in lists:
        return on - {n for names in lists.values() for n in names}
    if active not in on:
        save_on(profiles_dir, active, load_on(profiles_dir, active) - {active})
    return on - outside(lists, active)


def rename_mod(profiles_dir: Path, old: str, new: str) -> None:
    alt, neu = folder(profiles_dir, old), folder(profiles_dir, new)
    if alt.is_dir() and not neu.exists():
        os.replace(alt, neu)
    for body, names in _raw(profiles_dir).items():
        if old in names:
            _write(profiles_dir, body, [new if n == old else n for n in names])
        an = load_on(profiles_dir, body)
        if old in an:
            _write_on(profiles_dir, body, (an - {old}) | {new})
    if stored_active(profiles_dir) == old:
        set_active(profiles_dir, new)


def remove_mod(profiles_dir: Path, name: str) -> None:
    ordner = folder(profiles_dir, name)
    if name and ordner.is_dir() and not ordner.is_symlink() and ordner.parent == root(profiles_dir):
        shutil.rmtree(ordner, ignore_errors=True)
    for body, names in _raw(profiles_dir).items():
        if name in names:
            _write(profiles_dir, body, [n for n in names if n != name])
        an = load_on(profiles_dir, body)
        if name in an:
            _write_on(profiles_dir, body, an - {name})
    if stored_active(profiles_dir) == name:
        set_active(profiles_dir, "")
