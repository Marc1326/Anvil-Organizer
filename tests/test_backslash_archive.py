"""Archive mit Windows-Pfaden (Marc 01.12.2026: REDGraph blieb grau).

Das ZIP von REDGraph traegt Eintraege wie ``red4ext\\plugins\\REDGraph\\
REDGraph.dll``. Python entpackt das unter Linux woertlich: eine Datei mit
Backslashes im Namen statt Ordnern. Anvil kopierte sie so in den Spielordner,
das Framework galt als nicht installiert und das Spiel haette es nie geladen.
"""

from __future__ import annotations

import zipfile

from anvil.core.mod_installer import ModInstaller


def _zip(pfad, eintraege):
    with zipfile.ZipFile(pfad, "w") as z:
        for name, inhalt in eintraege:
            info = zipfile.ZipInfo(name)
            info.create_system = 0  # MS-DOS/Windows, wie beim REDGraph-Archiv
            z.writestr(info, inhalt)
    return pfad


def test_windows_pfade_werden_zu_ordnern(tmp_path):
    archiv = _zip(tmp_path / "REDGraph.zip", [
        ("bin\\x64\\", ""),
        ("bin\\x64\\plugins\\cyber_engine_tweaks\\mods\\REDGraph\\init.lua", "init"),
        ("red4ext\\plugins\\", ""),
        ("red4ext\\plugins\\REDGraph\\REDGraph.dll", "dll"),
    ])
    inst = tmp_path / "inst"
    temp = ModInstaller(inst, mods_path=inst / ".mods").extract_to_temp(archiv)
    try:
        assert (temp / "red4ext/plugins/REDGraph/REDGraph.dll").read_text() == "dll"
        assert (temp / "bin/x64/plugins/cyber_engine_tweaks/mods/REDGraph/init.lua").read_text() == "init"
        assert not [p for p in temp.rglob("*") if "\\" in p.name]
    finally:
        import shutil
        shutil.rmtree(temp, ignore_errors=True)


def test_backslash_pfad_aus_dem_ordner_heraus_bleibt_draussen(tmp_path):
    archiv = _zip(tmp_path / "boese.zip", [
        ("..\\..\\boese.txt", "x"),
        ("gut\\datei.txt", "ok"),
        ("readme.txt", "r"),  # zwei Eintraege oben: nicht flachklopfen
    ])
    inst = tmp_path / "inst"
    temp = ModInstaller(inst, mods_path=inst / ".mods").extract_to_temp(archiv)
    try:
        assert (temp / "gut/datei.txt").read_text() == "ok"
        assert not (tmp_path / "boese.txt").exists()
        assert not [p for p in temp.rglob("*") if "\\" in p.name or p.name == "boese.txt"]
    finally:
        import shutil
        shutil.rmtree(temp, ignore_errors=True)
