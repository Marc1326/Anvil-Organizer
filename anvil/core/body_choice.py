"""Körper wählen: ein Profil mit mehreren Körper-Mods einer Familie.

An ist immer nur eine Körper-Mod. Beim Wechsel schaltet Anvil die Kleidung
im Kleiderschrank passend zum neuen Körper, so, wie sie für diesen Körper
zuletzt stand. Andere Mods (Haut, Tattoos, Füße …) fasst Anvil nicht an.
"""

from __future__ import annotations

from anvil.core import wardrobe as W


def active_body(on: set[str], bodies: list[tuple[str, str]]) -> str:
    """Die eingeschaltete Körper-Mod ("" wenn keine)."""
    return next((m for m, _t in bodies if m in on), "")


def switch(on: set[str], bodies: list[tuple[str, str]], chosen: str,
           clothing: dict[str, set[str]],
           saved: dict[str, bool] | None = None) -> set[str]:
    """Eingeschaltete Mods nach dem Wechsel auf die Körper-Mod *chosen*.

    *clothing*: {Kleidung: Körper}. *saved*: wie die Kleidung für *chosen*
    zuletzt stand. Kleidung, die nicht passt, ist immer aus.
    """
    tag = dict(bodies).get(chosen, "")
    # Ist *chosen* schon an (gerade in der Liste angeschaltet), war der andere der alte
    vorher = active_body(set(on) - {chosen}, bodies) or (chosen if chosen in on else "")
    alt = dict(bodies).get(vorher, "")
    neu = set(on) - {m for m, _t in bodies}
    neu.add(chosen)
    for m, tags in clothing.items():
        jetzt = W.fits(tag, tags)
        if jetzt is False:
            neu.discard(m)
        elif jetzt is True and (not alt or W.fits(alt, tags) is False):
            # War aus, weil sie zum alten (oder keinem) Körper nicht passte
            neu.add(m)
    for m, an in (saved or {}).items():
        if m in clothing:
            if an:
                neu.add(m)
            else:
                neu.discard(m)
    for m, tags in clothing.items():
        if W.fits(tag, tags) is False:
            neu.discard(m)
    return neu


def remember(on: set[str], clothing) -> dict[str, bool]:
    """Stand der Kleidung, den sich Anvil für den jetzigen Körper merkt."""
    return {m: m in on for m in clothing}
