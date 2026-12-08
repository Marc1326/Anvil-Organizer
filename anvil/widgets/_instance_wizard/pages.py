"""Instanz-Wizard: Aufbau der einzelnen Seiten."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit, QListView,
    QCheckBox, QRadioButton, QPushButton, QWidget, QButtonGroup,
    QAbstractItemView,
)
from PySide6.QtGui import QIcon, QStandardItemModel
from PySide6.QtCore import Qt, QSortFilterProxyModel, QSize

from anvil.core.translator import tr

from anvil.widgets._instance_wizard.delegate import _GameTileDelegate


class _PagesMixin:
    # ── Page Creation ─────────────────────────────────────────────────

    def _create_intro_page(self) -> None:
        """Page 0: Introduction with skip checkbox."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        intro_text = QLabel(tr("wizard.intro_text"))
        intro_text.setWordWrap(True)
        intro_text.setStyleSheet("font-size: 14px; line-height: 1.6;")
        layout.addWidget(intro_text)

        layout.addStretch()

        self._skip_intro_cb = QCheckBox(tr("wizard.skip_intro"))
        layout.addWidget(self._skip_intro_cb)

        self._stack.addWidget(page)

    def _create_type_page(self) -> None:
        """Page 1: Instance type (Global/Portable)."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        hint = QLabel(tr("wizard.type_hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._type_group = QButtonGroup(self)

        self._type_global = QRadioButton(tr("wizard.type_global"))
        self._type_global.setChecked(True)
        self._type_group.addButton(self._type_global, 0)
        layout.addWidget(self._type_global)

        global_desc = QLabel(tr("wizard.type_global_desc"))
        global_desc.setStyleSheet("color: #808080; margin-left: 24px;")
        global_desc.setWordWrap(True)
        layout.addWidget(global_desc)

        self._type_portable = QRadioButton(tr("wizard.type_portable"))
        self._type_group.addButton(self._type_portable, 1)
        layout.addWidget(self._type_portable)

        portable_desc = QLabel(tr("wizard.type_portable_desc"))
        portable_desc.setStyleSheet("color: #808080; margin-left: 24px;")
        portable_desc.setWordWrap(True)
        layout.addWidget(portable_desc)

        layout.addStretch()
        self._stack.addWidget(page)

    def _create_game_page(self) -> None:
        """Page 2: Game selection with filter."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        self._game_filter = QLineEdit()
        self._game_filter.setPlaceholderText(tr("wizard.game_filter_placeholder"))
        self._game_filter.textChanged.connect(self._on_game_filter_changed)
        layout.addWidget(self._game_filter)

        self._game_model = QStandardItemModel()
        self._game_proxy = QSortFilterProxyModel()
        self._game_proxy.setSourceModel(self._game_model)
        self._game_proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

        self._game_list = QListView()
        self._game_list.setModel(self._game_proxy)
        self._game_list.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._game_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._game_list.doubleClicked.connect(self._on_next)
        # Vorlage: 2-Spalten-Kachelgrid statt Liste
        self._game_list.setObjectName("wizGameGrid")
        self._game_list.setViewMode(QListView.ViewMode.IconMode)
        self._game_list.setFlow(QListView.Flow.LeftToRight)
        self._game_list.setWrapping(True)
        self._game_list.setResizeMode(QListView.ResizeMode.Adjust)
        self._game_list.setUniformItemSizes(True)
        self._game_list.setSpacing(2)
        self._game_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._game_list.setItemDelegate(
            _GameTileDelegate(self._game_list))
        layout.addWidget(self._game_list, 1)

        self._stack.addWidget(page)

    def _create_variants_page(self) -> None:
        """Page 3: Game variants (e.g., Steam vs GOG)."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        hint = QLabel(tr("wizard.variants_hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._variants_group = QButtonGroup(self)
        self._variants_container = QVBoxLayout()
        layout.addLayout(self._variants_container)

        layout.addStretch()
        self._stack.addWidget(page)

    def _create_name_page(self) -> None:
        """Page 4: Instance name with validation."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        hint = QLabel(tr("wizard.name_hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)

        form = QFormLayout()
        form.setSpacing(12)

        self._name_edit = QLineEdit()
        self._name_edit.textChanged.connect(self._on_name_changed)
        form.addRow(tr("wizard.label_name"), self._name_edit)

        layout.addLayout(form)

        self._name_warning = QLabel()
        self._name_warning.setStyleSheet("color: #FF6B6B; font-weight: bold;")
        self._name_warning.setWordWrap(True)
        self._name_warning.hide()
        layout.addWidget(self._name_warning)

        self._name_path_label = QLabel()
        self._name_path_label.setStyleSheet("color: #808080; font-size: 13px;")
        self._name_path_label.setWordWrap(True)
        layout.addWidget(self._name_path_label)

        layout.addStretch()
        self._stack.addWidget(page)

    def _create_profile_page(self) -> None:
        """Page 5: Profile settings (Local INIs, Local Saves)."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        hint = QLabel(tr("wizard.profile_hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._local_inis_cb = QCheckBox(tr("wizard.local_inis"))
        layout.addWidget(self._local_inis_cb)

        inis_desc = QLabel(tr("wizard.local_inis_desc"))
        inis_desc.setStyleSheet("color: #808080; margin-left: 24px;")
        inis_desc.setWordWrap(True)
        layout.addWidget(inis_desc)

        self._local_saves_cb = QCheckBox(tr("wizard.local_saves"))
        layout.addWidget(self._local_saves_cb)

        saves_desc = QLabel(tr("wizard.local_saves_desc"))
        saves_desc.setStyleSheet("color: #808080; margin-left: 24px;")
        saves_desc.setWordWrap(True)
        layout.addWidget(saves_desc)

        layout.addStretch()
        self._stack.addWidget(page)

    def _create_paths_page(self) -> None:
        """Page 6: Advanced paths configuration."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        self._advanced_paths_cb = QCheckBox(tr("wizard.advanced_paths"))
        self._advanced_paths_cb.toggled.connect(self._on_advanced_paths_toggled)
        layout.addWidget(self._advanced_paths_cb)

        self._paths_form = QWidget()
        paths_layout = QFormLayout(self._paths_form)
        paths_layout.setSpacing(12)

        # Mods path with browse button
        mods_row = QHBoxLayout()
        mods_row.setSpacing(8)
        self._mods_path_edit = QLineEdit()
        self._mods_path_edit.setPlaceholderText("%BASE_DIR%/.mods")
        mods_row.addWidget(self._mods_path_edit, 1)
        self._mods_browse_btn = QPushButton()
        self._mods_browse_btn.setIcon(QIcon("anvil/assets/icons/ui/ordner.png"))
        self._mods_browse_btn.setIconSize(QSize(24, 24))
        self._mods_browse_btn.setObjectName("exploreBtn")
        self._mods_browse_btn.clicked.connect(lambda: self._browse_path(self._mods_path_edit))
        mods_row.addWidget(self._mods_browse_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        paths_layout.addRow(tr("wizard.label_mods_path"), mods_row)

        # Downloads path with browse button
        downloads_row = QHBoxLayout()
        downloads_row.setSpacing(8)
        self._downloads_path_edit = QLineEdit()
        self._downloads_path_edit.setPlaceholderText("%BASE_DIR%/.downloads")
        downloads_row.addWidget(self._downloads_path_edit, 1)
        self._downloads_browse_btn = QPushButton()
        self._downloads_browse_btn.setIcon(QIcon("anvil/assets/icons/ui/ordner.png"))
        self._downloads_browse_btn.setIconSize(QSize(24, 24))
        self._downloads_browse_btn.setObjectName("exploreBtn")
        self._downloads_browse_btn.clicked.connect(lambda: self._browse_path(self._downloads_path_edit))
        downloads_row.addWidget(self._downloads_browse_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        paths_layout.addRow(tr("wizard.label_downloads_path"), downloads_row)

        # Overwrite path with browse button
        overwrite_row = QHBoxLayout()
        overwrite_row.setSpacing(8)
        self._overwrite_path_edit = QLineEdit()
        self._overwrite_path_edit.setPlaceholderText("%BASE_DIR%/.overwrite")
        overwrite_row.addWidget(self._overwrite_path_edit, 1)
        self._overwrite_browse_btn = QPushButton()
        self._overwrite_browse_btn.setIcon(QIcon("anvil/assets/icons/ui/ordner.png"))
        self._overwrite_browse_btn.setIconSize(QSize(24, 24))
        self._overwrite_browse_btn.setObjectName("exploreBtn")
        self._overwrite_browse_btn.clicked.connect(lambda: self._browse_path(self._overwrite_path_edit))
        overwrite_row.addWidget(self._overwrite_browse_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        paths_layout.addRow(tr("wizard.label_overwrite_path"), overwrite_row)

        self._paths_form.hide()
        layout.addWidget(self._paths_form)

        self._paths_hint = QLabel(tr("wizard.paths_hint"))
        self._paths_hint.setStyleSheet("color: #808080; font-size: 13px;")
        self._paths_hint.setWordWrap(True)
        self._paths_hint.hide()
        layout.addWidget(self._paths_hint)

        layout.addStretch()
        self._stack.addWidget(page)

    def _create_confirm_page(self) -> None:
        """Page 7: Confirmation summary."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        hint = QLabel(tr("wizard.confirm_hint"))
        hint.setStyleSheet("font-size: 14px;")
        layout.addWidget(hint)

        self._summary_form = QFormLayout()
        self._summary_form.setSpacing(8)

        self._sum_game = QLabel()
        self._summary_form.addRow(tr("wizard.sum_game"), self._sum_game)

        self._sum_name = QLabel()
        self._summary_form.addRow(tr("wizard.sum_name"), self._sum_name)

        self._sum_type = QLabel()
        self._summary_form.addRow(tr("wizard.sum_type"), self._sum_type)

        self._sum_store = QLabel()
        self._summary_form.addRow(tr("wizard.sum_store"), self._sum_store)

        self._sum_game_path = QLabel()
        self._sum_game_path.setWordWrap(True)
        self._summary_form.addRow(tr("wizard.sum_game_path"), self._sum_game_path)

        self._sum_instance_path = QLabel()
        self._sum_instance_path.setWordWrap(True)
        self._summary_form.addRow(tr("wizard.sum_instance_path"), self._sum_instance_path)

        layout.addLayout(self._summary_form)

        dirs_label = QLabel(tr("wizard.dirs_created"))
        dirs_label.setStyleSheet("color: #808080; font-size: 13px; margin-top: 16px;")
        layout.addWidget(dirs_label)

        layout.addStretch()
        self._stack.addWidget(page)
