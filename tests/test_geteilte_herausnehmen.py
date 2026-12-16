"""Geteilte Mods und Trenner wieder aus einzelnen Profilen nehmen."""

from PySide6.QtCore import Qt

from anvil.core import shared_mods as sm
from anvil.core import shared_take_out as so
from anvil.core.mod_list_io import read_active_mods
from tests.test_geteilte_mods import (  # noqa: F401 -- Fixtures
    ORDER, _Fenster, _eintraege, _teilen, _teilen_per_dialog, profiles, qt_widgets,
)


def _aktiv(profiles, p):
    return {n for n in read_active_mods(profiles / p) if not n.endswith("_separator")}


# ── Kern ─────────────────────────────────────────────────────────────

def test_mod_unter_geteiltem_trenner_laesst_sich_herausnehmen():
    data = sm.SharedMods(separators={"Optimierung_separator": ["Leicht", "Schwer"]})
    assert so.take_out(data, "Opt 1", "Leicht", ORDER)
    assert data.exceptions == {"Opt 1": ["Leicht"]}
    assert sm.shared_names(data, "Leicht", ORDER) == ["Optimierung_separator", "Opt 2"]
    # Die anderen Profile bleiben
    assert "Opt 1" in sm.shared_names(data, "Schwer", ORDER)
    assert so.put_back(data, "Opt 1", "Leicht", ORDER)
    assert data.exceptions == {}


def test_einzeln_und_ueber_trenner_geteilt_geht_beides_raus():
    data = sm.SharedMods(mods={"Opt 1": ["Leicht"]},
                         separators={"Optimierung_separator": ["Leicht"]})
    so.take_out(data, "Opt 1", "Leicht", ORDER)
    assert not so.comes_in(data, "Opt 1", "Leicht", ORDER)


def test_trenner_nimmt_einzeln_geteilte_mods_mit():
    data = sm.SharedMods(mods={"Opt 1": ["Leicht"], "Mod A": ["Leicht"]},
                         separators={"Optimierung_separator": ["Leicht"]})
    assert so.take_out(data, "Optimierung_separator", "Leicht", ORDER)
    assert sm.shared_names(data, "Leicht", ORDER) == ["Mod A"]


def test_trenner_wieder_teilen_bringt_seine_mods_zurueck():
    data = sm.SharedMods(separators={"Optimierung_separator": ["Leicht"]})
    so.take_out(data, "Optimierung_separator", "Leicht", ORDER)
    assert so.put_back(data, "Optimierung_separator", "Leicht", ORDER)
    assert sm.shared_names(data, "Leicht", ORDER) == [
        "Optimierung_separator", "Opt 1", "Opt 2"]


def test_einzeln_herausgenommenes_bleibt_beim_wieder_teilen_draussen():
    """Ausnahmen gehören auch anderen (Profile trennen) -- nicht still löschen."""
    data = sm.SharedMods(separators={"Optimierung_separator": ["Leicht"]})
    so.take_out(data, "Opt 1", "Leicht", ORDER)
    so.take_out(data, "Optimierung_separator", "Leicht", ORDER)
    so.put_back(data, "Optimierung_separator", "Leicht", ORDER)
    assert data.exceptions == {"Opt 1": ["Leicht"]}
    assert so.put_back(data, "Opt 1", "Leicht", ORDER)
    assert "Opt 1" in sm.shared_names(data, "Leicht", ORDER)


def test_trenner_der_dort_nicht_geteilt_ist_laesst_einzelne_stehen():
    data = sm.SharedMods(mods={"Opt 1": ["Leicht"]},
                         separators={"Optimierung_separator": ["Schwer"]})
    assert not so.take_out(data, "Optimierung_separator", "Leicht", ORDER)
    assert data.mods == {"Opt 1": ["Leicht"]}


def test_default_ist_kein_ziel():
    data = sm.SharedMods(separators={"Optimierung_separator": ["Leicht"]})
    assert not so.take_out(data, "Opt 1", "Default", ORDER)
    assert not so.put_back(data, "Opt 1", "Default", ORDER)


# ── Fenster „In Profilen aktivieren …“ in Default ────────────────────

def test_dialog_nimmt_mod_unter_trenner_heraus(qt_widgets, profiles, monkeypatch):
    """15.12.: Haken raus bei einer Mod unter geteiltem Trenner -- blieb an."""
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht", "Schwer"])
    f = _Fenster(v, profiles, "Default", _eintraege())
    f._sync_all_profiles()
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}
    _teilen_per_dialog(monkeypatch, f, [ORDER.index("Opt 1")],
                       {"Leicht": Qt.CheckState.Unchecked,
                        "Schwer": Qt.CheckState.Checked})
    assert _aktiv(profiles, "Leicht") == {"Opt 2"}
    assert _aktiv(profiles, "Schwer") == {"Opt 1", "Opt 2"}
    # Wieder an
    _teilen_per_dialog(monkeypatch, f, [ORDER.index("Opt 1")],
                       {"Leicht": Qt.CheckState.Checked,
                        "Schwer": Qt.CheckState.Checked})
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}
    assert sm.load_shared(profiles).mods == {}


def test_dialog_laesst_unberuehrte_profile_in_ruhe(qt_widgets, profiles, monkeypatch):
    """Trenner nur für Schwer an -- Opt 1, einzeln in Leicht, bleibt dort."""
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Opt__1=["Leicht"])
    f = _Fenster(v, profiles, "Default", _eintraege())
    f._sync_all_profiles()
    _teilen_per_dialog(monkeypatch, f, [ORDER.index("Optimierung_separator")],
                       {"Leicht": Qt.CheckState.Unchecked,
                        "Schwer": Qt.CheckState.Checked})
    assert sm.load_shared(profiles).mods == {"Opt 1": ["Leicht"]}
    assert _aktiv(profiles, "Leicht") - {"Fein_subseparator"} == {"Opt 1"}
    assert _aktiv(profiles, "Schwer") - {"Fein_subseparator"} == {"Opt 1", "Opt 2"}


def test_nein_beim_trenner_uebernimmt_den_rest(qt_widgets, profiles, monkeypatch):
    from anvil.widgets.mod_list import ModListView
    from PySide6.QtWidgets import QMessageBox
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f = _Fenster(v, profiles, "Default", _eintraege())
    f._sync_all_profiles()
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.No)
    _teilen_per_dialog(monkeypatch, f, [ORDER.index("Optimierung_separator"),
                                        ORDER.index("Mod A")],
                       {"Leicht": Qt.CheckState.Unchecked,
                        "Schwer": Qt.CheckState.Checked})
    data = sm.load_shared(profiles)
    assert data.separators == {"Optimierung_separator": ["Leicht", "Schwer"]}
    assert data.mods == {"Mod A": ["Schwer"]}


def test_dialog_zeigt_profile_ueber_den_trenner_schaltbar(qt_widgets, profiles,
                                                        monkeypatch):
    from anvil.widgets.mod_list import ModListView
    import anvil.dialogs.share_profiles_dialog as dlg_mod
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f = _Fenster(v, profiles, "Default", _eintraege())
    gesehen = {}

    class _Dlg:
        def __init__(self, parent, titel, ziele, zustand, gesperrt=None, **kw):
            gesehen.update(zustand=zustand, gesperrt=gesperrt, kw=kw)

        def exec(self):
            return 0

    monkeypatch.setattr(dlg_mod, "ShareProfilesDialog", _Dlg)
    monkeypatch.setattr("anvil._mainwindow.shared._center_on_parent", lambda d: None)
    from anvil.mainwindow import MainWindow
    MainWindow._ctx_share_to_profiles(f, [ORDER.index("Opt 1")])
    assert not gesehen["gesperrt"]
    assert gesehen["zustand"]["Leicht"] == Qt.CheckState.Checked
    assert gesehen["kw"]["via"] == {"Leicht"}


def test_dialog_fragt_vor_dem_herausnehmen_eines_trenners(qt_widgets, profiles,
                                                         monkeypatch):
    from anvil.widgets.mod_list import ModListView
    from PySide6.QtWidgets import QMessageBox
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f = _Fenster(v, profiles, "Default", _eintraege())
    f._sync_all_profiles()
    gefragt = []

    def frage(*a, **k):
        gefragt.append(a[2])
        return QMessageBox.StandardButton.No

    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question", frage)
    zeile = ORDER.index("Optimierung_separator")
    _teilen_per_dialog(monkeypatch, f, [zeile], {"Leicht": Qt.CheckState.Unchecked})
    assert len(gefragt) == 1 and "Optimierung" in gefragt[0] and "2" in gefragt[0]
    # Nein: nichts geändert
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    _teilen_per_dialog(monkeypatch, f, [zeile], {"Leicht": Qt.CheckState.Unchecked})
    assert _aktiv(profiles, "Leicht") == set()


# ── Im Zielprofil ────────────────────────────────────────────────────

def _zielfenster(qt_widgets, profiles, monkeypatch, profil="Leicht"):
    from anvil.mainwindow import MainWindow
    from anvil.models.mod_list_model import mod_entry_to_row
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    eintraege = _eintraege()
    f = _Fenster(v, profiles, profil, eintraege)
    f._sync_all_profiles()
    for e in eintraege:
        e.enabled = e.name in read_active_mods(profiles / profil)

    def neu_zeigen():
        sichtbar = f._split_shared(list(eintraege))
        zeilen = f._mark_shared_rows([mod_entry_to_row(e, {}) for e in sichtbar])
        v.source_model().set_mods(zeilen)

    neu_zeigen()
    f._refresh_shared_view = neu_zeigen
    f._schedule_redeploy = lambda: None
    f._update_active_count = lambda: None
    f._compute_conflict_data = lambda: {}
    f._wardrobe_backup = lambda: ""
    f._log_panel = type("L", (), {"add_log": lambda *a: None})()
    f._ctx_enable_selected = (
        lambda r, e, take_out=False: MainWindow._ctx_enable_selected(f, r, e, take_out))
    f._separator_rows = MainWindow._separator_rows
    f._entry_for_row = lambda row: next(
        (e for e in eintraege if e.name == v.source_model()._rows[row].folder_name), None)
    monkeypatch.setattr("anvil._mainwindow.shared.Toast", lambda *a, **k: None)
    return f, v


def _zeile(v, name):
    return next(i for i, r in enumerate(v.source_model()._rows) if r.folder_name == name)


def test_haken_im_zielprofil_nimmt_mod_heraus(qt_widgets, profiles, monkeypatch):
    """15.12.: geteilte Mod im Profil ausschalten ging gar nicht."""
    from anvil.mainwindow import MainWindow
    _teilen(profiles, Optimierung_separator=["Leicht", "Schwer"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    zeile = _zeile(v, "Opt 1")
    v.source_model()._rows[zeile].enabled = False
    MainWindow._on_mod_toggled(f, zeile, False)
    assert _aktiv(profiles, "Leicht") == {"Opt 2"}
    assert _aktiv(profiles, "Schwer") == {"Opt 1", "Opt 2"}
    assert sm.load_shared(profiles).exceptions == {"Opt 1": ["Leicht"]}
    assert not next(e for e in f._current_mod_entries if e.name == "Opt 1").enabled


def test_einzeln_geteilte_mod_im_zielprofil_heraus(qt_widgets, profiles, monkeypatch):
    from anvil.mainwindow import MainWindow
    _teilen(profiles, Mod__A=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    zeile = _zeile(v, "Mod A")
    v.source_model()._rows[zeile].enabled = False
    MainWindow._on_mod_toggled(f, zeile, False)
    assert _aktiv(profiles, "Leicht") == set()
    assert sm.load_shared(profiles).mods == {}


def test_ausgewaehlte_deaktivieren_nimmt_geteiltes_heraus(qt_widgets, profiles,
                                                         monkeypatch):
    from anvil.mainwindow import MainWindow
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    MainWindow._ctx_enable_selected(f, [_zeile(v, "Opt 2")], False, take_out=True)
    assert _aktiv(profiles, "Leicht") == {"Opt 1"}


def test_schalten_ohne_herausnehmen_laesst_geteiltes_an(qt_widgets, profiles,
                                                       monkeypatch):
    """So schaltet der Crash-Helper beim Halbieren: Geteiltes bleibt."""
    from anvil.mainwindow import MainWindow
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    MainWindow._ctx_enable_selected(f, [_zeile(v, "Opt 2")], False)
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}
    assert sm.load_shared(profiles).exceptions == {}


def test_trenner_im_zielprofil_fragt_und_nimmt_alles_heraus(qt_widgets, profiles,
                                                           monkeypatch):
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    _teilen(profiles, Optimierung_separator=["Leicht", "Schwer"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    gefragt = []

    def frage(*a, **k):
        gefragt.append(a[2])
        return QMessageBox.StandardButton.No

    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question", frage)
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Optimierung_separator")], False)
    assert gefragt and "Optimierung" in gefragt[0]
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}

    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Optimierung_separator")], False)
    assert _aktiv(profiles, "Leicht") == set()
    assert _aktiv(profiles, "Schwer") == {"Opt 1", "Opt 2"}
    assert sm.load_shared(profiles).separators == {"Optimierung_separator": ["Schwer"]}


def test_alle_ausschalten_im_zielprofil_laesst_geteiltes_an(qt_widgets, profiles,
                                                           monkeypatch):
    """„Deaktiviere alle“ nimmt nicht still das ganze Geteilte heraus."""
    from anvil.mainwindow import MainWindow
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    MainWindow._ctx_enable_all(f, False)
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}


def test_trenner_im_zielprofil_nimmt_umsortierte_mod_einzeln_heraus(
        qt_widgets, profiles, monkeypatch):
    """Gfx ist einzeln geteilt und steht in Leicht unter Optimierung -- in
    Default aber unter Grafik. Sie geht trotzdem mit aus."""
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    from anvil.core.mod_list_io import write_profile_modlist
    _teilen(profiles, Optimierung_separator=["Leicht"], Gfx=["Leicht"])
    write_profile_modlist(profiles / "Leicht", [
        "Allgemein_separator", "Mod A", "Mod B", "Grafik_separator",
        "Optimierung_separator", "Opt 1", "Opt 2", "Gfx"], profiles)
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    rang = {n: i for i, n in enumerate(["Allgemein_separator", "Mod A", "Mod B",
                                        "Grafik_separator", "Optimierung_separator",
                                        "Opt 1", "Opt 2", "Gfx"])}
    f._current_mod_entries.sort(key=lambda e: rang[e.name])
    f._refresh_shared_view()
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Optimierung_separator")], False)
    assert _aktiv(profiles, "Leicht") == set()
    assert sm.load_shared(profiles).mods == {}


def test_unter_trenner_im_zielprofil_nimmt_seine_mods_heraus(qt_widgets, profiles,
                                                            monkeypatch):
    from anvil.mainwindow import MainWindow
    from anvil.core.mod_list_io import write_global_modlist
    reihe = ["Optimierung_separator", "Opt 1", "Fein_subseparator", "Opt 2",
             "Grafik_separator", "Gfx"]
    from anvil.core.mod_list_io import write_profile_modlist
    write_global_modlist(profiles, reihe)
    for p in ("Default", "Leicht", "Schwer"):
        write_profile_modlist(profiles / p, reihe, profiles)
    _teilen(profiles, Optimierung_separator=["Leicht", "Schwer"])
    from anvil.core.mod_entry import ModEntry
    eintraege = [ModEntry(name=n, is_separator=n.endswith("_separator"),
                          is_subseparator=n.endswith("_subseparator"))
                 for n in reihe]
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    f._current_mod_entries[:] = eintraege
    for e in eintraege:
        e.enabled = e.name in read_active_mods(profiles / "Leicht")
    f._refresh_shared_view = lambda: None
    from anvil.models.mod_list_model import mod_entry_to_row
    # Anzeige in der Reihenfolge von Default -- der Unter-Trenner hat Opt 2 unter sich
    sichtbar = sorted(f._split_shared(list(eintraege)), key=lambda e: reihe.index(e.name))
    v.source_model().set_mods(f._mark_shared_rows([mod_entry_to_row(e, {}) for e in sichtbar]))
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Fein_subseparator")], False)
    assert _aktiv(profiles, "Leicht") - {"Fein_subseparator"} == {"Opt 1"}
    assert _aktiv(profiles, "Schwer") - {"Fein_subseparator"} == {"Opt 1", "Opt 2"}


# ── Runde 2 ──────────────────────────────────────────────────────────

def test_einzeln_zurueckgeholte_bleibt_beim_wieder_teilen_des_trenners():
    data = sm.SharedMods(separators={"Optimierung_separator": ["Leicht"]})
    so.take_out(data, "Opt 1", "Leicht", ORDER)
    so.take_out(data, "Optimierung_separator", "Leicht", ORDER)
    so.put_back(data, "Opt 1", "Leicht", ORDER)       # einzeln zurück
    so.put_back(data, "Optimierung_separator", "Leicht", ORDER)
    assert data.exceptions == {} and data.mods == {}
    assert "Opt 1" in sm.shared_names(data, "Leicht", ORDER)


def test_nein_laesst_mitmarkierte_mods_des_trenners_stehen(qt_widgets, profiles,
                                                          monkeypatch):
    from anvil.widgets.mod_list import ModListView
    from PySide6.QtWidgets import QMessageBox
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f = _Fenster(v, profiles, "Default", _eintraege())
    f._sync_all_profiles()
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.No)
    zeilen = [ORDER.index(n) for n in ("Optimierung_separator", "Opt 1", "Opt 2")]
    _teilen_per_dialog(monkeypatch, f, zeilen, {"Leicht": Qt.CheckState.Unchecked,
                                                "Schwer": Qt.CheckState.Unchecked})
    assert sm.load_shared(profiles).exceptions == {}
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}


def test_statuszeile_zaehlt_was_wirklich_herausgeht(qt_widgets, profiles, monkeypatch):
    """Opt 2 steht in Leicht unter Grafik, in Default unter Optimierung."""
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    reihe = ["Allgemein_separator", "Mod A", "Mod B", "Optimierung_separator",
             "Opt 1", "Grafik_separator", "Opt 2", "Gfx"]
    f._current_mod_entries.sort(key=lambda e: reihe.index(e.name))
    from anvil.models.mod_list_model import mod_entry_to_row
    sichtbar = sorted(f._split_shared(list(f._current_mod_entries)),
                      key=lambda e: reihe.index(e.name))
    v.source_model().set_mods(f._mark_shared_rows([mod_entry_to_row(e, {}) for e in sichtbar]))
    meldung = []
    f.statusBar = lambda: type("S", (), {"showMessage": lambda _s, m, *_a: meldung.append(m)})()
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Optimierung_separator")], False)
    assert _aktiv(profiles, "Leicht") == set()
    from anvil.core.translator import tr
    assert meldung == [tr("status.separator_mods_disabled", count=2)]


def test_haken_wieder_rein_ohne_trennung_macht_eine_eigene_mod(qt_widgets, profiles,
                                                              monkeypatch):
    """Zurück in die Freigabe nur über Default -- Anschalten hier löscht keine
    Ausnahmen (die gehören auch Profile trennen und dem Verschieben)."""
    from anvil.mainwindow import MainWindow
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    zeile = _zeile(v, "Opt 1")
    v.source_model()._rows[zeile].enabled = False
    MainWindow._on_mod_toggled(f, zeile, False)
    zeile = _zeile(v, "Opt 1")
    v.source_model()._rows[zeile].enabled = True
    MainWindow._on_mod_toggled(f, zeile, True)
    assert sm.load_shared(profiles).exceptions == {"Opt 1": ["Leicht"]}
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}
    assert "Opt 1" not in f._shared_forced


def test_rueckfrage_zaehlt_hineingezogene_mods_mit(qt_widgets, profiles, monkeypatch):
    """Gfx einzeln geteilt, in Leicht unter Optimierung gezogen: geht mit heraus
    und steht in der Zahl der Rückfrage."""
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    from anvil.models.mod_list_model import mod_entry_to_row
    _teilen(profiles, Optimierung_separator=["Leicht"], Gfx=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    reihe = ["Allgemein_separator", "Mod A", "Mod B", "Grafik_separator",
             "Optimierung_separator", "Opt 1", "Opt 2", "Gfx"]
    sichtbar = sorted(f._split_shared(list(f._current_mod_entries)),
                      key=lambda e: reihe.index(e.name))
    v.source_model().set_mods(f._mark_shared_rows([mod_entry_to_row(e, {}) for e in sichtbar]))
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    gefragt = []

    def frage(*a, **k):
        gefragt.append(a[2])
        return QMessageBox.StandardButton.No

    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question", frage)
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Optimierung_separator")], False)
    from anvil.core.translator import tr
    assert gefragt == [tr("dialog.take_out_separator_message", names="„Optimierung“",
                          count=3, profiles="„Leicht“")]
    assert "3" in gefragt[0]
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2", "Gfx"}


def test_fehlgeschlagene_sicherung_aendert_nichts(qt_widgets, profiles, monkeypatch):
    from anvil.mainwindow import MainWindow
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    toasts = []
    monkeypatch.setattr("anvil._mainwindow.shared.Toast", lambda _p, t, **k: toasts.append(t))
    f._wardrobe_backup = lambda: "Platte voll"
    zeile = _zeile(v, "Opt 1")
    v.source_model()._rows[zeile].enabled = False
    MainWindow._on_mod_toggled(f, zeile, False)
    assert sm.load_shared(profiles).exceptions == {}
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}
    assert v.source_model()._rows[zeile].enabled
    assert toasts and "Platte voll" in toasts[0]


def test_uebersetzungs_reiter_im_zielprofil(qt_widgets, profiles, monkeypatch):
    from anvil.mainwindow import MainWindow
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    f._body_family_blocked = lambda *a, **k: []
    f._translation_back_in = lambda name: False   # "Opt 1" ist keine verknüpfte Übersetzung
    # Aus: nimmt heraus
    assert MainWindow._translation_toggle(f, "Opt 1", False)
    assert sm.load_shared(profiles).exceptions == {"Opt 1": ["Leicht"]}
    # Getrennte Profile: jetzt einem anderen Profil zugeordnet -> an geht nicht
    toasts = []
    monkeypatch.setattr("anvil._mainwindow.translations.Toast",
                        lambda _p, t, **k: toasts.append(t))
    f._owner_forbidden = {"Opt 1"}
    assert not MainWindow._translation_toggle(f, "Opt 1", True)
    assert toasts


def test_geteilter_unter_trenner_geht_mit_heraus(qt_widgets, profiles, monkeypatch):
    from anvil.mainwindow import MainWindow
    from anvil.core.mod_entry import ModEntry
    from anvil.core.mod_list_io import write_global_modlist, write_profile_modlist
    from anvil.models.mod_list_model import mod_entry_to_row
    reihe = ["Optimierung_separator", "Opt 1", "Fein_subseparator", "Opt 2",
             "Grafik_separator", "Gfx"]
    write_global_modlist(profiles, reihe)
    for p in ("Default", "Leicht", "Schwer"):
        write_profile_modlist(profiles / p, reihe, profiles)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    eintraege = [ModEntry(name=n, is_separator=n.endswith("_separator"),
                          is_subseparator=n.endswith("_subseparator")) for n in reihe]
    f._current_mod_entries[:] = eintraege
    for e in eintraege:
        e.enabled = e.name in read_active_mods(profiles / "Leicht")
    f._refresh_shared_view = lambda: None
    sichtbar = sorted(f._split_shared(list(eintraege)), key=lambda e: reihe.index(e.name))
    v.source_model().set_mods(f._mark_shared_rows([mod_entry_to_row(e, {}) for e in sichtbar]))
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Fein_subseparator")], False)
    assert sm.load_shared(profiles).exceptions == {
        "Fein_subseparator": ["Leicht"], "Opt 2": ["Leicht"]}


def test_uebersetzungs_schalter_ist_fuer_geteiltes_frei(qt_widgets, profiles, monkeypatch):
    """Geteilte, eingeschaltete Übersetzung: Schalter im Reiter lässt sich bedienen."""
    from anvil.core.mod_entry import ModEntry
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QCheckBox
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    uebers = ModEntry(name="Opt 1", enabled=True)
    uebers.translation_of, uebers.translation_lang = "Opt 2", "de"
    f._translations_on = lambda: True
    f._translation_links = lambda: {"Opt 2": [uebers]}
    f._owner_forbidden = set()
    seite, _titel = MainWindow._translation_tabs(f, "Opt 2")[0]
    qt_widgets.addWidget(seite)
    schalter = seite.findChildren(QCheckBox)[0]
    assert schalter.isEnabled() and schalter.isChecked()


def test_eigene_mod_unter_dem_trenner_bleibt_an(qt_widgets, profiles, monkeypatch):
    """Opt 1 herausgenommen und wieder angehakt (eigene Mod): geht der Trenner
    heraus, bleibt sie an."""
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    zeile = _zeile(v, "Opt 1")
    v.source_model()._rows[zeile].enabled = False
    MainWindow._on_mod_toggled(f, zeile, False)
    zeile = _zeile(v, "Opt 1")
    v.source_model()._rows[zeile].enabled = True
    MainWindow._on_mod_toggled(f, zeile, True)
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    assert MainWindow._take_out_here(f, ["Optimierung_separator"])
    assert _aktiv(profiles, "Leicht") == {"Opt 1"}


def test_rueckfrage_zaehlt_eigene_mods_und_fremde_unter_trenner_mit(qt_widgets, profiles,
                                                                   monkeypatch):
    """In Leicht stehen unter Optimierung: eigene Mod B und ein geteilter
    Unter-Trenner, der in Default unter Grafik liegt -- beide zählen, der
    Unter-Trenner geht mit heraus."""
    from anvil.mainwindow import MainWindow
    from anvil.core.mod_entry import ModEntry
    from anvil.core.mod_list_io import write_global_modlist, write_profile_modlist
    from anvil.models.mod_list_model import mod_entry_to_row
    from PySide6.QtWidgets import QMessageBox
    default = ["Allgemein_separator", "Mod B", "Optimierung_separator", "Opt 1",
               "Grafik_separator", "Fein_subseparator", "Gfx"]
    leicht = ["Allgemein_separator", "Optimierung_separator", "Opt 1", "Mod B",
              "Fein_subseparator", "Gfx", "Grafik_separator"]
    write_global_modlist(profiles, default)
    write_profile_modlist(profiles / "Default", default, profiles)
    write_profile_modlist(profiles / "Leicht", leicht, profiles)
    _teilen(profiles, Optimierung_separator=["Leicht"], Grafik_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    eintraege = [ModEntry(name=n, is_separator=n.endswith("_separator"),
                          is_subseparator=n.endswith("_subseparator")) for n in default]
    f._current_mod_entries[:] = eintraege
    f._sync_all_profiles()
    from anvil.core.mod_list_io import write_active_mods
    write_active_mods(profiles / "Leicht", read_active_mods(profiles / "Leicht") | {"Mod B"})
    for e in eintraege:
        e.enabled = e.name in read_active_mods(profiles / "Leicht")
    f._refresh_shared_view = lambda: None
    sichtbar = sorted(f._split_shared(list(eintraege)), key=lambda e: leicht.index(e.name))
    v.source_model().set_mods(f._mark_shared_rows([mod_entry_to_row(e, {}) for e in sichtbar]))
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    gefragt = []

    def frage(*a, **k):
        gefragt.append(a[2])
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question", frage)
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Optimierung_separator")], False)
    from anvil.core.translator import tr
    # Opt 1 (Trenner), Mod B (eigene), Gfx (steht hier darunter) -- der
    # Unter-Trenner zählt nicht als Mod
    assert gefragt == [tr("dialog.take_out_separator_message",
                          names="„Optimierung_separator“", count=3, profiles="„Leicht“")]
    ausnahmen = sm.load_shared(profiles).exceptions
    assert "Leicht" in ausnahmen.get("Fein_subseparator", [])
    assert "Leicht" in ausnahmen.get("Gfx", [])
    assert _aktiv(profiles, "Leicht") - {"Fein_subseparator"} == set()


def _trenner_raus_mit_eigener_opt1(qt_widgets, profiles, monkeypatch):
    """Opt 1 ist in Leicht eine eigene, eingeschaltete Mod unter Grafik; in
    Default liegt sie unter dem geteilten Trenner Optimierung."""
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    from anvil.core.mod_list_io import write_active_mods, write_profile_modlist
    leicht = ["Allgemein_separator", "Mod A", "Mod B", "Grafik_separator", "Gfx",
              "Opt 1", "Optimierung_separator", "Opt 2"]
    write_profile_modlist(profiles / "Leicht", leicht, profiles)
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    write_active_mods(profiles / "Leicht", read_active_mods(profiles / "Leicht") | {"Opt 1"})
    f._current_mod_entries.sort(key=lambda e: leicht.index(e.name))
    for e in f._current_mod_entries:
        e.enabled = e.name in read_active_mods(profiles / "Leicht")
    f._refresh_shared_view()
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Optimierung_separator")], False)


def test_in_default_ausgeschaltete_eigene_mod_bleibt_an(qt_widgets, profiles, monkeypatch):
    from anvil.core.mod_list_io import write_active_mods
    write_active_mods(profiles / "Default", {"Opt 2", "Mod A", "Mod B", "Gfx"})
    _teilen(profiles, Optimierung_separator=["Leicht"])
    _trenner_raus_mit_eigener_opt1(qt_widgets, profiles, monkeypatch)
    assert _aktiv(profiles, "Leicht") == {"Opt 1"}


def test_eigene_mod_eines_anderen_besitzers_bleibt_an(qt_widgets, profiles, monkeypatch):
    """Getrennte Profile: Opt 1 gehört Leicht (steht in exclude)."""
    import tests.test_geteilte_mods as tg
    monkeypatch.setattr(tg._Fenster, "_shared_exclude", lambda self: {"Opt 1"})
    _teilen(profiles, Optimierung_separator=["Leicht"])
    _trenner_raus_mit_eigener_opt1(qt_widgets, profiles, monkeypatch)
    assert _aktiv(profiles, "Leicht") == {"Opt 1"}


def test_rueckfrage_zaehlt_nicht_unter_mitmarkiertem_eigenen_trenner(qt_widgets, profiles,
                                                                    monkeypatch):
    """Optimierung (geteilt) und Allgemein (eigener) markiert: die Zahl nennt
    nur, was unter Optimierung ausgeht."""
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    from anvil.core.translator import tr
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    gefragt = []
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: gefragt.append(a[2]) or QMessageBox.StandardButton.Yes)
    MainWindow._ctx_enable_separators(
        f, [_zeile(v, "Allgemein_separator"), _zeile(v, "Optimierung_separator")], False)
    assert gefragt == [tr("dialog.take_out_separator_message",
                          names="„Optimierung“", count=2, profiles="„Leicht“")]


def test_trenner_ohne_ankommendes_fragt_nicht(qt_widgets, profiles, monkeypatch):
    """Unter Optimierung ist in Default alles aus: der Trenner kommt in Leicht
    nicht an -- keine Rückfrage, die eigene Mod geht aus, Teilen bleibt."""
    from anvil.core.mod_list_io import write_active_mods
    write_active_mods(profiles / "Default", {"Mod A", "Mod B", "Gfx"})
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    write_active_mods(profiles / "Leicht", read_active_mods(profiles / "Leicht") | {"Opt 1"})
    for e in f._current_mod_entries:
        e.enabled = e.name in read_active_mods(profiles / "Leicht")
    f._refresh_shared_view()
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    gefragt = []
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: gefragt.append(1))
    from anvil.mainwindow import MainWindow
    MainWindow._ctx_enable_separators(f, [_zeile(v, "Optimierung_separator")], False)
    assert gefragt == []
    assert "Opt 1" not in _aktiv(profiles, "Leicht")
    assert sm.load_shared(profiles).separators == {"Optimierung_separator": ["Leicht"]}


def test_nein_im_zielprofil_laesst_andere_trenner_ausgehen(qt_widgets, profiles, monkeypatch):
    """Optimierung (geteilt) und Allgemein (eigener) markiert, „Nein“: der
    geteilte Trenner bleibt, Allgemein geht aus."""
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    from anvil.core.mod_list_io import write_active_mods
    write_active_mods(profiles / "Leicht", read_active_mods(profiles / "Leicht") | {"Mod A", "Mod B"})
    for e in f._current_mod_entries:
        e.enabled = e.name in read_active_mods(profiles / "Leicht")
    f._refresh_shared_view()
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.No)
    MainWindow._ctx_enable_separators(
        f, [_zeile(v, "Allgemein_separator"), _zeile(v, "Optimierung_separator")], False)
    assert _aktiv(profiles, "Leicht") == {"Opt 1", "Opt 2"}
    assert sm.load_shared(profiles).separators == {"Optimierung_separator": ["Leicht"]}


def test_nein_nimmt_unter_anderem_trenner_gezogene_mod_heraus(qt_widgets, profiles,
                                                              monkeypatch):
    """Opt 2 ist in Leicht unter Grafik gezogen; Grafik + Optimierung markiert,
    „Nein“: Opt 2 geht mit Grafik einzeln heraus."""
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    from anvil.core.mod_list_io import write_profile_modlist
    leicht = ["Allgemein_separator", "Mod A", "Mod B", "Grafik_separator", "Gfx",
              "Opt 2", "Optimierung_separator", "Opt 1"]
    write_profile_modlist(profiles / "Leicht", leicht, profiles)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    f._current_mod_entries.sort(key=lambda e: leicht.index(e.name))
    f._refresh_shared_view()
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.No)
    MainWindow._ctx_enable_separators(
        f, [_zeile(v, "Grafik_separator"), _zeile(v, "Optimierung_separator")], False)
    assert _aktiv(profiles, "Leicht") == {"Opt 1"}
    data = sm.load_shared(profiles)
    assert data.exceptions == {"Opt 2": ["Leicht"]}
    assert data.separators == {"Optimierung_separator": ["Leicht"]}


def test_rueckfrage_bei_mehreren_trennern_in_mehrzahl(qt_widgets, profiles, monkeypatch):
    from anvil.mainwindow import MainWindow
    from PySide6.QtWidgets import QMessageBox
    from anvil.core.translator import tr
    _teilen(profiles, Optimierung_separator=["Leicht"], Grafik_separator=["Leicht"])
    f, v = _zielfenster(qt_widgets, profiles, monkeypatch)
    f.statusBar = lambda: type("S", (), {"showMessage": lambda *a: None})()
    gefragt = []
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: gefragt.append(a[2]) or QMessageBox.StandardButton.No)
    MainWindow._ctx_enable_separators(
        f, [_zeile(v, "Optimierung_separator"), _zeile(v, "Grafik_separator")], False)
    assert len(gefragt) == 1
    assert gefragt[0] == tr("dialog.take_out_separators_message",
                            names="„Optimierung“, „Grafik“", count=3, profiles="„Leicht“")
