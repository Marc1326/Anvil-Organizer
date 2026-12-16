"""redscript ist gescheitert: dann läuft in diesem Spiel kein einziges Mod-Skript.

Hier steht, welche Mods redscript als schuldig nennt und -- wenn ein Skript ein
Modul einer anderen Mod braucht („module 'RedFunctions.Json' has no members or
does not exist“) -- welche Mod das Modul liefert und ob sie fehlt oder aus ist.
"""

from __future__ import annotations

import re
from pathlib import Path

from anvil.core.crash.knowledge import SCRIPTS_FAILED
from anvil.core.crash.locate import ModLocator
from anvil.core.crash.model import LogLine, MissingModule, ScriptFailure, Text
from anvil.core.mod_translations import looks_like_translation

MISSING = "missing"     # keine installierte Mod liefert das Modul
OFF = "off"             # installiert, im gespielten Profil aus
FW_OFF = "fw_off"       # Framework, in der Framework-Liste aus
ON = "on"               # an -- und fehlt trotzdem (zu alt oder nicht angekommen)
NAMES_SHOWN = 8

_LISTED = re.compile(r"caused by mods listed below:(.*?)(?:You should|$)", re.I | re.S)
_ITEM = re.compile(r"^\s*-\s+(.+?)\s*$", re.M)
_UNRESOLVED = re.compile(r"module '([\w.]+)' has no members or does not exist", re.I)
_SCRIPT_DIR = re.compile(r"r6[\\/]scripts[\\/]([^\\/:\"']+)", re.I)
_SCRIPT_FILE = re.compile(r"(r6[\\/]scripts[\\/][^:\"'<>|]+?\.reds)\b", re.I)
_MODULE = re.compile(r"^\s*module\s+([\w.]+)", re.M)
_HEAD = 8192            # „module …“ steht ganz oben in der Datei

Sources = dict[str, tuple[Path | None, list[str]]]


def _is_redscript(line: LogLine) -> bool:
    return line.source.lower().startswith("r6/logs/redscript")


def failed_line(lines: list[LogLine]) -> LogLine | None:
    return next((ln for ln in lines if _is_redscript(ln) and SCRIPTS_FAILED.search(ln.text)), None)


def listed(text: str) -> list[str]:
    """Namen unter „caused by mods listed below:“, in der Reihenfolge des Logs."""
    m = _LISTED.search(text)
    if not m:
        return []
    out: list[str] = []
    for name in _ITEM.findall(m.group(1)):
        if name not in out:
            out.append(name)
    return out


def _declared(path: Path) -> list[str]:
    try:
        with path.open("rb") as fh:
            head = fh.read(_HEAD).decode("utf-8-sig", errors="replace")
    except OSError:
        return []
    return _MODULE.findall(head)


def providers(sources: Sources, need: dict[str, set[str]], skip: set[str],
              rank) -> dict[str, str]:
    """Modul-Wurzel -> Mod, die es liefert.

    *need*: Wurzel -> volle Modulnamen aus den Fehlern. Wer genau das Modul deklariert,
    gewinnt vor einer Mod, bei der nur die Wurzel passt (Zusätze und Übersetzungen
    schreiben oft ``module EquipmentEx`` in ihre eigenen Dateien). Danach: wer einen
    Ordner ``r6/scripts/<Wurzel>`` hat, wer die meisten Dateien unter der Wurzel hat,
    dann *rank*. Mods aus *skip* (die mit dem import) liefern nie.
    """
    score: dict[str, dict[str, tuple[int, int, int]]] = {root: {} for root in need}
    for mod, (folder, files) in sources.items():
        if folder is None or mod in skip:
            continue
        for rel in files:
            if not rel.lower().endswith(".reds"):
                continue
            for module in _declared(folder / rel):
                root = module.split(".")[0]
                if root not in need:
                    continue
                exact = any(module == full or module.startswith(full + ".") for full in need[root])
                own = rel.replace("\\", "/").lower().startswith(f"r6/scripts/{root.lower()}/")
                best, home, count = score[root].get(mod, (0, 0, 0))
                score[root][mod] = (max(best, int(exact)), max(home, int(own)), count + 1)
    return {root: min(cands, key=lambda m: (-cands[m][0], -cands[m][1], -cands[m][2], rank(m)))
            for root, cands in score.items() if cands}


def find(lines: list[LogLine], sources: Sources, frameworks: set[str], is_on) -> ScriptFailure | None:
    """Schuldige und fehlende Module, wenn redscript gescheitert ist -- sonst None.

    *sources*: Mod -> (Ordner, Dateien) aller installierten Mods und Frameworks.
    *is_on*: Mod -> war sie im gespielten Spiel an?
    """
    failed = failed_line(lines)
    if failed is None:
        return None

    reds = {m: sum(1 for f in files if f.lower().endswith(".reds")) for m, (_d, files) in sources.items()}

    def rank(m: str) -> tuple:
        # eingeschaltete zuerst, dann das Framework, dann keine Übersetzung (sie legt sich mit ein,
        # zwei Dateien in den Ordner ihrer Haupt-Mod), dann wer mehr Skripte hat
        return not is_on(m), m not in frameworks, looks_like_translation(m), -reds[m], m.lower()

    # eine Liste in Rang-Reihenfolge: wer zuerst steht, bekommt einen geteilten Ordner
    first = sorted(sources, key=rank)
    loc = ModLocator({m: sources[m][1] for m in first})
    # dieselbe Datei in zwei eingeschalteten Mods: die Übersetzung steht über ihrer Haupt-Mod,
    # ihre Kopie ist die, die redscript übersetzt
    by_file: dict[str, str] = {}
    for m in sorted(sources, key=lambda m: (not is_on(m), not looks_like_translation(m)) + rank(m)[1:]):
        for f in sources[m][1]:
            by_file.setdefault(f.replace("\\", "/").lower(), m)

    def mod_of(text: str) -> str:
        # erst die genaue Datei aus dem Log, dann der Ordner
        m = _SCRIPT_FILE.search(text)
        if m and (mod := by_file.get(m.group(1).replace("\\", "/").lower())):
            return mod
        if (mod := loc.for_text(text)):
            return mod
        m = _SCRIPT_DIR.search(text)
        return m.group(1) if m else ""

    errors = [ln for ln in lines if _is_redscript(ln) and ln.level == "error" and ln is not failed]
    culprits: list[str] = []
    named = [loc.for_script(n) or n for n in listed(failed.text)]
    for mod in named or [mod_of(ln.text) for ln in errors]:
        if mod and mod not in culprits:
            culprits.append(mod)
    need: dict[str, set[str]] = {}
    users: dict[str, list[str]] = {}
    for ln in errors:
        m = _UNRESOLVED.search(ln.text)
        if not m:
            continue
        root = m.group(1).split(".")[0]
        need.setdefault(root, set()).add(m.group(1))
        if (user := mod_of(ln.text)) and user not in users.setdefault(root, []):
            users[root].append(user)
    skip = {u for us in users.values() for u in us}
    by_root = providers(sources, need, skip, rank) if need else {}
    missing: list[MissingModule] = []
    for root in need:
        prov = by_root.get(root, "")
        if not prov:
            state = MISSING
        elif is_on(prov):
            state = ON
        else:
            state = FW_OFF if prov in frameworks else OFF
        user = users.get(root, [])
        missing.append(MissingModule(root, user[0] if user else "", prov, state))
    # was aus ist, zuerst: das ist der Grund, die Mods mit dem import sind nur die Folge
    order = {OFF: 0, FW_OFF: 0, MISSING: 1, ON: 2}
    missing.sort(key=lambda x: (order[x.state], x.module.lower()))
    return ScriptFailure(culprits, missing, len(errors))


def names(culprits: list[str]) -> str:
    """Schuldige für die Anzeige: höchstens acht, dann „(+n)“."""
    shown = ", ".join(culprits[:NAMES_SHOWN]) or "?"
    return shown + (f" (+{len(culprits) - NAMES_SHOWN})" if len(culprits) > NAMES_SHOWN else "")


def reason(m: MissingModule, profile: str) -> Text:
    """Warum ein Modul fehlt, als Satz. *profile*: "" = welches Profil lief, ist unbekannt."""
    user = m.needed_by or "?"
    if m.state == MISSING:
        return Text.of("crash.scripts.missing", mod=user, module=m.module)
    if m.state == OFF:
        return (Text.of("crash.scripts.off", mod=user, need=m.provider, profile=profile) if profile
                else Text.of("crash.scripts.off_here", mod=user, need=m.provider))
    if m.state == FW_OFF:
        return Text.of("crash.scripts.fw_off", mod=user, need=m.provider)
    return Text.of("crash.scripts.on", mod=user, need=m.provider, module=m.module)


def reasons(fail: ScriptFailure, profile: str) -> tuple[Text, ...]:
    return tuple(reason(m, profile) for m in fail.missing)
