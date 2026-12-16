"""Kleiderschrank: Filter „Nur gewisse Mods zeigen“ und die Anzeige an/aus je
Profil in Default.

Filter-Gruppen: Fach, Core-Mods, Körper, Modder. In einer Gruppe gilt „oder“,
zwischen den Gruppen „und“. Nur Anzeige -- an den Daten ändert sich nichts.
"""

from __future__ import annotations

import json

from PySide6.QtCore import QRect, QSettings, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QLineEdit,
    QMenu,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidgetAction,
)

from anvil.core import wardrobe as W
from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color

FILTER_KEY = "wardrobe/filter"
GROUP, CORE, BODY, AUTHOR = "group", "core", "body", "author"
_LISTS = (GROUP, BODY, AUTHOR)
_SEARCH_FROM = 12               # ab so vielen Moddern: Suchfeld im Menü
WHERE_ROLE = Qt.ItemDataRole.UserRole + 104   # [(Profil, an?)] in der Spalte „Passt“
_ON, _OFF, _SEL = "ok", "txt3", "txt"   # Theme-Farben: an / aus / ausgewählte Zeile


# ── Filter: Daten ────────────────────────────────────────────────────

def empty() -> dict:
    return {GROUP: set(), CORE: False, BODY: set(), AUTHOR: set()}


def load() -> dict:
    """Gemerkter Filter (über den Neustart)."""
    f = empty()
    try:
        daten = json.loads(QSettings().value(FILTER_KEY, "", type=str) or "{}")
    except (TypeError, ValueError):
        return f
    if not isinstance(daten, dict):
        return f
    for k in _LISTS:
        werte = daten.get(k)
        if isinstance(werte, list):
            f[k] = {w for w in werte if isinstance(w, str)}
    f[CORE] = daten.get(CORE) is True
    return f


def save(f: dict) -> None:
    daten = {k: sorted(f[k]) for k in _LISTS}
    daten[CORE] = bool(f[CORE])
    QSettings().setValue(FILTER_KEY, json.dumps(daten, ensure_ascii=False))


def count(f: dict) -> int:
    return sum(len(f[k]) for k in _LISTS) + (1 if f[CORE] else 0)


def _all_rows(groups):
    for eintrag in groups:
        for z in eintrag[1]:
            yield z
            yield from z.get("children") or []
        for kind in (eintrag[2] if len(eintrag) > 2 else []):
            for z in kind[1]:
                yield z
                yield from z.get("children") or []


def options(groups) -> dict:
    """Was es zu wählen gibt: Fächer in ihrer Reihenfolge, Körper, Modder."""
    faecher: list[str] = []
    for eintrag in groups:
        faecher.append(eintrag[0])
        faecher += [k[0] for k in (eintrag[2] if len(eintrag) > 2 else [])]
    koerper: set[str] = set()
    modder: set[str] = set()
    for z in _all_rows(groups):
        koerper.update(t for t in z.get("body_tags") or () if t in W.BODIES)
        modder.add(z.get("author") or "")
    return {GROUP: faecher,
            BODY: [t for t in W.BODIES if t in koerper],
            AUTHOR: sorted(modder, key=lambda a: (a == "", a.casefold()))}


def with_chosen(opts: dict, f: dict) -> dict:
    """Auswahl fürs Menü: auch Gewähltes, das es hier gerade nicht gibt -- es
    filtert weiter und muss sich abwählen lassen."""
    raus = {k: list(opts[k]) for k in _LISTS}
    for k in _LISTS:
        raus[k] += sorted(w for w in f[k] if w not in opts[k])
    return raus


def rename_group(f: dict, old: str, new: str) -> bool:
    """Ein Fach heißt jetzt anders: der Filter zieht mit. True: geändert."""
    if old not in f[GROUP]:
        return False
    f[GROUP].discard(old)
    f[GROUP].add(new)
    return True


def find_row(groups, folder: str) -> dict | None:
    """Zeile der Mod (auch Zusatz) in den ungefilterten Daten."""
    return next((z for z in _all_rows(groups) if z.get("folder") == folder), None)


def contains(groups, folder: str = "", group: str = "") -> bool:
    """Steht die Mod (oder das Fach) in den ungefilterten Daten?"""
    if folder:
        return find_row(groups, folder) is not None
    return group in options(groups)[GROUP]


def _row_ok(z: dict, f: dict) -> bool:
    if f[CORE] and not z.get("core"):
        return False
    if f[BODY] and not f[BODY] & set(z.get("body_tags") or ()):
        return False
    if f[AUTHOR] and (z.get("author") or "") not in f[AUTHOR]:
        return False
    return True


def _rows(zeilen: list[dict], f: dict) -> list[dict]:
    """Passt die Haupt-Mod, kommt sie mit allen Zusätzen; sonst nur mit den
    Zusätzen, die selbst passen."""
    raus = []
    for z in zeilen:
        if _row_ok(z, f):
            raus.append(z)
            continue
        # „Core-Mods“ gilt für den Zusatz über seine Haupt-Mod
        kinder = [k for k in z.get("children") or []
                  if _row_ok(dict(k, core=z.get("core")), f)]
        if kinder:
            raus.append(dict(z, children=kinder))
    return raus


def apply(groups, f: dict) -> list[tuple]:
    """*groups* wie in ``WardrobePane.show_data``, gefiltert. Leere Fächer
    fallen weg."""
    raus = []
    for eintrag in groups:
        haupt, zeilen = eintrag[0], eintrag[1]
        kinder = eintrag[2] if len(eintrag) > 2 else []
        ganz = not f[GROUP] or haupt in f[GROUP]
        eigene = _rows(zeilen, f) if ganz else []
        unter = []
        for name, kz, rest in kinder:
            if ganz or name in f[GROUP]:
                kz = _rows(kz, f)
                if kz:
                    unter.append((name, kz, rest))
        if eigene or unter:
            raus.append((haupt, eigene, unter))
    return raus


# ── Filter: Menü ─────────────────────────────────────────────────────

class _StayOpenMenu(QMenu):
    """Haken setzen, ohne dass das Menü zugeht (mehrere Haken)."""

    def mouseReleaseEvent(self, event):
        a = self.activeAction()
        if a is not None and a.isCheckable() and a.isEnabled():
            a.trigger()
            return
        super().mouseReleaseEvent(event)


def build_menu(parent, f: dict, opts: dict, changed) -> QMenu:
    """Menü mit Haken. *changed()* nach jeder Änderung an *f*."""
    menu = _StayOpenMenu(parent)
    opts = with_chosen(opts, f)
    loeschen = None

    def geaendert():
        changed()
        if loeschen is not None:
            loeschen.setEnabled(count(f) > 0)

    def haken(m: QMenu, text: str, gruppe: str, wert: str):
        # „&“ ist im Menü ein Kürzel-Zeichen („Hosen & Röcke“)
        a = m.addAction(text.replace("&", "&&"))
        a.setData(text)
        a.setCheckable(True)
        a.setChecked(wert in f[gruppe])

        def umschalten(an: bool, g=gruppe, w=wert):
            (f[g].add if an else f[g].discard)(w)
            geaendert()
        a.toggled.connect(umschalten)
        return a

    fach = _StayOpenMenu(tr("wardrobe.filter_group"), menu)
    for name in opts[GROUP]:
        haken(fach, name, GROUP, name)
    fach.setEnabled(bool(opts[GROUP]))
    menu.addMenu(fach)

    kern = menu.addAction(tr("wardrobe.filter_core"))
    kern.setCheckable(True)
    kern.setChecked(f[CORE])

    def kern_umschalten(an: bool):
        f[CORE] = an
        geaendert()
    kern.toggled.connect(kern_umschalten)

    koerper = _StayOpenMenu(tr("wardrobe.filter_body"), menu)
    for t in opts[BODY]:
        haken(koerper, W.BODIES.get(t, t), BODY, t)
    koerper.setEnabled(bool(opts[BODY]))
    menu.addMenu(koerper)

    modder = _StayOpenMenu(tr("wardrobe.filter_author"), menu)
    eintraege = [haken(modder, a or tr("wardrobe.filter_unknown"), AUTHOR, a)
                 for a in opts[AUTHOR]]
    if len(eintraege) >= _SEARCH_FROM:
        feld = QLineEdit(modder)
        feld.setPlaceholderText(tr("wardrobe.filter_search"))
        feld.setClearButtonEnabled(True)

        def suchen(text: str):
            text = text.casefold().strip()
            for a in eintraege:
                a.setVisible(not text or text in a.data().casefold())
        feld.textChanged.connect(suchen)
        platz = QWidgetAction(modder)
        platz.setDefaultWidget(feld)
        modder.insertAction(eintraege[0], platz)
        modder.insertSeparator(eintraege[0])
    modder.setEnabled(bool(eintraege))
    menu.addMenu(modder)

    menu.addSeparator()
    loeschen = menu.addAction(tr("wardrobe.filter_clear"))
    loeschen.setEnabled(count(f) > 0)

    def alles_weg(_checked=False):
        for k in _LISTS:
            f[k].clear()
        f[CORE] = False
        geaendert()
    loeschen.triggered.connect(alles_weg)
    return menu


# ── Default: an/aus je Profil ────────────────────────────────────────

def where_parts(where) -> list[tuple[str, str]]:
    """[(Text, Theme-Farbe)] für die Spalte „Passt“ in Default:
    ``● eve`` in „ok“, ``○ ebb`` in „txt3“, dazwischen ``·`` blass."""
    teile: list[tuple[str, str]] = []
    for i, (profil, an) in enumerate(where):
        if i:
            teile.append((" · ", _OFF))
        teile.append((("● " if an else "○ ") + profil, _ON if an else _OFF))
    return teile


def where_tip(where) -> str:
    return "\n".join(tr("wardrobe.where_on" if an else "wardrobe.where_off", profile=p)
                     for p, an in where)


class WhereDelegate(QStyledItemDelegate):
    """Malt in Default die Profile einzeln in ihrer Farbe (an / aus).
    *colors*: {"ok", "txt3", "txt": QColor} -- setzt der Bereich beim Füllen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.colors = {_ON: QColor(theme_color(_ON, "#4caf50")),
                       _OFF: QColor(theme_color(_OFF, "#9e9e9e")),
                       _SEL: QColor(theme_color(_SEL, "#e0e0e0"))}

    def sizeHint(self, option, index):
        groesse = super().sizeHint(option, index)
        where = index.data(WHERE_ROLE)
        if where:
            # Breite wie gemalt („● ebb · ○ eve“), nicht wie der Text der Zelle
            text = "".join(t for t, _f in where_parts(where))
            alt = option.fontMetrics.horizontalAdvance(index.data(Qt.ItemDataRole.DisplayRole) or "")
            groesse.setWidth(groesse.width() - alt + option.fontMetrics.horizontalAdvance(text) + 4)
        return groesse

    def paint(self, painter, option, index):
        where = index.data(WHERE_ROLE)
        if not where:
            super().paint(painter, option, index)
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        stil = opt.widget.style() if opt.widget is not None else QApplication.style()
        stil.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        feld = stil.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, opt.widget)
        fm = opt.fontMetrics
        farben = self.colors
        if opt.state & QStyle.StateFlag.State_Selected:
            # Wie die übrigen Spalten der Auswahl (QSS ::item:selected → txt);
            # ● / ○ zeigen an und aus weiter
            text = self.colors[_SEL]
            farben = {_ON: text, _OFF: text}
        painter.save()
        painter.setFont(opt.font)
        x = feld.left() + 2
        for text, farbe in where_parts(where):
            rest = feld.right() - x
            if rest <= 0:
                break
            breite = fm.horizontalAdvance(text)
            if breite > rest:
                text = fm.elidedText(text, Qt.TextElideMode.ElideRight, rest)
                breite = rest
            painter.setPen(farben[farbe])
            painter.drawText(QRect(x, feld.top(), breite, feld.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
            x += breite
        painter.restore()
