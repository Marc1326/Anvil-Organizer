"""Einstellungen — QDialog."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QComboBox,
    QPushButton,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSpinBox,
)
from PySide6.QtCore import Qt, QSettings

from anvil.core.ui_helpers import fixed_size_on_screen
from anvil.plugins.plugin_loader import PluginLoader
from anvil.styles import cyber_red
from anvil.styles.dark_theme import apply_theme
from anvil.core.translator import Translator, tr
from anvil.widgets.collapsible_bar import SLIDE_KEY, CollapsibleSectionBar
from anvil.widgets._settings_dialog.general import _GeneralPageMixin
from anvil.widgets._settings_dialog.style import _StylePageMixin
from anvil.widgets._settings_dialog.modlist import _ModListPageMixin
from anvil.widgets._settings_dialog.pages import SettingsPages
from anvil.widgets._settings_dialog.paths import _PathsPageMixin
from anvil.widgets._settings_dialog.nexus import _NexusPageMixin
from anvil.widgets._settings_dialog.plugins import _PluginsPageMixin
from anvil.widgets._settings_dialog.diagnostics import _DiagnosticsPageMixin
from anvil.widgets._settings_dialog.script_merger import _ScriptMergerPageMixin
from anvil.widgets._settings_dialog.load_order import _LoadOrderPageMixin
from anvil.widgets._settings_dialog.expert import _ExpertPageMixin
from anvil.widgets._settings_dialog.cyberpunk import _CyberpunkPageMixin


def restart_after_language_change(main_win) -> None:
    """Derselbe Neustart wie beim Wechsel des Aufbaus: Fenster schliessen,
    danach ersetzt anvil.main den Prozess. Ein zweiter Prozess neben dem
    alten prallte am Einzel-Instanz-Socket ab."""
    if main_win is not None and hasattr(main_win, "_restart_anvil"):
        main_win._restart_anvil()
        return
    from anvil.core.restart import request_restart
    request_restart()
    QApplication.quit()


class SettingsDialog(
    _GeneralPageMixin,
    _StylePageMixin,
    _ModListPageMixin,
    _PathsPageMixin,
    _NexusPageMixin,
    _PluginsPageMixin,
    _DiagnosticsPageMixin,
    _ScriptMergerPageMixin,
    _LoadOrderPageMixin,
    _ExpertPageMixin,
    _CyberpunkPageMixin,
    QDialog,
):
    def __init__(self, parent=None, plugin_loader: PluginLoader | None = None,
                 instance_manager=None, on_clear_modindex=None,
                 diagnostics_provider=None, on_storage_migration=None,
                 on_locate_storage=None):
        super().__init__(parent)
        self._plugin_loader = plugin_loader
        self._instance_manager = instance_manager
        self._on_clear_modindex = on_clear_modindex
        self._diagnostics_provider = diagnostics_provider
        self._on_storage_migration = on_storage_migration
        self._on_locate_storage = on_locate_storage
        self.setWindowTitle(tr("dialog.settings_title"))
        # Feste Vorlage-Größe, rahmenlos mit eigener Titelleiste,
        # Radius 12 + 1px-Rahmen (Fensterecken transparent)
        self._backdrop = None
        self.setObjectName("settingsDlg")
        fixed_size_on_screen(self, 1320, 820, parent)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)

        outer = QVBoxLayout(self)
        outer.setSpacing(0)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QWidget()
        frame.setObjectName("modalFrame")
        frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(frame)
        layout = QVBoxLayout(frame)
        layout.setSpacing(0)
        layout.setContentsMargins(1, 1, 1, 1)
        title_bar = QWidget()
        title_bar.setObjectName("instTitleBar")
        title_bar.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True)
        title_bar.setFixedHeight(64)
        tb = QHBoxLayout(title_bar)
        tb.setContentsMargins(20, 0, 16, 0)
        tb.setSpacing(14)
        self._back_btn = QPushButton("← " + tr("settings.overview"))
        self._back_btn.setObjectName("setCancelBtn")
        self._back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_btn.clicked.connect(self._go_to_overview)
        tb.addWidget(self._back_btn)
        self._title_lbl = QLabel()
        self._title_lbl.setObjectName("instTitleLabel")
        tb.addWidget(self._title_lbl)
        tb.addStretch()
        self._search = QLineEdit()
        self._search.setPlaceholderText(tr("settings.search_placeholder"))
        self._search.setClearButtonEnabled(True)
        self._search.setFixedWidth(320)
        tb.addWidget(self._search)
        x_btn = QPushButton("✕")
        x_btn.setObjectName("instCloseBtn")
        x_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        x_btn.clicked.connect(self.reject)
        tb.addWidget(x_btn)
        layout.addWidget(title_bar)

        settings = self._settings()
        self._pages = SettingsPages()
        self._pages.page_changed.connect(self._on_page_changed)
        self._search.textChanged.connect(self._pages.search)
        self._search.returnPressed.connect(
            lambda: self._pages.open_first_hit(self._search.text()))

        # Load instance data (used by multiple pages)
        self._idata = {}
        self._instance_path = None
        if self._instance_manager is not None:
            cur = self._instance_manager.current_instance()
            if cur:
                self._idata = self._instance_manager.load_instance(cur)
                self._instance_path = self._instance_manager.instances_path() / cur
        use_overlay = str(self._idata.get("use_overlay", "false")).lower() in (
            "true", "1"
        )

        # Reihenfolge der Kacheln in der Übersicht
        self._build_general_page(settings, use_overlay)
        self._build_style_page(settings)
        self._build_modlist_page(settings)
        self._build_nexus_page()
        self._build_cyberpunk_page()
        self._build_paths_page()
        self._build_load_order_page(settings)
        self._build_script_merger_page(settings)
        self._build_expert_page(use_overlay)
        self._build_plugins_page()
        self._build_diagnostics_page()

        self._check_overlay_requirements()

        layout.addWidget(self._pages, 1)
        self._pages.mark_last(settings.value("SettingsDialog/last_page", "", type=str))
        self._pages.show_overview()

        # Unten: Abbrechen, Speichern
        ok_btn = QPushButton(tr("settings.save_button"))
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton(tr("button.cancel"))
        cancel_btn.clicked.connect(self.reject)
        footer = QWidget()
        footer.setObjectName("instFooter")
        footer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        footer.setFixedHeight(60)
        fr = QHBoxLayout(footer)
        fr.setContentsMargins(16, 0, 16, 0)
        fr.setSpacing(8)
        fr.addStretch()
        ok_btn.setObjectName("setOkBtn")
        ok_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setObjectName("setCancelBtn")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        fr.addWidget(cancel_btn)
        fr.addWidget(ok_btn)
        layout.addWidget(footer)

        # Enter im Suchfeld soll den Treffer öffnen, nicht das Fenster speichern
        for btn in self.findChildren(QPushButton):
            btn.setAutoDefault(False)

        # Scroll-Schutz: Rad über Combo/Spinbox verstellt sonst Werte
        for w in self.findChildren(QComboBox) + self.findChildren(QSpinBox):
            w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            w.installEventFilter(self)

    def _go_to_overview(self, checked=False) -> None:
        if self._search.text():
            self._search.clear()  # leert die Suche und zeigt die Übersicht
        else:
            self._pages.show_overview()

    def _on_page_changed(self, title: str) -> None:
        self._title_lbl.setText(title or tr("dialog.settings_title"))
        self._back_btn.setVisible(bool(title))

    def eventFilter(self, obj, event):  # noqa: N802
        """Mausrad über Combos/Spinboxen nur mit Fokus — sonst verstellt
        das Scrollen der Seite versehentlich Werte (Theme-Live-Preview!)."""
        from PySide6.QtCore import QEvent
        if event.type() == QEvent.Type.Wheel and not obj.hasFocus():
            return True
        return super().eventFilter(obj, event)

    def exec(self):  # noqa: A003
        """Hauptfenster abdunkeln, solange der Dialog offen ist."""
        if self.parent() is not None:
            from anvil.widgets.modal_backdrop import ModalBackdrop
            backdrop = ModalBackdrop(self.parent().window())
            try:
                return super().exec()
            finally:
                backdrop.dismiss()
        return super().exec()

    @staticmethod
    def _settings() -> QSettings:
        path = str(Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf")
        return QSettings(path, QSettings.Format.IniFormat)

    def accept(self):
        """Save all settings, then close."""
        self._preview_timer.stop()
        settings = self._settings()
        settings.setValue("style/theme", self._selected_modern_theme())
        settings.setValue("style/accent", self._selected_accent)
        settings.setValue("style/density", self._selected_density)
        settings.setValue("style/cyber_pair", self._selected_pair)
        settings.setValue(cyber_red.SETTINGS_KEY, self._selected_variant)
        # Sprache speichern
        lang_idx = self._lang_combo.currentIndex()
        new_lang = self._lang_codes[lang_idx] if 0 <= lang_idx < len(self._lang_codes) else self._initial_lang
        settings.setValue("General/language", new_lang)
        # Bereich Allgemein — QSettings
        settings.setValue("General/check_for_updates", self._cb_check_updates.isChecked())
        settings.setValue("Interface/center_dialogs", self._cb_center_dialogs.isChecked())
        settings.setValue("Interface/confirm_instance_change", self._cb_confirm_instance.isChecked())
        if self._cb_alt_menubar is not None:
            settings.setValue("Interface/show_menubar_on_alt", self._cb_alt_menubar.isChecked())
        settings.setValue("Interface/shortcut_launch_game", self._cb_shortcut_launch_game.isChecked())
        settings.setValue("Interface/hide_downloads_after_install", self._cb_hide_downloads.isChecked())
        # Bereich Mod Liste
        settings.setValue("ModList/remember_filters", self._cb_remember_filters.isChecked())
        settings.setValue("ModList/new_mods_top", self._cb_new_mods_top.isChecked())
        settings.setValue(SLIDE_KEY, self._cb_slide_bars.isChecked())
        settings.setValue("ModList/collapsible_asc", self._cb_collapsible_asc.isChecked())
        settings.setValue("ModList/collapsible_dsc", self._cb_collapsible_dsc.isChecked())
        settings.setValue("ModList/collapse_per_profile", self._cb_collapse_per_profile.isChecked())
        settings.setValue("ModList/show_separator_colors", self._cb_separator_colors.isChecked())
        settings.setValue("ModList/show_external_mods", self._cb_external_mods.isChecked())
        settings.setValue("ModList/check_updates_after_install", self._cb_check_updates_install.isChecked())
        settings.setValue("ModList/game_patch_check", self._cb_game_patch.isChecked())
        settings.setValue("ModList/auto_collapse_on_drag", self._cb_auto_collapse_drag.isChecked())
        settings.setValue("ModList/conflicts_on_separator", self._cb_conflicts_on_sep.isChecked())
        settings.setValue("ModList/conflicts_from_separator", self._cb_conflicts_from_sep.isChecked())
        settings.setValue("ModList/conflict_highlight_on_select", self._cb_conflict_highlight.isChecked())
        settings.setValue("ModList/symbol_conflicts", self._cb_sym_conflicts.isChecked())
        settings.setValue("ModList/symbol_flags", self._cb_sym_flags.isChecked())
        settings.setValue("ModList/symbol_content", self._cb_sym_content.isChecked())
        settings.setValue("ModList/symbol_version", self._cb_sym_version.isChecked())
        # Bereich Nexus — Optionen
        settings.setValue("Nexus/tracking_enabled", self._cb_nexus_tracking.isChecked())
        settings.setValue("Nexus/hide_api_counter", self._cb_nexus_hide_api.isChecked())
        settings.setValue("Nexus/category_mapping_enabled", self._cb_nexus_catmap.isChecked())
        # Bevorzugter Download-Server (leer = automatisch / erster verfügbarer)
        pref_item = self._nexus_pref_list.currentItem()
        pref_server = pref_item.data(Qt.ItemDataRole.UserRole) if pref_item else ""
        settings.setValue("Nexus/preferred_server", pref_server or "")
        # Bereich Script Merger
        settings.setValue("ScriptMerger/check_scripts", self._cb_sm_check_scripts.isChecked())
        settings.setValue("ScriptMerger/check_xml", self._cb_sm_check_xml.isChecked())
        settings.setValue("ScriptMerger/kdiff3_path", self._le_sm_kdiff3_path.text())
        settings.setValue("ScriptMerger/review_in_kdiff3", self._cb_sm_review_in_kdiff3.isChecked())
        settings.setValue("ScriptMerger/auto_delete_stale", self._cb_sm_auto_delete_stale.isChecked())
        settings.setValue("ScriptMerger/auto_overwrite", self._cb_sm_auto_overwrite.isChecked())
        # Native load-order settings
        settings.setValue(
            "LoadOrder/auto_sort_on_deploy", self._load_order_auto_sort.isChecked()
        )
        settings.setValue("SettingsDialog/last_page", self._pages.last_page)
        settings.sync()  # Sicherstellen dass Änderungen geschrieben werden
        CollapsibleSectionBar.refresh_slide()

        # Pfade in Instanz-Config speichern
        if self._instance_manager is not None:
            cur = self._instance_manager.current_instance()
            if cur:
                idata = self._instance_manager.load_instance(cur)
                ipath = str(self._instance_manager.instances_path() / cur)

                # Absolute Pfade zurück in %INSTANCE_DIR% konvertieren
                def _unresolve(val: str) -> str:
                    if val.startswith(ipath):
                        return val.replace(ipath, "%INSTANCE_DIR%", 1)
                    return val

                idata["path_downloads_directory"] = _unresolve(self._le_downloads.text())
                idata["path_mods_directory"] = _unresolve(self._le_mods.text())
                idata["path_profiles_directory"] = _unresolve(self._le_profiles.text())
                idata["path_overwrite_directory"] = _unresolve(self._le_overwrite.text())
                idata["game_path"] = self._le_game_path.text()
                idata["local_inis"] = self._cb_local_inis.isChecked()
                idata["use_wardrobe"] = self._cb_wardrobe.isChecked()
                idata["use_body_management"] = self._cb_body.isChecked()
                idata["use_translations"] = self._cb_translations.isChecked()
                idata["keep_mods_deployed"] = (
                    self._cb_keep_deployed.isChecked()
                    and not self._radio_overlay.isChecked()
                )
                if not getattr(self, "_overlay_locked", False):
                    idata["use_overlay"] = self._radio_overlay.isChecked()
                self._instance_manager.save_instance(cur, idata)

        super().accept()

        # Sprachwechsel: Bestätigung + Neustart
        if new_lang != self._initial_lang:
            Translator.instance().load(new_lang)
            from PySide6.QtWidgets import QMessageBox
            main_win = None
            for w in QApplication.topLevelWidgets():
                if hasattr(w, 'statusBar'):
                    main_win = w
                    break
            msg = QMessageBox(main_win)
            msg.setWindowTitle(tr("settings.language_changed_title"))
            msg.setText(tr("settings.language_changed_message"))
            msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            msg.setDefaultButton(QMessageBox.StandardButton.Yes)
            if msg.exec() == QMessageBox.StandardButton.Yes:
                restart_after_language_change(main_win)
                return

    def reject(self):
        """Revert theme + colors to the previous saved state and close."""
        # Sonst stellt eine noch wartende Vorschau das Design nach dem Schließen um
        self._preview_timer.stop()
        if self._preview_dirty:
            app = QApplication.instance()
            if app:
                apply_theme(app, self._previous_theme,
                            accent=self._previous_accent,
                            density=self._previous_density,
                            pair=self._previous_pair,
                            variant=self._previous_variant)
                # Spaltenbreiten + Zeilenhöhen an das zurückgesetzte Theme anpassen
                from PySide6.QtWidgets import QTreeView
                for w in app.allWidgets():
                    if hasattr(w, "apply_theme_metrics"):
                        w.apply_theme_metrics()
                    if isinstance(w, QTreeView):
                        w.doItemsLayout()
        self._settings().setValue("SettingsDialog/last_page", self._pages.last_page)
        super().reject()
