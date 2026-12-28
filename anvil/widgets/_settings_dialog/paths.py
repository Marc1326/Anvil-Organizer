"""Einstellungen: Reiter Pfade."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFileDialog,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QPushButton,
    QScrollArea,
    QFrame,
    QLabel,
    QLineEdit,
    QFormLayout,
)

from anvil.core import profile_groups
from anvil.core.base_dir import anvil_base_paths
from anvil.core.instance_paths import resolve_instance_paths
from anvil.core.translator import tr


class _PathsTabMixin:
    def _build_paths_tab(self):
        # Tab Pfade
        pfade_tab = QWidget()
        pf_layout = QVBoxLayout(pfade_tab)
        pf_scroll = QScrollArea()
        pf_scroll.setWidgetResizable(True)
        pf_scroll.setFrameShape(QFrame.Shape.NoFrame)
        pf_content = QWidget()
        pf_content_layout = QVBoxLayout(pf_content)

        def make_browse(line_edit, title):
            def browse():
                path = QFileDialog.getExistingDirectory(self, title, line_edit.text())
                if path:
                    line_edit.setText(path)
            return browse

        def add_path_row(form, label, text_or_placeholder, is_placeholder=True, readonly=False):
            le = QLineEdit()
            if is_placeholder:
                le.setPlaceholderText(text_or_placeholder)
            else:
                le.setText(text_or_placeholder)
            le.setReadOnly(readonly)

            btn = QPushButton("...")
            btn.setFixedWidth(40)
            btn.setEnabled(not readonly)
            if not readonly:
                btn.clicked.connect(make_browse(le, label))

            row = QHBoxLayout()
            row.addWidget(le)
            row.addWidget(btn)
            form.addRow(label, row)
            return le

        # ── Resolve paths from the active instance ──────────────
        _anvil_base_dir = str(anvil_base_paths().base)
        _base_dir = ""
        _downloads = ""
        _mods = ""
        _caches = ""
        _profiles = ""
        _overwrite = ""
        _game_path = ""

        if self._instance_path is not None:
            ipath = self._instance_path
            _base_dir = str(ipath)
            resolved = resolve_instance_paths(ipath, self._idata)
            _downloads = str(resolved.downloads)
            _mods = str(resolved.mods)
            _profiles = str(resolved.profiles)
            _overwrite = str(resolved.overwrite)
            _caches = str(resolved.cache)
            _game_path = self._idata.get("game_path", "")

        pf_form = QFormLayout()
        add_path_row(
            pf_form,
            tr("settings.path_anvil_base_dir"),
            _anvil_base_dir,
            False,
            readonly=True,
        )
        add_path_row(pf_form, tr("settings.path_base_dir"), _base_dir, False, readonly=True)
        self._le_downloads = add_path_row(pf_form, tr("settings.path_downloads"), _downloads, False)
        self._le_mods = add_path_row(pf_form, tr("settings.path_mods"), _mods, False)
        add_path_row(pf_form, tr("settings.path_caches"), _caches, False, readonly=True)
        # Die Ordner weiterer Profil-Gruppen liegen fest in der Instanz
        gruppe = profile_groups.current(getattr(self, "_idata", None)) != profile_groups.MAIN
        self._le_profiles = add_path_row(pf_form, tr("settings.path_profiles"), _profiles, False,
                                         readonly=gruppe)
        self._le_overwrite = add_path_row(pf_form, tr("settings.path_overwrite"), _overwrite, False,
                                          readonly=gruppe)
        if gruppe:
            for le in (self._le_profiles, self._le_overwrite):
                le.setToolTip(tr("profile_groups.path_fixed"))
        pf_content_layout.addLayout(pf_form)
        pf_content_layout.addWidget(QLabel(tr("label.base_dir_hint")))
        pf_content_layout.addSpacing(16)
        pf_game_form = QFormLayout()
        self._le_game_path = add_path_row(pf_game_form, tr("settings.path_managed_game"), _game_path, False)
        pf_content_layout.addLayout(pf_game_form)

        _storage_btn = QPushButton(tr("storage.manage"))
        _storage_btn.setObjectName("setOkBtn")
        _storage_btn.setToolTip(tr("storage.manage_tooltip"))
        _storage_callback = self._on_storage_migration
        if _storage_callback is not None:
            _storage_btn.clicked.connect(
                lambda checked=False, callback=_storage_callback: callback()
            )
        else:
            _storage_btn.setEnabled(False)
        _storage_row = QHBoxLayout()
        _storage_row.addWidget(_storage_btn)
        _locate_btn = QPushButton(tr("storage.locate"))
        _locate_btn.setToolTip(tr("storage.locate_tooltip"))
        _locate_callback = self._on_locate_storage
        if _locate_callback is not None:
            _locate_btn.clicked.connect(
                lambda checked=False, callback=_locate_callback: callback()
            )
        else:
            _locate_btn.setEnabled(False)
        _storage_row.addWidget(_locate_btn)
        _storage_row.addStretch()
        pf_content_layout.addSpacing(12)
        pf_content_layout.addLayout(_storage_row)

        # Mod-Index Cache Button
        _clear_idx_btn = QPushButton(tr("settings.clear_modindex_cache"))
        _clear_idx_btn.setToolTip(tr("settings.clear_modindex_tooltip"))
        if self._on_clear_modindex is not None:
            _clear_idx_btn.clicked.connect(lambda checked=False: self._on_clear_modindex())
        else:
            _clear_idx_btn.setEnabled(False)
        _clear_row = QHBoxLayout()
        _clear_row.addWidget(_clear_idx_btn)
        _clear_row.addStretch()
        pf_content_layout.addSpacing(8)
        pf_content_layout.addLayout(_clear_row)

        pf_content_layout.addStretch()
        pf_content_layout.addWidget(QLabel(tr("label.writable_dirs_hint")))
        pf_scroll.setWidget(pf_content)
        pf_layout.addWidget(pf_scroll)
        self._tabs.addTab(pfade_tab, tr("settings.tab_paths"))
