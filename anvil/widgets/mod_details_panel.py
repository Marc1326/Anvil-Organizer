"""Mod-Details rechts neben der Mod-Liste.

Zeigt die angeklickte Mod mit den Reitern des Mod-Detail-Dialogs. Die
Reiter-Inhalte kommen aus denselben Bausteinen wie im Dialog und werden
erst gebaut, wenn der Reiter sichtbar wird — ein Klick durch die Liste
liest so nicht jedes Mal alle Dateien der Mod.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QLabel, QSizePolicy, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from anvil.core.translator import tr
from anvil.dialogs.mod_detail_dialog import (
    _build_conflicts_tab,
    _build_filetree_tab,
    _build_nexus_tab,
    _build_presets_tab,
)
from anvil.widgets.mod_details_cet import build_cet_block, collect
from anvil.widgets.panel_box import PanelBox

DETAILS_MIN_WIDTH = 260

def _is_cyberpunk(game_plugin) -> bool:
    return "cyberpunk" in (getattr(game_plugin, "GameShortName", "") or "").lower()


def _build_overview(args: dict) -> QWidget:
    return _build_nexus_tab(args["mod_path"])


def _has_cet(args: dict) -> bool:
    """Liest die Textdateien einmal und merkt sie für den Reiter."""
    if not _is_cyberpunk(args.get("game_plugin")):
        return False
    args["cet_data"] = collect(args["mod_path"])
    return bool(args["cet_data"][0])


def _build_cet(args: dict) -> QWidget:
    """CET-Codes aus den Textdateien (nur Cyberpunk, eigener Reiter)."""
    seite = QWidget()
    lay = QVBoxLayout(seite)
    lay.setContentsMargins(0, 0, 0, 0)
    if _is_cyberpunk(args.get("game_plugin")):
        block = build_cet_block(args["mod_path"], args.get("cet_data"))
        if block is not None:
            lay.addWidget(block)
    lay.addStretch(1)
    return seite


# Schlüssel, Reitertitel, Baustein. args = Daten der Mod (siehe show_mod).
# Nur diese Reiter -- alles andere bleibt im Detail-Dialog (Doppelklick).
_TABS: tuple[tuple[str, str, Callable[[dict], QWidget]], ...] = (
    ("overview", "mod_details.tab_overview", _build_overview),
    ("cet", "mod_details.tab_cet", _build_cet),
    ("files", "mod_details.tab_files",
     lambda a: _build_filetree_tab(a["mod_path"])),
    ("requirements", "mod_details.tab_requirements",
     lambda a: _build_presets_tab(
         a["mod_path"], a["game_plugin"], a["installed_nexus_ids"] or {},
         a["requirements_cache"])),
    ("conflicts", "mod_detail.tab_conflicts",
     lambda a: _build_conflicts_tab(
         a["mod_name"], a["all_mods"], a["game_plugin"],
         mod_index=a["mod_index"], archive_hashes=a["archive_hashes"])),
)


_MAX_HOEHE = 280


class _PictureLabel(QLabel):
    """Vorschaubild in Kastenbreite, hoechstens 16:9 hoch; Klick meldet sich."""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("modDetailsPicture")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bild = QPixmap()
        self._breite = -1

    def set_source(self, pixmap: QPixmap | None) -> None:
        self._bild = pixmap if pixmap is not None else QPixmap()
        self._breite = -1
        self.setVisible(not self._bild.isNull())
        self._skalieren()

    def has_picture(self) -> bool:
        return not self._bild.isNull()

    def _skalieren(self) -> None:
        if self._bild.isNull():
            self.clear()
            return
        breite = max(1, self.width())
        self._breite = breite
        # Hoechstens 16:9 und nie hoeher als _MAX_HOEHE -- sonst druecken
        # breite Kaesten die Reiter zusammen
        hoehe = max(1, min(round(breite * 9 / 16), _MAX_HOEHE,
                           round(breite * self._bild.height() / max(1, self._bild.width()))))
        self.setFixedHeight(hoehe)
        self.setPixmap(self._bild.scaled(
            breite, hoehe, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._bild.isNull() and self.width() != self._breite:
            self._skalieren()

    def mouseReleaseEvent(self, event) -> None:
        if (event.button() == Qt.MouseButton.LeftButton and self.has_picture()
                and self.rect().contains(event.position().toPoint())):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class ModDetailsPanel(PanelBox):
    """Kasten „Mod-Details“: Kopf mit Name/Version, darunter die Reiter."""

    def __init__(self, parent=None):
        super().__init__(tr("mod_details.title"), name="details", parent=parent)
        self.setMinimumWidth(DETAILS_MIN_WIDTH)
        self._provider: Callable[[str], dict | None] | None = None
        self._folder: str | None = None
        self._args: dict | None = None
        self._built: set[int] = set()

        self._name = QLabel("")
        self._name.setObjectName("modDetailsName")
        self._name.setWordWrap(True)
        self._name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.body.addWidget(self._name)
        self._meta = QLabel("")
        self._meta.setObjectName("modDetailsMeta")
        self._meta.setWordWrap(True)
        self._meta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.body.addWidget(self._meta)
        # Vorschaubild von Nexus -- setzt das Hauptfenster (set_picture)
        self._picture = _PictureLabel()
        self._picture.setToolTip(tr("mod_details.picture_tooltip"))
        self._picture.hide()
        self.body.addWidget(self._picture)

        self._tabs = QTabWidget()
        self._tabs.setObjectName("modDetailsTabs")
        bar = self._tabs.tabBar()
        bar.setExpanding(False)
        bar.setUsesScrollButtons(True)
        bar.setElideMode(Qt.TextElideMode.ElideNone)
        self._pages: list[QWidget] = []
        for _key, title_key, _builder in _TABS:
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(0, 0, 0, 0)
            self._pages.append(page)
            self._tabs.addTab(page, tr(title_key))
        self._tabs.currentChanged.connect(self._ensure_built)
        # Die Pfeile schieben die Leiste nur so weit, bis der halb verdeckte
        # Reiter ganz zu sehen ist -- oft wenige Pixel, das wirkt wie tot.
        # Deshalb wechseln sie zusaetzlich den Reiter.
        for knopf, schritt in (("ScrollLeftButton", -1), ("ScrollRightButton", 1)):
            pfeil = bar.findChild(QToolButton, knopf)
            if pfeil is not None:
                pfeil.clicked.connect(lambda _c=False, s=schritt: self._step_tab(s))
        self.body.addWidget(self._tabs, 1)

        self._empty = QLabel(tr("mod_details.none"))
        self._empty.setObjectName("modDetailsEmpty")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setWordWrap(True)
        self.body.addWidget(self._empty, 1)
        self.show_mod(None)

    def _step_tab(self, schritt: int) -> None:
        """Zum naechsten sichtbaren Reiter in Richtung *schritt* (±1)."""
        i = self._tabs.currentIndex() + schritt
        while 0 <= i < self._tabs.count():
            if self._tabs.isTabVisible(i):
                self._tabs.setCurrentIndex(i)
                return
            i += schritt

    def set_provider(self, provider: Callable[[str], dict | None]) -> None:
        """provider(ordnername) liefert die Daten der Mod oder None."""
        self._provider = provider

    def current_folder(self) -> str | None:
        return self._folder

    @property
    def picture_clicked(self):
        return self._picture.clicked

    def set_picture(self, path: str | None) -> None:
        """Vorschaubild der gezeigten Mod; None oder unlesbar = kein Bild."""
        pix = QPixmap(path) if path else QPixmap()
        self._picture.set_source(pix if self._folder and not pix.isNull() else None)

    def has_picture(self) -> bool:
        return self._picture.has_picture()

    def tab_index(self, key: str) -> int:
        return next(i for i, (k, _t, _b) in enumerate(_TABS) if k == key)

    def show_mod(self, folder: str | None) -> None:
        """Die Mod *folder* zeigen; None oder unbekannt = leer."""
        args = None
        if folder and self._provider is not None:
            args = self._provider(folder)
        self._folder = folder if args else None
        self._args = args
        self._built.clear()
        self._picture.set_source(None)
        for page in self._pages:
            lay = page.layout()
            while lay.count():
                item = lay.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.setParent(None)
                    w.deleteLater()

        has_mod = args is not None
        self._tabs.setVisible(has_mod)
        self._name.setVisible(has_mod)
        self._meta.setVisible(has_mod)
        self._empty.setVisible(not has_mod)
        if not has_mod:
            self._name.setText("")
            self._meta.setText("")
            return

        # Reiter „CET-Codes“ nur, wenn die Mod welche mitbringt
        cet = self.tab_index("cet")
        sichtbar = _has_cet(args)
        if not sichtbar and self._tabs.currentIndex() == cet:
            # vorher selbst auf die Übersicht -- sonst baut Qt erst „Dateien“
            self._tabs.setCurrentIndex(self.tab_index("overview"))
        self._tabs.setTabVisible(cet, sichtbar)
        entry = args.get("mod_entry")
        self._name.setText(getattr(entry, "display_name", "") or args["mod_name"])
        self._meta.setText(self._meta_text(entry))
        self._ensure_built(self._tabs.currentIndex())

    @staticmethod
    def _meta_text(entry) -> str:
        if entry is None:
            return ""
        parts = []
        version = getattr(entry, "version", "")
        if version:
            parts.append(f"v{version}" if version[:1].isdigit() else version)
        nexus_id = getattr(entry, "nexus_id", 0)
        if nexus_id:
            parts.append(tr("mod_details.nexus_id", id=nexus_id))
        author = getattr(entry, "author", "")
        if author:
            parts.append(author)
        return " · ".join(parts)

    def _ensure_built(self, index: int) -> None:
        if self._args is None or index < 0 or index in self._built:
            return
        self._built.add(index)
        page = _TABS[index][2](self._args)
        self._pages[index].layout().addWidget(page)

    def built_tabs(self) -> set[str]:
        """Welche Reiter schon Inhalt haben (für Tests)."""
        return {_TABS[i][0] for i in self._built}
