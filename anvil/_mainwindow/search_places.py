"""Suche „Überall“: Treffer, die Liste und Kleiderschrank gerade nicht zeigen.

Die Leiste über der Mod-Liste nennt sie als „Auch in: optimierung (2) · …“;
ein Klick geht dorthin. Der Suchtext bleibt, dort ist also gleich gefiltert.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from anvil.core import mod_search as ms
from anvil.core.main_profile import WARDROBE_PROFILE
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _main
from anvil.models.mod_list_model import ROLE_FOLDER_NAME
from anvil.widgets.toast import Toast

LIST = "list"
WARDROBE = "wardrobe"
PROFILE = "profile"


@dataclass
class Place:
    kind: str
    label: str
    hits: list = field(default_factory=list)


class _SearchPlacesMixin:

    def _search_places_later(self) -> None:
        """Neu zählen, wenn kurz nichts passiert (Tippen, Laden einer Liste)."""
        if self._search_scope_now() in (ms.SCOPE_ALL,) + ms.WARDROBE_SCOPES \
                and self._mod_search.text().strip():
            self._search_timer.start()

    def _search_find_places(self, text: str, scope: str) -> None:
        """Orte neu sammeln und in die Leiste schreiben; ohne *text* keine."""
        src = self._search_source() if text.strip() else None
        self._search_places = self._search_group_places(ms.search(src, text, scope)) if src else []
        self._search_update_hint()

    def _search_group_places(self, treffer: list) -> list[Place]:
        self._search_bodies = _main(self, "_bl_places", default={})
        view = self._mod_list_view
        in_liste = {z.folder_name for z in view.source_model()._rows}
        proxy = view._proxy_model
        # Weitere Filter (Kategorie …) verstecken auch, was zum Text passt
        sichtbar = {proxy.index(r, 0).data(ROLE_FOLDER_NAME) for r in range(proxy.rowCount())} \
            if proxy._filter_cat_ids or proxy._filter_prop_ids or proxy._filter_nexus_cat_ids \
            else in_liste
        zeile = {n: o for o, namen in self._search_translation_names().items() for n in namen}
        pane = view.wardrobe
        im_schrank = set() if pane.isHidden() or pane.bar.collapsed else pane.shown()
        liste_verdeckt = bool(_main(self, "_wm_open_now", default=False))
        haupt = bool(_main(self, "_wm_on", default=False))
        orte: dict[tuple[str, str], Place] = {}
        gesehen = set()
        for hit in treffer:
            # Ein Trenner zählt über seine Mods, ein leerer selbst
            for h in hit.children if hit.children and hit.kind in (
                    ms.KIND_SEPARATOR, ms.KIND_GROUP) else [hit] + hit.children:
                if h.folder in gesehen:
                    continue
                gesehen.add(h.folder)
                if h.group or (haupt and h.profile == WARDROBE_PROFILE):
                    if h.folder in im_schrank:
                        continue
                    art, name = WARDROBE, tr("search.wardrobe")
                elif (name := zeile.get(h.folder, h.folder)) in in_liste:
                    if not liste_verdeckt and name in sichtbar:
                        continue
                    art, name = LIST, tr("search.mod_list")
                else:
                    art, name = PROFILE, self._search_where(h)
                orte.setdefault((art, name), Place(art, name)).hits.append(h)
        return list(orte.values())

    def _search_open_place(self, nr: int) -> None:
        """Klick auf einen Ort: dorthin, zum ersten Treffer."""
        if not 0 <= nr < len(self._search_places):
            return
        ort = self._search_places[nr]
        hit = ort.hits[0]
        if ort.kind == WARDROBE:
            if hit.group:
                self._search_show_wardrobe(hit)
            else:
                _main(self, "_wm_search", hit)
        else:
            if _main(self, "_wm_open_now", default=False):
                self._wm_open(False)        # der offene Schrank deckt die Liste zu
            if ort.kind == PROFILE and not self._search_open_profile(hit.profile):
                return
            if not self._search_reveal(hit):
                Toast(self, tr("search.not_visible", name=hit.label))
        self._search_places_later()
