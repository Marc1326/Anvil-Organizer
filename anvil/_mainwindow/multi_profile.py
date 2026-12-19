"""Hauptfenster: eine Mod in mehreren Profilen (Cyberpunk, Profile getrennt).

In jedem dieser Profile ist sie eine ganz normale eigene Mod: eigener Platz
in der Reihenfolge, eigener Schalter. Die Spalte „Auch in“ zeigt die anderen
Profile mit der Prioritaet dort. Default bleibt, wie es ist -- dort gibt es
weder den Rechtsklick noch die Spalte.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt

from anvil.core import mod_owners, shared_mods, shared_take_out
from anvil.core import mod_translations as T
from anvil.core.translator import tr
from anvil.core.ui_helpers import _center_on_parent
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _main, _active_instance_paths, _order_profile, _read_order


class _MultiProfileMixin:
    def _multi_profile_on(self) -> bool:
        """Darf eine Mod hier in mehreren Profilen liegen?"""
        plugin = getattr(self, "_current_plugin", None)
        return (bool(getattr(plugin, "GameModsInSeveralProfiles", False))
                and self._separation_on()
                and not _main(self, '_main_on', default=False)      # Haupt-Profil: jede Mod nur einmal
                and not self._in_default_profile())

    def _multi_profile_entries(self, rows: list[int]) -> list:
        """Eigene Mods der Auswahl (keine Trenner, Frameworks, Geteiltes)."""
        if not self._multi_profile_on():
            return []
        aktuell = self._current_profile_path.name
        if not any(p not in (aktuell, mod_owners.DEFAULT_PROFILE)
                   for p in self._get_profile_list()):
            return []
        zeilen = self._mod_list_view.source_model()._rows
        geteilt = {zeilen[r].folder_name for r in rows
                   if 0 <= r < len(zeilen) and getattr(zeilen[r], "is_shared", False)}
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        eintraege = []
        for r in rows:
            e = self._entry_for_row(r)
            if (e is None or e.is_separator or getattr(e, "is_subseparator", False) or e.is_foreign or e.is_direct_install
                    or e.name in geteilt
                    or not mod_owners.owns(e.name, aktuell, owners, also)):
                continue
            eintraege.append(e)
        return eintraege

    # ── Rechtsklick: Auch in Profil nutzen … ──────────────────────

    def _ctx_also_in_profiles(self, rows: list[int]) -> None:
        from anvil.dialogs.share_profiles_dialog import ShareProfilesDialog

        eintraege = self._multi_profile_entries(rows)
        if not eintraege:
            return
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        aktuell = self._current_profile_path.name
        ziele = [p for p in self._get_profile_list()
                 if p != mod_owners.DEFAULT_PROFILE]
        zustand: dict[str, Qt.CheckState] = {}
        for profil in ziele:
            if profil == aktuell:
                continue
            drin = sum(1 for e in eintraege
                       if mod_owners.owns(e.name, profil, owners, also))
            if drin == 0:
                zustand[profil] = Qt.CheckState.Unchecked
            elif drin == len(eintraege):
                zustand[profil] = Qt.CheckState.Checked
            else:
                zustand[profil] = Qt.CheckState.PartiallyChecked
        if len(eintraege) == 1:
            e = eintraege[0]
            titel = tr("dialog.also_header", name=e.display_name or e.name)
        else:
            titel = tr("dialog.also_header_many", count=len(eintraege))
        dlg = ShareProfilesDialog(
            self, titel, ziele, zustand, {aktuell},
            window_title=tr("dialog.also_title"),
            explanation=tr("dialog.also_explanation"),
            locked_key="dialog.also_this_profile",
            partly_key="dialog.also_partly")
        _center_on_parent(dlg)
        if not dlg.exec():
            return
        self._apply_also_in(eintraege, dlg.auswahl())

    def _apply_also_in(self, eintraege: list, auswahl: dict) -> None:
        """Gewaehlte Profile setzen; Neues dort an derselben Stelle wie hier,
        mit demselben Schalter."""
        profiles_dir = _active_instance_paths(self).profiles
        aktuell = self._current_profile_path.name
        # Der aktuelle Stand muss auf der Platte sein, bevor er umzieht
        self._write_current_modlist()
        tr_vorher = self._translation_owner_snapshot()
        hier_an = {e.name for e in self._current_mod_entries
                   if e.enabled and not e.is_foreign}
        dazu: dict[str, list[str]] = {}
        weg = 0
        for e in eintraege:
            owners = mod_owners.load_owners(profiles_dir)
            jetzt = mod_owners.profiles_of(
                e.name, owners, mod_owners.load_also(profiles_dir, owners))
            neu = set(jetzt)
            for profil, stand in auswahl.items():
                if stand == Qt.CheckState.Checked:
                    neu.add(profil)
                elif stand == Qt.CheckState.Unchecked:
                    neu.discard(profil)
            neu.add(aktuell)
            for profil in sorted(neu - jetzt):
                if self._body_family_blocked([e.name], profil):
                    neu.discard(profil)
                    self._body_family_toast([e.name], profil)
            if neu == jetzt or not mod_owners.set_profiles(profiles_dir, e.name, neu):
                continue
            weg += len(jetzt - neu)
            for profil in neu - jetzt:
                dazu.setdefault(profil, []).append(e.name)
        if not dazu and not weg:
            return
        for profil, namen in dazu.items():
            self._place_in_profile(profil, namen, hier_an & set(namen))
            self._body_arrived(profil, namen)
            self._translation_alone_hint(namen, profil)
        # Ihre Übersetzungen liegen danach in denselben Profilen
        self._translations_follow_owner(tr_vorher)
        namen = ", ".join(e.display_name or e.name for e in eintraege[:3])
        if len(eintraege) > 3:
            namen += " …"
        self._log_panel.add_log("info", tr("log.also_in_changed", names=namen))
        Toast(self, tr("toast.also_in_changed"))
        self._reload_mod_list()
        self._refresh_profile_counts()
        self._schedule_redeploy()

    def _place_in_profile(self, profil: str, namen: list[str],
                          an: set[str], source: list[str] | None = None) -> None:
        """*namen* im Profil *profil* einreihen wie hier; *an* dort einschalten.

        Es zaehlt nur, was das Zielprofil selbst hat: seine Mods als Nachbarn,
        seine und die Default-Trenner. Ein fremder Trenner kaeme sonst mit.
        """
        from anvil.core.mod_list_io import (
            place_like, read_active_mods, read_profile_modlist,
            write_active_mods, write_profile_modlist)
        profiles_dir = _active_instance_paths(self).profiles
        pfad = profiles_dir / profil
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        menge = set(namen)

        def zaehlt(n: str) -> bool:
            if mod_owners.is_separator(n):
                return mod_owners.owner_of(n, owners) in (profil, mod_owners.DEFAULT_PROFILE)
            return n in menge or mod_owners.owns(n, profil, owners, also)

        quelle = [n for n in (self._owner_order() if source is None else source) if zaehlt(n)]
        vorher = read_profile_modlist(pfad, profiles_dir)
        write_profile_modlist(
            pfad, place_like(vorher, quelle, namen, read_active_mods(pfad)),
            profiles_dir, propagate=False)
        if an:
            write_active_mods(pfad, read_active_mods(pfad) | an)

    # ── Installieren: die Mod liegt schon in einem anderen Profil ──

    def _other_profiles_of(self, name: str) -> list[str]:
        """Profile, in denen *name* liegt -- leer, wenn sie hier ohnehin zu sehen ist."""
        if not self._separation_on():
            return []
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        if name not in owners:
            return []
        profile = mod_owners.profiles_of(name, owners, mod_owners.load_also(profiles_dir, owners))
        if self._current_profile_path.name in profile or mod_owners.DEFAULT_PROFILE in profile:
            return []
        return sorted(profile)

    def _release_root(self, name: str) -> str:
        """Eine Übersetzung folgt ihrer Haupt-Mod -- freigegeben wird die Haupt-Mod."""
        paare = self._translation_pairs()
        return T.root_of(name, paare) if name in paare else name

    def _hidden_default_mod(self, name: str) -> dict | None:
        """Gehoert *name* Default und ist hier nicht zu sehen?

        None: nein. Sonst ``freigeben``: in Default an, hier nur nicht
        freigegeben (und keine Körper-Sperre). Sonst ist sie in Default aus
        (der Hauptschalter) -- ``ziele`` sind die Profile, in die sie mit dem
        Einschalten dort kaeme -- oder ``gesperrt``. ``haupt``: was
        freigegeben wird (bei einer Übersetzung ihre Haupt-Mod).
        """
        if (not self._separation_on() or not self._shared_available()
                or self._in_default_profile()):
            return None
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        order = self._shared_order()   # ohne Frameworks -- die teilt Default nie
        if name in owners or name not in order or shared_mods.is_separator(name):
            return None
        data = shared_mods.load_shared(profiles_dir)
        fremd = set(owners)
        aktuell = self._current_profile_path.name
        if name in shared_mods.shared_names(data, aktuell, order, fremd):
            return None
        haupt = self._release_root(name)
        if haupt in owners or haupt not in order:
            return None   # Übersetzung einer Mod, die Default nicht teilt
        def an(n: str) -> bool:
            return data.default_on is None or n in data.default_on
        # Eine Übersetzung schaltet mit ihrer Haupt-Mod: ist die aus, gilt der Hinweis ihr
        aus = "" if an(name) else (haupt if not an(haupt) else name)
        gesperrt = not aus and bool(self._body_family_blocked(list(dict.fromkeys([haupt, name])), aktuell))
        ziele = sorted(
            p for p in self._get_profile_list() if p != mod_owners.DEFAULT_PROFILE
            and aus in shared_mods.shared_names(data, p, order, fremd, switched=False)) if aus else []
        return {"freigeben": not aus and not gesperrt, "gesperrt": gesperrt,
                "ziele": ziele, "haupt": haupt, "aus": aus}

    def _lies_elsewhere(self, name: str) -> bool:
        """Liegt *name* woanders und ist hier nicht zu sehen? Dann fragt das Fenster."""
        return bool(self._other_profiles_of(name)) or self._hidden_default_mod(name) is not None

    def _ask_other_profile(self, name: str, archive: Path) -> str:
        """Fenster statt „Mod existiert schon“, wenn sie in einem anderen Profil liegt
        -- oder in Default, hier aber nicht zu sehen ist.

        "" = betrifft nicht, "cancel" = abgebrochen, sonst die Wahl aus dem Fenster.
        Die gewaehlten Profile merkt sich ``_also_chosen`` fuer ``_also_here``.
        """
        profile = self._other_profiles_of(name)
        default = None if profile else self._hidden_default_mod(name)
        self._also_from_default = default is not None
        if not profile and default is None:
            return ""
        aktuell = self._current_profile_path.name
        if default is None:
            hier = self._multi_profile_on()
            alle = [p for p in self._get_profile_list() if p != mod_owners.DEFAULT_PROFILE]
            hinweis = ""
        else:
            freigeben, ziele = default["freigeben"], default["ziele"]
            profiles_dir = _active_instance_paths(self).profiles
            data = shared_mods.load_shared(profiles_dir)
            order = self._shared_order()
            fremd = self._shared_exclude()
            # Ersetzen trifft auch die Profile, in denen sie gerade zu sehen ist
            profile = [mod_owners.DEFAULT_PROFILE] + sorted(
                p for p in self._get_profile_list() if p != mod_owners.DEFAULT_PROFILE
                and name in shared_mods.shared_names(data, p, order, fremd))
            hier, alle = freigeben, [aktuell]
            haupt = default["haupt"]
            if freigeben:
                hinweis = tr("otherprof.default_hidden")
                if haupt != name and not shared_take_out.comes_in(data, haupt, aktuell, order):
                    hinweis += " " + tr("otherprof.with_main", main=haupt)
            else:
                # Bei einer Übersetzung zuerst: sie folgt ihrer Haupt-Mod
                hinweis = (tr("otherprof.is_translation", main=haupt) + " ") if haupt != name else ""
                if default["gesperrt"]:
                    hinweis += tr("otherprof.default_blocked", mod=haupt)
                elif aktuell in ziele:
                    hinweis += tr("otherprof.default_off", mod=default["aus"],
                                  profiles=", ".join(ziele))
                else:
                    hinweis += tr("otherprof.default_off_none", mod=default["aus"])
        from anvil.core.framework_state import read_meta_version
        from anvil.core.mod_metadata import read_meta_ini
        from anvil.core.nexus_filename_parser import extract_nexus_version
        from anvil.core.nexus_updates import version_key
        from anvil.dialogs.other_profile_mod_dialog import OtherProfileModDialog
        try:
            meta = read_meta_ini(_active_instance_paths(self).mods / name)
        except OSError:
            meta = {}
        # Der Dateiname traegt die Version der Datei, die .meta die der Mod-Seite
        alt = extract_nexus_version(meta.get("installationFile", "")) or meta.get("version", "")
        neu = extract_nexus_version(Path(archive).name) or read_meta_version(Path(archive)) or ""
        dlg = OtherProfileModDialog(
            self, name=name, profiles=profile, installed=alt, new=neu,
            newer=bool(alt and neu) and version_key(neu) > version_key(alt),
            can_use_here=hier, all_profiles=alle, current=aktuell,
            default_note=hinweis if default is not None else None)
        _center_on_parent(dlg)
        wahl = dlg.choice() if dlg.exec() else ""
        self._also_chosen = dlg.chosen()
        dlg.deleteLater()
        return wahl or "cancel"

    def _also_here(self, name: str) -> None:
        """Die Mod liegt ab jetzt auch in den gewaehlten Profilen.

        Hier kommt ihr Platz aus der Installation (Zielzeile oder Auffang-
        Trenner) wie bei einer neuen; in den anderen danach dieselbe Stelle
        (``_also_place_others``), aus wie jede neue Mod.
        """
        dazu = set(getattr(self, "_also_chosen", set()))
        self._also_pending = {}
        if getattr(self, "_also_from_default", False):
            self._also_from_default = False
            if dazu:   # gehört Default: dort für dieses Profil freigeben
                self._release_from_default(name)
            return
        for profil in sorted(dazu):
            if self._body_family_blocked([name], profil):
                dazu.discard(profil)
                self._body_family_toast([name], profil)
        if not dazu:
            return
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        jetzt = mod_owners.profiles_of(name, owners, mod_owners.load_also(profiles_dir, owners))
        tr_vorher = self._translation_owner_snapshot()
        if not mod_owners.set_profiles(profiles_dir, name, jetzt | dazu):
            return
        # Übersetzungen ziehen mit; richten erst, wenn die Mod ihren Platz hat
        mit = self._translations_follow_owner(tr_vorher)
        if mit or len(self._with_translations([name])) > 1:
            self._also_tr_moved = getattr(self, "_also_tr_moved", set()) | {name}
        aktuell = self._current_profile_path.name
        if aktuell in dazu:
            reihe = _read_order(self)
            if name in reihe:
                reihe.remove(name)
                from anvil.core.mod_list_io import write_profile_modlist
                write_profile_modlist(_order_profile(self), reihe, profiles_dir, propagate=False)
        # Quelle fuer die Stelle dort: dieses Profil -- oder, ist es nicht dabei, der Besitzer
        quelle = aktuell if aktuell in dazu else mod_owners.owner_of(name, owners)
        self._also_pending = {name: (sorted(dazu - {aktuell} - jetzt), quelle)}
        self._log_panel.add_log("info", tr("otherprof.log_also", name=name,
                                           profile=", ".join(sorted(dazu))))

    def _release_from_default(self, name: str) -> None:
        """Die Default-Mod *name* hier freigeben, ihre Übersetzungen mit --
        wie Rechtsklick in Default → „In Profilen aktivieren“ für dieses Profil.
        Der Abgleich schaltet sie hier an und reiht sie ein."""
        profil = self._current_profile_path.name
        haupt = self._release_root(name)
        gesperrt = self._body_family_blocked(list(dict.fromkeys([haupt, name])), profil)
        if gesperrt:
            self._body_family_toast(gesperrt, profil)
            return
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        order = self._shared_order()
        data = shared_mods.load_shared(profiles_dir)
        # Ist die Haupt-Mod schon hier, kommt nur diese Übersetzung zurück -- andere,
        # hier absichtlich herausgenommene bleiben draußen (wie beim Teilen aus Default)
        namen = ([name] if haupt != name and shared_take_out.comes_in(data, haupt, profil, order)
                 else self._with_translations([haupt]))
        for n in namen:
            if n not in owners and n in order:
                shared_take_out.put_back(data, n, profil, order)
                if n != haupt and profil in data.exceptions.get(n, ()):
                    # hier herausgenommen: sie kommt mit ihrer Haupt-Mod zurück
                    rest = sorted(set(data.exceptions[n]) - {profil})
                    if rest:
                        data.exceptions[n] = rest
                    else:
                        del data.exceptions[n]
        if not shared_mods.save_shared(profiles_dir, data):
            Toast(self, tr("toast.shared_save_failed"))
            return
        if self._sync_all_profiles():
            self._refresh_profile_counts()
        da = shared_mods.shared_names(shared_mods.load_shared(profiles_dir), profil,
                                      order, set(owners))
        if name in da:
            self._log_panel.add_log("info", tr("otherprof.log_released", name=name, profile=profil))

    def _also_place_others(self, name: str) -> None:
        """Nach dem Einreihen hier: in den anderen gewaehlten Profilen an dieselbe
        Stelle wie hier -- ist dieses Profil nicht gewaehlt, wie beim Besitzer.
        Fremde Trenner zaehlen dort nicht (``_place_in_profile``)."""
        andere, quelle = getattr(self, "_also_pending", {}).pop(name, ([], ""))
        if andere:
            from anvil.core.mod_list_io import read_profile_modlist
            profiles_dir = _active_instance_paths(self).profiles
            reihe = read_profile_modlist(profiles_dir / quelle, profiles_dir)
            for profil in andere:
                self._place_in_profile(profil, [name], set(), source=reihe)
        # Ihre Übersetzung kam mit: jetzt, wo die Mod überall steht, direkt darüber
        if name in getattr(self, "_also_tr_moved", set()):
            self._also_tr_moved.discard(name)
            self._translations_fix_profiles()

    # ── Löschen: nur aus diesem Profil, wenn sie noch woanders liegt ──

    def _only_here_names(self, names: list[str]) -> list[str]:
        """Was beim Loeschen nur aus diesem Profil geht (liegt noch woanders)."""
        if not self._multi_profile_on():
            return []
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        aktuell = self._current_profile_path.name
        return [n for n in names
                if mod_owners.owns(n, aktuell, owners, also)
                and len(mod_owners.profiles_of(n, owners, also)) > 1]

    def _remove_from_this_profile(self, names: list[str]) -> None:
        profiles_dir = _active_instance_paths(self).profiles
        aktuell = self._current_profile_path.name
        self._write_current_modlist()
        tr_vorher = self._translation_owner_snapshot()
        for name in names:
            mod_owners.remove_from_profile(profiles_dir, name, aktuell)
        self._translations_follow_owner(tr_vorher)
        anzeige = {e.name: getattr(e, "display_name", "") or e.name
                   for e in self._current_mod_entries}
        self._log_panel.add_log(
            "info", tr("log.removed_from_profile",
                       names=", ".join(anzeige.get(n, n) for n in names[:3])
                       + (" …" if len(names) > 3 else ""),
                       profile=aktuell))

    # ── Spalte „Auch in“ ──────────────────────────────────────────

    def _mark_also_rows(self, rows: list) -> list:
        """Andere Profile derselben Mod samt Prioritaet und Schalter dort."""
        an = self._multi_profile_on()
        view = getattr(self, "_mod_list_view", None)
        if view is not None and hasattr(view, "set_also_in_available"):
            view.set_also_in_available(an)
        for zeile in rows:
            zeile.also_in = ()
        if not an:
            return rows
        from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        if not also:
            return rows
        aktuell = self._current_profile_path.name
        # Wie die Prioritaets-Spalte zaehlt: nur Mods, die es gibt, jede einmal
        vorhanden = {e.name for e in getattr(self, "_current_mod_entries", ())}
        cache: dict[str, tuple[dict[str, int], set[str]]] = {}
        for zeile in rows:
            name = zeile.folder_name
            if zeile.is_separator or name not in owners:
                continue
            alle = mod_owners.profiles_of(name, owners, also)
            if aktuell not in alle or len(alle) < 2:
                continue
            andere = alle - {aktuell}
            teile = []
            for profil in sorted(andere, key=str.casefold):
                if profil not in cache:
                    pfad = profiles_dir / profil
                    plaetze: dict[str, int] = {}
                    for n in read_profile_modlist(pfad, profiles_dir):
                        if n in vorhanden and n not in plaetze:
                            plaetze[n] = len(plaetze)
                    cache[profil] = (plaetze, read_active_mods(pfad))
                plaetze, aktiv = cache[profil]
                if name in plaetze:
                    teile.append((profil, plaetze[name], name in aktiv))
            zeile.also_in = tuple(teile)
        return rows
