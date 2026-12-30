"""Kleiderschrank: abgleichen, hineinlegen, herausnehmen.

Abgleich: jede Kleidung liegt in den Profilen, deren Körper passt
(``mod_owners.set_profiles``), neu dazugekommen ist sie dort an. In jeder
Reihenfolge steht die Kleidung als Block ganz unten unter dem eigenen Trenner
des Kleiderschranks (gehört Default, wird nie geteilt, ist überall
ausgeblendet). Vor der ersten Änderung je Programmstart eine Sicherung,
jede Änderung im Log.
"""

from __future__ import annotations

import shutil
from datetime import datetime

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox

from anvil.core import body_lists, mod_owners, shared_mods
from anvil.core import wardrobe as W
from anvil.core import wardrobe_addons as A
from anvil.core import wardrobe_groups as G
from anvil.core import wardrobe_kind as K
from anvil.core import mod_translations as T
from anvil.core.mod_list_io import (
    read_active_mods, read_profile_modlist, remove_mod_globally, separator_label,
    write_active_mods, write_profile_modlist)
from anvil.core.subseparators import is_subseparator
from anvil.core.translator import tr
from anvil.core.ui_helpers import get_text_input
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _main, _active_instance_paths, all_profiles

_NAMEN_JE_ZEILE = 10


def _teile(namen) -> list[str]:
    """Alle Namen, auf Log-Zeilen verteilt."""
    liste = sorted(namen)
    return [", ".join(liste[i:i + _NAMEN_JE_ZEILE])
            for i in range(0, len(liste), _NAMEN_JE_ZEILE)]


class _WardrobeSyncMixin:

    # ── Abgleich ─────────────────────────────────────────────────────

    def _wardrobe_plan(self, s: dict):
        """({Mod: (Profile jetzt, Profile danach)}, {Profil: neue Reihenfolge}, Körper).

        Gehört eine Kleidung Default (ihr Profil wurde gelöscht), ist „jetzt“
        leer; passt sie nirgends hin, ist auch „danach“ leer: sie kommt aus dem
        Kleiderschrank und steht wieder in Default."""
        paths = _active_instance_paths(self)
        owners = mod_owners.load_owners(paths.profiles)
        also = mod_owners.load_also(paths.profiles, owners)
        koerper = self._wardrobe_profile_bodies(s)
        alle = self._wardrobe_profile_all_bodies(s)
        plan: dict[str, tuple[set[str], set[str]]] = {}
        ziele: dict[str, set[str]] = {}
        jetzt_von: dict[str, set[str]] = {}
        # Eigene Körper der Zusätze (aus der Mod, nicht aus dem Fachnamen)
        eigen = {n: self._wardrobe_addon_bodies(n, s) for n in s["addons"]}
        aktiv: dict[str, set[str]] = {}

        def ist_an(n: str, p: str) -> bool:
            if p not in aktiv:
                aktiv[p] = read_active_mods(paths.profiles / p)
            return n in aktiv[p]

        def rang(n: str) -> int:
            # Zusätze mit eigenem Körper, dann Haupt-Mods, dann Zusätze ohne
            if n in s["addons"]:
                return 0 if eigen[n] else 2
            return 1

        for name in sorted(s["mods"], key=rang):
            if not (paths.mods / name).is_dir():
                continue
            jetzt = (mod_owners.profiles_of(name, owners, also) - {shared_mods.DEFAULT_PROFILE}
                     if name in owners else set())
            jetzt_von[name] = jetzt
            pins = s["pins"].get(name) or {}
            kern = A.core_of(s, name)
            if kern and kern in ziele and not eigen[name]:
                # Ohne eigenen Körper: wo die Haupt-Mod liegt
                ziel = {p for p in ziele[kern] if pins.get(p) is not False} or jetzt
            else:
                tags, quelle = self._wardrobe_tags_own(name, s)[1:3]
                ziel = W.targets(tags, bool(quelle), alle, jetzt, pins)
                ziel = {p for p in ziel if p in alle} or jetzt
                # Haupt-Mod: auch, wo ein Körper-Zusatz passt oder an ist
                # (außer von Hand „nicht“)
                for z in A.addons_of(s, name):
                    ziel |= {p for p in ziele.get(z, set()) if pins.get(p) is not False
                             and (W.fits_any(alle.get(p), eigen[z]) is True or ist_an(z, p))}
            ziele[name] = ziel
        for zusatz, kern in s["addons"].items():
            if zusatz in ziele and kern in ziele and eigen[zusatz]:
                ziele[zusatz] = A.restrict(ziele[zusatz], ziele[kern],
                                           s["pins"].get(zusatz) or {})
        for name, ziel in ziele.items():
            jetzt = jetzt_von[name]
            if ziel != jetzt or not jetzt:
                plan[name] = (jetzt, ziel)
        ordnen: dict[str, list[str]] = {}
        if s["separator"]:
            reihe = [m for _g, m in W.ordered_mods(s)]
            # Übersetzungen bleiben direkt über ihrer Mod, auch im Block --
            # sonst holte jeder Abgleich sie heraus und das Laden zurück
            paare_in = self._translation_pairs_in()
            for p in all_profiles(self):
                order = read_profile_modlist(paths.profiles / p, paths.profiles)
                neu = W.normalize_order(order, s["separator"], reihe)
                paare = paare_in(p)
                if paare:
                    neu = T.place_above(neu, paare)
                if neu != order:
                    ordnen[p] = neu
        return plan, ordnen, koerper

    def _wardrobe_game_running(self) -> bool:
        return bool(self._game_running or self._game_panel.is_game_running())

    def _wardrobe_auto(self) -> None:
        """Vor dem Abgleich der geteilten Mods (``_split_shared``): Kleidung in
        die passenden Profile legen und die Reihenfolgen ordnen."""
        if not self._wardrobe_on():
            return
        if _main(self, "_main_on", default=False):
            # Haupt-Profil: Kleidung liegt im Profil „Kleiderschrank“, nichts wandert
            _main(self, "_wp_ensure")
            return
        s = self._wardrobe_settings()
        if not s["mods"] and not s["separator"]:
            return
        self._wardrobe_separator_to_default(s["separator"])
        self._wardrobe_addons_auto()
        if self._wardrobe_resort(s):
            s = self._wardrobe_settings()
        plan, ordnen, koerper = self._wardrobe_plan(s)
        if not plan and not ordnen:
            return
        if self._wardrobe_game_running():
            # Während des Spiels nichts ändern -- beim nächsten Neuaufbau
            if not getattr(self, "_wr_game_logged", False):
                self._wr_game_logged = True
                self._log_panel.add_log("warning", tr("wardrobe.game_running"))
            return
        self._wr_game_logged = False
        if plan and getattr(self, "_wr_backup_for", None) != self._current_instance_path:
            fehler = self._wardrobe_backup()
            if fehler:
                self._log_panel.add_log("warning", tr("wardrobe.backup_failed", error=fehler))
                return
            self._wr_backup_for = self._current_instance_path
        self._wardrobe_apply(plan, ordnen, koerper)

    def _wardrobe_separator_to_default(self, name: str) -> None:
        """Der Trenner des Kleiderschranks gehört immer Default (eine erste
        Zuordnung beim Einschalten der Trennung könnte ihn einem Profil geben)."""
        if not name:
            return
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        if name in owners:
            del owners[name]
            mod_owners.save_owners(profiles_dir, owners)

    def _wardrobe_apply(self, plan: dict, ordnen: dict, koerper: dict) -> None:
        profiles_dir = _active_instance_paths(self).profiles
        tr_vorher = self._translation_owner_snapshot()
        dazu: dict[str, list[str]] = {}
        weg: dict[str, list[str]] = {}
        heimatlos: list[str] = []
        default_order = None
        s = self._wardrobe_settings()

        gelesen: dict[str, set[str]] = {}

        def koerper_passt(name: str, p: str) -> bool:
            # Profil mit mehreren Körpern: an nur, was zum eingeschalteten passt
            if name not in gelesen:
                gelesen[name] = self._wardrobe_tags(name, s)[0]
            return W.fits(koerper.get(p, ""), gelesen[name]) is not False

        def ist_an(name: str, p: str) -> bool:
            return name in read_active_mods(profiles_dir / p)

        def geht_an(name: str, p: str) -> bool:
            alt_x, neu_x = plan.get(name, (set(), set()))
            return p in neu_x - alt_x

        def kern_passt(name: str, p: str) -> bool:
            if koerper_passt(name, p):
                return True
            # Haupt-Mod: an, wo einer ihrer Zusätze an ist oder ein Körper-Zusatz angeht
            return any(ist_an(z, p) or (geht_an(z, p) and self._wardrobe_addon_bodies(z, s)
                                        and koerper_passt(z, p))
                       for z in A.addons_of(s, name))

        def passt_jetzt(name: str, p: str) -> bool:
            kern = A.core_of(s, name)
            if not kern:
                return kern_passt(name, p)
            # Zusatz: nie ohne seine Haupt-Mod, nie gegen sein eigenes „nicht“
            if (s["pins"].get(name) or {}).get(p) is False:
                return False
            if not (ist_an(kern, p) or (geht_an(kern, p) and kern_passt(kern, p))):
                return False
            return not self._wardrobe_addon_bodies(name, s) or koerper_passt(name, p)

        for name, (alt, neu) in plan.items():
            if not alt:
                if not neu:
                    heimatlos.append(name)
                    continue
                if default_order is None:
                    default_order = self._default_order()
                self._wardrobe_adopt(profiles_dir, name, neu, default_order,
                                     {p for p in neu if passt_jetzt(name, p)})
            elif not mod_owners.set_profiles(profiles_dir, name, neu):
                continue
            for p in neu - alt:
                dazu.setdefault(p, []).append(name)
            for p in alt - neu:
                weg.setdefault(p, []).append(name)
        # Neu im Profil: an (wo sie wegfällt, schaltet set_profiles sie aus)
        for p, namen in dazu.items():
            an = {n for n in namen if passt_jetzt(n, p)}
            if an:
                write_active_mods(profiles_dir / p, read_active_mods(profiles_dir / p) | an)
        for p, reihe in ordnen.items():
            write_profile_modlist(profiles_dir / p, reihe, profiles_dir, propagate=False)
        # Übersetzungen ziehen mit ihrer Haupt-Mod in deren Profile
        self._translations_follow_owner(tr_vorher)
        if heimatlos:
            s = W.load_settings(profiles_dir)
            # Ohne Haupt-Mod nützen die Zusätze nichts: sie kommen mit heraus
            heimatlos = A.with_addons(s, heimatlos)
            W.take_out(s, heimatlos)
            W.save_settings(profiles_dir, s)
            for teil in _teile(heimatlos):
                self._log_panel.add_log("info", tr("wardrobe.taken_out", names=teil))

        summe_dazu = summe_weg = 0
        for p in sorted(set(dazu) | set(weg)):
            plus, minus = dazu.get(p, []), weg.get(p, [])
            summe_dazu += len(plus)
            summe_weg += len(minus)
            body = W.BODIES.get(koerper.get(p, ""), tr("wardrobe.body_none"))
            self._log_panel.add_log("info", tr(
                "wardrobe.auto_log", profile=p, body=body, added=len(plus), removed=len(minus)))
            for schluessel, namen in (("wardrobe.auto_on", plus), ("wardrobe.auto_off", minus)):
                for teil in _teile(namen):
                    self._log_panel.add_log("info", tr(schluessel, names=teil))
            print(f"[WARDROBE] {p}: +{sorted(plus)} -{sorted(minus)}", flush=True)
        if summe_dazu or summe_weg:
            Toast(self, tr("wardrobe.sync_toast", added=summe_dazu, removed=summe_weg))
            self._refresh_profile_counts()
            # Liegt das Deployment dauerhaft im Spiel, muss es dort ankommen
            self._schedule_redeploy()
        # Stand im Speicher folgt der Platte (Schalter, Reihenfolge)
        if self._current_profile_path is not None:
            aktiv = read_active_mods(self._current_profile_path)
            for e in self._current_mod_entries:
                if not e.is_foreign:
                    e.enabled = e.name in aktiv
            self._follow_order_on_disk()

    def _wardrobe_backup(self) -> str:
        """Normale Sicherung (backup_….zip, über „Sicherung wiederherstellen“ zurück).
        Ohne Aufräumen: alte Sicherungen bleiben. Fehlertext oder ""."""
        from anvil.core.backup_io import create_backup_zip
        paths = _active_instance_paths(self)
        ziel = paths.backups / f"backup_{datetime.now():%Y_%m_%d_%H_%M_%S}.zip"
        try:
            paths.backups.mkdir(parents=True, exist_ok=True)
            if not ziel.exists():
                create_backup_zip(ziel, self._current_instance_path, paths.profiles, paths.mods)
        except Exception as exc:  # noqa: BLE001 -- zipfile wirft auch ValueError
            ziel.unlink(missing_ok=True)
            return str(exc)
        print(f"[WARDROBE] backup: {ziel}", flush=True)
        return ""

    # ── Hineinlegen ──────────────────────────────────────────────────

    def _wardrobe_ensure_separator(self, s: dict) -> str:
        """Der Trenner des Kleiderschranks -- gehört Default, wird angelegt."""
        paths = _active_instance_paths(self)
        name = s["separator"]
        if name and (paths.mods / name).is_dir():
            return name
        basis = tr("wardrobe.title")
        name, n = f"{basis}_separator", 2
        while (paths.mods / name).exists():
            # Ein eigener Trenner gleichen Namens bleibt, wie er ist
            name, n = f"{basis} {n}_separator", n + 1
        try:
            (paths.mods / name).mkdir(parents=True)
        except OSError as exc:
            self._log_panel.add_log("warning", tr("wardrobe.put_failed", error=str(exc)))
            return ""
        # Bekannt machen, sonst nimmt ihn das gewählte Profil beim nächsten Einlesen
        owners = mod_owners.load_owners(paths.profiles)
        known = mod_owners.load_known(paths.profiles)
        mod_owners.save_owners(paths.profiles, owners,
                               known=None if known is None else known | {name})
        s["separator"] = name
        W.save_settings(paths.profiles, s)
        return name

    def _wardrobe_adopt(self, profiles_dir, name: str, heim: set[str],
                        default_order: list[str], an: set[str] | None = None) -> None:
        """Eine Mod aus Default in die Profile *heim* legen. An ist sie danach
        in *an* (None: in allen), sonst aus. Default merkt sich nicht mehr,
        sie dort angeschaltet zu haben -- der Abgleich der geteilten Mods darf
        sie nicht ausschalten."""
        mod_owners.move(profiles_dir, [name], sorted(heim)[0], default_order,
                        shared_order=default_order)
        mod_owners.set_profiles(profiles_dir, name, heim)
        for p in heim:
            aktiv = read_active_mods(profiles_dir / p)
            soll = an is None or p in an
            if (name in aktiv) != soll:
                write_active_mods(profiles_dir / p, aktiv | {name} if soll else aktiv - {name})
        data = shared_mods.load_shared(profiles_dir)
        geaendert = False
        for p, gemerkt in list(data.applied.items()):
            if name in gemerkt:
                geaendert = True
                rest = [n for n in gemerkt if n != name]
                if rest:
                    data.applied[p] = rest
                else:
                    del data.applied[p]
        if geaendert:
            shared_mods.save_shared(profiles_dir, data)

    def _wardrobe_take_ownership(self, names: list[str], hint: str = "",
                                 kinds: dict | None = None) -> tuple[list[str], list[str]]:
        """Was Default gehört, kommt in die Profile, in denen es jetzt an ist
        (sonst ins gewählte bzw. gekoppelte, dort aus). Hat ein Profil mehrere
        Körper, bleibt nur an, was zum eingeschalteten passt. *hint*: Text für den
        Körper, wenn in der Mod nichts steht (Fach- oder Trennername). *kinds*:
        {Mod: Art}. (übernommen, geblieben)."""
        paths = _active_instance_paths(self)
        profiles_dir = paths.profiles
        koerper = self._wardrobe_profile_bodies()
        owners = mod_owners.load_owners(profiles_dir)
        default_order = self._default_order()
        profile = self._wardrobe_profiles()
        fertig: list[str] = []
        geblieben: list[str] = []
        for name in names:
            if name in owners:
                fertig.append(name)
                continue
            heim = {p for p in profile if name in read_active_mods(profiles_dir / p)}
            tags, quelle, _sig = W.read_cached(paths.mods / name)
            art = (kinds or {}).get(name) or self._wardrobe_detected_kind(name)
            tags, quelle = W.effective(tags, quelle, hint)
            if quelle != W.SOURCE_MANUAL:
                tags = W.for_kind(tags, art, name)
            an = {p for p in heim if W.fits(koerper.get(p, ""), tags) is not False}
            if not heim:
                ersatz = self._wardrobe_here() or self._coupled_profile()
                if ersatz and ersatz != shared_mods.DEFAULT_PROFILE:
                    heim = {ersatz}
            if not heim:
                geblieben.append(name)
                continue
            self._wardrobe_adopt(profiles_dir, name, heim, default_order, an)
            fertig.append(name)
        return fertig, geblieben

    def _wardrobe_put_in(self, names: list[str], group: str | None, separator: str = "",
                         origin: str = "", switch_on: bool = False) -> bool:
        """*names* in das Fach *group* legen (None: jede ins feste Fach ihrer Art).
        Neue werden Kleidung: sie kommen aus der Liste und in alle passenden
        Profile. *separator*: danach leer gewordenen Trenner entfernen.
        *origin*: Name des Trenners, aus dem sie kommen. *switch_on*: auch dort
        anschalten, wo sie jetzt liegt (frisch installiert). True: hineingelegt."""
        if group is not None:
            group = group.strip()
            if not group:
                return False
        if not names:
            return False
        profiles_dir = _active_instance_paths(self).profiles
        s = self._wardrobe_settings()
        if switch_on:
            G.ensure_fixed(s, self._wardrobe_fixed_labels())
        fest = group is None or group in s["kinds"]
        arten = self._wardrobe_kinds(names) if group is None else {}
        # Frisch installiert und ins Schuh-Fach gelegt: dann sind es Schuhe
        schuhe = group if switch_on and group in self._wardrobe_any_body() else ""
        if schuhe:
            arten = dict.fromkeys(names, K.FEET)
        neu = [n for n in names if n not in s["mods"]]
        angenommen = [n for n in names if n in s["mods"]]
        if neu:
            if self._wardrobe_game_running():
                Toast(self, tr("wardrobe.game_running"))
                return False
            # Beim Installieren einmal je Programmstart (wie der Abgleich) --
            # sonst verdrängt jede neue Kleidung eine eigene Sicherung
            if not switch_on or getattr(self, "_wr_backup_for", None) != self._current_instance_path:
                fehler = self._wardrobe_backup()
                # Beim Installieren: später noch einmal versuchen
                self._wr_backup_failed = bool(fehler)
                if fehler:
                    self._log_panel.add_log("warning", tr("wardrobe.backup_failed", error=fehler))
                    return False
            self._wr_backup_for = self._current_instance_path
            self._write_current_modlist()
            if not self._wardrobe_ensure_separator(s):
                return False
            if switch_on:
                # Frisch installiert: gleich in den Profilen mit passendem Körper
                self._wardrobe_new_homes(neu, schuhe)
            # Körper zur Not aus dem Namen: eigenes Fach, sonst der Trenner
            tr_vorher = self._translation_owner_snapshot()
            fertig, geblieben = self._wardrobe_take_ownership(
                neu, origin if fest else group, arten or None)
            self._translations_follow_owner(tr_vorher)
            for n in fertig:        # frisch in eine Körper-Liste gelegt
                if not body_lists.folder(profiles_dir, n).is_dir():     # Körper: ihre Liste ruht nur
                    body_lists.remove_mod(profiles_dir, n)
            angenommen += fertig
            for teil in _teile(geblieben):
                self._log_panel.add_log("warning", tr("wardrobe.put_skipped", names=teil))
        if not angenommen:
            return False
        # Aus einem eigenen Fach in ein festes: sein Name bleibt als Hinweis auf den Körper
        if fest:
            for n in angenommen:
                alt = s["mods"].get(n, "")
                if alt and alt not in s["kinds"] and n not in s["origin"]:
                    s["origin"][n] = alt
        if group is None:
            G.ensure_fixed(s, self._wardrobe_fixed_labels())
            G.place(s, angenommen, arten, origin)
            log = tr("wardrobe.put_auto_log", count=len(angenommen))
        else:
            W.add_mods(s, angenommen, group)
            G.set_by_hand(s, angenommen)
            if origin and fest:
                for n in angenommen:
                    s["origin"].setdefault(n, origin)
            log = tr("wardrobe.put_log", count=len(angenommen), group=group)
        if not W.save_settings(profiles_dir, s):
            Toast(self, tr("toast.shared_save_failed"))
            return False
        if switch_on:
            self._wardrobe_switch_on(angenommen, s)
        self._log_panel.add_log("info", log)
        for teil in _teile(angenommen):
            self._log_panel.add_log("info", tr("wardrobe.auto_on", names=teil))
        if separator:
            self._wardrobe_remove_empty_separator(separator, set(s["mods"]))
        self._mod_list_view.wardrobe.bar.expand()
        self._reload_mod_list()
        if neu:
            # Neue Kleidung: Zusatz einer Haupt-Mod -- oder Haupt-Mod schon liegender Zusätze?
            QTimer.singleShot(0, lambda: self._wardrobe_addons_check(None))
        return True

    def _wardrobe_switch_on(self, names: list[str], s: dict) -> None:
        """*names* in ihren Profilen anschalten, wo der Körper passt (die
        übrigen passenden Profile schaltet der Abgleich an)."""
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        koerper = self._wardrobe_profile_bodies(s)
        an: dict[str, set[str]] = {}
        for name in names:
            tags = self._wardrobe_tags(name, s)[0]
            for p in mod_owners.profiles_of(name, owners, also) - {shared_mods.DEFAULT_PROFILE}:
                if W.fits(koerper.get(p, ""), tags) is not False:
                    an.setdefault(p, set()).add(name)
        for p, namen in an.items():
            aktiv = read_active_mods(profiles_dir / p)
            if not namen <= aktiv:
                write_active_mods(profiles_dir / p, aktiv | namen)

    def _wardrobe_put_in_new_group(self, names: list[str]) -> None:
        name, ok = get_text_input(self, tr("wardrobe.new_group_title"),
                                  tr("wardrobe.new_group_prompt"))
        if not ok or not name.strip():
            return
        name = name.strip()
        if name not in self._wardrobe_settings()["groups"] and \
                G.folder_taken(self._wardrobe_settings(), name):
            Toast(self, tr("wardrobe.rename_exists", name=name))
            return
        self._wardrobe_put_in(names, name)

    def _wardrobe_put_separator(self, separator: str) -> None:
        """Rechtsklick auf einen Trenner: alles darunter in den Kleiderschrank,
        jede Mod ins feste Fach ihrer Art. Der Name des Trenners bleibt als
        Notlösung für den Körper."""
        order = self._owner_order()
        if separator not in order:
            return
        kinder = []
        for n in order[order.index(separator) + 1:]:
            if shared_mods.is_separator(n) and not is_subseparator(n):
                break
            kinder.append(n)
        eintraege = {e.name: e for e in self._current_mod_entries if not e.is_foreign}
        namen = self._wardrobe_candidates([eintraege.get(n) for n in kinder])
        sep_entry = eintraege.get(separator)
        gruppe = ((sep_entry.display_name if sep_entry is not None else "")
                  or separator_label(separator))
        if not namen:
            Toast(self, tr("wardrobe.put_none"))
            return
        antwort = QMessageBox.question(
            self, tr("wardrobe.put_confirm_title"),
            tr("wardrobe.put_confirm_auto", count=len(namen), group=gruppe))
        if antwort != QMessageBox.StandardButton.Yes:
            return
        self._wardrobe_put_in(namen, None, separator=separator, origin=gruppe)

    def _wardrobe_separator_empty(self, name: str, kleidung: set[str]) -> bool:
        """Steht in keinem Profil mehr eine sichtbare Mod unter *name*?"""
        profiles_dir = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles_dir)
        also = mod_owners.load_also(profiles_dir, owners)
        for p in all_profiles(self):
            order = read_profile_modlist(profiles_dir / p, profiles_dir)
            if name not in order:
                continue
            for n in order[order.index(name) + 1:]:
                if shared_mods.is_separator(n) and not is_subseparator(n):
                    break
                if is_subseparator(n) or n in kleidung:
                    continue
                if p == shared_mods.DEFAULT_PROFILE:
                    if n not in owners:
                        return False
                elif mod_owners.owns(n, p, owners, also):
                    return False
        return True

    def _wardrobe_remove_empty_separator(self, name: str, kleidung: set[str]) -> None:
        """Leeren Trenner (und leere Unter-Trenner darunter) entfernen."""
        paths = _active_instance_paths(self)
        if not self._wardrobe_separator_empty(name, kleidung):
            return
        order = read_profile_modlist(paths.profiles / shared_mods.DEFAULT_PROFILE, paths.profiles)
        weg = [name]
        if name in order:
            for n in order[order.index(name) + 1:]:
                if shared_mods.is_separator(n) and not is_subseparator(n):
                    break
                if is_subseparator(n):
                    weg.append(n)
        for n in weg:
            ordner = paths.mods / n
            # Nur, was wirklich nur ein Trenner ist (Ordner mit höchstens einer meta.ini)
            try:
                inhalt = [p.name for p in ordner.iterdir()] if ordner.is_dir() else []
            except OSError:
                continue
            if any(x != "meta.ini" for x in inhalt):
                continue
            remove_mod_globally(paths.profiles, n)
            if not _main(self, "_pg_known_elsewhere", n, default=False):
                shutil.rmtree(ordner, ignore_errors=True)    # sonst braucht ihn eine andere Gruppe
            self._log_panel.add_log("info", tr("wardrobe.separator_removed",
                                               name=separator_label(n)))

    # ── Herausnehmen, Gruppe, von Hand ───────────────────────────────

    def _wardrobe_take_out(self, names: list[str]) -> None:
        """Wieder normale Mods: sie bleiben in den Profilen, in denen sie liegen,
        und stehen dort wieder in der Liste (über dem Kleiderschrank-Block)."""
        profiles_dir = _active_instance_paths(self).profiles
        s = self._wardrobe_settings()
        # Zusätze wandern mit ihrer Haupt-Mod
        names = A.with_addons(s, names)
        W.take_out(s, names)
        if not W.save_settings(profiles_dir, s):
            Toast(self, tr("toast.shared_save_failed"))
            return
        for teil in _teile(names):
            self._log_panel.add_log("info", tr("wardrobe.taken_out", names=teil))
        self._reload_mod_list()

    def _wardrobe_set_pin(self, names: list[str], profil: str, value: bool | None) -> None:
        profiles_dir = _active_instance_paths(self).profiles
        s = self._wardrobe_settings()
        for n in names:
            if n not in s["mods"] or (value is True and n in s["addons"]):
                # Ein Zusatz liegt nie ohne seine Haupt-Mod: kein „trotzdem“
                continue
            je = s["pins"].setdefault(n, {})
            if value is None:
                je.pop(profil, None)
            else:
                je[profil] = value
        W.save_settings(profiles_dir, s)
        self._refresh_shared_view()
