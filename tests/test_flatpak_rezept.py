"""Flatpak-Rezept, Bauablauf und Bauskript passen zusammen."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REZEPT = ROOT / "packaging/flatpak/com.github.Marc1326.AnvilOrganizer.yml"
# Python der KDE-Laufzeit (flatpak run --command=python3 org.kde.Platform//X --version)
PYTHON_DER_LAUFZEIT = {"6.11": "cp313"}


def _laufzeit() -> str:
    return re.search(r"^runtime-version: '([\d.]+)'$", REZEPT.read_text(), re.M).group(1)


def test_nur_ein_rezept() -> None:
    assert [p.name for p in (ROOT / "packaging/flatpak").glob("*.yml")] == [REZEPT.name]


def test_laufzeit_wird_noch_gepflegt() -> None:
    assert _laufzeit() in PYTHON_DER_LAUFZEIT


def test_bauablauf_und_bauskript_nehmen_dieselbe_laufzeit() -> None:
    version = _laufzeit()
    ablauf = (ROOT / ".github/workflows/flatpak.yml").read_text()
    assert f"flatpak-github-actions:kde-{version}\n" in ablauf
    skript = (ROOT / "build-flatpak.sh").read_text()
    assert f"org.kde.Platform//{version} org.kde.Sdk//{version}" in skript


def test_raeder_passen_zum_python_der_laufzeit() -> None:
    gebunden = set(re.findall(r"-(cp3\d+)-cp3\d+-", REZEPT.read_text()))
    assert gebunden <= {PYTHON_DER_LAUFZEIT[_laufzeit()]}, gebunden


# Was Anvil zur Laufzeit braucht und die KDE-Laufzeit nicht mitbringt.
# more_itertools fehlte bis 2.0.1 -- dann scheiterte schon ``import keyring``.
BENOETIGT = ("lz4", "pycparser", "cffi", "cryptography", "jeepney", "secretstorage",
             "jaraco.classes", "jaraco_functools", "jaraco_context", "more_itertools",
             "keyring", "shiboken6", "PySide6_Essentials", "PySide6-")


def test_alle_abhaengigkeiten_im_rezept() -> None:
    text = REZEPT.read_text()
    fehlt = [n for n in BENOETIGT if f"/{n}" not in text]
    assert fehlt == [], fehlt
