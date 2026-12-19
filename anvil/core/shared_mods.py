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
(niedrigste Prioritaet) -- die eigenen Mods des Profils gewinnen. Bei
getrennten Profilen kommt es direkt ueber die naechste geteilte Mod, die in
Default unter ihm steht (gleicher Trenner) und die es dort auch gibt; ein
neu geteilter Trenner kommt hinter den Block seines geteilten Vorgaengers
aus Default.
Das mit Default gekoppelte Profil hat fuer alles Geteilte dieselbe
Reihenfolge wie Default, auch die der geteilten Trenner (``align_order``).
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from anvil.core.subseparators import (
    heads_over, insert_pos, is_subseparator, sub_children, sub_of)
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
    # Mod -> Profile, fuer die ihr geteilter Trenner NICHT gilt (bei getrennten
    # Profilen verschoben oder dort herausgenommen, shared_take_out)
    exceptions: dict[str, list[str]] = field(default_factory=dict)
    # Neu angelegte Profile, die beim ersten Koppeln das Fenster „Default fuer
    # neues Profil“ bekommen (danach fallen sie heraus)
    fresh: list[str] = field(default_factory=list)
    # Was in Default an ist (nicht gespeichert). Default ist der Hauptschalter:
    # eine dort ausgeschaltete Mod kommt in kein Profil. None: nicht bekannt
    default_on: set[str] | None = field(default=None, compare=False)

    def is_empty(self) -> bool:
        return not (self.mods or self.separators or self.applied
                    or self.exceptions or self.fresh)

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
    ergebnis = SharedMods(
        mods=_string_map(daten.get("mods")),
        separators=_string_map(daten.get("separators")),
        applied=_string_map(daten.get("applied")),
        exceptions=_string_map(daten.get("exceptions")),
        default_on=_default_on(profiles_dir),
    )
    roh = daten.get("fresh")
    if isinstance(roh, list):
        ergebnis.fresh = sorted({p for p in roh if isinstance(p, str) and p})
    return ergebnis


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
        "fresh": data.fresh,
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
    # Eine einzeln geteilte Mod bringt ihren Unter-Trenner mit
    kopf = heads_over({n for n in ergebnis if not is_subseparator(n)}, order) - set(exclude)
    if kopf - set(ergebnis):
        drin = set(ergebnis) | kopf
        ergebnis = [n for n in order if n in drin]
    if not switched or data.default_on is None:
        return ergebnis
    an = data.default_on
    # Unter-Trenner haben keinen Schalter: sie kommen mit, wenn darunter etwas an ist
    mods = {n for n in ergebnis
            if not is_separator(n) and not is_subseparator(n) and n in an}
    if not mods:
        return []
    mods |= heads_over(mods, order) & kopf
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
    Zielprofils ganz nach unten (mit *owners* direkt ueber seinen Nachbarn
    aus Default, ein Trenner hinter den Block seines geteilten Vorgaengers,
    wenn es den dort gibt) -- war es dort schon an, bleibt es, wo es ist. Nicht
    mehr Geteiltes, das hier eingeschaltet wurde, geht wieder aus.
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
            # Neben den Nachbarn nur bei getrennten Profilen (*owners*)
            if _move_to_bottom(profiles_dir, pfad, neu - alt - aktiv,
                               data, name, order, exclude, pinned, fremd,
                               beside=owners is not None):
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
                    hidden=frozenset(), beside: bool = False) -> bool:
    """Neu Geteiltes in die Reihenfolge von *profile* einreihen.

    Mit *beside* (getrennte Profile): Steht in Default darunter (unter
    demselben Trenner) eine geteilte Mod, die auch hier steht, kommt es
    direkt ueber die naechste davon. Unter einen gesperrten Trenner, unter
    dem es nicht schon in Default steht, kommt es so aber nie. Ein Trenner,
    der mit seinen Mods neu kommt, landet hinter dem Block des geteilten
    Trenners, der in Default ueber ihm steht -- unten ueberholte er beim
    Abgleich sonst einen alten Block (``align_blocks``).

    Sonst gilt:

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
        # Steht in Default unter ihr eine Mod, die auch hier steht, kommt
        # sie hier direkt ueber die naechste davon -- sonst landete eine Uebersetzung
        # unter ihrem Original und verloere im Spiel
        nachbar = (_neighbour_below(name, order, rest, geteilt_set)
                   if beside else None)
        if nachbar is not None:
            bei = separator_of(nachbar, rest)
            # Gesperrt sind auch die unsichtbaren Trenner anderer Profile
            if bei == trenner or (trenner not in sperre
                                  and bei not in sperre):
                rest.insert(rest.index(nachbar), name)
                continue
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
            vor = (_separator_above(trenner, order, rest,
                                    sperre & set(eingestellt))
                   if beside else None)
            if vor is None:
                rest.append(trenner)
            else:
                pos = rest.index(vor) + 1
                while pos < len(rest) and not is_separator(rest[pos]):
                    pos += 1
                rest.insert(pos, trenner)
            unten.add(trenner)
        if trenner not in rest:
            rest.append(name)
            continue
        rest.insert(insert_pos(rest, rest.index(trenner) + 1, name,
                               sub_of(name, order)), name)
    if rest == liste:
        return False
    write_profile_modlist(pfad, rest, profiles_dir, propagate=False)
    return True


def _separator_above(trenner: str, order: list[str], liste: list[str],
                     geteilt) -> str | None:
    """Naechster geteilter Trenner ueber *trenner* in *order*, der in
    *liste* steht."""
    da = set(liste)
    for n in reversed(order[:order.index(trenner)]):
        if n in geteilt and n in da and is_separator(n):
            return n
    return None


def _neighbour_below(name: str, order: list[str], liste: list[str],
                     geteilt: set[str]) -> str | None:
    """Naechste geteilte Mod unter *name* in *order* (bis zum naechsten
    Trenner), die in *liste* steht."""
    da = set(liste)
    for n in order[order.index(name) + 1:]:
        if is_separator(n):
            return None
        if n in geteilt and n in da:
            return n
    return None


def follow_order(target: list[str], source: list[str], names) -> list[str]:
    """*names* in *target* so ordnen, wie sie in *source* stehen.

    Die Plaetze bleiben dieselben: alles andere steht danach, wo es stand,
    und jede Mod bleibt unter ihrem Trenner (der kann einen eigenen Zielpfad
    haben). Innerhalb eines Trenners bekommen die genannten Mods ihre Plaetze
    in der Reihenfolge von *source*.
    """
    rang = {n: i for i, n in enumerate(source)}
    # Unter-Trenner bleiben stehen -- wanderte einer, fiele eine eigene Mod
    # aus seinem Unterblock
    namen = {n for n in names if n in rang and not is_separator(n) and not is_subseparator(n)}
    ergebnis = list(target)
    start = 0
    for i in range(len(target) + 1):
        if i < len(target) and not is_separator(target[i]):
            continue
        plaetze = [j for j in range(start, i) if target[j] in namen]
        for j, n in zip(plaetze, sorted((target[j] for j in plaetze),
                                        key=rang.__getitem__)):
            ergebnis[j] = n
        start = i + 1
    return ergebnis


def _separator_map(liste: list[str]) -> dict[str, str]:
    """Name -> Trenner darueber ('' = keiner)."""
    karte: dict[str, str] = {}
    trenner = ""
    for n in liste:
        if is_separator(n):
            trenner = n
        else:
            karte[n] = trenner
    return karte


def _common_names(profiles_dir: Path, source: str, target: str,
                  order: list[str], exclude, separators: bool = False) -> set[str]:
    """Was beide Profile aus Default gemeinsam haben (Mods, mit
    *separators* nur die geteilten Trenner)."""
    anderes = target if source == DEFAULT_PROFILE else source
    data = load_shared(profiles_dir)
    return {n for n in shared_names(data, anderes, order, exclude,
                                    switched=False)
            if is_separator(n) == separators}


def _blocks(liste: list[str]) -> list[list[str]]:
    """Trenner mit den Mods darunter; der erste Block hat keinen Trenner."""
    bloecke: list[list[str]] = [[]]
    for n in liste:
        if is_separator(n):
            bloecke.append([n])
        else:
            bloecke[-1].append(n)
    return bloecke


def align_blocks(target: list[str], source: list[str], mods,
                 separators) -> list[str]:
    """*target* fuer das Gemeinsame wie *source* ordnen.

    *separators*: Trenner, die es in beiden Profilen gibt. Nur zwischen
    ihnen wechselt eine Mod den Trenner (alter und neuer muessen beide
    dazugehoeren) -- dann landen ihre Dateien am selben Ort wie in
    *source*. Von den Bloecken dieser Trenner bleiben so viele wie moeglich
    stehen (``_kept_blocks``); die uebrigen kommen direkt hinter den Block,
    der in *source* ueber ihnen steht (ohne solchen vor den ersten) -- sonst rutschte z. B. ein neu
    geteilter Trenner, der hier noch ganz unten steht, einen anderen Block
    unter die eigenen Mods des Profils. Alle anderen Bloecke bleiben, wo sie
    sind. Innerhalb eines Trenners ruecken die gemeinsamen Mods wie in
    *source* (``follow_order``), alles andere bleibt auf seinem Platz.
    """
    dort = _separator_map(source)
    trenner = set(separators) & set(source) & set(target)
    hier = _separator_map(target)
    bloecke = _blocks(target)
    kopf = {b[0]: b for b in bloecke[1:]}
    rang = {n: i for i, n in enumerate(source)}
    # Ein Unter-Trenner wandert nur mit, wenn unter ihm keine eigene Mod des
    # Profils steht -- sonst bliebe sie zurueck und fiele aus ihm heraus
    for name in [n for n in source if n in mods and n in hier and (
            not is_subseparator(n)
            or all(k in mods for k in sub_children(n, target)))]:
        alt, neu = hier[name], dort.get(name, "")
        if alt != neu and alt in trenner and neu in trenner:
            kopf[alt].remove(name)
            # Ueber die naechste geteilte Mod darunter aus *source*, sonst
            # ruecken unberuehrte Mods beim Ordnen unter eigene Mods
            block = kopf[neu]
            unten = next((n for n in source[rang[name] + 1:]
                          if is_separator(n) or (n in mods and n in block)),
                         None)
            if unten is None or is_separator(unten):
                block.append(name)
            else:
                block.insert(block.index(unten), name)
    geteilt = [b for b in bloecke[1:] if b[0] in trenner]
    bleiben = _kept_blocks(geteilt, rang)
    wandern = sorted((b for b in geteilt if b[0] not in bleiben),
                     key=lambda b: rang[b[0]])
    bloecke = [b for b in bloecke if not b or b[0] not in trenner
               or b[0] in bleiben]
    for block in wandern:
        davor = [i for i, b in enumerate(bloecke)
                 if b and b[0] in trenner and rang[b[0]] < rang[block[0]]]
        if davor:
            bloecke.insert(max(davor, key=lambda i: rang[bloecke[i][0]]) + 1,
                           block)
        else:
            danach = [i for i, b in enumerate(bloecke)
                      if b and b[0] in trenner]
            bloecke.insert(min(danach) if danach else len(bloecke), block)
    ergebnis = [n for b in bloecke for n in b]
    hier = _separator_map(ergebnis)
    gleich = {n for n in mods if n in hier and n in dort and hier[n] == dort[n]}
    return follow_order(ergebnis, source, gleich)


def _kept_blocks(bloecke: list[list[str]], rang: dict) -> set[str]:
    """Die Trenner, deren Bloecke stehen bleiben: die laengste Folge, die
    schon wie in der Quelle steht. Bei Gleichstand bleiben die oberen --
    ein neu angekommener Block steht unten und wandert dann selbst an seinen
    Platz, statt alte Bloecke unter die eigenen Mods zu schieben."""
    if not bloecke:
        return set()
    n = len(bloecke)
    wert = [n * n + 1 + (n - i) for i in range(n)]
    beste = wert[:]
    vor = [-1] * len(bloecke)
    for i in range(len(bloecke)):
        for j in range(i):
            if (rang[bloecke[j][0]] < rang[bloecke[i][0]]
                    and beste[j] + wert[i] > beste[i]):
                beste[i], vor[i] = beste[j] + wert[i], j
    i = max(range(n), key=lambda k: (beste[k], -k))
    bleiben = set()
    while i >= 0:
        bleiben.add(bloecke[i][0])
        i = vor[i]
    return bleiben


ALIGN_BACKUP = "modlist.txt.vor-angleichen"


def has_align_backup(profiles_dir: Path, profile: str) -> bool:
    """Gibt es fuer *profile* schon eine Sicherung vor dem Ausrichten?"""
    return any((profiles_dir / profile).glob(f"{ALIGN_BACKUP}-*"))


ALIGNED = "aligned"
ALIGNED_BACKUP = "aligned_backup"


def align_order(profiles_dir: Path, source: str, target: str,
                order: list[str], exclude=frozenset(),
                backup: bool = False) -> str:
    """Gekoppelte Profile: das Gemeinsame in *target* so ordnen wie in
    *source* (``align_blocks``). Eines der beiden ist Default. *order*:
    Reihenfolge von Default.

    Eine Mod, die hier unter einem Trenner steht, den es dort nicht gibt
    (eigener Trenner des Profils), bleibt dort -- sonst holte der naechste
    Abgleich einen Zug in diesem Profil zurueck.

    *backup*: vor der Aenderung die alte Liste daneben ablegen (eine Datei
    pro Tag). Rueckgabe: '' (nichts geaendert), ``ALIGNED`` oder
    ``ALIGNED_BACKUP`` (geaendert und gesichert).
    """
    if DEFAULT_PROFILE not in (source, target) or source == target:
        return ""
    mods = _common_names(profiles_dir, source, target, order, exclude)
    if not mods:
        return ""
    ziel = profiles_dir / target
    if not ziel.is_dir():
        return ""
    trenner = _common_names(profiles_dir, source, target, order, exclude,
                            separators=True)
    liste = read_profile_modlist(ziel, profiles_dir)
    quelle = read_profile_modlist(profiles_dir / source, profiles_dir)
    if len(set(liste)) != len(liste) or len(set(quelle)) != len(quelle):
        # Doppelte Namen: nicht raten, welcher gemeint ist
        print(f"shared_mods: duplicate names, {target} not aligned",
              file=sys.stderr)
        return ""
    neu = align_blocks(liste, quelle, mods, trenner)
    if neu == liste:
        return ""
    gesichert = False
    sicherung = ziel / f"{ALIGN_BACKUP}-{date.today().isoformat()}"
    if backup and not sicherung.exists():
        try:
            sicherung.write_text("".join(f"+{n}\n" for n in liste),
                                 encoding="utf-8")
        except OSError as exc:
            print(f"shared_mods: backup failed: {sicherung}: {exc}",
                  file=sys.stderr)
            return ""
        gesichert = True
    if not write_profile_modlist(ziel, neu, profiles_dir, propagate=False):
        return ""
    return ALIGNED_BACKUP if gesichert else ALIGNED


def follow_moved(profiles_dir: Path, source: str, target: str,
                 order: list[str], moved, exclude=frozenset()) -> bool:
    """Nach einem Zug: nur die verschobenen Mods ruecken in *target* neben
    denselben Nachbarn wie in *source* (unter ihrem Trenner).
    Alles andere behaelt dort seine eigene Reihenfolge. Erst ueber den
    Nachbarn darunter, sonst unter den darueber -- steht keiner der beiden
    hier unter ihrem Trenner, bleibt die Mod, wo sie ist.
    """
    namen = _common_names(profiles_dir, source, target, order, exclude)
    gezogen = [n for n in moved if n in namen]
    if not gezogen:
        return False
    ziel = profiles_dir / target
    if not ziel.is_dir():
        return False
    quelle = read_profile_modlist(profiles_dir / source, profiles_dir)
    liste = read_profile_modlist(ziel, profiles_dir)
    neu = list(liste)
    # Von unten nach oben: jede Mod kommt ueber ihren Nachbarn darunter --
    # der muss schon an seinem neuen Platz stehen
    rang = {n: i for i, n in enumerate(quelle)}
    gezogen.sort(key=lambda n: rang.get(n, -1), reverse=True)
    for name in gezogen:
        if name not in neu or name not in quelle:
            continue
        trenner = separator_of(name, neu)
        rest = [n for n in neu if n != name]
        stelle = None
        nachbar = _neighbour_below(name, quelle, rest, namen)
        if nachbar is not None and separator_of(nachbar, rest) == trenner:
            stelle = rest.index(nachbar)
        else:
            # Von oben her: direkt unter die gemeinsame Mod darueber
            for n in reversed(quelle[:quelle.index(name)]):
                if is_separator(n):
                    break
                if n in namen and n in rest:
                    if separator_of(n, rest) == trenner:
                        stelle = rest.index(n) + 1
                    break
        if stelle is not None:
            rest.insert(stelle, name)
            neu = rest
    if neu == liste:
        return False
    write_profile_modlist(ziel, neu, profiles_dir, propagate=False)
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
    if old in data.fresh:
        data.fresh = sorted({new if p == old else p for p in data.fresh})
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
    data.fresh = [p for p in data.fresh if p != name]
    save_shared(profiles_dir, data)


def mark_fresh(profiles_dir: Path, name: str) -> None:
    """*name* ist neu angelegt: beim ersten Koppeln kommt das Fenster."""
    datei = _shared_path(profiles_dir)
    try:
        if datei.exists() and not isinstance(json.loads(datei.read_text(encoding="utf-8")), dict):
            return
    except (OSError, ValueError):
        return  # kaputt: nicht mit einer leeren Datei ueberschreiben
    data = load_shared(profiles_dir)
    data.fresh = sorted({*data.fresh, name})
    save_shared(profiles_dir, data)
