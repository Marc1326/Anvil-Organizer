"""Profile trennen: welche Mod gehoert welchem Profil.

Die Zuordnung liegt in ``.profiles/Default/mod_owners.json``::

    {"owners": {"Mod A": "Vanilla", "bekleidung - solo_separator": "Solo"},
     "known": ["Mod A", "Mod B", ...]}

Fehlt eine Mod in ``owners``, gehoert sie Default. ``known`` sind alle Mods,
die beim letzten Abgleich schon da waren -- was danach dazukommt, ist neu
installiert und gehoert dem Profil, in dem man gerade ist. Die Datei wirkt
nur, solange in der Instanz „Profile trennen“ an ist (``separate_profiles``).
Ein Profil zeigt dann nur seine eigenen Mods; was aus Default geteilt (und
dort an) ist, steht eingefaerbt an seinem Platz in der Reihenfolge des
Profils (siehe ``shared_mods``).

Wo eine Funktion *order* bekommt, ist es die Reihenfolge von Default -- nur
dort entscheidet sich, was unter einem geteilten Trenner steht. Ausnahmen
(``visible_names``, ``move``) sagen es selbst.

An/Aus bleibt in ``active_mods.json`` -- Deploy, Reihenfolge und Konflikte
wissen von der Trennung nichts. Damit nichts Unsichtbares ins Spiel geht,
ist eine fremde Mod in einem Profil immer aus (``enforce_owners``).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from anvil.core import shared_mods
from anvil.core.mod_list_io import read_active_mods, write_active_mods

OWNERS_FILE = "mod_owners.json"
DEFAULT_PROFILE = shared_mods.DEFAULT_PROFILE
is_separator = shared_mods.is_separator


def separation_enabled(idata: dict | None) -> bool:
    if not idata:
        return False
    return str(idata.get("separate_profiles", "false")).strip().lower() in ("true", "1")


def _owners_path(profiles_dir: Path) -> Path:
    return profiles_dir / DEFAULT_PROFILE / OWNERS_FILE


def _read(profiles_dir: Path) -> dict:
    datei = _owners_path(profiles_dir)
    if not datei.is_file():
        return {}
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"mod_owners: failed to read {datei}: {exc}", file=sys.stderr)
        return {}
    return daten if isinstance(daten, dict) else {}


def load_owners(profiles_dir: Path, raw: bool = False) -> dict[str, str]:
    """Zuordnung -- Profile, die es nicht (mehr) gibt, zaehlen als Default.

    Sonst stuende eine Mod in keinem Profil und waere ueberall aus, etwa
    nach einer Sicherung, die ein inzwischen geloeschtes Profil kennt.
    *raw*: ungefiltert -- beim Umbenennen ist der alte Ordner schon weg.
    """
    roh = _read(profiles_dir).get("owners")
    if not isinstance(roh, dict):
        return {}
    vorhanden = None if raw else set(_real_profiles(profiles_dir))
    return {
        name: profil for name, profil in roh.items()
        if isinstance(name, str) and name and isinstance(profil, str)
        and profil and profil != DEFAULT_PROFILE
        and (vorhanden is None or profil in vorhanden)
    }


def _load_auto_shared(profiles_dir: Path) -> dict[str, list[str]]:
    roh = _read(profiles_dir).get("auto_shared")
    if not isinstance(roh, dict):
        return {}
    return {n: [p for p in ziele if isinstance(p, str)]
            for n, ziele in roh.items()
            if isinstance(n, str) and isinstance(ziele, list)}


def _load_auto_default_on(profiles_dir: Path) -> set[str]:
    """Was das Einschalten in Default angeschaltet hat (fuers Ausschalten)."""
    roh = _read(profiles_dir).get("auto_default_on")
    if not isinstance(roh, list):
        return set()
    return {n for n in roh if isinstance(n, str) and n}


def load_known(profiles_dir: Path) -> set[str] | None:
    """Bekannte Mods -- None, wenn noch nie abgeglichen wurde."""
    roh = _read(profiles_dir).get("known")
    if not isinstance(roh, list):
        return None
    return {n for n in roh if isinstance(n, str) and n}


def _write(profiles_dir: Path, inhalt: dict) -> bool:
    datei = _owners_path(profiles_dir)
    if datei.is_symlink():
        print(f"mod_owners: {datei} is a symlink, not written", file=sys.stderr)
        return False
    try:
        datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_name(datei.name + ".tmp")
        tmp.write_text(json.dumps(inhalt, indent=2, ensure_ascii=False,
                                  sort_keys=True), encoding="utf-8")
        tmp.replace(datei)
    except OSError as exc:
        print(f"mod_owners: failed to write {datei}: {exc}", file=sys.stderr)
        return False
    return True


def save_owners(profiles_dir: Path, owners: dict[str, str],
                known=None, auto=None) -> bool:
    """Schreibt die Zuordnung. *known*/*auto* None: bisherige behalten."""
    if known is None:
        known = load_known(profiles_dir)
    inhalt: dict = {
        "owners": {n: p for n, p in owners.items() if p and p != DEFAULT_PROFILE},
    }
    if known is not None:
        inhalt["known"] = sorted(known)
    if auto is None:
        auto = _load_auto_shared(profiles_dir)
    auto = {n: sorted(z) for n, z in auto.items() if z}
    if auto:
        inhalt["auto_shared"] = auto
    if (not inhalt["owners"] and known is None
            and not _owners_path(profiles_dir).exists()):
        return True
    return _write(profiles_dir, inhalt)


def owner_of(name: str, owners: dict[str, str]) -> str:
    return owners.get(name, DEFAULT_PROFILE)


def visible_names(owners: dict[str, str], profile: str,
                  order: list[str]) -> set[str]:
    """Was *profile* in seiner Liste zeigt (*order*: seine Reihenfolge).

    Eigene Mods, dazu jeder Trenner, der dem Profil gehoert oder unter dem
    eine eigene Mod steht -- sonst stuende die Mod unter dem falschen Trenner.
    """
    eigen = {n for n in order
             if not is_separator(n) and owner_of(n, owners) == profile}
    sichtbar = set(eigen)
    trenner = ""
    for name in order:
        if is_separator(name):
            trenner = name
            if owner_of(name, owners) == profile:
                sichtbar.add(name)
        elif name in eigen and trenner:
            sichtbar.add(trenner)
    return sichtbar


def hidden_separator_blocks(hidden: set[str], order: list[str]) -> set[str]:
    """Ausgeblendete Trenner samt allem darunter.

    Ein ausgeblendeter Trenner hat keine sichtbare Mod unter sich. Der Block
    haengt beim Umsortieren und Einfuegen am naechsten sichtbaren Nachbarn
    (wie ein geteilter Trenner), sonst landet Neues unter ihm.
    """
    block: set[str] = set()
    im_block = False
    for name in order:
        if is_separator(name):
            im_block = name in hidden
        if im_block:
            block.add(name)
    return block


def _real_profiles(profiles_dir: Path) -> list[str]:
    if not profiles_dir.is_dir():
        return []
    try:
        return sorted(p.name for p in profiles_dir.iterdir()
                      if p.is_dir() and not p.is_symlink())
    except OSError:
        return []


def _children(order: list[str]) -> dict[str, list[str]]:
    kinder: dict[str, list[str]] = {}
    trenner = ""
    for name in order:
        if is_separator(name):
            trenner = name
            kinder.setdefault(name, [])
        elif trenner:
            kinder[trenner].append(name)
    return kinder


def auto_sort(profiles_dir: Path, order: list[str],
              keep: set[str] = frozenset()) -> dict[str, str]:
    """Erste Zuordnung beim Einschalten -- im Spiel aendert sich nichts.

    * nur in einem Profil an  -> gehoert diesem Profil
    * in mehreren Profilen an -> Default, geteilt mit diesen Profilen
    * nirgends an             -> Default
    * aus Default geteilt     -> Default

    Eine vorhandene Zuordnung bleibt, wenn sie zum An/Aus passt. Trenner
    gehoeren dem Profil, dem alle ihre Mods gehoeren, sonst Default.
    *keep*: Namen, die nie zugeordnet werden (Frameworks).

    Returns:
        Die neue Zuordnung (auch gespeichert).
    """
    alle_profile = _real_profiles(profiles_dir)
    profile = [p for p in alle_profile if p != DEFAULT_PROFILE]
    aktiv = {p: read_active_mods(profiles_dir / p) for p in alle_profile}
    data = shared_mods.load_shared(profiles_dir)
    alt = load_owners(profiles_dir)
    geteilt_nach: dict[str, set[str]] = {}
    for p in profile:
        # Was einem Profil gehoert, teilt Default nicht -- auch nicht ueber
        # einen geteilten Trenner (sonst landete es beim Sortieren in Default)
        for n in shared_mods.shared_names(data, p, order, set(alt),
                                          switched=False):
            geteilt_nach.setdefault(n, set()).add(p)
    neu: dict[str, str] = {}
    teilen: dict[str, set[str]] = {}

    for name in order:
        if is_separator(name) or name in keep:
            continue
        an_in = {p for p in profile if name in aktiv[p]}
        in_default = name in aktiv.get(DEFAULT_PROFILE, set())
        geteilt = geteilt_nach.get(name, set())
        bisher = alt.get(name)
        if bisher in profile and an_in <= {bisher} and not geteilt and not in_default:
            neu[name] = bisher
            continue
        if geteilt:
            # Bleibt in Default; was nur ueber eigene Haken an ist, wird
            # zusaetzlich geteilt, damit es an bleibt
            rest = an_in - geteilt
            if rest:
                teilen[name] = rest
            continue
        if in_default:
            # Auch in Default an: bleibt dort, die anderen bekommen sie geteilt
            if an_in:
                teilen[name] = an_in
        elif len(an_in) == 1:
            neu[name] = next(iter(an_in))
        elif len(an_in) > 1:
            teilen[name] = an_in

    for trenner, kinder in _children(order).items():
        besitzer = {neu.get(k, DEFAULT_PROFILE) for k in kinder if k not in keep}
        if len(besitzer) == 1:
            einer = next(iter(besitzer))
            if einer != DEFAULT_PROFILE:
                neu[trenner] = einer
        elif not besitzer and alt.get(trenner) in profile:
            neu[trenner] = alt[trenner]

    # Was ein frueheres Einschalten geteilt hat und noch geteilt ist, bleibt
    # vermerkt -- sonst nimmt das Ausschalten es nicht mehr zurueck
    auto: dict[str, list[str]] = {}
    for name, ziele in _load_auto_shared(profiles_dir).items():
        noch = set(ziele) & set(data.targets(name))
        if noch:
            auto[name] = sorted(noch)
    # Default ist der Hauptschalter fuer Geteiltes: was so geteilt wird, muss
    # dort an sein, sonst ginge es in den Profilen aus
    default_an_alt = _load_auto_default_on(profiles_dir)
    default_an_neu: set[str] = set()
    if teilen:
        for name, ziele in teilen.items():
            neu_dazu = ziele - set(data.targets(name))
            data.set_targets(name, set(data.targets(name)) | ziele)
            if neu_dazu:
                auto[name] = sorted(set(auto.get(name, [])) | neu_dazu)
        shared_mods.save_shared(profiles_dir, data)
        default_pfad = profiles_dir / DEFAULT_PROFILE
        default_an = read_active_mods(default_pfad)
        default_an_neu = set(teilen) - default_an
        if default_an_neu:
            write_active_mods(default_pfad, default_an | default_an_neu)
    inhalt: dict = {
        "owners": {n: p for n, p in neu.items() if p != DEFAULT_PROFILE},
        "known": sorted(set(order)),
    }
    if auto:
        # Fuers Ausschalten: dieses Teilen nimmt Anvil dann wieder zurueck
        inhalt["auto_shared"] = auto
    noch_default = (default_an_alt & set(auto)) | default_an_neu
    if noch_default:
        inhalt["auto_default_on"] = sorted(noch_default)
    _write(profiles_dir, inhalt)
    return neu


def undo_auto_shared(profiles_dir: Path, data=None) -> None:
    """Nimmt das Teilen zurueck, das ein Einschalten angelegt hat.

    Auch nach dem Wiederherstellen einer Sicherung bei ausgeschalteter
    Trennung -- die bringt es sonst zurueck.
    """
    if data is None:
        data = shared_mods.load_shared(profiles_dir)
    # Was das Einschalten geteilt hat, wird wieder eine gewoehnliche Mod
    # des Profils: Teilen weg, aber an bleibt sie (aus applied nehmen,
    # sonst schaltete der naechste Abgleich sie aus).
    auto = _load_auto_shared(profiles_dir)
    if auto:
        for name, ziele in auto.items():
            noch = set(data.targets(name))
            zurueck = noch & set(ziele)
            if not zurueck:
                continue
            data.set_targets(name, noch - zurueck)
            for profil in zurueck:
                gemerkt = data.applied.get(profil)
                if gemerkt and name in gemerkt:
                    gemerkt.remove(name)
                    if not gemerkt:
                        del data.applied[profil]
        shared_mods.save_shared(profiles_dir, data)
    # Was nur fuers Teilen in Default angeschaltet wurde, geht dort wieder aus
    default_an = _load_auto_default_on(profiles_dir)
    if default_an:
        pfad = profiles_dir / DEFAULT_PROFILE
        write_active_mods(pfad, read_active_mods(pfad) - default_an)
    if auto or default_an:
        _write(profiles_dir, {k: v for k, v in _read(profiles_dir).items()
                              if k not in ("auto_shared", "auto_default_on")})


def forget_known(profiles_dir: Path, order: list[str] | None = None) -> None:
    """Beim Ausschalten: Beim naechsten Einschalten wird neu sortiert.

    Solange die Trennung aus ist, kann man in jedem Profil alles schalten.
    Eine alte Zuordnung passte danach nicht mehr -- Fremdes auszuschalten
    hiesse, Mods wegzunehmen, die der Nutzer gerade erst eingeschaltet hat.
    """
    if load_known(profiles_dir) is None:
        return
    leave_separation(profiles_dir, order)
    _write(profiles_dir, {"owners": load_owners(profiles_dir)})


def leave_separation(profiles_dir: Path, order: list[str] | None) -> None:
    """Was ohne Trennung anders wirken wuerde, auf den Stand mit Trennung bringen.

    * Mods anderer Profile unter einem geteilten Trenner waren bei Trennung
      ausgenommen. Ohne Trennung gaelte der Trenner fuer sie -- sie gingen in
      dessen Profilen an. Eine Ausnahme haelt das fest.
    * Das automatische Teilen vom Einschalten wird zurueckgenommen.

    Auch nach dem Wiederherstellen einer Sicherung aus getrennter Zeit bei
    ausgeschalteter Trennung -- dann fehlt ``known``.
    """
    data = shared_mods.load_shared(profiles_dir)
    besitzer = load_owners(profiles_dir)
    if besitzer and data.separators and order:
        for trenner, kinder in _children(order).items():
            ziele = set(data.separators.get(trenner, ()))
            if not ziele:
                continue
            for kind in kinder:
                if kind in besitzer:
                    data.exceptions[kind] = sorted(
                        set(data.exceptions.get(kind, ())) | ziele)
        shared_mods.save_shared(profiles_dir, data)
    undo_auto_shared(profiles_dir, data)


def adopt_new(profiles_dir: Path, order: list[str], profile: str,
              keep: set[str] = frozenset()) -> list[str]:
    """Neu installierte Mods gehoeren dem Profil, in dem man gerade ist.

    Neu ist, was nicht in ``known`` steht. Ohne ``known`` (noch nie
    abgeglichen) wird nichts zugeordnet, nur die Liste angelegt.

    Returns:
        Die neu zugeordneten Namen.
    """
    known = load_known(profiles_dir)
    jetzt = set(order)
    if known is None:
        # Noch nie sortiert (eben eingeschaltet, aus einer Sicherung, von
        # Hand) -- erst sortieren, sonst waeren die Profile leer
        auto_sort(profiles_dir, order, keep)
        return []
    if jetzt <= known:
        return []
    owners = load_owners(profiles_dir)
    neu: list[str] = []
    if profile and profile != DEFAULT_PROFILE:
        for name in order:
            if name not in known and name not in keep and name not in owners:
                owners[name] = profile
                neu.append(name)
    save_owners(profiles_dir, owners, known=known | jetzt)
    return neu


def enforce_owners(profiles_dir: Path, order: list[str],
                   keep: set[str] = frozenset()) -> set[str]:
    """Fremde Mods sind in einem Profil aus.

    Was einem anderen Profil gehoert und nicht aus Default hierher geteilt
    ist, wird aus der ``active_mods.json`` genommen -- es steht nicht in der
    Liste, ginge sonst aber unsichtbar ins Spiel. *keep* (Frameworks) bleibt
    unberuehrt.

    Returns:
        Namen der Profile, deren Datei sich geaendert hat.
    """
    if not order or load_known(profiles_dir) is None:
        # Noch nie sortiert: ohne Zuordnung gehoerte alles Default, und
        # jedes andere Profil waere leer
        return set()
    owners = load_owners(profiles_dir)
    data = shared_mods.load_shared(profiles_dir)
    geaendert: set[str] = set()
    for profil in _real_profiles(profiles_dir):
        pfad = profiles_dir / profil
        aktiv = read_active_mods(pfad)
        geteilt = set(shared_mods.shared_names(data, profil, order, set(owners)))
        bekannt = set(order)
        fremd = {
            n for n in aktiv
            if n in bekannt and n not in keep and not is_separator(n)
            and owner_of(n, owners) != profil and n not in geteilt
        }
        if fremd:
            write_active_mods(pfad, aktiv - fremd)
            geaendert.add(profil)
    return geaendert


def move(profiles_dir: Path, names: list[str], to_profile: str,
         order: list[str], keep: set[str] = frozenset(),
         from_profile: str | None = None,
         shared_order: list[str] | None = None) -> list[str]:
    """Mods und Trenner einem anderen Profil geben.

    *order*: Reihenfolge des Profils, in dem man verschiebt (welche Mods
    unter einem Trenner stehen). *shared_order*: Reihenfolge von Default,
    fuer geteilte Trenner (ohne Angabe: *order*).
    Ein Trenner nimmt seine Mods mit (ausser *keep*) -- mit
    *from_profile* nur die, die diesem Profil gehoeren: Mods anderer Profile
    unter demselben Trenner sind dort unsichtbar und bleiben, wo sie sind.
    Der An/Aus-Zustand wandert mit: was beim bisherigen Besitzer an war, ist
    danach beim neuen an und beim alten aus. Wer nicht mehr Default gehoert,
    wird auch nicht mehr aus Default geteilt -- auch nicht ueber einen
    geteilten Trenner (Ausnahme in ``shared_mods``).

    Returns:
        Die verschobenen Namen.
    """
    owners = load_owners(profiles_dir)
    kinder = _children(order)

    def darf(name: str) -> bool:
        return (name not in keep
                and (from_profile is None or owner_of(name, owners) == from_profile))

    alle: list[str] = []
    for name in names:
        if name in alle:
            continue
        # Ein Trenner ist der Griff fuer seine Mods: die eigenen darunter
        # wandern auch, wenn er selbst (noch) jemand anderem gehoert
        if darf(name):
            alle.append(name)
        if is_separator(name):
            alle.extend(k for k in kinder.get(name, [])
                        if darf(k) and k not in alle)

    aktiv_cache: dict[str, set[str]] = {}

    def aktiv(p: str) -> set[str]:
        if p not in aktiv_cache:
            aktiv_cache[p] = read_active_mods(profiles_dir / p)
        return aktiv_cache[p]

    data = shared_mods.load_shared(profiles_dir)
    shared_geaendert = False
    trenner_von = {k: t for t, ks in _children(
        order if shared_order is None else shared_order).items() for k in ks}
    verschoben: list[str] = []
    for name in alle:
        von = owner_of(name, owners)
        if von == to_profile:
            continue
        verschoben.append(name)
        if not is_separator(name):
            ziele = set(data.separators.get(trenner_von.get(name, ""), ()))
            ausnahme = set(data.exceptions.get(name, ()))
            if to_profile == DEFAULT_PROFILE:
                # Zurueck in Default: der geteilte Trenner gilt wieder
                neu_ausnahme = set()
            else:
                neu_ausnahme = ausnahme | ziele
            if neu_ausnahme != ausnahme:
                if neu_ausnahme:
                    data.exceptions[name] = sorted(neu_ausnahme)
                else:
                    data.exceptions.pop(name, None)
                shared_geaendert = True
        if not is_separator(name) and name in aktiv(von):
            quell_trenner = next((t for t, ks in kinder.items() if name in ks), "")
            if (to_profile == DEFAULT_PROFILE and von != DEFAULT_PROFILE
                    and (von in data.separators.get(quell_trenner, ())
                         and quell_trenner not in owners
                         or von in data.mods.get(name, ()))):
                # Teilt Default es zurueck, bleibt es dort an seinem Platz an
                data.applied[von] = sorted(set(data.applied.get(von, ())) | {name})
                shared_geaendert = True
            else:
                aktiv(von).discard(name)
            aktiv(to_profile).add(name)
        if to_profile == DEFAULT_PROFILE:
            owners.pop(name, None)
        else:
            owners[name] = to_profile
        if von == DEFAULT_PROFILE and data.targets(name):
            data.set_targets(name, [])
            shared_geaendert = True
        # Was Default hier eingeschaltet hatte, gehoert jetzt dem Profil --
        # der naechste Abgleich darf es nicht wieder ausschalten
        gemerkt = data.applied.get(to_profile)
        if gemerkt and name in gemerkt:
            gemerkt.remove(name)
            if not gemerkt:
                del data.applied[to_profile]
            shared_geaendert = True

    for p, menge in aktiv_cache.items():
        write_active_mods(profiles_dir / p, menge)
    if shared_geaendert:
        shared_mods.save_shared(profiles_dir, data)
    save_owners(profiles_dir, owners)
    return verschoben


def rename_mod(profiles_dir: Path, old: str, new: str) -> None:
    owners = load_owners(profiles_dir)
    known = load_known(profiles_dir)
    if (old not in owners and (known is None or old not in known)
            and old not in _load_auto_shared(profiles_dir)):
        return
    if old in owners:
        owners[new] = owners.pop(old)
    if known is not None and old in known:
        known = (known - {old}) | {new}
    auto = _load_auto_shared(profiles_dir)
    if old in auto:
        auto[new] = auto.pop(old)
    save_owners(profiles_dir, owners, known=known, auto=auto)


def remove_mod(profiles_dir: Path, name: str) -> None:
    owners = load_owners(profiles_dir)
    known = load_known(profiles_dir)
    auto = _load_auto_shared(profiles_dir)
    if name not in owners and (known is None or name not in known) and name not in auto:
        return
    owners.pop(name, None)
    auto.pop(name, None)
    save_owners(profiles_dir, owners,
                known=None if known is None else known - {name}, auto=auto)


def rename_profile(profiles_dir: Path, old: str, new: str) -> None:
    owners = load_owners(profiles_dir, raw=True)
    auto = _load_auto_shared(profiles_dir)
    if (old in owners.values() or new in owners.values()
            or any(old in z or new in z for z in auto.values())):
        # Ein frueheres Profil gleichen Namens vererbt nichts
        owners = {n: (new if p == old else p) for n, p in owners.items()
                  if p != new}
        auto = {n: sorted({new if p == old else p for p in z if p != new})
                for n, z in auto.items()}
        save_owners(profiles_dir, owners, auto=auto)


def remove_profile(profiles_dir: Path, name: str) -> None:
    """Die Mods eines geloeschten Profils gehen nach Default."""
    owners = load_owners(profiles_dir, raw=True)
    auto = _load_auto_shared(profiles_dir)
    rest = {n: p for n, p in owners.items() if p != name}
    auto_rest = {n: [p for p in z if p != name] for n, z in auto.items()}
    if rest != owners or auto_rest != auto:
        save_owners(profiles_dir, rest, auto=auto_rest)
