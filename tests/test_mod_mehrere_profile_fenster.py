"""Eine Mod in mehreren Profilen: Fenster-Teil (Rechtsklick, Löschen, Spalte).

Marc 06.12.2026: Er muss sehen, in welchen anderen Profilen die Mod liegt
und welche Priorität sie dort hat. Default bleibt, wie es ist.
"""

from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt

from anvil.core import mod_owners as mo
from anvil.core.mod_list_io import (
    read_active_mods, read_profile_modlist, write_active_mods,
    write_global_modlist,
)
from anvil.models.mod_list_model import (
    COL_ALSO_IN, ROLE_ALSO_IN, ModListModel, ModRow,
)

ORDER = [
    "Allgemein_separator", "Gemeinsam",
    "Vanilla_separator", "Kopf", "V2",
    "EBB_separator", "E1",
]


@pytest.fixture
def profiles(tmp_path):
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla", "EBB", "EVE"):
        (d / name).mkdir(parents=True)
    write_global_modlist(d, ORDER)
    write_active_mods(d / "Vanilla", {"Kopf", "V2"})
    write_active_mods(d / "EBB", {"E1"})
    mo.auto_sort(d, ORDER)
    return d


class _Fenster:
    from anvil.mainwindow import MainWindow as _MW
    _multi_profile_on = _MW._multi_profile_on
    _mark_also_rows = _MW._mark_also_rows
    _only_here_names = _MW._only_here_names
    _remove_from_this_profile = _MW._remove_from_this_profile
    _apply_also_in = _MW._apply_also_in
    _place_in_profile = _MW._place_in_profile
    _owner_order = _MW._owner_order
    _separation_on = _MW._separation_on
    _shared_profile = _MW._shared_profile
    _body_family_blocked = lambda self, names, profil="", only_on=False: []   # noqa: E731
    _body_arrived = lambda self, profil, names: None   # noqa: E731
    _in_default_profile = _MW._in_default_profile
    _multi_profile_entries = _MW._multi_profile_entries
    _move_entries = _MW._move_entries
    _ctx_move_to_profile = _MW._ctx_move_to_profile
    # Übersetzung zieht mit: eigene Tests in test_uebersetzung_zieht_mit
    _translation_owner_snapshot = lambda self: {}   # noqa: E731
    _translations_follow_owner = lambda self, vorher: []   # noqa: E731
    _translation_alone_hint = lambda self, moved, profile: None   # noqa: E731
    _translations_to_delete = lambda self, deleting, chosen: []   # noqa: E731

    def __init__(self, profiles, profil, cyberpunk=True, getrennt=True):
        self._current_instance_path = profiles.parent
        self._current_profile_path = profiles / profil
        self._bg3_installer = None
        self._current_plugin = SimpleNamespace(GameModsInSeveralProfiles=cyberpunk)
        reihe = read_profile_modlist(profiles / profil, profiles)
        an = read_active_mods(profiles / profil)
        self._current_mod_entries = [
            SimpleNamespace(name=n, display_name=n, enabled=n in an, is_foreign=False)
            for n in reihe]
        self.instance_manager = SimpleNamespace(
            load_instance=lambda _n: {"separate_profiles": "true" if getrennt else "false"})
        self.logs = []
        self._log_panel = SimpleNamespace(add_log=lambda *a: self.logs.append(a))
        self.neu_geladen = 0

    def _write_current_modlist(self):
        pass

    def _get_profile_list(self):
        return sorted(p.name for p in self._current_profile_path.parent.iterdir()
                      if p.is_dir())

    def _move_targets(self):
        return [p for p in self._get_profile_list()
                if p != self._current_profile_path.name]

    def _entry_for_row(self, r):
        e = self._current_mod_entries[r]
        return SimpleNamespace(name=e.name, display_name=e.name,
                               is_separator=e.name.endswith("_separator"),
                               is_foreign=False, is_direct_install=False)

    def _owner_keep(self):
        return set()

    def _default_order(self):
        return ORDER

    def _row(self, name):
        return [e.name for e in self._current_mod_entries].index(name)

    def _reload_mod_list(self):
        self.neu_geladen += 1

    def _refresh_profile_counts(self):
        pass

    def _schedule_redeploy(self):
        pass


TOASTS = []


@pytest.fixture(autouse=True)
def _ohne_toast(monkeypatch):
    TOASTS.clear()
    for modul in ("multi_profile", "owners"):
        monkeypatch.setattr(f"anvil._mainwindow.{modul}.Toast",
                            lambda _w, text, *a, **k: TOASTS.append(text))


def _zeilen(namen):
    return [ModRow(enabled=True, name=n, folder_name=n,
                   is_separator=n.endswith("_separator")) for n in namen]


# ── Wann es die Funktion gibt ─────────────────────────────────────────

def test_nur_cyberpunk_getrennt_und_nicht_default(profiles):
    assert _Fenster(profiles, "Vanilla")._multi_profile_on()
    assert not _Fenster(profiles, "Vanilla", cyberpunk=False)._multi_profile_on()
    assert not _Fenster(profiles, "Vanilla", getrennt=False)._multi_profile_on()
    # Default bleibt, wie es ist
    assert not _Fenster(profiles, "Default")._multi_profile_on()


# ── Auch in Profil nutzen ─────────────────────────────────────────────

def test_dazu_in_ebb_an_gleicher_stelle_und_an(profiles):
    f = _Fenster(profiles, "Vanilla")
    kopf = SimpleNamespace(name="Kopf", display_name="Kopf")
    f._apply_also_in([kopf], {"EBB": Qt.CheckState.Checked,
                              "EVE": Qt.CheckState.Unchecked})
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert mo.profiles_of("Kopf", owners, also) == {"Vanilla", "EBB"}
    # In Vanilla an -> in EBB auch an
    assert "Kopf" in read_active_mods(profiles / "EBB")
    # Kein fremder Trenner: In EBB steht sie unter einem Trenner, den EBB zeigt
    ebb = read_profile_modlist(profiles / "EBB", profiles)
    zeigt = mo.visible_names(owners, "EBB", ebb, also)
    sichtbar = [n for n in ebb if n in zeigt]
    davor = [n for n in sichtbar[:sichtbar.index("Kopf")] if n.endswith("_separator")]
    assert davor and davor[-1] == "Allgemein_separator"
    assert "Vanilla_separator" not in sichtbar
    assert f.neu_geladen == 1


def test_aus_bleibt_aus(profiles):
    write_active_mods(profiles / "Vanilla", {"V2"})
    f = _Fenster(profiles, "Vanilla")
    f._apply_also_in([SimpleNamespace(name="Kopf", display_name="")],
                     {"EBB": Qt.CheckState.Checked})
    assert "Kopf" not in read_active_mods(profiles / "EBB")


def test_unveraendert_tut_nichts(profiles):
    f = _Fenster(profiles, "Vanilla")
    f._apply_also_in([SimpleNamespace(name="Kopf", display_name="")],
                     {"EBB": Qt.CheckState.Unchecked,
                      "EVE": Qt.CheckState.PartiallyChecked})
    assert mo.load_also(profiles) == {}
    assert f.neu_geladen == 0 and f.logs == []


def test_abwaehlen_nimmt_raus(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    f = _Fenster(profiles, "EBB")
    f._apply_also_in([SimpleNamespace(name="Kopf", display_name="")],
                     {"Vanilla": Qt.CheckState.Unchecked})
    owners = mo.load_owners(profiles)
    assert owners["Kopf"] == "EBB"
    assert mo.load_also(profiles) == {}


# ── Löschen ───────────────────────────────────────────────────────────

def test_loeschen_nur_aus_diesem_profil(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    f = _Fenster(profiles, "EBB")
    assert f._only_here_names(["Kopf", "E1"]) == ["Kopf"]
    f._remove_from_this_profile(["Kopf"])
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert mo.profiles_of("Kopf", owners, also) == {"Vanilla"}
    assert "Kopf" in read_active_mods(profiles / "Vanilla")


def test_loeschen_ohne_funktion_wie_bisher(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    assert _Fenster(profiles, "EBB", cyberpunk=False)._only_here_names(["Kopf"]) == []
    assert _Fenster(profiles, "Default")._only_here_names(["Kopf"]) == []


# ── Spalte „Auch in“ ──────────────────────────────────────────────────

def test_spalte_zeigt_andere_profile_mit_prioritaet(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB", "EVE"})
    write_active_mods(profiles / "EBB", {"E1", "Kopf"})
    f = _Fenster(profiles, "Vanilla")
    zeilen = f._mark_also_rows(_zeilen(ORDER))
    kopf = next(z for z in zeilen if z.folder_name == "Kopf")
    ebb = read_profile_modlist(profiles / "EBB", profiles)
    eve = read_profile_modlist(profiles / "EVE", profiles)
    assert kopf.also_in == (("EBB", ebb.index("Kopf"), True),
                            ("EVE", eve.index("Kopf"), False))
    assert {z.folder_name: z.also_in for z in zeilen
            if z.folder_name != "Kopf" and z.also_in} == {}

    model = ModListModel()
    model.set_mods(zeilen)
    zeile = zeilen.index(kopf)
    idx = model.index(zeile, COL_ALSO_IN)
    text = model.data(idx)
    assert text == f"EBB {ebb.index('Kopf')} · EVE {eve.index('Kopf')}"
    tipp = model.data(idx, Qt.ItemDataRole.ToolTipRole)
    assert "EBB" in tipp and "EVE" in tipp and "\n" in tipp
    assert model.data(idx, ROLE_ALSO_IN) == kopf.also_in
    assert model.sort_value(zeile, COL_ALSO_IN)[0]
    assert not model.sort_value(0, COL_ALSO_IN)[0]


def test_spalte_leer_in_default_und_anderen_spielen(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    for f in (_Fenster(profiles, "Default"),
              _Fenster(profiles, "Vanilla", cyberpunk=False)):
        zeilen = f._mark_also_rows(_zeilen(ORDER))
        assert all(z.also_in == () for z in zeilen)


def test_spalte_nur_wo_es_die_funktion_gibt(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from anvil.widgets.mod_list import ModListView
    # Eigene Einstellungsdatei, nie die echte
    monkeypatch.setenv("HOME", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    ansicht = ModListView()
    try:
        ansicht.set_view_features_enabled(True)
        assert ansicht._tree.isColumnHidden(COL_ALSO_IN)
        menue = [a.data() for a in ansicht._build_header_menu().actions()]
        assert COL_ALSO_IN not in menue

        ansicht.set_also_in_available(True)
        assert not ansicht._tree.isColumnHidden(COL_ALSO_IN)
        menue = [a.data() for a in ansicht._build_header_menu().actions()]
        assert COL_ALSO_IN in menue

        ansicht.set_also_in_available(False)
        assert ansicht._tree.isColumnHidden(COL_ALSO_IN)
    finally:
        ansicht.flush_column_widths()
        ansicht.close()
        ansicht.deleteLater()
        app.processEvents()


# ── Nachbesserungen Runde 1 ───────────────────────────────────────────

class _Ansicht:
    def __init__(self, zeilen):
        self._m = SimpleNamespace(_rows=zeilen)

    def source_model(self):
        return self._m


def test_menuepunkt_nur_mit_weiterem_profil(tmp_path):
    d = tmp_path / ".profiles"
    for name in ("Default", "Vanilla"):
        (d / name).mkdir(parents=True)
    write_global_modlist(d, ORDER)
    write_active_mods(d / "Vanilla", {"Kopf"})
    mo.auto_sort(d, ORDER)
    f = _Fenster(d, "Vanilla")
    f._mod_list_view = _Ansicht(_zeilen([e.name for e in f._current_mod_entries]))
    assert f._multi_profile_entries([f._row("Kopf")]) == []


def test_menuepunkt_fuer_eigene_mod(profiles):
    f = _Fenster(profiles, "Vanilla")
    f._mod_list_view = _Ansicht(_zeilen([e.name for e in f._current_mod_entries]))
    namen = [e.name for e in f._multi_profile_entries(
        [f._row("Kopf"), f._row("Vanilla_separator"), f._row("Gemeinsam")])]
    assert namen == ["Kopf"]


def test_teilzustand_hat_eigenen_text():
    from anvil.core.translator import tr
    assert tr("dialog.also_partly", name="EBB") != tr("dialog.share_partly", name="EBB")


def test_verschieben_ins_profil_wo_sie_liegt_behaelt_dort_den_platz(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    # In EBB steht Kopf eigens ganz unten und ist dort aus
    ebb = [n for n in ORDER if n != "Kopf"] + ["Kopf"]
    from anvil.core.mod_list_io import write_profile_modlist
    write_profile_modlist(profiles / "EBB", ebb, profiles, propagate=False)
    f = _Fenster(profiles, "Vanilla")
    f._mod_list_view = _Ansicht(_zeilen([e.name for e in f._current_mod_entries]))
    f._ctx_move_to_profile([f._row("Kopf")], "EBB")
    assert read_profile_modlist(profiles / "EBB", profiles) == ebb
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert mo.profiles_of("Kopf", owners, also) == {"EBB"}


def test_nach_default_sagt_warum_nicht(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    f = _Fenster(profiles, "Vanilla")
    f._mod_list_view = _Ansicht(_zeilen([e.name for e in f._current_mod_entries]))
    f._ctx_move_to_profile([f._row("Kopf")], "Default")
    assert mo.load_owners(profiles)["Kopf"] == "Vanilla"
    assert len(TOASTS) == 1 and "Kopf" in TOASTS[0]


def test_auch_in_zaehlt_wie_die_prioritaet(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    from anvil.core.mod_list_io import write_profile_modlist
    # Verwaister Eintrag und Doppeltes über Kopf: zählen nicht mit
    write_profile_modlist(profiles / "EBB",
                          ["Weg", "Gemeinsam", "Gemeinsam"] + ORDER, profiles,
                          propagate=False)
    f = _Fenster(profiles, "Vanilla")
    zeilen = f._mark_also_rows(_zeilen(ORDER))
    kopf = next(z for z in zeilen if z.folder_name == "Kopf")
    assert kopf.also_in == (("EBB", ORDER.index("Kopf"), False),)


def test_dialog_zustand_je_profil(profiles, monkeypatch):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    f = _Fenster(profiles, "Vanilla")
    f._mod_list_view = _Ansicht(_zeilen([e.name for e in f._current_mod_entries]))
    gesehen = {}

    class _Dialog:
        def __init__(self, _p, titel, ziele, zustand, gesperrt, **k):
            gesehen.update(titel=titel, ziele=ziele, zustand=zustand,
                           gesperrt=gesperrt, **k)

        def exec(self):
            return False

    monkeypatch.setattr("anvil.dialogs.share_profiles_dialog.ShareProfilesDialog", _Dialog)
    monkeypatch.setattr("anvil._mainwindow.multi_profile._center_on_parent", lambda d: None)
    from anvil._mainwindow.multi_profile import _MultiProfileMixin
    _MultiProfileMixin._ctx_also_in_profiles(f, [f._row("Kopf"), f._row("V2")])
    assert gesehen["ziele"] == ["EBB", "EVE", "Vanilla"]
    assert gesehen["gesperrt"] == {"Vanilla"}
    # Kopf liegt in EBB, V2 nicht: teilweise
    assert gesehen["zustand"] == {"EBB": Qt.CheckState.PartiallyChecked,
                                  "EVE": Qt.CheckState.Unchecked}
    assert gesehen["partly_key"] == "dialog.also_partly"
    assert gesehen["locked_key"] == "dialog.also_this_profile"


def test_loeschen_gemischt(profiles, monkeypatch):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    f = _Fenster(profiles, "Vanilla")
    from anvil._mainwindow.mod_actions import _ModActionsMixin
    fragen, geloescht = [], []
    f._refuse_while_game_runs = lambda *_a: False
    f._delete_mod_folders = lambda namen: geloescht.extend(namen)
    f._entry_for_row = lambda r: SimpleNamespace(
        name=f._current_mod_entries[r].name, display_name="")

    class _Box:
        class StandardButton:
            Yes, No = 1, 2

        @staticmethod
        def question(_p, _t, text, *_a):
            fragen.append(text)
            return 1

    monkeypatch.setattr("anvil._mainwindow.mod_actions.QMessageBox", _Box)
    _ModActionsMixin._ctx_remove_mods(f, [f._row("Kopf"), f._row("V2")])
    assert geloescht == ["V2"]
    assert "Kopf" in fragen[0] and "V2" in fragen[0]
    owners, also = mo.load_owners(profiles), mo.load_also(profiles)
    assert mo.profiles_of("Kopf", owners, also) == {"EBB"}


def test_trenner_verschieben_laesst_platz_im_ziel(profiles):
    from anvil.core.mod_list_io import write_profile_modlist
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    ebb = [n for n in ORDER if n != "Kopf"] + ["Kopf"]
    write_profile_modlist(profiles / "EBB", ebb, profiles, propagate=False)
    f = _Fenster(profiles, "Vanilla")
    f._mod_list_view = _Ansicht(_zeilen([e.name for e in f._current_mod_entries]))
    f._ctx_move_to_profile([f._row("Vanilla_separator")], "EBB")
    neu = read_profile_modlist(profiles / "EBB", profiles)
    # Kopf bleibt unten in EBB, V2 kommt mit dem Trenner
    assert neu[-1] == "Kopf"
    assert "V2" in neu and neu.index("Vanilla_separator") < neu.index("V2")


def test_trenner_nach_default_sagt_warum_mod_bleibt(profiles):
    mo.set_profiles(profiles, "Kopf", {"Vanilla", "EBB"})
    f = _Fenster(profiles, "Vanilla")
    f._mod_list_view = _Ansicht(_zeilen([e.name for e in f._current_mod_entries]))
    f._ctx_move_to_profile([f._row("Vanilla_separator")], "Default")
    assert mo.load_owners(profiles)["Kopf"] == "Vanilla"
    assert len(TOASTS) == 1 and "Kopf" in TOASTS[0]


def test_trenner_nach_default_ohne_falschen_hinweis(profiles):
    # Kopf liegt in EBB und EVE, unter Vanilla_separator aber nur versteckt
    mo.set_profiles(profiles, "Kopf", {"EBB", "EVE"})
    f = _Fenster(profiles, "Vanilla")
    f._mod_list_view = _Ansicht(_zeilen([e.name for e in f._current_mod_entries]))
    f._ctx_move_to_profile([f._row("Vanilla_separator")], "Default")
    assert not any("Kopf" in t for t in TOASTS)


def test_sortierung_nach_auch_in_bleibt_gemerkt(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from anvil.widgets.mod_list import ModListView
    from anvil.widgets._mod_list.common import _view_settings
    monkeypatch.setenv("HOME", str(tmp_path))
    app = QApplication.instance() or QApplication([])
    ansicht = ModListView()
    try:
        ansicht.set_view_features_enabled(True)
        ansicht.set_also_in_available(True)
        ansicht._tree.header().setSortIndicator(COL_ALSO_IN, Qt.SortOrder.DescendingOrder)
        assert _view_settings().value("modlist/sort_column") == "also_in"
        ansicht.set_also_in_available(False)
        assert ansicht._tree.header().sortIndicatorSection() != COL_ALSO_IN
        assert _view_settings().value("modlist/sort_column") == "also_in"
        ansicht.set_also_in_available(True)
        kopf = ansicht._tree.header()
        assert (kopf.sortIndicatorSection(), kopf.sortIndicatorOrder()) == (
            COL_ALSO_IN, Qt.SortOrder.DescendingOrder)
    finally:
        ansicht.flush_column_widths()
        ansicht.close()
        ansicht.deleteLater()
        app.processEvents()
