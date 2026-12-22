"""Hauptfenster: Spiel-Patches (Cyberpunk) -- Fragen vor Updates und vor dem Spielstart.

Anvil kennt die installierte Spielversion (RED4ext-Log, Steam) und die neueste
(Steam-Neuigkeiten). Ist das Spiel aelter als der neueste Patch, fragt Anvil,
bevor es ein Mod- oder Framework-Update holt, das wohl schon fuer den neuen
Patch gemacht ist, und bevor Steam das Spiel aktualisiert, solange Frameworks
noch kein Update dafuer haben.
"""

from __future__ import annotations

import time
from datetime import date

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from anvil._mainwindow.helpers import _main, _stop_workers
from anvil.core import game_patch as gp
from anvil.core.translator import tr

SETTING_ONLINE = "ModList/game_patch_check"


class _GamePatchWorker(QThread):
    done = Signal(object, object, str)   # (worker, Patch oder None, Fehler)

    def __init__(self, appid: int, parent=None):
        super().__init__(parent)
        self._appid = appid
        self.instance = None

    def stop(self) -> None:
        pass  # eine einzige Abfrage mit Zeitlimit -- endet von selbst

    def run(self) -> None:
        from anvil._mainwindow.updates import _user_agent
        try:
            patch = gp.patch_from_news(gp.fetch_news(self._appid, _user_agent()))
            self.done.emit(self, patch, "")
        except Exception as exc:  # noqa: BLE001 -- ohne Netz geht es eben ohne
            self.done.emit(self, None, str(exc))


class _GamePatchMixin:

    # ── Grundlagen ───────────────────────────────────────────────────

    def _game_patch_active(self) -> bool:
        plugin = self._current_plugin
        return (plugin is not None and bool(getattr(plugin, "GamePatchWatch", False))
                and self._current_instance_path is not None
                and getattr(self, "_bg3_installer", None) is None)

    def _game_patch_online(self) -> bool:
        return bool(self._settings().value(SETTING_ONLINE, True, type=bool))

    def _game_patch_state(self) -> dict:
        """AppState aus Steam ({} bei GOG/Epic oder ohne Datei)."""
        plugin = self._current_plugin
        try:
            steam = plugin is not None and plugin.detectedStore() == "steam"
        except Exception:  # noqa: BLE001
            steam = False
        if not steam:
            return {}
        return gp.read_appmanifest(self._current_game_path, gp.steam_appid(plugin))

    def _game_patch_versions(self) -> tuple[str, gp.Patch]:
        """(installierte Version, neuester Patch) -- "" bzw. leer, wenn unbekannt."""
        inst = self._current_instance_path
        if not self._game_patch_active():
            return "", gp.Patch()
        daten = gp.load(inst)
        patch = gp.cached_patch(daten)
        from anvil.core.framework_logs import log_time, red4ext_log
        roots = self._fw_log_roots()
        log_v = self._fw_game_version()
        log_pfad = red4ext_log(roots)
        zeit = log_time(log_pfad)
        state = self._game_patch_state()
        log = daten.get("log") if isinstance(daten.get("log"), dict) else {}
        builds = daten.get("builds") if isinstance(daten.get("builds"), dict) else {}
        if log_v and zeit and log.get("mtime") != zeit:
            # Neues Log: die buildid von jetzt ist die, mit der das Spiel lief
            build = str(state.get("buildid") or "")
            try:
                aktualisiert = int(state.get("LastUpdated") or 0)
            except (TypeError, ValueError):
                aktualisiert = 0
            start = gp.red4ext_started(log_pfad)
            if aktualisiert and start and aktualisiert > start:
                # Steam hat erst nach diesem Spielstart aktualisiert: die buildid
                # von jetzt gehoert nicht zu dieser Version
                build = gp.BUILD_UNKNOWN
            daten["log"] = {"mtime": zeit, "version": log_v, "buildid": build}
            if build and build != gp.BUILD_UNKNOWN:
                builds[build] = log_v
                daten["builds"] = builds
            gp.save(inst, daten)
            log = daten["log"]
        installiert = gp.installed_version(log_v, str(log.get("buildid") or ""), state, patch,
                                           builds)
        return installiert, patch

    def _game_patch_newer(self) -> tuple[str, gp.Patch] | None:
        """(installiert, Patch), wenn es einen neueren Patch gibt, sonst None."""
        installiert, patch = self._game_patch_versions()
        if patch.version and installiert and gp.is_newer_game(patch.version, installiert):
            return installiert, patch
        return None

    # ── Einmal am Tag ────────────────────────────────────────────────

    def _game_patch_daily(self) -> None:
        if not self._game_patch_active():
            return
        self._game_patch_scan_logs()
        inst = self._current_instance_path
        schluessel = f"GamePatch/last_check/{inst.name}"
        if (not self._game_patch_online()
                or self._settings().value(schluessel, "") == date.today().isoformat()
                or getattr(self, "_game_patch_worker", None) is not None):
            self._game_patch_refresh(announce=True)
            return
        worker = _GamePatchWorker(gp.steam_appid(self._current_plugin), parent=self)
        worker.instance = inst
        worker.done.connect(self._on_game_patch_news)
        worker.finished.connect(worker.deleteLater)
        self._game_patch_worker = worker
        worker.start()

    def _on_game_patch_news(self, worker, patch, fehler: str) -> None:
        if worker is not getattr(self, "_game_patch_worker", None):
            return
        self._game_patch_worker = None
        inst = worker.instance
        if inst != self._current_instance_path:
            return
        if patch is not None and patch.version:
            daten = gp.load(inst)
            daten["patch"] = {"version": patch.version, "date": patch.date,
                              "checked": int(time.time())}
            gp.save(inst, daten)
        if not fehler:
            # Auch ohne erkannte Ueberschrift: heute nicht nochmal fragen
            self._settings().setValue(f"GamePatch/last_check/{inst.name}",
                                      date.today().isoformat())
        else:
            self._log_panel.add_log("warning", f"{tr('gamepatch.title')}: {fehler}")
        self._game_patch_refresh(announce=True)

    def _game_patch_stop(self, wait: bool = True) -> None:
        worker = getattr(self, "_game_patch_worker", None)
        self._game_patch_worker = None
        self._game_patch_fw_asked = False
        self._game_patch_announce_later = False
        self._game_patch_stopped = _stop_workers(
            worker, getattr(self, "_game_patch_stopped", []), wait)

    # ── Frameworks ───────────────────────────────────────────────────

    def _game_patch_frameworks(self, patch: gp.Patch) -> tuple[list[str], bool]:
        """(Frameworks ohne Update fuer den Patch, ob Anvil das Datum noch nicht kennt).

        Nur Frameworks mit Programmteil (DLL, ASI, EXE) -- reine Lua- oder
        Skript-Frameworks brechen bei einem Patch nicht.
        """
        plugin = self._current_plugin
        if plugin is None:
            return [], False
        ergebnisse = self._fw_update_results()
        lief = gp.load(self._current_instance_path).get("fw_ok") or {}
        fehlen, unbekannt = [], False
        for fw, installiert in plugin.get_installed_frameworks():
            if (not installiert or getattr(fw, "nexus_id", 0) <= 0
                    or not gp.framework_sensitive(fw)):
                continue
            schon = str(lief.get(fw.name.lower()) or "") if isinstance(lief, dict) else ""
            if schon and not gp.is_newer_game(patch.version, schon):
                continue   # lief schon mit dieser Spielversion
            res = ergebnisse.get(fw.name)
            if res is not None and gp.mentions_game(getattr(res, "mentions", ""), patch.version):
                continue   # die Datei nennt den Patch
            if res is None or not getattr(res, "uploaded", 0):
                unbekannt = True
                fehlen.append(fw.name)
                continue
            if patch.date and res.uploaded >= patch.date:
                continue
            fehlen.append(fw.name)
        return fehlen, unbekannt

    # ── Hinweise ─────────────────────────────────────────────────────

    def _game_patch_refresh(self, announce: bool = False) -> None:
        """Neuer Patch: einmal Fenster + Glocke; spaeter „bereit“-Meldungen."""
        if not self._game_patch_active():
            return
        installiert, patch = self._game_patch_versions()
        if patch.version:
            # Auch auf dem neuesten Patch: dort haben die Mods ihre Sanduhr
            self._game_patch_mods_ready(patch)
        if not (installiert and patch.version and gp.is_newer_game(patch.version, installiert)):
            return
        announce = announce or getattr(self, "_game_patch_announce_later", False)
        self._game_patch_announce_later = False
        if getattr(self, "_fw_updates_worker", None) is not None:
            # Framework-Pruefung laeuft: ihr Ende ruft uns wieder
            self._game_patch_announce_later = announce
            return
        fehlen, unbekannt = self._game_patch_frameworks(patch)
        if unbekannt and not getattr(self, "_game_patch_fw_asked", False):
            # Altes Ergebnis ohne Datum: einmal frisch nachsehen, dann weiter
            self._game_patch_fw_asked = True
            if self._updates_allowed() and self._fw_updates_check(quiet=True):
                self._game_patch_announce_later = announce
                return
        s = self._settings()
        name = self._current_instance_path.name
        if announce and s.value(f"GamePatch/announced/{name}", "") != patch.version:
            s.setValue(f"GamePatch/announced/{name}", patch.version)
            if not fehlen:
                s.setValue(f"GamePatch/fw_ready/{name}", patch.version)
            self._game_patch_announce(installiert, patch, fehlen)
        elif not fehlen and s.value(f"GamePatch/fw_ready/{name}", "") != patch.version:
            s.setValue(f"GamePatch/fw_ready/{name}", patch.version)
            self._notification_center.add(
                "info", tr("gamepatch.title"),
                tr("gamepatch.fw_all_ready", version=patch.version))

    def _game_patch_waiting_count(self, patch: gp.Patch) -> int:
        """Mods mit RED4ext-Plugin, die noch kein Update nach dem Patch haben."""
        zahl = 0
        for e in self._current_mod_entries:
            if (e.is_separator or getattr(e, "is_foreign", False) or not e.enabled
                    or self._game_patch_sensitivity(e) != gp.REASON_DLL):
                continue
            hoch = getattr(e, "newest_uploaded", 0) or getattr(e, "nexus_updated", 0) or 0
            if not (hoch and patch.date and hoch >= patch.date):
                zahl += 1
        return zahl

    def _game_patch_announce(self, installiert: str, patch: gp.Patch, fehlen: list[str]) -> None:
        if fehlen:
            text = tr("gamepatch.new_patch_missing", version=patch.version,
                      installed=installiert, list="\n".join(f"• {n}" for n in fehlen))
        else:
            text = tr("gamepatch.new_patch_ready", version=patch.version, installed=installiert)
        mods = self._game_patch_waiting_count(patch)
        if mods:
            text += "\n\n" + tr("gamepatch.new_patch_mods", count=mods, version=patch.version)
        text += "\n\n" + tr("gamepatch.steam_tip")
        self._notification_center.add("warning" if fehlen else "info",
                                      tr("gamepatch.new_patch_title", version=patch.version),
                                      text)
        self._log_panel.add_log("warning" if fehlen else "info", text.split("\n")[0])
        QTimer.singleShot(0, lambda t=text, v=patch.version: self._game_patch_window(v, t))

    def _game_patch_window(self, version: str, text: str) -> None:
        if QApplication.activeModalWidget() is not None:
            QTimer.singleShot(3000, lambda: self._game_patch_window(version, text))
            return
        QMessageBox.information(self, tr("gamepatch.new_patch_title", version=version), text)

    def _game_patch_mods_ready(self, patch: gp.Patch) -> None:
        """Alle Mods, die auf den Patch warten, haben ein Update dafuer: einmal melden."""
        wartend = [e for e in self._current_mod_entries
                   if getattr(e, "waits_for_game", "")
                   and not gp.is_newer_game(e.waits_for_game, patch.version)]
        self._game_patch_fill_since(wartend, patch)
        if not wartend or not all(self._game_patch_has_update_for(e, patch) for e in wartend):
            return
        s = self._settings()
        schluessel = f"GamePatch/mods_ready/{self._current_instance_path.name}"
        if s.value(schluessel, "") == patch.version:
            return
        s.setValue(schluessel, patch.version)
        self._notification_center.add(
            "info", tr("gamepatch.title"),
            tr("gamepatch.mods_all_ready", version=patch.version, count=len(wartend)))

    def _game_patch_fill_since(self, wartend: list, patch: gp.Patch) -> None:
        """Sanduhr von vor der Steam-Antwort: Patch-Datum nachtragen."""
        from anvil.core.mod_metadata import write_meta_ini
        if not patch.date:
            return
        for e in wartend:
            if getattr(e, "waits_since", 0) or e.install_path is None \
                    or not gp.same_game(e.waits_for_game, patch.version):
                continue
            try:
                write_meta_ini(e.install_path, {gp.META_SINCE: str(patch.date)})
            except OSError:
                continue
            e.waits_since = patch.date
            self._game_patch_update_row(e)

    def _game_patch_has_update_for(self, entry, patch: gp.Patch) -> bool:
        from anvil.models.mod_list_model import mod_entry_to_row
        zeile = mod_entry_to_row(entry)
        if zeile.game_wait_ready:
            return True       # Update da oder schon installiert
        if not zeile.update_info:
            return False
        hoch = getattr(entry, "newest_uploaded", 0) or getattr(entry, "nexus_updated", 0) or 0
        datum = patch.date or getattr(entry, "waits_since", 0)
        return bool(hoch and datum and hoch >= datum)

    # ── Vor einem Update ─────────────────────────────────────────────

    def _game_patch_sensitivity(self, entry) -> str:
        pfad = getattr(entry, "install_path", None)
        if pfad is None:
            return ""
        try:
            schluessel = (str(pfad), pfad.stat().st_mtime_ns)
        except OSError:
            return ""
        merk = getattr(self, "_game_patch_sens_cache", None)
        if merk is None:
            merk = self._game_patch_sens_cache = {}
        if schluessel not in merk:
            merk[schluessel] = gp.sensitivity(pfad)
        return merk[schluessel]

    def _game_patch_entry_risk(self, entry, versionen=None) -> str:
        """Patch-Version, fuer die das Update der Mod wohl gemacht ist, sonst ""."""
        if not self._game_patch_active():
            return ""
        installiert, patch = versionen or self._game_patch_versions()
        if not patch.version or not gp.is_newer_game(patch.version, installiert or ""):
            return ""
        hoch = getattr(entry, "newest_uploaded", 0) or getattr(entry, "nexus_updated", 0) or 0
        if gp.update_risk(installiert, patch, bool(self._game_patch_sensitivity(entry)),
                          hoch, getattr(entry, "newest_game_versions", "")):
            return patch.version
        return ""

    def _game_patch_confirm(self, titel: str, text: str, nein: str, ja: str) -> bool:
        """Warnung mit zwei Knoepfen; vorgewaehlt ist der sichere (nein)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(titel)
        box.setText(text)
        sicher = box.addButton(nein, QMessageBox.ButtonRole.RejectRole)
        trotzdem = box.addButton(ja, QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(sicher)
        box.exec()
        return box.clickedButton() is trotzdem

    def _game_patch_ask(self, name: str, version: str, installiert: str) -> bool:
        return self._game_patch_confirm(
            tr("gamepatch.update_title"),
            tr("gamepatch.update_text", name=name, version=version, installed=installiert),
            tr("gamepatch.skip"), tr("gamepatch.get_anyway"))

    def _game_patch_update_ok(self, entry) -> bool:
        """Vor einem einzelnen Mod-Update: passt es zur Spielversion?"""
        versionen = self._game_patch_versions() if self._game_patch_active() else None
        risiko = self._game_patch_entry_risk(entry, versionen) if versionen else ""
        if not risiko:
            return True
        return self._game_patch_ask(entry.display_name or entry.name, risiko, versionen[0])

    def _game_patch_fw_update_ok(self, name: str, res) -> bool:
        """Vor einem Framework-Update: Frameworks sind immer betroffen."""
        neuer = self._game_patch_newer() if self._game_patch_active() else None
        if neuer is None:
            return True
        installiert, patch = neuer
        hoch = getattr(res, "uploaded", 0) or 0
        nennt = getattr(res, "mentions", "") or ""
        # Datum unbekannt (Pruefung von frueher): lieber fragen
        if hoch and not gp.update_risk(installiert, patch, True, hoch, nennt):
            return True
        return self._game_patch_ask(name, patch.version, installiert)

    # ── Vor dem Spielstart ───────────────────────────────────────────

    def _launch_allowed(self) -> bool:
        """Launch-Guard des Spielfelds: Default-Sperre, dann die Patch-Frage."""
        if self._default_launch_blocked() or not self._game_patch_launch_ok():
            return False
        # WEAVE liest „Neu“ nur beim Start
        _main(self, "_wn_before_launch")
        return True

    def _game_patch_launch_ok(self) -> bool:
        """Steam wuerde das Spiel jetzt aktualisieren: vorher fragen."""
        if not self._game_patch_active():
            return True
        # Nur der Start des Spiels ueber Steam laesst Steam aktualisieren
        plugin = self._current_plugin
        if (self._game_panel.selected_binary() != getattr(plugin, "GameBinary", "")
                or getattr(plugin, "GameLaunchViaProton", False)):
            return True
        if not gp.steam_update_pending(self._game_patch_state()):
            return True
        neuer = self._game_patch_newer()
        if neuer is not None:
            installiert, patch = neuer
            fehlen, _ = self._game_patch_frameworks(patch)
            if not fehlen:
                return True
            text = tr("gamepatch.launch_text", version=patch.version, installed=installiert,
                      count=len(fehlen), list="\n".join(f"• {n}" for n in fehlen))
        else:
            text = tr("gamepatch.launch_text_unknown")
        return self._game_patch_confirm(tr("gamepatch.launch_title"), text,
                                        tr("gamepatch.launch_no"), tr("gamepatch.launch_yes"))
