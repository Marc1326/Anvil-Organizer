"""Mod-Fenster: einmal durch den Mod-Ordner, alle Reiter nutzen dieselbe Liste."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
TEXT_EXTENSIONS = (".txt", ".md")


@dataclass
class ModFiles:
    root: str
    files: list[tuple[str, int, float]] = field(default_factory=list)  # (Pfad ab root, Größe, geändert)

    @property
    def size(self) -> int:
        return sum(f[1] for f in self.files)

    def _mit(self, endungen) -> list[str]:
        return [f[0] for f in self.files if f[0].lower().endswith(endungen)]

    @property
    def texts(self) -> list[str]:
        # Was oben im Ordner liegt, ist meist die Anleitung
        return sorted(self._mit(TEXT_EXTENSIONS), key=lambda p: (p.count("/"), p.lower()))

    @property
    def inis(self) -> list[str]:
        return sorted(self._mit((".ini",)), key=str.lower)

    @property
    def images(self) -> list[str]:
        # „archive“ enthält Spieldateien, keine Bilder zum Ansehen
        return [p for p in self._mit(IMAGE_EXTENSIONS)
                if "archive" not in p.lower().split("/")[:-1]]


def scan_mod(root: str) -> ModFiles:
    ergebnis = ModFiles(root)
    if not root or not os.path.isdir(root):
        return ergebnis
    for ordner, dirs, files in os.walk(root):
        dirs.sort(key=str.lower)
        for name in sorted(files, key=str.lower):
            pfad = os.path.join(ordner, name)
            try:
                st = os.stat(pfad)
            except OSError:
                continue
            ergebnis.files.append((os.path.relpath(pfad, root).replace(os.sep, "/"), st.st_size, st.st_mtime))
    return ergebnis


def format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.0f} KB"
    if size < 1024 ** 3:
        return f"{size / 1024 ** 2:.1f} MB"
    return f"{size / 1024 ** 3:.1f} GB"


def format_date(ts: float) -> str:
    from PySide6.QtCore import QDateTime, QLocale
    from anvil.core.translator import Translator
    lang = QLocale(Translator.instance().current_language)
    muster = lang.dateFormat(QLocale.FormatType.ShortFormat)
    if "yyyy" not in muster:
        muster = muster.replace("yy", "yyyy")
    return lang.toString(QDateTime.fromSecsSinceEpoch(int(ts)).date(), muster)
