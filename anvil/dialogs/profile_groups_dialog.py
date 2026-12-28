"""Fenster „Profile wechseln“ (Liste der Gruppen) und „Neue Gruppe“."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from anvil.core.profile_mode import MODE_MULTI, MODE_SEPARATE, MODES
from anvil.core.translator import Translator, tr
from anvil.core.ui_helpers import get_text_input

_ID = Qt.ItemDataRole.UserRole


def played_text(iso: str) -> str:
    try:
        wann = datetime.fromisoformat(iso)
    except ValueError:
        return "–"
    return QLocale(Translator.instance().current_language).toString(
        wann, QLocale.FormatType.ShortFormat)


class ProfileGroupsDialog(QDialog):
    """*rows*() liefert die Zeilen; *new*() -> id, *rename*(id, Name) -> bool,
    *delete*(id) -> bool machen die Arbeit. ``chosen()`` = zu ladende Gruppe."""

    def __init__(self, parent, rows, *, new, rename, delete, select: str = ""):
        super().__init__(parent)
        self._rows, self._new, self._rename, self._delete = rows, new, rename, delete
        self._chosen = ""
        self.setWindowTitle(tr("profile_groups.title"))
        self.setMinimumSize(680, 360)
        lay = QVBoxLayout(self)
        intro = QLabel(tr("profile_groups.intro"))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self._list = QTreeWidget()
        self._list.setRootIsDecorated(False)
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._list.setHeaderLabels([tr("profile_groups.col_name"), tr("profile_groups.col_mode"),
                                    tr("profile_groups.col_profiles"),
                                    tr("profile_groups.col_played")])
        kopf = self._list.header()
        kopf.setStretchLastSection(False)
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        kopf.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._menu)
        self._list.itemDoubleClicked.connect(lambda _i, _c: self._load())
        self._list.itemSelectionChanged.connect(self._update)
        lay.addWidget(self._list, 1)
        zeile = QHBoxLayout()
        self._new_btn = QPushButton(tr("profile_groups.new"))
        self._new_btn.clicked.connect(lambda _checked=False: self._on_new())
        self._load_btn = QPushButton(tr("profile_groups.load"))
        self._load_btn.setDefault(True)
        self._load_btn.clicked.connect(lambda _checked=False: self._load())
        zu = QPushButton(tr("button.close"))
        zu.clicked.connect(lambda _checked=False: self.reject())
        zeile.addWidget(self._new_btn)
        zeile.addStretch(1)
        zeile.addWidget(self._load_btn)
        zeile.addWidget(zu)
        lay.addLayout(zeile)
        self._fill(select)

    def chosen(self) -> str:
        return self._chosen

    def _fill(self, select: str = "") -> None:
        self._list.clear()
        self._data = {z["id"]: z for z in self._rows()}
        for z in self._data.values():
            name = tr("profile_groups.loaded", name=z["name"]) if z["current"] else z["name"]
            item = QTreeWidgetItem([name, tr(f"settings.profile_mode_{z['mode']}"),
                                    str(z["profiles"]), played_text(z["last_played"])])
            item.setData(0, _ID, z["id"])
            if z["current"]:
                font = item.font(0)
                font.setBold(True)
                item.setFont(0, font)
            self._list.addTopLevelItem(item)
            if z["id"] == select or (not select and z["current"]):
                self._list.setCurrentItem(item)
        self._update()

    def _selected(self) -> dict | None:
        items = self._list.selectedItems()
        return self._data.get(items[0].data(0, _ID)) if items else None

    def _update(self) -> None:
        z = self._selected()
        self._load_btn.setEnabled(z is not None and not z["current"])

    def _load(self) -> None:
        z = self._selected()
        if z is not None and not z["current"]:
            self._chosen = z["id"]
            self.accept()

    def _on_new(self) -> None:
        gid = self._new()
        if gid:
            self._fill(gid)

    def _menu(self, pos) -> None:
        item = self._list.itemAt(pos)
        if item is None:
            return
        self._list.setCurrentItem(item)
        z = self._selected()
        menu = QMenu(self)
        laden = menu.addAction(tr("profile_groups.load"))
        laden.setEnabled(not z["current"])
        um = menu.addAction(tr("profile_groups.rename"))
        weg = menu.addAction(tr("profile_groups.delete"))
        weg.setEnabled(not z["current"] and not z["first"])
        wahl = menu.exec(self._list.viewport().mapToGlobal(pos))
        if wahl is laden:
            self._load()
        elif wahl is um:
            self._on_rename(z)
        elif wahl is weg:
            self._on_delete(z)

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


class NewGroupDialog(QDialog):
    def __init__(self, parent, taken: set[str], mode: str, multi_ok: bool):
        super().__init__(parent)
        self._taken = {t.lower() for t in taken}
        self.setWindowTitle(tr("profile_groups.new_title"))
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("profile_groups.new_name")))
        self._name = QLineEdit()
        self._name.setPlaceholderText(tr("profile_groups.new_name_hint"))
        lay.addWidget(self._name)

        self._mods = self._wahl(lay, tr("profile_groups.new_mods"), {
            "copy": tr("profile_groups.new_mods_copy"),
            "empty": tr("profile_groups.new_mods_empty")}, "copy")
        if not multi_ok and mode == MODE_MULTI:
            mode = MODE_SEPARATE
        self._modes = self._wahl(lay, tr("settings.profile_mode"), {
            m: tr(f"settings.profile_mode_{m}") for m in MODES}, mode)
        for m, rb in self._modes.items():
            rb.setToolTip(tr(f"settings.profile_mode_{m}_desc"))
        if not multi_ok:
            self._modes[MODE_MULTI].setEnabled(False)
            self._modes[MODE_MULTI].setToolTip(tr("settings.profile_mode_multi_unavailable"))
        self._saves = self._wahl(lay, tr("profile_groups.new_saves"), {
            "empty": tr("profile_groups.new_saves_empty"),
            "copy": tr("profile_groups.new_saves_copy")}, "empty")

        hinweis = QLabel(tr("profile_groups.new_notes"))
        hinweis.setWordWrap(True)
        lay.addSpacing(6)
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

    def _wahl(self, lay, titel: str, werte: dict[str, str], an: str) -> dict[str, QRadioButton]:
        lay.addSpacing(6)
        lay.addWidget(QLabel(titel))
        gruppe = QButtonGroup(self)
        out = {}
        for key, text in werte.items():
            rb = out[key] = QRadioButton(text)
            rb.setChecked(key == an)
            gruppe.addButton(rb)
            lay.addWidget(rb)
        return out

    @staticmethod
    def _an(wahl: dict[str, QRadioButton]) -> str:
        return next(k for k, rb in wahl.items() if rb.isChecked())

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
        self._fehler.setText(tr("profile_groups.name_exists", name=name) if doppelt else "")
        self._ok.setEnabled(bool(name) and not doppelt)

    def _check(self) -> None:
        if self._ok.isEnabled():
            self.accept()
