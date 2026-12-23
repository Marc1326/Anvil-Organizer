"""Hauptfenster: Neben-Instanzen (``core/child_instance.py``).

Eine Neben-Instanz benutzt den Mod-Ordner der Haupt-Instanz mit. In ihr sind
Mods nur Einträge: Löschen nimmt den Eintrag heraus, der Ordner bleibt. Wirklich
gelöscht wird nur in der Haupt-Instanz -- nutzt eine Neben-Instanz die Mod
noch, fragt Anvil vorher nach. Beim Wechsel innerhalb der Familie tauscht Anvil
die Spielstände.
"""

from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from anvil.core import child_instance as CI
from anvil.core import framework_store, mod_owners
from anvil.core.game_process import find_game_process, plugin_watch_target
from anvil.core.mod_list_io import remove_mod_globally, separator_label
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths


class _ChildInstanceMixin:

    # ── Grundlagen ───────────────────────────────────────────────────

    def _ci_current(self) -> str:
        pfad = getattr(self, "_current_instance_path", None)
        return pfad.name if pfad is not None else ""

    def _ci_is_child(self) -> bool:
        name = self._ci_current()
        return bool(name) and CI.is_child(self.instance_manager.load_instance(name))

    def _ci_others(self) -> list[str]:
        """Die anderen Instanzen der Familie (ohne die offene)."""
        name = self._ci_current()
        if not name:
            return []
        return [m for m in CI.family(self.instance_manager, name) if m != name]

    def _ci_scan_filter(self, include_ext: bool):
        """(Zugänge zeigen?, versteckte Ordner) für ``scan_mods_directory``.

        Neben-Instanz: neue Ordner im gemeinsamen Mod-Ordner sind keine Zugänge
        (sie gehören der Haupt-Instanz oder einer anderen Neben-Instanz).
        Haupt-Instanz: Ordner, die nur eine Neben-Instanz kennt, ebenso nicht."""
        name = self._ci_current()
        if not name:
            return include_ext, frozenset()
        if self._ci_is_child():
            return False, frozenset()
        andere = self._ci_others()
        if not andere:
            return include_ext, frozenset()
        im = self.instance_manager
        fremd: set[str] = set()
        for m in andere:
            fremd |= CI.known_mods(CI.paths_of(im, m).profiles)
        return include_ext, frozenset(fremd - CI.known_mods(_active_instance_paths(self).profiles))

    def _ci_known_elsewhere(self, name: str) -> bool:
        """Kennt eine andere Instanz der Familie *name*? Dann bleibt der Ordner."""
        andere = self._ci_others()
        return bool(andere) and bool(CI.users_of(self.instance_manager, [name], andere))

    def _ci_foreign_folder(self, name: str, warn: bool = False) -> bool:
        """Liegt *name* im gemeinsamen Mod-Ordner, gehört aber nur einer anderen
        Instanz der Familie? Dann darf ein Installieren ihn nie ersetzen."""
        andere = self._ci_others()
        if not andere or name in CI.known_mods(_active_instance_paths(self).profiles):
            return False
        if not CI.users_of(self.instance_manager, [name], andere):
            return False
        if warn:
            QMessageBox.information(self, tr("child_instance.foreign_title"),
                                    tr("child_instance.foreign_folder", name=name))
        return True

    # ── Spielstände ──────────────────────────────────────────────────

    def _ci_target_plugin(self, target: str):
        data = self.instance_manager.load_instance(target) or {}
        short = str(data.get("game_short_name", "") or "")
        plugin = self.plugin_loader.get_game(short) if short else None
        if plugin is not None:
            plugin = copy.copy(plugin)     # das Plugin der offenen Instanz nicht umstellen
            spielpfad = str(data.get("game_path", "") or "")
            if spielpfad and Path(spielpfad).is_dir():
                store = str(data.get("detected_store", "") or "")
                plugin.setGamePath(Path(spielpfad), store=store or None)
        return plugin

    def _ci_live_saves(self, target: str) -> Path | None:
        plugin = self._ci_target_plugin(target)
        if plugin is None:
            return None
        live = plugin.gameSavesDirectory()
        if live is None:
            # Noch nie gespeichert: der Ordner fehlt, der Ort steht trotzdem fest
            prefix = plugin.protonPrefix()
            rel = getattr(plugin, "_WIN_SAVES", "")
            if prefix is not None and rel:
                live = prefix / rel
        return live

    def _ci_game_running(self, target: str) -> bool | None:
        """Läuft das Spiel der Ziel-Instanz? None = unbekannt (Abfrage ging nicht).
        Nicht die Anzeige der offenen Instanz -- die kennt beim Start und nach
        einem anderen Spiel das Ziel-Spiel nicht."""
        if self._game_running:
            return True
        pid, sicher = find_game_process(*plugin_watch_target(self._ci_target_plugin(target)))
        if pid is not None:
            return True
        return False if sicher else None

    def _ci_switch_saves(self, target: str) -> bool:
        """Vor jedem Instanzwechsel (auch beim Start). False = Wechsel abbrechen."""
        im = self.instance_manager
        offen = getattr(self, "_current_instance_path", None)
        if offen is not None and offen.name == target:
            return True     # dieselbe Instanz neu laden: nichts zu tauschen
        if not CI.needs_swap(im, target):
            return True
        ok = self._ci_try_swap(target)
        if not ok and getattr(self, "_current_instance_path", None) is None:
            self._status_bar.clear_instance()     # beim Start: sauber „kein Spiel“
        return ok

    def _ci_try_swap(self, target: str) -> bool:
        im = self.instance_manager
        titel = tr("child_instance.saves_title")
        ja, nein = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        laeuft = self._ci_game_running(target)
        if laeuft:
            QMessageBox.warning(self, titel, tr("child_instance.saves_game_running"))
            return False
        if laeuft is None and QMessageBox.question(
                self, titel, tr("child_instance.saves_game_unknown"), ja | nein, nein) != ja:
            return False
        live = self._ci_live_saves(target)
        if live is None:
            if QMessageBox.question(self, titel, tr("child_instance.saves_dir_unknown"),
                                    ja | nein, nein) != ja:
                return False
            self._log_panel.add_log("warning", tr("child_instance.saves_not_swapped"))
            return True
        try:
            vorher = CI.switch_saves(im, target, live)
        except CI.SavesRestoreError as exc:
            QMessageBox.critical(self, titel, tr("child_instance.saves_broken",
                                                 path=str(exc.store), error=str(exc)))
            return False
        except OSError as exc:
            QMessageBox.warning(self, titel, tr("child_instance.saves_failed", error=str(exc)))
            return False
        if vorher:
            self._log_panel.add_log("info", tr("child_instance.saves_swapped",
                                               old=vorher, new=target))
        return True

    # ── Löschen und Umbenennen ───────────────────────────────────────

    def _ci_remove_text(self, names: list[str]) -> str:
        """Text im Löschen-Fenster einer Neben-Instanz."""
        liste = "\n".join(f"  • {separator_label(n)}" for n in names)
        return tr("child_instance.remove_entries", list=liste)

    def _ci_before_delete(self, names: list[str]) -> list[str]:
        """Vor dem Löschen der Mod-Ordner (``_delete_mod_folders``).

        Neben-Instanz: nur die Einträge herausnehmen, nichts löschen -> [].
        Haupt-Instanz: nutzt eine Neben-Instanz die Mods, nachfragen; bei Ja
        auch dort austragen. Gibt zurück, was wirklich gelöscht werden darf."""
        andere = self._ci_others()
        if not andere:
            return names
        im = self.instance_manager
        if self._ci_is_child():
            genutzt = CI.users_of(im, names, andere)
            # Eben hier installiert und sonst unbekannt (Abbrechen bei „Neue
            # Kleidung“): wirklich löschen, sonst bliebe sie als Altlast zurück
            frisch = set(getattr(self, "_ci_fresh", ()) or ())
            mods = _active_instance_paths(self).mods
            # Ein leerer Trenner, den sonst keiner kennt, ist nur hier entstanden: weg damit
            wirklich = [n for n in names if n not in genutzt
                        and (n in frisch or CI.bare_separator(mods / n))]
            nur_eintrag = [n for n in names if n not in wirklich]
            profiles = _active_instance_paths(self).profiles
            for n in nur_eintrag:
                self._group_manager.remove_member(n)
                remove_mod_globally(profiles, n)
            # Kennt sonst niemand die Mod, nimmt die Haupt-Instanz sie (aus) auf
            verwaist = [n for n in nur_eintrag if n not in genutzt]
            if verwaist:
                CI.adopt_off(CI.paths_of(im, andere[0]).profiles, verwaist)
            if wirklich:
                return wirklich     # das Löschen lädt die Liste selbst neu
            self._reload_mod_list()
            self._refresh_profile_counts()
            self._do_redeploy()
            self.statusBar().showMessage(tr("child_instance.removed_entries",
                                            count=len(names)), 5000)
            return []
        genutzt = CI.users_of(im, names, andere)
        if genutzt:
            zeilen = "\n".join(f"  • {separator_label(n)}: {', '.join(wer)}"
                               for n, wer in genutzt.items())
            antwort = QMessageBox.warning(
                self, tr("child_instance.delete_title"),
                tr("child_instance.delete_used", list=zeilen),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if antwort != QMessageBox.StandardButton.Yes:
                return []
            for n, wer in genutzt.items():
                for m in wer:
                    remove_mod_globally(CI.paths_of(im, m).profiles, n)
        return names

    def _ci_framework_uninstall_ok(self, fw_name: str) -> bool:
        """Frameworks liegen in der Ablage der Haupt-Instanz. In der Neben-Instanz:
        nicht deinstallieren (ausschalten geht). In der Haupt-Instanz: warnen,
        wenn eine Neben-Instanz es eingeschaltet hat."""
        andere = self._ci_others()
        if not andere:
            return True
        titel = tr("dialog.uninstall_framework_title")
        if self._ci_is_child():
            QMessageBox.information(self, titel, tr("child_instance.framework_child", name=fw_name))
            return False
        im = self.instance_manager
        wer = [m for m in andere
               if any(n.lower() == fw_name.lower() and an
                      for n, an in framework_store.read_list(im.instances_path() / m))]
        if not wer:
            return True
        antwort = QMessageBox.warning(
            self, titel, tr("child_instance.framework_used", name=fw_name, list=", ".join(wer)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        return antwort == QMessageBox.StandardButton.Yes

    def _ci_renamed(self, old: str, new: str) -> None:
        """Mod-Ordner umbenannt: in den anderen Instanzen der Familie mitziehen."""
        mods = _active_instance_paths(self).mods
        schon = {e.name for e in self._current_mod_entries}   # die offene hat das erledigt
        for m in self._ci_others():
            CI.follow_rename(self.instance_manager, m, old, new, mods, schon)

    # ── Collections ──────────────────────────────────────────────────

    def _ci_collection_mark(self, plan) -> None:
        """Neben-Instanz: Mods der Collection, die mit gleicher Nexus-Datei schon
        im gemeinsamen Mod-Ordner liegen, gelten als vorhanden -- sie werden nicht
        ein zweites Mal geladen. Eingetragen werden sie erst nach dem OK
        (``_ci_collection_take``). Eine andere Fassung derselben Mod bleibt
        unberührt: die Collection lädt ihre eigene in einen neuen Ordner."""
        if not self._ci_is_child():
            return
        paths = _active_instance_paths(self)
        frei = CI.free_nexus_folders(paths.mods, CI.known_mods(paths.profiles))
        for p in plan:
            name = frei.get((p.mod.mod_id, p.mod.file_id)) if p.status == "new" else None
            if name:
                p.status, p.folder, p.known_all = "have", name, [name]

    def _ci_collection_take(self, folders: list[str]) -> None:
        """Nach dem OK: vorhandene Ordner aus dem gemeinsamen Mod-Ordner, die die
        Neben-Instanz noch nicht kennt, eintragen (die Collection schaltet sie an)."""
        if not self._ci_is_child():
            return
        profiles = _active_instance_paths(self).profiles
        bekannt = CI.known_mods(profiles)
        neu = [f for f in folders if f and f not in bekannt]
        if not neu:
            return
        CI.adopt_off(profiles, neu)
        ziel = self._current_profile_path.name if self._current_profile_path else ""
        if self._separation_on() and ziel and ziel != mod_owners.DEFAULT_PROFILE:
            # Gehören dem Zielprofil -- sonst wären sie Default-Mods, in Default aus
            besitzer = mod_owners.load_owners(profiles)
            besitzer.update({n: ziel for n in neu})
            bekannt_alt = mod_owners.load_known(profiles)
            mod_owners.save_owners(profiles, besitzer,
                                   known=None if bekannt_alt is None else bekannt_alt | set(neu))
