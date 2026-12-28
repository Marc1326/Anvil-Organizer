"""Hauptfenster: Default als normales Profil (``core/default_profile.py``).

Gilt im Modus „Mehrere Profile im Spiel“ und „Normal“. Bei „Getrennte Profile“
bleibt Default die Sammlung, aus der geteilt wird; BG3 bleibt, wie es ist.
"""

from __future__ import annotations

import shutil

from PySide6.QtWidgets import QInputDialog, QMessageBox

from anvil.core import body_lists
from anvil.core import default_profile as D
from anvil.core import main_profile, mod_owners, shared_mods, wardrobe
from anvil.core.mod_list_io import write_active_mods
from anvil.core.profile_name import is_valid_profile_name, safe_profile_directory
from anvil.core.profile_settings import SETTINGS_DIR, rename_owner
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths, _main

# Was in Modus „Normal“ zum Profil gehört und beim Umbenennen mitkommt
_PROFILE_FILES = ("plugins.txt", "groups.json", "ui_state.json", "translations_resting.json")


class _DefaultNormalMixin:

    def _default_normal(self) -> bool:
        """Lässt sich Default wie jedes andere Profil behandeln?"""
        if (getattr(self, "_current_instance_path", None) is None
                or getattr(self, "_current_plugin", None) is None
                or getattr(self, "_bg3_installer", None) is not None):
            return False
        profiles = _active_instance_paths(self).profiles
        if _main(self, "_main_on", default=False):
            # Ohne Körper-Knöpfe (gewohnter Aufbau) steht die Körper-Liste nur in Default
            return not (body_lists.ready(profiles)
                        and getattr(self, "_body_buttons_head", None) is None)
        return not mod_owners.separation_enabled(
            self.instance_manager.load_instance(self._current_instance_path.name))

    def _default_hidden(self) -> bool:
        if not getattr(self, "_current_instance_path", None):
            return False
        return D.is_hidden(_active_instance_paths(self).profiles) and self._default_normal()

    def _default_keep(self) -> set[str]:
        """Bleibt im Ordner Default: Körper und Frameworks."""
        return self._owner_keep() | set(
            self._body_names_in(D.own_mods(_active_instance_paths(self).profiles)))

    # ── Laden ────────────────────────────────────────────────────────

    def _default_place(self) -> None:
        """Beim Laden: bisher gewann Default immer -- es steht also oben."""
        if not _main(self, "_main_on", default=False) or not self._default_normal():
            return
        try:
            D.place(_active_instance_paths(self).profiles)
        except OSError as exc:
            print(f"[DEFAULT] {exc}", flush=True)

    def _default_heal(self) -> bool:
        """Liegen wieder eigene Mods in Default, muss man sie auch sehen."""
        da = self._default_show_again()
        if da:
            self._default_refresh_bar()
        return da

    def _default_show_again(self) -> bool:
        if not self._default_hidden() or not _main(self, "_main_on", default=False):
            return False
        profiles = _active_instance_paths(self).profiles
        if not D.returned(profiles) or not D.returned(profiles, self._default_keep()):
            return False
        try:
            D.show(profiles)
        except OSError as exc:
            print(f"[DEFAULT] {exc}", flush=True)
            return False
        print("[DEFAULT] visible again: it has own mods", flush=True)
        return True

    def _default_refresh_bar(self) -> None:
        pfad = self._current_profile_path
        self._profile_bar.set_profiles(self._get_profile_list(),
                                       active=pfad.name if pfad is not None else "")
        self._refresh_coupling_ui()

    def _default_leave(self) -> None:
        """Default ist offen, aber versteckt (Körper-Liste verlassen): in ein
        Profil gehen, das man sieht."""
        if (self._default_heal() or not self._default_hidden()
                or self._current_profile_path is None
                or self._current_profile_path.name != D.DEFAULT):
            return
        liste = self._get_profile_list()
        ziel = next((p for p in liste if p != main_profile.WARDROBE_PROFILE), "")
        if ziel:
            self._profile_bar.set_profiles(liste, active=ziel)
            self._on_profile_changed(ziel)

    # ── Umbenennen und löschen ───────────────────────────────────────

    def _default_refuse(self, titel: str) -> bool:
        """Geht es gerade nicht? Sagt, warum."""
        profiles = _active_instance_paths(self).profiles
        if self._refuse_while_game_runs(titel):
            return True
        if D.shares(profiles) and not _main(self, "_main_on", default=False):
            QMessageBox.information(self, titel, tr("default_profile.shares"))
            return True
        if (_main(self, "_main_on", default=False) and not body_lists.ready(profiles)
                and self._body_names_in(D.own_mods(profiles))):
            QMessageBox.information(self, titel, tr("default_profile.needs_lists"))
            return True
        return False

    def _default_backup(self, titel: str) -> bool:
        fehler = self._wardrobe_backup()
        if fehler:
            QMessageBox.warning(self, titel, tr("default_profile.failed", error=fehler))
        return not fehler

    def _default_save_open(self) -> None:
        """Der Stand im Speicher muss auf der Platte sein, bevor er umzieht."""
        if getattr(self, "_main_view", False):
            self._main_leave_view()
        elif self._current_profile_path is not None:
            self._write_current_modlist()
        self._bl_view = False

    def _default_rename(self, neu: str) -> bool:
        """Default bekommt einen anderen Namen: ein neues Profil übernimmt alles."""
        titel = tr("profile.rename")
        profiles = _active_instance_paths(self).profiles
        ziel = None
        if is_valid_profile_name(neu) and self._default_normal():
            try:
                ziel = safe_profile_directory(self._current_instance_path, neu,
                                              profiles_root=profiles)
            except ValueError:
                ziel = None
        if ziel is None or ziel.exists() or self._default_refuse(titel):
            self._default_refresh_bar()
            return False
        if not self._default_backup(titel):
            self._default_refresh_bar()
            return False
        self._default_save_open()
        mehrere = _main(self, "_main_on", default=False)
        offen = self._current_profile_path.name
        try:
            ziel.mkdir(parents=True)
            self._default_forget_name(profiles, neu)
            for name in _PROFILE_FILES:
                if (profiles / D.DEFAULT / name).is_file():
                    shutil.copy2(profiles / D.DEFAULT / name, ziel / name)
            if mehrere:
                D.settle_shares(profiles)
                D.hand_over(profiles, neu, self._default_keep(), rename=True)
            else:
                D.copy_normal(profiles, neu)
                if (profiles / D.DEFAULT / SETTINGS_DIR).is_dir():
                    shutil.copytree(profiles / D.DEFAULT / SETTINGS_DIR, ziel / SETTINGS_DIR,
                                    dirs_exist_ok=True)
                rename_owner(self._profile_settings_files(), profiles / D.DEFAULT, ziel)
                leiste = main_profile.profile_order(profiles)
                D.write_order(profiles, [neu if p == D.DEFAULT else p for p in leiste if p != neu])
                D.leave_normal(profiles, neu, self._default_keep())
        except OSError as exc:
            QMessageBox.warning(self, titel, tr("default_profile.failed", error=str(exc)))
            self._default_after(offen)
            return False
        self._crash_help_profile_renamed(D.DEFAULT, neu)
        self._default_after(neu if offen == D.DEFAULT else offen)
        Toast(self, tr("toast.profile_renamed", old=D.DEFAULT, new=neu))
        return True

    @staticmethod
    def _default_forget_name(profiles, name: str) -> None:
        """Ein früheres Profil gleichen Namens vererbt nichts."""
        shared_mods.remove_profile(profiles, name)
        wardrobe.remove_profile(profiles, name)
        mod_owners.remove_profile(profiles, name)
        main_profile.remove_profile(profiles, name)

    def _default_delete(self) -> bool:
        """Default löschen: seine Mods gehen in ein Profil, das man wählt."""
        titel = tr("profile.delete")
        profiles = _active_instance_paths(self).profiles
        andere = [p for p in self._get_profile_list()
                  if p not in (D.DEFAULT, main_profile.WARDROBE_PROFILE)]
        if not self._default_normal() or not andere or self._default_refuse(titel):
            return False
        mehrere = _main(self, "_main_on", default=False)
        self._default_save_open()
        bleibt = self._default_keep()
        mods = [n for n in D.own_mods(profiles) if n not in bleibt] if mehrere else []
        ziel = ""
        if mods:
            ziel, ok = QInputDialog.getItem(
                self, titel, tr("default_profile.where", count=len(mods)), andere, 0, False)
            if not ok or ziel not in andere:
                self._reload_mod_list()
                return False
        if not self._default_backup(titel):
            self._reload_mod_list()
            return False
        offen = self._current_profile_path.name
        try:
            if mehrere:
                D.settle_shares(profiles)
            if mods:
                D.hand_over(profiles, ziel, bleibt, rename=False)
            else:
                if mehrere:
                    main_profile.remove_profile(profiles, D.DEFAULT)
                D.write_order(profiles, [p for p in main_profile.profile_order(profiles)
                                         if p != D.DEFAULT])
                if mehrere:
                    D.hide(profiles, bleibt)
                else:
                    D.leave_normal(profiles, andere[0], bleibt)
        except OSError as exc:
            QMessageBox.warning(self, titel, tr("default_profile.failed", error=str(exc)))
            self._default_after(offen)
            return False
        self._default_after((ziel or andere[0]) if offen == D.DEFAULT else offen)
        Toast(self, tr("default_profile.deleted", count=len(mods), profile=ziel) if mods
              else tr("toast.profile_deleted", name=D.DEFAULT))
        return True

    def _default_create(self) -> None:
        """Neues Profil namens „Default“: das versteckte kommt zurück."""
        profiles = _active_instance_paths(self).profiles
        try:
            D.show(profiles)
            if not _main(self, "_main_on", default=False):
                write_active_mods(profiles / D.DEFAULT, set())   # wie jedes neue Profil: alles aus
        except OSError as exc:
            self._profile_creation_failed(D.DEFAULT, str(exc))
            return
        self._default_after(D.DEFAULT)
        Toast(self, tr("toast.profile_created", name=D.DEFAULT))

    def _default_after(self, profil: str) -> None:
        self._profile_bar.set_profiles(self._get_profile_list(), active=profil)
        # Nicht noch einmal den alten Stand aus dem Speicher ins alte Profil schreiben
        self._current_profile_path = None
        self._on_profile_changed(profil)
        self._refresh_coupling_ui()
        self._refresh_profile_counts()
        self._schedule_redeploy()
