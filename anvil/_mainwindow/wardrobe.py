"""Kleiderschrank (Cyberpunk): Kleidung passend zum Körper jedes Profils.

Jedes Profil steht für einen Körper. Kleidung im Kleiderschrank ist eine Mod
in mehreren Profilen -- in allen, deren Körper passt. In den Mod-Listen steht
sie nicht, nur im Bereich „Kleiderschrank“; geschaltet wird sie dort.
Abgleichen, Hineinlegen und Herausnehmen: ``wardrobe_sync.py``.
"""

from __future__ import annotations

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QMenu

from anvil.core import main_profile
from anvil.core import mod_owners, shared_mods
from anvil.core import wardrobe as W
from anvil.core import wardrobe_addons as A
from anvil.core import wardrobe_groups as G
from anvil.core import wardrobe_kind as K
from anvil.core import wardrobe_scan as S
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
from anvil.core.mod_metadata import read_meta_ini
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _main, _active_instance_paths
from anvil._mainwindow.wardrobe_sync import _teile

GAME = "cyberpunk2077"


def rule_tip(art: str, tags: set[str], roh: set[str]) -> str:
    """Zeile für den Tooltip, wenn eine Kleidung durch ihre Art auf mehr Körper
    passt, als sie nennt (Oberteile: Brust, Hosen: Po, Schuhe: alle)."""
    if not tags - roh:
        return ""
    if art == K.FEET:
        return tr("wardrobe.feet_tip")
    if art not in (K.TOP, K.LEGS):
        return ""
    return tr("wardrobe.top_tip" if art == K.TOP else "wardrobe.legs_tip",
              bodies=" · ".join(W.BODIES[t] for t in W.BODIES if t in tags))

class _WardrobeScan(QThread):
    done = Signal(object, object)          # (Worker, Ergebnisse)

    def __init__(self, mods_dir, names, tool, parent=None):
        super().__init__(parent)
        self._mods_dir = mods_dir
        self._names = names
        self._tool = tool
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        ergebnis = {}
        try:
            ergebnis = S.scan_mods(self._mods_dir, self._names, self._tool,
                                   cancelled=lambda: self._stop)
        except Exception as exc:  # noqa: BLE001 -- der Worker darf nie hängen bleiben
            print(f"wardrobe: scan failed: {exc}", flush=True)
        finally:
            self.done.emit(self, ergebnis)


class _WardrobeMixin:

    # ── Grundlagen ───────────────────────────────────────────────────

    def _wardrobe_game(self) -> bool:
        """Cyberpunk, Profile getrennt, in den Einstellungen nicht abgeschaltet.

        Nur bei getrennten Profilen: Kleidung ist eine Mod in mehreren Profilen.
        """
        plugin = self._current_plugin
        if (plugin is None or getattr(plugin, "GameShortName", "") != GAME
                or not getattr(plugin, "GameModsInSeveralProfiles", False)
                or not self._shared_available() or not self._separation_on()):
            return False
        idata = self.instance_manager.load_instance(self._current_instance_path.name) or {}
        return str(idata.get("use_wardrobe", "true")).strip().lower() in ("true", "1")

    def _wardrobe_settings(self) -> dict:
        return W.load_settings(_active_instance_paths(self).profiles)

    def _wardrobe_on(self) -> bool:
        return self._wardrobe_game()

    def _wardrobe_separator(self) -> str:
        """Der ausgeblendete Trenner des Kleiderschranks ("" wenn aus)."""
        if not self._wardrobe_on():
            return ""
        return self._wardrobe_settings()["separator"]

    def _wardrobe_here(self) -> str:
        """Das gewählte Profil ("" in Default)."""
        if self._in_default_profile() or self._current_profile_path is None:
            return ""
        return self._current_profile_path.name

    def _wardrobe_connect(self) -> None:
        pane = self._mod_list_view.wardrobe
        if getattr(self, "_wr_pane", None) is pane:
            return
        self._wr_pane = pane
        pane.show_all_toggled.connect(lambda _on: self._wardrobe_fill())
        pane.rescan_requested.connect(lambda: self._wardrobe_scan(force=True))
        pane.context_requested.connect(self._wardrobe_context)
        pane.mod_toggled.connect(self._wardrobe_toggle_mod)
        pane.body_choice_requested.connect(lambda: self._body_choice_open())
        pane.unfitting_requested.connect(self._wardrobe_unfitting_off)
        pane.group_context_requested.connect(self._wardrobe_group_context)

    # ── Aus der Mod-Liste nehmen ─────────────────────────────────────

    def _split_wardrobe(self, visible_entries: list) -> list:
        """Kleidung und ihr Trenner stehen in keiner Liste, nur im Bereich.

        Die Einträge bleiben in ``_current_mod_entries`` (Reihenfolge, Schalter).
        """
        pane = getattr(self._mod_list_view, "wardrobe", None)
        if pane is None:
            return visible_entries
        _main(self, "_wp_buttons_refresh")
        if not _main(self, "_wm_on", default=False):
            _main(self, "_wm_reset", pane)
        if not self._wardrobe_on():
            pane.setVisible(False)
            return visible_entries
        if _main(self, "_wm_on", default=False):
            # Haupt-Profil: Bereich zeigt den Spint, egal in welchem Profil
            return self._wm_split(visible_entries)
        if _main(self, "_wp_on", default=False):
            pane.setVisible(False)
            return _main(self, "_wp_split", visible_entries, default=visible_entries)
        self._wardrobe_connect()
        pane.setVisible(True)
        s = self._wardrobe_settings()
        weg = set(s["mods"]) | ({s["separator"]} if s["separator"] else set())
        visible_entries = [e for e in visible_entries if e.name not in weg]
        self._wardrobe_fill()
        return visible_entries

    # ── Körper ───────────────────────────────────────────────────────

    def _wardrobe_profiles(self) -> list[str]:
        return [p for p in self._get_profile_list() if p != shared_mods.DEFAULT_PROFILE]

    def _wardrobe_profile_bodies(self, settings: dict | None = None,
                                 only=None) -> dict[str, str]:
        """{Profil: Körper oder ""} -- von Hand gesetzt, sonst erkannt. Default nie.
        *only*: nur diese Profile."""
        settings = settings or self._wardrobe_settings()
        paths = _active_instance_paths(self)
        holen = self._body_archives()
        koerper: dict[str, str] = {}
        for p in self._wardrobe_profiles():
            if only is not None and p not in only:
                continue
            if p == main_profile.WARDROBE_PROFILE and _main(self, "_wp_on", default=False):
                koerper[p] = _main(self, "_wi_tag", default="")
                continue
            if p in settings["profile_bodies"]:
                koerper[p] = settings["profile_bodies"][p]
                continue
            ordner = paths.profiles / p
            an = read_active_mods(ordner)
            reihe = [n for n in read_profile_modlist(ordner, paths.profiles)
                     if n in an and n not in settings["mods"]]
            koerper[p] = W.detect_profile_body(paths.mods, reihe, holen)
        return koerper

    def _wardrobe_profile_all_bodies(self, settings: dict | None = None) -> dict[str, set[str]]:
        """{Profil: alle Körper seiner Körper-Mods, an oder aus} -- ein Profil
        kann mehrere Körper einer Familie haben. Von Hand gesetzt: nur der."""
        settings = settings or self._wardrobe_settings()
        paths = _active_instance_paths(self)
        holen = self._body_archives()
        alle: dict[str, set[str]] = {}
        for p in self._wardrobe_profiles():
            if p == main_profile.WARDROBE_PROFILE and _main(self, "_wp_on", default=False):
                b = _main(self, "_wi_tag", default="")
                alle[p] = {b} if b else set()
                continue
            if p in settings["profile_bodies"]:
                b = settings["profile_bodies"][p]
                alle[p] = {b} if b else set()
                continue
            eigene = [n for n in self._body_owned(p, shared=True) if n not in settings["mods"]]
            alle[p] = {t for _m, t in W.body_mods(paths.mods, eigene, holen) if t}
        return alle

    def _wardrobe_tags(self, name: str, settings: dict) -> tuple[set[str], str]:
        """Körper, auf die eine Kleidung passt -- aus der Mod, sonst aus dem
        Namen ihres Fachs (bzw. des Trenners, aus dem sie kam). Hosen: nur der Po
        (nicht bei von Hand Gesetztem)."""
        _roh, tags, quelle, _art = self._wardrobe_tags_both(name, settings)
        return tags, quelle

    def _wardrobe_tags_both(self, name: str, settings: dict
                            ) -> tuple[set[str], set[str], str, str]:
        """(was die Mod nennt, worauf sie passt, Quelle, Art) -- einmal gelesen.
        Zusatz ohne eigene Körper: die seiner Haupt-Mod (auch ihre Art)."""
        roh, tags, quelle, art = self._wardrobe_tags_own(name, settings)
        kern = A.core_of(settings, name)
        if kern and not self._wardrobe_addon_bodies(name, settings):
            return self._wardrobe_tags_own(kern, settings)
        return roh, tags, quelle, art

    def _wardrobe_addon_bodies(self, name: str, settings: dict) -> set[str]:
        """Eigene Körper eines Zusatzes -- aus der Mod, nicht aus dem Fachnamen.
        Schuhe passen auf jeden Körper: ein Schuh-Zusatz folgt seiner Haupt-Mod."""
        _roh, tags, quelle, art = self._wardrobe_tags_own(name, settings)
        if art == K.FEET and quelle != W.SOURCE_MANUAL:
            return set()
        return set() if quelle == W.SOURCE_GROUP else tags

    def _wardrobe_tags_here(self, name: str, settings: dict, tags: set[str],
                            on: set[str]) -> set[str]:
        """Körper im Profil (*on*: dort eingeschaltet): Zusatz ohne eigenen Körper
        wie seine Haupt-Mod, Haupt-Mod auch wie ihre eingeschalteten Zusätze."""
        kern = A.core_of(settings, name)
        if kern and not self._wardrobe_addon_bodies(name, settings):
            return self._wardrobe_core_tags_here(kern, settings, tags, on)
        return self._wardrobe_core_tags_here(name, settings, tags, on)

    def _wardrobe_core_tags_here(self, name: str, settings: dict, tags: set[str],
                                 on: set[str]) -> set[str]:
        """Haupt-Mod mit erkannten Körpern: passt im Profil auch auf die Körper
        ihrer Zusätze, die dort an sind (sonst wäre sie dort „unpassend“)."""
        if not tags:
            return tags
        for z in A.addons_of(settings, name):
            if z in on:
                tags = tags | self._wardrobe_addon_bodies(z, settings)
        return tags

    def _wardrobe_tags_own(self, name: str, settings: dict
                           ) -> tuple[set[str], set[str], str, str]:
        tags, quelle, art = W.read_cached_kind(_active_instance_paths(self).mods / name)
        tags, quelle = W.effective(tags, quelle, W.hint_text(settings, name))
        art = self._wardrobe_kind(name, settings, art)
        if quelle == W.SOURCE_MANUAL:
            return tags, tags, quelle, art
        return tags, W.for_kind(tags, art, name), quelle, art

    # ── Anzeigen ─────────────────────────────────────────────────────

    def _wardrobe_fill(self) -> None:
        pane = self._mod_list_view.wardrobe
        if not self._wardrobe_on():
            return
        if _main(self, "_wm_on", default=False):
            return self._wm_fill()
        if _main(self, "_wp_on", default=False):
            # Haupt-Profil: Kleidung steht in der Mod-Liste des Profils „Kleiderschrank“
            _main(self, "_wp_marks_refresh")
            return
        baum, profil, body, hier_tags, pins = self._wardrobe_data(pane.show_all.isChecked())
        s = self._wardrobe_settings()
        status = ""
        if getattr(self, "_wr_worker", None) is not None:
            status = tr("wardrobe.scanning")
        elif profil:
            status = (tr("wardrobe.body_status", body=W.BODIES[body]) if body
                      else tr("wardrobe.no_body"))
        pane.show_data(baum, status, hint="" if s["mods"] else tr("wardrobe.empty_hint"))
        # Was hier nicht passt (an oder aus) -- der Knopf zählt die eingeschalteten
        self._wr_misfit = (W.unfitting(profil, body, hier_tags, pins)
                           if profil else [])
        self._wardrobe_show_unfitting()
        pane.set_busy(getattr(self, "_wr_worker", None) is not None)
        self._wardrobe_scan()

    def _wardrobe_data(self, show_all: bool = False, profil=None, an=None):
        """Zeilen des Kleiderschranks als Baum (Fach, Zeilen, Unter-Fächer) --
        dazu Profil, Körper, Körper je Kleidung hier und die Pins. *profil*/*an*:
        anderes Profil und sein An (Spint im Haupt-Profil)."""
        from anvil.models.mod_list_model import _update_tooltip, mod_entry_to_row
        s = self._wardrobe_settings()
        paths = _active_instance_paths(self)
        owners = mod_owners.load_owners(paths.profiles)
        also = mod_owners.load_also(paths.profiles, owners)
        profil = self._wardrobe_here() if profil is None else profil
        koerper = self._wardrobe_profile_bodies(s, [profil] if profil else [])
        body = koerper.get(profil, "")
        an = ({e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}
              if an is None else set(an))
        alle = not profil or show_all
        eintraege = {e.name: e for e in self._current_mod_entries if not e.is_foreign}
        quellen = {W.SOURCE_ARCHIVE: tr("wardrobe.src_archive"),
                   W.SOURCE_NAME: tr("wardrobe.src_name"),
                   W.SOURCE_NAME_ONLY: tr("wardrobe.src_name_only"),
                   W.SOURCE_OWN: tr("wardrobe.src_own"),
                   W.SOURCE_OWN_ONLY: tr("wardrobe.src_own_only"),
                   W.SOURCE_MANUAL: tr("wardrobe.src_manual"),
                   W.SOURCE_PWA: tr("wardrobe.src_pwa"),
                   W.SOURCE_GROUP: tr("wardrobe.src_group")}

        gruppen: dict[str, list[dict]] = {}
        zeilen: dict[str, dict] = {}
        hier_tags: dict[str, set[str]] = {}
        pins = {n: dict(v) for n, v in s["pins"].items()}
        kerne = set(s["addons"].values())
        aktiv_in: dict[str, set[str]] = {}   # Default: was in welchem Profil an ist

        def an_in(p: str) -> set[str]:
            if p not in aktiv_in:
                aktiv_in[p] = read_active_mods(paths.profiles / p)
            return aktiv_in[p]

        for gruppe, name in W.ordered_mods(s):
            if not (paths.mods / name).is_dir():
                continue
            hier = bool(profil) and mod_owners.owns(name, profil, owners, also)
            if not alle and not hier:
                continue
            # Spalte „Markierungen“: was die Mod nennt; die Hosen-Regel steht im Tooltip
            roh, tags, quelle, art = self._wardrobe_tags_both(name, s)
            if profil:
                tags = self._wardrobe_tags_here(name, s, tags, an)
                kern = A.core_of(s, name)
                if (kern and not self._wardrobe_addon_bodies(name, s)
                        and s["pins"].get(kern, {}).get(profil) is True
                        and pins.get(name, {}).get(profil) is None):
                    # Haupt-Mod „trotzdem hier“: ihr Zusatz ohne Körper auch
                    pins.setdefault(name, {})[profil] = True
            if hier:
                hier_tags[name] = tags
            wo: list[tuple[str, bool]] = []
            if profil:
                fit = W.fits(body, tags)
                fit_text = {True: tr("wardrobe.fits"), False: tr("wardrobe.fits_not"),
                            None: tr("wardrobe.fits_unknown")}[fit]
                pin = pins.get(name, {}).get(profil)
                if pin is not None:
                    fit_text += " · " + tr("wardrobe.pin_yes" if pin else "wardrobe.pin_no")
            else:
                liegt = (sorted(mod_owners.profiles_of(name, owners, also))
                         if name in owners else [])
                fit, fit_text = None, ", ".join(liegt) or "–"
                wo = [(p, name in an_in(p)) for p in liegt]
            text = " · ".join(W.BODIES[t] for t in W.BODIES if t in roh)
            tip = quellen.get(quelle, "")
            regel = rule_tip(art, tags, roh)
            if regel:
                tip += "\n" + regel
            if quelle == W.SOURCE_GROUP:
                text = tr("wardrobe.from_group", bodies=text)
                # RB nur, wenn es in der Mod steht -- sonst von Hand
                if roh & (W.FAMILIES["hyst"] - {"angel"}) and not any(t.endswith("rb") for t in roh):
                    text += " · " + tr("wardrobe.rb_unknown")
            if not quelle:
                text = tr("wardrobe.not_scanned")
            elif not text:
                text = "?"
            # Eigener Name sagt etwas anderes als die Mod -- falsch abgelegt?
            widerspruch = W.name_conflict(name, tags, quelle)
            if widerspruch:
                text = "⚠ " + text
                tip += "\n" + tr("wardrobe.name_conflict", own=" · ".join(
                    W.BODIES[t] for t in W.BODIES if t in widerspruch), mod=" · ".join(
                    W.BODIES[t] for t in W.BODIES if t in roh))
            kern = A.core_of(s, name)
            if kern:
                tip += "\n" + tr("wardrobe.addon_tip", core=kern)
            elif name in s["addons"].values():
                anzahl = len(A.addons_of(s, name))
                tip += "\n" + (tr("wardrobe.core_tip_one") if anzahl == 1
                                else tr("wardrobe.core_tip", count=anzahl))
            e = eintraege.get(name)
            neu = mod_entry_to_row(e).update_info if e is not None else ()
            if e is not None:
                modder = e.nexus_author or e.author
            else:
                meta = read_meta_ini(paths.mods / name)
                modder = meta.get("nexusAuthor") or meta.get("author") or ""
            # Liegt in mehreren Profilen (weitergeleitet wie geteilte Mods)
            mehrere = name in owners and len(mod_owners.profiles_of(name, owners, also)) > 1
            zeilen[name] = {
                "folder": name, "name": (e.display_name or e.name) if e is not None else name,
                "version": (e.version or "") if e is not None else "",
                "update": (_update_tooltip(neu) + "\n" + tr("tooltip.update_click")) if neu else "",
                "check": (name in an) if hier else None,
                "here": hier or not profil,
                "bodies": text, "bodies_tip": tip.strip(),
                "fit": fit, "fit_text": fit_text, "shared": mehrere,
                "where": wo,
                # für den Filter
                "core": name in kerne, "author": modder.strip(),
                "body_tags": sorted(t for t in roh if t in W.BODIES)}
            gruppen.setdefault(gruppe, []).append(zeilen[name])
        # Zusätze unter ihrer Haupt-Mod (fehlt sie hier, stehen sie in ihrem Fach)
        for zusatz, kern in s["addons"].items():
            z, k = zeilen.get(zusatz), zeilen.get(kern)
            if z is not None and k is not None:
                gruppen[s["mods"][zusatz]].remove(z)
                k.setdefault("children", []).append(z)

        baum = []
        for haupt, unter in G.tree(s):
            kinder = [(g, gruppen[g], []) for g in unter if gruppen.get(g)]
            if gruppen.get(haupt) or kinder:
                baum.append((haupt, gruppen.get(haupt, []), kinder))
        return baum, profil, body, hier_tags, pins

    def _wardrobe_toggle_mod(self, name: str, on: bool) -> None:
        """Haken im Bereich = Schalter der Mod in diesem Profil."""
        if _main(self, "_wm_on", default=False):
            return self._wm_toggle(name, on)
        profil = self._wardrobe_here()
        if not profil:
            return
        e = next((x for x in self._current_mod_entries
                  if x.name == name and not x.is_foreign), None)
        if e is None or e.enabled == on:
            return
        e.enabled = on
        mit = self._wardrobe_addons_switch(name, on)
        self._wardrobe_switched([name] + mit, on)
        if mit or A.core_of(self._wardrobe_settings(), name):
            # Schalter der Zusätze bzw. „Passt“ der Haupt-Mod neu (nicht mitten
            # im Signal des Baums)
            QTimer.singleShot(0, self._wardrobe_fill)

    def _wardrobe_switched(self, names: list[str], on: bool) -> None:
        """Nach dem Schalten im Bereich: speichern, zählen, ins Spiel bringen."""
        self._write_current_modlist()
        self._after_own_toggle(names, on)
        self._wardrobe_show_unfitting()
        self._update_active_count()
        self._refresh_profile_counts()
        self._schedule_redeploy()
        # Wie beim Schalter in der Liste: Konfliktspalte neu
        model = self._mod_list_view.source_model()
        konflikte = self._compute_conflict_data()
        for zeile in model._rows:
            zeile.conflicts = konflikte.get(zeile.folder_name, "")
        if model.rowCount():
            model.dataChanged.emit(
                model.index(0, 0),
                model.index(model.rowCount() - 1, model.columnCount() - 1))

    def _wardrobe_unfitting_now(self) -> list[str]:
        """Unpassende Kleidung, die gerade an ist -- mit den Zusätzen ihrer
        Haupt-Mods (ohne Haupt-Mod nützen sie nichts)."""
        an = {e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}
        unpassend = getattr(self, "_wr_misfit", [])
        if unpassend:
            unpassend = A.with_addons(self._wardrobe_settings(), unpassend)
        return [n for n in unpassend if n in an]

    def _wardrobe_show_unfitting(self) -> None:
        if _main(self, "_wm_on", default=False):
            return
        if _main(self, "_wp_on", default=False):
            _main(self, "_wp_buttons_refresh")
            return
        self._mod_list_view.wardrobe.set_unfitting(len(self._wardrobe_unfitting_now()))

    def _wardrobe_unfitting_off(self) -> None:
        """Knopf „Unpassende aus“: Liste zum Bestätigen, dann aus."""
        if _main(self, "_wm_on", default=False):
            return self._wm_unfitting_off()
        from anvil.dialogs.unfitting_dialog import UnfittingDialog
        profil = self._wardrobe_here()
        namen = self._wardrobe_unfitting_now()
        if not profil or not namen:
            return
        if self._wardrobe_game_running():
            Toast(self, tr("wardrobe.unfitting_game_running"))
            return
        eintraege = {e.name: e for e in self._current_mod_entries if not e.is_foreign}
        zeilen = [(n, (eintraege[n].display_name or n) if n in eintraege else n) for n in namen]
        body = self._wardrobe_profile_bodies(only=[profil]).get(profil, "")
        dlg = UnfittingDialog(self, profil, W.BODIES.get(body, body), zeilen)
        if not dlg.exec():
            return
        # Ohne Haupt-Mod nützen ihre Zusätze nichts: sie gehen mit aus
        aus = [n for n in A.with_addons(self._wardrobe_settings(), dlg.chosen())
               if n in eintraege and eintraege[n].enabled]
        if not aus:
            return
        if getattr(self, "_wr_backup_for", None) != self._current_instance_path:
            fehler = self._wardrobe_backup()
            if fehler:
                self._log_panel.add_log("warning", tr("wardrobe.backup_failed", error=fehler))
                return
            self._wr_backup_for = self._current_instance_path
        for n in aus:
            eintraege[n].enabled = False
        self._wardrobe_switched(aus, False)
        self._log_panel.add_log("info", tr("wardrobe.unfitting_log", profile=profil,
                                           count=len(aus)))
        for teil in _teile(aus):
            self._log_panel.add_log("info", tr("wardrobe.unfitting_names", names=teil))
        self._refresh_shared_view()

    def _wardrobe_after_toggle(self, names, enabled: bool | None = None) -> None:
        """Körper-Mod geschaltet: der Körper des Profils kann sich ändern --
        neu aufbauen (erkennt den Körper und gleicht ab). Angeschaltet im
        Profil: ein Körperwechsel (``_body_after_toggle``)."""
        if not self._wardrobe_on():
            return
        # Körper an oder aus: die Körper-Knöpfe zeigen es
        self._body_buttons_schedule()
        if self._body_after_toggle(names, enabled):
            return
        holen = self._body_archives()
        kleidung = self._wardrobe_settings()["mods"]
        for n in names:
            if n in kleidung:
                continue
            if W.is_body_mod(n, holen):
                QTimer.singleShot(0, self._refresh_shared_view)
                return

    # ── Erkennen (im Hintergrund) ────────────────────────────────────

    def _wardrobe_tried(self) -> dict[str, str]:
        """{Mod: Stand der Archive} diese Sitzung schon geprüft -- läuft WolvenKit
        nicht, nicht immer wieder; ändern sich die Archive (Update), neu."""
        if not hasattr(self, "_wr_tried"):
            self._wr_tried = {}
        return self._wr_tried

    def _wardrobe_scan(self, force: bool = False) -> None:
        if getattr(self, "_wr_worker", None) is not None or not self._wardrobe_on():
            return
        mods_dir = _active_instance_paths(self).mods
        # Im Flatpak fragt die Suche den Host -- einmal je Instanz reicht
        # („Neu prüfen“ sucht neu, falls WolvenKit inzwischen installiert ist)
        if force or not hasattr(self, "_wr_tool"):
            self._wr_tool = S.find_wolvenkit()
        if force:
            # „Neu prüfen“: auch Zusätze noch einmal (und wieder fragen)
            self._wardrobe_addons_reset()
        tool = self._wr_tool
        versucht = self._wardrobe_tried()
        namen = []
        for name in self._wardrobe_settings()["mods"]:
            if not (mods_dir / name).is_dir():
                continue
            if force:
                if W.read_cached(mods_dir / name)[1] != W.SOURCE_MANUAL:
                    namen.append(name)
            elif W.needs_scan(mods_dir / name, tool is not None):
                if versucht.get(name) != W.signature(mods_dir / name):
                    namen.append(name)
        if not namen:
            if force:
                # Nichts neu zu lesen: die Zusätze trotzdem gleich prüfen
                self._wardrobe_addons_auto()
            return
        versucht.update({n: W.signature(mods_dir / n) for n in namen})
        worker = _WardrobeScan(mods_dir, namen, tool, self)
        worker.done.connect(self._wardrobe_scan_done)
        self._wr_worker = worker
        self._wr_mods_dir = mods_dir
        self._mod_list_view.wardrobe.set_busy(True)
        self._mod_list_view.wardrobe.bar.set_status(tr("wardrobe.scanning"))
        print(f"[WARDROBE] checking {len(namen)} mods "
              f"({'WolvenKit' if tool else 'names only'})", flush=True)
        worker.start()

    def _wardrobe_scan_done(self, worker, ergebnis) -> None:
        worker.wait()
        worker.deleteLater()
        if worker is not getattr(self, "_wr_worker", None):
            return
        self._wr_worker = None
        mods_dir = self._wr_mods_dir
        # Instanz gewechselt, während es lief: nichts in die falschen Ordner schreiben
        if self._current_instance_path is None or _active_instance_paths(self).mods != mods_dir:
            return
        S.store(mods_dir, ergebnis)
        self._wr_kinds = {}
        self._mod_list_view.wardrobe.set_busy(False)
        # Genauer erkannte Art: von Anvil Einsortiertes wandert ins richtige Fach
        self._wardrobe_resort(self._wardrobe_settings())
        # Spint: Körper neu erkannt -- was nicht mehr zur ID gehört, aus
        _main(self, "_wi_enforce")
        # Neu erkannte Kleidung gleich verteilen
        self._refresh_shared_view()

    def _wardrobe_stop(self, wait: bool = False) -> None:
        self._wardrobe_new_stop(wait)
        worker = getattr(self, "_wr_worker", None)
        if worker is None:
            return
        self._wr_worker = None
        worker.stop()
        if wait:
            worker.wait(8000)

    def _wardrobe_instance_changed(self) -> None:
        """Instanz gewechselt: Prüfung der alten beenden, neu anfangen."""
        self._wardrobe_stop()
        self._wr_tried = {}
        self._wr_kinds = {}
        if hasattr(self, "_wr_tool"):
            del self._wr_tool
        self._wr_backup_for = None
        self._wr_game_logged = False

    # ── Körper von Hand ──────────────────────────────────────────────

    def _wardrobe_set_profile_body(self, profil: str, body: str | None) -> None:
        """*body* None: wieder erkennen lassen, "": kein Körper."""
        profiles_dir = _active_instance_paths(self).profiles
        s = W.load_settings(profiles_dir)
        if body is None:
            s["profile_bodies"].pop(profil, None)
        else:
            s["profile_bodies"][profil] = body
        W.save_settings(profiles_dir, s)
        self._refresh_shared_view()

    def _wardrobe_body_menu(self, menu: QMenu, profil: str) -> None:
        unter = menu.addMenu(tr("wardrobe.profile_body", profile=profil))
        jetzt = self._wardrobe_settings()["profile_bodies"].get(profil)
        auto = unter.addAction(tr("wardrobe.body_auto"))
        auto.setCheckable(True)
        auto.setChecked(jetzt is None)
        auto.triggered.connect(lambda _c=False: self._wardrobe_set_profile_body(profil, None))
        keiner = unter.addAction(tr("wardrobe.body_none"))
        keiner.setCheckable(True)
        keiner.setChecked(jetzt == "")
        keiner.triggered.connect(lambda _c=False: self._wardrobe_set_profile_body(profil, ""))
        unter.addSeparator()
        for tag, label in W.BODIES.items():
            a = unter.addAction(label)
            a.setCheckable(True)
            a.setChecked(jetzt == tag)
            a.triggered.connect(lambda _c=False, t=tag: self._wardrobe_set_profile_body(profil, t))

    # ── Rechtsklick im Bereich ───────────────────────────────────────

    def _wardrobe_context(self, ordner: list, pos) -> None:
        menu = QMenu(self)
        self._wardrobe_context_fill(menu, ordner)
        if ordner and _main(self, "_wm_on", default=False):
            self._wi_menu(menu, ordner)
        if not menu.isEmpty():
            menu.exec(pos)

    def _wardrobe_context_fill(self, menu: QMenu, ordner: list) -> None:
        mods_dir = _active_instance_paths(self).mods
        profil = self._wardrobe_here()
        s = self._wardrobe_settings()
        if len(ordner) == 1:
            self._wardrobe_update_menu(menu, ordner[0])
        if ordner:
            gemeinsam = None
            for name in ordner:
                tags = W.read_cached(mods_dir / name)[0]
                gemeinsam = tags if gemeinsam is None else gemeinsam & tags
            unter = menu.addMenu(tr("wardrobe.set_bodies", count=len(ordner)))
            for tag, label in W.BODIES.items():
                a = unter.addAction(label)
                a.setCheckable(True)
                a.setChecked(tag in (gemeinsam or set()))
                a.triggered.connect(
                    lambda an, t=tag: self._wardrobe_toggle_body(ordner, t, an))
            neu = menu.addAction(tr("wardrobe.body_redetect"))
            neu.triggered.connect(lambda _c=False: self._wardrobe_redetect(ordner))
            menu.addSeparator()
            jetzt = {s["mods"].get(n) for n in ordner}
            self._wardrobe_group_menu(
                menu.addMenu(tr("wardrobe.change_group")), ordner,
                next(iter(jetzt)) if len(jetzt) == 1 else None)
            self._wardrobe_addon_menu(menu, ordner, s)
            if profil and not _main(self, "_wp_on", default=False):
                self._wardrobe_pin_menu(menu, ordner, profil, s)
            raus = menu.addAction(tr("wardrobe.take_out", count=len(A.with_addons(s, ordner))))
            raus.triggered.connect(lambda _c=False: self._wardrobe_take_out(ordner))
        if profil and not _main(self, "_wp_on", default=False):
            if ordner:
                menu.addSeparator()
            self._wardrobe_body_menu(menu, profil)

    def _wardrobe_pin_menu(self, menu: QMenu, ordner: list, profil: str, s: dict) -> None:
        unter = menu.addMenu(tr("wardrobe.in_profile", profile=profil))
        jetzt = {s["pins"].get(n, {}).get(profil) for n in ordner}
        werte = [(None, "wardrobe.pin_auto"), (True, "wardrobe.pin_yes"), (False, "wardrobe.pin_no")]
        if all(n in s["addons"] for n in ordner):
            # Ein Zusatz liegt nie ohne seine Haupt-Mod: „trotzdem“ gibt es nicht
            werte.pop(1)
        for wert, key in werte:
            a = unter.addAction(tr(key))
            a.setCheckable(True)
            a.setChecked(jetzt == {wert})
            a.triggered.connect(
                lambda _c=False, w=wert: self._wardrobe_set_pin(ordner, profil, w))

    def _wardrobe_update_menu(self, menu: QMenu, ordner: str) -> None:
        """Wie in der Mod-Liste: Update holen, Version überspringen, wieder
        anbieten, Nexus-Seite öffnen."""
        from anvil.models.mod_list_model import mod_entry_to_row
        e = next((x for x in self._current_mod_entries
                  if x.name == ordner and not x.is_foreign and not x.is_separator), None)
        if e is None:
            return
        vorher = len(menu.actions())
        if mod_entry_to_row(e).update_info:
            menu.addAction(tr("context.update_get")).triggered.connect(
                lambda _c=False: self._update_get_entry(e))
            if e.newest_version:
                menu.addAction(tr("context.update_skip", version=e.newest_version)).triggered.connect(
                    lambda _c=False: self._update_skip_entry(e, True))
        if e.ignored_version:
            menu.addAction(tr("context.update_unskip", version=e.ignored_version)).triggered.connect(
                lambda _c=False: self._update_skip_entry(e, False))
        if e.nexus_id > 0:
            menu.addAction(tr("context.visit_nexus")).triggered.connect(
                lambda _c=False: self._open_nexus_mod(e.nexus_id))
        if len(menu.actions()) > vorher:
            menu.addSeparator()

    def _wardrobe_writable(self, mods_dir, name: str) -> bool:
        # Verlinkte Mod-Ordner bekommen keine meta.ini-Einträge (wie beim Prüfen)
        pfad = mods_dir / name
        return pfad.is_dir() and not pfad.is_symlink()

    def _wardrobe_toggle_body(self, ordner: list, tag: str, an: bool) -> None:
        mods_dir = _active_instance_paths(self).mods
        for name in ordner:
            if not self._wardrobe_writable(mods_dir, name):
                continue
            tags = set(W.read_cached(mods_dir / name)[0])
            if an:
                tags.add(tag)
            else:
                tags.discard(tag)
            W.write_cached(mods_dir / name, tags, W.SOURCE_MANUAL, "")
        self._refresh_shared_view()

    def _wardrobe_redetect(self, ordner: list) -> None:
        mods_dir = _active_instance_paths(self).mods
        for name in ordner:
            if not self._wardrobe_writable(mods_dir, name):
                continue
            W.write_cached(mods_dir / name, set(), "", "")
            self._wardrobe_tried().pop(name, None)
            getattr(self, "_wr_kinds", {}).pop(name, None)
        self._wardrobe_fill()

    # ── Rechtsklick in der Mod-Liste ─────────────────────────────────

    def _wardrobe_candidates(self, entries: list) -> list[str]:
        """Was von *entries* hier in den Kleiderschrank darf: Mods (keine Trenner,
        Frameworks, fremden), die dieses Profil hat -- in Default die von Default."""
        paths = _active_instance_paths(self)
        owners = mod_owners.load_owners(paths.profiles)
        also = mod_owners.load_also(paths.profiles, owners)
        profil = self._wardrobe_here()
        drin = set(self._wardrobe_settings()["mods"])
        geteilt = getattr(self, "_shared_namen", set())
        namen = []
        for e in entries:
            if (e is None or e.is_separator or getattr(e, "is_subseparator", False)
                    or e.is_foreign or e.is_direct_install or e.name in drin
                    or not W.is_wardrobe_candidate(e.name)):
                continue
            if profil:
                if not (mod_owners.owns(e.name, profil, owners, also)
                        or (e.name not in owners and e.name in geteilt)):
                    continue
            elif e.name in owners:
                continue
            namen.append(e.name)
        return namen

    def _wardrobe_list_menu(self, menu: QMenu, rows: list[int]) -> None:
        """Einträge im Rechtsklick der Mod-Liste."""
        if not self._wardrobe_on():
            return
        if _main(self, "_wp_context", menu, rows, default=False):
            return
        entries = [self._entry_for_row(r) for r in rows]
        namen = self._wardrobe_candidates(entries)
        trenner = None
        if (len(entries) == 1 and entries[0] is not None and entries[0].is_separator
                and not getattr(entries[0], "is_subseparator", False)):
            trenner = entries[0].name
        if not namen and trenner is None:
            return
        menu.addSeparator()
        if namen:
            self._wardrobe_group_menu(
                menu.addMenu(tr("wardrobe.put_in", count=len(namen))), namen, None)
        if trenner is not None:
            menu.addAction(tr("wardrobe.put_all")).triggered.connect(
                lambda _c=False: self._wardrobe_put_separator(trenner))
