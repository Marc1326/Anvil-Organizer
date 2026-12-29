"""Mod-Handy einrichten: Windows-Python und PyQt6 laden, prüfen und entpacken.

Das Handy-Programm der Mod ist ein Python-Programm für Windows und läuft im selben
Proton wie das Spiel.  Alles liegt in ``<Anvil-Ordner>/handy``, nichts davon kommt in
den Spielordner oder in die Mod.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path

from anvil.core import phone_helper
from anvil.version import APP_VERSION

_WHEELS = "https://files.pythonhosted.org/packages/"
# (Adresse, Größe, SHA-256, Zielordner, Datei, an der man die fertige Fassung erkennt)
PARTS = (
    ("https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip", 11133606,
     "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3", "python", "python312.dll"),
    (_WHEELS + "f2/69/11404cfcb916bd7207805c21432ecab0401779361d48b67f28ae9337f70d/"
     "PyQt6-6.8.1-cp39-abi3-win_amd64.whl", 6723466,
     "70bad7b890a8f9e9e5fb9598c544b832d9d9d99a9519e0009cb29c1e15e96632", "pakete",
     "PyQt6-6.8.1.dist-info/METADATA"),
    (_WHEELS + "1a/f7/31f03a9f5e6c7cc23ceb2bd0d9c2df0518837f7af0e693e15b6e0881b8b0/"
     "PyQt6_Qt6-6.8.2-py3-none-win_amd64.whl", 71934164,
     "28e2bb641f05b01e498503c3ef01c8a919d6e0e96b50230301c0baac2b7d1433", "pakete",
     "PyQt6_Qt6-6.8.2.dist-info/METADATA"),
    (_WHEELS + "02/21/cc80e03f1052408c62c341e9fe9b81454c94184f4bd8a95d29d2ec86df92/"
     "pyqt6_sip-13.10.2-cp312-cp312-win_amd64.whl", 53519,
     "c7b34a495b92790c70eae690d9e816b53d3b625b45eeed6ae2c0fe24075a237e", "pakete",
     "pyqt6_sip-13.10.2.dist-info/METADATA"),
)
_PATHS_FILE = "python312._pth"   # sagt dem Python, wo die Pakete liegen
_DECLINED = "nicht-fragen"
_DECLINED_DIRECT = "direkt-nicht-fragen"


class Stopped(Exception):
    """Vom Nutzer abgebrochen."""


class BadDownload(Exception):
    """Prüfsumme stimmt nicht."""


def ready() -> bool:
    return downloaded() or phone_helper.direct_active()


def ask_direct() -> bool:
    """Das Handy könnte ohne Proton laufen, der Nutzer wurde aber noch nicht gefragt."""
    return not (phone_helper.direct_allowed() or (phone_helper.base_folder() / _DECLINED_DIRECT).exists()
                ) and phone_helper.direct_possible()


def allow_direct() -> None:
    phone_helper.allow_direct()
    for name in (_DECLINED, _DECLINED_DIRECT):
        (phone_helper.base_folder() / name).unlink(missing_ok=True)


def decline_direct() -> None:
    phone_helper.forbid_direct()
    phone_helper.base_folder().mkdir(parents=True, exist_ok=True)
    (phone_helper.base_folder() / _DECLINED_DIRECT).touch()


def downloaded() -> bool:
    where = phone_helper.base_folder()
    return all((where / target / proof).is_file() for *_, target, proof in PARTS)


def declined() -> bool:
    return (phone_helper.base_folder() / _DECLINED).exists()


def decline() -> None:
    where = phone_helper.base_folder()
    where.mkdir(parents=True, exist_ok=True)
    (where / _DECLINED).touch()


def _download(url: str, size: int, sha256: str, target: Path, tick: Callable[[int], None]) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": f"Anvil Organizer/{APP_VERSION}"})
    digest, got = hashlib.sha256(), 0
    with urllib.request.urlopen(request, timeout=10) as source, target.open("wb") as out:
        while chunk := source.read1(256 * 1024):
            got += len(chunk)
            if got > size:
                raise BadDownload(url)
            digest.update(chunk)
            out.write(chunk)
            tick(len(chunk))
    if digest.hexdigest() != sha256:
        raise BadDownload(url)


def install(progress: Callable[[int, int], None], stopped: Callable[[], bool]) -> None:
    """Lädt alles in einen Zwischenordner und tauscht erst am Ende."""
    where = phone_helper.base_folder()
    work = where / ".neu"
    total, done = sum(part[1] for part in PARTS), 0

    def tick(count: int) -> None:
        nonlocal done
        done += count
        progress(done, total)
        if stopped():
            raise Stopped

    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        for url, size, sha256, target, _proof in PARTS:
            archive = work / "laden.zip"
            _download(url, size, sha256, archive, tick)
            with zipfile.ZipFile(archive) as packed:
                for member in packed.infolist():
                    packed.extract(member, work / target)
                    tick(0)
        with (work / "python" / _PATHS_FILE).open("a", encoding="utf-8") as paths:
            paths.write("\r\n..\\pakete\r\n")
        for target in ("python", "pakete"):
            shutil.rmtree(where / target, ignore_errors=True)
            os.replace(work / target, where / target)
        phone_helper.refresh()
        (where / _DECLINED).unlink(missing_ok=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
