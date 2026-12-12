"""Kleiderschrank (Cyberpunk): Kleidung für mehrere Körper.

Die Kleidung liegt in Default unter Trennern, die als „Hier liegt Kleidung“
markiert sind. Jedes Profil steht für einen Körper. Beim Wechsel ins Profil
bekommt es über die geteilten Mods die Kleidung, die zu seinem Körper passt;
die übrige geht dort aus. In den Profilen steht die Kleidung nicht in der Mod-Liste,
sondern im Bereich darunter; in Default bleibt sie auch in der Liste.
"""

from __future__ import annotations

import copy

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QMenu

from anvil.core import shared_mods
from anvil.core import wardrobe as W
from anvil.core import wardrobe_scan as S
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
from anvil.core.subseparators import SEP_SUFFIX
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths

GAME = "cyberpunk2077"


_NAMEN_JE_ZEILE = 10


def _teile(namen) -> list[str]:
    """Alle Namen, auf Log-Zeilen verteilt."""
    liste = sorted(namen)
    return [", ".join(liste[i:i + _NAMEN_JE_ZEILE])
            for i in range(0, len(liste), _NAMEN_JE_ZEILE)]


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
        plugin = self._current_plugin
        # Nur bei getrennten Profilen: dort gehört die Kleidung Default und kommt
        # nur über das Teilen in ein Profil -- und Ziehen in der Liste lässt
        # ausgeblendete Blöcke an ihrem Platz (apply_visible_move)
        return (plugin is not None and getattr(plugin, "GameShortName", "") == GAME
                and self._shared_available() and self._separation_on())

    def _wardrobe_settings(self) -> dict:
        return W.load_settings(_active_instance_paths(self).profiles)

    def _wardrobe_on(self) -> bool:
        return self._wardrobe_game() and bool(self._wardrobe_settings()["separators"])

    def _wardrobe_mods(self, settings: dict | None = None) -> list[tuple[str, str]]:
        """Kleidung, die Default gehört (Mods anderer Profile bleiben dort)."""
        settings = settings or self._wardrobe_settings()
        return W.wardrobe_mods(self._shared_order(), settings["separators"],
                               self._shared_exclude())

    def _wardrobe_connect(self) -> None:
        pane = self._mod_list_view.wardrobe
        if getattr(self, "_wr_pane", None) is pane:
            return
        self._wr_pane = pane
        pane.show_all_toggled.connect(lambda _on: self._wardrobe_fill())
        pane.rescan_requested.connect(lambda: self._wardrobe_scan(force=True))
        pane.context_requested.connect(self._wardrobe_context)

    # ── Aus der Mod-Liste nehmen ─────────────────────────────────────

    def _split_wardrobe(self, visible_entries: list) -> list:
        """In den Profilen wandert die Kleidung samt Trennern in den Bereich.

        Die Einträge bleiben in ``_current_mod_entries`` (Reihenfolge, Ausrollen).
        """
        pane = getattr(self._mod_list_view, "wardrobe", None)
        if pane is None:
            return visible_entries
        if not self._wardrobe_on():
            pane.setVisible(False)
            return visible_entries
        self._wardrobe_connect()
        pane.setVisible(True)
        if not self._in_default_profile():
            weg = W.hidden_names(self._shared_order(), self._wardrobe_settings()["separators"],
                                 self._shared_exclude())
            # Steht unter einem Kleidungs-Trenner noch eine eigene Mod des Profils,
            # bleibt der Trenner stehen (Trenner vor ihren Mods)
            weg = W.keep_headers([e.name for e in visible_entries], weg)
            visible_entries = [e for e in visible_entries if e.name not in weg]
        self._wardrobe_fill()
        return visible_entries

    # ── Körper ───────────────────────────────────────────────────────

    def _wardrobe_profile_bodies(self, settings: dict | None = None,
                                 only=None) -> dict[str, str]:
        """{Profil: Körper} -- von Hand gesetzt, sonst erkannt. Default nie.
        *only*: nur diese Profile."""
        settings = settings or self._wardrobe_settings()
        paths = _active_instance_paths(self)
        index = getattr(self, "_mod_index", None)
        holen = index.get_archives if index is not None else (lambda _n: {})
        koerper: dict[str, str] = {}
        for p in self._get_profile_list():
            if p == shared_mods.DEFAULT_PROFILE or (only is not None and p not in only):
                continue
            if p in settings["profile_bodies"]:
                koerper[p] = settings["profile_bodies"][p]
                continue
            ordner = paths.profiles / p
            an = read_active_mods(ordner)
            reihe = [n for n in read_profile_modlist(ordner, paths.profiles) if n in an]
            koerper[p] = W.detect_profile_body(paths.mods, reihe, holen, p)
        return koerper

    def _wardrobe_mod_bodies(self, mods) -> dict[str, tuple[set[str], str]]:
        mods_dir = _active_instance_paths(self).mods
        ergebnis = {}
        for _sep, name in mods:
            tags, quelle, _sig = W.read_cached(mods_dir / name)
            ergebnis[name] = (tags, quelle)
        return ergebnis

    # ── Abgleich planen ──────────────────────────────────────────────

    def _wardrobe_plan(self, koerper: dict[str, str] | None = None):
        """(neue geteilte Liste, {Profil: (dazu, weg)})."""
        profiles_dir = _active_instance_paths(self).profiles
        order = self._shared_order()
        exclude = self._shared_exclude()
        mods = self._wardrobe_mods()
        if koerper is None:
            koerper = self._wardrobe_profile_bodies()
        bodies = {n: t for n, (t, _q) in self._wardrobe_mod_bodies(mods).items()}
        alt = shared_mods.load_shared(profiles_dir)
        neu = copy.deepcopy(alt)
        W.apply_targets(neu, order, bodies, koerper, exclude)
        aenderung = {}
        for p, body in koerper.items():
            if not body:
                continue
            vorher = {n for n in shared_mods.shared_names(alt, p, order, exclude)
                      if not shared_mods.is_separator(n)}
            nachher = {n for n in shared_mods.shared_names(neu, p, order, exclude)
                       if not shared_mods.is_separator(n)}
            if vorher != nachher:
                aenderung[p] = (nachher - vorher, vorher - nachher)
        return neu, aenderung

    # ── Anzeigen ─────────────────────────────────────────────────────

    def _wardrobe_fill(self) -> None:
        pane = self._mod_list_view.wardrobe
        if not self._wardrobe_on():
            return
        settings = self._wardrobe_settings()
        mods = self._wardrobe_mods(settings)
        profil = self._shared_profile()
        in_default = self._in_default_profile()
        koerper = self._wardrobe_profile_bodies(settings, None if in_default else [profil])
        bodies = self._wardrobe_mod_bodies(mods)
        body = "" if in_default else koerper.get(profil, "")
        an = ({e.name for e in self._current_mod_entries if e.enabled and not e.is_foreign}
              | set(getattr(self, "_shared_forced", set())))
        alle = pane.show_all.isChecked()
        anzeige = {e.name: (e.display_name or e.name) for e in self._current_mod_entries}
        eintraege = {e.name: e for e in self._current_mod_entries if not e.is_foreign}
        from anvil.models.mod_list_model import _update_tooltip, mod_entry_to_row

        gruppen: dict[str, list[dict]] = {}
        for sep, name in mods:
            if not alle and name not in an:
                continue
            tags, quelle = bodies[name]
            if in_default:
                ziele = [p for p, b in koerper.items() if W.fits(b, tags)]
                fit, fit_text = None, ", ".join(ziele) or "–"
            else:
                fit = W.fits(body, tags)
                fit_text = {True: tr("wardrobe.fits"), False: tr("wardrobe.fits_not"),
                            None: tr("wardrobe.fits_unknown")}[fit]
            text = ", ".join(W.BODIES[t] for t in W.BODIES if t in tags)
            if not quelle:
                text = tr("wardrobe.not_scanned")
            elif not text:
                text = "?"
            hinweis = {W.SOURCE_ARCHIVE: tr("wardrobe.src_archive"),
                       W.SOURCE_NAME: tr("wardrobe.src_name"),
                       W.SOURCE_NAME_ONLY: tr("wardrobe.src_name_only"),
                       W.SOURCE_MANUAL: tr("wardrobe.src_manual")}.get(quelle, "")
            sep_name = anzeige.get(sep, sep)
            if sep_name.endswith(SEP_SUFFIX):
                sep_name = sep_name[:-len(SEP_SUFFIX)]
            e = eintraege.get(name)
            neu = mod_entry_to_row(e).update_info if e is not None else ()
            gruppen.setdefault(sep_name, []).append({
                "folder": name, "name": anzeige.get(name, name),
                "version": (e.version or "") if e is not None else "",
                "update": (_update_tooltip(neu) + "\n" + tr("tooltip.update_click")) if neu else "",
                "bodies": text, "bodies_tip": hinweis, "fit": fit, "fit_text": fit_text})

        status = ""
        if getattr(self, "_wr_worker", None) is not None:
            status = tr("wardrobe.scanning")
        elif not in_default:
            status = (tr("wardrobe.body_status", body=W.BODIES[body]) if body
                      else tr("wardrobe.no_body"))
        pane.show_data(list(gruppen.items()), status)
        pane.set_busy(getattr(self, "_wr_worker", None) is not None)
        self._wardrobe_scan()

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
        tool = self._wr_tool
        versucht = self._wardrobe_tried()
        namen = []
        for _sep, name in self._wardrobe_mods():
            if not (mods_dir / name).is_dir():
                continue
            if force:
                if W.read_cached(mods_dir / name)[1] != W.SOURCE_MANUAL:
                    namen.append(name)
            elif W.needs_scan(mods_dir / name, tool is not None):
                if versucht.get(name) != W.signature(mods_dir / name):
                    namen.append(name)
        if not namen:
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
        self._mod_list_view.wardrobe.set_busy(False)
        # Neu erkannte Kleidung gleich ins Profil
        self._refresh_shared_view()

    def _wardrobe_stop(self, wait: bool = False) -> None:
        worker = getattr(self, "_wr_worker", None)
        if worker is None:
            return
        self._wr_worker = None
        worker.stop()
        if wait:
            worker.wait(8000)

    # ── Automatisch abgleichen ───────────────────────────────────────

    def _wardrobe_auto(self) -> None:
        """Vor dem Abgleich der geteilten Mods (``_split_shared``): Kleidung des
        gewählten Profils -- in Default des gekoppelten -- an seinen Körper anpassen.

        Gespeichert wird nur die Liste der geteilten Mods; ein- und ausgeschaltet
        wird danach im normalen Abgleich. Vor der ersten Änderung je Sitzung eine
        Sicherung, alles steht im Log.
        """
        if not self._wardrobe_on():
            return
        if self._in_default_profile():
            gekoppelt = self._coupled_profile()
            ziele = [gekoppelt] if gekoppelt else []
        else:
            ziele = [self._shared_profile()]
        koerper = {p: b for p, b in self._wardrobe_profile_bodies(only=ziele).items() if b}
        if not koerper:
            return
        neu, aenderung = self._wardrobe_plan(koerper)
        if not aenderung:
            return
        if self._game_running or self._game_panel.is_game_running():
            # Während des Spiels nichts umschalten -- beim nächsten Wechsel
            if not getattr(self, "_wr_game_logged", False):
                self._wr_game_logged = True
                self._log_panel.add_log("warning", tr("wardrobe.game_running"))
            return
        self._wr_game_logged = False
        if getattr(self, "_wr_backup_for", None) != self._current_instance_path:
            fehler = self._wardrobe_backup()
            if fehler:
                self._log_panel.add_log("warning", tr("wardrobe.backup_failed", error=fehler))
                return
            self._wr_backup_for = self._current_instance_path
        if not shared_mods.save_shared(_active_instance_paths(self).profiles, neu):
            self._log_panel.add_log("warning", tr("toast.shared_save_failed"))
            return
        for p, (dazu, weg) in sorted(aenderung.items()):
            body = W.BODIES.get(koerper[p], koerper[p])
            self._log_panel.add_log("info", tr(
                "wardrobe.auto_log", profile=p, body=body, added=len(dazu), removed=len(weg)))
            for schluessel, namen in (("wardrobe.auto_on", dazu), ("wardrobe.auto_off", weg)):
                for teil in _teile(namen):
                    self._log_panel.add_log("info", tr(schluessel, names=teil))
            print(f"[WARDROBE] {p} ({koerper[p]}): +{sorted(dazu)} -{sorted(weg)}", flush=True)
            Toast(self, tr("wardrobe.auto_toast", profile=p, added=len(dazu), removed=len(weg)))
        # Liegt das Deployment dauerhaft im Spiel, muss der Wechsel dort ankommen
        self._schedule_redeploy()

    def _wardrobe_backup(self) -> str:
        """Normale Sicherung (backup_….zip, über „Sicherung wiederherstellen“ zurück).
        Ohne Aufräumen: alte Sicherungen bleiben. Fehlertext oder ""."""
        from datetime import datetime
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

    def _wardrobe_instance_changed(self) -> None:
        """Instanz gewechselt: Prüfung der alten beenden, neu anfangen."""
        self._wardrobe_stop()
        self._wr_tried = {}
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
        mods_dir = _active_instance_paths(self).mods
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
        if not self._in_default_profile():
            if ordner:
                menu.addSeparator()
            self._wardrobe_body_menu(menu, self._shared_profile())
        if not menu.isEmpty():
            menu.exec(pos)

    def _wardrobe_update_menu(self, menu: QMenu, ordner: str) -> None:
        """Wie in der Mod-Liste: Update holen, Version überspringen, wieder anbieten."""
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
        self._wardrobe_fill()

    # ── Trenner markieren (Default) ──────────────────────────────────

    def _wardrobe_can_mark(self, entry) -> bool:
        return (entry is not None and entry.is_separator
                and not getattr(entry, "is_subseparator", False)
                and self._wardrobe_game() and self._in_default_profile())

    def _wardrobe_is_marked(self, name: str) -> bool:
        return name in self._wardrobe_settings()["separators"]

    def _wardrobe_mark(self, name: str, an: bool) -> None:
        profiles_dir = _active_instance_paths(self).profiles
        s = W.load_settings(profiles_dir)
        seps = [x for x in s["separators"] if x != name]
        if an:
            seps.append(name)
        s["separators"] = seps
        if not W.save_settings(profiles_dir, s):
            Toast(self, tr("toast.shared_save_failed"))
            return
        if an:
            self._mod_list_view.wardrobe.bar.expand()
        self._refresh_shared_view()
