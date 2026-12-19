"""Eigene Ladereihenfolge pro Profil."""

import json
import zipfile
from pathlib import Path

import pytest

from anvil.core.mod_list_io import (
    PROFILE_MODLISTS_MARKER, ensure_profile_modlists, profile_modlists_active,
    put_first_everywhere, read_active_mods, read_global_modlist,
    read_profile_modlist, remove_mod_globally, rename_mod_globally,
    write_active_mods, write_global_modlist, write_profile_modlist,
)

ORDER = ["A_separator", "a1", "a2", "B_separator", "b1"]


@pytest.fixture
def profiles(tmp_path):
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla", "Solo"):
        (d / name).mkdir(parents=True)
    write_global_modlist(d, ORDER)
    return d


# ── Umstellung ───────────────────────────────────────────────────────

def test_umstellung_kopiert_die_gemeinsame_liste_in_jedes_profil(profiles):
    assert not profile_modlists_active(profiles)
    assert ensure_profile_modlists(profiles)
    assert profile_modlists_active(profiles)
    for p in ("Default", "Vanilla", "Solo"):
        assert read_profile_modlist(profiles / p) == ORDER
        assert (profiles / p / "modlist.txt").is_file()
    # Die gemeinsame Liste bleibt fuer aeltere Versionen
    assert read_global_modlist(profiles) == ORDER
    # Nur einmal
    assert not ensure_profile_modlists(profiles)


def test_alte_profil_liste_wird_nicht_gelesen_sondern_beiseitegelegt(profiles):
    """Aus Versionen vor der gemeinsamen Liste -- sie gilt laengst nicht mehr."""
    alt = "# alt\n+b1\n+a1\n"
    (profiles / "Vanilla" / "modlist.txt").write_text(alt)
    assert read_profile_modlist(profiles / "Vanilla") == ORDER
    ensure_profile_modlists(profiles)
    assert read_profile_modlist(profiles / "Vanilla") == ORDER
    assert (profiles / "Vanilla" / "modlist.txt.old").read_text() == alt


def test_ohne_umstellung_gilt_die_gemeinsame_liste(profiles):
    (profiles / "Solo" / "modlist.txt").write_text("+b1\n")
    assert read_profile_modlist(profiles / "Solo") == ORDER


def test_profil_ohne_eigene_datei_liest_die_gemeinsame(profiles):
    ensure_profile_modlists(profiles)
    (profiles / "Neu").mkdir()
    assert read_profile_modlist(profiles / "Neu") == ORDER


def test_gescheiterte_umstellung_markiert_nichts(profiles, monkeypatch):
    import anvil.core.mod_list_io as io
    monkeypatch.setattr(io, "_write_list", lambda *_a: False)
    assert not ensure_profile_modlists(profiles)
    assert not (profiles / PROFILE_MODLISTS_MARKER).exists()


def test_umstellung_an_marcs_echten_profilen(tmp_path):
    """An einer KOPIE der echten Profile: kein Profil wird leer, nichts
    aendert sich im Spiel."""
    import shutil
    quelle = Path.home() / ".anvil-organizer" / "instances" / "Cyberpunk 2077" / ".profiles"
    if not (quelle / "modlist.txt").is_file():
        pytest.skip("keine echte Instanz")
    if profile_modlists_active(quelle):
        pytest.skip("echte Instanz ist schon umgestellt")
    kopie = tmp_path / ".profiles"
    shutil.copytree(quelle, kopie, symlinks=True)
    vorher = read_global_modlist(kopie)
    aktiv = {p.name: read_active_mods(p) for p in kopie.iterdir() if p.is_dir()}
    ensure_profile_modlists(kopie)
    for name, menge in aktiv.items():
        assert read_profile_modlist(kopie / name) == vorher, name
        assert read_active_mods(kopie / name) == menge, name
        # Was ins Spiel ginge, in derselben Reihenfolge wie vorher
        assert ([n for n in read_profile_modlist(kopie / name) if n in menge]
                == [n for n in vorher if n in menge]), name
    assert read_global_modlist(kopie) == vorher
    # Das Original ist unberuehrt
    assert not (quelle / PROFILE_MODLISTS_MARKER).exists()


# ── Schreiben ────────────────────────────────────────────────────────

def test_umsortieren_aendert_nur_dieses_profil(profiles):
    ensure_profile_modlists(profiles)
    neu = ["B_separator", "b1", "A_separator", "a2", "a1"]
    write_profile_modlist(profiles / "Vanilla", neu)
    assert read_profile_modlist(profiles / "Vanilla") == neu
    assert read_profile_modlist(profiles / "Solo") == ORDER
    assert read_profile_modlist(profiles / "Default") == ORDER
    assert read_global_modlist(profiles) == ORDER


def test_default_schreibt_die_gemeinsame_liste_mit(profiles):
    neu = ["a1", "A_separator", "a2", "B_separator", "b1"]
    write_profile_modlist(profiles / "Default", neu)
    assert read_global_modlist(profiles) == neu
    assert read_profile_modlist(profiles / "Vanilla") == ORDER


def test_schreiben_stellt_vorher_um(profiles):
    (profiles / "Solo" / "modlist.txt").write_text("+alt\n")
    write_profile_modlist(profiles / "Vanilla", ["a1"] + ORDER[:1] + ORDER[2:])
    assert profile_modlists_active(profiles)
    assert read_profile_modlist(profiles / "Solo") == ORDER


def test_neue_mod_kommt_in_den_anderen_profilen_nach_oben(profiles):
    ensure_profile_modlists(profiles)
    write_profile_modlist(profiles / "Vanilla",
                          ["A_separator", "a1", "Neu", "a2", "B_separator", "b1"])
    for p in ("Default", "Solo"):
        assert read_profile_modlist(profiles / p) == ["Neu"] + ORDER
        assert "Neu" not in read_active_mods(profiles / p)
    assert read_global_modlist(profiles) == ["Neu"] + ORDER


def test_neuer_trenner_kommt_in_den_anderen_profilen_nach_unten(profiles):
    """Oben zoege er die Mods des anderen Profils unter sich."""
    ensure_profile_modlists(profiles)
    write_profile_modlist(profiles / "Vanilla",
                          ["C_separator"] + ORDER)
    assert read_profile_modlist(profiles / "Solo") == ORDER + ["C_separator"]


def test_ohne_weitergeben_bleiben_die_anderen(profiles):
    ensure_profile_modlists(profiles)
    write_profile_modlist(profiles / "Vanilla", ["Neu"] + ORDER, propagate=False)
    assert read_profile_modlist(profiles / "Solo") == ORDER


def test_umbenennen_und_loeschen_in_jedem_profil(profiles):
    ensure_profile_modlists(profiles)
    write_profile_modlist(profiles / "Vanilla", ["b1", "a1", "a2"])
    write_active_mods(profiles / "Vanilla", {"a1"})
    rename_mod_globally(profiles, "a1", "a1 neu")
    assert read_profile_modlist(profiles / "Vanilla")[1] == "a1 neu"
    assert "a1 neu" in read_profile_modlist(profiles / "Solo")
    assert "a1 neu" in read_global_modlist(profiles)
    assert read_active_mods(profiles / "Vanilla") == {"a1 neu"}
    remove_mod_globally(profiles, "a1 neu")
    for p in ("Default", "Vanilla", "Solo"):
        assert "a1 neu" not in read_profile_modlist(profiles / p)
    assert "a1 neu" not in read_global_modlist(profiles)


def test_ganz_nach_oben_ueberall(profiles):
    ensure_profile_modlists(profiles)
    write_profile_modlist(profiles / "Solo", ["b1", "a1"], propagate=False)
    put_first_everywhere(profiles, "_merged_")
    assert read_profile_modlist(profiles / "Solo") == ["_merged_", "b1", "a1"]
    assert read_profile_modlist(profiles / "Default")[0] == "_merged_"
    assert read_global_modlist(profiles)[0] == "_merged_"


# ── Ausrollen liest die Liste des Profils ────────────────────────────

def test_ausrollen_folgt_der_reihenfolge_des_profils(tmp_path):
    from anvil.core.mod_deployer import ModDeployer
    inst = tmp_path / "inst"
    spiel = tmp_path / "spiel"
    spiel.mkdir()
    for mod in ("Oben", "Unten"):
        ziel = inst / ".mods" / mod / "data"
        ziel.mkdir(parents=True)
        (ziel / "gleich.txt").write_text(mod)
    profiles = inst / ".profiles"
    for p in ("Default", "Andere"):
        (profiles / p).mkdir(parents=True)
        write_active_mods(profiles / p, {"Oben", "Unten"})
    write_global_modlist(profiles, ["Oben", "Unten"])
    ensure_profile_modlists(profiles)
    write_profile_modlist(profiles / "Andere", ["Unten", "Oben"])

    for profil, gewinner in (("Default", "Oben"), ("Andere", "Unten")):
        d = ModDeployer(inst, spiel, profile_name=profil)
        assert d.deploy().success
        assert (spiel / "data" / "gleich.txt").read_text() == gewinner, profil
        assert d.purge().success


# ── Sicherung ────────────────────────────────────────────────────────

def _mods(tmp_path, namen):
    mods = tmp_path / ".mods"
    for n in namen:
        (mods / n).mkdir(parents=True, exist_ok=True)
    return mods


def test_sicherung_nimmt_jede_profil_liste_mit(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    mods = _mods(tmp_path, ORDER)
    ensure_profile_modlists(profiles)
    eigen = ["B_separator", "b1", "A_separator", "a1", "a2"]
    write_profile_modlist(profiles / "Vanilla", eigen)
    ziel = tmp_path / "s.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)
    with zipfile.ZipFile(ziel) as zf:
        assert json.loads(zf.read("anvil-backup.json"))["version"] == 3
        assert "profiles/Vanilla/modlist.txt" in zf.namelist()
        assert "profiles/modlist.txt" in zf.namelist()
    write_profile_modlist(profiles / "Vanilla", ORDER)
    write_profile_modlist(profiles / "Solo", list(reversed(ORDER)))
    restore_backup_zip(ziel, tmp_path, profiles, mods)
    assert read_profile_modlist(profiles / "Vanilla") == eigen
    assert read_profile_modlist(profiles / "Solo") == ORDER
    assert read_profile_modlist(profiles / "Default") == ORDER
    assert read_global_modlist(profiles) == ORDER


def test_sicherung_vor_der_umstellung_gilt_fuer_alle_profile(tmp_path, profiles):
    """Eine aeltere Sicherung kennt nur die gemeinsame Liste."""
    from anvil.core.backup_io import restore_backup_zip
    mods = _mods(tmp_path, ORDER)
    ensure_profile_modlists(profiles)
    write_profile_modlist(profiles / "Vanilla", list(reversed(ORDER)))
    ziel = tmp_path / "alt.zip"
    with zipfile.ZipFile(ziel, "w") as zf:
        zf.writestr("anvil-backup.json", '{"version": 2}')
        zf.writestr("profiles/modlist.txt", "+b1\n+B_separator\n+a1\n")
    restore_backup_zip(ziel, tmp_path, profiles, mods)
    for p in ("Default", "Vanilla", "Solo"):
        liste = read_profile_modlist(profiles / p)
        gesichert = [n for n in liste if n in ("b1", "B_separator", "a1")]
        assert gesichert == ["b1", "B_separator", "a1"], p
        assert sorted(liste) == sorted(ORDER), p


def test_sehr_alte_profil_liste_in_der_sicherung_wird_uebergangen(tmp_path, profiles):
    from anvil.core.backup_io import restore_backup_zip
    mods = _mods(tmp_path, ORDER)
    ensure_profile_modlists(profiles)
    ziel = tmp_path / "uralt.zip"
    with zipfile.ZipFile(ziel, "w") as zf:
        zf.writestr("profiles/Vanilla/modlist.txt", "+b1\n+a1\n")
        zf.writestr("profiles/Vanilla/active_mods.json", '["a1"]')
    restore_backup_zip(ziel, tmp_path, profiles, mods)
    assert read_profile_modlist(profiles / "Vanilla") == ORDER


def test_sicherung_vor_der_umstellung_hat_keine_alten_profil_listen(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip
    (profiles / "Vanilla" / "modlist.txt").write_text("+b1\n")
    ziel = tmp_path / "s.zip"
    create_backup_zip(ziel, tmp_path, profiles, _mods(tmp_path, ORDER))
    with zipfile.ZipFile(ziel) as zf:
        assert "profiles/Vanilla/modlist.txt" not in zf.namelist()


# ── Hauptfenster ─────────────────────────────────────────────────────

def test_start_stellt_um_und_sichert_vorher(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.instance_paths import resolve_instance_paths
        from anvil.core.mod_list_io import (
            write_global_modlist, read_profile_modlist, profile_modlists_active)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Vanilla"):
            (profiles / p).mkdir(parents=True)
        for n in ("A", "B"):
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, ["B", "A"])
        paths = resolve_instance_paths(inst, {})
        fenster._switch_to_profile_orders(inst, paths)
        ergebnis["sicherungen"] = len(list(paths.backups.glob("backup_*.zip")))
        ergebnis["aktiv"] = profile_modlists_active(profiles)
        ergebnis["vanilla"] = read_profile_modlist(profiles / "Vanilla")
        fenster._switch_to_profile_orders(inst, paths)
        ergebnis["einmal"] = len(list(paths.backups.glob("backup_*.zip")))
    """)
    assert ergebnis["sicherungen"] == 1
    assert ergebnis["aktiv"]
    assert ergebnis["vanilla"] == ["B", "A"]
    assert ergebnis["einmal"] == 1


def test_profilwechsel_zeigt_die_reihenfolge_des_profils(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.mod_list_io import (
            write_global_modlist, read_profile_modlist, read_active_mods,
            write_active_mods)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Vanilla"):
            (profiles / p).mkdir(parents=True)
        order = ["A_separator", "a1", "a2", "B_separator", "b1"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
        write_active_mods(profiles / "Default", {"a1", "b1"})
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        model = fenster._mod_list_view.source_model()
        zeilen = lambda: [r.folder_name for r in model._rows]
        fenster._on_profile_changed("Vanilla")
        # b1 nach ganz oben
        assert model._move_single_row(zeilen().index("b1"), 0)
        ergebnis["vanilla"] = zeilen()
        fenster._on_profile_changed("Default")
        ergebnis["default"] = zeilen()
        fenster._on_profile_changed("Vanilla")
        ergebnis["vanilla_wieder"] = zeilen()

        # Neues Profil: Reihenfolge wie Default, nichts an
        fenster._on_profile_created("Neu")
        ergebnis["neu"] = read_profile_modlist(profiles / "Neu")
        ergebnis["neu_aktiv"] = sorted(read_active_mods(profiles / "Neu"))
        ergebnis["neu_zeilen_an"] = [r.folder_name for r in model._rows
                                     if r.enabled and not r.is_separator]
    """)
    order = ["A_separator", "a1", "a2", "B_separator", "b1"]
    assert ergebnis["vanilla"][0] == "b1"
    assert ergebnis["default"] == order
    assert ergebnis["vanilla_wieder"] == ergebnis["vanilla"]
    assert ergebnis["neu"] == order
    assert ergebnis["neu_aktiv"] == []
    assert ergebnis["neu_zeilen_an"] == []


def test_wechsel_nach_default_teilt_nach_der_reihenfolge_von_default(hauptfenster_prozess):
    """In Vanilla steht Gfx unter dem geteilten Trenner, in Default nicht.
    Beim Wechsel nach Default darf Gfx nicht in Leicht angehen."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import (
            write_global_modlist, write_profile_modlist, read_active_mods,
            ensure_profile_modlists, read_profile_modlist)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Vanilla", "Leicht"):
            (profiles / p).mkdir(parents=True)
        order = ["Opt_separator", "Opt1", "Gfx_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
        ensure_profile_modlists(profiles)
        from anvil.core.mod_list_io import write_active_mods
        write_active_mods(profiles / "Default", {"Opt1", "Gfx"})
        write_profile_modlist(profiles / "Vanilla",
                              ["Opt_separator", "Opt1", "Gfx", "Gfx_separator"])
        sm.save_shared(profiles, sm.SharedMods(separators={"Opt_separator": ["Leicht"]}))
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Vanilla"
        fenster._reload_mod_list()
        ergebnis["vorher"] = sorted(read_active_mods(profiles / "Leicht"))
        leicht = read_profile_modlist(profiles / "Leicht")
        fenster._on_profile_changed("Default")
        ergebnis["nachher"] = sorted(read_active_mods(profiles / "Leicht"))
        ergebnis["leicht_gleich"] = read_profile_modlist(profiles / "Leicht") == leicht
        fenster._on_profile_changed("Vanilla")
        ergebnis["zurueck"] = sorted(read_active_mods(profiles / "Leicht"))
    """)
    assert ergebnis["vorher"] == ["Opt1"]
    assert ergebnis["nachher"] == ["Opt1"]
    assert ergebnis["leicht_gleich"]
    assert ergebnis["zurueck"] == ["Opt1"]


def test_neuer_ordner_geht_in_anderen_profilen_nicht_an(hauptfenster_prozess):
    """Von Hand nach .mods kopiert: im offenen Profil neu, in den anderen
    oben und aus."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.mod_list_io import (
            write_global_modlist, read_profile_modlist, read_active_mods,
            ensure_profile_modlists)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Vanilla"):
            (profiles / p).mkdir(parents=True)
        for n in ("A", "B", "C"):
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, ["A", "B"])
        ensure_profile_modlists(profiles)
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        ergebnis["vanilla_liste"] = read_profile_modlist(profiles / "Vanilla")
        fenster._on_profile_changed("Vanilla")
        model = fenster._mod_list_view.source_model()
        ergebnis["c_an"] = next(r.enabled for r in model._rows if r.folder_name == "C")
        ergebnis["vanilla_aktiv"] = sorted(read_active_mods(profiles / "Vanilla"))
    """)
    assert ergebnis["vanilla_liste"] == ["C", "A", "B"]
    assert ergebnis["c_an"] is False
    assert "C" not in ergebnis["vanilla_aktiv"]


def test_aeltere_version_hat_die_gemeinsame_liste_geaendert(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.instance_paths import resolve_instance_paths
        from anvil.core.mod_list_io import (
            write_global_modlist, read_profile_modlist, ensure_profile_modlists)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Vanilla"):
            (profiles / p).mkdir(parents=True)
        for n in ("A", "B", "C"):
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, ["A", "B"])
        ensure_profile_modlists(profiles)
        # Die alte Version sortiert um und installiert C (schreibt die Datei
        # selbst, an Anvils Merker vorbei)
        (profiles / "modlist.txt").write_text("+C\\n+B\\n+A\\n")
        paths = resolve_instance_paths(inst, {})
        fenster._switch_to_profile_orders(inst, paths)
        ergebnis["default"] = read_profile_modlist(profiles / "Default")
        ergebnis["vanilla"] = read_profile_modlist(profiles / "Vanilla")
        ergebnis["sicherungen"] = len(list(paths.backups.glob("backup_*.zip")))
        fenster._switch_to_profile_orders(inst, paths)
        ergebnis["einmal"] = len(list(paths.backups.glob("backup_*.zip")))
    """)
    assert ergebnis["default"] == ["C", "B", "A"]
    assert ergebnis["vanilla"] == ["C", "A", "B"]
    assert ergebnis["sicherungen"] == 1
    assert ergebnis["einmal"] == 1


def test_fremde_mods_bleiben_beim_profilwechsel(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.mod_entry import ModEntry
        from anvil.core.mod_list_io import write_global_modlist
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Vanilla"):
            (profiles / p).mkdir(parents=True)
        (inst / ".mods" / "A").mkdir(parents=True)
        write_global_modlist(profiles, ["A"])
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        fenster._current_mod_entries.append(
            ModEntry(name="handkopiert.archive", is_foreign=True))
        fenster._on_profile_changed("Vanilla")
        ergebnis["fremd"] = [e.name for e in fenster._current_mod_entries if e.is_foreign]
        ergebnis["prioritaeten"] = [e.priority for e in fenster._current_mod_entries]
    """)
    assert ergebnis["fremd"] == ["handkopiert.archive"]
    assert ergebnis["prioritaeten"] == list(range(len(ergebnis["prioritaeten"])))


def test_geteiltes_preset_wird_nur_herausgenommen(monkeypatch):
    from types import SimpleNamespace
    from anvil.core.mod_entry import ModEntry
    from anvil.mainwindow import MainWindow
    import anvil._mainwindow.presets as pr
    spaeter = []
    monkeypatch.setattr(pr.QTimer, "singleShot", lambda _ms, fn: spaeter.append(fn))
    heraus, geschrieben = [], []
    preset = ModEntry(name="Preset", enabled=True)
    f = SimpleNamespace(
        _shared_forced={"Preset"}, _current_mod_entries=[preset],
        _take_out_here=lambda namen: heraus.extend(namen) or namen,
        _write_current_modlist=lambda: geschrieben.append(1),
        _load_preset_section=lambda *_a: None,
        _current_plugin=None, _preset_namen={"Preset"})
    MainWindow._on_preset_toggled(f, "Preset", False)
    # Erst nach dem Signal des Baums -- das Herausnehmen baut die Listen neu
    assert heraus == []
    for fn in spaeter:
        fn()
    # Aus Default geteilt: nur aus diesem Profil heraus, nicht selbst schreiben
    assert heraus == ["Preset"]
    assert geschrieben == []
    spaeter.clear()
    MainWindow._on_preset_toggled(f, "Preset", True)
    for fn in spaeter:
        fn()
    assert heraus == ["Preset"]


def test_spaeter_angelegtes_profil_behaelt_seine_reihenfolge(tmp_path, profiles):
    """Die Sicherung kennt das Profil nicht -- es bekommt nicht die von Default."""
    import shutil
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    mods = _mods(tmp_path, ORDER)
    shutil.rmtree(profiles / "Solo")
    ensure_profile_modlists(profiles)
    ziel = tmp_path / "s.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)
    (profiles / "Solo").mkdir()
    eigen = list(reversed(ORDER))
    write_profile_modlist(profiles / "Solo", eigen)
    restore_backup_zip(ziel, tmp_path, profiles, mods)
    assert read_profile_modlist(profiles / "Solo") == eigen


def test_neu_angelegte_gemeinsame_liste_wird_nicht_uebernommen(hauptfenster_prozess):
    """Fehlt .profiles/modlist.txt, legt Anvil sie alphabetisch an -- das ist
    keine Aenderung einer alten Version, Default behaelt seine Reihenfolge."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.instance_paths import resolve_instance_paths
        from anvil.core.mod_list_io import (
            write_global_modlist, read_profile_modlist, read_global_modlist,
            ensure_profile_modlists, ensure_global_modlist)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        for n in ("A", "B"):
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, ["B", "A"])
        ensure_profile_modlists(profiles)
        (profiles / "modlist.txt").unlink()
        ensure_global_modlist(profiles, inst / ".mods")
        paths = resolve_instance_paths(inst, {})
        fenster._switch_to_profile_orders(inst, paths)
        ergebnis["default"] = read_profile_modlist(profiles / "Default")
        ergebnis["gemeinsam"] = read_global_modlist(profiles)
        ergebnis["sicherungen"] = len(list(paths.backups.glob("backup_*.zip")))
    """)
    assert ergebnis["default"] == ["B", "A"]
    assert ergebnis["gemeinsam"] == ["B", "A"]
    assert ergebnis["sicherungen"] == 0


def test_gescheiterte_umstellung_schreibt_wie_vorher_die_gemeinsame(profiles, monkeypatch):
    import anvil.core.mod_list_io as io
    monkeypatch.setattr(io, "ensure_profile_modlists", lambda _d: False)
    write_profile_modlist(profiles / "Vanilla", ["b1", "a1"])
    assert read_global_modlist(profiles) == ["b1", "a1"]
    assert not (profiles / "Vanilla" / "modlist.txt").exists()


def test_overlay_und_grb_lesen_die_reihenfolge_des_profils(tmp_path):
    from anvil.core.grb_deployer import GRBDeployer
    from anvil.core.overlay_staging import OverlayStage
    inst = tmp_path / "inst"
    profiles = inst / ".profiles"
    for p in ("Default", "Andere"):
        (profiles / p).mkdir(parents=True)
        write_active_mods(profiles / p, {"a1", "b1"})
    for n in ORDER:
        (inst / ".mods" / n).mkdir(parents=True)
    write_global_modlist(profiles, ORDER)
    ensure_profile_modlists(profiles)
    eigen = ["B_separator", "b1", "A_separator", "a1", "a2"]
    write_profile_modlist(profiles / "Andere", eigen)

    stage = OverlayStage(inst / ".mods", profiles, "Andere",
                         separator_deploy_paths={"B_separator": "woanders"})
    assert stage.enabled_mods() == ["b1", "a1"]
    # a2 steht in Andere unter A, in Default unter A -- b1 unter B; dazu
    # eine Mod, die je Profil unter einem anderen Trenner steht
    write_profile_modlist(profiles / "Andere",
                          ["B_separator", "b1", "a2", "A_separator", "a1"])
    assert stage._separator_map()["a2"] == "B_separator"
    assert OverlayStage(inst / ".mods", profiles, "Default",
                        separator_deploy_paths={"B_separator": "x"}
                        )._separator_map()["a2"] == "A_separator"
    assert OverlayStage(inst / ".mods", profiles, "Default").enabled_mods() == ["a1", "b1"]
    grb = GRBDeployer(inst, tmp_path / "spiel", "Andere")
    assert grb._ordered_active_mods() == ["b1", "a1"]


def test_wiederherstellen_meldet_nicht_geschriebene_profil_liste(tmp_path, profiles):
    from anvil.core.backup_io import RestoreError, create_backup_zip, restore_backup_zip
    mods = _mods(tmp_path, ORDER)
    ensure_profile_modlists(profiles)
    write_profile_modlist(profiles / "Vanilla", list(reversed(ORDER)))
    ziel = tmp_path / "s.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)
    write_profile_modlist(profiles / "Vanilla", ORDER)
    # Geschrieben wird ueber eine Zwischendatei -- gesperrt sein muss der Ordner
    gesperrt = profiles / "Vanilla"
    gesperrt.chmod(0o555)
    try:
        with pytest.raises(RestoreError) as fehler:
            restore_backup_zip(ziel, tmp_path, profiles, mods)
    finally:
        gesperrt.chmod(0o755)
    assert fehler.value.teilweise


def test_neues_profil_bekommt_was_default_nicht_kennt_oben_und_aus(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.mod_list_io import (
            write_global_modlist, read_profile_modlist, read_active_mods,
            ensure_profile_modlists, write_profile_modlist)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Vanilla"):
            (profiles / p).mkdir(parents=True)
        for n in ("A", "B", "C"):
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, ["A", "B"])
        ensure_profile_modlists(profiles)
        write_profile_modlist(profiles / "Vanilla", ["A", "C", "B"], propagate=False)
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Vanilla"
        fenster._reload_mod_list()
        # Default kennt C hier noch nicht (eben erst in Vanilla dazugekommen)
        write_profile_modlist(profiles / "Default", ["A", "B"], propagate=False)
        fenster._on_profile_created("Neu")
        ergebnis["neu"] = read_profile_modlist(profiles / "Neu")
        ergebnis["aktiv"] = sorted(read_active_mods(profiles / "Neu"))
    """)
    assert ergebnis["neu"][0] == "C"
    assert sorted(ergebnis["neu"]) == ["A", "B", "C"]
    assert ergebnis["aktiv"] == []


def test_merker_erkennt_nur_fremde_aenderungen(profiles):
    from anvil.core.mod_list_io import shared_changed_elsewhere
    ensure_profile_modlists(profiles)
    assert not shared_changed_elsewhere(profiles)
    write_profile_modlist(profiles / "Default", list(reversed(ORDER)))
    assert not shared_changed_elsewhere(profiles)
    # Leer oder kaputt ist keine Aenderung einer alten Version
    (profiles / "modlist.txt").write_text("")
    assert not shared_changed_elsewhere(profiles)
    (profiles / "modlist.txt").write_text("+b1\n+a1\n")
    assert shared_changed_elsewhere(profiles)
    # Kaputte oder alte Markierung: lieber nichts uebernehmen
    for inhalt in ("{kaputt", '{"version": 1}', "[]"):
        (profiles / PROFILE_MODLISTS_MARKER).write_text(inhalt)
        assert not shared_changed_elsewhere(profiles), inhalt


def test_profil_ohne_eigene_liste_bekommt_eine(profiles):
    from anvil.core.mod_list_io import fill_missing_profile_modlists
    ensure_profile_modlists(profiles)
    (profiles / "Neu").mkdir()
    import anvil.core.mod_list_io as io
    # Default weicht von der gemeinsamen Liste ab (ihr Schreiben scheiterte)
    io._write_list(profiles / "Default" / "modlist.txt", list(reversed(ORDER)))
    assert fill_missing_profile_modlists(profiles) == ["Neu"]
    assert read_profile_modlist(profiles / "Neu") == list(reversed(ORDER))
    write_profile_modlist(profiles / "Default", ORDER)
    assert read_profile_modlist(profiles / "Neu") == list(reversed(ORDER))


def test_sicherung_mit_sehr_alter_dateizeit(tmp_path, profiles):
    import os
    from anvil.core.backup_io import create_backup_zip
    mods = _mods(tmp_path, ["alt"])
    meta = mods / "alt" / "meta.ini"
    meta.write_text("[General]\n")
    os.utime(meta, (0, 0))
    create_backup_zip(tmp_path / "s.zip", tmp_path, profiles, mods)


def test_handkopierter_ordner_bleibt_beim_naechsten_start_an(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.mod_list_io import (
            write_global_modlist, read_active_mods, ensure_profile_modlists)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        for n in ("A", "C"):
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, ["A"])
        ensure_profile_modlists(profiles)
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        ergebnis["aktiv"] = sorted(read_active_mods(profiles / "Default"))
        fenster._reload_mod_list()
        model = fenster._mod_list_view.source_model()
        ergebnis["c_an"] = next(r.enabled for r in model._rows if r.folder_name == "C")
    """)
    assert "C" in ergebnis["aktiv"]
    assert ergebnis["c_an"] is True


def test_start_schreibt_fehlende_gemeinsame_liste_aus_default_nach(hauptfenster_prozess):
    """Schreibfehler der gemeinsamen Liste: beim Laden aus Default nachgeschrieben,
    nicht umgekehrt."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.instance_paths import resolve_instance_paths
        from anvil.core import mod_list_io as io
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        io.write_global_modlist(profiles, ["A", "B"])
        io.ensure_profile_modlists(profiles)
        # Default schreiben klappt, die gemeinsame Liste nicht
        echt = io.write_global_modlist
        io.write_global_modlist = lambda *_a: False
        io.write_profile_modlist(profiles / "Default", ["B", "A"])
        io.write_global_modlist = echt
        paths = resolve_instance_paths(inst, {})
        fenster._switch_to_profile_orders(inst, paths)
        ergebnis["default"] = io.read_profile_modlist(profiles / "Default")
        ergebnis["gemeinsam"] = io.read_global_modlist(profiles)
    """)
    assert ergebnis["default"] == ["B", "A"]
    assert ergebnis["gemeinsam"] == ["B", "A"]


def test_zweite_umstellung_behaelt_die_erste_alte_liste(profiles):
    (profiles / "Vanilla" / "modlist.txt").write_text("+uralt\n")
    ensure_profile_modlists(profiles)
    (profiles / PROFILE_MODLISTS_MARKER).unlink()
    ensure_profile_modlists(profiles)
    assert (profiles / "Vanilla" / "modlist.txt.old").read_text() == "+uralt\n"


def test_wiederherstellen_ohne_profil_default(tmp_path):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    d = tmp_path / ".profiles"
    (d / "Solo").mkdir(parents=True)
    write_global_modlist(d, ORDER)
    mods = _mods(tmp_path, ORDER)
    ziel = tmp_path / "s.zip"
    create_backup_zip(ziel, tmp_path, d, mods)
    write_global_modlist(d, list(reversed(ORDER)))
    restore_backup_zip(ziel, tmp_path, d, mods)
    assert read_global_modlist(d) == ORDER


def test_geteiltes_preset_stellt_den_bereich_zurueck(monkeypatch):
    from types import SimpleNamespace
    from anvil.core.mod_entry import ModEntry
    from anvil.mainwindow import MainWindow
    import anvil._mainwindow.presets as pr
    monkeypatch.setattr(pr.QTimer, "singleShot", lambda _ms, fn: fn())
    geladen = []
    f = SimpleNamespace(
        _shared_forced={"Preset"}, _current_mod_entries=[ModEntry(name="Preset")],
        _take_out_here=lambda _n: [],
        _load_preset_section=lambda plugin, namen: geladen.append(namen),
        _current_plugin=None, _preset_namen={"Preset"})
    MainWindow._on_preset_toggled(f, "Preset", False)
    assert geladen == [{"Preset"}]


def test_default_reihenfolge_stellt_unbekanntes_oben_ein(tmp_path):
    """Sonst stuende es unter dem letzten Trenner von Default -- ist der
    geteilt, waere es mitgeteilt und ginge an."""
    from types import SimpleNamespace
    from anvil.core.mod_entry import ModEntry
    from anvil.mainwindow import MainWindow
    d = tmp_path / ".profiles"
    for p in ("Default", "Leicht"):
        (d / p).mkdir(parents=True)
    write_global_modlist(d, ORDER)
    ensure_profile_modlists(d)
    eintraege = [ModEntry(name=n, is_separator=n.endswith("_separator"))
                 for n in ["Neu"] + ORDER]
    f = SimpleNamespace(_current_mod_entries=eintraege,
                        _current_instance_path=tmp_path,
                        _current_profile_path=d / "Leicht")
    f._in_default_profile = lambda: MainWindow._in_default_profile(f)
    f._shared_profile = lambda: MainWindow._shared_profile(f)
    assert MainWindow._default_order(f) == ["Neu"] + ORDER


def _start_ablauf(hauptfenster_prozess, vorbereitung, nachher=""):
    return hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.instance_paths import resolve_instance_paths
        from anvil.core import mod_list_io as io
        import anvil.core.backup_io as bio
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        (inst / ".mods" / "A").mkdir(parents=True)
        paths = resolve_instance_paths(inst, {})
        meldungen = []
        fenster._log_panel.add_log = lambda _art, text: meldungen.append(text)
        sicherungen = []
        echt = fenster._backup_before_order_change
        def zaehlen(*a):
            sicherungen.append(1)
            return echt(*a)
        fenster._backup_before_order_change = zaehlen
""" + vorbereitung + """
        fenster._switch_to_profile_orders(inst, paths)
        ergebnis["meldungen"] = meldungen
        ergebnis["sicherungen"] = len(sicherungen)
""" + nachher)


def test_umstellung_ohne_sicherung_sagt_es(hauptfenster_prozess):
    ergebnis = _start_ablauf(hauptfenster_prozess, """
        io.write_global_modlist(profiles, ["A"])
        def kaputt(zip_path, *_a):
            Path(zip_path).write_bytes(b"halb")
            raise ValueError("ZIP does not support timestamps before 1980")
        bio.create_backup_zip = kaputt
""", """
        ergebnis["zips"] = len(list(paths.backups.glob("backup_*.zip")))
""")
    from anvil.core.translator import tr
    assert ergebnis["meldungen"] == [tr("log.profile_orders_created_no_backup")]
    # Die halbe Sicherung bleibt nicht liegen
    assert ergebnis["zips"] == 0


def test_uebernahme_ohne_sicherung_sagt_es(hauptfenster_prozess):
    ergebnis = _start_ablauf(hauptfenster_prozess, """
        io.write_global_modlist(profiles, ["A"])
        io.ensure_profile_modlists(profiles)
        (profiles / "modlist.txt").write_text("+A\\n+B\\n")
        (inst / ".mods" / "B").mkdir()
        def kaputt(*_a):
            raise OSError("voll")
        bio.create_backup_zip = kaputt
""", """
        ergebnis["default"] = io.read_profile_modlist(profiles / "Default")
""")
    from anvil.core.translator import tr
    assert ergebnis["meldungen"] == [tr("log.profile_order_from_old_version_no_backup")]
    assert ergebnis["default"] == ["A", "B"]


def test_leere_instanz_still_und_ohne_sicherung(hauptfenster_prozess):
    ergebnis = _start_ablauf(hauptfenster_prozess, """
        io.write_global_modlist(profiles, [])
""", """
        ergebnis["aktiv"] = io.profile_modlists_active(profiles)
""")
    assert ergebnis["meldungen"] == []
    assert ergebnis["sicherungen"] == 0
    assert ergebnis["aktiv"]


def test_zweiter_start_sichert_nicht_noch_einmal(hauptfenster_prozess):
    ergebnis = _start_ablauf(hauptfenster_prozess, """
        io.write_global_modlist(profiles, ["A"])
""", """
        fenster._switch_to_profile_orders(inst, paths)
        ergebnis["sicherungen_danach"] = len(sicherungen)
""")
    assert ergebnis["sicherungen"] == 1
    assert ergebnis["sicherungen_danach"] == 1


def test_verlinkte_liste_wird_durch_den_link_geschrieben(tmp_path, profiles):
    ensure_profile_modlists(profiles)
    aussen = tmp_path / "aussen.txt"
    (profiles / "Vanilla" / "modlist.txt").rename(aussen)
    (profiles / "Vanilla" / "modlist.txt").symlink_to(aussen)
    write_profile_modlist(profiles / "Vanilla", ["b1", "a1"], propagate=False)
    assert (profiles / "Vanilla" / "modlist.txt").is_symlink()
    assert "+b1" in aussen.read_text()


def test_platz_ohne_vorgaenger_ist_oben():
    from anvil.core.mod_list_io import place_like
    assert place_like(["X_separator", "x1"], ["neu", "A_separator"], ["neu"]) == [
        "neu", "X_separator", "x1"]


def test_sicherung_gleichen_namens_wird_nicht_ueberschrieben(hauptfenster_prozess):
    ergebnis = _start_ablauf(hauptfenster_prozess, """
        from datetime import datetime, timedelta
        io.write_global_modlist(profiles, ["A"])
        io.ensure_profile_modlists(profiles)
        (profiles / "modlist.txt").write_text("+A\\n+B\\n")
        (inst / ".mods" / "B").mkdir()
        paths.backups.mkdir(parents=True)
        jetzt = datetime.now()
        alte = []
        for d in (0, 1, 2):
            z = paths.backups / ("backup_" + (jetzt + timedelta(seconds=d)).strftime(
                "%Y_%m_%d_%H_%M_%S") + ".zip")
            z.write_bytes(b"alt")
            alte.append(z)
""", """
        ergebnis["alt"] = all(z.read_bytes() == b"alt" for z in alte)
""")
    assert ergebnis["alt"]


def test_ganz_nach_oben_laesst_profil_ohne_eigene_liste_bei_default(tmp_path):
    profiles = tmp_path / ".profiles"
    for name in ("Default", "Vanilla"):
        (profiles / name).mkdir(parents=True)
    write_global_modlist(profiles, ["A_separator", "a1", "b1"])
    ensure_profile_modlists(profiles)
    (profiles / "Neu").mkdir()  # von Hand angelegt, noch ohne eigene Liste
    put_first_everywhere(profiles, "_merged_")
    assert not (profiles / "Neu" / "modlist.txt").exists()
    assert read_profile_modlist(profiles / "Neu") == ["_merged_", "A_separator", "a1", "b1"]


def test_weitergeben_traegt_doppelte_namen_nur_einmal_ein(tmp_path):
    profiles = tmp_path / ".profiles"
    for name in ("Default", "Vanilla"):
        (profiles / name).mkdir(parents=True)
    write_global_modlist(profiles, ["a1"])
    ensure_profile_modlists(profiles)
    write_profile_modlist(profiles / "Default", ["neu", "a1", "neu"])
    assert read_profile_modlist(profiles / "Vanilla") == ["neu", "a1"]
