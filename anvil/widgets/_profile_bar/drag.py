"""Profil-Leiste: Tabs per Ziehen umsortieren."""

from PySide6.QtCore import Qt, QPoint, QEvent
from PySide6.QtWidgets import QWidget

from anvil.widgets._profile_bar.styles import (
    _tab_style_default_selected,
    _tab_style_normal,
    _tab_style_selected,
)


class _DragMixin:
    # ── Drag & Drop ──────────────────────────────────────────────────

    def _on_drag_timer_timeout(self):
        """Timer abgelaufen - bereit zum Drag wenn Maus bewegt wird."""
        self._drag_ready = True

    def _calculate_drop_index(self, global_pos: QPoint) -> int:
        """Calculate drop index based on mouse X position."""
        local_x = self._tabs_widget.mapFromGlobal(global_pos).x()

        for i, tab in enumerate(self._tabs):
            if tab == self._drag_tab:
                continue
            tab_center = tab.x() + tab.width() // 2
            if local_x < tab_center:
                return i
        return len(self._tabs) - 1

    def eventFilter(self, obj, event: QEvent) -> bool:
        """Handle drag & drop events on tabs and focus management."""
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

        # Mausrad über der Leiste horizontal scrollen.  Ohne das erreicht
        # das Event nie ProfileBar.wheelEvent: die QScrollArea verarbeitet
        # es selbst und ihre vertikale Leiste verschluckt es.  Bei vielen
        # Profilen ist die Leiste sonst gar nicht bedienbar.
        if event.type() == QEvent.Type.Wheel and self._is_own_scroll_target(obj):
            self.wheelEvent(event)
            return True

        # Pos1/Ende auf der Leiste: an den Anfang bzw. das Ende springen.
        if (event.type() == QEvent.Type.KeyPress
                and self._is_own_scroll_target(obj)
                and self._handle_scroll_key(event)):
            return True

        # Nur Events von Tabs verarbeiten (für Drag & Drop)
        if obj not in self._tabs:
            return super().eventFilter(obj, event)

        # Nicht während Rename
        if self._rename_input is not None or self._inline_input is not None:
            return super().eventFilter(obj, event)

        if event.type() == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton:
                tab = obj
                if tab.text() == "Default" and not self._default_normal:
                    return super().eventFilter(obj, event)  # Default nicht draggen
                self._drag_start_pos = event.globalPosition().toPoint()
                self._drag_tab = tab
                self._drag_start_index = self._tabs.index(tab)
                self._drag_ready = False
                self._drag_timer.start()

        elif event.type() == QEvent.Type.MouseMove:
            if self._drag_tab and self._drag_start_pos:
                delta = event.globalPosition().toPoint() - self._drag_start_pos
                # Nur horizontal, > 10px UND Timer abgelaufen
                if self._drag_ready and abs(delta.x()) > 10:
                    if not self._drag_active:
                        self._start_drag()
                    else:
                        self._update_drag(event.globalPosition().toPoint())

        elif event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.LeftButton:
                self._drag_timer.stop()
                if self._drag_active:
                    self._finish_drag(event.globalPosition().toPoint())
                self._reset_drag_state()

        return super().eventFilter(obj, event)

    def _start_drag(self):
        """Aktiviere Drag-Modus."""
        self._drag_active = True
        if self._drag_tab:
            self._drag_tab.grabMouse()  # Alle Mouse-Events an diesen Tab
            self._drag_tab.setStyleSheet(
                self._drag_tab.styleSheet() + "QPushButton#profileTab { opacity: 0.5; }"
            )
            self._drag_tab.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def _update_drag(self, global_pos: QPoint):
        """Update während Drag - visuelle Position."""
        # Visuelles Feedback: Der Tab folgt der Maus nicht direkt,
        # aber wir könnten hier eine Vorschau-Position zeigen
        pass

    def _finish_drag(self, global_pos: QPoint):
        """Drop ausführen und neue Reihenfolge speichern."""
        if not self._drag_tab:
            return

        new_index = self._calculate_drop_index(global_pos)
        # Als Sammlung bleibt Default immer an Index 0 - kein Tab davor
        if not self._default_normal and self._tabs and self._tabs[0].text() == "Default":
            new_index = max(1, new_index)

        if new_index != self._drag_start_index:
            # Tab aus Liste entfernen und neu einfügen
            tab = self._tabs.pop(self._drag_start_index)
            self._tabs.insert(new_index, tab)

            # Layout neu aufbauen
            # Erst alle Tabs entfernen (außer Stretch)
            while self._tabs_layout.count() > 0:
                item = self._tabs_layout.takeAt(0)

            # Tabs in neuer Reihenfolge einfügen
            for t in self._tabs:
                self._tabs_layout.addWidget(t)
            self._tabs_layout.addWidget(self._btn_add)
            self._tabs_layout.addStretch()
            self._show_coupling()

            self._update_container_width()

            # Signal mit neuer Reihenfolge emittieren
            new_order = [t.text() for t in self._tabs]
            self.profiles_reordered.emit(new_order)

    def _reset_drag_state(self):
        """Drag-State zurücksetzen."""
        if self._drag_tab:
            try:
                self._drag_tab.releaseMouse()  # Mouse-Grab IMMER aufheben
            except RuntimeError:
                pass  # Widget bereits gelöscht
            # Style zurücksetzen
            # zeigt die Liste das Haupt-Profil, ist kein Reiter gewählt
            is_active = (self._drag_tab.text() == self._active_profile
                         and not getattr(self, "_main_selected", False))
            if is_active:
                style = _tab_style_default_selected() if self._drag_tab.text() == "Default" else _tab_style_selected()
            else:
                style = _tab_style_normal()
            self._drag_tab.setStyleSheet(style)
            self._drag_tab.setCursor(Qt.CursorShape.PointingHandCursor)

        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._drag_active = False
        self._drag_tab = None
        self._drag_start_pos = None
        self._drag_start_index = -1
        self._drag_ready = False
