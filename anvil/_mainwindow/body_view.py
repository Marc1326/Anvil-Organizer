"""Hauptfenster: Ansicht einer Körper-Liste.

Sind die Körper-Listen eingerichtet, zeigt Default nur noch, was in keiner
steht. Ein Klick auf einen Körper-Knopf zeigt nur die Liste dieses Körpers;
dann ist kein Profil gewählt. Offen ist dabei immer Default -- dort liegen die
Mods, und die Listen sind nur eine andere Ansicht darauf.
"""

from __future__ import annotations

from contextlib import contextmanager

from anvil.core import body_lists as L
from anvil.core import shared_mods
from anvil.core.mod_entry import ModEntry
from anvil.core.mod_list_io import read_active_mods
from anvil.core.translator import tr
from anvil.models.mod_list_model import mod_entry_to_row
from anvil.widgets.toast import Toast
from anvil._mainwindow.body_buttons import body_button_label
from anvil._mainwindow.body_lists import BODY_HEAD, REST_HEAD
from anvil._mainwindow.helpers import _main

DEFAULT = shared_mods.DEFAULT_PROFILE


class _BodyViewMixin:
    _bl_view = False        # die Liste zeigt gerade den aktiven Körper
    _bl_full = False        # für Augenblicke alles untereinander (Crash-Helper)
    _bl_all: list | None = None

    # ── Aufbau ───────────────────────────────────────────────────────

    def _bl_stack(self) -> bool:
        """Körper-Liste und Default untereinander? Im Aufbau ohne Körper-Knöpfe
        immer: dort käme man sonst an keine Liste."""
        return self._bl_full or getattr(self, "_body_buttons_head", None) is None

    def _bl_heads_for(self, aktiv: str) -> list:
        return [
            ModEntry(name=aktiv + BODY_HEAD, is_separator=True,
                     display_name=tr("body_lists.head", body=self._body_label(aktiv))),
            ModEntry(name=REST_HEAD, is_separator=True, display_name=DEFAULT)]

    @staticmethod
    def _bl_top(visible: list, names: list[str]) -> list:
        rang = {n: i for i, n in enumerate(names)}
        return sorted((e for e in visible if e.name in rang and not e.is_foreign),
                      key=lambda e: rang[e.name])

    def _bl_stacked(self, visible: list, aktiv: str, lists: dict) -> list:
        """Körper-Liste, darunter der Rest -- so, wie es ins Spiel geht."""
        oben = self._bl_top(visible, lists[aktiv])
        gewaehlt = {id(e) for e in oben}
        koepfe = self._bl_heads_for(aktiv)
        return [koepfe[0], *oben, koepfe[1], *(e for e in visible if id(e) not in gewaehlt)]

    def _bl_away(self, lists: dict | None = None) -> set[str]:
        """Was Default nicht zeigt: jeder Körper, den ein Knopf öffnet, und die
        Mods seiner Liste. Ein zweiter Körper derselben Art hat keinen Knopf --
        er und seine Mods bleiben zu sehen."""
        lists = L.load(self._bl_dir()) if lists is None else lists
        knoepfe = {mod for _p, mod in self._body_buttons_find()[0].values()}
        return knoepfe.union(*(lists.get(b, ()) for b in knoepfe)) - (set(self._bl_bodies()) - knoepfe)

    def _bl_show(self, visible: list, aktiv: str, lists: dict) -> list:
        """Letzter Schritt vor der Anzeige."""
        self._bl_all = visible
        if not aktiv:
            self._bl_view = False
        ganz = self._bl_stack()
        if aktiv and (ganz or self._bl_view):
            self._bl_zone = [e.name for e in self._bl_top(visible, lists[aktiv])]
            self._bl_heads = self._bl_heads_for(aktiv)
            if ganz:
                return self._bl_stacked(visible, aktiv, lists)
            del self._bl_heads[1]       # der andere sagt nur, welche Liste offen ist
            return self._bl_top(visible, lists[aktiv])
        weg = set() if ganz else self._bl_away(lists)
        return [e for e in visible if e.is_foreign or e.name not in weg]

    def _bl_mark_view(self, on: bool) -> None:
        """Mit offener Körper-Liste ist kein Profil gewählt."""
        setzen = getattr(getattr(self, "_profile_bar", None), "set_body_selected", None)
        if setzen is not None:
            setzen(on)

    # ── Alles auf einmal ─────────────────────────────────────────────

    def _bl_all_rows(self) -> list | None:
        """Zeilen für alles, was in Default liegt -- auch, was gerade nicht zu
        sehen ist. None: die Anzeige ist vollständig."""
        if (not self._bl_here() or self._bl_stack() or self._bl_all is None
                or getattr(self, "_main_view", False)):
            return None
        lists = L.load(self._bl_dir())
        aktiv = L.active_body(self._bl_dir(), self._bl_on_now(), lists)
        eintraege = self._bl_stacked(self._bl_all, aktiv, lists) if aktiv else self._bl_all
        return [mod_entry_to_row(e, None, self._group_manager) for e in eintraege]

    @contextmanager
    def _bl_whole(self):
        """Solange stehen Körper-Liste und Default untereinander in der Anzeige:
        Der Crash-Helper schaltet und sortiert über deren Zeilen."""
        if self._bl_stack() or not self._bl_here():
            yield
            return
        self._bl_full = True
        try:
            self._refresh_shared_view()
            yield
        finally:
            self._bl_full = False
            self._refresh_shared_view()

    # ── Öffnen und verlassen ─────────────────────────────────────────

    def _bl_lists_on(self) -> bool:
        """Listen eingerichtet -- egal, welches Profil offen ist."""
        return self._bl_supported() and L.ready(self._bl_dir())

    def _bl_view_on(self) -> bool:
        return self._bl_view and self._bl_here()

    def _bl_leave_view(self) -> bool:
        """Zurück zu Default. True: die Körper-Liste war offen."""
        war = self._bl_view_on()
        self._bl_view = False
        if war:
            self._refresh_shared_view()
            _main(self, "_default_leave")
        return war

    def _bl_open_default(self) -> bool:
        """Default öffnen (Profil und Leiste). False: ging nicht."""
        if not self._body_sleep_on() or getattr(self, "_main_view", False):
            self._profile_bar.set_profiles(self._get_profile_list(), active=DEFAULT)
            self._on_profile_changed(DEFAULT)
        return self._body_sleep_on()

    def _bl_before_click(self, mod: str) -> bool:
        """Klick auf einen Körper-Knopf: seine Liste öffnen. False: kein Wechsel nötig
        oder möglich."""
        if not self._bl_lists_on():
            return True
        spielt = self._wardrobe_game_running()
        if spielt and L.stored_active(self._bl_dir()) != mod:
            Toast(self, tr("body_choice.game_running"))
            return False
        if not self._bl_open_default():
            return False
        self._bl_view = True
        if spielt:
            self._refresh_shared_view()     # nur ansehen
        return not spielt

    def _bl_click_failed(self, vorher: bool) -> None:
        if self._bl_view != vorher:
            self._bl_view = vorher
            self._refresh_shared_view()

    def _bl_reveal(self, name: str) -> bool:
        """Ansicht öffnen, in der die Mod steht. True: geht nicht, Hinweis kam schon."""
        if not self._bl_here() or self._bl_stack() or getattr(self, "_main_view", False):
            return False
        lists = L.load(self._bl_dir())
        aktiv = L.active_body(self._bl_dir(), self._bl_on_now(), lists)
        if name in lists.get(aktiv, ()):
            if not self._bl_view:
                self._bl_view = True
                self._refresh_shared_view()
            return False
        if name in self._bl_away(lists):
            wo = [b for b, names in lists.items() if name in names] or [name]
            Toast(self, tr("body_lists.in_list", name=self._body_label(name),
                           bodies=", ".join(self._body_label(b) for b in wo)))
            return True
        self._bl_leave_view()
        return False

    def _bl_names(self) -> set[str]:
        return {e.name for e in self._current_mod_entries}

    def _bl_install_place(self, row: int | None) -> tuple[str, str] | None:
        """Installiert wird in die offene Körper-Liste: (Körper, Mod, vor die Neues
        kommt; "" = ans Ende). None: keine Körper-Liste offen."""
        if not self._bl_view_on() or self._bl_stack():
            return None
        body = L.active_body(self._bl_dir(), self._bl_on_now())
        rows = self._mod_list_view.source_model()._rows
        vor = rows[row].folder_name if row is not None and 0 <= row < len(rows) else ""
        return (body, vor) if body else None

    def _bl_after_install(self, vorher: set[str], place: tuple[str, str] | None = None) -> None:
        """Neues in die Körper-Liste, in die es gelegt wurde. Ohne *place*
        (Collection, Update) liegt es in Default: dort zeigen."""
        if not self._bl_view:
            return
        if place is None or not self._bl_here():
            if self._bl_names() - vorher:
                self._bl_leave_view()
            return
        body, vor = place
        neu = [e.name for e in self._current_mod_entries
               if e.name not in vorher and not e.name.endswith("separator")]
        drin = self._bl_allowed(neu)
        if drin and not self._bl_add(drin, body, vor):
            return
        lists = L.load(self._bl_dir())
        # Eine Übersetzung geht mit ihrem Original, wo immer das steht
        nur = [n for n in drin if n in lists.get(body, ())] if len(lists) > 1 else []
        # Ersetzt oder zusammengeführt: behält ihren Platz. Nur, was der Knopf auch nimmt
        alt = [n for n in dict.fromkeys(self._installed_now)
               if n in vorher and n not in lists.get(body, ()) and n not in self._translation_pairs()]
        geht = set(self._bl_allowed(alt)) | (L.members(lists) - set(lists))
        alt = [n for n in alt if n in geht]
        texte = [tr(f"body_lists.{key}", body=self._body_label(body),
                    names=", ".join(self._body_label(n) for n in teil[:3]))
                 for key, teil in (("only_here", nur), ("stays", alt),
                                   ("not_here", [n for n in neu if n not in drin])) if teil]
        if texte:
            Toast(self, "\n".join(texte))
        _main(self, "_default_heal")

    def _bl_short_names(self) -> dict[str, str]:
        """Körper-Mod -> Name auf dem Knopf, in der Reihenfolge der Knöpfe."""
        gefunden = self._body_buttons_find()[0]
        return {gefunden[t][1]: body_button_label(t) for t in self._body_buttons_order(list(gefunden))}

    def _bl_places(self) -> dict[str, tuple[list[str], bool | None]]:
        """Für die Suche: Mod -> (Körper, bei denen sie steht, an/aus). None: bei
        einem an, beim anderen aus. Leer, wo Default alles selbst zeigt."""
        if not self._bl_lists_on() or self._bl_stack():
            return {}
        lists = L.load(self._bl_dir())
        jetzt = read_active_mods(self._bl_dir() / DEFAULT)
        aktiv = L.active_body(self._bl_dir(), jetzt, lists)
        kurz = self._bl_short_names()
        stand = {b: jetzt if b == aktiv else L.load_on(self._bl_dir(), b) for b in kurz}
        out = {}
        for name in self._bl_away(lists):
            if name in kurz:        # der Körper selbst: an ist nur einer
                out[name] = ([kurz[name]], name in jetzt)
                continue
            wo = [b for b in kurz if name in lists.get(b, ())]
            an = {name in stand[b] for b in wo}
            out[name] = ([kurz[b] for b in wo], an.pop() if len(an) == 1 else None)
        return out

    # ── Zahlen ───────────────────────────────────────────────────────

    def _bl_not_counted(self, profil: str) -> set[str]:
        """Zählt in Default nicht mit, weil es in den Körper-Listen steht."""
        if profil != DEFAULT or not self._bl_lists_on() or self._bl_stack():
            return set()
        return self._bl_away()

    def _bl_hidden_updates(self) -> int:
        """Mods mit Update, die gerade nur in einer anderen Ansicht stehen."""
        if not self._bl_here() or self._bl_all is None or getattr(self, "_main_view", False):
            return 0
        da = {r.folder_name for r in self._mod_list_view.source_model()._rows}
        return sum(1 for e in self._bl_all if e.name not in da and not e.is_separator
                   and mod_entry_to_row(e).update_info)

    # ── Auf einen Körper-Knopf ziehen ────────────────────────────────

    def _bl_dropped(self, tag: str, rows: list[int]) -> None:
        """Mods aus der Liste auf einen Körper-Knopf gelegt: in seine Liste."""
        ort = self._body_buttons_find()[0].get(tag)
        if ort is None or not self._bl_here():
            return
        body = ort[1]
        zeilen = self._mod_list_view.source_model()._rows
        gruppen = {zeilen[r].group_name for r in rows
                   if 0 <= r < len(zeilen) and zeilen[r].is_group_head and zeilen[r].group_name}
        namen = [z.folder_name for i, z in enumerate(zeilen)
                 if i in set(rows) or (z.group_name and z.group_name in gruppen)]
        lists = L.load(self._bl_dir())
        drin = L.members(lists) - set(lists)
        erlaubt = set(self._bl_allowed(namen)) | drin
        falsch = [n for n in namen if n not in erlaubt and n != body]
        neu = [n for n in namen if n in erlaubt and n not in lists.get(body, ())]
        texte = []
        if neu and self._bl_add(neu, body):
            nur = [n for n in neu if n not in drin]
            auch = [n for n in neu if n in drin]
            for key, teil in (("only_here", nur), ("added", auch)):
                if teil:
                    texte.append(tr(f"body_lists.{key}", body=self._body_label(body),
                                    names=", ".join(self._body_label(n) for n in teil[:3])))
        if falsch:
            texte.append(tr("body_lists.not_here",
                            names=", ".join(self._body_label(n) for n in falsch[:3])))
        if texte:
            Toast(self, "\n".join(texte))
