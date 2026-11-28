"""Mod-Detail-Dialog — öffnet bei Doppelklick auf Mod in der Mod-Liste."""

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QTabWidget,
    QWidget,
    QLabel,
    QPushButton,
)
from PySide6.QtCore import Qt, QTimer

from anvil.core.translator import tr
from anvil.widgets.flow_layout import FlowLayout
from anvil.dialogs._mod_detail_dialog.nexus import _build_nexus_tab
from anvil.dialogs._mod_detail_dialog.images import _build_images_tab
from anvil.dialogs._mod_detail_dialog.textfiles import _build_textfiles_tab
from anvil.dialogs._mod_detail_dialog.ini import _build_ini_tab
from anvil.dialogs._mod_detail_dialog.esps import _build_optional_esps_tab
from anvil.dialogs._mod_detail_dialog.filetree import _build_filetree_tab
from anvil.dialogs._mod_detail_dialog.presets import _build_presets_tab, mod_has_presets
from anvil.dialogs._mod_detail_dialog.conflicts import _build_conflicts_tab
from anvil.dialogs._mod_detail_dialog.categories import _build_categories_tab


class ModDetailDialog(QDialog):
    # Custom result codes for navigation
    RESULT_PREV = 100
    RESULT_NEXT = 101

    def __init__(self, parent=None, mod_name="", mod_path="",
                 all_mods=None, game_plugin=None,
                 category_manager=None, mod_entry=None,
                 installed_nexus_ids=None, requirements_cache=None,
                 mod_index=None, archive_hashes=None):
        super().__init__(parent)
        self._all_mods = all_mods or []
        # mod_name ist der Ordnername; im Titel steht der Anzeigename
        title = getattr(mod_entry, "display_name", "") or mod_name
        self.setWindowTitle(title or tr("dialog.mod_details"))
        self.setMinimumSize(1280, 720)
        self.resize(1300, 750)
        # Vorlage-Modal: rahmenlos, eigene Titelleiste; erbt App-QSS
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)

        outer = QVBoxLayout(self)
        outer.setSpacing(0)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QWidget()
        frame.setObjectName("modalFrame")
        frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(frame)
        shell = QVBoxLayout(frame)
        shell.setSpacing(0)
        shell.setContentsMargins(1, 1, 1, 1)

        title_bar = QWidget()
        title_bar.setObjectName("instTitleBar")
        title_bar.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True)
        title_bar.setFixedHeight(52)
        tb = QHBoxLayout(title_bar)
        tb.setContentsMargins(16, 0, 16, 0)
        tb.setSpacing(10)
        t_lbl = QLabel(title or tr("dialog.mod_details"))
        t_lbl.setObjectName("instTitleLabel")
        tb.addWidget(t_lbl)
        version = getattr(mod_entry, "version", "") if mod_entry else ""
        if version:
            v_badge = QLabel(f"v{version}" if version[:1].isdigit()
                             else version)
            v_badge.setObjectName("modVersionBadge")
            tb.addWidget(v_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        tb.addStretch()
        x_btn = QPushButton("✕")
        x_btn.setObjectName("instCloseBtn")
        x_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        x_btn.clicked.connect(self.accept)
        tb.addWidget(x_btn)
        shell.addWidget(title_bar)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setSpacing(0)
        layout.setContentsMargins(20, 12, 20, 12)

        self.tab_widget = QTabWidget()

        # Tab 0: Textdateien
        self.tab_widget.addTab(_build_textfiles_tab(mod_path), tr("mod_detail.tab_textfiles"))
        # Tab 1: INI Dateien
        self.tab_widget.addTab(_build_ini_tab(mod_path), tr("mod_detail.tab_ini"))

        # Tab 2: Bilder
        self.tab_widget.addTab(_build_images_tab(mod_path), tr("mod_detail.tab_images"))

        # Tab 3: Optionale ESPs
        self.tab_widget.addTab(_build_optional_esps_tab(mod_path), tr("mod_detail.tab_optional_esps"))

        # Tab 4: Konflikte
        self.tab_widget.addTab(
            _build_conflicts_tab(
                mod_name, all_mods, game_plugin,
                mod_index=mod_index, archive_hashes=archive_hashes,
            ),
            tr("mod_detail.tab_conflicts"),
        )

        # Tab 5: Kategorien
        self._categories_page = _build_categories_tab(category_manager, mod_entry, mod_path)
        self.tab_widget.addTab(self._categories_page, tr("mod_detail.tab_categories"))

        # Layout-Update wenn Kategorien-Tab sichtbar wird
        self.tab_widget.currentChanged.connect(self._on_tab_changed)

        # Tab 6: Nexus Info
        self.tab_widget.addTab(_build_nexus_tab(mod_path), tr("mod_detail.tab_nexus"))

        # Voraussetzungen eines Charakter-Presets. Nur bei Presets sichtbar --
        # bei jeder anderen Mod waere der Reiter leer.
        if mod_has_presets(mod_path, game_plugin):
            self.tab_widget.addTab(
                _build_presets_tab(
                    mod_path, game_plugin, installed_nexus_ids or {},
                    requirements_cache,
                ),
                tr("mod_detail.tab_preset_reqs"),
            )

        # Tab 7: Verzeichnisbaum
        self.tab_widget.addTab(_build_filetree_tab(mod_path), tr("mod_detail.tab_filetree"))

        tab_bar = self.tab_widget.tabBar()
        tab_bar.setExpanding(False)
        tab_bar.setParent(None)

        tab_bar_container = QHBoxLayout()
        tab_bar_container.addWidget(tab_bar)
        tab_bar_container.addStretch(1)
        tab_bar_container.setContentsMargins(0, 0, 0, 0)
        tab_bar_container.setSpacing(0)

        layout.addLayout(tab_bar_container)
        layout.addSpacing(8)
        layout.addWidget(self.tab_widget)

        # Unten: Zurück/Weiter links, Schliessen rechts
        btn_back = QPushButton(tr("button.back"))
        btn_back.clicked.connect(lambda checked=False: self.done(self.RESULT_PREV))
        btn_next = QPushButton(tr("button.next"))
        btn_next.clicked.connect(lambda checked=False: self.done(self.RESULT_NEXT))
        btn_close = QPushButton(tr("button.close"))
        btn_close.clicked.connect(self.accept)

        shell.addWidget(body, 1)
        footer = QWidget()
        footer.setObjectName("instFooter")
        footer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        footer.setFixedHeight(60)
        fr = QHBoxLayout(footer)
        fr.setContentsMargins(16, 0, 16, 0)
        fr.setSpacing(8)
        btn_back.setObjectName("setCancelBtn")
        btn_next.setObjectName("setCancelBtn")
        btn_close.setObjectName("setOkBtn")
        for b in (btn_back, btn_next, btn_close):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        fr.addWidget(btn_back)
        fr.addWidget(btn_next)
        fr.addStretch()
        fr.addWidget(btn_close)
        shell.addWidget(footer)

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

    def _on_tab_changed(self, index: int):
        """Layout-Update wenn Kategorien-Tab sichtbar wird."""
        current_widget = self.tab_widget.widget(index)
        if current_widget is self._categories_page:
            # Tab ist jetzt sichtbar - Layout mit echter Breite aktualisieren
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self._refresh_categories_layout)

    def _refresh_categories_layout(self):
        """Aktualisiert das FlowLayout der Kategorien-Chips."""
        page = self._categories_page
        if not hasattr(page, '_scroll'):
            return

        scroll = page._scroll
        chip_container = page._chip_container
        chip_layout = page._chip_layout
        chips = page._chips

        width = scroll.viewport().width()
        if width > 100:
            # Chips sichtbar machen für heightForWidth()
            for chip in chips.values():
                chip.show()
            container_width = width - 20
            chip_container.setMinimumWidth(container_width)
            # Höhe mit heightForWidth() berechnen und setzen
            height = chip_layout.heightForWidth(container_width)
            chip_container.setMinimumHeight(height)
            chip_layout.invalidate()
            chip_layout.activate()
            chip_container.updateGeometry()
            chip_container.repaint()
            scroll.updateGeometry()
