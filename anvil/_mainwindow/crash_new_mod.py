"""Hauptfenster: Fenster „Diese Mod könnte stören“ nach dem Installieren oder Einschalten.

Geprüft wird im Hintergrund (``core/crash/new_mod``). Mit Haupt-Profil zählt alles, was ins
Spiel geht, nicht nur das offene Profil.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from anvil._mainwindow.helpers import _active_instance_paths, _main
from anvil.core import main_profile
from anvil.core.crash import archive, new_mod, overlap
from anvil.core.crash.order_check import OrderMod
from anvil.core.translator import tr

_SETTLE_MS = 600        # beim Körper-Wechsel geht erst der neue an, dann der alte aus -- das abwarten
_WARDROBE_TRIES = 20    # so oft auf liegen gebliebene Kleidung warten (danach ist sie eben noch aus)
_TOGGLE_MAX = 10        # mehr gleichzeitig eingeschaltete Mods prüft erst die Seite „Reihenfolge“


class _CrashNewModMixin:

    def _crash_new_after_install(self, names: list[str]) -> None:
        """Neue Mods sind noch aus: geprüft wird, was passiert, wenn man sie einschaltet."""
        self._crash_new_start(names, switched_on=False)

    def _crash_new_after_toggle(self, names: list[str]) -> None:
        """Gerade eingeschaltete Mods. Viele auf einmal (Trenner, Sammlung): das zeigt die Seite selbst."""
        if 0 < len(names) <= _TOGGLE_MAX:
            self._crash_new_start(names, switched_on=True)

    # ── Daten ─────────────────────────────────────────────────────────

    def _crash_new_input(self, names: list[str], switched_on: bool) -> new_mod.NewModInput:
        inst = self._current_instance_path
        paths = _active_instance_paths(self)
        plugin = getattr(self, "_current_plugin", None)
        extra = frozenset() if switched_on else frozenset(names)
        d = new_mod.NewModInput(
            new=list(names), mods=[], mods_dir=paths.mods, base=archive.base_dir(inst),
            domain=getattr(plugin, "GameNexusName", "") or getattr(plugin, "GameShortName", ""),
            requirements=inst / "nexus_requirements.json",
            # nach dem Einschalten zählt, was wirklich an ist
            one_body=not switched_on and bool(_main(self, "_wardrobe_on", default=False)))
        if not _main(self, "_main_on", default=False):
            d.mods = self._crash_help_order_mods(extra)
            d.on = {m.name for m in self._crash_help_order_mods()} & set(names)
            return d
        d.on = set(main_profile.flat(main_profile.compute(paths.profiles))) & set(names)
        blocks = main_profile.compute(paths.profiles, extra=set(extra))
        d.profiles = {n: b.profile for b in blocks for n in b.names}
        index = getattr(self, "_mod_index", None)
        labels = {e.name: e.display_name or e.name for e in getattr(self, "_current_mod_entries", None) or []}
        d.read_meta = True
        for pos, name in enumerate(main_profile.flat(blocks)):
            if name.endswith("_subseparator"):
                continue
            if name.endswith("_separator"):
                d.separators.append((pos, name))
                continue
            archives = index.get_archives(name) if index is not None else {}
            d.mods.append(OrderMod(name=name, pos=pos, archives=dict(archives or {}),
                                   label=labels.get(name, name)))
        return d

    # ── Prüfen im Hintergrund ─────────────────────────────────────────

    def _crash_new_start(self, names: list[str], switched_on: bool) -> None:
        if not names or not self._crash_help_supported():
            return
        waiting = self.__dict__.setdefault("_crash_new_waiting", [])
        waiting.append((self._current_instance_path, list(names), switched_on))
        if getattr(self, "_crash_new_clock", None) is None:
            self._crash_new_tries = 0
            self._crash_new_later()

    def _crash_new_later(self) -> None:
        clock = QTimer(self)
        clock.setSingleShot(True)
        clock.timeout.connect(clock.deleteLater)
        clock.timeout.connect(self._crash_new_next)
        self._crash_new_clock = clock
        clock.start(_SETTLE_MS)

    def _crash_new_busy(self) -> bool:
        """Installation, Frage-Fenster oder die Kleidungs-Prüfung laufen noch: neue Kleidung geht
        danach vielleicht von selbst an -- erst dann stimmt, was das Fenster sagt."""
        if (getattr(self, "_install_depth", 0) or QApplication.activeModalWidget() is not None
                or getattr(self, "_wr_new_worker", None) is not None or getattr(self, "_wr_new_queue", None)):
            return True
        if getattr(self, "_wr_new_pending", None) and not self._crash_help_game_up():
            self._crash_new_tries = getattr(self, "_crash_new_tries", 0) + 1
            return self._crash_new_tries <= _WARDROBE_TRIES
        return False

    def _crash_new_next(self) -> None:
        self._crash_new_clock = None
        waiting = self.__dict__.setdefault("_crash_new_waiting", [])
        if waiting and self._crash_new_busy():
            self._crash_new_later()
            return
        while waiting:
            inst, names, switched_on = waiting.pop(0)
            if inst != self._current_instance_path:
                continue        # Instanz gewechselt
            try:
                data = self._crash_new_input(names, switched_on)
            except Exception as exc:  # noqa: BLE001 -- Installieren/Einschalten selbst ist fertig
                print(f"[crash-help] Prüfung neuer Mods fehlgeschlagen: {exc}", flush=True)
                continue
            self._crash_new_run(inst, data, switched_on)
            return

    def _crash_new_run(self, inst, data, switched_on: bool) -> None:
        found: list = []

        def work() -> None:
            try:
                found.extend(new_mod.check(data, stop=lambda: self._current_instance_path != inst))
            except Exception as exc:  # noqa: BLE001
                print(f"[crash-help] Prüfung neuer Mods fehlgeschlagen: {exc}", flush=True)

        worker = threading.Thread(target=work, daemon=True)
        clock = QTimer(self)
        clock.setInterval(200)

        def done() -> None:
            # Steht noch eine Frage offen (z. B. Kleiderschrank), wartet das Fenster dahinter
            if worker.is_alive() or (found and QApplication.activeModalWidget() is not None):
                return
            clock.stop()
            clock.deleteLater()
            try:
                if found and self._current_instance_path == inst:
                    self._crash_new_show(found, data, switched_on)
            except Exception as exc:  # noqa: BLE001 -- sonst käme bis zum Neustart kein Fenster mehr
                print(f"[crash-help] Fenster für neue Mods fehlgeschlagen: {exc}", flush=True)
            finally:
                self._crash_new_next()

        clock.timeout.connect(done)
        self._crash_new_clock = clock
        worker.start()
        clock.start()

    # ── Fenster ───────────────────────────────────────────────────────

    def _crash_new_show(self, found: list, data, switched_on: bool) -> None:
        from anvil.dialogs.new_mod_warning_dialog import NewModWarningDialog
        hit = {n for f in found for n in f.mods}
        # frisch installierte Kleidung schaltet der Kleiderschrank vielleicht schon selbst an
        switched_on = switched_on or {n for n in data.new if n in hit} <= data.on
        if switched_on:
            # an/aus/an: jeden Fund nur einmal, bis Anvil beendet wird
            told = self.__dict__.setdefault("_crash_new_told", set())
            found = [f for f in found if f.key not in told]
            told.update(f.key for f in found)
            if not found:
                return
            self._crash_help_mark_seen(found)
        hit = {n for f in found for n in f.mods}      # nach dem Aussortieren
        labels = {m.name: m.shown for m in data.mods}
        new = [labels.get(n, n) for n in data.new if n in hit]
        inst = self._current_instance_path
        far = {f.key for f in found if f.move and len({data.profiles.get(n, "") for n in f.move}) > 1}
        dlg = NewModWarningDialog(self, new, found, switched_on, can_move=self._crash_new_can_move,
                                  move=lambda m: self._crash_new_move(m, inst), far=far)
        dlg.ignored.connect(lambda keys, base=data.base: [overlap.accept(base, k) for k in keys])
        dlg.open_page.connect(self._crash_help_open_order)
        offen = self.__dict__.setdefault("_crash_new_dialogs", [])
        offen.append((inst, dlg))
        dlg.finished.connect(lambda _r, d=dlg: offen.remove((inst, d)) if (inst, d) in offen else None)
        dlg.show()
        dlg.raise_()

    def _crash_new_close_others(self) -> None:
        """Andere Instanz geladen: Fenster der alten schließen."""
        for inst, dlg in list(getattr(self, "_crash_new_dialogs", [])):
            if inst != self._current_instance_path:
                dlg.close()

    def _crash_new_can_move(self, move: tuple[str, str]) -> bool:
        """Beide Mods stehen in der offenen Liste -- nur dort lässt sich verschieben."""
        zeilen = _main(self, "_bl_all_rows") or self._mod_list_view.source_model()._rows
        rows = {r.folder_name for r in zeilen if not r.is_separator}
        return (set(move) <= rows and not getattr(self, "_main_view", False)     # nur ansehen
                and self._mod_list_view.is_priority_order() and not self._crash_help_game_up())

    def _crash_new_move(self, move: tuple[str, str], inst) -> bool:
        """True: verschoben. Sonst sagt eine Meldung, warum nicht."""
        if inst != self._current_instance_path:
            return False
        error = (tr("main_profile.read_only") if getattr(self, "_main_view", False)
                 else self._crash_help_move([move]))
        if error:
            QMessageBox.warning(self, tr("crash.order.move_title"), error)
        return not error
