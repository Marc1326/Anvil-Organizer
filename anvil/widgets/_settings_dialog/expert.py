"""Einstellungen: Bereich „Mods ins Spiel bringen“ (Symlinks oder Overlay)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMessageBox, QPushButton, QRadioButton

from anvil.core.translator import tr
from anvil.widgets._settings_dialog.pages import hint_label


class _ExpertPageMixin:
    def _build_expert_page(self, use_overlay):
        page = self._pages.add_page(
            "expert", tr("settings.tab_expert"), tr("settings.sub_expert"))
        method = page.section(tr("settings.deploy_method_group")).block()

        self._radio_symlink = QRadioButton(tr("settings.deploy_symlink"))
        self._radio_overlay = QRadioButton(tr("settings.deploy_overlay"))
        self._radio_overlay.setChecked(use_overlay)
        self._radio_symlink.setChecked(not use_overlay)
        for radio, key in ((self._radio_symlink, "settings.deploy_symlink_hint"),
                           (self._radio_overlay, "settings.deploy_overlay_hint")):
            method.addWidget(radio)
            hint = hint_label(tr(key))
            hint.setContentsMargins(26, 0, 0, 10)
            method.addWidget(hint)

        self._lbl_overlay_problems = QLabel("")
        self._lbl_overlay_problems.setWordWrap(True)
        self._lbl_overlay_problems.setVisible(False)
        method.addWidget(self._lbl_overlay_problems)

        self._btn_polkit = QPushButton(tr("settings.overlay_polkit_setup"))
        self._btn_polkit.setToolTip(tr("settings.overlay_polkit_hint"))
        self._btn_polkit.clicked.connect(
            lambda checked=False: self._setup_polkit()
        )
        self._btn_polkit_remove = QPushButton(tr("settings.overlay_polkit_remove"))
        self._btn_polkit_remove.setToolTip(tr("settings.overlay_polkit_remove_hint"))
        self._btn_polkit_remove.clicked.connect(
            lambda checked=False: self._remove_polkit()
        )
        self._btn_polkit_remove.setVisible(False)
        self._radio_overlay.toggled.connect(
            lambda checked=False: self._refresh_polkit_buttons()
        )
        self._radio_overlay.toggled.connect(
            lambda checked=False: self._keep_deployed_group.setVisible(not checked)
        )
        self._lbl_polkit_outdated = QLabel(tr("overlay.polkit_outdated"))
        self._lbl_polkit_outdated.setWordWrap(True)
        self._lbl_polkit_outdated.setVisible(False)
        method.addWidget(self._lbl_polkit_outdated)
        method.addWidget(self._btn_polkit, 0, Qt.AlignmentFlag.AlignLeft)
        method.addWidget(self._btn_polkit_remove, 0, Qt.AlignmentFlag.AlignLeft)
        self._refresh_polkit_buttons()

        wiki_url = tr("settings.deployment_wiki_url")
        self._deployment_wiki_link = QLabel(
            tr("settings.deployment_wiki_link", url=wiki_url)
        )
        self._deployment_wiki_link.setTextFormat(Qt.TextFormat.RichText)
        self._deployment_wiki_link.setOpenExternalLinks(True)
        self._deployment_wiki_link.setWordWrap(True)
        self._deployment_wiki_link.setContentsMargins(24, 4, 0, 0)
        method.addWidget(self._deployment_wiki_link)

        page.body.addStretch(1)

    def _refresh_polkit_buttons(self) -> None:
        """Einrichten, Neu einrichten (veraltet) oder Entfernen anbieten."""
        from anvil.core.overlay_mount import system_helper_version
        from anvil.core._overlay_helper import HELPER_VERSION

        sichtbar = self._radio_overlay.isChecked()
        version = system_helper_version() if sichtbar else None
        if version is None:
            self._btn_polkit.setText(tr("settings.overlay_polkit_setup"))
        else:
            self._btn_polkit.setText(tr("settings.overlay_polkit_renew"))
        aktuell = version == HELPER_VERSION
        self._btn_polkit.setVisible(sichtbar and not aktuell)
        self._btn_polkit_remove.setVisible(sichtbar and version is not None)
        veraltet = sichtbar and version is not None and not aktuell
        self._lbl_polkit_outdated.setVisible(veraltet)
        self._btn_polkit.setToolTip(
            tr("overlay.polkit_outdated") if veraltet else tr("settings.overlay_polkit_hint"))

    def _setup_polkit(self) -> None:
        """Richtet ein (oder neu ein), dass der Mount ohne Passwort laeuft."""
        from anvil.core.overlay_mount import install_polkit_rule

        titel = tr("settings.overlay_polkit_setup")
        cur = self._instance_manager.current_instance() if self._instance_manager else None
        if not cur:
            return
        instance_path = self._instance_manager.instances_path() / cur

        ok, fehler = install_polkit_rule(instance_path)
        if ok:
            QMessageBox.information(self, titel, tr("overlay.polkit_done"))
        elif fehler:
            QMessageBox.warning(self, titel, tr("overlay.polkit_failed", detail=fehler))
        self._refresh_polkit_buttons()

    def _remove_polkit(self) -> None:
        """Nimmt die Einrichtung zurück -- danach fragt pkexec wieder."""
        from anvil.core.overlay_mount import remove_polkit_rule

        titel = tr("settings.overlay_polkit_remove")
        ok, fehler = remove_polkit_rule()
        if ok:
            QMessageBox.information(self, titel, tr("overlay.polkit_removed"))
        elif fehler:
            QMessageBox.warning(self, titel, tr("overlay.polkit_failed", detail=fehler))
        self._refresh_polkit_buttons()

    def _check_overlay_requirements(self) -> None:
        """Zeigt an, was dem Overlay im Weg steht, und sperrt notfalls die Wahl."""
        from anvil.core.instance_paths import resolve_instance_paths
        from anvil.core.overlay_deployer import (
            environment_problems,
            environment_warnings,
        )

        # Erst auflösen -- roh steht dort %INSTANCE_DIR%/.overwrite, und das
        # läge relativ zum Startordner von Anvil.
        upper = mods = instance_path = None
        cur = self._instance_manager.current_instance() if self._instance_manager else None
        if cur:
            instance_path = self._instance_manager.instances_path() / cur
            paths = resolve_instance_paths(instance_path, self._idata)
            upper, mods = paths.overwrite, paths.mods
        game = self._idata.get("game_path", "")
        problems = environment_problems(upper, Path(game) if game else None)
        warnings = environment_warnings(mods, instance_path)

        self._overlay_locked = False
        if not problems:
            self._lbl_overlay_problems.setText("\n".join(f"• {w}" for w in warnings))
            self._lbl_overlay_problems.setVisible(bool(warnings))
            return

        self._lbl_overlay_problems.setText(
            "\n".join(f"• {p}" for p in problems + warnings))
        self._lbl_overlay_problems.setVisible(True)
        # Nur sperren, nicht umstellen. Wer die Einstellungen auf einem
        # Rechner ohne Overlay-Tauglichkeit oeffnet und mit OK schliesst,
        # soll seine Konfiguration nicht verlieren.
        self._radio_overlay.setEnabled(False)
        self._btn_polkit.setEnabled(False)
        self._btn_polkit_remove.setEnabled(False)
        self._overlay_locked = True
