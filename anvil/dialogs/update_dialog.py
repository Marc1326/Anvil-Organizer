"""Vor einem Update: alte und neue Version, Spielversion, Änderungen."""

from __future__ import annotations

import re
from html import escape, unescape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout

from anvil.core.subprocess_env import host_open_url
from anvil.core.translator import tr
from anvil.dialogs.profile_groups_dialog import _button, _FittingDialog
from anvil.widgets.profile_group_cards import section

_LOG_MAX = 260


def _label(text: str, name: str, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setTextFormat(Qt.TextFormat.PlainText)
    lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def _card(title: str, value: str, new: bool = False) -> QFrame:
    box = QFrame()
    box.setObjectName("fwUpdCard")
    box.setProperty("new", new)
    lay = QVBoxLayout(box)
    lay.setContentsMargins(16, 11, 16, 12)
    lay.setSpacing(2)
    lay.addWidget(_label(title, "choiceText"))
    wert = _label(value, "fwUpdValue")
    wert.setProperty("new", new)
    wert.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    lay.addWidget(wert)
    return box


def _plain(text: str) -> str:
    """Nexus schickt mal Klartext, mal &amp; und <br>."""
    return escape(unescape(re.sub(r"\s*<br\s*/?>\s*", "\n", text, flags=re.I)).strip())


def changelog_html(lines: list[str], newest: str) -> str:
    """Punkte als Liste; die Version steht nur dabei, wenn es mehrere sind."""
    versionen = [z for z in lines if not z.startswith(" ")]
    allein = versionen == [newest]
    out, punkte = [], []

    def leeren() -> None:
        if punkte:
            out.append('<ul style="margin:0 0 0 18px; -qt-list-indent:0;">'
                       + "".join(f'<li style="margin-bottom:5px;">{p}</li>' for p in punkte) + "</ul>")
            punkte.clear()

    for zeile in lines:
        text = zeile.strip()
        if text.startswith("•"):
            punkte.append(_plain(text[1:].strip()).replace("\n", "<br>"))
            continue
        leeren()
        if not allein or zeile.startswith(" "):
            out.append(f'<p style="margin:4px 0;"><b>{escape(text)}</b></p>')
    leeren()
    return "".join(out)


class UpdateDialog(_FittingDialog):
    """Fragt, bevor eine Mod oder ein Framework ersetzt wird.

    ``changelog=None``: Der Text wird noch geladen und kommt mit ``set_changelog``.
    ``page_only``: Anvil kennt die neue Datei nicht, der Nutzer lädt sie auf Nexus.
    """

    def __init__(self, parent, *, name: str, installed: str, newest: str,
                 game_version: str, changelog: list[str] | None, page_url: str,
                 framework: bool = False, page_only: bool = False):
        super().__init__(parent)
        self.setObjectName("updateDialog")
        self._newest = newest
        self.setWindowTitle(tr("fwupd.dialog_title", name=name))
        lay = self._set_body()
        lay.addWidget(_label(name, "fwUpdName", wrap=True))

        karten = QHBoxLayout()
        karten.setSpacing(12)
        karten.addWidget(_card(tr("fwupd.installed"), installed or "?"), 1)
        karten.addWidget(_label("→", "fwUpdArrow"))
        karten.addWidget(_card(tr("fwupd.newest"), newest or "?", new=True), 1)
        if game_version or framework:
            spiel = _card(tr("fwupd.game_version"), game_version or tr("fwupd.game_version_unknown"))
            if not game_version:
                spiel.setToolTip(tr("fwupd.game_version_hint"))
            karten.addWidget(spiel, 1)
        lay.addLayout(karten)

        self._kasten, self._log_row = section(tr("fwupd.changes"))
        self._aenderungen = QLabel()
        self._aenderungen.setObjectName("fwUpdLog")
        self._aenderungen.setWordWrap(True)
        self._aenderungen.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._aenderungen.setTextFormat(Qt.TextFormat.RichText)
        self._aenderungen.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if changelog is None:
            self._aenderungen.setText(escape(tr("updates.changes_loading")))
        else:
            self._show_changelog(changelog)
        # Eigener Rollbereich: Bei langen Listen bleibt die Warnung darunter sichtbar
        self._log = QScrollArea()
        self._log.setObjectName("groupRowsScroll")
        self._log.setFrameShape(QFrame.Shape.NoFrame)
        self._log.setWidgetResizable(True)
        self._log.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._log.setWidget(self._aenderungen)
        self._log_row.addWidget(self._log)
        lay.addWidget(self._kasten)

        # Mods: ob das Update zum Spiel passt, hat Anvil vorher schon geprüft
        if framework:
            lay.addWidget(self._warning(game_version))
        if page_only:
            lay.addWidget(_label(tr("updates.page_only_hint"), "noteText", wrap=True))
        linie = QFrame()
        linie.setObjectName("fwUpdLine")
        linie.setFixedHeight(1)
        lay.addWidget(linie)

        self._seite_knopf = _button(tr("fwupd.open_page") + " ↗", "fwUpdPage")
        self._seite_knopf.clicked.connect(lambda _checked=False: host_open_url(page_url))
        zu = _button(tr("button.cancel"), "setCancelBtn")
        zu.clicked.connect(self.reject)
        self._holen = _button(tr("context.fw_open_nexus" if page_only else "fwupd.get_button"),
                              "fwUpdGet")
        # Der große Knopf öffnet dann dieselbe Seite und merkt sich die Mod
        self._seite_knopf.setHidden(page_only)
        self._holen.setDefault(True)
        self._holen.clicked.connect(self.accept)
        self._foot.addWidget(self._seite_knopf)
        self._foot.addStretch(1)
        self._foot.addWidget(zu)
        self._foot.addWidget(self._holen)
        self._holen.setFocus()

    def _show_changelog(self, lines: list[str]) -> None:
        self._aenderungen.setText(changelog_html(lines, self._newest) if lines
                                  else escape(tr("fwupd.no_changelog")))

    def set_changelog(self, lines: list[str] | None) -> None:
        """Nachgeladener Text; ``None``: Nexus hat nicht geantwortet."""
        if lines is None:
            self._aenderungen.setText(escape(tr("updates.changes_failed")))
        else:
            self._show_changelog(lines)
        self._fit()

    @staticmethod
    def _warning(game_version: str) -> QFrame:
        warnung = QFrame()
        warnung.setObjectName("fwUpdNote")
        wlay = QHBoxLayout(warnung)
        wlay.setContentsMargins(15, 11, 15, 12)
        wlay.setSpacing(13)
        wlay.addWidget(_label("⚠", "fwUpdNoteIcon"), 0, Qt.AlignmentFlag.AlignTop)
        texte = QVBoxLayout()
        texte.setSpacing(3)
        texte.addWidget(_label(tr("fwupd.warning_title", version=f" ({game_version})" if game_version else ""),
                               "choiceTitle", wrap=True))
        texte.addWidget(_label(tr("fwupd.warning"), "noteText", wrap=True))
        wlay.addLayout(texte, 1)
        return warnung

    def _fit(self) -> None:
        self._aenderungen.ensurePolished()
        # 2 × 20 Rand des Fensters, 2 × 14 des Kastens, 2 × 1 Rahmen, Rollbalken
        breite = self.width() - 40 - 28 - 2 - self._log.verticalScrollBar().sizeHint().width()
        self._log.setFixedHeight(min(self._aenderungen.heightForWidth(breite) + 4, _LOG_MAX))
        # Qt merkt sich die alten Maße, solange das Fenster noch nicht zu sehen ist
        for teil in (self._log_row, self._kasten.layout()):
            teil.invalidate()
        self._kasten.setFixedHeight(self._kasten.layout().totalMinimumSize().height())
        self._scroll.widget().layout().invalidate()
        super()._fit()
