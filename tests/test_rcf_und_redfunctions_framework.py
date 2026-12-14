"""RedFunctions und Redscript Config Framework sind bei Cyberpunk Frameworks (14.12.2026).

Beide sind Bibliotheken für viele Skript-Mods. Als normale Mod konnte man sie
aus Versehen ausschalten -- dann fielen alle Mods aus, die sie brauchen.
"""

from __future__ import annotations

from pathlib import Path

from anvil.core import framework_migration
from anvil.core._mod_deployer.paths import matches_direct_install
from anvil.core.mod_list_io import write_active_mods, write_global_modlist
from anvil.plugins.games.game_cyberpunk2077 import Cyberpunk2077Game


class _Index:
    """Mod-Index mit festen Dateilisten statt echtem Einlesen."""

    def __init__(self, mods: dict[str, list[str]]):
        self._mods = mods

    def mod_names(self) -> list[str]:
        return list(self._mods)

    def get_file_list(self, name: str) -> list[dict]:
        return [{"rel": rel} for rel in self._mods[name]]


_MODS = {
    "RedFunctions": [
        "red4ext/plugins/RedFunctions/RedFunctions.dll",
        "red4ext/plugins/RedRequire/RedRequire.dll",
        "r6/scripts/RedFunctions/RedFunctions.reds",
        "r6/storages/RedscriptConfigFramework/RedFunctions.card.json",
    ],
    "Redscript Config Framework": [
        "red4ext/plugins/RedRCFInput/RedRCFInput.dll",
        "r6/scripts/RedscriptConfigFramework/DVRCF_Registry.reds",
        "r6/scripts/RedscriptConfigFramework/translations/German.reds",
        "r6/input/dvrcf.xml",
        "r6/storages/RedscriptConfigFramework/RedscriptConfigFramework.card.json",
    ],
    # Übersetzung legt ihre Datei in den Skript-Ordner von RCF
    "Redscript Configuration Framework - German": [
        "r6/scripts/RedscriptConfigFramework/translations/German.reds",
    ],
    # Gemeinsame Ablage: hier legen viele Mods ihre Karte ab
    "Atelier Price Fixer": [
        "r6/scripts/AtelierPriceFixer/a.reds",
        "r6/storages/RedscriptConfigFramework/AtelierPriceFixer.card.json",
    ],
    "DE - RedWindows Texte": [
        "r6/storages/RedscriptConfigFramework/RedWindows.card.json",
    ],
}


def _spiel(mods: dict[str, list[str]] | None = None) -> Cyberpunk2077Game:
    spiel = Cyberpunk2077Game()
    spiel.setModIndex(_Index(mods if mods is not None else _MODS))
    return spiel


def test_beide_werden_als_framework_erkannt() -> None:
    gefunden = _spiel().managed_framework_mods()
    assert gefunden["redfunctions"] == ["RedFunctions"]
    assert gefunden["redscript config framework"] == ["Redscript Config Framework"]


def test_uebersetzung_und_fremde_karten_bleiben_normale_mods() -> None:
    gefunden = _spiel().managed_framework_mods()
    alle = {o for liste in gefunden.values() for o in liste}
    for name in ("Redscript Configuration Framework - German",
                 "Atelier Price Fixer", "DE - RedWindows Texte"):
        assert name not in alle, name


def test_gemeinsame_ablage_ist_nie_ein_eigener_ordner() -> None:
    # Ein Muster auf r6/storages/RedscriptConfigFramework/ würde beim
    # Framework-Update die Karten fremder Mods löschen
    for fw in Cyberpunk2077Game().all_framework_mods():
        for muster in fw.pattern:
            assert "r6/storages" not in muster.lower(), (fw.name, muster)
    rcf = next(f for f in Cyberpunk2077Game().all_framework_mods()
               if f.name == "Redscript Config Framework")
    assert "r6/scripts/RedscriptConfigFramework/" not in rcf.pattern


def test_ordnernamen_gelten_als_direktinstallation() -> None:
    muster = [p.lower() for p in Cyberpunk2077Game.GameDirectInstallMods]
    for name in ("RedFunctions", "RedFunctions 0.22.2", "Redscript Config Framework",
                 "Redscript Config Framework v3.4.1"):
        assert matches_direct_install(name.lower(), muster), name
    for name in ("Redscript Configuration Framework - German",
                 "RedFunctions Extras", "DE - RedFunctions Texte"):
        assert not matches_direct_install(name.lower(), muster), name
    # Bewusst: hinter einer Version darf alles stehen (Nexus: „… 1.18.1 - Main File“)
    assert matches_direct_install("redfunctions 0.22.2 - main file", muster)


def test_umzug_nimmt_genau_die_zwei_ordner(tmp_path: Path) -> None:
    inst = tmp_path / "Instance"
    mods = inst / ".mods"
    profiles = inst / ".profiles"
    (profiles / "Default").mkdir(parents=True)
    for name, dateien in _MODS.items():
        for rel in dateien:
            ziel = mods / name / rel
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text(name, encoding="utf-8")
    write_global_modlist(profiles, list(_MODS))
    write_active_mods(profiles / "Default", set(_MODS))

    vorhaben = framework_migration.plan(inst, _spiel(), mods, None)
    assert vorhaben.aus_mods == {
        "RedFunctions": ["RedFunctions"],
        "Redscript Config Framework": ["Redscript Config Framework"],
    }


def _fw(name: str):
    return next(f for f in Cyberpunk2077Game().all_framework_mods() if f.name == name)


def test_muster_und_nexus_nummern_sind_festgeschrieben() -> None:
    rf = _fw("RedFunctions")
    assert rf.pattern == ["red4ext/plugins/RedFunctions/"]
    assert rf.nexus_id == 32312
    rcf = _fw("Redscript Config Framework")
    assert rcf.pattern == ["red4ext/plugins/RedRCFInput/",
                           "r6/scripts/RedscriptConfigFramework/DVRCF_Registry.reds"]
    assert rcf.nexus_id == 30726


def test_loeschpfade_treffen_nur_eigene_dateien() -> None:
    # detect_installed wird beim Deinstallieren gelöscht: in den gemeinsamen
    # Ordnern nur eigene Dateien, nie der Ordner selbst
    gemeinsam = ("r6/storages/redscriptconfigframework", "r6/scripts/redscriptconfigframework",
                 "r6/scripts/redscriptconfigframework/translations", "red4ext/plugins/redfunctions",
                 "r6/storages", "r6/scripts", "r6/input", "red4ext/plugins")
    for name in ("RedFunctions", "Redscript Config Framework"):
        for pfad in _fw(name).detect_installed:
            assert pfad.lower().rstrip("/") not in gemeinsam, (name, pfad)
    # Vollständig festgeschrieben: fehlt etwas, bleiben beim Deinstallieren
    # kaputte Skripte liegen; Laufzeit-Dateien (RedFunctions.ini, logs) und
    # die Sprachdateien in translations/ gehören nicht hinein
    assert _fw("RedFunctions").detect_installed == [
        "red4ext/plugins/RedFunctions/RedFunctions.dll",
        "red4ext/plugins/RedFunctions/builds",
        "red4ext/plugins/RedFunctions/scripts",
        "red4ext/plugins/RedFunctions/tweakdb_names.dvns",
        "red4ext/plugins/RedFunctions/LICENSE.md",
        "red4ext/plugins/RedRequire/RedRequire.dll",
        "red4ext/plugins/RedRequire/LICENSE.md",
        "r6/scripts/RedFunctions",
        "r6/storages/RedscriptConfigFramework/RedFunctions.card.json",
        "r6/storages/RedscriptConfigFramework/RedFunctions.docs.txt",
    ]
    assert _fw("Redscript Config Framework").detect_installed == [
        "red4ext/plugins/RedRCFInput/RedRCFInput.dll",
        "red4ext/plugins/RedRCFInput/builds",
        "red4ext/plugins/RedRCFInput/LICENSE.md",
        "r6/scripts/RedscriptConfigFramework/DVRCF_*.reds",
        "bin/x64/plugins/cyber_engine_tweaks/mods/RCFNativeSettings",
        "r6/input/dvrcf.xml",
        "r6/storages/RedscriptConfigFramework/RedscriptConfigFramework.card.json",
        "r6/storages/RedscriptConfigFramework/RedscriptConfigFramework.docs.txt",
    ]


def test_ordner_mit_nexus_titel_zieht_auch_um() -> None:
    muster = [p.lower() for p in Cyberpunk2077Game.GameDirectInstallMods]
    assert matches_direct_install("redscript configuration framework", muster)
    assert matches_direct_install("redscript configuration framework 3.4.1", muster)


def test_umzug_holt_beide_und_laesst_den_rest(tmp_path: Path) -> None:
    from anvil.core import framework_state, framework_store
    from anvil.core.mod_list_io import read_active_mods, read_global_modlist

    inst = tmp_path / "Instance"
    mods = inst / ".mods"
    profiles = inst / ".profiles"
    (profiles / "Default").mkdir(parents=True)
    for name, dateien in _MODS.items():
        for rel in dateien:
            ziel = mods / name / rel
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text(name, encoding="utf-8")
    (mods / "RedFunctions/meta.ini").write_text("[General]\nversion=0.22.2\n")
    (mods / "Redscript Config Framework/meta.ini").write_text("[General]\nversion=3.4.1\n")
    write_global_modlist(profiles, list(_MODS))
    write_active_mods(profiles / "Default", {"Atelier Price Fixer"})

    ergebnis = framework_migration.migrate(
        inst, _spiel(), mods_dir=mods, profiles_dir=profiles,
        backups_dir=inst / ".backups", game=None)
    assert ergebnis.error == ""
    assert sorted(ergebnis.moved) == ["RedFunctions", "Redscript Config Framework"]
    ablage = framework_store.store_dir(inst)
    assert (ablage / "RedFunctions/red4ext/plugins/RedRequire/RedRequire.dll").is_file()
    # Keine Einstellungs-Datei in der Ablage, die die eigene in .overwrite überdecken könnte
    assert not list(ablage.rglob("*.ini"))
    # Auch wo sie aus waren, sind sie jetzt an -- Bibliotheken für alle Profile
    assert dict(framework_store.read_list(inst)) == {
        "RedFunctions": True, "Redscript Config Framework": True}
    assert framework_state.get(inst, "RedFunctions")["version"] == "0.22.2"
    assert framework_state.get(inst, "Redscript Config Framework")["version"] == "3.4.1"
    rest = read_global_modlist(profiles)
    assert "RedFunctions" not in rest and "Redscript Config Framework" not in rest
    assert "Redscript Configuration Framework - German" in rest
    assert read_active_mods(profiles / "Default") == {"Atelier Price Fixer"}
    assert (mods / "Redscript Configuration Framework - German").is_dir()


class _Eintrag:
    def __init__(self, name: str):
        self.name = name
        self.display_name = name
        self.is_separator = False
        self.is_subseparator = False
        self.is_foreign = False
        self.translation_of = ""
        self.translation_auto = ""


def _fenster(namen: list[str]):
    from anvil._mainwindow.translations import _TranslationsMixin as TranslationsMixin

    f = TranslationsMixin.__new__(TranslationsMixin)
    f._current_plugin = Cyberpunk2077Game()
    f._current_mod_entries = [_Eintrag(n) for n in namen]
    return f


def _unsicher(namen: list[str]) -> list[str]:
    return [e.name for e in _fenster(namen)._translation_unsure()]


def test_uebersetzung_eines_frameworks_bekommt_kein_warnzeichen() -> None:
    # Das Original steht als Framework nicht mehr in der Mod-Liste -- das ⚠
    # ließe sich nie auflösen
    assert _unsicher(["Redscript Configuration Framework - German", "DE - VNS Texte",
                      "Hose"]) == ["DE - VNS Texte"]


def test_framework_schlaegt_laengere_mod_mit_gleichem_wort() -> None:
    # Nicht an „Codeware Extensions“ hängen, nur weil die Mod länger heißt
    assert _unsicher(["Codeware - German", "Codeware Extensions"]) == []
    assert _unsicher(["DE - RedFunctions Texte", "RedFunctions Helper"]) == []


def test_uebersetzung_einer_mod_bleibt_bei_der_mod() -> None:
    assert _unsicher(["DE - Codeware Extensions Texte", "Codeware Extensions"]) == [
        "DE - Codeware Extensions Texte"]


def test_framework_noch_als_mod_da_gilt_die_mod() -> None:
    # Vor dem Umzug ist RCF noch eine Mod: das ⚠ bleibt, verknüpfen geht ja
    assert _unsicher(["Redscript Configuration Framework - German",
                      "Redscript Config Framework"]) == [
        "Redscript Configuration Framework - German"]


def test_ein_gemeinsames_wort_ist_keine_framework_uebersetzung() -> None:
    # Fremdes Wort / zu kurze Vorsilbe („Redux“ ist nicht RED-Graph)
    namen = ["DE - Native Body Texte", "DE - Boots ArchiveXL",
             "DE - Graph Redux", "DE - Data Redone"]
    assert _unsicher(namen) == namen


def test_anzeigename_und_ordnername_zaehlen() -> None:
    f = _fenster(["123-ordner", "Redscript Configuration Framework - German"])
    f._current_mod_entries[0].display_name = "Redscript Configuration Framework - German"
    f._current_mod_entries[1].display_name = "Deutsche Menue Texte"
    assert f._translation_unsure() == []


def test_namen_vergleich_direkt() -> None:
    from anvil.core import mod_translations as T

    assert T.names_framework("Redscript Configuration Framework - German",
                             "Redscript Config Framework")
    assert not T.names_framework("DE - Native Texte", "Native Settings UI")
    assert not T.names_framework("", "RedFunctions")
    assert not T.names_framework("DE", "RedFunctions")          # keine Kernwörter
    assert T.names_framework("Redfunctions - German", "RedFunctions")   # zusammengeschrieben
    assert T.names_framework("DE - RedFunctions v2 Texte", "RedFunctions")  # Versionsteil zählt nicht


def test_ein_wort_aus_dem_framework_reicht_nicht() -> None:
    namen = ["DE - Native Texte", "DE - Engine Texte", "DE - Code Texte", "Tweaks - German"]
    assert _unsicher(namen + ["Hose"]) == namen


def test_framework_ordner_mit_version_oder_nexus_titel_gilt_als_mod() -> None:
    for ordner in ("Redscript Config Framework v3.4.1", "Redscript Configuration Framework"):
        assert _unsicher(["Redscript Configuration Framework - German", ordner]) == [
            "Redscript Configuration Framework - German"], ordner
    assert _unsicher(["DE - RedFunctions Texte", "RedFunctions 0.22.2"]) == [
        "DE - RedFunctions Texte"]
    # Framework, das selbst nicht in GameDirectInstallMods steht (AudioXL)
    assert _unsicher(["DE - AudioXL Texte", "AudioXL 1.2"]) == ["DE - AudioXL Texte"]


def test_framework_als_mod_auch_nur_ueber_anzeige_oder_ordner() -> None:
    f = _fenster(["Redscript Configuration Framework - German", "rcf-ordner"])
    f._current_mod_entries[1].display_name = "Redscript Config Framework"
    assert len(f._translation_unsure()) == 1
    f = _fenster(["Redscript Configuration Framework - German", "Redscript Config Framework"])
    f._current_mod_entries[1].display_name = "Mein Menü"
    assert len(f._translation_unsure()) == 1


def test_uebersetzung_haengt_nicht_an_einer_fremden_mod() -> None:
    # „…Framework Presets“ ist nicht das Original der RCF-Übersetzung
    assert _unsicher(["Redscript Configuration Framework - German",
                      "Redscript Configuration Framework Presets"]) == []


def test_overlay_rollt_ausgeschaltete_mods_mit_framework_wort_nicht_aus(tmp_path: Path) -> None:
    # Overlay prüfte nur "enthält": "Hollow Bra ArchiveXL" galt als ArchiveXL und
    # kam trotz "aus" ins Spiel (gefunden 14.12. in fast allen Profilen)
    from anvil.core.overlay_staging import OverlayStage

    mods = tmp_path / ".mods"
    profiles = tmp_path / ".profiles"
    (profiles / "Default").mkdir(parents=True)
    namen = ["MONSTERaider - Hollow Bra ArchiveXL (Regular)",
             "Redscript Configuration Framework - German", "DE - RedFunctions Texte",
             "ArchiveXL 1.21", "Hose"]
    for n in namen:
        (mods / n / "archive/pc/mod").mkdir(parents=True)
        (mods / n / "archive/pc/mod/x.archive").write_text(n)
    write_global_modlist(profiles, namen)
    write_active_mods(profiles / "Default", {"Hose"})
    stage = OverlayStage(mods, profiles, direct_patterns=Cyberpunk2077Game.GameDirectInstallMods)
    assert stage.enabled_mods() == ["ArchiveXL 1.21", "Hose"]
    assert not stage.is_direct_install("MONSTERaider - Hollow Bra ArchiveXL (Regular)")


def test_framework_ohne_kernwoerter_zieht_nichts_an() -> None:
    # „Mod Settings“ besteht nur aus Füllwörtern -- darf nicht jede Übersetzung schlucken
    assert _unsicher(["DE - Mods Texte", "DE - Red Texte"]) == ["DE - Mods Texte", "DE - Red Texte"]


def test_fremder_framework_ordner_haelt_das_warnzeichen_nicht_fest() -> None:
    assert _unsicher(["Redscript Configuration Framework - German", "ArchiveXL 1.21"]) == []



def test_kurze_woerter_und_fremde_mod_ordner() -> None:
    from anvil.core import mod_translations as T
    assert not T.names_framework("DE - Red Texte", "RED4ext")
    assert _unsicher(["Redscript Configuration Framework - German", "RedFunctions"]) == []
