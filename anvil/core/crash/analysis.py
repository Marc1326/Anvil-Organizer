"""Auswerten: Was ist passiert, was scheidet aus, was ist der naechste Test.

Die wichtigste Regel stammt aus der Praxis: Was kurz vor einem Absturz im Log
steht, ist meistens Hintergrund-Rauschen. Deshalb wird jede Meldung erst mit
den sauber beendeten Sitzungen verglichen. Was auch dort vorkommt, kann nicht
die Ursache sein und wird als Hintergrund markiert, nie als Verdacht.
Ohne mindestens zwei saubere Sitzungen wird nichts ausgeschlossen.
"""

from __future__ import annotations

import statistics
import time
from datetime import datetime
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from anvil.core.crash import cracks, inventory, knowledge, scripts
from anvil.core.crash.locate import ModLocator, is_game_or_system
from anvil.core.crash.model import (
    CLEAN, KIND_ENGINE, KIND_GPU, KIND_MOD, KIND_UNKNOWN, KIND_VRAM,
    Action, Crack, Diagnosis, Evidence, Finding, KnowledgeHit, LogLine, Requirement, Result,
    ScriptFailure, Session, Text,
)

ACR_NEXUS_ID = 34403
MIN_CLEAN = 2            # so viele saubere Sitzungen braucht das Ausschliessen
EVIDENCE_WINDOW = 120    # Sekunden vor dem Absturz, die als Beweis gelten
SPAM_COUNT = 30          # ab so vielen gleichen Meldungen pro Sitzung
VRAM_HIGH = 90
ARRIVAL_SHOWN = 10       # so viele nicht angekommene Mods bekommen einen eigenen Punkt
WEEK = 7 * 24 * 3600

FLAG_SUSPECT = "suspect"
FLAG_RULED_OUT = "ruled_out"
FLAG_SPAM = "error_spam"
FLAG_PLUGIN = "plugin_failed"
FLAG_NEW = "new"
FLAG_NOT_ARRIVED = "not_arrived"
FLAG_PARTLY = "partly_arrived"
FLAG_CRACK = "crack"
SCRIPTS_FAILED_TITLE = "crash.health.scripts_failed.title"
CRACKS_SHOWN = 8         # so viele Risse bekommen einen eigenen Punkt


@dataclass
class ModInfo:
    name: str
    enabled: bool = True
    version: str = ""
    install_ts: float = 0.0
    framework: bool = False


def source_label(rel: str) -> str:
    low = rel.lower()
    parts = rel.split("/")
    if low.startswith("bin/x64/plugins/cyber_engine_tweaks/mods/") and len(parts) > 6:
        return f"CET · {parts[5]}"
    if low.endswith("scripting.log") or low.endswith("cyber_engine_tweaks.log"):
        return "CET"
    if low.startswith("red4ext/plugins/") and len(parts) > 3:
        return parts[2]
    if low.startswith("red4ext/logs/red4ext-"):
        return "RED4ext"
    if low.startswith("red4ext/logs/"):
        return parts[-1].split("-")[0]
    if low.startswith("r6/logs/redscript"):
        return "redscript"
    if low.startswith("r6/logs/mods/"):
        return parts[-1].split("__")[0]
    return parts[-1]


class Analyzer:
    def __init__(self, sessions: list[Session], locator: ModLocator,
                 mods: list[ModInfo], *, now: float | None = None,
                 acr_installed: bool = False,
                 framework_versions: dict[str, str] | None = None,
                 game_version: str = "",
                 arrival_files: dict[str, list[str]] | None = None,
                 numbered: dict[str, set[str]] | None = None,
                 install_times: dict[str, float] | None = None,
                 mods_dir: Path | None = None,
                 nexus_ids: dict[str, int] | None = None,
                 requires: dict[str, list[str]] | None = None,
                 fw_files: dict[str, list[str]] | None = None,
                 fw_folders: dict[str, Path] | None = None):
        self.sessions = sorted(sessions, key=lambda s: s.start)
        self.loc = locator
        self.mods = {m.name: m for m in mods}
        self.now = now if now is not None else time.time()
        self.acr_installed = acr_installed
        self.fw_versions = framework_versions or {}
        self.game_version = game_version
        # Dateien der Mods, die ohne eigenen Zielordner ausgerollt werden (ohne Frameworks)
        self.arrival_files = arrival_files or {}
        self.numbered = numbered or {}
        self.install_times = install_times or {}
        self.mods_dir = mods_dir
        self.nexus_ids = nexus_ids or {}
        # Mod -> installierte Mods, die sie laut Nexus braucht
        self.requires = requires or {}
        # Frameworks liegen in einer eigenen Ablage -- ihre Skripte liefern oft die Module
        self.fw_files = fw_files or {}
        self.fw_folders = fw_folders or {}
        self._cracks: dict[str, list[Crack]] = {}
        self._scripts: dict[str, ScriptFailure | None] = {}
        self._reds_cache: dict = {}
        self.arrivals: list[inventory.Arrival] = []
        self.clean = [s for s in self.sessions if s.ended == CLEAN and not s.report_only]
        self.crashes = [s for s in self.sessions if s.crashed]
        self.baseline = len(self.clean) >= MIN_CLEAN
        self.clean_keys: set[str] = set()
        if self.baseline:
            for s in self.clean:
                self.clean_keys.update(ln.key for ln in s.lines)
        self._mod_cache: dict[tuple[str, str], str] = {}

    # ── Hilfen ────────────────────────────────────────────────────────

    def noise(self, line: LogLine) -> bool:
        return self.baseline and line.key in self.clean_keys

    def mod_of_line(self, line: LogLine) -> str:
        k = (line.source, line.text)
        if k not in self._mod_cache:
            self._mod_cache[k] = self.loc.for_line(line.source, line.text)
        return self._mod_cache[k]

    def mod_of_module(self, module: str) -> str:
        if not module or is_game_or_system(module):
            return ""
        return self.loc.for_module(module)

    def cracks_of(self, s: Session) -> list[Crack]:
        """Risse eines Spiels, verglichen mit dem letzten sauberen Spiel davor."""
        if s.stamp not in self._cracks:
            base = next((c for c in reversed(self.clean) if c.start < s.start and c.lines), None)
            self._cracks[s.stamp] = cracks.find(s, base, self.mod_of_line)
        return self._cracks[s.stamp]

    def script_failure(self, s: Session) -> ScriptFailure | None:
        """redscript gescheitert? Dann: wer schuld ist und welches Modul fehlt."""
        if s.stamp not in self._scripts:
            sources: dict[str, tuple[Path | None, list[str]]] = {
                n: (self.mods_dir / n if self.mods_dir is not None else None, files)
                for n, files in self.arrival_files.items()}
            for n, files in self.fw_files.items():
                sources[n] = (self.fw_folders.get(n), files)
            frameworks = set(self.fw_files) | {n for n, m in self.mods.items() if m.framework}
            active = set(s.active_mods) if s.active_mods is not None else None

            def is_on(name: str) -> bool:
                # Frameworks gelten für alle Profile; Mods so, wie das Spiel gestartet wurde
                if name in frameworks or active is None:
                    return name in self.mods and self.mods[name].enabled
                return name in active

            self._scripts[s.stamp] = scripts.find(s.lines, sources, frameworks, is_on)
        return self._scripts[s.stamp]

    def _find_partners(self, s: Session) -> None:
        """Zweite Mod der Skript-Konflikte -- liest Skripte, deshalb nur fuer das gezeigte Spiel."""
        active = set(s.active_mods) if s.active_mods is not None else {
            n for n, m in self.mods.items() if m.enabled}
        for c in self.cracks_of(s):
            if c.rule == "script_conflict" and c.mod and not c.other:
                c.other = cracks.conflict_partner(c.line, c.mod, self.mods_dir, self.arrival_files,
                                                  active, self._reds_cache)

    def _signature(self, s: Session) -> str:
        if s.acr and not s.acr.snapshot and s.acr.signature:
            return s.acr.signature
        return s.report.signature if s.report else ""

    # ── Ein Absturz ───────────────────────────────────────────────────

    def diagnose(self, s: Session) -> Diagnosis:
        rep, acr = s.report, (s.acr if s.acr and not s.acr.snapshot else None)
        suspects: list[str] = []
        kind, confidence, module = KIND_UNKNOWN, 0, ""
        offset = 0
        if acr:
            for name in acr.running_mods:
                mod = self.mod_of_module(name) or name
                if mod not in suspects:
                    suspects.append(mod)
        fault_mod = ""
        for src in (acr, rep):
            if src is not None and src.fault_module and not fault_mod:
                fault_mod = self.mod_of_module(src.fault_module)
                if fault_mod:
                    module, offset = src.fault_module, src.fault_offset
        if rep is not None and rep.is_gpu:
            kind, confidence = KIND_GPU, 3
        elif (s.vram and s.vram.total_mb and s.vram.peak_pct >= 98
              and not fault_mod and not suspects):
            kind, confidence = KIND_VRAM, 2
        elif suspects or fault_mod:
            kind, confidence = KIND_MOD, 3
            if fault_mod:
                # die Mod an der Absturzstelle zuerst -- dazu passt das genannte Modul
                suspects = [fault_mod] + [m for m in suspects if m != fault_mod]
        elif rep is not None:
            stack_mod = next((m for m in (self.mod_of_module(x) for x in rep.stack_modules) if m), "")
            if stack_mod:
                kind, confidence = KIND_MOD, 1
                suspects.append(stack_mod)
                module = next((x for x in rep.stack_modules if self.mod_of_module(x) == stack_mod), "")
            else:
                kind, confidence = KIND_ENGINE, 1
            if not module:
                module, offset = rep.fault_module, rep.fault_offset
        elif acr is not None:
            kind, confidence = KIND_ENGINE, 1
            module, offset = acr.fault_module, acr.fault_offset

        end = s.end or s.start
        recent = [ln for ln in s.lines if end - ln.ts <= EVIDENCE_WINDOW]
        crash_only_mods = []
        for ln in recent:
            if self.noise(ln):
                continue
            mod = self.mod_of_line(ln)
            if mod and mod not in suspects and mod not in crash_only_mods and ln.level == "error":
                crash_only_mods.append(mod)
        if kind in (KIND_UNKNOWN, KIND_ENGINE) and crash_only_mods:
            confidence = max(confidence, 1)
        suspects.extend(crash_only_mods[:3])
        # Ein neuer starker Riss im selben Spiel zaehlt, auch wenn er laenger her ist
        sharp = [c for c in self.cracks_of(s) if c.new and c.level == "high" and c.mod]
        for c in sharp:
            if c.mod not in suspects:
                suspects.append(c.mod)
        if kind in (KIND_UNKNOWN, KIND_ENGINE) and sharp:
            confidence = max(confidence, 1)

        verdict = self._verdict(s, kind, suspects, module, offset)
        hang = s.acr is not None and not s.acr.snapshot and s.acr.hang_seconds is not None
        if sharp and kind in (KIND_UNKNOWN, KIND_ENGINE) and not hang:
            c = sharp[0]
            # das Urteil nennt sie den ersten Verdaechtigen -- dann steht sie auch vorn
            suspects.remove(c.mod)
            suspects.insert(0, c.mod)
            verdict = Text.of("crash.verdict.crack", mod=c.mod, count=c.count,
                              minutes=max(0, round((end - c.first_ts) / 60)),
                              what=Text.of(f"crash.kb.{c.rule}.title"))
        d = Diagnosis(stamp=s.stamp, kind=kind, verdict=verdict, confidence=confidence, suspects=suspects)
        d.evidence = self._crack_evidence(s, sharp, recent) + self._evidence(s, recent)
        d.ruled_out = self._ruled_out(s, suspects)
        sig = self._signature(s)
        if sig:
            same = [c for c in self.crashes if self._signature(c) == sig]
            d.repeat_count = len(same)
            d.repeat_first = same[0].start
            d.repeat_last = same[-1].start
        d.new_mods = self.new_since_clean(s)
        d.knowledge = self._knowledge(s)
        d.actions = self._actions(s, d)
        return d

    def _verdict(self, s: Session, kind: str, suspects: list[str], module: str, offset: int) -> Text:
        mins = round(s.duration / 60) if s.duration else 0
        if kind == KIND_GPU:
            return Text.of("crash.verdict.gpu", minutes=mins)
        if kind == KIND_VRAM and s.vram:
            return Text.of("crash.verdict.vram", used=s.vram.peak_mb, total=s.vram.total_mb,
                           pct=s.vram.peak_pct)
        if kind == KIND_MOD and suspects:
            if module and self.mod_of_module(module) == suspects[0]:
                return Text.of("crash.verdict.mod_module", mod=suspects[0], module=module)
            return Text.of("crash.verdict.mod", mod=suspects[0])
        if kind == KIND_ENGINE:
            acr = s.acr if s.acr and not s.acr.snapshot else None
            if acr is not None and acr.hang_seconds is not None:
                return Text.of("crash.verdict.hang", seconds=round(acr.hang_seconds))
            if not module:
                return Text.of("crash.verdict.engine_nowhere")
            return Text.of("crash.verdict.engine", where=f"{module}+0x{offset:X}")
        if s.report_only:
            return Text.of("crash.verdict.report_only")
        return Text.of("crash.verdict.unknown")

    def _evidence(self, s: Session, recent: list[LogLine]) -> list[Evidence]:
        end = s.end or s.start
        out: list[Evidence] = []
        seen: Counter = Counter()
        for ln in recent:
            seen[ln.key] += 1
        shown: set[str] = set()
        # nahe am Absturz zuerst, nur jede Meldung einmal
        for ln in sorted(recent, key=lambda x: -x.ts):
            if ln.key in shown:
                continue
            shown.add(ln.key)
            text = ln.text if seen[ln.key] == 1 else f"{ln.text}  (×{seen[ln.key]})"
            out.append(Evidence(round(end - ln.ts), source_label(ln.source), text, ln.level,
                                self.noise(ln), self.mod_of_line(ln)))
        # erst Verdaechtiges, dann Hintergrund; je 10 Stueck
        real = [e for e in out if not e.noise][:10]
        noise = [e for e in out if e.noise][:4]
        ev = sorted(real + noise, key=lambda e: -(e.t_minus or 0))
        if s.acr and not s.acr.snapshot:
            a = s.acr
            if a.fault_module:
                sym = f" ({a.fault_symbol})" if a.fault_symbol else ""
                ev.append(Evidence(0, "ACR", f"{a.fault_module}+0x{a.fault_offset:X}{sym}", "error",
                                   mod=self.mod_of_module(a.fault_module)))
            if a.verdict:
                ev.append(Evidence(0, "ACR", a.verdict, "info"))
            for line in a.log_errors[:5]:
                ev.append(Evidence(None, "ACR", line, "warn"))
        elif s.acr and s.acr.snapshot and s.acr.technical:
            ev.append(Evidence(round(end - s.acr.time) if s.acr.time else None, "ACR",
                               s.acr.technical, "info"))
        if s.report:
            r = s.report
            if r.vram_total_mb:
                ev.append(Evidence(0, "VRAM", f"{r.vram_used_mb} / {r.vram_total_mb} MB", "info"))
            text = " – ".join(x for x in (r.expression, r.message) if x)
            if text:
                ev.append(Evidence(0, "REDEngine", text, "error",
                                   mod=self.mod_of_module(r.fault_module)))
            if r.fault_module:
                ev.append(Evidence(0, "Minidump", f"{r.fault_module}+0x{r.fault_offset:X}", "error",
                                   mod=self.mod_of_module(r.fault_module)))
            if r.quest:
                ev.append(Evidence(0, "Quest", r.quest.split("/")[-1], "info"))
        return ev

    def _crack_evidence(self, s: Session, sharp: list[Crack], recent: list[LogLine]) -> list[Evidence]:
        """Starke Risse, die vor dem Beweisfenster lagen -- die zeigt _evidence nicht."""
        end = s.end or s.start
        seen = {ln.text for ln in recent}
        out = []
        for c in sharp:
            if c.line in seen:
                continue
            text = c.line if c.count == 1 else f"{c.line}  (×{c.count})"
            out.append(Evidence(round(end - c.first_ts), source_label(c.source), text, "error", mod=c.mod))
        return out

    def _ruled_out(self, s: Session, suspects: list[str]) -> list[str]:
        if not self.baseline:
            return []
        per_mod: dict[str, list[bool]] = defaultdict(list)
        for ln in s.lines:
            mod = self.mod_of_line(ln)
            if mod:
                per_mod[mod].append(self.noise(ln))
        return sorted(m for m, flags in per_mod.items()
                      if flags and all(flags) and m not in suspects)

    def last_clean_before(self, s: Session) -> Session | None:
        before = [c for c in self.clean if c.start < s.start]
        return before[-1] if before else None

    def new_since_clean(self, s: Session) -> list[tuple[str, float]]:
        last = self.last_clean_before(s)
        if last is None:
            return []
        since = last.end or last.start
        active = set(s.active_mods) if s.active_mods is not None else {
            n for n, m in self.mods.items() if m.enabled}
        out = [(n, m.install_ts) for n, m in self.mods.items()
               if n in active and since < m.install_ts <= s.start]
        if s.active_mods is not None and last.active_mods is not None:
            for n in sorted(set(s.active_mods) - set(last.active_mods)):
                if all(n != x for x, _ in out):
                    out.append((n, 0.0))
        return sorted(out, key=lambda x: -x[1])

    def _knowledge(self, s: Session) -> list[KnowledgeHit]:
        hits: dict[str, KnowledgeHit] = {}
        for ln in s.lines:
            rule = knowledge.match(ln.source, ln.text, ln.level)
            if rule is None:
                continue
            hit = hits.get(rule.id)
            if hit is None:
                hits[rule.id] = KnowledgeHit(rule.id, f"{source_label(ln.source)}: {ln.text}")
            else:
                hit.repeats += 1
        if s.report and s.report.is_gpu and "gpu_crash" not in hits:
            hits["gpu_crash"] = KnowledgeHit("gpu_crash", s.report.message or s.report.expression)
        for hit in hits.values():
            hit.crashes = sum(1 for c in self.crashes if self._has_rule(c, hit.rule))
        return sorted(hits.values(), key=lambda h: (-h.crashes, h.rule))

    def _has_rule(self, s: Session, rule_id: str) -> bool:
        if rule_id == "gpu_crash" and s.report and s.report.is_gpu:
            return True
        return any((r := knowledge.match(ln.source, ln.text, ln.level)) and r.id == rule_id for ln in s.lines)

    def _actions(self, s: Session, d: Diagnosis) -> list[Action]:
        out: list[Action] = []
        if d.kind == KIND_MOD and d.suspects:
            mod = d.suspects[0]
            fw = self.mods.get(mod).framework if mod in self.mods else mod in self.loc.framework_names
            if fw:
                out.append(Action(Text.of("crash.act.framework.title", mod=mod),
                                  Text.of("crash.act.framework.body", mod=mod), "high", "requirements"))
            else:
                out.append(Action(Text.of("crash.act.test_without.title", mod=mod),
                                  Text.of("crash.act.test_without.body", mod=mod), "high", "mods"))
        elif d.kind == KIND_GPU:
            out.append(Action(Text.of("crash.act.gpu.title"), Text.of("crash.act.gpu.body"), "high"))
        elif d.kind == KIND_VRAM:
            out.append(Action(Text.of("crash.act.vram.title"), Text.of("crash.act.vram.body"), "high"))
        if d.new_mods:
            names = ", ".join(n for n, _ in d.new_mods[:4])
            out.append(Action(Text.of("crash.act.new_mods.title", count=len(d.new_mods)),
                              Text.of("crash.act.new_mods.body", mods=names), "medium", "mods"))
        if d.kind in (KIND_UNKNOWN, KIND_ENGINE) or d.confidence <= 1:
            out.append(Action(Text.of("crash.act.bisect.title"), Text.of("crash.act.bisect.body"),
                              "medium", "bisect"))
        if d.kind == KIND_UNKNOWN and s.duration and s.duration < 60:
            out.append(Action(Text.of("crash.act.startup.title"), Text.of("crash.act.startup.body"),
                              "medium", "requirements"))
        if not self.acr_installed:
            out.append(Action(Text.of("crash.act.acr.title"), Text.of("crash.act.acr.body"),
                              "low", f"nexus:{ACR_NEXUS_ID}"))
        return out

    # ── Gesamtbild ────────────────────────────────────────────────────

    def health(self, diagnoses: dict[str, Diagnosis]) -> list[Finding]:
        out: list[Finding] = []
        week = [s for s in self.sessions if self.now - s.start <= WEEK and not s.report_only]
        week_crash = [s for s in week if s.crashed]
        if week_crash:
            durations = [s.duration for s in week_crash if s.duration]
            typical = round(statistics.median(durations) / 60) if durations else 0
            kinds = Counter(diagnoses[s.stamp].kind for s in week_crash if s.stamp in diagnoses)
            level = "high" if len(week_crash) >= 5 else "medium" if len(week_crash) >= 2 else "low"
            out.append(Finding(level, Text.of("crash.health.rate.title", count=len(week_crash)),
                               Text.of("crash.health.rate.body", crashes=len(week_crash), total=len(week),
                                       minutes=typical, mod=kinds[KIND_MOD], gpu=kinds[KIND_GPU],
                                       vram=kinds[KIND_VRAM], other=kinds[KIND_ENGINE] + kinds[KIND_UNKNOWN])))
        sigs: dict[str, list[Session]] = defaultdict(list)
        for s in self.crashes:
            sig = self._signature(s)
            if sig:
                sigs[sig].append(s)
        for sig, group in sorted(sigs.items(), key=lambda kv: -len(kv[1])):
            if len(group) < 2:
                continue
            module = sig.split("+")[0]
            mod = self.mod_of_module(module)
            out.append(Finding("high", Text.of("crash.health.same_crash.title", count=len(group), where=sig),
                               Text.of("crash.health.same_crash.body", count=len(group), where=sig,
                                       mod=mod or module, first=fmt_time(group[0].start),
                                       last=fmt_time(group[-1].start)),
                               mod=mod, target="mods" if mod else ""))
        high_vram = [s for s in self.crashes if s.vram and s.vram.peak_pct >= VRAM_HIGH]
        if len(high_vram) >= 2:
            out.append(Finding("high", Text.of("crash.health.vram.title", count=len(high_vram)),
                               Text.of("crash.health.vram.body", count=len(high_vram),
                                       total=len(self.crashes), pct=VRAM_HIGH)))
        latest = next((s for s in reversed(self.sessions) if s.lines), None)
        if latest is not None:
            out.extend(self._early_warning(latest))
            out.extend(self._latest_findings(latest))
        out.extend(self._arrival())
        if self.baseline:
            out.append(Finding("info", Text.of("crash.health.baseline.title", count=len(self.clean)),
                               Text.of("crash.health.baseline.body", clean=len(self.clean),
                                       crashes=len(self.crashes))))
        else:
            out.append(Finding("medium", Text.of("crash.health.no_baseline.title"),
                               Text.of("crash.health.no_baseline.body", clean=len(self.clean),
                                       need=MIN_CLEAN)))
        if not self.acr_installed:
            out.append(Finding("info", Text.of("crash.health.acr.title"), Text.of("crash.health.acr.body"),
                               target=f"nexus:{ACR_NEXUS_ID}"))
        order = {"high": 0, "medium": 1, "low": 2, "info": 3}
        # „kein Mod-Skript läuft“ steht ganz oben, auch vor anderen roten Punkten
        return sorted(out, key=lambda f: (f.title.key != SCRIPTS_FAILED_TITLE, order.get(f.level, 9)))

    # ── Frühwarnung ───────────────────────────────────────────────────

    def _early_warning(self, s: Session) -> list[Finding]:
        self._find_partners(s)
        found = self.cracks_of(s)
        out: list[Finding] = []
        if (fail := self.script_failure(s)) is not None:
            out.append(self._script_failure_finding(s, fail))
        fresh = [c for c in found if c.new]
        # Starkes bleibt einzeln sichtbar, auch wenn es schon frueher da war
        old_sharp = [c for c in found if not c.new and c.level == "high"]
        old = [c for c in found if not c.new and c.level != "high"] + old_sharp[CRACKS_SHOWN:]
        for c in fresh[:CRACKS_SHOWN] + old_sharp[:CRACKS_SHOWN]:
            key = ("crash.health.crack.body" if c.new else "crash.health.crack_old_sharp.body"
                   if c.compared else "crash.health.crack_nobase.body")
            body = Text.of(key, count=c.count, line=c.line[:300], says=Text.of(f"crash.kb.{c.rule}.says"))
            out.append(Finding(c.level if c.new else "low", self._crack_title(c), body,
                               mod=c.mod, actions=self._suggest(c)))
        rest = fresh[CRACKS_SHOWN:]
        if rest:
            out.append(Finding(rest[0].level, Text.of("crash.health.crack_more.title", count=len(rest)),
                               Text.of("crash.health.crack_more.body",
                                       mods=", ".join(sorted({c.mod or "?" for c in rest})))))
        if old:
            names = sorted({c.mod or "?" for c in old})
            mods = ", ".join(names[:8]) + (f" (+{len(names) - 8})" if len(names) > 8 else "")
            compared = all(c.compared for c in old)
            out.append(Finding("info", Text.of("crash.health.crack_old.title" if compared
                                               else "crash.health.crack_nobase.title", count=len(old)),
                               Text.of("crash.health.crack_old.body" if compared
                                       else "crash.health.crack_nobase.rest", mods=mods)))
        return out

    def _script_failure_finding(self, s: Session, fail: ScriptFailure) -> Finding:
        """Immer rot, auch wenn es schon im Spiel davor so war: ohne Skripte laufen viele Mods nicht."""
        why = scripts.reasons(fail, played_profile(s))
        mods = scripts.names(fail.culprits)
        body = (Text.of("crash.health.scripts_failed.body_why", mods=mods, why=why) if why
                else Text.of("crash.health.scripts_failed.body", mods=mods))
        actions: list[str] = []
        # Frameworks schaltet man im Framework-Bereich, nicht hier
        for m in fail.missing:
            if m.state == scripts.OFF and f"on:{m.provider}" not in actions:
                actions.append(f"on:{m.provider}")
        listed = {n for n, mi in self.mods.items() if not mi.framework}
        for name in fail.culprits:
            if name in listed and self.mods[name].enabled:
                actions.append(f"off:{name}")
            if name in self.nexus_ids:
                actions.append(f"nexus:{self.nexus_ids[name]}")
        first = next((n for n in fail.culprits if n in self.mods), "")
        return Finding("high", Text.of(SCRIPTS_FAILED_TITLE), body, mod=first,
                       actions=actions)

    @staticmethod
    def _crack_title(c: Crack) -> Text:
        what = Text.of(f"crash.kb.{c.rule}.title")
        if c.other:
            return Text.of("crash.health.crack_conflict.title", mod=c.mod, other=c.other)
        if c.mod:
            return Text.of("crash.health.crack.title", mod=c.mod, what=what)
        return Text.of("crash.health.crack_unknown.title", what=what)

    def _suggest(self, c: Crack) -> list[str]:
        """Vorschläge als Knöpfe, je nach Riss."""
        out: list[str] = []
        listed = {n for n, m in self.mods.items() if not m.framework}
        if not c.mod:
            return ["bisect"]
        for req in self.requires.get(c.mod, []):
            if req in self.mods and not self.mods[req].enabled:
                out.append(f"on:{req}")
        if c.mod in listed and self.mods[c.mod].enabled and (c.level == "high" or c.other):
            out.append(f"off:{c.mod}")
        if c.other and c.other in listed and self.mods[c.other].enabled:
            out.append(f"off:{c.other}")
        if c.mod in self.nexus_ids:
            out.append(f"nexus:{self.nexus_ids[c.mod]}")
        if c.rule == "plugin_refused":
            out.append("requirements")
        return out

    def _latest_findings(self, s: Session) -> list[Finding]:
        out: list[Finding] = []
        counts = Counter(ln.key for ln in s.lines)
        first: dict[str, LogLine] = {}
        for ln in s.lines:
            first.setdefault(ln.key, ln)
        for key, n in counts.most_common():
            if n < SPAM_COUNT:
                break
            ln = first[key]
            mod = self.mod_of_line(ln)
            out.append(Finding("low" if self.noise(ln) else "medium",
                               Text.of("crash.health.spam.title", mod=mod or source_label(ln.source), count=n),
                               Text.of("crash.health.spam.body", line=ln.text[:300]), mod=mod,
                               target="mods" if mod else ""))
            if len(out) >= 12:
                break
        return out

    def _arrival(self) -> list[Finding]:
        """Was beim letzten Start aus Anvil an war, aber im Spiel nicht ankam."""
        s = next((s for s in reversed(self.sessions)
                  if s.active_mods is not None and not s.report_only), None)
        if s is None:
            return []
        inv = s.inventory
        if inv is None:
            if s.inventory_state == "unreadable":
                return [Finding("info", Text.of("crash.health.inventory_unreadable.title"),
                                Text.of("crash.health.inventory_unreadable.body"))]
            # ohne ACR gibt es schon den Hinweis, ihn zu installieren; "" = vor dieser Pruefung gesichert
            if s.inventory_state != "none" or not self.acr_installed:
                return []
            return [Finding("info", Text.of("crash.health.no_inventory.title"),
                            Text.of("crash.health.no_inventory.body", profile=s.profile or "?"))]
        # Nach dem Start installiert oder aktualisiert: das Spiel kannte die Dateien noch nicht
        later = {n for n, m in self.mods.items() if m.install_ts and m.install_ts > s.start}
        later |= {n for n, t in self.install_times.items() if t and t > s.start}
        skip = later | set(s.own_target)
        files = {n: f for n, f in self.arrival_files.items() if n not in skip}
        self.arrivals = inventory.compare(inv, files, s.active_mods, self.numbered)
        out: list[Finding] = []
        when_ = fmt_time(s.start)
        for a in self.arrivals[:ARRIVAL_SHOWN]:
            body = Text.of("crash.health.not_arrived.body", files=inventory.examples(a), when=when_)
            if a.none_arrived:
                out.append(Finding("medium", Text.of("crash.health.not_arrived.title", mod=a.mod),
                                   body, mod=a.mod, target="mods"))
            else:
                out.append(Finding("low", Text.of("crash.health.partly_arrived.title", mod=a.mod,
                                                  count=len(a.missing), total=a.expected),
                                   body, mod=a.mod, target="mods"))
        rest = self.arrivals[ARRIVAL_SHOWN:]
        if rest:
            names = ", ".join(a.mod for a in rest[:15]) + (f" (+{len(rest) - 15})" if len(rest) > 15 else "")
            level = "medium" if any(a.none_arrived for a in rest) else "low"
            # nur, wenn die Mods-Seite davon auch etwas zeigt
            target = "mods" if any(a.mod in self.mods for a in rest) else ""
            out.append(Finding(level, Text.of("crash.health.not_arrived_more.title", count=len(rest)),
                               Text.of("crash.health.not_arrived_more.body", mods=names), target=target))
        rests = inventory.leftovers(inv, self.arrival_files, s.active_mods)
        if rests:
            folders = ", ".join(rests[:8])
            if len(rests) > 8:
                folders += f" (+{len(rests) - 8})"
            out.append(Finding("info", Text.of("crash.health.leftovers.title", count=len(rests)),
                               Text.of("crash.health.leftovers.body", folders=folders)))
        return out

    def mod_flags(self, diagnoses: dict[str, Diagnosis], health: list[Finding]) -> dict[str, set[str]]:
        flags: dict[str, set[str]] = defaultdict(set)
        for d in diagnoses.values():
            for m in d.suspects:
                flags[m].add(FLAG_SUSPECT)
            for m in d.ruled_out:
                flags[m].add(FLAG_RULED_OUT)
        for f in health:
            if not f.mod:
                continue
            if f.title.key == "crash.health.spam.title":
                flags[f.mod].add(FLAG_SPAM)
        last = next((s for s in reversed(self.sessions) if s.lines), None)
        for c in self.cracks_of(last) if last is not None else []:
            if c.mod and (c.new or c.level == "high"):
                flags[c.mod].add(FLAG_PLUGIN if c.rule == "plugin_refused" else FLAG_CRACK)
        for a in self.arrivals:
            flags[a.mod].add(FLAG_NOT_ARRIVED if a.none_arrived else FLAG_PARTLY)
        # neu = seit dem letzten sauberen Spiel vor dem juengsten Absturz
        latest = max(diagnoses.values(), key=lambda d: d.stamp, default=None)
        for name, _ts in (latest.new_mods if latest else []):
            flags[name].add(FLAG_NEW)
        return dict(flags)

    def requirements(self) -> list[Requirement]:
        out = [Requirement("game", "info" if self.game_version else "warn",
                           Text.of("crash.req.game", version=self.game_version or "?"))]
        for name, ver in sorted(self.fw_versions.items()):
            # nur angezeigt, nicht gegen die Spielversion geprueft -- daher kein gruenes „ok“
            out.append(Requirement(name, "info" if ver else "warn",
                                   Text.of("crash.req.framework", version=ver or "?")))
        latest = next((s for s in reversed(self.sessions) if s.lines), None)
        if latest is not None:
            refused = [ln for ln in latest.lines if ln.source.lower().startswith("red4ext/logs/red4ext-")
                       and (r := knowledge.match(ln.source, ln.text, ln.level)) and r.id == "plugin_refused"]
            out.append(Requirement("RED4ext-Plugins", "bad" if refused else "ok",
                                   Text.of("crash.req.plugins_bad" if refused else "crash.req.plugins_ok",
                                           count=len(refused))))
            script_err = [ln for ln in latest.lines if ln.source.lower().startswith("r6/logs/redscript")
                          and ln.level == "error"]
            if (fail := self.script_failure(latest)) is not None:
                detail = Text.of("crash.req.scripts_failed", count=fail.errors,
                                 mods=scripts.names(fail.culprits))
            else:
                detail = Text.of("crash.req.scripts_bad" if script_err else "crash.req.scripts_ok",
                                 count=len(script_err))
            out.append(Requirement("redscript", "bad" if script_err else "ok", detail))
        out.append(Requirement("Advanced Crash Reporter", "ok" if self.acr_installed else "info",
                               Text.of("crash.req.acr_yes" if self.acr_installed else "crash.req.acr_no")))
        return out

    def run(self) -> Result:
        res = Result(sessions=self.sessions, scanned_at=self.now, game_version=self.game_version)
        for s in self.crashes:
            res.diagnoses[s.stamp] = self.diagnose(s)
        for s in reversed(self.crashes):
            if s.report and s.report.gpu_name:
                res.gpu_name = s.report.gpu_name
                break
        res.health = self.health(res.diagnoses)
        res.requirements = self.requirements()
        res.mod_flags = self.mod_flags(res.diagnoses, res.health)
        latest = next((s for s in reversed(self.sessions) if s.lines), None)
        if latest is not None:
            res.cracks, res.cracks_stamp = self.cracks_of(latest), latest.stamp
            res.scripts = self.script_failure(latest)
        res.clean_baseline = len(self.clean)
        if not res.game_version:
            res.game_version = next((s.game_version for s in reversed(self.sessions) if s.game_version), "")
        return res


def played_profile(s: Session) -> str:
    """Profil des Spiels -- nur, wenn Anvil es gestartet hat; sonst kommt „an/aus“ aus dem offenen Profil."""
    return s.profile if s.active_mods is not None else ""


def fmt_time(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%d.%m. %H:%M") if ts else "?"


def typical_crash_minutes(sessions: list[Session]) -> int:
    """Typische Spielzeit bis zum Absturz -- fuer das Halbieren: kuerzer gespielt zaehlt nicht sicher."""
    durations = [s.duration for s in sessions if s.crashed and s.duration and not s.report_only]
    return round(statistics.median(durations) / 60) if durations else 0
