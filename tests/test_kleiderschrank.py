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
    # Nur der Ordnername nennt den Körper
    assert ergebnis["Rock - EBBP"][:2] == ({"ebbp"}, W.SOURCE_OWN)
    assert ergebnis["Ohne Archiv"][:2] == (set(), W.SOURCE_NAME)


def test_scan_ohne_wolvenkit_nur_name(tmp_path, monkeypatch):
    mods = tmp_path / "mods"
    _archiv(mods / "Kleid - EVE/archive/pc/mod/k.archive", [1])
    monkeypatch.setattr(S, "list_meshes", lambda *_a: pytest.fail("kein WolvenKit"))
    ergebnis = S.scan_mods(mods, ["Kleid - EVE"], None)
    assert ergebnis["Kleid - EVE"][:2] == ({"eve"}, W.SOURCE_OWN_ONLY)


def test_scan_wolvenkit_kaputt_faellt_auf_namen_zurueck(tmp_path, monkeypatch):
    mods = tmp_path / "mods"
    _archiv(mods / "Kleid - EVE/archive/pc/mod/k.archive", [1])
    monkeypatch.setattr(S, "list_meshes", lambda *_a: None)
    ergebnis = S.scan_mods(mods, ["Kleid - EVE"], "cp77tools")
    assert ergebnis["Kleid - EVE"][:2] == ({"eve"}, W.SOURCE_OWN_ONLY)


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
    # Keine Körper-Mod: kein Körper -- auch nicht über den Namen des Profils
    assert W.detect_profile_body(mods, ["Kleid"], holen) == ""
    assert W.detect_profile_body(mods, [], holen) == ""


# ── Einstellungen ────────────────────────────────────────────────────

def test_einstellungen_speichern_umbenennen(tmp_path):
    prof = tmp_path / ".profiles"
    assert W.load_settings(prof) == {"separator": "", "groups": [], "mods": {},
                                     "pins": {}, "profile_bodies": {}, "choices": {}, "kinds": {}, "auto": [], "origin": {},
        "addons": {}, "addon_none": []}
    s = W.load_settings(prof)
    s["separator"] = "Kleiderschrank_separator"
    W.add_mods(s, ["Kleid A", "Rock"], "Kleider")
    W.add_mods(s, ["Jacke B"], "Jacken")
    s["pins"] = {"Kleid A": {"ebb": True, "x": False}}
    s["profile_bodies"] = {"ebb": "ebbrb", "x": ""}
    W.save_settings(prof, s)
    W.rename_mod(prof, "Kleid A", "Kleid A2")
    W.rename_profile(prof, "ebb", "EBB neu")
    W.remove_profile(prof, "x")
    W.remove_mod(prof, "Rock")
    assert W.load_settings(prof) == {
        "separator": "Kleiderschrank_separator", "groups": ["Kleider", "Jacken"],
        "mods": {"Kleid A2": "Kleider", "Jacke B": "Jacken"},
        "pins": {"Kleid A2": {"EBB neu": True}}, "profile_bodies": {"EBB neu": "ebbrb"},
        "choices": {}, "kinds": {}, "auto": [], "origin": {},
        "addons": {}, "addon_none": []}
    assert W.ordered_mods(W.load_settings(prof)) == [
        ("Kleider", "Kleid A2"), ("Jacken", "Jacke B")]
    # Leere Gruppen fallen weg, Herausnehmen nimmt auch die Wahl von Hand mit
    s = W.load_settings(prof)
    W.take_out(s, ["Kleid A2"])
    W.save_settings(prof, s)
    assert W.load_settings(prof)["groups"] == ["Jacken"]
    assert W.load_settings(prof)["pins"] == {}


def test_kaputte_einstellungen_brechen_nichts(tmp_path):
    prof = tmp_path / ".profiles"
    (prof / "Default").mkdir(parents=True)
    (prof / "Default" / W.WARDROBE_FILE).write_text(json.dumps({
        "separator": "kein Trenner", "groups": [1, "A"], "mods": {"m": "B", "n": 3},
        "pins": {"m": {"ebb": "ja", "eve": False}, "fremd": {"ebb": True}},
        "profile_bodies": {"p": "quatsch", "q": "eve"}}))
    assert W.load_settings(prof) == {
        "separator": "", "groups": ["A", "B"], "mods": {"m": "B"},
        "pins": {"m": {"eve": False}}, "profile_bodies": {"q": "eve"}, "choices": {}, "kinds": {}, "auto": [], "origin": {},
        "addons": {}, "addon_none": []}
    (prof / "Default" / W.WARDROBE_FILE).write_text("{kaputt")
    assert W.load_settings(prof)["mods"] == {}


# ── Wohin eine Kleidung gehört ───────────────────────────────────────

KOERPER = {"ebb": "ebb", "eve": "eve", "Vanilla": "vhd", "leer": ""}


def test_passende_profile():
    # Für mehrere Körper: in alle passenden Profile
    assert W.targets({"ebb", "eve"}, True, KOERPER, {"ebb"}) == {"ebb", "eve"}
    # Für einen Körper: nur dorthin -- auch, wenn sie woanders installiert wurde
    assert W.targets({"eve"}, True, KOERPER, {"ebb"}) == {"eve"}
    # VTK Vanilla HD trägt Vanilla-Kleidung
    assert W.targets({"vanilla"}, True, KOERPER, {"ebb"}) == {"Vanilla"}


def test_ohne_passendes_profil_bleibt_sie_wo_sie_ist():
    assert W.targets({"solo"}, True, KOERPER, {"ebb"}) == {"ebb"}
    # Nichts erkannt / noch nicht geprüft
    assert W.targets(set(), True, KOERPER, {"ebb", "eve"}) == {"ebb", "eve"}
    assert W.targets({"ebb"}, False, KOERPER, {"eve"}) == {"eve"}


def test_von_hand_gilt_immer():
    assert W.targets({"ebb"}, True, KOERPER, {"ebb"}, {"eve": True}) == {"ebb", "eve"}
    assert W.targets({"ebb", "eve"}, True, KOERPER, {"ebb"}, {"eve": False}) == {"ebb"}
    # Leer wird es nie
    assert W.targets({"ebb"}, True, KOERPER, {"ebb"}, {"ebb": False}) == {"ebb"}
    # Profile, die es nicht gibt, zählen nicht
    assert W.targets({"ebb"}, True, KOERPER, {"ebb"}, {"weg": True}) == {"ebb"}


def test_block_ganz_unten():
    order = ["A_separator", "a", "Kleid", "Kleiderschrank_separator", "b", "Jacke"]
    assert W.normalize_order(order, "Kleiderschrank_separator", ["Jacke", "Kleid", "fehlt"]) == [
        "A_separator", "a", "b", "Kleiderschrank_separator", "Jacke", "Kleid"]
    # Schon richtig: bleibt gleich
    fertig = W.normalize_order(order, "Kleiderschrank_separator", ["Jacke", "Kleid"])
    assert W.normalize_order(fertig, "Kleiderschrank_separator", ["Jacke", "Kleid"]) == fertig


def test_passt():
    assert W.fits("ebb", {"ebb", "solo"}) is True
    assert W.fits("ebbp", {"ebb"}) is False
    assert W.fits("", {"ebb"}) is None
    assert W.fits("ebb", set()) is None
    # VTK Vanilla HD trägt Vanilla-Kleidung, nicht umgekehrt
    assert W.fits("vhd", {"vanilla"}) is True
    assert W.fits("vanilla", {"vhd"}) is False


def test_sicherung_bringt_den_kleiderschrank_zurueck(tmp_path):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    inst = tmp_path / "inst"
    prof, mods = inst / ".profiles", inst / ".mods"
    (prof / "Default").mkdir(parents=True)
    (prof / "Default" / "active_mods.json").write_text("[]")
    mods.mkdir()
    s = W.load_settings(prof)
    W.add_mods(s, ["Kleid"], "Kleider")
    s["profile_bodies"] = {"ebb": "ebbp"}
    W.save_settings(prof, s)
    vorher = W.load_settings(prof)
    zip_pfad = tmp_path / "backup_2026_12_12_00_00_00.zip"
    create_backup_zip(zip_pfad, inst, prof, mods)
    W.save_settings(prof, W._empty())
    restore_backup_zip(zip_pfad, inst, prof, mods)
    assert W.load_settings(prof) == vorher


def test_rb_neben_ohne_endung_ist_nicht_vanilla():
    # Reine EBB-Mod mit Big-Butt-Fassung: skirt.mesh ist nicht sicher Vanilla
    assert W.bodies_from_meshes(["base\\x\\skirt.mesh", "base\\x\\skirt_rb.mesh"]) == {"rb"}
