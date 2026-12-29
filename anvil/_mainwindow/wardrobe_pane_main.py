"""Haupt-Profil: der Kleiderschrank als Bereich unter der Mod-Liste.

Die Kleidung liegt im Profil „Kleiderschrank“ (Spint). Der Bereich zeigt sie,
egal in welchem Profil man gerade ist, und schaltet sie dort -- An/Aus steht in
``Kleiderschrank/active_mods.json``, die Körper-IDs in ``wardrobe_ids.json``.
"""

from __future__ import annotations

from PySide6.QtCore import QTimer

from anvil.core import shared_mods
from anvil.core import wardrobe as W
from anvil.core import wardrobe_addons as A
from anvil.core import wardrobe_ids as I
from anvil.core import wardrobe_places as P
from anvil.core.main_profile import WARDROBE_PROFILE as WARDROBE
from anvil.core.mod_list_io import read_active_mods, write_active_mods
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil.widgets.mod_list import FOLDER_ROLE
from anvil._mainwindow.helpers import _active_instance_paths, _main



def _walk(baum):
    """Alle Zeilen (auch Zusätze und Unterfächer)."""
    for eintrag in baum:
        for z in eintrag[1]:
            yield z
            yield from z.get("children") or []
        for unter in (eintrag[2] if len(eintrag) > 2 else []):
            yield from _walk([unter])


def _keep(baum, behalten) -> list:
    """Nur Zeilen, für die *behalten* gilt; leere Fächer fallen weg."""
    neu = []
    for eintrag in baum:
        zeilen = []
        for z in eintrag[1]:
            if not behalten(z):
                continue
            if z.get("children"):
                z["children"] = [k for k in z["children"] if behalten(k)]
            zeilen.append(z)
        kinder = _keep(eintrag[2] if len(eintrag) > 2 else [], behalten)
        if zeilen or kinder:
            neu.append((eintrag[0], zeilen, kinder))
    return neu


class _WardrobePaneMainMixin:

    def _wm_on(self) -> bool:
        return bool(self._wp_on() and self._current_instance_path is not None
                    and not self._wp_here())

    def _wm_setup(self, pane) -> None:
        """Einmal je Bereich: Höhe merken, Seitenleiste, Körper-Knopf weg."""
        if getattr(pane, "_wm_ready", False):
            return
        pane._wm_ready = True
        self._wm_first_open = True
        pane.tree.currentItemChanged.connect(lambda *_: self._wm_details())
        pane.tree.itemClicked.connect(lambda *_: self._wm_details(True))
        # Klick in die Mod-Liste: das Kleid ist nicht mehr gewählt
        self._mod_list_view._tree.selectionModel().currentChanged.connect(
            lambda cur, _alt: cur.isValid() and pane.tree.clearSelection())
        self._mod_list_view._tree.pressed.connect(lambda _i: self._wm_list_pressed(pane))
        pane.bar.toggled.connect(self._wm_bar_toggled)

    def _wm_list_pressed(self, pane) -> None:
        """Klick in die Liste (auch auf die schon gewählte Zeile): sie zählt."""
        if pane.tree.selectedItems():
            pane.tree.clearSelection()
            self._details_timer.start()

    def _wm_list_min(self, offen: bool) -> None:
        """Offen deckt der Bereich die ganze Liste samt Spalten zu -- bis unter
        die Suche; nur dann darf die Liste fast ganz verschwinden.
        1 statt 0: bei 0 nähme Qt die Mindestgröße der Liste (Kopf + Zeile)."""
        from anvil.widgets.mod_list import _MOD_LIST_MIN
        ansicht = self._mod_list_view
        ansicht._tree.setMinimumHeight(1 if offen else _MOD_LIST_MIN)
        # Offen bekommt der Bereich den Zuwachs beim Vergrößern des Fensters
        i = ansicht._splitter.indexOf(ansicht.wardrobe)
        if i > 0:
            ansicht._splitter.setStretchFactor(0, 0 if offen else 1)
            ansicht._splitter.setStretchFactor(i, 1 if offen else 0)

    def _wm_reset(self, pane) -> None:
        """Beta-Weg (ohne Haupt-Profil): Bereich wieder wie immer."""
        if not getattr(pane, "_wm_mode", False):
            return
        pane._wm_mode = False
        self._wm_list_min(False)
        pane.on_drag_closed = None
        pane.bar.set_tool_allowed(pane.choose_body, _main(self, "_body_on", default=True))
        pane.bar.set_slide_left(True)
        pane.__dict__.pop("open_share", None)
        pane.save_height = None
        self._mod_list_view._open_heights.pop(pane, None)

    def _wm_apply_mode(self, pane) -> None:
        """Offen: ganze Höhe der Liste, bis unter die Suche."""
        pane._wm_mode = True
        self._wm_list_min(not pane.bar.collapsed)
        # Der Körper kommt im Haupt-Profil von den Körper-Knöpfen
        pane.bar.set_tool_allowed(pane.choose_body, False)
        # Leiste bleibt zugeklappt ganz stehen, fährt nicht nach links ein
        pane.bar.set_slide_left(False)
        # Aufklappen = immer ganz auf; Ziehen verkleinert nur bis zum Zuklappen
        pane.open_share = 1.0
        self._mod_list_view._open_heights.pop(pane, None)
        pane.save_height = lambda _hoehe: None
        pane.on_drag_closed = lambda: self._wm_bar_toggled(False)

    # ── Anzeigen ─────────────────────────────────────────────────────

    def _wm_split(self, visible_entries: list) -> list:
        pane = self._mod_list_view.wardrobe
        self._wardrobe_connect()
        self._wm_setup(pane)
        self._wm_apply_mode(pane)
        pane.setVisible(True)
        if getattr(self, "_wm_first_open", False):
            self._wm_first_open = False
            if not pane.bar.collapsed:
                # Offen gestartet: volle Höhe statt der Startgröße
                QTimer.singleShot(0, lambda: self._mod_list_view._open_section(pane))
        kleidung = set(self._wardrobe_settings()["mods"])
        self._wm_fill()
        return [e for e in visible_entries if e.name not in kleidung]

    def _wm_fill(self) -> None:
        pane = self._mod_list_view.wardrobe
        paths = _active_instance_paths(self)
        ordner = paths.profiles / WARDROBE
        s = self._wardrobe_settings()
        if not ordner.is_dir():
            pane.show_data([], "", tr("wardrobe.empty_hint"))
            return
        an = read_active_mods(ordner)
        daten = I.load(paths.profiles)
        tag = self._wi_tag()
        kleidung, zusaetze, eigene = self._wi_clothing(s, paths)
        drin = I.members(daten, tag, kleidung, zusaetze, eigene)
        von_hand = daten["ids"].get(tag, {}).get("in", set())
        alle = pane.show_all.isChecked()
        baum, _p, body, hier_tags, pins = self._wardrobe_data(True, WARDROBE, an)
        for z in _walk(baum):
            name = z["folder"]
            if name in von_hand and z["fit"] is None:
                z["fit"], z["fit_text"] = True, tr("wardrobe.fits")
            elif name in drin and name not in von_hand and z["fit"] is False:
                # gehört über einen passenden Zusatz dazu
                z["fit"], z["fit_text"] = True, tr("wardrobe.fits")
            if name not in drin:
                z["here"] = False      # „Alle zeigen“: grau (rot bleibt rot)
        if not alle:
            baum = _keep(baum, lambda z: z["folder"] in drin)
        fremd = [n for n in kleidung if n not in drin]
        pane.show_all.setText(tr("wardrobe.ids_show_all", count=len(fremd)) if fremd
                              else tr("wardrobe.show_all"))
        unpassend = W.unfitting(WARDROBE, body, hier_tags, pins)
        self._wr_misfit = [n for n in unpassend if n not in drin or n in von_hand]
        self._wm_misfit_on = [n for n in A.with_addons(s, self._wr_misfit) if n in an]
        status = ""
        if getattr(self, "_wr_worker", None) is not None:
            status = tr("wardrobe.scanning")
        else:
            status = tr("wardrobe.body_status", body=W.BODIES.get(tag, tag))
        # Nach dem Schalten: Stelle und gewähltes Kleid behalten
        gewaehlt = pane.tree.currentItem()
        gewaehlt = (gewaehlt.data(0, FOLDER_ROLE)
                    if gewaehlt is not None and gewaehlt.isSelected() else None)
        stelle = pane.tree.verticalScrollBar().value()
        pane.show_data(baum, status, hint="" if s["mods"] else tr("wardrobe.empty_hint"))
        self._wm_restore(pane, gewaehlt, stelle)
        pane.set_unfitting(len(self._wm_misfit_on))
        pane.set_busy(getattr(self, "_wr_worker", None) is not None)
        self._wardrobe_scan()

    @staticmethod
    def _wm_restore(pane, folder, stelle: int) -> None:
        if folder:
            from PySide6.QtWidgets import QTreeWidgetItemIterator
            it = QTreeWidgetItemIterator(pane.tree)
            while it.value() is not None:
                if it.value().data(0, FOLDER_ROLE) == folder:
                    # still: die Seitenleiste soll nicht zurückspringen
                    from PySide6.QtCore import QSignalBlocker
                    pane.tree.setAutoScroll(False)
                    with QSignalBlocker(pane.tree):
                        pane.tree.setCurrentItem(it.value())
                    pane.tree.setAutoScroll(True)
                    break
                it += 1
        pane.tree.verticalScrollBar().setValue(stelle)

    def _wm_details(self, klick: bool = False) -> None:
        """Kleid gewählt: Seitenleiste zeigt es wie eine Mod der Liste."""
        name = self._wm_details_name()
        if name and (klick or name != self._details_panel.current_folder()) \
                and self._details_known(name):
            self._details_panel.show_mod(name)
            self._update_details_picture()

    def _wm_details_name(self) -> str | None:
        """Gewähltes Kleid, solange der Bereich offen ist."""
        if not self._wm_on():
            return None
        pane = self._mod_list_view.wardrobe
        if pane.isHidden() or pane.bar.collapsed:
            return None
        item = pane.tree.currentItem()
        if item is None or not item.isSelected():
            return None
        return item.data(0, FOLDER_ROLE) or None

    # ── Öffnen / Schließen ───────────────────────────────────────────

    def _wm_open(self, offen: bool | None = None) -> None:
        """Kleiderschrank-Bereich auf oder zu (*offen* None = umschalten)."""
        pane = self._mod_list_view.wardrobe
        if pane.isHidden():
            return
        if offen is None:
            offen = pane.bar.collapsed
        if offen:
            self._wm_list_min(True)
            pane.bar.expand()       # meldet sich über toggled (Frage-Fenster)
        elif not pane.bar.collapsed:
            pane.bar.set_collapsed(True)
            self._mod_list_view._on_section_toggled(pane, False)
            self._wm_list_min(False)
        self._wp_spint_refresh()
        _main(self, "_search_places_later")

    def _wm_open_now(self) -> bool:
        pane = self._mod_list_view.wardrobe
        return self._wm_on() and not pane.isHidden() and not pane.bar.collapsed

    def _wm_bar_toggled(self, offen: bool) -> None:
        _main(self, "_search_places_later")     # „Auch in: …“ hängt davon ab
        self._wp_spint_refresh()
        if not self._wm_on():
            return
        self._wm_list_min(offen)
        self._wm_first_open = False
        if offen:
            # Leiste angeklickt: die Liste gab erst nur bis 120 px her
            pane = self._mod_list_view.wardrobe
            if not pane.bar.collapsed:
                self._mod_list_view._open_section(pane)
            self._wi_ask_later()

    def _wm_search(self, hit) -> bool:
        """Suchtreffer im Profil Kleiderschrank: im Bereich zeigen statt
        ins Profil zu springen. True: erledigt."""
        if not self._wm_on() or hit.profile != WARDROBE:
            return False
        from anvil.core import mod_search as ms
        pane = self._mod_list_view.wardrobe
        if hit.kind == ms.KIND_SEPARATOR:
            ziel = ("", P.group_of(hit.folder, self._wardrobe_settings()))
        else:
            ziel = (hit.folder, "")
        self._wm_open(True)
        if not pane.select(*ziel):
            pane.show_all.setChecked(True)
            if not pane.select(*ziel):
                Toast(self, tr("search.not_visible", name=hit.label))
        return True

    def _wm_leave_spint(self) -> None:
        """Der Spint ist kein Profil mehr, in dem man steht: nach Default."""
        bar = getattr(self, "_profile_bar", None)
        if bar is None or not self._wp_here():
            return
        ziel = shared_mods.DEFAULT_PROFILE
        if _main(self, "_default_hidden", default=False):
            ziel = next((p for p in self._get_profile_list() if p != WARDROBE), ziel)
        bar._select_profile(ziel)
        bar.profile_changed.emit(ziel)
        if hasattr(self, "_instance_dropdown"):
            self._instance_dropdown.refresh_current()   # „Profil: …“ oben

    # ── Schalten ─────────────────────────────────────────────────────

    def _wm_toggle(self, name: str, on: bool) -> None:
        """Haken im Bereich: An/Aus im Spint, gemerkt für den aktiven Körper."""
        if self._wardrobe_game_running():
            Toast(self, tr("wardrobe.unfitting_game_running"))
            QTimer.singleShot(0, self._wm_fill)
            return
        paths = _active_instance_paths(self)
        ordner = paths.profiles / WARDROBE
        s = self._wardrobe_settings()
        an = read_active_mods(ordner)
        if on:
            an.add(name)
            kern = A.core_of(s, name)
            if kern and kern not in an:
                Toast(self, tr("wardrobe.addon_core_off", core=kern))
        else:
            an.discard(name)
            # Ohne Haupt-Mod nützen ihre Zusätze nichts
            an -= set(A.addons_of(s, name))
        self._wm_write(paths, an, [name] if on else [])

    def _wm_set_off(self, namen: list[str]) -> None:
        paths = _active_instance_paths(self)
        an = read_active_mods(paths.profiles / WARDROBE) - set(namen)
        self._wm_write(paths, an, [])

    def _wm_write(self, paths, an: set[str], neu_an: list[str]) -> None:
        """Speichern, Körper-ID nachführen, ins Spiel bringen, neu zeigen."""
        s = self._wardrobe_settings()
        daten = I.load(paths.profiles)
        tag = self._wi_tag()
        kleidung, zusaetze, eigene = self._wi_clothing(s, paths)
        drin = I.members(daten, tag, kleidung, zusaetze, eigene)
        fremd = [n for n in neu_an if n in kleidung and n not in drin]
        if fremd:
            # Einzeln angeschaltet, gehört aber nicht zum Körper: jetzt schon
            I.set_member(daten, tag, fremd, True, kleidung, zusaetze, eigene)
        write_active_mods(paths.profiles / WARDROBE, an)
        I.remember(daten, tag, an, kleidung, zusaetze, eigene)
        I.save(paths.profiles, daten)
        self._refresh_profile_counts()
        self._schedule_redeploy()
        if neu_an:
            _main(self, "_crash_new_after_toggle", list(neu_an))     # stört sie sich mit etwas?
        if getattr(self, "_main_view", False):
            # Ansicht „Haupt-Profil“ zeigt die Kleidung mit
            QTimer.singleShot(0, self._refresh_shared_view)
        else:
            QTimer.singleShot(0, self._wm_fill)

    def _wm_unfitting_off(self) -> None:
        """Knopf „Unpassende aus“ im Bereich."""
        from anvil.dialogs.unfitting_dialog import UnfittingDialog
        namen = list(getattr(self, "_wm_misfit_on", []))
        if not namen:
            return
        if self._wardrobe_game_running():
            Toast(self, tr("wardrobe.unfitting_game_running"))
            return
        eintraege = {e.name: e for e in self._current_mod_entries}
        zeilen = [(n, (eintraege[n].display_name or n) if n in eintraege else n)
                  for n in namen]
        tag = self._wi_tag()
        dlg = UnfittingDialog(self, tr("wardrobe.locker"), W.BODIES.get(tag, tag), zeilen)
        if not dlg.exec():
            return
        aus = A.with_addons(self._wardrobe_settings(), dlg.chosen())
        if aus:
            self._wm_set_off(aus)
