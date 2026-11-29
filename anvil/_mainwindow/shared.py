"""Hauptfenster: Mods aus Default in anderen Profilen einschalten."""

from __future__ import annotations

from PySide6.QtCore import Qt

from anvil.core import shared_mods
from anvil.core.mod_list_io import read_active_mods
from anvil.core.translator import tr
from anvil.core.ui_helpers import _center_on_parent
from anvil.models.mod_list_model import mod_entry_to_row
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths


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

    def _shared_order(self) -> list[str]:
        """Reihenfolge ohne fremde Mods und Frameworks.

        Frameworks gehen unabhaengig von active_mods.json ins Spiel und
        haben ihren eigenen Bereich -- geteilt werden sie nie.
        """
        return [e.name for e in self._current_mod_entries
                if not e.is_foreign and not e.is_direct_install]

    def _refresh_profile_counts(self) -> None:
        # Nur die Profilkarten zeigen Zahlen je Profil
        auffrischen = getattr(self._profile_bar, "refresh_counts", None)
        if auffrischen is not None:
            auffrischen()

    def _sync_all_profiles(self) -> set[str]:
        """Geteiltes eintragen, bei getrennten Profilen Fremdes ausschalten.

        Returns:
            Namen der Profile, deren active_mods.json sich geaendert hat.
        """
        geaendert = shared_mods.sync_profiles(
            _active_instance_paths(self).profiles, self._shared_order(),
            self._shared_exclude())
        return geaendert | self._enforce_owners()

    def _sync_shared_mods(self) -> bool:
        """Geteilte Mods in alle Profile eintragen.

        Returns:
            True, wenn sich der An/Aus-Stand im aktuellen Profil geaendert hat.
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
        return True

    def _split_shared(self, visible_entries: list) -> list:
        """Geteilte Mods aus der Liste nehmen und in „Aus Default“ zeigen.

        Wie bei den Presets bleiben die Eintraege in ``_current_mod_entries``
        -- nur so stehen sie weiter in der modlist.txt und werden ausgerollt.
        """
        self._shared_namen: set[str] = set()
        self._shared_forced: set[str] = set()
        self._shared_block: set[str] = set()
        self._shared_geteilt: set[str] = set()
        if not self._shared_available():
            self._mod_list_view.load_shared([])
            return visible_entries
        # Bei getrennten Profilen zuerst zuordnen (neu installiert, noch nie
        # sortiert) -- sonst teilt und schaltet der Abgleich nach alter Lage
        self._adopt_new_mods()
        self._sync_shared_mods()
        profiles_dir = _active_instance_paths(self).profiles
        order = self._shared_order()
        profil = self._shared_profile()
        data = shared_mods.load_shared(profiles_dir)
        namen = shared_mods.shared_names(data, profil, order, self._shared_exclude())
        self._shared_forced = {n for n in namen if not shared_mods.is_separator(n)}
        # Der Block steht in der modlist.txt mit Frameworks -- ohne sie
        # liefe das Einfuegen und Umsortieren an ihnen in den Block hinein.
        voll = [e.name for e in self._current_mod_entries if not e.is_foreign]
        self._shared_block = shared_mods.separator_block_names(data, profil, voll)

        nach_name = {e.name: e for e in self._current_mod_entries
                     if not e.is_foreign}
        # Ein entsperrtes Framework unter dem geteilten Trenner wuerde hier
        # allein ohne seinen Trenner stehen. Es wandert mit in den Bereich,
        # wird aber nicht geteilt: Frameworks schaltet ihr eigener Zustand.
        sichtbar = {e.name for e in visible_entries}
        frameworks = {
            n for n in self._shared_block
            if n in sichtbar and nach_name[n].is_direct_install
        }
        self._shared_geteilt = set(namen)
        self._shared_namen = set(namen) | frameworks
        im_bereich = [n for n in voll if n in self._shared_namen]

        def trenner_name(trenner: str) -> str:
            eintrag = nach_name.get(trenner)
            if eintrag is not None and eintrag.display_name:
                return eintrag.display_name
            return trenner.removesuffix("_separator")

        mit_mods = {
            shared_mods.separator_of(n, voll) for n in im_bereich
            if not shared_mods.is_separator(n)
        }
        eintraege = []
        for name in im_bereich:
            e = nach_name.get(name)
            if e is None:
                continue
            if e.is_separator:
                # Ein geteilter Trenner ohne Mods fehlt in der Liste -- er
                # bekommt eine eigene Zeile, damit nichts unsichtbar bleibt.
                if name not in mit_mods:
                    eintraege.append({
                        "folder": name,
                        "name": tr("label.shared_empty_separator"),
                        "separator": trenner_name(name),
                        "enabled": True,
                        "empty_separator": True,
                    })
                continue
            eintraege.append({
                "folder": name,
                "name": e.display_name or name,
                "separator": trenner_name(shared_mods.separator_of(name, voll)),
                "enabled": bool(e.enabled),
                "framework": name in frameworks,
            })
        self._mod_list_view.load_shared(eintraege)
        rest = [e for e in visible_entries if e.name not in self._shared_namen]
        # Bei getrennten Profilen fehlen ausserdem die Mods der anderen
        return self._split_owned(rest)

    def _refresh_shared_view(self) -> None:
        """Liste neu aufbauen, ohne die Mods neu einzulesen.

        Nach Profilwechsel oder geaendertem Teilen stehen andere Mods in
        „Aus Default“ -- fremde Mods und Presets bleiben, wie sie sind.
        """
        if self._bg3_installer is not None:
            return
        offen = self._unlocked_framework_mods()
        visible = [
            e for e in self._current_mod_entries
            if not e.is_direct_install or e.name in offen
        ]
        visible = self._split_shared(visible)
        visible = self._split_presets(self._current_plugin, visible)
        conflict_data = self._compute_conflict_data()
        rows = [mod_entry_to_row(e, conflict_data, self._group_manager)
                for e in visible]
        self._mod_list_view.source_model().set_mods(rows)
        self._mod_list_view._proxy_model.set_mod_entries(visible)
        self._mod_list_view._tree._apply_separator_filter()
        self._update_active_count()

    def _shared_view_stale(self) -> bool:
        """True, wenn die Liste fuer das aktuelle Profil anders aussehen muss."""
        if not self._shared_available():
            return bool(getattr(self, "_shared_namen", set()))
        if self._separation_on():
            # Jedes Profil zeigt andere Mods
            return True
        namen = set(shared_mods.shared_names(
            shared_mods.load_shared(_active_instance_paths(self).profiles),
            self._shared_profile(), self._shared_order()))
        return namen != getattr(self, "_shared_geteilt", set())

    def _on_shared_framework_toggled(self, folder: str, enabled: bool) -> None:
        """Entsperrtes Framework im Bereich geschaltet -- wie in der Liste."""
        for e in self._current_mod_entries:
            if e.name == folder:
                e.enabled = enabled
                break
        else:
            return
        self._sync_framework_active(folder, enabled)
        self._write_current_modlist()
        self._update_active_count()
        self._schedule_redeploy()
        # Wie beim Haken in der Liste: wer gewinnt, kann sich geaendert haben
        model = self._mod_list_view.source_model()
        konflikte = self._compute_conflict_data()
        for zeile in model._rows:
            zeile.conflicts = konflikte.get(zeile.folder_name, "")
        if model.rowCount():
            model.dataChanged.emit(
                model.index(0, 0),
                model.index(model.rowCount() - 1, model.columnCount() - 1),
            )

    def _on_shared_toggle_refused(self, folder: str) -> None:
        if shared_mods.is_separator(folder):
            Toast(self, tr("toast.shared_separator_only_in_default"))
        else:
            Toast(self, tr("toast.shared_only_in_default"))

    # ── Rechtsklick in Default ────────────────────────────────────

    def _share_targets(self) -> list[str]:
        return [p for p in self._get_profile_list()
                if p != shared_mods.DEFAULT_PROFILE]

    def _can_share(self, rows: list[int]) -> bool:
        if not (self._shared_available() and self._in_default_profile()):
            return False
        if not self._share_targets():
            return False
        return bool(self._share_entries(rows))

    def _share_entries(self, rows: list[int]) -> list:
        # Bei getrennten Profilen teilt Default nur, was ihm gehoert -- ein
        # Trenner eines anderen Profils wuerde sonst still nichts teilen
        fremd = self._shared_exclude()
        return [e for e in (self._entry_for_row(r) for r in rows)
                if e is not None and not e.is_foreign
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
        gesperrt: set[str] = set()
        for profil in ziele:
            ueber = sum(1 for e in eintraege if profil in ueber_trenner(e))
            if ueber == len(eintraege):
                # Kommt schon ganz ueber den Trenner -- hier nichts zu tun
                gesperrt.add(profil)
                continue
            an = sum(1 for e in eintraege
                     if profil in data.targets(e.name) or profil in ueber_trenner(e))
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

        dlg = ShareProfilesDialog(self, titel, ziele, zustand, gesperrt)
        _center_on_parent(dlg)
        if not dlg.exec():
            return

        auswahl = dlg.auswahl()
        bleibt_an = False
        for e in eintraege:
            jetzt = set(data.targets(e.name))
            ueber = ueber_trenner(e)
            for profil, stand in auswahl.items():
                if profil in ueber:
                    # Kommt schon ueber den Trenner -- „an“ legt keinen
                    # eigenen Eintrag an, ein unberuehrter Teilzustand aendert
                    # nichts. Nur „aus“ entfernt ihn; an bleibt sie trotzdem.
                    if stand == Qt.CheckState.Unchecked:
                        jetzt.discard(profil)
                        bleibt_an = True
                elif stand == Qt.CheckState.Checked:
                    jetzt.add(profil)
                elif stand == Qt.CheckState.Unchecked:
                    jetzt.discard(profil)
            if e.is_separator:
                # Ab jetzt regelt der Trenner diese Profile. Ein eigener
                # Eintrag einer Mod darunter liesse sie sonst an, wenn das
                # Teilen des Trenners aufgehoben wird.
                betroffen = jetzt | set(data.targets(e.name))
                for mod in shared_mods.separator_children(e.name, order):
                    rest = set(data.targets(mod)) - betroffen
                    data.set_targets(mod, rest)
            data.set_targets(e.name, jetzt)
        if not shared_mods.save_shared(profiles_dir, data):
            Toast(self, tr("toast.shared_save_failed"))
            return
        if self._sync_all_profiles():
            self._refresh_profile_counts()
        namen = ", ".join(e.display_name or e.name for e in eintraege[:3])
        if len(eintraege) > 3:
            namen += " …"
        self._log_panel.add_log("info", tr("log.shared_changed", names=namen))
        if bleibt_an:
            Toast(self, tr("toast.shared_kept_by_separator"))
