"""Hauptfenster: Design mit anderem Aufbau gewählt → Neustart anbieten.

Die Farben gelten sofort. Der Aufbau (gewohnt oder mit Kästen) wird nur
beim Start gebaut — wechselt das Design die Familie, bietet Anvil
„Jetzt neu starten“ an.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from anvil.core.translator import tr
from anvil.styles.dark_theme import MODERN_THEME_RED, default_theme
from anvil.styles.layout_mode import LAYOUT_BOXES, layout_for_theme


class _LayoutSwitchMixin:
    def _offer_layout_restart(self) -> None:
        theme = self._settings().value("style/theme", default_theme())
        wanted = layout_for_theme(theme)
        box = getattr(self, "_layout_restart_box", None)
        if wanted == self._layout_mode:
            # Zurück zur eigenen Familie: der Hinweis stimmt nicht mehr
            if box is not None:
                box.close()
                self._layout_restart_box = None
            return
        if wanted != LAYOUT_BOXES:
            key = "layout_switch.text_classic"
        elif theme == MODERN_THEME_RED:
            key = "layout_switch.text_boxes_red"
        else:
            key = "layout_switch.text_boxes"
        if box is not None and box.isVisible():
            # Zwischen Cyberpunk und Cyber-Red gewechselt: Namen nachziehen
            box.setText(tr(key))
            return
        box = QMessageBox(self)
        box.setObjectName("layoutRestartBox")
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle(tr("layout_switch.title"))
        box.setText(tr(key))
        restart_btn = box.addButton(
            tr("layout_switch.restart_now"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("layout_switch.later"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(restart_btn)
        box.setWindowModality(Qt.WindowModality.NonModal)
        box.buttonClicked.connect(
            lambda btn: self._restart_anvil() if btn is restart_btn else None)
        self._layout_restart_box = box
        # Nicht blockierend: Einstellungen und Hell/Dunkel-Knopf bleiben
        # bedienbar — wer zurückwechselt, dem schließt sich der Hinweis
        box.show()
        box.raise_()

    def _restart_anvil(self) -> None:
        """Fenster schließen (Deploy aufräumen, Größen speichern), dann startet
        anvil.main den Prozess neu."""
        from anvil.core.restart import request_restart
        request_restart()
        self.close()
        QApplication.instance().quit()
