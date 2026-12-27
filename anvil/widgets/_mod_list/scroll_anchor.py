"""Mod-Liste beim Suchen: zeigt sie wieder mehr (Text gelöscht, Filter aus),
bleibt der Treffer an seiner Stelle, statt dass die Liste oben steht."""

from dataclasses import dataclass

from anvil.widgets._mod_list.drop_target import _visible_separator


@dataclass
class Anchor:
    name: str
    y: int              # wo die Zeile stehen soll (kurze Listen rollen nicht weit genug)


def watch(view) -> None:
    """Merkt sich für die Suche: zuletzt umgeklappter Trenner, von Hand gerollt?"""
    view.toggled_separator = ""
    view.rolled = False
    view.verticalScrollBar().actionTriggered.connect(lambda _a: setattr(view, "rolled", True))


def _top(view, zeile: int) -> int | None:
    """Oberkante der Proxy-Zeile, None außerhalb des Sichtbaren."""
    r = view.visualRect(view.model().index(zeile, 0))
    return r.top() if r.isValid() and 0 <= r.top() < view.viewport().height() else None


def _rank(proxy, quelle: int) -> int:
    """Wie gut die Zeile zum Suchtext passt, 0 am besten. Ein passender Trenner geht
    vor Mods; einer, der nur wegen seiner Mods dasteht, ist kein Treffer."""
    if not proxy.has_text_filter() or quelle >= len(proxy._mod_entries):
        return 0
    text = proxy._filter_text.strip().lower()
    name = proxy._mod_names(proxy._mod_entries[quelle])[0].lower()
    if proxy._is_sep(quelle):
        if not proxy._sep_name_fits(quelle):
            return 9
        return 0 if name == text else 2 if name.startswith(text) else 3
    return 1 if name == text else 4 if name.startswith(text) else 5


def is_new_search(alt: str, neu: str) -> bool:
    """Getippt oder ersetzt, nicht nur Buchstaben gelöscht."""
    return bool(neu.strip()) and neu != alt and neu not in alt


def selected_name(view) -> str:
    """Gewählte Zeile, sonst der eben auf- oder zugeklappte Trenner."""
    wahl = view.currentIndex()
    if not wahl.isValid() or not view.selectionModel().isRowSelected(wahl.row(), wahl.parent()):
        return view.toggled_separator
    proxy = view.model()
    return proxy.sourceModel()._rows[proxy.mapToSource(wahl).row()].folder_name


def show_best(view) -> None:
    """Neuer Suchtext: Treffer von oben zeigen, den besten auf jeden Fall."""
    view.rolled = False
    view.scrollToTop()
    proxy = view.model()
    if not proxy.rowCount():
        return
    beste = min(range(proxy.rowCount()),
                key=lambda z: _rank(proxy, proxy.mapToSource(proxy.index(z, 0)).row()))
    r = view.visualRect(proxy.index(beste, 0))
    if r.top() < 0 or r.bottom() >= view.viewport().height():
        view.scrollTo(proxy.index(beste, 0), view.ScrollHint.PositionAtTop)


def pick(view, alt: Anchor | None, keep: bool, vor_suche: str = "") -> Anchor | None:
    """Die Zeile, an der man gerade ist: die gewählte, sonst (*keep*, beim
    Weiterlöschen) die gemerkte, sonst der beste Treffer. Ist nichts zu sehen,
    bleibt *alt*. *vor_suche*: war schon vor der Suche gewählt, zählt nicht."""
    proxy = view.model()
    zeilen = proxy.sourceModel()._rows

    gerollt, view.rolled = view.rolled, False

    def anker(zeile, y):
        return Anchor(zeilen[proxy.mapToSource(proxy.index(zeile, 0)).row()].folder_name, y)

    gewaehlt = selected_name(view)
    if gewaehlt == vor_suche:
        gewaehlt = ""
    # Beim Löschen weder gerollt noch etwas anderes gewählt: die Stelle gilt weiter
    if keep and alt and not gerollt and gewaehlt in ("", alt.name):
        return alt
    if gewaehlt:
        for zeile in range(proxy.rowCount()):
            if zeilen[proxy.mapToSource(proxy.index(zeile, 0)).row()].folder_name == gewaehlt:
                y = _top(view, zeile)
                if y is not None:
                    return anker(zeile, y)
                break
    oben = view.indexAt(view.viewport().rect().topLeft())
    beste = None
    for zeile in range(oben.row() if oben.isValid() else 0, proxy.rowCount()):
        y = _top(view, zeile)
        if y is None:
            if beste is None:
                continue                  # oben angeschnitten
            break
        quelle = proxy.mapToSource(proxy.index(zeile, 0)).row()
        if keep and alt and zeilen[quelle].folder_name == alt.name:
            return anker(zeile, y)
        rang = _rank(proxy, quelle)
        if beste is None or rang < beste[0]:
            beste = (rang, zeile, y)
    return anker(*beste[1:]) if beste else alt


def restore(view, anker: Anchor | None) -> None:
    if anker is None:
        return
    proxy = view.model()
    zeilen = proxy.sourceModel()._rows
    quelle = next((i for i, r in enumerate(zeilen) if r.folder_name == anker.name), -1)
    if quelle < 0:
        return
    idx = proxy.mapFromSource(proxy.sourceModel().index(quelle, 0))
    if not idx.isValid():                 # in einem zugeklappten Trenner
        idx = proxy.index(_visible_separator(proxy, quelle), 0)
        if not idx.isValid():
            return
    view.scrollTo(idx)
    sb = view.verticalScrollBar()
    sb.setValue(sb.value() + view.visualRect(idx).top() - anker.y)
