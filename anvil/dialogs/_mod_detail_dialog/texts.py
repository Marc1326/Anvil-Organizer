"""Mod-Fenster: Textdateien und INI-Dateien ansehen und ändern."""

from __future__ import annotations

import codecs
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
    QVBoxLayout, QWidget,
)

from anvil.core.subprocess_env import host_open_path
from anvil.core.translator import tr
from anvil.dialogs._mod_detail_dialog.common import _code_font
from anvil.dialogs._mod_detail_dialog.editor import CodeEditor
from anvil.dialogs._mod_detail_dialog.head import set_tone

_BOMS = ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"))


def _raw(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def load_text(path: str) -> tuple[str, tuple[bytes, str, str]]:
    """Text und seine Form (BOM, Kodierung, Zeilenende), damit Speichern nur ändert, was der Nutzer ändert."""
    roh = _raw(path)
    bom, art = next(((b, a) for b, a in _BOMS if roh.startswith(b)), (b"", ""))
    roh = roh[len(bom):]
    if not art and b"\0" in roh:
        raise ValueError(tr("mod_window.not_text"))
    if art:
        text = roh.decode(art)
    else:
        for art in ("utf-8", "cp1252", "latin-1"):
            try:
                text = roh.decode(art)
                break
            except UnicodeDecodeError:
                continue
    crlf = text.count("\r\n")
    # Gemischte Zeilenenden: das häufigste gilt beim Speichern für alle
    zahl = {"\n": text.count("\n") - crlf, "\r\n": crlf, "\r": text.count("\r") - crlf}
    ende = max(zahl, key=zahl.get)
    return text.replace("\r\n", "\n").replace("\r", "\n"), (bom, art, ende)


def save_text(path: str, text: str, form: tuple[bytes, str, str]) -> None:
    bom, art, ende = form
    # Erst umwandeln, dann öffnen: geht es schief, bleibt die Datei heil
    roh = bom + text.replace("\n", ende).encode(art)
    with open(path, "wb") as f:
        f.write(roh)


def ask_overwrite(parent, name: str) -> bool:
    """Die Datei wurde inzwischen von anderer Seite geändert: trotzdem speichern?"""
    box = QMessageBox(QMessageBox.Icon.Warning, tr("mod_window.save"),
                      tr("mod_window.overwrite_text", file=name), parent=parent)
    ja = box.addButton(tr("mod_window.overwrite"), QMessageBox.ButtonRole.DestructiveRole)
    ab = box.addButton(tr("button.cancel"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(ab)
    box.setEscapeButton(ab)
    box.exec()
    return box.clickedButton() is ja


def ask_unsaved(parent, name: str) -> str:
    """„save“, „discard“ oder „cancel“."""
    box = QMessageBox(QMessageBox.Icon.Question, tr("mod_window.unsaved_title"),
                      tr("mod_window.unsaved_text", file=name), parent=parent)
    ja = box.addButton(tr("mod_window.save"), QMessageBox.ButtonRole.AcceptRole)
    weg = box.addButton(tr("mod_window.discard"), QMessageBox.ButtonRole.DestructiveRole)
    ab = box.addButton(tr("button.cancel"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(ja)
    box.setEscapeButton(ab)
    box.exec()
    return "save" if box.clickedButton() is ja else "discard" if box.clickedButton() is weg else "cancel"


class TextPage(QWidget):
    def __init__(self, root: str, files: list[str], none_text: str, parent=None):
        super().__init__(parent)
        self._root = root
        self._rel = ""
        self._disk = b""        # Stand der Datei beim Laden
        self._form: tuple | None = None     # None = nicht lesbar, dann auch nicht speichern
        reihe = QHBoxLayout(self)
        reihe.setContentsMargins(0, 0, 0, 0)
        reihe.setSpacing(14)
        if not files:
            leer = QLabel(none_text)
            leer.setObjectName("modWinDim")
            leer.setAlignment(Qt.AlignmentFlag.AlignCenter)
            reihe.addWidget(leer)
            return

        links = QFrame()
        links.setObjectName("modWinCard")
        links.setFixedWidth(270)
        ll = QVBoxLayout(links)
        ll.setContentsMargins(1, 10, 1, 1)
        ll.setSpacing(8)
        kopf = QHBoxLayout()
        kopf.setContentsMargins(9, 0, 9, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("mod_window.search_file"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        kopf.addWidget(self.search)
        ll.addLayout(kopf)
        self.list = QListWidget()
        self.list.setObjectName("modWinFileList")
        for rel in files:
            ordner, _, name = rel.rpartition("/")
            zeile = QListWidgetItem(name + (f"\n{ordner.rsplit('/', 1)[-1]}" if ordner else ""))
            zeile.setData(Qt.ItemDataRole.UserRole, rel)
            zeile.setToolTip(rel)
            self.list.addItem(zeile)
        ll.addWidget(self.list, 1)
        reihe.addWidget(links)

        rechts = QFrame()
        rechts.setObjectName("modWinCard")
        rl = QVBoxLayout(rechts)
        rl.setContentsMargins(1, 1, 1, 1)
        rl.setSpacing(0)
        leiste = QHBoxLayout()
        leiste.setContentsMargins(12, 8, 10, 8)
        leiste.setSpacing(8)
        self.path = QLineEdit()
        self.path.setObjectName("modWinPath")
        self.path.setReadOnly(True)
        leiste.addWidget(self.path, 1)
        self.state = QLabel()
        self.state.setObjectName("modWinState")
        leiste.addWidget(self.state)
        self.wrap = QPushButton(tr("mod_window.wrap"))
        self.wrap.setCheckable(True)
        self.wrap.setToolTip(tr("tooltip.word_wrap"))
        self.wrap.toggled.connect(lambda an: self.editor.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth if an else QPlainTextEdit.LineWrapMode.NoWrap))
        neu = QPushButton(tr("tooltip.reload"))
        neu.clicked.connect(lambda _c=False: self.reload())
        ordner = QPushButton(tr("button.folder"))
        ordner.clicked.connect(lambda _c=False: host_open_path(os.path.dirname(self._path())))
        self.save_button = QPushButton(tr("mod_window.save"))
        self.save_button.setProperty("main", True)
        self.save_button.setToolTip(tr("tooltip.save_ctrl_s"))
        self.save_button.clicked.connect(lambda _c=False: self.save())
        for k in (self.wrap, neu, ordner, self.save_button):
            k.setObjectName("modWinSmallBtn")
            k.setAutoDefault(False)
            leiste.addWidget(k)
        rl.addLayout(leiste)
        self.editor = CodeEditor()
        self.editor.setFont(_code_font())
        self.wrap.setChecked(True)
        self.editor.document().modificationChanged.connect(lambda _an: self._show_state())
        rl.addWidget(self.editor, 1)
        reihe.addWidget(rechts, 1)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Save), self, self.save,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

        self.list.currentItemChanged.connect(self._on_item)
        self.list.setCurrentRow(0)

    def _path(self) -> str:
        return os.path.join(self._root, self._rel)

    def _filter(self, text: str) -> None:
        for i in range(self.list.count()):
            zeile = self.list.item(i)
            zeile.setHidden(text.strip().lower() not in zeile.data(Qt.ItemDataRole.UserRole).lower())

    def _on_item(self, neu, alt) -> None:
        if neu is None or neu.data(Qt.ItemDataRole.UserRole) == self._rel:
            return
        if not self.may_leave():
            # Erst nach dem Klick zurück, sonst wählt Qt die neue Zeile gleich wieder
            QTimer.singleShot(0, self, lambda: self.list.setCurrentItem(alt))
            return
        self._load(neu.data(Qt.ItemDataRole.UserRole))

    def _load(self, rel: str) -> None:
        self._rel = rel
        self.path.setText(rel)
        self.path.setCursorPosition(0)
        try:
            self._disk = _raw(self._path())
            text, self._form = load_text(self._path())
            self.editor.setPlainText(text)
        except (OSError, ValueError) as exc:
            self._form = None
            self.editor.setPlainText(tr("mod_detail.error_loading", error=str(exc)))
        self.editor.setReadOnly(self._form is None)
        self.save_button.setEnabled(self._form is not None)
        self.editor.document().setModified(False)
        self._show_state()

    def is_modified(self) -> bool:
        return self._form is not None and self.editor.document().isModified()

    def _show_state(self, text: str = "", tone: str = "") -> None:
        if not text and self.is_modified():
            text, tone = tr("mod_window.changed"), "warn"
        set_tone(self.state, tone)
        self.state.setText(text)

    def _changed_on_disk(self) -> bool:
        try:
            return _raw(self._path()) != self._disk
        except OSError:
            return False

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # meta.ini schreiben auch die Kategorien und die Suche nach Updates
        if self._rel and self._form is not None and not self.is_modified() and self._changed_on_disk():
            self._load(self._rel)

    def text(self) -> str:
        # toPlainText() macht aus geschützten Leerzeichen normale
        return self.editor.document().toRawText().replace("\u2029", "\n")

    def save(self) -> bool:
        if self._form is None:
            return False
        try:
            if self.is_modified():
                if self._changed_on_disk() and not ask_overwrite(self, os.path.basename(self._rel)):
                    return False
                save_text(self._path(), self.text(), self._form)
                self._disk = _raw(self._path())
        except (OSError, UnicodeEncodeError) as exc:
            QMessageBox.warning(self, tr("mod_window.save"), tr("mod_detail.error", error=str(exc)))
            return False
        self.editor.document().setModified(False)
        self._show_state(tr("mod_detail.saved"), "ok")
        QTimer.singleShot(2000, self, self._show_state)
        return True

    def reload(self) -> None:
        if self.may_leave():
            self._load(self._rel)

    def may_leave(self) -> bool:
        """False = der Nutzer will weiter an der Datei arbeiten."""
        if not self.is_modified():
            return True
        antwort = ask_unsaved(self, os.path.basename(self._rel))
        if antwort == "save":
            return self.save()
        if antwort == "discard":
            # Bleibt das Fenster doch offen, zeigt es wieder den Stand der Datei
            self._load(self._rel)
            return True
        return False
