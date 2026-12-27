"""Mod-Detail-Dialog: Reiter Nexus-Info."""

import os

from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QLabel,
    QPlainTextEdit,
    QSizePolicy,
)
from PySide6.QtCore import Qt

from anvil.core.translator import tr


def _build_nexus_tab(mod_path: str):
    """Tab für Nexus-Info — liest Daten aus meta.ini."""
    from anvil.core.mod_metadata import read_meta_ini
    from pathlib import Path

    page = QWidget()
    page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(12, 12, 12, 12)
    layout.setSpacing(12)

    meta = {}
    if mod_path and os.path.isdir(mod_path):
        meta = read_meta_ini(Path(mod_path))

    mod_id = meta.get("modid", "0")
    has_nexus = mod_id and mod_id != "0"

    if not has_nexus:
        no_info = QLabel(tr("mod_detail.no_nexus_info"))
        no_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(no_info)
        return page

    # --- Info-Grid ---
    grid_widget = QWidget()
    grid_widget.setObjectName("nexusInfoGrid")
    grid = QVBoxLayout(grid_widget)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(8)

    def _add_row(label_text: str, value_text: str, is_link: bool = False):
        row = QHBoxLayout()
        row.setSpacing(12)
        lbl = QLabel(label_text)
        lbl.setMinimumWidth(140)
        row.addWidget(lbl)
        val = QLabel(value_text)
        val.setObjectName("nexusLinkLabel" if is_link else "nexusValueLabel")
        val.setWordWrap(True)
        val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if is_link and value_text:
            val.setOpenExternalLinks(True)
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
            val.setTextFormat(Qt.TextFormat.RichText)
            val.setText(f'<a href="{value_text}">{value_text}</a>')
        row.addWidget(val, 1)
        grid.addLayout(row)

    _add_row(tr("mod_detail.nexus_mod_id"), mod_id)
    _add_row(tr("mod_detail.nexus_name"), meta.get("nexusName", meta.get("name", "")))
    _add_row(tr("mod_detail.nexus_author"), meta.get("nexusAuthor", meta.get("author", "")))
    _add_row(tr("mod_detail.nexus_version"), meta.get("version", ""))

    newest = meta.get("newestversion", meta.get("newestVersion", ""))
    if newest:
        _add_row(tr("mod_detail.nexus_newest_version"), newest)

    url = meta.get("nexusURL", meta.get("url", ""))
    if url:
        _add_row(tr("mod_detail.nexus_url"), url, is_link=True)

    game_name = meta.get("gamename", meta.get("gameName", ""))
    if game_name:
        _add_row(tr("mod_detail.nexus_game"), game_name)

    category = meta.get("nexuscategory", meta.get("nexusCategory", ""))
    if category and category != "0":
        _add_row(tr("mod_detail.nexus_category"), category)

    last_query = meta.get("lastnexusquery", meta.get("lastNexusQuery", ""))
    if last_query:
        _add_row(tr("mod_detail.nexus_last_query"), last_query[:19].replace("T", " "))

    layout.addWidget(grid_widget)

    # --- Beschreibung ---
    description = meta.get("nexusSummary", meta.get("description", ""))
    nexus_desc = meta.get("nexusdescription", meta.get("nexusDescription", ""))

    if description or nexus_desc:
        desc_label = QLabel(tr("mod_detail.nexus_description"))
        layout.addWidget(desc_label)

        desc_text = QPlainTextEdit()
        desc_text.setObjectName("nexusDescription")
        desc_text.setReadOnly(True)
        # Prefer summary (clean text) over full nexus description (HTML)
        desc_text.setPlainText(description if description else nexus_desc)
        layout.addWidget(desc_text)
    else:
        layout.addStretch(1)

    return page
