"""Einstellungen: Bereich Script Merger."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QFileDialog, QLineEdit, QPushButton

from anvil.core.translator import tr
from anvil.widgets._settings_dialog.pages import SettingRow, switch_row


class _ScriptMergerPageMixin:
    def _build_script_merger_page(self, settings):
        page = self._pages.add_page(
            "script_merger", tr("settings.tab_script_merger"), tr("settings.sub_script_merger"))

        scan = page.section(tr("settings.sm_scan_group"))
        self._cb_sm_check_scripts = QCheckBox(tr("settings.sm_check_scripts"))
        self._cb_sm_check_scripts.setChecked(
            settings.value("ScriptMerger/check_scripts", True, type=bool))
        scan.add(switch_row(self._cb_sm_check_scripts))
        self._cb_sm_check_xml = QCheckBox(tr("settings.sm_check_xml"))
        self._cb_sm_check_xml.setChecked(
            settings.value("ScriptMerger/check_xml", True, type=bool))
        scan.add(switch_row(self._cb_sm_check_xml))

        tool = page.section(tr("settings.sm_merge_tool_group"))
        self._le_sm_kdiff3_path = QLineEdit(
            settings.value("ScriptMerger/kdiff3_path", "kdiff3", type=str))
        browse = QPushButton(tr("settings.sm_browse"))
        browse.clicked.connect(lambda checked=False: self._browse_kdiff3())
        tool.add(SettingRow(tr("settings.sm_kdiff3_path"), "",
                            self._le_sm_kdiff3_path, browse, wide=True))
        self._cb_sm_review_in_kdiff3 = QCheckBox(tr("settings.sm_review_in_kdiff3"))
        self._cb_sm_review_in_kdiff3.setChecked(
            settings.value("ScriptMerger/review_in_kdiff3", False, type=bool))
        tool.add(switch_row(self._cb_sm_review_in_kdiff3))

        auto = page.section(tr("settings.sm_automation_group"))
        self._cb_sm_auto_delete_stale = QCheckBox(tr("settings.sm_auto_delete_stale"))
        self._cb_sm_auto_delete_stale.setChecked(
            settings.value("ScriptMerger/auto_delete_stale", True, type=bool))
        auto.add(switch_row(self._cb_sm_auto_delete_stale))
        self._cb_sm_auto_overwrite = QCheckBox(tr("settings.sm_auto_overwrite"))
        self._cb_sm_auto_overwrite.setChecked(
            settings.value("ScriptMerger/auto_overwrite", True, type=bool))
        auto.add(switch_row(self._cb_sm_auto_overwrite))
        page.body.addStretch(1)

    def _browse_kdiff3(self) -> None:
        """Oeffnet einen Dateidialog zum Auswaehlen der KDiff3-Executable."""
        path, _ = QFileDialog.getOpenFileName(
            self, tr("settings.sm_kdiff3_path"), self._le_sm_kdiff3_path.text(),
        )
        if path:
            self._le_sm_kdiff3_path.setText(path)
