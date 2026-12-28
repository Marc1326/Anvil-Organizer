"""Datenklassen des Crash-Helpers.

Texte fuer die Anzeige stehen hier nur als ``Text`` (Schluessel + Werte), damit
der Kern ohne Sprachdatei testbar bleibt. Das Fenster macht daraus mit ``tr()``
den Satz in der eingestellten Sprache.
"""

from __future__ import annotations

import re

from dataclasses import dataclass, field

# Wie eine Sitzung endete
CLEAN = "clean"        # normal beendet
CRASH = "crash"        # abgestuerzt

_STALLED = re.compile(r"STALLED\s*\(([\d.]+)\s*s\)", re.IGNORECASE)

# Welche Art Absturz (nur bei CRASH)
KIND_GPU = "gpu"         # Grafiktreiber / GPU-Fehler
KIND_VRAM = "vram"       # Grafikspeicher voll
KIND_MOD = "mod"         # Code einer Mod lief, als es krachte
KIND_ENGINE = "engine"   # im Spiel selbst, keine Mod erkennbar
KIND_UNKNOWN = "unknown"  # kein Bericht, nur das fehlende Ende im Log


@dataclass(frozen=True)
class Text:
    """Ein Satz fuer die Anzeige: Sprachschluessel plus Werte."""
    key: str
    params: tuple[tuple[str, object], ...] = ()

    @staticmethod
    def of(key: str, **params) -> "Text":
        return Text(key, tuple(sorted(params.items())))

    def kwargs(self) -> dict:
        return dict(self.params)


@dataclass
class LogLine:
    ts: float          # Sekunden seit 1970 (Ortszeit des Spiels)
    source: str        # Pfad des Logs relativ zum Spielordner
    level: str         # "error" | "warn"
    text: str          # Meldung ohne Zeitstempel
    key: str = ""      # vereinheitlicht, zum Vergleichen zwischen Sitzungen


@dataclass
class EngineReport:
    """Absturzbericht des Spiels (ReportQueue)."""
    folder: str
    time: float
    reason: str = ""
    expression: str = ""
    message: str = ""
    fault_module: str = ""
    fault_offset: int = 0
    stack_modules: list[str] = field(default_factory=list)
    quest: str = ""
    position: str = ""
    gpu_name: str = ""
    vram_used_mb: int = 0
    vram_total_mb: int = 0

    @property
    def signature(self) -> str:
        """Gleiche Stelle = gleicher Absturz."""
        if self.fault_module:
            return f"{self.fault_module}+0x{self.fault_offset:X}"
        return ""

    @property
    def is_gpu(self) -> bool:
        blob = f"{self.expression} {self.message} {self.reason}".lower()
        return "gpu crash" in blob or "device removed" in blob or "dxgi_error" in blob


@dataclass
class AcrReport:
    """Bericht von Advanced Crash Reporter (Nexus 34403)."""
    path: str
    time: float
    title: str = ""
    snapshot: bool = False       # Momentaufnahme, kein Fehler gefangen
    summary: str = ""
    verdict: str = ""
    technical: str = ""
    exception: str = ""
    fault_module: str = ""
    fault_offset: int = 0
    fault_symbol: str = ""
    running_mods: list[str] = field(default_factory=list)
    log_errors: list[str] = field(default_factory=list)

    @property
    def hang_seconds(self) -> float | None:
        """Hänger statt Absturz: „THREAD 364 STALLED (25.110s)“."""
        m = _STALLED.search(self.title)
        return float(m.group(1)) if m else None

    @property
    def signature(self) -> str:
        if self.fault_module:
            return f"{self.fault_module}+0x{self.fault_offset:X}"
        return ""


@dataclass
class Vram:
    peak_mb: int = 0
    median_mb: int = 0
    total_mb: int = 0
    above90_s: int = 0

    @property
    def peak_pct(self) -> int:
        return round(self.peak_mb * 100 / self.total_mb) if self.total_mb else 0


@dataclass
class Session:
    stamp: str                  # JJJJMMTT-hhmmss des Starts, auch Ordnername im Archiv
    start: float
    end: float = 0.0            # letztes Lebenszeichen
    ended: str = CRASH
    report: EngineReport | None = None
    acr: AcrReport | None = None
    lines: list[LogLine] = field(default_factory=list)
    vram: Vram | None = None
    profile: str = ""
    active_mods: list[str] | None = None   # nur, wenn Anvil das Spiel gestartet hat
    report_only: bool = False   # nur ein Absturzbericht, die Logs sind weg
    game_version: str = ""
    inventory: object = None    # inventory.Inventory: was das Spiel beim Start sah (ACR)
    inventory_state: str = ""   # "ok" | "unreadable" | "none" | "" (vor dieser Pruefung gesichert)
    group: str = "main"         # Profil-Gruppe
    own_target: list[str] = field(default_factory=list)   # Mods unter Trennern mit eigenem Zielordner

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start) if self.end else 0.0

    @property
    def crashed(self) -> bool:
        return self.ended == CRASH


@dataclass
class Evidence:
    t_minus: float | None       # Sekunden vor dem Absturz, None = ohne Zeit
    source: str                 # kurzer Name der Quelle
    text: str
    level: str = "info"         # "error" | "warn" | "info"
    noise: bool = False         # kommt auch in sauberen Sitzungen vor
    mod: str = ""


@dataclass
class Action:
    title: Text
    body: Text
    level: str = "medium"       # "high" | "medium" | "low"
    target: str = ""            # "requirements" | "mods" | "bisect" | "nexus:<id>" | ""


@dataclass
class KnowledgeHit:
    rule: str
    line: str
    crashes: int = 0
    repeats: int = 1


@dataclass
class Diagnosis:
    stamp: str
    kind: str
    verdict: Text
    confidence: int = 0         # 0..3
    suspects: list[str] = field(default_factory=list)
    ruled_out: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)
    knowledge: list[KnowledgeHit] = field(default_factory=list)
    repeat_count: int = 1
    repeat_first: float = 0.0
    repeat_last: float = 0.0
    new_mods: list[tuple[str, float]] = field(default_factory=list)


@dataclass
class Finding:
    level: str                  # "high" | "medium" | "low" | "info"
    title: Text
    body: Text
    mod: str = ""
    target: str = ""
    # Vorschläge als Knöpfe: "off:<Mod>", "on:<Mod>", "nexus:<id>", "bisect", "requirements"
    actions: list[str] = field(default_factory=list)


@dataclass
class Crack:
    """Fehlerart einer Mod in einem Spiel (Frühwarnung)."""
    rule: str                   # Regel aus knowledge
    level: str                  # "high" | "medium" | "low"
    mod: str                    # "" = nicht zuzuordnen
    count: int
    first_ts: float
    line: str
    source: str
    new: bool                   # im letzten sauberen Spiel davor nicht da
    other: str = ""             # zweite Mod (zwei Skripte ersetzen dieselbe Funktion)
    compared: bool = True       # False: es gab kein sauberes Spiel davor -- „neu“ ist unbekannt


@dataclass(frozen=True)
class MissingModule:
    """Ein Modul, das ein Skript importiert und das redscript nicht fand."""
    module: str                 # Wurzel, z. B. „RedFunctions“
    needed_by: str              # Mod mit dem import ("" = unbekannt)
    provider: str               # Mod, die das Modul liefert ("" = keine installiert)
    state: str                  # "missing" | "off" | "fw_off" | "on"


@dataclass
class ScriptFailure:
    """redscript ist gescheitert: in diesem Spiel lief kein einziges Mod-Skript."""
    culprits: list[str]         # Anvil-Namen, sonst der Name aus dem Log
    missing: list[MissingModule] = field(default_factory=list)
    errors: int = 0             # Fehlerzeilen ohne die Zeile „gescheitert“ selbst


@dataclass
class OrderFinding:
    """Fund des Reihenfolge-Checks: falsche Reihenfolge, zu viele Mods, Mods die sich stören, Hinweis."""
    kind: str                   # Regel, auch Teil der Sprachschluessel crash.order.<kind>.*
    group: str                  # "order" | "too_many" | "same_job" | "hint"
    level: str                  # "high" | "medium" | "low" | "info"
    area: str                   # "head" | "eyes" | "body" | "feet" | "job" | "other"
    mods: list[str]
    why: Text
    fix: Text
    move: tuple[str, str] | None = None   # (Mod, soll direkt darüber: Mod)
    off: list[str] = field(default_factory=list)   # Kandidaten zum Ausschalten
    source: str = ""            # Quelle der Regel

    @property
    def key(self) -> str:
        """Gleicher Fund = gleicher Schlüssel (für die Glocke)."""
        return f"{self.kind}:" + "|".join(sorted(self.mods))


@dataclass
class Requirement:
    name: str
    status: str                 # "ok" | "warn" | "bad" | "info"
    detail: Text


@dataclass
class Result:
    sessions: list[Session] = field(default_factory=list)
    diagnoses: dict[str, Diagnosis] = field(default_factory=dict)
    health: list[Finding] = field(default_factory=list)
    requirements: list[Requirement] = field(default_factory=list)
    mod_flags: dict[str, set[str]] = field(default_factory=dict)
    clean_baseline: int = 0
    scanned_at: float = 0.0
    gpu_name: str = ""
    game_version: str = ""
    cracks: list[Crack] = field(default_factory=list)   # des letzten Spiels mit Logs
    cracks_stamp: str = ""
    order: list[OrderFinding] = field(default_factory=list)   # Reihenfolge-Check des offenen Profils
    scripts: ScriptFailure | None = None   # redscript gescheitert, im Spiel cracks_stamp

    def latest_crash(self) -> Diagnosis | None:
        for s in reversed(self.sessions):
            if s.crashed and s.stamp in self.diagnoses:
                return self.diagnoses[s.stamp]
        return None
