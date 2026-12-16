"""Was bekannte Meldungen bedeuten -- eigene Erklaerungen, in allen Sprachen.

Jede Regel erkennt eine Logzeile an einem Muster. Die Texte stehen unter
``crash.kb.<id>.title|says|do`` in den Sprachdateien. Eine Regel erklaert nur,
was eine Meldung heisst; ob sie den Absturz ausgeloest hat, entscheidet die
Auswertung (sie kommt auch in sauberen Sitzungen vor -> Hintergrund).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    pattern: re.Pattern
    source: str = ""        # Teil des Log-Pfads, in dem die Regel gilt ("" = ueberall)
    errors_only: bool = False   # nur Zeilen der Stufe „error“ (die Stufe steht nicht mehr im Text)


# redscript ist ganz gescheitert: dann läuft kein einziges Mod-Skript (scripts.py)
SCRIPTS_FAILED = re.compile(r"REDScript compilation has failed", re.I)

RULES: tuple[Rule, ...] = (
    Rule("lua_nil", re.compile(
        r"attempt to (?:call|index) (?:a nil value|(?:global|field|local|upvalue|method) '[^']+' \(a nil value\))",
        re.I)),
    Rule("lua_other", re.compile(r"attempt to (?:perform arithmetic|compare|concatenate)", re.I)),
    Rule("plugin_refused", re.compile(
        r"(?:incompatible|not compatible|unsupported api|requested runtime|was not loaded|could not be loaded"
        r"|failed to load)", re.I), source="red4ext/logs/red4ext-"),
    Rule("resource_missing", re.compile(r"(?:doesn't exist|does not exist|not found)", re.I),
         source="/archivexl/"),
    Rule("sector_mismatch", re.compile(r"(?:target node #\d+ has type|expects \d+ nodes|node count)", re.I),
         source="/archivexl/"),
    Rule("tweak_error", re.compile(r"(?:can't|cannot|failed|unknown|not found|doesn't exist)", re.I),
         source="/tweakxl/"),
    Rule("scripts_failed", SCRIPTS_FAILED, source="r6/logs/redscript"),
    Rule("script_conflict", re.compile(r"overwrites a previous annotation", re.I),
         source="r6/logs/redscript"),
    Rule("class_missing", re.compile(r"(?:redscript class missing|class .{1,60} (?:not found|missing)"
                                     r"|codeware (?:is )?(?:not|missing))", re.I)),
    Rule("cet_mod_load", re.compile(r"(?:error loading mod|failed to load mod|error while loading)", re.I),
         source="cyber_engine_tweaks"),
    Rule("out_of_memory", re.compile(r"(?:out of memory|allocation failed|bad_alloc)", re.I)),
    Rule("stack_overflow", re.compile(r"stack overflow", re.I)),
    Rule("gpu_crash", re.compile(r"(?:gpu crash|device removed|dxgi_error_device|device hung)", re.I)),
    # zuletzt: jede übrige Fehlerzeile von redscript -- die Stufe kommt aus „[ERROR - …]“, nicht aus dem Text
    Rule("script_error", re.compile(r"."), source="r6/logs/redscript", errors_only=True),
)


def match(source: str, text: str, level: str = "") -> Rule | None:
    low_src = source.lower()
    for rule in RULES:
        if rule.source and rule.source not in low_src:
            continue
        if rule.errors_only and level != "error":
            continue
        if rule.pattern.search(text):
            return rule
    return None
