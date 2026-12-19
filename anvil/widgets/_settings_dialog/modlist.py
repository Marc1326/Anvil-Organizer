"""Einstellungen: Reiter Mod Liste."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QGroupBox,
    QCheckBox,
    QLabel,
)

from anvil.core.translator import tr
from anvil.widgets.collapsible_bar import slide_enabled


class _ModListTabMixin:
    def _build_modlist_tab(self, settings):
        # Tab Mod Liste
        modliste_tab = QWidget()
        ml_layout = QVBoxLayout(modliste_tab)
        self._cb_separator_colors = QCheckBox(tr("settings.show_separator_colors"))
        self._cb_separator_colors.setChecked(
            settings.value("ModList/show_separator_colors", True, type=bool))
        ml_layout.addWidget(self._setting_row(self._cb_separator_colors))
        self._cb_external_mods = QCheckBox(tr("settings.show_external_mods"))
        self._cb_external_mods.setChecked(
            settings.value("ModList/show_external_mods", True, type=bool))
        ml_layout.addWidget(self._setting_row(self._cb_external_mods))
        self._cb_remember_filters = QCheckBox(tr("settings.remember_filters"))
        self._cb_remember_filters.setChecked(
            settings.value("ModList/remember_filters", False, type=bool))
        ml_layout.addWidget(self._setting_row(self._cb_remember_filters))
        self._cb_check_updates_install = QCheckBox(tr("settings.check_updates_after_install"))
        self._cb_check_updates_install.setChecked(
            settings.value("ModList/check_updates_after_install", True, type=bool))
        ml_layout.addWidget(self._setting_row(self._cb_check_updates_install))
        self._cb_game_patch = QCheckBox(tr("gamepatch.setting"))
        self._cb_game_patch.setToolTip(tr("gamepatch.setting_tip"))
        self._cb_game_patch.setChecked(
            settings.value("ModList/game_patch_check", True, type=bool))
        zeile = self._setting_row(self._cb_game_patch)
        ml_layout.addWidget(zeile)
        # Nur bei Spielen, deren Patches Anvil beobachtet (Cyberpunk)
        plugin = getattr(self.parent(), "_current_plugin", None)
        zeile.setVisible(bool(getattr(plugin, "GamePatchWatch", False)))
        self._cb_new_mods_top = QCheckBox(tr("settings.new_mods_top"))
        self._cb_new_mods_top.setToolTip(tr("settings.new_mods_top_tip"))
        self._cb_new_mods_top.setChecked(
            settings.value("ModList/new_mods_top", False, type=bool))
        ml_layout.addWidget(self._setting_row(self._cb_new_mods_top))
        self._cb_slide_bars = QCheckBox(tr("settings.slide_bars"))
        self._cb_slide_bars.setToolTip(tr("settings.slide_bars_tip"))
        self._cb_slide_bars.setChecked(slide_enabled())
        ml_layout.addWidget(self._setting_row(self._cb_slide_bars))
        self._cb_auto_collapse_drag = QCheckBox(tr("settings.auto_collapse_on_drag"))
        self._cb_auto_collapse_drag.setChecked(
            settings.value("ModList/auto_collapse_on_drag", False, type=bool))
        ml_layout.addWidget(self._setting_row(self._cb_auto_collapse_drag))
        sep_grp = QGroupBox(tr("settings.collapsible_separators"))
        sep_layout = QVBoxLayout(sep_grp)
        sort_row = QHBoxLayout()
        sort_row.addWidget(QLabel(tr("label.enable_when_sorted")))
        self._cb_collapsible_asc = QCheckBox(tr("settings.ascending_priority"))
        self._cb_collapsible_asc.setChecked(
            settings.value("ModList/collapsible_asc", True, type=bool))
        self._cb_collapsible_dsc = QCheckBox(tr("settings.descending_priority"))
        self._cb_collapsible_dsc.setChecked(
            settings.value("ModList/collapsible_dsc", True, type=bool))
        sort_row.addWidget(self._cb_collapsible_asc)
        sort_row.addWidget(self._cb_collapsible_dsc)
        sort_row.addStretch()
        sep_layout.addLayout(sort_row)
        conflict_row = QHBoxLayout()
        conflict_row.addWidget(QLabel(tr("label.show_conflicts_plugins")))
        self._cb_conflicts_on_sep = QCheckBox(tr("settings.on_separator"))
        self._cb_conflicts_on_sep.setChecked(
            settings.value("ModList/conflicts_on_separator", True, type=bool))
        self._cb_conflicts_from_sep = QCheckBox(tr("settings.from_separator"))
        self._cb_conflicts_from_sep.setChecked(
            settings.value("ModList/conflicts_from_separator", True, type=bool))
        conflict_row.addWidget(self._cb_conflicts_on_sep)
        conflict_row.addWidget(self._cb_conflicts_from_sep)
        self._cb_conflict_highlight = QCheckBox(tr("settings.conflict_highlight_on_select"))
        self._cb_conflict_highlight.setChecked(
            settings.value("ModList/conflict_highlight_on_select", True, type=bool))
        conflict_row.addWidget(self._cb_conflict_highlight)
        conflict_row.addStretch()
        sep_layout.addLayout(conflict_row)
        symbol_row = QHBoxLayout()
        symbol_row.addWidget(QLabel(tr("label.show_separator_symbols")))
        self._cb_sym_conflicts = QCheckBox(tr("settings.symbol_conflicts"))
        self._cb_sym_conflicts.setChecked(
            settings.value("ModList/symbol_conflicts", True, type=bool))
        symbol_row.addWidget(self._cb_sym_conflicts)
        self._cb_sym_flags = QCheckBox(tr("settings.symbol_flags"))
        self._cb_sym_flags.setChecked(
            settings.value("ModList/symbol_flags", True, type=bool))
        symbol_row.addWidget(self._cb_sym_flags)
        self._cb_sym_content = QCheckBox(tr("settings.symbol_content"))
        self._cb_sym_content.setChecked(
            settings.value("ModList/symbol_content", True, type=bool))
        symbol_row.addWidget(self._cb_sym_content)
        self._cb_sym_version = QCheckBox(tr("settings.symbol_version"))
        self._cb_sym_version.setChecked(
            settings.value("ModList/symbol_version", True, type=bool))
        symbol_row.addWidget(self._cb_sym_version)
        symbol_row.addStretch()
        sep_layout.addLayout(symbol_row)
        ml_layout.addWidget(sep_grp)
        self._cb_collapse_per_profile = QCheckBox(tr("settings.profile_dependent_collapse"))
        self._cb_collapse_per_profile.setChecked(
            settings.value("ModList/collapse_per_profile", False, type=bool))
        ml_layout.addWidget(self._cb_collapse_per_profile)
        # Signal-Verbindungen fuer Gruppen-Deaktivierung
        self._cb_collapsible_asc.toggled.connect(self._update_separator_group)
        self._cb_collapsible_dsc.toggled.connect(self._update_separator_group)
        self._update_separator_group()  # Initialer Zustand
        ml_layout.addStretch()
        self._tabs.addTab(modliste_tab, tr("settings.tab_modlist"))

    # ── Mod-Liste-Tab helpers ────────────────────────────────────────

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
