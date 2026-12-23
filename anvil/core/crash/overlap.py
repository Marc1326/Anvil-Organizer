"""Stören sich (Cyberpunk): Mods, die dieselbe Stelle im Spiel ersetzen oder dasselbe Thema haben.

Fünf Arten von Funden (Gruppe ``same_job`` auf der Seite „Reihenfolge“, ``same_topic`` als Hinweis):
- ``same_spot``: zwei Mods ersetzen dieselben Werte/Funktionen -- eine gewinnt, die andere
  wirkt dort nicht oder beide bringen sich durcheinander (Beispiel: zwei Ripperdoc-Mods
  bauen beide die Läden um, am Ende sind sie leer).
- ``same_slot``: eine Mod nimmt einen Cyberware-Platz für sich (z. B. ein Chassis auf ``FaceCW``),
  eine andere legt eigene Cyberware auf genau diesen Platz -- eines von beiden lässt sich
  beim Ripperdoc nicht mehr einsetzen.
- ``replaced_by``: laut Nexus ist eine Mod veraltet und durch eine andere ersetzt -- beide sind an.
- ``incompatible``: laut Nexus-Beschreibung vertragen sich zwei eingeschaltete Mods nicht.
- ``same_topic`` (nur Hinweis): mehrere Mods für dasselbe Thema, z. B. Fahrverhalten.

Nie ein Fund: Übersetzungen, Mods, die die andere laut Nexus brauchen, Fassungen derselben
Nexus-Mod, Zusätze mit dem Namen der anderen Mod und Paare, die der Nutzer als gewollt markiert hat.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from anvil.core.crash.model import OrderFinding, Text
from anvil.core.crash.overlap_scan import Touch, effective

ACCEPTED_FILE = "overlap_ok.json"
# Arten, die ein Paar melden („Ist gewollt“ gilt fürs Paar, „Getrennt testen“ geht)
PAIR_KINDS = ("same_spot", "replaced_by", "incompatible", "same_slot")
KINDS = PAIR_KINDS + ("same_topic",)
_LIST_MAX = 6           # so viele Beispiele stehen im Text

# Themen: (Schlüssel, passt auf ersetzte Tweak-/Lua-Werte, passt auf ini-Abschnitte)
_TOPICS: tuple[tuple[str, re.Pattern, re.Pattern | None], ...] = (
    ("driving", re.compile(r"^(Vehicle\.(VehicleDriveModelData|VehicleWheel|VehicleEngineData|"
                           r"\w*Friction\w*|\w*Handling\w*|\w*Tilt\w*)|CarDrivingFrictionPreset|"
                           r"\w*WheelsFrictionPreset)"),
     re.compile(r"(?i)^(vehicle|physics/vehicle|vehicles)")),
    ("ripperdoc_stock", re.compile(r"^Vendors\.\w*(ripperdoc|ripdoc)\w*\.(itemStock|itemQueries)$"), None),
    ("prices", re.compile(r"^Price\.(Base(Cyberware|Weapon|Hack|Clothing|Consumable)\w*|\w*Multiplier|"
                          r"(Top|Medium|Low)ManufactureQuality)\b"), None),
    ("traffic", re.compile(r"^(Crowd|Traffic)\w*\."), re.compile(r"(?i)^(crowd|traffic)")),
)
# so viele ersetzte Werte braucht eine Mod, damit sie zu einem Thema zählt
_TOPIC_MIN = 2


@dataclass
class OverlapMod:
    name: str
    pos: int
    label: str = ""
    nexus_id: int = 0
    translation_of: str = ""        # Übersetzungs-Mod: Name des Originals
    is_translation: bool = False
    replaced_by: list[int] = field(default_factory=list)   # Nexus-Nummern laut Beschreibung
    incompatible: list[int] = field(default_factory=list)  # laut Beschreibung unverträglich
    needs: list[int] = field(default_factory=list)         # Nexus-Voraussetzungen
    version: str = ""

    @property
    def shown(self) -> str:
        return self.label or self.name


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _related(a: OverlapMod, b: OverlapMod, requires: dict[str, list[str]]) -> bool:
    """Gehören zusammen: gleiche Nexus-Mod, Zusatz/Voraussetzung, Name der einen steckt in der anderen."""
    if a.nexus_id and a.nexus_id == b.nexus_id:
        return True
    if b.name in requires.get(a.name, ()) or a.name in requires.get(b.name, ()):
        return True
    if (b.nexus_id and b.nexus_id in a.needs) or (a.nexus_id and a.nexus_id in b.needs):
        return True
    if (a.translation_of and a.translation_of in (b.name, b.label)) or \
            (b.translation_of and b.translation_of in (a.name, a.label)):
        return True
    na, nb = _norm(a.shown), _norm(b.shown)
    short, long_ = sorted((na, nb), key=len)
    # Zusatz trägt den Namen der Haupt-Mod als ganze Wörter: „Equipment-EX“ → „WEAVE - Equipment-EX
    # Extension“. Ein einzelnes Wort zählt nur am Anfang -- „Healing“ und „Immersive Healing“ sind Gegner.
    if len(short) < 4 or f" {short} " not in f" {long_} ":
        return False
    return " " in short or long_.startswith(short + " ")


def _pair_key(kind: str, a: str, b: str) -> str:
    return f"{kind}:" + "|".join(sorted((a, b)))


def _accepted_pairs(accepted: set[str]):
    """„Ist gewollt“ gilt für das Paar, egal unter welcher Art es gemeldet wurde."""
    pairs = {k.split(":", 1)[1] for k in accepted if ":" in k and k.split(":", 1)[0] in PAIR_KINDS}
    return lambda a, b: "|".join(sorted((a, b))) in pairs


def load_accepted(base: Path) -> set[str]:
    try:
        data = json.loads((base / ACCEPTED_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {str(x) for x in data} if isinstance(data, list) else set()


def accept(base: Path, key: str) -> None:
    keys = load_accepted(base) | {key}
    try:
        base.mkdir(parents=True, exist_ok=True)
        (base / ACCEPTED_FILE).write_text(json.dumps(sorted(keys), ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    except OSError:
        pass


def _shared(ta: Touch, tb: Touch) -> tuple[set[str], set[str]]:
    """(gemeinsam ersetzte Werte, gemeinsam ersetzte Funktionen). Schreiben beide sicher denselben
    Wert, ist es egal, wer gewinnt -- das zählt nicht."""
    a_vals = set(ta.tweaks) | set(ta.lua) | set(ta.ini)
    b_vals = set(tb.tweaks) | set(tb.lua) | set(tb.ini)
    lua = set(ta.lua) | set(tb.lua)        # Lua schreibt später, mit unbekanntem Wert
    vals = {k for k in a_vals & b_vals
            if k in lua or not ta.values.get(k) or ta.values.get(k) != tb.values.get(k)}
    return vals, set(ta.methods) & set(tb.methods)


def _still_uses(name: str, t: Touch, slot: str, touch: dict[str, Touch], pos: dict[str, int] | None = None) -> bool:
    """Legt die Mod noch Teile auf ``slot``, wenn man die anderen eingeschalteten Mods mitrechnet?

    Ein Patch hebt die Belegung auf, wenn er ``<Record>.equipArea`` jedes Teils neu setzt und jede Lua-Datei
    mit diesem Platz unter demselben Pfad ersetzt (mit ``pos``: nur von weiter oben, die gewinnt)."""
    others = [(n, o) for n, o in touch.items() if n != name]
    for entry in t.slot_records:
        slot_, rec = entry.split("|", 1)
        key = f"{rec}.equipArea"
        # der Ersatz zählt nur, wenn er das Teil wirklich woanders hinlegt
        if slot_ == slot and not any((key in o.tweaks or key in o.lua) and entry not in o.slot_records
                                     for _n, o in others):
            return True
    for entry in t.slot_lua:
        slot_, rel = entry.split("|", 1)
        if slot_ == slot and not any(rel in o.lua_files and entry not in o.slot_lua
                                     and (pos is None or pos.get(n, 1 << 30) < pos.get(name, 0))
                                     for n, o in others):
            return True
    return False


def _slot_clash(a: str, ta: Touch, b: str, tb: Touch, touch: dict[str, Touch],
                pos: dict[str, int] | None = None) -> set[str]:
    """Plätze, die die eine Mod für sich nimmt und auf die die andere (nach allen Patches) noch Teile legt."""
    out = {s for s in set(ta.claims) & set(tb.uses) if _still_uses(b, tb, s, touch, pos)}
    return out | {s for s in set(tb.claims) & set(ta.uses) if _still_uses(a, ta, s, touch, pos)}


def _slot_fix_keys(t: Touch, claimed: set[str]) -> set[str]:
    """``Record.equipArea`` der Teile auf fremd genommenen Plätzen -- wer genau die ersetzt, ist der Patch dafür."""
    return {f"{e.split('|', 1)[1]}.equipArea" for e in t.slot_records if e.split("|", 1)[0] in claimed}


def _examples(keys: set[str]) -> str:
    items = sorted(keys)
    text = ", ".join(items[:_LIST_MAX])
    if len(items) > _LIST_MAX:
        text += f" … (+{len(items) - _LIST_MAX})"
    return text


def _topics(t: Touch) -> set[str]:
    out = set()
    vals = list(t.tweaks) + list(t.lua)
    sections = [k.split("|")[0] for k in t.ini]
    for key, rx, ini_rx in _TOPICS:
        hits = sum(1 for v in vals if rx.search(v))
        if ini_rx is not None:
            hits += sum(1 for s in sections if ini_rx.search(s))
        if hits >= _TOPIC_MIN:
            out.add(key)
    return out


def check(mods: list[OverlapMod], touch: dict[str, Touch], requires: dict[str, list[str]] | None = None,
          accepted: set[str] | None = None, domain: str = "") -> list[OrderFinding]:
    requires = requires or {}
    accepted = accepted or set()
    live = sorted((m for m in mods if not m.is_translation), key=lambda m: m.pos)
    touch = effective({m.name: touch[m.name] for m in mods if m.name in touch})
    # „Ist gewollt“ gilt für das Paar, egal unter welcher Art es gemeldet wurde
    ok = _accepted_pairs(accepted)
    found: list[OrderFinding] = []
    paired: set[tuple[str, str]] = set()

    # ── veraltet laut Nexus ─────────────────────────────────────────
    by_id: dict[int, list[OverlapMod]] = defaultdict(list)
    for m in live:
        if m.nexus_id:
            by_id[m.nexus_id].append(m)
    for m in live:
        newer = [n for i in m.replaced_by for n in by_id.get(i, ())
                 if n.name != m.name and not _related(m, n, requires) and not ok(m.name, n.name)]
        if not newer:
            continue
        found.append(OrderFinding(
            kind="replaced_by", group="same_job", level="high", area="job",
            mods=[m.name] + [n.name for n in newer], off=[m.name],
            why=Text.of("crash.order.replaced_by.why", a=m.shown, b=", ".join(n.shown for n in newer)),
            fix=Text.of("crash.order.replaced_by.fix", a=m.shown),
            source=f"https://www.nexusmods.com/{domain}/mods/{m.nexus_id}" if domain and m.nexus_id else ""))
        for n in newer:
            paired.add(tuple(sorted((m.name, n.name))))

    # ── unverträglich laut Nexus ────────────────────────────────────
    for m in live:
        for other in [n for i in m.incompatible for n in by_id.get(i, ())
                      if n.name != m.name and not _related(m, n, requires) and not ok(m.name, n.name)]:
            pair = tuple(sorted((m.name, other.name)))
            if pair in paired:
                continue
            found.append(OrderFinding(
                kind="incompatible", group="same_job", level="high", area="job", mods=[m.name, other.name],
                why=Text.of("crash.order.incompatible.why", a=m.shown, b=other.shown),
                fix=Text.of("crash.order.incompatible.fix", a=m.shown, b=other.shown),
                source=f"https://www.nexusmods.com/{domain}/mods/{m.nexus_id}" if domain and m.nexus_id else ""))
            paired.add(pair)

    # ── dieselbe Stelle ─────────────────────────────────────────────
    claimed = {c for m in live if m.name in touch for c in touch[m.name].claims}
    for i, a in enumerate(live):
        ta = touch.get(a.name)
        if ta is None or ta.empty():
            continue
        for b in live[i + 1:]:
            tb = touch.get(b.name)
            if tb is None or tb.empty() or tuple(sorted((a.name, b.name))) in paired:
                continue
            vals, methods = _shared(ta, tb)
            if not vals and not methods:
                continue
            # Patch, der nur Teile von einem fremd genommenen Cyberware-Platz wegräumt: gewollt
            if not methods and claimed and (vals <= _slot_fix_keys(ta, claimed) or vals <= _slot_fix_keys(tb, claimed)):
                continue
            if _related(a, b, requires):
                continue
            if ok(a.name, b.name):
                continue
            spots = vals | {f"{x}()" for x in methods}
            found.append(OrderFinding(
                kind="same_spot", group="same_job", level="high" if methods else "medium", area="job",
                mods=[a.name, b.name],
                why=Text.of("crash.order.same_spot.why", a=a.shown, b=b.shown, count=len(spots),
                            spots=_examples(spots)),
                fix=Text.of("crash.order.same_spot.fix", a=a.shown, b=b.shown)))
            paired.add(tuple(sorted((a.name, b.name))))

    # ── derselbe Cyberware-Platz ────────────────────────────────────
    pos = {m.name: m.pos for m in live}
    fixers = {m.name: touch[m.name] for m in live if m.name in touch}   # Übersetzungen sind kein Patch
    for a in live:
        ta = touch.get(a.name)
        if ta is None or not ta.claims:
            continue
        for b in live:
            tb = touch.get(b.name)
            pair = tuple(sorted((a.name, b.name)))
            if b.name == a.name or tb is None or pair in paired:
                continue
            slots = {s for s in set(ta.claims) & set(tb.uses) if _still_uses(b.name, tb, s, fixers, pos)}
            if not slots or _related(a, b, requires) or ok(a.name, b.name):
                continue
            found.append(OrderFinding(
                kind="same_slot", group="same_job", level="high", area="job", mods=[a.name, b.name],
                why=Text.of("crash.order.same_slot.why", a=a.shown, b=b.shown, slots=", ".join(sorted(slots))),
                fix=Text.of("crash.order.same_slot.fix", a=a.shown, b=b.shown)))
            paired.add(pair)

    # ── dasselbe Thema (Hinweis) ────────────────────────────────────
    groups: dict[str, list[OverlapMod]] = defaultdict(list)
    for m in live:
        t = touch.get(m.name)
        if t is not None:
            for topic in _topics(t):
                groups[topic].append(m)
    for topic, ms in sorted(groups.items()):
        # Zusätze und Voraussetzungen zählen nicht als eigene Mod für dasselbe Thema
        own: list[OverlapMod] = []
        for m in ms:
            if not any(_related(m, o, requires) for o in own):
                own.append(m)
        if len(own) < 2:
            continue
        # jedes Paar steht schon oben als Fund (oder ist gewollt) -- kein zweiter Hinweis
        if all(tuple(sorted((x.name, y.name))) in paired or ok(x.name, y.name)
               for i, x in enumerate(own) for y in own[i + 1:]):
            continue
        key = f"same_topic:{topic}:" + "|".join(sorted(m.name for m in own))
        if key in accepted:
            continue
        found.append(OrderFinding(
            kind="same_topic", group="hint", level="low", area="job", mods=[m.name for m in own],
            why=Text.of(f"crash.order.same_topic.why_{topic}", mods=", ".join(f"„{m.shown}“" for m in own),
                        count=len(own)),
            fix=Text.of("crash.order.same_topic.fix")))
    return found


def finding_key(f: OrderFinding) -> str:
    """Schlüssel für „Ist gewollt“."""
    if f.kind == "same_topic":
        topic = f.why.key.removeprefix("crash.order.same_topic.why_")
        return f"same_topic:{topic}:" + "|".join(sorted(f.mods))
    return _pair_key(f.kind, f.mods[0], f.mods[1])


def finding_keys(f: OrderFinding) -> list[str]:
    """Alle Schlüssel für „Ist gewollt“ -- bei „ersetzt durch“ mit mehreren Nachfolgern jedes Paar."""
    if f.kind == "replaced_by":
        return [_pair_key(f.kind, f.mods[0], n) for n in f.mods[1:]]
    return [finding_key(f)]


_GROUP_ORDER = {"too_many": 0, "same_job": 1, "order": 2, "hint": 3}


def merge(order: list[OrderFinding], extra: list[OrderFinding]) -> list[OrderFinding]:
    """Reihenfolge-Funde und „Stören sich“ zusammen, nach Gruppe sortiert (stabil)."""
    return sorted(order + extra, key=lambda f: _GROUP_ORDER.get(f.group, 9))


def run(order_mods: list, mods_dir: Path | None, base: Path, domain: str = "",
        requires: dict[str, list[str]] | None = None, stop=lambda: False) -> list[OrderFinding]:
    """Liest Meta-Daten, Inhalt (Zwischenspeicher) und Nexus-Hinweise; dann ``check``."""
    if mods_dir is None or not order_mods:
        return []
    try:
        return _run(order_mods, mods_dir, base, domain, requires, stop)
    except Exception as exc:  # noqa: BLE001 -- dieser Teil darf die übrige Auswertung nicht kosten
        print(f"[crash-help] Prüfung „Stören sich“ fehlgeschlagen: {exc}", flush=True)
        return []


def _run(order_mods: list, mods_dir: Path, base: Path, domain: str,
         requires: dict[str, list[str]] | None, stop) -> list[OrderFinding]:
    from anvil.core.crash import overlap_scan, superseded
    mods = [mod_info(mods_dir, m.name, m.pos, getattr(m, "label", "")) for m in order_mods]
    touch = overlap_scan.touches(mods_dir, [m.name for m in mods], base / overlap_scan.CACHE_FILE, stop)
    if domain:
        ids = [m.nexus_id for m in mods if m.nexus_id and not m.is_translation]
        versions: dict[int, str] = {}
        for m in mods:
            versions.setdefault(m.nexus_id, m.version)
        with_nexus(mods, superseded.refresh(base / superseded.CACHE_FILE, domain, ids, stop=stop,
                                            versions=versions))
    return check(mods, touch, requires, load_accepted(base), domain)


def with_nexus(mods: list[OverlapMod], cache: dict[str, dict]) -> list[OverlapMod]:
    """Trägt „ersetzt durch“, „unverträglich“ und Voraussetzungen aus dem Nexus-Speicher ein."""
    from anvil.core.crash import superseded
    for m in mods:
        if m.nexus_id:
            m.replaced_by = superseded.lookup(cache, m.nexus_id)
            m.incompatible = superseded.lookup(cache, m.nexus_id, "bad")
            m.needs = superseded.lookup(cache, m.nexus_id, "needs")
    return mods


def with_requirements(mods: list[OverlapMod], path: Path | None, domain: str) -> list[OverlapMod]:
    """Ergänzt ``needs`` um die gespeicherten Nexus-Voraussetzungen (Mod-Fenster, ``nexus_requirements.json``)."""
    from anvil.core import nexus_requirements
    if path is None or not domain:
        return mods
    for m in mods:
        if not m.nexus_id:
            continue
        try:
            cached = nexus_requirements.load_cache(path, domain, m.nexus_id) or []
        except (AttributeError, TypeError, ValueError):
            continue
        m.needs += [r.mod_id for r in cached if r.mod_id and r.mod_id not in m.needs]
    return mods


def against(new: OverlapMod, t: Touch, others: list[OverlapMod], touch: dict[str, Touch],
            accepted: set[str] | None = None, pos: dict[str, int] | None = None) -> list[OverlapMod]:
    """Mods aus ``others``, mit denen die neue Mod dieselbe Stelle ersetzt oder denselben
    Cyberware-Platz braucht (schnell, nur ein Paar je Mod). ``pos``: Plätze in der Liste, wenn bekannt
    (sonst zählt ein Lua-Patch unabhängig davon, ob er über dem Original steht)."""
    ok = _accepted_pairs(accepted or set())
    if new.is_translation or t.empty():
        return []
    out = []
    touch = effective({**{o.name: touch[o.name] for o in others if o.name in touch}, new.name: t})
    t = touch[new.name]
    every = {o.name: touch[o.name] for o in others if not o.is_translation and o.name in touch}
    every[new.name] = t
    claimed = {c for x in every.values() for c in x.claims}
    for o in others:
        to = touch.get(o.name)
        if o.name == new.name or o.is_translation or to is None or to.empty():
            continue
        vals, methods = _shared(t, to)
        if not methods and claimed and (vals <= _slot_fix_keys(t, claimed) or vals <= _slot_fix_keys(to, claimed)):
            vals = set()       # Patch für einen fremd genommenen Cyberware-Platz
        if (vals or methods or _slot_clash(new.name, t, o.name, to, every, pos)) \
                and not _related(new, o, {}) \
                and not ok(new.name, o.name):
            out.append(o)
    return out


def mod_info(mods_dir: Path, name: str, pos: int = 0, label: str = "") -> OverlapMod:
    """OverlapMod mit Nexus-Nummer und Übersetzungs-Kennung aus der meta.ini."""
    from anvil.core.mod_markers import META_KEY
    from anvil.core.mod_metadata import read_meta_ini
    from anvil.core.mod_translations import KEY_OF, looks_like_translation
    try:
        meta = read_meta_ini(mods_dir / name)
    except Exception:  # noqa: BLE001
        meta = {}
    raw = str(meta.get("modid", "")).strip()
    of = str(meta.get(KEY_OF, "") or "").strip()
    marked = str(meta.get(META_KEY, "")).strip() == "translation"
    return OverlapMod(name, pos, label, int(raw) if raw.isdigit() else 0, of,
                      is_translation=bool(of) or marked or looks_like_translation(label or name),
                      version=str(meta.get("version", "") or "").strip())
