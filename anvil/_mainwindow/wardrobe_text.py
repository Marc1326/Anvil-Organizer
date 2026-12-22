"""Kleiderschrank: Texte zu den Körpern einer Kleidung (Liste und Tooltip)."""

from __future__ import annotations

from anvil.core import wardrobe as W
from anvil.core import wardrobe_kind as K
from anvil.core.translator import tr


def rule_tip(art: str, tags: set[str], roh: set[str]) -> str:
    """Zeile für den Tooltip, wenn eine Kleidung durch ihre Art auf mehr Körper
    passt, als sie nennt (Oberteile: Brust, Hosen: Po, Schuhe: alle)."""
    if not tags - roh:
        return ""
    if art == K.FEET:
        return tr("wardrobe.feet_tip")
    if art not in (K.TOP, K.LEGS):
        return ""
    return tr("wardrobe.top_tip" if art == K.TOP else "wardrobe.legs_tip",
              bodies=" · ".join(W.BODIES[t] for t in W.BODIES if t in tags))


def bodies_text(tags: set[str]) -> str:
    """Körper zum Anzeigen; alle Körper heißt kurz „Jeder Körper“."""
    if set(W.BODIES) <= set(tags):
        return tr("wardrobe.all_bodies")
    return " · ".join(W.BODIES[t] for t in W.BODIES if t in tags)
