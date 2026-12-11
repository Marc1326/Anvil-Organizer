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

from anvil.core.crash import inventory, knowledge
from anvil.core.crash.locate import ModLocator, is_game_or_system
from anvil.core.crash.model import (
    CLEAN, KIND_ENGINE, KIND_GPU, KIND_MOD, KIND_UNKNOWN, KIND_VRAM,
    Action, Diagnosis, Evidence, Finding, KnowledgeHit, LogLine, Requirement, Result,
    Session, Text,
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
                 install_times: dict[str, float] | None = None):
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

        d = Diagnosis(stamp=s.stamp, kind=kind, verdict=self._verdict(s, kind, suspects, module, offset),
                      confidence=confidence, suspects=suspects)
        d.evidence = self._evidence(s, recent)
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
            rule = knowledge.match(ln.source, ln.text)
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
        return any((r := knowledge.match(ln.source, ln.text)) and r.id == rule_id for ln in s.lines)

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
        return sorted(out, key=lambda f: order.get(f.level, 9))

    def _latest_findings(self, s: Session) -> list[Finding]:
        out: list[Finding] = []
        plugin_lines = [ln for ln in s.lines if ln.source.lower().startswith("red4ext/logs/red4ext-")
                        and (r := knowledge.match(ln.source, ln.text)) and r.id == "plugin_refused"]
        for ln in plugin_lines[:8]:
            mod = self.loc.for_text(ln.text)
            out.append(Finding("medium", Text.of("crash.health.plugin.title", mod=mod or "?"),
                               Text.of("crash.health.plugin.body", line=ln.text[:300]), mod=mod,
                               target="mods" if mod else ""))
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
        missing: dict[str, int] = Counter()
        for ln in s.lines:
            rule = knowledge.match(ln.source, ln.text)
            if rule and rule.id == "resource_missing":
                missing[self.mod_of_line(ln) or "?"] += 1
        for mod, n in missing.most_common(5):
            if mod == "?":
                out.append(Finding("low", Text.of("crash.health.missing_unknown.title", count=n),
                                   Text.of("crash.health.missing.body", count=n)))
            else:
                out.append(Finding("low", Text.of("crash.health.missing.title", mod=mod, count=n),
                                   Text.of("crash.health.missing.body", count=n), mod=mod, target="mods"))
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
            elif f.title.key == "crash.health.plugin.title":
                flags[f.mod].add(FLAG_PLUGIN)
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
                       and (r := knowledge.match(ln.source, ln.text)) and r.id == "plugin_refused"]
            out.append(Requirement("RED4ext-Plugins", "bad" if refused else "ok",
                                   Text.of("crash.req.plugins_bad" if refused else "crash.req.plugins_ok",
                                           count=len(refused))))
            script_err = [ln for ln in latest.lines if ln.source.lower().startswith("r6/logs/redscript")
                          and ln.level == "error"]
            out.append(Requirement("redscript", "bad" if script_err else "ok",
                                   Text.of("crash.req.scripts_bad" if script_err else "crash.req.scripts_ok",
                                           count=len(script_err))))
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
        res.clean_baseline = len(self.clean)
        if not res.game_version:
            res.game_version = next((s.game_version for s in reversed(self.sessions) if s.game_version), "")
        return res


def fmt_time(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%d.%m. %H:%M") if ts else "?"


def typical_crash_minutes(sessions: list[Session]) -> int:
    """Typische Spielzeit bis zum Absturz -- fuer das Halbieren: kuerzer gespielt zaehlt nicht sicher."""
    durations = [s.duration for s in sessions if s.crashed and s.duration and not s.report_only]
    return round(statistics.median(durations) / 60) if durations else 0
