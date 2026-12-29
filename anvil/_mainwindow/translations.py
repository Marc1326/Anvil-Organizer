"""Übersetzungs-Mods: hängen an ihrer Mod statt als eigene Zeile in der Liste."""

from __future__ import annotations

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from anvil.core import mod_translations as T
from anvil.core import translation_follow as TF
from anvil.core._mod_deployer.paths import matches_direct_install
from anvil.core.mod_metadata import write_meta_ini
from anvil.core.subprocess_env import host_open_path
from anvil.core.translator import tr
from anvil.dialogs._mod_detail_dialog.head import set_tone
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths, all_profiles


def _show_state(label: QLabel, stale: bool) -> None:
    set_tone(label, "warn" if stale else "ok")
    label.setText("⚠ " + tr("translation.stale_short") if stale else "✔ " + tr("mod_window.current"))


class _TranslationsMixin:
    def _translations_on(self) -> bool:
        if getattr(self, "_bg3_installer", None) is not None:
            return False
        if not getattr(self, "_current_instance_path", None):
            return False
        idata = self.instance_manager.load_instance(self._current_instance_path.name) or {}
        return str(idata.get("use_translations", "true")).strip().lower() in ("true", "1")

    def _translation_links(self) -> dict[str, list]:
        """{Original: [Übersetzungen]} -- nur, wenn das Original hier zu sehen
        ist (bei getrennten Profilen nicht die Mods anderer Profile)."""
        # Schlafende Körper-Mods liegen hier, nicht in einem anderen Profil
        anderswo = getattr(self, "_owner_hidden", set()) - getattr(self, "_sleep_hidden", set())
        namen = {e.name for e in self._current_mod_entries
                 if not e.is_foreign and e.name not in anderswo}
        alle = {e.name: getattr(e, "translation_of", "") for e in self._current_mod_entries}
        links: dict[str, list] = {}
        kette = []
        for e in self._current_mod_entries:
            ziel = alle.get(e.name, "")
            if (ziel and ziel != e.name and ziel in namen and not e.is_foreign
                    and e.name not in anderswo):
                # Übersetzung einer Übersetzung: nicht ausblenden
                if alle.get(ziel):
                    kette.append(e.name)
                    continue
                links.setdefault(ziel, []).append(e)
        if kette:
            print(f"[TRANSLATION] chain ignored: {', '.join(kette)}", flush=True)
        return links

    def _translation_pairs(self) -> dict[str, str]:
        """{Übersetzung: Original} für alle Verknüpfungen, deren Original es gibt."""
        if not self._translations_on():
            return {}
        namen = {e.name for e in self._current_mod_entries}
        return {e.name: e.translation_of for e in self._current_mod_entries
                if getattr(e, "translation_of", "") and e.translation_of in namen
                and e.translation_of != e.name}

    def _translations_keep_above(self, order: list[str]) -> list[str]:
        """Nach dem Umsortieren: jede Übersetzung wieder direkt über ihr
        Original -- sie ist unsichtbar und muss die Konflikte gewinnen."""
        pfad = getattr(self, "_current_profile_path", None)
        if pfad is None:
            return order
        paare = self._translation_pairs_in()(pfad.name)
        return T.place_above(order, paare) if paare else order

    def _translation_pairs_in(self):
        """Funktion Profil -> {Übersetzung: Original} der Paare, die dort beide
        liegen (eigen oder aus Default geteilt). Bei getrennten Profilen zöge
        eine allein liegende Übersetzung sonst unter einen fremden Trenner."""
        from anvil.core import mod_owners, shared_mods
        paare = self._translation_pairs()
        if not paare or not self._separation_on():
            return lambda _p: paare
        profiles = _active_instance_paths(self).profiles
        if mod_owners.load_known(profiles) is None:
            return lambda _p: paare
        owners = mod_owners.load_owners(profiles)
        also = mod_owners.load_also(profiles, owners)
        data = shared_mods.load_shared(profiles)
        order, exclude = self._shared_order(), self._shared_exclude()

        def im_profil(profil: str) -> dict[str, str]:
            geteilt = (set() if profil == shared_mods.DEFAULT_PROFILE else
                       set(shared_mods.shared_names(data, profil, order, exclude, switched=False)))

            def liegt(n: str) -> bool:
                return mod_owners.owns(n, profil, owners, also) or n in geteilt
            return {t: m for t, m in paare.items()
                    if liegt(t) and liegt(T.root_of(t, paare) or m)}
        return im_profil

    def _translations_fix_profiles(self, backup: bool = False) -> bool:
        """Jede Profil-Reihenfolge: Übersetzungen direkt über ihr Original --
        auch in Profilen, die gerade nicht offen sind. Nur die Reihenfolge,
        es wird nichts verschoben. Das offene Profil zieht im Speicher mit.
        *backup*: vor dem ersten Schreiben sichern (Lade-Durchlauf). True, wenn
        sich das offene Profil geändert hat."""
        from anvil.core.mod_list_io import read_profile_modlist, write_profile_modlist
        if not self._translation_pairs() or not getattr(self, "_current_instance_path", None):
            return False
        from anvil.core.shared_mods import DEFAULT_PROFILE
        profiles = _active_instance_paths(self).profiles
        aktuell = getattr(self, "_current_profile_path", None)
        offen_geaendert = False
        self._tr_default_moved = False
        gesichert = not backup
        # Default zuerst: was andere Profile aus Default bekommen, hängt an
        # dessen Reihenfolge (paare_in danach neu)
        reihe = sorted(all_profiles(self), key=lambda p: p != DEFAULT_PROFILE)
        paare_in = self._translation_pairs_in()
        for p in reihe:
            ordner = profiles / p
            alt = read_profile_modlist(ordner, profiles)
            neu = T.place_above(alt, paare_in(p))
            if p == DEFAULT_PROFILE:
                self._tr_default_moved = neu != alt
            if neu == alt:
                continue
            if not gesichert:
                if not self._translation_backup():
                    return False
                gesichert = True
            write_profile_modlist(ordner, neu, profiles, propagate=False)
            if p == DEFAULT_PROFILE:
                paare_in = self._translation_pairs_in()
            if backup:
                self._log_panel.add_log("info", tr("translation.order_fixed", profile=p))
            if aktuell is not None and ordner == aktuell:
                offen_geaendert = True
                rang = {n: i for i, n in enumerate(neu)}
                self._current_mod_entries.sort(key=lambda x: rang.get(x.name, len(rang)))
                for platz, x in enumerate(self._current_mod_entries):
                    x.priority = platz
        return offen_geaendert

    def _translation_backup(self, failed: str = "translation.backup_failed") -> bool:
        """Sicherung vor dem ersten Schreiben -- einmal je Instanz und Sitzung."""
        if getattr(self, "_tr_backup_for", None) == self._current_instance_path:
            return True
        fehler = self._wardrobe_backup()
        if fehler:
            self._log_panel.add_log("warning", tr(failed, error=fehler))
            return False
        self._tr_backup_for = self._current_instance_path
        getattr(self, "_tr_backup_failed", set()).discard(self._current_instance_path)
        return True

    def _translation_candidates(self, name: str) -> list[tuple[str, str]]:
        return [(x.name, x.display_name or x.name) for x in self._current_mod_entries
                if x.name != name and not x.is_separator
                and not getattr(x, "is_subseparator", False)
                and not x.is_foreign and not getattr(x, "translation_of", "")]

    def _translation_unsure(self) -> list:
        """Sieht aus wie eine Übersetzung, ist aber nicht verknüpft (und der
        Nutzer hat sie nicht selbst gelöst)."""
        originale = {getattr(x, "translation_of", "") for x in self._current_mod_entries}
        return [e for e in self._current_mod_entries
                if not e.is_separator and not getattr(e, "is_subseparator", False)
                and not e.is_foreign and not getattr(e, "translation_of", "")
                and getattr(e, "translation_auto", "") != "off"
                and e.name not in originale
                and (T.looks_like_translation(e.display_name or e.name)
                     or T.looks_like_translation(e.name))
                and not self._translation_of_framework(e)]

    def _translation_of_framework(self, e) -> bool:
        """Übersetzung eines Frameworks: es steht nicht in der Mod-Liste und
        lässt sich nicht verknüpfen -- kein ⚠ (z. B. die deutsche RCF-Datei).
        Steht das Framework noch als Mod da (vor dem Umzug), gilt die Mod."""
        plugin = getattr(self, "_current_plugin", None)
        get_fws = getattr(plugin, "all_framework_mods", None)
        if not callable(get_fws):
            return False
        namen = [e.display_name or e.name, e.name]
        treffer = [f.name for f in get_fws()
                   if any(T.names_framework(n, f.name) for n in namen)]
        if not treffer:
            return False
        direkt = [p.lower() for p in getattr(plugin, "GameDirectInstallMods", []) or []]

        def noch_mod(fw: str) -> bool:
            # Ordner mit Version oder Nexus-Titel zählen mit
            return any(matches_direct_install(x.lower(), [fw.lower()])
                       or (matches_direct_install(x.lower(), direkt) and T.names_framework(x, fw))
                       for o, a in self._translation_candidates(e.name) for x in (o, a))

        return any(not noch_mod(f) for f in treffer)

    def _translations_auto_link(self) -> bool:
        """Neue Übersetzungs-Mods selbst an ihr Original hängen -- nur, wenn
        das Original eindeutig ist. Jede Mod wird je Sitzung einmal geprüft
        (beim Laden und nach dem Installieren), nicht, solange das Spiel
        läuft. True, wenn etwas verknüpft wurde."""
        if self._wardrobe_game_running():
            return False
        geprueft = getattr(self, "_tr_auto_checked", None)
        if geprueft is None or geprueft[0] != self._current_instance_path:
            geprueft = self._tr_auto_checked = (self._current_instance_path, set())
        mods = _active_instance_paths(self).mods
        nach_name = {x.name: x for x in self._current_mod_entries}
        neu = []
        for e in self._translation_unsure():
            if e.name in geprueft[1]:
                continue
            kandidaten = self._translation_candidates(e.name)
            anzeige = e.display_name or e.name
            ziel = T.sure_original(anzeige, kandidaten) or T.sure_original(e.name, kandidaten)
            if not ziel or not (mods / e.name).is_dir():
                geprueft[1].add(e.name)
                continue
            if not self._translation_backup():
                return bool(neu)
            geprueft[1].add(e.name)
            orig = nach_name.get(ziel)
            # Steht eine Version im Namen der Übersetzung, gilt die -- sonst
            # wäre eine alte Übersetzung sofort "aktuell"
            gesehen = T.version_in_name(anzeige) or (orig.version if orig is not None else "")
            sprache = T.guess_lang(anzeige) or T.guess_lang(e.name)
            write_meta_ini(mods / e.name, {
                T.KEY_OF: ziel, T.KEY_LANG: sprache,
                T.KEY_SEEN: gesehen})
            e.translation_of, e.translation_lang = ziel, sprache
            e.translation_seen = gesehen
            self._log_panel.add_log("info", tr(
                "translation.auto_linked", name=anzeige,
                original=(orig.display_name or ziel) if orig is not None else ziel))
            neu.append(e.name)
        return bool(neu)

    def _translation_has_own(self, name: str) -> bool:
        """Hat die Mod selbst Übersetzungen? Dann kann sie keine sein."""
        return any(getattr(x, "translation_of", "") == name for x in self._current_mod_entries)

    def _translations_follow_rename(self, old: str, new: str) -> None:
        """Mod umbenannt: Verknüpfungen und Merk-Liste ziehen mit."""
        mods = _active_instance_paths(self).mods
        for e in self._current_mod_entries:
            if getattr(e, "translation_of", "") == old and (mods / e.name).is_dir():
                write_meta_ini(mods / e.name, {T.KEY_OF: new})
        # Eine ruhende Übersetzung umbenannt: das Merken zieht mit
        profiles = _active_instance_paths(self).profiles
        for p in all_profiles(self):
            TF.rename_resting(profiles / p, old, new)

    def _translations_forget(self, removed) -> None:
        """Original gelöscht: Verknüpfung lösen, sonst hinge sich die
        Übersetzung an eine spätere Mod mit demselben Namen."""
        weg = set(removed)
        mods = _active_instance_paths(self).mods
        geloest = set()
        for e in self._current_mod_entries:
            if getattr(e, "translation_of", "") in weg and e.name not in weg \
                    and (mods / e.name).is_dir():
                write_meta_ini(mods / e.name, {T.KEY_OF: "", T.KEY_LANG: "", T.KEY_SEEN: ""})
                geloest.add(e.name)
        # Gemerkt und gelöscht/gelöst: ginge sonst später von selbst wieder an
        self._translations_unrest(weg | geloest)

    def _split_translations(self, visible_entries: list) -> list:
        """Verknüpfte Übersetzungen aus der Liste nehmen, am Original das Kürzel."""
        for e in self._current_mod_entries:
            e.lang_badge = ""
            e.lang_tip = ""
        if not self._translations_on():
            return visible_entries
        # Neue Übersetzungen selbst verknüpfen; einmal je Instanz alte
        # Reihenfolgen richten (Übersetzung über dem Original) -- beides
        # nicht, solange das Spiel läuft
        neu = self._translations_auto_link()
        if (neu or getattr(self, "_tr_fixed_for", None) != self._current_instance_path) \
                and not self._wardrobe_game_running():
            self._tr_fixed_for = self._current_instance_path
            if self._translations_fix_profiles(backup=True):
                # Erste Anzeige gleich in der neuen Reihenfolge
                rang = {e.name: i for i, e in enumerate(self._current_mod_entries)}
                visible_entries = sorted(visible_entries,
                                         key=lambda e: rang.get(e.name, len(rang)))
                self._schedule_redeploy()
            # In Default unter einen anders geteilten Trenner gerückt: der
            # Abgleich lief beim Laden schon -- noch einmal, sonst fehlte sie
            if getattr(self, "_tr_default_moved", False):
                if self._sync_shared_mods():
                    self._schedule_redeploy()
                from anvil.core import shared_mods
                data = shared_mods.load_shared(_active_instance_paths(self).profiles)
                self._shared_namen = set(shared_mods.shared_names(
                    data, self._shared_profile(), self._shared_order(), self._shared_exclude()))
                self._translations_forced()
        # Übersetzung ohne Haupt-Mod ist aus (auch was andere Wege geschrieben
        # haben); mit Teilen erledigt das der Abgleich -- außer für eben Verknüpftes
        self._translations_follow_load(bool(neu))
        for e in self._translation_unsure():
            e.lang_badge = ((T.guess_lang(e.display_name or e.name) or T.guess_lang(e.name))
                            .upper() + " ⚠").strip()
            e.lang_tip = tr("translation.tip_unsure")
        links = self._translation_links()
        if not links:
            return visible_entries
        nach_name = {e.name: e for e in self._current_mod_entries}
        for ziel, uebers in links.items():
            orig = nach_name[ziel]
            alt = [u for u in uebers if T.is_stale(orig.version, u.translation_seen)]
            orig.lang_badge = (T.badge(u.translation_lang for u in uebers)
                               + (" ⚠" if alt else ""))
            zeilen = [tr("translation.tip_has", names=", ".join(
                f"{u.display_name or u.name} ({(u.translation_lang or '?').upper()})"
                for u in uebers))]
            if alt:
                zeilen.append(tr("translation.tip_stale", names=", ".join(
                    u.display_name or u.name for u in alt)))
            orig.lang_tip = "\n".join(zeilen)
        weg = {u.name for uebers in links.values() for u in uebers}
        return [e for e in visible_entries if e.name not in weg]

    # ── Verknüpfen ──────────────────────────────────────────────────

    def _translation_link(self, name: str) -> None:
        """Rechtsklick: diese Mod als Übersetzung einer anderen verknüpfen."""
        from anvil.dialogs.translation_link_dialog import TranslationLinkDialog
        e = next((x for x in self._current_mod_entries if x.name == name), None)
        if e is None or self._translation_has_own(name):
            return
        kandidaten = self._translation_candidates(name)
        anzeige = e.display_name or e.name
        vorschlag = e.translation_of or T.guess_original(anzeige, kandidaten) \
            or T.guess_original(e.name, kandidaten)
        sprache = e.translation_lang or T.guess_lang(anzeige) or T.guess_lang(e.name)
        dlg = TranslationLinkDialog(self, anzeige, kandidaten, vorschlag, sprache)
        if not dlg.exec():
            return
        ziel, lang = dlg.result_link()
        if not ziel:
            return
        orig = next((x for x in self._current_mod_entries if x.name == ziel), None)
        write_meta_ini(_active_instance_paths(self).mods / name, {
            T.KEY_OF: ziel, T.KEY_LANG: lang, T.KEY_AUTO: "",
            T.KEY_SEEN: orig.version if orig is not None else ""})
        # Gleich über das Original, damit die Übersetzung gewinnt
        e.translation_of = ziel
        reihe = self._translations_keep_above([x.name for x in self._current_mod_entries])
        rang = {n: i for i, n in enumerate(reihe)}
        self._current_mod_entries.sort(key=lambda x: rang.get(x.name, len(rang)))
        for platz, x in enumerate(self._current_mod_entries):
            x.priority = platz
        self._write_current_modlist()
        self._translations_fix_profiles()
        self._reload_mod_list()
        self._schedule_redeploy()

    def _translation_unlink(self, name: str) -> None:
        # Vom Nutzer gelöst: nie wieder automatisch verknüpfen
        write_meta_ini(_active_instance_paths(self).mods / name,
                       {T.KEY_OF: "", T.KEY_LANG: "", T.KEY_SEEN: "", T.KEY_AUTO: "off"})
        self._translations_unrest([name])
        self._reload_mod_list()

    def _translation_mark_current(self, name: str, original: str) -> None:
        orig = next((x for x in self._current_mod_entries if x.name == original), None)
        write_meta_ini(_active_instance_paths(self).mods / name,
                       {T.KEY_SEEN: orig.version if orig is not None else ""})
        self._reload_mod_list()

    def _translation_toggle(self, name: str, on: bool) -> bool:
        """An/aus im aktuellen Profil -- wie der Haken in der Mod-Liste, mit
        denselben Sperren. False, wenn es nicht geht."""
        e = next((x for x in self._current_mod_entries if x.name == name), None)
        if e is None:
            return False
        if e.enabled == on:
            return True
        if on and self._translation_needs_main(name):
            return False
        if name in getattr(self, "_shared_forced", set()):
            # Aus Default geteilt: aus nimmt sie nur aus diesem Profil heraus
            return not on and bool(self._take_out_here([name]))
        if on and self._translation_back_in(name):
            return True
        if on and name in getattr(self, "_owner_forbidden", set()):
            # Eben herausgenommen: zurück nur über Default
            Toast(self, tr("toast.shared_taken_out", name=e.display_name or name))
            return False
        if on and self._body_family_blocked([name], only_on=True):
            self._body_family_toast([name], only_on=True)
            return False
        e.enabled = on
        self._write_current_modlist()
        self._after_own_toggle([name], on)
        self._update_active_count()
        self._refresh_profile_counts()
        self._schedule_redeploy()
        model = self._mod_list_view.source_model()
        konflikte = self._compute_conflict_data()
        for zeile in model._rows:
            zeile.conflicts = konflikte.get(zeile.folder_name, "")
        if model.rowCount():
            model.dataChanged.emit(model.index(0, 0), model.index(
                model.rowCount() - 1, model.columnCount() - 1))
        return True

    def _translation_switch(self, schalter, name: str, on: bool) -> None:
        if not self._translation_toggle(name, on):
            schalter.blockSignals(True)
            schalter.setChecked(not on)
            schalter.blockSignals(False)

    # ── Reiter im Mod-Fenster ───────────────────────────────────────

    def _translation_tabs(self, original: str) -> list[tuple[QWidget, str]]:
        if not self._translations_on():
            return []
        uebers = self._translation_links().get(original, [])
        if not uebers:
            return []
        orig = next((x for x in self._current_mod_entries if x.name == original), None)
        gesperrt = set(getattr(self, "_owner_forbidden", set()))
        # Geteiltes lässt sich hier nur ausschalten
        geteilt = getattr(self, "_shared_forced", set())
        seite = QWidget()
        seite.setObjectName("translationRows")
        lay = QVBoxLayout(seite)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        for u in uebers:
            veraltet = orig is not None and T.is_stale(orig.version, u.translation_seen)
            zeile = QWidget()
            z = QVBoxLayout(zeile)
            z.setContentsMargins(0, 0, 0, 0)
            z.setSpacing(8)
            oben = QHBoxLayout()
            oben.setSpacing(12)
            schalter = QCheckBox()
            schalter.setAccessibleName(tr("translation.enabled_here"))
            schalter.setToolTip(tr("translation.enabled_here"))
            schalter.setChecked(bool(u.enabled))
            schalter.setEnabled(u.name not in gesperrt
                                and not (u.name in geteilt and not u.enabled))
            schalter.toggled.connect(
                lambda an, n=u.name, s=schalter: self._translation_switch(s, n, an))
            oben.addWidget(schalter)
            texte = QVBoxLayout()
            texte.setSpacing(2)
            name = QLabel(u.display_name or u.name)
            name.setObjectName("modWinStrong")
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setWordWrap(True)
            texte.addWidget(name)
            sprache = QLocale(u.translation_lang).nativeLanguageName() if u.translation_lang else "?"
            klein = QLabel(" ".join(x for x in (sprache[:1].upper() + sprache[1:], u.version) if x))
            klein.setObjectName("modWinDim")
            texte.addWidget(klein)
            oben.addLayout(texte, 1)
            stand = QLabel()
            stand.setObjectName("modWinState")
            oben.addWidget(stand)
            z.addLayout(oben)
            knoepfe = QHBoxLayout()
            ordner = QPushButton(tr("translation.open_folder"))
            pfad = str(_active_instance_paths(self).mods / u.name)
            ordner.clicked.connect(lambda _c=False, p=pfad: host_open_path(p))
            loesen = QPushButton(tr("translation.unlink"))
            loesen.clicked.connect(
                lambda _c=False, n=u.name, w=zeile: (self._translation_unlink(n), w.setEnabled(False)))
            aktuell = QPushButton(tr("translation.mark_current"))
            aktuell.setVisible(veraltet)
            aktuell.clicked.connect(
                lambda _c=False, n=u.name, b=aktuell, s=stand: (
                    self._translation_mark_current(n, original), b.hide(), _show_state(s, False)))
            for k in (ordner, loesen, aktuell):
                k.setObjectName("modWinBtn")
                k.setAutoDefault(False)
                knoepfe.addWidget(k)
            knoepfe.addStretch(1)
            z.addLayout(knoepfe)
            _show_state(stand, veraltet)
            lay.addWidget(zeile)
        seite.setToolTip(tr("translation.tab_hint"))
        return [(seite, tr("translation.tab"))]
