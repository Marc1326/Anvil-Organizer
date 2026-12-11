"""Rechtsklick „Markierung ▸“: ein Symbol in der Spalte „Markierungen“."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu

from anvil.core.mod_markers import MARKERS, META_KEY, label_key
from anvil.core.translator import tr
from anvil.models.mod_list_model import COL_MARKERS, _get_marker_icon


def _markable(window, rows: list[int]) -> list[tuple[int, object]]:
    """(Zeile, Eintrag) fuer alles, was eine Markierung tragen kann.

    Nur echte Mods mit eigenem Ordner -- Trenner nicht, und auch keine
    von Hand in den Spielordner kopierten Dateien (sie haben keine meta.ini).
    """
    paare = []
    for r in rows:
        e = window._entry_for_row(r)
        if (e is not None and not e.is_separator and not getattr(e, "is_subseparator", False) and not e.is_foreign
                and e.install_path is not None):
            paare.append((r, e))
    return paare


def add_marker_menu(window, menu: QMenu, rows: list[int]) -> QMenu | None:
    """Untermenue anhaengen; None, wenn nichts markierbar ist (oder BG3)."""
    if getattr(window, "_bg3_installer", None) is not None:
        return None
    paare = _markable(window, rows)
    if not paare:
        return None
    # Fester Elternteil: ein per addMenu(str) angelegtes Menue raeumt PySide
    # weg, sobald jemand action.menu() abfragt
    unter = QMenu(tr("context.marker"), menu)
    menu.addMenu(unter)
    jetzt = {e.marker for _, e in paare}
    # Namen statt Zeilen merken: laedt die Liste neu, solange das Menue offen
    # ist, verschieben sich die Zeilennummern
    namen = [e.name for _, e in paare]
    for key in MARKERS:
        act = unter.addAction(tr(label_key(key)))
        icon = _get_marker_icon(key)
        if icon is not None:
            act.setIcon(icon)
        act.setCheckable(True)
        act.setChecked(jetzt == {key})
        if act.isChecked():
            # Neben einem Symbol zeichnet das Menue keinen Haken -- fett zeigt es
            schrift = act.font()
            schrift.setBold(True)
            act.setFont(schrift)
        act.triggered.connect(
            lambda checked=False, k=key: set_marker(window, namen, k))
    unter.addSeparator()
    weg = unter.addAction(tr("context.marker_remove"))
    weg.setEnabled(any(jetzt))
    weg.triggered.connect(lambda checked=False: set_marker(window, namen, ""))
    return unter


def set_marker(window, names: list[str], marker: str) -> int:
    """Markierung setzen ("" = entfernen). Gibt die Zahl der Mods zurueck."""
    from anvil.core.mod_metadata import write_meta_ini

    if marker and marker not in MARKERS:
        return 0
    model = window._mod_list_view.source_model()
    gesucht = set(names)
    rows = [i for i, r in enumerate(model._rows) if r.folder_name in gesucht]
    geaendert = 0
    for r, e in _markable(window, rows):
        if e.marker == marker:
            continue
        write_meta_ini(e.install_path, {META_KEY: marker})
        e.marker = marker
        model._rows[r].marker = marker
        geaendert += 1
    if geaendert and model.rowCount() > 0:
        # Ganze Spalte: auch die Fahne an zugeklappten Trennern. DisplayRole,
        # damit eine nach Markierungen sortierte Ansicht neu einsortiert.
        model.dataChanged.emit(
            model.index(0, COL_MARKERS), model.index(model.rowCount() - 1, COL_MARKERS),
            [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.DecorationRole,
             Qt.ItemDataRole.ToolTipRole])
    return geaendert
