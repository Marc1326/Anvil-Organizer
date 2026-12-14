"""Zugeklappte Leisten schweben unten links über der Mod-Liste.

Ist die Einstellung „Leisten nach links einklappen“ an, steht eine
zugeklappte Leiste (ACU-Presets, Kleiderschrank) nicht mehr in ihrem
Bereich unter der Liste, sondern in diesem Dock über der Liste. Ihr
Bereich ist dann 0 hoch -- die Liste geht bis ganz nach unten. Beim
Aufklappen kehrt die Leiste in ihren Bereich zurück.
"""

from __future__ import annotations

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QApplication, QSplitter, QSplitterHandle, QVBoxLayout, QWidget

from anvil.widgets.collapsible_bar import CollapsibleSectionBar, slide_enabled

_ABSTAND = 4  # zwischen den Leisten und zum unteren Rand der Liste
_MAX_WARTEN = 20  # so oft (je 50 ms) auf das Loslassen der Maus warten


class _FlatHandle(QSplitterHandle):
    """Griff, der 0 px hoch wird, solange sein Bereich angedockt ist.
    Verstecken hält nicht: der Splitter blendet Griffe bei jedem
    Neuberechnen wieder ein."""

    def __init__(self, orientation, parent) -> None:
        super().__init__(orientation, parent)
        self.flat = False

    def sizeHint(self) -> QSize:  # noqa: N802
        if self.flat:
            return QSize(0, 0)
        return super().sizeHint()


class DockSplitter(QSplitter):
    """Splitter unter der Mod-Liste, dessen Griffe flach werden können."""

    def createHandle(self) -> QSplitterHandle:  # noqa: N802
        return _FlatHandle(self.orientation(), self)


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
        self._warten = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(_ABSTAND)
        tree.installEventFilter(self)
        tree.viewport().installEventFilter(self)
        CollapsibleSectionBar._slide_listeners.add(self)
        drag = getattr(tree, "drag_active", None)
        if drag is not None:
            drag.connect(self._on_drag)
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
            vorher = bar._docked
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
            if bar._docked != vorher:  # laufende Hover-Überblendung nicht abwürgen
                bar.update_opacity(animate=False)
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
        if not isinstance(griff, _FlatHandle) or griff.flat == (not sichtbar):
            return
        griff.flat = not sichtbar
        griff.setEnabled(sichtbar)   # flach: kein Ziehen, kein Größen-Zeiger
        griff.updateGeometry()
        self._splitter.refresh()

    def _on_drag(self, aktiv: bool) -> None:
        """Beim Ziehen über die Liste lassen die Leisten die Maus durch --
        sonst bricht das Rollen am Stummel ab und Ablegen geht dort nicht."""
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, aktiv)
        for bar, _, _ in self._eintraege:
            if bar.parentWidget() is self:
                bar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, aktiv)

    def _move_bars(self) -> None:
        self._umzug_geplant = False
        lay = self.layout()
        wartet = False
        umgehaengt = []
        for bar, container, _ in self._eintraege:
            if bar._press_y is not None:
                if (self._warten < _MAX_WARTEN
                        or QApplication.mouseButtons() != Qt.MouseButton.NoButton):
                    # Maus hält die Leiste noch: später nochmal
                    self._warten += 1
                    wartet = True
                    if not self._umzug_geplant:
                        self._umzug_geplant = True
                        QTimer.singleShot(50, self, self._move_bars)
                    continue
                # Das Loslassen kam nie an (z. B. ein Dialog dazwischen)
                bar._press_y = None
                bar._zieht = False
            if bar._docked and bar.parentWidget() is not self:
                lay.addWidget(bar)
                self._sort_layout()
                bar.show()
            elif not bar._docked and bar.parentWidget() is self:
                lay.removeWidget(bar)
                container.layout().insertWidget(0, bar)
                bar.show()
            else:
                continue
            umgehaengt.append(bar)
        if not wartet:
            self._warten = 0
        # Reihenfolge wie im Splitter: oben, was oben stand
        self._place()
        for bar in umgehaengt:
            # Die Leiste steht jetzt woanders: Hover nach Qts Stand neu setzen
            if bar.isVisible():
                bar._hover = bar.underMouse()
                bar._apply_slide(animate=False)
            bar.update_opacity(animate=False)

    def _sort_layout(self) -> None:
        lay = self.layout()
        angedockt = [b for b, _, _ in self._eintraege if b.parentWidget() is self]
        for b in angedockt:
            lay.removeWidget(b)
        for b in angedockt:
            lay.addWidget(b)

    def _place(self) -> None:
        """Unten links über die sichtbare Fläche der Liste legen."""
        if not (shiboken6.isValid(self._view) and shiboken6.isValid(self._tree)):
            return
        angedockt = [b for b, _, _ in self._eintraege
                     if b.parentWidget() is self and b._docked]
        if not angedockt or not self._tree.isVisible():
            self.hide()
            self._tree.set_extra_bottom(0)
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
        # Die letzten Mods lassen sich über die Leisten hinaus hochrollen
        self._tree.set_extra_bottom(hoehe + _ABSTAND)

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
        if not (shiboken6.isValid(self) and shiboken6.isValid(self._view)
                and shiboken6.isValid(self._tree)):
            return False  # beim Beenden: die Liste wird gerade abgebaut
        if obj is self._tree or obj is self._tree.viewport():
            if art in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show):
                if not self._umzug_geplant:
                    self._place()
        elif any(obj is c for _, c, _ in self._eintraege):
            if art in (QEvent.Type.Show, QEvent.Type.Hide):
                self.update_all()
                if art == QEvent.Type.Show:
                    # Der Splitter gibt einem eingeblendeten Bereich erst danach
                    # seine alte Höhe zurück -- dann noch einmal auf 0
                    QTimer.singleShot(0, self, self.update_all)
        elif isinstance(obj, CollapsibleSectionBar) and obj.parentWidget() is self:
            if art in (QEvent.Type.Resize, QEvent.Type.Move):
                self._update_mask()
        return super().eventFilter(obj, event)
