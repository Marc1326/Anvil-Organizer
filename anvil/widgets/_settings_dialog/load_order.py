"""Einstellungen: Reiter Ladereihenfolge."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QVBoxLayout,
    QWidget,
    QGroupBox,
    QCheckBox,
    QLabel,
    QFormLayout,
)

from anvil.core.translator import tr


class _LoadOrderTabMixin:
    def _build_load_order_tab(self, settings):
        # ── Native load-order sorting tab ─────────────────────────────
        load_order_tab = QWidget()
        load_order_tab_layout = QVBoxLayout(load_order_tab)

        description = QLabel(tr("settings.native_sort_description"))
        description.setWordWrap(True)
        load_order_tab_layout.addWidget(description)

        opts_grp = QGroupBox(tr("settings.tab_load_order"))
        opts_layout = QFormLayout(opts_grp)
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
        opts_layout.addRow(self._load_order_auto_sort)
        load_order_tab_layout.addWidget(opts_grp)
        load_order_tab_layout.addStretch()
        self._tabs.addTab(load_order_tab, tr("settings.tab_load_order"))
