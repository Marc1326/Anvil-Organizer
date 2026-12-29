"""Mod-Fenster: Kopf mit dem Bild von Nexus und die Reiterleiste."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImageReader, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color

HEIGHT = 124
_ANTEIL = 0.62      # so breit ist das Bild, rechtsbündig
_OBEN = 0.1         # Ausschnitt: der Schriftzug steht meist oben


class ModHead(QWidget):
    close_clicked = Signal()

    def __init__(self, title: str, version: str, parent=None):
        super().__init__(parent)
        self.setObjectName("modWinHead")
        self.setFixedHeight(HEIGHT)
        self._bild = QPixmap()
        reihe = QHBoxLayout(self)
        reihe.setContentsMargins(24, 14, 16, 14)
        texte = QVBoxLayout()
        texte.setSpacing(8)
        texte.addStretch(1)
        self.title = QLabel(title)
        self.title.setObjectName("modWinTitle")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        # Lange Namen dürfen das Fenster nicht breiter drücken
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title.setToolTip(title)
        texte.addWidget(self.title)
        unten = QHBoxLayout()
        unten.setSpacing(12)
        self.version = QLabel()
        self.version.setObjectName("modVersionBadge")
        unten.addWidget(self.version)
        self.state = QLabel()
        self.state.setObjectName("modWinState")
        unten.addWidget(self.state)
        unten.addStretch(1)
        texte.addLayout(unten)
        texte.addStretch(1)
        reihe.addLayout(texte, 1)
        zu = QPushButton("✕")
        zu.setObjectName("modWinClose")
        zu.setCursor(Qt.CursorShape.PointingHandCursor)
        zu.setAutoDefault(False)
        zu.setToolTip(tr("button.close"))
        zu.clicked.connect(lambda _c=False: self.close_clicked.emit())
        reihe.addWidget(zu, 0, Qt.AlignmentFlag.AlignTop)
        self.set_version(version)
        self.set_state("", "")

    def set_version(self, version: str) -> None:
        self.version.setText(f"v{version}" if version[:1].isdigit() else version)
        self.version.setVisible(bool(version))

    def set_state(self, text: str, tone: str) -> None:
        set_tone(self.state, tone)
        self.state.setText(text)
        self.state.setVisible(bool(text))

    def set_picture(self, path: str | None) -> None:
        self._bild = QPixmap()
        if path:
            leser = QImageReader(path)
            leser.setAutoTransform(True)
            groesse = leser.size()
            if groesse.width() > 1600:
                leser.setScaledSize(groesse.scaled(QSize(1600, 1600), Qt.AspectRatioMode.KeepAspectRatio))
            self._bild = QPixmap.fromImage(leser.read())
        self.update()

    def has_picture(self) -> bool:
        return not self._bild.isNull()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        grund = QColor(theme_color("bg", "#0b0f16"))
        p.fillRect(self.rect(), grund)
        if not self._bild.isNull():
            links = round(self.width() * (1 - _ANTEIL))
            ziel = QRect(links, 0, self.width() - links, self.height())
            b, h = self._bild.width(), self._bild.height()
            quell_h = min(h, max(1, round(b * ziel.height() / max(1, ziel.width()))))
            quell_b = min(b, round(quell_h * ziel.width() / max(1, ziel.height())))
            p.drawPixmap(ziel, self._bild, QRect((b - quell_b) // 2, round((h - quell_h) * _OBEN), quell_b, quell_h))
            verlauf = QLinearGradient(links, 0, self.width(), 0)
            for stelle, deckung in ((0.0, 1.0), (0.5, 0.6), (1.0, 0.2)):
                farbe = QColor(grund)
                farbe.setAlphaF(deckung)
                verlauf.setColorAt(stelle, farbe)
            p.fillRect(ziel, verlauf)
        p.setPen(QColor(theme_color("accent", "#1a9aa6")))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)


def set_tone(widget: QWidget, tone: str) -> None:
    """Farbe eines Textes: ok, warn oder leer (Zuordnung im Theme)."""
    widget.setProperty("tone", tone)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class _TabButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setObjectName("modWinTab")
        self.setAccessibleName(text)
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(13, 6, 13, 6)
        lay.setSpacing(8)
        self.label = QLabel(text)
        self.label.setObjectName("modWinTabText")
        self.badge = QLabel()
        self.badge.setObjectName("modWinBadge")
        self.badge.hide()
        for w in (self.label, self.badge):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(w)
        self.toggled.connect(lambda an: self._farbe())
        self._leer = False

    def _farbe(self) -> None:
        set_tone(self.label, "on" if self.isChecked() else "empty" if self._leer else "")

    def set_count(self, count: int | None) -> None:
        self._leer = count == 0
        self.badge.setText("" if not count else str(count))
        self.badge.setVisible(bool(count))
        self._farbe()
        self.updateGeometry()

    def sizeHint(self) -> QSize:
        return self.layout().sizeHint()

    minimumSizeHint = sizeHint


class TabRow(QWidget):
    selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("modWinTabs")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._reihe = QHBoxLayout(self)
        self._reihe.setContentsMargins(20, 8, 20, 8)
        self._reihe.setSpacing(2)
        self._reihe.addStretch(1)
        self._gruppe = QButtonGroup(self)
        self.buttons: dict[str, _TabButton] = {}

    def add(self, key: str, text: str, count: int | None = None) -> None:
        knopf = _TabButton(text)
        knopf.set_count(count)
        knopf.toggled.connect(lambda an, k=key: self.selected.emit(k) if an else None)
        self._gruppe.addButton(knopf)
        self._reihe.insertWidget(self._reihe.count() - 1, knopf)
        self.buttons[key] = knopf

    def select(self, key: str) -> None:
        self.buttons[key].setChecked(True)
