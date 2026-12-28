"""Default als normales Profil (core/default_profile.py, _mainwindow/default_normal.py)."""

import json

import pytest

from anvil.core import body_lists as L
from anvil.core import default_profile as D
from anvil.core import main_profile, mod_owners
from anvil.core.mod_list_io import (
    read_active_mods, read_profile_modlist, write_active_mods, write_profile_modlist,
)

from tests.test_haupt_profil import _setup
from tests.test_koerper_ansicht import _ANSICHT


def _flach(profiles):
    return [n for n in main_profile.flat(main_profile.compute(profiles))
            if not n.endswith("separator")]


def test_ohne_merker_gewinnt_default_wie_frueher(tmp_path):
    profiles = _setup(tmp_path)
    assert main_profile.profile_order(profiles) == ["Default", "Optik", "Gameplay"]


def test_platz_uebernehmen_aendert_nichts_im_spiel(tmp_path):
    profiles = _setup(tmp_path)
    main_profile.save_active(profiles, ["Default", "Optik", "Gameplay"])
    vorher = _flach(profiles)
    D.place(profiles)
    assert _flach(profiles) == vorher
    assert json.loads((profiles / "profiles_order.json").read_text()) == ["Default", "Optik", "Gameplay"]


def test_danach_zaehlt_der_platz(tmp_path):
    profiles = _setup(tmp_path)
    D.place(profiles)
    D.write_order(profiles, ["Optik", "Default", "Gameplay"])
    assert main_profile.ranked(profiles, ["Gameplay", "Default", "Optik"]) == ["Optik", "Default", "Gameplay"]
    D.place(profiles)       # nur einmal
    assert main_profile.profile_order(profiles) == ["Optik", "Default", "Gameplay"]


def _mit_koerpern(profiles):
    an = read_active_mods(profiles / "Default")
    neu = L.create(profiles, {"Körper A": ["Körper A"], "Körper B": ["Körper B"]}, {}, "Körper A", an)
    write_active_mods(profiles / "Default", neu)


def test_koerper_immer_zuerst_auch_ohne_default(tmp_path):
    profiles = _setup(tmp_path)
    _mit_koerpern(profiles)
    D.place(profiles)
    D.write_order(profiles, ["Optik", "Default", "Gameplay"])
    main_profile.save_active(profiles, ["Default", "Optik"])
    assert _flach(profiles) == ["Körper A", "Licht", "Frisur"]
    main_profile.save_active(profiles, ["Optik"])
    assert _flach(profiles) == ["Körper A", "Licht"]


def test_umbenennen_uebernimmt_alles_und_laesst_koerper_liegen(tmp_path):
    profiles = _setup(tmp_path)
    _mit_koerpern(profiles)
    main_profile.save_active(profiles, ["Default", "Gameplay"])
    vorher = _flach(profiles)
    (profiles / "Alltag").mkdir()
    assert D.hand_over(profiles, "Alltag", set(), rename=True) == ["Frisur", "Aus"]
    assert _flach(profiles) == vorher
    assert main_profile.load_active(profiles) == ["Alltag", "Gameplay"]
    assert D.is_hidden(profiles) and not D.returned(profiles)
    owners = mod_owners.load_owners(profiles)
    assert owners["Frisur"] == owners["Aus"] == owners["Wichtig_separator"] == "Alltag"
    assert "Körper A" not in owners and L.load(profiles)
    assert read_active_mods(profiles / "Alltag") == {"Frisur"}
    assert read_profile_modlist(profiles / "Alltag", profiles)[:2] == ["Wichtig_separator", "Frisur"]


def test_loeschen_schiebt_die_mods_ins_gewaehlte_profil(tmp_path):
    profiles = _setup(tmp_path)
    _mit_koerpern(profiles)
    main_profile.save_active(profiles, ["Default", "Optik"])
    D.hand_over(profiles, "Optik", set(), rename=False)
    # Default stand oben: seine Mods gewinnen auch im neuen Profil
    assert _flach(profiles) == ["Körper A", "Frisur", "Licht"]
    order = [n for n in read_profile_modlist(profiles / "Optik", profiles)
             if mod_owners.load_owners(profiles).get(n) == "Optik"]
    assert order == ["Wichtig_separator", "Frisur", "Aus", "Optik_separator", "Licht"]
    assert "Default" not in main_profile.load_active(profiles)


def test_zurueckgekommene_mods_werden_bemerkt(tmp_path):
    profiles = _setup(tmp_path)
    (profiles / "Alltag").mkdir()
    D.hand_over(profiles, "Alltag", {"Aus"}, rename=True)
    assert D.returned(profiles) == []       # „Aus“ blieb mit Absicht
    mod_owners.remove_profile(profiles, "Optik")
    assert D.returned(profiles) == [] or D.returned(profiles) == ["Licht"]
    order = read_profile_modlist(profiles / "Default", profiles)
    from anvil.core.mod_list_io import write_profile_modlist
    write_profile_modlist(profiles / "Default", order + ["Licht"], profiles)
    assert D.returned(profiles) == ["Licht"]
    D.show(profiles)
    assert not D.is_hidden(profiles)


def test_lose_mods_rutschen_unter_keinen_fremden_trenner():
    assert D.merge_order(["x", "A_separator", "a"], ["y", "B_separator", "b"], True) == [
        "y", "x", "B_separator", "b", "A_separator", "a"]
    assert D.merge_order(["x", "A_separator", "a"], ["y", "B_separator", "b"], False) == [
        "x", "y", "A_separator", "a", "B_separator", "b"]


def test_freigaben_aufloesen_aendert_nichts_im_spiel(tmp_path):
    for i, (aktiv, an) in enumerate([
            (["Default", "Optik"], {"Frisur"}), (["Optik"], {"Frisur"}), (["Default", "Optik"], set())]):
        (tmp_path / str(i)).mkdir()
        profiles = _setup(tmp_path / str(i))
        _mit_koerpern(profiles)
        D.place(profiles)
        main_profile.save_active(profiles, aktiv)
        (profiles / "Default" / "shared_mods.json").write_text(json.dumps({
            "mods": {"Frisur": ["Optik"]}, "separators": {"Wichtig_separator": ["Gameplay"]}}))
        write_active_mods(profiles / "Default", an | {"Körper A"})
        write_profile_modlist(profiles / "Optik", ["Optik_separator", "Licht", "Frisur"], profiles,
                              propagate=False)
        write_active_mods(profiles / "Optik", {"Licht", "Frisur"})
        vorher = _flach(profiles)
        assert "Frisur" in vorher
        D.settle_shares(profiles)
        assert _flach(profiles) == vorher and not D.shares(profiles)
        (profiles / "Alltag").mkdir()
        D.hand_over(profiles, "Alltag", set(), rename=True)
        assert _flach(profiles) == vorher


# ── Im Fenster ───────────────────────────────────────────────────────

_FENSTER = _ANSICHT + """
import anvil._mainwindow.default_normal as DN
from anvil.core import default_profile as D
DN.Toast = BL.Toast
fragen = ergebnis["fragen"] = []
for art in ("information", "warning"):
    setattr(DN.QMessageBox, art, staticmethod(lambda *a, **k: fragen.append(a[2])))
bar = fenster._profile_bar
def karten():
    return [t.text() for t in bar._tabs if t.text() not in bar._hidden]
def nutz():
    return [n for n in im_spiel()]
(prof / "Default" / "shared_mods.json").unlink()
fenster._reload_mod_list(); ruhe()
"""


def test_fenster_umbenennen_koerper_ansicht_und_wieder_da(hauptfenster_prozess):
    e = hauptfenster_prozess(_FENSTER + """
spiel = nutz()
ergebnis["darf"] = (fenster._default_normal(), bar._can_delete("Default"), karten()[0])
bar.profile_renamed.emit("Default", "Alltag"); ruhe()
ergebnis["neu"] = (karten()[0], "Default" in karten(), sicht(), markiert(), nutz() == spiel,
                   fenster._current_profile_path.name)
fenster._body_button_clicked("ebb"); ruhe()
ergebnis["ebb"] = (sicht(), markiert(), bar._rename_btn.isEnabled())
fenster._bl_leave_view(); ruhe()
ergebnis["zurueck"] = (fenster._current_profile_path.name, "Default" in karten())
ergebnis["ziele"] = "Default" in fenster._move_targets()
# Wird das Profil gelöscht, gehen seine Mods nach Default -- und Default ist wieder zu sehen
fenster._on_profile_deleted("Alltag"); ruhe()
ergebnis["geheilt"] = ("Default" in karten(), "Alltag" in karten())
bar._on_tab_clicked("Default"); ruhe(); bar._on_click_timer_timeout(); ruhe()
ergebnis["liste"] = sorted(n.lstrip("-") for n in sicht())
""", design="Anvil Cyberpunk")
    assert e["darf"] == [True, True, "Default"]
    assert e["neu"][:2] == ["Alltag", False]
    assert e["neu"][2:] == [["Tattoo", "Pistole"], ["Alltag"], True, "Alltag"]
    assert e["ebb"] == [["Hyst EBB", "Haut A"], [], False]
    assert e["zurueck"][1] is False and e["zurueck"][0] != "Default"
    assert e["ziele"] is False
    assert e["geheilt"] == [True, False]
    assert e["liste"] == ["Pistole", "Tattoo"]


def test_fenster_loeschen_fragt_wohin(hauptfenster_prozess):
    e = hauptfenster_prozess(_FENSTER + """
andere = [p for p in karten() if p != "Default"][0]
gefragt = []
DN.QInputDialog.getItem = staticmethod(lambda *a, **k: gefragt.append(a[3]) or (andere, False))
fenster._on_profile_deleted("Default"); ruhe()
ergebnis["abbruch"] = ("Default" in karten(), sicht())
DN.QInputDialog.getItem = staticmethod(lambda *a, **k: (andere, True))
fenster._on_profile_deleted("Default"); ruhe()
owners = __import__("anvil.core.mod_owners", fromlist=["x"]).load_owners(prof)
ergebnis["weg"] = ("Default" in karten(), owners.get("Tattoo") == andere, owners.get("Hyst EBB"),
                   fenster._current_profile_path.name == andere, "Hyst EBB" in nutz())
fenster._reload_mod_list(); ruhe()
ergebnis["bleibt_weg"] = "Default" in karten()
fenster.switch_instance(fenster._current_instance_path.name); ruhe()
ergebnis["neu_geladen"] = ("Default" in karten(), fenster._current_profile_path.name == andere)
fenster._on_profile_created("Default"); ruhe()
ergebnis["neu_angelegt"] = ("Default" in karten(), fenster._current_profile_path.name)
""", design="Anvil Cyberpunk")
    assert e["abbruch"] == [True, ["Tattoo", "Pistole"]]
    assert e["weg"] == [False, True, None, True, True]
    assert e["bleibt_weg"] is False and e["neu_geladen"] == [False, True]
    assert e["neu_angelegt"] == [True, "Default"]


def test_fenster_getrennte_profile_behalten_die_sammlung(hauptfenster_prozess):
    e = hauptfenster_prozess(_FENSTER + """
name = fenster._current_instance_path.name
bar.profile_renamed.emit("Default", "Alltag"); ruhe()
d = fenster.instance_manager.load_instance(name); d["use_main_profile"] = False
fenster.instance_manager.save_instance(name, d)
fenster.switch_instance(name); ruhe()
ergebnis["getrennt"] = ("Default" in karten(), bar._can_delete("Default"))
d["separate_profiles"] = False
fenster.instance_manager.save_instance(name, d)
fenster.switch_instance(name); ruhe()
ergebnis["normal"] = ("Default" in karten(), fenster._default_normal())
""", design="Anvil Cyberpunk")
    assert e["getrennt"] == [True, False]
    assert e["normal"] == [False, True]


_MODUS = _FENSTER + """
def modus(m):
    from anvil.core.profile_mode import apply_mode
    war = fenster._separation_on()
    name = fenster._current_instance_path.name
    d = apply_mode(fenster.instance_manager.load_instance(name), m)
    fenster.instance_manager.save_instance(name, d)
    fenster._apply_separation_change(war); fenster.switch_instance(name); ruhe()
def alles():
    out = set()
    for p in karten():
        fenster._on_profile_changed(p); ruhe()
        out |= {e.name for e in fenster._current_mod_entries if not e.is_separator}
    return out
"""


@pytest.mark.parametrize("wie", ['bar.profile_renamed.emit("Default", "Alltag")',
                                 'fenster._on_profile_deleted("Default")'])
def test_nach_normal_umbenannt_geht_bei_mehreren_keine_mod_verloren(hauptfenster_prozess, wie):
    e = hauptfenster_prozess(_MODUS + f"""
from anvil.core import main_profile as MP, mod_owners as MO
from anvil.core.mod_list_io import read_profile_modlist
fenster._default_backup = lambda t: True
modus("normal")
{wie}; ruhe()
ergebnis["normal"] = "Default" in karten()
modus("multi")
aktiv = MP.load_active(prof) or []
ergebnis["unsichtbar_aktiv"] = [p for p in aktiv if p not in karten()]
owners = MO.load_owners(prof)
eigen = D.returned(prof, fenster._default_keep())
ergebnis["verloren"] = [] if "Default" in karten() else eigen
ergebnis["d"] = (nutz(), karten(), sorted(alles()))
ergebnis["zu_sehen"] = ({'deleted' in wie} or "Hyst EBB" in nutz()) and "Tattoo" in alles() and "Pistole" in alles()
""", design="Anvil Cyberpunk")
    assert e["normal"] is False
    assert e["unsichtbar_aktiv"] in ([], ["Kleiderschrank"])
    assert e["verloren"] == [] and e["zu_sehen"], e["d"]
