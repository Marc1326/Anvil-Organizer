"""Körper-Knöpfe über der Suche (Cyberpunk, Kleiderschrank an).

Jeder Knopf steht für genau einen Körper. Ein Klick schaltet ihn in dem Profil
an, in dem seine Körper-Mod liegt (die Kleidung schaltet mit), und koppelt
Default mit diesem Profil. Anvil bleibt im offenen Profil.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QPushButton

from anvil.core import shared_mods
from anvil.core import wardrobe as W
from anvil.core.mod_list_io import read_active_mods
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths

# (Text, Körper) -- EBB ist nur EBB, nicht EBBP oder EBB RB
BODY_BUTTONS = (("EBB", "ebb"), ("Eve", "eve"), ("Angel", "angel"), ("Solo", "solo"))
_NAMES = dict((t, x) for x, t in BODY_BUTTONS)


class _BodyButtonsMixin:

    def _body_buttons_build(self, box) -> None:
        """Knöpfe in die Kopfzeile, etwas eingerückt über das Suchfeld."""
        self._body_buttons: dict[str, QPushButton] = {}
        box._head_layout.insertSpacing(1, 0)
        # Einrückung nur, solange die Knöpfe sichtbar sind
        self._body_buttons_head = box._head_layout
        self._body_buttons_spacer = box._head_layout.itemAt(1).spacerItem()
        for i, (text, tag) in enumerate(BODY_BUTTONS):
            knopf = QPushButton(text)
            knopf.setObjectName("bodyBtn")
            knopf.setFlat(True)
            knopf.setCheckable(True)
            knopf.setCursor(Qt.CursorShape.PointingHandCursor)
            knopf.clicked.connect(lambda _checked=False, t=tag: self._body_button_clicked(t))
            # Bis Anvil weiß, welche Körper es gibt, bleiben sie verborgen
            knopf.setVisible(False)
            box._head_layout.insertWidget(2 + i, knopf)
            self._body_buttons[tag] = knopf
        self._body_buttons_timer = QTimer(self)
        self._body_buttons_timer.setSingleShot(True)
        self._body_buttons_timer.setInterval(150)
        self._body_buttons_timer.timeout.connect(self._body_buttons_refresh)
        self._body_buttons_schedule()

    def _body_buttons_schedule(self) -> None:
        timer = getattr(self, "_body_buttons_timer", None)
        if timer is not None:
            timer.start()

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
                if tag in _NAMES and tag not in gefunden:
                    gefunden[tag] = (p, n)
        nur_default = {W.body_of_mod(paths.mods, n)
                       for n in self._body_mod_names(shared_mods.DEFAULT_PROFILE, s, shared=False)}
        # Der genaueste Grund zuerst: liegt er in einem Profil, steht das da
        grund = {t: "body_buttons.in_default" for t in nur_default}
        grund.update((t, "body_buttons.shared_blocks") for t in geteilt_sperrt)
        grund.update((t, "body_buttons.other_family") for t in andere_familie)
        return gefunden, {t: k for t, k in grund.items() if t in _NAMES and t not in gefunden}

    def _body_buttons_active(self) -> tuple[str, bool]:
        """(Körper, der im gekoppelten Profil an ist, aus Default geteilt?) --
        ("", False) ohne Kopplung."""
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
        knoepfe = getattr(self, "_body_buttons", None)
        if not knoepfe:
            return
        try:
            sichtbar = self._current_profile_path is not None and self._wardrobe_on()
            gefunden, grund = self._body_buttons_find() if sichtbar else ({}, {})
            aktiv, geteilt = self._body_buttons_active() if sichtbar else ("", False)
        except Exception as exc:     # Anzeige darf das Fenster nie stören
            print(f"[BODY] buttons refresh failed: {exc}", flush=True)
            sichtbar, gefunden, grund, aktiv, geteilt = False, {}, {}, "", False
        self._body_buttons_spacer.changeSize(80 if sichtbar else 0, 0)
        self._body_buttons_head.invalidate()
        for tag, knopf in knoepfe.items():
            knopf.setVisible(sichtbar)
            name = _NAMES[tag]
            if tag == aktiv and geteilt:
                # Kommt aus Default: geschaltet wird er dort -- ein Klick hier
                # würde Default auf ein anderes Profil umkoppeln
                knopf.setEnabled(False)
                knopf.setToolTip(tr("body_buttons.shared_active", body=name))
            elif tag in gefunden:
                knopf.setEnabled(True)
                knopf.setToolTip(tr("body_buttons.tip", body=name, profile=gefunden[tag][0]))
            else:
                knopf.setEnabled(False)
                knopf.setToolTip(tr(grund.get(tag, "body_buttons.missing"), body=name))
            # Auch ein aus Default geteilter Körper, der im gekoppelten Profil an ist
            knopf.setChecked(tag == aktiv)

    # ── Klick ────────────────────────────────────────────────────────

    def _body_button_clicked(self, tag: str) -> None:
        try:
            name = _NAMES[tag]
            ort = self._body_buttons_find()[0].get(tag)
            if ort is None:
                Toast(self, tr("body_buttons.missing", body=name))
                return
            profil, mod = ort
            if not self._body_apply(profil, mod):
                return
            if not self._set_coupling(profil):
                # Körper ist umgeschaltet, Default aber nicht verbunden
                Toast(self, tr("body_buttons.not_linked", body=name, profile=profil))
                return
            print(f"[BODY] button {tag}: {mod} in {profil}, Default coupled", flush=True)
            Toast(self, tr("body_buttons.done", body=name))
        finally:
            # Auch nach Abbruch: der angeklickte Knopf zeigt wieder den echten Stand
            self._body_buttons_refresh()
            self._body_buttons_timer.stop()
