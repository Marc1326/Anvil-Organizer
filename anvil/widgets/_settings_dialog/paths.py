"""Einstellungen: Bereich Ordner."""

from __future__ import annotations

from PySide6.QtWidgets import QFileDialog, QLineEdit, QPushButton

from anvil.core import profile_groups
from anvil.core.base_dir import anvil_base_paths
from anvil.core.instance_paths import resolve_instance_paths
from anvil.core.translator import tr
from anvil.widgets._settings_dialog.pages import SettingRow, SettingSection, hint_label


class _PathsPageMixin:
    def _build_paths_page(self):
        page = self._pages.add_page(
            "paths", tr("settings.tab_paths"), tr("settings.sub_paths"))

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

        folders = page.section(tr("settings.folders_group"))
        self._le_mods = self._path_row(folders, "settings.path_mods", _mods)
        self._le_downloads = self._path_row(folders, "settings.path_downloads", _downloads)
        # Die Ordner weiterer Profil-Gruppen liegen fest in der Instanz
        gruppe = profile_groups.current(self._idata) != profile_groups.MAIN
        fest = tr("profile_groups.path_fixed") if gruppe else ""
        self._le_profiles = self._path_row(
            folders, "settings.path_profiles", _profiles, readonly=gruppe, hint=fest)
        self._le_overwrite = self._path_row(
            folders, "settings.path_overwrite", _overwrite, readonly=gruppe, hint=fest)
        self._le_game_path = self._path_row(
            folders, "settings.path_managed_game", _game_path)

        fixed = page.section(tr("settings.folders_fixed_group"))
        self._path_row(fixed, "settings.path_anvil_base_dir", _anvil_base_dir, readonly=True)
        self._path_row(fixed, "settings.path_base_dir", _base_dir, readonly=True)
        self._path_row(fixed, "settings.path_caches", _caches, readonly=True)

        storage = page.section(tr("settings.storage_group"))
        for title, hint, button, callback in (
            ("storage.manage", "storage.manage_tooltip", "settings.open_button",
             self._on_storage_migration),
            ("storage.locate", "storage.locate_tooltip", "settings.open_button",
             self._on_locate_storage),
            ("settings.clear_modindex_cache", "settings.clear_modindex_tooltip",
             "settings.clear_button", self._on_clear_modindex),
        ):
            btn = QPushButton(tr(button))
            if callback is None:
                btn.setEnabled(False)
            else:
                btn.clicked.connect(lambda checked=False, run=callback: run())
            storage.add(SettingRow(tr(title).rstrip(" ….\xa0"), tr(hint), btn))

        page.body.addWidget(hint_label(
            tr("label.base_dir_hint") + "\n" + tr("label.writable_dirs_hint")))
        page.body.addStretch(1)

    def _path_row(self, section: SettingSection, key: str, path: str,
                  readonly: bool = False, hint: str = "") -> QLineEdit:
        title = tr(key).rstrip(": \xa0")
        field = QLineEdit(path)
        field.setReadOnly(readonly)
        browse = QPushButton("…")
        browse.setFixedWidth(44)
        browse.setEnabled(not readonly)

        def choose(checked=False):
            chosen = QFileDialog.getExistingDirectory(self, title, field.text())
            if chosen:
                field.setText(chosen)

        browse.clicked.connect(choose)
        section.add(SettingRow(title, hint, field, browse, wide=True))
        return field
