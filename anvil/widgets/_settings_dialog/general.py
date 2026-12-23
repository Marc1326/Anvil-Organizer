"""Einstellungen: Reiter Allgemein."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QGroupBox,
    QComboBox,
    QCheckBox,
    QPushButton,
    QScrollArea,
    QFrame,
    QLabel,
    QRadioButton,
    QButtonGroup,
)

from anvil.core.translator import Translator, tr
from anvil.core.profile_mode import (
    MODE_MULTI, MODE_NORMAL, MODE_SEPARATE, MODES, multi_profiles_supported, profile_mode,
)
from anvil.styles.layout_mode import boxes_active


class _GeneralTabMixin:
    def _build_general_tab(self, settings, use_overlay):
        # Tab Allgemein
        allgemein = QWidget()
        ag_layout = QVBoxLayout(allgemein)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)

        # Gruppe Sprache
        lang_grp = QGroupBox(tr("settings.language"))
        lang_layout = QVBoxLayout(lang_grp)
        self._lang_combo = QComboBox()
        # Verfügbare Sprachen aus Translator laden
        translator = Translator.instance()
        self._lang_codes: list[str] = []
        for code, name in translator.available_languages():
            self._lang_combo.addItem(name)
            self._lang_codes.append(code)
        # Gespeicherte Sprache auswählen
        saved_lang = settings.value("General/language", "de")
        self._initial_lang = saved_lang  # Für Auto-Restart bei Änderung
        if saved_lang in self._lang_codes:
            self._lang_combo.setCurrentIndex(self._lang_codes.index(saved_lang))
        lang_layout.addWidget(self._lang_combo)
        # Hinweis: Neustart erforderlich
        lang_hint = QLabel(tr("settings.language_restart_hint"))
        lang_hint.setObjectName("langHint")
        lang_layout.addWidget(lang_hint)
        scroll_layout.addWidget(lang_grp)

        # Gruppe Download Liste
        dl_grp = QGroupBox(tr("settings.download_list"))
        dl_layout = QVBoxLayout(dl_grp)
        self._cb_hide_downloads = QCheckBox(tr("settings.hide_downloads_after_install"))
        self._cb_hide_downloads.setChecked(
            settings.value("Interface/hide_downloads_after_install", False, type=bool))
        dl_layout.addWidget(self._setting_row(self._cb_hide_downloads))

        scroll_layout.addWidget(dl_grp)

        # Gruppe Updates
        up_grp = QGroupBox(tr("settings.updates"))
        up_layout = QVBoxLayout(up_grp)
        self._cb_check_updates = QCheckBox(tr("settings.check_for_updates"))
        self._cb_check_updates.setChecked(
            settings.value("General/check_for_updates", True, type=bool))
        up_layout.addWidget(self._setting_row(self._cb_check_updates))
        scroll_layout.addWidget(up_grp)

        # Gruppe Profil-Standardeinstellungen
        prof_grp = QGroupBox(tr("settings.profile_defaults"))
        prof_layout = QVBoxLayout(prof_grp)
        self._cb_local_inis = QCheckBox(tr("settings.local_inis"))
        self._cb_local_inis.setChecked(
            str(self._idata.get("local_inis", "true")).lower() in ("true", "1"))
        prof_layout.addWidget(self._setting_row(self._cb_local_inis))
        # Profil-Modus (nicht bei BG3 -- dort führt das Spiel seine Mods selbst)
        self._mode_group = QButtonGroup(self)
        self._mode_radios: dict[str, QRadioButton] = {}
        self._initial_mode = profile_mode(self._idata)
        multi_ok = self._multi_profiles_possible()
        if multi_ok is None:
            multi_ok = self._initial_mode == MODE_MULTI
        if not multi_ok and self._initial_mode == MODE_MULTI:
            # Steht noch vom Standard da, das Spiel kann es aber nicht
            self._initial_mode = MODE_SEPARATE
        for mode in MODES:
            rb = QRadioButton(tr(f"settings.profile_mode_{mode}"))
            rb.setToolTip(tr(f"settings.profile_mode_{mode}_desc"))
            self._mode_group.addButton(rb)
            self._mode_radios[mode] = rb
        self._mode_radios[self._initial_mode].setChecked(True)
        if not multi_ok:
            self._mode_radios[MODE_MULTI].setEnabled(False)
            self._mode_radios[MODE_MULTI].setToolTip(
                tr("settings.profile_mode_multi_unavailable"))
        if str(self._idata.get("game_short_name", "")) != "baldursgate3":
            prof_layout.addWidget(QLabel(tr("settings.profile_mode")))
            for mode in MODES:
                prof_layout.addWidget(self._setting_row(self._mode_radios[mode]))
                hint = QLabel(tr(f"settings.profile_mode_{mode}_desc")
                              if mode != MODE_MULTI or multi_ok
                              else tr("settings.profile_mode_multi_unavailable"))
                hint.setWordWrap(True)
                prof_layout.addWidget(hint)

        # Übersetzungs-Mods an ihre Mod hängen (nicht bei BG3)
        self._cb_translations = QCheckBox(tr("settings.use_translations"))
        self._cb_translations.setToolTip(tr("settings.use_translations_desc"))
        self._cb_translations.setChecked(
            str(self._idata.get("use_translations", "true")).lower() in ("true", "1"))
        if str(self._idata.get("game_short_name", "")) != "baldursgate3":
            prof_layout.addWidget(self._setting_row(self._cb_translations))

        scroll_layout.addWidget(prof_grp)

        # Gruppe Cyberpunk: Kleiderschrank und Körper-Verwaltung
        self._cb_wardrobe = QCheckBox(tr("settings.use_wardrobe"))
        self._cb_wardrobe.setChecked(
            str(self._idata.get("use_wardrobe", "true")).lower() in ("true", "1"))
        self._cb_body = QCheckBox(tr("settings.use_body_management"))
        self._cb_body.setChecked(
            str(self._idata.get("use_body_management", "true")).lower() in ("true", "1"))
        if str(self._idata.get("game_short_name", "")) == "cyberpunk2077":
            cp_grp = QGroupBox(tr("settings.cyberpunk_group"))
            cp_layout = QVBoxLayout(cp_grp)
            cp_layout.addWidget(self._setting_row(self._cb_wardrobe))
            wr_hint = QLabel(tr("settings.use_wardrobe_desc"))
            wr_hint.setWordWrap(True)
            cp_layout.addWidget(wr_hint)
            cp_layout.addWidget(self._setting_row(self._cb_body))
            body_hint = QLabel(tr("settings.use_body_management_desc"))
            body_hint.setWordWrap(True)
            cp_layout.addWidget(body_hint)
            scroll_layout.addWidget(cp_grp)
            self._mode_group.buttonToggled.connect(
                lambda _b, _on: self._update_cyberpunk_switches())
            self._cb_wardrobe.toggled.connect(
                lambda _on: self._update_cyberpunk_switches())
            self._update_cyberpunk_switches()

        # Gruppe Mods im Spielordner
        self._keep_deployed_group = QGroupBox(tr("settings.deploy_group"))
        keep_layout = QVBoxLayout(self._keep_deployed_group)
        self._cb_keep_deployed = QCheckBox(tr("settings.keep_mods_deployed"))
        self._cb_keep_deployed.setChecked(
            str(self._idata.get("keep_mods_deployed", "false")).lower()
            in ("true", "1"))
        keep_layout.addWidget(self._setting_row(self._cb_keep_deployed))
        self._keep_deployed_group.setVisible(not use_overlay)
        scroll_layout.addWidget(self._keep_deployed_group)

        # Gruppe Sonstiges
        misc_grp = QGroupBox(tr("settings.misc"))
        misc_layout = QVBoxLayout(misc_grp)
        self._cb_center_dialogs = QCheckBox(tr("settings.center_dialogs"))
        self._cb_center_dialogs.setChecked(
            settings.value("Interface/center_dialogs", False, type=bool))
        misc_layout.addWidget(self._setting_row(self._cb_center_dialogs))
        self._cb_confirm_instance = QCheckBox(tr("settings.confirm_instance_change"))
        self._cb_confirm_instance.setChecked(
            settings.value("Interface/confirm_instance_change", True, type=bool))
        misc_layout.addWidget(self._setting_row(self._cb_confirm_instance))
        # Menüleiste gibt es nur im gewohnten Aufbau
        self._cb_alt_menubar = None
        if not boxes_active():
            self._cb_alt_menubar = QCheckBox(tr("settings.alt_shows_menubar"))
            self._cb_alt_menubar.setChecked(
                settings.value("Interface/show_menubar_on_alt", True, type=bool))
            misc_layout.addWidget(self._setting_row(self._cb_alt_menubar))
        self._cb_shortcut_launch_game = QCheckBox(tr("settings.shortcut_launch_game"))
        self._cb_shortcut_launch_game.setChecked(
            settings.value("Interface/shortcut_launch_game", True, type=bool))
        misc_layout.addWidget(self._setting_row(self._cb_shortcut_launch_game))
        scroll_layout.addWidget(misc_grp)

        misc_btn_row = QHBoxLayout()
        btn_reset_dialogs = QPushButton(tr("settings.reset_dialog_options"))
        btn_reset_dialogs.clicked.connect(lambda checked=False: self._reset_dialog_options())
        misc_btn_row.addWidget(btn_reset_dialogs)
        misc_btn_row.addStretch()
        scroll_layout.addLayout(misc_btn_row)

        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        ag_layout.addWidget(scroll)
        self._tabs.addTab(allgemein, tr("settings.tab_general"))

    def _reset_dialog_options(self):
        """Reset all 'don't show again' dialog choices."""
        from PySide6.QtWidgets import QMessageBox
        s = self._settings()
        s.remove("DialogChoices")
        QMessageBox.information(
            self, tr("dialog.settings_title"),
            tr("settings.dialog_reset_done"))

    def _selected_mode(self) -> str:
        for mode, rb in self._mode_radios.items():
            if rb.isChecked():
                return mode
        return self._initial_mode

    def _update_cyberpunk_switches(self) -> None:
        """Kleiderschrank braucht eigene Mods je Profil, die Körper-Verwaltung
        den Kleiderschrank (sie schaltet beim Körperwechsel die Kleidung mit)."""
        wardrobe_ok = self._selected_mode() != MODE_NORMAL
        self._cb_wardrobe.setEnabled(wardrobe_ok)
        self._cb_body.setEnabled(wardrobe_ok and self._cb_wardrobe.isChecked())

    def _multi_profiles_possible(self) -> bool | None:
        """Kann das Spiel mehrere Profile zugleich spielen? None = Plugin unbekannt."""
        loader = getattr(self, "_plugin_loader", None)
        short = str(self._idata.get("game_short_name", ""))
        plugin = loader.get_game(short) if loader is not None and short else None
        if plugin is None:
            return None
        return multi_profiles_supported(plugin)
