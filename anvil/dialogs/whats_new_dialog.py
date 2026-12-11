"""Fenster „Was ist neu“ nach einem Update."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
)

from anvil.core.subprocess_env import host_open_url
from anvil.core.translator import tr
from anvil.core.whats_new import CHANGELOG_URL, items_html, title_html


class WhatsNewDialog(QDialog):
    def __init__(self, parent, version: str, mit_2_0: bool = False):
        super().__init__(parent)
        # Schriftgröße kommt aus dem Theme (#whatsNewDialog)
        self.setObjectName("whatsNewDialog")
        self.setWindowTitle(tr("whats_new.title", version=version))
        self.setMinimumWidth(620)
        self.resize(680, 640)

        layout = QVBoxLayout(self)
        intro = QLabel(tr("whats_new.intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        inhalt = items_html(tr("whats_new.items"))
        if mit_2_0:
            inhalt += title_html(tr("whats_new.title_2_0")) + items_html(tr("whats_new.items_2_0"))
        self._punkte = QLabel(inhalt)
        self._punkte.setObjectName("whatsNewItems")
        self._punkte.setTextFormat(Qt.TextFormat.RichText)
        self._punkte.setWordWrap(True)
        self._punkte.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._punkte.setContentsMargins(10, 2, 14, 8)

        flaeche = QScrollArea()
        flaeche.setFrameShape(QFrame.Shape.NoFrame)
        flaeche.setWidgetResizable(True)
        flaeche.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        flaeche.setWidget(self._punkte)
        layout.addWidget(flaeche, 1)

        mehr = QLabel(tr("whats_new.more"))
        mehr.setWordWrap(True)
        layout.addWidget(mehr)

        knoepfe = QHBoxLayout()
        changelog = QPushButton(tr("whats_new.open_changelog"))
        changelog.clicked.connect(lambda _checked=False: host_open_url(CHANGELOG_URL))
        knoepfe.addWidget(changelog)
        knoepfe.addStretch()
        ok = QPushButton(tr("button.ok"))
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        knoepfe.addWidget(ok)
        layout.addLayout(knoepfe)
