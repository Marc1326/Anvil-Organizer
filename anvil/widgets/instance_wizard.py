"""Neuer-Instanz-Wizard — QDialog mit QStackedWidget (8 Seiten)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QStackedWidget, QLabel, QLineEdit,
    QRadioButton, QPushButton, QWidget, QFrame, QFileDialog,
)
from PySide6.QtGui import QIcon, QStandardItem
from PySide6.QtCore import Qt, QSettings

from anvil.core.instance_manager import InstanceManager
from anvil.core.icon_manager import IconManager, placeholder_game_icon
from anvil.plugins.plugin_loader import PluginLoader
from anvil.core.translator import tr
from anvil.widgets._instance_wizard.constants import (
    GAME_VARIANTS, PAGE_CONFIRM, PAGE_GAME, PAGE_INTRO, PAGE_NAME, PAGE_PATHS,
    PAGE_PROFILE, PAGE_TYPE, PAGE_VARIANTS,
)
from anvil.widgets._instance_wizard.pages import _PagesMixin


class CreateInstanceWizard(_PagesMixin, QDialog):
    """Multi-page wizard for creating a new game instance (QStackedWidget)."""

    created_instance: str | None = None

    def __init__(
        self,
        parent=None,
        instance_manager: InstanceManager | None = None,
        plugin_loader: PluginLoader | None = None,
        icon_manager: IconManager | None = None,
    ):
        super().__init__(parent)
        self._im = instance_manager
        self._pl = plugin_loader
        self._icons = icon_manager
        self.created_instance = None

        self.setWindowTitle(tr("wizard.title"))
        self.setObjectName("wizardDlg")
        self.setFixedSize(800, 520)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)

        self._current_page = PAGE_INTRO
        self._skip_intro = False

        self._setup_ui()
        self._restore_geometry()
        self._update_nav_buttons()

    def _setup_ui(self) -> None:
        """Build the wizard UI."""
        outer = QVBoxLayout(self)
        outer.setSpacing(0)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QWidget()
        frame.setObjectName("modalFrame")
        frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(frame)
        layout = QVBoxLayout(frame)
        layout.setSpacing(0)
        layout.setContentsMargins(1, 1, 1, 1)

        title_bar = QWidget()
        title_bar.setObjectName("instTitleBar")
        title_bar.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True)
        title_bar.setFixedHeight(52)
        tb = QHBoxLayout(title_bar)
        tb.setContentsMargins(16, 0, 16, 0)
        tb.setSpacing(10)
        t_lbl = QLabel(tr("wizard.title"))
        t_lbl.setObjectName("instTitleLabel")
        tb.addWidget(t_lbl)
        self._step_label = QLabel()
        self._step_label.setObjectName("wizStepLabel")
        tb.addWidget(self._step_label, 0, Qt.AlignmentFlag.AlignVCenter)
        tb.addStretch()
        x_btn = QPushButton("✕")
        x_btn.setObjectName("instCloseBtn")
        x_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        x_btn.clicked.connect(self.reject)
        tb.addWidget(x_btn)
        layout.addWidget(title_bar)

        # Page title bar
        self._title_frame = QFrame()
        self._title_frame.setObjectName("pageTitle")
        title_layout = QVBoxLayout(self._title_frame)
        title_layout.setContentsMargins(16, 12, 16, 12)

        self._page_subtitle = QLabel()
        self._page_subtitle.setObjectName("wizSubtitle")
        self._page_subtitle.setWordWrap(True)
        title_layout.addWidget(self._page_subtitle)

        layout.addWidget(self._title_frame)

        # Stacked widget for pages
        self._stack = QStackedWidget()
        layout.addWidget(self._stack, 1)

        # Create all pages
        self._create_intro_page()
        self._create_type_page()
        self._create_game_page()
        self._create_variants_page()
        self._create_name_page()
        self._create_profile_page()
        self._create_paths_page()
        self._create_confirm_page()

        # Navigation bar (Vorlage-Fußleiste)
        self._nav_frame = QFrame()
        self._nav_frame.setObjectName("instFooter")
        self._nav_frame.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True)
        self._nav_frame.setFixedHeight(60)
        nav_layout = QHBoxLayout(self._nav_frame)
        nav_layout.setContentsMargins(16, 0, 16, 0)
        nav_layout.setSpacing(8)

        self._back_btn = QPushButton(tr("wizard.btn_back"))
        self._back_btn.clicked.connect(self._on_back)
        self._cancel_btn = QPushButton(tr("button.cancel"))
        self._cancel_btn.clicked.connect(self.reject)
        self._next_btn = QPushButton(tr("wizard.btn_next"))
        self._next_btn.clicked.connect(self._on_next)
        self._create_btn = QPushButton(tr("wizard.btn_create"))
        self._create_btn.clicked.connect(self._on_create)

        self._cancel_btn.setObjectName("wizCancelBtn")
        self._back_btn.setObjectName("setCancelBtn")
        self._next_btn.setObjectName("setOkBtn")
        self._create_btn.setObjectName("setOkBtn")
        for b in (self._cancel_btn, self._back_btn,
                  self._next_btn, self._create_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        nav_layout.addWidget(self._cancel_btn)
        nav_layout.addStretch()
        nav_layout.addWidget(self._back_btn)
        nav_layout.addWidget(self._next_btn)
        nav_layout.addWidget(self._create_btn)

        layout.addWidget(self._nav_frame)

        # Initialize first page
        self._show_page(PAGE_INTRO)

    def exec(self):  # noqa: A003
        """Hauptfenster abdunkeln, solange der Dialog offen ist."""
        if self.parent() is not None:
            from anvil.widgets.modal_backdrop import ModalBackdrop
            backdrop = ModalBackdrop(self.parent().window())
            try:
                return super().exec()
            finally:
                backdrop.dismiss()
        return super().exec()

    # ── Page Navigation ───────────────────────────────────────────────

    def _show_page(self, page_idx: int) -> None:
        """Show a specific page and update title/buttons."""
        self._current_page = page_idx
        self._stack.setCurrentIndex(page_idx)

        titles = {
            PAGE_INTRO: (tr("wizard.title_intro"), tr("wizard.subtitle_intro")),
            PAGE_TYPE: (tr("wizard.title_type"), tr("wizard.subtitle_type")),
            PAGE_GAME: (tr("wizard.title_game"), tr("wizard.subtitle_game")),
            PAGE_VARIANTS: (tr("wizard.title_variants"), tr("wizard.subtitle_variants")),
            PAGE_NAME: (tr("wizard.title_name"), tr("wizard.subtitle_name")),
            PAGE_PROFILE: (tr("wizard.title_profile"), tr("wizard.subtitle_profile")),
            PAGE_PATHS: (tr("wizard.title_paths"), tr("wizard.subtitle_paths")),
            PAGE_CONFIRM: (tr("wizard.title_confirm"), tr("wizard.subtitle_confirm")),
        }

        title, subtitle = titles.get(page_idx, ("", ""))
        self._page_subtitle.setText(subtitle)
        self._step_label.setText(tr(
            "wizard.step_label",
            current=page_idx + 1, total=self._stack.count(),
            title=title))

        # Initialize page-specific content
        if page_idx == PAGE_GAME:
            self._populate_game_list()
        elif page_idx == PAGE_VARIANTS:
            self._populate_variants()
        elif page_idx == PAGE_NAME:
            self._init_name_page()
        elif page_idx == PAGE_CONFIRM:
            self._populate_summary()

        self._update_nav_buttons()

    def _update_nav_buttons(self) -> None:
        """Update navigation button visibility and state."""
        is_first = self._current_page == PAGE_INTRO
        is_last = self._current_page == PAGE_CONFIRM

        self._back_btn.setVisible(not is_first)
        self._next_btn.setVisible(not is_last)
        self._create_btn.setVisible(is_last)

        # Enable/disable next based on page validation
        can_proceed = self._validate_current_page()
        self._next_btn.setEnabled(can_proceed)
        self._create_btn.setEnabled(can_proceed)

    def _validate_current_page(self) -> bool:
        """Validate the current page."""
        if self._current_page == PAGE_GAME:
            return self._game_list.currentIndex().isValid()
        elif self._current_page == PAGE_NAME:
            return self._is_name_valid()
        return True

    def _is_name_valid(self) -> bool:
        """Check if the instance name is valid."""
        name = self._name_edit.text().strip()
        if not name:
            return False
        if self._im is None:
            return True
        existing = {inst["name"] for inst in self._im.list_instances()}
        return name not in existing

    # ── Slots ─────────────────────────────────────────────────────────

    def _on_back(self) -> None:
        """Go to previous page."""
        if self._current_page > PAGE_INTRO:
            # Skip variants page if no variants available
            new_page = self._current_page - 1
            if new_page == PAGE_VARIANTS and not self._has_variants():
                new_page = PAGE_GAME
            self._show_page(new_page)

    def _on_next(self) -> None:
        """Go to next page."""
        if self._current_page < PAGE_CONFIRM:
            # Skip variants page if no variants available
            new_page = self._current_page + 1
            if new_page == PAGE_VARIANTS and not self._has_variants():
                new_page = PAGE_NAME
            self._show_page(new_page)

    def _on_create(self) -> None:
        """Stub: Creates the instance. Backend-Dev fills."""
        if self._im is None or self._pl is None:
            self.accept()
            return

        short = self._selected_game_short_name()
        plugin = self._pl.get_game(short) if short else None
        name = self._name_edit.text().strip()

        if not plugin or not name:
            self.accept()
            return

        # Collect wizard values
        is_portable = self._type_portable.isChecked()
        local_inis = self._local_inis_cb.isChecked()
        local_saves = self._local_saves_cb.isChecked()

        # Custom paths (only if advanced is checked)
        mods_path = None
        downloads_path = None
        overwrite_path = None
        if self._advanced_paths_cb.isChecked():
            if self._mods_path_edit.text().strip():
                mods_path = self._mods_path_edit.text().strip()
            if self._downloads_path_edit.text().strip():
                downloads_path = self._downloads_path_edit.text().strip()
            if self._overwrite_path_edit.text().strip():
                overwrite_path = self._overwrite_path_edit.text().strip()

        try:
            self._im.create_instance(
                plugin,
                name,
                portable=is_portable,
                local_inis=local_inis,
                local_saves=local_saves,
                mods_path=mods_path,
                downloads_path=downloads_path,
                overwrite_path=overwrite_path,
            )
        except Exception as exc:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.critical(
                self,
                tr("error.install_failed_title"),
                tr("wizard.create_error", error=str(exc)),
            )
            return

        # Auto-set as current if first instance
        if len(self._im.list_instances()) == 1:
            self._im.set_current_instance(name)

        # Save skip preference
        if self._skip_intro_cb.isChecked():
            settings = QSettings("AnvilOrganizer", "InstanceWizard")
            settings.setValue("skip_intro", True)

        self.created_instance = name
        self.accept()

    def _on_game_filter_changed(self, text: str) -> None:
        """Filter the game list."""
        self._game_proxy.setFilterFixedString(text)

    def _on_name_changed(self, text: str) -> None:
        """Validate instance name."""
        name = text.strip()

        if not name:
            self._name_warning.hide()
            self._name_path_label.clear()
            self._update_nav_buttons()
            return

        if self._im:
            existing = {inst["name"] for inst in self._im.list_instances()}
            if name in existing:
                self._name_warning.setText(tr("wizard.name_exists", name=name))
                self._name_warning.show()
            else:
                self._name_warning.hide()

            path = self._im.instances_path() / name
            self._name_path_label.setText(tr("wizard.path_preview", path=str(path)))

        self._update_nav_buttons()

    def _on_advanced_paths_toggled(self, checked: bool) -> None:
        """Show/hide advanced path fields and hint."""
        self._paths_form.setVisible(checked)
        self._paths_hint.setVisible(checked)

    def _browse_path(self, line_edit: QLineEdit) -> None:
        """Open folder picker and set path to line edit."""
        folder = QFileDialog.getExistingDirectory(
            self,
            tr("wizard.browse_folder_title"),
            str(Path.home()),
        )
        if folder:
            line_edit.setText(folder)

    # ── Helpers ───────────────────────────────────────────────────────

    def _populate_game_list(self) -> None:
        """Populate the game selection list."""
        self._game_model.clear()
        if self._pl is None or self._im is None:
            return

        existing = {inst.get("game_short_name", "") for inst in self._im.list_instances()}

        for plugin in self._pl.installed_games():
            if plugin.GameShortName in existing:
                continue

            gd = plugin.gameDirectory()
            store = plugin.detectedStore() or ""
            detail = f"{store}  \u2014  {gd}" if gd else store
            beta = " [Beta]" if not getattr(plugin, "Tested", True) else ""
            text = f"{plugin.GameName}{beta}"

            item = QStandardItem(text)
            item.setData(plugin.GameShortName, Qt.ItemDataRole.UserRole)
            item.setData(detail or "\u2014", Qt.ItemDataRole.UserRole + 2)
            item.setIcon(self._game_icon(plugin.GameShortName))
            self._game_model.appendRow(item)

        if self._game_model.rowCount() == 0:
            item = QStandardItem(tr("wizard.no_games"))
            item.setEnabled(False)
            self._game_model.appendRow(item)
        else:
            self._game_list.setCurrentIndex(self._game_proxy.index(0, 0))

    def _populate_variants(self) -> None:
        """Populate game variants."""
        # Clear existing
        while self._variants_container.count():
            child = self._variants_container.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        # Clear button group
        for btn in self._variants_group.buttons():
            self._variants_group.removeButton(btn)

        short = self._selected_game_short_name()
        if not short or short.lower() not in GAME_VARIANTS:
            return

        variants = GAME_VARIANTS[short.lower()]
        for i, variant in enumerate(variants):
            radio = QRadioButton(variant)
            if i == 0:
                radio.setChecked(True)
            self._variants_group.addButton(radio, i)
            self._variants_container.addWidget(radio)

    def _has_variants(self) -> bool:
        """Check if current game has variants."""
        short = self._selected_game_short_name()
        if not short:
            return False
        return short.lower() in GAME_VARIANTS

    def _init_name_page(self) -> None:
        """Initialize the name page with default name."""
        short = self._selected_game_short_name()
        plugin = self._pl.get_game(short) if short and self._pl else None

        if plugin and not self._name_edit.text().strip():
            self._name_edit.setText(plugin.GameName)
            self._on_name_changed(plugin.GameName)

    def _populate_summary(self) -> None:
        """Populate the confirmation summary."""
        short = self._selected_game_short_name()
        plugin = self._pl.get_game(short) if short and self._pl else None
        name = self._name_edit.text().strip()

        if plugin:
            self._sum_game.setText(plugin.GameName)
            self._sum_store.setText(plugin.detectedStore() or tr("wizard.not_detected"))
            gd = plugin.gameDirectory()
            self._sum_game_path.setText(str(gd) if gd else tr("wizard.not_detected"))
        else:
            self._sum_game.setText("\u2014")
            self._sum_store.setText("\u2014")
            self._sum_game_path.setText("\u2014")

        self._sum_name.setText(name)
        self._sum_type.setText(
            tr("wizard.type_global") if self._type_global.isChecked()
            else tr("wizard.type_portable")
        )

        if self._im:
            self._sum_instance_path.setText(str(self._im.instances_path() / name))
        else:
            self._sum_instance_path.setText("\u2014")

    def _selected_game_short_name(self) -> str | None:
        """Return the selected game's short name."""
        idx = self._game_list.currentIndex()
        if not idx.isValid():
            return None
        source_idx = self._game_proxy.mapToSource(idx)
        return source_idx.data(Qt.ItemDataRole.UserRole)

    def _game_icon(self, game_short_name: str) -> QIcon:
        """Return cached game icon or a placeholder."""
        if self._icons:
            pix = self._icons.get_game_icon(game_short_name)
            if pix is not None:
                return QIcon(pix)
        return QIcon(placeholder_game_icon(32))

    # ── Geometry Persistence ──────────────────────────────────────────

    def _restore_geometry(self) -> None:
        """Restore dialog geometry."""
        settings = QSettings("AnvilOrganizer", "InstanceWizard")
        geometry = settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

        # Check skip intro preference
        if settings.value("skip_intro", False, type=bool):
            self._skip_intro = True
            self._show_page(PAGE_TYPE)

    def closeEvent(self, event) -> None:
        """Save geometry on close."""
        settings = QSettings("AnvilOrganizer", "InstanceWizard")
        settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(event)
