"""Kleiderschrank: neue Kleidung bekommt in WEAVE den Tag „Neu“, jede Kleidung
einen Tag je Körper („Body EVB“).

Gezählt wird Spielzeit (Start bis Ende über Anvil), nicht Kalenderzeit.  Die
Datei für WEAVE wird nur geschrieben, solange das Spiel nicht läuft -- vor
jedem Start, nach dem Spiel und wenn sich etwas ändert.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QPoint, QTimer
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QMenu

from anvil.core import overlay_mount, shared_mods
from anvil.core import weave_new as WN
from anvil.core.mod_list_io import read_active_mods
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths, _main
from anvil.widgets._game_panel.helpers import GAME_STOPPED

# Während des Spiels so oft den Zählerstand sichern (ein Absturz kostet höchstens so viel)
_TICK_MS = 5 * 60 * 1000
_TIP_NAMES = 15


def _tr_n(key: str, count: int, **kw) -> str:
    """Einzahl über ``<key>_one``."""
    return tr(f"{key}_one" if count == 1 else key, count=count, **kw)


class _WeaveNewMixin:

    def _wn_profiles(self):
        if self._current_instance_path is None:
            return None
        try:
            return _active_instance_paths(self).profiles
        except RuntimeError:
            return None

    def _wn_active(self) -> bool:
        """Kleiderschrank an (nur Cyberpunk) und WEAVE installiert."""
        if self._current_instance_path is None or not self._wardrobe_on():
            return False
        return WN.weave_installed(_active_instance_paths(self).mods)

    def _wn_overlay(self) -> bool:
        name = self._current_instance_path.name
        data = self.instance_manager.load_instance(name) or {}
        return str(data.get("use_overlay", "")).strip().lower() in ("1", "true", "yes")

    # ── Merken ──────────────────────────────────────────────────────

    def _wn_mark(self, names: list[str]) -> None:
        """Frisch in den Kleiderschrank gelegt: als neu merken."""
        if not names or not self._wn_active():
            return
        profiles = _active_instance_paths(self).profiles
        stand = WN.load(profiles)
        neu = WN.mark(stand, names)
        if not neu or not WN.save(profiles, stand):
            return
        self._log_panel.add_log("info", _tr_n("weave_new.marked_log", len(neu),
                                            tag=tr("weave_new.tag")))
        # Je Mod, wie viele Teile gefunden wurden -- 0 heißt: kein „Neu“ im Spiel
        mods_dir = _active_instance_paths(self).mods
        for name in neu:
            teile = len(WN.mod_item_ids(mods_dir / name))
            self._log_panel.add_log("info" if teile else "warning",
                                    _tr_n("weave_new.mod_log", teile, name=name) if teile
                                    else tr("weave_new.mod_none_log", name=name,
                                            tag=tr("weave_new.tag")))
        self._wn_write(stand)
        self._wn_refresh_button(stand)

    def _wn_renamed(self, old: str, new: str) -> None:
        profiles = self._wn_profiles()
        if profiles is None:
            return
        stand = WN.load(profiles)
        if WN.rename(stand, old, new):
            WN.save(profiles, stand)

    # ── Spielzeit ───────────────────────────────────────────────────

    def _wn_game_started(self) -> None:
        profiles = self._wn_profiles()
        # Auch mit WEAVE kurz draußen zählen, solange etwas gemerkt ist
        if profiles is None or not (self._wn_active() or WN.load(profiles)["mods"]):
            return
        # Läuft die Uhr schon (erneut gestartet): bisherige Zeit erst dazurechnen
        self._wn_tick()
        # Die Instanz kann während des Spiels gewechselt werden: hier zählen
        self._wn_clock = (profiles, time.monotonic())
        timer = getattr(self, "_wn_timer", None)
        if timer is None:
            timer = self._wn_timer = QTimer(self)
            timer.setInterval(_TICK_MS)
            timer.timeout.connect(self._wn_timer_tick)
        timer.start()

    def _wn_tick(self) -> bool:
        """Gespielte Zeit seit dem letzten Mal dazurechnen. False: es lief nichts."""
        uhr = getattr(self, "_wn_clock", None)
        if uhr is None:
            return False
        profiles, seit = uhr
        jetzt = time.monotonic()
        self._wn_clock = (profiles, jetzt)
        if not (profiles / shared_mods.DEFAULT_PROFILE).is_dir():
            return True
        stand = WN.load(profiles)
        stand["played"] += max(0.0, jetzt - seit)
        WN.save(profiles, stand)
        return True

    def _wn_timer_tick(self) -> None:
        """Zwischenstand. Ohne Prozess-Wächter (Direktstart) kommt kein Spielende:
        ist das Spiel weg, hier anhalten."""
        self._wn_tick()
        if self._game_panel.game_state() == GAME_STOPPED:
            self._wn_clock = None
            self._wn_timer.stop()

    def _wn_game_stopped(self) -> None:
        if not self._wn_tick():
            return
        self._wn_clock = None
        timer = getattr(self, "_wn_timer", None)
        if timer is not None:
            timer.stop()
        self._wn_update()

    # ── Datei für WEAVE ─────────────────────────────────────────────

    def _wn_update(self) -> None:
        """Abgelaufene streichen, Datei und Knopf auf Stand bringen."""
        if not self._wn_active():
            self._wn_refresh_button(None)
            self._wn_remove_stale()
            return
        paths = _active_instance_paths(self)
        stand = WN.load(paths.profiles)
        weg = WN.expire(stand)
        WN.forget_missing(stand, paths.mods)
        WN.save(paths.profiles, stand)
        if weg:
            self._log_panel.add_log("info", _tr_n("weave_new.expired_log", len(weg), tag=tr("weave_new.tag"),
                                                hours=stand["hours"]))
        self._wn_write(stand)
        self._wn_refresh_button(stand)

    def _wn_write(self, stand: dict) -> bool:
        """Nie bei laufendem Spiel (Overlay hängt, WEAVE hat schon gelesen)."""
        if self._wardrobe_game_running() or self._current_game_path is None:
            return False
        paths = _active_instance_paths(self)
        ziel, weg = WN.targets(self._current_game_path, paths.overwrite,
                               self._wn_overlay(), overlay_mount.is_mounted)
        if ziel is None:
            print("[WEAVE-NEW] target unclear (mount state unknown) — not written", flush=True)
            return False
        daten = WN.tag_data(paths.mods, stand["mods"], tr("weave_new.tag"))
        ok = WN.write(ziel, daten, weg)
        print(f"[WEAVE-NEW] {len(daten['items'])} items from {len(stand['mods'])} mods "
              f"-> {ziel}", flush=True)
        koerper = WN.body_data(paths.mods, self._wn_bodies(), self._wn_on())
        ok = WN.write(ziel, koerper, weg, WN.BODY_FILE) and ok
        print(f"[WEAVE-BODY] {len(koerper['items'])} items", flush=True)
        return ok

    def _wn_bodies(self) -> dict[str, set[str]]:
        """{Kleidung im Kleiderschrank: Körper, die sie nennt}."""
        settings = self._wardrobe_settings()
        return {name: set(self._wardrobe_tags_both(name, settings)[0]) for name in settings["mods"]}

    def _wn_on(self) -> set[str]:
        """Mods, die ins Spiel gehen (Haupt-Profil bzw. gekoppeltes Profil)."""
        profil = self._current_profile_path
        ziel = _main(self, "_deploy_profile_path", profil, default=profil)
        return read_active_mods(ziel) if ziel is not None else set()

    def _wn_remove_stale(self) -> None:
        """Kleiderschrank aus oder WEAVE weg: eine alte Datei darf nicht ewig „Neu“ zeigen."""
        if self._current_instance_path is None or self._current_game_path is None:
            return
        paths = _active_instance_paths(self)
        orte = [paths.overwrite / WN.TAG_DIR, self._current_game_path / WN.TAG_DIR]
        # erst die Datei: die Prozess-Abfrage kostet im Flatpak einen Host-Aufruf
        if (not any((o / f).is_file() for o in orte for f in (WN.TAG_FILE, WN.BODY_FILE))
                or self._wardrobe_game_running()):
            return
        ziel, weg = WN.targets(self._current_game_path, paths.overwrite,
                               self._wn_overlay(), overlay_mount.is_mounted)
        if ziel is not None:
            for datei in (WN.TAG_FILE, WN.BODY_FILE):
                WN.write(ziel, {"version": 1, "items": []}, weg, datei)

    def _wn_before_launch(self) -> None:
        """Vor jedem Start über Anvil (auch REDmod): WEAVE liest nur beim Start."""
        self._wn_update()

    # ── Knopf in der Kleiderschrank-Leiste ──────────────────────────

    def _wn_refresh_button(self, stand: dict | None = None) -> None:
        pane = getattr(self._mod_list_view, "wardrobe", None)
        if pane is None:
            return
        if stand is None:
            profiles = self._wn_profiles()
            stand = WN.load(profiles) if profiles is not None and self._wn_active() else None
        if stand is not None:
            # gelöschte Mods nicht mitzählen (gestrichen wird beim nächsten Schreiben)
            mods_dir = _active_instance_paths(self).mods
            stand = dict(stand, mods={n: v for n, v in stand["mods"].items()
                                      if (mods_dir / n).is_dir()})
        if not stand or not stand["mods"]:
            pane.set_weave_new(0, "")
            return
        zeilen = []
        for name in sorted(stand["mods"], key=str.casefold)[:_TIP_NAMES]:
            stunden = max(0.0, WN.left_seconds(stand, name)) / 3600
            zeilen.append(tr("weave_new.tip_line", name=name, left=f"{stunden:.1f}"))
        rest = len(stand["mods"]) - _TIP_NAMES
        if rest > 0:
            zeilen.append(tr("weave_new.tip_more", count=rest))
        tipp = tr("weave_new.button_tip", tag=tr("weave_new.tag"), hours=stand["hours"],
                  list="\n".join(zeilen))
        pane.set_weave_new(len(stand["mods"]), tipp)

    def _wn_menu(self, pos: QPoint) -> None:
        profiles = self._wn_profiles()
        if profiles is None:
            return
        stand = WN.load(profiles)
        menu = QMenu(self)
        weg = menu.addAction(tr("weave_new.menu_clear", tag=tr("weave_new.tag")))
        weg.setEnabled(bool(stand["mods"]))
        weg.triggered.connect(lambda _c=False: self._wn_clear())
        dauer = menu.addMenu(tr("weave_new.menu_hours", tag=tr("weave_new.tag")))
        gruppe = QActionGroup(dauer)
        for stunden in WN.HOURS_CHOICES:
            act = dauer.addAction(tr("weave_new.hours_option", hours=stunden))
            act.setCheckable(True)
            act.setChecked(stunden == stand["hours"])
            gruppe.addAction(act)
            act.triggered.connect(lambda _c=False, h=stunden: self._wn_set_hours(h))
        menu.exec(pos)
        menu.deleteLater()

    def _wn_clear(self) -> None:
        profiles = self._wn_profiles()
        if profiles is None:
            return
        stand = WN.load(profiles)
        anzahl = len(stand["mods"])
        stand["mods"] = {}
        WN.save(profiles, stand)
        self._log_panel.add_log("info", _tr_n("weave_new.cleared_log", anzahl,
                                            tag=tr("weave_new.tag")))
        self._wn_update()

    def _wn_set_hours(self, stunden: int) -> None:
        profiles = self._wn_profiles()
        if profiles is None:
            return
        stand = WN.load(profiles)
        stand["hours"] = stunden
        WN.save(profiles, stand)
        self._wn_update()
