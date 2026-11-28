"""Mod-Detail-Dialog: Reiter Dateibaum."""

import os

from anvil.core.subprocess_env import host_open_path

from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTreeView,
    QAbstractItemView,
    QHeaderView,
    QFileSystemModel,
)
from PySide6.QtCore import Qt

from anvil.core.translator import tr


class TranslatedFileSystemModel(QFileSystemModel):
    """QFileSystemModel mit übersetzten Spalten-Headers."""

    _HEADERS = {
        0: "filetree.name",
        1: "filetree.size",
        2: "filetree.type",
        3: "filetree.date_modified",
    }

    def headerData(self, section: int, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            if section in self._HEADERS:
                return tr(self._HEADERS[section])
        return super().headerData(section, orientation, role)


def _build_filetree_tab(mod_path: str):
    """Verzeichnisbaum-Tab: QFileSystemModel + QTreeView.

    Zeigt die Verzeichnisstruktur des Mods mit Name, Größe, Typ, Datum.
    """
    page = QWidget()
    page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)

    # "Mod im Explorer öffnen" Button
    btn_row = QHBoxLayout()
    btn_explore = QPushButton(tr("button.open_in_explorer"))
    btn_explore.clicked.connect(
        lambda: host_open_path(mod_path) if os.path.isdir(mod_path) else None
    )
    btn_row.addWidget(btn_explore)
    btn_row.addStretch()
    layout.addLayout(btn_row)

    if not mod_path or not os.path.isdir(mod_path):
        layout.addWidget(QLabel(tr("mod_detail.mod_dir_not_found")))
        layout.addStretch()
        return page

    # QFileSystemModel für Verzeichnisstruktur
    fs_model = TranslatedFileSystemModel()
    fs_model.setRootPath(mod_path)
    fs_model.setReadOnly(True)

    # QTreeView für Dateibaum
    tree = QTreeView()
    tree.setObjectName("filetreeView")
    tree.setModel(fs_model)
    tree.setRootIndex(fs_model.index(mod_path))

    # Spalten-Breite
    tree.setColumnWidth(0, 300)  # Name

    # TreeView-Einstellungen
    tree.setSortingEnabled(True)
    tree.setAlternatingRowColors(True)
    tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    tree.setUniformRowHeights(True)
    tree.setAnimated(True)
    tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)

    # Header
    header = tree.header()
    header.setSortIndicatorShown(True)
    header.setStretchLastSection(True)
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)

    # Keep model alive (prevent garbage collection)
    tree._fs_model = fs_model

    layout.addWidget(tree, 1)

    # TODO: Kontextmenü (Open, Rename, Delete, Hide/Unhide)
    # TODO: Drag & Drop InternalMove
    # TODO: Header-State Persistenz

    return page
