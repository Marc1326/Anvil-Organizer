"""Mod-Liste beim Suchen: zeigt sie wieder mehr (Text gelöscht, Filter aus),
bleibt der Treffer an seiner Stelle, statt dass die Liste oben steht."""

from anvil.widgets._mod_list.drop_target import _visible_separator


def _name(proxy, zeile: int) -> str:
    quelle = proxy.mapToSource(proxy.index(zeile, 0)).row()
    return proxy.sourceModel()._rows[quelle].folder_name


def _top(view, zeile: int) -> int | None:
    """Oberkante der Proxy-Zeile, None außerhalb des Sichtbaren."""
    r = view.visualRect(view.model().index(zeile, 0))
    return r.top() if r.isValid() and 0 <= r.top() < view.viewport().height() else None


def pick(view, alt: tuple[str, int] | None) -> tuple[str, int] | None:
    """(Ordnername, Höhe) der Zeile, an der man gerade ist: die gewählte, sonst die
    gemerkte, sonst der oberste Treffer. Ist nichts zu sehen, bleibt *alt*."""
    proxy = view.model()
    wahl = view.currentIndex()
    if wahl.isValid() and view.selectionModel().isRowSelected(wahl.row(), wahl.parent()):
        y = _top(view, wahl.row())
        if y is not None:
            return _name(proxy, wahl.row()), y
    oben = view.indexAt(view.viewport().rect().topLeft())
    erste = None
    for zeile in range(oben.row() if oben.isValid() else 0, proxy.rowCount()):
        y = _top(view, zeile)
        if y is None:
            if erste is None:
                continue                  # oben angeschnitten
            break
        name = _name(proxy, zeile)
        if alt and name == alt[0]:
            return name, y
        # Ein Trenner, der nur wegen seiner Mods dasteht, ist kein Treffer
        quelle = proxy.mapToSource(proxy.index(zeile, 0)).row()
        treffer = not proxy.has_text_filter() or not proxy._is_sep(quelle) \
            or proxy._sep_name_fits(quelle)
        if erste is None or (treffer and not erste[2]):
            erste = (name, y, treffer)
    return erste[:2] if erste else alt


def restore(view, anker: tuple[str, int] | None) -> None:
    if anker is None:
        return
    proxy = view.model()
    zeilen = proxy.sourceModel()._rows
    quelle = next((i for i, r in enumerate(zeilen) if r.folder_name == anker[0]), -1)
    if quelle < 0:
        return
    idx = proxy.mapFromSource(proxy.sourceModel().index(quelle, 0))
    if not idx.isValid():                 # in einem zugeklappten Trenner
        idx = proxy.index(_visible_separator(proxy, quelle), 0)
        if not idx.isValid():
            return
    view.scrollTo(idx)
    sb = view.verticalScrollBar()
    sb.setValue(sb.value() + view.visualRect(idx).top() - anker[1])
