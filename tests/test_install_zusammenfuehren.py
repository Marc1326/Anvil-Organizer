"""„Zusammenführen“ mischt das Archiv in die vorhandene Mod."""

from pathlib import Path

import pytest

from anvil.core.mod_installer import ModInstaller
from anvil.core.mod_metadata import read_meta_ini, write_meta_ini


def test_zusammenfuehren_mischt_die_dateien_ein(tmp_path: Path):
    mods = tmp_path / ".mods"
    alt = mods / "NCA"
    (alt / "data").mkdir(parents=True)
    (alt / "data" / "alt.txt").write_text("alt")
    (alt / "data" / "beide.txt").write_text("alt")
    write_meta_ini(alt, {"modid": "10395", "version": "2.3.2", "category": "5"})
    temp = tmp_path / "tmp_entpackt"
    (temp / "data").mkdir(parents=True)
    (temp / "data" / "beide.txt").write_text("neu")
    (temp / "data" / "neu.txt").write_text("neu")

    ziel = ModInstaller(tmp_path, mods_path=mods).install_from_extracted(temp, "NCA")

    assert ziel == alt
    assert sorted(p.name for p in (alt / "data").iterdir()) == ["alt.txt", "beide.txt", "neu.txt"]
    assert (alt / "data" / "beide.txt").read_text() == "neu"
    assert not (alt / "tmp_entpackt").exists() and not temp.exists()
    meta = read_meta_ini(alt)
    assert (meta.get("modid"), meta.get("category")) == ("10395", "5")


def test_zusammenfuehren_behaelt_die_datei_der_mod(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        import zipfile
        from pathlib import Path
        import anvil._mainwindow.install as inst_mod
        from anvil.core.mod_list_io import write_global_modlist
        from anvil.core.mod_metadata import read_meta_ini, write_meta_ini

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        alt = inst / ".mods" / "NCA"
        (alt / "data").mkdir(parents=True)
        (alt / "data" / "alt.txt").write_text("alt")
        write_meta_ini(alt, {"modid": "10395", "fileid": "1", "newestFileId": "2",
                             "newestFileName": "b.zip", "lastUpdateCheck": "1800000000",
                             "category": "5"})
        write_global_modlist(profiles, ["NCA"])
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        inst_mod.QuickInstallDialog.exec = lambda self: 1
        inst_mod.QueryOverwriteDialog.exec = lambda self: 1
        inst_mod.QueryOverwriteDialog.action = lambda self: inst_mod.OverwriteAction.MERGE
        z = Path.home() / "NCA.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("NCA/data/neu.txt", "x")
            zf.writestr("NCA/meta.ini", "[General]\\ncategory = 99\\n")
        fenster._install_archives([z])
        meta = read_meta_ini(alt)
        ergebnis["dateien"] = sorted(p.name for p in (alt / "data").iterdir())
        ergebnis["meta"] = {k: meta.get(k, "") for k in
                            ("modid", "fileid", "newestFileId", "lastUpdateCheck",
                             "installationFile", "category")}
        # Jetzt eine Option mit eigener Nexus-Datei einmischen
        Path(str(z) + ".meta").write_text(
            "[General]\\nmodID = 10395\\nfileID = 5\\nversion = 1.0\\n")
        fenster._install_archives([z])
        ergebnis["nach_option"] = read_meta_ini(alt).get("fileid", "")
    """)
    assert ergebnis["dateien"] == ["alt.txt", "neu.txt"]
    # Eingemischt ist oft nur eine Option: die Mod bleibt bei Datei 1 und
    # wird neu geprueft; die meta.ini im Archiv ueberschreibt nichts
    assert ergebnis["meta"] == {"modid": "10395", "fileid": "1", "newestFileId": "",
                                "lastUpdateCheck": "", "installationFile": "NCA.zip",
                                "category": "5"}
    assert ergebnis["nach_option"] == "1"


def test_zusammenfuehren_ohne_nummer_und_von_fremder_seite(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        import zipfile
        from pathlib import Path
        import anvil._mainwindow.install as inst_mod
        from anvil.core.mod_list_io import write_global_modlist
        from anvil.core.mod_metadata import read_meta_ini, write_meta_ini

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        mods = inst / ".mods"
        for name, meta in (("NCA", {"modid": "10395", "installationFile": "NCA-Haupt.zip",
                                    "version": "1.0"}),
                           ("TWR", {"modid": "100", "fileid": "1"})):
            (mods / name / "data").mkdir(parents=True)
            write_meta_ini(mods / name, meta)
        write_global_modlist(profiles, ["NCA", "TWR"])
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        inst_mod.QuickInstallDialog.exec = lambda self: 1
        inst_mod.QueryOverwriteDialog.exec = lambda self: 1
        inst_mod.QueryOverwriteDialog.action = lambda self: inst_mod.OverwriteAction.MERGE

        def einmischen(name, meta):
            z = Path.home() / f"{name}.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr(f"{name}/data/neu.txt", "x")
            Path(str(z) + ".meta").write_text(meta)
            fenster._install_archives([z])
            m = read_meta_ini(mods / name)
            return {k: m.get(k, "") for k in ("modid", "fileid", "installationFile", "merged",
                                              "version")}

        # Option derselben Seite, die Mod kennt nur ihren Archivnamen
        ergebnis["nca"] = einmischen("NCA", "[General]\\nmodID = 10395\\nfileID = 5\\nversion = 2.0\\n")
        # Uebersetzung von einer anderen Seite
        ergebnis["twr"] = einmischen("TWR", "[General]\\nmodID = 200\\nfileID = 7\\nversion = 3.1\\n")
    """)
    assert ergebnis["nca"] == {"modid": "10395", "fileid": "",
                               "installationFile": "NCA-Haupt.zip", "merged": "true",
                               "version": "1.0"}
    assert ergebnis["twr"] == {"modid": "200", "fileid": "7",
                               "installationFile": "TWR.zip", "merged": "true",
                               "version": "3.1"}


@pytest.mark.parametrize("gemeldet, auftrag, aktuell", [
    ("2", "", True), ("", "NCA", True),
    ("", "Andere Mod", False),    # Auftrag einer anderen Mod derselben Seite
])
def test_neue_datei_eingemischt_gilt_als_aktuell(hauptfenster_prozess, gemeldet, auftrag,
                                                 aktuell):
    ergebnis = hauptfenster_prozess(f"""
        import zipfile
        from pathlib import Path
        import anvil._mainwindow.install as inst_mod
        from anvil.core.mod_list_io import write_global_modlist
        from anvil.core.mod_metadata import read_meta_ini, write_meta_ini

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        alt = inst / ".mods" / "NCA"
        (alt / "data").mkdir(parents=True)
        write_meta_ini(alt, {{"modid": "10395", "fileid": "1", "newestFileId": "{gemeldet}",
                             "version": "1.0", "lastUpdateCheck": "1800000000"}})
        write_global_modlist(profiles, ["NCA"])
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        if "{auftrag}":
            fenster._update_requests[(10395, 2)] = "{auftrag}"
        fenster._update_target_for = lambda archive: None   # Rueckfrage mit Nein beantwortet
        inst_mod.QuickInstallDialog.exec = lambda self: 1
        inst_mod.QueryOverwriteDialog.exec = lambda self: 1
        inst_mod.QueryOverwriteDialog.action = lambda self: inst_mod.OverwriteAction.MERGE
        z = Path.home() / "NCA.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("NCA/data/neu.txt", "x")
        Path(str(z) + ".meta").write_text("[General]\\nmodID = 10395\\nfileID = 2\\nversion = 2.0\\n")
        fenster._install_archives([z])
        m = read_meta_ini(alt)
        ergebnis["meta"] = {{k: m.get(k, "") for k in ("fileid", "version", "newestFileId")}}
        ergebnis["auftrag"] = list(map(list, fenster._update_requests))
    """)
    if aktuell:
        assert ergebnis["meta"] == {"fileid": "2", "version": "2.0", "newestFileId": ""}
        assert ergebnis["auftrag"] == []
    else:
        assert ergebnis["meta"] == {"fileid": "1", "version": "1.0", "newestFileId": ""}
        assert ergebnis["auftrag"] == [[10395, 2]]
