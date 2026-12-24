"""Körper-Knöpfe über der Suche (Cyberpunk, Kleiderschrank an).

Jeder installierte Körper bekommt einen Knopf -- kein Körper, kein Knopf. Ein
Klick schaltet ihn in dem Profil an, in dem seine Körper-Mod liegt (die
Kleidung schaltet mit), und koppelt Default mit diesem Profil. Anvil bleibt im
offenen Profil. Die Meldung danach macht den Wechsel per Klick rückgängig.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

from anvil.core import body_lists, shared_mods
from anvil.core import wardrobe as W
from anvil.core.mod_list_io import read_active_mods
from anvil.core.translator import tr
from anvil.widgets.body_button import BodyButton
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _main, _active_instance_paths

# Feste Reihenfolge zuerst, dann die übrigen Körper wie in W.BODIES
_FIRST = ("ebb", "eve", "angel", "solo")
ORDER = _FIRST + tuple(t for t in W.BODIES if t not in _FIRST)
_LABELS = {"eve": "Eve"}
UNDO_MS = 12000
ORDER_KEY = "body_buttons/order"      # von Hand gezogene Reihenfolge


def body_button_label(tag: str) -> str:
    return _LABELS.get(tag) or W.BODIES.get(tag, tag)


class _DragSorter(QObject):
    """Knöpfe mit der Maus verschieben. Wer zieht, klickt nicht: das Loslassen
    nach dem Ziehen erreicht den Knopf nicht."""

    def __init__(self, window):
        super().__init__(window)
        self._window = window
        self._start = None
        self._moved = False

    def eventFilter(self, obj, event):
        art = event.type()
        if (art in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and self._start is not None
                and QApplication.mouseButtons() & Qt.MouseButton.LeftButton):
            # keine Taste, solange die Maus gedrückt ist (ein Loslassen, das nie
            # ankam, sperrt danach nichts: es zählt die echte Maustaste)
            return True
        if art == QEvent.Type.MouseButtonDblClick and self._start is None:
            return True            # Doppelklick zählt als ein Klick
        if art == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._start, self._moved = event.globalPosition().toPoint(), False
        elif (art == QEvent.Type.MouseMove and self._start is not None
              and event.buttons() & Qt.MouseButton.LeftButton):
            punkt = event.globalPosition().toPoint()
            if self._moved or (punkt - self._start).manhattanLength() >= QApplication.startDragDistance():
                self._moved = True
                self._window._body_buttons_drag(obj, punkt)
                return True
        elif art in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
                     QEvent.Type.MouseButtonDblClick) and self._start is not None:
            if event.button() != Qt.MouseButton.LeftButton:
                return True        # andere Taste während des Ziehens: nichts tun
            if art == QEvent.Type.MouseButtonRelease:
                gezogen, self._start, self._moved = self._moved, None, False
                if gezogen:
                    obj.setDown(False)
                    self._window._body_buttons_save_order()
                    return True
        return False


class _BodyButtonsMixin:

    def _body_buttons_build(self, box) -> None:
        """Platz in der Kopfzeile, etwas eingerückt über das Suchfeld. Die
        Knöpfe selbst entstehen beim Auffrischen (je installiertem Körper)."""
        self._body_buttons: dict[str, QPushButton] = {}
        box._head_layout.insertSpacing(1, 0)
        # Einrückung nur, solange Knöpfe sichtbar sind
        self._body_buttons_head = box._head_layout
        self._body_buttons_spacer = box._head_layout.itemAt(1).spacerItem()
        self._body_buttons_timer = QTimer(self)
        self._body_buttons_timer.setSingleShot(True)
        self._body_buttons_timer.setInterval(150)
        self._body_buttons_timer.timeout.connect(self._body_buttons_refresh)
        self._body_buttons_sorter = _DragSorter(self)
        # Haupt-Profil: schlafende Körper und Mods in Default zeigen
        self._body_show_all_btn = BodyButton(tr("body_buttons.show_all"))
        self._body_show_all_btn.setFlat(True)
        self._body_show_all_btn.setCheckable(True)
        self._body_show_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._body_show_all_btn.setToolTip(tr("body_buttons.show_all_tip"))
        self._body_show_all_btn.toggled.connect(self._body_show_all_toggled)
        self._body_show_all_btn.setVisible(False)
        box._head_layout.insertWidget(2, self._body_show_all_btn)
        self._body_buttons_schedule()

    def _body_buttons_schedule(self) -> None:
        timer = getattr(self, "_body_buttons_timer", None)
        if timer is not None:
            timer.start()

    def _body_buttons_order(self, tags: list[str]) -> list[str]:
        """Von Hand gezogene Reihenfolge zuerst, neue Körper wie in ORDER dahinter."""
        gemerkt = [str(t) for t in (self._settings().value(ORDER_KEY, [], type=list) or [])]
        rang = {t: i for i, t in enumerate(gemerkt)}
        return sorted(tags, key=lambda t: (rang.get(t, len(rang)), ORDER.index(t)))

    def _body_buttons_drag(self, knopf, punkt) -> None:
        """*knopf* an die Stelle unter dem Mauszeiger (global *punkt*)."""
        reihe = [k for k in self._body_buttons.values() if k is not knopf]
        x = punkt.x()
        ziel = sum(1 for k in reihe if k.mapToGlobal(k.rect().center()).x() < x)
        tags = [t for t, k in self._body_buttons.items() if k is not knopf]
        tag = next(t for t, k in self._body_buttons.items() if k is knopf)
        tags.insert(ziel, tag)
        if tags == list(self._body_buttons):
            return
        self._body_buttons = {t: self._body_buttons[t] for t in tags}
        for k in self._body_buttons.values():
            self._body_buttons_head.removeWidget(k)
        for i, k in enumerate(self._body_buttons.values()):
            self._body_buttons_head.insertWidget(2 + i, k)

    def _body_buttons_save_order(self) -> None:
        """Die sichtbaren in ihrer neuen Reihenfolge, die übrigen gemerkten dahinter."""
        jetzt = list(self._body_buttons)
        alt = [str(t) for t in (self._settings().value(ORDER_KEY, [], type=list) or [])]
        self._settings().setValue(ORDER_KEY, jetzt + [t for t in alt if t not in jetzt])

    def _body_buttons_sync(self, tags: list[str]) -> None:
        """Genau diese Knöpfe, in dieser Reihenfolge."""
        if list(self._body_buttons) == tags:
            return
        for knopf in self._body_buttons.values():
            self._body_buttons_head.removeWidget(knopf)
            knopf.hide()
            knopf.deleteLater()
        self._body_buttons = {}
        for i, tag in enumerate(tags):
            knopf = BodyButton(body_button_label(tag))
            knopf.take_mods(lambda: _main(self, "_bl_here", default=False))
            # Erst nach dem Ziehen: die Liste baut sich dabei neu auf
            knopf.mods_dropped.connect(lambda rows, t=tag: QTimer.singleShot(
                0, lambda: _main(self, "_bl_dropped", t, rows)))
            knopf.setFlat(True)
            knopf.setCheckable(True)
            knopf.setCursor(Qt.CursorShape.PointingHandCursor)
            knopf.clicked.connect(lambda _checked=False, t=tag: self._body_button_clicked(t))
            knopf.installEventFilter(self._body_buttons_sorter)
            knopf.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            knopf.customContextMenuRequested.connect(
                lambda pos, t=tag, k=knopf: _main(self, "_bl_button_menu", t, k.mapToGlobal(pos)))
            self._body_buttons_head.insertWidget(2 + i, knopf)
            self._body_buttons[tag] = knopf

    # ── Wo liegt welcher Körper ──────────────────────────────────────

    def _body_buttons_find(self) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
        """({Körper: (Profil, Körper-Mod)}, {Körper ohne Klick: Grund-Schlüssel}).

        Zählt nur, was ein Klick auch anschalten kann: im Profil die Familie
        des eingeschalteten Körpers. Liegt ein Körper in mehreren Profilen,
        zählt zuerst das gekoppelte, dann das offene; im Profil zuerst die
        Mod, die schon an ist."""
        if self._current_profile_path is None or not self._wardrobe_on():
            return {}, {}
        paths = _active_instance_paths(self)
        s = self._wardrobe_settings()
        if _main(self, '_main_on', default=False):
            # Haupt-Profil: alle Körper liegen in Default, jeder ist wählbar
            an = read_active_mods(paths.profiles / shared_mods.DEFAULT_PROFILE)
            koerper = [(n, W.body_of_mod(paths.mods, n)) for n in
                       self._body_mod_names(shared_mods.DEFAULT_PROFILE, s, shared=False)]
            koerper.sort(key=lambda mt: mt[0] not in an)
            gefunden = {}
            for n, tag in koerper:
                if tag in W.BODIES and tag not in gefunden:
                    gefunden[tag] = (shared_mods.DEFAULT_PROFILE, n)
            return gefunden, {}
        vorne = [self._coupled_profile(), self._current_profile_path.name]
        profile = self._wardrobe_profiles()
        profile = [p for p in vorne if p in profile] + [p for p in profile if p not in vorne]
        gefunden: dict[str, tuple[str, str]] = {}
        andere_familie: set[str] = set()
        geteilt_sperrt: set[str] = set()
        for p in profile:
            an = read_active_mods(paths.profiles / p)
            eigene = self._body_mod_names(p, s, shared=False)
            koerper = [(n, W.body_of_mod(paths.mods, n)) for n in eigene]
            if set(self._body_mod_names(p, s)) - set(eigene):
                # Ein aus Default geteilter Körper ist hier an: er gewinnt,
                # eigene Körper lassen sich hier nicht anschalten
                geteilt_sperrt |= {t for _m, t in koerper}
                continue
            moeglich = self._body_same_family(koerper, an)
            andere_familie |= {t for m, t in koerper if (m, t) not in moeglich}
            koerper = moeglich
            koerper.sort(key=lambda mt: mt[0] not in an)
            for n, tag in koerper:
                if tag in W.BODIES and tag not in gefunden:
                    gefunden[tag] = (p, n)
        nur_default = {W.body_of_mod(paths.mods, n)
                       for n in self._body_mod_names(shared_mods.DEFAULT_PROFILE, s, shared=False)}
        # Der genaueste Grund zuerst: liegt er in einem Profil, steht das da
        grund = {t: "body_buttons.in_default" for t in nur_default}
        grund.update((t, "body_buttons.shared_blocks") for t in geteilt_sperrt)
        grund.update((t, "body_buttons.other_family") for t in andere_familie)
        return gefunden, {t: k for t, k in grund.items() if t in W.BODIES and t not in gefunden}

    def _body_buttons_active(self) -> tuple[str, bool]:
        """(Körper, der im gekoppelten Profil an ist, aus Default geteilt?) --
        ("", False) ohne Kopplung."""
        if _main(self, '_main_on', default=False):
            return _main(self, '_body_active_in_default', default=""), False
        ziel = self._coupled_profile()
        if not ziel:
            return "", False
        paths = _active_instance_paths(self)
        eigene = set(self._body_mod_names(ziel, only_on=True, shared=False))
        for n in self._body_mod_names(ziel, only_on=True):
            return W.body_of_mod(paths.mods, n), n not in eigene
        return "", False

    # ── Anzeige ──────────────────────────────────────────────────────

    def _body_buttons_refresh(self) -> None:
        if getattr(self, "_body_buttons_head", None) is None:
            return
        try:
            an = self._current_profile_path is not None and self._wardrobe_on()
            gefunden, grund = self._body_buttons_find() if an else ({}, {})
            aktiv, geteilt = self._body_buttons_active() if an else ("", False)
        except Exception as exc:     # Anzeige darf das Fenster nie stören
            print(f"[BODY] buttons refresh failed: {exc}", flush=True)
            gefunden, grund, aktiv, geteilt = {}, {}, "", False
        # Kein Körper, kein Knopf
        self._body_buttons_sync(self._body_buttons_order(
            [t for t in ORDER if t in gefunden or t in grund or t == aktiv]))
        self._body_buttons_spacer.changeSize(80 if self._body_buttons else 0, 0)
        zeigen = getattr(self, "_body_show_all_btn", None)
        if zeigen is not None:
            zeigen.setVisible(bool(self._body_buttons) and _main(self, '_body_sleep_on', default=False)
                               and not _main(self, "_bl_here", default=False))
            # immer ganz hinten in der Reihe
            self._body_buttons_head.removeWidget(zeigen)
            self._body_buttons_head.insertWidget(2 + len(self._body_buttons), zeigen)
        _main(self, "_wp_spint_refresh")
        self._body_buttons_head.invalidate()
        listen = _main(self, "_bl_lists_on", default=False)
        for tag, knopf in self._body_buttons.items():
            name = body_button_label(tag)
            if tag == aktiv and geteilt:
                # Kommt aus Default: geschaltet wird er dort -- ein Klick hier
                # würde Default auf ein anderes Profil umkoppeln
                knopf.setEnabled(False)
                knopf.setToolTip(tr("body_buttons.shared_active", body=name))
            elif tag in gefunden:
                knopf.setEnabled(True)
                knopf.setToolTip(tr("body_lists.tip", body=name) if listen else
                                 tr("body_buttons.tip", body=name, profile=gefunden[tag][0]))
            else:
                knopf.setEnabled(False)
                knopf.setToolTip(tr(grund.get(tag, "body_buttons.missing"), body=name))
            # Auch ein aus Default geteilter Körper, der im gekoppelten Profil an ist
            knopf.setChecked(tag == aktiv)

    # ── Klick ────────────────────────────────────────────────────────

    def _body_button_clicked(self, tag: str) -> None:
        try:
            name = body_button_label(tag)
            ort = self._body_buttons_find()[0].get(tag)
            if ort is None:
                Toast(self, tr("body_buttons.missing", body=name))
                return
            profil, mod = ort
            listen = _main(self, "_bl_lists_on", default=False)
            offen = getattr(self, "_bl_view", False)
            if not _main(self, "_bl_before_click", mod, default=True):
                return
            stand = self._body_snapshot()
            # Haupt-Profil: die Kleidung schaltet im Spint um, nicht in Default
            zaehl = _main(self, '_wi_count_profile', profil, default=profil)
            vorher = read_active_mods(_active_instance_paths(self).profiles / zaehl)
            if not self._body_apply(profil, mod):
                _main(self, "_bl_click_failed", offen)
                return
            if not _main(self, '_main_on', default=False) and not self._set_coupling(profil):
                # Körper ist umgeschaltet, Default aber nicht verbunden
                Toast(self, tr("body_buttons.not_linked", body=name, profile=profil))
                return
            print(f"[BODY] button {tag}: {mod} in {profil}"
                  + ("" if _main(self, '_main_on', default=False) else ", Default coupled"), flush=True)
            danach = self._body_snapshot()
            rueck = {"instance": stand["instance"], "coupling": stand["coupling"],
                     "coupling_after": danach["coupling"], "done": False,
                     # Nur, was der Wechsel geändert hat: (vorher, nachher), None = fehlte
                     "changes": {d: (stand["files"].get(d), danach["files"].get(d))
                                 for d in set(stand["files"]) | set(danach["files"])
                                 if stand["files"].get(d) != danach["files"].get(d)}}
            if not rueck["changes"] and rueck["coupling"] == rueck["coupling_after"]:
                # War schon so: nichts zum Zurücknehmen
                if not listen:      # sonst hat der Klick nur die Liste geöffnet
                    Toast(self, tr("body_buttons.already", body=name))
                return
            kleidung = set(self._wardrobe_settings()["mods"])
            nachher = read_active_mods(_active_instance_paths(self).profiles / zaehl)
            meldung = Toast(self, tr("body_buttons.done_main" if _main(self, '_main_on', default=False) else "body_buttons.done",
                                     body=name, profile=profil,
                                     on=len((nachher - vorher) & kleidung),
                                     off=len((vorher - nachher) & kleidung)),
                            duration=UNDO_MS, clickable=True)
            meldung.clicked.connect(lambda: self._body_undo(rueck))
        finally:
            # Auch nach Abbruch: der angeklickte Knopf zeigt wieder den echten Stand
            self._body_buttons_refresh()
            self._body_buttons_timer.stop()

    # ── Rückgängig ───────────────────────────────────────────────────

    def _body_snapshot(self) -> dict:
        """Was ein Wechsel ändern kann: Listen und Schalter aller Profile, der
        Kleiderschrank (Default) und die Kopplung."""
        profiles = _active_instance_paths(self).profiles
        dateien = {}
        listen = body_lists.root(profiles)      # Körper-Listen: je Körper ein Ordner
        koerper = [listen, *sorted(d for d in listen.iterdir() if d.is_dir())] if listen.is_dir() else []
        for ordner in [profiles, *sorted(d for d in profiles.iterdir() if d.is_dir()), *koerper]:
            for datei in [*ordner.glob("*.json"), *ordner.glob("*.txt")]:
                try:
                    dateien[datei] = datei.read_bytes()
                except OSError:
                    continue
        return {"instance": self._current_instance_path, "coupling": self._coupled_profile(),
                "files": dateien}

    def _body_undo(self, rueck: dict) -> None:
        """Den Wechsel zurücknehmen -- nur, wenn seitdem nichts anderes an den
        betroffenen Dateien oder an der Kopplung geändert wurde."""
        if rueck["done"] or rueck["instance"] != self._current_instance_path:
            return
        rueck["done"] = True      # Doppelklick: nur einmal
        if self._wardrobe_game_running():
            Toast(self, tr("body_choice.game_running"))
            return

        def jetzt(datei):
            try:
                return datei.read_bytes() if datei.is_file() else None
            except OSError:
                return b""         # unlesbar: zählt als geändert

        alt = rueck["coupling"]
        profiles = _active_instance_paths(self).profiles
        geaendert = (self._coupled_profile() != rueck["coupling_after"]
                     or (alt and not (profiles / alt).is_dir())) or any(
            jetzt(d) != nach or not d.parent.is_dir() for d, (_vor, nach) in rueck["changes"].items())
        if geaendert:
            Toast(self, tr("body_buttons.undo_changed"))
            return
        # Erst die alte Kopplung (sonst gleicht das Neuladen das Profil gleich
        # wieder an Default an), dann die Dateien, dann neu laden
        if not self._set_coupling(alt):
            text = tr("body_buttons.undo_coupling", profile=alt)
            self._log_panel.add_log("warning", text)
            Toast(self, text)
            return
        fehler = ""
        for datei, (vor, _nach) in rueck["changes"].items():
            try:
                if vor is None:
                    datei.unlink(missing_ok=True)
                else:
                    tmp = datei.with_name(datei.name + ".anvil-undo")
                    tmp.write_bytes(vor)
                    os.replace(tmp, datei)
            except OSError as exc:
                fehler = fehler or str(exc)
        self._reload_mod_list()
        self._refresh_profile_counts()
        self._refresh_shared_view()
        self._schedule_redeploy()
        self._body_buttons_refresh()
        if fehler:
            self._log_panel.add_log("warning", tr("body_buttons.undo_failed", error=fehler))
            Toast(self, tr("body_buttons.undo_failed", error=fehler))
            return
        print("[BODY] button switch undone", flush=True)
        self._log_panel.add_log("info", tr("body_buttons.undone"))
        Toast(self, tr("body_buttons.undone"))
