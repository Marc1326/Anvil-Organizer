"""Frage: Dürfen Programme von Mods direkt unter Linux laufen? (Mod-Handy)"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QVBoxLayout, QWidget

from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color


class _PhonePicture(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(44, 64)

    def paintEvent(self, _event) -> None:
        farbe = QColor(theme_color("accent", "#1a9aa6"))
        blass, flaeche = QColor(farbe), QColor(farbe)
        blass.setAlphaF(0.5)
        flaeche.setAlphaF(0.14)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(farbe, 2.5))
        p.setBrush(flaeche)
        p.drawRoundedRect(QRectF(4, 2, 36, 60), 7, 7)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(farbe)
        p.drawRoundedRect(QRectF(16, 6.5, 12, 2.5), 1.2, 1.2)
        p.drawRoundedRect(QRectF(15, 54, 14, 2.2), 1.1, 1.1)
        for x in range(3):
            for y in range(3):
                p.setBrush(blass if (x + y) % 2 else farbe)
                p.drawRoundedRect(QRectF(10 + 9 * x, 16 + 10 * y, 6, 6), 1.6, 1.6)


def _label(text: str, name: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class PhoneAllowDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        # Schrift und Farben kommen aus dem Theme (#phoneAllow…)
        self.setObjectName("phoneAllowDialog")
        self.setWindowTitle(tr("phone.setup_title"))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(18)
        # Höhe folgt dem Text, der je Sprache verschieden lang ist
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        kopf = QHBoxLayout()
        kopf.setSpacing(18)
        kopf.addWidget(_PhonePicture(), 0, Qt.AlignmentFlag.AlignVCenter)
        texte = QVBoxLayout()
        texte.setSpacing(6)
        texte.addStretch(1)
        texte.addWidget(_label(tr("phone.allow_title"), "phoneAllowTitle"))
        texte.addWidget(_label(tr("phone.allow_sub"), "phoneAllowSub"))
        texte.addStretch(1)
        kopf.addLayout(texte, 1)
        layout.addLayout(kopf)

        kasten = QFrame()
        kasten.setObjectName("phoneAllowWarn")
        innen = QVBoxLayout(kasten)
        innen.setContentsMargins(14, 12, 14, 12)
        innen.setSpacing(5)
        innen.addWidget(_label("⚠  " + tr("phone.allow_warn"), "phoneAllowWarnTitle"))
        innen.addWidget(_label(tr("phone.allow_warn_text"), "phoneAllowText"))
        layout.addWidget(kasten)
        layout.addWidget(_label(tr("phone.allow_later"), "phoneAllowLater"))

        reihe = QHBoxLayout()
        reihe.setSpacing(12)
        reihe.addStretch(1)
        nein = QPushButton(tr("phone.allow_no"))
        nein.setObjectName("phoneAllowNo")
        nein.clicked.connect(lambda _checked=False: self.reject())
        ja = QPushButton(tr("phone.allow_yes"))
        ja.setObjectName("phoneAllowYes")
        ja.setAutoDefault(False)
        ja.clicked.connect(lambda _checked=False: self.accept())
        # Enter erlaubt nichts aus Versehen
        nein.setDefault(True)
        nein.setFocus()
        reihe.addWidget(nein)
        reihe.addWidget(ja)
        layout.addLayout(reihe)
        for label in self.findChildren(QLabel):
            innen_breite = 520 - 52
            label.setFixedWidth(innen_breite - {"phoneAllowTitle": 62, "phoneAllowSub": 62, "phoneAllowWarnTitle": 33,
                                                "phoneAllowText": 33}.get(label.objectName(), 0))

    @classmethod
    def ask(cls, parent) -> bool:
        dialog = cls(parent)
        try:
            return dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()
