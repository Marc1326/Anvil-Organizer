"""Beim Ziehen von Mods zeigen, in welchen Trenner sie fallen.

Die Linie zwischen zwei Zeilen sagt allein nicht, ob eine Mod in den Trenner
darüber kommt oder davor bleibt. Darum bekommt der Ziel-Trenner einen Rahmen
in der Akzentfarbe, und die Linie rückt ein. Gerechnet wird wie beim Ablegen
selbst (bei Filter `_filtered_drop_row`). Ein reiner Trenner-Zug bekommt nur
die Linie.
"""

from contextlib import contextmanager

from PySide6.QtCore import QModelIndex, QRect
from PySide6.QtGui import QPalette, QPen

from anvil.models.mod_list_model import MIME_MOD_ROWS
from anvil.widgets._mod_list.proxy import ModListProxyModel, _rows_in


def _proxy_row(view, pos) -> int:
    """Zeile im Proxy, vor die abgelegt wird -- wie Qts eigene Rechnung
    (Rand oben/unten, sonst Zeilenmitte; auf der Spaltenkante vor die Zeile)."""
    idx = view.indexAt(pos)
    if not idx.isValid():
        return view.model().rowCount()
    rect = view.visualRect(idx)
    rand = max(2, min(12, round(rect.height() / 5.5)))
    if pos.y() - rect.top() < rand:
        return idx.row()
    if rect.bottom() - pos.y() < rand:
        return idx.row() + 1
    if not rect.contains(pos, True):
        return idx.row()                  # Qt: dropMimeData(-1, -1, zeile) -> vor die Zeile
    return idx.row() + (0 if pos.y() < rect.center().y() else 1)


def target_rows(proxy, row: int, gezogen: list[int]) -> tuple[int, int]:
    """(Quellzeile der Ablage, Quellzeile des Ziel-Trenners); -1 = keine Ablage
    (an eigener Stelle) bzw. kein Trenner (freie Mods ganz oben)."""
    source = proxy.sourceModel()
    # Bei mehreren bewegt das Modell nur die Mods -- mitgewählte Trenner bleiben stehen
    bewegt = gezogen if len(gezogen) == 1 else [r for r in gezogen if not proxy._is_sep(r)]
    zeilen = getattr(source, "_rows", None) or []
    if len(gezogen) == 1 and gezogen[0] < len(zeilen):
        kopf = zeilen[gezogen[0]]
        if getattr(kopf, "is_group_head", False) and getattr(kopf, "group_name", ""):
            # Ein Gruppen-Kopf zieht seine Gruppe mit (auch wenn sie nicht am Stück steht)
            bewegt = [i for i, z in enumerate(zeilen)
                      if getattr(z, "group_name", "") == kopf.group_name]
    if proxy.has_filter():
        ziel = proxy._filtered_drop_row(row, QModelIndex(), gezogen)
    else:
        sichtbar = sorted(proxy.mapFromSource(source.index(r, 0)).row() for r in bewegt)
        if sichtbar and sichtbar[0] >= 0 and sichtbar[-1] - sichtbar[0] + 1 == len(sichtbar) \
                and sichtbar[0] <= row <= sichtbar[-1] + 1:
            return -1, -1                 # an eigener Stelle: es ändert sich nichts
        if row < proxy.rowCount():
            ziel = proxy.mapToSource(proxy.index(row, 0)).row()
        else:
            ziel = source.rowCount()
    if ziel < 0:
        return -1, -1
    for r in range(ziel - 1, -1, -1):
        if r not in bewegt and proxy._is_sep(r):
            return ziel, r
    return ziel, -1


def track(view, event) -> None:
    """Bei jeder Mausbewegung: Linie und Ziel-Trenner neu bestimmen."""
    data = event.mimeData()
    view._drop_rows = _rows_in(data) if data.hasFormat(MIME_MOD_ROWS) else None
    # Merken: unter Wayland kennt QCursor die Maus während des Ziehens nicht
    view._drop_pos = (event.position().toPoint(), event.isAccepted())
    _mark(view, *view._drop_pos)


def retrack(view) -> None:
    """Nach Rollen/Aufklappen: die Maus steht still, der Inhalt hat sich bewegt."""
    if view._drop_rows is not None and view._drop_pos:
        _mark(view, *view._drop_pos)


def _rejected(proxy, gezogen: list[int], ziel: int) -> bool:
    """Lehnt das Modell diese Ablage ab? (Block in sich selbst, nur Trenner gewählt)"""
    if len(gezogen) > 1:
        return all(proxy._is_sep(r) for r in gezogen)
    source = proxy.sourceModel()
    r = gezogen[0]
    if proxy._is_sep(r) and hasattr(source, "_get_separator_children"):
        kinder = source._get_separator_children(r)
        return r <= ziel <= (kinder[-1] + 1 if kinder else r + 1)
    zeilen = getattr(source, "_rows", None) or []
    gruppe = getattr(zeilen[r], "group_name", "") if r < len(zeilen) else ""
    if gruppe and getattr(zeilen[r], "is_group_head", False):
        glieder = [i for i, z in enumerate(zeilen) if getattr(z, "group_name", "") == gruppe]
        if glieder[-1] - glieder[0] + 1 == len(glieder):
            return glieder[0] <= ziel <= glieder[-1] + 1
    return False


def _mark(view, pos, angenommen: bool) -> None:
    view._drop_mark = None
    proxy = view.model()
    gezogen = view._drop_rows
    if (gezogen and angenommen and isinstance(proxy, ModListProxyModel)
            and proxy.is_priority_order()):
        row = _proxy_row(view, pos)
        nur_trenner = all(proxy._is_sep(r) for r in gezogen)
        ziel, trenner = target_rows(proxy, row, gezogen)
        source = proxy.sourceModel()
        ganz = getattr(source, "whole_blocks", False) and source.moves_separators(gezogen)
        if ganz and ziel >= 0:
            # Die Linie zeigt, wohin der Trenner wirklich kommt
            ziel = source.separator_target(gezogen, ziel)
            if ziel >= 0:
                sichtbar = (proxy.mapFromSource(source.index(r, 0)) for r in
                            range(ziel, source.rowCount()))
                row = next((i.row() for i in sichtbar if i.isValid()), proxy.rowCount())
                view._drop_mark = (row, -1)
        elif ziel >= 0 and not _rejected(proxy, gezogen, ziel):
            view._drop_mark = (row, -1 if nur_trenner else _visible_separator(proxy, trenner))
    view.viewport().update()


def _visible_separator(proxy, trenner: int) -> int:
    """Proxy-Zeile des Ziel-Trenners; ist er zugeklappt-versteckt, der sichtbare darüber."""
    while trenner >= 0:
        idx = proxy.mapFromSource(proxy.sourceModel().index(trenner, 0))
        if idx.isValid():
            return idx.row()
        trenner -= 1
        while trenner >= 0 and not proxy._is_sep(trenner):
            trenner -= 1
    return -1


@contextmanager
def checking(view):
    """Solange Qt prüft, ob abgelegt werden darf, liefert die View keine Auswahl: Qt
    lehnt jede gewählte Zeile als Ziel ab -- beim Filtern liegt der Ziel-Trenner oft
    mitten in der Shift-Auswahl. Bewegt wird nach den gezogenen Zeilen (MIME), nicht
    nach der Auswahl; die bleibt, wie sie ist."""
    view._drop_check = True
    try:
        yield
    finally:
        view._drop_check = False


def clear(view) -> None:
    view._drop_rows = view._drop_pos = None
    if getattr(view, "_drop_mark", None) is not None:
        view._drop_mark = None
        view.viewport().update()


def paint(view, painter) -> None:
    row, trenner = view._drop_mark
    proxy = view.model()
    breite = view.viewport().width()
    einzug = 0
    akzent = view.palette().color(QPalette.ColorRole.Link)
    if 0 <= trenner < proxy.rowCount():
        r = view.visualRect(proxy.index(trenner, 0))
        if r.isValid():
            rahmen = QRect(1, r.top() + 1, breite - 3, r.height() - 3)
            fuellung = akzent.toRgb()
            fuellung.setAlpha(45)
            painter.fillRect(rahmen, fuellung)
            painter.setPen(QPen(akzent, 2))
            painter.drawRoundedRect(rahmen, 4, 4)
        quelle = proxy.mapToSource(proxy.index(trenner, 0)).row()
        eintraege = proxy._mod_entries
        unter = 0 <= quelle < len(eintraege) and getattr(eintraege[quelle], "is_subseparator", False)
        # Ungefähr dort, wo der Name einer Mod in diesem Trenner beginnt
        einzug = view.fontMetrics().height() * (3 if unter else 2)
    if row < proxy.rowCount():
        y = view.visualRect(proxy.index(row, 0)).top()
    elif proxy.rowCount():
        y = view.visualRect(proxy.index(proxy.rowCount() - 1, 0)).bottom() + 1
    else:
        return
    painter.setPen(QPen(view.palette().color(QPalette.ColorRole.Text), 2))
    painter.drawLine(einzug, y, breite - 2, y)
