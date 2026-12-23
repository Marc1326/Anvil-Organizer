"""Neben-Instanzen und Profil-Modus (core/child_instance.py, core/profile_mode.py)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSettings

from anvil.core import child_instance as CI
from anvil.core import profile_mode as PM
from anvil.core.instance_manager import InstanceManager
from anvil.core.mod_entry import scan_mods_directory
from anvil.core.mod_list_io import (
    read_global_modlist,
    write_active_mods,
    write_global_modlist,
    write_profile_modlist,
)


# ── Hilfen ───────────────────────────────────────────────────────────

def _main_instance(base: Path, name: str = "Spiel") -> InstanceManager:
    im = InstanceManager(base)
    d = base / name
    for sub in (".mods", ".profiles/Default", ".profiles/eve", ".overwrite", ".downloads"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    s = QSettings(str(d / ".anvil.ini"), QSettings.Format.IniFormat)
    s.beginGroup("General")
    for k, v in {"game_name": "Cyberpunk 2077", "game_short_name": "cyberpunk2077",
                 "game_path": str(base / "game"), "detected_store": "steam",
                 "selected_profile": "eve", "separate_profiles": "true",
                 "use_overlay": "true", "instance_id": "11111111-1111-1111-1111-111111111111",
                 "local_saves": "true"}.items():
        s.setValue(k, v)
    s.endGroup()
    s.beginGroup("Paths")
    s.setValue("mods_directory", "%INSTANCE_DIR%/.mods")
    s.setValue("profiles_directory", "%INSTANCE_DIR%/.profiles")
    s.setValue("overwrite_directory", "%INSTANCE_DIR%/.overwrite")
    s.setValue("downloads_directory", "%INSTANCE_DIR%/.downloads")
    s.endGroup()
    s.sync()
    for m in ("ModA", "ModB", "Kleid"):
        (d / ".mods" / m).mkdir()
    prof = d / ".profiles"
    write_global_modlist(prof, ["ModA", "ModB", "Kleid"])
    (prof / "framework_state.json").write_text("{}", encoding="utf-8")
    (prof / "frameworks.txt").write_text("CET\n", encoding="utf-8")
    write_active_mods(prof / "eve", {"ModA"})
    (d / ".overwrite" / "einstellung.json").write_text("x", encoding="utf-8")
    (d / "categories.json").write_text("[]", encoding="utf-8")
    return im


@pytest.fixture()
def im(tmp_path):
    return _main_instance(tmp_path / "instances")


# ── Profil-Modus ─────────────────────────────────────────────────────

def test_profil_modus_aus_den_schluesseln():
    assert PM.profile_mode({}) == PM.MODE_NORMAL
    assert PM.profile_mode({"separate_profiles": "true"}) == PM.MODE_MULTI
    assert PM.profile_mode({"separate_profiles": "true", "use_main_profile": "false"}) == PM.MODE_SEPARATE
    assert PM.profile_mode({"separate_profiles": "false", "use_main_profile": "true"}) == PM.MODE_NORMAL


def test_profil_modus_schreiben_und_zuruecklesen():
    for mode in PM.MODES:
        assert PM.profile_mode(PM.apply_mode({}, mode)) == mode
    with pytest.raises(ValueError):
        PM.apply_mode({}, "quatsch")


def test_mehrere_profile_nur_ohne_plugins_txt():
    cp = SimpleNamespace(GameModsInSeveralProfiles=True, has_plugins_txt=lambda: False)
    sky = SimpleNamespace(GameModsInSeveralProfiles=True, has_plugins_txt=lambda: True)
    w3 = SimpleNamespace(GameModsInSeveralProfiles=False)
    assert PM.multi_profiles_supported(cp)
    assert not PM.multi_profiles_supported(sky)
    assert not PM.multi_profiles_supported(w3)
    assert not PM.multi_profiles_supported(None)


def test_sicherung_der_profile(tmp_path):
    prof = tmp_path / "p"
    (prof / "Default").mkdir(parents=True)
    (prof / "Default" / "active_mods.json").write_text("[]", encoding="utf-8")
    ziel = PM.backup_profiles(prof, tmp_path / "b", "20261223-100000")
    assert (ziel / "profiles" / "Default" / "active_mods.json").is_file()


# ── Anlegen ──────────────────────────────────────────────────────────

def test_kopie_teilt_mods_und_hat_eigene_profile(im):
    CI.create_child(im, "Spiel", "Spiel 2", copy=True)
    base = im.instances_path()
    data = im.load_instance("Spiel 2")
    assert data["parent_instance"] == "11111111-1111-1111-1111-111111111111"
    assert data["instance_id"] != "11111111-1111-1111-1111-111111111111"
    assert data["game_short_name"] == "cyberpunk2077"
    assert data["selected_profile"] == "eve"
    assert "local_saves" not in data
    paths = CI.paths_of(im, "Spiel 2")
    assert paths.mods == base / "Spiel" / ".mods"
    assert paths.downloads == base / "Spiel" / ".downloads"
    assert paths.frameworks == base / "Spiel" / ".frameworks"
    assert paths.profiles == base / "Spiel 2" / ".profiles"
    assert (paths.profiles / "eve" / "active_mods.json").is_file()
    assert (paths.overwrite / "einstellung.json").is_file()
    assert (base / "Spiel 2" / "categories.json").is_file()
    assert CI.is_child(data) and CI.main_name(im, "Spiel 2") == "Spiel"
    assert CI.family(im, "Spiel 2") == ["Spiel", "Spiel 2"]
    assert CI.family(im, "Spiel") == ["Spiel", "Spiel 2"]


def test_leer_kennt_keine_mods_aber_die_frameworks(im):
    CI.create_child(im, "Spiel", "Neu", copy=False)
    paths = CI.paths_of(im, "Neu")
    assert read_global_modlist(paths.profiles) == []
    assert CI.known_mods(paths.profiles) == set()
    assert (paths.profiles / "framework_state.json").is_file()
    assert (paths.profiles / "frameworks.txt").is_file()
    assert im.load_instance("Neu")["selected_profile"] == "Default"
    assert not any(paths.overwrite.iterdir())


def test_anlegen_scheitert_ohne_reste(im, monkeypatch):
    def kaputt(*_a, **_k):
        raise OSError("voll")
    monkeypatch.setattr(CI.shutil, "copytree", kaputt)
    with pytest.raises(OSError):
        CI.create_child(im, "Spiel", "Spiel 2", copy=True)
    assert not (im.instances_path() / "Spiel 2").exists()


def test_keine_neben_instanz_einer_neben_instanz(im):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    with pytest.raises(ValueError):
        CI.create_child(im, "Spiel 2", "Spiel 3", copy=False)
    with pytest.raises(FileExistsError):
        CI.create_child(im, "Spiel", "Spiel 2", copy=False)


def test_ohne_neben_instanz_keine_familie(im):
    assert CI.family(im, "Spiel") == []
    assert CI.children_of(im, "Spiel") == []


def test_umbenennen_der_haupt_instanz_zieht_pfade_nach(im):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    base = im.instances_path()
    assert im.rename_instance("Spiel", "Hauptspiel")
    paths = CI.paths_of(im, "Spiel 2")
    assert paths.mods == base / "Hauptspiel" / ".mods"
    assert paths.frameworks == base / "Hauptspiel" / ".frameworks"
    assert CI.main_name(im, "Spiel 2") == "Hauptspiel"


# ── Wer kennt welche Mod ─────────────────────────────────────────────

def test_bekannte_mods_aus_allen_reihenfolgen(im):
    prof = CI.paths_of(im, "Spiel").profiles
    write_profile_modlist(prof / "eve", ["ModA", "Extra"], prof, propagate=False)
    assert {"ModA", "ModB", "Kleid", "Extra"} <= CI.known_mods(prof)


def test_nutzer_und_freigabe_beim_loeschen_der_neben_instanz(im):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    kind = CI.paths_of(im, "Spiel 2").profiles
    haupt = CI.paths_of(im, "Spiel").profiles
    (im.instances_path() / "Spiel" / ".mods" / "NurKind").mkdir()
    write_global_modlist(kind, ["ModA", "NurKind"])
    assert CI.users_of(im, ["ModA", "NurKind", "ModB"], ["Spiel 2"]) == {
        "ModA": ["Spiel 2"], "NurKind": ["Spiel 2"]}
    assert CI.release_child_mods(im, "Spiel 2") == ["NurKind"]
    assert "NurKind" in CI.known_mods(haupt)
    # aus, nicht an
    assert "NurKind" not in json.loads((haupt / "eve" / "active_mods.json").read_text())


def test_haupt_instanz_zeigt_mods_der_neben_instanz_nicht_als_zugang(im):
    base = im.instances_path()
    (base / "Spiel" / ".mods" / "NurKind").mkdir()
    prof = base / "Spiel" / ".profiles"
    alle = scan_mods_directory(base / "Spiel", prof / "eve", mods_path=base / "Spiel" / ".mods",
                               profiles_path=prof)
    assert "NurKind" in {e.name for e in alle}
    ohne = scan_mods_directory(base / "Spiel", prof / "eve", mods_path=base / "Spiel" / ".mods",
                               profiles_path=prof, hidden={"NurKind"})
    assert "NurKind" not in {e.name for e in ohne}


def test_aufnehmen_ausgeschaltet(tmp_path):
    prof = tmp_path / "p"
    (prof / "Default").mkdir(parents=True)
    write_global_modlist(prof, ["A"])
    CI.adopt_off(prof, ["B", "A"])
    assert read_global_modlist(prof) == ["B", "A"]
    CI.adopt_off(prof, [])
    assert read_global_modlist(prof) == ["B", "A"]


# ── Spielstände ──────────────────────────────────────────────────────

def _saves(ordner: Path, *namen: str) -> None:
    for n in namen:
        (ordner / n).mkdir(parents=True, exist_ok=True)
        (ordner / n / "sav.dat").write_text(n * 10, encoding="utf-8")


def test_tauschen_lagert_ein_und_holt_zurueck(tmp_path):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Spielstand1")
    _saves(b, "AndererStand")
    CI.swap_saves(live, a, b)
    assert sorted(p.name for p in live.iterdir()) == ["AndererStand"]
    assert (a / "Spielstand1" / "sav.dat").is_file()
    assert not b.exists()
    CI.swap_saves(live, b, a)
    assert sorted(p.name for p in live.iterdir()) == ["Spielstand1"]
    assert (b / "AndererStand" / "sav.dat").is_file()


def test_tauschen_ohne_spielstand_ordner(tmp_path):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    a.parent.mkdir()
    CI.swap_saves(live, a, b)
    assert live.is_dir() and not any(live.iterdir())
    assert a.is_dir()


def test_fehler_beim_holen_stellt_den_alten_stand_her(tmp_path, monkeypatch):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Meins")
    _saves(b, "Fremd")
    echt = CI._copy_contents

    def halb(quelle, ziel):
        if quelle == b:
            raise OSError("Platte voll")
        echt(quelle, ziel)
    monkeypatch.setattr(CI, "_copy_contents", halb)
    with pytest.raises(OSError):
        CI.swap_saves(live, a, b)
    assert sorted(p.name for p in live.iterdir()) == ["Meins"]
    assert (b / "Fremd" / "sav.dat").is_file()


def test_unvollstaendige_kopie_aendert_nichts(tmp_path, monkeypatch):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Meins")
    a.parent.mkdir()
    zaehler = iter([(1, 1), (2, 2)])
    monkeypatch.setattr(CI, "_inventory", lambda _o: next(zaehler))
    with pytest.raises(OSError):
        CI.swap_saves(live, a, b)
    assert (live / "Meins").is_dir()
    assert not a.exists()


def test_besitzer_wechselt_mit(im, tmp_path):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    live = tmp_path / "live"
    _saves(live, "Hauptstand")
    assert CI.saves_owner(im, "Spiel") == "Spiel"
    assert CI.switch_saves(im, "Spiel", live) == ""
    assert CI.switch_saves(im, "Spiel 2", live) == "Spiel"
    assert CI.saves_owner(im, "Spiel") == "Spiel 2"
    assert not any(live.iterdir())
    _saves(live, "Kindstand")
    assert CI.switch_saves(im, "Spiel", live) == "Spiel 2"
    assert sorted(p.name for p in live.iterdir()) == ["Hauptstand"]
    assert (CI.saves_store(im, "Spiel 2") / "Kindstand").is_dir()


def test_geloeschter_besitzer_verliert_nichts(im, tmp_path):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    CI.create_child(im, "Spiel", "Spiel 3", copy=False)
    live = tmp_path / "live"
    CI.switch_saves(im, "Spiel 2", live)
    _saves(live, "VomGeloeschten")
    im.delete_instance("Spiel 2")
    assert CI.saves_owner(im, "Spiel") == ""
    assert ".saves-ohne-instanz-" in CI.switch_saves(im, "Spiel 3", live)
    beiseite = [p for p in (im.instances_path() / "Spiel").iterdir()
                if p.name.startswith(".saves-ohne-instanz-")]
    assert len(beiseite) == 1 and (beiseite[0] / "VomGeloeschten").is_dir()


def test_ohne_familie_kein_tausch(im, tmp_path):
    live = tmp_path / "live"
    _saves(live, "X")
    assert CI.switch_saves(im, "Spiel", live) == ""
    assert CI.switch_saves(im, "Spiel", None) == ""
    assert (live / "X").is_dir()


# ── Befunde der Prüfung: Spielstände gehen nie verloren ─────────────

def test_besitzer_nicht_schreibbar_dreht_den_tausch_zurueck(im, tmp_path, monkeypatch):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    live = tmp_path / "live"
    _saves(live, "MAIN_1")
    _saves(CI.saves_store(im, "Spiel"), "MAIN_alt")       # Rest eines früheren Laufs

    def kaputt(*_a):
        raise OSError("Platte voll")
    monkeypatch.setattr(CI, "_set_owner", kaputt)
    with pytest.raises(OSError):
        CI.switch_saves(im, "Spiel 2", live)
    # Spielstand-Ordner wie vorher, Besitzer weiter die Haupt-Instanz
    assert sorted(p.name for p in live.iterdir()) == ["MAIN_1"]
    assert CI.saves_owner(im, "Spiel") == "Spiel"
    monkeypatch.undo()
    _saves(live, "MAIN_neu")
    CI.switch_saves(im, "Spiel 2", live)
    CI.switch_saves(im, "Spiel", live)
    assert sorted(p.name for p in live.iterdir()) == ["MAIN_1", "MAIN_neu"]
    # Das ersetzte Lager liegt als letzter Stand in den Sicherungen
    letzter = CI.paths_of(im, "Spiel").backups / CI.BACKUP_NAME
    assert (letzter / "MAIN_alt").is_dir()


def test_reste_eines_abgebrochenen_tauschs_werden_gesichert(im, tmp_path):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    store = CI.saves_store(im, "Spiel")
    _saves(store.with_name(store.name + ".alt"), "Rest")
    CI.switch_saves(im, "Spiel 2", tmp_path / "live")
    assert (CI.paths_of(im, "Spiel").backups / CI.BACKUP_NAME / "Rest").is_dir()


def test_letzte_neben_instanz_geloescht_haupt_holt_ihre_staende(im, tmp_path):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    live = tmp_path / "live"
    _saves(live, "MAIN")
    CI.switch_saves(im, "Spiel 2", live)
    _saves(live, "KIND")
    im.delete_instance("Spiel 2")          # keine Neben-Instanz mehr
    assert CI.needs_swap(im, "Spiel")
    assert ".saves-ohne-instanz-" in CI.switch_saves(im, "Spiel", live)
    assert sorted(p.name for p in live.iterdir()) == ["MAIN"]
    assert CI.saves_owner(im, "Spiel") == "Spiel"
    assert not CI.needs_swap(im, "Spiel")


def test_neben_instanz_bekommt_pfade_aus_der_haupt_instanz(im):
    CI.create_child(im, "Spiel", "Spiel 2", copy=True)
    # Haupt-Instanz zieht ihren Mod-Ordner um, die Neben-Instanz erfährt nichts davon
    s = QSettings(str(im.instances_path() / "Spiel" / ".anvil.ini"), QSettings.Format.IniFormat)
    neu = im.instances_path() / "woanders"
    s.setValue("Paths/mods_directory", str(neu))
    s.sync()
    assert CI.paths_of(im, "Spiel 2").mods == neu
    assert CI.paths_of(im, "Spiel 2").profiles == im.instances_path() / "Spiel 2" / ".profiles"


# ── Befunde Runde 2 ──────────────────────────────────────────────────

def test_alte_profil_liste_ohne_markierung_zaehlt_nicht(tmp_path):
    prof = tmp_path / ".profiles"
    (prof / "eve").mkdir(parents=True)
    write_global_modlist(prof, ["ModA"])
    (prof / "eve" / "modlist.txt").write_text("+Uralt\n", encoding="utf-8")
    assert CI.known_mods(prof) == {"ModA"}


def test_aufraeumen_nach_dem_tausch_bricht_nichts_ab(im, tmp_path, monkeypatch):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    live = tmp_path / "live"
    _saves(live, "MAIN")
    echt = CI._keep_backup
    aufrufe = []

    def zweiter_kaputt(alt, ziel):
        aufrufe.append(alt)
        if len(aufrufe) == 2:
            raise OSError("voll")
        echt(alt, ziel)
    monkeypatch.setattr(CI, "_keep_backup", zweiter_kaputt)
    assert CI.switch_saves(im, "Spiel 2", live) == "Spiel"
    assert CI.saves_owner(im, "Spiel") == "Spiel 2"


def test_zuruecklegen_scheitert_nennt_den_ort(tmp_path, monkeypatch):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Meins")
    _saves(b, "Fremd")

    def kaputt(q, z):
        raise OSError("weg")
    monkeypatch.setattr(CI, "_copy_contents", kaputt)
    with pytest.raises(CI.SavesRestoreError) as info:
        CI.swap_saves(live, a, b)
    assert info.value.store == a and (a / "Meins" / "sav.dat").is_file()


def test_neues_framework_ist_in_den_anderen_instanzen_aus(im):
    from anvil.core import framework_store
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    kind = im.instances_path() / "Spiel 2"
    haupt = im.instances_path() / "Spiel"
    framework_store.ensure_listed(kind, "Codeware")
    CI.framework_off_elsewhere(kind, "Codeware")
    assert framework_store.is_enabled(haupt, "Codeware") is False
    assert framework_store.is_enabled(kind, "Codeware") is True


def test_kopie_nimmt_eigenschaften_und_programme_mit(im):
    for f in ("properties.json", "proton_tools.json"):
        (im.instances_path() / "Spiel" / f).write_text("{}", encoding="utf-8")
    CI.create_child(im, "Spiel", "Spiel 2", copy=True)
    for f in ("properties.json", "proton_tools.json"):
        assert (im.instances_path() / "Spiel 2" / f).is_file()


def test_freie_ordner_nach_nexus_datei(tmp_path):
    from anvil.core.mod_metadata import write_meta_ini
    mods = tmp_path / ".mods"
    for n, ids in {"A": ("5", "50"), "B": ("6", "60"), "Hosen_separator": ("7", "70"),
                   "Mod separator": ("8", "80")}.items():
        (mods / n).mkdir(parents=True)
        write_meta_ini(mods / n, {"modid": ids[0], "fileid": ids[1]})
    frei = CI.free_nexus_folders(mods, {"B"})
    assert frei == {(5, 50): "A", (8, 80): "Mod separator"}


def test_umbenennen_in_anderem_mitglied(im):
    from anvil.core.mod_metadata import write_meta_ini, read_meta_ini
    CI.create_child(im, "Spiel", "Spiel 2", copy=True)
    mods = im.instances_path() / "Spiel" / ".mods"
    (mods / "ModA_de").mkdir()
    write_meta_ini(mods / "ModA_de", {"translationOf": "ModA"})
    write_global_modlist(CI.paths_of(im, "Spiel 2").profiles, ["ModA", "ModA_de"])
    (mods / "ModA").rename(mods / "ModA2")
    CI.follow_rename(im, "Spiel 2", "ModA", "ModA2", mods, skip=set())
    assert "ModA2" in read_global_modlist(CI.paths_of(im, "Spiel 2").profiles)
    assert read_meta_ini(mods / "ModA_de").get("translationOf") == "ModA2"


def test_halbe_kopie_wird_weggeraeumt(tmp_path, monkeypatch):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Meins")

    def halb(q, z, **_k):
        Path(z).mkdir(parents=True)
        raise OSError("voll")
    monkeypatch.setattr(CI.shutil, "copytree", halb)
    with pytest.raises(OSError):
        CI.swap_saves(live, a, b)
    assert not a.with_name(".saves.neu").exists()
    assert (live / "Meins").is_dir()


def test_eigene_leere_trenner_gehen_beim_loeschen_nicht_an_die_haupt_instanz(im):
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    mods = im.instances_path() / "Spiel" / ".mods"
    (mods / "Kind_separator").mkdir()
    write_global_modlist(CI.paths_of(im, "Spiel 2").profiles, ["Kind_separator"])
    assert CI.bare_separators_of(im, "Spiel 2") == [mods / "Kind_separator"]
    assert CI.release_child_mods(im, "Spiel 2") == []
    assert "Kind_separator" not in read_global_modlist(CI.paths_of(im, "Spiel").profiles)
