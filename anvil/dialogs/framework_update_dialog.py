"""Vor einem Framework-Update: alte und neue Version, Spielversion, Aenderungen."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from anvil.core.subprocess_env import host_open_url
from anvil.core.translator import tr


class FrameworkUpdateDialog(QDialog):
    """Fragt, bevor ein Framework ersetzt wird -- installiert wird nie von selbst."""

    def __init__(self, parent, *, name: str, installed: str, newest: str,
                 game_version: str, changelog: list[str], page_url: str):
        super().__init__(parent)
        self.setObjectName("frameworkUpdateDialog")
        self.setWindowTitle(tr("fwupd.dialog_title", name=name))
        self.setMinimumSize(520, 420)
        self.resize(640, 520)
        self._seite = page_url

        layout = QVBoxLayout(self)
        kopf = QLabel(name)
        kopf.setTextFormat(Qt.TextFormat.PlainText)
        schrift = kopf.font()
        schrift.setBold(True)
        kopf.setFont(schrift)
        layout.addWidget(kopf)

        form = QFormLayout()
        for beschriftung, wert in (
            (tr("fwupd.installed"), installed or "?"),
            (tr("fwupd.newest"), newest or "?"),
            (tr("fwupd.game_version"), game_version or tr("fwupd.game_version_unknown")),
        ):
            feld = QLabel(wert)
            feld.setTextFormat(Qt.TextFormat.PlainText)
            feld.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(beschriftung, feld)
        layout.addLayout(form)

        layout.addWidget(QLabel(tr("fwupd.changes")))
        self._aenderungen = QPlainTextEdit()
        self._aenderungen.setReadOnly(True)
        self._aenderungen.setPlainText("\n".join(changelog) if changelog
                                       else tr("fwupd.no_changelog"))
        layout.addWidget(self._aenderungen, 1)

        warnung = QLabel(tr("fwupd.warning"))
        warnung.setWordWrap(True)
        layout.addWidget(warnung)

        knoepfe = QDialogButtonBox()
        self._holen = QPushButton(tr("fwupd.get_button"))
        self._holen.setDefault(True)
        knoepfe.addButton(self._holen, QDialogButtonBox.ButtonRole.AcceptRole)
        self._seite_knopf = QPushButton(tr("fwupd.open_page"))
        knoepfe.addButton(self._seite_knopf, QDialogButtonBox.ButtonRole.ActionRole)
        knoepfe.addButton(QPushButton(tr("button.cancel")), QDialogButtonBox.ButtonRole.RejectRole)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        self._seite_knopf.clicked.connect(lambda _checked=False: host_open_url(self._seite))
        layout.addWidget(knoepfe)
