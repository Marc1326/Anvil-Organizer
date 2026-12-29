"""Mod-Fenster: alle Dateien der Mod mit Größe und Datum."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QFileIconProvider, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from anvil.core.subprocess_env import host_open_path
from anvil.core.translator import tr
from anvil.dialogs._mod_detail_dialog.scan import ModFiles, format_date, format_size

_SORT = Qt.ItemDataRole.UserRole


class _Row(QTreeWidgetItem):
    """Ordner stehen immer oben; Größe und Datum sortieren als Zahl."""

    def __lt__(self, other) -> bool:
        baum = self.treeWidget()
        spalte = baum.sortColumn()
        a, b = self.data(0, _SORT + 1), other.data(0, _SORT + 1)
        if a != b:
            return bool(a) == (baum.header().sortIndicatorOrder() == Qt.SortOrder.AscendingOrder)
        return self.data(spalte, _SORT) < other.data(spalte, _SORT)


def file_count(count: int) -> str:
    return tr("mod_window.files_one") if count == 1 else tr("mod_window.files_many", count=count)


class FilesPage(QWidget):
    def __init__(self, files: ModFiles, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        oben = QHBoxLayout()
        oben.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("mod_window.search_file"))
        self.search.setClearButtonEnabled(True)
        oben.addWidget(self.search, 1)
        self.expand = QPushButton(tr("mod_window.expand_all"))
        self.expand.clicked.connect(lambda _c=False: self._expand())
        ordner = QPushButton(tr("mod_window.open_folder"))
        ordner.clicked.connect(lambda _c=False: host_open_path(files.root))
        for k in (self.expand, ordner):
            k.setObjectName("modWinBtn")
            k.setAutoDefault(False)
            oben.addWidget(k)
        lay.addLayout(oben)
        if not files.files:
            leer = QLabel(tr("mod_detail.mod_dir_not_found"))
            leer.setObjectName("modWinDim")
            leer.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(leer, 1)
            self.search.setEnabled(False)
            self.expand.setEnabled(False)
            ordner.setEnabled(False)
            return

        self.tree = QTreeWidget()
        self.tree.setObjectName("modWinTree")
        self.tree.setHeaderLabels([tr("filetree.name"), tr("filetree.type"), tr("filetree.size"),
                                   tr("filetree.date_modified")])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._fill(files)
        kopf = self.tree.header()
        kopf.setStretchLastSection(False)
        kopf.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for spalte, breite in ((1, 150), (2, 100), (3, 140)):
            self.tree.setColumnWidth(spalte, breite)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        lay.addWidget(self.tree, 1)
        self._warten = QTimer(self)
        self._warten.setSingleShot(True)
        self._warten.setInterval(150)
        self._warten.timeout.connect(self._filter)
        self.search.textChanged.connect(lambda _t: self._warten.start())
        self._first()

    def _fill(self, files: ModFiles) -> None:
        # Ordner: [Unterordner, Dateien]
        wurzel: list = [{}, []]
        for rel, groesse, zeit in files.files:
            *teile, name = rel.split("/")
            knoten = wurzel
            for teil in teile:
                knoten = knoten[0].setdefault(teil, [{}, []])
            knoten[1].append((name, groesse, zeit))
        symbole = QFileIconProvider()
        self._dir_icon = symbole.icon(QFileIconProvider.IconType.Folder)
        self._file_icon = symbole.icon(QFileIconProvider.IconType.File)
        zeilen, *_ = self._rows(wurzel)
        self.tree.addTopLevelItems(zeilen)

    def _row(self, name: str, art: str, groesse: int, zeit: float, ist_ordner: bool, anzahl: int = 0) -> _Row:
        z = _Row([name, art, format_size(groesse), format_date(zeit)])
        z.setIcon(0, self._dir_icon if ist_ordner else self._file_icon)
        z.setData(0, _SORT + 1, ist_ordner)
        for spalte, wert in enumerate((name.lower(), anzahl if ist_ordner else art.lower(), groesse, zeit)):
            z.setData(spalte, _SORT, wert)
        for spalte in (1, 2, 3):
            z.setTextAlignment(spalte, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return z

    def _rows(self, knoten) -> tuple[list, int, int, float]:
        zeilen, summe, anzahl, neueste = [], 0, 0, 0.0
        for name, kind in knoten[0].items():
            # bin / x64 / plugins: Ketten aus einzelnen Ordnern in einer Zeile
            while len(kind[0]) == 1 and not kind[1]:
                weiter, kind = next(iter(kind[0].items()))
                name += " / " + weiter
            kinder, g, n, zeit = self._rows(kind)
            z = self._row(name, file_count(n), g, zeit, True, n)
            z.addChildren(kinder)
            zeilen.append(z)
            summe, anzahl, neueste = summe + g, anzahl + n, max(neueste, zeit)
        for name, g, zeit in knoten[1]:
            endung = name.rsplit(".", 1)[-1].upper() if "." in name[1:] else ""
            art = tr("mod_window.kind_file", ext=endung) if endung else tr("label.file")
            zeilen.append(self._row(name, art, g, zeit, False))
            summe, anzahl, neueste = summe + g, anzahl + 1, max(neueste, zeit)
        return zeilen, summe, anzahl, neueste

    def _first(self) -> None:
        self.tree.collapseAll()
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setExpanded(self.tree.topLevelItemCount() <= 3)
        self._offen(False)

    def _offen(self, an: bool) -> None:
        self._alles_offen = an
        self.expand.setText(tr("mod_window.collapse_all" if an else "mod_window.expand_all"))

    def _expand(self) -> None:
        if self._alles_offen:
            self._first()
        else:
            self.tree.expandAll()
            self._offen(True)

    def _filter(self) -> None:
        text = self.search.text().strip().lower()

        def zeigen(z, alles: bool) -> bool:
            treffer = alles or text in z.data(0, _SORT)
            # Kinder immer durchgehen, sonst bleiben alte Treffer versteckt
            unten = [zeigen(z.child(i), treffer) for i in range(z.childCount())]
            sichtbar = treffer or any(unten)
            z.setHidden(not sichtbar)
            return sichtbar

        for i in range(self.tree.topLevelItemCount()):
            zeigen(self.tree.topLevelItem(i), not text)
        if text:
            self.tree.expandAll()
            self._offen(True)
        else:
            self._first()
