"""Profil „Kleiderschrank“ (Haupt-Profil): Fächer sind Trenner in der Liste."""

import json

from anvil._mainwindow.wardrobe_profile import _WardrobeProfileMixin
from anvil.core import mod_owners
from anvil.core import wardrobe as W
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist


class _Paths:
    def __init__(self, base):
        self.mods = base / ".mods"
        self.profiles = base / ".profiles"


class _Fenster(_WardrobeProfileMixin):
    def __init__(self, s):
        self._s = s
        self._current_instance_path = "Cyberpunk"

    def _wardrobe_settings(self):
        return self._s

    def _wp_body(self):
        return "eve"

    def _wardrobe_tags(self, name, s):
        return ({"eve"} if "EVE" in name else {"vhd"}), ""


def _setup(tmp_path, mods):
    p = _Paths(tmp_path)
    for n in mods:
        (p.mods / n).mkdir(parents=True)
    ordner = p.profiles / "Kleiderschrank"
    ordner.mkdir(parents=True)
    (p.profiles / "profile_modlists.json").write_text('{"version": 1}', encoding="utf-8")
    (ordner / "modlist.txt").write_text("", encoding="utf-8")
    (ordner / "active_mods.json").write_text("[]", encoding="utf-8")
    (p.profiles / "Default").mkdir()
    return p


def _settings(mods: dict, addons=None):
    s = W._empty()
    s["groups"] = list(dict.fromkeys(mods.values()))
    s["mods"] = dict(mods)
    s["addons"] = addons or {}
    return s


def test_faecher_werden_trenner_zusatz_unter_haupt_mod(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen", "Top Zusatz": "Oberteile"},
                  {"Top Zusatz": "Top EVE"})
    p = _setup(tmp_path, ["Top EVE", "Hose", "Top Zusatz"])
    _Fenster(s)._wp_layout(p, s)
    reihe = read_profile_modlist(p.profiles / "Kleiderschrank", p.profiles)
    assert reihe == ["Oberteile_separator", "Top EVE", "Top Zusatz",
                     "Hosen_separator", "Hose"]
    owners = mod_owners.load_owners(p.profiles)
    assert owners["Oberteile_separator"] == "Kleiderschrank"


def test_fremder_trenner_gleichen_namens_bleibt_unberuehrt(tmp_path):
    s = _settings({"Top EVE": "Oberteile"})
    p = _setup(tmp_path, ["Top EVE", "Oberteile_separator"])
    (p.profiles / "Vanilla").mkdir()
    mod_owners.save_owners(p.profiles, {"Oberteile_separator": "Vanilla"})
    _Fenster(s)._wp_layout(p, s)
    reihe = read_profile_modlist(p.profiles / "Kleiderschrank", p.profiles)
    assert reihe[0] == "Kleiderschrank - Oberteile_separator"
    assert mod_owners.load_owners(p.profiles)["Oberteile_separator"] == "Vanilla"


def test_unter_anderen_trenner_gezogen_wechselt_das_fach(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen"})
    p = _setup(tmp_path, ["Top EVE", "Hose"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    ordner = p.profiles / "Kleiderschrank"
    (ordner / "modlist.txt").write_text(
        "+Oberteile_separator\n+Hosen_separator\n+Hose\n+Top EVE\n", encoding="utf-8")
    assert f._wp_sync(p, s, []) is True
    assert s["mods"]["Top EVE"] == "Hosen"
    assert json.loads((p.profiles / "Default" / W.WARDROBE_FILE).read_text())["mods"]["Top EVE"] == "Hosen"


def test_neue_kleidung_kommt_unter_ihr_fach_und_ist_an_wenn_sie_passt(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen"})
    p = _setup(tmp_path, ["Top EVE", "Hose", "Neu EVE", "Neu VHD"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    s["mods"].update({"Neu EVE": "Oberteile", "Neu VHD": "Oberteile"})
    f._wp_sync(p, s, ["Neu EVE", "Neu VHD"])
    ordner = p.profiles / "Kleiderschrank"
    reihe = read_profile_modlist(ordner, p.profiles)
    assert reihe.index("Neu EVE") < reihe.index("Hosen_separator")
    assert reihe.index("Neu VHD") < reihe.index("Hosen_separator")
    an = read_active_mods(ordner)
    assert "Neu EVE" in an and "Neu VHD" not in an


def test_gruppe_eines_trenners():
    g = _Fenster(W._empty())._wp_group_of
    assert g("Schuhe_separator") == "Schuhe"
    assert g("Kleiderschrank - Schmuck_subseparator") == "Schmuck"
    assert g("Hose") == ""


def _liste(p):
    return read_profile_modlist(p.profiles / "Kleiderschrank", p.profiles)


def _schreibe(p, namen):
    (p.profiles / "Kleiderschrank" / "modlist.txt").write_text(
        "".join(f"+{n}\n" for n in namen), encoding="utf-8")


def test_leerer_eigener_trenner_laedt_nicht_endlos(tmp_path):
    s = _settings({"Top EVE": "Oberteile"})
    p = _setup(tmp_path, ["Top EVE", "Leer_separator"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    owners = mod_owners.load_owners(p.profiles)
    owners["Leer_separator"] = "Kleiderschrank"
    mod_owners.save_owners(p.profiles, owners)
    _schreibe(p, _liste(p) + ["Leer_separator"])
    f._wp_sync(p, s, [])
    assert f._wp_sync(p, s, []) is False


def test_fach_per_rechtsklick_zieht_die_zeile_mit(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen"})
    p = _setup(tmp_path, ["Top EVE", "Hose"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    s["mods"]["Top EVE"] = "Hosen"          # wie „Fach ändern“ im Menü
    assert f._wp_sync(p, s, []) is True
    assert s["mods"]["Top EVE"] == "Hosen"
    reihe = _liste(p)
    assert reihe.index("Top EVE") > reihe.index("Hosen_separator")
    assert f._wp_sync(p, s, []) is False


def test_zusatz_behaelt_sein_fach_unter_der_haupt_mod(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Schuh Zusatz": "Schuhe"},
                  {"Schuh Zusatz": "Top EVE"})
    p = _setup(tmp_path, ["Top EVE", "Schuh Zusatz"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    assert _liste(p) == ["Oberteile_separator", "Top EVE", "Schuh Zusatz"]
    f._wp_sync(p, s, [])
    assert s["mods"]["Schuh Zusatz"] == "Schuhe"


def test_zusatz_ohne_haupt_mod_bleibt_in_seinem_fach(tmp_path):
    s = _settings({"Hose": "Hosen", "Top Zusatz": "Oberteile", "Top EVE": "Oberteile"},
                  {"Top Zusatz": "Top EVE"})
    p = _setup(tmp_path, ["Hose", "Top Zusatz"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    f._wp_sync(p, s, [])
    assert s["mods"]["Top Zusatz"] == "Oberteile"


def test_fremder_trenner_beendet_das_fach(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen"})
    p = _setup(tmp_path, ["Top EVE", "Hose", "Default_separator"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    _schreibe(p, _liste(p) + ["Default_separator", "Neu EVE"])
    (p.mods / "Neu EVE").mkdir()
    s["mods"]["Neu EVE"] = "Oberteile"
    f._wp_sync(p, s, [])
    assert s["mods"]["Neu EVE"] == "Oberteile"
    reihe = _liste(p)
    assert reihe.index("Neu EVE") < reihe.index("Hosen_separator")
    assert "Neu EVE" in read_active_mods(p.profiles / "Kleiderschrank")


def test_umbenannter_trenner_benennt_das_fach_um(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen"})
    s["kinds"] = {"Oberteile": "tops"}
    p = _setup(tmp_path, ["Top EVE", "Hose"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    (p.mods / "Tops_separator").mkdir()
    owners = mod_owners.load_owners(p.profiles)
    owners["Tops_separator"] = "Kleiderschrank"
    mod_owners.save_owners(p.profiles, owners)
    _schreibe(p, ["Tops_separator" if n == "Oberteile_separator" else n for n in _liste(p)])
    f._wp_sync(p, s, [])
    assert s["mods"]["Top EVE"] == "Tops"
    assert s["kinds"] == {"Tops": "tops"} and "Oberteile" not in s["groups"]


def test_fachname_mit_schraegstrich_wird_kein_unterordner(tmp_path):
    s = _settings({"Top EVE": "Jacken/Mäntel"})
    p = _setup(tmp_path, ["Top EVE"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    assert _liste(p)[0] == "Jacken-Mäntel_separator"
    assert f._wp_group_of("Jacken-Mäntel_separator", s) == "Jacken/Mäntel"
    assert f._wp_sync(p, s, []) is False


class _E:
    def __init__(self, name, sep=False, sub=False):
        self.name, self.is_separator, self.is_subseparator = name, sep, sub


def test_filter_blendet_leere_trenner_aus():
    liste = [_E("A_separator", sep=True), _E("a"), _E("B_separator", sep=True),
             _E("U_subseparator", sub=True), _E("C_separator", sep=True),
             _E("V_subseparator", sub=True), _E("c")]
    raus = [e.name for e in _WardrobeProfileMixin._wp_drop_empty_seps(liste)]
    assert raus == ["A_separator", "a", "C_separator", "V_subseparator", "c"]


def test_neuer_trenner_ist_kein_umbenennen_eines_fachs_nur_aus_zusaetzen(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Schuh Zusatz": "Schuhe", "Mütze": "Oberteile"},
                  {"Schuh Zusatz": "Top EVE"})
    s["kinds"] = {"Schuhe": "feet"}
    p = _setup(tmp_path, ["Top EVE", "Schuh Zusatz", "Mütze"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    (p.mods / "Mützen_separator").mkdir()
    owners = mod_owners.load_owners(p.profiles)
    owners["Mützen_separator"] = "Kleiderschrank"
    mod_owners.save_owners(p.profiles, owners)
    reihe = [n for n in _liste(p) if n != "Mütze"] + ["Mützen_separator", "Mütze"]
    _schreibe(p, reihe)
    f._wp_sync(p, s, [])
    assert s["kinds"] == {"Schuhe": "feet"}
    assert s["mods"]["Mütze"] == "Mützen" and s["mods"]["Schuh Zusatz"] == "Schuhe"


def test_fehlender_trenner_wird_neu_angelegt_fach_bleibt(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Schuh": "Schuhe"})
    p = _setup(tmp_path, ["Top EVE", "Schuh"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    _schreibe(p, [n for n in _liste(p) if n != "Schuhe_separator"])
    f._wp_sync(p, s, [])
    assert s["mods"]["Schuh"] == "Schuhe"
    reihe = _liste(p)
    assert reihe.index("Schuh") > reihe.index("Schuhe_separator")


def test_zusaetze_ziehen_mit_der_haupt_mod_um(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen", "Top Zusatz": "Oberteile"},
                  {"Top Zusatz": "Top EVE"})
    p = _setup(tmp_path, ["Top EVE", "Hose", "Top Zusatz"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    _schreibe(p, ["Oberteile_separator", "Top Zusatz", "Hosen_separator", "Hose", "Top EVE"])
    f._wp_sync(p, s, [])
    assert _liste(p)[-2:] == ["Top EVE", "Top Zusatz"]
    assert s["mods"]["Top EVE"] == "Hosen"


def test_rechtsklick_fach_haelt_auch_nach_neustart(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen"})
    p = _setup(tmp_path, ["Top EVE", "Hose"])
    _Fenster(s)._wp_layout(p, s)
    s["mods"]["Top EVE"] = "Hosen"
    _Fenster(s)._wp_sync(p, s, [])          # neues Fenster = Neustart
    assert s["mods"]["Top EVE"] == "Hosen"


def test_neue_unpassende_kleidung_geht_aus(tmp_path):
    s = _settings({"Top EVE": "Oberteile"})
    p = _setup(tmp_path, ["Top EVE", "Neu VHD"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    (p.profiles / "Kleiderschrank" / "active_mods.json").write_text('["Neu VHD"]')
    s["mods"]["Neu VHD"] = "Oberteile"
    f._wp_sync(p, s, [])
    assert "Neu VHD" not in read_active_mods(p.profiles / "Kleiderschrank")


def test_gleicher_ordner_fuer_zwei_faecher_wird_unterschieden(tmp_path):
    s = _settings({"A": "X/Y", "B": "X-Y"})
    p = _setup(tmp_path, ["A", "B"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    reihe = _liste(p)
    assert reihe == ["X-Y_separator", "A", "X-Y (2)_separator", "B"]
    assert f._wp_sync(p, s, []) is False
    assert s["mods"] == {"A": "X/Y", "B": "X-Y"}


def test_vorsatz_aus_anderer_sprache_bleibt_das_fach(tmp_path):
    s = _settings({"Top EVE": "Oberteile"})
    f = _Fenster(s)
    assert f._wp_group_of("Wardrobe - Oberteile_separator", s) == "Oberteile"


def test_umbenannte_kleidung_behaelt_an_aus_und_platz(tmp_path):
    from anvil.core import mod_list_io
    s = _settings({"Top EVE": "Oberteile", "Top VHD": "Oberteile"})
    p = _setup(tmp_path, ["Top EVE", "Top VHD"])
    (p.profiles / "Default" / "main_profile.json").write_text("{}")
    f = _Fenster(s)
    f._wp_layout(p, s)
    W.save_settings(p.profiles, s)
    ordner = p.profiles / "Kleiderschrank"
    (ordner / "active_mods.json").write_text('["Top VHD"]')
    (p.mods / "Top EVE").rename(p.mods / "Top EVE neu")
    mod_list_io.rename_mod_globally(p.profiles, "Top EVE", "Top EVE neu")
    s2 = W.load_settings(p.profiles)
    f2 = _Fenster(s2)
    f2._wp_sync(p, s2, [])
    assert read_active_mods(ordner) == {"Top VHD"}
    assert _liste(p) == ["Oberteile_separator", "Top EVE neu", "Top VHD"]


def test_trenner_mit_fremdem_vorsatz_wird_eigenes_fach(tmp_path):
    s = _settings({"Top EVE": "Outfits"})
    f = _Fenster(s)
    assert f._wp_group_of("EVE - Outfits_separator", s) == "EVE - Outfits"


def test_fach_trenner_umbenennen_benennt_fach_ohne_eigene_mods_um(tmp_path):
    from anvil.core import mod_list_io
    s = _settings({"Ring": "Schmuck"})
    s["groups"] = ["Kopf & Gesicht", "Schmuck"]
    s["kinds"] = {"Kopf & Gesicht": "head", "Schmuck": "jewelry"}
    p = _setup(tmp_path, ["Ring"])
    (p.profiles / "Default" / "main_profile.json").write_text("{}")
    W.save_settings(p.profiles, s)
    (p.mods / "Kopf & Gesicht_separator").mkdir()
    mod_owners.save_owners(p.profiles, {"Kopf & Gesicht_separator": "Kleiderschrank"})
    _schreibe(p, ["Kopf & Gesicht_separator", "Schmuck_subseparator", "Ring"])
    (p.mods / "Kopf & Gesicht_separator").rename(p.mods / "Kopf_separator")
    mod_list_io.rename_mod_globally(p.profiles, "Kopf & Gesicht_separator", "Kopf_separator")
    s2 = W.load_settings(p.profiles)
    assert "Kopf" in s2["groups"] and s2["kinds"].get("Kopf") == "head"


def test_fach_trenner_auf_vergebenen_fachnamen_wird_abgelehnt(tmp_path, monkeypatch):
    import anvil._mainwindow.wardrobe_profile as WPM
    import anvil.widgets.toast as T
    s = _settings({"Hut": "Kopfbedeckung"})
    s["groups"] = ["Kopfbedeckung", "Brillen & Masken"]
    p = _setup(tmp_path, ["Hut"])
    mod_owners.save_owners(p.profiles, {"Kopfbedeckung_subseparator": "Kleiderschrank"})
    f = _Fenster(s)
    f._wp_on = lambda: True
    monkeypatch.setattr(WPM, "_active_instance_paths", lambda _w: p)
    meldungen = []
    monkeypatch.setattr(T, "Toast", lambda _w, text: meldungen.append(text))
    assert f._wp_rename_blocked("Kopfbedeckung_subseparator",
                                "Brillen & Masken_subseparator") is True
    assert meldungen
    assert f._wp_rename_blocked("Kopfbedeckung_subseparator", "Hüte_subseparator") is False
    assert f._wp_rename_from == ("Kopfbedeckung_subseparator", "Kopfbedeckung")


def test_filter_zieht_beim_umbenennen_mit(monkeypatch):
    from anvil.widgets._mod_list import wardrobe_filter as WF
    gemerkt = {}
    f0 = WF.empty()
    f0[WF.GROUP] = {"Schuhe"}
    monkeypatch.setattr(WF, "load", lambda: f0)
    monkeypatch.setattr(WF, "save", lambda f: gemerkt.update(f))
    _WardrobeProfileMixin._wp_filter_rename("Schuhe", "Stiefel")
    assert gemerkt[WF.GROUP] == {"Stiefel"}


def test_passende_kleidung_ist_tuerkis_unpassende_rot():
    from PySide6.QtCore import Qt
    from anvil.models.mod_list_model import COL_MARKERS, COL_NAME, ModListModel
    from anvil.models._mod_list_model.rows import ModRow
    from anvil.styles.dark_theme import theme_color
    m = ModListModel()
    m.set_mods([ModRow(True, "Passt", folder_name="Passt", wr_badge="EVE", wr_fit=True),
                ModRow(True, "Rot", folder_name="Rot", wr_badge="EBB", wr_misfit=True),
                ModRow(True, "Unklar", folder_name="Unklar", wr_badge="?")])
    farbe = lambda z, s: m.data(m.index(z, s), Qt.ItemDataRole.ForegroundRole)
    assert farbe(0, COL_MARKERS).color().name() == theme_color("ok", "#4cae7d").lower()
    assert farbe(1, COL_NAME).color().name() == theme_color("bad", "#d0574f").lower()
    assert farbe(1, COL_MARKERS) is None and farbe(2, COL_MARKERS) is None


def test_knoepfe_stehen_in_der_zeile_unter_der_suche():
    from PySide6.QtWidgets import QApplication, QHBoxLayout, QWidget
    QApplication.instance() or QApplication([])
    zeile = QWidget()

    class _F(_Fenster):
        _mods_tool_row_layout = QHBoxLayout(zeile)
        _wp_here = staticmethod(lambda: True)
        _wardrobe_unfitting_now = staticmethod(lambda: ["a"])
        _wp_spint_refresh = staticmethod(lambda: None)
        _wi_buttons_refresh = staticmethod(lambda hier: None)

    f = _F(_settings({}))
    f._wp_buttons_refresh()
    assert all(_F._mods_tool_row_layout.indexOf(k) >= 0 for k in f._wp_btns)
    assert all(not k.isHidden() for k in f._wp_btns)
    _F._wp_here = staticmethod(lambda: False)
    f._wp_buttons_refresh()
    assert all(k.isHidden() for k in f._wp_btns)


def test_profil_karte_laesst_sich_verstecken():
    from PySide6.QtWidgets import QApplication
    from anvil.widgets.profile_cards import ProfileCards
    QApplication.instance() or QApplication([])
    bar = ProfileCards()
    bar.set_profiles(["Default", "Kleiderschrank"], active="Kleiderschrank")
    bar.set_hidden_profiles({"Kleiderschrank"})
    karte = {c.text(): c for c in bar._tabs}
    assert karte["Kleiderschrank"].isHidden() and not karte["Default"].isHidden()
    assert bar.current_profile() == "Kleiderschrank"
    bar.set_profiles(["Default", "Kleiderschrank"], active="Default")
    assert {c.text(): c for c in bar._tabs}["Kleiderschrank"].isHidden()


def test_gleichnamiger_fach_trenner_mit_stiller_nummer_bleibt_das_fach():
    from anvil.core import wardrobe_places as P
    assert P.bare("Hosen~2_separator") == "Hosen"
    assert P.group_of("Kleiderschrank - Schmuck~3_subseparator") == "Schmuck"


def test_fach_im_haupt_profil_umbenennen_nimmt_seinen_trenner(tmp_path, monkeypatch):
    from unittest import mock
    from anvil._mainwindow import wardrobe_groups as WG
    s = _settings({"Top EVE": "Oberteile", "Ring": "Schmuck"})
    p = _setup(tmp_path, ["Top EVE", "Ring"])
    _schreibe(p, ["Oberteile_separator", "Top EVE", "Kleiderschrank - Schmuck~2_subseparator", "Ring"])
    fenster = mock.Mock()
    fenster._wardrobe_settings.return_value = s
    monkeypatch.setattr(WG, "_active_instance_paths", lambda _f: p)
    mixin = WG._WardrobeGroupsMixin
    assert mixin._wardrobe_group_separator(fenster, "Schmuck") == \
        "Kleiderschrank - Schmuck~2_subseparator"
    assert mixin._wardrobe_group_separator(fenster, "Fehlt") == ""


def test_fach_mit_tilde_zahl_bleibt_beim_namen():
    from anvil.core import wardrobe_places as P
    s = _settings({"Top": "Top~2"})
    assert P.folder_part("Top~2") == "Top-2"
    assert P.group_of("Top-2_separator", s) == "Top~2"


def test_fach_im_haupt_profil_umbenennen_mit_schraegstrich(tmp_path, monkeypatch):
    from unittest import mock
    from anvil._mainwindow import wardrobe_groups as WG
    from anvil.core import wardrobe_places as P
    p = _setup(tmp_path, ["Ring", "Schmuck_separator"])
    s = _settings({"Ring": "Schmuck"})
    W.save_settings(p.profiles, s)
    P.save(p.profiles, {"Ring": "Schmuck"})
    fenster = mock.Mock()
    monkeypatch.setattr(WG, "_active_instance_paths", lambda _f: p)
    monkeypatch.setattr(WG, "get_text_input", lambda *a, **k: ("Kopf/Hals", True))
    fenster._wardrobe_rename_group_separator = lambda *a: \
        WG._WardrobeGroupsMixin._wardrobe_rename_group_separator(fenster, *a)
    WG._WardrobeGroupsMixin._wardrobe_rename_group(fenster, "Schmuck", "Schmuck_separator")
    assert W.load_settings(p.profiles)["groups"] == ["Kopf/Hals"]
    assert P.load(p.profiles) == {"Ring": "Kopf/Hals"}
    fenster._rename_mod_folder_to.assert_called_once_with(
        "Schmuck_separator", "Kopf-Hals_separator", "Kopf/Hals", wardrobe_check=False)
    fenster._mod_list_view.wardrobe.rename_state.assert_called_once_with("Schmuck", "Kopf/Hals")


def test_fach_umbenennen_scheitert_am_ordner_alles_bleibt(tmp_path, monkeypatch):
    from unittest import mock
    from anvil._mainwindow import wardrobe_groups as WG
    from anvil.core import wardrobe_places as P
    p = _setup(tmp_path, ["Ring", "Schmuck_separator"])
    W.save_settings(p.profiles, _settings({"Ring": "Schmuck"}))
    P.save(p.profiles, {"Ring": "Schmuck"})
    fenster = mock.Mock()
    fenster._rename_mod_folder_to.return_value = False
    fenster._wardrobe_rename_group_separator = lambda *a: \
        WG._WardrobeGroupsMixin._wardrobe_rename_group_separator(fenster, *a)
    monkeypatch.setattr(WG, "_active_instance_paths", lambda _f: p)
    monkeypatch.setattr(WG, "get_text_input", lambda *a, **k: ("Kette", True))
    WG._WardrobeGroupsMixin._wardrobe_rename_group(fenster, "Schmuck", "Schmuck_separator")
    assert W.load_settings(p.profiles)["groups"] == ["Schmuck"]
    assert P.load(p.profiles) == {"Ring": "Schmuck"}
    fenster._mod_list_view.wardrobe.rename_state.assert_not_called()
    fenster._log_panel.add_log.assert_not_called()


def test_fach_mit_gleichem_ordner_wird_abgelehnt():
    from anvil.core import wardrobe_groups as G
    s = _settings({"Hose": "A-B", "Ring": "Schmuck"})
    assert not G.rename_group(s, "Schmuck", "A/B")
    assert G.folder_taken(s, "a/b")
    assert not G.folder_taken(s, "A-B")         # das Fach selbst
    assert G.rename_group(s, "Schmuck", "Ketten")


def test_trenner_umbenennen_auf_fach_mit_anderer_schreibweise_wird_gesperrt(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen"})
    p = _setup(tmp_path, ["Top EVE", "Hose"])
    fenster = _Fenster(s)
    fenster._wp_layout(p, s)
    mod_owners_alt = mod_owners.load_owners(p.profiles)
    assert mod_owners_alt["Oberteile_separator"] == "Kleiderschrank"
    fenster._wp_on = lambda: True
    import anvil._mainwindow.wardrobe_profile as WP
    from unittest import mock
    with mock.patch.object(WP, "_active_instance_paths", lambda _f: p), \
            mock.patch("anvil.widgets.toast.Toast"):
        assert fenster._wp_rename_blocked("Oberteile_separator", "hosen_separator")


def test_ruecknahme_klappt_auch_bei_altdaten_mit_gleichem_ordner(tmp_path, monkeypatch):
    from unittest import mock
    from anvil._mainwindow import wardrobe_groups as WG
    p = _setup(tmp_path, ["Ring", "Hose", "A-B_separator"])
    alt = _settings({"Ring": "A/B", "Hose": "A-B"})
    W.save_settings(p.profiles, alt)
    fenster = mock.Mock()
    fenster._wardrobe_rename_group_separator.return_value = False
    monkeypatch.setattr(WG, "_active_instance_paths", lambda _f: p)
    monkeypatch.setattr(WG, "get_text_input", lambda *a, **k: ("C", True))
    WG._WardrobeGroupsMixin._wardrobe_rename_group(fenster, "A/B", "A-B_separator")
    assert W.load_settings(p.profiles)["groups"] == ["A/B", "A-B"]


def test_trenner_mit_belegtem_ordner_wird_kein_zweites_fach(tmp_path):
    s = _settings({"Top EVE": "Oberteile", "Hose": "Hosen"})
    p = _setup(tmp_path, ["Top EVE", "Hose", "hosen_separator"])
    f = _Fenster(s)
    f._wp_layout(p, s)
    o = mod_owners.load_owners(p.profiles)
    o["hosen_separator"] = "Kleiderschrank"
    mod_owners.save_owners(p.profiles, o)
    _schreibe(p, ["Oberteile_separator", "hosen_separator", "Top EVE", "Hosen_separator", "Hose"])
    f._wp_sync(p, s, [])
    f._wp_sync(p, s, [])
    assert s["mods"]["Top EVE"] == "Oberteile"
    assert s["groups"] == ["Oberteile", "Hosen"]
    W.save_settings(p.profiles, s)
    geladen = W.load_settings(p.profiles)     # holte früher „hosen“ als zweites Fach zurück
    assert sorted(geladen["groups"]) == ["Hosen", "Oberteile"]
