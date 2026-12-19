"""Bausteine des Crash-Helpers: Karten, Abzeichen, Ueberschriften.

Aussehen kommt aus dem Theme (anvil-modern.qss, Selektoren ``#crash…``).
Zustandsfarben haengen an der Eigenschaft ``level`` (bad, warn, ok, info).
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from anvil.core.crash.model import Text
from anvil.core.translator import tr

LEVEL_OF_KIND = {"gpu": "bad", "vram": "bad", "mod": "warn", "engine": "info", "unknown": "muted",
                 "clean": "ok"}


def t(text: Text) -> str:
    """Kern-Text in der eingestellten Sprache (auch Texte in den Platzhaltern).
    Mehrere Texte in einem Platzhalter (Tupel) stehen je auf einer eigenen Zeile."""
    def one(v):
        if isinstance(v, Text):
            return t(v)
        if isinstance(v, tuple) and all(isinstance(x, Text) for x in v):
            return "\n".join(t(x) for x in v)
        return v
    return tr(text.key, **{k: one(v) for k, v in text.kwargs().items()})


def when(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%d.%m. %H:%M") if ts else "?"


def duration(seconds: float) -> str:
    if not seconds:
        return tr("crash.common.length_unknown")
    mins = int(round(seconds / 60))
    if mins < 60:
        return tr("crash.common.minutes", count=mins)
    return tr("crash.common.hours", hours=mins // 60, minutes=mins % 60)


def set_level(widget: QWidget, level: str) -> None:
    widget.setProperty("level", level)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def label(text: str = "", name: str = "", wrap: bool = False, selectable: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        lbl.setObjectName(name)
    if wrap:
        lbl.setWordWrap(True)
    if selectable:
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return lbl


def eyebrow(text: str) -> QLabel:
    return label(text.upper(), "crashEyebrow")


def badge(text: str, level: str = "") -> QLabel:
    lbl = label(text.upper(), "crashBadge")
    lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    lbl.setProperty("level", level)
    return lbl


def link_button(text: str, slot) -> QPushButton:
    btn = QPushButton(text)
    btn.setObjectName("crashLinkBtn")
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.clicked.connect(lambda _checked=False: slot())
    btn.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return btn


class Card(QFrame):
    """Kasten mit optionaler Ueberschrift; ``level`` faerbt den linken Rand."""

    def __init__(self, title: str = "", level: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("crashCard")
        self.setProperty("level", level)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 14)
        self.body.setSpacing(8)
        if title:
            self.body.addWidget(eyebrow(title))

    def add(self, w: QWidget, stretch: int = 0) -> QWidget:
        self.body.addWidget(w, stretch)
        return w


class Page(QScrollArea):
    """Seite mit Rollbalken: Ueberschrift oben, Inhalt in ``self.content``."""

    def __init__(self, section: str, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("crashPage")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        inner.setObjectName("crashPageInner")
        self.setWidget(inner)
        self.outer = QVBoxLayout(inner)
        self.outer.setContentsMargins(24, 18, 24, 24)
        self.outer.setSpacing(12)
        self.outer.addWidget(eyebrow(section))
        self.title = label(title, "crashTitle", wrap=True)
        if title:
            self.outer.addWidget(self.title)
        self.content = QVBoxLayout()
        self.content.setSpacing(12)
        self.outer.addLayout(self.content)
        self.outer.addStretch(1)

    def clear(self) -> None:
        _clear_layout(self.content)
        QTimer.singleShot(0, self.fit)

    def fit(self) -> None:
        """Umbrechende Texte brauchen ihre volle Hoehe -- sonst quetscht die Seite sie."""
        inner = self.widget()
        lay = inner.layout() if inner is not None else None
        if lay is None:
            return
        width = self.viewport().width()
        need = lay.heightForWidth(width) if lay.hasHeightForWidth() else lay.sizeHint().height()
        inner.setMinimumHeight(max(0, need))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self.fit)

    def set_title(self, text: str) -> None:
        self.title.setText(text)
        if self.title.parent() is None or self.outer.indexOf(self.title) < 0:
            self.outer.insertWidget(1, self.title)


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


def row(*widgets, stretch_last: bool = True, spacing: int = 8) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(0, 0, 0, 0)
    grows = False
    for w in widgets:
        if w is None:
            continue
        if isinstance(w, int):
            lay.addSpacing(w)
        elif isinstance(w, QLabel) and w.wordWrap():
            lay.addWidget(w, 1)   # umbrechender Text bekommt den Platz
            grows = True
        else:
            lay.addWidget(w)
    if stretch_last and not grows:
        lay.addStretch(1)
    return lay


def hbox_widget(*widgets, stretch_last: bool = True) -> QWidget:
    w = QWidget()
    w.setObjectName("crashRow")
    w.setLayout(row(*widgets, stretch_last=stretch_last))
    return w


def confidence(level: int) -> QWidget:
    dots = "■" * level + "□" * (3 - level)
    words = {0: "crash.common.conf0", 1: "crash.common.conf1", 2: "crash.common.conf2",
             3: "crash.common.conf3"}
    d = label(dots, "crashDots")
    set_level(d, "ok" if level >= 3 else "warn" if level >= 1 else "muted")
    return hbox_widget(label(tr("crash.common.confidence"), "crashMuted"), d,
                       label(tr(words[max(0, min(3, level))]), "crashMuted"))


def vram_bar(used: int, total: int, caption: str = "") -> QFrame:
    box = QFrame()
    box.setObjectName("crashInset")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(12, 10, 12, 10)
    pct = round(used * 100 / total) if total else 0
    lay.addLayout(row(label(tr("crash.common.vram_title"), "crashMono"),
                      label(f"{used} / {total} MB · {pct}%", "crashStrong")))
    bar = QProgressBar()
    bar.setObjectName("crashVram")
    bar.setRange(0, 100)
    bar.setValue(min(100, pct))
    bar.setTextVisible(False)
    bar.setFixedHeight(8)
    bar.setProperty("level", "bad" if pct >= 95 else "warn" if pct >= 85 else "ok")
    lay.addWidget(bar)
    if caption:
        lay.addWidget(label(caption, "crashMuted", wrap=True))
    return box
