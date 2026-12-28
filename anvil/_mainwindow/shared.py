"""Hauptfenster: Mods aus Default in anderen Profilen einschalten."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from anvil.core import mod_owners, shared_mods
from anvil.core import shared_take_out
from anvil.core.subseparators import is_any_separator
from anvil.core.mod_list_io import (
    merge_hidden_order, read_active_mods, read_profile_modlist,
    write_active_mods,
)
from anvil.core.translator import tr
from anvil.core.ui_helpers import _center_on_parent
from anvil.models.mod_list_model import mod_entry_to_row
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import (
    all_profiles,
    _main,
    _active_instance_paths, _read_order, _write_order,
)


class _SharedModsMixin:
    def _shared_available(self) -> bool:
        # BG3 fuehrt seinen Zustand in einer eigenen Datei
        return (self._current_instance_path is not None
                and self._current_profile_path is not None
                and self._bg3_installer is None)

    def _shared_profile(self) -> str:
        pfad = self._current_profile_path
        return pfad.name if pfad is not None else ""

    def _in_default_profile(self) -> bool:
        return self._shared_profile() == shared_mods.DEFAULT_PROFILE

    def _after_own_toggle(self, names, enabled: bool) -> None:
        """Nach dem Schalten eigener Mods (Liste, Sammel-Schalter, Presets).

        In Default: der Schalter dort gilt fuer alle Profile, die es teilt --
        gleich abgleichen. Anderswo: wer eine geteilte, in Default gerade
        ausgeschaltete Mod hier selbst anschaltet, behaelt sie an; der
        naechste Abgleich darf sie nicht wieder ausschalten.
        Eingeschaltete prueft der Crash-Helper auf Mods, die sich stoeren (Fenster).
        """
        _main(self, "_wp_after_toggle", names, enabled)
        if enabled:
            self._crash_new_after_toggle(list(names))
        if not self._shared_available() or self._current_profile_path is None:
            return
        self._wardrobe_after_toggle(names, enabled)
        if self._in_default_profile():
            self._sync_shared_mods()
            return
        if not enabled:
            return
        profiles_dir = _active_instance_paths(self).profiles
        data = shared_mods.load_shared(profiles_dir)
        profil = self._shared_profile()
        gemerkt = data.applied.get(profil)
        if not gemerkt:
            return
        rest = [n for n in gemerkt if n not in set(names)]
        if len(rest) == len(gemerkt):
            return
        if rest:
            data.applied[profil] = rest
        else:
            del data.applied[profil]
        shared_mods.save_shared(profiles_dir, data)

    def _default_order(self) -> list[str]:
        """Reihenfolge von Default (ohne fremde Mods) -- nur dort entscheidet
        sich, was unter einem geteilten Trenner steht.

        In Default gilt der Stand im Speicher, sonst die Datei. Was dort
        (noch) fehlt, kommt oben dazu, damit kein Name verlorengeht.
        """
        eigene = [e.name for e in self._current_mod_entries if not e.is_foreign]
        if self._in_default_profile():
            return eigene
        profiles_dir = _active_instance_paths(self).profiles
        da = set(eigene)
        liste = [n for n in read_profile_modlist(
            profiles_dir / shared_mods.DEFAULT_PROFILE, profiles_dir) if n in da]
        drin = set(liste)
        # Was Default (noch) nicht kennt, steht dort oben -- wie neu Installiertes
        return [n for n in eigene if n not in drin] + liste

    def _shared_order(self) -> list[str]:
        """Reihenfolge von Default ohne Frameworks.

        Frameworks gehen unabhaengig von active_mods.json ins Spiel und
        haben ihren eigenen Bereich -- geteilt werden sie nie.
        """
        frameworks = {e.name for e in self._current_mod_entries
                      if e.is_direct_install}
        return [n for n in self._default_order() if n not in frameworks]

    def _refresh_profile_counts(self) -> None:
        # Nur die Profilkarten zeigen Zahlen je Profil
        auffrischen = getattr(self._profile_bar, "refresh_counts", None)
        if auffrischen is not None:
            auffrischen()

    def _sync_all_profiles(self) -> set[str]:
        """Geteiltes eintragen, bei getrennten Profilen Fremdes ausschalten.

        Returns:
            Namen der Profile, deren active_mods.json oder Reihenfolge sich
            geaendert hat.
        """
        # Trenner mit eigenem Zielpfad: was darunter geteilt ist, bleibt bei ihm
        mit_ziel = {e.name for e in self._current_mod_entries
                    if e.is_separator and getattr(e, "deploy_path", "")}
        profiles_dir = _active_instance_paths(self).profiles
        vorher = self._profile_states(profiles_dir)
        # Bei getrennten Profilen: Trenner anderer Profile sind im Zielprofil
        # unsichtbar -- Geteiltes darf nicht unter sie geraten
        besitzer = (mod_owners.load_owners(profiles_dir)
                    if self._separation_on() else None)
        # Übersetzungen teilt Default immer wie ihre Haupt-Mod
        self._translations_share_like_main()
        geaendert = shared_mods.sync_profiles(
            profiles_dir, self._shared_order(),
            self._shared_exclude(), mit_ziel, besitzer)
        gekoppelt = self._align_coupled()
        if gekoppelt:
            geaendert.add(gekoppelt)
        geaendert |= self._enforce_owners()
        # Ein geteilter Körper, der jetzt an ist, gewinnt (eigene Körper aus)
        for profil in sorted(geaendert):
            self._body_shared_wins(profil)
        # Zuletzt: Übersetzung ohne Haupt-Mod aus -- auch eine geteilte, die
        # der Abgleich eben angeschaltet hat
        gefolgt = self._translations_follow_all(vorher)
        if gefolgt:
            # Abgleich an, Übersetzung wieder aus: das ist keine Änderung
            nachher = self._profile_states(profiles_dir, geaendert | set(gefolgt))
            geaendert = {p for p in nachher if nachher[p] != vorher.get(p)}
            self._translations_followed(self._translations_net(gefolgt, vorher, nachher))
        knoepfe = getattr(self, "_body_buttons_schedule", None)
        if geaendert and knoepfe is not None:
            knoepfe()
        return geaendert

    def _profile_states(self, profiles_dir, names=None) -> dict:
        """{Profil: (An, Reihenfolge)} -- zum Vergleich vor/nach dem Abgleich."""
        return {p: (frozenset(read_active_mods(profiles_dir / p)),
                    tuple(read_profile_modlist(profiles_dir / p, profiles_dir)))
                for p in (names if names is not None else all_profiles(self))}

    def _align_coupled(self, backup: bool = False) -> str:
        """Das gekoppelte Profil bekommt fuer alles Geteilte die Reihenfolge
        von Default. Name des Profils, wenn sich dort etwas geaendert hat.

        Gesichert wird beim ersten Ausrichten und mit *backup* (Koppeln) --
        nicht bei jedem Zug, sonst saehe man vor lauter Sicherungen nichts.
        """
        ziel = self._coupled_profile()
        if not ziel or not self._shared_available():
            return ""
        profiles_dir = _active_instance_paths(self).profiles
        ergebnis = shared_mods.align_order(
            profiles_dir, shared_mods.DEFAULT_PROFILE, ziel,
            self._shared_order(), self._shared_exclude(),
            backup=backup or not shared_mods.has_align_backup(
                profiles_dir, ziel))
        if not ergebnis:
            return ""
        print(f"[SHARED] order of {ziel} aligned with Default ({ergebnis})",
              flush=True)
        # Sonst wundert man sich, warum ploetzlich eine andere Mod gewinnt
        schluessel = ("log.order_aligned_backup"
                      if ergebnis == shared_mods.ALIGNED_BACKUP
                      else "log.order_aligned")
        self._log_panel.add_log("info", tr(schluessel, profile=ziel))
        return ziel

    def _follow_shared_order(self, moved) -> None:
        """Nach dem Umsortieren: gekoppelte Profile ziehen gegenseitig nach,
        die anderen folgen Default bei dem, was dort verschoben wurde."""
        if (not moved or not self._shared_available()
                or not self._separation_on()):
            return
        profiles_dir = _active_instance_paths(self).profiles
        profil = self._shared_profile()
        gekoppelt = self._coupled_profile()
        if gekoppelt and profil == gekoppelt:
            # Erst nur das Gezogene neben seinen Nachbarn -- so rutscht keine
            # andere Mod an einer eigenen vorbei --, dann den Rest angleichen
            gefolgt = shared_mods.follow_moved(
                profiles_dir, gekoppelt, shared_mods.DEFAULT_PROFILE,
                self._shared_order(), moved, self._shared_exclude())
            if not (shared_mods.align_order(
                    profiles_dir, gekoppelt, shared_mods.DEFAULT_PROFILE,
                    self._shared_order(), self._shared_exclude()) or gefolgt):
                return      # Default hat nichts uebernommen
            print(f"[SHARED] Default follows {gekoppelt}", flush=True)
        elif not self._in_default_profile():
            return
        order = self._shared_order()
        # Auch das gekoppelte Profil: dort richtet der Abgleich danach den
        # Rest aus
        for p in all_profiles(self):
            if p in (shared_mods.DEFAULT_PROFILE, profil):
                continue
            shared_mods.follow_moved(profiles_dir, shared_mods.DEFAULT_PROFILE,
                                     p, order, moved, self._shared_exclude())

    def _sync_shared_mods(self) -> bool:
        """Geteilte Mods in alle Profile eintragen.

        Returns:
            True, wenn sich im aktuellen Profil An/Aus oder Reihenfolge
            geaendert hat.
        """
        if not self._shared_available():
            return False
        geaendert = self._sync_all_profiles()
        if geaendert:
            self._refresh_profile_counts()
        if self._shared_profile() not in geaendert:
            return False
        aktiv = read_active_mods(self._current_profile_path)
        for e in self._current_mod_entries:
            if not e.is_foreign:
                e.enabled = e.name in aktiv
        self._follow_order_on_disk()
        return True

    def _store_new_folders(self) -> None:
        """Eben gefundene Mod-Ordner gleich in die Reihenfolge schreiben.

        Sonst fehlten sie in den anderen Profilen, und wer dorthin wechselt,
        bekaeme sie beim Einlesen als neu -- und damit an. So stehen sie dort
        ganz oben und aus.
        """
        eigene = [e.name for e in self._current_mod_entries if not e.is_foreign]
        if not eigene:
            return
        bekannt = set(_read_order(self))
        neu = {n for n in eigene if n not in bekannt}
        if not neu:
            return
        _write_order(self, eigene)
        # Im offenen Profil an wie beim Einlesen -- auch nach dem naechsten Start
        an = {e.name for e in self._current_mod_entries
              if e.name in neu and e.enabled and not e.is_separator}
        if an and self._current_profile_path is not None:
            aktiv = read_active_mods(self._current_profile_path)
            if not an <= aktiv:
                write_active_mods(self._current_profile_path, aktiv | an)

    def _follow_order_on_disk(self) -> None:
        """Eintraege im Speicher nach der Reihenfolge der Datei ordnen.

        Der Abgleich kann neu Geteiltes ans Ende geschoben haben. Was nicht
        in der Datei steht (fremde Mods, eben erst gefundene Ordner), bleibt
        hinter seinem bisherigen Vorgaenger.
        """
        vorher = [e.name for e in self._current_mod_entries]
        da = set(vorher)
        liste = [n for n in _read_order(self) if n in da]
        drin = set(liste)
        reihenfolge = merge_hidden_order(
            liste, vorher, {n for n in vorher if n not in drin})
        if reihenfolge == vorher:
            return
        nach_name: dict[str, list] = {}
        for e in self._current_mod_entries:
            nach_name.setdefault(e.name, []).append(e)
        sortiert = []
        for n in reihenfolge:
            gruppe = nach_name.get(n)
            if gruppe:
                sortiert.append(gruppe.pop(0))
        self._current_mod_entries = sortiert
        for platz, eintrag in enumerate(self._current_mod_entries):
            eintrag.priority = platz

    def _split_shared(self, visible_entries: list) -> list:
        """Geteiltes abgleichen und kennzeichnen.

        Aus Default Geteiltes bleibt an seinem Platz in der Reihenfolge des
        Profils, eingefaerbt; ausschalten nimmt es nur hier heraus. Bei getrennten
        Profilen fehlen danach die Mods der anderen Profile.
        """
        self._shared_namen: set[str] = set()
        self._shared_forced: set[str] = set()
        if not self._shared_available():
            return visible_entries
        self._store_new_folders()
        # Bei getrennten Profilen zuerst zuordnen (neu installiert, noch nie
        # sortiert) -- sonst teilt und schaltet der Abgleich nach alter Lage
        self._adopt_new_mods()
        # Kleiderschrank: passende Kleidung für den Körper des Profils eintragen
        self._wardrobe_auto()
        self._wardrobe_new_later()
        if self._sync_shared_mods():
            # Reihenfolge oder An/Aus hat sich geaendert -- die Anzeige folgt
            reihenfolge = {id(e): i for i, e in enumerate(self._current_mod_entries)}
            visible_entries = sorted(
                visible_entries, key=lambda e: reihenfolge.get(id(e), len(reihenfolge)))
        profiles_dir = _active_instance_paths(self).profiles
        data = shared_mods.load_shared(profiles_dir)
        namen = shared_mods.shared_names(
            data, self._shared_profile(), self._shared_order(),
            self._shared_exclude())
        self._shared_namen = set(namen)
        # Eine geteilte Übersetzung, deren Haupt-Mod hier aus ist, ist aus
        an = {e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}
        ohne = {t for t, haupt in self._translation_pairs().items() if haupt not in an}
        self._shared_forced = {n for n in namen
                               if not shared_mods.is_separator(n) and n not in ohne}
        # Bei getrennten Profilen fehlen ausserdem die Mods der anderen
        return self._split_owned(visible_entries)

    def _mark_shared_rows(self, rows: list) -> list:
        """Zeilen aus Default kennzeichnen (eingefaerbt, eigener Tooltip)."""
        geteilt = getattr(self, "_shared_namen", set())
        for zeile in rows:
            zeile.is_shared = zeile.folder_name in geteilt
        rows = _main(self, "_bl_number_rows", rows, default=rows)
        # Mods in mehreren Profilen: Spalte „Auch in“
        return self._mark_also_rows(rows)

    def _refresh_shared_view(self) -> None:
        """Liste neu aufbauen, ohne die Mods neu einzulesen.

        Nach geaendertem Teilen oder Zuordnen -- fremde Mods und Presets
        bleiben, wie sie sind.
        """
        if self._bg3_installer is not None:
            return
        if getattr(self, "_main_view", False) and _main(self, '_main_on', default=False):
            _main(self, '_main_show_view')
            return
        visible = [
            e for e in self._current_mod_entries
            if not e.is_direct_install
        ]
        visible = self._split_shared(visible)
        visible = _main(self, '_split_sleeping', visible, default=visible)
        visible = self._split_presets(self._current_plugin, visible)
        visible = self._split_wardrobe(visible)
        visible = self._split_translations(visible)
        visible = _main(self, "_bl_arrange", visible, default=visible)
        conflict_data = self._compute_conflict_data()
        rows = self._mark_shared_rows(
            [mod_entry_to_row(e, conflict_data, self._group_manager)
             for e in visible])
        self._mod_list_view.source_model().set_mods(rows)
        self._mod_list_view._proxy_model.set_mod_entries(visible)
        self._mod_list_view._tree._apply_separator_filter()
        self._update_active_count()

    def _toggle_shared_row(self, row: int) -> bool:
        """Klick auf eine Mod aus Default: ausschalten nimmt sie nur aus
        diesem Profil heraus.

        Returns:
            True, wenn die Zeile aus Default kommt (dann ist nichts zu tun).
        """
        model = self._mod_list_view.source_model()
        zeile = model._rows[row]
        if zeile.folder_name not in getattr(self, "_shared_forced", set()):
            return False
        if zeile.enabled or not self._take_out_here([zeile.folder_name]):
            zeile.enabled = True
            index = model.index(row, 0)
            model.dataChanged.emit(index, model.index(row, model.columnCount() - 1))
        return True

    # ── Im Zielprofil herausnehmen ────────────────────────────────

    def _take_out_backup(self) -> bool:
        """Sicherung vor dem ersten Herausnehmen -- einmal je Instanz und Sitzung."""
        if getattr(self, "_take_out_backup_for", None) == self._current_instance_path:
            return True
        fehler = self._wardrobe_backup()
        if fehler:
            self._log_panel.add_log("warning", tr("log.shared_backup_failed", error=fehler))
            Toast(self, tr("log.shared_backup_failed", error=fehler))
            return False
        self._take_out_backup_for = self._current_instance_path
        return True

    def _take_out_here(self, names) -> list[str]:
        """Geteilte Mods oder Trenner nur in diesem Profil ausschalten.

        Ein Trenner nimmt alle Mods unter sich mit. Gibt die Namen zurueck,
        die herausgenommen wurden.
        """
        if (not names or not self._shared_available()
                or self._in_default_profile()):
            return []
        # Übersetzungen gehen mit ihrer Haupt-Mod heraus
        names = self._with_translations(names)
        profiles_dir = _active_instance_paths(self).profiles
        profil = self._shared_profile()
        data = shared_mods.load_shared(profiles_dir)
        order = self._shared_order()
        # Nur, was vorher hereinkam, geht hier aus -- eine eigene Mod unter
        # dem Trenner (früher herausgenommen, wieder angehakt) bleibt
        kandidaten = {k for n in names for k in (
            shared_mods.separator_children(n, order)
            if shared_mods.is_separator(n) else [n])}
        # Wirklich hereingekommen: geteilt, in Default an, Default gehörend
        vorher = kandidaten & set(shared_mods.shared_names(
            data, profil, order, self._shared_exclude()))
        raus = [n for n in names
                if shared_take_out.take_out(data, n, profil, order)]
        # Eine Übersetzung teilt Default wie ihre Haupt-Mod -- hier herausgenommen
        # merkt sie sich das als Ausnahme, sonst kehrte sie beim Abgleich zurück
        from anvil.core import mod_translations as T
        paare = self._translation_pairs()
        for n in set(raus) & set(paare):
            if T.root_of(n, paare) not in raus:  # einzeln, ohne ihre Haupt-Mod
                data.exceptions[n] = sorted({*data.exceptions.get(n, ()), profil})
        if not raus or not self._take_out_backup():
            return []
        if not shared_mods.save_shared(profiles_dir, data):
            Toast(self, tr("toast.shared_save_failed"))
            return []
        weg = vorher - set(shared_mods.shared_names(
            data, profil, order, self._shared_exclude()))
        self._sync_all_profiles()
        pfad = self._current_profile_path
        aktiv = read_active_mods(pfad)
        if aktiv & weg:
            write_active_mods(pfad, aktiv - weg)
        aktiv = read_active_mods(pfad)
        for e in self._current_mod_entries:
            if not e.is_foreign:
                e.enabled = e.name in aktiv
        self._refresh_profile_counts()
        self._refresh_shared_view()
        self._schedule_redeploy()
        anzeige = {e.name: e.display_name or e.name for e in self._current_mod_entries}
        namen = ", ".join(anzeige.get(n, n) for n in raus[:3]) + (" …" if len(raus) > 3 else "")
        self._log_panel.add_log("info", tr("log.shared_taken_out", profile=profil, names=namen))
        if len(raus) == 1:
            # Eine Übersetzung allein: zurück geht sie hier im Profil selbst
            schluessel = ("translation.taken_out_here" if raus[0] in paare
                          and T.root_of(raus[0], paare) not in raus else "toast.shared_taken_out")
            Toast(self, tr(schluessel, name=anzeige.get(raus[0], raus[0])))
        else:
            Toast(self, tr("toast.shared_taken_out_many", count=len(raus)))
        return raus

    def _shared_separators_here(self, names) -> list[str]:
        """Die Trenner aus *names*, die Default in dieses Profil teilt und die
        hier gerade ankommen (sonst gibt es nichts herauszunehmen)."""
        if not self._shared_available() or self._in_default_profile():
            return []
        data = shared_mods.load_shared(_active_instance_paths(self).profiles)
        profil = self._shared_profile()
        kommt = set(shared_mods.shared_names(
            data, profil, self._shared_order(), self._shared_exclude()))
        return [n for n in names if shared_mods.is_separator(n)
                and profil in data.separators.get(n, ()) and n in kommt]

    def _confirm_take_out_separators(self, separators, profiles, extra=()) -> bool:
        """Nachfragen, bevor ein ganzer Trenner aus Profilen herausgeht.
        *extra*: weitere Mods, die dabei mit herausgehen (zählen mit)."""
        if not separators:
            return True
        order = self._shared_order()
        anzeige = {e.name: e.display_name or e.name for e in self._current_mod_entries}
        data = shared_mods.load_shared(_active_instance_paths(self).profiles)
        # Nur, was dort gerade wirklich ankommt (in Default an, nicht schon heraus)
        kommt = {n for p in profiles for n in shared_mods.shared_names(
            data, p, order, self._shared_exclude())}
        mit = {k for t in separators for k in shared_mods.separator_children(t, order)
               if k in kommt}
        anzahl = sum(1 for k in mit | set(extra) if not is_any_separator(k))
        antwort = QMessageBox.question(
            self, tr("dialog.take_out_separator_title"),
            tr("dialog.take_out_separator_message" if len(separators) == 1
               else "dialog.take_out_separators_message",
               names=", ".join(f"„{anzeige.get(t, t)}“" for t in separators),
               count=anzahl, profiles=", ".join(f"„{p}“" for p in profiles)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        return antwort == QMessageBox.StandardButton.Yes

    # ── Rechtsklick in Default ────────────────────────────────────

    def _share_targets(self) -> list[str]:
        return [p for p in self._get_profile_list()
                if p != shared_mods.DEFAULT_PROFILE]

    def _can_share(self, rows: list[int]) -> bool:
        if not (self._shared_available() and self._in_default_profile()):
            return False
        # Mit Haupt-Profil schaltet man die Profile direkt an der Profil-Karte
        if _main(self, "_main_on", default=False):
            return False
        if not self._share_targets():
            return False
        return bool(self._share_entries(rows))

    def _share_entries(self, rows: list[int]) -> list:
        # Bei getrennten Profilen teilt Default nur, was ihm gehoert -- ein
        # Trenner eines anderen Profils wuerde sonst still nichts teilen
        fremd = self._shared_exclude()
        gewaehlt = [e for e in (self._entry_for_row(r) for r in rows) if e is not None]
        # Ein Unter-Trenner allein waere nur ein leerer Ordner: er teilt seine Mods mit
        subs = [e.name for e in gewaehlt if getattr(e, "is_subseparator", False)]
        if subs:
            from anvil.core.subseparators import children_map
            kinder = children_map([e.name for e in self._current_mod_entries])
            dazu = {k for s in subs for k in kinder.get(s, ())}
            namen = {e.name for e in gewaehlt}
            gewaehlt += [e for e in self._current_mod_entries
                         if e.name in dazu and e.name not in namen]
        return [e for e in gewaehlt
                if not e.is_foreign
                and not e.is_direct_install and e.name not in fremd]

    def _share_entries_by_name(self, names) -> list:
        """Einträge zu *names*, die Default teilen kann (wie _share_entries)."""
        fremd = self._shared_exclude()
        return [e for e in self._current_mod_entries
                if e.name in names and not e.is_foreign
                and not e.is_direct_install and e.name not in fremd]

    def _ctx_share_to_profiles(self, rows: list[int]) -> None:
        from anvil.dialogs.share_profiles_dialog import ShareProfilesDialog

        if not self._can_share(rows):
            return
        eintraege = self._share_entries(rows)
        profiles_dir = _active_instance_paths(self).profiles
        data = shared_mods.load_shared(profiles_dir)
        ziele = self._share_targets()
        order = self._shared_order()

        def ueber_trenner(e) -> set[str]:
            if e.is_separator:
                return set()
            trenner = shared_mods.separator_of(e.name, order)
            if not trenner:
                return set()
            return (set(data.separators.get(trenner, ()))
                    - set(data.exceptions.get(e.name, ())))

        zustand: dict[str, Qt.CheckState] = {}
        via: set[str] = set()
        for profil in ziele:
            if all(profil in ueber_trenner(e) for e in eintraege):
                via.add(profil)
            an = sum(1 for e in eintraege
                     if shared_take_out.comes_in(data, e.name, profil, order))
            if an == 0:
                zustand[profil] = Qt.CheckState.Unchecked
            elif an == len(eintraege):
                zustand[profil] = Qt.CheckState.Checked
            else:
                zustand[profil] = Qt.CheckState.PartiallyChecked

        if len(eintraege) == 1:
            e = eintraege[0]
            titel = tr("dialog.share_header", name=e.display_name or e.name)
        else:
            titel = tr("dialog.share_header_many", count=len(eintraege))

        dlg = ShareProfilesDialog(self, titel, ziele, zustand, set(), via=via)
        _center_on_parent(dlg)
        if not dlg.exec():
            return

        auswahl = dlg.auswahl()
        # Übersetzungen werden mit ihrer Haupt-Mod geteilt, nie einzeln
        dabei = {e.name for e in eintraege}
        mit = set(self._with_translations(dabei)) - dabei
        eintraege = eintraege + [e for e in self._share_entries_by_name(mit)]
        uebersetzungen = set(self._translation_pairs())
        # Ein ganzer Trenner geht heraus: erst fragen
        weg = {p for p, stand in auswahl.items()
               if stand == Qt.CheckState.Unchecked and stand != zustand.get(p)}
        trenner_raus = [e.name for e in eintraege if e.is_separator
                        and any(p in data.separators.get(e.name, ()) for p in weg)]
        profile_raus = sorted({p for p in weg
                               if any(p in data.separators.get(t, ())
                                      for t in trenner_raus)})
        # Nein: der Trenner bleibt samt mitmarkierten Mods geteilt, alles andere gilt
        trenner_bleibt = (set() if self._confirm_take_out_separators(
            trenner_raus, profile_raus) else set(trenner_raus))
        bleibt = trenner_bleibt | {k for t in trenner_bleibt
                                   for k in shared_mods.separator_children(t, order)}
        # Nur, was am Schalter geändert wurde -- „aus“ heißt sonst bei einem
        # Trenner auch: einzeln Geteiltes darunter aus unberührten Profilen nehmen
        geaendert = {p: stand for p, stand in auswahl.items() if stand != zustand.get(p)}
        # Trenner zuerst: eine Mod darunter sieht dann schon den neuen Stand
        for e in sorted(eintraege, key=lambda x: not x.is_separator):
            for profil, stand in geaendert.items():
                if stand == Qt.CheckState.Checked:
                    if shared_take_out.comes_in(data, e.name, profil, order):
                        continue
                    # Körper einer anderen Familie nicht in dieses Profil
                    kommt = ([e.name] if not e.is_separator
                             else shared_mods.separator_children(e.name, order))
                    gesperrt = self._body_family_blocked(kommt, profil)
                    if gesperrt:
                        self._body_family_toast(gesperrt, profil)
                        continue
                    shared_take_out.put_back(data, e.name, profil, order)
                elif stand == Qt.CheckState.Unchecked and not (
                        e.name in bleibt and profil in profile_raus):
                    shared_take_out.take_out(data, e.name, profil, order)
        # Neu angehakt: eine dort einzeln ausgeschaltete Übersetzung kommt mit
        an = {p for p, stand in geaendert.items() if stand == Qt.CheckState.Checked}
        for e in eintraege:
            if e.name in uebersetzungen and data.exceptions.get(e.name):
                rest = sorted(set(data.exceptions[e.name]) - an)
                if rest:
                    data.exceptions[e.name] = rest
                else:
                    del data.exceptions[e.name]
        if not shared_mods.save_shared(profiles_dir, data):
            Toast(self, tr("toast.shared_save_failed"))
            return
        if self._sync_all_profiles():
            self._refresh_profile_counts()
        namen = ", ".join(e.display_name or e.name for e in eintraege[:3])
        if len(eintraege) > 3:
            namen += " …"
        self._log_panel.add_log("info", tr("log.shared_changed", names=namen))
