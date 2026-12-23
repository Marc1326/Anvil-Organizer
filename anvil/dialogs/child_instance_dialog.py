"""Fenster „Neben-Instanz anlegen“: Name, leer oder als Kopie."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QRadioButton,
    QVBoxLayout,
)

from anvil.core.translator import tr


class ChildInstanceDialog(QDialog):
    def __init__(self, parent, main: str, taken: set[str]):
        super().__init__(parent)
        self._taken = {t.lower() for t in taken}
        self.setWindowTitle(tr("child_instance.create_title"))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        intro = QLabel(tr("child_instance.create_intro", main=main))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        lay.addWidget(QLabel(tr("instance.label_name")))
        self._name = QLineEdit(tr("child_instance.default_name", main=main))
        self._name.selectAll()
        lay.addWidget(self._name)
        self._copy = QRadioButton(tr("child_instance.start_copy"))
        self._empty = QRadioButton(tr("child_instance.start_empty"))
        self._copy.setChecked(True)
        lay.addWidget(self._copy)
        lay.addWidget(self._empty)
        hinweis = QLabel(tr("child_instance.create_notes"))
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        self._fehler = QLabel("")
        self._fehler.setWordWrap(True)
        lay.addWidget(self._fehler)
        knoepfe = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.accepted.connect(self._check)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self._ok = knoepfe.button(QDialogButtonBox.StandardButton.Ok)
        self._name.textChanged.connect(lambda _t: self._validate())
        self._validate()

    def name(self) -> str:
        return self._name.text().strip()

    def copy(self) -> bool:
        return self._copy.isChecked()

    def _problem(self) -> str:
        name = self.name()
        if not name:
            return tr("child_instance.name_empty")
        if name in (".", "..") or "/" in name or "\\" in name or name.startswith("."):
            return tr("child_instance.name_invalid")
        if name.lower() in self._taken:
            return tr("wizard.name_exists", name=name)
        return ""

    def _validate(self) -> None:
        problem = self._problem()
        self._fehler.setText(problem)
        self._ok.setEnabled(not problem)

    def _check(self) -> None:
        if not self._problem():
            self.accept()
