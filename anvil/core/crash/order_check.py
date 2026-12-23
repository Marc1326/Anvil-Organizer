"""Reihenfolge-Check (Cyberpunk): welche Mods sich im Spiel gegenseitig im Weg stehen.

Wer eine Spieldatei liefert, entscheidet der Archivname -- das alphabetisch erste
Archiv gewinnt (gemessen 12.08.2026). Anvil setzt beim Ausrollen eine Zahl vor jedes
Archiv in ``archive/pc/mod``, die oberste Mod bekommt die kleinste. Mods mit
„Dateinamen nicht ändern“ behalten ihren Namen, REDmod-Archive (``mods/<name>/archives``)
laden nach allen anderen. Gleichnamige Archive: die obere Mod gewinnt allein.

Drei Gruppen von Funden:
- ``order``: eine Mod muss über einer anderen stehen (Knopf „Richtig sortieren“).
- ``too_many``: zu viele Mods für dieselbe Sache -- Sortieren hilft nicht, eine muss aus.
- ``hint``: nur ein Hinweis.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path

from anvil.core.crash import order_rules as R
from anvil.core.crash.model import Finding, OrderFinding, Text

_LIST_MAX = 12          # so viele Namen stehen im Text, der Rest als Anzahl
_LEVEL_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}
_GROUP_ORDER = {"too_many": 0, "order": 1, "hint": 2}
_AREA_ORDER = ("head", "eyes", "body", "feet")


@dataclass
class OrderMod:
    name: str                                   # Ordnername
    pos: int                                    # Platz in der Liste, 0 = ganz oben
    archives: dict[str, frozenset[int]] = field(default_factory=dict)   # Pfad in der Mod -> Prüfsummen
    label: str = ""
    keeps_names: bool = False                   # „Dateinamen nicht ändern“
    nexus_id: int = 0
    category: str = ""                          # fileCategory aus meta.ini (MAIN, OPTIONAL …)
    translation: bool = False                   # Übersetzungs-Mod -- gehört über ihr Original

    @property
    def shown(self) -> str:
        return self.label or self.name

    @property
    def words(self) -> str:
        """Name für die Muster: „Eyelashes_and_colors“ soll wie „Eyelashes and colors“ zählen."""
        return self.shown.replace("_", " ")


def _norm(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def _names(mods: list[OrderMod]) -> str:
    shown = [m.shown for m in mods[:_LIST_MAX]]
    rest = len(mods) - len(shown)
    return ", ".join(shown) + (f" (+{rest})" if rest > 0 else "")


def _area(areas: set[str]) -> str:
    return next((a for a in _AREA_ORDER if a in areas), "other")


def _version_at_least(version: str, wanted: float) -> bool:
    """Cyberpunk zählt 2.13 < 2.2 < 2.5 -- die Stellen nach dem Punkt sind Dezimalen."""
    m = re.match(r"\s*(\d+\.\d+)", version or "")
    return bool(m) and float(m.group(1)) >= wanted


def _is_redmod(path: str) -> bool:
    return path.startswith(("mods/", "archives/")) or "/archives/" in path


def _has_redmod(m: OrderMod) -> bool:
    return any(_is_redmod(p.replace("\\", "/").lower()) for p in m.archives)


class _Union:
    def __init__(self):
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, a: str, b: str) -> None:
        self.parent[self.find(a)] = self.find(b)

    def groups(self) -> list[list[str]]:
        out: dict[str, list[str]] = defaultdict(list)
        for x in self.parent:
            out[self.find(x)].append(x)
        return [g for g in out.values() if len(g) > 1]


class _Board:
    """Wer gewinnt welche Datei -- aus der Liste ausgerechnet."""

    def __init__(self, mods: list[OrderMod]):
        self.mods = sorted(mods, key=lambda m: m.pos)
        self.by_name = {m.name: m for m in self.mods}
        # Plätze können Lücken haben (eingeschaltete Trenner zählen beim Ausrollen mit)
        width = max(3, len(str(max((m.pos for m in self.mods), default=0))))
        providers: dict[int, list[tuple[tuple[int, str], str]]] = defaultdict(list)
        self.hashes: dict[str, set[int]] = defaultdict(set)
        self.dropped: dict[str, dict[str, set[int]]] = defaultdict(lambda: defaultdict(set))
        owner_of: dict[str, str] = {}
        for m in self.mods:
            for rel, hs in sorted(m.archives.items()):
                if not hs:
                    continue
                path = rel.replace("\\", "/")
                base = path.rsplit("/", 1)[-1]
                low = path.lower()
                if low.startswith(("red4ext/", "r6/", "bin/")):
                    continue        # lädt ein Plugin selbst, nicht der Archiv-Ordner
                redmod = _is_redmod(low)
                self.hashes[m.name] |= hs
                numbered = not redmod and not m.keeps_names
                if not redmod:
                    # gleichnamiges Archiv einer oberen Mod: das eigene kommt gar nicht ins Spiel
                    # (nummerierte und unveränderte Namen landen getrennt, Schreibweise egal)
                    first = owner_of.setdefault(f"{numbered}:{base.lower()}", m.name)
                    if first != m.name:
                        self.dropped[m.name][first] |= hs
                        continue
                if numbered:
                    # die oberste Mod bekommt die kleinste Zahl (load_order_index, erste gewinnt)
                    key = (0, f"{m.pos:0{width}d}_{base}")
                else:
                    key = (1 if redmod else 0, base)
                for h in hs:
                    providers[h].append((key, m.name))
        # Gewinner je Datei und wer gegen wen verliert
        self.winner: dict[int, str] = {}
        self.providers: dict[int, set[str]] = {}
        self.beats: dict[tuple[str, str], set[int]] = defaultdict(set)   # (Gewinner, Verlierer) -> Dateien
        self.lost: dict[str, set[int]] = defaultdict(set)
        for h, prov in providers.items():
            names = {n for _k, n in prov}
            if len(names) < 2:
                if h in R.KEY_BY_HASH:      # wichtige Datei, die nur eine Mod liefert
                    self.winner[h] = prov[0][1]
                continue
            win = min(prov)[1]
            self.winner[h] = win
            self.providers[h] = names
            for n in names - {win}:
                self.beats[(win, n)].add(h)
                self.lost[n].add(h)
        for loser, by in self.dropped.items():
            for win, hs in by.items():
                self.beats[(win, loser)] |= hs
                self.lost[loser] |= hs

    def shared(self, a: str, b: str) -> set[int]:
        return self.beats.get((a, b), set()) | self.beats.get((b, a), set())

    def pairs(self) -> set[tuple[str, str]]:
        return {tuple(sorted(p)) for p in self.beats}

    def areas(self, hashes: set[int]) -> set[str]:
        return {R.KEY_BY_HASH[h][0] for h in hashes if h in R.KEY_BY_HASH}

    def same_name(self, a: str, b: str) -> bool:
        """a und b haben ein gleichnamiges Archiv -- im Spiel liegt nur eins, der Platz tauscht nur."""
        return b in self.dropped.get(a, {}) or a in self.dropped.get(b, {})

    def providers_of(self, h: int) -> list[OrderMod]:
        return [m for m in self.mods if h in self.hashes.get(m.name, ())]


def _nexus_addon(a: OrderMod, b: OrderMod, board: _Board) -> bool:
    """a ist eine kleinere Nebendatei derselben Nexus-Mod wie b."""
    return bool(a.nexus_id and a.nexus_id == b.nexus_id
                and a.category.upper() not in ("", "MAIN") and b.category.upper() == "MAIN"
                and len(board.hashes[a.name]) < len(board.hashes[b.name]))


def _is_addon(a: OrderMod, b: OrderMod, board: _Board) -> bool:
    """a ist ein Zusatz/Patch zu b und soll gewinnen (R3)."""
    if _nexus_addon(a, b, board):
        return True
    if R.EYE_DEPTH_FIX.search(a.words):
        return False        # ab 2.5 unnötig (R35), eigener Hinweis
    if a.translation or b.translation:
        return a.translation and not b.translation
    return bool(R.PATCH_WORDS.search(a.words)) and not R.PATCH_WORDS.search(b.words)


def _should_win(a: OrderMod, b: OrderMod, board: _Board) -> bool:
    return bool(_known(a, b)) or _is_addon(a, b, board)


def _variants(a: OrderMod, b: OrderMod, board: _Board) -> bool:
    """Zwei Dateien derselben Nexus-Mod, die großteils dieselben Spieldateien ersetzen --
    gedacht ist: eine davon. Kleine Überschneidungen (Kopf und Körper teilen Texturen) zählen nicht."""
    if not a.nexus_id or a.nexus_id != b.nexus_id or _is_addon(a, b, board) or _is_addon(b, a, board):
        return False
    smaller = min(len(board.hashes[a.name]), len(board.hashes[b.name]))
    return bool(smaller) and len(board.shared(a.name, b.name)) * 2 >= smaller


def _known(a: OrderMod, b: OrderMod) -> R.KnownPair | None:
    for kp in R.KNOWN_PAIRS:
        if kp.winner.search(a.words) and kp.loser.search(b.words) and not kp.winner.search(b.words):
            return kp
    return None


def _order(kind: str, a: OrderMod, b: OrderMod, areas: set[str], source: str = "",
           level: str = "") -> OrderFinding:
    area = _area(areas)
    return OrderFinding(
        kind=kind, group="order", level=level or ("high" if area != "other" else "medium"), area=area,
        mods=[a.name, b.name],
        why=Text.of(f"crash.order.{kind}.why", a=a.shown, b=b.shown),
        fix=Text.of("crash.order.fix_move", a=a.shown, b=b.shown),
        move=(a.name, b.name), source=source)


def _too_many(kind: str, mods: list[OrderMod], areas: set[str], board: _Board, source: str = "",
              off: list[OrderMod] | None = None, level: str = "",
              winner: OrderMod | None = None) -> OrderFinding:
    area = _area(areas)
    if winner is None:
        winner = min(mods, key=lambda m: len(board.lost.get(m.name, ())))
    return OrderFinding(
        kind=kind, group="too_many", level=level or ("high" if area != "other" else "medium"), area=area,
        mods=[m.name for m in mods],
        why=Text.of(f"crash.order.{kind}.why", mods=_names(mods), a=mods[0].shown,
                    b=mods[1].shown if len(mods) > 1 else "", winner=winner.shown, count=len(mods)),
        fix=Text.of(f"crash.order.{kind}.fix", mods=_names(mods), a=mods[0].shown,
                    b=mods[1].shown if len(mods) > 1 else "", winner=winner.shown),
        off=[m.name for m in (off if off is not None else mods)], source=source)


def check(mods: list[OrderMod], game_version: str = "", _probe: bool = False) -> list[OrderFinding]:
    """Funde für die eingeschalteten Mods eines Profils, wichtigste zuerst."""
    board = _Board(mods)
    by = board.by_name
    found: list[OrderFinding] = []
    done_pairs: set[tuple[str, str]] = set()   # Paare, die schon einen Fund haben
    in_group: set[str] = set()                 # Mods in einem „zu viel“-Fund

    def note_pair(a: str, b: str) -> None:
        done_pairs.add(tuple(sorted((a, b))))

    def has_pair(a: str, b: str) -> bool:
        return tuple(sorted((a, b))) in done_pairs

    pairs = sorted(board.pairs())

    # ── Zu viel: dieselbe Mod zweimal, gleiche Dateien, Varianten einer Nexus-Mod ─
    many = _Union()
    named: set[str] = set()      # Mods, die unter zwei Namen dieselbe sind
    same: set[str] = set()       # Mods mit genau denselben Dateien
    for a, b in pairs:
        ma, mb = by[a], by[b]
        if _norm(ma.shown) and _norm(ma.shown) == _norm(mb.shown):
            many.join(a, b)
            named.update((a, b))
        elif (board.hashes[a] == board.hashes[b]
              and not _is_addon(ma, mb, board) and not _is_addon(mb, ma, board)):
            many.join(a, b)
            same.update((a, b))
        elif _variants(ma, mb, board):
            many.join(a, b)
    other_body = _other_body(board)
    for group in many.groups():
        ms = sorted((by[n] for n in group), key=lambda m: m.pos)
        kind = ("duplicate" if all(n in named for n in group)
                else "same_files" if all(n in named or n in same for n in group) else "variants")
        shared = set().union(*(board.shared(x.name, y.name) for x in ms for y in ms if x is not y))
        fnd = _too_many(kind, ms, board.areas(shared), board)
        # nennt nur ein Teil davon einen Körper, der gar nicht an ist, ist klar, was weg kann
        wrong = [m for m in ms if other_body(m, [o for o in ms if o is not m])]
        if wrong and len(wrong) < len(ms):
            fnd.off = [m.name for m in wrong]
            fnd.fix = Text.of("crash.order.fix_body", mods=_names(wrong))
        found.append(fnd)
        for x in group:
            in_group.add(x)
            for y in group:
                note_pair(x, y)

    # ── Zu viel: zwei Körper für dasselbe Geschlecht (R9) ───────────
    bodies_all: list[OrderMod] = []
    for _gender, mesh in R.BODY_MESH.items():
        bodies = board.providers_of(mesh)
        bodies_all += bodies
        # ein bekannter Zusatz (Big/Small) oder eine Nebendatei des Körpers ist kein zweiter
        # Körper -- Wörter im Namen („Replacer“) zählen hier nicht, das ist oft der Körper selbst
        real = [m for m in bodies
                if not any(o is not m and (_known(m, o) or _nexus_addon(m, o, board)) for o in bodies)]
        if len(real) >= 2 and not all(has_pair(x.name, y.name) for x in real for y in real if x is not y):
            # sichtbar bleibt der Körper, der Modell UND Form liefert (R14) -- ein reiner
            # Modell-Fix, der gerade gewinnt, ist nicht der Körper, den man behalten will
            morph = next((mo for _a, me, mo in R.PAIRED if me == mesh), None)
            full = [m for m in real if morph in board.hashes[m.name]]
            keep = by.get(board.winner.get(mesh))
            if full and keep not in full:
                keep = by.get(board.winner.get(morph)) if by.get(board.winner.get(morph)) in full else full[0]
            fnd = _too_many("two_bodies", real, {"body"}, board, source=R.SRC_EBB, level="high",
                            winner=keep)
            fnd.off = [m.name for m in real if keep is None or m.name != keep.name]
            found.append(fnd)
            for x in real:
                in_group.add(x.name)
                for y in real:
                    note_pair(x.name, y.name)

    # ── Zu viel: Fuß-Mods (R31) ──────────────────────────────────────
    feet = [m for m in board.mods if R.FEET_MOD.search(m.words) or m.nexus_id in R.FEET_NEXUS_IDS]
    body_names = {m.name for m in bodies_all}
    feet = [m for m in feet if m.name not in body_names]
    # zwei verschiedene Fuß-Mods (R31) -- FemV und MascV derselben Mod gehören zusammen
    # ein Patch/Recolor zur Fuß-Mod ist keine zweite
    clash = {m.name for x in feet for y in feet if x is not y and not has_pair(x.name, y.name)
             and not _is_addon(x, y, board) and not _is_addon(y, x, board)
             and (board.shared(x.name, y.name) or {x.nexus_id, y.nexus_id} == R.FEET_NEXUS_IDS)
             for m in (x, y)}
    if len(clash) >= 2:
        twice = [m for m in feet if m.name in clash]
        found.append(_too_many("feet_twice", twice, {"feet"}, board, source=R.SRC_FEET, level="high"))
        in_group.update(clash)
        for x in twice:
            for y in twice:
                note_pair(x.name, y.name)
    # nur, wenn Fuß-Mod und Körper wirklich dieselben Fuß-Dateien ersetzen
    feet_keys = {h for h, (area, _k) in R.KEY_BY_HASH.items() if area == "feet"}
    for m in feet:
        body = next((b for b in bodies_all if board.shared(m.name, b.name) & feet_keys), None)
        if body is None or has_pair(m.name, body.name):
            continue
        found.append(_too_many("feet_with_body", [m, body], {"feet"}, board, source=R.SRC_FEET,
                               off=[m], level="high"))
        in_group.add(m.name)
        note_pair(m.name, body.name)

    # ── Reihenfolge: Patch/Zusatz und bekannte Paare (R3, R15, R20, R34) ─
    for a, b in pairs:
        if has_pair(a, b):
            continue
        for x, y in ((by[a], by[b]), (by[b], by[a])):
            kp = _known(x, y)
            kind = "known_order" if kp else "patch_order" if _is_addon(x, y, board) else ""
            if not kind:
                continue
            # Zusatz für einen Körper, der nicht an ist: nach oben schieben würde die Kleidung verderben
            family = "" if kp else other_body(x, [y])
            if family:
                fnd = _too_many("patch_body", [x, y], {"body"}, board, off=[x],
                                level="high" if board.beats.get((x.name, y.name)) else "low")
                fnd.why = Text.of("crash.order.patch_body.why", a=x.shown, b=y.shown, body=family)
                found.append(fnd)
                note_pair(a, b)
                break
            lost = board.beats.get((y.name, x.name), set())
            if lost and not board.same_name(x.name, y.name):
                found.append(_order(kind, x, y, board.areas(lost), kp.source if kp else ""))
                note_pair(a, b)
            break

    # ── Reihenfolge: Unique Eyes verliert die Augen-Datei (R21) ─────
    for eye in R.EYE_MESH:
        win = board.winner.get(eye)
        if win is None or R.UNIQUE_EYES_FRIENDLY.search(by[win].words):
            continue
        for ue in board.providers_of(eye):
            if (R.UNIQUE_EYES.search(ue.words) and ue.name != win and not has_pair(ue.name, win)
                    and not _should_win(by[win], ue, board) and not board.same_name(ue.name, win)):
                found.append(_order("eyes_order", ue, by[win], {"eyes"}))
                note_pair(ue.name, win)
                break

    # ── Reihenfolge: Mesh und Form von verschiedenen Mods (R14, R20) ─
    for area, mesh, morph in R.PAIRED:
        wm, wf = board.winner.get(mesh), board.winner.get(morph)
        if not wm or not wf or wm == wf:
            continue
        both = [m for m in (by[wm], by[wf])
                if mesh in board.hashes[m.name] and morph in board.hashes[m.name]]
        if len(both) != 1:
            continue
        keep = both[0]
        other = by[wf] if keep.name == wm else by[wm]
        # ist die andere Mod ein Zusatz/Patch dazu, soll sie gewinnen (R3, R15) -- kein Fund
        if (not has_pair(keep.name, other.name) and other.name not in in_group
                and not _should_win(other, keep, board) and not board.same_name(keep.name, other.name)):
            found.append(_order("paired_order", keep, other, {area},
                                R.SRC_HEAD if area == "head" else R.SRC_BODY))
            note_pair(keep.name, other.name)

    # ── Zu viel: Mod komplett verdeckt -- sie wirkt gar nicht ────────
    for m in board.mods:
        own = board.hashes.get(m.name, set())
        if not own or m.name in in_group or board.lost.get(m.name, set()) != own:
            continue
        by_winner: dict[str, int] = defaultdict(int)
        for (w, l), hs in board.beats.items():
            if l == m.name:
                by_winner[w] += len(hs)
        top = by[max(by_winner, key=by_winner.get)]
        # ein Patch/Zusatz darf sein Original ganz ersetzen (Übersetzung eines Text-Mods)
        if has_pair(m.name, top.name) or _should_win(top, m, board):
            continue
        fnd = _too_many("hidden", [m, top], board.areas(own), board, off=[m], level="medium")
        # nach oben nur, wenn danach keine andere Regel die Mod wieder zurück will
        # (Augen-Datei unter Unique Eyes, Form-Datei unter dem Körper, gleichnamiges Archiv)
        if _probe:
            back = ""
        elif top.name in board.dropped.get(m.name, {}):
            # gleichnamiges Archiv: im Spiel liegt nur eins, nach oben schieben verdeckt die andere
            back = "same"
        else:
            back = "names" if m.pos < top.pos else _pushes_back(mods, m, top, game_version)
        if m.pos > top.pos and not _probe and not back:
            fnd.move = (m.name, top.name)
        elif back:
            # „names“: feste Archivnamen (Dateinamen nicht ändern, REDmod) -- der Platz hilft nicht;
            # „rule“: eine andere Regel will die obere Mod oben
            variant = {"rule": "fix_off", "same": "fix_same"}.get(back, "fix_names")
            fnd.fix = Text.of(f"crash.order.hidden.{variant}", a=m.shown, b=top.shown)
        found.append(fnd)
        note_pair(m.name, top.name)

    # ── Hinweis: Kleidung für einen anderen Körper ───────────────────
    found += _body_mismatch(board)

    # ── Hinweis: Eye Depth Fix ab 2.5 unnötig (R35) ──────────────────
    if _version_at_least(game_version, 2.5):
        for m in board.mods:
            if R.EYE_DEPTH_FIX.search(m.words):
                found.append(OrderFinding(
                    kind="eye_depth", group="hint", level="low", area="eyes", mods=[m.name],
                    why=Text.of("crash.order.eye_depth.why", a=m.shown, version=game_version),
                    fix=Text.of("crash.order.eye_depth.fix", a=m.shown), source=R.SRC_EYE_DEPTH))

    if not _probe:
        _no_effect(found, mods)
    found.sort(key=lambda f: (_GROUP_ORDER[f.group], _LEVEL_ORDER.get(f.level, 9),
                              _AREA_ORDER.index(f.area) if f.area in _AREA_ORDER else 9))
    return found


def _other_body(board: _Board):
    """Prüfer: nennt der Name einer Mod einen Körper, der nicht an ist? Gibt dessen Namen oder "".
    Trägt eine andere Mod (*others*) das Wort auch, gehört es zum Mod-Namen („Angel Wings“)."""
    carriers = board.providers_of(R.BODY_MESH["f"]) + board.providers_of(R.ARMS_MESH)
    there = {f for m in carriers for f, rx in R.BODY_FAMILIES.items() if rx.search(m.words)}
    if not there:
        return lambda _m, _others: ""      # Körper unbekannt oder keine Körper-Mod -- lieber nichts sagen
    skip = {m.name for m in carriers}

    def check_name(m: OrderMod, others: list[OrderMod]) -> str:
        fams = {f for f, rx in R.BODY_FAMILIES.items() if rx.search(m.words)}
        if m.name in skip or not fams or fams & there or "vanilla" in fams:
            return ""
        fams = {f for f in fams if not any(R.BODY_FAMILIES[f].search(o.words) for o in others)}
        return ", ".join(R.FAMILY_NAMES[f] for f in sorted(fams))

    return check_name


def _moved(mods: list[OrderMod], m: OrderMod, top: OrderMod) -> list[OrderMod]:
    """Die Liste mit m direkt über top -- die Plätze (mit Lücken) bleiben, die Mods wandern."""
    ordered = sorted(mods, key=lambda x: x.pos)
    slots = [x.pos for x in ordered]
    names = [x.name for x in ordered if x.name != m.name]
    names.insert(names.index(top.name), m.name)
    by = {x.name: x for x in mods}
    return [replace(by[n], pos=p) for n, p in zip(names, slots)]


def _no_effect(found: list[OrderFinding], mods: list[OrderMod]) -> None:
    """Züge, die im Spiel nichts ändern (feste Archivnamen, REDmod), bekommen keinen Knopf,
    sondern die Erklärung, warum der Platz nicht hilft."""
    by = {m.name: m for m in mods}
    board = _Board(mods)
    for f in found:
        if f.group != "order" or not f.move:
            continue
        a, b = (by[n] for n in f.move)
        lost = board.beats.get((b.name, a.name), set())
        # steht schon oben und verliert trotzdem, oder der Zug ändert nichts an den Dateien
        if a.pos < b.pos or (lost and _Board(_moved(mods, a, b)).beats.get((b.name, a.name), set()) >= lost):
            f.move = None
            key = "fix_redmod" if _has_redmod(a) or _has_redmod(b) else "fix_names"
            f.fix = Text.of(f"crash.order.{key}", a=a.shown, b=b.shown)


def _pushes_back(mods: list[OrderMod], m: OrderMod, top: OrderMod, game_version: str) -> str:
    """Probelauf: m direkt über top. „rule“, wenn danach eine Regel top wieder über m will,
    „names“, wenn m trotzdem verdeckt bleibt, sonst ""."""
    after = check(_moved(mods, m, top), game_version, _probe=True)
    # top will wieder hoch oder ist jetzt selbst verdeckt -- sonst kreist der Knopf
    if any(f.move == (top.name, m.name) or (f.kind == "hidden" and f.mods[0] == top.name)
           for f in after):
        return "rule"
    if any(f.kind == "hidden" and f.mods[:2] == [m.name, top.name] for f in after):
        return "names"
    return ""


def _body_mismatch(board: _Board) -> list[OrderFinding]:
    """Kleidung, deren Name einen anderen Körper nennt als den sichtbaren (nur weiblich)."""
    win = board.winner.get(R.BODY_MESH["f"])
    if win is None:
        # ohne Körper-Mod lässt sich nicht sicher sagen, welcher Körper sichtbar ist
        # (z. B. Index ohne Archiv-Inhalt) -- lieber nichts melden als falsch
        return []
    body = board.by_name[win].shown
    family = next((f for f, rx in R.BODY_FAMILIES.items() if rx.search(board.by_name[win].words)), "")
    if not family:
        return []
    bodies = {m.name for m in board.providers_of(R.BODY_MESH["f"])}
    wrong: list[OrderMod] = []
    for m in board.mods:
        if m.name in bodies:
            continue
        fams = {f for f, rx in R.BODY_FAMILIES.items() if rx.search(m.words)}
        # „Vanilla“ im Namen sagt bei anderen Körpern wenig (Füße, Köpfe, Stiefel passen oft)
        fams.discard("vanilla")
        if fams and family not in fams and not R.BODY_FAMILIES[family].search(m.words):
            wrong.append(m)
    if not wrong:
        return []
    return [OrderFinding(
        kind="body_mismatch", group="hint", level="low", area="body", mods=[m.name for m in wrong],
        why=Text.of("crash.order.body_mismatch.why", body=body, mods=_names(wrong), count=len(wrong)),
        fix=Text.of("crash.order.body_mismatch.fix", body=body), source=R.SRC_REFITS)]


def run(mods: list[OrderMod], mods_dir: Path | None, game_version: str = "") -> list[OrderFinding]:
    """Wie ``check``, liest vorher Nexus-Nummer und Dateiart aus der meta.ini (im Hintergrund)."""
    from anvil.core.crash.overlap import mod_info
    from anvil.core.mod_metadata import read_meta_ini
    if mods_dir is not None:
        for m in mods:
            meta = read_meta_ini(mods_dir / m.name)
            raw = str(meta.get("modid", "")).strip()
            m.nexus_id = int(raw) if raw.isdigit() else 0
            m.category = str(meta.get("fileCategory", "")).strip()
            m.translation = mod_info(mods_dir, m.name, m.pos, m.label).is_translation
    return check(mods, game_version)


def health(found: list[OrderFinding]) -> Finding | None:
    """Ein Eintrag in „Gesundheit“, wenn es Reihenfolge-, Zu-viel- oder Stören-sich-Funde gibt."""
    strong = [f for f in found if f.group in ("order", "too_many", "same_job")]
    if not strong:
        return None
    level = "high" if any(f.level == "high" for f in strong) else "medium"
    return Finding(level, Text.of("crash.order.health_title", count=len(strong)),
                   Text.of("crash.order.health_body"), target="order")
