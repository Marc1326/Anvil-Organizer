"""Mod-Liste: Bereiche Frameworks und Presets."""

from PySide6.QtWidgets import QTreeWidgetItem
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QBrush

from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.widgets._mod_list.common import _check_col_width
from anvil.models.mod_list_model import _update_icon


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
        updates = sum(1 for fw in frameworks if fw.get("update"))
        if updates:
            status += " · " + tr("fwupd.status_count", count=updates)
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

                item.setText(1, name)
                item.setText(2, fw.get("description", ""))
                item.setText(3, fw.get("version", ""))
                item.setForeground(3, QBrush(QColor(theme_color("txt3", "#BDBDBD"))))
                neu = fw.get("update", "")
                if neu:
                    item.setText(4, f"→ {neu}")
                    item.setIcon(4, _update_icon())
                    item.setForeground(4, QBrush(QColor(theme_color("warn", "#b8923f"))))
                    item.setToolTip(4, tr("fwupd.tooltip", version=neu))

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
        # Leere Fläche: leeres dict -- dort gibt es nur „Wieder sperren“
        fw_data = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else {}
        if fw_data is not None:
            self.fw_context_menu_requested.emit(
                self._fw_tree.viewport().mapToGlobal(pos), fw_data,
            )
