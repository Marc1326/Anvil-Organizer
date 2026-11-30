"""Vorschaubilder von Nexus: einmal laden, danach von der Platte.

Die Adresse steht als ``nexusPicture`` in der ``meta.ini`` der Mod. Die Datei
heisst nach Spiel, Mod-ID und einem Kurzwert der Adresse -- tauscht der
Autor das Bild, entsteht eine neue Datei statt eines alten Bildes.
"""

from __future__ import annotations

import hashlib
import os
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QImage

from anvil.version import APP_VERSION

_ENDUNGEN = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
_MAX_BYTES = 8 * 1024 * 1024


def cache_file(cache_dir: Path, game: str, mod_id: int, url: str) -> Path:
    """Wo das Bild zu *url* liegt (oder liegen wird)."""
    endung = Path(urlparse(url).path).suffix.lower()
    if endung not in _ENDUNGEN:
        endung = ".img"
    kurz = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    sicher = "".join(c for c in game if c.isalnum() or c in "-_") or "spiel"
    return cache_dir / f"{sicher}_{int(mod_id)}_{kurz}{endung}"


def _is_nexus_url(url: str) -> bool:
    teile = urlparse(url)
    host = (teile.hostname or "").lower()
    return teile.scheme == "https" and (
        host == "nexusmods.com" or host.endswith(".nexusmods.com"))


class _LadeWorker(QThread):
    fertig = Signal(str, bool)  # (Zieldatei, geklappt)

    def __init__(self, url: str, ziel: Path, parent=None):
        super().__init__(parent)
        self._url = url
        self._ziel = ziel

    def run(self) -> None:
        tmp = self._ziel.with_suffix(self._ziel.suffix + ".part")
        try:
            self._ziel.parent.mkdir(parents=True, exist_ok=True)
            anfrage = urllib.request.Request(
                self._url, headers={"User-Agent": f"Anvil Organizer/{APP_VERSION}"})
            with urllib.request.urlopen(anfrage, timeout=20) as antwort:
                # Auch nach einer Weiterleitung nur Nexus
                if not _is_nexus_url(antwort.geturl()):
                    raise ValueError(f"umgeleitet nach {antwort.geturl()}")
                daten = antwort.read(_MAX_BYTES + 1)
            if not daten or len(daten) > _MAX_BYTES:
                raise ValueError("Bild leer oder zu gross")
            if QImage.fromData(daten).isNull():
                raise ValueError("kein Bild")
            tmp.write_bytes(daten)
            os.replace(tmp, self._ziel)
            self.fertig.emit(str(self._ziel), True)
        except Exception as exc:  # noqa: BLE001 -- auch IncompleteRead & Co.
            tmp.unlink(missing_ok=True)
            print(f"[NEXUS-BILD] {self._url}: {exc}", flush=True)
            self.fertig.emit(str(self._ziel), False)


class PictureLoader(QObject):
    """Laedt Vorschaubilder im Hintergrund, jedes nur einmal gleichzeitig."""

    loaded = Signal(str)  # Pfad der fertigen Datei

    def __init__(self, cache_dir: Path, parent: QObject | None = None):
        super().__init__(parent)
        self._cache_dir = cache_dir
        self._laufend: dict[str, _LadeWorker] = {}
        self._gescheitert: set[str] = set()

    def picture(self, game: str, mod_id: int, url: str) -> Path | None:
        """Die Datei, wenn sie schon da ist -- sonst wird sie geholt (dann
        kommt ``loaded``) und es gibt ``None``."""
        if not url or not _is_nexus_url(url) or mod_id <= 0:
            return None
        ziel = cache_file(self._cache_dir, game, mod_id, url)
        if ziel.is_file():
            return ziel
        schluessel = str(ziel)
        if schluessel in self._laufend or schluessel in self._gescheitert:
            return None
        worker = _LadeWorker(url, ziel, self)
        worker.fertig.connect(self._on_fertig)
        # Erst wegraeumen, wenn der Faden wirklich zu Ende ist
        worker.finished.connect(worker.deleteLater)
        self._laufend[schluessel] = worker
        worker.start()
        return None

    def _on_fertig(self, ziel: str, geklappt: bool) -> None:
        self._laufend.pop(ziel, None)
        if geklappt:
            self.loaded.emit(ziel)
        else:
            # In dieser Sitzung nicht immer wieder versuchen
            self._gescheitert.add(ziel)
