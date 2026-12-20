"""Mod-Liste: Bereiche unter der Liste (Aufklappen, Ziehen, Hoehen)."""

from PySide6.QtWidgets import QSplitterHandle
from PySide6.QtCore import Qt, QTimer, QEvent

from anvil.widgets._mod_list.common import (
    _SECTION_AUTO_HEIGHT,
    _SECTION_BAR_HEIGHT,
    _SECTION_OPEN_HEIGHT,
    _TREE_MIN_VISIBLE,
)


class _SectionsMixin:
    def _drag_section(self, container, versatz: int) -> None:
        """Bereich mitziehen, waehrend die Maustaste auf der Leiste haelt.

        *versatz* ist die Verschiebung seit dem Aufsetzen, negativ heisst
        nach oben. Nach oben ziehen macht den Bereich groesser -- die
        Leiste wandert mit dem Zeiger, so wie man es erwartet.

        Ein zugeklappter Bereich hat Mindest- und Hoechsthoehe gleich und
        laesst sich nicht dehnen. Wer ihn nach oben zieht, will ihn
        offensichtlich sehen, also wird er dabei aufgeklappt.
        """
        i = self._splitter.indexOf(container)
        if i <= 0:
            return
        dock = getattr(self, "_slide_dock", None)
        if dock is not None and dock.is_docked(container):
            return  # schwebender Stummel: Ziehen tut nichts
        if self._start_sizes is None:
            self._start_sizes = self._splitter.sizes()
            self._drag_container = container

        groessen = list(self._start_sizes)
        if len(groessen) <= i:
            return
        # Der Platz kommt immer aus der Mod-Liste, nicht vom Nachbar-
        # bereich: sonst schrumpft beim Aufziehen des einen der andere.
        wachstum = -versatz
        wachstum = max(wachstum, container.minimumHeight() - groessen[i])
        wachstum = min(wachstum, groessen[0] - self._tree.minimumHeight())
        leiste = self._section_bar(container)
        if leiste.collapsed:
            if wachstum <= 0:
                return
            leiste.expand()
        groessen[i] += wachstum
        groessen[0] -= wachstum
        self._splitter.setSizes(groessen)
        self._update_lower_trees()

    def _end_section_drag(self) -> None:
        """Leiste losgelassen: zu klein gezogen klappt zu, sonst Hoehe merken."""
        container = self._drag_container
        self._start_sizes = None
        self._drag_container = None
        if container is not None:
            self._settle_after_drag(container)

    def _settle_after_drag(self, container, merken: bool = True) -> None:
        if container.isHidden() or self._section_bar(container).collapsed:
            return
        h = self._splitter.sizes()[self._splitter.indexOf(container)]
        if h <= self._min_visible(container):
            # Offen, aber ohne sichtbare Zeile hilft niemandem
            self._section_bar(container).set_collapsed(True)
            self._close_section(container)
            zu = getattr(container, "on_drag_closed", None)
            if zu is not None:
                zu()
        elif merken:
            self._open_heights[container] = h
            speichern = getattr(container, "save_height", None)
            if speichern is not None:
                speichern(h)

    def _min_visible(self, container) -> int:
        """Höhe, bei der im Bereich keine Zeile zu sehen ist (ein Bereich kann
        sie mit ``min_visible`` erhöhen)."""
        mehr = getattr(container, "min_visible", None)
        return mehr(_TREE_MIN_VISIBLE) if mehr is not None else _TREE_MIN_VISIBLE

    def _lower_sections(self):
        bereiche = [(self._ps_container, self._ps_label, self._ps_tree),
                    (self._fw_container, self._fw_label, self._fw_tree),
                    (self._wr_container, self._wr_container.bar,
                     self._wr_container.content)]
        # Ein Bereich im eigenen Kasten gehoert nicht mehr zum Splitter
        return tuple(b for b in bereiche if self._splitter.indexOf(b[0]) >= 0)

    def _section_bar(self, container):
        if container is self._ps_container:
            return self._ps_label
        if container is self._wr_container:
            return self._wr_container.bar
        return self._fw_label

    def _on_section_toggled(self, container, offen: bool) -> None:
        """Nach einem Klick auf die Leiste die Hoehen selbst setzen.

        Qt hebt beim Aufklappen nur die Hoechstgrenze auf und laesst den
        Bereich so hoch wie die Leiste; beim Zuklappen verteilt es den
        frei gewordenen Platz auch an den Nachbarbereich.
        """
        # Beim Ziehen regelt _drag_section die Groesse selbst
        if self._start_sizes is not None or self._splitter.indexOf(container) < 0:
            return
        if offen:
            if not self._open_section(container):
                # Kein Platz, in dem man etwas sehen koennte
                self._section_bar(container).set_collapsed(True)
        else:
            self._close_section(container)
        self._update_lower_trees()

    def _open_section(self, container, ziel: int | None = None) -> bool:
        """*ziel*, sonst fester Anteil (open_share), gemerkte Hoehe oder 220 px geben. Den Platz gibt die Mod-Liste
        bis auf ihren Rest, danach der offene Nachbar, solange seine Liste
        sichtbar bleibt. False, wenn es fuer eine sichtbare Liste nicht reicht.
        """
        groessen = self._splitter.sizes()
        gesamt = sum(groessen)
        i = self._splitter.indexOf(container)
        if ziel is None and getattr(container, "save_height", None) is not None \
                and getattr(container, "open_share", None) is None \
                and container in self._open_heights:
            ziel = min(self._open_heights[container], groessen[0] + groessen[i] - self._tree.minimumHeight())
        if ziel is None:
            anteil = getattr(container, "open_share", None)
            # Anteil vom Platz, den Liste und Bereich jetzt haben -- offene
            # Nachbarn behalten ihre Hoehe
            if anteil:
                eigen = groessen[0] + groessen[i]
                ziel = round(eigen * anteil)
                # Der Liste bleiben 120 px -- reicht der Rest nicht zum Sehen,
                # gibt wie sonst der offene Nachbar ab
                if eigen - self._tree.minimumHeight() > self._min_visible(container):
                    ziel = min(ziel, eigen - self._tree.minimumHeight())
            else:
                ziel = self._open_heights.get(container, _SECTION_OPEN_HEIGHT)
        groessen[i] = ziel
        fehlt = sum(groessen[1:]) + self._tree.minimumHeight() - gesamt
        for bereich, leiste, _ in self._lower_sections():
            j = self._splitter.indexOf(bereich)
            if fehlt <= 0 or j == i or leiste.collapsed or bereich.isHidden():
                continue
            weg = min(fehlt, max(0, groessen[j] - self._min_visible(bereich) - 1))
            groessen[j] -= weg
            fehlt -= weg
        if fehlt > 0:
            groessen[i] -= fehlt
        if groessen[i] <= self._min_visible(container):
            return False
        groessen[0] = gesamt - sum(groessen[1:])
        self._splitter.setSizes(groessen)
        return True

    def _close_section(self, container) -> None:
        """Auf Leistenhoehe, den Platz bekommt die Mod-Liste zurueck."""
        groessen = self._splitter.sizes()
        i = self._splitter.indexOf(container)
        # Schwebt die Leiste über der Liste, ist der Bereich 0 hoch
        ziel = min(_SECTION_BAR_HEIGHT, container.maximumHeight())
        groessen[0] += groessen[i] - ziel
        groessen[i] = ziel
        self._splitter.setSizes(groessen)

    def _ensure_section_room(self) -> None:
        """Nach dem Einblenden: Hoehen der Bereiche festlegen.

        Ein offener Bereich, der zum ersten Mal erscheint, bekommt 130 px
        statt Qts Schaetzung (ausgeblendet behaelt Qt die Hoehe). Spaeter
        bekommt nur ein offener Bereich ohne sichtbare Zeile Platz:
        gemerkte Hoehe, sonst 130 px.
        Klappt nichts zu -- das bleibt dem Benutzer ueberlassen. Wo auch so
        kein Platz ist, blendet _update_lower_trees nur die Liste aus.
        """
        for bereich, leiste, _ in self._lower_sections():
            if bereich.isHidden():
                continue
            # Zum ersten Mal sichtbar: Qt hat die Hoehe nur geraten
            neu = bereich not in self._eingerichtet
            self._eingerichtet.add(bereich)
            if leiste.collapsed:
                continue
            # Startwert, aber nie so klein, dass keine Zeile zu sehen ist
            start = max(_SECTION_AUTO_HEIGHT, self._min_visible(bereich) + 40)
            if neu:
                # Bereich mit eigener Höhe (Kleiderschrank im Haupt-Profil): die nehmen
                eigen = getattr(bereich, "save_height", None) is not None
                self._open_section(bereich, None if eigen else start)
            elif self._splitter.sizes()[
                    self._splitter.indexOf(bereich)] <= self._min_visible(bereich):
                self._open_section(bereich, self._open_heights.get(bereich, start))
        self._update_lower_trees()

    def _on_lower_splitter_moved(self, _pos: int = 0, _index: int = 0) -> None:
        """Griff wird gezogen -- gemerkt wird erst beim Loslassen."""
        self._update_lower_trees()

    def _update_lower_trees(self) -> None:
        """Hide/show the lower trees based on available space (respects collapsed state)."""
        for bereich, leiste, liste in self._lower_sections():
            # Versteckte Bereiche haben keine echte Hoehe
            if not leiste.collapsed and not bereich.isHidden():
                liste.setVisible(bereich.height() > self._min_visible(bereich))

    def eventFilter(self, obj, event) -> bool:
        art = event.type()
        if obj in (self._ps_container, self._fw_container, self._wr_container):
            if art == QEvent.Type.Resize:
                # Auch beim Groesser-/Kleinerwerden des Fensters
                self._update_lower_trees()
            elif art == QEvent.Type.Show:
                # Eingeblendet oder Fenster erstmals gezeigt. Qt verteilt
                # den Platz erst im naechsten Durchlauf.
                QTimer.singleShot(0, self, self._ensure_section_room)
        elif (art in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease)
              and isinstance(obj, QSplitterHandle)
              and obj.splitter() is self._splitter
              and event.button() == Qt.MouseButton.LeftButton):
            if art == QEvent.Type.MouseButtonPress:
                self._griff_start = self._splitter.sizes()
            else:
                self._on_handle_released(self._splitter.indexOf(obj))
        return super().eventFilter(obj, event)

    def _on_handle_released(self, griff: int) -> None:
        """Griff losgelassen: dieselbe Regel wie an der Leiste.

        Gemerkt wird nur bei den zwei Bereichen am Griff. Einen weiter
        entfernten Bereich kann Qt mitgeschoben haben -- der klappt zu,
        wenn er dabei zu klein wurde, behaelt aber seine gemerkte Hoehe.
        """
        vorher, self._griff_start = self._griff_start, None
        jetzt = self._splitter.sizes()
        if vorher is None:
            return
        for bereich, _, _ in self._lower_sections():
            i = self._splitter.indexOf(bereich)
            # Nur geklickt statt gezogen: nichts hat sich veraendert
            if jetzt[i] != vorher[i]:
                self._settle_after_drag(bereich, merken=i in (griff - 1, griff))
        self._update_lower_trees()
