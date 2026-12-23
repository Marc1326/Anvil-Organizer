"""Nexus-Collections: Link annehmen, Fenster zeigen, Mod fuer Mod laden und installieren."""

from __future__ import annotations

import dataclasses
import errno
import functools
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtWidgets import QDialog, QInputDialog, QLabel, QMessageBox, QProgressDialog

from anvil.core import mod_owners, shared_mods
from anvil.core.collection_plan import InstalledMod, PlanItem, anvil_order, build_plan
from anvil.core.nexus_collections import (
    Collection, CollectionError, download_bundle, extract_manifest, fetch_revision, parse_link,
    parse_manifest,
)
from anvil.core.subprocess_env import host_open_url
from anvil.core.translator import tr
from anvil._mainwindow.helpers import _active_instance_paths, _main

# So lange darf Nexus fuer den Download-Link brauchen
_LINK_WARTEZEIT_MS = 90_000


class _Abruf(QThread):
    """Collection bei Nexus abfragen und ihre Liste holen."""

    fertig = Signal(object)

    def __init__(self, link, api_key: str, user_agent: str, parent=None):
        super().__init__(parent)
        self._link, self._key, self._ua = link, api_key, user_agent
        self.collection: Collection | None = None
        self.fehler: CollectionError | None = None

    def run(self) -> None:
        from anvil.core.temp_space import hold, make_temp_dir, release
        ordner = None
        try:
            ordner = make_temp_dir("anvil_collection_")
            hold(ordner)
            rev = fetch_revision(self._link, self._key, self._ua)
            bundle = download_bundle(rev, self._key, self._ua, ordner)
            self.collection = parse_manifest(extract_manifest(bundle, ordner), rev)
        except CollectionError as exc:
            self.fehler = exc
        except Exception as exc:  # noqa: BLE001 -- der Worker darf nie haengen bleiben
            self.fehler = CollectionError("collections.err_network", reason=str(exc))
        finally:
            if ordner is not None:
                shutil.rmtree(ordner, ignore_errors=True)
                release(ordner)
            self.fertig.emit(self)


@dataclass
class _Lauf:
    coll: Collection
    items: dict[int, PlanItem]
    offen: list[int]
    separator: str
    rang: dict[int, int]
    gesamt: int
    profil: str = ""
    fertig_ordner: dict[int, str] = field(default_factory=dict)
    erledigt: int = 0
    fehler: list[tuple[int, str]] = field(default_factory=list)
    ausgelassen: list[int] = field(default_factory=list)
    nur_seite: list[int] = field(default_factory=list)
    aktuell: int | None = None
    dl_id: int = -1
    grund: str = ""
    nur_manuell: int = 0
    nexus_geladen: int = 0     # Downloads, die Nexus wirklich geliefert hat
    wiederverwendet: int = 0
    trenner_frisch: bool = False   # neues Profil: Trenner neu setzen, auch wenn es ihn gibt
    fenster: QProgressDialog | None = None
    wache: QTimer | None = None
    archive: dict[tuple[int, int], Path] = field(default_factory=dict)


class _CollectionsMixin:

    # ── Start ────────────────────────────────────────────────────────

    def _collection_menu(self, _checked: bool = False) -> None:
        text, ok = QInputDialog.getText(self, tr("collections.title"), tr("collections.ask_link"))
        if ok and text.strip():
            self._collection_open_link(text.strip())

    def _collection_active(self) -> bool:
        """Abfrage, Auswahlfenster oder Lauf einer Collection."""
        return (getattr(self, "_coll_lauf", None) is not None
                or getattr(self, "_coll_abruf", None) is not None
                or getattr(self, "_coll_fenster_offen", False))

    def _collection_busy(self) -> bool:
        return self._collection_active() or getattr(self, "_update_batch", None) is not None

    def _collection_install_open(self) -> bool:
        """Laeuft gerade eine normale Installation oder ist ein Dialog offen?"""
        from PySide6.QtWidgets import QApplication
        return bool(getattr(self, "_install_depth", 0)) or QApplication.activeModalWidget() is not None

    def _collection_open_link(self, url: str) -> None:
        link = parse_link(url)
        if link is None:
            QMessageBox.warning(self, tr("collections.title"), tr("collections.err_link"))
            return
        if self._collection_busy():
            self.statusBar().showMessage(tr("collections.busy"), 8000)
            return
        if self._collection_install_open():
            # Sonst liefe die Collection samt Profilwechsel mitten in dieser Installation
            self.statusBar().showMessage(tr("collections.busy_install"), 8000)
            self._log_panel.add_log("warning", tr("collections.busy_install"))
            return
        if self._current_instance_path is None or self._bg3_installer is not None:
            QMessageBox.information(self, tr("collections.title"), tr("collections.err_game_support"))
            return
        if getattr(self._current_plugin, "PRIMARY_PLUGINS", None):
            # Spiele mit Plugin-Reihenfolge (plugins.txt) kommen spaeter
            QMessageBox.information(self, tr("collections.title"),
                                    tr("collections.err_plugin_games"))
            return
        slug = self._updates_slug()
        if link.game != slug:
            QMessageBox.information(self, tr("collections.title"),
                                    tr("collections.err_wrong_game", game=link.game))
            return
        if not self._nexus_download_ready():
            return
        from anvil._mainwindow.updates import _user_agent
        abruf = _Abruf(link, self._nexus_api.api_key(), _user_agent(), parent=self)
        abruf.fertig.connect(self._collection_fetched, Qt.ConnectionType.QueuedConnection)
        self._coll_abruf = abruf
        self._coll_abruf_instanz = self._current_instance_path
        self.statusBar().showMessage(tr("collections.loading"), 0)
        abruf.start()

    def _collection_installed(self) -> list[InstalledMod]:
        return [InstalledMod(e.name, e.nexus_id, e.file_id)
                for e in self._current_mod_entries
                if not e.is_separator and not e.is_foreign]

    def _collection_reusable(self, folder: str, ziel: str | None = None) -> bool:
        """Darf eine vorhandene Mod im Ziel benutzt werden, statt sie neu zu laden?

        Frameworks gelten fuers ganze Spiel. Bei getrennten Profilen, was dem
        Zielprofil *ziel* selbst gehoert, sonst nur, was Default gehoert und
        dort an ist -- das teilt Default mit dem Ziel. *ziel* None: neues Profil.
        """
        entry = next((e for e in self._current_mod_entries if e.name == folder), None)
        if entry is None:
            return False
        if entry.is_direct_install or not self._separation_on():
            return True
        profiles = _active_instance_paths(self).profiles
        owners = mod_owners.load_owners(profiles)
        besitzer = mod_owners.owner_of(folder, owners)
        if ziel and mod_owners.owns(folder, ziel, owners,
                                    mod_owners.load_also(profiles, owners)):
            return True
        if besitzer != mod_owners.DEFAULT_PROFILE:
            return False
        from anvil.core.mod_list_io import read_active_mods
        return folder in read_active_mods(profiles / mod_owners.DEFAULT_PROFILE)

    def _collection_pick(self, ordner: list[str], ziel: str | None) -> str | None:
        """Welche vorhandene Kopie benutzen? Die des Zielprofils zuerst."""
        frei = [o for o in ordner if self._collection_reusable(o, ziel)]
        if ziel and self._separation_on() and len(frei) > 1:
            pd = _active_instance_paths(self).profiles
            b, a = mod_owners.load_owners(pd), mod_owners.load_also(pd)
            frei.sort(key=lambda o: not mod_owners.owns(o, ziel, b, a))
        return frei[0] if frei else None

    def _collection_fetched(self, abruf: _Abruf) -> None:
        if abruf is not getattr(self, "_coll_abruf", None):
            return      # abgebrochen -- das Beenden wartet auf den Thread
        if self._collection_install_open():
            # Erst die laufende Installation bzw. den offenen Dialog abwarten
            QTimer.singleShot(3000, functools.partial(self._collection_fetched, abruf))
            return
        self._coll_abruf = None
        abruf.wait()
        abruf.deleteLater()
        self.statusBar().clearMessage()
        if getattr(self, "_coll_abruf_instanz", None) != self._current_instance_path:
            return      # Instanz gewechselt
        if abruf.fehler is not None:
            QMessageBox.warning(self, tr("collections.title"),
                                tr(abruf.fehler.key, **abruf.fehler.werte))
            return
        if getattr(self, "_update_batch", None) is not None:
            self.statusBar().showMessage(tr("collections.busy"), 8000)
            return
        coll = abruf.collection
        if coll is None or not coll.mods:
            QMessageBox.information(self, tr("collections.title"), tr("collections.err_empty"))
            return
        plan = build_plan(coll, self._collection_installed())
        for p in plan:
            if p.status == "have":
                ordner = self._collection_pick(p.known_all, None)
                if ordner is None:
                    p.status, p.folder = "new", ""
                    p.selected = not p.mod.optional
                else:
                    p.folder = ordner
        _main(self, "_ci_collection_mark", plan)   # Neben-Instanz: gemeinsamer Ordner
        # Ziel „aktuelles Profil“: was ihm selbst gehoert, wird benutzt
        aktuell = self._current_profile_path.name if self._current_profile_path else ""
        eigene: dict[int, str] = {}
        for p in plan:
            ordner = self._collection_pick(p.known_all, aktuell) if p.known_all else None
            if ordner is not None and (p.status == "new" or ordner != p.folder):
                eigene[p.index] = ordner
        from anvil.dialogs.nexus_collection_dialog import NexusCollectionDialog
        instanz = self._current_instance_path
        dlg = NexusCollectionDialog(
            self, coll, plan, profiles=self._get_profile_list(),
            current_profile=self._current_profile_path.name if self._current_profile_path else "",
            free_bytes=self._collection_free_bytes(),
            separation=self._separation_on(),
            local_keys=set(self._collection_known_archives()),
            own_current={i for i in eigene if plan[i].status == "new"})
        self._coll_fenster_offen = True
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            auswahl = dlg.selected_indices()
            ziel = dlg.target_profile()
        finally:
            self._coll_fenster_offen = False
            dlg.deleteLater()
        if self._current_instance_path != instanz or self._collection_busy():
            # Waehrenddessen anderes Spiel oder schon ein anderer Durchlauf
            self.statusBar().showMessage(tr("collections.busy"), 8000)
            return
        if ziel is None:
            for i, ordner in eigene.items():
                plan[i].status, plan[i].folder = "have", ordner
        if self._game_running or self._game_panel.is_game_running():
            QMessageBox.information(self, tr("collections.title"), tr("collections.game_running"))
            return
        self._collection_start(coll, plan, auswahl, ziel)

    def _collection_free_bytes(self) -> int:
        try:
            pfade = _active_instance_paths(self)
            return min(shutil.disk_usage(p).free for p in (pfade.downloads, pfade.mods)
                       if p.is_dir())
        except (OSError, ValueError, RuntimeError):
            return -1

    # ── Vorbereiten ──────────────────────────────────────────────────

    def _collection_start(self, coll: Collection, plan: list[PlanItem],
                          auswahl: list[int], ziel: str | None,
                          schon: dict[int, str] | None = None,
                          manuell: list[int] | None = None) -> None:
        if getattr(self, "_coll_lauf", None) is not None:
            return
        if ziel:
            self._on_profile_created(ziel)
            if self._current_profile_path is None or self._current_profile_path.name != ziel:
                return          # Anlegen hat nicht geklappt -- Meldung kam schon
            self._profile_bar.set_profiles(self._get_profile_list(), active=ziel)
        items = {p.index: p for p in plan if p.index in set(auswahl)}
        reihe = anvil_order(coll)
        rang = {idx: pos for pos, idx in enumerate(reihe)}
        from anvil.core.mod_installer import ModInstaller
        trenner = ModInstaller._sanitize_name(coll.name)[:60] + "_separator"
        vorhanden = [p for p in items.values() if p.status == "have"]
        self._collection_reuse(vorhanden)
        frameworks = {e.name for e in self._current_mod_entries if e.is_direct_install}
        # Installiert wird in der Reihenfolge des Autors (Phase, Liste)
        neu = sorted((p.index for p in items.values() if p.status == "new"),
                     key=lambda i: (coll.mods[i].phase, i))
        lauf = _Lauf(coll=coll, items=items, offen=neu, separator=trenner, rang=rang,
                     gesamt=len(neu),
                     profil=self._current_profile_path.name if self._current_profile_path else "")
        lauf.nur_seite = [p.index for p in plan if p.status == "manual"] + list(manuell or [])
        lauf.wiederverwendet = len(vorhanden)
        lauf.trenner_frisch = bool(ziel)
        lauf.archive = self._collection_known_archives()
        # Beim Nochmal-Versuchen bleiben die schon installierten in Reihenfolge
        lauf.fertig_ordner = {i: o for i, o in (schon or {}).items()
                              if (_active_instance_paths(self).mods / o).is_dir()}
        if ziel:
            # Neues Profil: was schon da war, kommt mit unter den Trenner, damit
            # die Regeln der Collection auch zwischen alten und neuen Mods gelten.
            # Ins aktuelle Profil bleibt deine Ordnung, wie sie ist.
            for p in vorhanden:
                if p.folder not in frameworks:
                    lauf.fertig_ordner[p.index] = p.folder
        try:
            # Schon Installiertes nur einsortieren, nicht wieder anschalten
            self._collection_place(trenner, self._collection_folders(lauf), [],
                                   fresh=lauf.trenner_frisch)
            if lauf.fertig_ordner:
                lauf.trenner_frisch = False
        except OSError as exc:
            self._log_panel.add_log("error", f"{coll.name}: {exc}")
        self._reload_mod_list()
        self._coll_lauf = lauf
        fenster = QProgressDialog("", tr("collections.stop"), 0, max(lauf.gesamt, 1), self)
        etikett = QLabel()
        etikett.setTextFormat(Qt.TextFormat.PlainText)   # Mod-Namen kommen von Nexus
        fenster.setLabel(etikett)
        fenster.setWindowTitle(tr("collections.run_title", name=coll.name))
        fenster.setWindowModality(Qt.WindowModality.WindowModal)
        fenster.setMinimumDuration(0)
        fenster.setAutoClose(False)
        fenster.setAutoReset(False)
        fenster.setMinimumWidth(520)
        fenster.canceled.connect(self._collection_stop_clicked)
        lauf.fenster = fenster
        wache = QTimer(self)
        wache.setSingleShot(True)
        wache.timeout.connect(self._collection_watch)
        lauf.wache = wache
        dm = self._game_panel.download_manager()
        dm.download_started.connect(self._collection_dl_started)
        dm.download_progress.connect(self._collection_dl_progress)
        dm.download_error.connect(self._collection_dl_error)
        dm.download_finished.connect(self._collection_dl_finished)
        self._log_panel.add_log("info", tr("collections.log_start", name=coll.name,
                                           count=lauf.gesamt))
        fenster.show()
        QTimer.singleShot(0, self._collection_next)

    def _collection_reuse(self, vorhanden: list[PlanItem]) -> None:
        """Was schon da ist, im Ziel einschalten (bei getrennten Profilen: teilen)."""
        if not vorhanden or self._current_profile_path is None:
            return
        _main(self, "_ci_collection_take", [p.folder for p in vorhanden])
        from anvil.core.mod_list_io import read_active_mods, write_active_mods
        ziel = self._current_profile_path.name
        eigene = [p.folder for p in vorhanden]
        eigene = self._body_allowed_on(eigene, ziel)
        profiles = _active_instance_paths(self).profiles
        if self._separation_on() and ziel != mod_owners.DEFAULT_PROFILE:
            data = shared_mods.load_shared(profiles)
            frameworks = {e.name for e in self._current_mod_entries if e.is_direct_install}
            besitzer = mod_owners.load_owners(profiles)
            teilen = [n for n in eigene if n not in frameworks
                      and mod_owners.owner_of(n, besitzer) == mod_owners.DEFAULT_PROFILE]
            for name in teilen:
                data.set_targets(name, [*data.targets(name), ziel])
            if teilen:
                shared_mods.save_shared(profiles, data)
            eigene = [n for n in eigene if n not in teilen]
        aktiv = read_active_mods(self._current_profile_path)
        aktiv.update(eigene)
        write_active_mods(self._current_profile_path, aktiv)
        if ziel != mod_owners.DEFAULT_PROFILE:
            # Eine geteilte, in Default ausgeschaltete Mod bleibt hier an
            self._after_own_toggle(eigene, True)
        geaendert = self._sync_all_profiles() - {ziel}
        if geaendert:
            self._refresh_profile_counts()
        if ziel == mod_owners.DEFAULT_PROFILE and geaendert:
            # Default ist der Hauptschalter: Geteiltes geht dort mit an
            self._log_panel.add_log("info", tr("collections.log_shared_too",
                                               profiles=", ".join(sorted(geaendert))))

    def _collection_known_archives(self) -> dict[tuple[int, int], Path]:
        """Schon geladene Archive (ganz, mit .meta) -- die werden nicht neu geholt."""
        from anvil._mainwindow.updates import _read_dl_meta
        try:
            ordner = _active_instance_paths(self).downloads
            metas = list(ordner.glob("*.meta")) if ordner.is_dir() else []
        except (OSError, RuntimeError):
            return {}
        gefunden = {}
        for meta in metas:
            archiv = meta.with_suffix("")
            if archiv.is_file() and not archiv.name.endswith(".part"):
                schluessel = _read_dl_meta(archiv)
                if schluessel[0] > 0 and schluessel[1] > 0:
                    gefunden.setdefault(schluessel, archiv)
        return gefunden

    # ── Abarbeiten ───────────────────────────────────────────────────

    def _collection_next(self) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None or lauf.aktuell is not None:
            return
        if lauf.grund or not lauf.offen:
            self._collection_end()
            return
        idx = lauf.offen[0]
        mod = lauf.coll.mods[idx]
        if lauf.fenster is not None:
            lauf.fenster.setLabelText(tr("collections.progress",
                                         done=lauf.gesamt - len(lauf.offen) + 1,
                                         total=lauf.gesamt, name=mod.name))
            lauf.fenster.setValue(lauf.gesamt - len(lauf.offen))
            if self._coll_lauf is not lauf or lauf.aktuell is not None:
                return
            if lauf.grund:
                self._collection_end()
                return
        lauf.offen.pop(0)
        if self._game_running or self._game_panel.is_game_running():
            lauf.offen.insert(0, idx)
            lauf.grund = tr("collections.stopped_game_now")
            QTimer.singleShot(0, self._collection_next)
            return
        schluessel = (mod.mod_id, mod.file_id)
        # Dieselbe Datei mit derselben Auswahl steht zweimal da: derselbe Ordner
        zwilling = next((o for i, o in lauf.fertig_ordner.items()
                         if (lauf.coll.mods[i].mod_id, lauf.coll.mods[i].file_id) == schluessel
                         and lauf.coll.mods[i].choices == mod.choices), None)
        lauf.aktuell = idx
        if zwilling is not None:
            lauf.fertig_ordner[idx] = zwilling
            self._collection_done(idx, "")
            return
        lauf.dl_id = -1
        archiv = lauf.archive.get(schluessel)
        if archiv is not None and archiv.is_file():
            QTimer.singleShot(0, functools.partial(self._collection_install_now_for, idx, archiv))
            return
        if self._update_is_loading(schluessel):
            self._collection_done(idx, tr("collections.reason_loading"))
            return
        if not self._downloads_ready():     # Ordner weg: Lauf beenden statt je Mod warten
            lauf.grund = tr("status.no_downloads_folder")
            return self._collection_done(idx, "", ausgelassen=True)
        from anvil.core.nxm_handler import NxmLink
        lauf.wache.start(_LINK_WARTEZEIT_MS)
        self._handle_nxm_link(NxmLink(game=self._updates_slug(), mod_id=mod.mod_id,
                                      file_id=mod.file_id))

    def _collection_key(self) -> tuple[int, int] | None:
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None or lauf.aktuell is None:
            return None
        m = lauf.coll.mods[lauf.aktuell]
        return (m.mod_id, m.file_id)

    def _collection_watch(self) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        schluessel = self._collection_key()
        if lauf is None or schluessel is None or lauf.dl_id >= 0:
            return
        dm = self._game_panel.download_manager()
        if schluessel not in getattr(self, "_pending_nxm_links", {}) and any(
                (t.mod_id, t.file_id) == schluessel for t in dm.active_downloads()):
            lauf.wache.start(_LINK_WARTEZEIT_MS)      # steht in der Download-Schlange
            return
        getattr(self, "_pending_nxm_links", {}).pop(schluessel, None)
        self._collection_done(lauf.aktuell, tr("updates.batch_reason_no_answer"))

    def _collection_dl_started(self, download_id: int) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        schluessel = self._collection_key()
        if lauf is None or schluessel is None:
            return
        task = self._game_panel.download_manager().get_task(download_id)
        if task is not None and (task.mod_id, task.file_id) == schluessel:
            lauf.dl_id = download_id
            lauf.nexus_geladen += 1
            lauf.wache.stop()

    def _collection_dl_progress(self, download_id: int, percent: float, _speed: str) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None or lauf.aktuell is None or download_id != lauf.dl_id or lauf.fenster is None:
            return
        lauf.fenster.setLabelText(tr("collections.loading_mod",
                                     done=lauf.gesamt - len(lauf.offen), total=lauf.gesamt,
                                     name=lauf.coll.mods[lauf.aktuell].name,
                                     percent=int(percent)))

    def _collection_dl_error(self, download_id: int, message: str) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None or lauf.aktuell is None or download_id != lauf.dl_id:
            return
        self._collection_done(lauf.aktuell, str(message))

    def _collection_dl_finished(self, download_id: int, save_path: str) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None or lauf.aktuell is None or download_id != lauf.dl_id:
            return
        from anvil._mainwindow.updates import _read_dl_meta
        archiv = Path(save_path)
        if _read_dl_meta(archiv) != self._collection_key():
            self._collection_done(lauf.aktuell, tr("updates.batch_reason_no_meta"))
            return
        # Steht dieselbe Datei nochmal in der Collection, wird sie nicht neu geladen
        lauf.archive[self._collection_key()] = archiv
        QTimer.singleShot(0, functools.partial(self._collection_install_now_for,
                                               lauf.aktuell, archiv))

    def _collection_link_failed(self, tag: str, message: str) -> bool:
        """Nexus gibt keinen Download-Link. True: die Collection kuemmert sich."""
        try:
            _, _game, mod_id, file_id = tag.split(":")
            schluessel = (int(mod_id), int(file_id))
        except ValueError:
            return False
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None or self._collection_key() != schluessel:
            return False
        getattr(self, "_pending_nxm_links", {}).pop(schluessel, None)
        self._log_panel.add_log("info", f"Nexus: {message}")
        if "429" in message or "Rate Limit" in message:
            lauf.grund = tr("collections.stopped_rate_limit")
            self._collection_done(lauf.aktuell, message)
        elif "403" in message:
            lauf.nur_manuell += 1
            if lauf.nur_manuell >= 2 and not lauf.nexus_geladen:
                lauf.grund = tr("collections.stopped_premium")
            self._collection_done(lauf.aktuell, tr("collections.reason_refused"))
        else:
            self._collection_done(lauf.aktuell, message)
        return True

    def _collection_install_now_for(self, idx: int, archiv: Path) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None or lauf.aktuell != idx:
            return
        lauf.wache.stop()
        if self._game_running or self._game_panel.is_game_running():
            lauf.grund = tr("collections.stopped_game")
            self._collection_done(idx, "", ausgelassen=True)
            return
        mod = lauf.coll.mods[idx]
        if lauf.fenster is not None:
            lauf.fenster.setLabelText(tr("collections.installing", name=mod.name))
        ordner, grund = None, ""
        try:
            try:
                ordner, grund = self._collection_install_archive(archiv, mod, lauf.coll.name)
            except OSError as exc:
                if exc.errno == errno.ENOSPC:
                    lauf.grund = tr("collections.stopped_disk_full")
                ordner, grund = None, str(exc)
            except Exception as exc:  # noqa: BLE001 -- der Lauf darf nicht stehen bleiben
                self._log_panel.add_log("error", f"{mod.name}: {type(exc).__name__}: {exc}")
                ordner, grund = None, str(exc) or type(exc).__name__
            if ordner and self._coll_lauf is lauf:
                # Installiert ist sie -- klappt das Einsortieren nicht, nur melden
                lauf.fertig_ordner[idx] = ordner
                try:
                    # Neu Geladenes bleibt aus -- einschalten entscheidest du
                    self._collection_place(lauf.separator, self._collection_folders(lauf),
                                           [], fresh=lauf.trenner_frisch)
                    lauf.trenner_frisch = False
                    self._reload_mod_list()
                except Exception as exc:  # noqa: BLE001
                    self._log_panel.add_log("error", f"{mod.name}: {type(exc).__name__}: {exc}")
                    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
                        lauf.grund = tr("collections.stopped_disk_full")
        finally:
            if self._coll_lauf is lauf:
                self._collection_done(idx, grund if ordner is None else "")

    @staticmethod
    def _collection_folders(lauf: _Lauf) -> list[str]:
        # Steht eine Datei zweimal in der Collection, ist es derselbe Ordner
        return list(dict.fromkeys(
            lauf.fertig_ordner[i]
            for i in sorted(lauf.fertig_ordner, key=lambda i: lauf.rang.get(i, 0))))

    def _collection_done(self, idx: int, fehler: str, *, ausgelassen: bool = False) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None or lauf.aktuell != idx:
            return
        lauf.wache.stop()
        lauf.aktuell = None
        lauf.dl_id = -1
        if ausgelassen:
            lauf.ausgelassen.append(idx)
        elif fehler:
            lauf.fehler.append((idx, fehler))
        else:
            lauf.erledigt += 1
        QTimer.singleShot(0, self._collection_next)

    def _collection_stop_clicked(self) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None:
            return
        lauf.grund = tr("collections.stopped")
        self._collection_drop_current(lauf)
        QTimer.singleShot(0, self._collection_next)

    def _collection_drop_current(self, lauf: _Lauf) -> None:
        schluessel = self._collection_key()
        if schluessel is None:
            return
        dm = self._game_panel.download_manager()
        if lauf.dl_id >= 0:
            task = dm.get_task(lauf.dl_id)
            if task is not None and task.status in ("pending", "downloading"):
                dm.cancel(lauf.dl_id)
        else:
            for task in dm.active_downloads():
                if (task.mod_id, task.file_id) == schluessel:
                    dm.cancel(task.download_id)
        offen = getattr(self, "_pending_nxm_links", {}).get(schluessel)
        if isinstance(offen, dict):
            offen["verworfen"] = True
        lauf.ausgelassen.append(lauf.aktuell)
        lauf.aktuell = None
        lauf.dl_id = -1

    def _collection_abort(self) -> None:
        """Instanzwechsel oder Beenden: still aufhoeren."""
        self._collection_fetch_stop()
        self._collection_rest_close()
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None:
            return
        self._collection_drop_current(lauf)
        self._collection_close(lauf)

    def _collection_fetch_stop(self) -> None:
        abruf = getattr(self, "_coll_abruf", None)
        self._coll_abruf = None
        if abruf is None:
            return
        try:
            abruf.fertig.disconnect(self._collection_fetched)
        except (RuntimeError, TypeError):
            pass
        self.statusBar().clearMessage()
        if abruf.isRunning():
            self._updates_stopped.append(abruf)     # das Beenden wartet darauf
        else:
            abruf.deleteLater()

    def _collection_close(self, lauf: _Lauf) -> None:
        self._coll_lauf = None
        if lauf.wache is not None:
            lauf.wache.stop()
            lauf.wache.deleteLater()
        dm = self._game_panel.download_manager()
        for signal, slot in ((dm.download_started, self._collection_dl_started),
                             (dm.download_progress, self._collection_dl_progress),
                             (dm.download_error, self._collection_dl_error),
                             (dm.download_finished, self._collection_dl_finished)):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        if lauf.fenster is not None:
            try:
                lauf.fenster.canceled.disconnect(self._collection_stop_clicked)
            except (RuntimeError, TypeError):
                pass
            lauf.fenster.hide()
            lauf.fenster.deleteLater()

    def _collection_end(self) -> None:
        lauf = getattr(self, "_coll_lauf", None)
        if lauf is None:
            return
        self._collection_close(lauf)
        lauf.ausgelassen += lauf.offen
        lauf.offen = []
        self._reload_mod_list()
        self._game_panel.refresh_downloads()
        self._schedule_redeploy()
        text = tr("collections.summary", name=lauf.coll.name, ok=lauf.erledigt,
                  failed=len(lauf.fehler), skipped=len(lauf.ausgelassen),
                  manual=len(lauf.nur_seite), reused=lauf.wiederverwendet)
        if lauf.grund:
            text = lauf.grund + "\n\n" + text
        self._log_panel.add_log("info", text.replace("\n\n", " "))
        zeilen = self._collection_rest_items(lauf)
        if not zeilen:
            self._notification_center.add("info", tr("collections.title"),
                                          text.replace("\n\n", " "))
            box = QMessageBox(QMessageBox.Icon.Information, tr("collections.title"), text,
                              parent=self)
            box.setTextFormat(Qt.TextFormat.PlainText)
            box.exec()
            return
        self._collection_rest_open(lauf, text, zeilen)
        self._notification_center.add(
            "warning" if lauf.fehler else "info", tr("collections.title"),
            text.replace("\n\n", " ") + "\n" + tr("collections.bell_hint"),
            action=functools.partial(self._collection_rest_reopen, self._coll_rest_gen))

    # ── Was offen blieb ──────────────────────────────────────────────

    def _collection_rest_items(self, lauf: _Lauf) -> list:
        from anvil.dialogs.update_rest_dialog import RestItem
        zeilen = []
        for art, eintraege in (("failed", lauf.fehler),
                               ("skipped", [(i, "") for i in lauf.ausgelassen]),
                               ("page", [(i, lauf.coll.mods[i].instructions.strip()
                                          or tr("collections.manual_tip"))
                                         for i in lauf.nur_seite])):
            for idx, grund in eintraege:
                m = lauf.coll.mods[idx]
                zeilen.append(RestItem(f"coll:{idx}", m.name, "", m.version, art, grund,
                                       direct=art != "page" and m.source_type == "nexus"))
        return zeilen

    def _collection_rest_open(self, lauf: _Lauf, text: str, zeilen: list) -> None:
        from anvil.dialogs.update_rest_dialog import UpdateRestDialog
        self._collection_rest_close()
        dlg = UpdateRestDialog(self, text, zeilen, title=tr("collections.rest_title"),
                               intro=tr("collections.rest_intro"), versions_only=True,
                               texts={"rest_section_page": "collections.rest_section_manual",
                                      "rest_link": "collections.rest_link",
                                      "rest_link_tip": "collections.rest_link_tip"})
        dlg.link_requested.connect(self._collection_rest_link)
        dlg.retry_requested.connect(self._collection_rest_retry)
        self._coll_rest_dlg = dlg
        self._coll_rest_lauf = lauf
        self._coll_rest_gen = getattr(self, "_coll_rest_gen", 0) + 1
        dlg.show()

    def _collection_rest_close(self) -> None:
        dlg = getattr(self, "_coll_rest_dlg", None)
        self._coll_rest_dlg = None
        if dlg is not None:
            dlg.hide()
            dlg.deleteLater()

    def _collection_rest_reopen(self, gen: int) -> None:
        dlg = getattr(self, "_coll_rest_dlg", None)
        if dlg is None or gen != getattr(self, "_coll_rest_gen", 0):
            self.statusBar().showMessage(tr("updates.rest_gone"), 8000)
            return
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _collection_rest_link(self, schluessel: str) -> None:
        lauf = getattr(self, "_coll_rest_lauf", None)
        try:
            mod = lauf.coll.mods[int(schluessel.split(":", 1)[1])]
        except (AttributeError, ValueError, IndexError):
            return
        if mod.source_type == "nexus" and mod.mod_id > 0:
            slug = self._updates_slug() or "site"
            ziel = f"https://www.nexusmods.com/{slug}/mods/{mod.mod_id}?tab=files"
            if mod.file_id > 0:
                ziel += f"&file_id={mod.file_id}"
            host_open_url(ziel)
        elif mod.url.startswith(("https://", "http://")):
            host_open_url(mod.url)
        else:
            # z. B. Dateien, die in der Collection selbst liegen
            self.statusBar().showMessage(tr("collections.rest_no_link"), 8000)

    def _collection_rest_retry(self, schluessel: list) -> None:
        lauf = getattr(self, "_coll_rest_lauf", None)
        if lauf is None or self._collection_busy():
            self.statusBar().showMessage(tr("collections.busy"), 5000)
            return
        aktuell = self._current_profile_path.name if self._current_profile_path else ""
        if lauf.profil and aktuell != lauf.profil:
            self.statusBar().showMessage(
                tr("collections.retry_other_profile", profile=lauf.profil), 8000)
            return
        if not self._nexus_api.has_api_key():
            QMessageBox.warning(self, "Nexus API", tr("status.nexus_api_key_missing"))
            return
        if self._game_running or self._game_panel.is_game_running():
            self.statusBar().showMessage(tr("collections.game_running"), 8000)
            return
        indizes = []
        for s in schluessel:
            try:
                indizes.append(int(str(s).split(":", 1)[1]))
            except (ValueError, IndexError):
                pass
        plan = [lauf.items[i] for i in indizes if i in lauf.items]
        if not plan:
            return
        # Inzwischen von Hand installiert (Download-Reiter)? Dann nicht nochmal laden
        da: dict[tuple[int, int], list[str]] = {}
        for m in self._collection_installed():
            da.setdefault((m.mod_id, m.file_id), []).append(m.folder)
        schon = dict(lauf.fertig_ordner)
        for k, p in enumerate(plan):
            ordner = self._collection_pick(da.get((p.mod.mod_id, p.mod.file_id), []),
                                           lauf.profil or None)
            if p.status == "new" and ordner:
                plan[k] = dataclasses.replace(p, status="have", folder=ordner)
                schon[p.index] = ordner
        self._collection_rest_close()
        self._collection_start(lauf.coll, plan, [p.index for p in plan], None,
                               schon=schon,
                               manuell=[i for i in lauf.nur_seite if i not in indizes])
