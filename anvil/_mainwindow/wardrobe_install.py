"""Kleiderschrank: Kleidung kommt beim Installieren gleich hinein.

Nach dem Installieren prüft Anvil die neuen Mods im Hintergrund (WolvenKit,
sonst Dateien und Namen). Sicher Kleidung: ins Fach ihrer Art, in die
Profile mit passendem Körper, dort an. Nicht eindeutig: ein Fenster fragt.
Läuft das Spiel, wartet das bis zum Spielende bzw. nächsten Neuaufbau der Liste.
"""

from __future__ import annotations

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog

from anvil.core import mod_owners, shared_mods
from anvil.core import wardrobe as W
from anvil.core import wardrobe_groups as G
from anvil.core import wardrobe_kind as K
from anvil.core import wardrobe_new as N
from anvil.core import wardrobe_scan as S
from anvil.core.mod_list_io import read_active_mods, write_active_mods
from anvil.core.mod_metadata import read_meta_ini
from anvil.core.translator import tr
from anvil.widgets.toast import Toast
from anvil._mainwindow.helpers import _active_instance_paths, _main, _stop_workers
from anvil._mainwindow.wardrobe_sync import _teile


class _WardrobeNewCheck(QThread):
    done = Signal(object, object, object)      # (Worker, Ergebnis, Urteile)

    def __init__(self, mods_dir, names, tool, parent=None):
        super().__init__(parent)
        self._mods_dir = mods_dir
        self._names = names
        self._tool = tool
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        ergebnis, urteile = {}, {}
        try:
            ergebnis, urteile = N.check_new(self._mods_dir, self._names, self._tool,
                                            cancelled=lambda: self._stop)
        except Exception as exc:  # noqa: BLE001 -- der Worker darf nie hängen bleiben
            print(f"wardrobe: check of new mods failed: {exc}", flush=True)
        finally:
            self.done.emit(self, ergebnis, urteile)


class _WardrobeInstallMixin:

    def _wardrobe_after_install(self, names: list[str]) -> None:
        """Nach dem Installieren: *names* (neue Mods) prüfen lassen."""
        if not names or not self._wardrobe_on():
            return
        mods_dir = _active_instance_paths(self).mods
        drin = set(self._wardrobe_settings()["mods"])
        neu = [n for n in names if n not in drin and W.is_wardrobe_candidate(n)
               and (mods_dir / n).is_dir()]
        if not neu:
            return
        warte = getattr(self, "_wr_new_queue", [])
        self._wr_new_queue = warte + [n for n in neu if n not in warte]
        self._wardrobe_new_next()

    def _wardrobe_new_stop(self, wait: bool = False) -> None:
        """Prüfung beenden, Liegengebliebenes vergessen (Instanzwechsel, Ende)."""
        self._wr_new_queue = []
        self._wr_new_pending = {}
        worker = getattr(self, "_wr_new_worker", None)
        self._wr_new_worker = None
        # Beim Beenden auch die früher angehaltenen abwarten
        self._wr_new_stopped = _stop_workers(worker, getattr(self, "_wr_new_stopped", []), wait)

    def _wardrobe_new_next(self) -> None:
        if getattr(self, "_wr_new_worker", None) is not None:
            return
        namen = getattr(self, "_wr_new_queue", [])
        if not namen:
            return
        self._wr_new_queue = []
        if not hasattr(self, "_wr_tool"):
            self._wr_tool = S.find_wolvenkit()
        mods_dir = _active_instance_paths(self).mods
        worker = _WardrobeNewCheck(mods_dir, namen, self._wr_tool, self)
        worker.done.connect(self._wardrobe_new_done)
        self._wr_new_worker = worker
        self._wr_new_mods_dir = mods_dir
        print(f"[WARDROBE] new mods: checking {len(namen)}", flush=True)
        worker.start()

    def _wardrobe_new_done(self, worker, ergebnis, urteile) -> None:
        worker.wait()
        worker.deleteLater()
        if worker is not getattr(self, "_wr_new_worker", None):
            return
        self._wr_new_worker = None
        mods_dir = self._wr_new_mods_dir
        # Instanz gewechselt, während es lief: nichts in die falschen Ordner schreiben
        if self._current_instance_path is None or _active_instance_paths(self).mods != mods_dir:
            self._wr_new_queue = []
            return
        S.store(mods_dir, ergebnis)
        # Die gemerkte Art ist jetzt genauer
        self._wr_kinds = {}
        offen = getattr(self, "_wr_new_pending", {})
        offen.update({n: u for n, u in urteile.items() if u[0] != N.NO})
        self._wr_new_pending = offen
        self._wardrobe_new_apply()
        self._wardrobe_new_next()

    def _wardrobe_new_later(self) -> None:
        """Beim Neuaufbau der Liste: was während des Spiels liegen blieb."""
        if (getattr(self, "_wr_new_pending", None) and not self._wardrobe_game_running()
                and not getattr(self, "_wr_new_scheduled", False)):
            self._wr_new_scheduled = True
            QTimer.singleShot(0, self._wardrobe_new_apply)

    def _wardrobe_new_busy(self) -> bool:
        """Mitten in einer Installation oder ein Fenster ist offen: die Einträge
        der Liste sind dann veraltet -- später noch einmal."""
        return bool(getattr(self, "_install_depth", 0)) or QApplication.activeModalWidget() is not None

    def _wardrobe_new_apply(self) -> None:
        self._wr_new_scheduled = False
        offen = getattr(self, "_wr_new_pending", {})
        if not offen or not self._wardrobe_on():
            return
        if self._wardrobe_new_busy():
            self._wr_new_scheduled = True
            QTimer.singleShot(1000, self._wardrobe_new_apply)
            return
        if self._wardrobe_game_running():
            if not getattr(self, "_wr_new_game_logged", False):
                self._wr_new_game_logged = True
                self._log_panel.add_log("info", tr("wardrobe.new_after_game", count=len(offen)))
            return
        self._wr_new_game_logged = False
        self._wr_new_pending = {}
        mods_dir = _active_instance_paths(self).mods
        drin = set(self._wardrobe_settings()["mods"])
        offen = {n: u for n, u in offen.items() if n not in drin and (mods_dir / n).is_dir()}
        sicher = sorted(n for n, (v, _a, _w) in offen.items() if v == N.SURE)
        frage = {n: u for n, u in offen.items() if u[0] == N.ASK}
        self._wr_backup_failed = False
        if (sicher and not self._wardrobe_new_put(sicher, None)
                and (self._wardrobe_game_running() or self._wr_backup_failed)):
            # Spiel oder Sicherung: beim nächsten Neuaufbau noch einmal (sonst --
            # kein passendes Profil -- steht die Warnung im Log, fertig)
            self._wr_new_pending.update({n: offen[n] for n in sicher})
            self._wr_new_pending.update(frage)
            return
        if frage:
            self._wardrobe_new_ask(frage)

    def _wardrobe_new_put(self, names: list[str], group: str | None) -> bool:
        """Hineinlegen und anschalten, je Mod eine Zeile im Log. False: nichts
        hineingelegt (Spiel läuft, Sicherung fehlgeschlagen, kein Profil passt)."""
        if not self._wardrobe_put_in(names, group, switch_on=True):
            return False
        mods = self._wardrobe_settings()["mods"]
        drin = [n for n in names if n in mods]
        for n in drin:
            self._log_panel.add_log("info", tr("wardrobe.new_log", name=n, group=mods[n]))
        # In WEAVE als „Neu“ markieren
        _main(self, "_wn_mark", drin)
        if drin:
            Toast(self, tr("wardrobe.new_toast", count=len(drin)))
            self._refresh_profile_counts()
            # Liegt das Deployment dauerhaft im Spiel, muss die Kleidung dort ankommen
            self._schedule_redeploy()
        return True

    def _wardrobe_new_ask(self, frage: dict[str, tuple[str, str, str]]) -> None:
        if self._wardrobe_game_running():
            self._wr_new_pending.update(frage)
            return
        from anvil.core.ui_helpers import _center_on_parent
        from anvil.dialogs.wardrobe_ask_dialog import WardrobeAskDialog
        s = self._wardrobe_settings()
        if G.ensure_fixed(s, self._wardrobe_fixed_labels()):
            W.save_settings(_active_instance_paths(self).profiles, s)
        faecher = []
        for haupt, unter in G.tree(s):
            for gruppe in ([haupt] if s["kinds"].get(haupt) != K.HEAD else []) + unter:
                faecher.append((gruppe if gruppe == haupt else f"{haupt} › {gruppe}", gruppe))
        zeilen = []
        mods_dir = _active_instance_paths(self).mods
        for name in sorted(frage):
            _v, art, grund = frage[name]
            tags, quelle, _sig = W.read_cached(mods_dir / name)
            # Nicht von WolvenKit im Archiv gefunden: als Vorschlag zeigen
            fragen = not tags or quelle != W.SOURCE_ARCHIVE
            zeilen.append((name, grund, G.group_of_kind(s, art) if art else "",
                           fragen, set(tags) if fragen else set()))
        # Schuhe passen auf jeden Körper: dort keine Körperwahl
        schuhe = G.group_of_kind(s, K.FEET)
        ohne_koerper = {g for h, unter in G.tree(s) if h == schuhe for g in [h, *unter]}
        seiten = {n: self._wardrobe_nexus_page(mods_dir / n) for n in frage}
        dlg = WardrobeAskDialog(self, zeilen, faecher, list(W.BODIES.items()), ohne_koerper,
                                pages={n: u for n, u in seiten.items() if u},
                                # Ohne Haupt-Profil gilt noch die Kopplung
                                note="" if _main(self, "_main_on", default=False)
                                else tr("wardrobe.ask_note_coupled"))
        _center_on_parent(dlg)
        try:
            angenommen = dlg.exec() == QDialog.DialogCode.Accepted
            wahl = dlg.choices() if angenommen else {}
            entfernen = not angenommen and dlg.wants_removal()
        finally:
            dlg.deleteLater()
        if self._wardrobe_game_running():
            # Das Spiel wurde gestartet, während das Fenster offen war
            Toast(self, tr("wardrobe.game_running"))
            self._wr_new_pending.update(frage)
            return
        if entfernen:
            self._wardrobe_new_cancel(sorted(frage))
            return
        if not angenommen:
            # Nur geschlossen: bleiben in der Mod-Liste
            self._log_panel.add_log("info", tr("wardrobe.ask_closed", names=", ".join(sorted(frage))))
            return
        self._wardrobe_new_take(wahl, frage)

    def _wardrobe_nexus_page(self, mod_path) -> str:
        """Nexus-Seite einer Mod aus ihrer meta.ini ("" ohne Nummer)."""
        try:
            nummer = int(read_meta_ini(mod_path).get("modid", "0") or 0)
        except ValueError:
            return ""
        return self._nexus_mod_url(nummer)

    def _wardrobe_new_cancel(self, names: list[str]) -> None:
        """Abgebrochen: die frisch installierten Mods wieder entfernen (das
        Download-Archiv bleibt -- neu installieren geht jederzeit)."""
        paths = _active_instance_paths(self)
        drin = set(self._wardrobe_settings()["mods"])
        kandidaten = [n for n in names if n not in drin and (paths.mods / n).is_dir()]
        # Inzwischen irgendwo angeschaltet: das war der Nutzer -- behalten
        benutzt = set()
        for p in [shared_mods.DEFAULT_PROFILE, *self._get_profile_list()]:
            benutzt |= read_active_mods(paths.profiles / p) & set(kandidaten)
        weg = [n for n in kandidaten if n not in benutzt]
        for teil in _teile(sorted(benutzt)):
            self._log_panel.add_log("info", tr("wardrobe.ask_kept_used", names=teil))
        if not weg:
            return
        # Vor dem Löschen (das setzt installed=false): ausgeblendete Archive wieder zeigen
        for name in weg:
            self._clear_install_meta(name, unhide=True)
        self._ci_fresh = set(weg)   # eben erst installiert: auch in der Neben-Instanz wirklich weg
        try:
            self._delete_mod_folders(weg)
        finally:
            self._ci_fresh = set()
        for teil in _teile(weg):
            self._log_panel.add_log("info", tr("wardrobe.ask_cancelled", names=teil))

    def _wardrobe_new_take(self, wahl: dict[str, tuple[str, set[str] | None]],
                           frage: dict[str, tuple[str, str, str]]) -> None:
        """Antworten aus dem Fenster: {Mod: (Fach, Körper)}. Klappt das Hineinlegen
        wegen Spiel oder Sicherung nicht, wird später noch einmal gefragt."""
        mods_dir = _active_instance_paths(self).mods
        je_fach: dict[str, list[str]] = {}
        nein = []
        for name, (fach, koerper) in wahl.items():
            if not fach:
                nein.append(name)
                continue
            if koerper:
                W.write_cached(mods_dir / name, koerper, W.SOURCE_MANUAL, "")
            elif koerper is not None:
                # Alle abgewählt: unbekannt -- wie nichts gefunden (Fach-Regel gilt;
                # ohne WolvenKit geprüft: kommt es dazu, wird nachgeprüft)
                quelle = W.read_cached(mods_dir / name)[1]
                ohne = quelle in (W.SOURCE_NAME_ONLY, W.SOURCE_OWN_ONLY)
                W.write_cached(mods_dir / name, set(), W.SOURCE_NAME_ONLY if ohne else W.SOURCE_NAME,
                               W.signature(mods_dir / name))
            je_fach.setdefault(fach, []).append(name)
        for teil in _teile(nein):
            self._log_panel.add_log("info", tr("wardrobe.ask_kept", names=teil))
        for fach, namen in je_fach.items():
            self._wr_backup_failed = False
            if (not self._wardrobe_new_put(sorted(namen), fach)
                    and (self._wardrobe_game_running() or self._wr_backup_failed)):
                self._wr_new_pending.update({n: frage[n] for n in namen if n in frage})

    def _wardrobe_new_homes(self, names: list[str]) -> None:
        """Neue Mods aus Default gleich in den Profilen anschalten, deren Körper
        passt -- dorthin legt sie das Hineinlegen (sonst nur ins gewählte bzw.
        gekoppelte Profil). Passt keins, bleibt es dabei."""
        if not names:
            return
        paths = _active_instance_paths(self)
        owners = mod_owners.load_owners(paths.profiles)
        s = self._wardrobe_settings()
        koerper = self._wardrobe_profile_bodies(s)
        dazu: dict[str, set[str]] = {}
        for name in names:
            if name in owners:
                continue
            tags = self._wardrobe_tags(name, s)[0]
            for p, body in koerper.items():
                if tags and W.fits(body, tags) is True:
                    dazu.setdefault(p, set()).add(name)
        for p, namen in dazu.items():
            aktiv = read_active_mods(paths.profiles / p)
            write_active_mods(paths.profiles / p, aktiv | namen)
