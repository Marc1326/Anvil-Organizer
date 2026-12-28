"""Profil-Gruppen: Kern (core/profile_groups.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings

from anvil.core import framework_store
from anvil.core import profile_groups as PG
from anvil.core import profile_mode as PM
from anvil.core.instance_manager import InstanceManager
from anvil.core.instance_paths import resolve_instance_paths
from anvil.core.mod_list_io import (
    read_global_modlist,
    write_active_mods,
    write_global_modlist,
)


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
                 "use_overlay": "true", "instance_id": "11111111-1111-1111-1111-111111111111"}.items():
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


def test_aufnehmen_ausgeschaltet(tmp_path):
    prof = tmp_path / "p"
    (prof / "Default").mkdir(parents=True)
    write_global_modlist(prof, ["A"])
    PG.adopt_off(prof, ["B", "A"])
    assert read_global_modlist(prof) == ["B", "A"]
    PG.adopt_off(prof, [])
    assert read_global_modlist(prof) == ["B", "A"]


def _saves(ordner: Path, *namen: str) -> None:
    for n in namen:
        (ordner / n).mkdir(parents=True, exist_ok=True)
        (ordner / n / "sav.dat").write_text(n * 10, encoding="utf-8")


def test_tauschen_lagert_ein_und_holt_zurueck(tmp_path):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Spielstand1")
    _saves(b, "AndererStand")
    PG.swap_saves(live, a, b)
    assert sorted(p.name for p in live.iterdir()) == ["AndererStand"]
    assert (a / "Spielstand1" / "sav.dat").is_file()
    assert not b.exists()
    PG.swap_saves(live, b, a)
    assert sorted(p.name for p in live.iterdir()) == ["Spielstand1"]
    assert (b / "AndererStand" / "sav.dat").is_file()


def test_tauschen_ohne_spielstand_ordner(tmp_path):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    a.parent.mkdir()
    PG.swap_saves(live, a, b)
    assert live.is_dir() and not any(live.iterdir())
    assert a.is_dir()


def test_fehler_beim_holen_stellt_den_alten_stand_her(tmp_path, monkeypatch):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Meins")
    _saves(b, "Fremd")
    echt = PG._copy_contents

    def halb(quelle, ziel):
        if quelle == b:
            raise OSError("Platte voll")
        echt(quelle, ziel)
    monkeypatch.setattr(PG, "_copy_contents", halb)
    with pytest.raises(OSError):
        PG.swap_saves(live, a, b)
    assert sorted(p.name for p in live.iterdir()) == ["Meins"]
    assert (b / "Fremd" / "sav.dat").is_file()


def test_unvollstaendige_kopie_aendert_nichts(tmp_path, monkeypatch):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Meins")
    a.parent.mkdir()
    zaehler = iter([(1, 1), (2, 2)])
    monkeypatch.setattr(PG, "_inventory", lambda _o: next(zaehler))
    with pytest.raises(OSError):
        PG.swap_saves(live, a, b)
    assert (live / "Meins").is_dir()
    assert not a.exists()


def test_zuruecklegen_scheitert_nennt_den_ort(tmp_path, monkeypatch):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Meins")
    _saves(b, "Fremd")

    def kaputt(q, z):
        raise OSError("weg")
    monkeypatch.setattr(PG, "_copy_contents", kaputt)
    with pytest.raises(PG.SavesRestoreError) as info:
        PG.swap_saves(live, a, b)
    assert info.value.store == a and (a / "Meins" / "sav.dat").is_file()


def test_halbe_kopie_wird_weggeraeumt(tmp_path, monkeypatch):
    live, a, b = tmp_path / "live", tmp_path / "a" / ".saves", tmp_path / "b" / ".saves"
    _saves(live, "Meins")

    def halb(q, z, **_k):
        Path(z).mkdir(parents=True)
        raise OSError("voll")
    monkeypatch.setattr(PG.shutil, "copytree", halb)
    with pytest.raises(OSError):
        PG.swap_saves(live, a, b)
    assert not a.with_name(".saves.neu").exists()
    assert (live / "Meins").is_dir()


def test_alte_profil_liste_ohne_markierung_zaehlt_nicht(tmp_path):
    prof = tmp_path / ".profiles"
    (prof / "eve").mkdir(parents=True)
    write_global_modlist(prof, ["ModA"])
    (prof / "eve" / "modlist.txt").write_text("+Uralt\n", encoding="utf-8")
    assert PG.known_mods(prof) == {"ModA"}


def test_freie_ordner_nach_nexus_datei(tmp_path):
    from anvil.core.mod_metadata import write_meta_ini
    mods = tmp_path / ".mods"
    for n, ids in {"A": ("5", "50"), "B": ("6", "60"), "Hosen_separator": ("7", "70"),
                   "Mod separator": ("8", "80")}.items():
        (mods / n).mkdir(parents=True)
        write_meta_ini(mods / n, {"modid": ids[0], "fileid": ids[1]})
    frei = PG.free_nexus_folders(mods, {"B"})
    assert frei == {(5, 50): "A", (8, 80): "Mod separator"}


# ── Anlegen und Pfade ────────────────────────────────────────────────

def _neu(im, name="Corpo", copy=False, mode="multi", live=None):
    return PG.create(im, "Spiel", name, copy=copy, mode=mode, main_title="Hauptspiel", live=live)


def _pfade(im):
    return resolve_instance_paths(im.instances_path() / "Spiel", im.load_instance("Spiel"))


def _gruppe(im, gid):
    inst = im.instances_path() / "Spiel"
    return PG.paths(inst, im.load_instance("Spiel"), PG.find(PG.groups(inst), gid))


def test_ohne_gruppen_aendert_sich_nichts(im):
    inst = im.instances_path() / "Spiel"
    idata = im.load_instance("Spiel")
    assert [g.id for g in PG.groups(inst)] == ["main"] and PG.current(idata) == "main"
    assert PG.others(inst, idata) == [] and PG.foreign_mods(inst, idata) == set()
    PG.played(inst, idata)
    assert not (inst / ".gruppen").exists()


def test_leere_gruppe_hat_nur_die_frameworks(im):
    gid = _neu(im)
    p = _gruppe(im, gid)
    inst = im.instances_path() / "Spiel"
    assert p.profiles == inst / ".gruppen" / gid / ".profiles"
    assert p.mods == inst / ".mods" and p.downloads == inst / ".downloads"
    assert p.frameworks == _pfade(im).frameworks
    assert PG.known_mods(p.profiles) == set() and not any(p.overwrite.iterdir())
    assert framework_store.read_list_in(p.profiles) == [("CET", True)]
    assert [g.name for g in PG.groups(inst)] == ["Hauptspiel", "Corpo"]
    assert PG.current(im.load_instance("Spiel")) == "main"      # geladen wird erst beim Wechsel


def test_kopie_ist_unabhaengig(im):
    gid = _neu(im, copy=True, mode="normal")
    p = _gruppe(im, gid)
    assert PG.known_mods(p.profiles) == {"ModA", "ModB", "Kleid"}
    assert (p.overwrite / "einstellung.json").is_file()
    write_global_modlist(p.profiles, ["ModB"])
    assert read_global_modlist(_pfade(im).profiles) == ["ModA", "ModB", "Kleid"]


def test_anlegen_scheitert_ohne_reste(im, monkeypatch):
    def kaputt(*_a, **_k):
        raise OSError("voll")
    monkeypatch.setattr(PG, "_save", kaputt)
    with pytest.raises(OSError):
        _neu(im, copy=True)
    assert not any((im.instances_path() / "Spiel" / ".gruppen").iterdir())


def test_kaputte_liste_ist_ein_fehler_und_nicht_leer(im):
    inst = im.instances_path() / "Spiel"
    _neu(im)
    (inst / ".gruppen" / "state.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        PG.groups(inst)
    with pytest.raises(ValueError):
        _neu(im, "Noch eine")


# ── Wechseln ─────────────────────────────────────────────────────────

def test_wechsel_hin_und_zurueck_behaelt_alle_eintraege(im, tmp_path):
    live = tmp_path / "live"
    _saves(live, "Haupt")
    daten = im.load_instance("Spiel")
    daten["preset_separator"] = "Presets_separator"
    im.save_instance("Spiel", daten)
    vorher, pfade = im.load_instance("Spiel"), _pfade(im)
    gid = _neu(im, mode="normal")
    PG.switch(im, "Spiel", gid, live)
    jetzt = im.load_instance("Spiel")
    assert PG.current(jetzt) == gid and PM.profile_mode(jetzt) == "normal"
    assert jetzt["selected_profile"] == "Default" and not jetzt.get("preset_separator")
    assert jetzt["game_path"] == vorher["game_path"] and jetzt["instance_id"] == vorher["instance_id"]
    assert _pfade(im).profiles != pfade.profiles and _pfade(im).mods == pfade.mods
    assert not any(live.iterdir())
    _saves(live, "Corpo")
    PG.switch(im, "Spiel", "main", live)
    zurueck = im.load_instance("Spiel")
    assert {k: v for k, v in zurueck.items() if k != PG.KEY} == vorher
    assert _pfade(im) == pfade
    assert [p.name for p in live.iterdir()] == ["Haupt"]
    PG.switch(im, "Spiel", gid, live)
    assert [p.name for p in live.iterdir()] == ["Corpo"]


def test_kopie_der_spielstaende(im, tmp_path):
    live = tmp_path / "live"
    _saves(live, "Haupt")
    gid = _neu(im, copy=True, live=live)
    PG.switch(im, "Spiel", gid, live)
    assert (live / "Haupt" / "sav.dat").is_file()
    assert (PG.saves_store(im.instances_path() / "Spiel", "main") / "Haupt" / "sav.dat").is_file()


def test_ohne_spielstand_ordner_nur_die_profile(im):
    gid = _neu(im)
    PG.switch(im, "Spiel", gid, None)
    assert PG.current(im.load_instance("Spiel")) == gid


def test_fehlender_profil_ordner_laedt_nicht(im, tmp_path):
    import shutil
    gid = _neu(im)
    shutil.rmtree(_gruppe(im, gid).profiles)
    live = tmp_path / "live"
    _saves(live, "Haupt")
    with pytest.raises(OSError):
        PG.switch(im, "Spiel", gid, live)
    assert PG.current(im.load_instance("Spiel")) == "main" and (live / "Haupt").is_dir()


@pytest.mark.parametrize("stelle", ["copytree", "_clear", "_copy_contents", "set_group", "_inventory"])
def test_fehler_laesst_die_alte_gruppe_geladen(im, tmp_path, monkeypatch, stelle):
    live = tmp_path / "live"
    _saves(live, "Haupt")
    gid = _neu(im)
    _saves(PG.saves_store(im.instances_path() / "Spiel", gid), "Corpo")
    ziel = {"copytree": PG.shutil, "set_group": im}.get(stelle, PG)
    echt, einmal = getattr(ziel, stelle), []

    def kaputt(*a, **k):
        if not einmal:
            einmal.append(1)
            raise OSError("voll")
        return echt(*a, **k)
    monkeypatch.setattr(ziel, stelle, kaputt)
    with pytest.raises(OSError):
        PG.switch(im, "Spiel", gid, live)
    inst = im.instances_path() / "Spiel"
    assert einmal and PG.current(im.load_instance("Spiel")) == "main"
    assert [p.name for p in live.iterdir()] == ["Haupt"]
    assert (PG.saves_store(inst, gid) / "Corpo").is_dir() and not PG.swap_pending(inst)
    PG.switch(im, "Spiel", gid, live)
    assert [p.name for p in live.iterdir()] == ["Corpo"]


class _Absturz(BaseException):
    pass


@pytest.mark.parametrize("vorher", [True, False])
@pytest.mark.parametrize("stelle", ["copytree", "_clear", "_copy_contents", "set_group",
                                    "_clear_swap", "_keep_backup2"])
def test_absturz_mitten_im_tausch_verliert_nichts(im, tmp_path, monkeypatch, stelle, vorher):
    """An jeder Stelle hart abgebrochen (vor oder nach dem Schritt): danach liegen
    die Spielstände der geladenen Gruppe richtig, die der anderen in ihrem Lager."""
    live = tmp_path / "live"
    _saves(live, "Haupt")
    gid = _neu(im)
    inst = im.instances_path() / "Spiel"
    _saves(PG.saves_store(inst, gid), "Corpo")
    name = stelle.rstrip("2")
    ziel = {"copytree": PG.shutil, "set_group": im}.get(name, PG)
    echt, rufe = getattr(ziel, name), []

    def bricht(*a, **k):
        rufe.append(1)
        if stelle.endswith("2") and len(rufe) < 4:
            return echt(*a, **k)
        if not vorher:
            echt(*a, **k)
        raise _Absturz
    with monkeypatch.context() as m:
        m.setattr(ziel, name, bricht)
        with pytest.raises(_Absturz):
            PG.switch(im, "Spiel", gid, live)
    PG.recover(im, "Spiel", live)
    geladen = PG.current(im.load_instance("Spiel"))
    meins, anderes = ("Haupt", "Corpo") if geladen == "main" else ("Corpo", "Haupt")
    assert [p.name for p in live.iterdir()] == [meins]
    assert (live / meins / "sav.dat").read_text() == meins * 10
    andere_id = gid if geladen == "main" else "main"
    assert (PG.saves_store(inst, andere_id) / anderes / "sav.dat").read_text() == anderes * 10
    assert not PG.swap_pending(inst) and PG.recover(im, "Spiel", live) is None
    PG.switch(im, "Spiel", andere_id, live)
    assert [p.name for p in live.iterdir()] == [anderes]


# ── Gemeinsame Mod-Dateien ───────────────────────────────────────────

def test_neue_mods_der_anderen_gruppe_sind_hier_keine_zugaenge(im):
    gid = _neu(im)
    inst = im.instances_path() / "Spiel"
    idata = im.load_instance("Spiel")
    write_global_modlist(_gruppe(im, gid).profiles, ["NurCorpo", "ModA"])
    assert PG.foreign_mods(inst, idata) == {"NurCorpo"}
    assert set(PG.users_of(inst, idata, ["ModA", "ModB"], PG.others(inst, idata))) == {"ModA"}


def test_neues_framework_ist_in_den_anderen_gruppen_aus(im):
    gid = _neu(im)
    inst = im.instances_path() / "Spiel"
    framework_store.ensure_listed(inst, "Codeware")
    PG.framework_off_elsewhere(inst, "Codeware")
    assert framework_store.is_enabled(inst, "Codeware") is True
    assert dict(framework_store.read_list_in(_gruppe(im, gid).profiles)) == {
        "CET": True, "Codeware": False}


def test_umbenennen_zieht_in_den_anderen_gruppen_mit(im):
    from anvil.core.mod_metadata import read_meta_ini, write_meta_ini
    gid = _neu(im, copy=True)
    inst = im.instances_path() / "Spiel"
    mods = inst / ".mods"
    (mods / "ModA_de").mkdir()
    write_meta_ini(mods / "ModA_de", {"translationOf": "ModA"})
    write_global_modlist(_gruppe(im, gid).profiles, ["ModA", "ModA_de"])
    alle = PG.groups(inst)
    PG.find(alle, gid).values["preset_separator"] = "ModA"
    PG._save(inst, alle)
    (mods / "ModA").rename(mods / "ModA2")
    PG.follow_rename(inst, im.load_instance("Spiel"), "ModA", "ModA2", set())
    assert read_global_modlist(_gruppe(im, gid).profiles) == ["ModA2", "ModA_de"]
    assert read_meta_ini(mods / "ModA_de").get("translationOf") == "ModA2"
    assert PG.find(PG.groups(inst), gid).values["preset_separator"] == "ModA2"


def test_loeschen_sichert_und_gibt_mods_ausgeschaltet_ab(im, tmp_path):
    gid = _neu(im)
    inst = im.instances_path() / "Spiel"
    (inst / ".mods" / "NurCorpo").mkdir()
    (inst / ".mods" / "Leer_separator").mkdir()
    write_global_modlist(_gruppe(im, gid).profiles, ["NurCorpo", "Leer_separator", "ModA"])
    _saves(PG.saves_store(inst, gid), "Corpo")
    ziel = PG.delete(im, "Spiel", gid)
    assert (ziel / ".saves" / "Corpo" / "sav.dat").is_file() and (ziel / ".profiles").is_dir()
    assert [g.id for g in PG.groups(inst)] == ["main"]
    assert "NurCorpo" in read_global_modlist(_pfade(im).profiles)
    assert (inst / ".mods" / "NurCorpo").is_dir() and not (inst / ".mods" / "Leer_separator").exists()


def test_erste_und_geladene_gruppe_nicht_loeschbar(im):
    gid = _neu(im)
    PG.switch(im, "Spiel", gid, None)
    for g in ("main", gid, "gibtsnicht"):
        with pytest.raises(ValueError):
            PG.delete(im, "Spiel", g)


def test_umbenennen_und_zuletzt_gespielt(im):
    inst = im.instances_path() / "Spiel"
    _neu(im)
    PG.rename(inst, "main", "Straßenkind")
    PG.played(inst, im.load_instance("Spiel"))
    g = PG.groups(inst)[0]
    assert g.name == "Straßenkind" and g.last_played
    assert PG.first_name(inst) == "Straßenkind"
    assert json.loads((inst / ".gruppen" / "state.json").read_text())["version"] == 1


# ── Befunde der Prüfer ───────────────────────────────────────────────

def test_ohne_spielstand_ordner_kein_wechsel_wenn_staende_eingelagert_sind(im, tmp_path):
    gid = _neu(im)
    _saves(PG.saves_store(im.instances_path() / "Spiel", gid), "Corpo")
    with pytest.raises(OSError):
        PG.switch(im, "Spiel", gid, None)
    assert PG.current(im.load_instance("Spiel")) == "main"


def test_kopie_kommt_mit_loesch_marken_der_schicht_klar(im):
    import os
    import stat
    marke = im.instances_path() / "Spiel" / ".overwrite" / "geloescht.txt"
    try:
        os.mknod(marke, stat.S_IFCHR | 0o600, os.makedev(0, 0))
    except OSError:
        pytest.skip("Dateisystem kann keine Lösch-Marken")
    kopie = _gruppe(im, _neu(im, copy=True)).overwrite / "geloescht.txt"
    assert stat.S_ISCHR(kopie.lstat().st_mode)


@pytest.mark.parametrize("neuer", [True, False])
def test_inzwischen_gespieltes_wird_gemeldet(im, tmp_path, neuer):
    import shutil
    live = tmp_path / "live"
    _saves(live, "Haupt")
    gid = _neu(im)
    inst = im.instances_path() / "Spiel"
    shutil.copytree(live, PG.saves_store(inst, "main"))
    PG._mark_swap(inst, {"from": "main", "to": gid})
    if neuer:
        _saves(live, "Neuer")
    ort = PG.recover(im, "Spiel", live)
    assert [p.name for p in live.iterdir()] == ["Haupt"]
    assert (ort is not None) == neuer
    if neuer:
        assert (ort / "Neuer" / "sav.dat").is_file()


def test_abbruch_beim_aufraeumen_nach_der_reparatur(im, tmp_path, monkeypatch):
    import shutil
    live = tmp_path / "live"
    _saves(live, "Haupt", "Zwei")
    gid = _neu(im)
    inst = im.instances_path() / "Spiel"
    shutil.copytree(live, PG.saves_store(inst, "main"))
    PG._mark_swap(inst, {"from": "main", "to": gid})
    echt = shutil.rmtree

    def halb(pfad, *a, **k):
        if Path(pfad).name.startswith(".saves") and Path(pfad).is_dir():
            echt(Path(pfad) / "Haupt")
            raise _Absturz
        return echt(pfad, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(PG.shutil, "rmtree", halb)
        with pytest.raises(_Absturz):
            PG.recover(im, "Spiel", live)
    PG.recover(im, "Spiel", live)
    assert sorted(p.name for p in live.iterdir()) == ["Haupt", "Zwei"]
    PG.switch(im, "Spiel", gid, live)
    PG.switch(im, "Spiel", "main", live)
    assert sorted(p.name for p in live.iterdir()) == ["Haupt", "Zwei"]


def test_spiel_einstellungen_bleiben_je_gruppe(tmp_path):
    from anvil.core import profile_settings as S
    ini = tmp_path / "live" / "game.ini"
    ini.parent.mkdir()
    ini.write_text("A")
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    S.claim([ini], a)
    assert S.switch_profile_settings([ini], b, b) == []
    ini.write_text("B")
    S.claim([ini], a)       # nur, wenn noch niemand eingetragen ist
    assert S.switch_profile_settings([ini], a, a) == []
    assert ini.read_text() == "A"


def test_framework_version_gilt_fuer_alle_gruppen(im):
    from anvil.core import framework_state as F
    gid = _neu(im)
    inst = im.instances_path() / "Spiel"
    F.set_entry(inst, "CET", version="2.0", active=False)
    dort = json.loads((_gruppe(im, gid).profiles / "framework_state.json").read_text())
    assert dort["CET"] == {"version": "2.0"}
    F.remove(inst, "CET")
    assert "CET" not in json.loads((_gruppe(im, gid).profiles / "framework_state.json").read_text())


def test_sicherung_laesst_mods_anderer_gruppen_in_ruhe(im, tmp_path):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    gid = _neu(im)
    inst = im.instances_path() / "Spiel"
    for n in ("NurCorpo", "ModA"):
        (inst / ".mods" / n).mkdir(exist_ok=True)
        (inst / ".mods" / n / "meta.ini").write_text("[General]\nversion=1\n")
    write_global_modlist(_gruppe(im, gid).profiles, ["NurCorpo"])
    p = _pfade(im)
    create_backup_zip(tmp_path / "b.zip", inst, p.profiles, p.mods)
    for n in ("NurCorpo", "ModA"):
        (inst / ".mods" / n / "meta.ini").write_text("[General]\nversion=3\n")
    restore_backup_zip(tmp_path / "b.zip", inst, p.profiles, p.mods)
    assert "version=3" in (inst / ".mods" / "NurCorpo" / "meta.ini").read_text()
    assert "version=1" in (inst / ".mods" / "ModA" / "meta.ini").read_text()


def test_crash_helper_sieht_nur_die_geladene_gruppe(im):
    from anvil.core.crash import archive, sessions
    inst = im.instances_path() / "Spiel"
    base = archive.base_dir(inst)
    for n, extra in {"a": {}, "b": {"group": "main"}, "c": {"group": "0123abcd"}}.items():
        (base / "sessions" / n).mkdir(parents=True)
        (base / "sessions" / n / "session.json").write_text(json.dumps({"start": 1.0, **extra}))
    assert {s.stamp for s in sessions.load_all(base)} == {"a", "b"}
