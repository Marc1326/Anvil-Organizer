"""Script Merger: Status-Icons der Konflikt-Liste."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

from anvil.core.script_merger.models import MergeStatus


# ---------------------------------------------------------------------------
# Status-Icons (gemalte Kreise per QPainter, kein SVG)
# ---------------------------------------------------------------------------

def _status_icon(color: str) -> QIcon:
    """Erzeugt ein rundes farbiges Icon (16x16) fuer die Konflikt-Liste."""
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(2, 2, 12, 12)
    p.end()
    return QIcon(pixmap)


_ICONS: dict[MergeStatus, QIcon] = {}


def _get_icons() -> dict[MergeStatus, QIcon]:
    """Lazy-Init der Icons (QPainter braucht laufende QApplication)."""
    global _ICONS
    if not _ICONS:
        _ICONS = {
            MergeStatus.UNSCANNED: _status_icon("#888888"),
            MergeStatus.AUTO_MERGEABLE: _status_icon("#FFD700"),
            MergeStatus.CONFLICT: _status_icon("#FF4444"),
            MergeStatus.MERGED: _status_icon("#44BB44"),
            MergeStatus.IGNORED: _status_icon("#444444"),
        }
    return _ICONS
