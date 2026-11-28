"""Mod-Detail-Dialog: Reiter Textdateien."""

import os

from anvil.core.subprocess_env import host_open_path

from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QLabel,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QSplitter,
    QSizePolicy,
    QLineEdit,
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon

from anvil.core.translator import tr

from anvil.dialogs._mod_detail_dialog.editor import CodeEditor
from anvil.dialogs._mod_detail_dialog.common import (
    _code_font,
    _icon_path,
    _path_edit_style,
)


def _build_textfiles_tab(mod_path: str):
    """Textdateien-Tab: Splitter; links Label + Liste, rechts Toolbar + Editor."""
    page = QWidget()
    page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)

    splitter = QSplitter(Qt.Orientation.Horizontal)
    splitter.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    # LINKS: Label "Textdateien", QListWidget
    left_pane = QWidget()
    left_layout = QVBoxLayout(left_pane)
    left_layout.setContentsMargins(0, 0, 0, 0)
    left_layout.setSpacing(6)
    left_layout.addWidget(QLabel(tr("mod_detail.label_textfiles")))
    file_list = QListWidget()
    file_list.setObjectName("textFileList")
    file_list.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
    file_list.setMinimumWidth(120)

    if mod_path and os.path.isdir(mod_path):
        for name in sorted(os.listdir(mod_path)):
            if name.endswith(".txt"):
                file_list.addItem(QListWidgetItem(name))
    if file_list.count() > 0:
        file_list.setCurrentRow(0)

    left_layout.addWidget(file_list)
    splitter.addWidget(left_pane)

    # RECHTS: Toolbar-Zeile oben, darunter Editor mit Zeilennummern
    right_pane = QWidget()
    right_layout = QVBoxLayout(right_pane)
    right_layout.setContentsMargins(0, 0, 0, 0)
    right_layout.setSpacing(0)

    toolbar_widget = QWidget()
    toolbar_widget.setObjectName("textFileToolbar")
    toolbar_widget.setMaximumHeight(35)
    toolbar_widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    toolbar_layout = QHBoxLayout(toolbar_widget)
    toolbar_layout.setContentsMargins(6, 4, 6, 4)
    toolbar_layout.setSpacing(8)

    btn_save = QPushButton()
    btn_save.setObjectName("toolbarIconBtn")
    btn_save.setIcon(QIcon(_icon_path("diskette (1).png")))
    btn_save.setToolTip(tr("tooltip.save"))
    toolbar_layout.addWidget(btn_save)

    btn_ordner = QPushButton(tr("button.folder"))
    toolbar_layout.addWidget(btn_ordner)

    btn_wrap = QPushButton()
    btn_wrap.setObjectName("toolbarIconBtn")
    btn_wrap.setIcon(QIcon(_icon_path("zeilenumbruch (1).png")))
    btn_wrap.setToolTip(tr("tooltip.word_wrap"))
    btn_wrap.setCheckable(True)
    toolbar_layout.addWidget(btn_wrap)

    path_edit = QLineEdit()
    path_edit.setReadOnly(True)
    path_edit.setPlaceholderText(tr("mod_detail.no_file_selected"))
    path_edit.setStyleSheet(_path_edit_style())
    toolbar_layout.addWidget(path_edit, 1)
    right_layout.addWidget(toolbar_widget)

    editor = CodeEditor()
    editor.setFont(_code_font())
    editor.setPlaceholderText(tr("mod_detail.select_file"))
    editor.setPlainText("")
    editor.setReadOnly(False)
    editor.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    right_layout.addWidget(editor, 1)

    current_path = [None]

    def on_file_selected():
        item = file_list.currentItem()
        if not item:
            current_path[0] = None
            path_edit.clear()
            path_edit.setPlaceholderText(tr("mod_detail.no_file_selected"))
            editor.setPlainText("")
            return
        name = item.text()
        path = os.path.join(mod_path, name)
        current_path[0] = path
        path_edit.setText(path)
        try:
            with open(path, encoding="utf-8") as f:
                editor.setPlainText(f.read())
        except Exception as e:
            editor.setPlainText(tr("mod_detail.error_loading", error=str(e)))

    def on_save():
        path = current_path[0]
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(editor.toPlainText())
            path_edit.setText(tr("mod_detail.saved"))
            path_edit.setStyleSheet(_path_edit_style("ok"))
            def restore():
                path_edit.setText(path)
                path_edit.setStyleSheet(_path_edit_style())
            QTimer.singleShot(2000, restore)
        except Exception as e:
            path_edit.setText(tr("mod_detail.error", error=str(e)))

    def on_wrap_toggled(checked):
        mode = QPlainTextEdit.LineWrapMode.WidgetWidth if checked else QPlainTextEdit.LineWrapMode.NoWrap
        editor.setLineWrapMode(mode)

    def on_ordner():
        path = current_path[0]
        if path:
            dirpath = os.path.dirname(path)
            try:
                host_open_path(dirpath)
            except Exception:
                pass

    btn_ordner.clicked.connect(on_ordner)
    btn_save.clicked.connect(on_save)
    btn_wrap.toggled.connect(on_wrap_toggled)
    file_list.currentItemChanged.connect(lambda *a: on_file_selected())
    on_file_selected()
    splitter.addWidget(right_pane)
    splitter.setSizes([260, 1040])
    splitter.setStretchFactor(0, 0)
    splitter.setStretchFactor(1, 1)
    layout.addWidget(splitter, 1)

    return page
