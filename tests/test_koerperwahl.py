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
    assert W.family_of("evb") == "evb"
    assert W.family_of("rb") == "rb"
    assert W.family_of("") == ""
    assert W.family_conflict({"ebb", "ebbrb"}, "ebbp") == ""
    assert W.family_conflict({"ebb"}, "solo") == "hyst"
    assert W.family_conflict({"solo"}, "ebbrb") == "solo"
    assert W.family_conflict({"vhd"}, "evb") == "vanilla"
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


# ── Gruppen am Körper ────────────────────────────────────────────────

def test_gruppen_der_mods_am_koerper():
    archive = {
        "Hyst EBB": {"a": {RUMPF, 1, 2, 3}},
        "Haut A": {"a": {1, 50}}, "Haut B": {"a": {1, 51}},
        "Tattoo": {"a": {2, 60}}, "Tattoo Zusatz": {"a": {60}},
        "Waffe": {"a": {99}}, "Füße": {"a": {3}},
    }
    namen = ["Waffe", "Tattoo", "Haut B", "Hyst EBB", "Füße", "Haut A"]
    gruppen = C.related_groups(namen, ["Hyst EBB"], lambda n: archive.get(n, {}))
    assert gruppen == [["Tattoo"], ["Haut B", "Haut A"], ["Füße"]]
    # Kette: Haut B verbindet zwei Gruppen
    archive["Haut B"] = {"a": {1, 2}}
    gruppen = C.related_groups(namen, ["Hyst EBB"], lambda n: archive.get(n, {}))
    assert gruppen == [["Tattoo", "Haut B", "Haut A"], ["Füße"]]
    assert C.related_groups(namen, [], lambda n: archive.get(n, {})) == []


def test_gesicht_gehoert_nicht_zum_koerper():
    from anvil.core.crash.order_rules import key_hash
    kopf = key_hash("head", "f_mesh")
    augen = key_hash("eyes", "f_mesh")
    archive = {"Hyst EBB": {"a": {RUMPF, kopf, augen, 1}},
               "Gesicht": {"a": {kopf}}, "Augen": {"a": {augen}}, "Haut": {"a": {1}}}
    gruppen = C.related_groups(["Gesicht", "Augen", "Haut", "Hyst EBB"], ["Hyst EBB"],
                               lambda n: archive.get(n, {}))
    assert gruppen == [["Haut"]]


# ── Wechsel ──────────────────────────────────────────────────────────

BODIES = [("Hyst EBB", "ebb"), ("Hyst EBB RB", "ebbrb")]
KLEIDUNG = {"Rock EBB": {"ebb"}, "Rock RB": {"ebbrb"}, "Kleid beide": {"ebb", "ebbrb"},
            "Hose RB": {"rb"}, "Unbekannt": set()}
HAUT = ["Haut A", "Haut B"]


def test_wechsel_schaltet_kleidung_passend():
    an = {"Hyst EBB", "Rock EBB", "Kleid beide", "Haut A", "Unbekannt", "Pistole"}
    neu = C.switch(an, BODIES, "Hyst EBB RB", HAUT, KLEIDUNG)
    assert neu == {"Hyst EBB RB", "Rock RB", "Hose RB", "Kleid beide", "Haut A",
                   "Unbekannt", "Pistole"}
    # Zurück: EBB-Rock wieder an, RB aus
    zurueck = C.switch(neu, BODIES, "Hyst EBB", HAUT, KLEIDUNG)
    assert zurueck == an


def test_wechsel_mit_gemerktem_und_gewaehltem():
    an = {"Hyst EBB", "Rock EBB", "Kleid beide", "Haut A"}
    gemerkt = {"Haut A": False, "Haut B": True, "Kleid beide": False, "Rock EBB": True}
    neu = C.switch(an, BODIES, "Hyst EBB RB", HAUT, KLEIDUNG, gemerkt)
    # Gemerktes gilt -- nur unpassende Kleidung bleibt immer aus
    assert neu == {"Hyst EBB RB", "Rock RB", "Hose RB", "Haut B"}
    neu = C.switch(an, BODIES, "Hyst EBB RB", HAUT, KLEIDUNG, gemerkt, {"Haut B": False})
    assert "Haut B" not in neu
    assert C.remember(neu, HAUT, KLEIDUNG) == {
        "Haut A": False, "Haut B": False, "Rock EBB": False, "Rock RB": True,
        "Kleid beide": False, "Hose RB": True, "Unbekannt": False}


def test_in_der_liste_angeschaltet_zaehlt_der_andere_als_alter():
    # Beide an (gerade in der Liste angeschaltet): der andere war der alte
    an = {"Hyst EBB", "Hyst EBB RB", "Rock EBB", "Kleid beide"}
    assert C.switch(an, BODIES, "Hyst EBB RB", HAUT, KLEIDUNG) == {
        "Hyst EBB RB", "Rock RB", "Hose RB", "Kleid beide"}
    # Vorher gar kein Körper: passende Kleidung an
    assert C.switch({"Pistole"}, BODIES, "Hyst EBB", HAUT, KLEIDUNG) == {
        "Hyst EBB", "Rock EBB", "Kleid beide", "Pistole"}
    # Nur Haut umgeschaltet, Körper bleibt
    an = {"Hyst EBB", "Rock EBB"}
    assert C.switch(an, BODIES, "Hyst EBB", HAUT, KLEIDUNG, None, {"Haut B": True}) == {
        "Hyst EBB", "Rock EBB", "Haut B"}
    assert C.active_body({"Hyst EBB RB"}, BODIES) == "Hyst EBB RB"
    assert C.active_body(set(), BODIES) == ""


def test_nur_direkte_ueberschneidung_schliesst_aus():
    archive = {"Haut A": {"a": {1, 2}}, "Haut B": {"a": {2, 3}}, "Tattoo": {"a": {3}}}
    aus = C.clashes(["Haut A", "Haut B", "Tattoo"], lambda n: archive.get(n, {}))
    # Kette A–B–Tattoo: A und Tattoo teilen nichts
    assert aus == {"Haut A": {"Haut B"}, "Haut B": {"Haut A", "Tattoo"}, "Tattoo": {"Haut B"}}
