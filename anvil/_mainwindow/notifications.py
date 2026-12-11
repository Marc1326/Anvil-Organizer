"""Hauptfenster: Benachrichtigungen, Hell/Dunkel-Schalter, Self-Update."""

from __future__ import annotations

from pathlib import Path

import os
import sys

from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import QTimer
from anvil.styles.dark_theme import (
    BOX_THEMES, MODERN_THEME_DARK, MODERN_THEME_LIGHT,
    apply_theme, default_theme, style_prefs,
)
from anvil.widgets.toast import Toast
from anvil.widgets.notification_panel import NotificationPanel
from anvil.core.translator import tr


class _NotificationsMixin:
    # ── Self-Update (Git-basiert) ──────────────────────────────────

    # ── Benachrichtigungen (Glocken-Button) ──────────────────────────
    def _on_notifications_changed(self) -> None:
        """Aktualisiert den Zähler-Badge am Glocken-Button."""
        count = self._notification_center.unread_count()
        if hasattr(self, "_title_notif_btn"):
            self._title_notif_btn.set_count(count)

    def _on_title_notifications_clicked(self, checked: bool = False) -> None:
        """Benachrichtigungen-Button in der Titelzeile."""
        panel = NotificationPanel(self._notification_center, self)
        panel.show_under(self._title_notif_btn)

    # ── Hell/Dunkel-Umschalter (Titelzeile) ──────────────────────────
    def _update_title_theme_btn(self) -> None:
        """Button zeigt das ZIEL-Design: dunkel/Cyberpunk/Cyber-Red aktiv → „Hell",
        hell aktiv → „Dunkel"."""
        if not hasattr(self, "_title_theme_btn"):
            return
        # Die Glocke (Aufbau mit Kästen) in der Textfarbe des neuen Designs
        if not self._classic_layout and hasattr(self, "_title_notif_btn"):
            from anvil.core.resource_path import get_anvil_base
            from anvil.styles.dark_theme import themed_icon
            self._title_notif_btn.setIcon(themed_icon(
                get_anvil_base() / "styles" / "icons" / "bell.svg"))
        cur = self._settings().value("style/theme", default_theme())
        if cur in (MODERN_THEME_DARK, *BOX_THEMES):
            self._title_theme_btn.setText(tr("settings.design_light"))
        else:
            self._title_theme_btn.setText(tr("settings.design_dark"))

    def _on_title_theme_toggle(self, checked: bool = False) -> None:
        """Wechselt zwischen Anvil Dunkel und Anvil Hell (wie Settings-Accept);
        aus Cyberpunk und Cyber-Red geht es nach Hell."""
        s = self._settings()
        cur = s.value("style/theme", default_theme())
        new = (MODERN_THEME_LIGHT if cur in (MODERN_THEME_DARK, *BOX_THEMES)
               else MODERN_THEME_DARK)
        s.setValue("style/theme", new)
        s.sync()
        accent, density = style_prefs(s)
        apply_theme(QApplication.instance(), new,
                    accent=accent, density=density)
        self.setStyleSheet("")
        self._restore_view_settings()
        from PySide6.QtWidgets import QTreeView
        app = QApplication.instance()
        for w in app.allWidgets():
            if hasattr(w, "apply_theme_metrics"):
                w.apply_theme_metrics()
            if isinstance(w, QTreeView):
                w.doItemsLayout()
        if self.instance_manager.current_instance():
            self.switch_instance(self.instance_manager.current_instance())
        self._update_title_theme_btn()
        self._offer_layout_restart()

    def _on_deploy_gaps(self, luecken: list) -> None:
        """Meldet Mods, die nicht vollstaendig im Spiel gelandet sind.

        Ueber die Glocke, weil ein Ausfall im Log untergeht: bei mehreren
        hundert Mods steht die eine Zeile zwischen tausenden.
        """
        if not luecken:
            return
        text = "\n".join(str(e) for e in luecken[:10])
        if len(luecken) > 10:
            text += f"\n… ({len(luecken) - 10})"
        self._notification_center.add(
            "warning",
            tr("notifications.deploy_gaps", count=len(luecken)),
            text,
        )
        self._log_panel.add_log(
            "warning", tr("notifications.deploy_gaps", count=len(luecken)),
        )

    def _on_notify_download_finished(self, download_id: int, save_path: str) -> None:
        name = Path(save_path).name if save_path else ""
        self._notification_center.add(
            "info", tr("notifications.download_done"), name)

    def _on_notify_download_error(self, download_id: int, message: str) -> None:
        self._notification_center.add(
            "error", tr("notifications.download_error"), str(message))

    def _on_update_available(self, count: int, changelog: str):
        """Show clickable toast when new commits are available."""
        self._pending_count = count
        self._pending_changelog = changelog
        self._notification_center.add(
            "info", tr("notifications.update_available"),
            tr("update.commits_available", count=count))
        toast = Toast(
            self,
            tr("update.commits_available", count=count),
            duration=8000,
            clickable=True,
        )
        # Erst nach dem Klick: der Toast raeumt sich sonst mitten im Dialog weg
        toast.clicked.connect(
            lambda checked=False: QTimer.singleShot(
                0, lambda: self._show_update_dialog(count, changelog))
        )

    def _show_update_dialog(self, count: int, changelog: str):
        """Show QMessageBox with changelog, buttons Aktualisieren / Spaeter."""
        msg = QMessageBox(self)
        msg.setWindowTitle(tr("update.changelog_title"))
        msg.setText(
            tr("update.changelog_message", count=count, changelog=changelog)
        )
        msg.setIcon(QMessageBox.Icon.Information)

        btn_update = msg.addButton(
            tr("update.button_update"), QMessageBox.ButtonRole.AcceptRole
        )
        msg.addButton(
            tr("update.button_later"), QMessageBox.ButtonRole.RejectRole
        )

        msg.exec()

        if msg.clickedButton() == btn_update:
            self._on_perform_update()

    def _on_perform_update(self):
        """Trigger the git-based update via update_checker.apply_update()."""
        self.statusBar().showMessage(tr("update.updating"), 0)
        self._update_checker.apply_update()

    def _on_update_progress(self, message: str):
        """Show update progress in status bar; handle dirty-tree warning."""
        if message == "dirty_tree":
            self.statusBar().clearMessage()
            Toast(self, tr("update.dirty_tree"), duration=8000)
            return
        self.statusBar().showMessage(message, 0)

    def _on_update_applied(self, success: bool, pip_ran: bool):
        """Handle update result -- restart on success, toast on failure."""
        if success:
            if pip_ran:
                Toast(self, tr("update.pip_updated"), duration=3000)
            Toast(self, tr("update.restart_required"), duration=3000)
            QTimer.singleShot(1500, self._restart_app)
        else:
            self.statusBar().clearMessage()
            Toast(self, tr("update.failed", error="git pull"), duration=8000)

    def _restart_app(self):
        """Restart the application via os.execv."""
        os.execv(sys.executable, [sys.executable] + sys.argv)

    # ── Was ist neu ───────────────────────────────────────────────

    def _maybe_show_whats_new(self) -> None:
        """Nach einem Update einmal zeigen, was neu ist."""
        from anvil.core.whats_new import (
            NOTES_ID, NOTES_KEY, SETTINGS_KEY, is_due, notes_2_0_due)
        from anvil.version import APP_VERSION

        einstellungen = self._settings()
        zuletzt = str(einstellungen.value(SETTINGS_KEY, "") or "")
        gesehen = str(einstellungen.value(NOTES_KEY, "") or "")
        hat_instanzen = getattr(self, "_had_instances_at_start", True)
        einstellungen.setValue(SETTINGS_KEY, APP_VERSION)
        if not is_due(zuletzt, APP_VERSION, hat_instanzen, gesehen):
            if not hat_instanzen:
                # Frisch installiert: diesen Text braucht niemand mehr
                einstellungen.setValue(NOTES_KEY, NOTES_ID)
            return
        mit_2_0 = notes_2_0_due(zuletzt, gesehen)
        einstellungen.setValue(NOTES_KEY, NOTES_ID)
        from anvil.dialogs.whats_new_dialog import WhatsNewDialog
        from anvil.core.ui_helpers import _center_on_parent

        # open() statt exec(): blockiert den Start nicht
        self._whats_new_dialog = WhatsNewDialog(self, APP_VERSION, mit_2_0)
        _center_on_parent(self._whats_new_dialog)
        self._whats_new_dialog.open()

