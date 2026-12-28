"""Hauptfenster: Profil-Gruppen (``core/profile_groups.py``).

Knopf „Profile wechseln“ über der Profil-Leiste, die Liste der Gruppen und der
Wechsel. Die Mod-Dateien benutzen alle Gruppen gemeinsam: Löschen, Umbenennen
und Installieren nehmen deshalb Rücksicht auf die nicht geladenen Gruppen.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from anvil.core import framework_store, mod_owners, profile_mode, profile_settings
from anvil.core import profile_groups as PG
from anvil.core.game_process import find_game_process, plugin_watch_target
from anvil.core.mod_list_io import remove_mod_globally, separator_label
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths


class _ProfileGroupsMixin:

    # ── Grundlagen ───────────────────────────────────────────────────

    def _pg_data(self) -> tuple[Path | None, dict]:
        """(Instanz-Ordner, Instanz-Daten); (None, {}) ohne Spiel und bei BG3."""
        pfad = getattr(self, "_current_instance_path", None)
        if pfad is None:
            return None, {}
        idata = self.instance_manager.load_instance(pfad.name) or {}
        if not idata or str(idata.get("game_short_name", "")) == "baldursgate3":
            return None, {}
        return pfad, idata

    def _pg_others(self) -> tuple[Path | None, dict, list]:
        pfad, idata = self._pg_data()
        if pfad is None:
            return None, {}, []
        return pfad, idata, PG.others(pfad, idata)

    def _pg_title(self, gruppe) -> str:
        return gruppe.name or tr("profile_groups.main_name")

    def _pg_titles(self, gruppen) -> str:
        return ", ".join(self._pg_title(g) for g in gruppen)

    def _pg_not_first(self) -> bool:
        pfad, idata = self._pg_data()
        return pfad is not None and PG.current(idata) != PG.MAIN

    def _pg_scan_filter(self, include_ext: bool):
        """(Zugänge zeigen?, versteckte Ordner) für ``scan_mods_directory``:
        was nur andere Gruppen kennen, ist hier keine neue Mod."""
        pfad, idata = self._pg_data()
        if pfad is None:
            return include_ext, frozenset()
        try:
            return include_ext, frozenset(PG.foreign_mods(pfad, idata))
        except (OSError, ValueError) as exc:
            # Liste der Gruppen unlesbar: dann gar keine Zugänge aufnehmen --
            # sonst gingen die Mods der anderen Gruppen hier eingeschaltet auf
            print(f"profile_groups: {exc}", file=sys.stderr)
            return False, frozenset()

    # ── Leiste über den Profilen ─────────────────────────────────────

    def _pg_build_row(self, compact: bool = False) -> QWidget:
        """Name + Knopf. *compact*: nur der Knopf, mit dem Namen darauf (alter
        Aufbau -- dort ist über der Profil-Leiste keine Zeile frei)."""
        self._pg_compact = compact
        zeile = self._pg_row = QWidget()
        zeile.setObjectName("panelBoxHead")     # durchsichtig wie die Kopfzeilen
        lay = QHBoxLayout(zeile)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self._pg_label = QLabel("")
        self._pg_label.setTextFormat(Qt.TextFormat.PlainText)
        # Ein langer Name darf die Leiste nicht breiter drücken
        self._pg_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._pg_btn = QPushButton(tr("profile_groups.button"))
        self._pg_btn.setObjectName("sideSettingsBtn")
        self._pg_btn.setToolTip(tr("profile_groups.button_tip"))
        self._pg_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pg_btn.clicked.connect(lambda _checked=False: self._pg_open())
        if compact:
            lay.setContentsMargins(6, 0, 0, 0)
            self._pg_label.setParent(zeile)
            self._pg_label.hide()
        else:
            lay.addWidget(self._pg_label, 1)
        lay.addWidget(self._pg_btn)
        zeile.setVisible(False)
        return zeile

    def _pg_refresh(self) -> None:
        if getattr(self, "_pg_row", None) is None:
            return
        pfad, idata = self._pg_data()
        self._pg_row.setVisible(pfad is not None)
        if pfad is None:
            return
        try:
            g = PG.find(PG.groups(pfad), PG.current(idata))
            name = self._pg_title(g) if g is not None else "?"
        except (OSError, ValueError):
            name = "?"
        self._pg_label.setText(name)
        self._pg_label.setToolTip(name)
        if self._pg_compact:
            kurz = name if len(name) <= 20 else name[:19] + "…"
            self._pg_btn.setText(kurz.replace("&", "&&") + " ▾")
            self._pg_btn.setToolTip(f"{tr('profile_groups.button')}: {name}")

    def _pg_after_load(self) -> None:
        """Nach jedem Laden: Name zeigen, einen abgebrochenen Tausch zu Ende bringen."""
        self._pg_refresh()
        pfad, _idata = self._pg_data()
        if pfad is None or not PG.swap_pending(pfad):
            return
        titel = tr("profile_groups.saves_title")
        if self._pg_game_running() is not False:
            QMessageBox.warning(self, titel, tr("profile_groups.recover_later"))
            return
        try:
            gespielt = PG.recover(self.instance_manager, pfad.name, self._pg_live_saves())
            self._log_panel.add_log("info", tr("profile_groups.recovered"))
            if gespielt is not None:
                QMessageBox.warning(self, titel, tr("profile_groups.recovered_played",
                                                    path=str(gespielt)))
        except PG.SavesRestoreError as exc:
            QMessageBox.critical(self, titel, tr("profile_groups.saves_broken",
                                                 path=str(exc.store), error=str(exc)))
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, titel, tr("profile_groups.recover_failed", error=str(exc)))

    def _pg_played(self) -> None:
        pfad, idata = self._pg_data()
        if pfad is None:
            return
        try:
            PG.played(pfad, idata)
        except (OSError, ValueError) as exc:
            print(f"profile_groups: {exc}", file=sys.stderr)

    # ── Liste, neue Gruppe, umbenennen, löschen ──────────────────────

    def _pg_rows(self) -> list[dict]:
        """Zeilen für das Fenster „Profile wechseln“."""
        pfad, idata = self._pg_data()
        if pfad is None:
            return []
        zeilen = []
        for g in PG.groups(pfad):
            try:
                ordner = [d for d in PG.paths(pfad, idata, g).profiles.iterdir()
                          if d.is_dir() and not d.name.startswith(".")]
            except (OSError, ValueError):
                ordner = []
            zeilen.append({"id": g.id, "name": self._pg_title(g),
                           "mode": PG.mode_of(idata, g), "profiles": len(ordner),
                           "last_played": g.last_played,
                           "current": g.id == PG.current(idata), "first": g.id == PG.MAIN})
        return zeilen

    def _pg_open(self) -> None:
        from anvil.dialogs.profile_groups_dialog import ProfileGroupsDialog
        pfad, _idata = self._pg_data()
        if pfad is None:
            return
        try:
            self._pg_rows()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("profile_groups.title"),
                                tr("profile_groups.state_broken", error=str(exc)))
            return
        dlg = ProfileGroupsDialog(self, self._pg_rows, new=self._pg_new,
                                  rename=self._pg_rename, delete=self._pg_delete)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.chosen():
            self._pg_switch(dlg.chosen())

    def _pg_new(self) -> str:
        """Fenster „Neue Gruppe“. Gibt die id zurück, "" bei Abbruch oder Fehler."""
        from anvil.dialogs.profile_groups_dialog import NewGroupDialog
        pfad, idata = self._pg_data()
        if pfad is None:
            return ""
        zeilen = self._pg_rows()
        dlg = NewGroupDialog(self, {z["name"] for z in zeilen}, PG.mode_of(idata, PG.Group(
            PG.current(idata))), profile_mode.multi_profiles_supported(self._current_plugin))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return ""
        titel = tr("profile_groups.new_title")
        live = None
        if dlg.copy_saves():
            if self._pg_game_running() is not False:
                QMessageBox.warning(self, titel, tr("profile_groups.game_running"))
                return ""
            live = self._pg_live_saves()
            if live is None:
                QMessageBox.warning(self, titel, tr("profile_groups.saves_copy_unknown"))
                return ""
        if dlg.copy():
            # Die Kopie soll den Stand auf dem Bildschirm haben
            if self._current_mod_entries:
                self._write_current_modlist()
            if profile_settings.local_inis_enabled(idata):
                self._pg_claim_settings()
                profile_settings.save_to_owner(self._profile_settings_files())
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            return PG.create(self.instance_manager, pfad.name, dlg.name(), copy=dlg.copy(),
                             mode=dlg.mode(), main_title=tr("profile_groups.main_name"), live=live)
        except (OSError, ValueError) as exc:
            fehler = str(exc)
        finally:
            QApplication.restoreOverrideCursor()
        QMessageBox.warning(self, titel, tr("profile_groups.create_failed", error=fehler))
        return ""

    def _pg_rename(self, gid: str, name: str) -> bool:
        pfad, _idata = self._pg_data()
        if pfad is None:
            return False
        try:
            PG.rename(pfad, gid, name)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("profile_groups.title"),
                                tr("profile_groups.rename_failed", error=str(exc)))
            return False
        self._pg_refresh()
        return True

    def _pg_delete(self, gid: str) -> bool:
        pfad, _idata = self._pg_data()
        if pfad is None:
            return False
        try:
            ziel = PG.delete(self.instance_manager, pfad.name, gid)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("profile_groups.delete_title"),
                                tr("profile_groups.delete_failed", error=str(exc)))
            return False
        self._log_panel.add_log("info", tr("profile_groups.deleted", path=str(ziel)))
        # Mods, die nur sie kannte, stehen jetzt (aus) in der geladenen Gruppe:
        # vor dem nächsten Speichern einlesen
        self._reload_mod_list()
        return True

    def _pg_claim_settings(self) -> None:
        profil = self._deploy_profile_path(self._current_profile_path)
        if profil is None:
            return
        try:
            profile_settings.claim(self._profile_settings_files(), profil)
        except OSError as exc:
            print(f"profile_groups: {exc}", file=sys.stderr)

    # ── Wechseln ─────────────────────────────────────────────────────

    def _pg_live_saves(self) -> Path | None:
        plugin = self._current_plugin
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

    def _pg_game_running(self) -> bool | None:
        """Läuft das Spiel? None = unbekannt (Abfrage ging nicht)."""
        if self._game_running or self._game_panel.is_game_running():
            return True
        pid, sicher = find_game_process(*plugin_watch_target(self._current_plugin))
        if pid is not None:
            return True
        return False if sicher else None

    def _pg_switch(self, gid: str) -> bool:
        """Gruppe *gid* laden. False: die bisherige ist (wieder) geladen."""
        from anvil.core.crash import archive, bisect
        pfad, idata = self._pg_data()
        if pfad is None or gid == PG.current(idata):
            return False
        titel = tr("profile_groups.title")
        ja, nein = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        laeuft = self._pg_game_running()
        if laeuft:
            QMessageBox.warning(self, titel, tr("profile_groups.game_running"))
            return False
        if laeuft is None and QMessageBox.question(
                self, titel, tr("profile_groups.game_unknown"), ja | nein, nein) != ja:
            return False
        if bisect.load(archive.base_dir(pfad)) is not None:
            QMessageBox.warning(self, titel, tr("profile_groups.bisect_running"))
            return False
        live = self._pg_live_saves()
        if live is None and getattr(self._current_plugin, "_WIN_SAVES", ""):
            # Den Ordner gibt es sonst (z. B. Laufwerk oder Proton-Ordner fehlt gerade)
            QMessageBox.warning(self, titel, tr("profile_groups.saves_dir_missing"))
            return False
        if live is None and QMessageBox.question(
                self, titel, tr("profile_groups.saves_dir_unknown"), ja | nein, nein) != ja:
            return False
        # Erst wenn wirklich nichts mehr im Spielordner liegt: die Schicht des
        # Spiels schreibt in den Overwrite-Ordner der alten Gruppe
        self._redeploy_timer.stop()
        weg = self._game_panel.silent_purge()
        if weg is not None and not getattr(weg, "success", False):
            QMessageBox.warning(self, titel, tr(
                "profile_groups.purge_failed",
                error="\n".join(str(e) for e in getattr(weg, "errors", [])[:3])))
            self._do_redeploy()
            return False
        if profile_settings.local_inis_enabled(idata):
            self._pg_claim_settings()
        alt, name = PG.current(idata), pfad.name
        self._teardown_current_instance(next_instance=name)
        fehler = self._pg_swap(name, gid, live)
        self.switch_instance(name)
        if not fehler and self._current_instance_path is None:
            # Die neue Gruppe ließ sich nicht laden: zurück zur alten
            fehler = (QMessageBox.Icon.Warning, tr("profile_groups.load_failed"))
            zurueck = self._pg_swap(name, alt, live)
            if zurueck:
                fehler = zurueck
            self.switch_instance(name)
        if fehler:
            QMessageBox(fehler[0], titel, fehler[1], QMessageBox.StandardButton.Ok, self).exec()
            return False
        self._log_panel.add_log("info", tr("profile_groups.switched", name=self._pg_label.text()))
        return True

    def _pg_swap(self, name: str, gid: str, live: Path | None):
        """Spielstände und Einträge umstellen. None = gut, sonst (Symbol, Text)."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            PG.switch(self.instance_manager, name, gid, live)
        except PG.SavesRestoreError as exc:
            return QMessageBox.Icon.Critical, tr("profile_groups.saves_broken",
                                                 path=str(exc.store), error=str(exc))
        except (OSError, ValueError) as exc:
            return QMessageBox.Icon.Warning, tr("profile_groups.switch_failed", error=str(exc))
        finally:
            QApplication.restoreOverrideCursor()
        return None

    # ── Gemeinsame Mod-Dateien ───────────────────────────────────────

    def _pg_known_elsewhere(self, name: str) -> bool:
        """Kennt eine andere Gruppe *name*? Dann bleibt der Ordner."""
        pfad, idata, andere = self._pg_others()
        return bool(andere) and bool(PG.users_of(pfad, idata, [name], andere))

    def _pg_foreign_folder(self, name: str) -> bool:
        """Liegt *name* im gemeinsamen Mod-Ordner, gehört aber nur anderen Gruppen?"""
        pfad, idata, andere = self._pg_others()
        return bool(andere) and name in PG.foreign_mods(pfad, idata)

    def _pg_foreign_ask(self, name: str) -> str:
        """Beim Installieren: den Ordner einer anderen Gruppe nie ersetzen.
        "" = gehört nicht nur anderen, "rename", "use" (eingetragen), "cancel"."""
        if not self._pg_foreign_folder(name):
            return ""
        box = QMessageBox(QMessageBox.Icon.Question, tr("profile_groups.foreign_title"),
                          tr("profile_groups.foreign_text", name=name), parent=self)
        nehmen = box.addButton(tr("profile_groups.foreign_use"), QMessageBox.ButtonRole.AcceptRole)
        anders = box.addButton(tr("profile_groups.foreign_rename"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(nehmen)
        box.exec()
        if box.clickedButton() is anders:
            return "rename"
        if box.clickedButton() is not nehmen:
            return "cancel"
        if self._current_mod_entries:
            self._write_current_modlist()
        self._pg_take([name])
        self._reload_mod_list()
        return "use"

    def _pg_take(self, folders: list[str]) -> None:
        """Vorhandene Ordner, die die geladene Gruppe noch nicht kennt, eintragen
        (ausgeschaltet). Bei getrennten Profilen gehören sie dem offenen Profil."""
        profiles = _active_instance_paths(self).profiles
        bekannt = PG.known_mods(profiles)
        neu = [f for f in folders if f and f not in bekannt]
        if not neu:
            return
        PG.adopt_off(profiles, neu)
        ziel = self._current_profile_path.name if self._current_profile_path else ""
        if self._separation_on() and ziel and ziel != mod_owners.DEFAULT_PROFILE:
            besitzer = mod_owners.load_owners(profiles)
            besitzer.update({n: ziel for n in neu})
            bekannt_alt = mod_owners.load_known(profiles)
            mod_owners.save_owners(profiles, besitzer,
                                   known=None if bekannt_alt is None else bekannt_alt | set(neu))

    def _pg_before_delete(self, names: list[str]) -> list[str]:
        """Vor dem Löschen der Mod-Ordner: nutzt eine andere Gruppe sie, nachfragen.
        Gibt zurück, was wirklich gelöscht werden darf."""
        pfad, idata, andere = self._pg_others()
        genutzt = PG.users_of(pfad, idata, names, andere) if andere else {}
        if not genutzt:
            return names
        paths = _active_instance_paths(self)
        # Leere Trenner still nur hier herausnehmen
        fragen = {n: wer for n, wer in genutzt.items() if not PG.bare_separator(paths.mods / n)}
        if fragen:
            zeilen = "\n".join(f"  • {separator_label(n)}: {self._pg_titles(wer)}"
                               for n, wer in list(fragen.items())[:15])
            if len(fragen) > 15:
                zeilen += "\n  …"
            box = QMessageBox(QMessageBox.Icon.Warning, tr("profile_groups.used_title"),
                              tr("profile_groups.used_text", list=zeilen), parent=self)
            hier = box.addButton(tr("profile_groups.used_here"), QMessageBox.ButtonRole.AcceptRole)
            ueberall = box.addButton(tr("profile_groups.used_everywhere"),
                                     QMessageBox.ButtonRole.DestructiveRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(hier)
            box.exec()
            if box.clickedButton() is ueberall:
                for n, wer in fragen.items():
                    PG.forget_mod(pfad, idata, n, wer)
                genutzt = {n: wer for n, wer in genutzt.items() if n not in fragen}
            elif box.clickedButton() is not hier:
                return []
        for n in genutzt:
            self._group_manager.remove_member(n)
            remove_mod_globally(paths.profiles, n)
        rest = [n for n in names if n not in genutzt]
        if not rest:            # sonst lädt das Löschen die Liste selbst neu
            self._reload_mod_list()
            self._refresh_profile_counts()
            self._do_redeploy()
        return rest

    def _pg_framework_uninstall_ok(self, fw_name: str) -> bool:
        """Warnen, wenn eine andere Gruppe das Framework eingeschaltet hat."""
        pfad, idata, andere = self._pg_others()
        wer = [g for g in andere if any(
            n.lower() == fw_name.lower() and an for n, an in framework_store.read_list_in(
                PG.paths(pfad, idata, g).profiles))]
        if not wer:
            return True
        antwort = QMessageBox.warning(
            self, tr("dialog.uninstall_framework_title"),
            tr("profile_groups.framework_used", name=fw_name, list=self._pg_titles(wer)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        return antwort == QMessageBox.StandardButton.Yes

    def _pg_renamed(self, old: str, new: str) -> None:
        """Mod-Ordner umbenannt: in den anderen Gruppen mitziehen."""
        pfad, idata = self._pg_data()
        if pfad is None:
            return
        try:
            PG.follow_rename(pfad, idata, old, new, {e.name for e in self._current_mod_entries})
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("profile_groups.title"),
                                tr("profile_groups.rename_mod_failed", name=new, error=str(exc)))

    # ── Collections ──────────────────────────────────────────────────

    def _pg_collection_mark(self, plan) -> None:
        """Mods der Collection, die mit gleicher Nexus-Datei schon im gemeinsamen
        Mod-Ordner liegen, gelten als vorhanden. Eingetragen werden sie erst nach
        dem OK (``_pg_collection_take``)."""
        _pfad, _idata, andere = self._pg_others()
        if not andere:
            return
        paths = _active_instance_paths(self)
        frei = PG.free_nexus_folders(paths.mods, PG.known_mods(paths.profiles))
        for p in plan:
            name = frei.get((p.mod.mod_id, p.mod.file_id)) if p.status == "new" else None
            if name:
                p.status, p.folder, p.known_all = "have", name, [name]

    def _pg_collection_take(self, folders: list[str]) -> None:
        if self._pg_others()[2]:
            self._pg_take(folders)
