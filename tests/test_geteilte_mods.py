"""Mods aus Default in anderen Profilen einschalten."""

import json
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from anvil.core import shared_mods as sm
from anvil.core.mod_entry import ModEntry
from anvil.core.mod_list_io import (
    merge_hidden_order, read_active_mods, read_global_modlist,
    read_profile_modlist, remove_mod_globally, rename_mod_globally,
    write_active_mods, write_global_modlist, write_profile_modlist,
)

ORDER = [
    "Allgemein_separator", "Mod A", "Mod B",
    "Optimierung_separator", "Opt 1", "Opt 2",
    "Grafik_separator", "Gfx",
]


@pytest.fixture
def qt_widgets():
    """Nur das Noetigste: Widgets am Testende wegraeumen."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    widgets = []

    class _Bot:
        def addWidget(self, w):
            widgets.append(w)

    yield _Bot()
    for w in widgets:
        w.deleteLater()


@pytest.fixture
def profiles(tmp_path):
    d = tmp_path / ".profiles"
    for name in ("Default", "Leicht", "Schwer"):
        (d / name).mkdir(parents=True)
    write_global_modlist(d, ORDER)
    return d


def _teilen(profiles, **ziele):
    data = sm.load_shared(profiles)
    for name, profile in ziele.items():
        data.set_targets(name.replace("__", " "), profile)
    assert sm.save_shared(profiles, data)
    return data


# ── Was ist geteilt? ─────────────────────────────────────────────────

def test_trenner_teilt_alle_mods_darunter():
    data = sm.SharedMods(separators={"Optimierung_separator": ["Leicht"]})
    assert sm.shared_names(data, "Leicht", ORDER) == [
        "Optimierung_separator", "Opt 1", "Opt 2"]


def test_trenner_nimmt_spaetere_mods_mit():
    data = sm.SharedMods(separators={"Optimierung_separator": ["Leicht"]})
    neu = ORDER[:6] + ["Opt 3"] + ORDER[6:]
    assert "Opt 3" in sm.shared_names(data, "Leicht", neu)


def test_einzelne_mod_ohne_ihren_trenner():
    data = sm.SharedMods(mods={"Mod B": ["Schwer"]})
    assert sm.shared_names(data, "Schwer", ORDER) == ["Mod B"]
    assert sm.shared_names(data, "Leicht", ORDER) == []


def test_im_default_ist_nichts_geteilt():
    data = sm.SharedMods(mods={"Mod B": ["Default"]},
                         separators={"Grafik_separator": ["Default"]})
    assert sm.shared_names(data, "Default", ORDER) == []


def test_default_kann_kein_ziel_sein():
    data = sm.SharedMods()
    data.set_targets("Mod A", ["Default", "Leicht"])
    assert data.mods == {"Mod A": ["Leicht"]}


def test_trenner_von_mod():
    assert sm.separator_of("Opt 2", ORDER) == "Optimierung_separator"
    assert sm.separator_of("Mod A", ORDER) == "Allgemein_separator"
    assert sm.separator_of("fehlt", ORDER) == ""


# ── Datei ────────────────────────────────────────────────────────────

def test_ohne_teilen_entsteht_keine_datei(profiles):
    assert sm.save_shared(profiles, sm.SharedMods())
    assert not (profiles / "Default" / sm.SHARED_FILE).exists()


def test_kaputte_datei_bricht_nichts(profiles):
    (profiles / "Default" / sm.SHARED_FILE).write_text("{kaputt")
    assert sm.load_shared(profiles).is_empty()


def test_falsche_inhalte_werden_verworfen(profiles):
    (profiles / "Default" / sm.SHARED_FILE).write_text(json.dumps(
        {"mods": {"Mod A": "Leicht", "Mod B": ["Leicht", 3]}, "separators": []}))
    data = sm.load_shared(profiles)
    assert data.mods == {"Mod B": ["Leicht"]}
    assert data.separators == {}


# ── Abgleich mit active_mods.json ────────────────────────────────────

def test_teilen_schaltet_im_zielprofil_ein(profiles):
    _teilen(profiles, Optimierung_separator=["Leicht"])
    assert sm.sync_profiles(profiles, ORDER) == {"Leicht"}
    assert read_active_mods(profiles / "Leicht") == {"Opt 1", "Opt 2"}
    assert read_active_mods(profiles / "Schwer") == set()
    assert read_active_mods(profiles / "Default") == set()


def test_eigene_mods_im_zielprofil_bleiben(profiles):
    write_active_mods(profiles / "Leicht", {"Gfx"})
    _teilen(profiles, Mod__A=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    assert read_active_mods(profiles / "Leicht") == {"Gfx", "Mod A"}


def test_aufheben_schaltet_wieder_aus(profiles):
    write_active_mods(profiles / "Leicht", {"Gfx"})
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    _teilen(profiles, Optimierung_separator=[])
    assert sm.sync_profiles(profiles, ORDER) == {"Leicht"}
    assert read_active_mods(profiles / "Leicht") == {"Gfx"}
    assert sm.load_shared(profiles).is_empty()


def test_aus_dem_trenner_gezogen_wird_ausgeschaltet(profiles):
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    # In Default wird Opt 2 unter Grafik gezogen
    neu = ["Allgemein_separator", "Mod A", "Mod B",
           "Optimierung_separator", "Opt 1",
           "Grafik_separator", "Opt 2", "Gfx"]
    sm.sync_profiles(profiles, neu)
    assert read_active_mods(profiles / "Leicht") == {"Opt 1"}


def test_zweiter_abgleich_aendert_nichts(profiles):
    _teilen(profiles, Optimierung_separator=["Leicht", "Schwer"])
    sm.sync_profiles(profiles, ORDER)
    assert sm.sync_profiles(profiles, ORDER) == set()


def test_leere_reihenfolge_loescht_nichts(profiles):
    """Fehlt die modlist.txt einmal, darf die Einstellung nicht verschwinden."""
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    assert sm.sync_profiles(profiles, []) == set()
    assert read_active_mods(profiles / "Leicht") == {"Opt 1", "Opt 2"}
    assert sm.load_shared(profiles).separators == {
        "Optimierung_separator": ["Leicht"]}


def test_fehlender_mod_ordner_loescht_die_einstellung_nicht(profiles):
    _teilen(profiles, Mod__A=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    sm.sync_profiles(profiles, [n for n in ORDER if n != "Mod A"])
    assert sm.load_shared(profiles).mods == {"Mod A": ["Leicht"]}
    # Ist der Ordner wieder da, ist die Mod wieder an
    sm.sync_profiles(profiles, ORDER)
    assert "Mod A" in read_active_mods(profiles / "Leicht")


# ── Umbenennen und Loeschen ──────────────────────────────────────────

def test_mod_umbenennen_zieht_mit(profiles):
    _teilen(profiles, Mod__A=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    rename_mod_globally(profiles, "Mod A", "Mod Neu")
    data = sm.load_shared(profiles)
    assert data.mods == {"Mod Neu": ["Leicht"]}
    assert data.applied == {"Leicht": ["Mod Neu"]}


def test_trenner_umbenennen_zieht_mit(profiles):
    _teilen(profiles, Optimierung_separator=["Leicht"])
    rename_mod_globally(profiles, "Optimierung_separator", "Tuning_separator")
    assert sm.load_shared(profiles).separators == {"Tuning_separator": ["Leicht"]}


def test_mod_loeschen_raeumt_auf(profiles):
    _teilen(profiles, Mod__A=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    remove_mod_globally(profiles, "Mod A")
    assert sm.load_shared(profiles).is_empty()


def test_profil_umbenennen_zieht_mit(profiles):
    _teilen(profiles, Optimierung_separator=["Leicht", "Schwer"])
    sm.sync_profiles(profiles, ORDER)
    sm.rename_profile(profiles, "Leicht", "Sanft")
    data = sm.load_shared(profiles)
    assert data.separators == {"Optimierung_separator": ["Sanft", "Schwer"]}
    assert "Sanft" in data.applied and "Leicht" not in data.applied


def test_profil_loeschen_raeumt_auf(profiles):
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    sm.remove_profile(profiles, "Leicht")
    assert sm.load_shared(profiles).is_empty()


# ── Reihenfolge in einem Zielprofil ──────────────────────────────────

def test_ohne_anker_bleibt_alles_beim_alten():
    """Presets haengen weiter an ihrem Vorgaenger."""
    alt = ["A_separator", "M1", "P1", "M2"]
    assert merge_hidden_order(["A_separator", "M2", "M1"], alt, {"P1"}) == [
        "A_separator", "M2", "M1", "P1"]


# ── Sicherung ────────────────────────────────────────────────────────

def test_sicherung_nimmt_die_liste_mit(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip
    _teilen(profiles, Optimierung_separator=["Leicht"])
    mods = tmp_path / ".mods"
    mods.mkdir()
    ziel = tmp_path / "sicherung.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)
    with zipfile.ZipFile(ziel) as zf:
        assert "profiles/Default/shared_mods.json" in zf.namelist()


def test_dialog_liefert_auswahl(qt_widgets):
    from anvil.dialogs.share_profiles_dialog import ShareProfilesDialog
    dlg = ShareProfilesDialog(
        None, "Titel", ["Leicht", "Schwer", "Test"],
        {"Leicht": Qt.CheckState.Checked,
         "Schwer": Qt.CheckState.PartiallyChecked},
        gesperrt={"Test"})
    qt_widgets.addWidget(dlg)
    assert dlg.styleSheet() == ""
    assert dlg.auswahl() == {"Leicht": Qt.CheckState.Checked,
                             "Schwer": Qt.CheckState.PartiallyChecked}
    dlg._liste.topLevelItem(0).setCheckState(0, Qt.CheckState.Unchecked)
    assert dlg.auswahl()["Leicht"] == Qt.CheckState.Unchecked
    # Halb: steht als „aus“ mit Zusatz; einmal angefasst gilt der Schalter
    from anvil.core.translator import tr
    assert dlg._liste.topLevelItem(1).text(1) == tr("dialog.share_partly", name="Schwer")
    dlg._liste.topLevelItem(1).setCheckState(0, Qt.CheckState.Checked)
    assert dlg.auswahl()["Schwer"] == Qt.CheckState.Checked
    assert dlg._liste.topLevelItem(1).text(1) == "Schwer"
    # Gesperrt bleibt an
    dlg._liste.topLevelItem(2).setCheckState(0, Qt.CheckState.Unchecked)
    assert dlg._liste.topLevelItem(2).checkState(0) == Qt.CheckState.Checked


def test_dialog_nutzt_den_schalter_der_mod_liste(qt_widgets):
    from anvil.dialogs.share_profiles_dialog import ShareProfilesDialog
    from anvil.widgets.mod_list import CheckboxDelegate
    dlg = ShareProfilesDialog(None, "Titel", ["Leicht"], {})
    qt_widgets.addWidget(dlg)
    assert isinstance(dlg._liste.itemDelegateForColumn(0), CheckboxDelegate)
    # Die aktuelle Zeile ist zu sehen -- sonst weiss man nicht, was die Leertaste schaltet
    assert dlg._liste.allColumnsShowFocus()
    # Sonst zeichnet der Schalter ein Trenner-Dreieck statt des Schalters
    from anvil.models.mod_list_model import ROLE_IS_SEPARATOR
    assert not dlg._liste.model().index(0, 0).data(ROLE_IS_SEPARATOR)


# ── Hauptfenster: Aufteilen der Liste ────────────────────────────────

class _Fenster:
    """Uebernimmt die echten Methoden, ohne das Hauptfenster zu bauen."""

    from anvil.mainwindow import MainWindow as _MW
    _shared_available = _MW._shared_available
    _shared_profile = _MW._shared_profile
    _in_default_profile = _MW._in_default_profile
    _shared_order = _MW._shared_order
    _sync_shared_mods = _MW._sync_shared_mods
    _after_own_toggle = _MW._after_own_toggle
    _split_shared = _MW._split_shared
    _wardrobe_auto = lambda self: None   # noqa: E731 -- Kleiderschrank hat eigene Tests
    _wardrobe_new_later = lambda self: None   # noqa: E731
    _wardrobe_after_toggle = lambda self, names, enabled=None: None   # noqa: E731
    _crash_overlap_after_toggle = lambda self, names: None   # noqa: E731 -- Crash-Helper hat eigene Tests
    _body_family_blocked = lambda self, names, profil="", only_on=False: []   # noqa: E731
    _body_shared_wins = lambda self, profil: False   # noqa: E731
    _default_order = _MW._default_order
    _follow_order_on_disk = _MW._follow_order_on_disk
    _store_new_folders = _MW._store_new_folders
    _mark_shared_rows = _MW._mark_shared_rows
    _mark_also_rows = _MW._mark_also_rows
    _multi_profile_on = _MW._multi_profile_on
    _toggle_shared_row = _MW._toggle_shared_row
    _take_out_here = _MW._take_out_here
    _take_out_backup = _MW._take_out_backup
    _shared_separators_here = _MW._shared_separators_here
    _confirm_take_out_separators = _MW._confirm_take_out_separators
    _write_current_modlist = _MW._write_current_modlist
    _share_targets = _MW._share_targets
    _can_share = _MW._can_share
    _share_entries = _MW._share_entries
    _refresh_profile_counts = _MW._refresh_profile_counts
    _sync_all_profiles = _MW._sync_all_profiles
    _shared_exclude = _MW._shared_exclude
    _enforce_owners = _MW._enforce_owners
    _split_owned = _MW._split_owned
    _adopt_new_mods = _MW._adopt_new_mods
    _separation_on = _MW._separation_on
    _owner_order = _MW._owner_order
    _owner_keep = _MW._owner_keep
    _align_coupled = _MW._align_coupled
    _follow_shared_order = _MW._follow_shared_order
    _coupled_profile = _MW._coupled_profile
    _stored_coupling = _MW._stored_coupling
    _coupling_data = _MW._coupling_data
    _profile_states = _MW._profile_states
    # Übersetzungen folgen ihrer Haupt-Mod: eigene Tests in test_uebersetzung_folgt
    _translation_pairs = lambda self: {}   # noqa: E731
    _with_translations = _MW._with_translations
    _translations_share_like_main = lambda self: False   # noqa: E731
    _share_entries_by_name = _MW._share_entries_by_name
    _translations_follow_all = lambda self, vorher=None: {}   # noqa: E731
    _translations_follow_here = lambda self: set()   # noqa: E731
    _translation_needs_main = lambda self, name: False   # noqa: E731
    _translations_need_main = lambda self, names, also_on=(): []   # noqa: E731
    del _MW

    def __init__(self, view, profiles, profil, eintraege):
        self._mod_list_view = view
        self._current_instance_path = profiles.parent
        self._current_profile_path = profiles / profil
        self._bg3_installer = None
        self._current_mod_entries = eintraege
        self._profiles = profiles
        self._profile_bar = None
        self.getrennt = False
        self.kopplung = ""
        fenster = self

        class _IM:
            def current_instance(self):
                return "Spiel"

            def load_instance(self, _n):
                return {"separate_profiles": "true" if fenster.getrennt else "false",
                        "default_coupling": fenster.kopplung}

        self.instance_manager = _IM()

    def _get_profile_list(self):
        return ["Default", "Leicht", "Schwer"]

    def _entry_for_row(self, row):
        return self._current_mod_entries[row]


def _eintraege():
    return [ModEntry(name=n, is_separator=n.endswith("_separator"),
                     display_name=n.removesuffix("_separator"))
            for n in ORDER]


def test_zielprofil_zeigt_geteiltes_an_seinem_platz(qt_widgets, profiles):
    """Im Zielprofil steht Geteiltes in der Liste -- neu geteilt ganz unten."""
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    f = _Fenster(v, profiles, "Leicht", eintraege)

    rest = f._split_shared(list(eintraege))
    unten = ["Allgemein_separator", "Mod A", "Mod B", "Grafik_separator", "Gfx",
             "Optimierung_separator", "Opt 1", "Opt 2"]
    assert [e.name for e in rest] == unten
    assert [e.name for e in f._current_mod_entries] == unten
    assert read_profile_modlist(profiles / "Leicht") == unten
    # Default und die gemeinsame Liste bleiben, wie sie sind
    assert read_profile_modlist(profiles / "Default") == ORDER
    assert read_global_modlist(profiles) == ORDER
    assert f._shared_namen == {"Optimierung_separator", "Opt 1", "Opt 2"}
    assert f._shared_forced == {"Opt 1", "Opt 2"}
    # Gleich eingeschaltet, nicht erst nach einem Neustart
    an = {e.name for e in eintraege if e.enabled}
    assert an == {"Opt 1", "Opt 2"}


def test_default_zeigt_alles_in_der_liste(qt_widgets, profiles):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    f = _Fenster(v, profiles, "Default", eintraege)
    assert [e.name for e in f._split_shared(list(eintraege))] == ORDER
    assert f._shared_namen == set()


def test_menuepunkt_nur_im_default(qt_widgets, profiles):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    eintraege = _eintraege()
    assert _Fenster(v, profiles, "Default", eintraege)._can_share([1])
    assert not _Fenster(v, profiles, "Leicht", eintraege)._can_share([1])


def test_menuepunkt_fehlt_mit_haupt_profil(qt_widgets, profiles):
    """Mit Haupt-Profil schaltet man Profile an der Karte (Marc 20.12.)."""
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    f = _Fenster(v, profiles, "Default", _eintraege())
    assert f._can_share([1])
    f._main_on = lambda: True
    assert not f._can_share([1])


def test_menuepunkt_fehlt_bei_bg3(qt_widgets, profiles):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    f = _Fenster(v, profiles, "Default", _eintraege())
    f._bg3_installer = object()
    assert not f._can_share([1])


def test_ausschalten_im_zielprofil_wirkt_nicht(qt_widgets, profiles):
    """Alle Mods aus (z. B. über das Menü) – geteilte bleiben an."""
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    f = _Fenster(v, profiles, "Leicht", eintraege)
    f._split_shared(list(eintraege))
    for e in eintraege:
        e.enabled = False
    f._write_current_modlist()
    assert read_active_mods(profiles / "Leicht") == {"Opt 1", "Opt 2"}


# ── Echtes Hauptfenster ──────────────────────────────────────────────

def test_ablauf_im_echten_hauptfenster(hauptfenster_prozess):
    """Teilen in Default, Wechsel nach Leicht und zurueck, mit echtem Fenster."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import (
            write_global_modlist, read_active_mods, read_profile_modlist)
        import anvil.dialogs.share_profiles_dialog as dlg_mod
        import anvil._mainwindow.shared as geteilt_mod

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Leicht"):
            (profiles / p).mkdir(parents=True)
        order = ["Allgemein_separator", "Mod A", "Optimierung_separator",
                 "Opt 1", "Opt 2", "Grafik_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
        # Default ist der Hauptschalter: was geteilt wird, ist dort an
        from anvil.core.mod_list_io import write_active_mods
        write_active_mods(profiles / "Default", {"Mod A", "Opt 1", "Opt 2", "Gfx"})
        (profiles / "profiles_order.json").write_text('["Default", "Leicht"]')

        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        model = fenster._mod_list_view.source_model()
        ergebnis["default_zeilen"] = len(model._rows)

        # Rechtsklick auf den Trenner Optimierung, Haken bei Leicht
        zeile = next(i for i, r in enumerate(model._rows)
                     if r.folder_name == "Optimierung_separator")
        ergebnis["kann_teilen"] = fenster._can_share([zeile])

        class _Dlg:
            def __init__(self, parent, titel, ziele, zustand, gesperrt, **_k):
                ergebnis["ziele"] = ziele
            def exec(self):
                return 1
            def auswahl(self):
                return {"Leicht": Qt.CheckState.Checked}
        dlg_mod.ShareProfilesDialog = _Dlg
        fenster._ctx_share_to_profiles([zeile])
        ergebnis["leicht_aktiv"] = sorted(read_active_mods(profiles / "Leicht"))

        fenster._on_profile_changed("Leicht")
        ergebnis["leicht_zeilen"] = [r.folder_name for r in model._rows]
        ergebnis["leicht_geteilt"] = [r.folder_name for r in model._rows if r.is_shared]
        ergebnis["menue_in_leicht"] = fenster._can_share([0])

        opt = next(i for i, r in enumerate(model._rows) if r.folder_name == "Opt 1")
        ergebnis["grau"] = model.data(model.index(opt, 1),
                                      Qt.ItemDataRole.BackgroundRole) is not None
        ergebnis["hinweis"] = model.data(model.index(opt, 1),
                                         Qt.ItemDataRole.ToolTipRole)
        # Ausschalten in Leicht nimmt sie nur dort heraus
        meldungen = []
        geteilt_mod.Toast = lambda _p, text, **_k: meldungen.append(text)
        fenster._wardrobe_backup = lambda: ""
        model.setData(model.index(opt, 0), Qt.CheckState.Unchecked.value,
                      Qt.ItemDataRole.CheckStateRole)
        ergebnis["meldung"] = meldungen == [tr("toast.shared_taken_out", name="Opt 1")]
        ergebnis["leicht_aktiv_danach"] = sorted(read_active_mods(profiles / "Leicht"))
        ergebnis["leicht_zeilen_danach"] = [r.folder_name for r in model._rows]

        fenster._on_profile_changed("Default")
        ergebnis["zurueck_zeilen"] = [r.folder_name for r in model._rows]
        ergebnis["default_geteilt"] = [r.folder_name for r in model._rows if r.is_shared]
        ergebnis["default_liste"] = read_profile_modlist(profiles / "Default")
    """)
    from anvil.core.translator import tr
    order = ["Allgemein_separator", "Mod A", "Optimierung_separator",
             "Opt 1", "Opt 2", "Grafik_separator", "Gfx"]
    assert ergebnis["default_zeilen"] == 7
    assert ergebnis["kann_teilen"]
    assert ergebnis["ziele"] == ["Leicht"]
    assert ergebnis["leicht_aktiv"] == ["Opt 1", "Opt 2"]
    # In Leicht an seinem Platz -- neu geteilt ganz unten
    assert ergebnis["leicht_zeilen"] == ["Allgemein_separator", "Mod A",
                                         "Grafik_separator", "Gfx",
                                         "Optimierung_separator", "Opt 1", "Opt 2"]
    assert ergebnis["leicht_geteilt"] == ["Optimierung_separator", "Opt 1", "Opt 2"]
    assert not ergebnis["menue_in_leicht"]
    assert ergebnis["meldung"]
    assert ergebnis["leicht_aktiv_danach"] == ["Opt 2"]
    # Getrennte Profile aus: sie steht noch da, aber aus
    assert "Opt 1" in ergebnis["leicht_zeilen_danach"]
    assert ergebnis["grau"]
    assert ergebnis["hinweis"] == tr("tooltip.shared_from_default")
    assert ergebnis["zurueck_zeilen"] == order
    assert ergebnis["default_geteilt"] == []
    assert ergebnis["default_liste"] == order


# ── Einfuegen, Umsortieren, Frameworks, Gruppen ──────────────────────

def test_einfuegen_vor_den_unsichtbaren_block():
    """Drop auf den zugeklappten Trenner Allgemein: Ziel ist die Zeile
    nach dessen Kindern, also Grafik. Davor liegt der geteilte Block."""
    block = {"Optimierung_separator", "Opt 1", "Opt 2"}
    pos = sm.before_block(ORDER, ORDER.index("Grafik_separator"), block)
    neu = ORDER[:pos] + ["NEU"] + ORDER[pos:]
    assert sm.separator_of("NEU", neu) == "Allgemein_separator"
    data = sm.SharedMods(separators={"Optimierung_separator": ["Leicht"]})
    assert "NEU" not in sm.shared_names(data, "Leicht", neu)


def test_einfuegen_am_ende_vor_geteiltem_schlussblock():
    order = ["A_separator", "M1", "Opt_separator", "O1"]
    pos = sm.before_block(order, len(order), {"Opt_separator", "O1"})
    assert pos == 2


def test_einfuegen_ohne_block_bleibt():
    assert sm.before_block(ORDER, 3, set()) == 3


def test_trenner_wird_beim_umbenennen_zur_mod(profiles):
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.rename_mod(profiles, "Optimierung_separator", "Optimierung")
    data = sm.load_shared(profiles)
    assert data.separators == {}
    assert data.mods == {"Optimierung": ["Leicht"]}


def test_sicherung_spielt_die_liste_zurueck(tmp_path, profiles):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    _teilen(profiles, Optimierung_separator=["Leicht"])
    mods = tmp_path / ".mods"
    for n in ORDER:
        (mods / n).mkdir(parents=True)
    ziel = tmp_path / "sicherung.zip"
    create_backup_zip(ziel, tmp_path, profiles, mods)
    (profiles / "Default" / sm.SHARED_FILE).unlink()
    restore_backup_zip(ziel, tmp_path, profiles, mods)
    assert sm.load_shared(profiles).separators == {
        "Optimierung_separator": ["Leicht"]}


def test_frameworks_werden_nie_geteilt(qt_widgets, profiles):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    fw = next(e for e in eintraege if e.name == "Opt 2")
    fw.is_direct_install = True
    f = _Fenster(v, profiles, "Leicht", eintraege)
    # Gesperrt: steht nicht in der Liste, sondern im Frameworks-Bereich
    f._split_shared([e for e in eintraege if e is not fw])
    assert "Opt 2" not in f._shared_namen
    assert "Opt 1" in f._shared_namen
    assert "Opt 2" not in read_active_mods(profiles / "Leicht")
    zeile = eintraege.index(fw)
    assert not _Fenster(v, profiles, "Default", eintraege)._can_share([zeile])


def test_aufraeumen_haelt_geteiltes_nicht_fuer_fremd(qt_widgets, profiles):
    from anvil.mainwindow import MainWindow
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    f = _Fenster(v, profiles, "Leicht", eintraege)
    f._split_shared(list(eintraege))
    f._preset_namen = set()
    f._stray_presets_of = {}
    f._sammler_kinder = lambda order, sep: MainWindow._sammler_kinder(f, order, sep)
    assert MainWindow._tidy_kandidaten(f, ORDER, "Optimierung_separator") == []


def test_gruppe_ohne_kopf_bleibt_offen(qt_widgets, tmp_path):
    from anvil.core.mod_groups import GroupManager
    from anvil.models.mod_list_model import mod_entry_to_row
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    gm = GroupManager()
    gm.load(tmp_path)
    gm.create_group("G", ["Gfx", "Gfx2"])
    gm.set_collapsed("G", True)
    v.set_group_manager(gm)
    # Gfx (Kopf) ist aus Default geteilt und fehlt in der Liste
    sichtbar = [ModEntry(name="Grafik_separator", is_separator=True),
                ModEntry(name="Gfx2")]
    v.source_model().set_mods([mod_entry_to_row(e, {}, gm) for e in sichtbar])
    v._proxy_model.set_mod_entries(sichtbar)
    v._tree._apply_separator_filter()
    assert v._proxy_model.rowCount() == 2


def test_mehrfachauswahl_zeigt_profile_ueber_den_trenner(qt_widgets, profiles,
                                                        monkeypatch):
    from anvil.widgets.mod_list import ModListView
    import anvil.dialogs.share_profiles_dialog as dlg_mod
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    f = _Fenster(v, profiles, "Default", eintraege)
    gesehen = {}

    class _Dlg:
        def __init__(self, parent, titel, ziele, zustand, gesperrt, via=None):
            gesehen.update(zustand=zustand, gesperrt=gesperrt, via=via)

        def exec(self):
            return 0

    monkeypatch.setattr(dlg_mod, "ShareProfilesDialog", _Dlg)
    monkeypatch.setattr("anvil._mainwindow.shared._center_on_parent", lambda d: None)
    from anvil.mainwindow import MainWindow
    f._ctx_share_to_profiles = lambda rows: MainWindow._ctx_share_to_profiles(f, rows)
    f._ctx_share_to_profiles([ORDER.index("Opt 1"), ORDER.index("Opt 2")])
    # Über den Trenner: angezeigt und an, aber abwählbar
    assert not gesehen["gesperrt"]
    assert gesehen["via"] == {"Leicht"}
    assert gesehen["zustand"] == {"Leicht": Qt.CheckState.Checked,
                                  "Schwer": Qt.CheckState.Unchecked}


def test_umbenennen_und_neues_profil_im_echten_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import write_global_modlist, read_active_mods
        import anvil._mainwindow.mod_actions as ma

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Leicht"):
            (profiles / p).mkdir(parents=True)
        order = ["Optimierung_separator", "Opt 1", "Grafik_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
        data = sm.SharedMods(separators={"Optimierung_separator": ["Leicht"],
                                         "Grafik_separator": ["Alt"]})
        sm.save_shared(profiles, data)

        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()

        # Trenner ueber das Menue umbenennen: angeboten wird "Optimierung"
        ma.get_text_input = lambda *a, **k: ("Tuning", True)
        fenster._rename_mod_folder("Optimierung_separator", "Optimierung")
        ergebnis["ordner"] = sorted(p.name for p in (inst / ".mods").iterdir())
        ergebnis["geteilt"] = sm.load_shared(profiles).separators
        ergebnis["leicht"] = sorted(read_active_mods(profiles / "Leicht"))
        eintrag = next(e for e in fenster._current_mod_entries
                       if e.name == "Tuning_separator")
        ergebnis["anzeige"] = eintrag.display_name

        # Ein Profil namens "Alt" stand noch als Ziel in der Liste
        fenster._on_profile_created("Alt")
        ergebnis["alt_aktiv"] = sorted(read_active_mods(profiles / "Alt"))
        ergebnis["geteilt_danach"] = sm.load_shared(profiles).separators

        # Umbenennen auf einen alten Zielnamen erbt nichts
        data = sm.load_shared(profiles)
        data.set_targets("Grafik_separator", ["Sanft"])
        sm.save_shared(profiles, data)
        fenster._on_profile_renamed("Alt", "Sanft")
        ergebnis["nach_umbenennen"] = sm.load_shared(profiles).separators
        ergebnis["sanft_aktiv"] = sorted(read_active_mods(profiles / "Sanft"))
    """)
    assert "Tuning_separator" in ergebnis["ordner"]
    assert ergebnis["geteilt"]["Tuning_separator"] == ["Leicht"]
    assert ergebnis["leicht"] == ["Opt 1"]
    assert ergebnis["anzeige"] == "Tuning"
    assert "Gfx" not in ergebnis["alt_aktiv"]
    assert "Grafik_separator" not in ergebnis["geteilt_danach"]
    assert "Grafik_separator" not in ergebnis["nach_umbenennen"]
    assert "Gfx" not in ergebnis["sanft_aktiv"]


# ── Frameworks im Block, Mehrfachauswahl, Hinweise ───────────────────

def test_mehrfachauswahl_legt_keine_doppelten_eintraege_an(qt_widgets, profiles,
                                                           monkeypatch):
    from anvil.mainwindow import MainWindow
    from anvil.widgets.mod_list import ModListView
    import anvil.dialogs.share_profiles_dialog as dlg_mod
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    f = _Fenster(v, profiles, "Default", eintraege)
    f._log_panel = type("L", (), {"add_log": lambda *a: None})()

    class _Dlg:
        def __init__(self, *a, **_k):
            pass

        def exec(self):
            return 1

        def auswahl(self):
            return {"Leicht": Qt.CheckState.Checked}

    monkeypatch.setattr(dlg_mod, "ShareProfilesDialog", _Dlg)
    monkeypatch.setattr("anvil._mainwindow.shared._center_on_parent", lambda d: None)
    MainWindow._ctx_share_to_profiles(f, [ORDER.index("Mod A"), ORDER.index("Opt 1")])
    assert sm.load_shared(profiles).mods == {"Mod A": ["Leicht"]}


def test_profil_umbenennen_erbt_keine_alten_ziele(profiles):
    _teilen(profiles, Grafik_separator=["Alt"], Optimierung_separator=["Leicht"])
    sm.remove_profile(profiles, "Alt")
    sm.rename_profile(profiles, "Leicht", "Alt")
    assert sm.load_shared(profiles).separators == {"Optimierung_separator": ["Alt"]}


def test_installieren_und_umsortieren_im_zielprofil(hauptfenster_prozess):
    """Beides aendert nur die Reihenfolge des Zielprofils."""
    ergebnis = hauptfenster_prozess("""
        import zipfile
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import write_global_modlist, read_profile_modlist
        import anvil._mainwindow.install as inst_mod

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Leicht"):
            (profiles / p).mkdir(parents=True)
        order = ["Allgemein_separator", "Mod A", "Optimierung_separator",
                 "Opt 1", "Grafik_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
        sm.save_shared(profiles, sm.SharedMods(
            separators={"Optimierung_separator": ["Leicht"]}))

        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        fenster._on_profile_changed("Leicht")
        model = fenster._mod_list_view.source_model()
        ergebnis["zeilen"] = [r.folder_name for r in model._rows]

        # Gfx ans Ende von Allgemein ziehen (vor Grafik)
        assert model._move_single_row(3, 2)
        fenster._on_mods_reordered()
        ergebnis["leicht"] = read_profile_modlist(profiles / "Leicht")
        ergebnis["default"] = read_profile_modlist(profiles / "Default")

        # Archiv auf die Zeile von Grafik fallen lassen
        inst_mod.QuickInstallDialog.exec = lambda self: 1
        z = Path.home() / "Neu.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("Neu/data/neu.txt", "x")
        ziel = next(i for i, r in enumerate(model._rows)
                    if r.folder_name == "Grafik_separator")
        fenster._install_archives([z], insert_at=ziel)
        neu = read_profile_modlist(profiles / "Leicht")
        ergebnis["neu"] = [n for n in neu if n not in order]
        ergebnis["neu_trenner"] = [sm.separator_of(n, neu) for n in ergebnis["neu"]]
        ergebnis["default_danach"] = read_profile_modlist(profiles / "Default")
    """)
    assert ergebnis["zeilen"] == ["Allgemein_separator", "Mod A",
                                  "Grafik_separator", "Gfx",
                                  "Optimierung_separator", "Opt 1"]
    assert ergebnis["leicht"] == ["Allgemein_separator", "Mod A", "Gfx",
                                  "Grafik_separator",
                                  "Optimierung_separator", "Opt 1"]
    order = ["Allgemein_separator", "Mod A", "Optimierung_separator",
             "Opt 1", "Grafik_separator", "Gfx"]
    assert ergebnis["default"] == order
    assert ergebnis["neu"], "nichts installiert"
    assert ergebnis["neu_trenner"] == ["Allgemein_separator"]
    # In Default steht die neue Mod ganz oben (aus)
    assert ergebnis["default_danach"] == ergebnis["neu"] + order


# ── Frameworks im Bereich, Trenner ersetzt Einzeleintraege ───────────

class _Dlg:
    auswahl_wert: dict = {}

    def __init__(self, *a, **k):
        pass

    def exec(self):
        return 1

    def auswahl(self):
        return dict(_Dlg.auswahl_wert)


def _teilen_per_dialog(monkeypatch, f, rows, auswahl):
    from anvil.mainwindow import MainWindow
    import anvil.dialogs.share_profiles_dialog as dlg_mod
    _Dlg.auswahl_wert = auswahl
    monkeypatch.setattr(dlg_mod, "ShareProfilesDialog", _Dlg)
    monkeypatch.setattr("anvil._mainwindow.shared._center_on_parent", lambda d: None)
    monkeypatch.setattr("anvil._mainwindow.shared.Toast", lambda *a, **k: None)
    f._log_panel = type("L", (), {"add_log": lambda *a: None})()
    MainWindow._ctx_share_to_profiles(f, rows)


def test_halber_haken_laesst_eigenen_eintrag_stehen(qt_widgets, profiles, monkeypatch):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Opt__1=["Leicht"], Optimierung_separator=["Leicht"])
    f = _Fenster(v, profiles, "Default", _eintraege())
    _teilen_per_dialog(monkeypatch, f, [ORDER.index("Mod A"), ORDER.index("Opt 1")],
                       {"Leicht": Qt.CheckState.PartiallyChecked,
                        "Schwer": Qt.CheckState.Checked})
    assert "Leicht" in sm.load_shared(profiles).mods["Opt 1"]


def test_trenner_teilen_ersetzt_eintraege_darunter(qt_widgets, profiles, monkeypatch):
    """Opt 1 erst einzeln, dann der ganze Trenner geteilt -- hebt man den
    Trenner auf, ist auch Opt 1 wieder aus."""
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Opt__1=["Leicht"])
    f = _Fenster(v, profiles, "Default", _eintraege())
    zeile = ORDER.index("Optimierung_separator")
    _teilen_per_dialog(monkeypatch, f, [zeile], {"Leicht": Qt.CheckState.Checked})
    assert "Opt 1" not in sm.load_shared(profiles).mods
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr("anvil._mainwindow.shared.QMessageBox.question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    _teilen_per_dialog(monkeypatch, f, [zeile], {"Leicht": Qt.CheckState.Unchecked})
    assert read_active_mods(profiles / "Leicht") == set()


def test_profilkarten_zeigen_neue_zahl_nach_dem_teilen(hauptfenster_prozess):
    """Im Design Cyberpunk zeigt jede Profilkarte, wie viele Mods an sind."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.mod_list_io import write_global_modlist
        from anvil.core.instance_paths import resolve_instance_paths
        import anvil.dialogs.share_profiles_dialog as dlg_mod

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Leicht"):
            (profiles / p).mkdir(parents=True)
        order = ["Optimierung_separator", "Opt 1", "Opt 2", "Grafik_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)

        fenster._current_instance_path = inst
        fenster._current_instance_paths = resolve_instance_paths(inst, {})
        fenster._current_profile_path = profiles / "Default"
        fenster._profile_bar.set_count_provider(fenster._profile_mod_count)
        fenster._profile_bar.set_profiles(["Default", "Leicht"], active="Default")
        fenster._reload_mod_list()

        def karte(name):
            return next(k for k in fenster._profile_bar._tabs if k.text() == name)

        ergebnis["vorher"] = karte("Leicht").sub_text()

        class _Dlg:
            def __init__(self, *a, **_k):
                pass
            def exec(self):
                return 1
            def auswahl(self):
                return {"Leicht": Qt.CheckState.Checked}
        dlg_mod.ShareProfilesDialog = _Dlg
        zeile = next(i for i, r in enumerate(fenster._mod_list_view.source_model()._rows)
                     if r.folder_name == "Optimierung_separator")
        fenster._ctx_share_to_profiles([zeile])
        ergebnis["nachher"] = karte("Leicht").sub_text()
        ergebnis["erwartet"] = tr("profile.mods_on", count=2)
    """, design="Anvil Cyberpunk")
    assert ergebnis["vorher"] != ergebnis["erwartet"]
    assert ergebnis["nachher"] == ergebnis["erwartet"]


def test_profilkarten_nach_umsortieren_in_default(hauptfenster_prozess):
    """Eine in Default unter den geteilten Trenner gezogene Mod zaehlt
    sofort auf der Karte des Zielprofils mit."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import write_global_modlist
        from anvil.core.instance_paths import resolve_instance_paths

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Leicht"):
            (profiles / p).mkdir(parents=True)
        order = ["Optimierung_separator", "Opt 1", "Grafik_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
        from anvil.core.mod_list_io import write_active_mods
        write_active_mods(profiles / "Default", {"Opt 1", "Gfx"})
        sm.save_shared(profiles, sm.SharedMods(
            separators={"Optimierung_separator": ["Leicht"]}))

        fenster._current_instance_path = inst
        fenster._current_instance_paths = resolve_instance_paths(inst, {})
        fenster._current_profile_path = profiles / "Default"
        fenster._profile_bar.set_count_provider(fenster._profile_mod_count)
        fenster._profile_bar.set_profiles(["Default", "Leicht"], active="Default")
        fenster._reload_mod_list()
        karte = next(k for k in fenster._profile_bar._tabs if k.text() == "Leicht")
        ergebnis["vorher"] = karte.sub_text()

        model = fenster._mod_list_view.source_model()
        assert model._move_single_row(3, 2)
        fenster._on_mods_reordered()
        ergebnis["nachher"] = karte.sub_text()
        ergebnis["eins"] = tr("profile.one_mod_on")
        ergebnis["zwei"] = tr("profile.mods_on", count=2)
    """, design="Anvil Cyberpunk")
    assert ergebnis["vorher"] == ergebnis["eins"]
    assert ergebnis["nachher"] == ergebnis["zwei"]


def test_profilkarten_nach_profilwechsel(hauptfenster_prozess):
    """Wechsel zwischen zwei Zielprofilen mit gleicher Teilung: der Abgleich
    beim Wechsel traegt das Geteilte ein, bevor die Liste neu gelesen wird."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import (
            write_global_modlist, write_active_mods, read_active_mods)
        from anvil.core.instance_paths import resolve_instance_paths

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Leicht", "Schwer"):
            (profiles / p).mkdir(parents=True)
        order = ["Optimierung_separator", "Opt 1", "Opt 2", "Grafik_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
        write_active_mods(profiles / "Default", {"Opt 1", "Opt 2", "Gfx"})
        sm.save_shared(profiles, sm.SharedMods(
            separators={"Optimierung_separator": ["Leicht", "Schwer"]}))

        fenster._current_instance_path = inst
        fenster._current_instance_paths = resolve_instance_paths(inst, {})
        fenster._current_profile_path = profiles / "Default"
        bar = fenster._profile_bar
        bar.set_count_provider(fenster._profile_mod_count)
        bar.set_profiles(["Default", "Leicht", "Schwer"], active="Default")
        fenster._reload_mod_list()
        fenster._on_profile_changed("Leicht")

        # Von aussen geleert, waehrend Anvil in Leicht steht
        write_active_mods(profiles / "Schwer", set())
        bar.refresh_counts()
        karte = next(k for k in bar._tabs if k.text() == "Schwer")
        ergebnis["vorher"] = karte.sub_text()

        fenster._on_profile_changed("Schwer")
        ergebnis["nachher"] = karte.sub_text()
        ergebnis["schwer_aktiv"] = sorted(read_active_mods(profiles / "Schwer"))
        ergebnis["zwei"] = tr("profile.mods_on", count=2)
    """, design="Anvil Cyberpunk")
    assert ergebnis["vorher"] != ergebnis["zwei"]
    assert ergebnis["schwer_aktiv"] == ["Opt 1", "Opt 2"]
    assert ergebnis["nachher"] == ergebnis["zwei"]


def test_dialog_schaltet_mit_der_leertaste(qt_widgets):
    from PySide6.QtTest import QTest
    from anvil.dialogs.share_profiles_dialog import ShareProfilesDialog
    dlg = ShareProfilesDialog(None, "Titel", ["Leicht", "Test"], {},
                              gesperrt={"Test"})
    qt_widgets.addWidget(dlg)
    dlg.show()
    liste = dlg._liste
    liste.setFocus()
    # Wie ein Nutzer: auf den Namen klicken, dann Leertaste
    name = liste.visualRect(liste.model().index(0, 1)).center()
    QTest.mouseClick(liste.viewport(), Qt.MouseButton.LeftButton, pos=name)
    assert dlg.auswahl()["Leicht"] == Qt.CheckState.Unchecked
    QTest.keyClick(liste.viewport(), Qt.Key.Key_Space)
    assert dlg.auswahl()["Leicht"] == Qt.CheckState.Checked
    QTest.keyClick(liste.viewport(), Qt.Key.Key_Space)
    assert dlg.auswahl()["Leicht"] == Qt.CheckState.Unchecked
    # Gesperrt bleibt an
    liste.setCurrentIndex(liste.model().index(1, 0))
    QTest.keyClick(liste.viewport(), Qt.Key.Key_Space)
    assert liste.topLevelItem(1).checkState(0) == Qt.CheckState.Checked


def test_dialog_schaltet_mit_der_maus(qt_widgets):
    from PySide6.QtTest import QTest
    from anvil.dialogs.share_profiles_dialog import ShareProfilesDialog
    dlg = ShareProfilesDialog(None, "Titel", ["Leicht"], {})
    qt_widgets.addWidget(dlg)
    dlg.show()
    liste = dlg._liste
    schalter = liste.visualRect(liste.model().index(0, 0)).center()
    QTest.mouseClick(liste.viewport(), Qt.MouseButton.LeftButton, pos=schalter)
    assert dlg.auswahl()["Leicht"] == Qt.CheckState.Checked
    QTest.mouseClick(liste.viewport(), Qt.MouseButton.LeftButton, pos=schalter)
    assert dlg.auswahl()["Leicht"] == Qt.CheckState.Unchecked


# ── Reihenfolge pro Profil: Geteiltes ganz unten ─────────────────────

def test_neu_geteilte_mod_kommt_im_zielprofil_nach_unten(profiles):
    _teilen(profiles, Mod__A=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    assert read_profile_modlist(profiles / "Leicht")[-1] == "Mod A"
    assert read_profile_modlist(profiles / "Schwer") == ORDER
    assert read_profile_modlist(profiles / "Default") == ORDER


def test_schon_eingeschaltete_mod_bleibt_an_ihrem_platz(profiles):
    """Wer sie im Profil schon an hatte, hat ihren Platz gewaehlt -- im Spiel
    darf sich durch das Teilen nichts aendern."""
    write_active_mods(profiles / "Leicht", {"Mod A"})
    _teilen(profiles, Mod__A=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    assert read_profile_modlist(profiles / "Leicht") == ORDER


def test_neue_mod_unter_geteiltem_trenner_reiht_sich_bei_ihm_ein(profiles):
    """Der Trenner steht schon unten -- die neue Mod kommt ans Ende seiner
    Gruppe, nicht ans Ende der Liste."""
    _teilen(profiles, Allgemein_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    leicht = read_profile_modlist(profiles / "Leicht")
    assert leicht[-3:] == ["Allgemein_separator", "Mod A", "Mod B"]
    # Gfx kommt in Default unter Allgemein, in Leicht steht schon etwas dahinter
    eigen = leicht + ["Eigen_separator", "Eigene"]
    write_profile_modlist(profiles / "Leicht", eigen)
    neu = ["Allgemein_separator", "Mod A", "Mod B", "Gfx",
           "Optimierung_separator", "Opt 1", "Opt 2", "Grafik_separator"]
    sm.sync_profiles(profiles, neu)
    leicht = read_profile_modlist(profiles / "Leicht")
    assert sm.separator_of("Gfx", leicht) == "Allgemein_separator"
    assert leicht[-2:] == ["Eigen_separator", "Eigene"]


def test_reihenfolge_im_zielprofil_aendert_das_teilen_nicht(profiles):
    """Was unter einem geteilten Trenner steht, entscheidet Default."""
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    # In Leicht Gfx unter Optimierung gezogen
    write_profile_modlist(profiles / "Leicht", [
        "Allgemein_separator", "Mod A", "Mod B", "Grafik_separator",
        "Optimierung_separator", "Opt 1", "Opt 2", "Gfx"])
    sm.sync_profiles(profiles, read_profile_modlist(profiles / "Default"))
    assert read_active_mods(profiles / "Leicht") == {"Opt 1", "Opt 2"}


def test_aus_geteiltem_wird_nicht_verschoben(profiles):
    """Aufheben schaltet aus, der Platz bleibt."""
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    vorher = read_profile_modlist(profiles / "Leicht")
    _teilen(profiles, Optimierung_separator=[])
    sm.sync_profiles(profiles, ORDER)
    assert read_profile_modlist(profiles / "Leicht") == vorher


def test_geteilte_zeile_ist_markiert_und_erklaert(qt_widgets):
    from anvil.core.translator import tr
    from anvil.models.mod_list_model import ModListModel, ModRow
    m = ModListModel()
    m.set_mods([ModRow(True, "Opt 1", folder_name="Opt 1", is_shared=True),
                ModRow(True, "Eigen", folder_name="Eigen"),
                ModRow(True, "Opt", folder_name="Opt_separator",
                       is_separator=True, is_shared=True)])
    # Marc 30.11.: geteilte Mods nicht grau, sondern dezent eingefaerbt
    assert m.data(m.index(0, 1), Qt.ItemDataRole.ForegroundRole) is None
    assert m.data(m.index(0, 1), Qt.ItemDataRole.BackgroundRole) is not None
    assert m.data(m.index(1, 1), Qt.ItemDataRole.ForegroundRole) is None
    assert m.data(m.index(1, 1), Qt.ItemDataRole.BackgroundRole) is None
    # Der geteilte Trenner: Name in der Farbe, nicht im Grau ausgeschalteter Mods
    from PySide6.QtGui import QColor
    from anvil.styles.dark_theme import theme_color
    farbe = m.data(m.index(2, 1), Qt.ItemDataRole.ForegroundRole).color().name()
    assert farbe != QColor(theme_color("txt3", "#666d78")).name()
    hinten = m.data(m.index(0, 1), Qt.ItemDataRole.BackgroundRole).color()
    assert hinten.name() == farbe and hinten.alpha() < 80
    assert m.data(m.index(0, 1), Qt.ItemDataRole.ToolTipRole) == tr(
        "tooltip.shared_from_default")
    assert m.data(m.index(2, 1), Qt.ItemDataRole.ToolTipRole) == tr(
        "tooltip.shared_separator_from_default")


def test_alle_ausschalten_laesst_geteiltes_an(qt_widgets, profiles, monkeypatch):
    from anvil.mainwindow import MainWindow
    from anvil.models.mod_list_model import mod_entry_to_row
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    f = _Fenster(v, profiles, "Leicht", eintraege)
    sichtbar = f._split_shared(list(eintraege))
    for e in eintraege:
        e.enabled = True
    zeilen = f._mark_shared_rows([mod_entry_to_row(e, {}) for e in sichtbar])
    v.source_model().set_mods(zeilen)
    f._bg3_installer = None
    f._schedule_redeploy = lambda: None
    f._update_active_count = lambda: None
    # Wie „Deaktiviere alle“: Geteiltes geht dabei nicht heraus
    MainWindow._ctx_enable_selected(f, list(range(len(zeilen))), False, take_out=False)
    an = {r.folder_name for r in v.source_model()._rows
          if r.enabled and not r.is_separator}
    assert an == {"Opt 1", "Opt 2"}
    assert {n for n in read_active_mods(profiles / "Leicht")
            if not n.endswith("_separator")} == {"Opt 1", "Opt 2"}


def test_geteilter_trenner_mit_eigenen_mods_bleibt_stehen(profiles):
    """Steht im Zielprofil schon eine eigene Mod unter dem Trenner, behaelt
    sie ihren Trenner -- das Geteilte reiht sich dort ein."""
    eigen = ["Allgemein_separator", "Mod A", "Mod B",
             "Optimierung_separator", "Leicht Eigen", "Opt 1", "Opt 2",
             "Grafik_separator", "Gfx"]
    write_profile_modlist(profiles / "Leicht", eigen, propagate=False)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    leicht = read_profile_modlist(profiles / "Leicht")
    assert sm.separator_of("Leicht Eigen", leicht) == "Optimierung_separator"
    assert sm.separator_of("Opt 1", leicht) == "Optimierung_separator"
    assert sm.separator_of("Opt 2", leicht) == "Optimierung_separator"


def test_einzeln_geteilte_mod_bleibt_bei_trenner_mit_zielpfad(profiles):
    """Grafik hat einen eigenen Zielpfad -- Gfx muss auch im Zielprofil unter
    ihm stehen, sonst landete sie im Spiel woanders."""
    _teilen(profiles, Gfx=["Leicht"])
    sm.sync_profiles(profiles, ORDER, pinned={"Grafik_separator"})
    leicht = read_profile_modlist(profiles / "Leicht")
    assert sm.separator_of("Gfx", leicht) == "Grafik_separator"


def test_einzeln_geteilte_mod_ohne_zielpfad_kommt_ans_ende(profiles):
    _teilen(profiles, Mod__A=["Leicht"])
    sm.sync_profiles(profiles, ORDER, pinned={"Grafik_separator"})
    leicht = read_profile_modlist(profiles / "Leicht")
    # Ganz unten -- aber nicht unter den Trenner mit Zielpfad
    assert leicht[-3:] == ["Mod A", "Grafik_separator", "Gfx"]
    sm.sync_profiles(profiles, ORDER)


def test_einzeln_geteilte_mod_rutscht_nicht_unter_geteilten_schlusstrenner(profiles):
    """Grafik ist geteilt und steht in Leicht unten -- Mod A gehoert nicht
    darunter (und schon gar nicht unter einen Trenner mit Zielpfad)."""
    _teilen(profiles, Grafik_separator=["Leicht"], Mod__A=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    leicht = read_profile_modlist(profiles / "Leicht")
    assert sm.separator_of("Mod A", leicht) != "Grafik_separator"
    assert leicht[-2:] == ["Grafik_separator", "Gfx"]


def test_hauptfenster_gibt_nur_trenner_mit_zielpfad_als_pinned(qt_widgets, profiles, monkeypatch):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    eintraege = _eintraege()
    next(e for e in eintraege if e.name == "Grafik_separator").deploy_path = "bin/x64"
    f = _Fenster(v, profiles, "Default", eintraege)
    gesehen = {}

    def aufzeichnen(_d, _order, _exclude=frozenset(), pinned=frozenset(), owners=None):
        gesehen["pinned"] = set(pinned)
        return set()
    monkeypatch.setattr(sm, "sync_profiles", aufzeichnen)
    f._sync_all_profiles()
    assert gesehen["pinned"] == {"Grafik_separator"}


def test_geteiltes_rutscht_nicht_unter_trenner_anderer_profile(profiles):
    """Bei getrennten Profilen steht ganz unten oft ein Trenner von Schwer --
    in Leicht unsichtbar. Mod A kommt davor."""
    write_profile_modlist(profiles / "Leicht", ORDER + ["SchwerNeu_separator"],
                          propagate=False)
    _teilen(profiles, Mod__A=["Leicht"])
    sm.sync_profiles(profiles, ORDER, owners={"SchwerNeu_separator": "Schwer"})
    leicht = read_profile_modlist(profiles / "Leicht")
    assert leicht[-2:] == ["Mod A", "SchwerNeu_separator"]


# ── Marc 30.11.: Default ist der Hauptschalter ───────────────────────

def test_in_default_ausgeschaltet_kommt_in_kein_profil(profiles):
    write_active_mods(profiles / "Default", {"Mod A", "Opt 1"})
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    # Opt 2 ist in Default aus: weder an noch geteilt sichtbar
    assert read_active_mods(profiles / "Leicht") == {"Opt 1"}
    assert sm.shared_names(sm.load_shared(profiles), "Leicht", ORDER) == [
        "Optimierung_separator", "Opt 1"]
    # Eingestellt bleibt das Teilen trotzdem
    assert sm.shared_names(sm.load_shared(profiles), "Leicht", ORDER,
                           switched=False) == [
        "Optimierung_separator", "Opt 1", "Opt 2"]


def test_trenner_ohne_eingeschaltetes_faellt_weg(profiles):
    write_active_mods(profiles / "Default", {"Mod A"})
    _teilen(profiles, Optimierung_separator=["Leicht"])
    assert sm.shared_names(sm.load_shared(profiles), "Leicht", ORDER) == []


def test_default_aus_und_wieder_an_behaelt_den_platz(profiles):
    write_active_mods(profiles / "Default", {"Opt 1", "Opt 2"})
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    # In Leicht von Hand nach oben gezogen
    liste = read_profile_modlist(profiles / "Leicht")
    liste.remove("Opt 1")
    liste.insert(0, "Opt 1")
    write_profile_modlist(profiles / "Leicht", liste, profiles, propagate=False)
    # In Default aus: in Leicht aus, aber gemerkt
    write_active_mods(profiles / "Default", {"Opt 2"})
    sm.sync_profiles(profiles, ORDER)
    assert read_active_mods(profiles / "Leicht") == {"Opt 2"}
    assert "Opt 1" in sm.load_shared(profiles).applied["Leicht"]
    # Wieder an: zurueck an den Platz, den Leicht ihr gegeben hat
    write_active_mods(profiles / "Default", {"Opt 1", "Opt 2"})
    sm.sync_profiles(profiles, ORDER)
    assert read_active_mods(profiles / "Leicht") == {"Opt 1", "Opt 2"}
    assert read_profile_modlist(profiles / "Leicht")[0] == "Opt 1"


def test_aufheben_bei_ausgeschalteter_mod_vergisst_sie(profiles):
    write_active_mods(profiles / "Default", {"Opt 1", "Opt 2"})
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    write_active_mods(profiles / "Default", {"Opt 2"})
    sm.sync_profiles(profiles, ORDER)
    _teilen(profiles, Optimierung_separator=[])
    sm.sync_profiles(profiles, ORDER)
    assert read_active_mods(profiles / "Leicht") == set()
    assert "Leicht" not in sm.load_shared(profiles).applied


def test_schalten_in_default_wirkt_sofort(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import (
            write_global_modlist, write_active_mods, read_active_mods)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Leicht"):
            (profiles / p).mkdir(parents=True)
        order = ["Optimierung_separator", "Opt 1", "Opt 2", "Grafik_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
        write_active_mods(profiles / "Default", {"Opt 1", "Opt 2"})
        sm.save_shared(profiles, sm.SharedMods(
            separators={"Optimierung_separator": ["Leicht"]}))
        (profiles / "profiles_order.json").write_text('["Default", "Leicht"]')
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        model = fenster._mod_list_view.source_model()
        ergebnis["vorher"] = sorted(read_active_mods(profiles / "Leicht"))
        zeile = next(i for i, r in enumerate(model._rows) if r.folder_name == "Opt 1")
        model.setData(model.index(zeile, 0), Qt.CheckState.Unchecked.value,
                      Qt.ItemDataRole.CheckStateRole)
        ergebnis["aus"] = sorted(read_active_mods(profiles / "Leicht"))
        model.setData(model.index(zeile, 0), Qt.CheckState.Checked.value,
                      Qt.ItemDataRole.CheckStateRole)
        ergebnis["an"] = sorted(read_active_mods(profiles / "Leicht"))
        fenster._on_profile_changed("Leicht")
        ergebnis["leicht_zeilen"] = [r.folder_name for r in model._rows if r.is_shared]
    """)
    assert ergebnis["vorher"] == ["Opt 1", "Opt 2"]
    assert ergebnis["aus"] == ["Opt 2"]
    assert ergebnis["an"] == ["Opt 1", "Opt 2"]
    assert ergebnis["leicht_zeilen"] == ["Optimierung_separator", "Opt 1", "Opt 2"]


def test_trenner_zaehlt_nur_mit_was_fuer_das_profil_mitkommt(profiles):
    write_active_mods(profiles / "Default", {"Opt 1"})
    data = _teilen(profiles, Optimierung_separator=["Leicht"])
    data.exceptions["Opt 1"] = ["Leicht"]
    sm.save_shared(profiles, data)
    assert sm.shared_names(sm.load_shared(profiles), "Leicht", ORDER) == []


def test_einzeln_geteiltes_rutscht_nicht_unter_ausgeschalteten_trenner(profiles):
    order = ["Allgemein_separator", "Mod A", "Mod B",
             "Optimierung_separator", "Opt 1", "Opt 2"]
    write_global_modlist(profiles, order)
    write_active_mods(profiles / "Default", {"Mod B"})
    _teilen(profiles, Optimierung_separator=["Leicht"], Mod__B=["Leicht"])
    sm.sync_profiles(profiles, order)
    liste = read_profile_modlist(profiles / "Leicht")
    assert sm.separator_of("Mod B", liste) != "Optimierung_separator", liste


def test_kaputte_default_datei_schaltet_nichts_aus(profiles):
    write_active_mods(profiles / "Default", {"Opt 1", "Opt 2"})
    _teilen(profiles, Optimierung_separator=["Leicht"])
    sm.sync_profiles(profiles, ORDER)
    (profiles / "Default" / "active_mods.json").write_text("{kaputt")
    assert sm.load_shared(profiles).default_on is None
    sm.sync_profiles(profiles, ORDER)
    assert read_active_mods(profiles / "Leicht") == {"Opt 1", "Opt 2"}


_AUFBAU_SCHALTER = """
    from pathlib import Path
    from anvil.core import shared_mods as sm
    from anvil.core.mod_list_io import (
        write_global_modlist, write_active_mods, read_active_mods)
    inst = Path.home() / "inst"
    profiles = inst / ".profiles"
    for p in ("Default", "Leicht"):
        (profiles / p).mkdir(parents=True)
    order = ["Optimierung_separator", "Opt 1", "Opt 2", "Grafik_separator", "Gfx"]
    for n in order:
        (inst / ".mods" / n).mkdir(parents=True)
    write_global_modlist(profiles, order)
    (profiles / "profiles_order.json").write_text('["Default", "Leicht"]')
    sm.save_shared(profiles, sm.SharedMods(
        separators={"Optimierung_separator": ["Leicht"]}))
    fenster._current_instance_path = inst
    model = fenster._mod_list_view.source_model()
    def zeile(name):
        return next(i for i, r in enumerate(model._rows) if r.folder_name == name)
"""


def test_alle_aus_in_default_wirkt_sofort(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU_SCHALTER + """
    write_active_mods(profiles / "Default", {"Opt 1", "Opt 2"})
    fenster._current_profile_path = profiles / "Default"
    fenster._reload_mod_list()
    ergebnis["vorher"] = sorted(read_active_mods(profiles / "Leicht"))
    fenster._ctx_enable_selected([zeile("Opt 1"), zeile("Opt 2")], False)
    ergebnis["nachher"] = sorted(read_active_mods(profiles / "Leicht"))
    """)
    assert ergebnis["vorher"] == ["Opt 1", "Opt 2"]
    assert ergebnis["nachher"] == []


def test_selbst_angeschaltet_springt_nicht_zurueck(hauptfenster_prozess):
    """Ohne Trennung: geteilt, in Default aus -- im Zielprofil selbst an."""
    ergebnis = hauptfenster_prozess(_AUFBAU_SCHALTER + """
    write_active_mods(profiles / "Default", {"Opt 1", "Opt 2"})
    fenster._current_profile_path = profiles / "Default"
    fenster._reload_mod_list()
    fenster._ctx_enable_selected([zeile("Opt 1")], False)
    fenster._on_profile_changed("Leicht")
    ergebnis["vorher"] = sorted(read_active_mods(profiles / "Leicht"))
    model.setData(model.index(zeile("Opt 1"), 0), Qt.CheckState.Checked.value,
                  Qt.ItemDataRole.CheckStateRole)
    fenster._reload_mod_list()
    ergebnis["nachher"] = sorted(read_active_mods(profiles / "Leicht"))
    """)
    assert ergebnis["vorher"] == ["Opt 2"]
    assert ergebnis["nachher"] == ["Opt 1", "Opt 2"]
