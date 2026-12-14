"""Zugeklappte Leisten schweben unten links über der Mod-Liste.

Ist die Einstellung „Leisten nach links einklappen“ an, steht eine
zugeklappte Leiste (ACU-Presets, Kleiderschrank) nicht mehr in ihrem
Bereich unter der Liste, sondern in diesem Dock über der Liste. Ihr
Bereich ist dann 0 hoch -- die Liste geht bis ganz nach unten. Beim
Aufklappen kehrt die Leiste in ihren Bereich zurück.
"""

from __future__ import annotations

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QTimer
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from anvil.widgets.collapsible_bar import CollapsibleSectionBar, slide_enabled

_ABSTAND = 4  # zwischen den Leisten und zum unteren Rand der Liste


class SlideDock(QWidget):
    """Schwebende Ablage für zugeklappte Leisten. Kein eigener Hintergrund;
    die Maske lässt Klicks neben den Leisten zur Liste durch."""

    def __init__(self, view: QWidget, tree, splitter: QSplitter) -> None:
        super().__init__(view)
        self._view = view
        self._tree = tree
        self._splitter = splitter
        # (Leiste, Bereich, Mindesthöhe des Bereichs)
        self._eintraege: list[tuple[CollapsibleSectionBar, QWidget, int]] = []
        self._umzug_geplant = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(_ABSTAND)
        tree.installEventFilter(self)
        tree.viewport().installEventFilter(self)
        CollapsibleSectionBar._slide_listeners.add(self)
        self.hide()

    # ── Öffentlich ──────────────────────────────────────────────────

    def add(self, bar: CollapsibleSectionBar, container: QWidget) -> None:
        self._eintraege.append((bar, container, container.minimumHeight()))
        container.installEventFilter(self)
        bar.installEventFilter(self)
        bar.state_applied.connect(self.update_all)
        self.update_all()

    def is_docked(self, container: QWidget) -> bool:
        return any(c is container and b._docked for b, c, _ in self._eintraege)

    def slide_changed(self) -> None:
        """Einstellung umgeschaltet (refresh_slide)."""
        self.update_all()

    def update_all(self) -> None:
        """Für jede Leiste entscheiden: schwebend oder in ihrem Bereich.

        Die Höhen werden sofort gesetzt; umgehängt wird die Leiste erst im
        nächsten Durchlauf -- nie mitten in ihrem eigenen Mausklick."""
        an = slide_enabled()
        for bar, container, mindest in self._eintraege:
            soll = (an and bar._slide_left and bar.collapsed
                    and not container.isHidden())
            if soll:
                if not bar._docked:
                    bar._docked = True
                container.setMinimumHeight(0)
                container.setMaximumHeight(0)
                self._give_space_to_list(container)
            elif bar._docked:
                bar._docked = False
                container.setMinimumHeight(mindest)
                container.setMaximumHeight(
                    bar._bar_height if bar.collapsed else bar._max_expanded_height)
            self._set_handle(container, not bar._docked)
        if not self._umzug_geplant:
            self._umzug_geplant = True
            QTimer.singleShot(0, self, self._move_bars)

    # ── Intern ──────────────────────────────────────────────────────

    def _give_space_to_list(self, container: QWidget) -> None:
        i = self._splitter.indexOf(container)
        if i <= 0:
            return
        groessen = self._splitter.sizes()
        if groessen[i] > 0:
            groessen[0] += groessen[i]
            groessen[i] = 0
            self._splitter.setSizes(groessen)

    def _set_handle(self, container: QWidget, sichtbar: bool) -> None:
        i = self._splitter.indexOf(container)
        if i <= 0 or container.isHidden():
            return
        griff = self._splitter.handle(i)
        if griff is not None and griff.isVisibleTo(self._splitter) != sichtbar:
            griff.setVisible(sichtbar)

    def _move_bars(self) -> None:
        self._umzug_geplant = False
        lay = self.layout()
        for bar, container, _ in self._eintraege:
            if bar._press_y is not None:
                # Maus hält die Leiste noch: später nochmal
                self._umzug_geplant = True
                QTimer.singleShot(50, self, self._move_bars)
                continue
            if bar._docked and bar.parentWidget() is not self:
                lay.addWidget(bar)
                self._sort_layout()
                bar.show()
            elif not bar._docked and bar.parentWidget() is self:
                lay.removeWidget(bar)
                container.layout().insertWidget(0, bar)
                bar.show()
        # Reihenfolge wie im Splitter: oben, was oben stand
        self._place()

    def _sort_layout(self) -> None:
        lay = self.layout()
        angedockt = [b for b, _, _ in self._eintraege if b.parentWidget() is self]
        for b in angedockt:
            lay.removeWidget(b)
        for b in angedockt:
            lay.addWidget(b)

    def _place(self) -> None:
        """Unten links über die sichtbare Fläche der Liste legen."""
        angedockt = [b for b, _, _ in self._eintraege
                     if b.parentWidget() is self and b._docked]
        if not angedockt or not self._tree.isVisible():
            self.hide()
            return
        vp = self._tree.viewport()
        ecke = vp.mapTo(self._view, QPoint(0, 0))
        breite = vp.width()
        self.layout().activate()
        hoehe = self.layout().sizeHint().height()
        self.setGeometry(ecke.x(), ecke.y() + vp.height() - hoehe - _ABSTAND,
                         breite, hoehe)
        self.layout().activate()
        self._update_mask()
        self.show()
        self.raise_()

    def _update_mask(self) -> None:
        bereich = QRegion()
        for b, _, _ in self._eintraege:
            if b.parentWidget() is self and not b.isHidden():
                bereich = bereich.united(QRegion(b.geometry()))
        if bereich.isEmpty():
            self.clearMask()
        else:
            self.setMask(bereich)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        art = event.type()
        if not shiboken6.isValid(self._tree):
            return False  # beim Beenden
        if obj is self._tree or obj is self._tree.viewport():
            if art in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show):
                if not self._umzug_geplant:
                    self._place()
        elif any(obj is c for _, c, _ in self._eintraege):
            if art in (QEvent.Type.Show, QEvent.Type.Hide):
                self.update_all()
        elif isinstance(obj, CollapsibleSectionBar) and obj.parentWidget() is self:
            if art in (QEvent.Type.Resize, QEvent.Type.Move):
                self._update_mask()
        return super().eventFilter(obj, event)
