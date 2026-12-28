"""Hauptfenster: Körper-Listen (``core/body_lists``) in Default.

Ein Körper-Knopf zeigt die Liste seines Körpers (``body_view``), Default nur
den Rest. An welchen Platz eine Mod in Default gehört, bleibt in dessen
``modlist.txt`` stehen. Nur der Crash-Helper legt beides kurz untereinander,
mit zwei Köpfen, die es allein in der Anzeige gibt.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMenu, QWidgetAction

from anvil.core import body_lists as L
from anvil.core import body_memory, mod_owners, shared_mods
from anvil.core import mod_translations as T
from anvil.core.crash import archive, bisect
from anvil.core.mod_entry import ModEntry
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist, write_active_mods
from anvil.core.translator import tr
from anvil.core.ui_helpers import _center_on_parent
from anvil.models._mod_list_model.constants import BODY_HEAD, REST_HEAD
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths, _main

DEFAULT = shared_mods.DEFAULT_PROFILE
OFFER_KEY = "body_lists/offered"


def is_head(name: str) -> bool:
    return name.endswith((BODY_HEAD, REST_HEAD))


class _BodyListsMixin:

    # ── Grundlagen ───────────────────────────────────────────────────

    def _bl_dir(self):
        return _active_instance_paths(self).profiles

    def _bl_supported(self) -> bool:
        """Haupt-Profil mit Körpern in Default -- egal, welches Profil offen ist."""
        return (_main(self, "_main_on", default=False) and self._wardrobe_on()
                and self._current_profile_path is not None)

    def _bl_here(self) -> bool:
        """Default ist offen, und die Listen sind eingerichtet."""
        return self._body_sleep_on() and L.ready(self._bl_dir())

    def _bl_on_now(self) -> set[str]:
        return {e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}

    def _bl_bodies(self) -> list[str]:
        return self._body_mod_names(DEFAULT, shared=False)

    def _bl_default_order(self) -> list[str]:
        return read_profile_modlist(self._bl_dir() / DEFAULT, self._bl_dir())

    def _bl_save(self, body: str, names: list[str]) -> None:
        """Schreiben, Übersetzungen direkt über ihrem Original."""
        paare = self._translation_pairs()
        da = set(names)
        dazu = [t for t in paare if t not in da and T.root_of(t, paare) in da]
        L.save(self._bl_dir(), body, T.place_above(dazu + list(names), paare) if paare else names)

    def _bl_follow_translations(self) -> None:
        """Übersetzungen stehen immer in denselben Listen wie ihr Original."""
        paare = self._translation_pairs()
        if not paare:
            return
        fremd = mod_owners.load_owners(self._bl_dir())
        for body, names in L.load(self._bl_dir()).items():
            da = set(names)
            neu = [n for n in names if T.root_of(n, paare) in (None, "", n) or T.root_of(n, paare) in da]
            neu = [t for t in paare if t not in neu and t not in fremd and T.root_of(t, paare) in da] + neu
            neu = T.place_above(neu, paare)
            if neu != names:
                L.save(self._bl_dir(), body, neu)
                an = L.load_on(self._bl_dir(), body)
                mit = {t for t in set(neu) - da if T.root_of(t, paare) in an}
                if mit:
                    L.save_on(self._bl_dir(), body, an | mit)

    # ── Anzeige ──────────────────────────────────────────────────────

    def _bl_arrange(self, visible: list) -> list:
        """Körper-Liste oder Default ohne die Körper-Listen. Letzter Schritt vor der Anzeige."""
        self._bl_heads: list = []
        self._bl_zone: list[str] = []
        self._bl_all = None
        out = self._bl_arranged(visible) if self._bl_here() else visible
        self._bl_mark_view(self._bl_view_on())
        return out

    def _bl_arranged(self, visible: list) -> list:
        try:
            self._bl_follow_translations()
        except OSError as exc:
            self._bl_failed(exc)
        lists = L.load(self._bl_dir())
        aktiv = L.active_body(self._bl_dir(), self._bl_on_now(), lists)
        if not aktiv:           # aktiver Körper gelöscht: seine Mods sind nicht im Spiel
            self._bl_force_off(self._current_mod_entries)
            return self._bl_show(visible, "", lists)
        an = [b for b in self._bl_bodies() if b in self._bl_on_now()]
        self._bl_catch_up(an[0] if an and aktiv not in an else aktiv)
        return self._bl_show(visible, aktiv, lists)

    def _bl_catch_up(self, active: str) -> None:
        """Körper ohne Knopf gewechselt (z. B. solange das Haupt-Profil aus war):
        den Wechsel nachholen."""
        if (active not in self._bl_on_now() or L.stored_active(self._bl_dir()) == active
                or getattr(self, "_bl_catching", False) or self._wardrobe_game_running()):
            return
        self._bl_catching = True
        instanz = self._current_instance_path

        def nachholen() -> None:
            try:
                if (self._current_instance_path == instanz and self._bl_here()
                        and active in self._bl_on_now()
                        and L.stored_active(self._bl_dir()) != active):
                    self._body_apply(DEFAULT, active)
            finally:
                self._bl_catching = False
        QTimer.singleShot(0, nachholen)

    def _bl_whole_groups(self, moved) -> set[str]:
        """*moved* ohne die, deren Gruppe schon auf beide Bereiche verteilt ist:
        daran ändert ein Zug nichts."""
        zone, out = set(self._bl_zone), set(moved)
        for name in self._group_manager.all_groups():
            mitglieder = set(self._group_manager.get_members(name) or ())
            if mitglieder & zone and mitglieder - zone:
                out -= mitglieder
        return out

    def _bl_target_changed(self) -> None:
        """Trenner bekam einen Zielordner: für Mods in Körper-Listen gilt er
        nicht. Nur ein Hinweis -- herausnehmen würde sie bei jedem Körper anschalten."""
        if not self._bl_here():
            return
        drin = sorted(self._bl_own_target() & L.members(L.load(self._bl_dir())))
        if drin:
            Toast(self, tr("body_lists.target_hint", names=", ".join(self._body_label(n) for n in drin[:3])))

    def _bl_first_row(self) -> int:
        """Erste Zeile von Default hinter dem Bereich des Körpers."""
        if not getattr(self, "_bl_heads", None):
            return 0
        rows = self._mod_list_view.source_model()._rows
        return next((i + 1 for i, r in enumerate(rows) if r.folder_name == REST_HEAD), 0)

    def _bl_number_rows(self, rows: list) -> list:
        """Mit dem Bereich oben zählt die Spalte „Priorität“ wie angezeigt."""
        if getattr(self, "_bl_heads", None):
            for i, r in enumerate(rows):
                r.priority = i
        return rows

    def _bl_effective(self, entries: list) -> list:
        """Einträge, wie sie ins Spiel gehen: die Körper-Liste zuerst (Konflikte)."""
        if not self._bl_here():
            return entries
        lists = L.load(self._bl_dir())
        aktiv = L.active_body(self._bl_dir(), {e.name for e in entries if e.enabled}, lists)
        rang = {n: i for i, n in enumerate(lists.get(aktiv, ()))}
        return sorted(entries, key=lambda e: rang.get(e.name, len(rang)))

    # ── An und aus ───────────────────────────────────────────────────

    def _bl_force_off(self, entries: list) -> None:
        """Vor dem Schreiben von Default: Mods anderer Körper sind aus."""
        if not self._bl_here():
            return
        lists = L.load(self._bl_dir())
        aktiv = L.active_body(self._bl_dir(), {e.name for e in entries if e.enabled}, lists)
        if aktiv != L.stored_active(self._bl_dir()):
            return          # der Wechsel kommt erst und braucht den alten Stand
        weg = L.outside(lists, aktiv) - set(lists)      # einen Körper anschalten ist ein Wechsel
        for e in entries:
            if e.name in weg:
                e.enabled = False

    def _bl_remember(self) -> None:
        if self._bl_here():
            L.remember(self._bl_dir(), read_active_mods(self._bl_dir() / DEFAULT))

    def _bl_refused(self, names: list[str], quiet: bool = False) -> list[str]:
        """Mods, die nur anderen Körpern gehören, gehen hier nicht an. Andere
        Körper auch nicht, wenn mehrere angehen -- nur einer allein ist ein Wechsel."""
        if not self._bl_here():
            return []
        lists = L.load(self._bl_dir())
        aktiv = L.active_body(self._bl_dir(), self._bl_on_now(), lists)
        weg = L.outside(lists, aktiv) - set(lists)
        zu = [n for n in names if n in weg]
        andere = self._bl_other_bodies() if len(names) > 1 else set()
        koerper = [n for n in names if n in andere]
        texte = []
        if koerper:
            texte.append(tr("body_lists.bodies_off",
                            names=", ".join(self._body_label(n) for n in koerper[:3])))
        if zu:
            texte.append(tr("body_lists.other_body", name=", ".join(self._body_label(n) for n in zu[:3]),
                            bodies=", ".join(self._body_label(b) for b, n in lists.items()
                                             if not set(zu).isdisjoint(n))))
        if texte and not quiet:
            Toast(self, "\n".join(texte))
        return koerper + zu

    def _bl_active(self) -> str:
        return L.stored_active(self._bl_dir()) if self._bl_here() else ""

    def _bl_body_first(self, want: dict[str, bool]) -> str:
        """Vor dem Umschalten vieler Mods (Halbieren): erst zurück zum Körper, mit
        dem es begann. Sonst träfe es die Liste des Körpers, der jetzt an ist.
        Gibt einen Fehlertext oder "" zurück -- mit Fehler darf nichts geschaltet werden."""
        if len(want) < 2 or not self._bl_here():
            return ""
        state = bisect.load(archive.base_dir(self._current_instance_path))
        bodies = self._bl_bodies()
        ziel = state.body if state is not None else ""
        if ziel not in bodies:
            ziel = next((b for b in bodies if want.get(b)), "")
        if not ziel or L.stored_active(self._bl_dir()) == ziel:
            return ""
        if getattr(self, "_wr_backup_for", None) != self._current_instance_path:
            if (fehler := self._wardrobe_backup()):
                return tr("crash.bisect.err_backup", error=fehler)
            self._wr_backup_for = self._current_instance_path
        return "" if self._body_apply(DEFAULT, ziel) else tr("body_choice.game_running")

    def _bl_other_bodies(self) -> set[str]:
        """Alle Körper außer dem, dessen Liste gerade gilt."""
        if not self._bl_here():
            return set()
        return set(self._bl_bodies()) - {L.active_body(self._bl_dir(), self._bl_on_now())}

    def _bl_switch_needed(self, profil: str, body: str) -> bool:
        return (profil == DEFAULT and self._bl_supported() and L.ready(self._bl_dir())
                and L.stored_active(self._bl_dir()) != body)

    def _bl_switched(self, profil: str, on: set[str], body: str) -> set[str]:
        """Körperwechsel: die Liste des neuen Körpers gilt."""
        if profil != DEFAULT or not self._bl_supported() or not L.ready(self._bl_dir()):
            return on
        return L.switch(self._bl_dir(), on, body,
                        remember_old=not getattr(self, "_bl_catching", False))

    # ── Ziehen ───────────────────────────────────────────────────────

    def _bl_zone_now(self, rows: list) -> list[str]:
        """Was in der Anzeige gerade zum Körper gehört: alles bis zum nächsten Trenner."""
        kopf = self._bl_heads[0].name
        zone = []
        for r in rows:
            if r.folder_name == kopf:
                continue
            if r.is_separator or r.is_subseparator:
                break
            zone.append(r.folder_name)
        return zone

    def _bl_reordered(self, rows: list, moved: list[str]) -> bool:
        """Umsortiert: Liste des Körpers nachziehen. False: geht nicht (die
        Anzeige muss zurück)."""
        alt, neu = set(self._bl_zone), self._bl_zone_now(rows)
        dazu, weg = set(neu) - alt, alt - set(neu)
        body = self._bl_heads[0].name.removesuffix(BODY_HEAD)
        if any(is_head(n) for n in moved) or (dazu | weg) - set(moved):
            Toast(self, tr("body_lists.head_fixed"))      # Kopf oder Trenner hineingezogen
            return False
        if body in weg:
            Toast(self, tr("body_lists.body_stays", name=self._body_label(body)))
            return False
        falsch = [n for n in dazu if n not in self._bl_allowed(dazu)]
        if falsch:
            Toast(self, tr("body_lists.not_here", names=", ".join(self._body_label(n) for n in falsch[:3])))
            return False
        dir_ = self._bl_dir()
        order, on = self._bl_default_order(), self._bl_on_now()
        lists = L.load(dir_)
        vorher = {n: {b for b, names in lists.items() if n in names} for n in weg | dazu}
        alle = set(lists) if getattr(self, "_bl_for_all", False) else {body}
        try:
            for n, stehen in vorher.items():
                self._bl_set(n, stehen - {body} if n in weg else stehen | {body} if stehen else alle,
                             order, on)
            if neu:
                rest = [n for n in L.load(dir_)[body] if n not in neu]      # Unsichtbares
                self._bl_save(body, self._bl_merge(neu, rest, lists[body]))
        except OSError as exc:
            self._bl_failed(exc)
            return False
        self._bl_zone = neu
        noch = [n for n in weg if any(n in names for b, names in lists.items() if b != body)]
        if noch:
            # Steht noch bei einem anderen Körper: hier ist sie damit weg
            Toast(self, tr("body_lists.gone_here", body=self._body_label(body),
                           names=", ".join(self._body_label(n) for n in noch[:3])))
        nur = [n for n in dazu if not vorher[n]]
        if nur and alle == {body} and len(lists) > 1:
            Toast(self, tr("body_lists.only_here", body=self._body_label(body),
                           names=", ".join(self._body_label(n) for n in nur[:3])))
        return True

    @staticmethod
    def _bl_merge(shown: list[str], hidden: list[str], before: list[str]) -> list[str]:
        from anvil.core.mod_list_io import merge_hidden_order
        ganz = [*before, *(n for n in shown if n not in before)]
        ganz += [n for n in hidden if n not in ganz]
        return merge_hidden_order(shown, ganz, set(hidden))

    def _bl_edge_row(self, rows: list[int], top: bool) -> int | None:
        """„Ganz nach oben/unten“: im Bereich, in dem die Auswahl steht."""
        if not getattr(self, "_bl_heads", None):
            return None
        zeilen = self._mod_list_view.source_model()._rows
        ende = next((i for i, r in enumerate(zeilen) if r.folder_name == REST_HEAD), None)
        if ende is None:
            return 0 if top else None       # nur die Körper-Liste, ohne Kopf
        if all(r < ende for r in rows):
            return 1 if top else ende
        return ende + 1 if top else None

    # ── Mitgliedschaft ───────────────────────────────────────────────

    def _bl_allowed(self, names) -> list[str]:
        """Was in eine Körper-Liste darf: Mods von Default, keine Kleidung, kein
        Körper, kein Preset, nichts mit eigenem Zielordner."""
        eintraege = {e.name: e for e in self._current_mod_entries}
        owners = mod_owners.load_owners(self._bl_dir())
        kleidung = self._wardrobe_settings()["mods"]
        koerper = set(self._bl_bodies()) | set(L.load(self._bl_dir()))
        raus = self._bl_presets(names) | self._bl_own_target()
        out = []
        for n in names:
            e = eintraege.get(n)
            if (e is not None and not e.is_foreign and not e.is_direct_install
                    and not n.endswith("separator") and n not in owners and n not in kleidung
                    and n not in koerper and n not in raus):
                out.append(n)
        return out

    def _bl_presets(self, names) -> set[str]:
        """Presets haben ihren eigenen Bereich (auch schlafende)."""
        return self._preset_mod_names(self._current_plugin, [ModEntry(name=n) for n in names])

    def _bl_own_target(self) -> set[str]:
        """Mods unter einem Trenner mit eigenem Zielordner: im Körper-Bereich
        gälte der nicht mehr, sie landeten im Spielordner."""
        return self._crash_help_own_target(self._bl_dir() / DEFAULT)

    def _bl_set(self, name: str, bodies: set[str], order: list[str], on: set[str]) -> None:
        """Eine Mod samt Übersetzungen; An/Aus im Speicher kommt mit."""
        for n in self._with_translations([name]):
            an = L.set_membership(self._bl_dir(), n, bodies, order, on)
            for e in self._current_mod_entries:
                if e.name == n:
                    e.enabled = an
            if not bodies:
                # Wieder eine normale Mod: altes Gedächtnis würde sie verstecken
                body_memory.remove_mod(self._bl_dir(), n)

    def _bl_menu(self, menu: QMenu, rows: list[int]) -> None:
        """Rechtsklick auf Mods in Default: „In Körper-Liste …“."""
        if not self._bl_here():
            return
        namen = [e.name for e in (self._entry_for_row(r) for r in rows) if e is not None]
        lists = L.load(self._bl_dir())
        # Was schon in einer Liste steht, darf immer heraus
        drin = L.members(lists) - set(lists)
        erlaubt = set(self._bl_allowed(namen)) | drin
        namen = [n for n in namen if n in erlaubt]
        if namen and lists:
            menu.addAction(tr("body_lists.menu")).triggered.connect(
                lambda _c=False: self._bl_choose(namen))

    def _bl_choose(self, names: list[str]) -> None:
        from anvil.dialogs.body_choose_dialog import BodyChooseDialog
        lists = L.load(self._bl_dir())
        kurz = self._bl_short_names()
        # Reihenfolge wie die Knöpfe, Körper ohne Knopf dahinter
        koerper = [b for b in kurz if b in lists] + [b for b in lists if b not in kurz]
        dlg = BodyChooseDialog(
            self, [self._body_label(n) for n in names],
            [(b, kurz.get(b) or self._body_label(b), self._body_label(b)) for b in koerper],
            {b: sum(1 for n in names if n in lists[b]) for b in koerper},
            L.active_body(self._bl_dir(), self._bl_on_now(), lists))
        _center_on_parent(dlg)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._bl_apply(names, dlg.auswahl())

    def _bl_add(self, names: list[str], body: str, before: str | None = None) -> bool:
        """Mods zusätzlich in die Liste von *body*. *before*: vor diese Mod ("" = ans
        Ende), sonst nach ihrem Platz in Default. False: ging nicht."""
        order, on = self._bl_default_order(), self._bl_on_now()
        ok = True
        try:
            if body not in L.load(self._bl_dir()):
                L.save(self._bl_dir(), body, [body])
                L.save_on(self._bl_dir(), body, {body})
            for n in names:
                stehen = {b for b, drin in L.load(self._bl_dir()).items() if n in drin}
                self._bl_set(n, stehen | {body}, order, on)
            if before is not None:
                rest = [n for n in L.load(self._bl_dir())[body] if n not in names]
                platz = rest.index(before) if before in rest else len(rest)
                self._bl_save(body, [*rest[:platz], *names, *rest[platz:]])
        except OSError as exc:
            self._bl_failed(exc)
            ok = False
        self._bl_store_default()
        return ok

    def _bl_apply(self, names: list[str], choice: dict) -> None:
        lists = L.load(self._bl_dir())
        order, on = self._bl_default_order(), self._bl_on_now()
        aktiv = L.active_body(self._bl_dir(), on, lists)
        an = {b for b, s in choice.items() if s == Qt.CheckState.Checked}
        aus = {b for b, s in choice.items() if s == Qt.CheckState.Unchecked}
        fort = []
        try:
            for n in names:
                vorher = {b for b, drin in lists.items() if n in drin}
                nachher = (vorher | an) - aus
                if nachher == vorher:
                    continue
                self._bl_set(n, nachher, order, on)
                if nachher and aktiv not in nachher and (not vorher or aktiv in vorher):
                    fort.append(n)
        except OSError as exc:
            self._bl_failed(exc)
        self._bl_store_default()
        if fort and aktiv:
            Toast(self, tr("body_lists.gone_here", body=self._body_label(aktiv),
                           names=", ".join(self._body_label(n) for n in fort[:3])))

    def _bl_store_default(self) -> None:
        """Stand im Speicher schreiben, Anzeige und Spiel-Liste nachziehen."""
        self._write_current_modlist()
        self._refresh_shared_view()
        self._refresh_profile_counts()
        self._schedule_redeploy()

    def _bl_failed(self, exc) -> None:
        text = tr("body_lists.failed", error=str(exc))
        self._log_panel.add_log("warning", text)
        Toast(self, text)

    # ── Rechtsklick auf Knopf oder Kopf ──────────────────────────────

    def _bl_head_clicked(self, rows: list[int], global_pos) -> bool:
        """Rechtsklick nur auf einen Kopf. True: erledigt (kein normales Menü)."""
        zeilen = self._mod_list_view.source_model()._rows
        koepfe = [zeilen[r].folder_name for r in rows
                  if 0 <= r < len(zeilen) and is_head(zeilen[r].folder_name)]
        if len(rows) == 1 and koepfe and koepfe[0].endswith(BODY_HEAD):
            self._bl_body_menu(koepfe[0].removesuffix(BODY_HEAD), global_pos)
        return bool(koepfe) and len(koepfe) == len(rows)

    def _bl_without_heads(self, rows: list[int]) -> list[int]:
        zeilen = self._mod_list_view.source_model()._rows
        return [r for r in rows if not (0 <= r < len(zeilen) and is_head(zeilen[r].folder_name))]

    def _bl_button_menu(self, tag: str, button) -> None:
        ort = self._body_buttons_find()[0].get(tag)
        if ort is not None and self._bl_supported():
            self._bl_body_menu(ort[1], None, button)

    def _bl_body_menu(self, body: str, global_pos, button=None) -> None:
        """An der Stelle *global_pos* oder mittig unter *button*."""
        menu = QMenu(self)
        if not L.ready(self._bl_dir()):
            menu.addAction(tr("body_lists.setup_menu")).triggered.connect(
                lambda _c=False: self._bl_setup())
        else:
            lists = L.load(self._bl_dir())
            kurz = self._bl_short_names()
            menu.setObjectName("bodyCopyMenu")
            menu.setToolTipsVisible(True)
            titel = QLabel(tr("body_lists.copy_menu", body=kurz.get(body) or self._body_label(body)))
            titel.setObjectName("bodyCopyTitle")
            titel.setTextFormat(Qt.TextFormat.PlainText)
            titel.setAlignment(Qt.AlignmentFlag.AlignCenter)
            kopf = QWidgetAction(menu)
            kopf.setDefaultWidget(titel)
            kopf.setEnabled(False)
            menu.addAction(kopf)
            menu.addSeparator()
            for quelle in [b for b in kurz if b in lists] + [b for b in lists if b not in kurz]:
                if quelle == body:
                    continue
                zahl = L.news(lists, quelle, body)
                rechts = (tr("body_lists.copy_new", count=zahl) if zahl
                          else tr("body_lists.copy_nothing"))
                # Was hinter dem Tab steht, bildet rechts eine eigene Spalte
                name = (kurz.get(quelle) or self._body_label(quelle)).replace("&", "&&")
                akt = menu.addAction(f"{name}\t{rechts}")
                akt.setToolTip(self._body_label(quelle))
                akt.setEnabled(bool(zahl))
                akt.triggered.connect(lambda _c=False, q=quelle: self._bl_copy(q, body))
        if button is not None:
            menu.ensurePolished()
            global_pos = button.mapToGlobal(QPoint(
                (button.width() - menu.sizeHint().width()) // 2, button.height()))
        menu.exec(global_pos)

    def _bl_backup(self) -> bool:
        fehler = self._wardrobe_backup()
        if fehler:
            text = tr("body_lists.backup_failed", error=fehler)
            self._log_panel.add_log("warning", text)
            Toast(self, text)
        return not fehler

    def _bl_copy(self, source: str, target: str) -> None:
        dir_ = self._bl_dir()
        if self._wardrobe_game_running():
            Toast(self, tr("body_choice.game_running"))
            return
        if self._current_profile_path.name == DEFAULT:
            self._write_current_modlist()
        if not self._bl_backup():
            return
        try:
            if target not in L.load(dir_):
                L.save(dir_, target, [target])
                L.save_on(dir_, target, {target})
            zahl = L.copy(dir_, source, target)
        except OSError as exc:
            self._bl_failed(exc)
            return
        on = read_active_mods(dir_ / DEFAULT)
        if L.stored_active(dir_) == target:
            # Gilt gerade: die neuen Mods gehen gleich mit an
            on |= L.load_on(dir_, target) - set(L.load(dir_))
            write_active_mods(dir_ / DEFAULT, on)
        if self._current_profile_path.name == DEFAULT:
            for e in self._current_mod_entries:
                if not e.is_foreign:
                    e.enabled = e.name in on
        self._refresh_shared_view()
        self._refresh_profile_counts()
        self._schedule_redeploy()
        Toast(self, tr("body_lists.copied", count=zahl, source=self._body_label(source),
                       target=self._body_label(target)))

    # ── Einrichten ───────────────────────────────────────────────────

    def _bl_offer_later(self) -> None:
        """Einmal je Instanz von selbst anbieten, wenn es Körper gibt."""
        QTimer.singleShot(2500, self._bl_offer)

    def _bl_offer_setting(self) -> str:
        return f"{OFFER_KEY}/{self._current_instance_path.name}"

    def _bl_offer(self) -> None:
        if (self._current_instance_path is None or not self._bl_supported()
                or L.ready(self._bl_dir()) or self._wardrobe_game_running()
                or self._settings().value(self._bl_offer_setting(), False, type=bool)
                or len(self._bl_bodies()) < 2):
            return
        if (getattr(self, "_install_depth", 0) or QApplication.activeModalWidget() is not None
                or QApplication.activePopupWidget() is not None):
            QTimer.singleShot(5000, self._bl_offer)     # gerade ist etwas offen
            return
        self._bl_setup()

    def _bl_suggestion(self) -> tuple[dict[str, list[str]], dict, str, set[str]]:
        dir_ = self._bl_dir()
        if self._current_profile_path.name == DEFAULT:
            self._write_current_modlist()
        on = read_active_mods(dir_ / DEFAULT)
        bodies = self._bl_bodies()
        memory = body_memory.load(dir_ / DEFAULT)
        aktiv = next((b for b in bodies if b in on), "")
        order = self._body_owned(DEFAULT)
        raus = (set(self._wardrobe_settings()["mods"]) | set(self._translation_pairs())
                | self._bl_presets(order) | self._bl_own_target())
        lists = L.suggest(bodies, memory, aktiv, on, order, raus)
        return (L.keep_winners(lists, memory, aktiv, on, order, raus, self._bl_files()),
                memory, aktiv, on)

    def _bl_files(self):
        """Name -> Dateien der Mod, die mit anderen streiten können (auch in Archiven)."""
        from functools import lru_cache
        from anvil.core.conflict_scanner import _match_ignore, is_metadata_rel
        index = self._mod_index
        egal = self._current_plugin.get_conflict_ignores() \
            if hasattr(self._current_plugin, "get_conflict_ignores") else []

        @lru_cache(maxsize=None)
        def files(name: str) -> frozenset:
            if index is None:
                return frozenset()
            lose = {f["rel"].lower() for f in index.get_file_list(name) if not is_metadata_rel(f["rel"])
                    and not any(_match_ignore(f["rel"], p) for p in egal)}
            return frozenset(lose.union(*index.get_archives(name).values()))
        return files

    def _bl_setup(self) -> None:
        """Vorschlag zeigen; erst nach „Übernehmen“ ändert sich etwas."""
        from anvil.dialogs.body_lists_dialog import BodyListsDialog
        if self._wardrobe_game_running():
            Toast(self, tr("body_choice.game_running"))
            return
        if getattr(self, "_bl_dialog", None) is not None:
            return
        vorschlag, memory, aktiv, on = self._bl_suggestion()
        if not vorschlag:
            return
        instanz = self._current_instance_path
        dlg = self._bl_dialog = BodyListsDialog(self, vorschlag, self._body_label)

        def fertig(ergebnis: int) -> None:
            self._bl_dialog = None
            dlg.deleteLater()
            if self._current_instance_path != instanz:
                return
            self._settings().setValue(self._bl_offer_setting(), True)
            if ergebnis == QDialog.DialogCode.Accepted:
                self._bl_create(dlg.chosen())
            elif not L.ready(self._bl_dir()):
                Toast(self, tr("body_lists.later_hint"))
        dlg.finished.connect(fertig)
        _center_on_parent(dlg)
        dlg.open()

    def _bl_create(self, lists: dict[str, list[str]]) -> None:
        if self._wardrobe_game_running():
            Toast(self, tr("body_choice.game_running"))
            return
        if not self._bl_backup():
            return
        _vorschlag, memory, aktiv, on = self._bl_suggestion()
        dir_ = self._bl_dir()
        try:
            neu = L.create(dir_, lists, memory, aktiv, on)
        except OSError as exc:
            self._bl_failed(exc)
            return
        write_active_mods(dir_ / DEFAULT, neu)
        print(f"[BODY] lists created: {({b: len(n) for b, n in lists.items()})}", flush=True)
        self._reload_mod_list()
        self._refresh_profile_counts()
        self._schedule_redeploy()
        self._body_buttons_schedule()
        Toast(self, tr("body_lists.created"))
