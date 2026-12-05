"""Zwischenordner zum Entpacken: im Anvil-Ordner auf der Platte.

Das System-/tmp liegt oft im Arbeitsspeicher; im Flatpak ist es sogar ein
Teil von /run/user, den sich der ganze Desktop teilt. Ein grosses Archiv
fuellt es dort und laesst alles Folgende scheitern.
"""

from __future__ import annotations

import functools
import shutil
import tempfile
from pathlib import Path

from anvil.core.base_dir import resolve_base_dir


# Nur Ordner mit diesem Anfang gehoeren Anvil. Der Basisordner ist frei
# waehlbar (auch das Home) -- Fremdes darin wird nie geloescht.
PREFIX = "anvil_"
RELATIVE = Path("cache") / "entpacken"


def temp_root() -> Path | None:
    """``<Anvil-Ordner>/cache/entpacken`` -- None, wenn er nicht nutzbar ist."""
    try:
        base = resolve_base_dir()
        # Ein weggefallener Basisordner (Wechsellaufwerk) wird nicht neu angelegt
        if not base.is_dir():
            return None
        root = base / RELATIVE
        root.mkdir(parents=True, exist_ok=True)
        if root.is_symlink() or not root.is_dir():
            return None
        return root
    except OSError:
        return None


# Zwischenordner, die ein Hintergrund-Thread gerade benutzt: das Aufraeumen
# nach einer Installation laesst sie liegen
_BELEGT: set[Path] = set()


def hold(path: Path) -> None:
    _BELEGT.add(path)


def release(path: Path) -> None:
    _BELEGT.discard(path)


def make_temp_dir(prefix: str) -> Path:
    """Neuer Zwischenordner; ohne Anvil-Ordner im Systemordner."""
    if not prefix.startswith(PREFIX):
        raise ValueError(f"prefix must start with {PREFIX!r}: {prefix!r}")
    return Path(tempfile.mkdtemp(prefix=prefix, dir=temp_root()))


def temp_entries() -> set[Path]:
    """Die Zwischenordner von Anvil, die gerade da sind."""
    root = temp_root()
    if root is None:
        return set()
    try:
        return {p for p in root.iterdir()
                if p.name.startswith(PREFIX) and p.is_dir() and not p.is_symlink()
                and p not in _BELEGT}
    except OSError:
        return set()


def remove_entries(entries) -> None:
    for p in entries:
        if p.name.startswith(PREFIX) and p.is_dir() and not p.is_symlink():
            shutil.rmtree(p, ignore_errors=True)


def cleans_up_on_error(func):
    """Was *func* hier anlegt, verschwindet wieder, wenn sie mit einer Ausnahme endet."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        vorher = temp_entries()
        try:
            return func(*args, **kwargs)
        except BaseException:
            remove_entries(temp_entries() - vorher)
            raise
    return wrapper


def clean_temp_root() -> None:
    """Reste eines abgebrochenen Laufs -- nur aufrufen, solange sonst nichts entpackt."""
    remove_entries(temp_entries())
