"""Kleiderschrank: feste Fächer (Oberteile, Hosen & Röcke …), einsortieren,
umbenennen. Die Regeln stehen in ``core/wardrobe_groups.py``."""

from __future__ import annotations

import copy

from PySide6.QtWidgets import QMenu

from anvil.core import wardrobe as W
from anvil.core import wardrobe_groups as G
from anvil.core import wardrobe_kind as K
from anvil.core.translator import tr
from anvil.core.ui_helpers import get_text_input
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths, _main


class _WardrobeGroupsMixin:

    def _wardrobe_fixed_labels(self) -> dict[str, str]:
        return {k: tr(key) for k, key in K.KIND_KEYS.items()}

    def _wardrobe_kind(self, name: str, settings: dict, cached: str = "") -> str:
        """Art einer Kleidung: die ihres festen Fachs (von Hand gewählt zählt),
        sonst erkannt (*cached*: schon aus der meta.ini gelesen)."""
        art = settings["kinds"].get(settings["mods"].get(name, ""), "")
        if art and art not in (K.OTHER, K.HEAD):
            return art
        return cached or self._wardrobe_detected_kind(name)

    def _wardrobe_detected_kind(self, name: str) -> str:
        """Erkannte Art; ohne Eintrag in der meta.ini (von Hand gesetzt, verlinkter
        Ordner) je Sitzung nur einmal aus .yaml und Name."""
        mod_dir = _active_instance_paths(self).mods / name
        art = W.read_cached_kind(mod_dir)[2]
        if art:
            return art
        if not hasattr(self, "_wr_kinds"):
            self._wr_kinds = {}
        if name not in self._wr_kinds:
            self._wr_kinds[name] = K.detect(mod_dir, name)
        return self._wr_kinds[name]

    def _wardrobe_kinds(self, names) -> dict[str, str]:
        return {n: self._wardrobe_detected_kind(n) for n in names}

    def _wardrobe_resort(self, s: dict) -> bool:
        """Von Anvil Einsortiertes ins Fach seiner genauer erkannten Art
        (nach der Prüfung mit WolvenKit). True: gespeichert."""
        # Während des Spiels nichts ändern -- beim nächsten Neuaufbau
        if not s["auto"] or self._wardrobe_game_running():
            return False
        geaendert = G.ensure_fixed(s, self._wardrobe_fixed_labels())
        bewegt = G.resort(s, self._wardrobe_kinds(s["auto"]))
        if not (bewegt or geaendert):
            return False
        if not W.save_settings(_active_instance_paths(self).profiles, s):
            return False
        for name, _alt, neu in bewegt:
            self._log_panel.add_log("info", tr("wardrobe.sorted_log", name=name, group=neu))
        return True

    # ── Menüs ────────────────────────────────────────────────────────

    def _wardrobe_group_menu(self, menu: QMenu, names: list, current: str | None) -> None:
        """„Automatisch einsortieren“, die Fächer zur Wahl, „Neues Fach …“ --
        legt *names* hinein."""
        menu.addAction(tr("wardrobe.auto_sort")).triggered.connect(
            lambda _c=False: self._wardrobe_put_in(names, None))
        menu.addSeparator()
        s = self._wardrobe_settings()
        for haupt, unter in G.tree(s):
            for gruppe in ([haupt] if s["kinds"].get(haupt) != K.HEAD else []) + unter:
                text = gruppe if gruppe == haupt else f"{haupt} › {gruppe}"
                a = menu.addAction(text)
                a.setCheckable(True)
                a.setChecked(gruppe == current)
                a.triggered.connect(lambda _c=False, g=gruppe: self._wardrobe_put_in(names, g))
        menu.addSeparator()
        menu.addAction(tr("wardrobe.new_group")).triggered.connect(
            lambda _c=False: self._wardrobe_put_in_new_group(names))

    def _wardrobe_group_context(self, gruppe: str, ordner: list, pos) -> None:
        """Rechtsklick auf ein Fach: umbenennen, darunter das gewohnte Menü für
        die ausgewählten Mods."""
        menu = QMenu(self)
        haupt = bool(_main(self, "_wm_on", default=False))
        trenner = self._wardrobe_group_separator(gruppe) if gruppe and haupt else ""
        if gruppe and (trenner or not haupt):
            menu.addAction(tr("wardrobe.rename_group")).triggered.connect(
                lambda _c=False: self._wardrobe_rename_group(gruppe, trenner))
            menu.addSeparator()
        self._wardrobe_context_fill(menu, ordner)
        if ordner and haupt:
            self._wi_menu(menu, ordner)
        if not menu.isEmpty():
            menu.exec(pos)

    def _wardrobe_group_separator(self, gruppe: str) -> str:
        """Haupt-Profil: der Trenner des Fachs im Profil Kleiderschrank ("" = keiner)."""
        from anvil.core import wardrobe_places as P
        from anvil.core.mod_list_io import read_profile_modlist
        profiles_dir = _active_instance_paths(self).profiles
        s = self._wardrobe_settings()
        for name in read_profile_modlist(profiles_dir / P.PROFILE, profiles_dir):
            if P.is_sep(name) and P.group_of(name, s) == gruppe:
                return name
        return ""

    def _wardrobe_rename_group(self, gruppe: str, trenner: str = "") -> None:
        name, ok = get_text_input(self, tr("wardrobe.rename_title"),
                                  tr("wardrobe.rename_prompt"), gruppe)
        if not ok or not name.strip() or name.strip() == gruppe:
            return
        name = name.strip()
        profiles_dir = _active_instance_paths(self).profiles
        s = W.load_settings(profiles_dir)
        vorher = copy.deepcopy(s)
        if not G.rename_group(s, gruppe, name):
            Toast(self, tr("wardrobe.rename_exists", name=name))
            return
        if not W.save_settings(profiles_dir, s):
            Toast(self, tr("toast.shared_save_failed"))
            return
        if trenner and not self._wardrobe_rename_group_separator(trenner, gruppe, name):
            # Ordner ließ sich nicht umbenennen: Fach zurück, sonst passen Liste und Fach nicht
            W.save_settings(profiles_dir, vorher)
            return
        self._log_panel.add_log("info", tr("wardrobe.renamed_log", old=gruppe, new=name))
        self._mod_list_view.wardrobe.rename_state(gruppe, name)
        # Ein eigenes Fach sagt mit seinem Namen den Körper -- neu abgleichen
        self._refresh_shared_view()

    def _wardrobe_rename_group_separator(self, trenner: str, alt: str, neu: str) -> bool:
        """Haupt-Profil: das Fach ist ein Trenner im Profil Kleiderschrank -- sein
        Ordner heißt wie das Fach (ohne „/“), gemerkte Plätze ziehen mit."""
        from anvil.core import wardrobe_places as P
        from anvil.core.subseparators import free_folder
        paths = _active_instance_paths(self)
        endung = next(e for e in ("_subseparator", "_separator") if trenner.endswith(e))
        ordner = free_folder(paths.mods, P.folder_part(neu), endung, ausser=trenner)
        plaetze = P.load(paths.profiles)
        if plaetze is not None:
            P.save(paths.profiles, {m: (neu if g == alt else g) for m, g in plaetze.items()})
        if ordner != trenner and not self._rename_mod_folder_to(
                trenner, ordner, neu, wardrobe_check=False):
            if plaetze is not None:
                P.save(paths.profiles, plaetze)
            return False
        return True
