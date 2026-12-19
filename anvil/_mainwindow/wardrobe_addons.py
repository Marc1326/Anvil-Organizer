"""Kleiderschrank: Zusätze hängen an ihrer Haupt-Mod (``core/wardrobe_addons``).

Anvil erkennt Zusätze selbst (einmal je Programmstart und Instanz und bei neuer Kleidung)
und fragt nur, wenn es nicht sicher ist. Eine Haupt-Mod, die noch nicht im
Kleiderschrank liegt, kommt mit hinein -- in die Profile ihres Zusatzes, an,
wo er an ist. Von Hand: Rechtsklick „Gehört zu …“ / „Nicht mehr zuordnen“.
"""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMenu

from anvil.core import mod_owners, shared_mods
from anvil.core import wardrobe as W
from anvil.core import wardrobe_addons as A
from anvil.core import wardrobe_groups as G
from anvil.core import wardrobe_kind as K
from anvil.core.mod_list_io import read_active_mods, write_active_mods
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths
from anvil._mainwindow.wardrobe_sync import _teile


class _WardrobeAddonsMixin:

    # ── Erkennen ─────────────────────────────────────────────────────

    def _wardrobe_addons_key(self) -> str:
        return str(self._current_instance_path)

    def _wardrobe_addons_asked(self) -> set[str]:
        """Diese Sitzung in dieser Instanz schon gefragt."""
        alle = getattr(self, "_wr_addons_asked", None)
        if not isinstance(alle, dict):
            alle = self._wr_addons_asked = {}
        return alle.setdefault(self._wardrobe_addons_key(), set())

    def _wardrobe_addons_reset(self) -> None:
        """„Neu prüfen“: diese Instanz noch einmal prüfen und wieder fragen."""
        getattr(self, "_wr_addons_done", set()).discard(self._wardrobe_addons_key())
        self._wardrobe_addons_asked().clear()

    def _wardrobe_addons_auto(self) -> None:
        """Einmal je Programmstart und Instanz: alle Kleidung prüfen (nach dem
        Neuaufbau, nie mitten darin)."""
        if not hasattr(self, "_wr_addons_done"):
            self._wr_addons_done = set()
        if self._wardrobe_addons_key() in self._wr_addons_done:
            return
        self._wr_addons_done.add(self._wardrobe_addons_key())
        QTimer.singleShot(0, lambda: self._wardrobe_addons_check(None))

    def _wardrobe_addons_infos(self) -> dict[str, A.ModInfo]:
        """Alle Mods, die Haupt-Mod sein könnten (ohne Presets und direkt ins
        Spiel installierte)."""
        mods_dir = _active_instance_paths(self).mods
        # Archivnamen aus dem Dateiindex (sonst je Mod von der Platte)
        index = getattr(self, "_mod_index", None)
        weg = {e.name for e in self._current_mod_entries if e.is_direct_install}
        plugin = self._current_plugin
        if plugin is not None:
            weg |= self._preset_mod_names(plugin, self._current_mod_entries)
        try:
            namen = [p.name for p in mods_dir.iterdir()
                     if p.is_dir() and not shared_mods.is_separator(p.name) and p.name not in weg]
        except OSError:
            return {}
        return {n: A.read_info(mods_dir, n, None if index is None
                               else list(index.get_archives(n) or {}) or None) for n in namen}

    def _wardrobe_addons_check(self, names) -> None:
        """*names*: nur diese prüfen (None: alle Kleidung). Sichere Treffer
        gleich verbinden, unsichere einmal je Sitzung fragen."""
        if not self._wardrobe_on() or self._current_instance_path is None:
            return
        if self._wardrobe_game_running():
            # Nach dem Spiel noch einmal
            getattr(self, "_wr_addons_done", set()).discard(self._wardrobe_addons_key())
            return
        if self._wardrobe_new_busy():
            # Mitten im Installieren oder ein Fenster ist offen: gleich noch einmal
            QTimer.singleShot(1500, lambda: self._wardrobe_addons_check(names))
            return
        s = self._wardrobe_settings()
        kerne = set(s["addons"].values())
        pruefen = [n for n in (s["mods"] if names is None else names)
                   if n in s["mods"] and n not in s["addons"] and n not in kerne
                   and n not in s["addon_none"]]
        if not pruefen:
            return
        infos = self._wardrobe_addons_infos()
        holen = self._body_archives()
        andere = [i for n, i in infos.items() if n not in s["addons"]
                  and A.could_be_core(n, lambda x: W.is_body_mod(x, holen))]
        sicher: list[tuple[str, str]] = []
        fragen: list[tuple[str, list[str]]] = []
        gefragt = self._wardrobe_addons_asked()
        owners = mod_owners.load_owners(_active_instance_paths(self).profiles)
        # „Einzige Mod der Nexus-Seite“ zählt alle Mods außer schon verbundenen Zusätzen;
        # sicher nur zu einer Haupt-Mod, die schon im Kleiderschrank liegt
        seite = [i for n, i in infos.items() if n not in s["addons"]]
        for name in pruefen:
            if name not in infos:
                continue
            urteil, kern, vorschlaege = A.judge(infos[name], andere, seite, s["mods"])
            if urteil == A.SURE and kern not in s["mods"] and kern in owners:
                # Haupt-Mod gehört einem Profil: in den Kleiderschrank nur nach Rückfrage
                urteil = A.ASK
            if urteil == A.SURE:
                sicher.append((name, kern))
            elif urteil == A.ASK and name not in gefragt:
                fragen.append((name, vorschlaege))
        # Keine Ketten: wer selbst Zusatz wird, ist keine Haupt-Mod
        zusaetze = {z for z, _k in sicher}
        sicher = [(z, k) for z, k in sicher if k not in zusaetze]
        # ... und was gerade gefragt wird, steht dort nicht als Haupt-Mod zur Wahl
        offen = {z for z, _v in fragen}
        fragen = [(z, [k for k in v if k not in zusaetze and k not in offen]) for z, v in fragen]
        fragen = [(z, v) for z, v in fragen if v]
        if sicher:
            self._wardrobe_addons_link(sicher)
        if fragen:
            gefragt.update(z for z, _v in fragen)
            instanz = self._current_instance_path
            QTimer.singleShot(0, lambda: self._wardrobe_addons_ask(fragen, instanz))

    def _wardrobe_addons_ask(self, rows: list[tuple[str, list[str]]], instanz) -> None:
        from anvil.dialogs.wardrobe_addon_dialog import NONE, AddonAskDialog
        if instanz != self._current_instance_path or not self._wardrobe_on():
            return
        if self._wardrobe_new_busy():
            QTimer.singleShot(1500, lambda: self._wardrobe_addons_ask(rows, instanz))
            return
        ids = {e.name: e.nexus_id for e in self._current_mod_entries if not e.is_foreign}
        seiten = {z: self._nexus_mod_url(ids.get(z, 0)) for z, _v in rows}
        dlg = AddonAskDialog(self, rows, {z: u for z, u in seiten.items() if u})
        ok = dlg.exec()
        wahl = dlg.choices()
        dlg.deleteLater()
        if instanz != self._current_instance_path:
            return
        if not ok:
            self._log_panel.add_log("info", tr("wardrobe.addon_ask_later_log_one") if len(rows) == 1
                                    else tr("wardrobe.addon_ask_later_log", count=len(rows)))
            return
        paare = [(z, k) for z, k in wahl.items() if k != NONE]
        keine = [z for z, k in wahl.items() if k == NONE]
        if keine:
            self._wardrobe_addons_unlink(keine, refresh=not paare)
        if paare:
            self._wardrobe_addons_link(paare)

    # ── Verbinden, lösen ─────────────────────────────────────────────

    def _wardrobe_addons_link(self, pairs: list[tuple[str, str]]) -> bool:
        """[(Zusatz, Haupt-Mod)] verbinden. Haupt-Mods außerhalb des
        Kleiderschranks kommen hinein. True: gespeichert."""
        if self._wardrobe_game_running():
            Toast(self, tr("wardrobe.game_running"))
            return False
        paths = _active_instance_paths(self)
        s = self._wardrobe_settings()
        # Keine Ketten: eine Haupt-Mod ist nie selbst Zusatz
        paare = [(z, k) for z, k in pairs
                 if z != k and z in s["mods"] and k not in s["addons"]
                 and (paths.mods / k).is_dir()]
        if not paare:
            return False
        if not self._wardrobe_addons_backup():
            return False
        neu = [k for _z, k in paare if k not in s["mods"]]
        if neu:
            self._write_current_modlist()
            tr_vorher = self._translation_owner_snapshot()
            self._wardrobe_addons_take_cores(paare, s)
            self._translations_follow_owner(tr_vorher)
        vorher = dict(s["addons"])
        for z, k in paare:
            A.link(s, z, k)
        if not W.save_settings(paths.profiles, s):
            Toast(self, tr("toast.shared_save_failed"))
            return False
        # Jede neue oder geänderte Verbindung (auch mitgewanderte Zusätze)
        for zusatz, kern in s["addons"].items():
            if vorher.get(zusatz) != kern:
                self._log_panel.add_log("info", tr("wardrobe.addon_linked", addon=zusatz, core=kern))
        for teil in _teile(set(neu)):
            self._log_panel.add_log("info", tr("wardrobe.addon_core_in", names=teil))
        if neu:
            self._refresh_profile_counts()
            self._schedule_redeploy()
        self._reload_mod_list()
        return True

    def _wardrobe_addons_backup(self) -> bool:
        """Vor der ersten Änderung je Laden der Instanz eine Sicherung."""
        if getattr(self, "_wr_backup_for", None) == self._current_instance_path:
            return True
        fehler = self._wardrobe_backup()
        if fehler:
            self._log_panel.add_log("warning", tr("wardrobe.backup_failed", error=fehler))
            return False
        self._wr_backup_for = self._current_instance_path
        return True

    def _wardrobe_addons_take_cores(self, pairs: list[tuple[str, str]], s: dict) -> None:
        """Haupt-Mods in den Kleiderschrank: ins Fach ihres (ersten) Zusatzes --
        ist das ein festes, ins feste Fach ihrer eigenen Art. Aus
        Default in die Profile aller ihrer Zusätze und in die, in denen sie schon
        an ist; an, wo einer von ihnen oder sie an ist."""
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        profile = self._wardrobe_profiles()
        default_order = None
        zusaetze_von: dict[str, list[str]] = {}
        for zusatz, kern in pairs:
            if kern not in s["mods"]:
                zusaetze_von.setdefault(kern, []).append(zusatz)
        for kern, zusaetze in zusaetze_von.items():
            zusatz = zusaetze[0]
            aktiv = {p: read_active_mods(profiles_dir / p) for p in profile}
            heim: set[str] = set()
            an: set[str] = set()
            for z in zusaetze:
                liegt = mod_owners.profiles_of(z, owners, also) - {shared_mods.DEFAULT_PROFILE}
                heim |= liegt
                an |= {p for p in liegt if z in aktiv.get(p, set())}
            if kern not in owners:
                schon = {p for p in profile if kern in aktiv[p]}
                heim |= schon
                an |= schon
            if kern not in owners and heim:
                if default_order is None:
                    default_order = self._default_order()
                self._wardrobe_adopt(profiles_dir, kern, heim, default_order, an)
                owners = mod_owners.load_owners(profiles_dir)
                also = mod_owners.load_also(profiles_dir, owners)
            elif kern in owners:
                for p in an & mod_owners.profiles_of(kern, owners, also):
                    aktiv = read_active_mods(profiles_dir / p)
                    if kern not in aktiv:
                        write_active_mods(profiles_dir / p, aktiv | {kern})
            fach = s["mods"][zusatz]
            if fach in s["kinds"]:
                # Festes Fach: nicht die Art des Zusatzes übernehmen -- ein
                # Schuh-Zusatz machte das Outfit sonst zum Schuh (passt überall)
                art = self._wardrobe_detected_kind(kern) or K.OTHER
                W.add_mods(s, [kern], G.group_of_kind(s, art) or fach)
                if kern not in s["auto"]:
                    s["auto"].append(kern)
            else:
                W.add_mods(s, [kern], fach)
                if zusatz in s["auto"] and kern not in s["auto"]:
                    s["auto"].append(kern)

    def _wardrobe_addons_unlink(self, names: list[str], refresh: bool = True) -> None:
        """Gehören zu keiner Haupt-Mod (Anvil fragt nicht mehr)."""
        if not self._wardrobe_addons_backup():
            return
        profiles_dir = _active_instance_paths(self).profiles
        s = self._wardrobe_settings()
        for n in names:
            if n in s["mods"]:
                A.unlink(s, n)
        if not W.save_settings(profiles_dir, s):
            Toast(self, tr("toast.shared_save_failed"))
            return
        for teil in _teile(names):
            self._log_panel.add_log("info", tr("wardrobe.addon_unlinked", names=teil))
        if refresh:
            self._refresh_shared_view()

    def _wardrobe_addons_pick(self, ordner: list[str]) -> None:
        """Rechtsklick „Gehört zu …“: Haupt-Mod suchen und wählen."""
        from anvil.dialogs.wardrobe_addon_dialog import CorePickDialog
        s = self._wardrobe_settings()
        infos = self._wardrobe_addons_infos()
        holen = self._body_archives()
        weg = set(ordner) | {z for n in ordner for z in A.addons_of(s, n)} | set(s["addons"])
        andere = [i for n, i in infos.items() if n not in weg
                  and A.could_be_core(n, lambda x: W.is_body_mod(x, holen))]
        vorschlag: list[str] = []
        for n in ordner:
            if n in infos:
                vorschlag += [k for k, _stark in A.candidates(infos[n], andere)
                              if k not in vorschlag]
        drin = [i.name for i in andere if i.name in s["mods"] and i.name not in vorschlag]
        rest = [i.name for i in andere if i.name not in s["mods"] and i.name not in vorschlag]
        optionen = ([(n, True) for n in vorschlag]
                    + [(n, False) for n in sorted(drin, key=str.lower)]
                    + [(n, False) for n in sorted(rest, key=str.lower)])
        dlg = CorePickDialog(self, ordner, optionen)
        ok = dlg.exec()
        kern = dlg.chosen()
        dlg.deleteLater()
        if ok and kern:
            self._wardrobe_addons_link([(n, kern) for n in ordner])

    # ── Rechtsklick, Schalten ────────────────────────────────────────

    def _wardrobe_addon_menu(self, menu: QMenu, ordner: list[str], s: dict) -> None:
        menu.addAction(tr("wardrobe.addon_belongs_to")).triggered.connect(
            lambda _c=False: self._wardrobe_addons_pick(list(ordner)))
        zusaetze = [n for n in ordner if n in s["addons"]]
        if zusaetze:
            kern = s["addons"][zusaetze[0]] if len(zusaetze) == 1 else ""
            text = (tr("wardrobe.addon_unlink_one", core=kern) if kern
                    else tr("wardrobe.addon_unlink", count=len(zusaetze)))
            menu.addAction(text).triggered.connect(
                lambda _c=False: self._wardrobe_addons_unlink(zusaetze))

    def _wardrobe_addons_switch(self, name: str, on: bool) -> list[str]:
        """Beim Schalten im Bereich: Haupt-Mod aus → ihre Zusätze hier auch
        (Namen, die mit ausgehen). Zusatz an, Haupt-Mod aus → Hinweis."""
        s = self._wardrobe_settings()
        eintraege = {e.name: e for e in self._current_mod_entries if not e.is_foreign}
        if not on:
            mit = [z for z in A.addons_of(s, name)
                   if z in eintraege and eintraege[z].enabled]
            for z in mit:
                eintraege[z].enabled = False
            return mit
        kern = A.core_of(s, name)
        if kern and kern in eintraege and not eintraege[kern].enabled:
            Toast(self, tr("wardrobe.addon_core_off", core=kern))
        return []
