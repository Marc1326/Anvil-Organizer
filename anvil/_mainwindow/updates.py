"""Mod-Updates: pruefen, holen, ueberspringen."""

from __future__ import annotations

import configparser
import errno
import os
import re
import shutil
import time
from datetime import date
from pathlib import Path

from PySide6.QtCore import QEventLoop, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog, QInputDialog, QMessageBox, QProgressDialog

from anvil._mainwindow.helpers import _active_instance_paths, _stop_workers
from anvil.core.nexus_updates import (
    DATUMS_VERSION, CheckStats, ModRef, NexusClient, Stopped, file_md5,
    ohne_kopie, run_check,
)
from anvil.core.subprocess_env import host_open_url
from anvil.core.translator import tr
from anvil.version import APP_VERSION

# Alte Fassungen liegen hier, bis der Nutzer sie selbst wegraeumt
_SICHERUNG = "Mod-Updates"
# So lange wartet „Update holen“ ueber die Dateiseite auf das Archiv
_ANFRAGE_GUELTIG = 24 * 3600


class _HalbVerschoben(Exception):
    """Kopie vollstaendig, aber das Original liess sich nicht ganz loeschen."""


def _verschieben(quelle: Path, ziel: Path) -> None:
    """Umbenennen; ueber Laufwerke hinweg erst ganz kopieren, dann loeschen."""
    try:
        os.rename(quelle, ziel)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    try:
        shutil.copytree(quelle, ziel, symlinks=True)
    except (OSError, shutil.Error):
        shutil.rmtree(ziel, ignore_errors=True)
        raise
    try:
        shutil.rmtree(quelle)
    except OSError as exc:
        raise _HalbVerschoben(str(exc)) from exc


def _user_agent() -> str:
    return f"Anvil Organizer/{APP_VERSION}"


class _UpdateWorker(QThread):
    progress = Signal(int, int)
    done = Signal(object, object, object)   # (worker, Ergebnisse, CheckStats)

    def __init__(self, api_key: str, game: str, refs: list[ModRef],
                 downloads: Path, parent=None):
        super().__init__(parent)
        self._client = NexusClient(api_key, _user_agent())
        self._game = game
        self._refs = refs
        self._downloads = downloads
        self.instance = None
        self.only: set[str] | None = None
        self.quiet = True
        self.daily = False

    def stop(self) -> None:
        self._client.stop = True

    def run(self) -> None:
        ergebnisse, stats = [], CheckStats()
        try:
            # Nur fuer nie gepruefte Mods ohne Nexus-Nummer, deren Archiv noch da ist
            for ref in self._refs:
                if ref.mod_id or ref.last_check or not ref.installation_file:
                    continue
                archiv = self._downloads / Path(ref.installation_file.replace("\\", "/")).name
                try:
                    if archiv.is_file():
                        ref.md5 = file_md5(archiv, lambda: self._client.stop)
                except OSError:
                    pass
            ergebnisse, stats = run_check(
                self._client, self._game, self._refs,
                progress=lambda a, b: self.progress.emit(a, b))
        except Stopped:
            stats.gestoppt = True
        except Exception as exc:  # noqa: BLE001 -- der Worker darf nie haengen bleiben
            stats.fehler.append(str(exc))
        finally:
            self.done.emit(self, ergebnisse, stats)


class _ChangelogWorker(QThread):
    """Holt „Was ist neu“ einer Mod, während das Fenster schon offen ist."""

    done = Signal(object)   # Zeilen, oder None ohne Antwort

    def __init__(self, api_key: str, slug: str, mod_id: int, newest: str, installed: str, parent=None):
        super().__init__(parent)
        self._client = NexusClient(api_key, _user_agent())
        self._pfad = f"/games/{slug}/mods/{mod_id}/changelogs.json"
        self._newest, self._installed = newest, installed

    def stop(self) -> None:
        self._client.stop = True

    def run(self) -> None:
        from anvil.core.framework_updates import changelog_for, real_version
        try:
            zeilen = changelog_for(self._client.get(self._pfad), real_version(self._newest),
                                   real_version(self._installed))
        except Exception:  # noqa: BLE001 -- ohne Text geht es auch
            zeilen = None
        self.done.emit(zeilen)


class _Md5Worker(QThread):
    """Pruefsumme + Nexus-Suche, damit die Oberflaeche nicht stehen bleibt."""

    def __init__(self, api_key: str, slug: str, archive: Path, parent=None):
        super().__init__(parent)
        self._api_key, self._slug, self._archive = api_key, slug, archive
        self.ergebnis = (0, 0)
        self.fehler = ""

    def run(self) -> None:
        try:
            md5 = file_md5(self._archive)
            client = NexusClient(self._api_key, _user_agent())
            treffer = client.get(f"/games/{self._slug}/mods/md5_search/{md5}.json") or []
            if isinstance(treffer, list) and treffer:
                self.ergebnis = (
                    int((treffer[0].get("mod") or {}).get("mod_id") or 0),
                    int((treffer[0].get("file_details") or {}).get("file_id") or 0))
        except Exception as exc:  # noqa: BLE001 -- ohne Antwort normal installieren
            self.fehler = str(exc)


def _eingemischt(ordner: Path) -> bool:
    """Wurde beim Installieren etwas in diese Mod hineingemischt?"""
    from anvil.core.mod_metadata import read_meta_ini
    return read_meta_ini(ordner).get("merged", "") == "true"


class _Wartefenster(QProgressDialog):
    """Modales Warten, das sich nicht wegklicken laesst (Esc, Fenster-X):
    sonst waere Anvil mitten in einer Installation wieder bedienbar."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, "", 0, 0, parent)
        self.setCancelButton(None)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumDuration(0)

    def reject(self) -> None:
        pass

    def closeEvent(self, event) -> None:  # noqa: N802 -- Qt-Name
        event.ignore()


def _read_dl_meta(archive: Path) -> tuple[int, int]:
    meta = Path(str(archive) + ".meta")
    if not meta.is_file():
        return 0, 0
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read(str(meta), encoding="utf-8")
        return (int(cp.get("General", "modID", fallback="0") or 0),
                int(cp.get("General", "fileID", fallback="0") or 0))
    except (configparser.Error, OSError, ValueError):
        return 0, 0


class _UpdatesMixin:

    def _updates_slug(self) -> str:
        plugin = self._current_plugin
        if plugin is None:
            return ""
        return (getattr(plugin, "GameNexusName", "")
                or getattr(plugin, "GameShortName", ""))

    def _updates_allowed(self) -> bool:
        return (self._nexus_api.has_api_key() and bool(self._updates_slug())
                and self._settings().value("Nexus/tracking_enabled", True, type=bool))

    # ── Pruefen ───────────────────────────────────────────────────────

    def _on_menu_check_mod_updates(self, _checked: bool = False) -> None:
        if not self._nexus_api.has_api_key():
            QMessageBox.warning(self, "Nexus API", tr("status.nexus_api_key_missing"))
            return
        self._updates_check(quiet=False)

    def _updates_daily(self) -> None:
        """Einmal am Tag beim Start von selbst nachsehen."""
        if not self._updates_allowed() or self._current_instance_path is None:
            return
        schluessel = f"Updates/last_check/{self._current_instance_path.name}"
        if self._settings().value(schluessel, "") == date.today().isoformat():
            return
        self._updates_check(quiet=True, daily=True)

    def _updates_resume(self) -> None:
        """Nach der Installation nachholen, was waehrenddessen warten musste."""
        wartend, self._updates_deferred = self._updates_deferred, []
        for quiet, only, daily in wartend:
            QTimer.singleShot(0, lambda q=quiet, o=only, d=daily:
                              self._updates_check(quiet=q, only=o, daily=d))

    def _updates_mark_touched(self, folders) -> None:
        """Laufende Pruefung kennt die neue Fassung nicht: ihr Ergebnis
        fuer diese Ordner verwerfen -- unabhaengig von jeder Einstellung."""
        if getattr(self, "_updates_worker", None) is not None:
            self._updates_touched.update(folders)

    def _updates_after_install(self, folders: list[str]) -> None:
        self._updates_mark_touched(folders)
        s = self._settings()
        if not s.value("ModList/check_updates_after_install", True, type=bool):
            return
        if not self._updates_allowed():
            return
        if getattr(self, "_updates_worker", None) is not None:
            self._updates_queued.update(folders)   # danach eigens pruefen
            return
        self._updates_check(quiet=True, only=set(folders))

    def _updates_check(self, quiet: bool, only: set[str] | None = None,
                       daily: bool = False) -> bool:
        if getattr(self, "_install_depth", 0):
            # Mitten in einer Installation sind die Eintraege veraltet
            self._updates_deferred.append((quiet, only, daily))
            return False
        if getattr(self, "_updates_worker", None) is not None:
            if only:
                self._updates_queued.update(only)
            elif not quiet:
                self.statusBar().showMessage(tr("updates.already_running"), 5000)
            return False
        slug = self._updates_slug()
        refs = []
        for e in self._current_mod_entries if slug else []:
            if (e.is_separator or getattr(e, "is_foreign", False)
                    or getattr(e, "is_direct_install", False)):
                continue
            if only is not None and e.name not in only:
                continue
            if e.nexus_id <= 0 and not e.installation_file:
                continue
            refs.append(ModRef(
                folder=e.name, mod_id=max(e.nexus_id, 0), file_id=e.file_id,
                installation_file=e.installation_file,
                last_check=0 if only is not None else e.last_update_check,
                version=e.version, name=e.display_name or e.name,
            ))
        if not refs or self._current_instance_path is None:
            if not quiet:
                self.statusBar().showMessage(tr("updates.nothing_to_check"), 8000)
            return False
        worker = _UpdateWorker(
            self._nexus_api.api_key(), slug, refs,
            _active_instance_paths(self).downloads, parent=self)
        worker.instance = self._current_instance_path
        worker.only = only
        worker.quiet = quiet
        worker.daily = daily
        worker.progress.connect(self._on_updates_progress)
        worker.done.connect(self._on_updates_done)
        worker.finished.connect(worker.deleteLater)
        self._updates_worker = worker
        self._updates_touched = set()
        if not quiet:
            self.statusBar().showMessage(tr("updates.checking"), 0)
        worker.start()
        return True

    def _on_updates_progress(self, fertig: int, gesamt: int) -> None:
        worker = getattr(self, "_updates_worker", None)
        if worker is not None and not worker.quiet and gesamt:
            self.statusBar().showMessage(
                tr("updates.progress", done=fertig, total=gesamt), 0)

    def _on_updates_done(self, worker, ergebnisse, stats) -> None:
        if worker is not getattr(self, "_updates_worker", None):
            return  # angehalten (Instanzwechsel, Beenden)
        self._updates_worker = None
        if worker.instance != self._current_instance_path:
            return
        from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
        mods = _active_instance_paths(self).mods
        geschrieben = False
        for res in ergebnisse:
            ordner = mods / res.folder
            if res.folder in self._updates_touched or not ordner.is_dir():
                continue
            daten = res.meta()
            alt = read_meta_ini(ordner)
            eigen = alt.get("version", "").strip()
            # Frisch geladen (Datei aus dem Download bekannt): die Version
            # der Datei ersetzt die der Mod-Seite
            frisch = (not alt.get("lastUpdateCheck") and res.file_id
                      and alt.get("fileid", "").strip() == str(res.file_id))
            if eigen and not DATUMS_VERSION.match(eigen) and not frisch:
                daten.pop("version", None)
            write_meta_ini(ordner, daten)
            geschrieben = True
        if geschrieben:
            self._reload_mod_list()
        if (worker.daily and not stats.abgebrochen and not stats.gestoppt
                and (ergebnisse or not stats.fehler)):
            self._settings().setValue(
                f"Updates/last_check/{worker.instance.name}", date.today().isoformat())
        self._updates_report(worker, ergebnisse, stats)
        if geschrieben:
            self._game_patch_refresh()      # wartende Mods: gibt es jetzt ein Update?
        if self._updates_queued:
            weitere, self._updates_queued = set(self._updates_queued), set()
            QTimer.singleShot(0, lambda: self._updates_check(quiet=True, only=weitere))

    def _updates_report(self, worker, ergebnisse, stats) -> None:
        anzahl = self._updates_count(worker.only)
        if stats.gestoppt:
            return
        fehlgeschlagen = bool(stats.fehler and not ergebnisse)
        if stats.abgebrochen:
            text = tr("updates.rate_limit")
        elif fehlgeschlagen:
            text = tr("updates.failed", reason=stats.fehler[0])
        elif anzahl:
            text = tr("updates.found", count=anzahl)
        elif worker.only is not None:
            return  # nach einer Installation nur melden, wenn es etwas gibt
        else:
            text = tr("updates.none")
        self.statusBar().showMessage(text, 8000)
        self._log_panel.add_log("info", text)
        if worker.only is None and (anzahl or stats.abgebrochen or fehlgeschlagen
                                    or not worker.quiet):
            level = "warning" if stats.abgebrochen or fehlgeschlagen else "info"
            self._notification_center.add(level, tr("updates.title"), text)
        if worker.only is None and anzahl and not stats.abgebrochen:
            self._updates_offer_all(anzahl)

    def _updates_count(self, only: set[str] | None = None) -> int:
        """Mods mit Hinweis, die im aktuellen Profil zu sehen sind."""
        from anvil.models.mod_list_model import mod_entry_to_row
        versteckt = getattr(self, "_owner_hidden", set())
        return sum(1 for e in self._current_mod_entries
                   if not e.is_separator and e.name not in versteckt
                   and (only is None or e.name in only)
                   and mod_entry_to_row(e).update_info)

    def _updates_stop(self, wait: bool = True) -> None:
        """Laufende Pruefung anhalten; beim Beenden auch abwarten."""
        worker = getattr(self, "_updates_worker", None)
        self._updates_worker = None
        self._updates_queued = set()
        self._updates_stopped = _stop_workers(worker, self._updates_stopped, wait)

    # ── Holen ────────────────────────────────────────────────────────

    def _ctx_update_get(self, row: int) -> None:
        entry = self._entry_for_row(row)
        if entry is None or entry.nexus_id <= 0:
            return
        self._update_get_entry(entry)

    def _update_is_loading(self, key: tuple) -> bool:
        """Wird diese Datei schon geholt (Link angefragt oder Download offen)?

        Auch ohne Update-Auftrag: wer die Datei selbst ueber die Nexus-Seite laedt,
        schreibt in dieselbe .part.
        """
        offen = getattr(self, "_pending_nxm_links", {}).get(key)
        if offen is not None and not (isinstance(offen, dict) and offen.get("verworfen")):
            return True
        return any((t.mod_id, t.file_id) == key
                   for t in self._game_panel.download_manager().active_downloads())

    def _update_get_entry(self, entry, ask_game: bool = True) -> None:
        if ask_game and not self._game_patch_update_ok(entry):
            return
        slug = self._updates_slug() or "site"
        neu = entry.newest_file_id
        if neu and neu != entry.file_id:
            if (ask_game and not self._update_is_loading((entry.nexus_id, neu))
                    and not self._update_ask(entry, slug)):
                return
            if self._update_is_loading((entry.nexus_id, neu)):
                # Zweimal in dieselbe Datei laden macht das Archiv kaputt. Der
                # laufende Download ersetzt die Mod danach (falls noch kein Auftrag)
                self._update_requests.setdefault((entry.nexus_id, neu), entry.name)
                self.statusBar().showMessage(tr("updates.already_loading"), 5000)
                return
            from anvil.core.nxm_handler import NxmLink
            self._update_requests[(entry.nexus_id, neu)] = entry.name
            self._handle_nxm_link(NxmLink(game=slug, mod_id=entry.nexus_id, file_id=neu))
            return
        if ask_game and not self._update_ask(entry, slug, page_only=True):
            return
        self._update_open_page(entry)

    def _update_ask(self, entry, slug: str, page_only: bool = False) -> bool:
        """Einzelnes Mod-Update: vorher zeigen, was sich ändert."""
        from anvil.dialogs.update_dialog import UpdateDialog
        dlg = UpdateDialog(
            self, name=entry.display_name or entry.name, installed=entry.version,
            newest=entry.newest_version, game_version=self._fw_game_version(), changelog=None,
            page_url=f"https://www.nexusmods.com/{slug}/mods/{entry.nexus_id}?tab=files",
            page_only=page_only)
        worker = _ChangelogWorker(self._nexus_api.api_key(), slug, entry.nexus_id,
                                  entry.newest_version, entry.version, parent=self)
        worker.done.connect(dlg.set_changelog)
        worker.finished.connect(worker.deleteLater)
        worker.start()
        try:
            return dlg.exec() == QDialog.DialogCode.Accepted
        finally:
            # Läuft die Abfrage noch, wartet das Beenden darauf
            self._updates_stopped = _stop_workers(worker, self._updates_stopped, wait=False)
            dlg.deleteLater()

    def _update_open_page(self, entry) -> None:
        # Welche Datei es ist, weiss Anvil nicht -- der Nutzer waehlt selbst,
        # und die naechste Datei dieser Mod ersetzt dann die installierte
        slug = self._updates_slug() or "site"
        self._update_mod_request_add(entry.nexus_id, entry.name)
        host_open_url(f"https://www.nexusmods.com/{slug}/mods/{entry.nexus_id}?tab=files")
        self.statusBar().showMessage(tr("updates.page_opened"), 15000)

    def _update_mod_request_add(self, mod_id: int, folder: str) -> None:
        self._update_mod_requests.setdefault(mod_id, {})[folder] = time.time()

    def _update_mod_requests_prune(self) -> None:
        """Alte Anfragen ueber die Dateiseite verfallen lassen."""
        jetzt = time.time()
        for mod_id in list(self._update_mod_requests):
            noch = {o: t for o, t in self._update_mod_requests[mod_id].items()
                    if jetzt - t < _ANFRAGE_GUELTIG}
            if noch:
                self._update_mod_requests[mod_id] = noch
            else:
                del self._update_mod_requests[mod_id]

    def _update_download_failed(self, tag: str, message: str) -> bool:
        """Download-Link abgelehnt: ohne Premium die Dateiseite oeffnen."""
        try:
            _, game, mod_id, file_id = tag.split(":")
            key = (int(mod_id), int(file_id))
        except ValueError:
            return False
        ordner = self._update_requests.pop(key, None)
        if ordner is None:
            return False
        getattr(self, "_pending_nxm_links", {}).pop(key, None)
        self._log_panel.add_log("info", f"Nexus: {message}")
        if self._update_batch_link_failed(key, message):
            return True
        if "403" not in message:
            self.statusBar().showMessage(tr("updates.download_failed", reason=message), 10000)
            return True
        self._update_mod_request_add(key[0], ordner)
        host_open_url(f"https://www.nexusmods.com/{game}/mods/{key[0]}"
                      f"?tab=files&file_id={key[1]}")
        QMessageBox.information(self, tr("updates.title"), tr("updates.manual_download"))
        return True

    def _on_update_download_finished(self, _download_id: int, save_path: str) -> None:
        archiv = Path(save_path)
        if _read_dl_meta(archiv) in self._update_requests:
            QTimer.singleShot(0, lambda a=archiv: self._update_install_later(a))

    def _update_install_later(self, archiv: Path) -> None:
        schluessel = _read_dl_meta(archiv)
        if schluessel not in self._update_requests:
            return  # schon installiert, Instanz gewechselt oder abgelehnt
        offen = QApplication.activeModalWidget()
        if offen is not None and offen is not self._update_batch_window():
            # Gerade offen: ein Dialog, oft eine andere Installation
            QTimer.singleShot(3000, lambda a=archiv: self._update_install_later(a))
            return
        if self._game_running or self._game_panel.is_game_running():
            # Der Auftrag bleibt: Installieren aus dem Download-Reiter ersetzt ohne Rueckfrage
            self.statusBar().showMessage(tr("updates.install_after_game"), 15000)
            self._update_batch_game_started(schluessel)
            return
        # Der Merker gilt nur fuer diese Installation
        self._update_user_skipped = False
        try:
            if archiv.is_file():
                self._install_archives([archiv])
                self._game_panel.refresh_downloads()
        finally:
            self._update_batch_installed(schluessel)

    def _update_requested(self, archive: Path) -> bool:
        """Ist dieses Archiv ein angefordertes Update einer installierten Mod?"""
        ordner = self._update_requests.get(_read_dl_meta(archive))
        return bool(ordner) and (_active_instance_paths(self).mods / ordner).is_dir()

    def _update_target_for(self, archive: Path) -> str | None:
        """Ersetzt dieses Archiv eine installierte Mod? Dann deren Ordner."""
        self._update_found_ids = (0, 0)
        self._update_skip_archive = False
        self._update_user_skipped = False
        self._update_pending = None
        mod_id, file_id = _read_dl_meta(archive)
        mods = _active_instance_paths(self).mods
        ordner = self._update_requests.get((mod_id, file_id))
        if ordner and (mods / ordner).is_dir():
            if _eingemischt(mods / ordner):
                e = next((e for e in self._current_mod_entries if e.name == ordner), None)
                if not self._update_ask_merged(archive, (e and e.display_name) or ordner,
                                               e.newest_version if e else ""):
                    # Im Stapel heisst Nein: diese Mod auslassen, nicht als neue anlegen
                    self._update_skip_archive = self._update_batch_key() == (mod_id, file_id)
                    self._update_user_skipped = True
                    return None
            self._update_found_ids = (mod_id, file_id)
            # Verbraucht wird der Auftrag erst, wenn die Installation gelingt
            self._update_pending = ("datei", (mod_id, file_id))
            return ordner  # „Update holen“ war schon die Zustimmung
        if not mod_id:
            from anvil.core.nexus_filename_parser import extract_nexus_mod_id
            mod_id = extract_nexus_mod_id(archive.name) or 0
        self._update_mod_requests_prune()
        if not mod_id and not file_id and self._update_mod_requests:
            mod_id, file_id = self._update_md5_lookup(archive)
        name = ohne_kopie(archive.name)

        def passt(e) -> bool:
            neu = e.newest_file_id
            return bool(neu and neu != e.file_id and (
                (file_id and file_id == neu)
                or (e.newest_file_name and ohne_kopie(e.newest_file_name) == name)))

        # Mods anderer Profile (ausgeblendet) schlaegt Anvil nicht von selbst vor
        versteckt = getattr(self, "_owner_hidden", set())
        eintraege = [e for e in self._current_mod_entries
                     if not e.is_separator and e.name not in versteckt]
        angefragt = [e for e in self._current_mod_entries
                     if mod_id and not e.is_separator
                     and e.name in self._update_mod_requests.get(mod_id, {})
                     and (mods / e.name).is_dir()]
        sicher = [e for e in (angefragt or eintraege) if passt(e)]
        vorbelegt = QMessageBox.StandardButton.Yes
        if len(sicher) == 1:
            kandidat = sicher[0]
        elif len(angefragt) == 1 and not sicher:
            # Nur die Mod ist bekannt, nicht die Datei -- vielleicht eine Option
            kandidat = angefragt[0]
            vorbelegt = QMessageBox.StandardButton.No
        elif sicher or angefragt:
            kandidat = self._update_choose(archive, sicher or angefragt)
            vorbelegt = None
        else:
            kandidat = None
        if kandidat is None:
            return None
        if _eingemischt(mods / kandidat.name):
            if not self._update_ask_merged(archive, kandidat.display_name or kandidat.name,
                                           kandidat.newest_version):
                return None
        elif vorbelegt is not None:
            antwort = QMessageBox.question(
                self, tr("updates.title"),
                tr("updates.replace_question", archive=archive.name,
                   name=kandidat.display_name or kandidat.name,
                   version=kandidat.newest_version or "?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                vorbelegt)
            if antwort != QMessageBox.StandardButton.Yes:
                return None
        self._update_pending = ("seite", (kandidat.nexus_id, kandidat.name))
        self._update_found_ids = (mod_id or kandidat.nexus_id, file_id)
        return kandidat.name

    def _update_ask_merged(self, archive: Path, name: str, version: str = "") -> bool:
        """In die Mod wurde etwas eingemischt: Ersetzen nur auf ausdrueckliches Ja."""
        text = (tr("updates.replace_question", archive=archive.name, name=name,
                   version=version or "?")
                + "\n\n" + tr("updates.merged_warning"))
        antwort = QMessageBox.question(
            self, tr("updates.title"), text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        return antwort == QMessageBox.StandardButton.Yes

    def _update_request_done(self) -> None:
        """Den Auftrag, der gerade erfuellt wurde, austragen."""
        auftrag = getattr(self, "_update_pending", None)
        self._update_pending = None
        if auftrag is None:
            return
        art, schluessel = auftrag
        if art == "datei":
            self._update_requests.pop(schluessel, None)
            return
        nexus_id, ordner = schluessel
        offen = self._update_mod_requests.get(nexus_id, {})
        offen.pop(ordner, None)
        if not offen:
            self._update_mod_requests.pop(nexus_id, None)

    def _update_choose(self, archive: Path, kandidaten: list):
        """Mehrere Varianten derselben Nexus-Seite: der Nutzer waehlt."""
        namen = [e.display_name or e.name for e in kandidaten]
        keine = tr("updates.choose_none")
        wahl, ok = QInputDialog.getItem(
            self, tr("updates.title"),
            tr("updates.choose_question", archive=archive.name),
            namen + [keine], 0, False)
        if not ok or wahl == keine or wahl not in namen:
            return None
        return kandidaten[namen.index(wahl)]

    def _update_md5_lookup(self, archive: Path) -> tuple[int, int]:
        """Umbenanntes Archiv ohne .meta: Nexus anhand der Pruefsumme fragen."""
        slug = self._updates_slug()
        if not slug or not self._nexus_api.has_api_key():
            return 0, 0
        worker = _Md5Worker(self._nexus_api.api_key(), slug, archive, parent=self)
        warten = _Wartefenster(tr("updates.md5_checking", archive=archive.name), self)
        schleife = QEventLoop()
        worker.finished.connect(schleife.quit)
        warten.show()
        worker.start()
        schleife.exec()
        warten.hide()
        warten.deleteLater()
        if worker.isRunning():
            # Anvil wird beendet: das Beenden wartet auf den Thread
            self._updates_stopped.append(worker)
            return 0, 0
        worker.deleteLater()
        if worker.fehler:
            self._log_panel.add_log("info", f"Nexus md5: {worker.fehler}")
        return worker.ergebnis

    def _update_take_old(self, dest: Path) -> dict | None:
        """Alte Fassung in die Sicherung schieben; ihre meta.ini zurueckgeben."""
        from anvil.core.mod_metadata import read_meta_ini
        meta = read_meta_ini(dest)
        self._update_backup = None
        if not dest.is_dir():
            return meta
        version = re.sub(r"[^\w.\-]+", "_", meta.get("version", "") or "") or "alt"
        ablage = _active_instance_paths(self).backups / _SICHERUNG
        ziel = ablage / f"{dest.name} ({version})"
        nummer = 1
        while ziel.exists():
            nummer += 1
            ziel = ablage / f"{dest.name} ({version}) {nummer}"
        try:
            ablage.mkdir(parents=True, exist_ok=True)
            _verschieben(dest, ziel)
        except _HalbVerschoben as exc:
            # Die Sicherung ist vollstaendig, vom Original blieb ein Rest:
            # nicht darueber installieren
            QMessageBox.warning(self, tr("updates.title"),
                                tr("updates.backup_partial", path=str(ziel), reason=str(exc)))
            return None
        except (OSError, shutil.Error) as exc:
            QMessageBox.warning(self, tr("updates.title"),
                                tr("updates.backup_failed", reason=str(exc)))
            return None
        self._update_backup = (ziel, dest)
        self._log_panel.add_log("info", tr("updates.backed_up", path=str(ziel)))
        return meta

    def _update_after_success(self, mod_path: Path, archive: Path) -> None:
        """Neue Fassung liegt: altes Archiv freigeben, Datei der neuen merken."""
        from anvil.core.mod_metadata import write_meta_ini
        self._update_backup = None
        self._update_request_done()
        self._update_rest_mark(mod_path.name)
        # Das alte Archiv gilt im Download-Reiter nicht mehr als installiert
        self._clear_install_meta(mod_path.name)
        mod_id, file_id = getattr(self, "_update_found_ids", (0, 0))
        daten = {"installationFile": archive.name}
        if mod_id:
            daten.update(modid=str(mod_id), repository="Nexus")
        if file_id:
            daten["fileid"] = str(file_id)
        write_meta_ini(mod_path, daten)

    def _update_restore_old(self) -> None:
        """Neue Fassung liess sich nicht installieren: die alte zurueckholen."""
        sicherung = getattr(self, "_update_backup", None)
        self._update_backup = None
        if not sicherung:
            return
        ziel, dest = sicherung
        try:
            if dest.exists():
                shutil.rmtree(dest)
            _verschieben(ziel, dest)
        except _HalbVerschoben as exc:
            # Die alte Fassung ist wieder ganz da, nur in der Sicherung blieb ein Rest
            self._log_panel.add_log("info", f"{ziel}: {exc}")
        except (OSError, shutil.Error) as exc:
            QMessageBox.warning(self, tr("updates.title"),
                                tr("updates.restore_failed", path=str(ziel), reason=str(exc)))
            return
        self._log_panel.add_log("info", tr("updates.restored", name=dest.name))

    # ── Ueberspringen ────────────────────────────────────────────────

    def _ctx_update_skip(self, row: int, skip: bool = True) -> None:
        entry = self._entry_for_row(row)
        if entry is not None:
            self._update_skip_entry(entry, skip)

    def _update_skip_entry(self, entry, skip: bool = True) -> None:
        """Version überspringen bzw. wieder anbieten (Mod-Liste und Kleiderschrank)."""
        if skip and not entry.newest_version:
            return
        from anvil.core.mod_metadata import write_meta_ini
        write_meta_ini(entry.install_path,
                       {"ignoredVersion": entry.newest_version if skip else ""})
        self._reload_mod_list()
        if skip:
            self.statusBar().showMessage(
                tr("updates.skipped", name=entry.display_name or entry.name,
                   version=entry.newest_version), 5000)
