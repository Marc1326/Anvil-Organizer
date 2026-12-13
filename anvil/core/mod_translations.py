"""Übersetzungs-Mods: an ihre Original-Mod gehängt.

In der meta.ini der Übersetzung: ``translationOf`` (Ordner des Originals),
``translationLang`` (Sprachkürzel) und ``translationSeen`` (Version des
Originals, für die die Übersetzung zuletzt galt).
"""

from __future__ import annotations

import re

KEY_OF = "translationOf"
KEY_LANG = "translationLang"
KEY_SEEN = "translationSeen"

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
# Kurze Kürzel nur als eigenes Wort am Rand („DE - …“, „… [FR]“) -- sonst
# trifft „it“ oder „es“ jedes englische Wort
_SHORT = 3

_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_TRANSLATION_WORDS = re.compile(
    r"\b(translation|translated|übersetzung|uebersetzung|traduction|traducción|traduccion|"
    r"traduzione|tradução|traducao|перевод|lokalisierung|localization|localisation|"
    r"language pack|sprachpaket)\b", re.I)


def _words(name: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(name or "")]


def guess_lang(name: str) -> str:
    """Sprachkürzel aus dem Namen einer Übersetzungs-Mod ("" wenn unklar)."""
    woerter = _words(name.replace("-", " ").replace("_", " "))
    if not woerter:
        return ""
    for code, namen in LANGUAGES.items():
        lang = {n for n in namen if len(n) > _SHORT or not n.isascii()}
        if lang & set(woerter):
            return code
    # Kurzes Kürzel: nur ganz vorn oder ganz hinten
    for code, namen in LANGUAGES.items():
        kurz = {n for n in namen if len(n) <= _SHORT and n.isascii()}
        if woerter[0] in kurz or woerter[-1] in kurz:
            return code
    return ""


def looks_like_translation(name: str) -> bool:
    return bool(_TRANSLATION_WORDS.search(name or "")) or bool(guess_lang(name))


def _core(name: str) -> set[str]:
    """Wörter eines Namens ohne Sprach- und Übersetzungswörter."""
    weg = {n for namen in LANGUAGES.values() for n in namen}
    weg |= {"translation", "translated", "übersetzung", "uebersetzung", "texte", "text",
            "einstellungen", "settings", "language", "pack", "traduction", "traduccion",
            "traduzione", "traducao", "перевод", "localization", "lokalisierung",
            "mod", "the", "and", "of", "for", "version", "v"}
    return {w for w in _words(name) if w not in weg and not w.isdigit()}


def guess_original(name: str, candidates: list[tuple[str, str]]) -> str:
    """Ordner der wahrscheinlichen Original-Mod. *candidates*: (Ordner,
    Anzeigename). "" wenn nichts passt."""
    eigen = _core(name)
    if not eigen:
        return ""
    best, best_score = "", 0.0
    for ordner, anzeige in candidates:
        if ordner == name:
            continue
        ihre = _core(anzeige or ordner) | _core(ordner)
        if not ihre:
            continue
        gemeinsam = len(eigen & ihre)
        if not gemeinsam:
            continue
        score = gemeinsam / len(ihre) + gemeinsam / len(eigen)
        if score > best_score:
            best, best_score = ordner, score
    return best if best_score >= 1.0 else ""


def is_stale(original_version: str, seen: str) -> bool:
    """Original hat sich seit der Übersetzung geändert."""
    return (original_version or "").strip() != (seen or "").strip()


def badge(langs) -> str:
    """„DE“ bzw. „DE FR“ -- jede Sprache einmal, in fester Reihenfolge."""
    reihe = list(LANGUAGES)
    einmal = sorted({(l or "?").lower() for l in langs},
                    key=lambda c: (reihe.index(c) if c in reihe else len(reihe), c))
    return " ".join(c.upper() for c in einmal)
