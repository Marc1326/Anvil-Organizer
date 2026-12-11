"""Frameworks stehen nie in der Mod-Liste (Marc 11.12.2026).

Früher machte ein offenes Schloss ein Framework zur gewöhnlichen Mod in der
Liste -- es tauchte dann in jedem Profil unter einem fremden Trenner auf.
Seit es die eigene Ablage gibt, wird es nur im Framework-Bereich bearbeitet;
das Schloss gilt nur noch dort.
"""

import re
from pathlib import Path

QUELLE = "\n".join(p.read_text(encoding="utf-8") for p in [Path("anvil/mainwindow.py"), *sorted(Path("anvil/_mainwindow").glob("*.py"))])


def test_alle_ladepfade_blenden_frameworks_aus() -> None:
    # Instanz laden, Liste neu laden, Liste nach Profilwechsel neu aufbauen
    treffer = re.findall(r"if not e\.is_direct_install\n", QUELLE)
    assert len(treffer) == 3, f"{len(treffer)} von 3 Ladepfaden blenden aus"
    assert "e.name in offen" not in QUELLE
    assert "_unlocked_framework_mods" not in QUELLE


def test_loeschen_entfernt_auch_den_framework_eintrag() -> None:
    # Sonst meldet Anvil das Framework weiter als installiert, obwohl der
    # Ordner weg ist -- die Mod war "geloescht" und doch noch da.
    start = QUELLE.index("fw_zuordnung = self._framework_mod_folders()")
    block = QUELLE[start:QUELLE.index("self._clear_install_meta(name)", start)]

    assert "framework_state.remove(" in block
    assert "remove_mod_globally(profiles_dir, name)" in block
    assert "shutil.rmtree(mod_path)" in block
    # Die Zuordnung muss VOR der Schleife stehen: nach dem ersten rmtree
    # liest sie Dateilisten, die es nicht mehr gibt.
    assert block.index("fw_zuordnung = ") < block.index("for name in names:")
