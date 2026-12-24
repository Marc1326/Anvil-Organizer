"""Hauptfenster: Crash-Helper (nur Cyberpunk 2077).

Menue-Eintrag, Sichern der Logs nach jedem Spiel, Glocke bei neuem Absturz,
Grafikspeicher waehrend des Spiels und das Halbieren. Das Fenster selbst
liegt in ``anvil/dialogs/_crash_help_window/`` und spricht nur mit dem Anbieter
``CrashHelpProvider`` -- nie direkt mit dem Hauptfenster.
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Signal

from anvil._mainwindow.helpers import _main, _active_instance_paths, _stop_workers, in_whole_list
from anvil.core.crash import analysis, archive, bisect, inventory, order_check, overlap, reports, sessions
from anvil.core.crash.locate import ModLocator
from anvil.core.crash.logs import ACR_PROGRAM
from anvil.core.crash.vram import VramSampler
from anvil.core.translator import tr

GAME = "cyberpunk2077"
NEXUS_MOD_URL = "https://www.nexusmods.com/{game}/mods/{id}"
END_DELAY_MS = 20_000   # Absturzberichte werden noch geschrieben, wenn das Spiel schon weg ist
_FW_FILE_LIMIT = 5000


class _ScanInput:
    """Alles, was die Auswertung braucht -- auf dem UI-Faden gesammelt (nur Billiges)."""

    def __init__(self, **kw):
        self.base: Path = kw["base"]
        self.roots: list[Path] = kw["roots"]
        self.queue: Path | None = kw["queue"]
        self.running: bool = kw["running"]
        self.read_game_version = kw["read_game_version"]   # Aufruf im Hintergrund
        self.mod_files: dict[str, list[str]] = kw["mod_files"]
        self.arrival_files: dict[str, list[str]] = kw.get("arrival_files", {})
        self.numbered: dict[str, set[str]] = kw.get("numbered", {})
        self.mods_dir: Path | None = kw.get("mods_dir")
        self.requirements_file: Path | None = kw.get("requirements_file")
        self.nexus_domain: str = kw.get("nexus_domain", "")
        self.fw_folders: dict[str, Path] = kw["fw_folders"]
        self.mods: list[analysis.ModInfo] = kw["mods"]
        self.fw_versions: dict[str, str] = kw["fw_versions"]
        self.archive_now: bool = kw.get("archive_now", True)
        self.game_ended: bool = kw.get("game_ended", False)
        self.order_mods: list = kw.get("order_mods", [])   # order_check.OrderMod des offenen Profils


class _CrashScanWorker(QThread):
    done = Signal(object, object, object)   # (worker, Result | None, neue Stempel)

    def __init__(self, data: _ScanInput, parent=None):
        super().__init__(parent)
        self._data = data
        self._abort = False
        self.notify = False
        self.instance: Path | None = None
        self.callbacks: list = []

    def stop(self) -> None:
        self._abort = True

    def _fw_files(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for name, folder in self._data.fw_folders.items():
            files: list[str] = []
            try:
                for p in folder.rglob("*"):
                    if p.is_file():
                        files.append(p.relative_to(folder).as_posix())
                        if len(files) >= _FW_FILE_LIMIT:
                            break
            except OSError:
                continue
            out[name] = files
        return out

    def _mod_meta(self) -> tuple[dict[str, float], dict[str, int]]:
        """Installationszeit und Nexus-Nummer aller verglichenen Mods (meta.ini) --
        auch die, die nur im gespielten, nicht im offenen Profil stehen."""
        from anvil.core.mod_metadata import read_meta_ini
        times: dict[str, float] = {}
        ids: dict[str, int] = {}
        if self._data.mods_dir is None:
            return times, ids
        for name in self._data.arrival_files:
            if self._abort:
                break
            meta = read_meta_ini(self._data.mods_dir / name)
            raw = meta.get("installDate", "")
            try:
                times[name] = datetime.fromisoformat(raw).timestamp() if raw else 0.0
            except (ValueError, OverflowError, OSError):
                pass
            mod_id = str(meta.get("modid", "")).strip()
            if mod_id.isdigit() and int(mod_id) > 0:
                ids[name] = int(mod_id)
        return times, ids

    def _requires(self, ids: dict[str, int]) -> dict[str, list[str]]:
        """Mod -> installierte Mods, die sie laut Nexus zwingend braucht (gespeicherte Abfragen)."""
        from anvil.core import nexus_requirements
        path, domain = self._data.requirements_file, self._data.nexus_domain
        if path is None or not domain or not ids:
            return {}
        variants: dict[int, list[str]] = {}
        for name, mod_id in ids.items():
            variants.setdefault(mod_id, []).append(name)
        # mehrere installierte Fassungen einer Nexus-Mod: welche gemeint ist, weiss man nicht
        by_id = {i: names[0] for i, names in variants.items() if len(names) == 1}
        out: dict[str, list[str]] = {}
        for name, mod_id in ids.items():
            try:
                cached = nexus_requirements.load_cache(path, domain, mod_id) or []
            except (AttributeError, TypeError, ValueError):   # Datei hat eine fremde Form
                return {}
            # Autoren schreiben „Required“, „Hard Requirement“ … -- nur „optional“ zaehlt nicht
            need = [by_id[r.mod_id] for r in cached
                    if "requir" in r.notes.lower() and "optional" not in r.notes.lower()
                    and r.mod_id in by_id and by_id[r.mod_id] != name]
            if need:
                out[name] = need
        return out

    def _acr_installed(self, fw_files: dict[str, list[str]]) -> bool:
        d = self._data
        enabled = {m.name for m in d.mods if m.enabled}
        files = [f for name, fl in d.mod_files.items() if name in enabled for f in fl]
        files += [f for fl in fw_files.values() for f in fl]
        if any(f.lower().endswith("advancedcrashreporter.asi") for f in files):
            return True
        # von Hand installiert: Programmdatei im Spielordner (Logs in .overwrite zaehlen nicht)
        return any((root / ACR_PROGRAM).is_file() for root in d.roots)

    def run(self) -> None:
        d, result, new = self._data, None, []
        try:
            try:
                game_version = d.read_game_version() or ""
            except Exception:  # noqa: BLE001 -- ohne Version geht es auch
                game_version = ""
            if d.archive_now:
                new = archive.sync(d.base, d.roots, d.queue, running=d.running, now=time.time(),
                                   game_version=game_version, stop=lambda: self._abort,
                                   game_ended=d.game_ended)
            if not self._abort:
                fw_files = self._fw_files()
                times, ids = self._mod_meta()
                requires = self._requires(ids)
                result = analysis.Analyzer(
                    sessions.load_all(d.base), ModLocator(d.mod_files, fw_files), d.mods,
                    acr_installed=self._acr_installed(fw_files),
                    framework_versions=d.fw_versions, game_version=game_version,
                    arrival_files=d.arrival_files, numbered=d.numbered,
                    install_times=times, mods_dir=d.mods_dir, nexus_ids=ids,
                    requires=requires, fw_files=fw_files, fw_folders=d.fw_folders).run()
                result.order = overlap.merge(order_check.run(d.order_mods, d.mods_dir, game_version), overlap.run(
                    d.order_mods, d.mods_dir, d.base, d.nexus_domain, requires, stop=lambda: self._abort))
                if (hint := order_check.health(result.order)) is not None:
                    result.health.append(hint)
        except Exception as exc:  # noqa: BLE001 -- ein kaputtes Log darf Anvil nicht stoppen
            print(f"[crash-help] Auswertung fehlgeschlagen: {exc}", flush=True)
        finally:
            self.done.emit(self, result, new)


class CrashHelpProvider:
    """Schnittstelle zwischen Crash-Helper-Fenster und Hauptfenster."""

    def __init__(self, window):
        self._w = window

    # ── Allgemein ─────────────────────────────────────────────────────

    @property
    def instance_path(self) -> Path | None:
        return self._w._current_instance_path

    def base(self) -> Path:
        return archive.base_dir(self._w._current_instance_path)

    def profile_name(self) -> str:
        p = self._w._current_profile_path
        return p.name if p is not None else ""

    def in_default(self) -> bool:
        try:
            return bool(self._w._in_default_profile())
        except (AttributeError, RuntimeError):
            return False

    def game_name(self) -> str:
        plugin = getattr(self._w, "_current_plugin", None)
        return getattr(plugin, "GameName", "") or ""

    def scan(self, callback) -> bool:
        archive_now = bool(self.settings().get("auto_archive", True))
        return self._w._crash_help_scan(callback, archive_now=archive_now)

    def mods(self) -> list[dict]:
        return self._w._crash_help_mod_rows()

    def settings(self) -> dict:
        return archive.load_settings(self.base())

    def save_settings(self, values: dict) -> None:
        archive.save_settings(self.base(), values)

    def archive_info(self) -> tuple[int, int, int]:
        return archive.size_info(self.base())

    def open_archive_folder(self) -> None:
        from anvil.core.subprocess_env import host_open_path
        folder = archive.sessions_dir(self.base())
        folder.mkdir(parents=True, exist_ok=True)
        host_open_path(folder, self._w)

    def open_session_folder(self, stamp: str) -> None:
        from anvil.core.subprocess_env import host_open_path
        folder = archive.sessions_dir(self.base()) / stamp
        if folder.is_dir():
            host_open_path(folder, self._w)

    def open_nexus(self, target: str) -> None:
        from anvil.core.subprocess_env import host_open_url
        plugin = getattr(self._w, "_current_plugin", None)
        game = getattr(plugin, "GameNexusName", "") or getattr(plugin, "GameShortName", "") or GAME
        if target.startswith("nexus:"):
            host_open_url(NEXUS_MOD_URL.format(game=game, id=target.split(":", 1)[1]), self._w)

    def show_mod(self, name: str) -> None:
        self._w._crash_help_select_mod(name)

    def switch_mod(self, name: str, on: bool) -> str:
        """Vorschlag aus der Frühwarnung: eine Mod an/aus, vorher Sicherung. Fehlertext oder ""."""
        return self._w._crash_help_switch(name, on)

    def move_mods(self, moves: list[tuple[str, str]]) -> str:
        """Richtig sortieren: (Mod, direkt darüber) -- vorher Sicherung. Fehlertext oder ""."""
        return self._w._crash_help_move(moves)

    def game_running(self) -> bool:
        return self._w._crash_help_game_up()

    def separator_of(self, name: str, folder: bool = False) -> str:
        return self._w._crash_help_separator_of(name, folder)

    # ── Halbieren ─────────────────────────────────────────────────────

    def bisect_state(self) -> bisect.BisectState | None:
        return bisect.load(self.base())

    def bisect_start(self, pinned: list[str], only: list[str] | None = None) -> str:
        return self._w._crash_help_bisect_start(pinned, only)

    def overlap_accept(self, key: str) -> None:
        overlap.accept(self.base(), key)

    def bisect_record(self, crashed: bool, session: str = "") -> str:
        return self._w._crash_help_bisect_record(crashed, session)

    def bisect_undo(self) -> str:
        return self._w._crash_help_bisect_undo()

    def bisect_stop(self, keep_culprit_off: bool = False) -> str:
        return self._w._crash_help_bisect_stop(keep_culprit_off)

    def bisect_mismatches(self) -> list[str]:
        return self._w._crash_help_bisect_mismatches()

    def bisect_reapply(self) -> str:
        return self._w._crash_help_bisect_reapply()


class _CrashHelpMixin:

    # ── Ein / Aus ─────────────────────────────────────────────────────

    def _crash_help_supported(self) -> bool:
        plugin = getattr(self, "_current_plugin", None)
        return (plugin is not None and getattr(plugin, "GameShortName", "") == GAME
                and getattr(self, "_current_instance_path", None) is not None)

    def _crash_help_ready(self) -> bool:
        """Mod-Liste geladen? Ohne sie (Laufwerk fehlt) würde ohne Mods ausgewertet."""
        return self._crash_help_supported() and getattr(self, "_mod_index", None) is not None

    def _crash_help_update_action(self, available: bool = True) -> None:
        on = available and self._crash_help_supported()
        for act in getattr(self, "_crash_help_actions", []):
            act.setVisible(on)
            act.setEnabled(on)
        _main(self, "_crash_new_close_others")
        win = getattr(self, "_crash_help_window", None)
        waiting, self._crash_waiting = getattr(self, "_crash_waiting", False), False
        if win is not None and (not on or win.instance_path != self._current_instance_path):
            win.close()
            self._crash_help_window = None
        elif win is not None and waiting:
            win.rescan_later()   # erst wenn die Instanz fertig geladen ist

    def _crash_help_stop(self, wait: bool = False, keep_vram: bool = False) -> None:
        if not keep_vram:   # Neuladen derselben Instanz (Einstellungen, Design) misst weiter
            self._crash_help_vram_stop()
        # Wer noch auf ein Ergebnis wartet, wird nach dem Neuladen derselben Instanz neu bedient
        active, queued = getattr(self, "_crash_active", None), getattr(self, "_crash_queued", None)
        self._crash_waiting = bool((active is not None and active.callbacks)
                                   or (queued is not None and queued["callbacks"]))
        self._crash_queued = None
        self._crash_active = None
        workers = getattr(self, "_crash_workers", [])
        for w in workers:
            try:
                w.stop()
            except RuntimeError:
                pass   # schon aufgeraeumt
        self._crash_workers = _stop_workers(None, workers, wait=wait)

    def _crash_help_game_up(self) -> bool:
        """Laeuft das Spiel? Auch wenn es nicht ueber Anvil gestartet wurde."""
        if getattr(self, "_game_running", False):
            return True
        panel = getattr(self, "_game_panel", None)
        try:
            return bool(panel is not None and panel.is_game_running())
        except Exception:  # noqa: BLE001
            return False

    def _on_crash_help(self, checked: bool = False) -> None:
        if not self._crash_help_ready():
            return
        from anvil.dialogs.crash_help_window import CrashHelpWindow
        win = getattr(self, "_crash_help_window", None)
        if win is None:
            win = CrashHelpWindow(CrashHelpProvider(self), self)
            self._crash_help_window = win
            win.destroyed.connect(lambda *_a: setattr(self, "_crash_help_window", None))
        win.show()
        win.raise_()
        win.activateWindow()
        win.refresh()

    # ── Daten sammeln ─────────────────────────────────────────────────

    def _crash_help_framework_list(self) -> list[tuple[str, bool]]:
        try:
            from anvil.core import framework_store
            return framework_store.read_list(self._current_instance_path)
        except Exception:  # noqa: BLE001 -- ohne Liste eben ohne Frameworks
            return []

    def _crash_help_mod_rows(self) -> list[dict]:
        """Mods der aktuellen Liste und die Frameworks: Name, Version, an/aus, Installationszeit."""
        zeilen = _main(self, "_bl_all_rows") or self._mod_list_view.source_model()._rows
        shared, out = getattr(self, "_shared_forced", set()), []
        for r in zeilen:
            if r.is_separator or getattr(r, "is_subseparator", False) or not r.folder_name:
                continue
            out.append({
                "name": r.folder_name, "label": r.name or r.folder_name, "version": r.version or "",
                "enabled": bool(r.enabled), "install_ts": float(r.install_ts or 0),
                "framework": bool(r.is_framework), "foreign": bool(getattr(r, "is_foreign", False)),
                "shared": r.folder_name in shared,
            })
        # Frameworks stehen in einer eigenen Liste -- fuer die Auswertung gehoeren sie dazu
        seen = {row["name"] for row in out}
        for name, on in self._crash_help_framework_list():
            if name not in seen:
                out.append({"name": name, "label": name, "version": "", "enabled": bool(on),
                            "install_ts": 0.0, "framework": True, "foreign": False, "shared": False})
        return out

    def _crash_help_input(self, archive_now: bool, game_ended: bool = False) -> _ScanInput:
        inst = self._current_instance_path
        rows = self._crash_help_mod_rows()
        index = getattr(self, "_mod_index", None)
        mod_files: dict[str, list[str]] = {}
        # Eingeschaltete zuerst: bringen zwei Mods dieselbe Datei mit, gehoert sie der laufenden
        for row in sorted(rows, key=lambda r: not (r["enabled"] or r["shared"])):
            files = index.get_file_list(row["name"]) if index is not None else []
            mod_files[row["name"]] = [f["rel"] for f in files if isinstance(f, dict) and "rel" in f]
        fw_folders: dict[str, Path] = {}
        try:
            from anvil.core import framework_store
            for name, _on in self._crash_help_framework_list():
                fw_folders[name] = framework_store.folder_for(inst, name)
        except Exception:  # noqa: BLE001
            fw_folders = {}
        plugin = self._current_plugin
        try:
            prefix = plugin.protonPrefix() if plugin is not None else None
        except Exception:  # noqa: BLE001
            prefix = None
        try:
            fw_versions = self._fw_installed_versions()
        except Exception:  # noqa: BLE001
            fw_versions = {}
        mods = [analysis.ModInfo(r["name"], r["enabled"] or r["shared"], r["version"], r["install_ts"],
                                 r["framework"]) for r in rows]
        roots = self._fw_log_roots()
        reader = getattr(plugin, "read_game_version", None)
        return _ScanInput(base=archive.base_dir(inst), roots=roots,
                          queue=reports.report_queue(prefix), running=self._crash_help_game_up(),
                          read_game_version=(lambda: reader(roots)) if reader else (lambda: ""),
                          mod_files=mod_files,
                          arrival_files=self._crash_help_arrival_files(index, rows),
                          mods_dir=_active_instance_paths(self).mods,
                          requirements_file=inst / "nexus_requirements.json" if inst else None,
                          nexus_domain=getattr(plugin, "GameNexusName", "") or getattr(plugin, "GameShortName", ""),
                          numbered=inventory.numbering(getattr(plugin, "GamePakLoadOrderDirs", ()),
                                                       getattr(plugin, "GamePakLoadOrderExtensions", ())),
                          fw_folders=fw_folders, mods=mods, fw_versions=fw_versions,
                          archive_now=archive_now, game_ended=game_ended,
                          order_mods=self._crash_help_order_mods())

    def _crash_help_arrival_files(self, index, rows) -> dict[str, list[str]]:
        """Dateien aller Mods im Mod-Ordner -- gespielt wird vielleicht ein anderes Profil
        als das gerade offene. Frameworks liegen in der eigenen Ablage."""
        if index is None:
            return {}
        frameworks = {r["name"] for r in rows if r["framework"]}
        return {name: [f["rel"] for f in index.get_file_list(name) if isinstance(f, dict) and "rel" in f]
                for name in index.mod_names() if name not in frameworks}

    def _crash_help_own_target(self, played: Path) -> set[str]:
        """Mods unter Trennern mit eigenem Zielordner im gespielten Profil."""
        from anvil.core.mod_list_io import read_profile_modlist
        from anvil.core.mod_metadata import read_meta_ini
        mods_dir = _active_instance_paths(self).mods
        out: set[str] = set()
        own = False
        for name in read_profile_modlist(played):
            if name.endswith("_separator"):
                own = bool(read_meta_ini(mods_dir / name).get("deploy_path", ""))
            elif own:
                out.add(name)
        return out

    def _crash_help_scan(self, callback=None, archive_now: bool = True, notify: bool = False) -> bool:
        """Auswertung im Hintergrund. Nur eine gleichzeitig -- weitere Wuensche warten."""
        if not self._crash_help_ready():
            return False
        if getattr(self, "_crash_active", None) is not None or self._crash_help_threads_running():
            q = getattr(self, "_crash_queued", None) or {"callbacks": [], "archive": False, "notify": False}
            if callback is not None:
                q["callbacks"].append(callback)
            q["archive"] = q["archive"] or archive_now
            q["notify"] = q["notify"] or notify
            self._crash_queued = q
            return True
        worker = _CrashScanWorker(self._crash_help_input(archive_now, game_ended=notify), self)
        worker.notify = notify
        worker.instance = self._current_instance_path
        worker.callbacks = [callback] if callback is not None else []
        worker.done.connect(self._crash_help_scan_done)
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(lambda w=worker: self._crash_help_forget(w))
        self._crash_workers = [*getattr(self, "_crash_workers", []), worker]
        self._crash_active = worker
        worker.start()
        return True

    def _crash_help_forget(self, worker) -> None:
        self._crash_workers = [w for w in getattr(self, "_crash_workers", []) if w is not worker]
        if getattr(self, "_crash_active", None) is None:
            self._crash_help_run_queued()

    def _crash_help_threads_running(self) -> bool:
        """Laeuft noch ein (auch angehaltener) Lauf? Zwei duerfen nie gleichzeitig ins Archiv."""
        for w in getattr(self, "_crash_workers", []):
            try:
                if w.isRunning():
                    return True
            except RuntimeError:
                continue
        return False

    def _crash_help_run_queued(self) -> None:
        queued = getattr(self, "_crash_queued", None)
        if queued is None or self._crash_help_threads_running():
            return
        self._crash_queued = None
        callbacks = queued["callbacks"]
        if self._crash_help_scan(callbacks[0] if callbacks else None,
                                 archive_now=queued["archive"], notify=queued["notify"]) and callbacks:
            self._crash_active.callbacks.extend(callbacks[1:])   # alle Wartenden aus einem Lauf

    def _crash_help_scan_done(self, worker, result, new) -> None:
        if getattr(self, "_crash_active", None) is not worker:
            return   # angehalten (Instanzwechsel) -- Ergebnis gehoert niemandem mehr
        self._crash_active = None
        if worker.instance != getattr(self, "_current_instance_path", None):
            return
        for cb in worker.callbacks:
            try:
                cb(result)
            except RuntimeError:
                pass   # Fenster schon zu
        self._crash_help_ring(result, new, worker.notify)
        self._crash_help_order_ring(result)

    def _crash_help_ring(self, result, new, notify: bool) -> None:
        """Glocke bei neuem Absturz oder neuem starkem Riss -- nach dem Spiel immer, sonst nur
        ohne offenes Fenster."""
        if result is None or not new:
            return
        win = getattr(self, "_crash_help_window", None)
        if not notify and win is not None and win.isVisible():
            return
        # nur das letzte Spiel zaehlt -- beim ersten Sichern kommen auch alte Abstuerze herein
        played = [s for s in result.sessions if not s.report_only]
        last = max(played, key=lambda s: s.start, default=None)
        if last is None or last.stamp not in set(new):
            return
        from anvil.dialogs.crash_help_window import t
        failed = result.scripts is not None and result.cracks_stamp == last.stamp
        if failed:
            self._crash_help_scripts_ring(result.scripts, last)
        if not last.crashed:
            # Frühwarnung: nur ein neuer starker Riss im gerade beendeten Spiel -- Skriptfehler
            # stehen schon in der roten Meldung
            sharp = [c for c in result.cracks if c.new and c.level == "high"
                     and not (failed and c.rule == "script_error")] \
                if result.cracks_stamp == last.stamp else []
            if sharp:
                c = sharp[0]
                self._notification_center.add(
                    "warning", tr("crash.notify.crack_title"),
                    tr("crash.notify.crack_body", mod=c.mod or "?",
                       what=tr(f"crash.kb.{c.rule}.title"), count=len(sharp)),
                    action=self._on_crash_help)
            return
        diag = result.diagnoses.get(last.stamp)
        detail = t(diag.verdict) if diag is not None else ""
        self._notification_center.add("error", tr("crash.notify.title"),
                                      detail or tr("crash.notify.body"), action=self._on_crash_help)

    # ── Spiel startet / endet ─────────────────────────────────────────

    def _crash_help_vram_stop(self) -> dict:
        sampler = getattr(self, "_crash_vram", None)
        self._crash_vram = None
        return sampler.stop() if sampler is not None else {}

    def _crash_help_game_started(self) -> None:
        self._crash_help_vram_stop()
        if not self._crash_help_supported():
            return
        base = archive.base_dir(self._current_instance_path)
        now = time.time()
        try:
            from anvil.core.mod_list_io import read_active_mods
            played = self._crash_help_played_profile()   # gekoppeltes Default startet ein anderes Profil
            active = read_active_mods(_main(self, "_deploy_profile_path", played, default=played))
            if played == self._current_profile_path:
                active |= set(getattr(self, "_shared_forced", set()))
            archive.record_launch(base, now, played.name, sorted(active),
                                  self._crash_help_own_target(played))
        except Exception as exc:  # noqa: BLE001 -- ohne Protokoll laeuft das Spiel trotzdem
            print(f"[crash-help] Spielstart nicht gemerkt: {exc}", flush=True)
        if archive.load_settings(base).get("vram"):
            sampler = VramSampler()
            sampler.launch_time = now
            sampler.start()
            self._crash_vram = sampler

    def _crash_help_game_ended(self, clean: bool = True) -> None:
        """Spiel vorbei: Messung beenden; nur bei sicherem Ende auch sichern und auswerten."""
        launch = getattr(getattr(self, "_crash_vram", None), "launch_time", 0.0)
        summary = self._crash_help_vram_stop()
        if not clean or not self._crash_help_supported():
            return
        base = archive.base_dir(self._current_instance_path)
        if summary:
            try:
                archive.record_vram(base, launch, summary)
            except Exception as exc:  # noqa: BLE001
                print(f"[crash-help] Grafikspeicher nicht gemerkt: {exc}", flush=True)
        if archive.load_settings(base).get("auto_archive"):
            inst = self._current_instance_path
            QTimer.singleShot(END_DELAY_MS, lambda: self._crash_help_after_game(inst))

    def _crash_help_after_game(self, inst) -> None:
        if inst != getattr(self, "_current_instance_path", None) or self._crash_help_game_up():
            return
        win = getattr(self, "_crash_help_window", None)
        self._crash_help_scan(win.on_result if win is not None else None, notify=True)

    # ── Mod in der Liste zeigen ───────────────────────────────────────

    def _crash_help_select_mod(self, name: str) -> None:
        _main(self, "_bl_reveal", name)
        self._mod_list_view.select_mod_by_folder_name(name)
        self.raise_()
        self.activateWindow()

    # ── Halbieren ─────────────────────────────────────────────────────

    def _crash_help_rows_by_name(self) -> dict[str, int]:
        rows = self._mod_list_view.source_model()._rows
        return {r.folder_name: i for i, r in enumerate(rows) if not r.is_separator and r.folder_name}

    def _crash_help_backup(self) -> str:
        """Normale Anvil-Sicherung (alle Profile, Frameworks, geteilter Stand). Fehlertext oder ""."""
        try:
            from anvil.core.backup_io import create_backup_zip
            paths = _active_instance_paths(self)
            paths.backups.mkdir(parents=True, exist_ok=True)
            zip_path = paths.backups / f"backup_{datetime.now():%Y_%m_%d_%H_%M_%S}.zip"
            create_backup_zip(zip_path, self._current_instance_path, paths.profiles, paths.mods)
            backups = sorted(paths.backups.glob("backup_*.zip"))   # wie „Sicherung erstellen“: höchstens 10
            for old in backups[:-10]:
                old.unlink(missing_ok=True)
        except Exception as exc:  # noqa: BLE001
            return tr("crash.bisect.err_backup", error=str(exc))
        return ""

    @in_whole_list
    def _crash_help_apply(self, want: dict[str, bool]) -> str:
        if (err := _main(self, "_bl_body_first", want, default="")):
            return err
        rows = self._crash_help_rows_by_name()
        model = self._mod_list_view.source_model()
        on = [rows[n] for n, v in want.items() if v and n in rows and not model._rows[rows[n]].enabled]
        off = [rows[n] for n, v in want.items() if not v and n in rows and model._rows[rows[n]].enabled]
        if off:
            self._ctx_enable_selected(off, False)
        if on:
            self._ctx_enable_selected(on, True)
        return ""

    @in_whole_list
    def _crash_help_switch(self, name: str, on: bool) -> str:
        if self._current_profile_path is None or self._current_instance_path is None:
            return tr("crash.bisect.err_no_profile")
        played = self._crash_help_played_profile()
        # Gespielt wird das gekoppelte Profil -- hier zu schalten, kaeme im Spiel nicht an
        if played is not None and played != self._current_profile_path:
            return tr("crash.switch.err_coupled", profile=played.name)
        if self._crash_help_game_up():
            return tr("crash.bisect.err_running")
        if bisect.load(archive.base_dir(self._current_instance_path)) is not None:
            return tr("crash.switch.err_bisect")
        if name not in self._crash_help_rows_by_name():
            return tr("crash.switch.err_missing", mod=name)
        if name in getattr(self, "_shared_forced", set()):
            return tr("crash.switch.err_shared", mod=name)
        model = self._mod_list_view.source_model()
        if model._rows[self._crash_help_rows_by_name()[name]].enabled == on:
            return ""   # steht schon so -- keine Sicherung noetig
        if (err := self._crash_help_backup()):
            return err
        return self._crash_help_apply({name: on})

    def _crash_help_played_profile(self) -> Path | None:
        if _main(self, '_main_on', default=False):   # Haupt-Profil: hier schalten
            return self._current_profile_path
        try:
            return self._deploy_profile_path(self._current_profile_path)
        except AttributeError:
            return self._current_profile_path

    def _crash_help_bisect_guard(self, state: bisect.BisectState | None, stopping: bool = False) -> str:
        if self._current_profile_path is None or self._current_instance_path is None:
            return tr("crash.bisect.err_no_profile")
        played = self._crash_help_played_profile()
        # Beenden geht immer -- auch wenn Default inzwischen gekoppelt wurde
        if not stopping and played is not None and played != self._current_profile_path:
            return tr("crash.bisect.err_coupled", profile=played.name)
        if self._crash_help_game_up():
            return tr("crash.bisect.err_running")
        if state is not None and state.profile != self._current_profile_path.name:
            return tr("crash.bisect.err_profile", profile=state.profile)
        return ""

    @in_whole_list
    def _crash_help_bisect_start(self, pinned: list[str], only: list[str] | None = None) -> str:
        if (err := self._crash_help_bisect_guard(None)):
            return err
        base = archive.base_dir(self._current_instance_path)
        if bisect.load(base) is not None:
            return tr("crash.bisect.err_running_bisect")
        rows = [r for r in self._crash_help_mod_rows() if not r["framework"]]
        excluded = {r["name"] for r in rows if r["foreign"] or r["shared"] or (only and r["name"] not in only)}
        state = bisect.start(self._current_profile_path.name,
                             [(r["name"], r["enabled"]) for r in rows], pinned, excluded)
        if len(state.suspects) < 2:
            return tr("crash.bisect.err_few")
        if (err := self._crash_help_backup()):
            return err
        state.body = _main(self, "_bl_active", default="")
        bisect.next_round(state)
        bisect.save(base, state)
        return self._crash_help_apply(bisect.target_enabled(state))

    def _crash_help_bisect_state(self, stopping: bool = False) -> tuple[bisect.BisectState | None, str]:
        if self._current_instance_path is None:
            return None, tr("crash.bisect.err_no_profile")
        state = bisect.load(archive.base_dir(self._current_instance_path))
        if state is None:
            return None, ""
        return state, self._crash_help_bisect_guard(state, stopping)

    def _crash_help_bisect_record(self, crashed: bool, session: str) -> str:
        state, err = self._crash_help_bisect_state()
        if state is None or err:
            return err
        if self._crash_help_bisect_mismatches():
            return tr("crash.bisect.err_mismatch")
        bisect.record(state, crashed, session)
        if not state.finished:
            bisect.next_round(state)
        bisect.save(archive.base_dir(self._current_instance_path), state)
        return self._crash_help_apply(bisect.target_enabled(state) if not state.finished
                                      else dict(state.snapshot))

    def _crash_help_bisect_reapply(self) -> str:
        """Von Hand umgeschaltete Mods wieder so stellen, wie die Runde sie braucht."""
        state, err = self._crash_help_bisect_state()
        if state is None or err:
            return err
        return self._crash_help_apply(bisect.target_enabled(state))

    def _crash_help_bisect_undo(self) -> str:
        state, err = self._crash_help_bisect_state()
        if state is None or err:
            return err
        bisect.undo_last(state)
        bisect.save(archive.base_dir(self._current_instance_path), state)
        return self._crash_help_apply(bisect.target_enabled(state))

    def _crash_help_bisect_stop(self, keep_culprit_off: bool) -> str:
        """Beenden: alles wie vorher -- auf Wunsch bleibt die gefundene Mod aus."""
        state, err = self._crash_help_bisect_state(stopping=True)
        if state is None or err:
            return err
        want = dict(state.snapshot)
        if keep_culprit_off and state.culprit:
            want[state.culprit] = False
        if (err := self._crash_help_apply(want)):
            return err          # Stand behalten: „Beenden“ geht dann noch einmal
        bisect.save(archive.base_dir(self._current_instance_path), None)
        return ""

    # Halbier-Stand folgt Umbenennen/Loeschen, sonst bliebe er an alten Namen haengen

    def _crash_help_edit_bisect(self, change) -> None:
        if getattr(self, "_current_instance_path", None) is None:
            return
        base = archive.base_dir(self._current_instance_path)
        state = bisect.load(base)
        if state is not None:
            bisect.save(base, change(state))

    def _crash_help_profile_renamed(self, old: str, new: str) -> None:
        def change(state):
            if state.profile == old:
                state.profile = new
            return state
        self._crash_help_edit_bisect(change)

    def _crash_help_mod_removed(self, name: str) -> None:
        def change(state):
            bisect.remove_mod(state, name)
            return state
        self._crash_help_edit_bisect(change)

    def _crash_help_backup_restored(self) -> None:
        # Die Sicherung hat die Mods zurückgestellt -- das Halbieren ist damit vorbei
        self._crash_help_edit_bisect(lambda state: None)

    def _crash_help_profile_deleted(self, name: str) -> None:
        # Profil weg = nichts mehr zurueckzuschalten
        self._crash_help_edit_bisect(lambda state: None if state.profile == name else state)

    def _crash_help_mod_renamed(self, old: str, new: str) -> None:
        def change(state):
            bisect.rename_mod(state, old, new)
            return state
        self._crash_help_edit_bisect(change)

    def _crash_help_bisect_mismatches(self) -> list[str]:
        if self._current_profile_path is None or self._current_instance_path is None:
            return []
        state = bisect.load(archive.base_dir(self._current_instance_path))
        if state is None or state.profile != self._current_profile_path.name:
            return []
        # Aus Default geteilte Mods sind fest an: stoeren nur, wenn die Runde sie aus braucht
        want = bisect.target_enabled(state)
        rows = _main(self, "_main_open_rows") or self._crash_help_mod_rows()
        actual = {r["name"]: r["enabled"] for r in rows
                  if not (r["shared"] and want.get(r["name"], True))}
        # Aus dem Profil genommen (verschoben, „Auch in“ abgewählt): die Runde wäre nicht mehr gültig
        present = {r["name"] for r in rows}
        missing = [n for n in [*state.suspects, *state.pinned] if n not in present]
        return sorted(set(bisect.mismatches(state, actual)) | set(missing))
