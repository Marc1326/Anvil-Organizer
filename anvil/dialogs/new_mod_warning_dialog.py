"""Fenster nach dem Installieren oder Einschalten: womit sich eine Mod stört und was hilft."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anvil.core.crash.model import OrderFinding, Text
from anvil.core.translator import tr

_MAX = 6                # mehr Funde liest hier niemand -- den Rest zeigt der Crash-Helper
_OWN_FIX = ("same_spot", "same_slot", "patch_body")     # kürzer als auf der Seite, ohne deren Knöpfe


def _text(text: Text) -> str:
    from anvil.dialogs._crash_help_window.widgets import t
    return t(text)


def solution(f: OrderFinding, far: bool = False) -> str:
    """Was der Nutzer tun soll, in einem Satz. *far*: die Mods liegen in verschiedenen Profilen."""
    args = {k: v for k, v in f.why.kwargs().items() if isinstance(v, str)}
    if f.move and f.group == "order":
        return tr("crash.new.fix_move_far" if far else "crash.new.fix_move", a=args.get("a", f.move[0]), b=args.get("b", f.move[1]))
    if far and f.kind == "hidden":
        return tr("crash.new.fix_hidden_far", a=args.get("a", ""), b=args.get("b", ""))
    if f.kind in _OWN_FIX:
        return tr(f"crash.new.fix_{f.kind}", a=args.get("a", ""), b=args.get("b", ""))
    return _text(f.fix)


def _breakable(text: str) -> str:
    """Umbruch auch in langen Namen, sonst drückt einer das Fenster breit."""
    for zeichen in "._-":
        text = text.replace(zeichen, zeichen + "\u200b")
    return text


class NewModWarningDialog(QDialog):
    """Bleibt offen, bis man es schließt, sperrt Anvil aber nicht."""

    ignored = Signal(list)          # Schlüssel der Funde, die nicht mehr gemeldet werden
    open_page = Signal()

    def __init__(self, parent, names: list[str], found: list[OrderFinding], switched_on: bool,
                 can_move=lambda _move: False, move=lambda _move: True, far: set[str] = frozenset()):
        """*can_move*/*move*: (Mod, soll direkt darüber: Mod); *move* sagt, ob es geklappt hat.
        *far*: Schlüssel der Funde, deren Mods in verschiedenen Profilen liegen."""
        super().__init__(parent)
        self.setObjectName("newModWarning")
        self.setWindowTitle(tr("crash.new.title"))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMinimumWidth(560)
        self._found = found
        self._do_move = move
        self._far = far
        self._fitted = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        shown = ", ".join(names[:3]) + (f" (+{len(names) - 3})" if len(names) > 3 else "")
        lay.addWidget(self._label(shown, "newModTitle"))
        key = "crash.new.head_on" if switched_on else "crash.new.head_installed"
        lay.addWidget(self._label(tr(key + "_one") if len(found) == 1 else tr(key, count=len(found)),
                                  "newModSub"))

        inner = QWidget()
        cards = QVBoxLayout(inner)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(12)
        self.move_buttons: list[QPushButton] = []
        for f in found[:_MAX]:
            cards.addWidget(self._card(f, can_move))
        if len(found) > _MAX:
            cards.addWidget(self._label(tr("crash.new.more", count=len(found) - _MAX), "newModSub"))
        cards.addStretch(1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inner)
        lay.addWidget(area, 1)
        self._area, self._inner = area, inner

        self.ignore = QCheckBox(tr("crash.new.ignore"))
        buttons = QHBoxLayout()
        buttons.addWidget(self.ignore)
        self.page = QPushButton(tr("crash.new.open_page"), self)   # ohne Eltern blitzt er als Fenster auf
        self.page.clicked.connect(lambda _checked=False: self.open_page.emit())
        # Die Seite prüft nur, was an ist -- eine frisch installierte Mod steht dort noch nicht
        self.page.setVisible(switched_on)
        buttons.addStretch(1)
        buttons.addWidget(self.page)
        self.ok = QPushButton(tr("button.ok"))
        self.ok.setDefault(True)
        self.ok.clicked.connect(lambda _checked=False: self.accept())
        buttons.addWidget(self.ok)
        lay.addLayout(buttons)
        self.resize(620, 400)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._fitted:            # erst jetzt stehen Schrift und Umbruch fest
            self._fitted = True
            self._fit_height()

    def _fit_height(self) -> None:
        """So hoch wie der Inhalt; was nicht auf den Bildschirm passt, rollt."""
        self.layout().activate()
        braucht = self._inner.layout().heightForWidth(self._area.viewport().width())
        hoehe = self.height() - self._area.viewport().height() + braucht
        schirm = self.screen()
        if schirm is not None:
            hoehe = min(hoehe, schirm.availableGeometry().height() * 4 // 5)
        self.resize(self.width(), hoehe)

    @staticmethod
    def _label(text: str, name: str) -> QLabel:
        lbl = QLabel(_breakable(text))
        lbl.setObjectName(name)
        lbl.setTextFormat(Qt.TextFormat.PlainText)
        lbl.setWordWrap(True)
        return lbl

    def _card(self, f: OrderFinding, can_move) -> QFrame:
        card = QFrame()
        card.setObjectName("newModCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(10)
        icon = self._label("⚠", "newModIcon")
        icon.setWordWrap(False)
        head.addWidget(icon)
        head.addWidget(self._label(tr(f"crash.order.{f.kind}.title"), "newModHead"), 1)
        lay.addLayout(head)
        args = f.why.kwargs()
        if f.kind == "same_spot":
            count = args.get("count", 1)
            names = {"a": args.get("a", ""), "b": args.get("b", "")}
            lay.addWidget(self._label(tr("crash.new.why_same_spot", **names) if count == 1
                                      else tr("crash.new.why_same_spots", count=count, **names), "newModText"))
            lay.addWidget(self._label(str(args.get("spots", "")), "newModCode"))
        else:
            lay.addWidget(self._label(_text(f.why), "newModText"))
        help_box = QFrame()
        help_box.setObjectName("newModHelp")
        box = QVBoxLayout(help_box)
        box.setContentsMargins(12, 8, 12, 8)
        box.setSpacing(2)
        box.addWidget(self._label(tr("crash.new.do"), "newModHelpHead"))
        box.addWidget(self._label(solution(f, f.key in self._far), "newModText"))
        lay.addWidget(help_box)
        if f.move and can_move(f.move):
            btn = QPushButton(tr("crash.new.move_button"))
            btn.clicked.connect(lambda _checked=False, b=btn, m=f.move: self._move(b, m))
            row = QHBoxLayout()
            row.addWidget(btn)
            row.addStretch(1)
            lay.addLayout(row)
            self.move_buttons.append(btn)
        return card

    def _move(self, btn: QPushButton, move: tuple[str, str]) -> None:
        btn.setEnabled(False)       # einmal reicht -- außer es hat nicht geklappt
        btn.setEnabled(not self._do_move(move))

    def done(self, result: int) -> None:       # OK, Esc und das Schließen-Kreuz landen alle hier
        if self.ignore.isChecked():
            keys: list[str] = []
            from anvil.core.crash import overlap
            for f in self._found[:_MAX]:
                keys += [*overlap.finding_keys(f), f.key] if f.kind in overlap.PAIR_KINDS else [f.key]
            self.ignored.emit(list(dict.fromkeys(keys)))
        super().done(result)
