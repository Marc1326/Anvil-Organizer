"""Einstellungen: Bereich Ladereihenfolge."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox

from anvil.core.translator import tr
from anvil.widgets._settings_dialog.pages import switch_row


class _LoadOrderPageMixin:
    def _build_load_order_page(self, settings):
        page = self._pages.add_page(
            "load_order", tr("settings.tab_load_order"), tr("settings.sub_load_order"))
        self._load_order_auto_sort = QCheckBox(tr("settings.load_order_auto_sort"))
        auto_sort = settings.value("LoadOrder/auto_sort_on_deploy", None)
        if auto_sort is None:
            auto_sort = settings.value(
                "LOOT/auto_sort_on_deploy", False, type=bool
            )
        self._load_order_auto_sort.setChecked(
            str(auto_sort).lower() in {"1", "true", "yes"}
            if not isinstance(auto_sort, bool)
            else auto_sort
        )
        page.section(tr("settings.tab_load_order")).add(
            switch_row(self._load_order_auto_sort, tr("settings.native_sort_description")))
        page.body.addStretch(1)
