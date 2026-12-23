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

        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        shown = ", ".join(f"„{n}“" for n in names[:3]) + (f" (+{len(names) - 3})" if len(names) > 3 else "")
        lay.addWidget(self._label(tr("crash.new.head_on" if switched_on else "crash.new.head_installed",
                                     mods=shown)))

        inner = QWidget()
        cards = QVBoxLayout(inner)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(10)
        self.move_buttons: list[QPushButton] = []
        for f in found[:_MAX]:
            cards.addWidget(self._card(f, can_move))
        if len(found) > _MAX:
            cards.addWidget(self._label(tr("crash.new.more", count=len(found) - _MAX)))
        cards.addStretch(1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inner)
        lay.addWidget(area, 1)

        self.ignore = QCheckBox(tr("crash.new.ignore"))
        lay.addWidget(self.ignore)
        buttons = QHBoxLayout()
        self.page = QPushButton(tr("crash.new.open_page"), self)   # ohne Eltern blitzt er als Fenster auf
        self.page.clicked.connect(lambda _checked=False: self.open_page.emit())
        # Die Seite prüft nur, was an ist -- eine frisch installierte Mod steht dort noch nicht
        self.page.setVisible(switched_on)
        buttons.addWidget(self.page)
        buttons.addStretch(1)
        self.ok = QPushButton(tr("button.ok"))
        self.ok.setDefault(True)
        self.ok.clicked.connect(lambda _checked=False: self.accept())
        buttons.addWidget(self.ok)
        lay.addLayout(buttons)
        self.resize(620, min(200 + 170 * min(len(found), _MAX), 640))

    @staticmethod
    def _label(text: str, bold: bool = False) -> QLabel:
        lbl = QLabel(text)
        lbl.setTextFormat(Qt.TextFormat.PlainText)
        lbl.setWordWrap(True)
        if bold:
            font = lbl.font()
            font.setBold(True)
            lbl.setFont(font)
        return lbl

    def _card(self, f: OrderFinding, can_move) -> QFrame:
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        lay = QVBoxLayout(card)
        lay.addWidget(self._label(tr(f"crash.order.{f.kind}.title"), bold=True))
        lay.addWidget(self._label(_text(f.why)))
        lay.addWidget(self._label(tr("crash.new.do", text=solution(f, f.key in self._far)), bold=True))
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
