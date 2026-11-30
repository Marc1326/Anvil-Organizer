"""Mods, die im Profil Default fuer andere Profile eingeschaltet werden.

Die Liste liegt in ``.profiles/Default/shared_mods.json``::

    {
      "mods": {"Mod A": ["Profil 1"]},
      "separators": {"Optimierung_separator": ["Profil 1", "Profil 2"]},
      "applied": {"Profil 1": ["Mod A", "Mod B"]}
    }

Ein geteilter Trenner teilt alles, was in der Reihenfolge von Default unter
ihm steht, auch Mods, die spaeter dazukommen. ``applied`` merkt sich, was
ein Profil aus Default bekommt -- nur so laesst sich beim Aufheben sagen,
welche Mods wieder ausgeschaltet werden muessen.

Der Schalter in Default gilt fuer alle Profile: eine dort ausgeschaltete Mod
kommt in kein Profil, bleibt aber geteilt eingestellt und in ``applied``
gemerkt. Schaltet Default sie wieder an, steht sie an ihrem alten Platz.

Die geteilten Mods stehen zusaetzlich in der ``active_mods.json`` des
Zielprofils. Deploy, Zaehler und Konflikte brauchen deshalb nichts davon zu
wissen, und eine aeltere Anvil-Version sieht sie einfach als aktive Mods.
In der Reihenfolge des Zielprofils kommt neu Geteiltes ganz nach unten
(niedrigste Prioritaet) -- die eigenen Mods des Profils gewinnen.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from anvil.core.mod_list_io import (
    read_active_mods, read_profile_modlist, write_active_mods,
    write_profile_modlist,
)

SHARED_FILE = "shared_mods.json"
DEFAULT_PROFILE = "Default"
_SEP_SUFFIX = "_separator"


@dataclass
class SharedMods:
    mods: dict[str, list[str]] = field(default_factory=dict)
    separators: dict[str, list[str]] = field(default_factory=dict)
    applied: dict[str, list[str]] = field(default_factory=dict)
    # Mod -> Profile, fuer die ihr geteilter Trenner NICHT gilt (die Mod
    # wurde bei getrennten Profilen dorthin verschoben)
    exceptions: dict[str, list[str]] = field(default_factory=dict)
    # Was in Default an ist (nicht gespeichert). Default ist der Hauptschalter:
    # eine dort ausgeschaltete Mod kommt in kein Profil. None: nicht bekannt
    default_on: set[str] | None = field(default=None, compare=False)

    def is_empty(self) -> bool:
        return not (self.mods or self.separators or self.applied
                    or self.exceptions)

    def targets(self, name: str) -> list[str]:
        """Profile, fuer die *name* selbst geteilt ist."""
        quelle = self.separators if is_separator(name) else self.mods
        return list(quelle.get(name, []))

    def set_targets(self, name: str, profiles) -> None:
        quelle = self.separators if is_separator(name) else self.mods
        liste = sorted({p for p in profiles if p and p != DEFAULT_PROFILE})
        if liste:
            quelle[name] = liste
        else:
            quelle.pop(name, None)


def is_separator(name: str) -> bool:
    return name.endswith(_SEP_SUFFIX)


def _shared_path(profiles_dir: Path) -> Path:
    return profiles_dir / DEFAULT_PROFILE / SHARED_FILE


def _string_map(wert) -> dict[str, list[str]]:
    """Nur gueltige Eintraege uebernehmen -- von Hand verbogene Dateien
    duerfen das Laden nicht abbrechen."""
    if not isinstance(wert, dict):
        return {}
    ergebnis: dict[str, list[str]] = {}
    for name, profile in wert.items():
        if not isinstance(name, str) or not name or not isinstance(profile, list):
            continue
        liste = sorted({p for p in profile if isinstance(p, str) and p})
        if liste:
            ergebnis[name] = liste
    return ergebnis


def _default_on(profiles_dir: Path) -> set[str] | None:
    """Was in Default an ist -- None, wenn es die Datei nicht gibt oder sie
    unlesbar ist (dann gilt der Hauptschalter nicht, statt alles auszuschalten)."""
    datei = profiles_dir / DEFAULT_PROFILE / "active_mods.json"
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(daten, list):
        return None
    return {n for n in daten if isinstance(n, str)}


def load_shared(profiles_dir: Path) -> SharedMods:
    datei = _shared_path(profiles_dir)
    if not datei.is_file():
        return SharedMods()
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"shared_mods: failed to read {datei}: {exc}", file=sys.stderr)
        return SharedMods()
    if not isinstance(daten, dict):
        return SharedMods()
    return SharedMods(
        mods=_string_map(daten.get("mods")),
        separators=_string_map(daten.get("separators")),
        applied=_string_map(daten.get("applied")),
        exceptions=_string_map(daten.get("exceptions")),
        default_on=_default_on(profiles_dir),
    )


def save_shared(profiles_dir: Path, data: SharedMods) -> bool:
    """Schreibt die Liste. Leer und noch nie angelegt: keine Datei."""
    datei = _shared_path(profiles_dir)
    if data.is_empty() and not datei.exists():
        return True
    if datei.is_symlink():
        print(f"shared_mods: {datei} is a symlink, not written", file=sys.stderr)
        return False
    inhalt = {
        "mods": data.mods,
        "separators": data.separators,
        "applied": data.applied,
        "exceptions": data.exceptions,
    }
    try:
        datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_name(datei.name + ".tmp")
        tmp.write_text(json.dumps(inhalt, indent=2, ensure_ascii=False,
                                  sort_keys=True), encoding="utf-8")
        tmp.replace(datei)
    except OSError as exc:
        print(f"shared_mods: failed to write {datei}: {exc}", file=sys.stderr)
        return False
    return True


def shared_names(data: SharedMods, profile: str, order: list[str],
                 exclude=frozenset(), switched=True) -> list[str]:
    """Alles, was in *profile* aus Default kommt, in der Reihenfolge *order*
    (der von Default -- nur dort entscheidet sich, was unter einem geteilten
    Trenner steht).

    Geteilte Trenner stehen mit drin, damit die Liste sie kennzeichnen kann.
    Im Profil Default selbst ist nichts geteilt. *exclude*: Namen, die nicht
    mehr Default gehoeren (Profile trennen) -- die teilt Default nicht.
    *switched*: nur, was in Default an ist (der Schalter dort gilt fuer alle
    Profile); False: alles, was geteilt eingestellt ist. Ein Trenner zaehlt
    nur mit, wenn unter ihm etwas mitkommt.
    """
    if not profile or profile == DEFAULT_PROFILE:
        return []
    ergebnis: list[str] = []
    unter_geteiltem = False
    for name in order:
        if is_separator(name):
            unter_geteiltem = (profile in data.separators.get(name, ())
                               and name not in exclude)
            if unter_geteiltem:
                ergebnis.append(name)
            continue
        if name in exclude:
            continue
        ueber_trenner = (unter_geteiltem
                         and profile not in data.exceptions.get(name, ()))
        if ueber_trenner or profile in data.mods.get(name, ()):
            ergebnis.append(name)
    if not switched or data.default_on is None:
        return ergebnis
    an = data.default_on
    mods = {n for n in ergebnis if not is_separator(n) and n in an}
    if not mods:
        return []
    # Geteilte Trenner, unter denen fuer dieses Profil nichts mehr an ist,
    # fallen mit weg
    mit_kind: set[str] = set()
    trenner = ""
    for name in order:
        if is_separator(name):
            trenner = name
        elif name in mods and trenner:
            mit_kind.add(trenner)
    return [n for n in ergebnis
            if (n in mit_kind if is_separator(n) else n in mods)]


def before_block(order: list[str], pos: int, block: set[str]) -> int:
    """Einfuegestelle *pos* vor einen direkt davor liegenden Block ziehen
    (ausgeblendete Trenner samt Mods, Profile trennen)."""
    while pos > 0 and order[pos - 1] in block:
        pos -= 1
    return pos


def separator_children(separator: str, order: list[str]) -> list[str]:
    """Was direkt unter *separator* steht, bis zum naechsten Trenner."""
    if separator not in order:
        return []
    kinder = []
    for name in order[order.index(separator) + 1:]:
        if is_separator(name):
            break
        kinder.append(name)
    return kinder


def separator_of(name: str, order: list[str]) -> str:
    """Trenner, unter dem *name* steht ('' = keiner)."""
    trenner = ""
    for eintrag in order:
        if eintrag == name:
            return trenner
        if is_separator(eintrag):
            trenner = eintrag
    return ""


def _real_profiles(profiles_dir: Path) -> list[str]:
    if not profiles_dir.is_dir():
        return []
    try:
        return sorted(
            p.name for p in profiles_dir.iterdir()
            if p.is_dir() and not p.is_symlink()
        )
    except OSError:
        return []


def sync_profiles(profiles_dir: Path, order: list[str],
                  exclude=frozenset(), pinned=frozenset(),
                  owners=None) -> set[str]:
    """Traegt die geteilten Mods in die ``active_mods.json`` aller Profile ein.

    *order*: Reihenfolge von Default (ohne Frameworks). *pinned*: Trenner
    mit eigenem Zielpfad -- eine einzeln geteilte Mod darunter bleibt auch
    im Zielprofil bei ihm, sonst landete sie im Spiel woanders. *owners*
    (Profile trennen, Name -> Profil): unter die Trenner anderer Profile,
    im Zielprofil unsichtbar, rutscht nichts Geteiltes.
    Neu Geteiltes wird eingeschaltet und kommt in der Reihenfolge des
    Zielprofils ganz nach unten -- war es dort schon an, bleibt es, wo es
    ist. Nicht mehr Geteiltes, das hier eingeschaltet wurde, geht wieder aus.
    Welche Mods und Profile geteilt sind, aendert sich dabei nie -- fehlt ein
    Mod-Ordner nur gerade (Laufwerk nicht eingehaengt), darf die
    Einstellung nicht verlorengehen.

    Returns:
        Namen der Profile, deren ``active_mods.json`` oder Reihenfolge sich
        geaendert hat.
    """
    data = load_shared(profiles_dir)
    if data.is_empty() or not order:
        return set()

    profile = set(_real_profiles(profiles_dir))
    geaendert_liste = False
    geaendert: set[str] = set()
    for name in sorted(profile | set(data.applied)):
        if name == DEFAULT_PROFILE:
            continue
        neu = {n for n in shared_names(data, name, order, exclude)
               if not is_separator(n)}
        eingestellt = {n for n in shared_names(data, name, order, exclude,
                                               switched=False)
                       if not is_separator(n)}
        alt = set(data.applied.get(name, []))
        if name in profile:
            pfad = profiles_dir / name
            aktiv = read_active_mods(pfad)
            soll = (aktiv | neu) - (alt - neu)
            if soll != aktiv:
                write_active_mods(pfad, soll)
                geaendert.add(name)
            fremd = {n for n, p in (owners or {}).items()
                     if is_separator(n) and p not in (DEFAULT_PROFILE, name)}
            if _move_to_bottom(profiles_dir, pfad, neu - alt - aktiv,
                               data, name, order, exclude, pinned, fremd):
                geaendert.add(name)
        else:
            # Profil gibt es nicht (mehr) -- nichts zu merken
            neu = eingestellt = set()
        # In Default nur ausgeschaltet: bleibt gemerkt. Schaltet Default es
        # wieder an, kommt es an seinen alten Platz statt neu nach unten.
        merken = neu | (alt & eingestellt)
        if merken:
            if sorted(merken) != data.applied.get(name):
                data.applied[name] = sorted(merken)
                geaendert_liste = True
        elif name in data.applied:
            del data.applied[name]
            geaendert_liste = True

    if geaendert_liste:
        save_shared(profiles_dir, data)
    return geaendert


def _move_to_bottom(profiles_dir: Path, pfad: Path, namen: set[str],
                    data: SharedMods, profile: str, order: list[str],
                    exclude, pinned=frozenset(),
                    hidden=frozenset()) -> bool:
    """Neu Geteiltes ans Ende der Reihenfolge von *profile*.

    Reihenfolge und Trenner kommen aus Default (*order*). Ein Trenner, dessen
    geteilte Mods alle neu sind und unter dem im Profil nichts anderes steht,
    kommt mit ihnen nach unten. Sonst reiht sich eine neue Mod am Ende ihres
    Trenners ein. Das gilt fuer geteilte Trenner und fuer Trenner mit eigenem
    Zielpfad (*pinned*); jede andere einzeln geteilte Mod kommt ans Ende --
    vor eine Schlussgruppe mit geteiltem oder solchem Trenner.
    True, wenn sich etwas geaendert hat.
    """
    if not namen:
        return False
    liste = read_profile_modlist(pfad, profiles_dir)
    if not liste:
        return False
    geteilt = shared_names(data, profile, order, exclude)
    geteilt_set = set(geteilt)
    rest = [n for n in liste if n not in namen]
    unten: set[str] = set()
    # Unter diese Trenner darf keine fremde Mod rutschen: geteilte (dort
    # gilt das Teilen aus Default) und solche mit eigenem Zielpfad
    # (und unsichtbare Trenner anderer Profile, *hidden*)
    eingestellt = shared_names(data, profile, order, exclude, switched=False)
    sperre = ({n for n in eingestellt if is_separator(n)} | set(pinned)
              | set(hidden))
    for name in [n for n in order if n in namen]:
        trenner = separator_of(name, order)
        if not trenner or (trenner not in geteilt_set and trenner not in pinned):
            rest.insert(_bottom_position(rest, sperre), name)
            continue
        kinder = [k for k in separator_children(trenner, order) if k in geteilt_set]
        if (trenner not in unten and all(k in namen for k in kinder)
                and not separator_children(trenner, rest)):
            # Der ganze Trenner ist neu hier und hat hier nichts Eigenes unter
            # sich: mit nach unten. Sonst bleibt er -- seine Mods behalten
            # ihren Trenner (und dessen Zielpfad), Neues reiht sich bei ihm ein.
            if trenner in rest:
                rest.remove(trenner)
            rest.append(trenner)
            unten.add(trenner)
        if trenner not in rest:
            rest.append(name)
            continue
        pos = rest.index(trenner) + 1
        while pos < len(rest) and not is_separator(rest[pos]):
            pos += 1
        rest.insert(pos, name)
    if rest == liste:
        return False
    write_profile_modlist(pfad, rest, profiles_dir, propagate=False)
    return True


def _bottom_position(liste: list[str], sperre: set[str]) -> int:
    """Stelle ganz unten -- aber vor einer Schlussgruppe, deren Trenner in
    *sperre* steht (sonst geriete die Mod unter diesen Trenner)."""
    pos = len(liste)
    while True:
        kopf = next((i for i in range(pos - 1, -1, -1)
                     if is_separator(liste[i])), None)
        if kopf is None or liste[kopf] not in sperre:
            return pos
        pos = kopf


def rename_mod(profiles_dir: Path, old: str, new: str) -> None:
    data = load_shared(profiles_dir)
    if data.is_empty():
        return
    for quelle in (data.mods, data.separators):
        if old in quelle:
            ziele = quelle.pop(old)
            # Wird aus einem Trenner eine Mod (oder umgekehrt), wechselt
            # der Eintrag die Liste -- sonst wertet ihn niemand mehr aus.
            ziel = data.separators if is_separator(new) else data.mods
            ziel[new] = ziele
    for profil, namen in data.applied.items():
        if old in namen:
            data.applied[profil] = sorted({new if n == old else n for n in namen})
    if old in data.exceptions:
        data.exceptions[new] = data.exceptions.pop(old)
    save_shared(profiles_dir, data)


def remove_mod(profiles_dir: Path, name: str) -> None:
    data = load_shared(profiles_dir)
    if data.is_empty():
        return
    data.mods.pop(name, None)
    data.separators.pop(name, None)
    data.exceptions.pop(name, None)
    for profil in list(data.applied):
        rest = [n for n in data.applied[profil] if n != name]
        if rest:
            data.applied[profil] = rest
        else:
            del data.applied[profil]
    save_shared(profiles_dir, data)


def rename_profile(profiles_dir: Path, old: str, new: str) -> None:
    data = load_shared(profiles_dir)
    if data.is_empty():
        return
    for quelle in (data.mods, data.separators, data.exceptions):
        for name, ziele in quelle.items():
            if old in ziele:
                quelle[name] = sorted({new if p == old else p for p in ziele})
    if old in data.applied:
        data.applied[new] = data.applied.pop(old)
    save_shared(profiles_dir, data)


def remove_profile(profiles_dir: Path, name: str) -> None:
    data = load_shared(profiles_dir)
    if data.is_empty():
        return
    for quelle in (data.mods, data.separators, data.exceptions):
        for mod in list(quelle):
            rest = [p for p in quelle[mod] if p != name]
            if rest:
                quelle[mod] = rest
            else:
                del quelle[mod]
    data.applied.pop(name, None)
    save_shared(profiles_dir, data)
