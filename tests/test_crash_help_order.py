"""Reihenfolge-Check des Crash-Helpers: wer gewinnt, was ist zu viel, Sortieren, Seite."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from anvil.core.crash import order_check, order_rules as R
from anvil.core.crash.model import Result
from anvil.core.crash.order_check import OrderMod, check

PC = "archive/pc/mod/"
F_BODY, F_MORPH = R.BODY_MESH["f"], R.key_hash("body", "f_morph")
FEET_APP = R.key_hash("feet", "app_base")
EYES = R.EYE_MESH[0]


def mod(name, pos, files, archive="", **kw):
    archive = archive or f"{PC}{name.replace(' ', '_')}.archive"
    label = kw.pop("label", name)
    return OrderMod(name=name, pos=pos, archives={archive: frozenset(files)}, label=label, **kw)


def kinds(found):
    return sorted(f.kind for f in found)


def by_kind(found, kind):
    return [f for f in found if f.kind == kind]


# ── Wer gewinnt ─────────────────────────────────────────────────────

def test_obere_mod_gewinnt_untere_wirkt_nicht():
    found = check([mod("Oben", 0, {1, 2}), mod("Unten", 1, {1, 2, 3}), mod("Klein", 2, {1})])
    hidden = by_kind(found, "hidden")
    assert [f.mods for f in hidden] == [["Klein", "Oben"]]
    assert hidden[0].group == "too_many" and hidden[0].off == ["Klein"]
    # weiter unten verdeckt: der Knopf schiebt sie darüber
    assert hidden[0].move == ("Klein", "Oben")


def test_viele_mods_breiterer_zaehler_dreht_nichts_um():
    mods = [mod(f"m{i}", i, {1000 + i, 5000 + i}) for i in range(1200)]
    mods.append(mod("Letzte", 1200, {1000}))
    hidden = by_kind(check(mods), "hidden")
    assert [f.mods for f in hidden] == [["Letzte", "m0"]]


def test_dateiname_behalten_kann_oben_trotzdem_verlieren():
    # „zz_…“ ohne Zähler sortiert hinter jede Zahl -- die obere Mod verliert
    top = mod("Behalten", 0, {1}, archive=f"{PC}zz_name.archive", keeps_names=True)
    hidden = by_kind(check([top, mod("Unten", 1, {1, 2})]), "hidden")
    assert [f.mods for f in hidden] == [["Behalten", "Unten"]]
    assert hidden[0].move is None          # Verschieben hilft hier nicht


def test_redmod_verliert_immer():
    red = mod("RedMod", 0, {1}, archive="mods/RedMod/archives/x.archive")
    assert [f.mods for f in by_kind(check([red, mod("Normal", 1, {1, 2})]), "hidden")] == [["RedMod", "Normal"]]


def test_gleichnamiges_archiv_der_unteren_mod_kommt_gar_nicht_an():
    a = mod("A", 0, {1}, archive=f"{PC}same.archive")
    b = mod("B", 1, {7, 8}, archive=f"{PC}same.archive")
    hidden = by_kind(check([a, b]), "hidden")
    assert [f.mods for f in hidden] == [["B", "A"]]


# ── Zu viel ─────────────────────────────────────────────────────────

def test_dieselbe_mod_unter_zwei_namen():
    found = check([mod("ND_Pirate's_bride", 0, {1, 2}), mod("ND Pirate's bride", 1, {1, 3})])
    assert kinds(found) == ["duplicate"]
    assert sorted(found[0].off) == ["ND Pirate's bride", "ND_Pirate's_bride"]


def test_gleiche_dateien_alle_in_einem_fund():
    found = check([mod("Flat", 0, {1, 2}), mod("Bulge", 1, {1, 2}), mod("Other", 2, {1, 2})])
    assert kinds(found) == ["same_files"]
    assert sorted(found[0].mods) == ["Bulge", "Flat", "Other"]


def test_refit_packs_von_anrui_sind_varianten():
    packs = [mod(f"Refit pack - {n}", i, {1, 2, 3, 10 + i}, nexus_id=7773, category="OPTIONAL")
             for i, n in enumerate(("BOOBA", "BOOBABUTT", "BUTT"))]
    found = by_kind(check(packs), "variants")
    assert len(found) == 1 and len(found[0].off) == 3


def test_kopf_und_koerper_derselben_mod_sind_keine_varianten():
    head = mod("VTK Head", 0, {1, 2, 3, 4, 5}, nexus_id=5, category="MAIN")
    body = mod("VTK Body", 1, {5, 6, 7, 8, 9}, nexus_id=5, category="MAIN")
    assert by_kind(check([head, body]), "variants") == []


def test_zwei_koerper():
    found = check([mod("VTK Vanilla HD - Body", 0, {F_BODY, F_MORPH, 1}),
                   mod("Hyst EBB Body", 1, {F_BODY, F_MORPH, 2})])
    two = by_kind(found, "two_bodies")
    assert len(two) == 1 and two[0].level == "high" and two[0].area == "body"
    assert two[0].off == ["Hyst EBB Body"]       # sichtbar ist der obere
    assert by_kind(found, "paired_order") == [] and by_kind(found, "hidden") == []


def test_koerper_zusatz_ist_kein_zweiter_koerper_und_muss_oben_stehen():
    body = mod("VTK Vanilla HD - Body", 0, {F_BODY, 1})
    big = mod("VTK Small and Big Body", 1, {F_BODY})
    found = check([body, big])
    assert by_kind(found, "two_bodies") == []
    known = by_kind(found, "known_order")
    assert len(known) == 1 and known[0].move == ("VTK Small and Big Body", "VTK Vanilla HD - Body")
    assert known[0].source.endswith("/19286")


def test_fuss_mod_mit_koerper_ist_zu_viel():
    body = mod("VTK Vanilla HD - Body", 0, {F_BODY, FEET_APP, 1})
    feet = mod("Vanilla - Togglable Feet FemV", 1, {FEET_APP, 2})
    found = check([body, feet])
    f = by_kind(found, "feet_with_body")
    assert len(f) == 1 and f[0].off == ["Vanilla - Togglable Feet FemV"] and f[0].area == "feet"
    assert by_kind(found, "hidden") == []


def test_zwei_fuss_mods():
    found = check([mod("Toggleable Feet", 0, {1}, nexus_id=7049), mod("Feet 2.5 Update", 1, {2}, nexus_id=36363)])
    assert kinds(found) == ["feet_twice"]


def test_fuss_mod_femv_und_mascv_gehoeren_zusammen():
    found = check([mod("Togglable Feet FemV", 0, {1}, nexus_id=7049, category="MAIN"),
                   mod("Togglable Feet MascV", 1, {2}, nexus_id=7049, category="MAIN")])
    assert found == []


# ── Reihenfolge ─────────────────────────────────────────────────────

def test_patch_unter_original_wird_gemeldet_darueber_nicht():
    base = mod("Dark Future", 0, {1, 2, 3})
    patch = mod("Dark Future - Deutsch", 1, {1})
    found = check([base, patch])
    order = by_kind(found, "patch_order")
    assert len(order) == 1 and order[0].move == ("Dark Future - Deutsch", "Dark Future")
    assert by_kind(found, "hidden") == []
    patch.pos, base.pos = 0, 1
    assert check([patch, base]) == []


def test_optionale_datei_kleiner_als_hauptdatei_ist_zusatz():
    main = mod("Corset Main", 0, {1, 2, 3, 4}, nexus_id=9, category="MAIN")
    opt = mod("Corset Solo", 1, {1}, nexus_id=9, category="OPTIONAL")
    found = check([main, opt])
    assert [f.move for f in by_kind(found, "patch_order")] == [("Corset Solo", "Corset Main")]


def test_mesh_replacer_ist_zusatz():
    main = mod("Party Dress - Core", 0, {1, 2, 3}, nexus_id=9, category="MAIN")
    rep = mod("Party Dress Mesh Replacer - EBBN", 1, {1, 2, 3}, nexus_id=9, category="MAIN")
    found = check([main, rep])
    assert by_kind(found, "same_files") == []
    assert [f.move for f in by_kind(found, "patch_order")] == [(rep.name, main.name)]


def test_fremder_kopf_schlaegt_unique_eyes():
    grace = mod("FemV - RE9 Grace", 0, {EYES, 1})
    ue = mod("Unique Eyes - Core", 1, {EYES, 2})
    found = check([grace, ue])
    eyes = by_kind(found, "eyes_order")
    assert len(eyes) == 1 and eyes[0].move == ("Unique Eyes - Core", "FemV - RE9 Grace")
    assert eyes[0].area == "eyes" and eyes[0].level == "high"


def test_wimpern_kopf_darf_unique_eyes_schlagen():
    lashes = mod("Eyelashes base head", 0, {EYES, 1})
    assert check([lashes, mod("Unique Eyes - Core", 1, {EYES, 2})]) == []


def test_wimpern_unter_unique_eyes_ist_falsch():
    found = check([mod("Unique Eyes - Core", 0, {EYES, 2}), mod("Eyelashes base head", 1, {EYES, 1})])
    assert kinds(found) == ["known_order"]


def test_modell_und_form_von_verschiedenen_mods():
    body = mod("Body", 1, {F_BODY, F_MORPH, 1})
    morph = mod("Morph Tweak", 0, {F_MORPH, 2})
    found = check([morph, body])
    paired = by_kind(found, "paired_order")
    assert len(paired) == 1 and paired[0].move == ("Body", "Morph Tweak") and paired[0].area == "body"


# ── Hinweise ────────────────────────────────────────────────────────

def test_kleidung_fuer_anderen_koerper():
    body = mod("Hyst EBB Body", 0, {F_BODY})
    found = check([body, mod("Judy Tank - Lush", 1, {5}), mod("Boots - VANILLA", 2, {6}),
                   mod("Dress EBB", 3, {7})])
    hint = by_kind(found, "body_mismatch")
    assert len(hint) == 1 and hint[0].mods == ["Judy Tank - Lush"] and hint[0].group == "hint"


def test_vtk_koerper_meldet_ebb_kleidung():
    found = check([mod("VTK Vanilla HD - Body", 0, {F_BODY}), mod("Top EBB", 1, {5}),
                   mod("(Vanilla) Ripped Top", 2, {6})])
    assert [f.mods for f in by_kind(found, "body_mismatch")] == [["Top EBB"]]


def test_ohne_erkannten_koerper_kein_hinweis():
    # z. B. Index ohne Archiv-Inhalt: lieber nichts sagen als „Vanilla“ raten
    assert check([mod("Hyst BigBreastsBody", 0, {5}), mod("Top EBB", 1, {6})]) == []


def test_plugin_archive_und_redmod_ordner():
    plug = mod("NG+", 0, {1}, archive="red4ext/plugins/NG/NG.archive")
    red = mod("Override (REDmod)", 1, {2}, archive="archives/###_x.archive")
    found = check([plug, red, mod("Normal", 2, {1, 2, 3})])
    # das Plugin-Archiv zählt nicht, das REDmod-Archiv verliert trotz „###“ und Platz oben
    assert [f.mods for f in by_kind(found, "hidden")] == [["Override (REDmod)", "Normal"]]


def test_eye_depth_fix_ab_25():
    m = [mod("Eye Depth (Normals) Fix", 0, {1})]
    assert kinds(check(m, "2.50")) == ["eye_depth"]
    assert check(m, "2.13") == [] and check(m, "") == []


def test_reihenfolge_der_funde():
    found = check([mod("Dark Future", 0, {1, 2}), mod("Dark Future - Deutsch", 1, {1}),
                   mod("A", 2, {9}), mod("A_", 3, {9, 8}), mod("Top EBB", 4, {50}),
                   mod("VTK Vanilla HD - Body", 5, {F_BODY})])
    assert [f.group for f in found] == ["too_many", "order", "hint"]


def test_gesundheit_nur_bei_starken_funden():
    assert order_check.health([]) is None
    hint = check([mod("VTK Vanilla HD - Body", 0, {F_BODY}), mod("Top EBB", 1, {5})])
    assert [f.group for f in hint] == ["hint"] and order_check.health(hint) is None
    strong = check([mod("A", 0, {1}), mod("A ", 1, {1})])
    fnd = order_check.health(strong)
    assert fnd is not None and fnd.target == "order" and fnd.title.kwargs()["count"] == 1


def test_run_liest_nexus_nummer_und_dateiart(tmp_path):
    for name, cat in (("Refit A", "OPTIONAL"), ("Refit B", "OPTIONAL")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "meta.ini").write_text(
            f"[General]\nmodid=7773\nfileCategory={cat}\n", encoding="utf-8")
    mods = [mod("Refit A", 0, {1, 2}), mod("Refit B", 1, {1, 2, 3})]
    found = order_check.run(mods, tmp_path)
    assert mods[0].nexus_id == 7773 and mods[0].category == "OPTIONAL"
    assert kinds(found) == ["variants"]


def test_schluessel_bleibt_gleich():
    a = check([mod("A", 0, {1}), mod("A ", 1, {1})])[0]
    b = check([mod("A ", 0, {1}), mod("A", 1, {1})])[0]
    assert a.key == b.key


def test_dateipfade_der_wichtigen_dateien():
    # gemessen 12.12. am echten Archiv von „Vanilla - Togglable Feet FemV“
    measured = {492441667886241152, 15467513564352523783, 6997184798500539635}
    assert R.key_hash("feet", "app_fpp") in measured and R.key_hash("feet", "f_heel") in measured
    assert R.path_hash("A/B") == R.path_hash("a\\b")


# ── Texte ───────────────────────────────────────────────────────────

KINDS_WITH_FIX = ("duplicate", "same_files", "variants", "two_bodies", "feet_twice", "feet_with_body",
                  "hidden", "body_mismatch", "eye_depth")
KINDS_ORDER = ("known_order", "patch_order", "eyes_order", "paired_order")


def test_alle_texte_in_allen_sprachen():
    base = Path(__file__).resolve().parent.parent / "anvil" / "locales"
    for lang in ("de", "en", "es", "fr", "it", "pt", "ru"):
        c = json.loads((base / f"{lang}.json").read_text(encoding="utf-8"))["crash"]
        o = c["order"]
        assert c["page"]["order"] and c["target"]["order"] and c["notify"]["order_title"]
        for k in KINDS_WITH_FIX:
            assert o[k]["title"] and o[k]["why"] and o[k]["fix"], (lang, k)
        for k in KINDS_ORDER:
            assert o[k]["title"] and o[k]["why"], (lang, k)
        for area in ("head", "eyes", "body", "feet", "other"):
            assert o[f"area_{area}"], (lang, area)
        for k in ("filter_all", "filter_order", "filter_too_many", "filter_hint", "group_order",
                  "group_too_many", "group_hint", "fix_move", "move_confirm", "err_shared"):
            assert o[k], (lang, k)
        assert "{count}" in o["sort_all"] and "{lines}" in o["move_confirm"]
        assert o["hidden"]["fix_names"] and o["hidden"]["fix_off"] and o["hidden"]["fix_same"] and o["fix_names"] and o["fix_redmod"] and o["separator_leave"] and o["err_group"]


# ── Befunde der Prüfer (Runde 1) ────────────────────────────────────

def test_verdeckt_von_uebersetzung_kein_ping_pong():
    # die Übersetzung soll ihr Original ganz ersetzen dürfen
    found = check([mod("Cool Mod - German Translation", 0, {1, 2}), mod("Cool Mod", 1, {1, 2})])
    assert by_kind(found, "hidden") == [] and by_kind(found, "patch_order") == []


def test_verdeckte_form_datei_wird_nicht_ueber_den_koerper_geschoben():
    found = check([mod("Hyst EBB Body", 0, {F_BODY, F_MORPH, 1}), mod("Butt Morph", 1, {F_MORPH})])
    hidden = by_kind(found, "hidden")
    assert len(hidden) == 1 and hidden[0].move is None and hidden[0].off == ["Butt Morph"]
    # umgekehrt (Form oben) bleibt es „Modell und Form“
    found = check([mod("Butt Morph", 0, {F_MORPH}), mod("Hyst EBB Body", 1, {F_BODY, F_MORPH, 1})])
    assert [f.move for f in by_kind(found, "paired_order")] == [("Hyst EBB Body", "Butt Morph")]
    assert by_kind(found, "hidden") == []


def test_gleicher_name_ohne_zaehler_obere_mod_gewinnt():
    zeta = mod("Zeta", 0, {1}, archive=f"{PC}x.archive", keeps_names=True)
    alpha = mod("Alpha", 1, {1, 2}, archive=f"{PC}X.archive", keeps_names=True)
    hidden = by_kind(check([zeta, alpha]), "hidden")
    assert [f.mods for f in hidden] == [["Alpha", "Zeta"]]


def test_zwei_koerper_text_nennt_den_sichtbaren():
    skin = mod("Haut", 0, {11, 12, 13})
    vtk = mod("VTK Vanilla HD - Body", 1, {F_BODY, F_MORPH, 11, 12, 13})
    ebb = mod("Hyst EBB Body", 2, {F_BODY, F_MORPH, 20, 21, 22, 23})
    two = by_kind(check([skin, vtk, ebb]), "two_bodies")
    assert len(two) == 1 and two[0].off == ["Hyst EBB Body"]
    assert two[0].why.kwargs()["winner"] == "VTK Vanilla HD - Body"


def test_koerper_mit_replacer_im_namen_ist_zweiter_koerper():
    found = check([mod("VTK Vanilla HD - Body", 0, {F_BODY, F_MORPH, 1}),
                   mod("Solo Body Replacer", 1, {F_BODY, F_MORPH, 2})])
    assert kinds(found) == ["two_bodies"]


def test_fuss_mods_doppelt_nur_ein_fund():
    found = check([mod("Togglable Feet FemV", 0, {1, 2}), mod("Togglable_Feet_FemV", 1, {1, 3})])
    assert kinds(found) == ["duplicate"]


def test_fuss_mod_ohne_gemeinsame_fuss_datei_kein_fund():
    body = mod("Hyst EBB Body", 0, {F_BODY, F_MORPH, FEET_APP})
    masc = mod("Togglable Feet MascV", 1, {R.key_hash("body", "m_mesh"), 5})
    assert by_kind(check([body, masc]), "feet_with_body") == []


def test_namen_ohne_lateinische_buchstaben_sind_nicht_gleich():
    found = check([mod("中文汉化", 0, {1, 2}), mod("服装", 1, {1, 3})])
    assert by_kind(found, "duplicate") == []
    assert by_kind(check([mod("Übersetzung", 0, {1, 2}), mod("Ubersetzung", 1, {1, 3})]), "duplicate") == []


def test_wimpern_muster_trifft_kein_flash():
    found = check([mod("Flash Head", 0, {EYES}), mod("Unique Eyes - Core", 1, {EYES, 2})])
    assert len(by_kind(found, "eyes_order")) == 1


def test_eye_depth_fix_ist_kein_patch():
    found = check([mod("Unique Eyes - Core", 0, {EYES, 1}), mod("Eye Depth Fix", 1, {EYES})], "2.50")
    assert by_kind(found, "patch_order") == [] and len(by_kind(found, "eye_depth")) == 1


def test_big_small_nur_fuer_vtk_paket():
    assert R.KNOWN_PAIRS[2].winner.search("VTK - Small and Big Body") is not None
    assert R.KNOWN_PAIRS[2].winner.search("Big Booty Body Suit") is None


# ── Befunde der Prüfer (Runde 2) ────────────────────────────────────

def test_augen_mod_unter_unique_eyes_nur_ausschalten():
    found = check([mod("Unique Eyes - Core", 0, {EYES, 1}), mod("Colorful cat eyes", 1, {EYES})])
    hidden = by_kind(found, "hidden")
    assert len(hidden) == 1 and hidden[0].move is None and hidden[0].off == ["Colorful cat eyes"]
    assert hidden[0].fix.key == "crash.order.hidden.fix_off"


def test_wimpern_mit_unterstrich():
    found = check([mod("Unique Eyes - Core", 0, {EYES, 1}), mod("Eyelashes_and_colors", 1, {EYES, 2})])
    assert by_kind(found, "eyes_order") == []
    assert [f.move for f in by_kind(found, "known_order")] == [("Eyelashes_and_colors", "Unique Eyes - Core")]


def test_gleichnamiges_archiv_kein_hin_und_her():
    a = mod("A", 0, {1}, archive=f"{PC}same.archive")
    b = mod("B", 1, {7, 8}, archive=f"{PC}same.archive")
    hidden = by_kind(check([a, b]), "hidden")
    assert len(hidden) == 1 and hidden[0].move is None
    assert hidden[0].fix.key == "crash.order.hidden.fix_same"


def test_gleichnamiges_archiv_kein_sortier_fund():
    # Patch unten mit gleichnamigem Archiv: oben würde er nur das Original verdrängen
    orig = mod("Cool Mod", 0, {1, 2, 3}, archive=f"{PC}cool.archive")
    patch = mod("Cool Mod Patch", 1, {1}, archive=f"{PC}cool.archive")
    assert by_kind(check([orig, patch]), "patch_order") == []


def test_verdeckt_obwohl_oben_sagt_das_richtig():
    top = mod("Behalten", 0, {1}, archive=f"{PC}zz_name.archive", keeps_names=True)
    hidden = by_kind(check([top, mod("Unten", 1, {1, 2})]), "hidden")
    assert hidden[0].fix.key == "crash.order.hidden.fix_names"


def test_zwei_koerper_behaelt_den_vollstaendigen():
    fix = mod("Body Mesh Fix", 0, {F_BODY, 3})
    body = mod("Hyst EBB Body", 1, {F_BODY, F_MORPH, 4})
    two = by_kind(check([fix, body]), "two_bodies")
    assert len(two) == 1 and two[0].off == ["Body Mesh Fix"]
    assert two[0].why.kwargs()["winner"] == "Hyst EBB Body"


# ── Befunde der Prüfer (Runde 3) ────────────────────────────────────

HEAD_MESH, HEAD_MORPH = R.PAIRED[1][1], R.PAIRED[1][2]


def _no_ping_pong(mods):
    """Alle Knöpfe drücken, bis nichts mehr zu tun ist -- darf nicht kreisen."""
    seen = set()
    for _ in range(6):
        order = tuple(m.name for m in sorted(mods, key=lambda m: m.pos))
        assert order not in seen, order
        seen.add(order)
        moves = [f.move for f in check(mods) if f.move]
        if not moves:
            return
        names = list(order)
        for a, b in moves:
            names.remove(a)
            names.insert(names.index(b), a)
        by = {m.name: m for m in mods}
        mods = [OrderMod(**{**by[n].__dict__, "pos": i}) for i, n in enumerate(names)]
    raise AssertionError("kommt nicht zur Ruhe")


@pytest.mark.parametrize("mods", [
    [mod("VTK Vanilla HD - Body", 0, {F_BODY, F_MORPH, 1}), mod("VTK Small and Big Body", 1, {F_BODY})],
    [mod("VTK Head", 0, {HEAD_MESH, HEAD_MORPH, 1}), mod("Selentia Head", 1, {HEAD_MESH})],
    [mod("EBB Body", 0, {F_BODY, F_MORPH, 1}), mod("EBB Body Morph Fix", 1, {F_MORPH})],
    [mod("Unique Eyes - Core", 0, {EYES, 1}), mod("Eyes Recolor", 1, {EYES})],
])
def test_regeln_widersprechen_sich_nicht(mods):
    _no_ping_pong(mods)


def test_fuss_patch_ist_keine_zweite_fuss_mod():
    feet = mod("Togglable Feet FemV", 0, {1}, nexus_id=7049, category="MAIN")
    for other in (mod("Togglable Feet EBB Patch", 1, {2}, nexus_id=9999),
                  mod("Feet Recolor", 1, {3}, nexus_id=8888),
                  mod("Togglable Feet Recolor", 1, {4}, nexus_id=7049, category="OPTIONAL")):
        assert by_kind(check([feet, other]), "feet_twice") == [], other.name


def test_redmod_unten_bekommt_keinen_sortier_knopf():
    red = mod("RedMod", 1, {1}, archive="mods/RedMod/archives/x.archive")
    hidden = by_kind(check([mod("Normal", 0, {1, 2}), red]), "hidden")
    assert len(hidden) == 1 and hidden[0].move is None
    assert hidden[0].fix.key == "crash.order.hidden.fix_names"


def test_trenner_zaehlen_beim_platz_mit():
    # fester Name „005_k“ gegen den Zähler: mit Lücke (Trenner) heißt L „011_l“ und verliert
    keep = mod("K", 0, {1}, archive=f"{PC}005_k.archive", keeps_names=True)
    late = mod("L", 11, {1, 2})
    assert [f.mods for f in by_kind(check([keep, late]), "hidden")] == []
    assert by_kind(check([keep, mod("L", 1, {1, 2})]), "hidden")[0].mods == ["K", "L"]


# ── Befunde der Prüfer (Runde 4) ────────────────────────────────────

def test_fester_name_kein_sortier_knopf_wenn_platz_nicht_hilft():
    # „!“ sortiert vor jeder Zahl -- der Körper gewinnt auf jedem Platz
    body = mod("EBB Body", 0, {F_BODY, F_MORPH, 1}, archive=f"{PC}!ebb.archive", keeps_names=True)
    patch = mod("EBB Body Patch", 1, {1, 9})
    f = by_kind(check([body, patch]), "patch_order")
    assert len(f) == 1 and f[0].move is None and f[0].fix.key == "crash.order.fix_names"
    # ohne festen Namen hilft der Platz
    plain = mod("EBB Body", 0, {F_BODY, F_MORPH, 1})
    assert by_kind(check([plain, patch]), "patch_order")[0].move == ("EBB Body Patch", "EBB Body")


def test_redmod_original_kein_sortier_knopf():
    red = mod("Cool Mod", 0, {1, 2}, archive="mods/Cool/archives/cool.archive")
    patch = mod("Cool Mod Patch", 1, {1}, archive="mods/CoolPatch/archives/patch.archive")
    f = by_kind(check([red, patch]), "patch_order")
    assert len(f) == 1 and f[0].move is None and f[0].fix.key == "crash.order.fix_redmod"


def test_von_hand_darueber_gezogen_aber_verliert_weiter():
    body = mod("EBB Body", 1, {F_BODY, F_MORPH, 1}, archive=f"{PC}!ebb.archive", keeps_names=True)
    patch = mod("EBB Body Patch", 0, {1, 9})
    f = by_kind(check([patch, body]), "patch_order")
    assert len(f) == 1 and f[0].move is None and f[0].fix.key == "crash.order.fix_names"
    de = json.loads((Path(__file__).resolve().parent.parent / "anvil/locales/de.json").read_text("utf-8"))
    assert "unten" not in str(de["crash"]["order"]["patch_order"])     # Text passt auch oben
    # gewinnt der Patch wirklich, gibt es keinen Fund
    assert by_kind(check([patch, mod("EBB Body", 1, {F_BODY, F_MORPH, 1})]), "patch_order") == []


def test_verdeckte_textur_unter_selentia_bekommt_knopf():
    sel = mod("Selentia Head", 0, {HEAD_MESH, 5, 6})
    vtk = mod("VTK Head", 1, {HEAD_MESH, HEAD_MORPH, 1})
    tex = mod("Kopf Textur", 2, {5, 6})
    hidden = by_kind(check([vtk, sel, tex]), "hidden")
    assert [h.move for h in hidden] == [("Kopf Textur", "Selentia Head")]


def test_presets_zaehlen_beim_platz_mit(app, tmp_path):
    model = _model(["A", "B"])
    w = _win(tmp_path, model)
    w._mod_index = SimpleNamespace(get_archives=lambda n: {})
    w._current_mod_entries = [SimpleNamespace(name=n, enabled=True, is_foreign=False, is_direct_install=False)
                              for n in ("A", "Preset1", "Preset2", "B")]
    assert [(m.name, m.pos) for m in w._crash_help_order_mods()] == [("A", 0), ("B", 3)]


# ── Sortieren im Hauptfenster ───────────────────────────────────────

@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _model(names_with_seps):
    from anvil.models._mod_list_model.rows import ModRow
    from anvil.models.mod_list_model import ModListModel
    model = ModListModel()
    rows = []
    for item in names_with_seps:
        if isinstance(item, tuple):
            name, count = item
            rows.append(ModRow(True, name, folder_name=f"{name}_separator", is_separator=True,
                               child_count=count))
        else:
            rows.append(ModRow(True, item, folder_name=item))
    model._rows = rows
    return model


class _View:
    def __init__(self, model):
        self._model = model
        self.sorted_by_priority = True

    def source_model(self):
        return self._model

    def is_priority_order(self):
        return self.sorted_by_priority


def _win(tmp_path, model, **kw):
    from anvil._mainwindow.crash_help import _CrashHelpMixin
    from anvil._mainwindow.crash_order import _CrashOrderMixin

    from PySide6.QtCore import QObject

    class W(_CrashOrderMixin, _CrashHelpMixin, QObject):    # QObject: Uhren hängen am Fenster
        pass

    w = W()
    w._current_instance_path = tmp_path / "inst"
    w._current_profile_path = tmp_path / "inst" / ".profiles" / "Vanilla"
    w._current_profile_path.mkdir(parents=True, exist_ok=True)
    w._game_running = kw.get("running", False)
    w._shared_forced = kw.get("shared", set())
    w._mod_list_view = _View(model)
    w.backups = 0

    def backup():
        w.backups += 1
        return ""
    w._crash_help_backup = backup
    w._in_default_profile = lambda: kw.get("default", False)
    w._deploy_profile_path = lambda p: kw.get("played", p)
    w.notes = []
    w._notification_center = SimpleNamespace(add=lambda *a, **k: w.notes.append(a))
    return w


def names(model):
    return [r.folder_name for r in model._rows]


def test_sortieren_schiebt_direkt_darueber_mit_sicherung(app, tmp_path):
    model = _model([("Kleidung", 2), "Original", "Hemd", ("Patches", 1), "Patch"])
    w = _win(tmp_path, model)
    assert w._crash_help_move([("Patch", "Original")]) == ""
    assert names(model) == ["Kleidung_separator", "Patch", "Original", "Hemd", "Patches_separator"]
    assert w.backups == 1
    # Kinderzahlen folgen: der Patch gehört jetzt zu „Kleidung“
    seps = {r.folder_name: r.child_count for r in model._rows if r.is_separator}
    assert seps == {"Kleidung_separator": 3, "Patches_separator": 0}
    assert model._find_parent_separator(1) == "Kleidung_separator"


def test_sortieren_schon_richtig_ohne_sicherung(app, tmp_path):
    model = _model(["Patch", "Original"])
    w = _win(tmp_path, model)
    assert w._crash_help_move([("Patch", "Original")]) == "" and w.backups == 0


def test_sortieren_mehrere_auf_einmal(app, tmp_path):
    model = _model(["A", "B", "C", "PatchA", "PatchC"])
    w = _win(tmp_path, model)
    assert w._crash_help_move([("PatchA", "A"), ("PatchC", "C")]) == ""
    assert names(model) == ["PatchA", "A", "B", "PatchC", "C"] and w.backups == 1


@pytest.mark.parametrize("kw,needle", [
    ({"running": True}, "crash.bisect.err_running"),
    ({"shared": {"Patch"}}, "crash.order.err_shared"),
    ({"played": Path("/anders/ebb")}, "crash.switch.err_coupled"),
])
def test_sortieren_wird_abgelehnt(app, tmp_path, monkeypatch, kw, needle):
    import anvil._mainwindow.crash_order as co
    monkeypatch.setattr(co, "tr", lambda key, **_k: key)
    model = _model(["Original", "Patch"])
    w = _win(tmp_path, model, **kw)
    assert w._crash_help_move([("Patch", "Original")]) == needle
    assert names(model) == ["Original", "Patch"] and w.backups == 0


def test_sortieren_abgelehnt_wenn_liste_anders_sortiert(app, tmp_path):
    model = _model(["Original", "Patch"])
    w = _win(tmp_path, model)
    w._mod_list_view.sorted_by_priority = False
    assert w._crash_help_move([("Patch", "Original")]) != ""
    assert names(model) == ["Original", "Patch"]


def test_geteilte_mod_in_default_darf_verschoben_werden(app, tmp_path):
    model = _model(["Original", "Patch"])
    w = _win(tmp_path, model, shared={"Patch"}, default=True)
    assert w._crash_help_move([("Patch", "Original")]) == ""
    assert names(model) == ["Patch", "Original"]


def test_order_mods_nur_eingeschaltete_in_listenreihenfolge(app, tmp_path):
    from anvil.models._mod_list_model.rows import ModRow
    model = _model([("Sep", 3), "A", "B", "C"])
    model._rows[2].enabled = False
    model._rows.append(ModRow(False, "Geteilt", folder_name="Geteilt"))
    model._rows.append(ModRow(True, "FW", folder_name="FW", is_framework=True))
    w = _win(tmp_path, model, shared={"Geteilt"})
    w._mod_index = SimpleNamespace(get_archives=lambda n: {f"{PC}{n}.archive": frozenset({1})})
    got = w._crash_help_order_mods()
    # Plätze wie beim Ausrollen: der eingeschaltete Trenner zählt mit, B (aus) nicht
    assert [(m.name, m.pos) for m in got] == [("A", 1), ("C", 2), ("Geteilt", 3)]
    assert got[0].archives == {f"{PC}A.archive": frozenset({1})}


def test_glocke_einmal_je_neuem_fund(app, tmp_path):
    w = _win(tmp_path, _model(["A"]))
    res = Result(order=check([mod("A", 0, {1}), mod("A ", 1, {1}), mod("Top EBB", 2, {9}),
                              mod("VTK Vanilla HD - Body", 3, {F_BODY})]))
    w._crash_help_order_ring(res)
    assert len(w.notes) == 1 and w.notes[0][0] == "warning"
    w._crash_help_order_ring(res)
    assert len(w.notes) == 1
    # offenes Fenster: keine Glocke, gilt aber als gesehen
    w2 = _win(tmp_path, _model(["A"]))
    w2._crash_help_window = SimpleNamespace(isVisible=lambda: True)
    res2 = Result(order=check([mod("B", 0, {1}), mod("B ", 1, {1})]))
    w2._crash_help_order_ring(res2)
    assert w2.notes == []
    w2._crash_help_window = None
    w2._crash_help_order_ring(res2)
    assert w2.notes == []


# ── Seite im Fenster ────────────────────────────────────────────────

def test_seite_zeigt_funde_und_sortiert_nach_rueckfrage(app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QPushButton
    from anvil.dialogs.crash_help_window import CrashHelpWindow
    from tests.test_crash_help_window import _Provider

    prov = _Provider()
    prov.result.order = check([mod("A", 0, {1, 2}), mod("A_patch", 1, {1}, label="A - Patch"),
                               mod("B", 2, {5}), mod("B ", 3, {5})])
    win = CrashHelpWindow(prov)
    win.refresh()
    win.go("order")
    page = win.pages["order"]
    assert win.stack.currentWidget() is page
    assert win._nav_rows["order"].count.text() == "2"
    assert page.sort_all.isVisible() or not win.isVisible()
    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: asked.append(a[2]) or QMessageBox.StandardButton.Yes)
    page.sort_all.click()
    assert prov.moved == [[("A_patch", "A")]]
    assert "A_patch" in asked[0]
    # Spiel läuft: Knöpfe gesperrt, Hinweis sichtbar
    prov.running = True
    page.show_result(prov.result)
    assert not page.sort_all.isEnabled()
    from anvil.core.translator import tr
    sort_btns = [b for b in page.findChildren(QPushButton)
                 if b.objectName() == "crashLinkBtn" and b.text() == tr("crash.order.sort_one")]
    assert sort_btns and not any(b.isEnabled() for b in sort_btns)
    win.close()


def test_gesundheit_fuehrt_zur_seite(app):
    from anvil.dialogs.crash_help_window import CrashHelpWindow
    from tests.test_crash_help_window import _Provider

    prov = _Provider()
    prov.result.order = check([mod("A", 0, {1}), mod("A ", 1, {1})])
    prov.result.health.append(order_check.health(prov.result.order))
    win = CrashHelpWindow(prov)
    win.refresh()
    win.go("order")
    assert win.stack.currentWidget() is win.pages["order"]
    win.close()


def test_mods_mit_eigenem_zielordner_zaehlen_nicht(app, tmp_path):
    model = _model([("Spiel", 1), "A", ("Werkzeug", 1), "B"])
    model._rows[2].deploy_path = "/irgendwo"
    w = _win(tmp_path, model)
    w._mod_index = SimpleNamespace(get_archives=lambda n: {})
    assert [m.name for m in w._crash_help_order_mods()] == ["A"]


def test_sortieren_kette_in_einem_klick(app, tmp_path):
    model = _model(["Y", "X", "P1"])
    w = _win(tmp_path, model)
    assert w._crash_help_move([("P1", "X"), ("X", "Y")]) == ""
    assert names(model) == ["P1", "X", "Y"] and w.backups == 1


def test_geteilte_mod_sperrt_die_anderen_nicht(app, tmp_path, monkeypatch):
    import anvil._mainwindow.crash_order as co
    monkeypatch.setattr(co, "tr", lambda key, **_k: key)
    model = _model(["A", "B", "PatchA", "PatchB"])
    w = _win(tmp_path, model, shared={"PatchB"})
    assert w._crash_help_move([("PatchA", "A"), ("PatchB", "B")]) == "crash.order.err_shared"
    assert names(model) == ["PatchA", "A", "B", "PatchB"] and w.backups == 1


def test_gruppen_werden_nicht_zerrissen(app, tmp_path, monkeypatch):
    import anvil._mainwindow.crash_order as co
    monkeypatch.setattr(co, "tr", lambda key, **_k: key)
    model = _model(["Original", "Kopf", "Glied"])
    for r in model._rows[1:]:
        r.group_name = "G"
    model._rows[1].is_group_head = True
    w = _win(tmp_path, model)
    assert w._crash_help_move([("Kopf", "Original")]) == "crash.order.err_group"
    assert w._crash_help_move([("Glied", "Original")]) == "crash.order.err_group"
    assert names(model) == ["Original", "Kopf", "Glied"] and w.backups == 0


def test_sortieren_meldet_neue_reihenfolge_zum_speichern(app, tmp_path):
    model = _model(["Original", "Patch"])
    got = []
    model.mods_reordered.connect(lambda *a: got.append(a))
    w = _win(tmp_path, model)
    assert w._crash_help_move([("Patch", "Original")]) == ""
    assert got, "mods_reordered speichert die modlist.txt"


def test_seite_warnt_wenn_mod_den_trenner_verlaesst(app):
    from anvil.dialogs._crash_help_window.page_order import OrderPage
    from anvil.core.crash.model import OrderFinding, Text
    from anvil.core.translator import tr
    from tests.test_crash_help_window import _Provider
    prov = _Provider()
    prov.separator_of = lambda n, folder=False: "Patches" if n == "P" else ""
    ctx = SimpleNamespace(provider=prov, move=lambda m: None, can_switch=lambda *a: False,
                          label_of=lambda n: n, go=lambda *a: None, has_mod=lambda n: False,
                          open_url=lambda u: None)
    page = OrderPage(ctx)
    f = OrderFinding(kind="patch_order", group="order", level="medium", area="other", mods=["P", "O"],
                     why=Text.of("crash.order.patch_order.why", a="P", b="O"),
                     fix=Text.of("crash.order.fix_move", a="P", b="O"), move=("P", "O"))
    page.show_result(Result(order=[f]))
    from PySide6.QtWidgets import QLabel
    texts = [lb.text() for lb in page.findChildren(QLabel)]
    assert tr("crash.order.separator_leave", separator="Patches") in texts


def test_gruppen_meldung_nennt_die_mod_in_der_gruppe(app, tmp_path, monkeypatch):
    import anvil._mainwindow.crash_order as co
    got = []
    monkeypatch.setattr(co, "tr", lambda key, **k: got.append(k) or key)
    model = _model(["Kopf", "Glied", "Patch"])
    for r in model._rows[:2]:
        r.group_name = "G"
    model._rows[0].is_group_head = True
    w = _win(tmp_path, model)
    w._crash_help_move([("Patch", "Glied")])
    assert got[-1] == {"mod": "Glied", "group": "G"}
