"""Kleiderschrank: Körper erkennen und Kleidung dem passenden Profil geben."""

import json
import struct
from pathlib import Path

import pytest

from anvil.core import shared_mods
from anvil.core import wardrobe as W
from anvil.core import wardrobe_scan as S
from anvil.core.crash.order_rules import BODY_MESH, path_hash


def _archiv(pfad: Path, hashes: list[int]) -> Path:
    tabelle = b"".join(struct.pack("<Q", h) + b"\x00" * 48 for h in hashes)
    index = struct.pack("<IIQIII", 8, len(tabelle) + 8, 0, len(hashes), 0, 0) + tabelle
    daten = b"\x00" * 64
    kopf = struct.pack("<4sIQQQQ", b"RDAR", 12, 48 + len(daten), len(index), 0, 0)
    kopf += b"\x00" * (48 - len(kopf))
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(kopf + daten + index)
    return pfad


# ── Erkennen ─────────────────────────────────────────────────────────

def test_meshes_nennen_den_koerper():
    namen = [
        "base\\bv\\dress\\meshes\\dress_w_base_body.mesh",
        "base\\bv\\dress\\meshes\\dress_w_ebbp.mesh",
        "base\\bv\\dress\\meshes\\dress_w_ebbprb.mesh",
        "base\\bv\\dress\\meshes\\dress_w_solo_og.mesh",
        "base\\bv\\dress\\textures\\white.xbm",
        "base\\bv\\dress\\meshes\\dress_w_angel.mesh",
    ]
    assert W.bodies_from_meshes(namen) == {"vanilla", "ebbp", "ebbprb", "solo", "angel"}


def test_mesh_ohne_endung_neben_einem_mit_endung_ist_vanilla():
    assert W.bodies_from_meshes(["base\\x\\top.mesh", "base\\x\\top_ebb.mesh"]) == {"ebb", "vanilla"}
    assert W.bodies_from_meshes(["base\\x\\hose.mesh", "base\\x\\top_ebb.mesh"]) == {"ebb"}


def test_mesh_ohne_koerper_endung_zaehlt_nicht():
    assert W.bodies_from_meshes(["base\\cub\\garment\\cubfan82_chainhalter.mesh"]) == set()


@pytest.mark.parametrize("name, erwartet", [
    ("Chain Halter - EBB", {"ebb"}),
    ("Comfy Hoodies - Hyst EBB P", {"ebbp"}),
    ("Peachu Casual Dress - EBBP", {"ebbp"}),
    ("Goth Dress - EBBRB", {"ebbrb"}),
    ("Elusive Dress - EBBNRB Addon", {"ebbnrb"}),
    ("Boho Dress - Vanilla Body (F)", {"vanilla"}),
    ("-KS- The Solo Body - Small Breast", {"solo_small"}),
    ("-KS- Lion's SoLush Body", {"solush"}),
    ("vtk vanilla", {"vhd"}),
    ("Angel - EVB - EBB - EBBP - Vanilla- Solo", {"angel", "evb", "ebb", "ebbp", "vanilla", "solo"}),
    ("Evelyn Jacket", set()),
    ("Monokini - Hyst EBB Vanilla Butt", {"ebb"}),
    ("Solomon Coat", set()),
    ("EBB-P Top", {"ebbp"}),
    ("Top ebbrb and ebbpbigbutt", {"ebbrb", "ebbprb"}),
    ("Reverie Outfit", set()),
])
def test_name_nennt_den_koerper(name, erwartet):
    assert W.bodies_from_name(name) == erwartet


def test_xl_meldet_den_koerper(tmp_path):
    mod = tmp_path / "EVE BODY"
    (mod / "archive/pc/mod").mkdir(parents=True)
    (mod / "archive/pc/mod/EVE.xl").write_text(
        "player:\n  bodyTypes: [EVE]\n", encoding="utf-8")
    assert W.body_types_of(mod) == ["eve"]


def test_scan_ordnet_meshes_ueber_die_pruefsumme_zu(tmp_path, monkeypatch):
    mods = tmp_path / "mods"
    kleid = "base\\bv\\kleid\\kleid_w_ebb.mesh"
    kleid2 = "base\\bv\\kleid\\kleid_w_solo_og.mesh"
    rock = "base\\x\\rock.mesh"
    _archiv(mods / "Kleid/archive/pc/mod/kleid.archive", [path_hash(kleid), path_hash(kleid2)])
    _archiv(mods / "Rock - EBBP/archive/pc/mod/rock.archive", [path_hash(rock)])
    (mods / "Ohne Archiv").mkdir(parents=True)
    gesehen = []

    def listet(tool, archive, _cancelled=None):
        gesehen.append(len(archive))
        return [kleid, rock, kleid2]
    monkeypatch.setattr(S, "list_meshes", listet)
    ergebnis = S.scan_mods(mods, ["Kleid", "Rock - EBBP", "Ohne Archiv"], "cp77tools")
    assert gesehen == [2]                       # EIN Aufruf für alle Archive
    assert ergebnis["Kleid"][:2] == ({"ebb", "solo"}, W.SOURCE_ARCHIVE)
    assert ergebnis["Rock - EBBP"][:2] == ({"ebbp"}, W.SOURCE_NAME)
    assert ergebnis["Ohne Archiv"][:2] == (set(), W.SOURCE_NAME)


def test_scan_ohne_wolvenkit_nur_name(tmp_path, monkeypatch):
    mods = tmp_path / "mods"
    _archiv(mods / "Kleid - EVE/archive/pc/mod/k.archive", [1])
    monkeypatch.setattr(S, "list_meshes", lambda *_a: pytest.fail("kein WolvenKit"))
    ergebnis = S.scan_mods(mods, ["Kleid - EVE"], None)
    assert ergebnis["Kleid - EVE"][:2] == ({"eve"}, W.SOURCE_NAME_ONLY)


def test_scan_wolvenkit_kaputt_faellt_auf_namen_zurueck(tmp_path, monkeypatch):
    mods = tmp_path / "mods"
    _archiv(mods / "Kleid - EVE/archive/pc/mod/k.archive", [1])
    monkeypatch.setattr(S, "list_meshes", lambda *_a: None)
    ergebnis = S.scan_mods(mods, ["Kleid - EVE"], "cp77tools")
    assert ergebnis["Kleid - EVE"][:2] == ({"eve"}, W.SOURCE_NAME_ONLY)


def test_merken_und_neu_pruefen(tmp_path):
    mod = tmp_path / "Kleid"
    a = _archiv(mod / "archive/pc/mod/k.archive", [1])
    assert W.needs_scan(mod, wolvenkit=True)
    W.write_cached(mod, {"ebb", "solo"}, W.SOURCE_ARCHIVE, W.signature(mod))
    assert W.read_cached(mod)[:2] == ({"ebb", "solo"}, W.SOURCE_ARCHIVE)
    assert not W.needs_scan(mod, wolvenkit=True)
    # Archiv neu (Update) -> neu prüfen
    _archiv(a, [1, 2])
    assert W.needs_scan(mod, wolvenkit=True)
    # Nur über den Namen erkannt: mit WolvenKit noch einmal, ohne nicht
    W.write_cached(mod, {"ebb"}, W.SOURCE_NAME_ONLY, W.signature(mod))
    assert W.needs_scan(mod, wolvenkit=True)
    assert not W.needs_scan(mod, wolvenkit=False)
    # Von Hand gesetzt: nie überschreiben
    W.write_cached(mod, {"eve"}, W.SOURCE_MANUAL, "")
    assert not W.needs_scan(mod, wolvenkit=True)


def test_meta_ini_behaelt_andere_werte(tmp_path):
    mod = tmp_path / "Kleid"
    mod.mkdir()
    (mod / "meta.ini").write_text("[General]\nmodid=42\nversion=1.0\n", encoding="utf-8")
    W.write_cached(mod, {"ebb"}, W.SOURCE_NAME, "abc")
    text = (mod / "meta.ini").read_text(encoding="utf-8")
    assert "modid = 42" in text and "wardrobeBodies = ebb" in text


# ── Körper des Profils ───────────────────────────────────────────────

def test_profil_koerper_oberste_koerper_mod(tmp_path):
    mods = tmp_path / "mods"
    (mods / "EVE BODY/archive/pc/mod").mkdir(parents=True)
    (mods / "EVE BODY/archive/pc/mod/EVE.xl").write_text("bodyTypes: [EVE]", encoding="utf-8")
    (mods / "Hyst EBB").mkdir(parents=True)
    rumpf = {"a.archive": frozenset({BODY_MESH["f"]})}
    archive = {"EVE BODY": rumpf, "Hyst EBB": rumpf, "Kleid": {"k.archive": frozenset({5})}}
    holen = archive.get
    assert W.detect_profile_body(mods, ["Kleid", "Hyst EBB", "EVE BODY"], holen) == "ebb"
    assert W.detect_profile_body(mods, ["EVE BODY", "Hyst EBB"], holen) == "eve"
    # Keine Körper-Mod: der Name des Profils
    assert W.detect_profile_body(mods, ["Kleid"], holen, "solo") == "solo"
    assert W.detect_profile_body(mods, ["Kleid"], holen, "Collection") == ""
    assert W.detect_profile_body(mods, [], holen, "Default") == ""


# ── Einstellungen ────────────────────────────────────────────────────

def test_einstellungen_speichern_umbenennen(tmp_path):
    prof = tmp_path / ".profiles"
    assert W.load_settings(prof) == {"separators": [], "profile_bodies": {}}
    W.save_settings(prof, {"separators": ["Kleider_separator"],
                           "profile_bodies": {"ebb": "ebbrb", "x": ""}})
    W.rename_separator(prof, "Kleider_separator", "Röcke_separator")
    W.rename_profile(prof, "ebb", "EBB neu")
    W.remove_profile(prof, "x")
    assert W.load_settings(prof) == {"separators": ["Röcke_separator"],
                                     "profile_bodies": {"EBB neu": "ebbrb"}}


def test_kaputte_einstellungen_brechen_nichts(tmp_path):
    prof = tmp_path / ".profiles"
    (prof / "Default").mkdir(parents=True)
    (prof / "Default" / W.WARDROBE_FILE).write_text(
        json.dumps({"separators": [1, "a_separator"], "profile_bodies": {"p": "quatsch", "q": "eve"}}))
    assert W.load_settings(prof) == {"separators": ["a_separator"], "profile_bodies": {"q": "eve"}}
    (prof / "Default" / W.WARDROBE_FILE).write_text("{kaputt")
    assert W.load_settings(prof) == {"separators": [], "profile_bodies": {}}


# ── Welche Mods gehören dazu ─────────────────────────────────────────

ORDER = [
    "Körper_separator", "EBB",
    "Kleidung_separator", "Kleid A", "Jacken_subseparator", "Jacke B",
    "Waffen_separator", "Pistole",
]


def test_mods_unter_kleidungs_trennern():
    assert W.wardrobe_mods(ORDER, ["Kleidung_separator"]) == [
        ("Kleidung_separator", "Kleid A"), ("Kleidung_separator", "Jacke B")]
    assert W.hidden_names(ORDER, ["Kleidung_separator"]) == {
        "Kleidung_separator", "Kleid A", "Jacken_subseparator", "Jacke B"}
    assert W.wardrobe_mods(ORDER, []) == []
    # Was einem anderen Profil gehört, bleibt dort
    assert W.wardrobe_mods(ORDER, ["Kleidung_separator"], exclude={"Jacke B"}) == [
        ("Kleidung_separator", "Kleid A")]
    assert W.hidden_names(ORDER, ["Kleidung_separator"], exclude={"Jacke B"}) == {
        "Kleidung_separator", "Kleid A", "Jacken_subseparator"}


# ── Umschalten über die geteilten Mods ───────────────────────────────

def test_passende_kleidung_kommt_ins_profil():
    data = shared_mods.SharedMods()
    geaendert = W.apply_targets(
        data, ORDER, {"Kleid A": {"ebb", "solo"}, "Jacke B": {"eve"}},
        {"ebb": "ebb", "solo": "solo", "eve": "eve", "Default": "vanilla", "leer": ""})
    assert geaendert
    assert data.mods == {"Kleid A": ["ebb", "solo"], "Jacke B": ["eve"]}
    assert data.exceptions == {}
    # Noch einmal: nichts mehr zu tun
    assert not W.apply_targets(
        data, ORDER, {"Kleid A": {"ebb", "solo"}, "Jacke B": {"eve"}},
        {"ebb": "ebb", "solo": "solo", "eve": "eve"})


def test_ueber_den_trenner_geteilt_ausnahme_statt_eintrag():
    data = shared_mods.SharedMods(separators={"Kleidung_separator": ["ebb", "solo", "Vanilla"]})
    W.apply_targets(data, ORDER, {"Kleid A": {"ebb"}},
                    {"ebb": "ebb", "solo": "solo", "Vanilla": ""})
    # ebb passt (kommt schon über den Trenner), solo nicht -> Ausnahme,
    # Vanilla hat keinen Körper -> bleibt wie es ist
    assert data.mods == {}
    assert data.exceptions == {"Kleid A": ["solo"]}
    assert shared_mods.shared_names(data, "solo", ORDER) == [
        "Kleidung_separator", "Jacken_subseparator", "Jacke B"]
    assert "Kleid A" in shared_mods.shared_names(data, "Vanilla", ORDER)
    # Körper von solo geändert: Ausnahme fällt wieder weg
    W.apply_targets(data, ORDER, {"Kleid A": {"ebb"}}, {"ebb": "ebb", "solo": "ebb"})
    assert data.exceptions == {}


def test_nicht_mehr_passend_geht_wieder_raus():
    data = shared_mods.SharedMods(mods={"Kleid A": ["ebb", "eve"]})
    W.apply_targets(data, ORDER, {"Kleid A": {"ebb"}}, {"ebb": "ebb", "eve": "eve"})
    assert data.mods == {"Kleid A": ["ebb"]}


def test_unerkannte_kleidung_bleibt_wie_sie_ist():
    data = shared_mods.SharedMods(mods={"Kleid A": ["eve"]})
    assert not W.apply_targets(data, ORDER, {"Kleid A": set()}, {"ebb": "ebb", "eve": "eve"})
    assert data.mods == {"Kleid A": ["eve"]}


def test_ausgenommene_mods_werden_nicht_angefasst():
    data = shared_mods.SharedMods()
    assert not W.apply_targets(data, ORDER, {"Kleid A": {"ebb"}}, {"ebb": "ebb"},
                               exclude={"Kleid A"})
    assert data.mods == {}


def test_sync_schaltet_im_profil_an_und_aus(tmp_path):
    prof = tmp_path / ".profiles"
    for p in ("Default", "ebb", "eve"):
        (prof / p).mkdir(parents=True)
    (prof / "Default/active_mods.json").write_text(json.dumps(["Kleid A", "Jacke B"]))
    (prof / "ebb/active_mods.json").write_text(json.dumps(["EBB"]))
    (prof / "eve/active_mods.json").write_text(json.dumps([]))
    for p in ("Default", "ebb", "eve"):
        (prof / p / "modlist.txt").write_text("".join(f"+{n}\n" for n in ORDER))
    data = shared_mods.load_shared(prof)
    W.apply_targets(data, ORDER, {"Kleid A": {"ebb", "eve"}, "Jacke B": {"eve"}},
                    {"ebb": "ebb", "eve": "eve"})
    shared_mods.save_shared(prof, data)
    shared_mods.sync_profiles(prof, ORDER)
    an = lambda p: {n for n in json.loads((prof / p / "active_mods.json").read_text())
                    if not n.endswith("_subseparator")}
    assert an("ebb") == {"EBB", "Kleid A"}
    assert an("eve") == {"Kleid A", "Jacke B"}
    # eve-Körper weg -> Kleid A bleibt, Jacke B nicht mehr (passt nicht zu ebb)
    data = shared_mods.load_shared(prof)
    W.apply_targets(data, ORDER, {"Kleid A": {"ebb", "eve"}, "Jacke B": {"eve"}},
                    {"ebb": "ebb", "eve": "ebb"})
    shared_mods.save_shared(prof, data)
    shared_mods.sync_profiles(prof, ORDER)
    assert an("eve") == {"Kleid A"}


def test_passt():
    assert W.fits("ebb", {"ebb", "solo"}) is True
    assert W.fits("ebbp", {"ebb"}) is False
    assert W.fits("", {"ebb"}) is None
    assert W.fits("ebb", set()) is None
    # VTK Vanilla HD trägt Vanilla-Kleidung, nicht umgekehrt
    assert W.fits("vhd", {"vanilla"}) is True
    assert W.fits("vanilla", {"vhd"}) is False


def test_vanilla_hd_profil_bekommt_vanilla_kleidung():
    data = shared_mods.SharedMods()
    W.apply_targets(data, ORDER, {"Kleid A": {"vanilla"}, "Jacke B": {"ebb"}},
                    {"Vanilla": "vhd", "ebb": "ebb"})
    assert data.mods == {"Kleid A": ["Vanilla"], "Jacke B": ["ebb"]}


def test_sicherung_bringt_den_kleiderschrank_zurueck(tmp_path):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    inst = tmp_path / "inst"
    prof, mods = inst / ".profiles", inst / ".mods"
    (prof / "Default").mkdir(parents=True)
    (prof / "Default" / "active_mods.json").write_text("[]")
    mods.mkdir()
    W.save_settings(prof, {"separators": ["Kleidung_separator"], "profile_bodies": {"ebb": "ebbp"}})
    zip_pfad = tmp_path / "backup_2026_12_12_00_00_00.zip"
    create_backup_zip(zip_pfad, inst, prof, mods)
    W.save_settings(prof, {"separators": [], "profile_bodies": {}})
    restore_backup_zip(zip_pfad, inst, prof, mods)
    assert W.load_settings(prof) == {"separators": ["Kleidung_separator"],
                                     "profile_bodies": {"ebb": "ebbp"}}


def test_trenner_bleibt_ueber_einer_sichtbaren_mod():
    order = ["Oben_separator", "o1", "Kleidung_separator", "Kleid A", "Jacken_subseparator",
             "Jacke B", "Waffen_separator", "w1"]
    weg = W.hidden_names(order, ["Kleidung_separator"], exclude={"Jacke B"})
    assert W.keep_headers(order, weg) == {"Kleid A"}
    weg = W.hidden_names(order, ["Kleidung_separator"])
    assert W.keep_headers(order, weg) == weg


def test_rb_neben_ohne_endung_ist_nicht_vanilla():
    # Reine EBB-Mod mit Big-Butt-Fassung: skirt.mesh ist nicht sicher Vanilla
    assert W.bodies_from_meshes(["base\\x\\skirt.mesh", "base\\x\\skirt_rb.mesh"]) == {"rb"}
