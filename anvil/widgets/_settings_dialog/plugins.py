"""Einstellungen: Reiter Plugins."""

from __future__ import annotations

from anvil.core.subprocess_env import host_open_path

from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QPushButton,
    QLabel,
    QLineEdit,
    QFormLayout,
    QTreeWidget,
    QTreeWidgetItem,
)
from PySide6.QtGui import QFont
from PySide6.QtCore import Qt

from anvil.plugins.plugin_loader import ensure_user_plugin_dir
from anvil.core.translator import tr


class _PluginsTabMixin:
    def _build_plugins_tab(self):
        # Tab Plugins
        plugins_tab = QWidget()
        pl_layout = QHBoxLayout(plugins_tab)

        # ── Left: Plugin tree + filter + open-folder button ────────
        pl_left = QVBoxLayout()
        self._pl_tree = QTreeWidget()
        self._pl_tree.setHeaderLabels([tr("label.header_plugin"), tr("label.header_version")])
        self._pl_tree.setMinimumWidth(400)
        self._pl_tree.header().setStretchLastSection(False)
        self._pl_tree.header().setSectionResizeMode(0, self._pl_tree.header().ResizeMode.Stretch)
        self._pl_tree.header().setSectionResizeMode(1, self._pl_tree.header().ResizeMode.ResizeToContents)

        _italic_font = QFont()
        _italic_font.setItalic(True)

        # ── Installer Kategorie ──
        installer_root = QTreeWidgetItem(self._pl_tree, [tr("settings.plugins_installer"), ""])
        installer_root.setExpanded(True)
        for name, ver, enabled in [
            ("FOMOD Installer", "1.0", True),
            ("BAIN Installer", "—", False),
            ("Simple Installer", "1.0", True),
        ]:
            item = QTreeWidgetItem(installer_root, [name, ver])
            item.setData(0, Qt.ItemDataRole.UserRole, f"__installer__{name}")
            if not enabled:
                item.setFont(0, _italic_font)
                item.setFont(1, _italic_font)

        # ── Diagnose Kategorie ──
        diagnose_root = QTreeWidgetItem(self._pl_tree, [tr("settings.plugins_diagnose"), ""])
        diagnose_root.setExpanded(True)
        for name, ver, enabled in [
            ("Load Order Checker", "1.0", True),
            ("Script Extender Checker", "1.0", True),
        ]:
            item = QTreeWidgetItem(diagnose_root, [name, ver])
            item.setData(0, Qt.ItemDataRole.UserRole, f"__diagnose__{name}")

        # ── Tool Kategorie ──
        tool_root = QTreeWidgetItem(self._pl_tree, [tr("settings.plugins_tool"), ""])
        tool_root.setExpanded(True)
        for name, ver, enabled in [
            ("BA2/BSA Packer", "1.0", True),
        ]:
            item = QTreeWidgetItem(tool_root, [name, ver])
            item.setData(0, Qt.ItemDataRole.UserRole, f"__tool__{name}")

        # ── Game Kategorie ──
        games_root = QTreeWidgetItem(self._pl_tree, [tr("settings.plugins_games"), ""])
        games_root.setExpanded(True)

        self._plugin_items: dict[str, object] = {}  # short_name → BaseGame

        if self._plugin_loader:
            for plugin in self._plugin_loader.all_plugins():
                beta = " [Beta]" if not getattr(plugin, "Tested", True) else ""
                item = QTreeWidgetItem(games_root, [f"{plugin.Name}{beta}", plugin.Version])
                item.setData(0, Qt.ItemDataRole.UserRole, plugin.GameShortName)
                if not plugin.isInstalled():
                    item.setFont(0, _italic_font)
                    item.setFont(1, _italic_font)
                self._plugin_items[plugin.GameShortName] = plugin

        pl_left.addWidget(self._pl_tree)
        pl_filter = QLineEdit()
        pl_filter.setPlaceholderText(tr("placeholder.filter"))
        pl_filter.textChanged.connect(self._filter_plugins)
        pl_left.addWidget(pl_filter)

        open_folder_btn = QPushButton(tr("settings.plugins_open_folder"))
        open_folder_btn.clicked.connect(self._open_plugin_folder)
        pl_left.addWidget(open_folder_btn)

        pl_layout.addLayout(pl_left)

        # ── Right: Plugin detail panel ─────────────────────────────
        pl_right = QVBoxLayout()
        self._pl_detail = QFormLayout()
        self._pl_author = QLineEdit()
        self._pl_author.setReadOnly(True)
        self._pl_detail.addRow(tr("settings.plugins_author"), self._pl_author)
        self._pl_version = QLineEdit()
        self._pl_version.setReadOnly(True)
        self._pl_detail.addRow(tr("settings.plugins_version"), self._pl_version)
        self._pl_game_name = QLineEdit()
        self._pl_game_name.setReadOnly(True)
        self._pl_detail.addRow(tr("settings.plugins_game"), self._pl_game_name)
        self._pl_store = QLineEdit()
        self._pl_store.setReadOnly(True)
        self._pl_detail.addRow(tr("settings.plugins_store"), self._pl_store)
        self._pl_path = QLineEdit()
        self._pl_path.setReadOnly(True)
        self._pl_detail.addRow(tr("settings.plugins_game_path"), self._pl_path)
        self._pl_prefix = QLineEdit()
        self._pl_prefix.setReadOnly(True)
        self._pl_detail.addRow(tr("settings.plugins_proton_prefix"), self._pl_prefix)
        pl_right.addLayout(self._pl_detail)

        # Nexus + Support Info
        self._pl_nexus = QLabel("")
        self._pl_nexus.setOpenExternalLinks(True)
        pl_right.addWidget(self._pl_nexus)

        pl_right.addStretch()

        # Summary
        if self._plugin_loader:
            count = self._plugin_loader.plugin_count()
            installed = self._plugin_loader.installed_count()
            summary = QLabel(tr("settings.plugins_summary", count=count, installed=installed))
        else:
            summary = QLabel(tr("label.plugin_loader_not_available"))
        summary.setStyleSheet("color: #808080; font-style: italic;")
        pl_right.addWidget(summary)

        pl_layout.addLayout(pl_right, 1)
        self._tabs.addTab(plugins_tab, tr("settings.tab_plugins"))

        # Connect selection change + select first plugin
        self._pl_tree.currentItemChanged.connect(self._on_plugin_selected)
        if self._plugin_loader and self._plugin_loader.plugin_count() > 0:
            first_child = games_root.child(0)
            if first_child:
                self._pl_tree.setCurrentItem(first_child)

    # ── Plugin-Tab helpers ────────────────────────────────────────────

    def _on_plugin_selected(self, current: QTreeWidgetItem | None, _previous):
        """Update the detail panel when a plugin is selected in the tree."""
        if current is None:
            return
        short = current.data(0, Qt.ItemDataRole.UserRole)
        plugin = self._plugin_items.get(short) if short else None
        if plugin is None:
            # Root node or unknown — clear fields
            for field in (
                self._pl_author, self._pl_version, self._pl_game_name,
                self._pl_store, self._pl_path, self._pl_prefix,
            ):
                field.clear()
            self._pl_nexus.clear()
            return

        self._pl_author.setText(plugin.Author)
        self._pl_version.setText(plugin.Version)
        beta = " [Beta]" if not getattr(plugin, "Tested", True) else ""
        self._pl_game_name.setText(f"{plugin.GameName}{beta}")
        self._pl_store.setText(plugin.detectedStore() or "—")
        gd = plugin.gameDirectory()
        self._pl_path.setText(str(gd) if gd else "—")
        pp = plugin.protonPrefix()
        self._pl_prefix.setText(str(pp) if pp else "—")

        nexus_id = getattr(plugin, "GameNexusName", "") or getattr(plugin, "GameShortName", "")
        if nexus_id:
            url = f"https://www.nexusmods.com/{nexus_id}"
            self._pl_nexus.setText(f'<a href="{url}" style="color:#4FC3F7;">{url}</a>')
        else:
            self._pl_nexus.clear()

    def _filter_plugins(self, text: str):
        """Show/hide plugin tree items based on filter text."""
        text_lower = text.lower()
        root = self._pl_tree.topLevelItem(0)
        if root is None:
            return
        for i in range(root.childCount()):
            child = root.child(i)
            if child is None:
                continue
            name = child.text(0).lower()
            child.setHidden(bool(text_lower) and text_lower not in name)

    def _open_plugin_folder(self):
        """Open the user plugin directory in the file manager."""
        path = ensure_user_plugin_dir()
        host_open_path(str(path))
