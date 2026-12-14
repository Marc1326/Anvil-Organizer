"""Übersetzungs-Mods: an ihre Original-Mod gehängt.

In der meta.ini der Übersetzung: ``translationOf`` (Ordner des Originals),
``translationLang`` (Sprachkürzel) und ``translationSeen`` (Version des
Originals, für die die Übersetzung zuletzt galt).
"""

from __future__ import annotations

import re
from functools import lru_cache

KEY_OF = "translationOf"
KEY_LANG = "translationLang"
KEY_SEEN = "translationSeen"
# "off": vom Nutzer gelöst, nie wieder automatisch verknüpfen
KEY_AUTO = "translationAuto"

# Kürzel -> Wörter im Namen, die die Sprache verraten
LANGUAGES: dict[str, tuple[str, ...]] = {
    "de": ("de", "ger", "german", "deutsch", "germany"),
    "en": ("en", "eng", "english"),
    "fr": ("fr", "french", "francais", "français"),
    "es": ("es", "spa", "spanish", "espanol", "español"),
    "it": ("it", "ita", "italian", "italiano"),
    "pt": ("pt", "br", "ptbr", "pt-br", "portuguese", "brazilian", "portugues", "português"),
    "ru": ("ru", "rus", "russian", "русский"),
    "pl": ("pl", "pol", "polish", "polski"),
    "cs": ("cs", "cz", "czech", "cesky", "čeština"),
    "tr": ("tr", "turkish", "turkce", "türkçe"),
    "uk": ("ua", "ukrainian", "українська"),
    "ja": ("ja", "jp", "japanese", "日本語"),
    "zh": ("zh", "cn", "chinese", "中文"),
    "ko": ("ko", "kr", "korean", "한국어"),
    "nl": ("nl", "dutch"),
    "hu": ("hu", "hungarian", "magyar"),
}
_LONG = {code: tuple(n for n in namen if len(n) > 3 or not n.isascii())
         for code, namen in LANGUAGES.items()}
_SHORT = {code: tuple(n for n in namen if len(n) <= 3 and n.isascii())
          for code, namen in LANGUAGES.items()}

_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_TRANSLATION_WORDS = re.compile(
    r"(?<![^\W_])(translation|translated|übersetzung|uebersetzung|traduction|traducción|"
    r"traduccion|traduzione|tradução|traducao|перевод|lokalisierung|localization|"
    r"localisation|language pack|sprachpaket)(?![^\W_])", re.I)
# Trenner zwischen Sprache und Name: „DE - …“, „… - German“, „[FR] …“, „… (RU)“
_SEP = r"\s*(?:-|–|—|:|\|)\s*"


def _words(name: str) -> list[str]:
    """Wörter, auch aus CamelCase („TraumaTeamCoverage“ → trauma team coverage)."""
    teile = _CAMEL.sub(" ", name or "")
    return [w.lower() for w in _WORD.findall(teile)]


def _edge_lang(name: str, woerter: tuple[str, ...]) -> bool:
    """Steht eines der *woerter* abgesetzt am Anfang oder Ende des Namens?"""
    alt = "|".join(re.escape(w) for w in woerter)
    if not alt:
        return False
    muster = (rf"^\s*(?:[\[(]\s*(?:{alt})\s*[\])]|(?:{alt}){_SEP})"
              rf"|(?:{_SEP}(?:{alt})|[\[(]\s*(?:{alt})\s*[\])])\s*$")
    return bool(re.search(muster, name or "", re.I))


@lru_cache(maxsize=4096)
def guess_lang(name: str) -> str:
    """Sprachkürzel aus dem Namen einer Übersetzungs-Mod ("" wenn unklar).

    Nur abgesetzt („DE - …“, „… - German“, „[FR]“) oder neben einem
    Übersetzungswort („German Translation“) -- „French Glam“ ist keine.
    """
    name = _CAMEL.sub(" ", (name or "").replace("_", " "))
    uebersetzung = bool(_TRANSLATION_WORDS.search(name))
    woerter = set(_words(name))
    for code in LANGUAGES:
        if _edge_lang(name, _LONG[code] + _SHORT[code]):
            return code
    if uebersetzung:
        for code in LANGUAGES:
            if woerter & set(_LONG[code]):
                return code
    return ""


@lru_cache(maxsize=4096)
def looks_like_translation(name: str) -> bool:
    getrennt = _CAMEL.sub(" ", name or "")
    return bool(_TRANSLATION_WORDS.search(getrennt)) or bool(guess_lang(getrennt))


_FILLER = {"translation", "translated", "übersetzung", "uebersetzung", "texte", "text",
           "einstellungen", "settings", "language", "pack", "traduction", "traduccion",
           "traduzione", "traducao", "перевод", "localization", "lokalisierung",
           "mod", "the", "and", "of", "for", "version", "v", "archiv", "archive",
           "skript", "skripte", "script", "scripts", "stimme", "stimmen", "voice",
           "ergänzung", "ergaenzung", "addon", "patch"}


def _core(name: str) -> set[str]:
    """Wörter eines Namens ohne Sprach- und Füllwörter."""
    weg = {n for namen in LANGUAGES.values() for n in namen} | _FILLER
    return {w for w in _words(name) if w not in weg and not w.isdigit()}


def rank_originals(name: str, candidates: list[tuple[str, str]]) -> list[tuple[float, str]]:
    """Mögliche Originale, bester zuerst: (Punkte, Ordner). *candidates*:
    (Ordner, Anzeigename). Andere Übersetzungen kommen nicht in Frage."""
    eigen = _core(name)
    if not eigen:
        return []
    treffer: list[tuple[float, int, str]] = []
    for ordner, anzeige in candidates:
        if ordner == name or looks_like_translation(anzeige or ordner) \
                or looks_like_translation(ordner):
            continue
        ihre = _core(anzeige or ordner) | _core(ordner)
        if not ihre:
            continue
        gemeinsam = len(eigen & ihre)
        if not gemeinsam:
            continue
        score = gemeinsam / len(ihre) + gemeinsam / len(eigen)
        # Gleichstand: der kürzere Name (weniger Beiwerk)
        treffer.append((score, -len(anzeige or ordner), ordner))
    treffer.sort(reverse=True)
    return [(s, o) for s, _l, o in treffer]


def guess_original(name: str, candidates: list[tuple[str, str]]) -> str:
    """Ordner der wahrscheinlichen Original-Mod ("" wenn nichts passt)."""
    rang = rank_originals(name, candidates)
    return rang[0][1] if rang and rang[0][0] >= 0.9 else ""


def _sure_words(name: str) -> set[str]:
    """Kernwörter ohne Versionsteile („v1“, „4b“, „2.12“)."""
    return {w for w in _core(name) if not any(c.isdigit() for c in w)}


def _compact(name: str) -> str:
    return "".join(_WORD.findall((name or "").lower()))


def sure_original(name: str, candidates: list[tuple[str, str]]) -> str:
    """Original, das sich ohne Nachfrage verknüpfen lässt ("" = nicht sicher).

    Jedes Kernwort der Übersetzung muss im Namen des Originals stecken
    (Leerzeichen und Großschreibung egal: „TraumaTeam“ = „Trauma Team“).
    Passt das bei mehreren, zählt nur die, deren eigene Wörter auch alle in
    der Übersetzung stehen -- bleibt dann nicht genau eine, ist es unsicher."""
    eigen = _sure_words(name)
    if not eigen or sum(map(len, eigen)) < 4:
        return ""
    kompakt_name = _compact(name)
    voll = []
    for ordner, anzeige in candidates:
        if ordner == name or looks_like_translation(anzeige or ordner) \
                or looks_like_translation(ordner):
            continue
        texte = {anzeige or ordner, ordner}
        if any(all(w in _compact(t) for w in eigen) for t in texte):
            voll.append((ordner, texte))
    if len(voll) == 1:
        return voll[0][0]
    genau = [o for o, texte in voll
             if any(_sure_words(t) and all(w in kompakt_name for w in _sure_words(t))
                    for t in texte)]
    return genau[0] if len(genau) == 1 else ""


def names_framework(name: str, framework: str) -> bool:
    """Nennt die Übersetzung *name* genau dieses Framework? Alle Kernwörter des
    Frameworks stecken im Namen, und jedes eigene Wort gehört zum Framework
    („Configuration“ zu „Config“) -- „Boots ArchiveXL“ ist kein ArchiveXL."""
    fw = _sure_words(framework)
    eigen = _sure_words(name)
    if not fw or not eigen:
        return False
    kompakt = _compact(name)
    fw_kompakt = _compact(framework)
    # Vorsilbe nur bei längeren Wörtern: „Redux“ gehört nicht zu „RED“-Graph
    return (all(w in kompakt for w in fw)
            and all(w in fw_kompakt or any(len(f) >= 4 and w.startswith(f) for f in fw)
                    for w in eigen))


def version_in_name(name: str) -> str:
    """Versionsnummer im Mod-Namen ("NewGamePlus 1.2.0 German" -> "1.2.0")."""
    m = re.search(r"(?<![\w.])v?(\d+(?:\.\d+)+)(?![\w.])", name or "")
    return m.group(1) if m else ""


def _norm_version(v: str) -> str:
    v = (v or "").strip().lower().replace(" ", "")
    return v[1:] if v.startswith("v") and v[1:2].isdigit() else v


def is_stale(original_version: str, seen: str) -> bool:
    """Original hat sich seit der Übersetzung geändert. Ohne gemerkte Version
    (beim Verknüpfen hatte das Original keine) keine Warnung."""
    if not (seen or "").strip():
        return False
    return _norm_version(original_version) != _norm_version(seen)


def root_of(name: str, links: dict[str, str]) -> str:
    """Oberstes Original einer Kette (Übersetzung einer Übersetzung). ""
    bei einem Kreis."""
    gesehen = {name}
    while name in links:
        name = links[name]
        if name in gesehen:
            return ""
        gesehen.add(name)
    return name


def _block_of(order: list[str]) -> dict[str, int]:
    """Nummer des Trenners, unter dem jede Zeile steht (Unter-Trenner zählen
    nicht als Grenze)."""
    block, nr = {}, 0
    for n in order:
        if n.endswith("_separator"):
            nr += 1
        block[n] = nr
    return block


def apart(order: list[str], links: dict[str, str]) -> set[str]:
    """Übersetzungen, deren Original unter einem anderen Trenner steht --
    dort rücken sie nicht von selbst hin und gewinnen womöglich nicht."""
    block = _block_of(order)
    weg: set[str] = set()
    for n, ziel in links.items():
        wurzel = root_of(n, links)
        if n in block and wurzel in block and wurzel != n and block[wurzel] != block[n]:
            weg.add(n)
    return weg


def place_above(order: list[str], links: dict[str, str]) -> list[str]:
    """Jede Übersetzung direkt über ihr Original (höhere Priorität, sie
    gewinnt die Dateikonflikte). *links*: {Übersetzung: Original}.

    Ketten zählen bis zum obersten Original, Kreise bleiben, wo sie sind.
    Nur innerhalb des eigenen Trenners -- ein Trennerwechsel könnte die
    Übersetzung in anderen Profilen an- oder ausschalten. Kein Name geht
    verloren."""
    da = set(order)
    block = _block_of(order)
    ziel: dict[str, str] = {}
    for n in order:
        if n not in links:
            continue
        wurzel = root_of(n, links)
        if wurzel and wurzel in da and wurzel != n and block[wurzel] == block[n]:
            ziel[n] = wurzel
    nach_original: dict[str, list[str]] = {}
    for n in order:
        if n in ziel:
            nach_original.setdefault(ziel[n], []).append(n)
    ergebnis: list[str] = []
    for n in order:
        if n in ziel:
            continue
        ergebnis.extend(nach_original.get(n, ()))
        ergebnis.append(n)
    if sorted(ergebnis) != sorted(order):
        return list(order)
    return ergebnis


def badge(langs) -> str:
    """„DE“ bzw. „DE FR“ -- jede Sprache einmal, in fester Reihenfolge."""
    reihe = list(LANGUAGES)
    einmal = sorted({(l or "?").lower() for l in langs},
                    key=lambda c: (reihe.index(c) if c in reihe else len(reihe), c))
    return " ".join(c.upper() for c in einmal)
