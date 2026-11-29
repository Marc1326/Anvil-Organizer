"""Fenster „Was ist neu“ nach einem Update."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from anvil.core.subprocess_env import host_open_url
from anvil.core.translator import tr
from anvil.core.whats_new import CHANGELOG_URL


class WhatsNewDialog(QDialog):
    def __init__(self, parent, version: str):
        super().__init__(parent)
        self.setWindowTitle(tr("whats_new.title", version=version))
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        intro = QLabel(tr("whats_new.intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        punkte = QLabel(tr("whats_new.items"))
        punkte.setWordWrap(True)
        layout.addWidget(punkte)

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
