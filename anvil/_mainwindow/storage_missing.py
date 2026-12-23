"""Hauptfenster: ein Ordner des Spiels fehlt.

Ein Fenster statt eines kurzen Hinweises -- eine leere Liste sieht sonst aus,
als wären alle Mods gelöscht. Fehlt nur der Download-Ordner, ist das Spiel
geladen; fehlt ein anderer, bleibt es gesperrt, bis der Ordner wieder da ist.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog, QMessageBox

from anvil._mainwindow.storage import COMPONENT_KEYS
from anvil.core import child_instance as CI
from anvil.core.storage_markers import MARKER_NAME
from anvil.core.translator import tr
from anvil.core.ui_helpers import _center_on_parent
from anvil.widgets.toast import Toast


def _usable(path: Path) -> bool:
    return path.is_dir() and os.access(path, os.R_OK | os.W_OK | os.X_OK)


_MOUNT_ROOTS = (Path("/mnt"), Path("/media"), Path("/run/media"), Path("/var/mnt"))


def _empty_mount_point(path: Path) -> bool:
    """Leerer Ordner, in den sonst eine Platte eingehängt wird?

    Nur, wenn er noch auf derselben Platte wie /mnt & Co. liegt -- ein leerer
    Ordner auf einer eingehängten Platte ist ein ganz normaler Ordner.
    """
    if not path.is_dir() or os.path.ismount(path):
        return False
    try:
        wurzel = next((r for r in _MOUNT_ROOTS if path.is_relative_to(r) and path != r), None)
        if wurzel is None or path.stat().st_dev != wurzel.stat().st_dev:
            return False
        return not any(path.iterdir())
    except OSError:
        return False


def _nearest_existing(path: Path) -> Path:
    start = path
    while not start.is_dir() and start != start.parent:
        start = start.parent
    if _empty_mount_point(start):
        # Das Dateifenster nicht im leeren Einhängepunkt öffnen
        return Path.home()
    return start


def may_create(path: Path) -> bool:
    """Nur anlegen, wenn der Ordner darüber da ist und etwas enthält.

    Ein leerer Ordner darüber ist oft der Einhängepunkt einer Platte, die
    gerade fehlt -- angelegt landete der Ordner auf der Systemplatte und wäre
    nach dem Einhängen verdeckt.
    """
    parent = path.parent
    if not parent.is_dir() or _empty_mount_point(parent):
        return False
    if os.path.ismount(parent):
        return True
    try:
        return any(parent.iterdir())
    except OSError:
        return False


def _listed_mods(profiles: Path) -> list[str]:
    """Mods aus der Reihenfolge von Default (ohne Trenner)."""
    for datei in (profiles / "Default" / "modlist.txt", profiles / "modlist.txt"):
        try:
            zeilen = datei.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        namen = [z[1:].strip() for z in zeilen if z[:1] in "+-*" and len(z) > 1]
        namen = [n for n in namen if not n.endswith("_separator")]
        if namen:
            return namen
    return []


def _half_there(names: list[str], mods: Path) -> bool:
    da = sum(1 for n in names if (mods / n).is_dir())
    return da * 2 >= len(names)


def _overlaps(component: str, path: Path, paths) -> bool:
    """Ist *path* schon ein anderer Ordner der Instanz, liegt darin oder enthält ihn?"""
    if paths is None:
        return False
    ziel = Path(os.path.realpath(path))
    for name in ("mods", "downloads", "profiles", "overwrite", "backups", "cache", "frameworks"):
        if name == component:
            continue
        anderer = Path(os.path.realpath(getattr(paths, name)))
        if ziel == anderer or ziel.is_relative_to(anderer) or anderer.is_relative_to(ziel):
            return True
    return False


def looks_like(component: str, path: Path, paths=None) -> bool:
    """Grobe Probe, ob in *path* wirklich die Daten von *component* liegen.

    Ein falscher Mod- oder Profil-Ordner ließe die Liste leer aussehen, und
    beim Beenden würden Reihenfolge und An/Aus ohne die echten Mods
    gespeichert. Ist der andere Ordner da, muss mindestens die Hälfte der
    Mods aus der Reihenfolge zusammenpassen.
    """
    if not _usable(path) or _empty_mount_point(path) or _overlaps(component, path, paths):
        return False
    try:
        kinder = [k for k in path.iterdir() if k.is_dir()]
    except OSError:
        return False
    if component == "mods":
        namen = _listed_mods(paths.profiles) if paths is not None else []
        if namen:
            return _half_there(namen, path)
        return any((k / "meta.ini").is_file() for k in kinder)
    if component == "profiles":
        namen = _listed_mods(path)
        if namen and paths is not None:
            # Fehlt der Mod-Ordner auch, an seinem Platz neben den Profilen prüfen
            mods = paths.mods if _usable(paths.mods) else path.parent / paths.mods.name
            if _usable(mods):
                return _half_there(namen, mods)
        return (path / "modlist.txt").is_file() or any(
            (k / "modlist.txt").is_file() or (k / "active_mods.json").is_file()
            for k in kinder)
    if component == "frameworks":
        # Jedes Framework liegt dort in einem eigenen Unterordner
        return bool(kinder)
    if component == "backups":
        return True     # Sicherungen enthalten selbst Mods und Profile
    # Overwrite, Cache: kein Mod- oder Profil-Ordner (auch keiner eines anderen Spiels)
    return not any((k / "meta.ini").is_file() or (k / "modlist.txt").is_file() for k in kinder)


class _StorageMissingMixin:
    def _instance_still(self, name: str) -> bool:
        pfad = getattr(self, "_current_instance_path", None)
        return pfad is not None and pfad.name == name

    def _close_missing_windows(self) -> None:
        for attr in ("_downloads_missing_dialog", "_storage_missing_dialog"):
            alt = getattr(self, attr, None)
            setattr(self, attr, None)
            if alt is not None:
                alt.blockSignals(True)
                alt.close()
                alt.deleteLater()

    def _instance_relative(self, instance_name: str, folder: str) -> str:
        """Wie Einstellungen → Pfade: im Spielordner als %INSTANCE_DIR%/…"""
        basis = str(self.instance_manager.instances_path() / instance_name)
        if folder == basis or folder.startswith(basis + os.sep):
            return folder.replace(basis, "%INSTANCE_DIR%", 1)
        return folder

    # ── Download-Ordner ──────────────────────────────────────────────

    def _downloads_missing_later(self, instance_name: str, path: Path) -> None:
        # Erst, wenn das Hauptfenster steht -- beim Start ist es noch nicht sichtbar
        QTimer.singleShot(0, lambda: self._downloads_missing_window(instance_name, path))

    def _downloads_missing_window(self, instance_name: str, path: Path,
                                  force: bool = False) -> None:
        if not self._instance_still(instance_name):
            return
        if _usable(path):
            # Inzwischen wieder da (Platte eingehängt)
            self._use_downloads_dir(instance_name, path)
            return
        gefragt = getattr(self, "_downloads_missing_asked", None)
        if gefragt is None:
            gefragt = self._downloads_missing_asked = set()
        if not force and (instance_name, str(path)) in gefragt:
            return
        from anvil.dialogs.storage_missing_dialog import StorageMissingDialog

        self._close_missing_windows()
        dialog = StorageMissingDialog(self, str(path), downloads=True)
        self._downloads_missing_dialog = dialog
        dialog.finished.connect(
            lambda _r, d=dialog: self._downloads_missing_done(d, instance_name, path))
        _center_on_parent(dialog)
        dialog.open()

    def _downloads_missing_done(self, dialog, instance_name: str, path: Path) -> None:
        if getattr(self, "_downloads_missing_dialog", None) is dialog:
            self._downloads_missing_dialog = None
        wahl = dialog.choice
        dialog.deleteLater()
        if not self._instance_still(instance_name):
            return
        if wahl in ("create", "choose"):
            tun = self._downloads_create if wahl == "create" else self._downloads_choose
            if not tun(instance_name, path) and self._instance_still(instance_name):
                self._downloads_missing_window(instance_name, path, force=True)
        else:
            # „Später“ oder Esc: in dieser Sitzung nicht noch einmal von selbst fragen
            self._downloads_missing_asked.add((instance_name, str(path)))

    def _downloads_create(self, instance_name: str, path: Path) -> bool:
        titel = tr("storage.missing_downloads_title")
        if not path.exists() and not may_create(path):
            QMessageBox.warning(self, titel, tr("storage.missing_create_refused", path=str(path)))
            return False
        try:
            path.mkdir(exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, titel, tr("storage.missing_create_failed",
                                                path=str(path), error=str(exc)))
            return False
        if not _usable(path):
            QMessageBox.warning(self, titel, tr("storage.missing_create_failed",
                                                path=str(path), error=tr("storage.missing_no_access")))
            return False
        self._use_downloads_dir(instance_name, path)
        Toast(self, tr("storage.missing_created", path=str(path)))
        return True

    def _downloads_choose(self, instance_name: str, path: Path) -> bool:
        neu = QFileDialog.getExistingDirectory(
            self, tr("storage.missing_choose"), str(_nearest_existing(path)))
        if not neu or not self._instance_still(instance_name):
            return False
        titel = tr("storage.missing_downloads_title")
        if _empty_mount_point(Path(neu)):
            QMessageBox.warning(self, titel, tr("storage.missing_create_refused", path=neu))
            return False
        # Neben-Instanz: der Download-Ordner gehört der Haupt-Instanz -- gegen sie prüfen, dort eintragen
        besitzer = CI.main_name(self.instance_manager, instance_name) or instance_name
        pfade = (CI.paths_of(self.instance_manager, besitzer) if besitzer != instance_name
                 else getattr(self, "_current_instance_paths", None))
        offen = getattr(self, "_current_instance_paths", None)
        if (_overlaps("downloads", Path(neu), pfade) or _overlaps("downloads", Path(neu), offen)
                or self._other_instance(besitzer, Path(neu))):
            QMessageBox.warning(self, titel, tr("storage.missing_same_folder", path=neu))
            return False
        if not _usable(Path(neu)):
            QMessageBox.warning(self, titel, tr("storage.missing_create_failed",
                                                path=neu, error=tr("storage.missing_no_access")))
            return False
        try:
            self.instance_manager.update_instance_paths_atomic(
                besitzer,
                {"path_downloads_directory": self._instance_relative(besitzer, neu)})
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, titel, str(exc))
            return False
        self._use_downloads_dir(instance_name, Path(neu))
        Toast(self, tr("storage.missing_chosen", path=neu))
        return True

    def _use_downloads_dir(self, instance_name: str, path: Path) -> None:
        """Den geprüften Download-Ordner übernehmen, ohne die Liste neu zu laden."""
        paths = getattr(self, "_current_instance_paths", None)
        if paths is None or not self._instance_still(instance_name):
            return
        offen = getattr(self, "_downloads_missing_dialog", None)
        if offen is not None:
            self._downloads_missing_dialog = None
            offen.blockSignals(True)
            offen.close()
            offen.deleteLater()
        paths = replace(paths, downloads=path)
        self._current_instance_paths = paths
        self._current_downloads_path = path
        self._game_panel.download_manager().set_downloads_dir(path)
        self._game_panel.set_downloads_path(
            path, paths.mods, paths.profiles, paths.overwrite)

    def _nexus_download_ready(self) -> bool:
        """Nexus-Schlüssel und Download-Ordner da? Sonst sagen, was fehlt."""
        if not self._nexus_api.has_api_key():
            QMessageBox.warning(self, "Nexus API", tr("status.nexus_api_key_missing"))
            return False
        return self._downloads_ready()

    def _downloads_ready(self) -> bool:
        """Vor einem Download: ohne Ordner gleich sagen, statt ins Leere zu laden."""
        if self._storage_blocked_notice():
            return False
        dm = self._game_panel.download_manager()
        if (getattr(self, "_current_profile_path", None) is None
                or getattr(self, "_current_instance_paths", None) is None):
            return True     # kein Spiel ausgewählt -- dort lehnt der Download selbst ab
        ziel = dm.downloads_dir()
        if ziel is not None and _usable(ziel):
            return True
        # Fehlt der Ordner jetzt (Platte während der Sitzung abgezogen), nichts anlegen
        dm.clear_downloads_dir()
        name = self._current_instance_path.name
        pfad = self._current_instance_paths.downloads
        if _usable(pfad):
            self._use_downloads_dir(name, pfad)
            return True
        self.statusBar().showMessage(tr("status.no_downloads_folder"), 5000)
        self._downloads_missing_window(name, pfad, force=True)
        return False

    # ── Ohne diesen Ordner lädt das Spiel nicht ─────────────────────

    def _storage_missing_later(self, instance_name: str, status) -> None:
        self._storage_blocked = (instance_name, status)
        QTimer.singleShot(0, lambda: self._storage_missing_window(instance_name, status))

    def _storage_missing_window(self, instance_name: str, status) -> None:
        if not self._instance_still(instance_name):
            return
        if getattr(self, "_current_profile_path", None) is not None:
            return          # inzwischen geladen
        from anvil.dialogs.storage_missing_dialog import StorageMissingDialog

        self._close_missing_windows()
        dialog = StorageMissingDialog(self, str(status.path), status.component,
                                      downloads=False)
        self._storage_missing_dialog = dialog
        dialog.finished.connect(
            lambda _r, d=dialog: self._storage_missing_done(d, instance_name, status))
        _center_on_parent(dialog)
        dialog.open()

    def _storage_missing_done(self, dialog, instance_name: str, status) -> None:
        if getattr(self, "_storage_missing_dialog", None) is dialog:
            self._storage_missing_dialog = None
        wahl = dialog.choice
        dialog.deleteLater()
        if not self._instance_still(instance_name):
            return
        if wahl == "retry":
            self.switch_instance(instance_name)
        elif wahl == "choose":
            self._storage_choose(instance_name, status)

    def _storage_choose(self, instance_name: str, status) -> None:
        if not self._storage_take(instance_name, status):
            # Weiter gesperrt -- das Fenster bleibt der Weg hinaus
            self._storage_missing_window(instance_name, status)

    def _storage_take(self, instance_name: str, status) -> bool:
        if (status.component in CI.SHARED_COMPONENTS
                and CI.is_child(self.instance_manager.load_instance(instance_name))):
            # Gehört der Haupt-Instanz: dort suchen, hier würde es überschrieben
            QMessageBox.information(self, tr("storage.missing_storage_title"),
                                    tr("child_instance.path_from_main"))
            return False
        neu = QFileDialog.getExistingDirectory(
            self, tr("storage.missing_choose"), str(_nearest_existing(status.path)))
        if not neu or not self._instance_still(instance_name):
            return False
        titel = tr("storage.missing_storage_title")
        if getattr(self, "_current_instance_paths", None) is None:
            return False
        label = tr(f"storage.component_{status.component}")
        if label == f"storage.component_{status.component}":
            label = status.component
        fremd = (Path(neu) / MARKER_NAME).is_file() and not self._storage_marker_fits(
            instance_name, status.component, Path(neu))
        if fremd or self._other_instance(instance_name, Path(neu)) or (
                not self._storage_marker_fits(instance_name, status.component, Path(neu))
                and not looks_like(status.component, Path(neu), self._current_instance_paths)):
            QMessageBox.warning(self, titel, tr("storage.missing_wrong_folder",
                                                path=neu, component=label))
            return False
        try:
            self.instance_manager.update_instance_paths_atomic(
                instance_name,
                {COMPONENT_KEYS[status.component]: self._instance_relative(instance_name, neu)})
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, titel, str(exc))
            return False
        # Fehlt danach noch ein anderer Ordner, kommt dafür das nächste Fenster
        self.switch_instance(instance_name)
        return True

    def _other_instance(self, instance_name: str, path: Path) -> bool:
        """Liegt *path* im Ordner eines anderen Spiels?"""
        basis = Path(os.path.realpath(self.instance_manager.instances_path()))
        ziel = Path(os.path.realpath(path))
        return ziel.is_relative_to(basis) and not ziel.is_relative_to(basis / instance_name)

    def _storage_blocked_notice(self) -> bool:
        """Gesperrtes Spiel (Ordner fehlt): nichts installieren oder laden, wieder fragen."""
        gesperrt = getattr(self, "_storage_blocked", None)
        if (gesperrt is None or getattr(self, "_current_profile_path", None) is not None
                or not self._instance_still(gesperrt[0])):
            return False
        self.statusBar().showMessage(tr("storage.missing_blocked_status"), 5000)
        self._storage_missing_window(*gesperrt)
        return True

    def _storage_retry_if_blocked(self) -> bool:
        """„Neu laden“ bei gesperrtem Spiel: wie „Nochmal versuchen“."""
        gesperrt = getattr(self, "_storage_blocked", None)
        if (gesperrt is None or getattr(self, "_current_profile_path", None) is not None
                or not self._instance_still(gesperrt[0])):
            return False
        self.switch_instance(gesperrt[0])
        return True

    def _storage_marker_fits(self, instance_name: str, component: str, path: Path) -> bool:
        from anvil.core.storage_markers import StorageMarkerError, verify_location_marker
        try:
            verify_location_marker(
                path, self.instance_manager.ensure_instance_id(instance_name), component)
        except (StorageMarkerError, OSError, ValueError):
            return False
        return True
