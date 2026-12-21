"""Haupt-Profil und Körper-Gedächtnis."""

import json

from anvil.core import body_memory, main_profile
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist


def _profil(profiles, name, order, on):
    p = profiles / name
    p.mkdir(parents=True)
    (p / "modlist.txt").write_text("".join(f"+{n}\n" for n in order), encoding="utf-8")
    (p / "active_mods.json").write_text(json.dumps(sorted(on)), encoding="utf-8")


def _setup(tmp_path):
    profiles = tmp_path / ".profiles"
    profiles.mkdir()
    # Marker: jedes Profil hat seine eigene Liste
    (profiles / "profile_modlists.json").write_text('{"version": 1}', encoding="utf-8")
    _profil(profiles, "Default",
            ["Wichtig_separator", "Frisur", "Körper A", "Körper B", "Aus"],
            {"Frisur", "Körper A"})
    _profil(profiles, "Gameplay",
            ["Spiel_separator", "Kampf", "Frisur", "Leer_separator", "Nie"],
            {"Kampf", "Frisur"})
    _profil(profiles, "Optik",
            ["Optik_separator", "Licht"], {"Licht"})
    (profiles / "profiles_order.json").write_text(
        json.dumps(["Optik", "Default", "Gameplay"]), encoding="utf-8")
    (profiles / "Default" / "mod_owners.json").write_text(json.dumps({"owners": {
        "Spiel_separator": "Gameplay", "Kampf": "Gameplay", "Leer_separator": "Gameplay",
        "Nie": "Gameplay", "Optik_separator": "Optik", "Licht": "Optik"}}), encoding="utf-8")
    return profiles


def test_default_zuerst_dann_reihenfolge_der_leiste(tmp_path):
    profiles = _setup(tmp_path)
    blocks = main_profile.compute(profiles, ["Gameplay", "Default", "Optik"])
    assert [b.profile for b in blocks] == ["Default", "Optik", "Gameplay"]


def test_nur_eingeschaltete_und_trenner_mit_inhalt(tmp_path):
    profiles = _setup(tmp_path)
    blocks = main_profile.compute(profiles, ["Default", "Gameplay"])
    assert blocks[0].names == ["Wichtig_separator", "Frisur", "Körper A"]
    # Frisur bringt schon Default; der leere Trenner fällt weg
    assert blocks[1].names == ["Spiel_separator", "Kampf"]


def test_nicht_aktiviertes_profil_fehlt(tmp_path):
    profiles = _setup(tmp_path)
    blocks = main_profile.compute(profiles, ["Gameplay"])
    assert [b.profile for b in blocks] == ["Gameplay"]
    # Frisur gehört Default: sie kommt nur mit Default ins Spiel
    assert "Frisur" not in blocks[0].names and "Kampf" in blocks[0].names


def test_schreibt_nur_in_den_eigenen_ordner(tmp_path):
    profiles = _setup(tmp_path)
    vorher = {p: p.read_bytes() for p in profiles.rglob("*") if p.is_file()}
    main_profile.save_active(profiles, ["Default", "Optik"])
    main_profile.rebuild(profiles)
    for p, inhalt in vorher.items():
        assert p.read_bytes() == inhalt, p
    ziel = main_profile.main_dir(profiles)
    assert ziel == tmp_path.resolve() / ".haupt"
    order = read_profile_modlist(ziel, profiles)
    assert order == ["Wichtig_separator", "Frisur", "Körper A", "Optik_separator", "Licht"]
    assert read_active_mods(ziel) == {"Frisur", "Körper A", "Licht"}


def test_ausrollen_ueber_profilnamen(tmp_path):
    profiles = _setup(tmp_path)
    main_profile.save_active(profiles, ["Default"])
    main_profile.rebuild(profiles)
    pfad = profiles / main_profile.main_profile_name(profiles)
    assert read_profile_modlist(pfad, profiles)[1] == "Frisur"


def test_verlinkter_profil_ordner_liest_wo_geschrieben_wird(tmp_path):
    echt = tmp_path / "extern"
    echt.mkdir()
    profiles = _setup(echt)
    instanz = tmp_path / "instanz"
    instanz.mkdir()
    link = instanz / ".profiles"
    link.symlink_to(profiles)
    main_profile.save_active(link, ["Default"])
    main_profile.rebuild(link)
    # der Deployer öffnet profiles_dir / Name – das muss die geschriebene Liste sein
    pfad = link / main_profile.main_profile_name(link)
    assert read_profile_modlist(pfad, link)[1] == "Frisur"
    assert not (instanz / ".haupt").exists()


def test_eigener_profil_ordner_teilt_kein_haupt_profil(tmp_path):
    a = tmp_path / "Cyberpunk-Profile"
    b = tmp_path / "Andere-Profile"
    assert main_profile.main_dir(a) != main_profile.main_dir(b)
    assert main_profile.main_dir(tmp_path / ".profiles") == tmp_path.resolve() / ".haupt"


def test_trenner_eines_anderen_profils_steht_nur_dort(tmp_path):
    profiles = _setup(tmp_path)
    _profil(profiles, "Zwei", ["Wichtig_separator", "Extra"], {"Extra"})
    (profiles / "Default" / "mod_owners.json").write_text(
        json.dumps({"owners": {"Extra": "Zwei"}}), encoding="utf-8")
    blocks = main_profile.compute(profiles, ["Default", "Zwei"])
    flach = main_profile.flat(blocks)
    assert flach.count("Wichtig_separator") == 1
    assert blocks[1].names == ["Extra"]


def test_unter_trenner_nur_mit_inhalt(tmp_path):
    profiles = _setup(tmp_path)
    _profil(profiles, "Sub", ["A_separator", "Leer_subseparator", "B_subseparator", "M"], {"M"})
    (profiles / "Default" / "mod_owners.json").write_text(json.dumps({"owners": {
        n: "Sub" for n in ("A_separator", "Leer_subseparator", "B_subseparator", "M")}}), encoding="utf-8")
    blocks = main_profile.compute(profiles, ["Sub"])
    assert blocks[0].names == ["A_separator", "Leer_subseparator", "B_subseparator", "M"]


def test_ensure_active_beim_ersten_mal(tmp_path):
    profiles = _setup(tmp_path)
    assert main_profile.ensure_active(profiles, ["Default", "Gameplay", "Fehlt"]) == [
        "Default", "Gameplay"]
    # danach bleibt es, wie es gespeichert ist
    main_profile.set_profile_active(profiles, "Gameplay", False)
    assert main_profile.ensure_active(profiles, ["Default", "Optik"]) == ["Default"]


def test_kaputte_datei_gilt_als_nie_eingestellt(tmp_path):
    profiles = _setup(tmp_path)
    (profiles / "Default" / main_profile.STATE_FILE).write_text("{kaputt", encoding="utf-8")
    assert main_profile.load_active(profiles) is None


# ── Körper-Gedächtnis ──────────────────────────────────────────────────

def test_gedaechtnis_merkt_und_holt_zurueck():
    mods = ["Gesicht Eve", "Gesicht Angel", "Frisur"]
    on = {"Gesicht Eve", "Frisur"}
    # Eve -> Angel: Angel kennt noch nichts, alles bleibt
    neu, mem = body_memory.switch(on, mods, {}, "EVE", "ANGEL")
    assert neu == on and mem["EVE"]["Gesicht Eve"] is True
    # Für Angel umgestellt, dann zurück zu Eve
    angel = {"Gesicht Angel", "Frisur"}
    neu, mem = body_memory.switch(angel, mods, mem, "ANGEL", "EVE")
    assert neu == {"Gesicht Eve", "Frisur"}
    neu, mem = body_memory.switch(neu, mods, mem, "EVE", "ANGEL")
    assert neu == {"Gesicht Angel", "Frisur"}


def test_gedaechtnis_laesst_fremde_mods_in_ruhe():
    neu, _mem = body_memory.switch({"X"}, ["A"], {"B": {"A": True, "X": False}}, "", "B")
    assert neu == {"X", "A"}


def test_schlafend_sind_mods_anderer_koerper():
    mem = {"EVE": {"Gesicht Eve": True, "Frisur": True},
           "ANGEL": {"Gesicht Angel": True, "Frisur": True}}
    assert body_memory.sleeping({"Gesicht Angel", "Frisur"}, mem, "ANGEL") == set()
    mem["ANGEL"]["Gesicht Eve"] = False
    assert body_memory.sleeping({"Gesicht Angel", "Frisur"}, mem, "ANGEL") == {"Gesicht Eve"}
    # von Hand ausgeschaltet (für Angel noch als an gemerkt): bleibt sichtbar
    assert body_memory.sleeping({"Frisur"}, mem, "ANGEL") == {"Gesicht Eve"}


def test_gedaechtnis_speichern_laden(tmp_path):
    body_memory.save(tmp_path, {"EVE": {"A": True, "B": False}})
    assert body_memory.load(tmp_path) == {"EVE": {"A": True, "B": False}}
    (tmp_path / body_memory.FILE).write_text("[]", encoding="utf-8")
    assert body_memory.load(tmp_path) == {}


def test_umbenennen_und_loeschen_ziehen_mit(tmp_path):
    profiles = _setup(tmp_path)
    main_profile.save_active(profiles, ["Default", "Gameplay"])
    (profiles / "Gameplay").rename(profiles / "Spiel")
    main_profile.rename_profile(profiles, "Gameplay", "Spiel")
    assert main_profile.load_active(profiles) == ["Default", "Spiel"]
    main_profile.remove_profile(profiles, "Spiel")
    assert main_profile.load_active(profiles) == ["Default"]


def test_gedaechtnis_zieht_bei_umbenennen_und_loeschen_mit(tmp_path):
    (tmp_path / "Default").mkdir()
    body_memory.save(tmp_path / "Default", {"EVE": {"A": True, "B": False}, "X": {"A": False}})
    body_memory.rename_mod(tmp_path, "A", "A2")
    body_memory.remove_mod(tmp_path, "X")
    assert body_memory.load(tmp_path / "Default") == {"EVE": {"A2": True, "B": False}}


def test_zustand_liegt_in_default_fuer_die_sicherung(tmp_path):
    profiles = _setup(tmp_path)
    main_profile.save_active(profiles, ["Default"])
    assert (profiles / "Default" / "main_profile.json").is_file()


def test_fremder_trenner_wird_im_profil_nicht_geloescht(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from anvil._mainwindow import mod_actions as MA
    profiles = _setup(tmp_path)
    (profiles / "Default" / "mod_owners.json").write_text(
        '{"owners": {"Eigen_separator": "Opt", "Mod": "Opt"}}', encoding="utf-8")
    (profiles / "Opt").mkdir(exist_ok=True)
    monkeypatch.setattr(MA, "_active_instance_paths", lambda s: SimpleNamespace(profiles=profiles))
    import anvil.widgets.toast as T
    monkeypatch.setattr(T, "Toast", lambda *a, **k: None)
    fenster = SimpleNamespace(_main_on=lambda: True, _current_profile_path=profiles / "Opt")
    namen = ["Fremd_separator", "Eigen_separator", "Mod"]
    assert MA._ModActionsMixin._drop_foreign_separators(fenster, namen) == ["Eigen_separator", "Mod"]


def test_auch_in_profil_gilt_im_haupt_profil_nicht(tmp_path):
    from anvil.core import mod_owners
    profiles = _setup(tmp_path)
    for p in ("eve", "Vanilla"):
        (profiles / p).mkdir(exist_ok=True)
    (profiles / "Default" / "mod_owners.json").write_text(
        '{"owners": {"Kleid": "eve"}, "also": {"Kleid": ["Vanilla"]}}', encoding="utf-8")
    assert mod_owners.load_also(profiles) == {"Kleid": ["Vanilla"]}
    main_profile.save_active(profiles, ["Default"])
    assert mod_owners.load_also(profiles) == {}


def test_fremder_trenner_steht_nicht_im_haupt_profil():
    out = main_profile._block(["xxx_separator", "A", "Eigen_separator", "B"], {"A", "B"}, set(),
                              {"xxx_separator"})
    assert out == ["A", "Eigen_separator", "B"]


def test_kleiderschrank_steht_immer_unten(tmp_path):
    assert main_profile.wardrobe_last(["Kleiderschrank", "Default", "eve"]) == ["Default", "eve", "Kleiderschrank"]
    assert main_profile.wardrobe_last(["Default"]) == ["Default"]
    profiles = _setup(tmp_path)
    (profiles / "Kleiderschrank").mkdir()
    (profiles / "profiles_order.json").write_text('["Kleiderschrank", "Optik"]', encoding="utf-8")
    assert main_profile.profile_order(profiles)[-1] == "Kleiderschrank"


def test_nur_eigene_mods_kommen_ins_haupt_profil(tmp_path):
    profiles = _setup(tmp_path)
    # Kampf gehört jetzt einem anderen Profil, ist in Gameplay aber noch an
    owners = json.loads((profiles / "Default" / "mod_owners.json").read_text(encoding="utf-8"))
    owners["owners"]["Kampf"] = "Kleiderschrank"
    (profiles / "Default" / "mod_owners.json").write_text(json.dumps(owners), encoding="utf-8")
    (profiles / "Kleiderschrank").mkdir()
    blocks = main_profile.compute(profiles, ["Gameplay"])
    assert "Kampf" not in blocks[0].names


def test_aus_default_geteilt_kommt_mit_ins_spiel(tmp_path):
    profiles = _setup(tmp_path)
    (profiles / "Default" / "shared_mods.json").write_text(
        json.dumps({"mods": {"Frisur": ["Gameplay"]}}), encoding="utf-8")
    blocks = main_profile.compute(profiles, ["Gameplay"])
    assert "Frisur" in blocks[0].names


def test_abschalten_laesst_auch_in_profil_wieder_gelten(tmp_path):
    from anvil.core import mod_owners
    profiles = _setup(tmp_path)
    (profiles / "Default" / "mod_owners.json").write_text(json.dumps(
        {"owners": {"Kampf": "Gameplay"}, "also": {"Kampf": ["Optik"]}}), encoding="utf-8")
    main_profile.ensure_active(profiles, ["Default"])
    assert main_profile.in_use(profiles)
    assert mod_owners.load_also(profiles) == {}
    main_profile.pause(profiles)
    assert not main_profile.in_use(profiles)
    assert mod_owners.load_also(profiles) == {"Kampf": ["Optik"]}
    # wieder an: der alte Stand kommt zurück
    main_profile.save_active(profiles, ["Default", "Optik"])
    main_profile.pause(profiles)
    assert main_profile.ensure_active(profiles, ["Default"]) == ["Default", "Optik"]


def test_umbenennen_und_loeschen_trifft_auch_den_ruhenden_stand(tmp_path):
    profiles = _setup(tmp_path)
    main_profile.save_active(profiles, ["Default", "Optik", "Gameplay"])
    main_profile.pause(profiles)
    (profiles / "Optik").rename(profiles / "Licht")
    main_profile.rename_profile(profiles, "Optik", "Licht")
    main_profile.remove_profile(profiles, "Gameplay")
    assert main_profile.ensure_active(profiles, ["Default"]) == ["Default", "Licht"]
