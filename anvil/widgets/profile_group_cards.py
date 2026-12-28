"""Bausteine der Profil-Gruppen: Karte einer Gruppe, Auswahl-Karte, Kasten."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QLocale, QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout

from anvil.core.translator import Translator, tr


def _label(text: str, name: str, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setTextFormat(Qt.TextFormat.PlainText)
    lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def played_text(iso: str) -> str:
    try:
        wann = datetime.fromisoformat(iso)
    except ValueError:
        return "–"
    return QLocale(Translator.instance().current_language).toString(
        wann, QLocale.FormatType.ShortFormat)


class GroupRow(QFrame):
    """Eine Gruppe: Name, Modus, Zahl der Profile, zuletzt gespielt.

    Ohne *buttons* ist die ganze Karte anklickbar, sonst stehen die Knöpfe rechts."""

    clicked = Signal(str)

    def __init__(self, row: dict, buttons: list[QPushButton] | None = None, parent=None):
        super().__init__(parent)
        self.group_id = row["id"]
        self._clickable = buttons is None
        self.setObjectName("groupRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setProperty("active", row["current"])
        self.setProperty("clickable", self._clickable)
        if self._clickable:
            self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        aussen = QHBoxLayout(self)
        aussen.setContentsMargins(12, 9, 12, 9)
        aussen.setSpacing(8)
        lay = QVBoxLayout()
        lay.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(10)
        kurz = row["name"] if len(row["name"]) <= 28 else row["name"][:27] + "…"
        name = _label(kurz, "groupRowName")
        name.setToolTip(row["name"])
        top.addWidget(name, 1 if self._clickable else 0)
        if row["current"]:
            top.addWidget(_label(tr("profile.active_badge"), "groupRowBadge"))
        if not self._clickable:
            top.addStretch(1)
        lay.addLayout(top)
        lay.addWidget(_label(f"{tr('settings.profile_mode_' + row['mode'])} · "
                             f"{tr('profile_groups.col_profiles')}: {row['profiles']}", "groupRowSub"))
        # Bei der ersten Gruppe wurde vielleicht schon gespielt, bevor es Gruppen gab
        if row["last_played"] or (buttons and not row["first"]):
            wann = (f"{tr('profile_groups.col_played')}: {played_text(row['last_played'])}"
                    if row["last_played"] else tr("profile_groups.never_played"))
            lay.addWidget(_label(wann, "groupRowSub"))
        aussen.addLayout(lay, 1)
        for btn in buttons or ():
            aussen.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if (self._clickable and event.button() == Qt.MouseButton.LeftButton
                and self.rect().contains(event.position().toPoint())):
            self.clicked.emit(self.group_id)
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        if self._clickable and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.group_id)
            return
        super().keyPressEvent(event)


class ChoiceCard(QPushButton):
    """Große Auswahl: Titel, ein Satz dazu, Haken bei der gewählten."""

    def __init__(self, title: str, text: str):
        super().__init__()
        self.setObjectName("choiceCard")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(title)
        self.setAccessibleDescription(text)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(13, 10, 13, 10)
        lay.setSpacing(3)
        top = QHBoxLayout()
        top.addWidget(_label(title, "choiceTitle", wrap=True), 1)
        self._mark = _label("✓", "choiceMark")
        halten = self._mark.sizePolicy()
        halten.setRetainSizeWhenHidden(True)
        self._mark.setSizePolicy(halten)
        self._mark.setVisible(False)
        top.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)
        self._text = _label(text, "choiceText", wrap=True)
        lay.addWidget(self._text)
        lay.addStretch(1)
        for lbl in self.findChildren(QLabel):
            lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        politik = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        politik.setHeightForWidth(True)
        self.setSizePolicy(politik)
        self.toggled.connect(self._mark.setVisible)

    def set_text(self, text: str) -> None:
        self._text.setText(text)
        self.setAccessibleDescription(text)

    # Ein Knopf misst sonst nur seinen eigenen (leeren) Text
    def sizeHint(self) -> QSize:  # noqa: N802
        return self.layout().sizeHint()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.layout().minimumSize()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self.layout().totalHeightForWidth(width)


def section(title: str) -> tuple[QFrame, QHBoxLayout]:
    """Kasten mit Überschrift; Karten kommen nebeneinander ins Layout."""
    box = QFrame()
    box.setObjectName("choiceSection")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(14, 12, 14, 14)
    lay.setSpacing(9)
    lay.addWidget(_label(title.upper(), "choiceHead"))
    reihe = QHBoxLayout()
    reihe.setSpacing(10)
    lay.addLayout(reihe)
    return box, reihe


def note(title: str, text: str) -> QFrame:
    """Gelber Hinweis-Kasten."""
    box = QFrame()
    box.setObjectName("noteBox")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(13, 10, 13, 10)
    lay.setSpacing(3)
    lay.addWidget(_label("⚠ " + title, "choiceTitle", wrap=True))
    lay.addWidget(_label(text, "noteText", wrap=True))
    return box


def heading(title: str, text: str) -> QVBoxLayout:
    lay = QVBoxLayout()
    lay.setSpacing(3)
    lay.addWidget(_label(title, "groupDlgTitle"))
    lay.addWidget(_label(text, "choiceText", wrap=True))
    return lay
