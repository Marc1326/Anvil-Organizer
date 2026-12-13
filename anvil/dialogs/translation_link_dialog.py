"""Fenster „Als Übersetzung verknüpfen“: Original-Mod und Sprache wählen."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
)

from anvil.core import mod_translations as T
from anvil.core.translator import tr


class TranslationLinkDialog(QDialog):
    def __init__(self, parent, name: str, candidates: list[tuple[str, str]],
                 suggestion: str = "", lang: str = ""):
        super().__init__(parent)
        self.setWindowTitle(tr("translation.link_title"))
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        kopf = QLabel(tr("translation.link_header", name=name))
        kopf.setWordWrap(True)
        layout.addWidget(kopf)

        form = QFormLayout()
        self.original = QComboBox(self)
        self.original.setEditable(True)
        self.original.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.original.addItem("", "")
        for ordner, anzeige in sorted(candidates, key=lambda c: c[1].casefold()):
            self.original.addItem(anzeige, ordner)
        i = self.original.findData(suggestion) if suggestion else 0
        self.original.setCurrentIndex(max(0, i))
        form.addRow(tr("translation.original"), self.original)

        self.lang = QComboBox(self)
        for code in T.LANGUAGES:
            self.lang.addItem(code.upper(), code)
        j = self.lang.findData(lang or "de")
        self.lang.setCurrentIndex(max(0, j))
        form.addRow(tr("translation.language"), self.lang)
        layout.addLayout(form)

        hinweis = QLabel(tr("translation.link_hint"))
        hinweis.setWordWrap(True)
        layout.addWidget(hinweis)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        self.ok = QPushButton(tr("translation.link_ok"))
        self.ok.setDefault(True)
        self.ok.clicked.connect(lambda _c=False: self.accept())
        abbrechen = QPushButton(tr("button.cancel"))
        abbrechen.clicked.connect(lambda _c=False: self.reject())
        knoepfe.addWidget(self.ok)
        knoepfe.addWidget(abbrechen)
        layout.addLayout(knoepfe)
        self.original.currentIndexChanged.connect(lambda _i: self._update_ok())
        self._update_ok()

    def _update_ok(self) -> None:
        self.ok.setEnabled(bool(self.original.currentData()))

    def result_link(self) -> tuple[str, str]:
        """(Ordner des Originals, Sprachkürzel)."""
        return self.original.currentData() or "", self.lang.currentData() or ""
