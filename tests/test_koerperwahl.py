"""Körperwahl: Erkennung, Familien, Wechsel zwischen Körpern eines Profils."""

import json

from anvil.core import body_choice as C
from anvil.core import wardrobe as W
from anvil.core.crash.order_rules import BODY_MESH

RUMPF = BODY_MESH["f"]


# ── Erkennung ────────────────────────────────────────────────────────

def test_koerper_vorne_im_mesh_namen():
    assert W.bodies_from_meshes(["a\\ebbp_top.mesh"]) == {"ebbp"}
    assert W.bodies_from_meshes(["a\\solo_small_upper.mesh"]) == {"solo_small"}
    # Mehrdeutige Wörter vorne zählen nicht
    assert W.bodies_from_meshes(["a\\angel_wings.mesh"]) == set()
    assert W.bodies_from_meshes(["a\\rb_pants.mesh", "a\\eve_top.mesh"]) == set()
    # Hinten geht weiter vor
    assert W.bodies_from_meshes(["a\\top_ebb.mesh"]) == {"ebb"}
    # Ein Wort allein ist kein Körper davor
    assert W.bodies_from_meshes(["a\\eve.mesh"]) == {"eve"}


def test_bigbutt_in_einem_wort_ist_rb():
    assert W.bodies_from_name("LostInACaveXVeegee Suit bigbutt") == {"rb"}
    assert W.bodies_from_name("Suit - Big Booty") == {"rb"}
    assert "ebbrb" in W.bodies_from_name("Hyst BigBreastsBody v5.0 - BIG BOOTY (EBBRB)")
    # Po-Zusatz für Vanilla bleibt kein Körper
    assert W.bodies_from_name("Vanilla Butt Skirt") == set()


def test_rb_kleidung_passt_auf_jeden_rb_koerper():
    for body in ("ebbrb", "ebbprb", "ebbnrb", "rb"):
        assert W.fits(body, {"rb"}) is True
    # EBB-Kleidung passt nicht auf EBB RB (Clipping), RB nicht auf EBB
    assert W.fits("ebbrb", {"ebb"}) is False
    assert W.fits("ebb", {"rb"}) is False


def test_fach_name_als_dritte_stufe():
    assert W.bodies_from_group("bekliedung- ebb - ebbp") == {"ebb", "ebbp"}
    assert W.bodies_from_group("Kleidung - hyst_separator") == {"ebb", "ebbp", "ebbn"}
    alle = W.bodies_from_group("bekleidung - all")
    assert "vanilla" in alle and "solo" in alle
    # RB nur, wenn es in der Mod steht
    assert not any(t.endswith("rb") for t in alle | W.bodies_from_group("hyst"))
    assert W.bodies_from_group("Bekleidung") == set()


def test_fach_nur_wenn_in_der_mod_nichts_steht():
    assert W.effective(set(), W.SOURCE_ARCHIVE, "kleidung - ebb") == ({"ebb"}, W.SOURCE_GROUP)
    assert W.effective(set(), W.SOURCE_NAME_ONLY, "kleidung - solo") == ({"solo"}, W.SOURCE_GROUP)
    # Gefunden, von Hand oder noch nicht geprüft: bleibt
    assert W.effective({"eve"}, W.SOURCE_ARCHIVE, "kleidung - ebb") == ({"eve"}, W.SOURCE_ARCHIVE)
    assert W.effective(set(), W.SOURCE_MANUAL, "kleidung - ebb") == (set(), W.SOURCE_MANUAL)
    assert W.effective(set(), "", "kleidung - ebb") == (set(), "")
    assert W.effective(set(), W.SOURCE_NAME, "Bekleidung") == (set(), W.SOURCE_NAME)


# ── Familien ─────────────────────────────────────────────────────────

def test_familien():
    assert W.family_of("ebbprb") == "hyst"
    assert W.family_of("solo_small") == "solo"
    assert W.family_of("vhd") == "vanilla"
    assert W.family_of("evb") == "vanilla"
    assert W.family_of("vbr") == "vanilla"
    assert W.family_conflict({"vbr"}, "ebb") == "vanilla"
    assert W.family_of("rb") == "rb"
    assert W.family_of("") == ""
    assert W.family_conflict({"ebb", "ebbrb"}, "ebbp") == ""
    assert W.family_conflict({"ebb"}, "solo") == "hyst"
    assert W.family_conflict({"solo"}, "ebbrb") == "solo"
    # EVB und VTK Vanilla HD dürfen zusammen in ein Profil
    assert W.family_conflict({"vhd"}, "evb") == ""
    assert W.family_conflict({"evb"}, "ebb") == "vanilla"
    assert W.family_conflict(set(), "solo") == ""
    assert W.family_conflict({"ebb"}, "") == ""


def test_profil_mit_mehreren_koerpern_bekommt_beide_kleidungen():
    koerper = {"lx": {"ebb", "ebbrb"}, "solo": {"solo"}, "leer": set()}
    assert W.targets({"ebbrb"}, True, koerper, set()) == {"lx"}
    assert W.targets({"ebb"}, True, koerper, set()) == {"lx"}
    assert W.targets({"rb"}, True, koerper, set()) == {"lx"}
    assert W.targets({"solo", "ebb"}, True, koerper, set()) == {"lx", "solo"}
    assert W.fits_any({"ebb", "ebbrb"}, {"eve"}) is False
    assert W.fits_any(set(), {"eve"}) is None
    assert W.fits_any("ebb", {"ebb"}) is True


def test_koerper_mods_eines_profils(tmp_path):
    archive = {"Hyst EBB": {"a": {RUMPF}}, "Hyst EBB RB": {"a": {RUMPF, 5}},
               "Haut": {"a": {5}}, "EVE BODY": {"a": {RUMPF}}}
    (tmp_path / "EVE BODY").mkdir()
    (tmp_path / "EVE BODY" / "x.xl").write_text("bodyTypes: [EVE]\n", encoding="utf-8")
    reihe = ["Haut", "Hyst EBB", "Hyst EBB RB", "EVE BODY", "fehlt"]
    assert W.body_mods(tmp_path, reihe, lambda n: archive.get(n, {})) == [
        ("Hyst EBB", "ebb"), ("Hyst EBB RB", "ebbrb"), ("EVE BODY", "eve")]


def test_vbr_ist_ein_eigener_koerper(tmp_path):
    lang = "VBR 2.0 - Vanilla Body Redux Mod"
    for name in (lang, "VBR 2.0", "Vanilla Body Redux", "Mein Körper"):
        (tmp_path / name / "archive").mkdir(parents=True)
        (tmp_path / name / "archive" / "VBR 2.0.archive").write_bytes(b"")
        assert W.body_of_mod(tmp_path, name) == "vbr"
        assert W.detect_profile_body(tmp_path, [name], lambda n: {"a": {RUMPF}}) == "vbr"
    # Beiwerk nennt einen anderen Körper: lieber unbekannt als falsch
    (tmp_path / "Mein Körper" / "archive" / "EVB_nipples.archive").write_bytes(b"")
    assert W.body_of_mod(tmp_path, "Mein Körper") == ""
    assert W.bodies_from_name(lang) == {"vbr"}
    # „Vanilla Body“ ohne Redux bleibt Vanilla-Kleidung
    assert W.bodies_from_name("Boho Dress - Vanilla Body (F)") == {"vanilla"}
    assert W.bodies_from_meshes(["a\\rock_w_vbr.mesh"]) == {"vbr"}
    assert all(W.fits("vbr", {t}) for t in ("vanilla", "vhd", "evb"))
    assert W.fits("vbr", {"ebb"}) is False and W.fits("vbr", {"eve"}) is False
    assert W.fits("vanilla", {"vbr"}) is False


# ── Gemerkte Schalter ────────────────────────────────────────────────

def test_gemerkte_schalter_speichern_umbenennen(tmp_path):
    prof = tmp_path / ".profiles"
    s = W.load_settings(prof)
    s["choices"] = {"lx": {"Hyst EBB": {"Haut A": True, "Rock": False}}}
    W.save_settings(prof, s)
    W.rename_mod(prof, "Haut A", "Haut A2")
    W.rename_mod(prof, "Hyst EBB", "Hyst EBB 2")
    W.rename_profile(prof, "lx", "LX")
    assert W.load_settings(prof)["choices"] == {"LX": {"Hyst EBB 2": {"Haut A2": True, "Rock": False}}}
    W.remove_mod(prof, "Rock")
    assert W.load_settings(prof)["choices"] == {"LX": {"Hyst EBB 2": {"Haut A2": True}}}
    W.remove_mod(prof, "Hyst EBB 2")
    assert W.load_settings(prof)["choices"] == {}
    s = W.load_settings(prof)
    s["choices"] = {"LX": {"K": {"m": True}}}
    W.save_settings(prof, s)
    W.remove_profile(prof, "LX")
    assert W.load_settings(prof)["choices"] == {}


def test_kaputte_gemerkte_schalter(tmp_path):
    prof = tmp_path / ".profiles"
    (prof / "Default").mkdir(parents=True)
    (prof / "Default" / W.WARDROBE_FILE).write_text(json.dumps({"choices": {
        "lx": {"K": {"a": True, "b": "ja"}, "L": [], "": {"c": True}},
        "y": "kaputt", "z": {}}}))
    assert W.load_settings(prof)["choices"] == {"lx": {"K": {"a": True}}}


# ── Wechsel ──────────────────────────────────────────────────────────

BODIES = [("Hyst EBB", "ebb"), ("Hyst EBB RB", "ebbrb")]
KLEIDUNG = {"Rock EBB": {"ebb"}, "Rock RB": {"ebbrb"}, "Kleid beide": {"ebb", "ebbrb"},
            "Hose RB": {"rb"}, "Unbekannt": set()}


def test_wechsel_schaltet_kleidung_passend():
    an = {"Hyst EBB", "Rock EBB", "Kleid beide", "Haut A", "Unbekannt", "Pistole"}
    neu = C.switch(an, BODIES, "Hyst EBB RB", KLEIDUNG)
    # Haut & Co. fasst Anvil nicht an
    assert neu == {"Hyst EBB RB", "Rock RB", "Hose RB", "Kleid beide", "Haut A",
                   "Unbekannt", "Pistole"}
    # Zurück: EBB-Rock wieder an, RB aus
    zurueck = C.switch(neu, BODIES, "Hyst EBB", KLEIDUNG)
    assert zurueck == an


def test_wechsel_mit_gemerktem():
    an = {"Hyst EBB", "Rock EBB", "Kleid beide", "Haut A"}
    # Alte Merker für Haut (aus der Zeit mit Gruppen) zählen nicht mehr
    gemerkt = {"Haut A": False, "Haut B": True, "Kleid beide": False, "Rock EBB": True}
    neu = C.switch(an, BODIES, "Hyst EBB RB", KLEIDUNG, gemerkt)
    # Gemerktes gilt -- nur unpassende Kleidung bleibt immer aus
    assert neu == {"Hyst EBB RB", "Rock RB", "Hose RB", "Haut A"}
    assert C.remember(neu, KLEIDUNG) == {
        "Rock EBB": False, "Rock RB": True, "Kleid beide": False, "Hose RB": True,
        "Unbekannt": False}


def test_in_der_liste_angeschaltet_zaehlt_der_andere_als_alter():
    # Beide an (gerade in der Liste angeschaltet): der andere war der alte
    an = {"Hyst EBB", "Hyst EBB RB", "Rock EBB", "Kleid beide"}
    assert C.switch(an, BODIES, "Hyst EBB RB", KLEIDUNG) == {
        "Hyst EBB RB", "Rock RB", "Hose RB", "Kleid beide"}
    # Vorher gar kein Körper: passende Kleidung an
    assert C.switch({"Pistole"}, BODIES, "Hyst EBB", KLEIDUNG) == {
        "Hyst EBB", "Rock EBB", "Kleid beide", "Pistole"}
    assert C.active_body({"Hyst EBB RB"}, BODIES) == "Hyst EBB RB"
    assert C.active_body(set(), BODIES) == ""


def test_wechsel_zwischen_evb_und_vtk_vanilla_hd():
    koerper = [("VTK Vanilla HD - Body", "vhd"), ("Hyst Enhanced Vanilla Breasts", "evb")]
    kleidung = {"Vanilla Kleid": {"vanilla"}, "Nur EVB": {"evb"}, "Nur VHD": {"vhd"}}
    an = {"Hyst Enhanced Vanilla Breasts", "Vanilla Kleid", "Nur EVB"}
    neu = C.switch(an, koerper, "VTK Vanilla HD - Body", kleidung)
    # Vanilla-Kleidung bleibt, nur-EVB geht aus, nur-VHD geht an
    assert neu == {"VTK Vanilla HD - Body", "Vanilla Kleid", "Nur VHD"}
    assert C.switch(neu, koerper, "Hyst Enhanced Vanilla Breasts", kleidung) == an


def test_angel_gehoert_zur_familie_hyst():
    """Marc 13.12.: Angel ist von Hyst -- wechselbar mit EBB, aber eigene Kleidung."""
    from anvil.core import wardrobe as W
    assert W.family_of("angel") == W.family_of("ebbrb") == "hyst"
    assert W.family_conflict({"ebbrb"}, "angel") == ""
    assert W.fits("angel", {"ebb"}) is False
    assert W.fits("ebbrb", {"angel"}) is False
