"""Rechtschreibung in den Sprachdateien: Umlaute, Akzente, Anrede."""

import json
import re
from pathlib import Path

import pytest

LOCALES = Path(__file__).resolve().parent.parent / "anvil" / "locales"

# Schreibweisen ohne Umlaut/Akzent, die es in der Sprache nicht gibt
FALSCH = {
    "de": (
        "Ausgewaehltes", "Eintraege", "Loescht", "Prioritaet", "Ungueltiger", "auswaehlen",
        "enthaelt", "fuer", "gueltigen", "hinzufuegen", "moeglich", "naechsten", "oeffnen",
        "ueber", "uebernehmen", "ueberschrieben",
    ),
    "fr": (
        "apres", "avancee", "debut", "donnee", "selectionne", "verifiez", "categorie", "cles", "creee", "creer", "crees", "defaut", "deja",
        "demontage", "deploiement", "deployes", "desinstaller", "desormais", "detecte", "detectes",
        "detection", "donnees", "echec", "ecrasees", "ecriture", "entree", "eprouve", "ete",
        "etre", "exportee", "gerer", "importee", "installee", "nommee", "parametres",
        "precedemment", "precedent", "priorite", "regle", "repertoire", "selectionner",
        "selectionnez", "separateurs", "souhaitee", "systeme", "telechargements", "telecharger",
        "trouvee", "trouvees",
    ),
    "it": (
        "Verra", "finche", "gia", "piu", "priorita", "puo",
    ),
    "pt": (
        "atribuicoes", "avancada", "avancadas", "colecao", "configuracao", "configuracoes",
        "confirmacao", "definicoes", "deteccao", "diretorio", "disponiveis", "distribuicao",
        "distribuidos", "espacos", "executaveis", "executavel", "importacao", "indice",
        "instalacao", "instalacoes", "instancia", "instancias", "introducao", "ja", "localizacao",
        "nao", "padrao", "portavel", "possivel", "propria", "proprios", "proximo", "razoes",
        "reconstruido", "renderizacao", "seguranca", "serao", "simbolicos", "substituicao",
        "substituidos", "tipico", "unico", "versao", "virgula",
    ),
}

# Russisch siezt („вы“) -- diese ты-Formen gehören nicht hinein
RU_DU_FORMEN = ["(?i)(?<![а-яё])ты(?![а-яё])", "(?i)(?<![а-яё])(тебя|тебе|тобой|тобою)(?![а-яё])", "(?i)(?<![а-яё])тво(й|я|е|ё|и|его|ему|ей|ю|им|их|ими|ем|ём)(?![а-яё])", "(?i)(?<![а-яё])(положишь|выбираешь)(?![а-яё])"]


def _flach(lang):
    def walk(o, k=""):
        if isinstance(o, dict):
            for a, b in o.items():
                yield from walk(b, f"{k}.{a}" if k else a)
        elif isinstance(o, str):
            yield k, o

    return dict(walk(json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))))


def _ohne_platzhalter(text):
    return re.sub(r"\{[^}]*\}|https?://\S+", "", text)


@pytest.mark.parametrize("lang", sorted(FALSCH))
def test_keine_falschen_schreibweisen(lang):
    en, d = _flach("en"), _flach(lang)
    muster = re.compile(r"(?<![\w.])(" + "|".join(map(re.escape, FALSCH[lang])) + r")(?!\w)", re.IGNORECASE)
    funde = [(k, m.group(0)) for k, v in d.items() if v != en.get(k)
             for m in muster.finditer(_ohne_platzhalter(v))]
    assert funde == []


def test_russisch_siezt():
    funde = [k for k, v in _flach("ru").items()
             if any(re.search(m, v, re.IGNORECASE) for m in RU_DU_FORMEN)]
    assert funde == []
