"""Speicher-Assistent und Basisverzeichnis: in jeder Sprache übersetzt."""

import json
import re
from pathlib import Path

import pytest

LOCALES = Path(__file__).resolve().parent.parent / "anvil" / "locales"
SPRACHEN = ("de", "es", "fr", "it", "pt", "ru")

# Darf in einer Sprache wie im Englischen heißen (Fachwort/Lehnwort)
GLEICH_ERLAUBT = {
    "storage.component_mods": {"de", "es", "fr", "pt"},
    "storage.component_downloads": {"de", "pt"},
    "storage.component_overwrite": {"de"},
    "storage.component_cache": {"de", "it"},
    "storage.component_frameworks": {"de", "es", "fr", "pt"},
}


def _flach(lang):
    def walk(o, k=""):
        if isinstance(o, dict):
            for a, b in o.items():
                yield from walk(b, f"{k}.{a}" if k else a)
        elif isinstance(o, str):
            yield k, o

    return dict(walk(json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))))


def _betroffen(key):
    return key.startswith(("storage.", "base_dir.")) or key in (
        "button.browse", "button.continue", "settings.path_anvil_base_dir")


@pytest.mark.parametrize("lang", SPRACHEN)
def test_keine_englischen_reste(lang):
    en, d = _flach("en"), _flach(lang)
    # Fehlt ein Schlüssel, zeigt Anvil den englischen Text -- zählt also mit
    reste = [k for k in en if _betroffen(k) and (k not in d or (
        d[k] == en[k] and lang not in GLEICH_ERLAUBT.get(k, set())))]
    assert reste == []


@pytest.mark.parametrize("lang", SPRACHEN)
def test_platzhalter_gleich(lang):
    en, d = _flach("en"), _flach(lang)
    falsch = [k for k in en if _betroffen(k)
              and sorted(re.findall(r"\{[^}]*\}", en[k])) != sorted(re.findall(r"\{[^}]*\}", d.get(k, "")))]
    assert falsch == []
