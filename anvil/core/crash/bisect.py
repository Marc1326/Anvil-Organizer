"""Halbieren: die Mod finden, die nichts in ein Log schreibt.

Reiner Zustand ohne Oberflaeche. Anvil schaltet nach jeder Runde genau die
Mods, die ``target_enabled()`` nennt, und merkt sich vorher, wie alles war.
Annahme wie bei jeder Halbierung: genau eine Mod loest den Absturz aus.

Runde: die zweite Haelfte der Verdaechtigen ist aus, die erste an.
- abgestuerzt  -> der Fehler steckt in der eingeschalteten Haelfte
- kein Absturz -> er steckt in der ausgeschalteten Haelfte
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

FILE = "bisect.json"


@dataclass
class Round:
    number: int
    off: list[str]
    result: str = ""            # "crash" | "clean"
    session: str = ""
    finished_at: float = 0.0


@dataclass
class BisectState:
    profile: str
    started: float
    snapshot: dict[str, bool]   # Zustand aller Mods vor dem Start
    pinned: list[str]           # bleiben immer an
    suspects: list[str]         # noch verdaechtig, in Reihenfolge der Mod-Liste
    rounds: list[Round] = field(default_factory=list)
    culprit: str = ""
    initial: list[str] = field(default_factory=list)   # Verdaechtige beim Start
    body: str = ""              # Körper, dessen Liste beim Start galt

    @property
    def finished(self) -> bool:
        return bool(self.culprit) or len(self.suspects) <= 1

    @property
    def current(self) -> Round | None:
        if self.rounds and not self.rounds[-1].result:
            return self.rounds[-1]
        return None

    def rounds_left(self) -> int:
        n, k = len(self.suspects), 0
        while n > 1:
            n = (n + 1) // 2
            k += 1
        return k


def start(profile: str, mods_in_order: list[tuple[str, bool]], pinned: list[str],
          excluded: set[str] | None = None, now: float | None = None) -> BisectState:
    """Verdaechtig ist jede eingeschaltete Mod, die nicht festgehalten oder ausgeschlossen ist."""
    excluded = excluded or set()
    snapshot = {name: bool(on) for name, on in mods_in_order}
    suspects = [n for n, on in mods_in_order if on and n not in pinned and n not in excluded]
    return BisectState(profile, now if now is not None else time.time(), snapshot,
                       [p for p in pinned if snapshot.get(p)], suspects, initial=list(suspects))


def next_round(state: BisectState) -> Round | None:
    """Neue Runde planen (aendert noch nichts an den Mods)."""
    if state.finished or state.current is not None:
        return state.current
    half = (len(state.suspects) + 1) // 2
    rnd = Round(len(state.rounds) + 1, state.suspects[half:])
    state.rounds.append(rnd)
    return rnd


def record(state: BisectState, crashed: bool, session: str = "", now: float | None = None) -> None:
    rnd = state.current
    if rnd is None:
        return
    off = set(rnd.off)
    on_half = [m for m in state.suspects if m not in off]
    state.suspects = on_half if crashed else [m for m in state.suspects if m in off]
    rnd.result = "crash" if crashed else "clean"
    rnd.session = session
    rnd.finished_at = now if now is not None else time.time()
    if len(state.suspects) == 1:
        state.culprit = state.suspects[0]


def undo_last(state: BisectState) -> None:
    """Letzte Antwort zuruecknehmen (falsch geklickt)."""
    done = [r for r in state.rounds if r.result]
    if not done:
        return
    last = done[-1]
    # Verdaechtige vor dieser Runde: aus allen Runden neu rechnen
    state.rounds = [r for r in state.rounds if r.number < last.number]
    state.culprit = ""
    suspects = list(state.initial)
    for r in state.rounds:
        off = set(r.off)
        suspects = [m for m in suspects if (m not in off) == (r.result == "crash")]
    state.suspects = suspects
    last.result = ""
    last.session = ""
    last.finished_at = 0.0
    state.rounds.append(last)


def target_enabled(state: BisectState) -> dict[str, bool]:
    """So soll jede Mod in dieser Runde stehen."""
    out = dict(state.snapshot)
    rnd = state.current
    if rnd is not None:
        for name in rnd.off:
            out[name] = False
    return out


def mismatches(state: BisectState, actual: dict[str, bool]) -> list[str]:
    """Mods, die nicht so stehen wie verlangt -- dann zaehlt die Runde nicht."""
    want = target_enabled(state)
    return sorted(n for n, on in want.items() if n in actual and actual[n] != on)


def rename_mod(state: BisectState, old: str, new: str) -> None:
    """Mod wurde umbenannt: ueberall den neuen Namen eintragen."""
    def swap(names: list[str]) -> list[str]:
        return [new if n == old else n for n in names]
    if old in state.snapshot:
        state.snapshot = {(new if k == old else k): v for k, v in state.snapshot.items()}
    state.pinned, state.suspects, state.initial = swap(state.pinned), swap(state.suspects), swap(state.initial)
    for r in state.rounds:
        r.off = swap(r.off)
    if state.culprit == old:
        state.culprit = new
    if state.body == old:
        state.body = new


def remove_mod(state: BisectState, name: str) -> None:
    """Mod wurde gelöscht: sie kann nicht mehr die Ursache sein und nicht mehr geschaltet werden."""
    state.snapshot.pop(name, None)
    state.pinned = [n for n in state.pinned if n != name]
    state.suspects = [n for n in state.suspects if n != name]
    state.initial = [n for n in state.initial if n != name]   # sonst holt „Rückgängig“ sie zurück
    for r in state.rounds:
        r.off = [n for n in r.off if n != name]
    if state.culprit == name:
        state.culprit = ""
    if state.body == name:
        state.body = ""


# ── Speichern ────────────────────────────────────────────────────────

def save(base: Path, state: BisectState | None) -> None:
    path = Path(base) / FILE
    if state is None:
        path.unlink(missing_ok=True)
        return
    data = asdict(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def load(base: Path) -> BisectState | None:
    try:
        data = json.loads((Path(base) / FILE).read_text(encoding="utf-8"))
        rounds = [Round(**r) for r in data.get("rounds", [])]
        st = BisectState(str(data["profile"]), float(data["started"]),
                         {str(k): bool(v) for k, v in data["snapshot"].items()},
                         [str(x) for x in data.get("pinned", [])],
                         [str(x) for x in data["suspects"]], rounds, str(data.get("culprit", "")),
                         [str(x) for x in data.get("initial") or data["suspects"]],
                         str(data.get("body", "")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return st
