"""Hauptfenster: Glas über den Frameworks.

Die Frameworks liegen immer unter Glas. Rechtsklick aufs Glas öffnet ein
Menü: „Entsperren“ gibt alle frei, „Auf Updates prüfen“ geht auch gesperrt.
Nach 5 Minuten (oder beim Spielwechsel, beim Neustart) sperrt Anvil
von selbst wieder; „Wieder sperren“ geht auch von Hand.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QMenu, QWidget

from anvil.core import framework_state
from anvil.core.translator import tr
from anvil.widgets.glass_lock import GlassLock

UNLOCK_MINUTES = 5


class _FrameworkGlassMixin:
    def _build_fw_glass(self, central: QWidget) -> None:
        self._fw_glass = GlassLock(self._mod_list_view._fw_tree, central)
        self._fw_glass.set_text(tr("status.fw_glass_hint"))
        self._fw_glass.unlock_requested.connect(self._fw_unlock_all)
        self._fw_glass.use_menu()
        self._fw_glass.menu_requested.connect(self._fw_glass_menu)
        # Das Signal kommt, bevor die Zeilen in der Liste stehen
        self._mod_list_view.frameworks_changed.connect(
            lambda *_: QTimer.singleShot(0, self._sync_fw_glass))

    def _fw_glass_menu(self, global_pos) -> None:
        """Rechtsklick aufs Glas: entsperren oder nur nach Updates sehen."""
        menu = QMenu(self)
        act_frei = menu.addAction(tr("context.fw_unlock", minutes=UNLOCK_MINUTES))
        act_pruefen = menu.addAction(tr("context.fw_check_update"))
        # Prüfen braucht das Schloss nicht -- es ändert nichts an den Frameworks
        act_pruefen.setEnabled(self._nexus_api.has_api_key()
                               and getattr(self, "_bg3_installer", None) is None)
        gewaehlt = menu.exec(global_pos)
        if gewaehlt is act_frei:
            self._fw_unlock_all()
        elif gewaehlt is act_pruefen:
            self._fw_updates_check(quiet=False)

    def _fw_box_open(self) -> bool:
        """Frei, solange die 5-Minuten-Uhr läuft."""
        inst = self._current_instance_path
        if inst is None:
            return False
        bis = framework_state.get_box_expiry(inst)
        return bis is not None and datetime.now(timezone.utc) < bis

    def _sync_fw_glass(self) -> None:
        glas = getattr(self, "_fw_glass", None)
        if glas is None:
            return
        offen = self._fw_box_open()
        if offen and self._fw_free_locked():
            return      # neu geladen -- dann kommt der Abgleich noch einmal
        glas.setVisible(self._current_instance_path is not None
                        and self._mod_list_view._fw_tree.topLevelItemCount() > 0
                        and not offen)
        spiel = getattr(self, "_lock_overlay", None)
        if spiel is not None and spiel.isVisible():
            spiel.raise_()      # die Spielsperre liegt immer obenauf

    def _fw_free_locked(self) -> bool:
        """Bereich offen, aber ein Framework gesperrt (frisch installiert oder
        aktualisiert -- das Installieren schreibt immer „gesperrt“): freigeben."""
        inst = self._current_instance_path
        state = framework_state.load(inst)
        zu = [n for n in self._fw_names_in_list()
              if not isinstance(state.get(n), dict) or state[n].get("locked", False)]
        if not zu:
            return False
        for name in zu:
            eintrag = state.get(name)
            state[name] = dict(eintrag) if isinstance(eintrag, dict) else {}
            state[name]["locked"] = False
        framework_state.save(inst, state)
        # Nachlesen: ließ sich nichts schreiben (Platte voll, schreibgeschützt),
        # nicht neu laden -- sonst liefe das Neuladen im Kreis
        jetzt = framework_state.load(inst)
        if any(not isinstance(jetzt.get(n), dict) or jetzt[n].get("locked", False) for n in zu):
            print("[FW] could not free frameworks — state not written", flush=True)
            return False
        print(f"[FW] freed while unlocked: {', '.join(zu)}", flush=True)
        QTimer.singleShot(0, self._reload_mod_list)
        return True

    def _fw_names_in_list(self) -> list[str]:
        """Namen aus der Liste selbst -- so passt es für jedes Spiel."""
        tree = self._mod_list_view._fw_tree
        namen = []
        for i in range(tree.topLevelItemCount()):
            daten = tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
            if isinstance(daten, dict) and daten.get("name"):
                namen.append(str(daten["name"]))
        return namen

    def _fw_unlock_all(self) -> None:
        inst = self._current_instance_path
        if inst is None:
            return
        if self._lock_overlay.wanted():
            # Das Spiel läuft und die Oberfläche ist gesperrt
            return
        state = framework_state.load(inst)
        for name in self._fw_names_in_list():
            eintrag = state.get(name)
            state[name] = dict(eintrag) if isinstance(eintrag, dict) else {}
            state[name]["locked"] = False
        framework_state.save(inst, state)
        framework_state.set_box_expiry(
            inst, datetime.now(timezone.utc) + timedelta(minutes=UNLOCK_MINUTES))
        print("[FW] all frameworks unlocked", flush=True)
        self.statusBar().showMessage(
            tr("status.fw_all_unlocked", minutes=UNLOCK_MINUTES), 5000)
        self._sync_fw_glass()
        QTimer.singleShot(0, self._reload_mod_list)

    def _fw_lock_all(self) -> None:
        inst = self._current_instance_path
        if inst is None:
            return
        framework_state.lock_all(inst)
        print("[FW] all frameworks locked", flush=True)
        self.statusBar().showMessage(tr("status.fw_all_locked"), 3000)
        self._sync_fw_glass()
        QTimer.singleShot(0, self._reload_mod_list)

    def _fw_relock_menu(self, global_pos) -> None:
        """Rechtsklick in die freie Liste neben die Einträge."""
        menu = QMenu(self)
        act = menu.addAction(tr("context.relock"))
        if menu.exec(global_pos) is act:
            self._fw_lock_all()
