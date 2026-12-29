"""Mod-Fenster: Übersicht mit Übersetzung, Konflikten und allen Angaben zur Mod."""

from __future__ import annotations

from datetime import datetime
from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from anvil.core.subprocess_env import host_open_path, host_open_url
from anvil.core.translator import tr
from anvil.dialogs._mod_detail_dialog.conflicts_page import ModConflicts
from anvil.dialogs._mod_detail_dialog.files_page import file_count
from anvil.dialogs._mod_detail_dialog.head import set_tone
from anvil.dialogs._mod_detail_dialog.scan import ModFiles, format_date, format_size
from anvil.styles.dark_theme import theme_color


def _card(title: str) -> tuple[QFrame, QVBoxLayout, QLabel]:
    karte = QFrame()
    karte.setObjectName("modWinCard")
    lay = QVBoxLayout(karte)
    lay.setContentsMargins(18, 14, 18, 16)
    lay.setSpacing(8)
    oben = QHBoxLayout()
    kopf = QLabel(title)
    kopf.setObjectName("modWinCardTitle")
    oben.addWidget(kopf)
    oben.addStretch(1)
    stand = QLabel()
    stand.setObjectName("modWinState")
    oben.addWidget(stand)
    lay.addLayout(oben)
    return karte, lay, stand


def _button(text: str) -> QPushButton:
    knopf = QPushButton(text)
    knopf.setObjectName("modWinBtn")
    knopf.setAutoDefault(False)
    knopf.setCursor(Qt.CursorShape.PointingHandCursor)
    return knopf


def _date(value: str) -> str:
    """meta.ini: Unix-Sekunden oder ISO; Unbekanntes bleibt, wie es ist."""
    if value.isdigit():
        return format_date(int(value)) if int(value) else ""
    try:
        return format_date(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()) if value else ""
    except (ValueError, OverflowError, OSError):
        return value


def info_rows(meta: dict[str, str], files: ModFiles, page_url: str = "") -> list[tuple[str, str]]:
    klein = {k.lower(): v.strip() for k, v in meta.items() if isinstance(v, str)}

    def w(*namen):
        return next((klein[n] for n in namen if klein.get(n)), "")

    def zahl(*namen):
        wert = w(*namen)
        return "" if wert == "0" else wert

    return [(tr("mod_window." + k), v) for k, v in (
        ("name_nexus", w("nexusname", "name")),
        ("mod_id", zahl("modid")),
        ("url", w("nexusurl", "url") or page_url),
        ("author", w("nexusauthor", "author")),
        ("own_version", w("version")),
        ("newest_version", w("newestversion")),
        ("game", w("gamename")),
        ("category_nexus", zahl("nexuscategory")),
        ("nexus_changed", _date(w("nexusupdated"))),
        ("last_query", _date(w("lastnexusquery", "lastupdatecheck"))),
        ("installed", _date(w("installdate"))),
        ("size", f"{format_size(files.size)}, {file_count(len(files.files))}" if files.files else ""),
    ) if v]


class OverviewPage(QWidget):
    show_conflicts = Signal()
    open_nexus = Signal()
    check_update = Signal()

    def __init__(self, meta: dict[str, str], files: ModFiles, conflicts: ModConflicts,
                 translations: QWidget | None = None, can_check: bool = False,
                 page_url: str = "", parent=None):
        super().__init__(parent)
        reihe = QHBoxLayout(self)
        reihe.setContentsMargins(0, 0, 0, 0)
        reihe.setSpacing(14)
        links = QVBoxLayout()
        links.setSpacing(14)
        self._translation_area = None
        if translations is not None:
            karte, lay, _stand = _card(tr("translation.tab"))
            lay.addWidget(translations)
            # Viele Übersetzungen dürfen das Fenster nicht sprengen
            rahmen = QScrollArea()
            rahmen.setObjectName("modWinScroll")
            rahmen.setFrameShape(QFrame.Shape.NoFrame)
            rahmen.setWidgetResizable(True)
            rahmen.setWidget(karte)
            self._translation_area, self._translation_card = rahmen, karte
            links.addWidget(rahmen)
        links.addWidget(self._conflicts(conflicts))
        klein = {k.lower(): v for k, v in meta.items()}
        text = klein.get("nexussummary") or klein.get("description") or klein.get("nexusdescription") or ""
        if text.strip():
            karte, lay, _stand = _card(tr("mod_window.description"))
            feld = QPlainTextEdit(text)
            feld.setObjectName("modWinText")
            feld.setReadOnly(True)
            lay.addWidget(feld, 1)
            links.addWidget(karte, 3)
        else:
            links.addStretch(1)
        reihe.addLayout(links, 5)

        karte, self._about, self.update_state = _card(tr("mod_window.about"))
        self._rows = QVBoxLayout()
        self._rows.setSpacing(0)
        self._about.addLayout(self._rows)
        self._about.addStretch(1)
        self.set_info(info_rows(meta, files, page_url))
        knoepfe = QHBoxLayout()
        knoepfe.setSpacing(8)
        nexus_id = str(klein.get("modid", "") or "0")
        hat_nexus = nexus_id.isdigit() and int(nexus_id) > 0
        if page_url.startswith("https://"):
            seite = _button(tr("mod_window.open_nexus"))
            seite.clicked.connect(lambda _c=False: self.open_nexus.emit())
            knoepfe.addWidget(seite)
        self.check = _button(tr("mod_window.check_update"))
        self.check.clicked.connect(lambda _c=False: self.check_update.emit())
        self.check.setVisible(hat_nexus and can_check)
        knoepfe.addWidget(self.check)
        ordner = _button(tr("mod_window.mod_folder"))
        ordner.setEnabled(bool(files.files))
        ordner.clicked.connect(lambda _c=False: host_open_path(files.root))
        knoepfe.addWidget(ordner)
        knoepfe.addStretch(1)
        self._about.addLayout(knoepfe)
        reihe.addWidget(karte, 4)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._translation_area is not None:
            # Erst sichtbar gelten die Schriftgrößen des Themes
            self._translation_area.setFixedHeight(min(260, self._translation_card.sizeHint().height()))

    def set_info(self, rows: list[tuple[str, str]]) -> None:
        while self._rows.count():
            alt = self._rows.takeAt(0).widget()
            alt.hide()
            alt.deleteLater()
        for name, wert in rows:
            zeile = QFrame()
            zeile.setObjectName("modWinInfoRow")
            lay = QHBoxLayout(zeile)
            lay.setContentsMargins(0, 6, 0, 6)
            lay.setSpacing(16)
            links = QLabel(name)
            links.setObjectName("modWinDim")
            rechts = QLabel(wert)
            rechts.setObjectName("modWinValue")
            rechts.setTextFormat(Qt.TextFormat.PlainText)
            ziel = Qt.TextInteractionFlag.TextSelectableByMouse
            if wert.startswith(("https://", "http://")):
                adresse = escape(wert)
                rechts.setTextFormat(Qt.TextFormat.RichText)
                rechts.setText(f'<a href="{adresse}" style="color:{theme_color("accent")}">{adresse}</a>')
                rechts.linkActivated.connect(lambda u: host_open_url(u, self))
                ziel |= Qt.TextInteractionFlag.LinksAccessibleByMouse
            rechts.setWordWrap(True)
            rechts.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            rechts.setTextInteractionFlags(ziel)
            lay.addWidget(links)
            lay.addWidget(rechts, 1)
            self._rows.addWidget(zeile)

    def set_check(self, text: str, tone: str, running: bool = False) -> None:
        self.check.setEnabled(not running)
        set_tone(self.update_state, tone)
        self.update_state.setText(text)

    def _conflicts(self, c: ModConflicts) -> QFrame:
        karte, lay, stand = _card(tr("mod_detail.tab_conflicts"))
        if not c.available:
            kurz, ton, lang = "", "", tr("mod_detail.conflict_detection_unavailable")
        elif not c.total:
            kurz, ton, lang = "✔ " + tr("mod_window.none"), "ok", tr("mod_window.conflicts_none")
        elif not c.unwanted:
            kurz, ton, lang = "✔ " + tr("mod_window.wanted"), "ok", tr("mod_window.conflicts_wanted", count=c.total)
        else:
            kurz, ton = "⚠ " + str(c.unwanted), "warn"
            lang = tr("mod_window.conflicts_text", wins=len(c.wins), losses=len(c.losses), archives=len(c.archives))
        set_tone(stand, ton)
        stand.setText(kurz)
        self.conflict_state = stand
        reihe = QHBoxLayout()
        text = QLabel(lang)
        text.setObjectName("modWinDim")
        text.setWordWrap(True)
        reihe.addWidget(text, 1)
        if c.total:
            ansehen = _button(tr("mod_window.view"))
            ansehen.clicked.connect(lambda _c=False: self.show_conflicts.emit())
            reihe.addWidget(ansehen)
        lay.addLayout(reihe)
        return karte
