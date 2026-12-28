"""Profil-Karten: per Ziehen nach oben/unten umsortieren."""

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtWidgets import QWidget


class _DragMixin:
    def _on_drag_timer_timeout(self):
        """Timer abgelaufen - bereit zum Drag wenn Maus bewegt wird."""
        self._drag_ready = True

    def _calculate_drop_index(self, global_pos: QPoint) -> int:
        """Zielplatz in der Liste ohne die gezogene Karte."""
        local_y = self._tabs_widget.mapFromGlobal(global_pos).y()
        others = [t for t in self._tabs if t is not self._drag_tab]
        for i, tab in enumerate(others):
            if local_y < tab.y() + tab.height() // 2:
                return i
        return len(others)

    def eventFilter(self, obj, event: QEvent) -> bool:
        # Application-level: Klick irgendwo → Inline-Input schließen
        # Es zählt, wo geklickt wurde: der Klick kommt zuerst beim Fenster
        # (QWindow) an, ein Rechtsklick wandert zu den Eltern des Feldes
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            punkt = event.globalPosition().toPoint()
            for feld in (self._inline_input, self._rename_input):
                # Andere Fenster (Rechtsklick-Menü des Feldes) zählen nicht
                if feld is None or obj.window() is not feld.window():
                    continue
                im_feld = ((obj is feld or obj.isAncestorOf(feld))
                           and feld.rect().contains(feld.mapFromGlobal(punkt)))
                if not im_feld:
                    feld.clearFocus()
                    return False

        # Karten oder Eingabefeld dazu/weg: Höhe der Liste nachziehen
        if obj is self._tabs_widget and event.type() == QEvent.Type.LayoutRequest:
            self._fit_scroll_height()

        # Pos1/Ende auf den Karten: an den Anfang bzw. das Ende springen
        if (event.type() == QEvent.Type.KeyPress
                and self._is_own_scroll_target(obj)
                and self._handle_scroll_key(event)):
            return True

        if obj not in self._tabs:
            return super().eventFilter(obj, event)
        if self._rename_input is not None or self._inline_input is not None:
            return super().eventFilter(obj, event)

        if event.type() == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton and (
                    obj.text() != "Default" or self._default_normal):
                self._drag_start_pos = event.globalPosition().toPoint()
                self._drag_tab = obj
                self._drag_ready = False
                self._drag_timer.start()

        elif event.type() == QEvent.Type.MouseMove:
            if self._drag_tab and self._drag_start_pos:
                delta = event.globalPosition().toPoint() - self._drag_start_pos
                if self._drag_ready and abs(delta.y()) > 10 and not self._drag_active:
                    self._start_drag()

        elif event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.LeftButton:
                self._drag_timer.stop()
                if self._drag_active:
                    # Nur ein Loslassen auf der Karte selbst käme als Klick an
                    self._suppress_click = obj.rect().contains(
                        event.position().toPoint())
                    self._finish_drag(event.globalPosition().toPoint())
                self._reset_drag_state()

        return super().eventFilter(obj, event)

    def _start_drag(self):
        self._drag_active = True
        if self._drag_tab:
            self._drag_tab.grabMouse()
            self._drag_tab.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def _finish_drag(self, global_pos: QPoint):
        """Drop ausführen und neue Reihenfolge melden."""
        if not self._drag_tab:
            return
        old_index = self._tabs.index(self._drag_tab)
        new_index = self._calculate_drop_index(global_pos)
        # Als Sammlung bleibt Default immer oben
        if not self._default_normal and self._tabs and self._tabs[0].text() == "Default":
            new_index = max(1, new_index)
        if new_index == old_index:
            return
        tab = self._tabs.pop(old_index)
        self._tabs.insert(new_index, tab)
        self._relayout_cards()
        self.profiles_reordered.emit([t.text() for t in self._tabs])

    def _reset_drag_state(self):
        if self._drag_tab:
            try:
                self._drag_tab.releaseMouse()
                self._drag_tab.setCursor(Qt.CursorShape.PointingHandCursor)
            except RuntimeError:
                pass  # Widget bereits gelöscht
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._drag_active = False
        self._drag_tab = None
        self._drag_start_pos = None
        self._drag_ready = False
