"""Hauptfenster: eigene Update-Pruefung fuer Frameworks."""

from __future__ import annotations

import time
from datetime import date
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from anvil._mainwindow.helpers import _active_instance_paths, _stop_workers
from anvil.core import framework_state, framework_updates
from anvil.core.framework_updates import FwRef, best_version, is_newer
from anvil.core.nexus_updates import CheckStats, NexusClient
from anvil.core.subprocess_env import host_open_url
from anvil.core.translator import tr

# Laeuft das Spiel, wartet die Installation so lange und versucht es erneut
_WARTEN_MS = 15000


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def _gehoert_zu(meta: dict, fw) -> bool:
    """meta.ini gehoert zum Framework -- ein Paket, das es nur mitbringt, hat eine eigene Nummer."""
    mod_id = next((str(v).strip() for k, v in meta.items() if k.lower() == "modid"), "")
    return mod_id in ("", "0", str(getattr(fw, "nexus_id", "")))


class _FwUpdateWorker(QThread):
    done = Signal(object, object, object)   # (worker, Ergebnisse, CheckStats)

    def __init__(self, api_key: str, game: str, refs: list[FwRef], parent=None):
        super().__init__(parent)
        from anvil._mainwindow.updates import _user_agent
        self._client = NexusClient(api_key, _user_agent())
        self._game = game
        self._refs = refs
        self.instance = None
        self.quiet = True
        self.daily = False

    def stop(self) -> None:
        self._client.stop = True

    def run(self) -> None:
        ergebnisse, stats = [], CheckStats()
        try:
            ergebnisse, stats = framework_updates.run_check(
                self._client, self._game, self._refs)
        except Exception as exc:  # noqa: BLE001 -- der Worker darf nie haengen bleiben
            stats.fehler.append(str(exc))
        finally:
            self.done.emit(self, ergebnisse, stats)


class _FwUpdatesMixin:

    # ── Installierte Versionen ────────────────────────────────────────

    def _fw_log_roots(self) -> list[Path]:
        roots: list[Path] = []
        if self._current_game_path:
            roots.append(Path(self._current_game_path))
        if self._current_instance_path is not None:
            try:
                roots.append(_active_instance_paths(self).overwrite)
            except RuntimeError:
                pass
        return roots

    def _fw_installed_versions(self) -> dict[str, str]:
        """{Framework-Name: Version}.

        Ist das Log juenger als die letzte Installation ueber Anvil (installed_at),
        gilt nur das Log -- es zeigt, was das Spiel wirklich geladen hat. Sonst das
        Hoechste aus Log, Installation und meta.ini (ein Update ueber Anvil steht
        so schon vor dem naechsten Spielstart da).
        """
        plugin = self._current_plugin
        inst = self._current_instance_path
        if plugin is None or inst is None:
            return {}
        merk = getattr(self, "_fw_versions_memo", None)
        if merk and merk[0] == inst and time.monotonic() - merk[1] < 2.0:
            return merk[2]
        roots = self._fw_log_roots()
        try:
            aus_log = plugin.read_framework_versions(roots) or {}
            log_zeit = plugin.read_framework_log_times(roots) or {}
        except Exception:  # noqa: BLE001 -- ein kaputtes Log darf die Liste nicht stoppen
            aus_log, log_zeit = {}, {}
        zustand = framework_state.load(inst)
        get_managed = getattr(plugin, "managed_framework_mods", None)
        verwaltet = get_managed() if callable(get_managed) else {}
        from anvil.core.mod_metadata import read_meta_ini
        mods = _active_instance_paths(self).mods
        versionen: dict[str, str] = {}
        for fw in plugin.all_framework_mods():
            schluessel = fw.name.lower()
            eintrag = zustand.get(fw.name) or {}
            im_log = best_version(aus_log.get(schluessel, ""))
            # Nach dem letzten Spielstart nichts mehr installiert: das Log weiss es.
            # .meta und meta.ini tragen nur die Version der Mod-Seite.
            if im_log and log_zeit.get(schluessel, 0) > _zahl(eintrag.get("installed_at")):
                versionen[fw.name] = im_log
                continue
            kandidaten = [im_log, str(eintrag.get("version", ""))]
            for ordner in verwaltet.get(schluessel, []):
                try:
                    meta = read_meta_ini(mods / ordner)
                except OSError:
                    continue
                if _gehoert_zu(meta, fw):
                    kandidaten.append(meta.get("version", ""))
            v = best_version(*kandidaten)
            if v:
                versionen[fw.name] = v
        self._fw_versions_memo = (inst, time.monotonic(), versionen)
        return versionen

    def _fw_game_version(self) -> str:
        plugin = self._current_plugin
        if plugin is None:
            return ""
        try:
            return plugin.read_game_version(self._fw_log_roots()) or ""
        except Exception:  # noqa: BLE001
            return ""

    def _fw_update_for(self, name: str, installed: str):
        """Gefundenes Update dieses Frameworks, oder None."""
        if self._current_instance_path is None:
            return None
        res = self._fw_update_results().get(name)
        if res is not None and res.file_id and is_newer(res.newest, installed):
            return res
        return None

    def _fw_update_results(self) -> dict:
        inst = self._current_instance_path
        merk = getattr(self, "_fw_results_memo", None)
        if merk and merk[0] == inst:
            return merk[1]
        daten = framework_updates.load(inst) if inst is not None else {}
        self._fw_results_memo = (inst, daten)
        return daten

    # ── Pruefen ───────────────────────────────────────────────────────

    def _fw_updates_daily(self) -> None:
        """Einmal am Tag beim Start von selbst nachsehen."""
        if not self._updates_allowed() or self._current_instance_path is None:
            return
        schluessel = f"FwUpdates/last_check/{self._current_instance_path.name}"
        if self._settings().value(schluessel, "") == date.today().isoformat():
            return
        self._fw_updates_check(quiet=True, daily=True)

    def _fw_updates_check(self, quiet: bool, daily: bool = False) -> bool:
        if getattr(self, "_bg3_installer", None) is not None:
            return False  # BG3 hat eine eigene Framework-Liste
        if getattr(self, "_fw_updates_worker", None) is not None:
            if not quiet:
                self.statusBar().showMessage(tr("fwupd.already_running"), 5000)
            return False
        if not self._nexus_api.has_api_key():
            if not quiet:
                QMessageBox.warning(self, tr("fwupd.title"), tr("status.nexus_api_key_missing"))
            return False
        slug = self._updates_slug()
        plugin = self._current_plugin
        if not slug or plugin is None or self._current_instance_path is None:
            return False
        versionen = self._fw_installed_versions()
        refs = [FwRef(name=fw.name, mod_id=fw.nexus_id, version=versionen.get(fw.name, ""))
                for fw, installed in plugin.get_installed_frameworks()
                if installed and fw.nexus_id > 0]
        if not refs:
            if not quiet:
                self.statusBar().showMessage(tr("fwupd.nothing"), 8000)
            return False
        worker = _FwUpdateWorker(self._nexus_api.api_key(), slug, refs, parent=self)
        worker.instance = self._current_instance_path
        worker.quiet = quiet
        worker.daily = daily
        worker.done.connect(self._on_fw_updates_done)
        worker.finished.connect(worker.deleteLater)
        self._fw_updates_worker = worker
        if not quiet:
            self.statusBar().showMessage(tr("fwupd.checking"), 0)
        worker.start()
        return True

    def _on_fw_updates_done(self, worker, ergebnisse, stats) -> None:
        if worker is not getattr(self, "_fw_updates_worker", None):
            return  # angehalten (Instanzwechsel, Beenden)
        self._fw_updates_worker = None
        if worker.instance != self._current_instance_path:
            return
        if ergebnisse:
            framework_updates.save(worker.instance, ergebnisse)
            self._fw_results_memo = None
        if (worker.daily and not stats.abgebrochen and not stats.gestoppt
                and (ergebnisse or not stats.fehler)):
            self._settings().setValue(
                f"FwUpdates/last_check/{worker.instance.name}", date.today().isoformat())
        self._fw_refresh_panel()
        self._fw_updates_report(worker, stats)
        self._game_patch_fw_asked = True     # frisch geprueft: nicht gleich nochmal
        self._game_patch_refresh()

    def _fw_pending_updates(self) -> list[tuple[str, str]]:
        plugin = self._current_plugin
        if plugin is None:
            return []
        versionen = self._fw_installed_versions()
        funde = []
        for fw, installed in plugin.get_installed_frameworks():
            if not installed:
                continue
            res = self._fw_update_for(fw.name, versionen.get(fw.name, ""))
            if res is not None:
                funde.append((fw.name, res.newest))
        return funde

    def _fw_updates_report(self, worker, stats) -> None:
        if stats.gestoppt:
            return
        funde = self._fw_pending_updates()
        if stats.abgebrochen:
            text = tr("updates.rate_limit")
        elif stats.fehler and not stats.geprueft:
            text = tr("fwupd.failed", reason=stats.fehler[0])
        elif funde:
            liste = ", ".join(f"{n} {v}" for n, v in funde)
            text = tr("fwupd.found", count=len(funde), list=liste)
        else:
            text = tr("fwupd.none")
        if stats.fehler and stats.geprueft:
            text += " " + tr("fwupd.some_failed", count=len(stats.fehler))
        self.statusBar().showMessage(text, 10000)
        self._log_panel.add_log("info", text)
        for fehler in stats.fehler:
            self._log_panel.add_log("warning", f"{tr('fwupd.title')}: {fehler}")
        if funde or stats.abgebrochen or not worker.quiet:
            level = "warning" if stats.abgebrochen or (stats.fehler and not stats.geprueft) else "info"
            self._notification_center.add(level, tr("fwupd.title"), text)
        gemeldet = self._fw_updates_notified  # sonst legt jede Pruefung von Hand neue an
        for name, version in funde:
            if (worker.instance, name, version) in gemeldet:
                continue
            gemeldet.add((worker.instance, name, version))
            # Klick oeffnet das Update-Fenster -- unter dem Glas gibt es kein Rechtsklick-Menue
            self._notification_center.add(
                "info", tr("fwupd.get", version=version), name,
                action=lambda n=name: self._fw_update_get_by_name(n))

    def _fw_refresh_panel(self) -> None:
        plugin = self._current_plugin
        if (plugin is None or self._current_instance_path is None
                or getattr(self, "_bg3_installer", None) is not None):
            return
        self._fw_versions_memo = None
        fw_list = [self._build_fw_dict(fw, installed)
                   for fw, installed in plugin.get_installed_frameworks()]
        self._mod_list_view.load_frameworks(fw_list)

    def _fw_updates_stop(self, wait: bool = True) -> None:
        """Laufende Pruefung anhalten; beim Beenden auch abwarten."""
        worker = getattr(self, "_fw_updates_worker", None)
        self._fw_updates_worker = None
        self._fw_results_memo = None
        self._fw_versions_memo = None
        self._fw_updates_stopped = _stop_workers(
            worker, getattr(self, "_fw_updates_stopped", []), wait)

    # ── Holen ────────────────────────────────────────────────────────

    def _fw_update_get_by_name(self, name: str) -> None:
        plugin = self._current_plugin
        installiert = [f for f, drin in plugin.get_installed_frameworks()
                       if drin] if plugin is not None else []
        fw = next((f for f in installiert if f.name == name), None)
        daten = self._build_fw_dict(fw, True) if fw is not None else {}
        if daten.get("update"):
            self._fw_update_get(daten)
        else:
            self.statusBar().showMessage(tr("fwupd.none"), 5000)

    def _fw_update_get(self, fw_data: dict) -> None:
        if not self._downloads_ready():
            return
        name = fw_data.get("name", "")
        installiert = fw_data.get("version", "")
        res = self._fw_update_for(name, installiert)
        if res is None:
            return
        if not self._game_patch_fw_update_ok(name, res):
            return
        from anvil.dialogs.framework_update_dialog import FrameworkUpdateDialog
        slug = self._updates_slug() or "site"
        seite = f"https://www.nexusmods.com/{slug}/mods/{res.mod_id}?tab=files"
        dlg = FrameworkUpdateDialog(
            self, name=name, installed=installiert, newest=res.newest,
            game_version=self._fw_game_version(), changelog=res.changelog, page_url=seite)
        angenommen = dlg.exec() == QDialog.DialogCode.Accepted
        dlg.deleteLater()
        if not angenommen:
            return
        schluessel = (res.mod_id, res.file_id)
        self._fw_update_requests[schluessel] = name
        if self._update_is_loading(schluessel):
            self.statusBar().showMessage(tr("updates.already_loading"), 5000)
            return
        from anvil.core.nxm_handler import NxmLink
        self._handle_nxm_link(NxmLink(game=slug, mod_id=res.mod_id, file_id=res.file_id))

    def _fw_update_download_failed(self, tag: str, message: str) -> bool:
        """Download-Link abgelehnt: ohne Premium die Dateiseite oeffnen."""
        try:
            _, game, mod_id, file_id = tag.split(":")
            schluessel = (int(mod_id), int(file_id))
        except ValueError:
            return False
        name = self._fw_update_requests.pop(schluessel, None)
        if name is None:
            return False
        getattr(self, "_pending_nxm_links", {}).pop(schluessel, None)
        self._log_panel.add_log("info", f"Nexus: {message}")
        if "403" not in message:
            self.statusBar().showMessage(tr("updates.download_failed", reason=message), 10000)
            return True
        # Selbst geladen: die naechste Datei dieses Frameworks wird es
        self._fw_update_mod_requests[schluessel[0]] = (name, time.time())
        host_open_url(f"https://www.nexusmods.com/{game}/mods/{schluessel[0]}"
                      f"?tab=files&file_id={schluessel[1]}")
        QMessageBox.information(self, tr("fwupd.title"), tr("fwupd.manual_download"))
        return True

    def _fw_update_name_for(self, archiv: Path) -> str:
        from anvil._mainwindow.updates import _read_dl_meta
        mod_id, file_id = _read_dl_meta(archiv)
        name = self._fw_update_requests.get((mod_id, file_id))
        if name:
            return name
        eintrag = self._fw_update_mod_requests.get(mod_id)
        if eintrag and time.time() - eintrag[1] < 24 * 3600:
            return eintrag[0]
        return ""

    def _on_fw_update_download_finished(self, _download_id: int, save_path: str) -> None:
        archiv = Path(save_path)
        if self._fw_update_name_for(archiv):
            QTimer.singleShot(0, lambda a=archiv: self._fw_update_install_later(a))

    def _fw_mark_installed(self, name: str, version: str) -> None:
        """Version der geholten Datei eintragen.

        Die .meta des Downloads traegt die Version der Mod-Seite (oder nichts, wenn
        die Mod-Info noch nicht da war) -- die kann von der Datei abweichen.
        """
        inst = self._current_instance_path
        if not version or inst is None:
            return
        framework_state.set_entry(inst, name, version=version, installed_at=int(time.time()))
        plugin = self._current_plugin
        get_managed = getattr(plugin, "managed_framework_mods", None)
        fw = next((f for f in plugin.all_framework_mods() if f.name == name), None) \
            if plugin is not None else None
        if callable(get_managed) and fw is not None:
            from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
            mods = _active_instance_paths(self).mods
            for ordner in get_managed().get(name.lower(), []):
                ziel = mods / ordner
                try:
                    passt = ziel.is_dir() and _gehoert_zu(read_meta_ini(ziel), fw)
                except OSError:
                    continue
                if passt:
                    write_meta_ini(ziel, {"version": version, "newestVersion": version})
        self._fw_versions_memo = None

    def _fw_update_install_later(self, archiv: Path) -> None:
        name = self._fw_update_name_for(archiv)
        if not name:
            return  # Instanz gewechselt oder schon erledigt
        if self._game_running or self._game_panel.is_game_running():
            self.statusBar().showMessage(tr("fwupd.after_game", name=name), _WARTEN_MS)
            QTimer.singleShot(_WARTEN_MS, lambda a=archiv: self._fw_update_install_later(a))
            return
        if QApplication.activeModalWidget() is not None:
            QTimer.singleShot(3000, lambda a=archiv: self._fw_update_install_later(a))
            return
        from anvil._mainwindow.updates import _read_dl_meta
        mod_id, file_id = _read_dl_meta(archiv)
        self._fw_update_requests.pop((mod_id, file_id), None)
        self._fw_update_mod_requests.pop(mod_id, None)
        if not archiv.is_file():
            return
        if not self._try_install_as_framework(archiv, expect=name):
            QMessageBox.warning(self, tr("fwupd.title"), tr("fwupd.not_framework", name=name))
            return
        res = self._fw_update_results().get(name)
        if res is not None and (res.mod_id, res.file_id) == (mod_id, file_id):
            self._fw_mark_installed(name, res.newest)
        self._fw_refresh_panel()
        self._game_panel.refresh_downloads()
