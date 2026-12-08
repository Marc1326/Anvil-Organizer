"""Overwrite-Dialog — Zusammenführen / Ersetzen / Umbenennen / Abbrechen."""

from enum import Enum

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
)

from anvil.core.translator import tr


class OverwriteAction(Enum):
    NONE = 0
    MERGE = 1
    REPLACE = 2
    RENAME = 3
    REPLACE_ALL = 4  # diese und alle weiteren vorhandenen Mods ersetzen


class QueryOverwriteDialog(QDialog):
    """Dialog wenn ein Mod mit gleichem Namen bereits existiert."""

    def __init__(self, mod_name: str, parent=None, more_follow: bool = False):
        super().__init__(parent)
        self.setWindowTitle(tr("dialog.mod_exists"))
        self.setMinimumWidth(580)
        self._action = OverwriteAction.NONE

        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)

        # Content frame
        frame = QFrame()
        frame.setObjectName("contentFrame")
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(16, 14, 16, 14)
        frame_layout.setSpacing(10)

        msg = QLabel(tr("dialog.mod_exists_message", name=mod_name))
        msg.setWordWrap(True)
        frame_layout.addWidget(msg)

        desc = QLabel(tr("dialog.mod_exists_description"))
        desc.setWordWrap(True)
        frame_layout.addWidget(desc)

        layout.addWidget(frame)

        # Button row
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(8, 8, 8, 8)
        btn_row.setSpacing(6)

        btn_row.addStretch()

        btn_merge = QPushButton(tr("button.merge"))
        btn_merge.clicked.connect(self._on_merge)
        btn_row.addWidget(btn_merge)

        btn_replace = QPushButton(tr("button.replace"))
        btn_replace.clicked.connect(self._on_replace)
        btn_row.addWidget(btn_replace)

        # Mehrere Archive: nicht bei jedem Update einzeln fragen
        if more_follow:
            btn_replace_all = QPushButton(tr("button.replace_all"))
            btn_replace_all.setObjectName("replaceAllBtn")
            btn_replace_all.setToolTip(tr("tooltip.replace_all"))
            btn_replace_all.clicked.connect(self._on_replace_all)
            btn_row.addWidget(btn_replace_all)

        btn_rename = QPushButton(tr("button.rename"))
        btn_rename.setObjectName("renameBtn")
        btn_rename.setDefault(True)
        btn_rename.clicked.connect(self._on_rename)
        btn_row.addWidget(btn_rename)

        btn_cancel = QPushButton(tr("button.cancel"))
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        layout.addLayout(btn_row)

    def action(self) -> OverwriteAction:
        return self._action

    def _on_merge(self) -> None:
        self._action = OverwriteAction.MERGE
        self.accept()

    def _on_replace(self) -> None:
        self._action = OverwriteAction.REPLACE
        self.accept()

    def _on_replace_all(self) -> None:
        self._action = OverwriteAction.REPLACE_ALL
        self.accept()

    def _on_rename(self) -> None:
        self._action = OverwriteAction.RENAME
        self.accept()
