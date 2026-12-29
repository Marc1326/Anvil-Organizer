"""Mod-Detail-Dialog: Reiter Kategorien."""

from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QLabel,
    QPushButton,
    QFrame,
    QSizePolicy,
    QScrollArea,
    QButtonGroup,
    QMenu,
)
from PySide6.QtCore import Qt

from anvil.core.mod_metadata import write_meta_ini
from anvil.core.translator import tr
from anvil.widgets.flow_layout import FlowLayout


# Chip-Stylesheet für Kategorien-Tab (wie FilterPanel)
def _chip_text(name: str) -> str:
    """„&“ verdoppeln, sonst wird es zum Tastenkürzel und verschwindet."""
    return name.replace("&", "&&")


def _category_chip_style() -> str:
    """Chip-Style des Kategorien-Tabs aus der Palette."""
    from anvil.styles.dark_theme import theme_color, theme_corners
    panel2 = theme_color("panel2")
    line = theme_color("line")
    txt = theme_color("txt")
    txt2 = theme_color("txt2")
    accent = theme_color("accent")
    accent_text = theme_color("accent_text")
    return theme_corners(f"""
QPushButton#catChip {{
    background: {panel2};
    color: {txt2};
    border: 1px solid {line};
    border-radius: 13px;
    padding: 6px 14px;
    font-size: 14px;
}}
QPushButton#catChip:hover {{
    color: {txt};
    border-color: {txt2};
}}
QPushButton#catChip:checked {{
    background: {theme_color("accent_soft")};
    color: {accent};
    border-color: {accent};
}}
QPushButton#catChipPrimary {{
    background: {accent};
    color: {accent_text};
    border: 1px solid {accent};
    border-radius: 13px;
    padding: 6px 14px;
    font-size: 14px;
    font-weight: bold;
}}
""")


def _card(title: str, hint: str) -> tuple[QFrame, QVBoxLayout]:
    karte = QFrame()
    karte.setObjectName("modWinCard")
    innen = QVBoxLayout(karte)
    innen.setContentsMargins(18, 14, 18, 16)
    innen.setSpacing(10)
    kopf = QLabel(title)
    kopf.setObjectName("modWinCardTitle")
    innen.addWidget(kopf)
    text = QLabel(hint)
    text.setObjectName("modWinDim")
    text.setWordWrap(True)
    innen.addWidget(text)
    return karte, innen


def _build_categories_tab(category_manager, mod_entry, mod_path, get_entry=None):
    """Kategorien-Tab: Chips für alle Kategorien, Checked = Mod gehört dazu.

    Features:
    - Klick auf Chip = Toggle (zuweisen/entfernen)
    - Rechtsklick auf aktiven Chip = "Als Primär setzen"
    - Knöpfe unten für die Hauptkategorie
    - get_entry liefert den aktuellen Eintrag, falls die Liste neu geladen wurde
    - Änderungen werden sofort in meta.ini gespeichert
    """
    page = QWidget()
    page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    page.setStyleSheet(_category_chip_style())
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(12)

    # Fallback wenn keine Daten
    if not category_manager:
        layout.addWidget(QLabel(tr("mod_detail.categories_unavailable")))
        layout.addStretch()
        return page

    # Aktuell zugewiesene Kategorien (kopieren um Original nicht zu ändern)
    assigned_ids = list(mod_entry.category_ids) if mod_entry else []
    primary_id = mod_entry.primary_category if mod_entry else 0

    # Container-Widget für Chips
    chip_container = QWidget()
    chip_layout = FlowLayout(chip_container, margin=0, h_spacing=8, v_spacing=8)

    # Dict: cat_id -> chip widget
    chips: dict[int, QPushButton] = {}

    primary_group = QButtonGroup(page)

    def update_primary_row():
        """Hauptkategorie: ein Knopf je zugewiesener Kategorie."""
        nonlocal primary_id
        if primary_id not in assigned_ids:
            primary_id = assigned_ids[0] if assigned_ids else 0
        while primary_row.count():
            alt = primary_row.takeAt(0).widget()
            if alt is not None:
                alt.hide()
                alt.deleteLater()
        primary_none.setVisible(not assigned_ids)
        for cat_id in assigned_ids:
            name = category_manager.get_name(cat_id)
            if not name:
                continue
            knopf = QPushButton(_chip_text(name))
            knopf.setObjectName("catChip")
            knopf.setCheckable(True)
            knopf.setAutoDefault(False)
            knopf.setChecked(cat_id == primary_id)
            knopf.toggled.connect(lambda an, cid=cat_id: on_primary_chosen(cid) if an else None)
            primary_group.addButton(knopf)
            primary_row.addWidget(knopf)
            knopf.show()

    def update_chip_styles():
        """Chip-Styles basierend auf Primary-Status aktualisieren."""
        for cat_id, chip in chips.items():
            if cat_id == primary_id and chip.isChecked():
                chip.setObjectName("catChipPrimary")
                chip.setText(_chip_text(f"★ {category_manager.get_name(cat_id)}"))
            else:
                chip.setObjectName("catChip")
                haken = "✔ " if chip.isChecked() else ""
                chip.setText(_chip_text(haken + category_manager.get_name(cat_id)))
            # Force style refresh
            chip.style().unpolish(chip)
            chip.style().polish(chip)

    def save_to_meta_ini():
        """Speichert Kategorien in meta.ini."""
        if not mod_path:
            return
        from pathlib import Path
        # Primär zuerst, dann Rest
        cat_ids = []
        if primary_id and primary_id in assigned_ids:
            cat_ids.append(primary_id)
        for cid in assigned_ids:
            if cid != primary_id:
                cat_ids.append(cid)
        cat_str = ",".join(str(c) for c in cat_ids)
        write_meta_ini(Path(mod_path), {"category": cat_str})
        eintrag = (get_entry() if get_entry else None) or mod_entry
        if eintrag:
            eintrag.category_ids = cat_ids
            eintrag.primary_category = primary_id
            eintrag.category = cat_str

    def on_chip_toggled(cat_id: int, checked: bool):
        """Chip wurde an/abgewählt."""
        nonlocal primary_id
        if checked:
            if cat_id not in assigned_ids:
                assigned_ids.append(cat_id)
                # Wenn erstes zugewiesenes, automatisch Primary
                if len(assigned_ids) == 1:
                    primary_id = cat_id
        else:
            if cat_id in assigned_ids:
                assigned_ids.remove(cat_id)
            # Wenn Primary entfernt, neues setzen
            if cat_id == primary_id:
                primary_id = assigned_ids[0] if assigned_ids else 0
        update_primary_row()
        update_chip_styles()
        save_to_meta_ini()

    def on_chip_context_menu(chip: QPushButton, cat_id: int, pos):
        """Rechtsklick-Menü auf Chip."""
        nonlocal primary_id
        if not chip.isChecked():
            return  # Nur für aktive Chips
        menu = QMenu(chip)
        act = menu.addAction("★ " + tr("mod_window.cats_make_main"))
        act.setEnabled(cat_id != primary_id)
        action = menu.exec(chip.mapToGlobal(pos))
        if action == act:
            primary_id = cat_id
            update_primary_row()
            update_chip_styles()
            save_to_meta_ini()

    def on_primary_chosen(cat_id: int):
        nonlocal primary_id
        if cat_id != primary_id:
            primary_id = cat_id
            update_chip_styles()
            save_to_meta_ini()

    # Chips erstellen
    for cat in category_manager.all_categories():
        cat_id = cat["id"]
        name = cat["name"]
        chip = QPushButton(_chip_text(name))
        chip.setObjectName("catChip")
        chip.setCheckable(True)
        chip.setChecked(cat_id in assigned_ids)
        chip.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        chip.setAutoDefault(False)
        chip.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        chip.toggled.connect(lambda checked, cid=cat_id: on_chip_toggled(cid, checked))
        chip.customContextMenuRequested.connect(
            lambda pos, ch=chip, cid=cat_id: on_chip_context_menu(ch, cid, pos)
        )
        chip_layout.addWidget(chip)
        chips[cat_id] = chip

    # ScrollArea für viele Kategorien
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(chip_container)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setObjectName("modWinScroll")
    chip_container.setObjectName("modWinScroll")
    karte, innen = _card(tr("mod_window.cats_title"), tr("mod_window.cats_hint"))
    innen.addWidget(scroll, 1)
    layout.addWidget(karte, 3)

    # WICHTIG: Layout-Update NACH dem Hinzufügen zur ScrollArea
    chip_container.show()
    chip_layout.invalidate()
    chip_layout.activate()
    chip_container.updateGeometry()
    chip_container.adjustSize()
    scroll.updateGeometry()

    karte, innen = _card(tr("mod_window.cats_main"), tr("mod_window.cats_main_text"))
    primary_none = QLabel(tr("mod_window.cats_none"))
    primary_none.setObjectName("modWinDim")
    innen.addWidget(primary_none)
    primary_box = QWidget()
    primary_box.setObjectName("modWinScroll")
    primary_row = FlowLayout(primary_box, margin=0, h_spacing=8, v_spacing=8)
    innen.addWidget(primary_box)
    layout.addWidget(karte)
    layout.addStretch(1)

    # Initiale Werte setzen
    update_primary_row()
    update_chip_styles()

    # Widgets auf page speichern für späteren Zugriff beim Tab-Wechsel
    page._chip_container = chip_container
    page._chip_layout = chip_layout
    page._scroll = scroll
    page._chips = chips

    return page


def refresh_categories_layout(page) -> None:
    """FlowLayout der Kategorien-Chips an die echte Breite anpassen.

    Erst sinnvoll, wenn der Reiter sichtbar ist.
    """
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
        height = chip_layout.heightForWidth(container_width)
        chip_container.setMinimumHeight(height)
        chip_layout.invalidate()
        chip_layout.activate()
        chip_container.updateGeometry()
        chip_container.repaint()
        scroll.updateGeometry()
