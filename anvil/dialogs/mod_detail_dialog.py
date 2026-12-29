"""Mod-Fenster — öffnet bei Doppelklick auf eine Mod in der Mod-Liste."""

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from anvil.core.mod_metadata import read_meta_ini
from anvil.core.translator import tr
from anvil.dialogs._mod_detail_dialog.categories import (
    _build_categories_tab,
    refresh_categories_layout,
)
from anvil.dialogs._mod_detail_dialog.conflicts import _build_conflicts_tab  # noqa: F401 -- Kasten Mod-Details
from anvil.dialogs._mod_detail_dialog.conflicts_page import ConflictsPage, ModConflicts
from anvil.dialogs._mod_detail_dialog.esps import _build_optional_esps_tab
from anvil.dialogs._mod_detail_dialog.files_page import FilesPage
from anvil.dialogs._mod_detail_dialog.filetree import _build_filetree_tab  # noqa: F401 -- Kasten Mod-Details
from anvil.dialogs._mod_detail_dialog.head import ModHead, TabRow
from anvil.dialogs._mod_detail_dialog.images import ImagesPage
from anvil.dialogs._mod_detail_dialog.nexus import _build_nexus_tab  # noqa: F401 -- Kasten Mod-Details
from anvil.dialogs._mod_detail_dialog.overview import OverviewPage, info_rows
from anvil.dialogs._mod_detail_dialog.presets import _build_presets_tab, mod_has_presets
from anvil.dialogs._mod_detail_dialog.scan import scan_mod
from anvil.dialogs._mod_detail_dialog.texts import TextPage


def _has_plugins(game_plugin) -> bool:
    """Nur Spiele mit plugins.txt kennen ESPs."""
    frage = getattr(game_plugin, "has_plugins_txt", None)
    return bool(frage and frage())


class ModDetailDialog(QDialog):
    # Custom result codes for navigation
    RESULT_PREV = 100
    RESULT_NEXT = 101

    open_nexus = Signal()
    check_update = Signal()

    def __init__(self, parent=None, mod_name="", mod_path="",
                 all_mods=None, game_plugin=None,
                 category_manager=None, mod_entry=None,
                 installed_nexus_ids=None, requirements_cache=None,
                 mod_index=None, archive_hashes=None, extra_tabs=None,
                 wanted_mods=(), get_entry=None, can_check=False, page_url=""):
        super().__init__(parent)
        self.setObjectName("modWindow")
        self._mod_path = mod_path
        self._page_url = page_url
        # mod_name ist der Ordnername; im Titel steht der Anzeigename
        title = getattr(mod_entry, "display_name", "") or mod_name or tr("dialog.mod_details")
        self.setWindowTitle(title)
        self.setMinimumSize(1280, 720)
        self.resize(1300, 750)
        # Vorlage-Modal: rahmenlos, eigene Titelleiste; erbt App-QSS
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)

        self._files = scan_mod(mod_path)
        self._meta = read_meta_ini(Path(mod_path)) if mod_path and Path(mod_path).is_dir() else {}
        conflicts = ModConflicts.of(mod_name, all_mods, game_plugin, mod_index, archive_hashes, wanted_mods)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QWidget()
        frame.setObjectName("modalFrame")
        frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(frame)
        shell = QVBoxLayout(frame)
        shell.setSpacing(0)
        shell.setContentsMargins(1, 1, 1, 1)

        self.head = ModHead(title, getattr(mod_entry, "version", "") or "")
        self.head.close_clicked.connect(self.accept)
        shell.addWidget(self.head)
        self.tabs = TabRow()
        shell.addWidget(self.tabs)
        body = QWidget()
        rand = QVBoxLayout(body)
        rand.setContentsMargins(20, 16, 20, 16)
        self._stack = QStackedWidget()
        rand.addWidget(self._stack)
        shell.addWidget(body, 1)
        shell.addWidget(self._footer())

        # Reiter bauen ihren Inhalt erst beim ersten Anklicken
        self._builders = {}
        self.pages: dict[str, QWidget] = {}
        files = self._files
        uebersetzung = next((seite for seite, _titel in extra_tabs or ()), None)
        self._add("overview", tr("mod_window.tab_overview"), None, lambda: self._overview(
            conflicts, uebersetzung, can_check))
        self._add("conflicts", tr("mod_detail.tab_conflicts"), conflicts.total,
                  lambda: ConflictsPage(conflicts, game_plugin))
        self._add("texts", tr("mod_detail.tab_textfiles"), len(files.texts),
                  lambda: TextPage(mod_path, files.texts, tr("mod_window.no_texts")))
        self._add("inis", tr("mod_detail.tab_ini"), len(files.inis),
                  lambda: TextPage(mod_path, files.inis, tr("mod_window.no_inis")))
        self._add("images", tr("mod_detail.tab_images"), len(files.images),
                  lambda: ImagesPage(mod_path, files.images))
        if _has_plugins(game_plugin):
            self._add("esps", tr("mod_detail.tab_optional_esps"), None,
                      lambda: _build_optional_esps_tab(mod_path))
        self._add("categories", tr("mod_detail.tab_categories"), None,
                  lambda: _build_categories_tab(category_manager, mod_entry, mod_path, get_entry))
        # Voraussetzungen eines Charakter-Presets. Nur bei Presets sichtbar --
        # bei jeder anderen Mod waere der Reiter leer.
        if mod_has_presets(mod_path, game_plugin):
            self._add("presets", tr("mod_detail.tab_preset_reqs"), None, lambda: _build_presets_tab(
                mod_path, game_plugin, installed_nexus_ids or {}, requirements_cache))
        self._add("files", tr("mod_window.tab_files"), len(files.files), lambda: FilesPage(files))
        self.tabs.selected.connect(self._open)
        self._show_version(mod_entry)
        self.tabs.select("overview")

    def _footer(self) -> QWidget:
        footer = QWidget()
        footer.setObjectName("instFooter")
        footer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        footer.setFixedHeight(60)
        reihe = QHBoxLayout(footer)
        reihe.setContentsMargins(20, 0, 20, 0)
        reihe.setSpacing(8)
        for text, name, ziel in (
                ("‹ " + tr("mod_window.prev"), "modWinBtn", lambda _c=False: self.done(self.RESULT_PREV)),
                (tr("mod_window.next") + " ›", "modWinBtn", lambda _c=False: self.done(self.RESULT_NEXT)),
                (tr("button.close"), "modWinMainBtn", lambda _c=False: self.accept())):
            knopf = QPushButton(text)
            knopf.setObjectName(name)
            knopf.setAutoDefault(False)
            knopf.setCursor(Qt.CursorShape.PointingHandCursor)
            knopf.clicked.connect(ziel)
            if name == "modWinMainBtn":
                reihe.addStretch(1)
            reihe.addWidget(knopf)
        return footer

    def _add(self, key: str, text: str, count: int | None, builder) -> None:
        self._builders[key] = builder
        self.tabs.add(key, text, count)

    def _open(self, key: str) -> None:
        if key not in self.pages:
            self.pages[key] = self._builders[key]()
            self._stack.addWidget(self.pages[key])
        self._stack.setCurrentWidget(self.pages[key])
        if key == "categories":
            # Erst sichtbar kennt das Layout seine echte Breite
            QTimer.singleShot(0, self, lambda: refresh_categories_layout(self.pages[key]))

    def _overview(self, conflicts, translations, can_check) -> OverviewPage:
        seite = OverviewPage(self._meta, self._files, conflicts, translations, can_check,
                             self._page_url)
        seite.show_conflicts.connect(lambda: self.tabs.select("conflicts"))
        seite.open_nexus.connect(self.open_nexus)
        seite.check_update.connect(self.check_update)
        return seite

    def set_picture(self, path: str | None) -> None:
        self.head.set_picture(path)

    def _show_version(self, entry) -> None:
        from anvil.models.mod_list_model import mod_entry_to_row
        self.head.set_version(getattr(entry, "version", "") or "")
        newest = (getattr(entry, "newest_version", "") or "").strip()
        self.head.set_state("", "")
        if not newest or not getattr(entry, "last_update_check", 0):
            return
        if mod_entry_to_row(entry).update_info:
            self.head.set_state("⬆ " + tr("mod_window.update_to", version=newest), "warn")
        elif (entry.version or "").strip() and newest != (getattr(entry, "ignored_version", "") or "").strip():
            # Übersprungene Version oder unbekannte eigene: nichts behaupten
            self.head.set_state("✔ " + tr("mod_window.newest"), "ok")

    def update_running(self) -> None:
        self.pages["overview"].set_check(tr("mod_window.checking"), "", running=True)

    def update_done(self, entry, ok: bool = True) -> None:
        """Ergebnis der Suche nach einem Update; entry = der neue Eintrag der Mod."""
        seite = self.pages["overview"]
        seite.set_check("" if ok else tr("mod_window.check_failed"), "warn")
        if ok and entry is not None:
            self._show_version(entry)
            self._meta = read_meta_ini(Path(self._mod_path))
            seite.set_info(info_rows(self._meta, self._files, self._page_url))
            # Übersprungene oder fehlende Version: kein Urteil, aber die Suche ist fertig
            seite.set_check(self.head.state.text() or tr("mod_window.checked"), self.head.state.property("tone"))

    def done(self, result: int) -> None:
        """Alle Wege hinaus kommen hier vorbei: erst nach ungespeichertem Text fragen."""
        for key in ("texts", "inis"):
            seite = self.pages.get(key)
            if seite is not None and seite.is_modified():
                self.tabs.select(key)
                if not seite.may_leave():
                    return
        super().done(result)
        # Sonst bleibt jedes angesehene Fenster samt Bildern am Hauptfenster hängen
        self.deleteLater()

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
