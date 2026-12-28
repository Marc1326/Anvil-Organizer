"""Einstellungen: Bereich Mod-Liste."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox

from anvil.core.translator import tr
from anvil.widgets._settings_dialog.pages import SettingRow, setting_chip, switch_row
from anvil.widgets.collapsible_bar import slide_enabled


class _ModListPageMixin:
    def _build_modlist_page(self, settings):
        page = self._pages.add_page(
            "modlist", tr("settings.tab_modlist"), tr("settings.sub_modlist"))

        new_mods = page.section(tr("settings.new_mods_group"))
        self._cb_new_mods_top = QCheckBox(tr("settings.new_mods_top"))
        self._cb_new_mods_top.setChecked(
            settings.value("ModList/new_mods_top", False, type=bool))
        new_mods.add(switch_row(self._cb_new_mods_top, tr("settings.new_mods_top_tip")))
        self._cb_check_updates_install = QCheckBox(tr("settings.check_updates_after_install"))
        self._cb_check_updates_install.setChecked(
            settings.value("ModList/check_updates_after_install", True, type=bool))
        new_mods.add(switch_row(self._cb_check_updates_install, tr("settings.check_updates_install_desc")))
        self._cb_external_mods = QCheckBox(tr("settings.show_external_mods"))
        self._cb_external_mods.setChecked(
            settings.value("ModList/show_external_mods", True, type=bool))
        new_mods.add(switch_row(self._cb_external_mods, tr("settings.external_mods_desc")))
        self._cb_game_patch = QCheckBox(tr("gamepatch.setting"))
        self._cb_game_patch.setChecked(
            settings.value("ModList/game_patch_check", True, type=bool))
        # Nur bei Spielen, deren Patches Anvil beobachtet (Cyberpunk)
        plugin = getattr(self.parent(), "_current_plugin", None)
        new_mods.add(switch_row(self._cb_game_patch, tr("gamepatch.setting_tip"))).setVisible(
            bool(getattr(plugin, "GamePatchWatch", False)))

        view = page.section(tr("settings.view_group"))
        self._cb_remember_filters = QCheckBox(tr("settings.remember_filters"))
        self._cb_remember_filters.setChecked(
            settings.value("ModList/remember_filters", False, type=bool))
        view.add(switch_row(self._cb_remember_filters, tr("settings.remember_filters_desc")))
        self._cb_slide_bars = QCheckBox(tr("settings.slide_bars"))
        self._cb_slide_bars.setChecked(slide_enabled())
        view.add(switch_row(self._cb_slide_bars, tr("settings.slide_bars_tip")))
        self._cb_separator_colors = QCheckBox(tr("settings.show_separator_colors"))
        self._cb_separator_colors.setChecked(
            settings.value("ModList/show_separator_colors", True, type=bool))
        view.add(switch_row(self._cb_separator_colors, tr("settings.separator_colors_desc")))
        self._cb_conflict_highlight = QCheckBox(tr("settings.conflict_highlight_on_select"))
        self._cb_conflict_highlight.setChecked(
            settings.value("ModList/conflict_highlight_on_select", True, type=bool))
        view.add(switch_row(self._cb_conflict_highlight, tr("settings.conflict_highlight_desc")))

        separators = page.section(tr("settings.separators_group"))
        self._cb_collapsible_asc = QCheckBox(tr("settings.ascending_priority"))
        self._cb_collapsible_asc.setChecked(
            settings.value("ModList/collapsible_asc", True, type=bool))
        self._cb_collapsible_dsc = QCheckBox(tr("settings.descending_priority"))
        self._cb_collapsible_dsc.setChecked(
            settings.value("ModList/collapsible_dsc", True, type=bool))
        separators.add(SettingRow(
            tr("settings.collapsible_separators"), "", setting_chip(self._cb_collapsible_asc), setting_chip(self._cb_collapsible_dsc)))
        self._cb_sym_conflicts = QCheckBox(tr("settings.symbol_conflicts"))
        self._cb_sym_conflicts.setChecked(
            settings.value("ModList/symbol_conflicts", True, type=bool))
        self._cb_sym_flags = QCheckBox(tr("settings.symbol_flags"))
        self._cb_sym_flags.setChecked(
            settings.value("ModList/symbol_flags", True, type=bool))
        self._cb_sym_content = QCheckBox(tr("settings.symbol_content"))
        self._cb_sym_content.setChecked(
            settings.value("ModList/symbol_content", True, type=bool))
        self._cb_sym_version = QCheckBox(tr("settings.symbol_version"))
        self._cb_sym_version.setChecked(
            settings.value("ModList/symbol_version", True, type=bool))
        separators.add(SettingRow(
            tr("settings.symbols_on_separator"), "", setting_chip(self._cb_sym_conflicts), setting_chip(self._cb_sym_flags), setting_chip(self._cb_sym_content), setting_chip(self._cb_sym_version)))
        self._cb_conflicts_on_sep = QCheckBox(tr("settings.on_separator"))
        self._cb_conflicts_on_sep.setChecked(
            settings.value("ModList/conflicts_on_separator", True, type=bool))
        self._cb_conflicts_from_sep = QCheckBox(tr("settings.from_separator"))
        self._cb_conflicts_from_sep.setChecked(
            settings.value("ModList/conflicts_from_separator", True, type=bool))
        separators.add(SettingRow(
            tr("settings.conflicts_group"), "", setting_chip(self._cb_conflicts_on_sep), setting_chip(self._cb_conflicts_from_sep)))
        self._cb_collapse_per_profile = QCheckBox(tr("settings.profile_dependent_collapse"))
        self._cb_collapse_per_profile.setChecked(
            settings.value("ModList/collapse_per_profile", False, type=bool))
        separators.add(switch_row(self._cb_collapse_per_profile, tr("settings.collapse_per_profile_desc")))
        self._cb_auto_collapse_drag = QCheckBox(tr("settings.auto_collapse_on_drag"))
        self._cb_auto_collapse_drag.setChecked(
            settings.value("ModList/auto_collapse_on_drag", False, type=bool))
        separators.add(switch_row(self._cb_auto_collapse_drag, tr("settings.auto_collapse_desc")))
        page.body.addStretch(1)

        self._cb_collapsible_asc.toggled.connect(self._update_separator_group)
        self._cb_collapsible_dsc.toggled.connect(self._update_separator_group)
        self._update_separator_group()

    def _update_separator_group(self) -> None:
        """Enable/disable separator sub-widgets based on Asc/Dsc checkboxes.

        Wenn weder Asc noch Dsc aktiviert sind, werden die
        Konflikte- und Symbol-Checkboxen innerhalb der Separator-Gruppe
        deaktiviert, da sie ohne einklappbare Separatoren keinen Sinn haben.
        """
        enabled = (self._cb_collapsible_asc.isChecked()
                   or self._cb_collapsible_dsc.isChecked())
        for w in (self._cb_conflicts_on_sep, self._cb_conflicts_from_sep,
                  self._cb_sym_conflicts, self._cb_sym_flags,
                  self._cb_sym_content, self._cb_sym_version):
            w.setEnabled(enabled)
