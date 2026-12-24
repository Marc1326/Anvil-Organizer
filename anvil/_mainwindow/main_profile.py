"""Hauptfenster: Haupt-Profil.

Gespielt wird immer das Haupt-Profil: Default zuerst, dann die fürs Spiel
aktivierten Profile nach ihrer Reihenfolge in der Leiste (``core/main_profile``).
Es gilt bei getrennten Profilen; die Kopplung von Default entfällt dann.
"""

from __future__ import annotations

from anvil.core import main_profile
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.coupling import COUPLING_KEY
from anvil._mainwindow.helpers import _active_instance_paths, _main


class _MainProfileMixin:
    _main_view = False      # Liste zeigt gerade das Haupt-Profil

    def _main_on(self) -> bool:
        """Nur bei getrennten Profilen und nur für Spiele ohne plugins.txt mit
        Körper-Profilen (heute Cyberpunk) – plugins.txt kennt kein Haupt-Profil."""
        plugin = getattr(self, "_current_plugin", None)
        if plugin is None or not getattr(plugin, "GameModsInSeveralProfiles", False):
            return False
        hat_plugins = getattr(plugin, "has_plugins_txt", None)
        if callable(hat_plugins) and hat_plugins():
            return False
        if not self._separation_on():
            return False
        # Abschaltbar je Instanz (use_main_profile=false): dann gilt die alte Kopplung
        daten = self.instance_manager.load_instance(self._current_instance_path.name) or {}
        if str(daten.get("use_main_profile", "true")).lower() in ("false", "0"):
            main_profile.pause(self._main_profiles_dir())
            return False
        return True

    def _main_wardrobe_last(self, names: list[str]) -> list[str]:
        """Mit Haupt-Profil steht der Kleiderschrank fest unten, sonst nicht."""
        return main_profile.wardrobe_last(names) if self._main_on() else list(names)

    def _main_profiles_dir(self):
        return _active_instance_paths(self).profiles

    def _main_active(self) -> list[str]:
        """Aktivierte Profile; beim ersten Mal Default + das bisher gekoppelte."""
        if not self._main_on():
            return []
        _name, data = self._coupling_data()
        start = [main_profile.DEFAULT_PROFILE,
                 str(data.get(COUPLING_KEY, "") or "").strip()]
        return main_profile.ensure_active(self._main_profiles_dir(), start)

    def _main_rebuild(self) -> None:
        """Haupt-Profil neu schreiben – vor jedem Ausrollen."""
        if not self._main_on():
            return
        dirs = self._main_profiles_dir()
        self._main_active()
        main_profile.rebuild(dirs)
        cards = getattr(self, "_profile_bar", None)
        if cards is not None and hasattr(cards, "set_game_profiles"):
            cards.set_game_profiles(main_profile.load_active(dirs) or [],
                                    len(main_profile.read_main(dirs)[1]))

    def _main_refresh_ui(self) -> None:
        """Schalter an den Karten nachziehen (Profil-Leiste neu gebaut)."""
        cards = getattr(self, "_profile_bar", None)
        if cards is None or not hasattr(cards, "set_main_available"):
            return
        on = self._main_on()
        cards.set_main_available(on)
        if on:
            self._main_rebuild()

    def _on_game_profile_toggled(self, profil: str, an: bool) -> None:
        """Schalter „Im Spiel“ an einer Profil-Karte."""
        if not self._main_on():
            return
        if self._refuse_while_game_runs(tr("main_profile.title")):
            self._main_refresh_ui()
            return
        if (self._current_profile_path is not None
                and self._current_profile_path.name == profil):
            # Offenes Profil: erst den Stand im Speicher sichern
            self._write_current_modlist()
        main_profile.set_profile_active(self._main_profiles_dir(), profil, an)
        print(f"[MAIN] {profil}: {'in game' if an else 'out of game'}", flush=True)
        self._main_rebuild()
        if getattr(self, "_main_view", False):
            self._reload_mod_list()
        Toast(self, tr("main_profile.toggled_on" if an else "main_profile.toggled_off",
                       name=profil))
        self._schedule_redeploy()

    # ── Ansicht ──────────────────────────────────────────────────────

    def _on_main_view_requested(self) -> None:
        """Karte „Haupt-Profil“: Liste zeigt, was ins Spiel geht – nur ansehen."""
        if not self._main_on() or self._current_profile_path is None:
            return
        if not getattr(self, "_main_view", False):
            self._write_current_modlist()
        self._main_view, self._bl_view = True, False
        self._main_rebuild()
        self._reload_mod_list()

    @staticmethod
    def _main_profile_label(name: str) -> str:
        """Der Kleiderschrank heißt auf der Platte deutsch, gezeigt wird er übersetzt."""
        return tr("wardrobe.title") if name == main_profile.WARDROBE_PROFILE else name

    def _main_leave_view(self) -> None:
        self._main_view = self._bl_view = False

    def _main_close_view(self) -> None:
        """Vor dem Schalten: vom Haupt-Profil zurück zur Liste des offenen Profils."""
        if self._main_view:
            self._main_leave_view()
            self._main_set_read_only(False)
            self._refresh_shared_view()
            _main(self, "_wp_buttons_refresh")

    def _main_open_rows(self) -> list[dict] | None:
        """In der Ansicht „Haupt-Profil“: alle Mods des offenen Profils mit An/Aus.
        Die Zeilen zeigen dort nur Eingeschaltetes. None: Ansicht nicht offen."""
        if not self._main_view:
            return None
        fremd = getattr(self, "_owner_hidden", set())
        return [{"name": e.name, "enabled": bool(e.enabled), "shared": False}
                for e in self._current_mod_entries
                if not e.name.endswith("separator") and e.name not in fremd]

    def _main_view_entries(self) -> list:
        """Einträge fürs Haupt-Profil: je Profil ein Trenner mit seinem Namen."""
        from anvil.core.mod_entry import ModEntry

        nach_name = {e.name: e for e in self._current_mod_entries}
        dirs = self._main_profiles_dir()
        out = []
        for block in main_profile.compute(dirs):
            kopf = ModEntry(name=f"{block.body or block.profile}{main_profile.HEAD_SUFFIX}",
                            enabled=True, is_separator=True,
                            display_name=tr("body_lists.head", body=self._body_label(block.body))
                            if block.body else self._main_profile_label(block.profile))
            out.append(kopf)
            for name in block.names:
                e = nach_name.get(name)
                if e is None:
                    if name.endswith("separator"):
                        continue
                    e = ModEntry(name=name, enabled=True)
                else:
                    e = _copy_entry(e)
                    e.enabled = True
                out.append(e)
        for platz, e in enumerate(out):
            e.priority = platz
        return out

    def _main_show_view(self) -> None:
        from anvil.models.mod_list_model import mod_entry_to_row

        eintraege = self._main_view_entries()
        rows = [mod_entry_to_row(e, None, self._group_manager) for e in eintraege]
        self._mod_list_view.source_model().set_mods(rows)
        self._mod_list_view._proxy_model.set_mod_entries(eintraege)
        _main(self, "_bl_mark_view", False)
        self._main_set_read_only(True)
        _main(self, "_wp_buttons_refresh")
        self._search_reset()
        self._mod_list_view._tree._apply_separator_filter()

    def _main_set_read_only(self, an: bool) -> None:
        tree = self._mod_list_view._tree
        tree.setDragEnabled(not an)
        tree.setAcceptDrops(not an)
        cards = getattr(self, "_profile_bar", None)
        if cards is not None and hasattr(cards, "set_main_selected"):
            cards.set_main_selected(an)

    def _main_view_blocked(self) -> bool:
        """Im Haupt-Profil ändert man nichts."""
        if getattr(self, "_main_view", False):
            Toast(self, tr("main_profile.read_only"))
            return True
        return False


def _copy_entry(e):
    import copy
    return copy.copy(e)
