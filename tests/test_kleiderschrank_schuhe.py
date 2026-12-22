"""Kleiderschrank: Schuhe passen auf jeden Körper -- aber ein Schuh-Zusatz zieht
seine Haupt-Mod nicht in fremde Profile, und von Hand Gesetztes gilt weiter."""

from types import SimpleNamespace

from anvil._mainwindow.wardrobe import _WardrobeMixin
from anvil._mainwindow.wardrobe_addons import _WardrobeAddonsMixin
from anvil._mainwindow.wardrobe_groups import _WardrobeGroupsMixin
from anvil._mainwindow.wardrobe_sync import _WardrobeSyncMixin
from anvil.core import wardrobe as W
from anvil.core import wardrobe_groups as G
from anvil.core import wardrobe_kind as K
from anvil.core.mod_metadata import write_meta_ini
from tests.test_kleiderschrank_faecher_fenster import _FAECHER

_KERN, _STIEFEL = "Party Outfit - Core", "Party Outfit - Boots Addon"


class _Fenster(_WardrobeMixin, _WardrobeSyncMixin, _WardrobeGroupsMixin, _WardrobeAddonsMixin):
    pass


def _aufbau(tmp_path, mods: dict):
    """*mods*: {Name: (Körper, Quelle, Art)}; Profile EBB, EVE, Vanilla."""
    mods_dir, prof = tmp_path / "mods", tmp_path / "profiles"
    for p in ("Default", "EBB", "EVE", "Vanilla"):
        (prof / p).mkdir(parents=True)
    for name, (tags, quelle, art) in mods.items():
        d = mods_dir / name
        d.mkdir(parents=True)
        write_meta_ini(d, {"wardrobeBodies": ",".join(tags), "wardrobeSource": quelle,
                           "wardrobeSig": "x", "wardrobeScan": W.SCAN_VERSION,
                           "wardrobeKind": art})
    f = _Fenster.__new__(_Fenster)
    f._current_instance_paths = SimpleNamespace(mods=mods_dir, profiles=prof)
    f._wardrobe_profiles = lambda: ["EBB", "EVE", "Vanilla"]
    f._get_profile_list = lambda: ["Default", "EBB", "EVE", "Vanilla"]
    f._body_archives = lambda: (lambda n: {})
    s = W._empty()
    s["mods"] = {n: art for n, (_t, _q, art) in mods.items()}
    s["profile_bodies"] = {"EBB": "ebb", "EVE": "eve", "Vanilla": "vanilla"}
    return f, s


def test_schuh_zusatz_zieht_haupt_mod_nicht_mit(tmp_path):
    f, s = _aufbau(tmp_path, {_KERN: (["ebb"], W.SOURCE_ARCHIVE, K.OUTFIT),
                              _STIEFEL: ([], W.SOURCE_NAME, K.FEET)})
    s["addons"] = {_STIEFEL: _KERN}
    # Ein Schuh sagt nichts über den Körper: der Zusatz folgt seiner Haupt-Mod
    assert f._wardrobe_addon_bodies(_STIEFEL, s) == set()
    plan, _ordnen, _k = f._wardrobe_plan(s)
    assert plan[_KERN][1] == {"EBB"}
    assert plan[_STIEFEL][1] == {"EBB"}
    tags = f._wardrobe_tags_both(_KERN, s)[1]
    hier = f._wardrobe_tags_here(_KERN, s, tags, {_STIEFEL})
    assert W.fits("eve", hier) is False
    # Tooltip des Zusatzes: Körper und Art kommen beide von der Haupt-Mod
    assert f._wardrobe_tags_both(_STIEFEL, s)[3] == K.OUTFIT


def test_schuh_zusatz_von_hand_behaelt_seine_koerper(tmp_path):
    f, s = _aufbau(tmp_path, {_KERN: (["ebb"], W.SOURCE_ARCHIVE, K.OUTFIT),
                              _STIEFEL: (["vanilla"], W.SOURCE_MANUAL, K.FEET)})
    s["addons"] = {_STIEFEL: _KERN}
    assert f._wardrobe_addon_bodies(_STIEFEL, s) == {"vanilla"}


def test_haupt_mod_eines_schuh_zusatzes_kommt_ins_eigene_fach(tmp_path):
    f, s = _aufbau(tmp_path, {_KERN: (["ebb"], W.SOURCE_ARCHIVE, K.OUTFIT),
                              _STIEFEL: ([], W.SOURCE_NAME, K.FEET)})
    G.ensure_fixed(s, f._wardrobe_fixed_labels())
    del s["mods"][_KERN]
    s["mods"][_STIEFEL] = G.group_of_kind(s, K.FEET)
    f._wardrobe_addons_take_cores([(_STIEFEL, _KERN)], s)
    # Nicht ins Schuh-Fach des (von Hand einsortierten) Zusatzes: sonst wäre das
    # Outfit ein Schuh und käme in jedes Profil
    assert s["mods"][_KERN] == G.group_of_kind(s, K.OUTFIT)
    assert _KERN in s["auto"]
    s["addons"] = {_STIEFEL: _KERN}
    plan, _ordnen, _k = f._wardrobe_plan(s)
    assert plan[_KERN][1] == {"EBB"}


def test_schuhe_ohne_haupt_mod_ueberall_von_hand_bleibt(tmp_path):
    f, s = _aufbau(tmp_path, {"Stiefel": ([], W.SOURCE_NAME, K.FEET),
                              "Pumps": (["ebb"], W.SOURCE_MANUAL, K.FEET)})
    plan, _ordnen, _k = f._wardrobe_plan(s)
    assert plan["Stiefel"][1] == {"EBB", "EVE", "Vanilla"}
    # Von Hand nur für EBB gesetzt: nicht nach EVE
    assert plan["Pumps"][1] == {"EBB"}


def test_schuh_tooltip_nennt_die_schuh_regel(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FAECHER + """
hineinlegen()
_W.write_cached(mods / "Rock C", {"vanilla"}, _W.SOURCE_ARCHIVE, _W.signature(mods / "Rock C"), "feet")
fenster._wardrobe_resort(fenster._wardrobe_settings())
fenster._wardrobe_fill()
app.processEvents()
ergebnis["tip"] = finde("Rock C").toolTip(3)
from anvil.core.translator import tr
ergebnis["feet"] = tr("wardrobe.feet_tip")
""")
    assert ergebnis["feet"] in ergebnis["tip"]
    assert "Po" not in ergebnis["tip"]


def test_haupt_mod_aus_eigenem_fach_bleibt_dort(tmp_path):
    f, s = _aufbau(tmp_path, {_KERN: ([], W.SOURCE_NAME, K.OUTFIT),
                              _STIEFEL: ([], W.SOURCE_NAME, K.FEET)})
    G.ensure_fixed(s, f._wardrobe_fixed_labels())
    s["groups"].append("Kleidung EBB")
    del s["mods"][_KERN]
    s["mods"][_STIEFEL] = "Kleidung EBB"
    f._wardrobe_addons_take_cores([(_STIEFEL, _KERN)], s)
    # Eigenes Fach: der Fachname gibt den Körper -- nicht umleiten
    assert s["mods"][_KERN] == "Kleidung EBB" and _KERN not in s["auto"]


def test_tooltip_regel_nach_art():
    from anvil._mainwindow.wardrobe_text import rule_tip
    from anvil.core.translator import tr
    assert rule_tip(K.FEET, set(W.BODIES), {"vanilla"}) == tr("wardrobe.feet_tip")
    assert rule_tip(K.LEGS, {"vanilla", "ebb"}, {"vanilla"}) == tr(
        "wardrobe.legs_tip", bodies="Vanilla · EBB")
    # Outfit mit eingeschaltetem Körper-Zusatz: keine Hosen-Regel
    assert rule_tip(K.OUTFIT, {"ebb", "ebbn"}, {"ebb"}) == ""
    assert rule_tip(K.FEET, {"vanilla"}, {"vanilla"}) == ""


def test_frage_fenster_koerperwahl_nur_ausserhalb_der_schuhe():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from anvil.dialogs.wardrobe_ask_dialog import WardrobeAskDialog
    dlg = WardrobeAskDialog(None, [("Stiefel", "name", "Schuhe", True, {"ebb"})],
                            [("Schuhe", "Schuhe"), ("Outfits", "Outfits")],
                            list(W.BODIES.items()), {"Schuhe"})
    knopf, box = dlg._knoepfe["Stiefel"], dlg._faecher["Stiefel"]
    assert knopf.isHidden()
    box.setCurrentIndex(box.findData("Outfits"))
    assert not knopf.isHidden()
    dlg._koerper["Stiefel"] = {"eve"}
    assert dlg.choices()["Stiefel"] == ("Outfits", {"eve"})
    # Zurück zu den Schuhen: die Körperwahl zählt nicht
    box.setCurrentIndex(box.findData("Schuhe"))
    assert knopf.isHidden() and dlg.choices()["Stiefel"] == ("Schuhe", None)
    dlg.deleteLater()
