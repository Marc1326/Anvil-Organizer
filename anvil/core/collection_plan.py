"""Nexus-Collections: was schon da ist, Reihenfolge, FOMOD-Auswahl.

Reine Logik ohne Oberflaeche -- getestet in tests/test_collections.py.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field

from anvil.core.fomod_parser import FomodConfig, FomodPlugin, evaluate_conditions
from anvil.core.nexus_collections import Collection, CollectionMod

# Nach der Installation liegen Archiv (Download-Ordner) und Mod (.mods) da;
# entpackt wird je Mod einzeln -- dafuer kommt die groesste Mod einmal dazu
PLATZ_FAKTOR = 2


@dataclass
class InstalledMod:
    folder: str
    mod_id: int
    file_id: int


@dataclass
class PlanItem:
    mod: CollectionMod
    index: int                 # Platz in der Collection
    status: str                # have | new | manual
    folder: str = ""           # bei have: der vorhandene Ordner
    selected: bool = True
    known_all: list[str] = field(default_factory=list)   # alle Ordner mit dieser Datei
    other: str = ""            # dieselbe Mod liegt in einer anderen Datei/Fassung da


def build_plan(coll: Collection, installed: list[InstalledMod]) -> list[PlanItem]:
    """Jede Mod der Collection: vorhanden, neu zu laden oder nur von Hand."""
    vorhanden: dict[tuple[int, int], list[str]] = {}
    je_mod: dict[int, str] = {}
    for m in installed:
        if m.mod_id > 0 and m.file_id > 0:
            vorhanden.setdefault((m.mod_id, m.file_id), []).append(m.folder)
        if m.mod_id > 0:
            je_mod.setdefault(m.mod_id, m.folder)
    plan = []
    for i, mod in enumerate(coll.mods):
        if mod.source_type != "nexus" or mod.mod_id <= 0 or mod.file_id <= 0 or mod.extras:
            status, ordner = "manual", ""
        elif (mod.mod_id, mod.file_id) in vorhanden:
            status, ordner = "have", vorhanden[(mod.mod_id, mod.file_id)][0]
        else:
            status, ordner = "new", ""
        andere = je_mod.get(mod.mod_id, "") if status == "new" else ""
        plan.append(PlanItem(mod, i, status, ordner,
                             selected=not mod.optional and status != "manual",
                             known_all=list(vorhanden.get((mod.mod_id, mod.file_id), []))
                             if status == "have" else [],
                             other=andere))
    return plan


def needed_bytes(plan: list[PlanItem], local: set | frozenset = frozenset()) -> int:
    """Platz fuer die gewaehlten neuen Mods; *local*: (Mod, Datei) schon geladen."""
    summe = groesste = 0
    for p in plan:
        if p.selected and p.status == "new":
            schon = (p.mod.mod_id, p.mod.file_id) in local
            summe += p.mod.size * (PLATZ_FAKTOR - 1 if schon else PLATZ_FAKTOR)
            groesste = max(groesste, p.mod.size)
    return summe + groesste


def minimum_bytes(plan: list[PlanItem]) -> int:
    """Darunter passt die Collection sicher nicht (jede neue Mod einmal in .mods)."""
    return sum(p.mod.size for p in plan if p.selected and p.status == "new")


# ── Reihenfolge ──────────────────────────────────────────────────────────

def _finde(mods: list[CollectionMod], ref: dict) -> int | None:
    md5 = str(ref.get("fileMD5") or "").lower()
    if md5:
        for i, m in enumerate(mods):
            if m.md5 == md5:
                return i
    name = str(ref.get("logicalFileName") or "").casefold()
    if name:
        for i, m in enumerate(mods):
            if m.logical_name.casefold() == name:
                return i
    return None


def deploy_order(coll: Collection) -> list[int]:
    """Reihenfolge zum Ausbringen: die spaetere gewinnt.

    Grundlage ist die Phase (so installiert der Autor) und der Platz in der
    Liste; die Regeln „vor“/„nach“ gehen vor. Widersprechen sich Regeln,
    bleibt fuer den Rest die Grundreihenfolge.
    """
    mods = coll.mods
    n = len(mods)
    basis = sorted(range(n), key=lambda i: (mods[i].phase, i))
    rang = {idx: pos for pos, idx in enumerate(basis)}
    nach: dict[int, set[int]] = {i: set() for i in range(n)}
    for regel in coll.rules:
        if regel.kind not in ("before", "after"):
            continue
        q, z = _finde(mods, regel.source), _finde(mods, regel.reference)
        if q is None or z is None or q == z:
            continue
        frueh, spaet = (q, z) if regel.kind == "before" else (z, q)
        nach[frueh].add(spaet)
    eingang = {i: 0 for i in range(n)}
    for kinder in nach.values():
        for k in kinder:
            eingang[k] += 1
    bereit = [(rang[i], i) for i in range(n) if eingang[i] == 0]
    heapq.heapify(bereit)
    ergebnis: list[int] = []
    while bereit:
        _, i = heapq.heappop(bereit)
        ergebnis.append(i)
        for k in nach[i]:
            eingang[k] -= 1
            if eingang[k] == 0:
                heapq.heappush(bereit, (rang[k], k))
    if len(ergebnis) < n:
        gesehen = set(ergebnis)
        ergebnis += [i for i in basis if i not in gesehen]
    return ergebnis


def anvil_order(coll: Collection) -> list[int]:
    """In Anvil gewinnt die oberste Mod -- also umgekehrt."""
    return list(reversed(deploy_order(coll)))


# ── FOMOD ────────────────────────────────────────────────────────────────

def _gleich(a: str, b: str) -> bool:
    return (a or "").strip().casefold() == (b or "").strip().casefold()


def _vorgabe(gruppe) -> list[int] | None:
    """Ohne Angabe des Autors: nur was der Assistent selbst festlegt."""
    if gruppe.group_type == "SelectAll":
        return list(range(len(gruppe.plugins)))
    pflicht = [i for i, p in enumerate(gruppe.plugins) if p.type_name == "Required"]
    if pflicht:
        return pflicht
    if gruppe.group_type in ("SelectExactlyOne", "SelectAtLeastOne"):
        return None
    return []


def _waehle(gruppe, wahl: list) -> list[int] | None:
    indizes: list[int] = []
    for c in wahl:
        if not isinstance(c, dict):
            return None
        treffer = [i for i, p in enumerate(gruppe.plugins) if _gleich(p.name, str(c.get("name", "")))]
        if len(treffer) > 1:
            idx = c.get("idx")
            treffer = [idx] if isinstance(idx, int) and idx in treffer else treffer[:1]
        if not treffer:
            return None
        if treffer[0] not in indizes:
            indizes.append(treffer[0])
    if gruppe.group_type == "SelectAll":
        return list(range(len(gruppe.plugins)))
    if gruppe.group_type in ("SelectAny", "SelectAtLeastOne"):
        # Pflicht-Optionen nimmt auch der Assistent immer mit
        indizes += [i for i, p in enumerate(gruppe.plugins)
                    if p.type_name == "Required" and i not in indizes]
    if gruppe.group_type in ("SelectExactlyOne", "SelectAtMostOne") and len(indizes) > 1:
        return None
    if gruppe.group_type in ("SelectExactlyOne", "SelectAtLeastOne") and not indizes:
        return None
    return indizes


def fomod_selection(config: FomodConfig, options: list
                    ) -> tuple[dict[int, dict[int, list[int]]], list[FomodPlugin], dict[str, str]] | None:
    """Die Auswahl des Autors auf diesen FOMOD uebertragen.

    Vortex merkt sich Schritte, Gruppen und Optionen mit Namen. Passt etwas
    nicht (die Mod hat sich geaendert), None: dann waehlt der Nutzer selbst.
    """
    schritte = [o for o in options if isinstance(o, dict)]
    benutzt: set[int] = set()
    auswahl: dict[int, dict[int, list[int]]] = {}
    flags: dict[str, str] = {}
    gewaehlt: list[FomodPlugin] = []
    for si, step in enumerate(config.install_steps):
        if step.visible_conditions is not None and not evaluate_conditions(
                step.visible_conditions, step.visible_operator, flags):
            continue
        quelle = next((k for k, o in enumerate(schritte)
                       if k not in benutzt and _gleich(str(o.get("name", "")), step.name)), None)
        gruppen_wahl = []
        if quelle is not None:
            benutzt.add(quelle)
            gruppen_wahl = [g for g in (schritte[quelle].get("groups") or []) if isinstance(g, dict)]
        auswahl[si] = {}
        for gi, gruppe in enumerate(step.groups):
            g = next((g for g in gruppen_wahl if _gleich(str(g.get("name", "")), gruppe.name)), None)
            indizes = (_vorgabe(gruppe) if g is None
                       else _waehle(gruppe, list(g.get("choices") or [])))
            if indizes is None:
                return None
            auswahl[si][gi] = indizes
            for pi in indizes:
                plugin = gruppe.plugins[pi]
                if plugin.type_name == "NotUsable":
                    return None
                gewaehlt.append(plugin)
                for name, wert in plugin.condition_flags:
                    flags[name] = wert
    if len(benutzt) < len(schritte):
        return None      # Der Autor hat Schritte gesehen, die es hier nicht gibt
    return auswahl, gewaehlt, flags


def fomod_prefill(config: FomodConfig, options: list) -> dict[int, dict[int, list[int]]]:
    """Was von der Auswahl des Autors noch passt -- als Vorbelegung fuer den Assistenten."""
    schritte = [o for o in options if isinstance(o, dict)]
    ergebnis: dict[int, dict[int, list[int]]] = {}
    for si, step in enumerate(config.install_steps):
        quelle = next((o for o in schritte if _gleich(str(o.get("name", "")), step.name)), None)
        if quelle is None:
            continue
        gruppen_wahl = [g for g in (quelle.get("groups") or []) if isinstance(g, dict)]
        for gi, gruppe in enumerate(step.groups):
            g = next((g for g in gruppen_wahl if _gleich(str(g.get("name", "")), gruppe.name)), None)
            if g is None:
                continue
            indizes = []
            for c in g.get("choices") or []:
                if not isinstance(c, dict):
                    continue
                for pi, plugin in enumerate(gruppe.plugins):
                    if _gleich(plugin.name, str(c.get("name", ""))) and pi not in indizes:
                        indizes.append(pi)
                        break
            if indizes:
                ergebnis.setdefault(si, {})[gi] = indizes
    return ergebnis
