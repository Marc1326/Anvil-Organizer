"""Kleiderschrank: Art der Kleidung erkennen, feste Fächer, Hosen-Regel, Big/Small."""

from pathlib import Path

from anvil.core import wardrobe as W
from anvil.core import wardrobe_groups as G
from anvil.core import wardrobe_kind as K
from anvil.core import wardrobe_scan as S
from anvil.core.crash.order_rules import path_hash
from tests.test_kleiderschrank import _archiv


def _yaml(mod: Path, text: str, name: str = "x.yaml") -> None:
    ziel = mod / "r6" / "tweaks" / name
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(text, encoding="utf-8")


# ── Art erkennen ─────────────────────────────────────────────────────

def test_yaml_equipment_ex_platz_vor_base(tmp_path):
    mod = tmp_path / "Top"
    # Long Top: $base sagt Gesicht, der Equipment-EX-Platz sagt Schulter (oben)
    _yaml(mod, "Items.long_top:\n  $base: Items.GenericFaceClothing\n"
               "  placementSlots:\n   - !append OutfitSlots.ShoulderRight\n")
    assert K.places_from_yaml(mod) == {K.TOP}
    assert K.detect(mod, "Peachu Long Top") == K.TOP


def test_yaml_je_eintrag_platz_sonst_base(tmp_path):
    mod = tmp_path / "Outfit"
    _yaml(mod, "Items.brille:\n  $base: Items.GenericFaceClothing\n"
               "  placementSlots: OutfitSlots.Glasses\n"
               "Items.hose:\n  $base: Items.GenericLegClothing\n"
               "Items.oben:\n  $base: Items.GenericInnerChestClothing\n")
    assert K.places_from_yaml(mod) == {K.GLASSES, K.LEGS, K.TOP}
    assert K.detect(mod, "x") == K.OUTFIT


def test_schuhe_mit_ganzkoerper_kniff_bleiben_schuhe(tmp_path):
    mod = tmp_path / "Shoes"
    _yaml(mod, "Items.shoes:\n  $base: Items.Boots\n  placementSlots: OutfitSlots.Feet\n"
               "Items.shoes_decal_${a}:\n  $base: Items.GenericInnerChestClothing\n"
               "  placementSlots:\n   - !append OutfitSlots.BodyUnder\n")
    assert K.detect(mod, "Zenitex Covert Shoes") == K.FEET


def test_zubehoer(tmp_path):
    for slot, art in (("Neckwear", K.JEWELRY), ("EarLeft", K.JEWELRY),
                      ("FingersRight", K.JEWELRY), ("Glasses", K.GLASSES),
                      ("Mask", K.GLASSES), ("Head", K.HEADWEAR)):
        mod = tmp_path / slot
        _yaml(mod, f"Items.a:\n  placementSlots: OutfitSlots.{slot}\n")
        assert K.detect(mod, "x") == art, slot


def test_nur_ganzkoerper_ist_outfit(tmp_path):
    mod = tmp_path / "Bodysuit"
    _yaml(mod, "Items.a:\n  placementSlots: OutfitSlots.BodyOuter\n")
    assert K.detect(mod, "x") == K.OUTFIT


def test_pfade_im_archiv():
    assert K.places_from_paths(
        ["base\\pkd_shop\\garment\\torso\\pkd_t1_001_bohocroptop\\t1_001_pwa_bohocroptop.mesh"]) == {K.TOP}
    assert K.places_from_paths(["base\\xbaebsae\\clothes\\bottom\\tights\\mod_xbae_tights.mesh"]) == {K.LEGS}
    assert K.places_from_paths(["x\\l1_just_jeans_skirt_w_rb.mesh"]) == {K.LEGS}
    assert K.places_from_paths(["base\\cubfan82\\garment\\cl_rufflecrop.mesh"]) == {K.TOP}
    # Material-Hilfsdateien zählen nicht
    assert K.places_from_paths(["x\\0_material_top.mesh", "x\\00_materials.mesh"]) == set()
    assert K.kind_from_places(K.places_from_paths(
        ["x\\fishnet_top_w_ebb.mesh", "x\\fishnet_panties_a_w_ebb.mesh"])) == K.OUTFIT


def test_name_als_letztes():
    assert K.places_from_name("modJacket bolero BLACK") == {K.TOP}
    assert K.places_from_name("Wizzo's Crotch High Boots - VANILLA") == {K.FEET}
    assert K.places_from_name("Vanilla Booty Boxer Shorts") == {K.LEGS}   # booty ist kein boot
    assert K.places_from_name("Comfy Hoodies") == {K.TOP}                  # hoodie ist keine hood
    assert K.places_from_name("Veegee Jewelry Atelier") == set()
    assert K.places_from_name("Hooded Jacket") == {K.TOP}
    # Lack-Hosen mit festen Absätzen sind Hosen (Marc 13.12.)
    assert K.places_from_name("Latex Pants with Heels") == {K.LEGS}
    assert K.places_from_name("Thigh High Stocking Boots") == {K.FEET}
    assert K.places_from_paths(["x\\boots_stocking.mesh", "x\\stockingboots.mesh"]) == {K.FEET}
    assert K.places_from_paths(["x\\pantyhose_w_angel_flat_shoes.mesh",
                                "x\\pantyhose_w_angel_heels.mesh"]) == {K.LEGS}


def test_yaml_gewinnt_vor_name_und_nichts_ist_sonstiges(tmp_path):
    mod = tmp_path / "Rock"
    _yaml(mod, "Items.a:\n  $base: Items.GenericLegClothing\n")
    assert K.detect(mod, "Super Top") == K.LEGS
    assert K.detect(tmp_path / "leer", "Kleid A") == K.OTHER


# ── Körper: Hosen, Big/Small, EVB ────────────────────────────────────

def test_hosen_zaehlt_nur_der_po():
    beine = W.for_kind({"vanilla", "angel"}, K.LEGS)
    assert {"ebb", "ebbp", "ebbn", "evb", "vhd"} <= beine
    assert not beine & {"ebbrb", "ebbprb", "rb", "big", "small"}
    assert {"ebbrb", "ebbprb", "ebbnrb"} <= W.for_kind({"rb"}, K.LEGS)
    # EBB-Rock passt auf Vanilla-Beine
    assert W.fits("vanilla", W.for_kind({"ebb"}, K.LEGS)) is True
    # Oberteile bleiben streng
    assert W.for_kind({"vanilla"}, K.TOP) == {"vanilla"}
    assert W.fits("ebb", W.for_kind({"vanilla"}, K.TOP)) is False


def test_schuhe_passen_auf_jeden_koerper():
    # Die Körper behalten die Vanilla-Füße (EVE hat Togglable Feet): auch EVE,
    # das sonst streng ist, bekommt Vanilla-Schuhe und Schuhe ohne Körperangabe
    assert W.fits("eve", W.for_kind({"vanilla"}, K.FEET)) is True
    assert W.fits("eve", W.for_kind(set(), K.FEET)) is True
    assert W.fits("ebbrb", W.for_kind({"lush"}, K.FEET)) is True
    alle = {"eve": "eve", "Vanilla": "vanilla", "ebb": "ebbrb"}
    assert W.targets(W.for_kind(set(), K.FEET), True, alle, set()) == set(alle)
    # Hosen: der Po zählt weiter
    assert W.fits("eve", W.for_kind({"vanilla"}, K.LEGS)) is False


def test_oberteile_zaehlt_nur_die_brust():
    # EBB RB hat die Brust von EBB -- ein EBB-Oberteil passt
    assert W.fits("ebbrb", W.for_kind({"ebb"}, K.TOP)) is True
    assert W.fits("ebbprb", W.for_kind({"ebbp"}, K.TOP)) is True
    assert W.fits("ebbn", W.for_kind({"ebbnrb"}, K.TOP)) is True
    # andere Brust: nein
    assert W.fits("ebbprb", W.for_kind({"ebb"}, K.TOP)) is False
    assert W.fits("rb", W.for_kind({"vanilla"}, K.TOP)) is False
    # Kleider reichen über den Po
    assert W.fits("ebbrb", W.for_kind({"ebb"}, K.TOP, "Summer Dress - Hyst EBB")) is False
    assert W.fits("ebbrb", W.for_kind({"ebb"}, K.TOP, "Backless Gown EBB")) is False
    # „Kleidung“ ist kein Kleid
    assert W.fits("ebbrb", W.for_kind({"ebb"}, K.TOP, "Kleidung Top EBB")) is True
    # Outfit mit Hose (Lara): nein
    assert W.fits("ebbrb", W.for_kind({"ebb"}, K.OUTFIT, "LaraCroftUnified - EBB")) is False


def test_unpassende_im_profil():
    kleidung = {"Lara": {"ebb"}, "Top": {"ebb", "ebbrb"}, "Aus": {"ebb"},
                "Trotzdem": {"ebb"}, "Unbekannt": set()}
    an = {"Lara", "Top", "Trotzdem", "Unbekannt", "Andere Mod"}
    pins = {"Trotzdem": {"ebb": True}, "Lara": {"vanilla": True}}
    assert W.unfitting("ebb", "ebbrb", kleidung, pins, an) == ["Lara"]
    # Ohne Filter: auch was aus ist
    assert W.unfitting("ebb", "ebbrb", kleidung, pins) == ["Aus", "Lara"]
    # Ohne Körper: nichts
    assert W.unfitting("ebb", "", kleidung, pins, an) == []


def test_big_small():
    assert W.bodies_from_meshes(["x\\top_w_big.mesh", "x\\top_w_small.mesh"]) == {"big", "small"}
    assert W.bodies_from_meshes(["x\\bag_big.mesh"]) == set()
    assert W.bodies_from_name("FemV Small or Big Body") == {"big", "small"}
    assert W.bodies_from_name("Trophy Outfit VTK SMALL") == set()
    assert W.bodies_from_name("Solo Small Body") == {"solo_small"}
    assert W.family_of("big") == W.family_of("small") != ""
    assert W.family_conflict({"big"}, "small") == ""


def test_big_small_aus_der_xl(tmp_path):
    mod = tmp_path / "FemV Body"
    mod.mkdir()
    (mod / "body.xl").write_text("bodyTypes: [Small]\n", encoding="utf-8")
    assert W.body_types_of(mod) == ["small"]


def test_evb_nimmt_vanilla():
    assert W.fits("evb", {"vanilla"}) is True


# ── Prüfen: .xl, pwa, Art merken ─────────────────────────────────────

def test_scan_xl_link_und_art(tmp_path, monkeypatch):
    mods = tmp_path / "mods"
    rock = "x\\l1_skirt_w_rb.mesh"
    _archiv(mods / "Rock/archive/pc/mod/r.archive", [path_hash(rock)])
    (mods / "Rock/archive/pc/mod/r.xl").write_text(
        "resource:\n  link:\n    x\\l1_skirt_w_rb.mesh:\n      - x\\l1_skirt_w_ebbrb.mesh\n", encoding="utf-8")
    monkeypatch.setattr(S, "list_meshes", lambda *_a: [rock])
    tags, quelle, _sig, art = S.scan_mods(mods, ["Rock"], "cp77tools")["Rock"]
    assert tags == {"rb", "ebbrb"} and quelle == W.SOURCE_ARCHIVE and art == K.LEGS
    # Ohne WolvenKit: die .xl allein reicht -- später mit WolvenKit noch einmal
    monkeypatch.setattr(S, "list_meshes", lambda *_a: None)
    assert S.scan_mods(mods, ["Rock"], None)["Rock"][:2] == ({"rb", "ebbrb"}, W.SOURCE_NAME_ONLY)


def test_scan_pwa_ist_vanilla_nur_ohne_koerper_im_namen(tmp_path, monkeypatch):
    mods = tmp_path / "mods"
    pwa = "base\\garment\\torso\\t1_001_pwa_dress.mesh"
    for n in ("Kleid", "MESH - EBB (F)"):
        _archiv(mods / n / "archive/pc/mod/k.archive", [path_hash(pwa)])
    monkeypatch.setattr(S, "list_meshes", lambda *_a: [pwa])
    ergebnis = S.scan_mods(mods, ["Kleid", "MESH - EBB (F)"], "cp77tools")
    assert ergebnis["Kleid"][:2] == ({"vanilla"}, W.SOURCE_PWA)
    assert ergebnis["MESH - EBB (F)"][0] == {"ebb"}
    assert ergebnis["Kleid"][3] == K.TOP
    # Sagt der Trenner (oder das eigene Fach) etwas, gilt das vor der Vermutung
    assert W.effective({"vanilla"}, W.SOURCE_PWA, "Kleidung - EBB") == ({"ebb"}, W.SOURCE_GROUP)
    assert W.effective({"vanilla"}, W.SOURCE_PWA, "Kleidung") == ({"vanilla"}, W.SOURCE_PWA)
    # Ohne WolvenKit (Pfad nur aus der .xl) keine Vermutung -- kommt WolvenKit dazu, wird neu geprüft
    (mods / "Kleid/archive/pc/mod/k.xl").write_text(f"x:\n  - {pwa}\n", encoding="utf-8")
    monkeypatch.setattr(S, "list_meshes", lambda *_a: None)
    assert S.scan_mods(mods, ["Kleid"], None)["Kleid"][:2] == (set(), W.SOURCE_NAME_ONLY)


def test_art_merken_und_alte_pruefung_neu(tmp_path):
    mod = tmp_path / "Kleid"
    _archiv(mod / "archive/pc/mod/k.archive", [1])
    # Vor der Art geprüft (kein wardrobeKind) -> noch einmal
    (mod / "meta.ini").write_text(
        f"[General]\nwardrobeBodies=ebb\nwardrobeSource=archive\nwardrobeSig={W.signature(mod)}\n",
        encoding="utf-8")
    assert W.needs_scan(mod, wolvenkit=True)
    S.store(tmp_path, {"Kleid": ({"ebb"}, W.SOURCE_ARCHIVE, W.signature(mod), K.LEGS)})
    assert not W.needs_scan(mod, wolvenkit=True)
    assert W.kind_of(mod, "Kleid") == K.LEGS
    # Körper von Hand ändern lässt die Art stehen
    W.write_cached(mod, {"eve"}, W.SOURCE_MANUAL, "")
    assert W.kind_of(mod, "Kleid") == K.LEGS


# ── Feste Fächer ─────────────────────────────────────────────────────

_LABELS = {k: k.upper() for k in K.KINDS}


def _s() -> dict:
    return W._empty()


def test_feste_faecher_vorn_und_eigenes_wird_fest():
    s = _s()
    s["groups"] = ["Meins", "TOP"]
    assert G.ensure_fixed(s, _LABELS)
    assert s["groups"][:len(K.KINDS)] == [k.upper() for k in K.KINDS]
    assert s["groups"][-1] == "Meins"
    assert s["kinds"]["TOP"] == K.TOP
    assert not G.ensure_fixed(s, _LABELS)          # nichts mehr zu tun


def test_einsortieren_umsortieren_von_hand():
    s = _s()
    G.ensure_fixed(s, _LABELS)
    G.place(s, ["A", "B"], {"A": K.TOP, "B": K.OTHER}, origin="bekleidung - hyst")
    assert s["mods"] == {"A": "TOP", "B": "OTHER"}
    assert s["auto"] == ["A", "B"] and s["origin"]["B"] == "bekleidung - hyst"
    # Nach der Prüfung genauer erkannt
    assert G.resort(s, {"A": K.TOP, "B": K.FEET}) == [("B", "OTHER", "FEET")]
    # Von Hand verschoben: bleibt, wo es ist
    W.add_mods(s, ["B"], "Meins")
    G.set_by_hand(s, ["B"])
    assert G.resort(s, {"B": K.LEGS}) == []
    assert s["mods"]["B"] == "Meins"


def test_hinweis_fuer_den_koerper():
    s = _s()
    G.ensure_fixed(s, _LABELS)
    G.place(s, ["A"], {"A": K.TOP}, origin="bekleidung - hyst")
    W.add_mods(s, ["B"], "kleidung - eve")
    assert W.hint_text(s, "A") == "bekleidung - hyst"       # festes Fach: Trenner
    assert W.hint_text(s, "B") == "kleidung - eve"          # eigenes Fach: sein Name
    assert W.effective(set(), W.SOURCE_NAME, W.hint_text(s, "A"))[0] == {"ebb", "ebbp", "ebbn"}


def test_umbenennen():
    s = _s()
    G.ensure_fixed(s, _LABELS)
    G.place(s, ["A"], {"A": K.TOP})
    assert G.rename_group(s, "TOP", "Shirts")
    assert s["mods"]["A"] == "Shirts" and s["kinds"]["Shirts"] == K.TOP
    assert G.group_of_kind(s, K.TOP) == "Shirts"
    assert not G.rename_group(s, "Shirts", "LEGS")         # vergeben
    assert not G.rename_group(s, "Shirts", "  ")
    G.place(s, ["B"], {"B": K.TOP})
    assert s["mods"]["B"] == "Shirts"


def test_baum_kopf_und_gesicht():
    s = _s()
    G.ensure_fixed(s, _LABELS)
    W.add_mods(s, ["X"], "Meins")
    baum = dict(G.tree(s))
    assert baum["HEAD"] == ["JEWELRY", "GLASSES", "HEADWEAR"]
    assert "JEWELRY" not in baum and baum["TOP"] == [] and "Meins" in baum


def test_speichern_laden(tmp_path):
    prof = tmp_path / "profiles"
    s = _s()
    G.ensure_fixed(s, _LABELS)
    G.place(s, ["A"], {"A": K.LEGS}, origin="hosen - rb")
    W.save_settings(prof, s)
    neu = W.load_settings(prof)
    # Leere feste Fächer bleiben (sonst ginge ein neuer Name verloren)
    assert neu["groups"] == s["groups"]
    assert neu["kinds"] == s["kinds"] and neu["auto"] == ["A"]
    assert neu["origin"] == {"A": "hosen - rb"}
    W.rename_mod(prof, "A", "A2")
    neu = W.load_settings(prof)
    assert neu["auto"] == ["A2"] and neu["origin"] == {"A2": "hosen - rb"}
    W.remove_mod(prof, "A2")
    neu = W.load_settings(prof)
    assert neu["auto"] == [] and neu["origin"] == {}


def test_kaputte_arten_fallen_weg(tmp_path):
    import json
    datei = tmp_path / "Default" / "wardrobe.json"
    datei.parent.mkdir(parents=True)
    datei.write_text(json.dumps({"mods": {"A": "X"}, "kinds": {"X": "top", "Y": "top", "Z": "quatsch",
                                                               "": "legs"},
                                 "auto": ["A", "A", "weg", 3], "origin": {"A": 5, "weg": "x"}}))
    s = W.load_settings(tmp_path)
    assert s["kinds"] == {"X": "top"}
    assert s["auto"] == ["A"] and s["origin"] == {}


def test_koerper_aus_der_mod_vor_dem_eigenen_namen(tmp_path, monkeypatch):
    """Marc 13.12.: der Ordnername ist frei änderbar und kann falsch sein."""
    from anvil.core import wardrobe_scan as S
    monkeypatch.setattr(S, "list_meshes", lambda *_a: None)
    mods = tmp_path / ".mods"
    # Archiv-Dateiname sagt Vanilla, Marc hat „EBB“ angehängt
    _archiv(mods / "Rock EBB/archive/pc/mod/rock_vanilla.archive", [1])
    # Download-Datei sagt EBBP, das Archiv nichts
    _archiv(mods / "Top EBB/archive/pc/mod/top.archive", [2])
    (mods / "Top EBB/meta.ini").write_text(
        "[General]\ninstallationFile=Top - Hyst EBB P-123-1-0.zip\n", encoding="utf-8")
    # Neueste Datei zählt nur, wenn sie die installierte ist
    _archiv(mods / "Hemd/archive/pc/mod/hemd.archive", [3])
    (mods / "Hemd/meta.ini").write_text(
        "[General]\nfileid=5\nnewestFileId=6\nnewestFileName=Hemd - Solo-1-2.zip\n", encoding="utf-8")
    # Nur Marcs Name
    _archiv(mods / "Kleid - EVE/archive/pc/mod/k.archive", [4])
    ergebnis = S.scan_mods(mods, ["Rock EBB", "Top EBB", "Hemd", "Kleid - EVE"], None)
    assert ergebnis["Rock EBB"][:2] == ({"vanilla"}, W.SOURCE_NAME_ONLY)
    assert ergebnis["Top EBB"][:2] == ({"ebbp"}, W.SOURCE_NAME_ONLY)
    assert ergebnis["Hemd"][:2] == (set(), W.SOURCE_NAME_ONLY)
    assert ergebnis["Kleid - EVE"][:2] == ({"eve"}, W.SOURCE_OWN_ONLY)
    # Mit WolvenKit wird „nur Marcs Name“ noch einmal geprüft
    S.store(mods, ergebnis)
    assert W.needs_scan(mods / "Kleid - EVE", wolvenkit=True)
    assert not W.needs_scan(mods / "Kleid - EVE", wolvenkit=False)


def test_widerspruch_eigener_name():
    # Name sagt EBB, Mod ist für Vanilla: falsch abgelegt?
    assert W.name_conflict("Rock EBB", {"vanilla"}, W.SOURCE_NAME) == {"ebb"}
    # Passt zusammen (auch über ALSO_FITS: EVB trägt Vanilla)
    assert W.name_conflict("Rock EBB", {"ebb", "ebbrb"}, W.SOURCE_ARCHIVE) == set()
    assert W.name_conflict("Rock EVB", {"vanilla"}, W.SOURCE_ARCHIVE) == set()
    # Ohne Körper im Namen, von Hand, oder der Name ist die Quelle: nichts
    assert W.name_conflict("Rock", {"vanilla"}, W.SOURCE_NAME) == set()
    assert W.name_conflict("Rock EBB", {"vanilla"}, W.SOURCE_MANUAL) == set()
    assert W.name_conflict("Rock EBB", {"ebb"}, W.SOURCE_OWN) == set()
    assert W.name_conflict("Rock EBB", set(), W.SOURCE_NAME) == set()
    # Verwandt in beide Richtungen, mehr Körper im Namen als in der Mod
    assert W.name_conflict("Rock RB", {"ebbrb"}, W.SOURCE_ARCHIVE) == set()
    assert W.name_conflict("Rock Vanilla", {"evb"}, W.SOURCE_ARCHIVE) == set()
    assert W.name_conflict("Top EBB EBBP", {"ebb"}, W.SOURCE_ARCHIVE) == {"ebbp"}


def test_download_name(tmp_path):
    mod = tmp_path / "m"
    mod.mkdir()

    def meta(text):
        (mod / "meta.ini").write_text("[General]\n" + text, encoding="utf-8")
    meta("installationFile=C:\\Downloads\\Top - EBB-1-2.zip\nnewestFileName=Top - Solo.zip\n"
         "fileid=1\nnewestFileId=1\n")
    assert W.download_name(mod) == "Top - EBB-1-2"        # installierte Datei geht vor
    meta("fileid=1\nnewestFileId=1\nnewestFileName=Top - Solo-1.zip\n")
    assert W.download_name(mod) == "Top - Solo-1"         # neueste = installierte
    meta("fileid=1\nnewestFileId=2\nnewestFileName=Top - Solo-1.zip\n")
    assert W.download_name(mod) == ""
    meta("")
    assert W.download_name(mod) == ""


def test_alte_pruefung_wird_wiederholt(tmp_path):
    from anvil.core.mod_metadata import write_meta_ini
    mod = tmp_path / "Rock EBB"
    _archiv(mod / "archive/pc/mod/rock.archive", [1])
    W.write_cached(mod, {"ebb"}, W.SOURCE_NAME, W.signature(mod), "legs")
    assert not W.needs_scan(mod, wolvenkit=False)
    # Mit den alten Regeln geprüft (kein wardrobeScan): noch einmal
    write_meta_ini(mod, {"wardrobeScan": ""})
    assert W.needs_scan(mod, wolvenkit=False)
    # Von Hand Gesetztes bleibt
    W.write_cached(mod, {"ebb"}, W.SOURCE_MANUAL, "")
    write_meta_ini(mod, {"wardrobeScan": ""})
    assert not W.needs_scan(mod, wolvenkit=False)


def test_namen_ebbpn_und_big_boobs():
    assert W.bodies_from_name("MESH - EBBPN") == {"ebbp", "ebbn"}
    assert W.bodies_from_name("Top EBBPN RB") == {"ebbprb", "ebbnrb"}
    assert W.bodies_from_name("Top EBBPNRB") == {"ebbprb", "ebbnrb"}
    assert W.bodies_from_name("Top - Big Boobs RB") == {"ebbrb"}
    assert W.bodies_from_name("Top - Enhanced Big Breasts Big Butt") == {"ebbrb"}
    assert W.bodies_from_name("Alt Tank - Hyst Enhanced Big Breasts") == {"ebb"}
    assert W.bodies_from_name("Lace Underwear - Big boobs") == {"ebb"}
    assert W.bodies_from_name("lace underwear p3 bigboobs") == {"ebb"}
    assert W.bodies_from_name("(BigBooba) Short Dress for Fem V") == {"ebb"}
    # Big Butt/Booty bleibt RB, „Big Body“ bleibt Big
    assert W.bodies_from_name("Skirt - Big Booty") == {"rb"}
    assert W.bodies_from_name("Small or Big Body") == {"small", "big"}


def test_ebbn_zusatz_mit_ebb_meshes(tmp_path, monkeypatch):
    """Marc 13.12.: „Elusive Dress - EBBN Addon“ hat nur …_ebb/_ebbp.mesh."""
    from anvil.core import wardrobe_scan as S
    mods = tmp_path / ".mods"
    m1 = r"sub\\elusive_dress_w_ebb.mesh"
    m2 = r"sub\\elusive_dress_w_ebbp.mesh"
    m3 = r"x\\top_w_ebb.mesh"
    _archiv(mods / "Elusive/archive/pc/mod/0_Sub_ElusiveDress_EBBN.archive",
            [path_hash(m1), path_hash(m2)])
    _archiv(mods / "Top/archive/pc/mod/top.archive", [path_hash(m3)])
    monkeypatch.setattr(S, "list_meshes", lambda *_a: [m1, m2, m3])
    ergebnis = S.scan_mods(mods, ["Elusive", "Top"], "wk")
    assert ergebnis["Elusive"][:2] == ({"ebb", "ebbp", "ebbn"}, W.SOURCE_ARCHIVE)
    assert ergebnis["Top"][:2] == ({"ebb"}, W.SOURCE_ARCHIVE)
    assert W.n_variants({"ebbrb"}, {"ebbnrb"}) == {"ebbnrb"}
    assert W.n_variants({"vanilla"}, {"ebbn"}) == set()
