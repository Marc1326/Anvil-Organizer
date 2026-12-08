"""FilterChip: Toggleable chip button for the filter panel.

Styled via QSS using the object name ``filterChip``.
Active/inactive states use the ``:checked`` / default QSS pseudo-states.
"""

from PySide6.QtWidgets import QPushButton, QSizePolicy
from PySide6.QtCore import Qt

class FilterChip(QPushButton):
    """A small, checkable chip button representing one filter criterion."""

    def __init__(self, text: str, chip_id: int = 0, parent=None):
        # „&“ verdoppeln, sonst wird es zum Tastenkürzel (Unterstrich)
        super().__init__(text.replace("&", "&&"), parent)
        self.name = text
        self.setObjectName("filterChip")
        self.setCheckable(True)
        self.chip_id = chip_id
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(26)
        # Kontextmenü wird vom Parent (_cat_container) gehandelt
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
