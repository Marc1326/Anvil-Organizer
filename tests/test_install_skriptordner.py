"""Pakete, die nur einen Ordner ``scripts`` (oder tweaks/input/config) haben.

Cyberpunk legt solche Ordner ueber eine Regel unter ``r6/`` ab. Zog der
Installer den einzigen Ordner eine Ebene hoch, fehlte genau dieser Name --
die Skripte landeten im Spielhauptverzeichnis und wurden nie geladen.
"""

import shutil
import zipfile
from pathlib import Path

import pytest

from anvil.core.mod_installer import ModInstaller


def _zip(pfad: Path, dateien: list[str]) -> Path:
    with zipfile.ZipFile(pfad, "w") as z:
        for name in dateien:
            z.writestr(name, "x")
    return pfad


@pytest.mark.parametrize("ordner", ["scripts", "tweaks", "input", "config"])
def test_einziger_skriptordner_bleibt(tmp_path: Path, ordner: str) -> None:
    (tmp_path / ".mods").mkdir()
    archiv = _zip(tmp_path / "paket.zip", [f"{ordner}/MeineMod/config.reds"])

    ziel = ModInstaller(tmp_path).install_from_archive(archiv, "Paket")

    assert ziel is not None
    assert (ziel / ordner / "MeineMod" / "config.reds").is_file()


def test_auch_beim_entpacken_fuer_den_dialog(tmp_path: Path) -> None:
    # Der Installationsdialog und die Frameworks entpacken ueber extract_to_temp
    archiv = _zip(tmp_path / "paket.zip", ["scripts/MeineMod/config.reds"])

    tmp = ModInstaller(tmp_path).extract_to_temp(archiv)

    assert tmp is not None
    try:
        assert (tmp / "scripts" / "MeineMod" / "config.reds").is_file()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_huelle_mit_modnamen_wird_weiter_entfernt(tmp_path: Path) -> None:
    (tmp_path / ".mods").mkdir()
    archiv = _zip(tmp_path / "paket.zip", ["Meine Mod/scripts/MeineMod/a.reds"])

    ziel = ModInstaller(tmp_path).install_from_archive(archiv, "Paket")

    assert ziel is not None
    assert (ziel / "scripts" / "MeineMod" / "a.reds").is_file()
