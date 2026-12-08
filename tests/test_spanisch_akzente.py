"""Spanische Texte: Akzente, ¿ und ¡ dürfen nicht fehlen."""

import json
import re
from pathlib import Path

ES = Path(__file__).resolve().parent.parent / "anvil" / "locales" / "es.json"

# Wörter, die es im Spanischen nur mit Akzent gibt
OHNE_AKZENT_FALSCH = (
    "asi", "automaticamente", "categoria", "categorias", "coleccion", "configuracion",
    "confirmacion", "contrasena", "despues", "deteccion", "eliminaran", "estan", "facilmente",
    "indice", "instalacion", "introduccion", "linea", "mayoria", "multiples", "ningun",
    "pagina", "proxima", "reconstruira", "revision", "seran", "ubicacion", "unico", "util",
    "vacio", "valido", "validas", "version", "actuan", "creara", "podria", "nucleo",
    "asegurese", "traves", "crearan", "simbolicos", "tipicos", "sobreescritura",
)

# Der Rest der Datei duzt — Sie-Formen (Imperativ) gehören nicht hinein
SIE_FORMEN = (
    "seleccione", "ingrese", "desbloquee", "verifique", "instale", "configure",
    "asegurese", "asegúrese",
    "ajuste el",  # „ajuste“ allein ist auch ein Hauptwort („Ajuste de línea“)
)
# „Use“ ist nur am Satzanfang die Sie-Form (sonst etwa „en uso“, „use“ englisch)
SIE_AM_SATZANFANG = re.compile(r"(?:^|[.!?¿¡\n]\s*)Use\b")

# Sätze, in denen „esta“ das Verb „está“ sein muss
VERB_ESTA = ("esta instalado", "no esta instalado", "esta vacio", "ya esta en", "esta en {fs}")


def _texte():
    def walk(o, k=""):
        if isinstance(o, dict):
            for a, b in o.items():
                yield from walk(b, f"{k}.{a}" if k else a)
        elif isinstance(o, str):
            yield k, o

    return list(walk(json.loads(ES.read_text(encoding="utf-8"))))


def _ohne_platzhalter(text: str) -> str:
    return re.sub(r"\{[^}]*\}|https?://\S+", "", text)


EN = json.loads((ES.parent / "en.json").read_text(encoding="utf-8"))


def _englisch(key: str) -> str | None:
    o = EN
    for teil in key.split("."):
        if not isinstance(o, dict) or teil not in o:
            return None
        o = o[teil]
    return o if isinstance(o, str) else None


def _noch_englisch(key: str, text: str) -> bool:
    # Noch nicht übersetzt: steht wörtlich so in en.json
    return text == _englisch(key)


def _treffer(woerter):
    # (?<!\.) lässt Dateiendungen wie „.asi“ in Ruhe
    muster = re.compile(r"(?<!\.)\b(" + "|".join(woerter) + r")\b", re.IGNORECASE)
    return [(k, m.group(0)) for k, v in _texte() if not _noch_englisch(k, v)
            for m in muster.finditer(_ohne_platzhalter(v))]


def test_keine_woerter_ohne_akzent():
    assert _treffer(OHNE_AKZENT_FALSCH) == []


def test_keine_sie_form():
    assert _treffer(SIE_FORMEN) == []
    am_anfang = [k for k, v in _texte() if not _noch_englisch(k, v)
                 and SIE_AM_SATZANFANG.search(_ohne_platzhalter(v))]
    assert am_anfang == []


def test_verb_esta_mit_akzent():
    funde = [k for k, v in _texte() for s in VERB_ESTA if s in v.lower()]
    assert funde == []


def test_fragen_und_ausrufe_haben_umgedrehte_zeichen():
    funde = []
    for k, v in _texte():
        if _noch_englisch(k, v):
            continue
        t = _ohne_platzhalter(v)
        if t.count("?") > t.count("¿") or t.count("!") > t.count("¡"):
            funde.append(k)
    assert funde == []
