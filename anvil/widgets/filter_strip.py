"""Schmale Filter-Leiste zwischen Profilen und Mod-Liste.

Oben „»“ klappt das Filter-Panel auf, darunter Schnellfilter für die
häufigsten Eigenschaften. Die Schnellfilter schalten dieselben Chips wie
das Filter-Panel — es gibt nur einen Filterzustand.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QToolButton, QVBoxLayout

from anvil.core.translator import tr
from anvil.widgets.filter_panel import (
    FilterPanel,
    PROP_CONFLICT_LOSE,
    PROP_CONFLICT_WIN,
    PROP_DISABLED,
    PROP_ENABLED,
)

STRIP_WIDTH = 38

# (Chip, Zeichen, Übersetzung des Chips)
_QUICK_FILTERS = (
    (PROP_ENABLED, "✓", "filter.prop_enabled"),
    (PROP_DISABLED, "✕", "filter.prop_disabled"),
    (PROP_CONFLICT_WIN, "▲", "filter.prop_conflict_win"),
    (PROP_CONFLICT_LOSE, "⚠", "filter.prop_conflict_lose"),
)


class FilterStrip(QFrame):
    """Leiste mit Aufklapp-Knopf und Schnellfiltern."""

    toggle_requested = Signal(bool)  # True = Filter-Panel öffnen

    def __init__(self, panel: FilterPanel, parent=None):
        super().__init__(parent)
        self.setObjectName("filterStrip")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(STRIP_WIDTH)
        self._panel = panel

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 8, 4, 8)
        lay.setSpacing(6)

        self._toggle = self._button("»", tr("filter.strip_toggle"))
        self._toggle.setObjectName("filterStripToggle")
        self._toggle.clicked.connect(
            lambda checked=False: self.toggle_requested.emit(checked))
        lay.addWidget(self._toggle, 0, Qt.AlignmentFlag.AlignHCenter)

        self._quick: dict[int, QToolButton] = {}
        for chip_id, symbol, key in _QUICK_FILTERS:
            btn = self._button(symbol, tr(key))
            btn.toggled.connect(
                lambda on, c=chip_id: self._panel.set_property_checked(c, on))
            lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
            self._quick[chip_id] = btn
        lay.addStretch(1)

        panel.filter_changed.connect(self.sync)
        self.sync()

    def _button(self, text: str, tip: str) -> QToolButton:
        btn = QToolButton(self)
        btn.setObjectName("filterStripBtn")
        btn.setText(text)
        btn.setToolTip(tip)
        btn.setCheckable(True)
        btn.setFixedSize(28, 28)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def sync(self) -> None:
        """Knöpfe an den Zustand des Filter-Panels angleichen."""
        aktiv = self._panel.active_property_ids()
        for chip_id, btn in self._quick.items():
            btn.blockSignals(True)
            btn.setChecked(chip_id in aktiv)
            btn.blockSignals(False)
        offen = self._panel.is_open()
        self._toggle.blockSignals(True)
        self._toggle.setChecked(offen)
        self._toggle.setText("«" if offen else "»")
        self._toggle.blockSignals(False)
