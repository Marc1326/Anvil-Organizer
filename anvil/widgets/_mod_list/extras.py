"""Mod-Liste: Bereiche Frameworks, Presets und „Aus Default“."""

from PySide6.QtWidgets import QTreeWidgetItem
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QBrush

from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.widgets._mod_list.common import _check_col_width


class _ExtrasMixin:
    def _on_fw_item_changed(self, item, column: int) -> None:
        """Handle CheckState toggle in the framework tree (col 0)."""
        if column != 0:
            return
        fw_data = item.data(0, Qt.ItemDataRole.UserRole)
        if not fw_data:
            return
        want_active = item.checkState(0) == Qt.CheckState.Checked
        if fw_data.get("locked"):
            self._fw_tree.blockSignals(True)
            try:
                item.setCheckState(
                    0,
                    Qt.CheckState.Checked if fw_data.get("active", True)
                    else Qt.CheckState.Unchecked,
                )
            finally:
                self._fw_tree.blockSignals(False)
            return
        if want_active == bool(fw_data.get("active", True)):
            return
        self.fw_active_toggle.emit(fw_data)

    # ── Frameworks section ────────────────────────────────────────

    def load_frameworks(self, frameworks: list[dict]) -> None:
        """Populate the frameworks tree.

        Each dict may contain: name, description, installed (bool),
        locked (bool), active (bool), version (str).
        If the list is empty the section is hidden.
        """
        self._fw_tree.clear()
        if not frameworks:
            self._fw_container.setVisible(False)
            self.frameworks_changed.emit(0, "")
            return

        self._fw_container.setVisible(True)
        self._fw_label.set_count(len(frameworks))
        # Status-Text wie in der Vorlage („alle installiert" / „x von n")
        installed = sum(1 for fw in frameworks if fw.get("installed"))
        if installed == len(frameworks):
            status = tr("label.fw_all_installed")
        else:
            status = tr("label.fw_installed_count", x=installed, n=len(frameworks))
        self._fw_label.set_status(status)
        self.frameworks_changed.emit(len(frameworks), status)

        self._fw_tree.blockSignals(True)
        try:
            for fw in frameworks:
                item = QTreeWidgetItem()
                name = fw.get("name", "?")
                active = bool(fw.get("active", True))
                installed = fw.get("installed", False)
                locked = bool(fw.get("locked", False))

                item.setText(1, ("\U0001F512 " if locked else "") + name)
                item.setText(2, fw.get("description", ""))
                item.setText(3, fw.get("version", ""))
                item.setForeground(3, QBrush(QColor(theme_color("txt3", "#BDBDBD"))))

                flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
                if not installed:
                    flags &= ~Qt.ItemFlag.ItemIsEnabled
                item.setFlags(flags)
                want_state = (
                    Qt.CheckState.Checked if (installed and active)
                    else Qt.CheckState.Unchecked
                )
                item.setCheckState(0, want_state)
                item.setData(0, Qt.ItemDataRole.UserRole, fw)
                self._fw_tree.addTopLevelItem(item)
        finally:
            self._fw_tree.blockSignals(False)

    # ── Presets section ───────────────────────────────────────────

    def load_presets(self, presets: list[dict], title: str = "") -> None:
        """Fuellt den Presets-Bereich.

        Jeder Eintrag: folder (Ordnername), name (Anzeige), variant, enabled.
        Leere Liste blendet den Bereich aus -- Spiele ohne Presets sehen ihn nie.
        """
        self._ps_tree.blockSignals(True)
        try:
            self._ps_tree.clear()
            if not presets:
                self._ps_container.setVisible(False)
                return

            self._ps_container.setVisible(True)
            self._ps_label.set_title(title or tr("label.presets"))
            self._ps_label.set_count(len(presets))
            aktiv = sum(1 for p in presets if p.get("enabled"))
            self._ps_label.set_status(
                tr("label.presets_active_count", x=aktiv, n=len(presets)))

            for eintrag in presets:
                item = QTreeWidgetItem()
                ordner = eintrag.get("folder", "?")
                item.setText(1, eintrag.get("name") or ordner)
                item.setText(2, eintrag.get("variant", ""))
                # Der Anzeigename ist gekuerzt -- zwei Presets gleichen
                # Namens sind sonst nicht auseinanderzuhalten.
                item.setToolTip(1, ordner)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    0,
                    Qt.CheckState.Checked if eintrag.get("enabled")
                    else Qt.CheckState.Unchecked,
                )
                item.setData(0, Qt.ItemDataRole.UserRole, eintrag)
                self._ps_tree.addTopLevelItem(item)
        finally:
            self._ps_tree.blockSignals(False)

    def _on_ps_item_changed(self, item, column: int) -> None:
        """Preset an- oder abgeschaltet (Spalte 0)."""
        if column != 0:
            return
        daten = item.data(0, Qt.ItemDataRole.UserRole)
        if not daten or not daten.get("folder"):
            return
        an = item.checkState(0) == Qt.CheckState.Checked
        daten["enabled"] = an
        self.preset_toggled.emit(daten["folder"], an)

    def _on_ps_context_menu(self, pos) -> None:
        """Rechtsklick im Presets-Baum weiterreichen."""
        item = self._ps_tree.itemAt(pos)
        if item is None:
            return
        daten = item.data(0, Qt.ItemDataRole.UserRole)
        if daten and daten.get("folder"):
            self.preset_context_menu_requested.emit(
                self._ps_tree.viewport().mapToGlobal(pos), daten["folder"],
            )

    # ── Aus Default ───────────────────────────────────────────────

    def load_shared(self, eintraege: list[dict]) -> None:
        """Fuellt den Bereich „Aus Default“.

        Jeder Eintrag: folder, name (Anzeige), separator (Anzeige), enabled,
        empty_separator (Zeile fuer einen geteilten Trenner ohne Mods),
        framework (entsperrtes Framework -- das laesst sich hier schalten).
        Leere Liste blendet den Bereich aus.
        """
        self._sh_tree.blockSignals(True)
        try:
            self._sh_tree.clear()
            if not eintraege:
                self._sh_container.setVisible(False)
                return
            self._sh_container.setVisible(True)
            self._sh_label.set_count(len(eintraege))
            mit_framework = any(e.get("framework") for e in eintraege)
            self._sh_label.set_status(tr(
                "label.shared_only_mods_in_default" if mit_framework
                else "label.shared_only_in_default"))
            for eintrag in eintraege:
                item = QTreeWidgetItem()
                ordner = eintrag.get("folder", "?")
                item.setText(1, eintrag.get("name") or ordner)
                item.setText(2, eintrag.get("separator", ""))
                if eintrag.get("empty_separator"):
                    hinweis = tr("tooltip.shared_separator_from_default")
                elif eintrag.get("framework"):
                    hinweis = tr("tooltip.shared_framework")
                else:
                    hinweis = tr("tooltip.shared_from_default")
                for spalte in range(3):
                    item.setToolTip(spalte, hinweis)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    0,
                    Qt.CheckState.Checked if eintrag.get("enabled")
                    else Qt.CheckState.Unchecked,
                )
                item.setData(0, Qt.ItemDataRole.UserRole, eintrag)
                self._sh_tree.addTopLevelItem(item)
        finally:
            self._sh_tree.blockSignals(False)

    def _on_sh_item_changed(self, item, column: int) -> None:
        """Geschaltet wird nur in Default -- Klick zuruecknehmen.

        Ausnahme: ein entsperrtes Framework. Das wird nie geteilt und schaltet
        wie in der Liste.
        """
        if column != 0:
            return
        daten = item.data(0, Qt.ItemDataRole.UserRole) or {}
        if daten.get("framework") and daten.get("folder"):
            an = item.checkState(0) == Qt.CheckState.Checked
            daten["enabled"] = an
            self.shared_framework_toggled.emit(daten["folder"], an)
            return
        self._sh_tree.blockSignals(True)
        try:
            item.setCheckState(
                0,
                Qt.CheckState.Checked if daten.get("enabled")
                else Qt.CheckState.Unchecked,
            )
        finally:
            self._sh_tree.blockSignals(False)
        if daten.get("folder"):
            self.shared_toggle_refused.emit(daten["folder"])

    def restore_shared_widths(self) -> None:
        self._ph_shared.restore()
        self._sh_tree.setColumnWidth(0, _check_col_width(with_grip=False))

    def restore_preset_widths(self) -> None:
        """Gespeicherte Spaltenbreiten des Presets-Baums wiederherstellen."""
        self._ph_presets.restore()
        self._ps_tree.setColumnWidth(0, _check_col_width(with_grip=False))

    def restore_framework_widths(self) -> None:
        """Restore saved column widths for the frameworks tree."""
        self._ph_frameworks.restore()
        # Col 0 is the fixed check column — always force width regardless of saved state
        self._fw_tree.setColumnWidth(0, _check_col_width(with_grip=False))

    def _on_fw_context_menu(self, pos) -> None:
        """Forward framework context menu request with item data."""
        item = self._fw_tree.itemAt(pos)
        if item is None:
            return
        fw_data = item.data(0, Qt.ItemDataRole.UserRole)
        if fw_data:
            self.fw_context_menu_requested.emit(
                self._fw_tree.viewport().mapToGlobal(pos), fw_data,
            )
