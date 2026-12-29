"""Farbwechsel im laufenden Betrieb: was das QSS nicht selbst nachzieht."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QTableWidget, QTreeView, QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator

from anvil.styles.dark_theme import theme_color

# Am Eintrag steht, welche Farbe des Designs er trägt -- so lässt er sich
# umfärben, ohne die Liste neu zu füllen
_TEXT_ROLE = int(Qt.ItemDataRole.UserRole) + 90
_GRUND_ROLE = _TEXT_ROLE + 1


# Aus Default Geteiltes: Zweitfarbe des Designs, sonst Akzent
SHARED = "shared"


def _color(role: str, fallback: str) -> QColor:
    if role == SHARED:
        role = "accent2" if theme_color("accent2", "") else "accent"
    return QColor(theme_color(role, fallback) if role else fallback)


def color_item(item, role: str, fallback: str, column: int | None = None,
               background: bool = False) -> None:
    """Farbe des Designs an einen Listeneintrag. Ohne *role*: feste Farbe.

    *column* nur bei Bäumen; Tabelleneinträge sind schon eine Zelle.
    """
    spalte = () if column is None else (column,)
    merken = _GRUND_ROLE if background else _TEXT_ROLE
    (item.setBackground if background else item.setForeground)(*spalte, _color(role, fallback))
    item.setData(*spalte, merken, [role, fallback] if role else None)


def _recolor(item, *spalte) -> None:
    for merken, setzen in ((_TEXT_ROLE, item.setForeground), (_GRUND_ROLE, item.setBackground)):
        wert = item.data(*spalte, merken)
        if wert:
            setzen(*spalte, _color(*wert))


def recolor_items(view) -> None:
    """Alle Einträge einer Liste auf die Farben des aktiven Designs umfärben."""
    with QSignalBlocker(view):
        if isinstance(view, QTableWidget):
            for zeile in range(view.rowCount()):
                for spalte in range(view.columnCount()):
                    item = view.item(zeile, spalte)
                    if item is not None:
                        _recolor(item)
            return
        lauf = QTreeWidgetItemIterator(view)
        while lauf.value():
            item: QTreeWidgetItem = lauf.value()
            for spalte in range(view.columnCount()):
                _recolor(item, spalte)
            lauf += 1


def refresh_widgets(app, relayout: bool = True) -> None:
    """Nach einem Designwechsel: Maße, Listenfarben und (*relayout*) Zeilenhöhen."""
    for w in app.allWidgets():
        if hasattr(w, "apply_theme_metrics"):
            w.apply_theme_metrics()
        if isinstance(w, (QTreeWidget, QTableWidget)):
            recolor_items(w)
        if relayout and isinstance(w, QTreeView):
            w.doItemsLayout()
