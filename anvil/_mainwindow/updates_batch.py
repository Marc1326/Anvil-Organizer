"""Mod-Updates: alle auf einmal holen, eins nach dem anderen."""

from __future__ import annotations

import functools
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QMessageBox, QProgressDialog

from anvil.core.mod_list_io import separator_label
from anvil.core.translator import tr

# So lange darf Nexus fuer den Download-Link brauchen
_LINK_WARTEZEIT_MS = 90_000


def _direkt(entry) -> bool:
    """Kennt Anvil die neue Datei? Dann laedt es sie selbst."""
    neu = getattr(entry, "newest_file_id", 0) or 0
    return bool(entry.nexus_id > 0 and neu and neu != entry.file_id)


@dataclass
class _Stapel:
    offen: list[str]
    gesamt: int
    nummer: int = 0
    aktuell: tuple | None = None        # (Ordner, Name, (mod_id, file_id))
    dl_id: int = -1
    erledigt: list[str] = field(default_factory=list)
    fehler: list[tuple[str, str]] = field(default_factory=list)
    uebersprungen: list[str] = field(default_factory=list)
    rest: list[tuple[str, str, str]] = field(default_factory=list)   # (Ordner, Art, Grund)
    grund: str = ""                      # warum angehalten
    nur_manuell: int = 0                 # 403 von Nexus
    fenster: QProgressDialog | None = None
    wache: QTimer | None = None


def _ausgelassen(st: _Stapel, ordner: str, name: str) -> None:
    st.uebersprungen.append(name)
    st.rest.append((ordner, "skipped", ""))


class _UpdatesBatchMixin:

    # ── Auswahl ──────────────────────────────────────────────────────

    def _updates_batch_groups(self) -> list:
        """Mods mit Update, nach ihrem Trenner gruppiert, in Listenreihenfolge."""
        from anvil.dialogs.update_all_dialog import UpdateItem
        from anvil.models.mod_list_model import mod_entry_to_row
        # Wie die Mod-Liste: ohne Mods anderer Profile und ohne Presets (die
        # haben einen eigenen Bereich und einen eigenen Installationsweg)
        versteckt = getattr(self, "_owner_hidden", set()) | getattr(self, "_preset_namen", set())
        gruppen: list[tuple[str, list]] = [("", [])]
        spiel = self._game_patch_versions() if self._game_patch_active() else None
        for e in self._current_mod_entries:
            if e.name in versteckt:
                continue
            if e.is_separator:
                gruppen.append((e.display_name or separator_label(e.name), []))
                continue
            info = mod_entry_to_row(e).update_info
            if not info or e.nexus_id <= 0:
                continue
            alt, neu = (info[1], info[2]) if info[0] in ("version", "old") else (
                e.version, e.newest_version)
            gruppen[-1][1].append(UpdateItem(
                folder=e.name, name=e.display_name or e.name,
                old=str(alt or ""), new=str(neu or ""),
                direct=_direkt(e), framework=self._updates_is_framework(e),
                fomod=bool(e.install_path and (e.install_path / "fomod_choices.json").is_file()),
                game_risk=self._game_patch_entry_risk(e, spiel) if spiel else ""))
        return [g for g in gruppen if g[1]]

    def _updates_is_framework(self, entry) -> bool:
        plugin = self._current_plugin
        pfad = entry.install_path
        if plugin is None or pfad is None or not pfad.is_dir():
            return False
        try:
            # Ein ersetzter Ordner bekommt eine neue Zeit -- dann neu ansehen
            schluessel = (str(pfad), pfad.stat().st_mtime_ns, id(plugin))
            gemerkt = getattr(self, "_updates_fw_cache", None)
            if gemerkt is None:
                gemerkt = self._updates_fw_cache = {}
            if schluessel not in gemerkt:
                dateien = [p.relative_to(pfad).as_posix() for p in pfad.rglob("*")
                           if p.is_file()]
                gemerkt[schluessel] = plugin.is_framework_mod(dateien) is not None
            return gemerkt[schluessel]
        except (OSError, ValueError):
            return False

    def _updates_batch_count(self) -> int:
        """So viele Mods kann „Alle Updates holen“ selbst holen."""
        return sum(1 for _, items in self._updates_batch_groups() for i in items
                   if i.direct and not i.framework)

    def _updates_offer_all(self, _anzahl: int = 0) -> None:
        """Nach der Pruefung: ein Klick auf die Meldung holt alle."""
        if getattr(self, "_update_batch", None) is not None:
            return
        holbar = self._updates_batch_count()
        if not holbar:
            return
        from anvil.widgets.toast import Toast
        text = (tr("updates.batch_toast_one") if holbar == 1
                else tr("updates.batch_toast", count=holbar))
        toast = Toast(self, text,
                      duration=10000, clickable=True)
        # Erst nach dem Klick: der Toast raeumt sich sonst mitten im Dialog weg
        toast.clicked.connect(lambda: QTimer.singleShot(0, self._updates_get_all))

    def _updates_get_all_allowed(self) -> bool:
        return (self._nexus_api.has_api_key() and getattr(self, "_update_batch", None) is None
                and not self._collection_active()
                and not self._game_running and not self._game_panel.is_game_running()
                and self._updates_batch_count() > 0)

    def _updates_get_all_refresh(self) -> None:
        """Menueeintraege: bei laufendem Spiel oder ohne Updates gesperrt."""
        frei = self._updates_get_all_allowed()
        for act in getattr(self, "_get_all_updates_actions", []):
            act.setEnabled(frei)

    def _updates_get_all(self, _checked: bool = False) -> None:
        if getattr(self, "_update_batch", None) is not None or self._collection_active():
            self.statusBar().showMessage(tr("collections.busy" if self._collection_active()
                                            else "updates.batch_already"), 5000)
            return
        if self._game_running or self._game_panel.is_game_running():
            QMessageBox.information(self, tr("updates.batch_title"),
                                    tr("updates.batch_game_running"))
            return
        if not self._nexus_download_ready():
            return
        gruppen = self._updates_batch_groups()
        if not self._updates_batch_count():
            QMessageBox.information(self, tr("updates.batch_title"), tr("updates.batch_none"))
            return
        from anvil.dialogs.update_all_dialog import UpdateAllDialog
        dlg = UpdateAllDialog(self, gruppen)
        angenommen = dlg.exec() == QDialog.DialogCode.Accepted
        auswahl = dlg.auswahl() if angenommen else []
        dlg.deleteLater()
        if auswahl:
            self._updates_batch_game_skipped(gruppen, auswahl)
            self._update_batch_start(auswahl)

    def _updates_batch_game_skipped(self, gruppen: list, auswahl: list[str]) -> None:
        """Wegen der Spielversion ausgelassene Mods in die Glocke."""
        gewaehlt = set(auswahl)
        aus = [i for _, items in gruppen for i in items
               if i.game_risk and i.direct and not i.framework and i.folder not in gewaehlt]
        if not aus:
            return
        text = tr("gamepatch.batch_skipped", count=len(aus), version=aus[0].game_risk,
                  list=", ".join(i.name for i in aus))
        self._notification_center.add("info", tr("gamepatch.title"), text)
        self._log_panel.add_log("info", text)

    # ── Abarbeiten ───────────────────────────────────────────────────

    def _update_batch_start(self, ordner: list[str]) -> None:
        st = _Stapel(offen=list(ordner), gesamt=len(ordner))
        fenster = QProgressDialog("", tr("updates.batch_stop"), 0, st.gesamt, self)
        fenster.setWindowTitle(tr("updates.batch_title"))
        fenster.setWindowModality(Qt.WindowModality.WindowModal)
        fenster.setMinimumDuration(0)
        fenster.setAutoClose(False)
        fenster.setAutoReset(False)
        fenster.setMinimumWidth(520)
        fenster.canceled.connect(self._update_batch_stop_clicked)
        st.fenster = fenster
        wache = QTimer(self)
        wache.setSingleShot(True)
        wache.timeout.connect(self._update_batch_watch)
        st.wache = wache
        self._update_batch = st
        dm = self._game_panel.download_manager()
        dm.download_started.connect(self._update_batch_dl_started)
        dm.download_progress.connect(self._update_batch_dl_progress)
        dm.download_error.connect(self._update_batch_dl_error)
        dm.download_finished.connect(self._update_batch_dl_finished)
        fenster.show()
        QTimer.singleShot(0, self._update_batch_next)

    def _update_batch_window(self):
        st = getattr(self, "_update_batch", None)
        return st.fenster if st is not None else None

    def _update_batch_key(self) -> tuple | None:
        st = getattr(self, "_update_batch", None)
        return st.aktuell[2] if st is not None and st.aktuell else None

    def _update_batch_next(self) -> None:
        st = getattr(self, "_update_batch", None)
        if st is None or st.aktuell is not None:
            return
        if st.grund or not st.offen:
            self._update_batch_end()
            return
        ordner = st.offen[0]
        entry = next((e for e in self._current_mod_entries if e.name == ordner), None)
        name = (entry.display_name or entry.name) if entry is not None else ordner
        if st.fenster is not None:
            st.fenster.setLabelText(tr("updates.batch_progress", done=st.nummer + 1,
                                       total=st.gesamt, name=name))
            # setValue verarbeitet Ereignisse (modales Fenster) -- dabei kann
            # „Anhalten“ kommen oder der Stapel schon zu Ende sein
            st.fenster.setValue(st.nummer)
            if self._update_batch is not st or st.aktuell is not None:
                return
            if st.grund:
                self._update_batch_end()
                return
        st.offen.pop(0)
        st.nummer += 1
        if entry is None or not _direkt(entry):
            _ausgelassen(st, ordner, name)
            QTimer.singleShot(0, self._update_batch_next)
            return
        if self._game_running or self._game_panel.is_game_running():
            st.offen.insert(0, ordner)
            st.nummer -= 1
            st.grund = tr("updates.batch_stopped_game_now")
            QTimer.singleShot(0, self._update_batch_next)
            return
        schluessel = (entry.nexus_id, entry.newest_file_id)
        if self._update_is_loading(schluessel):
            # Laeuft schon (einzeln angeklickt oder von Hand ueber Nexus geladen):
            # dieser Download ersetzt die Mod selbst
            self._update_requests.setdefault(schluessel, entry.name)
            _ausgelassen(st, ordner, name)
            QTimer.singleShot(0, self._update_batch_next)
            return
        if not self._downloads_ready():
            st.offen.insert(0, ordner)
            st.nummer -= 1
            st.grund = tr("status.no_downloads_folder")
            QTimer.singleShot(0, self._update_batch_next)
            return
        st.aktuell = (ordner, name, schluessel)
        st.dl_id = -1
        st.wache.start(_LINK_WARTEZEIT_MS)
        # Im Auswahlfenster schon entschieden
        self._update_get_entry(entry, ask_game=False)

    def _update_batch_watch(self) -> None:
        """Kein Download in Sicht: Nexus hat nicht geantwortet."""
        st = getattr(self, "_update_batch", None)
        if st is None or st.aktuell is None or st.dl_id >= 0:
            return
        schluessel = st.aktuell[2]
        if schluessel in getattr(self, "_pending_nxm_links", {}):
            getattr(self, "_pending_nxm_links", {}).pop(schluessel, None)
            self._update_batch_done(schluessel, tr("updates.batch_reason_no_answer"))
            return
        dm = self._game_panel.download_manager()
        wartet = any(
            (t.mod_id, t.file_id) == schluessel for t in dm.active_downloads())
        if wartet:
            st.wache.start(_LINK_WARTEZEIT_MS)   # steht in der Download-Schlange
            return
        self._update_batch_done(schluessel, tr("updates.batch_reason_no_answer"))

    def _update_batch_dl_started(self, download_id: int) -> None:
        st = getattr(self, "_update_batch", None)
        if st is None or st.aktuell is None:
            return
        task = self._game_panel.download_manager().get_task(download_id)
        if task is not None and (task.mod_id, task.file_id) == st.aktuell[2]:
            st.dl_id = download_id
            st.wache.stop()

    def _update_batch_dl_progress(self, download_id: int, percent: float, _speed: str) -> None:
        st = getattr(self, "_update_batch", None)
        if st is None or st.aktuell is None or download_id != st.dl_id or st.fenster is None:
            return
        st.fenster.setLabelText(tr("updates.batch_loading", done=st.nummer, total=st.gesamt,
                                   name=st.aktuell[1], percent=int(percent)))

    def _update_batch_dl_error(self, download_id: int, message: str) -> None:
        st = getattr(self, "_update_batch", None)
        if st is None or st.aktuell is None or download_id != st.dl_id:
            return
        self._update_batch_done(st.aktuell[2], str(message))

    def _update_batch_dl_finished(self, download_id: int, save_path: str) -> None:
        """Ohne lesbare .meta erkennt die Installation das Archiv nicht als Update."""
        st = getattr(self, "_update_batch", None)
        if st is None or st.aktuell is None or download_id != st.dl_id:
            return
        from anvil._mainwindow.updates import _read_dl_meta
        if _read_dl_meta(Path(save_path)) != st.aktuell[2]:
            self._update_batch_done(st.aktuell[2], tr("updates.batch_reason_no_meta"))

    def _update_batch_link_failed(self, schluessel: tuple, message: str) -> bool:
        """Nexus gibt keinen Download-Link. True: der Stapel kuemmert sich."""
        st = getattr(self, "_update_batch", None)
        if st is None or st.aktuell is None or st.aktuell[2] != schluessel:
            return False
        if "429" in message or "Rate Limit" in message:
            st.grund = tr("updates.batch_stopped_rate_limit")
            self._update_batch_done(schluessel, message)
        elif "403" in message:
            st.nur_manuell += 1
            if st.nur_manuell >= 2 and not st.erledigt:
                # Ohne Premium geht keine einzige -- nicht alle durchprobieren
                st.grund = tr("updates.batch_stopped_premium")
            self._update_batch_done(schluessel, tr("updates.batch_reason_manual"))
        else:
            self._update_batch_done(schluessel, message)
        return True

    def _update_batch_installed(self, schluessel: tuple) -> None:
        """Nach dem Installieren: hat die neue Fassung die alte ersetzt?"""
        if self._update_batch_key() != schluessel:
            return
        if schluessel in self._update_requests:
            if getattr(self, "_update_user_skipped", False):
                self._update_batch_done(schluessel, "", uebersprungen=True)
            else:
                self._update_batch_done(schluessel, tr("updates.batch_reason_not_replaced"))
        else:
            self._update_batch_done(schluessel, "")

    def _update_batch_game_started(self, schluessel: tuple) -> bool:
        """Das Spiel laeuft: das Archiv bleibt im Download-Reiter, der Rest wartet."""
        st = getattr(self, "_update_batch", None)
        if st is None or st.aktuell is None or st.aktuell[2] != schluessel:
            return False
        st.grund = tr("updates.batch_stopped_game")
        _ausgelassen(st, st.aktuell[0], st.aktuell[1])
        st.aktuell = None
        QTimer.singleShot(0, self._update_batch_next)
        return True

    def _update_batch_done(self, schluessel: tuple, fehler: str,
                           uebersprungen: bool = False) -> None:
        st = getattr(self, "_update_batch", None)
        if st is None or st.aktuell is None or st.aktuell[2] != schluessel:
            return
        st.wache.stop()
        ordner, name, _ = st.aktuell
        st.aktuell = None
        st.dl_id = -1
        if uebersprungen:
            self._update_requests.pop(schluessel, None)
            _ausgelassen(st, ordner, name)
        elif fehler:
            self._update_requests.pop(schluessel, None)
            st.fehler.append((name, fehler))
            st.rest.append((ordner, "failed", fehler))
        else:
            st.erledigt.append(name)
        QTimer.singleShot(0, self._update_batch_next)

    def _update_batch_stop_clicked(self) -> None:
        st = getattr(self, "_update_batch", None)
        if st is None:
            return
        st.grund = tr("updates.batch_stopped")
        self._update_batch_drop_current(st)
        QTimer.singleShot(0, self._update_batch_next)

    def _update_batch_drop_current(self, st: _Stapel) -> None:
        """Den laufenden Auftrag samt Download aufgeben."""
        if st.aktuell is None:
            return
        schluessel = st.aktuell[2]
        dm = self._game_panel.download_manager()
        if st.dl_id >= 0:
            task = dm.get_task(st.dl_id)
            if task is not None and task.status in ("pending", "downloading"):
                dm.cancel(st.dl_id)
        else:
            # Noch in der Download-Schlange: dort auch herausnehmen
            for task in dm.active_downloads():
                if (task.mod_id, task.file_id) == schluessel:
                    dm.cancel(task.download_id)
        offen = getattr(self, "_pending_nxm_links", {}).get(schluessel)
        if isinstance(offen, dict):
            # Die Anfrage bei Nexus laeuft weiter -- ihre Antwort startet
            # keinen Download (ein neuer Klick nimmt sie wieder auf)
            offen["verworfen"] = True
        self._update_requests.pop(schluessel, None)
        _ausgelassen(st, st.aktuell[0], st.aktuell[1])
        st.aktuell = None

    def _update_batch_abort(self) -> None:
        """Instanzwechsel: still aufhoeren."""
        self._update_rest_close()       # die Liste gehoert zur alten Instanz
        st = getattr(self, "_update_batch", None)
        if st is None:
            return
        self._update_batch_drop_current(st)
        self._update_batch_close(st)

    def _update_symbol_clicked(self, ordner: str) -> None:
        """Klick auf das Update-Symbol einer Mod in der Liste."""
        entry = next((e for e in self._current_mod_entries
                      if e.name == ordner and not e.is_separator), None)
        from anvil.models.mod_list_model import mod_entry_to_row
        # Die Sanduhr steht an derselben Stelle -- sie ist kein Update
        if entry is not None and entry.nexus_id > 0 and mod_entry_to_row(entry).update_info:
            self._update_get_entry(entry)

    def _update_batch_close(self, st: _Stapel) -> None:
        self._update_batch = None
        if st.wache is not None:
            st.wache.stop()
            st.wache.deleteLater()
        dm = self._game_panel.download_manager()
        for signal, slot in ((dm.download_started, self._update_batch_dl_started),
                             (dm.download_progress, self._update_batch_dl_progress),
                             (dm.download_error, self._update_batch_dl_error),
                             (dm.download_finished, self._update_batch_dl_finished)):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        if st.fenster is not None:
            st.fenster.canceled.disconnect(self._update_batch_stop_clicked)
            st.fenster.hide()
            st.fenster.deleteLater()

    def _update_batch_end(self) -> None:
        st = getattr(self, "_update_batch", None)
        if st is None:
            return
        self._update_batch_close(st)
        # Was nach dem Anhalten noch offen war, gilt als uebersprungen
        for ordner in st.offen:
            e = next((x for x in self._current_mod_entries if x.name == ordner), None)
            _ausgelassen(st, ordner, (e.display_name or e.name) if e is not None else ordner)
        text = tr("updates.batch_summary", ok=len(st.erledigt), failed=len(st.fehler),
                  skipped=len(st.uebersprungen))
        if st.grund:
            text = st.grund + "\n\n" + text
        details = []
        if st.erledigt:
            details.append(tr("updates.batch_details_ok"))
            details += [f"  {n}" for n in st.erledigt]
        if st.fehler:
            details.append(tr("updates.batch_details_failed"))
            details += [f"  {n}: {g}" for n, g in st.fehler]
        if st.uebersprungen:
            details.append(tr("updates.batch_details_skipped"))
            details += [f"  {n}" for n in st.uebersprungen]
        self._log_panel.add_log("info", text.replace("\n\n", " "))
        zeilen = self._update_rest_items(st)
        if zeilen:
            # Statt einer Meldung die Liste: von dort aus von Hand weiter. Die
            # Namen des Erledigten standen sonst unter „Details“ -- jetzt im Log
            if st.erledigt:
                self._log_panel.add_log("info", tr("updates.rest_updated_log",
                                                   names=", ".join(st.erledigt)))
            self._update_rest_open(text, zeilen)
            self._notification_center.add(
                "warning" if st.fehler else "info", tr("updates.batch_title"),
                text.replace("\n\n", " ") + "\n" + tr("updates.rest_bell_hint"),
                action=functools.partial(self._update_rest_reopen, self._update_rest_gen))
            return
        self._notification_center.add(
            "warning" if st.fehler else "info", tr("updates.batch_title"),
            text.replace("\n\n", " "))
        box = QMessageBox(QMessageBox.Icon.Information, tr("updates.batch_title"), text,
                          QMessageBox.StandardButton.Ok, self)
        if details:
            box.setDetailedText("\n".join(details))
        box.exec()
        box.deleteLater()

    # ── Was offen blieb ──────────────────────────────────────────────

    def _update_rest_items(self, st: _Stapel) -> list:
        """Nicht geklappt, uebersprungen, und was nur ueber die Nexus-Seite geht."""
        from anvil.dialogs.update_rest_dialog import RestItem
        infos = {i.folder: i for _, its in self._updates_batch_groups() for i in its}
        zeilen, gesehen = [], set()
        for ordner, art, grund in st.rest:
            i = infos.get(ordner)
            # Ohne Update (inzwischen ersetzt oder geloescht) ist nichts mehr zu tun
            if i is None or ordner in gesehen:
                continue
            gesehen.add(ordner)
            zeilen.append(RestItem(ordner, i.name, i.old, i.new, art, grund,
                                   direct=i.direct and not i.framework))
        # Frameworks nicht: die installiert Anvil anders als ein Ersetzen
        zeilen += [RestItem(i.folder, i.name, i.old, i.new, "page")
                   for i in infos.values()
                   if i.folder not in gesehen and not i.direct and not i.framework]
        return zeilen

    def _update_rest_open(self, text: str, zeilen: list) -> None:
        from anvil.dialogs.update_rest_dialog import UpdateRestDialog
        self._update_rest_close()
        dlg = UpdateRestDialog(self, text, zeilen)
        dlg.link_requested.connect(self._update_rest_link)
        dlg.retry_requested.connect(self._update_rest_retry)
        self._update_rest_dlg = dlg
        self._update_rest_gen = getattr(self, "_update_rest_gen", 0) + 1
        dlg.show()

    def _update_rest_close(self) -> None:
        dlg = getattr(self, "_update_rest_dlg", None)
        self._update_rest_dlg = None
        if dlg is not None:
            dlg.hide()
            dlg.deleteLater()

    def _update_rest_reopen(self, gen: int) -> None:
        """Klick auf die Meldung in der Glocke."""
        dlg = getattr(self, "_update_rest_dlg", None)
        if dlg is None or gen != getattr(self, "_update_rest_gen", 0):
            self.statusBar().showMessage(tr("updates.rest_gone"), 8000)
            return
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _update_rest_mark(self, ordner: str) -> None:
        dlg = getattr(self, "_update_rest_dlg", None)
        if dlg is not None:
            dlg.mark_done(ordner)

    def _update_rest_link(self, ordner: str) -> None:
        entry = next((e for e in self._current_mod_entries
                      if e.name == ordner and not e.is_separator), None)
        if entry is None or entry.nexus_id <= 0:
            self.statusBar().showMessage(tr("updates.rest_missing"), 8000)
            return
        self._update_open_page(entry)

    def _update_rest_retry(self, ordner: list) -> None:
        if not self._nexus_api.has_api_key():
            QMessageBox.warning(self, "Nexus API", tr("status.nexus_api_key_missing"))
            return
        if getattr(self, "_update_batch", None) is not None or self._collection_active():
            self.statusBar().showMessage(tr("collections.busy" if self._collection_active()
                                            else "updates.batch_already"), 5000)
            return
        if self._game_running or self._game_panel.is_game_running():
            self.statusBar().showMessage(tr("updates.batch_game_running"), 8000)
            return
        holbar = [o for o in ordner
                  if any(e.name == o and _direkt(e) for e in self._current_mod_entries)]
        if not holbar:
            return
        self._update_rest_close()
        self._update_batch_start(holbar)
