"""Einstellungen: Bereich Allgemein."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QMessageBox, QPushButton

from anvil.core.translator import Translator, tr
from anvil.styles.layout_mode import boxes_active
from anvil.widgets._settings_dialog.pages import SettingRow, switch_row


class _GeneralPageMixin:
    def _build_general_page(self, settings, use_overlay):
        page = self._pages.add_page(
            "general", tr("settings.tab_general"), tr("settings.sub_general"))

        lang = page.section(tr("settings.language"))
        self._lang_combo = QComboBox()
        self._lang_combo.setMinimumWidth(220)
        self._lang_codes: list[str] = []
        for code, name in Translator.instance().available_languages():
            self._lang_combo.addItem(name)
            self._lang_codes.append(code)
        saved_lang = settings.value("General/language", "de")
        self._initial_lang = saved_lang  # Für Auto-Restart bei Änderung
        if saved_lang in self._lang_codes:
            self._lang_combo.setCurrentIndex(self._lang_codes.index(saved_lang))
        lang.add(SettingRow(tr("settings.language"), tr("settings.language_restart_hint"),
                            self._lang_combo))

        updates = page.section(tr("settings.updates"))
        self._cb_check_updates = QCheckBox(tr("settings.check_for_updates"))
        self._cb_check_updates.setChecked(
            settings.value("General/check_for_updates", True, type=bool))
        updates.add(switch_row(self._cb_check_updates, tr("settings.check_for_updates_desc")))
        self._cb_hide_downloads = QCheckBox(tr("settings.hide_downloads_after_install"))
        self._cb_hide_downloads.setChecked(
            settings.value("Interface/hide_downloads_after_install", False, type=bool))
        updates.add(switch_row(self._cb_hide_downloads, tr("settings.hide_downloads_desc")))

        profiles = page.section(tr("settings.profile_defaults"))
        self._cb_local_inis = QCheckBox(tr("settings.local_inis"))
        self._cb_local_inis.setChecked(
            str(self._idata.get("local_inis", "true")).lower() in ("true", "1"))
        profiles.add(switch_row(self._cb_local_inis, tr("settings.local_inis_desc")))
        # Übersetzungs-Mods an ihre Mod hängen (nicht bei BG3)
        self._cb_translations = QCheckBox(tr("settings.use_translations"))
        self._cb_translations.setChecked(
            str(self._idata.get("use_translations", "true")).lower() in ("true", "1"))
        if str(self._idata.get("game_short_name", "")) != "baldursgate3":
            profiles.add(switch_row(self._cb_translations, tr("settings.use_translations_desc")))

        self._keep_deployed_group = page.section(tr("settings.deploy_group"))
        self._cb_keep_deployed = QCheckBox(tr("settings.keep_mods_deployed"))
        self._cb_keep_deployed.setChecked(
            str(self._idata.get("keep_mods_deployed", "false")).lower() in ("true", "1"))
        self._keep_deployed_group.add(
            switch_row(self._cb_keep_deployed, tr("settings.keep_mods_deployed_desc")))
        self._keep_deployed_group.setVisible(not use_overlay)

        windows = page.section(tr("settings.windows_group"))
        self._cb_center_dialogs = QCheckBox(tr("settings.center_dialogs"))
        self._cb_center_dialogs.setChecked(
            settings.value("Interface/center_dialogs", False, type=bool))
        windows.add(switch_row(self._cb_center_dialogs, tr("settings.center_dialogs_desc")))
        self._cb_confirm_instance = QCheckBox(tr("settings.confirm_instance_change"))
        self._cb_confirm_instance.setChecked(
            settings.value("Interface/confirm_instance_change", True, type=bool))
        windows.add(switch_row(self._cb_confirm_instance, tr("settings.confirm_instance_desc")))
        # Menüleiste gibt es nur im gewohnten Aufbau
        self._cb_alt_menubar = None
        if not boxes_active():
            self._cb_alt_menubar = QCheckBox(tr("settings.alt_shows_menubar"))
            self._cb_alt_menubar.setChecked(
                settings.value("Interface/show_menubar_on_alt", True, type=bool))
            windows.add(switch_row(self._cb_alt_menubar))
        self._cb_shortcut_launch_game = QCheckBox(tr("settings.shortcut_launch_game"))
        self._cb_shortcut_launch_game.setChecked(
            settings.value("Interface/shortcut_launch_game", True, type=bool))
        windows.add(switch_row(self._cb_shortcut_launch_game, tr("settings.shortcut_launch_desc")))
        reset = QPushButton(tr("settings.reset_dialogs_button"))
        reset.clicked.connect(lambda checked=False: self._reset_dialog_options())
        windows.add(SettingRow(tr("settings.reset_dialog_options"),
                               tr("settings.reset_dialogs_desc"), reset))
        page.body.addStretch(1)

    def _reset_dialog_options(self):
        """Reset all 'don't show again' dialog choices."""
        self._settings().remove("DialogChoices")
        QMessageBox.information(
            self, tr("dialog.settings_title"),
            tr("settings.dialog_reset_done"))
