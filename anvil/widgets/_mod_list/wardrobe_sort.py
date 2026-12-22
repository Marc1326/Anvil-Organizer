"""Kleiderschrank: nach Spalten sortieren (A–Z, Z–A, aus).

Nur Anzeige. Fächer und Unterfächer bleiben stehen, sortiert wird innerhalb.
Leere Werte stehen in beiden Richtungen unten, wie in der Mod-Liste.
"""

from anvil.core.translator import tr
from anvil.models.mod_list_model import _version_key

COL_CHECK, COL_NAME, COL_VERSION, COL_BODIES, COL_FIT = range(5)
# Gemerkt wird der Name, nicht die Nummer -- Spalten können dazukommen
KEYS = {COL_NAME: "name", COL_VERSION: "version", COL_BODIES: "bodies", COL_FIT: "fit"}
_COLS = {key: col for col, key in KEYS.items()}
_WARN = "⚠ "


def next_state(state, col: int):
    """Klick auf *col*: neue Sortierung (Spalte, absteigend?) oder None (aus)."""
    if col not in KEYS:
        return state
    if state is None or state[0] != col:
        return (col, False)
    if not state[1]:
        return (col, True)
    return None


def load(value):
    """Gemerkte Sortierung aus den Einstellungen; Unsinn gilt als aus."""
    try:
        col, desc = _COLS[str(value[0])], str(value[1]).lower() in ("1", "true")
    except (TypeError, IndexError, KeyError):
        return None
    return (col, desc)


def dump(state) -> list:
    return [] if state is None else [KEYS[state[0]], int(state[1])]


def _value(z: dict, col: int):
    if col == COL_NAME:
        text = str(z.get("name") or "").strip()
        return text.casefold() if text else None
    if col == COL_VERSION:
        text = str(z.get("version") or "").strip()
        return _version_key(text) if text else None
    if col == COL_BODIES:
        # „⚠“ (Name sagt etwas anderes) zählt nicht; unbekannt steht unten
        text = str(z.get("bodies") or "").strip().removeprefix(_WARN.strip()).strip()
        if text in ("", "?", tr("wardrobe.not_scanned")):
            return None
        return text.casefold()
    # Passt: in Default die Profile, in denen die Kleidung an ist; im Profil
    # erst „passt“, dann „passt nicht“, unbekannt unten
    wo = z.get("where")
    if wo:
        text = " ".join(p for p, an in wo if an).strip()
        return text.casefold() or None
    if z.get("fit") is None:
        return None
    return (not z["fit"], str(z.get("fit_text") or "").casefold())


def _sort_rows(zeilen: list[dict], col: int, desc: bool) -> list[dict]:
    werte = [(_value(z, col), z) for z in zeilen]
    mit = [t for t in werte if t[0] is not None]
    ohne = [t[1] for t in werte if t[0] is None]
    mit.sort(key=lambda t: t[0], reverse=desc)
    raus = []
    for z in [t[1] for t in mit] + ohne:
        kinder = z.get("children")
        if kinder:
            z = dict(z, children=_sort_rows(kinder, col, desc))
        raus.append(z)
    return raus


def sort_groups(groups: list[tuple], state) -> list[tuple]:
    """*groups* wie bei ``WardrobePane.show_data``; ohne *state* unverändert."""
    if state is None:
        return groups
    col, desc = state
    raus = []
    for eintrag in groups:
        name, zeilen = eintrag[0], eintrag[1]
        if len(eintrag) > 2:
            raus.append((name, _sort_rows(zeilen, col, desc), sort_groups(eintrag[2], state)))
        else:
            raus.append((name, _sort_rows(zeilen, col, desc)))
    return raus
