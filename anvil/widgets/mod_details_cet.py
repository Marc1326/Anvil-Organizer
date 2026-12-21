"""Reiter „CET-Codes“ der Mod-Details.

Jeder Befehl aus den Textdateien der Mod steht in einer Zeile, daneben
„Kopieren“ -- so muss man für die CET-Konsole nicht erst den Detail-Dialog
öffnen und die Textdatei durchsuchen. Eine einzige Liste statt eines
Knopfes je Zeile: manche Mods bringen hunderte Codes mit.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QHeaderView, QLabel, QPlainTextEdit, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from anvil.core.cet_codes import MAX_CODES, find_codes, read_text, text_files
from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color

_SICHTBARE_ZEILEN = 6
_SPALTE_KNOPF = 1


def collect(mod_path: str) -> tuple[list[str], list[tuple[str, str]]]:
    """(Codes, [(relativer Pfad, Text)]) aus den Textdateien der Mod."""
    wurzel = Path(mod_path)
    codes: list[str] = []
    texte: list[tuple[str, str]] = []
    for pfad in text_files(mod_path):
        try:
            text = read_text(pfad)
        except OSError:
            continue
        texte.append((str(pfad.relative_to(wurzel)), text))
        if len(codes) < MAX_CODES:
            for code in find_codes(text):
                if code not in codes:
                    codes.append(code)
    return codes[:MAX_CODES], texte


def build_cet_block(mod_path: str, daten=None) -> QWidget | None:
    """Der Block, oder None, wenn die Mod keine Codes mitbringt.
    *daten*: schon gelesenes Ergebnis von collect()."""
    codes, texte = daten if daten is not None else collect(mod_path)
    if not codes:
        return None

    block = QWidget()
    block.setObjectName("modDetailsCet")
    lay = QVBoxLayout(block)
    lay.setContentsMargins(0, 0, 0, 4)
    lay.setSpacing(4)

    titel = QLabel(tr("mod_details.cet_title", count=len(codes)))
    titel.setObjectName("modDetailsCetTitle")
    lay.addWidget(titel)

    liste = QTreeWidget()
    liste.setObjectName("modDetailsCetList")
    liste.setColumnCount(2)
    liste.setHeaderHidden(True)
    liste.setRootIsDecorated(False)
    liste.setUniformRowHeights(True)
    liste.header().setStretchLastSection(False)
    liste.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    liste.header().setSectionResizeMode(_SPALTE_KNOPF, QHeaderView.ResizeMode.ResizeToContents)
    knopf_farbe = QColor(theme_color("accent", "#5b8def"))
    kopieren = tr("mod_details.cet_copy")
    for code in codes:
        item = QTreeWidgetItem([code, kopieren])
        item.setToolTip(0, code)
        item.setToolTip(_SPALTE_KNOPF, tr("mod_details.cet_copy_tip"))
        item.setForeground(_SPALTE_KNOPF, knopf_farbe)
        item.setTextAlignment(_SPALTE_KNOPF, Qt.AlignmentFlag.AlignCenter)
        liste.addTopLevelItem(item)
    zeile_h = liste.sizeHintForRow(0) if liste.topLevelItemCount() else 22
    liste.setFixedHeight(max(zeile_h, 18) * min(len(codes), _SICHTBARE_ZEILEN)
                         + 2 * liste.frameWidth() + 2)

    def _kopieren(item: QTreeWidgetItem) -> None:
        QApplication.clipboard().setText(item.text(0))
        item.setText(_SPALTE_KNOPF, tr("mod_details.cet_copied"))
        QTimer.singleShot(1500, liste, lambda: item.setText(_SPALTE_KNOPF, kopieren))

    liste.itemClicked.connect(
        lambda item, spalte: _kopieren(item) if spalte == _SPALTE_KNOPF else None)
    liste.itemDoubleClicked.connect(lambda item, _spalte: _kopieren(item))
    lay.addWidget(liste)

    # Wer mehr lesen will: die Textdateien darunter aufklappen
    voll = QPlainTextEdit()
    voll.setReadOnly(True)
    voll.setPlainText("\n\n".join(f"── {name} ──\n{text}" for name, text in texte))
    voll.setMinimumHeight(160)
    voll.hide()
    knopf = QPushButton(tr("mod_details.cet_show_text"))
    knopf.setObjectName("modDetailsCetText")

    def _umschalten(_checked=False):
        sichtbar = not voll.isVisible()
        voll.setVisible(sichtbar)
        knopf.setText(tr("mod_details.cet_hide_text" if sichtbar
                         else "mod_details.cet_show_text"))

    knopf.clicked.connect(_umschalten)
    lay.addWidget(knopf)
    lay.addWidget(voll)
    return block
