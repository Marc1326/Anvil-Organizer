"""Russische Texte stehen in kyrillischer Schrift, nicht in lateinischer Umschrift."""

import json
import re
from pathlib import Path

LOCALES = Path(__file__).resolve().parent.parent / "anvil" / "locales"

# Bewusst lateinisch: Fachwort aus dem Spiel bzw. Kürzel
LATEINISCH_ERLAUBT = {"game_panel.check_in", "mod_detail.nexus_url"}

# Typische Umschrift-Wörter („Kollektsiya“, „nevozmozhno“) -- auch in gemischten Texten.
# Kein „ts“: sonst trifft es englische Wörter wie „effects“.
UMSCHRIFT_WORT = re.compile(r"(?<![A-Za-z])[A-Z]?[a-z]*(?:ya|iy|yy|yu|ye|kh|zh|shch)[a-z]*(?![A-Za-z])")


def _flach(lang):
    def walk(o, k=""):
        if isinstance(o, dict):
            for a, b in o.items():
                yield from walk(b, f"{k}.{a}" if k else a)
        elif isinstance(o, str):
            yield k, o

    return dict(walk(json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))))


def test_keine_umschrift():
    en, ru = _flach("en"), _flach("ru")
    funde = []
    for k, v in ru.items():
        if k in LATEINISCH_ERLAUBT or v == en.get(k):
            continue
        text = re.sub(r"\{[^}]*\}|https?://\S+|\([^)]*\*[^)]*\)", "", v)
        nur_latein = re.search(r"[a-z]{3}", text) and not re.search(r"[а-яё]", text, re.IGNORECASE)
        if nur_latein or UMSCHRIFT_WORT.search(text):
            funde.append(k)
    assert funde == []
