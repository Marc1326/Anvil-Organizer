"""REDmod-Skripte gehören nicht in die Overlay-Schicht.

redMod.exe übersetzt unter Wine die scripts/-Ordner der REDmods falsch und
schreibt dann eine kaputte r6/cache/modded/final.redscripts -- danach fehlen
allen Skript-Mods Grundklassen wie ISerializable. Der Symlink-Weg benennt die
Ordner deshalb vor dem REDmod-Lauf kurz um. In der Overlay-Schicht geht das
nicht (Ordner aus einer unteren Schicht umbenennen: EXDEV), also bleiben sie
dort gleich draußen.
"""

from pathlib import Path

import pytest

from anvil.core.mod_list_io import write_active_mods, write_global_modlist
from anvil.core.overlay_deployer import OverlayDeployer
from tests.test_overlay_matches_symlink import (  # noqa: F401 -- Fixture
    _schreibe, _welt, ohne_umgebungspruefung, overlay_ziele,
)


@pytest.mark.parametrize("dateien", [
    # Muster A: die ganze Mod ist ein REDmod
    ["info.json", "tweaks/base/a.yaml", "scripts/core/systems/b.script"],
    # Muster B: liegt schon unter mods/
    ["mods/NCPDPPE/info.json", "mods/NCPDPPE/tweaks/base/a.yaml",
     "mods/NCPDPPE/scripts/core/systems/b.script"],
    # Muster C: REDmod im Unterordner
    ["NCPDPPE/info.json", "NCPDPPE/tweaks/base/a.yaml",
     "NCPDPPE/scripts/core/systems/b.script"],
])
def test_redmod_skripte_bleiben_draussen(
    tmp_path: Path, ohne_umgebungspruefung: None, dateien: list[str],
) -> None:
    instance, game, mods, profiles = _welt(tmp_path)
    for rel in dateien:
        _schreibe(mods / "NCPDPPE", rel)
    write_global_modlist(profiles, ["NCPDPPE"])
    write_active_mods(profiles / "Default", {"NCPDPPE"})

    overlay = OverlayDeployer(instance, game, redmod_path="mods")
    assert overlay.deploy().success
    ziele = overlay_ziele(overlay)

    assert any(z.endswith("tweaks/base/a.yaml") for z in ziele), ziele
    assert not any("/scripts/" in z for z in ziele), ziele


def test_andere_scripts_ordner_bleiben(tmp_path: Path, ohne_umgebungspruefung: None) -> None:
    """Nur mods/<Name>/scripts ist gemeint -- r6/scripts (redscript) nicht."""
    instance, game, mods, profiles = _welt(tmp_path)
    _schreibe(mods / "Redscript", "r6/scripts/Mod/a.reds")
    _schreibe(mods / "Tief", "mods/Name/archives/scripts/c.archive")
    write_global_modlist(profiles, ["Redscript", "Tief"])
    write_active_mods(profiles / "Default", {"Redscript", "Tief"})

    overlay = OverlayDeployer(instance, game, redmod_path="mods")
    assert overlay.deploy().success
    ziele = overlay_ziele(overlay)

    assert "r6/scripts/Mod/a.reds" in ziele, ziele
    assert "mods/Name/archives/scripts/c.archive" in ziele, ziele
