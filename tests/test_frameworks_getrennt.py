"""Frameworks getrennt von der Mod-Liste (Marc 11.12.2026).

Eigene Ablage (.frameworks/) und eigene Liste (frameworks.txt) für alle Profile.
Frameworks kommen nur beim Spielstart ins Spiel und tauchen nie in der Mod-Liste auf.
"""

from __future__ import annotations

from tests.test_default_kopplung import _INSTANZ


def test_framework_abfrage_stuerzt_nicht_ab(hauptfenster_prozess):
    # Rechtsklick Framework -> "Frameworks bei Nexus abfragen" brach mit
    # AttributeError '_batch_query_active' ab, solange keine Mod-Abfrage lief.
    ergebnis = hauptfenster_prozess(_INSTANZ + """
fenster._nexus_api.has_api_key = lambda: True
try:
    fenster._query_framework_nexus()
    ergebnis["fehler"] = ""
except Exception as exc:
    ergebnis["fehler"] = type(exc).__name__ + ": " + str(exc)
""")
    assert ergebnis["fehler"] == ""


# ── Ablage und Liste ───────────────────────────────────────────────────

import os
import time
from anvil.core._mod_deployer import originals
from pathlib import Path

from anvil.core import framework_store
from anvil.core.mod_deployer import ModDeployer
from anvil.core.mod_list_io import write_active_mods, write_global_modlist
from anvil.core.overlay_staging import OverlayStage


def _instanz(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    inst = tmp_path / "Instance"
    spiel = tmp_path / "Game"
    mods = inst / ".mods"
    profiles = inst / ".profiles"
    (profiles / "Default").mkdir(parents=True)
    mods.mkdir()
    spiel.mkdir()
    return inst, spiel, mods, profiles


def _datei(wurzel: Path, rel: str, inhalt: str) -> None:
    ziel = wurzel / rel
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(inhalt, encoding="utf-8")


def _framework(inst: Path, name: str, dateien: dict[str, str]) -> Path:
    ordner = framework_store.folder_for(inst, name)
    for rel, inhalt in dateien.items():
        _datei(ordner, rel, inhalt)
    return ordner


def test_liste_lesen_schreiben_und_reihenfolge(tmp_path: Path) -> None:
    inst, *_ = _instanz(tmp_path)
    _framework(inst, "RED4ext", {"red4ext/RED4ext.dll": "r"})
    _framework(inst, "ArchiveXL", {"red4ext/plugins/ArchiveXL/ArchiveXL.dll": "a"})
    _framework(inst, "TweakXL", {"red4ext/plugins/TweakXL/TweakXL.dll": "t"})
    framework_store.write_list(inst, [("ArchiveXL", True), ("RED4ext", True), ("TweakXL", False)])
    assert framework_store.read_list(inst) == [
        ("ArchiveXL", True), ("RED4ext", True), ("TweakXL", False)]
    # oben = höchste Priorität -> kommt zuletzt; aus = gar nicht
    namen = [n for n, _ in framework_store.deploy_dirs(inst, ["RED4ext", "ArchiveXL", "TweakXL"])]
    assert namen == ["RED4ext", "ArchiveXL"]
    framework_store.set_enabled(inst, "TweakXL", True)
    framework_store.forget(inst, "RED4ext")
    # Nicht gelistet, aber in der Ablage: kommt unten (= zuerst) mit
    namen = [n for n, _ in framework_store.deploy_dirs(inst, ["RED4ext", "ArchiveXL", "TweakXL"])]
    assert namen == ["RED4ext", "TweakXL", "ArchiveXL"]
    assert framework_store.safe_name("A/B:C") == "A_B_C"


def test_symlink_weg_kopiert_frameworks_zuerst_und_mods_gewinnen(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "CET", {
        "bin/x64/version.dll": "cet",
        "bin/x64/plugins/cyber_engine_tweaks/scripts/a.lua": "fw",
    })
    _datei(mods / "Patch", "bin/x64/plugins/cyber_engine_tweaks/scripts/a.lua", "mod")
    write_global_modlist(profiles, ["Patch"])
    write_active_mods(profiles / "Default", {"Patch"})

    deployer = ModDeployer(inst, spiel, data_path="")
    deployer.set_frameworks([("CET", fw)])
    ergebnis = deployer.deploy()
    assert ergebnis.success, ergebnis.errors

    dll = spiel / "bin/x64/version.dll"
    assert dll.is_file() and not dll.is_symlink()          # kopiert, nicht verlinkt
    assert (spiel / "bin/x64/plugins/cyber_engine_tweaks/scripts/a.lua").read_text() == "mod"
    # Aufräumen: Framework wieder weg, Ablage unberührt
    deployer.purge()
    assert not dll.exists()
    assert (fw / "bin/x64/version.dll").read_text() == "cet"


def test_symlink_weg_ohne_mods_rollt_frameworks_trotzdem_aus(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "RED4ext", {"red4ext/RED4ext.dll": "r"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("RED4ext", fw)])
    assert deployer.deploy().success
    assert (spiel / "red4ext/RED4ext.dll").read_text() == "r"


def test_overlay_schicht_bekommt_frameworks_zuerst(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "CET", {
        "bin/x64/version.dll": "cet",
        "bin/x64/plugins/cyber_engine_tweaks/scripts/a.lua": "fw",
    })
    _datei(mods / "Patch", "bin/x64/plugins/cyber_engine_tweaks/scripts/a.lua", "mod")
    write_global_modlist(profiles, ["Patch"])
    write_active_mods(profiles / "Default", {"Patch"})

    stage = OverlayStage(mods, profiles, game_path=spiel)
    stage.set_frameworks([("CET", fw)])
    ergebnis = stage.build(tmp_path / "stage")
    assert ergebnis.success, ergebnis.errors
    main = tmp_path / "stage" / "main"
    assert (main / "bin/x64/version.dll").read_text() == "cet"
    assert (main / "bin/x64/plugins/cyber_engine_tweaks/scripts/a.lua").read_text() == "mod"


def test_frameworks_werden_nie_ins_archiv_gepackt(tmp_path: Path) -> None:
    # Skyrim/Fallout mit BSArch: der Packer kennt nur .mods/ -- Address
    # Library und SKSE-Skripte müssen lose ins Spiel
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "SKSE", {
        "skse64_loader.exe": "l",
        "Data/SKSE/Plugins/versionlib-1-6-1170-0.bin": "v",
        "Data/Scripts/Actor.pex": "p",
    })
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel, data_path="Data", needs_ba2_packing=True)
    deployer.set_frameworks([("SKSE", fw)])
    assert deployer.deploy().success
    assert (spiel / "Data/SKSE/Plugins/versionlib-1-6-1170-0.bin").read_text() == "v"
    assert (spiel / "Data/Scripts/Actor.pex").read_text() == "p"

    stage = OverlayStage(mods, profiles, game_path=spiel, data_path="Data",
                         needs_ba2_packing=True)
    stage.set_frameworks([("SKSE", fw)])
    assert stage.build(tmp_path / "stage").success
    assert (tmp_path / "stage/main/Data/Scripts/Actor.pex").read_text() == "p"


def test_ueberdeckte_spieldatei_kommt_nach_dem_spiel_zurueck(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "bin/x64/winmm.dll", "ORIGINAL")
    eins = _framework(inst, "Eins", {"bin/x64/winmm.dll": "eins"})
    zwei = _framework(inst, "Zwei", {"bin/x64/winmm.dll": "zwei"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    # Zwei Frameworks auf derselben Datei: das stärkere gewinnt, das
    # Original überlebt beide
    deployer.set_frameworks([("Eins", eins), ("Zwei", zwei)])
    assert deployer.deploy().success
    assert (spiel / "bin/x64/winmm.dll").read_text() == "zwei"
    # Der alte Abgleich zurück in die Quelle läuft für die Ablage nicht
    assert (eins / "bin/x64/winmm.dll").read_text() == "eins"
    deployer.purge()
    assert (spiel / "bin/x64/winmm.dll").read_text() == "ORIGINAL"
    assert not (spiel / "bin/x64/winmm.dll.anvil_backup").exists()


# ── Umzug ──────────────────────────────────────────────────────────────

from anvil.core import framework_migration, framework_state
from anvil.core.mod_list_io import read_active_mods, read_global_modlist
from anvil.plugins.framework_mod import FrameworkMod


class _Spiel:
    """Kleines Plugin: RED4ext + ArchiveXL in .mods, AudioXL nur im Spielordner."""

    GameDirectInstallMods = ["RED4ext", "ArchiveXL"]

    def __init__(self, managed: dict[str, list[str]]):
        self._managed = managed

    def managed_framework_mods(self):
        return self._managed

    def all_framework_mods(self):
        return [
            FrameworkMod("RED4ext", ["red4ext/RED4ext.dll"], "", "", ["red4ext/RED4ext.dll"]),
            FrameworkMod("ArchiveXL", ["red4ext/plugins/ArchiveXL/"], "", "",
                         ["red4ext/plugins/ArchiveXL/ArchiveXL.dll"]),
            FrameworkMod("AudioXL", ["red4ext/plugins/AudioXL/AudioXL.dll"], "", "",
                         ["red4ext/plugins/AudioXL/AudioXL.dll", "r6/scripts/AudioXL"]),
            FrameworkMod("Fremd", ["x.dll"], "", "", ["fremd/x.dll"]),
        ]


def _umzug_welt(tmp_path: Path):
    inst, spiel, mods, profiles = _instanz(tmp_path)
    (profiles / "ebb").mkdir()
    _datei(mods / "RED4ext", "red4ext/RED4ext.dll", "r1")
    _datei(mods / "RED4ext", "meta.ini", "[General]\nversion=1.31\n")
    _datei(mods / "ArchiveXL", "red4ext/plugins/ArchiveXL/ArchiveXL.dll", "a-alt")
    _datei(mods / "Hose", "archive/pc/mod/hose.archive", "h")
    write_global_modlist(profiles, ["Hose", "ArchiveXL", "RED4ext"])
    write_active_mods(profiles / "Default", {"Hose", "ArchiveXL"})
    write_active_mods(profiles / "ebb", {"RED4ext", "Hose"})
    # Dauerhafte Kopien im Spielordner (RED4ext gleich, ArchiveXL per Update neuer)
    _datei(spiel, "red4ext/RED4ext.dll", "r1")
    _datei(spiel, "red4ext/plugins/ArchiveXL/ArchiveXL.dll", "a-neu")
    alt = (mods / "ArchiveXL/red4ext/plugins/ArchiveXL/ArchiveXL.dll")
    os.utime(alt, (1_000_000, 1_000_000))
    # Nur im Spielordner, von Anvil installiert
    _datei(spiel, "red4ext/plugins/AudioXL/AudioXL.dll", "ax")
    _datei(spiel, "red4ext/plugins/AudioXL/AudioXL.ini", "eigene Einstellung")
    _datei(spiel, "r6/scripts/AudioXL/a.reds", "s")
    # Von Hand kopiert (kein Zustand): bleibt liegen
    _datei(spiel, "fremd/x.dll", "f")
    framework_state.set_entry(inst, "AudioXL", locked=True, active=True, version="1.0")
    framework_state.set_entry(inst, "ArchiveXL", locked=True, active=False)
    # Echte Spieldatei, die bleiben muss
    _datei(spiel, "bin/x64/Cyberpunk2077.exe", "MZ")
    plugin = _Spiel({"red4ext": ["RED4ext"], "archivexl": ["ArchiveXL"]})
    return inst, spiel, mods, profiles, plugin


def test_umzug_holt_alles_in_die_ablage(tmp_path: Path) -> None:
    inst, spiel, mods, profiles, plugin = _umzug_welt(tmp_path)
    ergebnis = framework_migration.migrate(
        inst, plugin, mods_dir=mods, profiles_dir=profiles,
        backups_dir=inst / ".backups", game=spiel)
    assert ergebnis.error == ""
    assert sorted(ergebnis.moved) == ["ArchiveXL", "AudioXL", "RED4ext"]

    ablage = framework_store.store_dir(inst)
    assert (ablage / "RED4ext/red4ext/RED4ext.dll").read_text() == "r1"
    assert not (ablage / "RED4ext/meta.ini").exists()
    # Das Update aus dem Spielordner gewinnt
    assert (ablage / "ArchiveXL/red4ext/plugins/ArchiveXL/ArchiveXL.dll").read_text() == "a-neu"
    assert (ablage / "AudioXL/r6/scripts/AudioXL/a.reds").read_text() == "s"
    # Aus allen Listen raus, Mod-Ordner weg, normale Mod bleibt
    assert read_global_modlist(profiles) == ["Hose"]
    assert read_active_mods(profiles / "ebb") == {"Hose"}
    assert not (mods / "RED4ext").exists() and not (mods / "ArchiveXL").exists()
    assert (mods / "Hose").is_dir()
    # Eigene Liste, Schalter übernommen
    assert dict(framework_store.read_list(inst)) == {
        "RED4ext": True, "ArchiveXL": False, "AudioXL": True}
    # Spielordner sauber -- bis auf Spiel, fremde und eigene Dateien
    assert not (spiel / "red4ext/RED4ext.dll").exists()
    assert not (spiel / "red4ext/plugins/ArchiveXL").exists()
    assert not (spiel / "r6").exists()
    assert (spiel / "red4ext/plugins/AudioXL/AudioXL.ini").read_text() == "eigene Einstellung"
    assert (spiel / "fremd/x.dll").is_file()
    assert (spiel / "bin/x64/Cyberpunk2077.exe").is_file()
    # Sicherung enthält Listen, Mod-Ordner und gelöschte Spieldateien
    assert (ergebnis.backup / "profiles/modlist.txt").is_file()
    assert (ergebnis.backup / "mods/RED4ext/red4ext/RED4ext.dll").is_file()
    assert (ergebnis.backup / "game/red4ext/RED4ext.dll").is_file()
    # Die Version aus der meta.ini geht nicht verloren
    assert framework_state.get(inst, "RED4ext")["version"] == "1.31"
    # Ein zweiter Lauf findet nichts mehr
    assert framework_migration.migrate(
        inst, plugin, mods_dir=mods, profiles_dir=profiles,
        backups_dir=inst / ".backups", game=spiel).moved == []

    # Später taucht wieder ein alter Mod-Ordner auf (z. B. aus einer Sicherung):
    # die Ablage gilt, der Ordner kommt weg -- gesichert
    _datei(mods / "RED4ext", "red4ext/RED4ext.dll", "r0")
    write_global_modlist(profiles, ["Hose", "RED4ext"])
    zweiter = framework_migration.migrate(
        inst, plugin, mods_dir=mods, profiles_dir=profiles,
        backups_dir=inst / ".backups", game=spiel)
    assert zweiter.error == "" and zweiter.moved == []
    assert zweiter.mod_folders == ["RED4ext"]
    assert not (mods / "RED4ext").exists()
    assert read_global_modlist(profiles) == ["Hose"]
    assert (ablage / "RED4ext/red4ext/RED4ext.dll").read_text() == "r1"
    assert (zweiter.backup / "mods/RED4ext/red4ext/RED4ext.dll").read_text() == "r0"


def test_umzug_bei_fehler_bleibt_alles_wie_es_war(tmp_path: Path, monkeypatch) -> None:
    inst, spiel, mods, profiles, plugin = _umzug_welt(tmp_path)
    vorher = read_global_modlist(profiles)

    def kaputt(*_a, **_k):
        raise OSError("Platte voll")

    monkeypatch.setattr(framework_migration, "_baue_aus_spiel", kaputt)
    ergebnis = framework_migration.migrate(
        inst, plugin, mods_dir=mods, profiles_dir=profiles,
        backups_dir=inst / ".backups", game=spiel)
    assert "Platte voll" in ergebnis.error
    assert ergebnis.moved == []
    assert read_global_modlist(profiles) == vorher
    assert (mods / "RED4ext").is_dir() and (mods / "ArchiveXL").is_dir()
    assert (spiel / "red4ext/RED4ext.dll").is_file()
    ablage = framework_store.store_dir(inst)
    assert not ablage.exists() or not any(ablage.iterdir())
    assert framework_store.read_list(inst) == []


def test_sicherung_nimmt_framework_liste_mit(tmp_path):
    from anvil.core import backup_io
    inst = tmp_path / "inst"
    profiles = inst / ".profiles"
    mods = inst / ".mods"
    (profiles / "Default").mkdir(parents=True)
    mods.mkdir()
    liste = profiles / framework_store.LIST_NAME
    liste.write_text(framework_store.format_list([("CET", True), ("RED4ext", False)]))
    zip_pfad = tmp_path / "sicherung.zip"
    backup_io.create_backup_zip(zip_pfad, inst, profiles, mods)

    # Danach umgeschaltet und ein neues Framework dazu
    liste.write_text(framework_store.format_list(
        [("CET", False), ("RED4ext", True), ("Codeware", True)]))
    backup_io.restore_backup_zip(zip_pfad, inst, profiles, mods,
                                 frameworks=["CET", "RED4ext", "Codeware"])
    assert framework_store.parse_list(liste.read_text()) == [
        ("CET", True), ("RED4ext", False), ("Codeware", True)]


def test_alte_sicherung_an_aus_aus_dem_zustand(tmp_path):
    import json
    import zipfile
    from anvil.core import backup_io
    inst = tmp_path / "inst"
    profiles = inst / ".profiles"
    mods = inst / ".mods"
    (profiles / "Default").mkdir(parents=True)
    mods.mkdir()
    zip_pfad = tmp_path / "alt.zip"
    with zipfile.ZipFile(zip_pfad, "w") as zf:
        zf.writestr("anvil-backup.json", json.dumps({"version": 3}))
        zf.writestr("profiles/framework_state.json",
                    json.dumps({"CET": {"locked": True, "active": False}}))
    liste = profiles / framework_store.LIST_NAME
    liste.write_text(framework_store.format_list([("CET", True)]))
    backup_io.restore_backup_zip(zip_pfad, inst, profiles, mods, frameworks=["CET"])
    assert framework_store.parse_list(liste.read_text()) == [("CET", False)]


# ── Nachbesserungen nach der Prüfung ───────────────────────────────────

class _Rdr:
    """LML mit leerem lml/-Ordner, dazu von Hand kopierte Frameworks."""

    GameDirectInstallMods: list[str] = []
    GameLMLPath = "lml"

    def managed_framework_mods(self):
        return {}

    def all_framework_mods(self):
        return [
            FrameworkMod("LML", ["vfs.asi"], "", "", ["vfs.asi", "lml"]),
            FrameworkMod("Hand", ["hand.dll"], "", "", ["hand.dll"]),
            FrameworkMod("Leer", ["leer/"], "", "", ["leer"]),
        ]


def test_umzug_nur_was_anvil_installiert_hat_und_keine_mod_ordner(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    write_global_modlist(profiles, [])
    _datei(spiel, "vfs.asi", "v")
    _datei(spiel, "lml/EineMod/install.xml", "x")     # eine LML-Mod, kein Framework
    _datei(spiel, "hand.dll", "h")
    (spiel / "leer").mkdir()
    framework_state.set_entry(inst, "LML", locked=True, active=True, version="")
    # Entsperrt und von der alten Nexus-Abfrage mit Version versehen --
    # kein Zeichen für eine Installation über Anvil
    framework_state.set_entry(inst, "Hand", locked=False, version="2.0")
    framework_state.set_entry(inst, "Leer", locked=True, active=True, version="1")
    ergebnis = framework_migration.migrate(
        inst, _Rdr(), mods_dir=mods, profiles_dir=profiles,
        backups_dir=inst / ".backups", game=spiel)
    assert ergebnis.error == ""
    # Ein Framework ohne Dateien bricht den Umzug nicht ab
    assert ergebnis.moved == ["LML"]
    ablage = framework_store.folder_for(inst, "LML")
    assert (ablage / "vfs.asi").is_file() and not (ablage / "lml").exists()
    assert (spiel / "lml/EineMod/install.xml").is_file()
    assert (spiel / "hand.dll").is_file()
    assert not framework_store.is_stored(inst, "Leer")
    # Nur leere Ordner: steht gar nicht erst im Plan, also keine neue
    # Sicherung bei jedem Laden
    assert "Leer" not in framework_migration.plan(inst, _Rdr(), mods, spiel).aus_spiel
    assert framework_migration.migrate(
        inst, _Rdr(), mods_dir=mods, profiles_dir=profiles,
        backups_dir=inst / ".backups", game=spiel).backup is None


def test_umzug_folgt_keinem_link_im_spielordner(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    write_global_modlist(profiles, ["Fremd"])
    _datei(mods / "Fremd", "datei.txt", "gehört der Mod")
    _datei(spiel, "red4ext/plugins/AudioXL/AudioXL.dll", "ax")
    # Verwaister Link aus einem verlorenen Deploy, mitten im Framework-Ordner
    (spiel / "r6/scripts").mkdir(parents=True)
    (spiel / "r6/scripts/AudioXL").symlink_to(mods / "Fremd")
    framework_state.set_entry(inst, "AudioXL", locked=True, active=True, version="1")
    plugin = _Spiel({})
    ergebnis = framework_migration.migrate(
        inst, plugin, mods_dir=mods, profiles_dir=profiles,
        backups_dir=inst / ".backups", game=spiel)
    assert ergebnis.error == "" and ergebnis.moved == ["AudioXL"]
    assert (mods / "Fremd/datei.txt").read_text() == "gehört der Mod"
    assert not (framework_store.folder_for(inst, "AudioXL") / "r6").exists()


def test_umzug_ohne_spielordner_laesst_das_spiel_aus(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    write_global_modlist(profiles, [])
    framework_state.set_entry(inst, "AudioXL", locked=True, active=True, version="1")
    weg = tmp_path / "nicht_eingehaengt"
    vorhaben = framework_migration.plan(inst, _Spiel({}), mods, weg)
    assert not vorhaben.aus_spiel


def test_leere_framework_ordner_kommen_ins_spiel(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "LML", {"vfs.asi": "v"})
    (fw / "lml").mkdir()
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("LML", fw)])
    assert deployer.deploy().success
    assert (spiel / "lml").is_dir()
    deployer.purge()
    assert not (spiel / "lml").exists() and not (spiel / "vfs.asi").exists()

    stage = OverlayStage(mods, profiles, game_path=spiel)
    stage.set_frameworks([("LML", fw)])
    assert stage.build(tmp_path / "stage").success
    assert (tmp_path / "stage/main/lml").is_dir()


def test_installieren_in_die_ablage_tauscht_die_alte_fassung_ganz(tmp_path: Path) -> None:
    from anvil.core.mod_installer import ModInstaller
    inst, spiel, mods, profiles = _instanz(tmp_path)
    alt = _framework(inst, "ArchiveXL", {"red4ext/plugins/ArchiveXL/Alt.reds": "alt"})
    temp = tmp_path / "entpackt"
    _datei(temp, "red4ext/plugins/ArchiveXL/ArchiveXL.dll", "neu")
    fw = FrameworkMod("ArchiveXL", ["red4ext/plugins/ArchiveXL/"], "", "",
                      ["red4ext/plugins/ArchiveXL/ArchiveXL.dll"])
    ergebnis = ModInstaller(inst).install_framework(
        temp, fw, spiel, store_root=framework_store.store_dir(inst))
    assert ergebnis is not None and Path(ergebnis["root"]) == alt
    assert (alt / "red4ext/plugins/ArchiveXL/ArchiveXL.dll").read_text() == "neu"
    assert not (alt / "red4ext/plugins/ArchiveXL/Alt.reds").exists()
    assert not list(alt.parent.glob("*.anvil_*"))
    assert not any(spiel.iterdir())                       # Spielordner unberührt
    assert framework_store.read_list(inst) == [("ArchiveXL", True)]
    # An/aus steht in der Liste, nicht im Zustand
    assert "active" not in framework_state.load(inst)["ArchiveXL"]


def test_bg3_weg_installiert_weiter_aktiv(tmp_path: Path) -> None:
    from anvil.core.mod_installer import ModInstaller
    inst, spiel, mods, profiles = _instanz(tmp_path)
    temp = tmp_path / "entpackt"
    _datei(temp, "bin/NativeMods/x.dll", "x")
    fw = FrameworkMod("Native", ["bin/NativeMods/"], "", "", ["bin/NativeMods/x.dll"])
    ModInstaller(inst).install_framework(temp, fw, spiel)
    assert (spiel / "bin/NativeMods/x.dll").is_file()
    assert framework_state.load(inst)["Native"]["active"] is True
    assert framework_store.read_list(inst) == []


def test_umzug_wartet_bei_laufendem_spiel_manifest_oder_mount(tmp_path: Path, monkeypatch) -> None:
    from types import SimpleNamespace
    from unittest import mock
    from anvil._mainwindow.frameworks import _FrameworksMixin
    from anvil.core import overlay_mount
    inst, spiel, mods, profiles, plugin = _umzug_welt(tmp_path)
    paths = SimpleNamespace(mods=mods, profiles=profiles, backups=inst / ".backups")

    def fenster(laeuft=False):
        return SimpleNamespace(
            _game_running=laeuft,
            _game_panel=SimpleNamespace(is_game_running=lambda: False),
            _log_panel=mock.Mock(), _mod_index=None, _group_manager=None,
            _current_profile_path=profiles / "Default")

    monkeypatch.setattr(overlay_mount, "is_mounted", lambda game: False)
    _FrameworksMixin._fw_migrate(fenster(laeuft=True), inst, paths, plugin, str(spiel))
    assert not framework_store.store_dir(inst).exists()
    (inst / ".deploy_manifest.json").write_text("{}")
    f = fenster()
    _FrameworksMixin._fw_migrate(f, inst, paths, plugin, str(spiel))
    assert not framework_store.store_dir(inst).exists()
    f._log_panel.add_log.assert_called_once()          # einmal sagen, warum
    (inst / ".deploy_manifest.json").unlink()
    monkeypatch.setattr(overlay_mount, "is_mounted", lambda game: True)
    _FrameworksMixin._fw_migrate(fenster(), inst, paths, plugin, str(spiel))
    assert not framework_store.store_dir(inst).exists()
    monkeypatch.setattr(overlay_mount, "is_mounted", lambda game: False)
    # Spielpfad eingetragen, Laufwerk aber nicht da: das Hauptfenster gibt None
    _FrameworksMixin._fw_migrate(fenster(), inst, paths, plugin, None, configured=True)
    assert not framework_store.store_dir(inst).exists()
    _FrameworksMixin._fw_migrate(fenster(), inst, paths, plugin, str(spiel))
    assert framework_store.is_stored(inst, "RED4ext")


def test_glas_rechtsklick_fragt_nach_dem_menue() -> None:
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication, QWidget
    from anvil.widgets.glass_lock import GlassLock
    _app = QApplication.instance() or QApplication([])
    eltern = QWidget()
    glas = GlassLock(QWidget(eltern), eltern)
    frei, menue = [], []
    glas.unlock_requested.connect(lambda: frei.append(1))
    glas.menu_requested.connect(menue.append)

    def rechtsklick():
        glas.mousePressEvent(QMouseEvent(
            QMouseEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
            Qt.MouseButton.RightButton, Qt.MouseButton.RightButton,
            Qt.KeyboardModifier.NoModifier))

    rechtsklick()                       # Spielsperre: entsperrt direkt
    assert frei == [1] and menue == []
    glas.use_menu()
    rechtsklick()                       # Framework-Glas: erst das Menü
    assert frei == [1] and len(menue) == 1


def test_nexus_adresse_des_frameworks() -> None:
    from types import SimpleNamespace
    from anvil._mainwindow.framework_menu import _FrameworkMenuMixin
    w = SimpleNamespace(_current_plugin=SimpleNamespace(GameNexusName="cyberpunk2077"))
    assert (_FrameworkMenuMixin._fw_nexus_url(w, {"nexus_id": 4198})
            == "https://www.nexusmods.com/cyberpunk2077/mods/4198")
    assert _FrameworkMenuMixin._fw_nexus_url(w, {"nexus_id": 0}) == ""
    w._current_plugin = None
    assert _FrameworkMenuMixin._fw_nexus_url(w, {"nexus_id": 4198}) == ""


def test_abgebrochener_lauf_ohne_manifest_legt_originale_zurueck(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "bin/x64/winmm.dll", "ORIGINAL")
    fw = _framework(inst, "RED4ext", {"bin/x64/winmm.dll": "r4"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("RED4ext", fw)])
    assert deployer.deploy().success
    # Absturz: das Manifest fehlt, das Framework ist danach aus
    (inst / ModDeployer.MANIFEST_NAME).unlink()
    ModDeployer(inst, spiel).purge()
    assert (spiel / "bin/x64/winmm.dll").read_text() == "ORIGINAL"
    assert not (spiel / "bin/x64/winmm.dll.anvil_backup").exists()


def test_spiel_update_ueber_der_kopie_bleibt(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "bin/x64/winmm.dll", "ALT")
    fw = _framework(inst, "RED4ext", {"bin/x64/winmm.dll": "r4"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("RED4ext", fw)])
    assert deployer.deploy().success
    # Steam ersetzt die Datei, während die Mods liegen
    datei = spiel / "bin/x64/winmm.dll"
    datei.write_text("STEAM-NEU")
    os.utime(datei, (datei.stat().st_mtime + 100,) * 2)
    deployer.purge()
    assert datei.read_text() == "STEAM-NEU"
    assert (fw / "bin/x64/winmm.dll").read_text() == "r4"      # Ablage unberührt
    assert not (spiel / "bin/x64/winmm.dll.anvil_backup").exists()


def test_fremde_sicherung_wird_nie_ueberschrieben(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "x.dll", "SPIEL")
    _datei(spiel, "x.dll.anvil_backup", "FREMD")
    fw = _framework(inst, "F", {"x.dll": "fw"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("F", fw)])
    ergebnis = deployer.deploy()
    assert any("x.dll" in f for f in ergebnis.errors)
    assert (spiel / "x.dll").read_text() == "SPIEL"
    assert (spiel / "x.dll.anvil_backup").read_text() == "FREMD"


def test_abbruch_dann_gleich_neuer_deploy_original_bleibt(tmp_path: Path) -> None:
    # Ohne Aufräumen dazwischen (z. B. REDmod-Weg) und mit zwei Frameworks
    # auf derselben Datei bzw. einem inzwischen aktualisierten Framework
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "x.dll", "ORIGINAL")
    eins = _framework(inst, "Eins", {"x.dll": "eins"})
    zwei = _framework(inst, "Zwei", {"x.dll": "zwei"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("Eins", eins), ("Zwei", zwei)])
    assert deployer.deploy().success
    (inst / ModDeployer.MANIFEST_NAME).unlink()        # Absturz
    (eins / "x.dll").write_text("eins-v2")             # Update dazwischen
    assert deployer.deploy().success
    assert (spiel / "x.dll").read_text() == "zwei"
    assert deployer.purge().success
    assert (spiel / "x.dll").read_text() == "ORIGINAL"
    assert not (spiel / "x.dll.anvil_backup").exists()


def test_script_extender_aus_der_ablage_steht_in_der_programmliste(tmp_path: Path) -> None:
    from anvil.plugins.games.game_starfield import StarfieldGame
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _framework(inst, "SFSE", {"sfse_loader.exe": "l"})
    plugin = StarfieldGame()
    plugin.setGamePath(spiel)
    plugin._detected_store = "gog"
    assert [e["name"] for e in plugin.executables()] == ["Starfield"]
    plugin.setFrameworkInstance(inst)
    assert plugin.has_script_extender()
    assert [e["name"] for e in plugin.executables()] == ["SFSE", "Starfield"]


def test_speicherort_umzug_kennt_die_ablage() -> None:
    import re
    from anvil.core.storage_markers import _COMPONENTS
    from anvil.core.storage_migration import _COMPONENT_DEFAULT_NAMES, _COMPONENT_PATH_KEYS
    from anvil.dialogs.storage_migration_dialog import _COMPONENT_ORDER
    assert "frameworks" in _COMPONENT_ORDER
    quelle = Path("anvil/_mainwindow/storage.py").read_text(encoding="utf-8")
    # Zielordner beim Umzug und Schlüssel beim Wiederfinden -- beide Tabellen
    ordner = re.search(r"folder_names = \{(.*?)\}", quelle, re.S).group(1)
    for teil in _COMPONENT_ORDER:
        assert teil in _COMPONENT_PATH_KEYS and teil in _COMPONENT_DEFAULT_NAMES
        assert teil in _COMPONENTS
        assert f'"{teil}":' in ordner


def test_start_ohne_steam_findet_den_loader_in_der_ablage(tmp_path: Path) -> None:
    from types import SimpleNamespace
    from anvil.widgets._game_panel.launch import _LaunchMixin
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _framework(inst, "SFSE", {"sfse_loader.exe": "l"})
    plugin = SimpleNamespace(all_framework_mods=lambda: [SimpleNamespace(name="SFSE")])
    panel = SimpleNamespace(_instance_path=inst)
    assert _LaunchMixin._binary_in_framework_store(panel, plugin, "sfse_loader.exe")
    assert not _LaunchMixin._binary_in_framework_store(panel, plugin, "anderes.exe")
    framework_store.set_enabled(inst, "SFSE", False)
    assert not _LaunchMixin._binary_in_framework_store(panel, plugin, "sfse_loader.exe")


def test_abbruch_ohne_manifest_nimmt_auch_die_kopien_mit(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "bin/x64/winmm.dll", "ORIGINAL")
    fw = _framework(inst, "RED4ext", {"bin/x64/winmm.dll": "r4", "red4ext/RED4ext.dll": "r4"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("RED4ext", fw)])
    assert deployer.deploy().success
    (inst / ModDeployer.MANIFEST_NAME).unlink()        # Absturz vor dem Manifest
    assert ModDeployer(inst, spiel).purge().success
    assert not (spiel / "red4ext/RED4ext.dll").exists()
    assert (spiel / "bin/x64/winmm.dll").read_text() == "ORIGINAL"


def test_spiel_update_ohne_manifest_bleibt(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "F", {"neu.dll": "fw"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("F", fw)])
    assert deployer.deploy().success
    (inst / ModDeployer.MANIFEST_NAME).unlink()
    datei = spiel / "neu.dll"
    datei.write_text("VOM-SPIEL")
    os.utime(datei, (datei.stat().st_mtime + 100,) * 2)
    ModDeployer(inst, spiel).purge()
    assert datei.read_text() == "VOM-SPIEL"


def test_halb_geschriebene_kopie_bleibt_nicht_liegen(tmp_path: Path, monkeypatch) -> None:
    import shutil as _sh
    from anvil.core._mod_deployer import deploy as deploy_modul
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "RED4ext", {"red4ext/RED4ext.dll": "x" * 1000})
    alt = (fw / "red4ext/RED4ext.dll").stat().st_mtime - 3 * 86400
    os.utime(fw / "red4ext/RED4ext.dll", (alt, alt))
    write_global_modlist(profiles, [])

    def platte_voll(src, dst, *a, **k):
        Path(dst).write_bytes(Path(src).read_bytes()[:100])
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(deploy_modul.shutil, "copy2", platte_voll)
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("RED4ext", fw)])
    deployer.deploy()
    assert not (spiel / "red4ext/RED4ext.dll").exists()

    # Abbruch mitten im Kopieren (Anvil beendet): das Stück liegt noch da
    monkeypatch.setattr(deploy_modul.shutil, "copy2", _sh.copy2)
    deployer.purge()
    stueck = spiel / "red4ext/RED4ext.dll"
    stueck.parent.mkdir(parents=True, exist_ok=True)
    stueck.write_text("x" * 100)
    journal = inst / originals.JOURNAL_NAME
    originals.note_copy(stueck, fw / "red4ext/RED4ext.dll", journal)
    assert ModDeployer(inst, spiel).purge().success
    assert not stueck.exists()


def test_spiel_update_nach_abbruch_ueber_einem_original_bleibt(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "x.dll", "SPIEL-ALT")
    fw = _framework(inst, "F", {"x.dll": "fw"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("F", fw)])
    assert deployer.deploy().success
    (inst / ModDeployer.MANIFEST_NAME).unlink()        # Abbruch
    datei = spiel / "x.dll"
    datei.unlink()
    datei.write_text("SPIEL-NEU")                      # Steam-Update
    os.utime(datei, (time.time() + 100,) * 2)
    assert ModDeployer(inst, spiel).purge().success
    assert datei.read_text() == "SPIEL-NEU"
    assert not (spiel / "x.dll.anvil_backup").exists()


def test_spiel_update_ueber_einem_mod_link_bleibt(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "x.dll", "SPIEL-ALT")
    fw = _framework(inst, "F", {"x.dll": "fw"})
    _datei(mods / "Mod", "x.dll", "mod")
    write_global_modlist(profiles, ["Mod"])
    write_active_mods(profiles / "Default", {"Mod"})
    deployer = ModDeployer(inst, spiel, data_path="")
    deployer.set_frameworks([("F", fw)])
    assert deployer.deploy().success
    datei = spiel / "x.dll"
    assert datei.is_symlink() and datei.read_text() == "mod"
    datei.unlink()
    datei.write_text("SPIEL-NEU")                      # Steam ersetzt den Link
    os.utime(datei, (time.time() + 100,) * 2)
    deployer.purge()
    assert datei.read_text() == "SPIEL-NEU"
    assert (mods / "Mod/x.dll").read_text() == "mod"


def test_aeltere_fassung_bei_liegenden_mods_installiert(tmp_path: Path) -> None:
    # Mods liegen lassen, dann eine ältere Fassung in die Ablage: Anvils
    # Kopie im Spiel ist jetzt neuer als die Quelle -- sie ist trotzdem nur
    # die Kopie und geht weg, die Ablage bleibt bei der älteren Fassung
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "x.dll", "ORIGINAL")
    fw = _framework(inst, "F", {"x.dll": "v2", "y.dll": "v2"})
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("F", fw)])
    assert deployer.deploy().success
    for name in ("x.dll", "y.dll"):
        (fw / name).write_text("v1-alt")
        alt = time.time() - 30 * 86400
        os.utime(fw / name, (alt, alt))
    assert deployer.purge().success
    assert (spiel / "x.dll").read_text() == "ORIGINAL"
    assert not (spiel / "y.dll").exists()
    assert (fw / "x.dll").read_text() == "v1-alt" and (fw / "y.dll").read_text() == "v1-alt"


def _alt(wurzel: Path, t: float) -> None:
    for p in wurzel.rglob("*"):
        if p.is_file() and not p.is_symlink():
            os.utime(p, (t, t))


def test_mod_kopie_mit_zukunftszeit_ueber_original_nach_abbruch(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "red4ext/plugins/x.dll", "ORIGINAL")
    _alt(spiel, time.time() - 4 * 86400)
    fw = _framework(inst, "R4", {"red4ext/plugins/x.dll": "fw"})
    _alt(fw, time.time() - 3 * 86400)
    _datei(mods / "ModX", "red4ext/plugins/x.dll", "mod")
    _alt(mods, time.time() + 3 * 3600)              # Archiv aus einer anderen Zeitzone
    write_global_modlist(profiles, ["ModX"])
    write_active_mods(profiles / "Default", {"ModX"})
    deployer = ModDeployer(inst, spiel, copy_deploy_paths=["red4ext/plugins"])
    deployer.set_frameworks([("R4", fw)])
    assert deployer.deploy().success
    assert (spiel / "red4ext/plugins/x.dll").read_text() == "mod"
    (inst / ModDeployer.MANIFEST_NAME).unlink()
    assert ModDeployer(inst, spiel, copy_deploy_paths=["red4ext/plugins"]).purge().success
    assert (spiel / "red4ext/plugins/x.dll").read_text() == "ORIGINAL"


def test_im_spiel_gekuerzte_framework_datei_kommt_in_die_ablage(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "F", {"cfg.ini": "a=1\nb=2\n"})
    _alt(fw, time.time() - 3 * 86400)
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("F", fw)])
    assert deployer.deploy().success
    (spiel / "cfg.ini").write_text("a=1\n")         # das Framework schreibt beim Spielen
    assert deployer.purge().success
    assert (fw / "cfg.ini").read_text() == "a=1\n"
    assert not (spiel / "cfg.ini").exists()


def test_spiel_update_bleibt_auch_bei_quelle_mit_zukunftszeit(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "x.dll", "SPIEL-ALT")
    fw = _framework(inst, "F", {"x.dll": "fw"})
    _alt(fw, time.time() + 3 * 3600)
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("F", fw)])
    assert deployer.deploy().success
    datei = spiel / "x.dll"
    datei.unlink()
    datei.write_text("SPIEL-NEU")
    assert deployer.purge().success
    assert datei.read_text() == "SPIEL-NEU"
    assert (fw / "x.dll").read_text() == "fw"


def _halbe_mod_kopie(monkeypatch, mod_name: str) -> None:
    from anvil.core._mod_deployer import deploy as deploy_modul
    echt = deploy_modul.shutil.copy2

    def kaputt(src, dst, *a, **k):
        if mod_name in str(src):
            Path(dst).write_bytes(Path(src).read_bytes()[:4])
            raise OSError(28, "No space left on device")
        return echt(src, dst, *a, **k)

    monkeypatch.setattr(deploy_modul.shutil, "copy2", kaputt)


def test_halbe_mod_kopie_ueber_original_wird_weggeraeumt(tmp_path: Path, monkeypatch) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(spiel, "red4ext/plugins/x.dll", "ORIGINAL")
    _alt(spiel, time.time() - 4 * 86400)
    fw = _framework(inst, "R4", {"red4ext/plugins/x.dll": "fw"})
    _alt(fw, time.time() - 3 * 86400)
    _datei(mods / "ModX", "red4ext/plugins/x.dll", "modmodmodmod")
    _alt(mods, time.time() - 3 * 86400)
    write_global_modlist(profiles, ["ModX"])
    write_active_mods(profiles / "Default", {"ModX"})
    _halbe_mod_kopie(monkeypatch, "ModX")
    deployer = ModDeployer(inst, spiel, copy_deploy_paths=["red4ext/plugins"])
    deployer.set_frameworks([("R4", fw)])
    deployer.deploy()
    monkeypatch.undo()
    deployer.purge()
    assert (spiel / "red4ext/plugins/x.dll").read_text() == "ORIGINAL"


def test_halbe_mod_kopie_ueber_framework_kopie_trifft_nie_die_ablage(tmp_path: Path, monkeypatch) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "R4", {"red4ext/plugins/x.dll": "FW-INHALT"})
    _alt(fw, time.time() - 3 * 86400)
    _datei(mods / "ModX", "red4ext/plugins/x.dll", "MOD-INHALT")
    write_global_modlist(profiles, ["ModX"])
    write_active_mods(profiles / "Default", {"ModX"})
    _halbe_mod_kopie(monkeypatch, "ModX")
    deployer = ModDeployer(inst, spiel, copy_deploy_paths=["red4ext/plugins"])
    deployer.set_frameworks([("R4", fw)])
    deployer.deploy()
    monkeypatch.undo()
    deployer.purge()
    assert (fw / "red4ext/plugins/x.dll").read_text() == "FW-INHALT"
    assert not (spiel / "red4ext/plugins/x.dll").exists()


def test_mod_update_bei_liegenden_mods_bleibt(tmp_path: Path) -> None:
    # Mod-Kopie über einer Framework-Kopie ohne Original; während die Mods
    # liegen, kommt ein Mod-Update -- das Aufräumen darf es nicht überschreiben
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "R4", {"red4ext/plugins/x.dll": "fw"})
    _alt(fw, time.time() - 8 * 86400)
    _datei(mods / "ModX", "red4ext/plugins/x.dll", "mod-v1")
    _alt(mods, time.time() - 3 * 86400)
    write_global_modlist(profiles, ["ModX"])
    write_active_mods(profiles / "Default", {"ModX"})
    deployer = ModDeployer(inst, spiel, copy_deploy_paths=["red4ext/plugins"])
    deployer.set_frameworks([("R4", fw)])
    assert deployer.deploy().success
    neu = mods / "ModX/red4ext/plugins/x.dll"
    neu.write_text("mod-v2-NEU")
    assert deployer.purge().success
    assert neu.read_text() == "mod-v2-NEU"


def test_im_spiel_geaenderte_datei_auch_bei_quelle_mit_zukunftszeit(tmp_path: Path) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    fw = _framework(inst, "F", {"cfg.ini": "a=1\nb=2\n"})
    _alt(fw, time.time() + 3 * 3600)
    write_global_modlist(profiles, [])
    deployer = ModDeployer(inst, spiel)
    deployer.set_frameworks([("F", fw)])
    assert deployer.deploy().success
    (spiel / "cfg.ini").write_text("a=1\nb=3\n")
    assert deployer.purge().success
    assert (fw / "cfg.ini").read_text() == "a=1\nb=3\n"


def test_halbe_kopie_ueber_schwaecherer_mod_trifft_nie_deren_dateien(tmp_path: Path, monkeypatch) -> None:
    inst, spiel, mods, profiles = _instanz(tmp_path)
    _datei(mods / "A", "red4ext/plugins/x.dll", "A-INHALT")
    _datei(mods / "B", "red4ext/plugins/x.dll", "B-INHALT-LANG")
    _alt(mods, time.time() - 3 * 86400)
    write_global_modlist(profiles, ["B", "A"])
    write_active_mods(profiles / "Default", {"A", "B"})
    _halbe_mod_kopie(monkeypatch, "/B/")
    deployer = ModDeployer(inst, spiel, copy_deploy_paths=["red4ext/plugins"])
    deployer.deploy()
    monkeypatch.undo()
    deployer.purge()
    assert (mods / "A/red4ext/plugins/x.dll").read_text() == "A-INHALT"
    assert not (spiel / "red4ext/plugins/x.dll").exists()
