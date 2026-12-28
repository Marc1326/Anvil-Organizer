"""Kleine Hilfen des Hauptfensters."""

from __future__ import annotations

from functools import wraps
from pathlib import Path

from PySide6.QtWidgets import QLineEdit
from anvil.core.case_paths import CaseIndex
from anvil.core.instance_paths import (
    InstancePaths,
    StorageComponentStatus,
    resolve_instance_paths,
    unavailable_configured_storage,
)


# Farbe des Trenners, den Anvil beim ersten Preset selbst anlegt.
_PRESET_SEP_COLOR = "#ffd700"

# Beipack, aus dem allein keine Mod wird.
_NUR_BEIWERK = {".txt", ".md", ".pdf", ".url", ".nfo", ".ds_store"}
_NUR_BEIWERK_NAMEN = {"thumbs.db", ".ds_store", "desktop.ini"}

# Gewohnter Aufbau: Greiffläche zwischen Mod-Liste und Seitenleiste
# (sichtbar bleibt 1 px)
_MAIN_HANDLE_MODERN = 6

# Aufbau (layout.py): Abstand zwischen den Kästen = Breite der Splitter-Griffe
LAYOUT_GAP = 6
PROFILE_MIN_WIDTH = 200
TOP_DEFAULT_HEIGHT = 200


def _has_installable_content(root: Path, skip=frozenset()) -> bool:
    """True, wenn unter *root* noch etwas liegt, das eine Mod ergibt.

    Nach dem Herausloesen der Presets bleiben oft nur noch Liesmich-Dateien
    uebrig. Daraus eine leere Mod zu bauen waere nur Ballast.
    """
    for pfad in root.rglob("*"):
        if not pfad.is_file() or pfad in skip:
            continue
        if pfad.name.lower() in _NUR_BEIWERK_NAMEN:
            continue
        if pfad.suffix.lower() in _NUR_BEIWERK:
            continue
        return True
    return False


def _path_matches(base: Path, rel: str) -> bool:
    """True wenn *rel* unter *base* existiert — mit Wildcard-Support.

    Die Schreibweise darf abweichen: die Muster sind an Windows-Pfaden
    abgeschrieben, im Spielordner steht aber, was das Archiv mitgebracht hat.
    """
    if any(c in rel for c in "*?["):
        try:
            if any(base.glob(rel)):
                return True
        except (ValueError, OSError, NotImplementedError):
            return False
        # Der Platzhalter steht meist im Dateinamen, der Ordner davor ist
        # das, was sich in der Schreibweise unterscheidet.
        ordner, _, muster = rel.replace("\\", "/").rstrip("/").rpartition("/")
        if not ordner or not muster:
            return False
        try:
            return any((base / CaseIndex(base).resolve(ordner)).glob(muster))
        except (ValueError, OSError, NotImplementedError):
            return False
    if (base / rel).exists():
        return True
    return (base / CaseIndex(base).resolve(rel)).exists()


def _ensure_list(val) -> list:
    """QSettings gibt bei 1 Element einen String statt Liste zurück."""
    if val is None:
        return []
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        return [val]
    return list(val)


def _server_id(entry: dict) -> str:
    """Stabiler Bezeichner für einen Nexus-CDN-Server-Eintrag.

    Bevorzugt short_name/name. Fällt auf den URL-Host zurück (die URI trägt
    pro Download key/expires-Query, daher nur der Hostname für Stabilität).
    """
    if not isinstance(entry, dict):
        return ""
    sid = entry.get("short_name") or entry.get("name")
    if sid:
        return str(sid)
    uri = entry.get("URI", "")
    if uri:
        from urllib.parse import urlparse
        host = urlparse(str(uri)).hostname
        if host:
            return host
    return ""


class _CenteredClearLineEdit(QLineEdit):
    """QLineEdit that vertically centers the built-in clear button."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        from PySide6.QtWidgets import QToolButton
        for btn in self.findChildren(QToolButton):
            g = btn.geometry()
            centered_y = (self.height() - g.height()) // 2
            if g.y() != centered_y:
                btn.setGeometry(g.x(), centered_y, g.width(), g.height())


def _first_unavailable_storage(
    paths: InstancePaths,
    instance_data: dict,
) -> StorageComponentStatus | None:
    unavailable = unavailable_configured_storage(paths, instance_data)
    return unavailable[0] if unavailable else None


# Ohne Download-Ordner lassen sich die Mods trotzdem zeigen -- nur neue
# Downloads gehen nicht. Alle anderen Ordner braucht die Liste.
_NOT_BLOCKING = frozenset({"downloads"})


def _blocking_unavailable_storage(
    paths: InstancePaths,
    instance_data: dict,
) -> StorageComponentStatus | None:
    """Der erste fehlende Ordner, ohne den das Spiel nicht geladen wird.

    Fehlen Profile und Mods, kommen die Profile zuerst: an ihrer Reihenfolge
    lässt sich danach prüfen, ob ein gewählter Mod-Ordner der richtige ist.
    """
    fehlend = [s for s in unavailable_configured_storage(paths, instance_data)
               if s.component not in _NOT_BLOCKING]
    fehlend.sort(key=lambda s: s.component != "profiles")
    return fehlend[0] if fehlend else None


def _missing_downloads(
    paths: InstancePaths,
    instance_data: dict,
) -> StorageComponentStatus | None:
    """Der selbst gewählte Download-Ordner, wenn er fehlt."""
    for status in unavailable_configured_storage(paths, instance_data):
        if status.component == "downloads":
            return status
    return None


def _active_instance_paths(window) -> InstancePaths:
    """Return active roots, with legacy defaults for lightweight test doubles."""
    paths = getattr(window, "_current_instance_paths", None)
    if paths is not None:
        return paths
    instance_path = getattr(window, "_current_instance_path", None)
    if instance_path is None:
        raise RuntimeError("no active instance paths")
    return resolve_instance_paths(instance_path, {})


def _order_profile(window) -> Path:
    """Profil, dessen Reihenfolge gerade gilt."""
    profil = getattr(window, "_current_profile_path", None)
    if profil is not None:
        return profil
    return _active_instance_paths(window).profiles / "Default"


def _read_order(window) -> list[str]:
    """Reihenfolge des aktuellen Profils."""
    from anvil.core.mod_list_io import read_profile_modlist
    return read_profile_modlist(_order_profile(window),
                                _active_instance_paths(window).profiles)


def _write_order(window, names: list[str]) -> None:
    """Reihenfolge des aktuellen Profils schreiben; Neues kommt auch in die
    anderen Profile."""
    from anvil.core.mod_list_io import write_profile_modlist
    write_profile_modlist(_order_profile(window), names,
                          _active_instance_paths(window).profiles)


def _stop_workers(worker, gestoppt: list, wait: bool) -> list:
    """Pruef-Thread anhalten; beim Beenden auch die frueher angehaltenen abwarten.

    Gibt zurueck, was noch laeuft (nur bei ``wait=False``).
    """
    alle = list(gestoppt)
    if worker is not None:
        worker.stop()
        alle.append(worker)
    noch = []
    for alt in alle:
        try:
            if not alt.isRunning():
                continue
            if wait and not alt.wait(25000):
                alt.terminate()
                alt.wait(2000)
            elif not wait:
                noch.append(alt)
        except RuntimeError:
            continue  # schon aufgeraeumt
    return noch


def _main(window, name: str, *args, default=None):
    """Haupt-Profil-Methode aufrufen, wenn das Fenster sie hat (Test-Fenster
    ohne die Mixins bekommen *default*)."""
    fn = getattr(window, name, None)
    return fn(*args) if callable(fn) else default


def all_profiles(window) -> list[str]:
    """Profile der Leiste und das versteckte Default: für alles, was die Dateien
    jedes Profils nachzieht."""
    namen = window._get_profile_list()
    if "Default" not in namen and _main(window, "_default_hidden", default=False):
        return ["Default", *namen]
    return namen


def in_whole_list(fn):
    """Mit Körper-Listen: für die Dauer von *fn* steht alles von Default in der
    Anzeige (``_bl_whole``), nicht nur die offene Ansicht. Die Ansicht
    „Haupt-Profil“ geht vorher zu: Ausgeschaltetes hat dort keine Zeile."""
    @wraps(fn)
    def aufruf(self, *args, **kwargs):
        _main(self, "_main_close_view")
        ganz = getattr(self, "_bl_whole", None)
        if ganz is None:
            return fn(self, *args, **kwargs)
        with ganz():
            return fn(self, *args, **kwargs)
    return aufruf
