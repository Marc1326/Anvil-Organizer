"""Fenster, wenn ein Ordner eines Spiels fehlt.

Eine leere Mod-Liste sieht aus, als wäre alles gelöscht. Das Fenster sagt,
welcher Ordner fehlt, dass die Mods noch da sind, und was man tun kann.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from anvil.core.translator import tr


class StorageMissingDialog(QDialog):
    """Nicht blockierend (``open()``), damit der Start weiterläuft.

    *downloads*: nur der Download-Ordner fehlt -- die Mods sind geladen,
    Knöpfe „Ordner neu anlegen“, „Anderen Ordner wählen …“, „Später“.
    Sonst fehlt ein Ordner, ohne den Anvil das Spiel nicht lädt:
    „Nochmal versuchen“, „Anderen Ordner wählen …“, „Schließen“.
    """

    def __init__(self, parent, path: str, component: str = "downloads",
                 downloads: bool = True):
        super().__init__(parent)
        self.setObjectName("storageMissingDialog")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(560)
        self.choice = ""

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        if downloads:
            self.setWindowTitle(tr("storage.missing_downloads_title"))
            text = tr("storage.missing_downloads_text", path=path)
        else:
            self.setWindowTitle(tr("storage.missing_storage_title"))
            label = tr(f"storage.component_{component}")
            if label == f"storage.component_{component}":
                label = component
            text = tr("storage.missing_storage_text", path=path, component=label,
                      not_deleted=tr("storage.missing_not_deleted"))

        self.message = QLabel(text)
        self.message.setObjectName("storageMissingText")
        self.message.setWordWrap(True)
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.message)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch(1)
        self.create_button = None
        self.retry_button = None
        if downloads:
            self.create_button = self._button(knoepfe, tr("storage.missing_create"), "create")
        else:
            self.retry_button = self._button(knoepfe, tr("storage.missing_retry"), "retry")
        self.choose_button = self._button(knoepfe, tr("storage.missing_choose"), "choose")
        if downloads:
            self.later_button = self._button(knoepfe, tr("storage.missing_later"), "later")
        else:
            self.later_button = self._button(knoepfe, tr("button.close"), "later")
        layout.addLayout(knoepfe)
        # Enter legt nichts an und lädt nichts neu
        self.later_button.setDefault(True)

    def _button(self, layout, text: str, choice: str) -> QPushButton:
        knopf = QPushButton(text)
        knopf.setAutoDefault(False)
        knopf.clicked.connect(lambda _checked=False, c=choice: self._choose(c))
        layout.addWidget(knopf)
        return knopf

    def _choose(self, choice: str) -> None:
        self.choice = choice
        self.accept()
