"""Auswahl, in welchen Profilen Mods aus Default eingeschaltet sind."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from anvil.core.translator import tr


class ShareProfilesDialog(QDialog):
    """Ein Haken je Profil.

    *zustand* sagt je Profil, wie viele der gewaehlten Eintraege dort schon
    geteilt sind: alle (Haken), keiner (leer) oder ein Teil (halber Haken --
    bleibt der so stehen, aendert sich in diesem Profil nichts).
    *gesperrt* sind Profile, in denen die Mod schon ueber ihren Trenner
    geteilt ist; dort laesst sich hier nichts abwaehlen.
    """

    def __init__(self, parent, titel: str, profile: list[str],
                 zustand: dict[str, Qt.CheckState],
                 gesperrt: set[str] | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("dialog.share_title"))
        self.setMinimumWidth(420)
        gesperrt = gesperrt or set()

        layout = QVBoxLayout(self)

        kopf = QLabel(titel)
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        erklaerung = QLabel(tr("dialog.share_explanation"))
        erklaerung.setWordWrap(True)
        layout.addWidget(erklaerung)

        self._liste = QListWidget()
        for name in profile:
            item = QListWidgetItem(name)
            stand = zustand.get(name, Qt.CheckState.Unchecked)
            flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            if name in gesperrt:
                stand = Qt.CheckState.Checked
                flags &= ~Qt.ItemFlag.ItemIsEnabled
                item.setText(tr("dialog.share_via_separator", name=name))
            elif stand == Qt.CheckState.PartiallyChecked:
                # Erst dann kann der Klick den halben Haken wieder erreichen
                flags |= Qt.ItemFlag.ItemIsUserTristate
            item.setFlags(flags)
            item.setCheckState(stand)
            item.setData(Qt.ItemDataRole.UserRole, name)
            self._liste.addItem(item)
        layout.addWidget(self._liste)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        ok = QPushButton(tr("button.ok"))
        ok.setDefault(True)
        ok.clicked.connect(lambda _checked=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.clicked.connect(lambda _checked=False: self.reject())
        knoepfe.addWidget(ok)
        knoepfe.addWidget(abbrechen)
        layout.addLayout(knoepfe)

    def auswahl(self) -> dict[str, Qt.CheckState]:
        """Stand je Profil (ohne gesperrte)."""
        ergebnis: dict[str, Qt.CheckState] = {}
        for i in range(self._liste.count()):
            item = self._liste.item(i)
            if not item.flags() & Qt.ItemFlag.ItemIsEnabled:
                continue
            ergebnis[item.data(Qt.ItemDataRole.UserRole)] = item.checkState()
        return ergebnis
