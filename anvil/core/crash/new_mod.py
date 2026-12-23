"""Prüfung für gerade installierte oder eingeschaltete Mods (Cyberpunk).

Dieselben Regeln wie auf der Seite „Reihenfolge“, aber nur Funde, an denen eine der
neuen Mods beteiligt ist. Liest Dateien -- gehört in den Hintergrund.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from anvil.core.crash import order_check, order_rules as R, overlap, overlap_scan, superseded
from anvil.core.crash.model import OrderFinding
from anvil.core.crash.order_check import OrderMod

_KEY_MESHES = {*R.BODY_MESH.values(), R.ARMS_MESH}


@dataclass
class NewModInput:
    new: list[str]                      # Ordnernamen der neuen Mods
    mods: list[OrderMod]                # alle eingeschalteten und die neuen, mit Platz und Archiven
    mods_dir: Path
    base: Path                          # Ordner des Crash-Helpers
    domain: str = ""
    requirements: Path | None = None
    read_meta: bool = False             # Merker und eigene Zielordner erst aus der meta.ini lesen
    separators: list[tuple[int, str]] = field(default_factory=list)   # (Platz, Trenner), für read_meta
    on: set[str] = field(default_factory=set)            # welche der neuen wirklich schon an sind
    profiles: dict[str, str] = field(default_factory=dict)   # Haupt-Profil: Mod -> Profil
    one_body: bool = False              # noch aus: beim Einschalten nimmt Anvil den alten Körper selbst heraus


def is_body(m: OrderMod) -> bool:
    return any(R.BODY_MESH["f"] in hs for hs in m.archives.values())


def _drop_old_body(d: NewModInput, mods: list[OrderMod]) -> list[OrderMod]:
    """Ein neuer Körper löst den alten im selben Profil ab: der zählt dann nicht mehr mit."""
    fresh = [m.name for m in mods if m.name in d.new and is_body(m)]
    if not d.one_body or not fresh:
        return mods
    home = d.profiles.get(fresh[0], "")
    return [m for m in mods if m.name == fresh[0] or not is_body(m) or d.profiles.get(m.name, "") != home]


def _fill_from_meta(d: NewModInput) -> list[OrderMod]:
    """Haupt-Profil: „Dateinamen nicht ändern“ und Trenner mit eigenem Zielordner nachlesen."""
    from anvil.core.mod_metadata import read_meta_ini
    own = {name: bool(read_meta_ini(d.mods_dir / name).get("deploy_path", "")) for _p, name in d.separators}
    seps = sorted(d.separators)
    out = []
    i, away = 0, False
    for m in sorted(d.mods, key=lambda x: x.pos):
        while i < len(seps) and seps[i][0] < m.pos:
            away = own[seps[i][1]]
            i += 1
        if away:
            continue
        m.keeps_names = str(read_meta_ini(d.mods_dir / m.name).get("keep_file_names", "")).strip().lower() \
            in ("1", "true", "yes")
        out.append(m)
    return out


def _order_findings(new: set[str], mods: list[OrderMod], mods_dir: Path) -> list[OrderFinding]:
    """Reihenfolge-Regeln, nur mit den Mods, die sich mit den neuen eine Datei teilen."""
    mine = set()
    feet = False
    for m in mods:
        if m.name in new:
            mine |= {h for hs in m.archives.values() for h in hs}
            feet = feet or bool(R.FEET_MOD.search(m.words))
    if not mine and not feet:
        return []
    wanted = mine | _KEY_MESHES
    near = [m for m in mods if m.name in new or any(not wanted.isdisjoint(hs) for hs in m.archives.values())
            or (feet and R.FEET_MOD.search(m.words))]
    return order_check.run(near, mods_dir)


def _overlap_findings(d: NewModInput, mods: list[OrderMod], accepted: set[str], stop) -> list[OrderFinding]:
    """„Stören sich“: erst schnell die Gegner suchen, dann nur für sie die Funde bauen."""
    here = [m for m in mods if (d.mods_dir / m.name).is_dir()]
    touch = overlap_scan.touches(d.mods_dir, [m.name for m in here], d.base / overlap_scan.CACHE_FILE, stop)
    if stop():
        return []
    touch = overlap_scan.effective(touch)
    # Nexus-Nummer, Übersetzung und Voraussetzungen wie auf der Seite -- sonst wären
    # Zusatz-Dateien derselben Nexus-Mod hier eine Störung und dort nicht
    infos = overlap.with_requirements(overlap.with_nexus(
        [overlap.mod_info(d.mods_dir, m.name, m.pos, m.label) for m in here],
        superseded.load_cache(d.base / superseded.CACHE_FILE)), d.requirements, d.domain)
    pos = {m.name: m.pos for m in here}
    names = set(d.new)
    out: list[OrderFinding] = []
    seen: set[str] = set()
    for mod in (m for m in infos if m.name in names):
        others = [m for m in infos if m.name != mod.name]
        hits = {m.name for m in overlap.against(mod, touch[mod.name], others, touch, accepted, pos)}
        near = [m for m in others if m.name in hits
                or (m.nexus_id and m.nexus_id in mod.replaced_by + mod.incompatible)
                or (mod.nexus_id and mod.nexus_id in m.replaced_by + m.incompatible)]
        for f in overlap.check([mod, *near], touch, None, accepted, d.domain):
            if mod.name in f.mods and f.key not in seen:
                seen.add(f.key)
                out.append(f)
    return out


def check(d: NewModInput, stop=lambda: False) -> list[OrderFinding]:
    """Funde mit den neuen Mods, wichtigste zuerst. „Nicht mehr melden“ und Hinweise fallen weg."""
    mods = _drop_old_body(d, _fill_from_meta(d) if d.read_meta else d.mods)
    new = {n for n in d.new if any(m.name == n for m in mods)}
    if not new:
        return []
    accepted = overlap.load_accepted(d.base)
    found = _order_findings(new, mods, d.mods_dir)
    if not stop():
        d = NewModInput(sorted(new), mods, d.mods_dir, d.base, d.domain, d.requirements)
        found = overlap.merge(found, _overlap_findings(d, mods, accepted, stop))
    level = {"high": 0, "medium": 1}
    return sorted((f for f in found if f.group != "hint" and new & set(f.mods) and f.key not in accepted),
                  key=lambda f: level.get(f.level, 2))
