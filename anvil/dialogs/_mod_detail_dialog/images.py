"""Mod-Fenster: Bilder der Mod, links klein, rechts groß."""

from __future__ import annotations

import os
import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from anvil.core.subprocess_env import host_open_path
from anvil.core.translator import tr
from anvil.dialogs._mod_detail_dialog.scan import format_size

_THUMB = 104
_AM_STUECK_S = 0.015    # so lange darf ein Schub Vorschaubilder die Oberfläche aufhalten


def _read(path: str, box: QSize | None = None) -> QPixmap:
    leser = QImageReader(path)
    leser.setAutoTransform(True)
    voll = leser.size()
    if box is not None and voll.isValid() and (voll.width() > box.width() or voll.height() > box.height()):
        leser.setScaledSize(voll.scaled(box, Qt.AspectRatioMode.KeepAspectRatio))
    return QPixmap.fromImage(leser.read())


class _Preview(QLabel):
    def __init__(self):
        super().__init__()
        self.setObjectName("modWinPreview")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self._bild = QPixmap()

    def set_source(self, bild: QPixmap) -> None:
        self._bild = bild
        self._fit()

    def _fit(self) -> None:
        if self._bild.isNull():
            self.clear()
            return
        dpr = self.devicePixelRatioF()
        platz = self.contentsRect().size() * dpr
        klein = self._bild
        if klein.width() > platz.width() or klein.height() > platz.height():
            klein = klein.scaled(platz, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        klein.setDevicePixelRatio(dpr)
        self.setPixmap(klein)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()


class ImagesPage(QWidget):
    def __init__(self, root: str, files: list[str], parent=None):
        super().__init__(parent)
        self._root = root
        self._path = ""
        reihe = QHBoxLayout(self)
        reihe.setContentsMargins(0, 0, 0, 0)
        reihe.setSpacing(14)
        if not files:
            leer = QLabel(tr("mod_detail.no_images"))
            leer.setObjectName("modWinDim")
            leer.setAlignment(Qt.AlignmentFlag.AlignCenter)
            reihe.addWidget(leer)
            return

        links = QFrame()
        links.setObjectName("modWinCard")
        links.setFixedWidth(572)
        ll = QVBoxLayout(links)
        ll.setContentsMargins(12, 12, 4, 4)
        ll.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("mod_window.search_image"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        ll.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("modWinImages")
        self.list.setViewMode(QListView.ViewMode.IconMode)
        self.list.setMovement(QListView.Movement.Static)
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setUniformItemSizes(True)
        self.list.setWordWrap(False)
        self.list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.list.setIconSize(QSize(_THUMB, _THUMB))
        self.list.setGridSize(QSize(_THUMB + 28, _THUMB + 40))
        self.list.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        for rel in files:
            zeile = QListWidgetItem(os.path.basename(rel))
            zeile.setData(Qt.ItemDataRole.UserRole, rel)
            zeile.setToolTip(rel)
            zeile.setSizeHint(QSize(_THUMB + 22, _THUMB + 34))
            self.list.addItem(zeile)
        ll.addWidget(self.list, 1)
        reihe.addWidget(links)

        rechts = QFrame()
        rechts.setObjectName("modWinCard")
        rl = QVBoxLayout(rechts)
        rl.setContentsMargins(12, 12, 12, 12)
        rl.setSpacing(12)
        self.preview = _Preview()
        rl.addWidget(self.preview, 1)
        unten = QHBoxLayout()
        texte = QVBoxLayout()
        texte.setSpacing(2)
        self.name = QLabel()
        self.name.setObjectName("modWinStrong")
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.info = QLabel()
        self.info.setObjectName("modWinDim")
        for l in (self.name, self.info):
            l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            texte.addWidget(l)
        unten.addLayout(texte, 1)
        zeigen = QPushButton(tr("mod_window.show_in_folder"))
        zeigen.setObjectName("modWinBtn")
        zeigen.setAutoDefault(False)
        zeigen.clicked.connect(lambda _c=False: self._path and host_open_path(os.path.dirname(self._path)))
        unten.addWidget(zeigen)
        rl.addLayout(unten)
        reihe.addWidget(rechts, 1)

        self._next = 0
        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._load_some)
        self._timer.start()
        self.list.currentItemChanged.connect(lambda neu, _alt: neu and self._show(neu))
        self.list.setCurrentRow(0)

    def _load_some(self) -> None:
        """Vorschaubilder nach und nach, das Fenster bleibt dabei bedienbar."""
        bis = time.monotonic() + _AM_STUECK_S
        box = QSize(_THUMB, _THUMB) * self.devicePixelRatioF()
        while self._next < self.list.count():
            zeile = self.list.item(self._next)
            self._next += 1
            bild = _read(os.path.join(self._root, zeile.data(Qt.ItemDataRole.UserRole)), box)
            if not bild.isNull():
                bild.setDevicePixelRatio(self.devicePixelRatioF())
                zeile.setIcon(QIcon(bild))
            if time.monotonic() > bis:
                return
        self._timer.stop()

    def _show(self, zeile) -> None:
        rel = zeile.data(Qt.ItemDataRole.UserRole)
        self._path = os.path.join(self._root, rel)
        bild = _read(self._path)
        self.preview.set_source(bild)
        self.name.setText(os.path.basename(rel))
        self.name.setToolTip(rel)
        try:
            groesse = format_size(os.path.getsize(self._path))
        except OSError:
            groesse = "?"
        self.info.setText(groesse if bild.isNull() else f"{bild.width()} × {bild.height()} px, {groesse}")

    def _filter(self, text: str) -> None:
        for i in range(self.list.count()):
            zeile = self.list.item(i)
            zeile.setHidden(text.strip().lower() not in zeile.text().lower())
