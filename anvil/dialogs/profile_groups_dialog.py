"""Fenster „Profil-Gruppen“ (Karten mit Knöpfen) und „Neue Gruppe“."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from anvil.core.profile_mode import MODE_MULTI, MODES, playable_mode
from anvil.core.translator import tr
from anvil.core.ui_helpers import get_text_input
from anvil.widgets.profile_group_cards import ChoiceCard, GroupRow, heading, note, section

_WIDTH = 690


def _button(text: str, name: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setAutoDefault(False)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if name:
        btn.setObjectName(name)
    return btn


class _FittingDialog(QDialog):
    """Nur so hoch wie nötig; auf kleinen Bildschirmen rollt der Inhalt,
    die Knöpfe darunter bleiben sichtbar."""

    def __init__(self, parent):
        super().__init__(parent)
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 18)
        aussen.setSpacing(6)
        self._scroll = QScrollArea()
        self._scroll.setObjectName("groupRowsScroll")
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        aussen.addWidget(self._scroll, 1)
        self._foot = QHBoxLayout()
        self._foot.setContentsMargins(20, 0, 20, 0)
        self._foot.setSpacing(10)
        aussen.addLayout(self._foot)
        self.setFixedWidth(_WIDTH)

    def _set_body(self) -> QVBoxLayout:
        innen = QWidget()
        innen.setObjectName("groupRows")
        lay = QVBoxLayout(innen)
        lay.setContentsMargins(20, 18, 20, 10)
        lay.setSpacing(12)
        self._scroll.setWidget(innen)
        return lay

    def _fit(self) -> None:
        innen = self._scroll.widget()
        self.ensurePolished()
        for w in innen.findChildren(QWidget):
            w.ensurePolished()
        innen.layout().activate()
        hoch = max(innen.layout().totalHeightForWidth(_WIDTH), innen.layout().totalMinimumSize().height())
        hoch += self._foot.sizeHint().height() + 6 + 18
        schirm = self.screen()
        if schirm is not None:
            hoch = min(hoch, schirm.availableGeometry().height() - 80)
        self.setFixedHeight(hoch)

    def showEvent(self, event):  # noqa: N802
        self._fit()
        super().showEvent(event)


    def _wahl(self, lay, titel: str, werte: dict[str, tuple[str, str]], an: str) -> dict[str, ChoiceCard]:
        box, reihe = section(titel)
        gruppe = QButtonGroup(self)
        out = {}
        for key, (name, text) in werte.items():
            karte = out[key] = ChoiceCard(name, text)
            gruppe.addButton(karte)
            karte.setChecked(key == an)
            reihe.addWidget(karte, 1)
        lay.addWidget(box)
        return out

    def _mode_cards(self, lay, mode: str, multi_ok: bool) -> dict[str, ChoiceCard]:
        karten = self._wahl(lay, tr("settings.profile_mode"), {
            m: (tr(f"settings.profile_mode_{m}"), tr(f"profile_groups.mode_{m}_desc"))
            for m in MODES}, playable_mode(mode, multi_ok))
        for m, karte in karten.items():
            karte.setToolTip(tr(f"settings.profile_mode_{m}_desc"))
        if not multi_ok:
            karten[MODE_MULTI].setEnabled(False)
            karten[MODE_MULTI].set_text(tr("settings.profile_mode_multi_unavailable"))
        return karten

    @staticmethod
    def _an(wahl: dict[str, ChoiceCard]) -> str:
        return next(k for k, karte in wahl.items() if karte.isChecked())


class ProfileGroupsDialog(_FittingDialog):
    """*rows*() liefert die Zeilen; *new*() -> id, *rename*(id, Name) -> bool,
    *delete*(id) -> bool, *change_mode*() -> bool (geladene Gruppe) machen die Arbeit. ``chosen()`` = zu ladende Gruppe."""

    def __init__(self, parent, rows, *, new, rename, delete, change_mode, select: str = ""):
        super().__init__(parent)
        self._rows, self._new, self._rename, self._delete = rows, new, rename, delete
        self._change_mode = change_mode
        self._chosen = ""
        self.setWindowTitle(tr("profile_groups.title"))
        self._new_btn = _button("＋ " + tr("profile_groups.new"))
        self._new_btn.clicked.connect(lambda _checked=False: self._on_new())
        zu = _button(tr("button.close"))
        zu.clicked.connect(lambda _checked=False: self.reject())
        self._foot.addWidget(self._new_btn)
        self._foot.addStretch(1)
        self._foot.addWidget(zu)
        self._fill(select)

    def chosen(self) -> str:
        return self._chosen

    def _fill(self, select: str = "") -> None:
        self._data = {z["id"]: z for z in self._rows()}
        self._load_btns: dict[str, QPushButton] = {}
        self._delete_btns: dict[str, QPushButton] = {}
        lay = self._set_body()
        lay.addLayout(heading(tr("profile_groups.manage_title"), tr("profile_groups.intro")))
        for gid, z in self._data.items():
            knoepfe = []
            if not z["current"]:
                laden = self._load_btns[gid] = _button(tr("profile_groups.load"), "groupPrimary")
                laden.clicked.connect(lambda _checked=False, g=gid: self._load(g))
                knoepfe.append(laden)
            else:
                self._mode_btn = _button(tr("profile_groups.change_mode"))
                self._mode_btn.clicked.connect(lambda _checked=False: self._on_mode(),
                                               Qt.ConnectionType.QueuedConnection)
                knoepfe.append(self._mode_btn)
            um = _button(tr("profile_groups.rename"))
            # Erst nach dem Klick: danach werden die Karten neu gebaut
            um.clicked.connect(lambda _checked=False, g=gid: self._on_rename(self._data[g]),
                               Qt.ConnectionType.QueuedConnection)
            knoepfe.append(um)
            if not z["current"] and not z["first"]:
                weg = self._delete_btns[gid] = _button(tr("profile_groups.delete"), "groupDanger")
                weg.clicked.connect(lambda _checked=False, g=gid: self._on_delete(self._data[g]),
                                    Qt.ConnectionType.QueuedConnection)
                knoepfe.append(weg)
            lay.addWidget(GroupRow(z, knoepfe))
        lay.addStretch(1)
        if self.isVisible():
            self._fit()
        if select in self._load_btns:
            self._load_btns[select].setFocus()
            self._scroll.ensureWidgetVisible(self._load_btns[select])

    def _load(self, gid: str) -> None:
        self._chosen = gid
        self.accept()

    def _on_new(self) -> None:
        gid = self._new()
        if gid:
            self._fill(gid)

    def _on_mode(self) -> None:
        if self._change_mode():
            self._fill()

    def _on_rename(self, z: dict) -> None:
        name, ok = get_text_input(self, tr("profile_groups.rename_title"),
                                  tr("profile_groups.col_name"), z["name"])
        name = name.strip()
        if not ok or not name or name == z["name"]:
            return
        if name.lower() in {x["name"].lower() for x in self._data.values() if x["id"] != z["id"]}:
            QMessageBox.information(self, tr("profile_groups.rename_title"),
                                    tr("profile_groups.name_exists", name=name))
            return
        if self._rename(z["id"], name):
            self._fill(z["id"])

    def _on_delete(self, z: dict) -> None:
        antwort = QMessageBox.warning(
            self, tr("profile_groups.delete_title"),
            tr("profile_groups.delete_text", name=z["name"]),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if antwort == QMessageBox.StandardButton.Yes and self._delete(z["id"]):
            self._fill()


class NewGroupDialog(_FittingDialog):
    def __init__(self, parent, taken: set[str], mode: str, multi_ok: bool, current: str = ""):
        super().__init__(parent)
        self._taken = {t.lower() for t in taken}
        self.setWindowTitle(tr("profile_groups.new_title"))
        lay = self._set_body()
        lay.addLayout(heading(tr("profile_groups.new_title"), tr("profile_groups.new_sub")))
        self._name = QLineEdit()
        self._name.setObjectName("groupNameInput")
        self._name.setPlaceholderText(f"{tr('profile_groups.new_name')} – "
                                      f"{tr('profile_groups.new_name_hint')}")
        lay.addWidget(self._name)

        def texte(praefix: str, *keys) -> dict[str, tuple[str, str]]:
            return {k: (tr(f"profile_groups.{praefix}_{k}"), tr(f"profile_groups.{praefix}_{k}_desc"))
                    for k in keys}

        mods = texte("new_mods", "copy", "empty")
        mods["copy"] = (mods["copy"][0], tr("profile_groups.new_mods_copy_desc",
                                            name=current or tr("profile_groups.main_name")))
        self._mods = self._wahl(lay, tr("profile_groups.new_mods"), mods, "copy")
        self._modes = self._mode_cards(lay, mode, multi_ok)
        self._saves = self._wahl(lay, tr("profile_groups.new_saves"),
                                 texte("new_saves", "empty", "copy"), "empty")
        lay.addWidget(note(tr("profile_groups.new_notes_title"), tr("profile_groups.new_notes")))
        lay.addStretch(1)

        self._fehler = QLabel("")
        self._fehler.setObjectName("choiceText")
        self._fehler.setWordWrap(True)
        zu = _button(tr("button.cancel"))
        zu.clicked.connect(lambda _checked=False: self.reject())
        self._ok = _button(tr("profile_groups.create"), "groupPrimary")
        self._ok.setDefault(True)
        self._ok.clicked.connect(lambda _checked=False: self.accept())
        self._foot.addWidget(self._fehler, 1)
        self._foot.addWidget(zu)
        self._foot.addWidget(self._ok)
        self._name.textChanged.connect(lambda _t: self._validate())
        self._validate()
        self._name.setFocus()

    def name(self) -> str:
        return self._name.text().strip()

    def copy(self) -> bool:
        return self._an(self._mods) == "copy"

    def mode(self) -> str:
        return self._an(self._modes)

    def copy_saves(self) -> bool:
        return self._an(self._saves) == "copy"

    def _validate(self) -> None:
        name = self.name()
        doppelt = name.lower() in self._taken
        self._fehler.setText(
            tr("profile_groups.name_exists", name=name) if doppelt
            else "" if name else tr("profile_groups.name_missing"))
        self._ok.setEnabled(bool(name) and not doppelt)


class GroupModeDialog(_FittingDialog):
    """Profil-Modus der geladenen Gruppe ändern."""

    def __init__(self, parent, name: str, mode: str, multi_ok: bool):
        super().__init__(parent)
        self.setWindowTitle(tr("settings.mode_change_title"))
        lay = self._set_body()
        lay.addLayout(heading(tr("settings.mode_change_title"),
                              tr("profile_groups.mode_for", name=name)))
        self._modes = self._mode_cards(lay, mode, multi_ok)
        lay.addStretch(1)
        self._start = self.mode()
        zu = _button(tr("button.cancel"))
        zu.clicked.connect(lambda _checked=False: self.reject())
        self._ok = _button(tr("profile_groups.mode_apply"), "groupPrimary")
        self._ok.clicked.connect(lambda _checked=False: self.accept())
        self._ok.setEnabled(False)
        for karte in self._modes.values():
            karte.toggled.connect(lambda _on: self._ok.setEnabled(self.changed()))
        self._foot.addStretch(1)
        self._foot.addWidget(zu)
        self._foot.addWidget(self._ok)

    def mode(self) -> str:
        return next((k for k, karte in self._modes.items() if karte.isChecked()), "")

    def changed(self) -> bool:
        return self.mode() not in ("", self._start)
