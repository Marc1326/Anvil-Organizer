"""Mods aus Default in anderen Profilen einschalten."""

import json
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from anvil.core import shared_mods as sm
from anvil.core.mod_entry import ModEntry
from anvil.core.mod_list_io import (
    merge_hidden_order, read_active_mods, remove_mod_globally,
    rename_mod_globally, write_active_mods, write_global_modlist,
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

def test_gezogene_mod_rutscht_nicht_in_den_unsichtbaren_trenner():
    """Im Profil Leicht fehlt der Block Optimierung. Wer eine Mod ans Ende
    von Allgemein zieht, darf sie nicht unter Optimierung verlieren."""
    versteckt = {"Optimierung_separator", "Opt 1", "Opt 2"}
    sichtbar_vorher = [n for n in ORDER if n not in versteckt]
    assert sichtbar_vorher == ["Allgemein_separator", "Mod A", "Mod B",
                               "Grafik_separator", "Gfx"]
    # Gfx ans Ende von Allgemein gezogen
    sichtbar = ["Allgemein_separator", "Mod A", "Mod B", "Gfx",
                "Grafik_separator"]
    neu = merge_hidden_order(sichtbar, ORDER, versteckt, anchor_next=versteckt)
    assert neu == ["Allgemein_separator", "Mod A", "Mod B", "Gfx",
                   "Optimierung_separator", "Opt 1", "Opt 2",
                   "Grafik_separator"]
    assert sm.separator_of("Gfx", neu) == "Allgemein_separator"


def test_ohne_anker_bleibt_alles_beim_alten():
    """Presets haengen weiter an ihrem Vorgaenger."""
    alt = ["A_separator", "M1", "P1", "M2"]
    assert merge_hidden_order(["A_separator", "M2", "M1"], alt, {"P1"}) == [
        "A_separator", "M2", "M1", "P1"]


def test_block_am_ende_geht_nicht_verloren():
    alt = ["A_separator", "M1", "Opt_separator", "O1"]
    versteckt = {"Opt_separator", "O1"}
    neu = merge_hidden_order(["M1", "A_separator"], alt, versteckt,
                             anchor_next=versteckt)
    assert sorted(neu) == sorted(alt)
    assert neu[-2:] == ["Opt_separator", "O1"]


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


# ── Bereich „Aus Default“ ────────────────────────────────────────────

def test_bereich_zeigt_mods_und_laesst_nicht_schalten(qt_widgets):
    from anvil.core.translator import tr
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    assert v._sh_container.isHidden()
    v.load_shared([{"folder": "Opt 1", "name": "Opt 1",
                    "separator": "Optimierung", "enabled": True}])
    assert not v._sh_container.isHidden()
    assert v._sh_label._status == tr("label.shared_only_in_default")
    item = v._sh_tree.topLevelItem(0)
    assert item.text(1) == "Opt 1"
    assert item.text(2) == "Optimierung"

    abgelehnt = []
    v.shared_toggle_refused.connect(abgelehnt.append)
    item.setCheckState(0, Qt.CheckState.Unchecked)
    assert item.checkState(0) == Qt.CheckState.Checked
    assert abgelehnt == ["Opt 1"]

    v.load_shared([])
    assert v._sh_container.isHidden()


def test_bereich_hat_kein_eigenes_stylesheet(qt_widgets):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    for w in (v._sh_container, v._sh_tree, v._sh_label):
        assert w.styleSheet() == ""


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
    _split_shared = _MW._split_shared
    _shared_view_stale = _MW._shared_view_stale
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
        fenster = self

        class _IM:
            def current_instance(self):
                return "Spiel"

            def load_instance(self, _n):
                return {"separate_profiles": "true" if fenster.getrennt else "false"}

        self.instance_manager = _IM()

    def _get_profile_list(self):
        return ["Default", "Leicht", "Schwer"]

    def _entry_for_row(self, row):
        return self._current_mod_entries[row]


def _eintraege():
    return [ModEntry(name=n, is_separator=n.endswith("_separator"),
                     display_name=n.removesuffix("_separator"))
            for n in ORDER]


def test_zielprofil_zeigt_geteiltes_im_bereich(qt_widgets, profiles):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    f = _Fenster(v, profiles, "Leicht", eintraege)

    rest = f._split_shared(list(eintraege))
    assert [e.name for e in rest] == ["Allgemein_separator", "Mod A", "Mod B",
                                      "Grafik_separator", "Gfx"]
    assert v._sh_tree.topLevelItemCount() == 2
    assert v._sh_tree.topLevelItem(0).text(2) == "Optimierung"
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
    assert len(f._split_shared(list(eintraege))) == len(ORDER)
    assert v._sh_container.isHidden()


def test_menuepunkt_nur_im_default(qt_widgets, profiles):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    eintraege = _eintraege()
    assert _Fenster(v, profiles, "Default", eintraege)._can_share([1])
    assert not _Fenster(v, profiles, "Leicht", eintraege)._can_share([1])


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


def test_wechsel_braucht_neuen_aufbau(qt_widgets, profiles):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    f = _Fenster(v, profiles, "Default", eintraege)
    f._split_shared(list(eintraege))
    assert not f._shared_view_stale()
    f._current_profile_path = profiles / "Leicht"
    assert f._shared_view_stale()
    f._current_profile_path = profiles / "Schwer"
    assert not f._shared_view_stale()


# ── Echtes Hauptfenster ──────────────────────────────────────────────

def test_ablauf_im_echten_hauptfenster(hauptfenster_prozess):
    """Teilen in Default, Wechsel nach Leicht und zurueck, mit echtem Fenster."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import write_global_modlist, read_active_mods
        import anvil.dialogs.share_profiles_dialog as dlg_mod

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Leicht"):
            (profiles / p).mkdir(parents=True)
        order = ["Allgemein_separator", "Mod A", "Optimierung_separator",
                 "Opt 1", "Opt 2", "Grafik_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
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
            def __init__(self, parent, titel, ziele, zustand, gesperrt):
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
        ergebnis["bereich"] = [fenster._mod_list_view._sh_tree.topLevelItem(i).text(1)
                               for i in range(fenster._mod_list_view._sh_tree.topLevelItemCount())]
        ergebnis["bereich_sichtbar"] = not fenster._mod_list_view._sh_container.isHidden()
        ergebnis["menue_in_leicht"] = fenster._can_share([0])

        fenster._on_profile_changed("Default")
        ergebnis["zurueck_zeilen"] = len(model._rows)
        ergebnis["bereich_zurueck"] = not fenster._mod_list_view._sh_container.isHidden()
    """)
    assert ergebnis["default_zeilen"] == 7
    assert ergebnis["kann_teilen"]
    assert ergebnis["ziele"] == ["Leicht"]
    assert ergebnis["leicht_aktiv"] == ["Opt 1", "Opt 2"]
    assert ergebnis["leicht_zeilen"] == ["Allgemein_separator", "Mod A",
                                         "Grafik_separator", "Gfx"]
    assert ergebnis["bereich"] == ["Opt 1", "Opt 2"]
    assert ergebnis["bereich_sichtbar"]
    assert not ergebnis["menue_in_leicht"]
    assert ergebnis["zurueck_zeilen"] == 7
    assert not ergebnis["bereich_zurueck"]


# ── Einfuegen, Umsortieren, Frameworks, Gruppen ──────────────────────

def test_block_nur_aus_geteilten_trennern():
    data = sm.SharedMods(mods={"Mod B": ["Leicht"]},
                         separators={"Optimierung_separator": ["Leicht"]})
    assert sm.separator_block_names(data, "Leicht", ORDER) == {
        "Optimierung_separator", "Opt 1", "Opt 2"}
    assert sm.separator_block_names(data, "Default", ORDER) == set()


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


def test_einzeln_geteilte_mod_behaelt_ihren_trenner():
    """Fall a: einzeln geteilte Mod B am Ende von Allgemein; im Zielprofil
    wird der Block Optimierung nach oben gezogen."""
    order = ["Allg_separator", "Mod A", "Mod B", "Opt_separator", "Opt1",
             "Gfx_separator", "Gfx"]
    versteckt = {"Mod B"}
    block = set()  # nur Mod B einzeln geteilt
    sichtbar = ["Opt_separator", "Opt1", "Allg_separator", "Mod A",
                "Gfx_separator", "Gfx"]
    neu = merge_hidden_order(sichtbar, order, versteckt,
                             anchor_next=versteckt & block)
    assert sm.separator_of("Mod B", neu) == "Allg_separator"


def test_einzeln_geteilte_mod_rutscht_nicht_unter_fremden_trenner():
    """Fall b: Block Gfx ans Ende gezogen; Mod B darf nicht unter den fuer
    ein anderes Profil geteilten Trenner Opt geraten."""
    order = ["Allg_separator", "Mod A", "Mod B", "Gfx_separator", "Gfx",
             "Opt_separator", "Opt1"]
    sichtbar = ["Allg_separator", "Mod A", "Opt_separator", "Opt1",
                "Gfx_separator", "Gfx"]
    neu = merge_hidden_order(sichtbar, order, {"Mod B"}, anchor_next=set())
    assert sm.separator_of("Mod B", neu) == "Allg_separator"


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


def test_leerer_geteilter_trenner_bekommt_eine_zeile(qt_widgets, profiles):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Grafik_separator=["Leicht"])
    eintraege = [e for e in _eintraege() if e.name != "Gfx"]
    f = _Fenster(v, profiles, "Leicht", eintraege)
    f._split_shared(list(eintraege))
    assert v._sh_tree.topLevelItemCount() == 1
    assert v._sh_tree.topLevelItem(0).text(2) == "Grafik"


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
    namen = [v._sh_tree.topLevelItem(i).text(1)
             for i in range(v._sh_tree.topLevelItemCount())]
    assert namen == ["Opt 1"]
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


def test_mehrfachauswahl_sperrt_profile_ueber_den_trenner(qt_widgets, profiles,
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
        def __init__(self, parent, titel, ziele, zustand, gesperrt):
            gesehen.update(zustand=zustand, gesperrt=gesperrt)

        def exec(self):
            return 0

    monkeypatch.setattr(dlg_mod, "ShareProfilesDialog", _Dlg)
    monkeypatch.setattr("anvil._mainwindow.shared._center_on_parent", lambda d: None)
    from anvil.mainwindow import MainWindow
    f._ctx_share_to_profiles = lambda rows: MainWindow._ctx_share_to_profiles(f, rows)
    f._ctx_share_to_profiles([ORDER.index("Opt 1"), ORDER.index("Opt 2")])
    assert gesehen["gesperrt"] == {"Leicht"}
    assert gesehen["zustand"] == {"Schwer": Qt.CheckState.Unchecked}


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

def test_framework_im_block_haelt_das_einfuegen_nicht_auf(qt_widgets, profiles):
    """Gesperrtes Framework am Ende des geteilten Trenners: eine im
    Zielprofil installierte Mod gehoert trotzdem vor den Block."""
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    order = ORDER[:6] + ["FW"] + ORDER[6:]
    eintraege = [ModEntry(name=n, is_separator=n.endswith("_separator"),
                          display_name=n.removesuffix("_separator"))
                 for n in order]
    next(e for e in eintraege if e.name == "FW").is_direct_install = True
    f = _Fenster(v, profiles, "Leicht", eintraege)
    f._split_shared([e for e in eintraege if e.name != "FW"])
    assert "FW" in f._shared_block
    pos = sm.before_block(order, order.index("Grafik_separator"), f._shared_block)
    assert order[pos - 1] == "Mod B"


def test_offenes_framework_im_block_wandert_mit(qt_widgets, profiles):
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    fw = next(e for e in eintraege if e.name == "Opt 2")
    fw.is_direct_install = True
    f = _Fenster(v, profiles, "Leicht", eintraege)
    rest = f._split_shared(list(eintraege))
    assert "Opt 2" not in [e.name for e in rest]
    namen = [v._sh_tree.topLevelItem(i).text(1)
             for i in range(v._sh_tree.topLevelItemCount())]
    assert namen == ["Opt 1", "Opt 2"]
    # Angezeigt, aber nicht zwangsweise eingeschaltet
    assert "Opt 2" not in f._shared_forced
    assert "Opt 2" not in read_active_mods(profiles / "Leicht")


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
        def __init__(self, *a):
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


def test_leere_trennerzeile_hat_eigenen_hinweis(qt_widgets):
    from anvil.core.translator import tr
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    v.load_shared([{"folder": "Grafik_separator", "name": "x", "separator": "Grafik",
                    "enabled": True, "empty_separator": True}])
    assert v._sh_tree.topLevelItem(0).toolTip(1) == tr(
        "tooltip.shared_separator_from_default")


def test_installieren_und_umsortieren_im_zielprofil(hauptfenster_prozess):
    """Beides darf nichts unter den unsichtbaren geteilten Trenner schieben."""
    ergebnis = hauptfenster_prozess("""
        import zipfile
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import write_global_modlist, read_global_modlist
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
        neu = read_global_modlist(profiles)
        ergebnis["gfx_trenner"] = sm.separator_of("Gfx", neu)

        # Archiv auf die Zeile von Grafik fallen lassen
        inst_mod.QuickInstallDialog.exec = lambda self: 1
        z = Path.home() / "Neu.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("Neu/data/neu.txt", "x")
        ziel = next(i for i, r in enumerate(model._rows)
                    if r.folder_name == "Grafik_separator")
        fenster._install_archives([z], insert_at=ziel)
        neu = read_global_modlist(profiles)
        ergebnis["neu"] = [n for n in neu if n not in order]
        ergebnis["neu_trenner"] = [sm.separator_of(n, neu) for n in ergebnis["neu"]]
    """)
    assert ergebnis["zeilen"] == ["Allgemein_separator", "Mod A",
                                  "Grafik_separator", "Gfx"]
    assert ergebnis["gfx_trenner"] == "Allgemein_separator"
    assert ergebnis["neu"], "nichts installiert"
    assert ergebnis["neu_trenner"] == ["Allgemein_separator"]


# ── Frameworks im Bereich, Trenner ersetzt Einzeleintraege ───────────

class _Dlg:
    auswahl_wert: dict = {}

    def __init__(self, *a):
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
    _teilen_per_dialog(monkeypatch, f, [zeile], {"Leicht": Qt.CheckState.Unchecked})
    assert read_active_mods(profiles / "Leicht") == set()


def test_offenes_framework_im_bereich_ist_schaltbar(qt_widgets, profiles):
    from anvil.core.translator import tr
    from anvil.widgets.mod_list import ModListView
    v = ModListView()
    qt_widgets.addWidget(v)
    _teilen(profiles, Optimierung_separator=["Leicht"])
    eintraege = _eintraege()
    next(e for e in eintraege if e.name == "Opt 2").is_direct_install = True
    f = _Fenster(v, profiles, "Leicht", eintraege)
    f._split_shared(list(eintraege))
    item = v._sh_tree.topLevelItem(1)
    assert item.text(1) == "Opt 2"
    assert item.toolTip(1) == tr("tooltip.shared_framework")
    assert v._sh_label._status == tr("label.shared_only_mods_in_default")
    geschaltet, abgelehnt = [], []
    v.shared_framework_toggled.connect(lambda n, an: geschaltet.append((n, an)))
    v.shared_toggle_refused.connect(abgelehnt.append)
    item.setCheckState(0, Qt.CheckState.Checked)
    assert geschaltet == [("Opt 2", True)]
    assert abgelehnt == []
    assert item.checkState(0) == Qt.CheckState.Checked
    # Die Liste gilt danach nicht als veraltet
    assert not f._shared_view_stale()


def test_framework_zeile_im_echten_fenster(hauptfenster_prozess):
    """Schalten erreicht Liste und Framework-Zustand; nach dem Wechsel
    zeigt der Bereich den Haken des neuen Profils."""
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core import shared_mods as sm
        from anvil.core.mod_list_io import (
            write_global_modlist, read_active_mods, write_active_mods)

        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        for p in ("Default", "Leicht", "Schwer"):
            (profiles / p).mkdir(parents=True)
        order = ["Optimierung_separator", "Opt 1", "FW", "Grafik_separator", "Gfx"]
        for n in order:
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, order)
        write_active_mods(profiles / "Schwer", {"FW"})

        geschaltet = []
        fenster._unlocked_framework_mods = lambda: {"FW"}
        fenster._sync_framework_active = lambda n, an: geschaltet.append((n, an))
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        for e in fenster._current_mod_entries:
            if e.name == "FW":
                e.is_direct_install = True
        # Erst teilen, wenn FW als Framework erkannt ist
        sm.save_shared(profiles, sm.SharedMods(
            separators={"Optimierung_separator": ["Leicht", "Schwer"]}))
        fenster._on_profile_changed("Leicht")
        baum = fenster._mod_list_view._sh_tree

        def fw_zeile():
            for i in range(baum.topLevelItemCount()):
                if baum.topLevelItem(i).text(1) == "FW":
                    return baum.topLevelItem(i)

        ergebnis["leicht_haken"] = fw_zeile().checkState(0) == Qt.CheckState.Checked
        fenster._compute_conflict_data = lambda: {"Gfx": "frisch"}
        neu_gemalt = []
        fenster._mod_list_view.source_model().dataChanged.connect(
            lambda *a: neu_gemalt.append(1))
        fw_zeile().setCheckState(0, Qt.CheckState.Checked)
        ergebnis["neu_gemalt"] = bool(neu_gemalt)
        ergebnis["konflikt"] = next(r.conflicts for r in
                                    fenster._mod_list_view.source_model()._rows
                                    if r.folder_name == "Gfx")
        ergebnis["geschaltet"] = geschaltet
        ergebnis["leicht_aktiv"] = sorted(read_active_mods(profiles / "Leicht"))
        fenster._on_profile_changed("Schwer")
        ergebnis["schwer_haken"] = fw_zeile().checkState(0) == Qt.CheckState.Checked
        fw_zeile().setCheckState(0, Qt.CheckState.Unchecked)
        fenster._on_profile_changed("Leicht")
        ergebnis["leicht_wieder"] = fw_zeile().checkState(0) == Qt.CheckState.Checked
    """)
    assert ergebnis["leicht_haken"] is False
    assert ergebnis["konflikt"] == "frisch"
    assert ergebnis["neu_gemalt"]
    assert ergebnis["geschaltet"] == [["FW", True], ["FW", False]]
    assert "FW" in ergebnis["leicht_aktiv"]
    assert ergebnis["schwer_haken"] is True
    assert ergebnis["leicht_wieder"] is True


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
            def __init__(self, *a):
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
    """Wechsel zwischen zwei Zielprofilen mit gleicher Teilung: die Liste
    wird nicht neu aufgebaut, der Abgleich beim Wechsel muss reichen."""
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
