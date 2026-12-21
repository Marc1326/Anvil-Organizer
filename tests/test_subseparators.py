"""Unter-Trenner: eine Ebene unter einem Trenner (Ordner ``Name_subseparator``)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtWidgets import QApplication

from anvil.core import mod_owners as mo, shared_mods as sm, subseparators as sub
from anvil.core.mod_entry import ModEntry, _build_entry
from anvil.core.mod_list_io import (
    PROFILE_MODLISTS_MARKER, apply_visible_move, catch_all_position, separator_label, write_active_mods,
    write_profile_modlist, read_profile_modlist,
)
from anvil.core.nexus_collections import clean_name
from anvil.core.profile_move import place_in_group
from anvil.models.mod_list_model import (
    COL_CHECK, COL_NAME, ROLE_IS_SUBSEPARATOR, ROLE_SUB_PARENT, ModListModel, mod_entry_to_row,
)
from anvil.widgets._mod_list.proxy import ModListProxyModel
from anvil.widgets.mod_list import _DropTreeView

# Trenner "Kleidung", darunter Mods direkt und zwei Unter-Trenner
ORDER = [
    "Kleidung_separator",
    "Mantel",
    "Schuhe_subseparator", "Stiefel", "Sandalen",
    "Hosen_subseparator", "Jeans",
    "Licht_separator",
    "Lampe",
]


def _entry(name: str, enabled: bool = True) -> ModEntry:
    return ModEntry(
        name=name, enabled=enabled, priority=0,
        is_separator=name.endswith("_separator"),
        is_subseparator=name.endswith("_subseparator"),
        display_name=separator_label(name),
    )


def _model(order=ORDER) -> ModListModel:
    QApplication.instance() or QApplication([])
    model = ModListModel()
    model.set_mods([mod_entry_to_row(_entry(n)) for n in order])
    return model


def _names(model) -> list[str]:
    return [r.folder_name for r in model._rows]


# ── Kern ──────────────────────────────────────────────────────────────


def test_baum_und_unterbloecke():
    assert sub.children_map(ORDER) == {
        "Schuhe_subseparator": ["Stiefel", "Sandalen"],
        "Hosen_subseparator": ["Jeans"],
    }
    assert sub.sub_of("Jeans", ORDER) == "Hosen_subseparator"
    assert sub.sub_of("Mantel", ORDER) == ""
    assert sub.heads_over({"Sandalen", "Lampe"}, ORDER) == {"Schuhe_subseparator"}
    assert sub.sub_block("Hosen_subseparator", ORDER) == ["Hosen_subseparator", "Jeans"]


def test_einfuegestelle_im_block():
    start = ORDER.index("Kleidung_separator") + 1
    # Eine Mod ohne Unterblock kommt vor den ersten Unter-Trenner
    assert sub.insert_pos(ORDER, start, "Neu", "") == ORDER.index("Schuhe_subseparator")
    # Eine Mod aus einem Unterblock ans Ende dieses Unterblocks
    assert sub.insert_pos(ORDER, start, "Neu", "Schuhe_subseparator") == ORDER.index("Hosen_subseparator")
    # Ein Unter-Trenner ans Ende des Trenner-Blocks
    assert sub.insert_pos(ORDER, start, "X_subseparator", "") == ORDER.index("Licht_separator")


def test_namen():
    assert separator_label("Schuhe_subseparator") == "Schuhe"
    assert sub.separator_display("Schuhe_subseparator") == "Schuhe"
    # Ein Mod-Name von aussen darf kein Unter-Trenner werden
    assert clean_name("Tolle Mod_subseparator", "x") == "Tolle Mod subseparator"


def test_eintrag_erkennt_unter_trenner(tmp_path: Path):
    ordner = tmp_path / "Schuhe_subseparator"
    ordner.mkdir()
    (ordner / "meta.ini").write_text("[General]\ncolor=#123456\ndeploy_path=x\n", encoding="utf-8")
    e = _build_entry("Schuhe_subseparator", True, 0, tmp_path)
    assert e.is_subseparator and not e.is_separator
    assert e.display_name == "Schuhe"
    assert e.color == "#123456"
    # Zielordner gibt es nur am echten Trenner
    assert e.deploy_path == ""


def test_neues_kommt_im_auffang_vor_den_ersten_unter_trenner():
    assert catch_all_position(ORDER, "Kleidung_separator") == ORDER.index("Schuhe_subseparator")


def test_unter_trenner_wird_in_anderen_profilen_eingereiht(tmp_path: Path):
    profiles = tmp_path / "profiles"
    for p in ("Default", "Andere"):
        (profiles / p).mkdir(parents=True)
    (profiles / PROFILE_MODLISTS_MARKER).write_text("x", encoding="utf-8")
    write_profile_modlist(profiles / "Default", ["Kleidung_separator", "Mantel"], profiles)
    write_profile_modlist(profiles / "Andere", ["Kleidung_separator", "Mantel"], profiles)
    write_profile_modlist(profiles / "Default",
                          ["Neu_subseparator", "Kleidung_separator", "Mantel", "Frisch"], profiles)
    andere = read_profile_modlist(profiles / "Andere", profiles)
    assert andere.index("Neu_subseparator") < andere.index("Kleidung_separator")
    assert andere.index("Frisch") < andere.index("Kleidung_separator")


def test_gezogener_unter_trenner_nimmt_seinen_unterblock_mit():
    # Ein unsichtbares "Socke" (anderes Profil) steht im Unterblock von Schuhe
    previous = ["Kleidung_separator", "Mantel", "Schuhe_subseparator", "Stiefel", "Socke",
                "Hosen_subseparator", "Jeans", "Licht_separator", "Lampe"]
    sichtbar_vorher = [n for n in previous if n != "Socke"]
    sichtbar_nachher = ["Kleidung_separator", "Mantel", "Hosen_subseparator", "Jeans",
                        "Licht_separator", "Lampe", "Schuhe_subseparator", "Stiefel"]
    neu = apply_visible_move(previous, sichtbar_vorher, sichtbar_nachher,
                             moved=["Schuhe_subseparator"])
    assert neu[-3:] == ["Schuhe_subseparator", "Stiefel", "Socke"]


def test_verschieben_ins_profil_landet_vor_den_unter_trennern():
    neu = place_in_group(ORDER, ["Hut"], "Kleidung_separator")
    assert neu.index("Hut") == neu.index("Schuhe_subseparator") - 1
    assert neu.index("Hut") > neu.index("Mantel")


# ── Teilen und Besitz ────────────────────────────────────────────────


def test_geteilter_unter_trenner_nur_mit_eingeschalteter_mod():
    data = sm.SharedMods()
    data.separators["Kleidung_separator"] = ["Vanilla"]
    data.default_on = {"Mantel", "Stiefel", "Schuhe_subseparator", "Hosen_subseparator"}
    namen = sm.shared_names(data, "Vanilla", ORDER)
    assert "Schuhe_subseparator" in namen  # Stiefel ist an
    assert "Hosen_subseparator" not in namen  # Jeans ist aus
    # Ein Unter-Trenner allein haelt den Trenner nicht am Leben
    data.default_on = {"Hosen_subseparator"}
    assert sm.shared_names(data, "Vanilla", ORDER) == []


def test_unter_trenner_sichtbar_wenn_eigene_mod_darunter():
    owners = {"Jeans": "Rot"}
    sichtbar = mo.visible_names(owners, "Rot", ORDER)
    assert {"Jeans", "Hosen_subseparator", "Kleidung_separator"} <= sichtbar
    assert "Schuhe_subseparator" not in sichtbar


def test_unter_trenner_erbt_den_besitzer_seiner_mods(tmp_path: Path):
    profiles = tmp_path / "profiles"
    for p in ("Default", "Rot", "Blau"):
        (profiles / p).mkdir(parents=True)
    write_active_mods(profiles / "Rot", {"Jeans", "Hosen_subseparator"})
    write_active_mods(profiles / "Blau", {"Stiefel", "Hosen_subseparator"})
    neu = mo.auto_sort(profiles, ORDER)
    assert neu.get("Hosen_subseparator") == "Rot"
    assert neu.get("Schuhe_subseparator") is None  # Stiefel: Blau, Sandalen: niemand


def test_unter_trenner_nimmt_beim_verschieben_seine_mods_mit(tmp_path: Path):
    profiles = tmp_path / "profiles"
    for p in ("Default", "Rot"):
        (profiles / p).mkdir(parents=True)
    write_active_mods(profiles / "Default", set(ORDER))
    moved = mo.move(profiles, ["Schuhe_subseparator"], "Rot", ORDER)
    assert set(moved) == {"Schuhe_subseparator", "Stiefel", "Sandalen"}


# ── Modell und Ansicht ───────────────────────────────────────────────


def test_modell_kennt_unter_trenner():
    model = _model()
    zeile = ORDER.index("Schuhe_subseparator")
    idx = model.index(zeile, COL_CHECK)
    assert model.data(idx, ROLE_IS_SUBSEPARATOR) is True
    assert model.data(idx, Qt.ItemDataRole.CheckStateRole) is None
    assert not model.flags(idx) & Qt.ItemFlag.ItemIsUserCheckable
    assert model.data(model.index(ORDER.index("Sandalen"), COL_NAME), ROLE_SUB_PARENT) == "Schuhe_subseparator"
    assert model.data(model.index(ORDER.index("Mantel"), COL_NAME), ROLE_SUB_PARENT) == ""
    assert model.data(model.index(ORDER.index("Lampe"), COL_NAME), ROLE_SUB_PARENT) == ""
    # Kinder des Unter-Trenners: nur sein Unterblock
    assert model._get_separator_children(zeile) == [zeile + 1, zeile + 2]
    # Kinder des Trenners: alles bis zum naechsten Trenner
    assert len(model._get_separator_children(0)) == 6


def test_unter_trenner_ziehen_nimmt_den_unterblock_mit():
    model = _model()
    zeile = ORDER.index("Schuhe_subseparator")
    assert model._move_sub_block(zeile, len(ORDER))
    assert _names(model)[-3:] == ["Schuhe_subseparator", "Stiefel", "Sandalen"]
    # Jetzt unter "Licht": die Kinderzahlen stimmen wieder
    assert model._rows[0].child_count == 3
    licht = _names(model).index("Licht_separator")
    assert model._rows[licht].child_count == 4
    assert model._last_moved == ["Schuhe_subseparator"]
    assert model._rows[-1].sub_parent == "Schuhe_subseparator"


def test_zuklappen_zwei_ebenen():
    model = _model()
    proxy = ModListProxyModel()
    proxy.setSourceModel(model)
    view = _DropTreeView()
    view.setModel(proxy)
    try:
        view._collapsed_separators = {"Schuhe_subseparator"}
        view._apply_separator_filter()
        versteckt = {model._rows[r].folder_name for r in proxy._hidden_rows}
        assert versteckt == {"Stiefel", "Sandalen"}

        view._collapsed_separators = {"Kleidung_separator"}
        view._apply_separator_filter()
        versteckt = {model._rows[r].folder_name for r in proxy._hidden_rows}
        assert versteckt == set(ORDER[1:7])
    finally:
        view.deleteLater()


def test_spaltensortierung_laesst_unter_trenner_stehen():
    model = _model(["Kleidung_separator", "Zebra", "Schuhe_subseparator", "Bergschuh", "Alpha"])
    proxy = ModListProxyModel()
    proxy.setSourceModel(model)
    proxy.sort(COL_NAME, Qt.SortOrder.AscendingOrder)
    sichtbar = [proxy.data(proxy.index(r, COL_NAME)) for r in range(proxy.rowCount())]
    assert sichtbar == ["Kleidung", "Zebra", "Schuhe", "Alpha", "Bergschuh"]


def test_in_trenner_verschieben_liste_zeigt_unter_trenner_eingerueckt():
    model = _model()
    ziele = model.get_all_separators()
    assert [z[1] for z in ziele] == ["Kleidung_separator", "Schuhe_subseparator",
                                     "Hosen_subseparator", "Licht_separator"]
    assert ziele[1][2].startswith(" ")


def test_mehrfachauswahl_zieht_keine_unter_trenner():
    from PySide6.QtCore import QByteArray, QDataStream, QIODevice, QMimeData
    from anvil.models.mod_list_model import MIME_MOD_ROWS
    model = _model()
    raw = QByteArray()
    stream = QDataStream(raw, QIODevice.OpenModeFlag.WriteOnly)
    for r in (ORDER.index("Hosen_subseparator"), ORDER.index("Lampe")):
        stream.writeInt32(r)
    mime = QMimeData()
    mime.setData(MIME_MOD_ROWS, raw)
    model.dropMimeData(mime, Qt.DropAction.MoveAction, 1, 0, QModelIndex())
    assert _names(model).index("Hosen_subseparator") > _names(model).index("Sandalen")
    assert _names(model)[1] == "Lampe"


def test_einzeln_gezogener_unter_trenner_geht_ueber_das_ablegen():
    from PySide6.QtCore import QByteArray, QDataStream, QIODevice, QMimeData
    from anvil.models.mod_list_model import MIME_MOD_ROWS
    model = _model()
    raw = QByteArray()
    QDataStream(raw, QIODevice.OpenModeFlag.WriteOnly).writeInt32(ORDER.index("Schuhe_subseparator"))
    mime = QMimeData()
    mime.setData(MIME_MOD_ROWS, raw)
    model.dropMimeData(mime, Qt.DropAction.MoveAction, len(ORDER), 0, QModelIndex())
    assert _names(model)[-3:] == ["Schuhe_subseparator", "Stiefel", "Sandalen"]


# ── Befunde der Pruefer ──────────────────────────────────────────────


def test_neuer_unter_trenner_unter_gewaehltem_trenner_ans_blockende():
    pos = ORDER.index("Kleidung_separator")
    assert sub.new_position(ORDER, pos, True) == ORDER.index("Licht_separator")
    # Eine Mod gewaehlt: davor (die Mod und alles darunter kommt in ihn)
    assert sub.new_position(ORDER, ORDER.index("Mantel"), False) == ORDER.index("Mantel")


def test_angleichen_laesst_eigene_mod_in_ihrem_unter_trenner():
    neu = sm.align_blocks(["S_separator", "Sub_subseparator", "c", "b", "a"],
                          ["S_separator", "a", "Sub_subseparator", "b"],
                          {"a", "b", "Sub_subseparator"}, {"S_separator"})
    assert sub.sub_of("c", neu) == "Sub_subseparator"


def test_neuer_unter_trenner_kommt_in_anderen_profilen_in_seinen_trenner():
    quelle = ["A_separator", "a1", "Neu_subseparator", "n1", "B_separator", "b1"]
    # Ans Ende seines Trenners -- er faengt keine Mods dieses Profils ein
    assert sub.place_new(["A_separator", "a1", "n1", "B_separator", "b1"], "Neu_subseparator", quelle) == [
        "A_separator", "a1", "n1", "Neu_subseparator", "B_separator", "b1"]
    assert sub.place_new(["A_separator", "a1", "B_separator", "b1"], "Neu_subseparator", quelle) == [
        "A_separator", "a1", "Neu_subseparator", "B_separator", "b1"]


def test_einfuegestelle_nur_im_eigenen_block():
    liste = ["A_separator", "a1", "B_separator", "S_subseparator", "s1"]
    # Der Unter-Trenner steht in einem anderen Block: nicht dorthin springen
    assert sub.insert_pos(liste, 1, "neu", "S_subseparator") == 2


def test_einzeln_geteilte_mod_bringt_ihren_unter_trenner_mit():
    data = sm.SharedMods()
    data.mods["Stiefel"] = ["Rot"]
    assert sm.shared_names(data, "Rot", ORDER, switched=False) == ["Schuhe_subseparator", "Stiefel"]
    data.default_on = {"Stiefel"}
    assert sm.shared_names(data, "Rot", ORDER) == ["Schuhe_subseparator", "Stiefel"]


def test_unter_trenner_ohne_eigene_mod_wandert_beim_angleichen_mit():
    neu = sm.align_blocks(["S_separator", "Sub_subseparator", "a", "b", "T_separator", "t"],
                          ["S_separator", "T_separator", "Sub_subseparator", "a", "b", "t"],
                          {"Sub_subseparator", "a", "b", "t"}, {"S_separator", "T_separator"})
    assert neu == ["S_separator", "T_separator", "Sub_subseparator", "a", "b", "t"]


def test_mitgewanderter_unter_trenner_laesst_die_ladereihenfolge():
    neu = sm.align_blocks(["S1_separator", "x", "Sub_subseparator", "a", "S2_separator", "y", "o"],
                          ["S1_separator", "x", "S2_separator", "Sub_subseparator", "a", "y"],
                          {"x", "Sub_subseparator", "a", "y"}, {"S1_separator", "S2_separator"})
    # o faellt in den Unterblock (nur Gruppierung), behaelt aber seinen Rang hinter y
    assert sub.sub_of("a", neu) == "Sub_subseparator"
    assert neu.index("y") < neu.index("o")


def test_neuer_unter_trenner_ohne_auswahl_nicht_unter_fremden_trenner():
    order = ["A_separator", "a1", "fremd", "Q_separator", "q1"]
    assert sub.end_of_visible(order, {"A_separator", "a1"}) == 3


def test_angleichen_schiebt_unter_trenner_nicht_in_anderen_trenner():
    neu = sm.align_blocks(["A_separator", "Sub_subseparator", "eigen", "B_separator"],
                          ["A_separator", "B_separator", "Sub_subseparator"],
                          {"Sub_subseparator"}, {"A_separator", "B_separator"})
    assert sub.sub_of("eigen", neu) == "Sub_subseparator"


def test_verschieben_ins_profil_gemischte_auswahl():
    quelle = ["K_separator", "S_subseparator", "s1", "L_separator", "frei"]
    neu = place_in_group(["Z_separator", "z1"], ["S_subseparator", "s1", "frei"], "Z_separator", quelle)
    assert neu == ["Z_separator", "z1", "frei", "S_subseparator", "s1"]


def test_in_trenner_verschieben_zaehlt_kinder_einzeln_nach():
    # BG3 fuehrt die Kinderzahlen selbst -- sie werden nur angepasst, nicht neu gezaehlt
    from types import SimpleNamespace
    from anvil._mainwindow.mod_actions import _ModActionsMixin
    model = _model(["A_separator", "a1", "B_separator", "x", "y", "C_separator", "c1"])
    model._rows[2].child_count = 0
    w = SimpleNamespace(_mod_list_view=SimpleNamespace(source_model=lambda: model,
                                                       is_priority_order=lambda: True))
    for name in ("_ctx_move_to_separator", "_move_sub_to_separator", "_move_mods_to_separator"):
        setattr(w, name, getattr(_ModActionsMixin, name).__get__(w))
    w._ctx_move_to_separator([6], "B_separator")
    b = _names(model).index("B_separator")
    assert model._rows[b].child_count == 1


def test_zweites_neues_profil_bekommt_das_fenster_auch(tmp_path: Path):
    profiles = tmp_path / "profiles"
    (profiles / "Default").mkdir(parents=True)
    sm.mark_fresh(profiles, "A")
    data = sm.load_shared(profiles)
    data.fresh = []  # A hat sein Fenster hinter sich -- die Datei ist jetzt leer
    sm.save_shared(profiles, data)
    sm.mark_fresh(profiles, "B")
    assert sm.load_shared(profiles).fresh == ["B"]


def test_unlesbare_datei_wird_beim_neuen_profil_nicht_geleert(tmp_path: Path):
    profiles = tmp_path / "profiles"
    (profiles / "Default").mkdir(parents=True)
    datei = profiles / "Default" / "shared_mods.json"
    datei.write_text("{kaputt", encoding="utf-8")
    sm.mark_fresh(profiles, "Neu")
    assert datei.read_text(encoding="utf-8") == "{kaputt"


def test_zugeklappter_trenner_neues_vor_den_ersten_unter_trenner():
    model = _model()
    assert model._block_insert_row(0) == ORDER.index("Schuhe_subseparator")
    zeile = ORDER.index("Schuhe_subseparator")
    assert model._block_insert_row(zeile) == ORDER.index("Hosen_subseparator")


def test_in_trenner_verschieben_nimmt_unter_trenner_mit_block():
    from types import SimpleNamespace
    from anvil._mainwindow.mod_actions import _ModActionsMixin
    model = _model()
    w = SimpleNamespace(_mod_list_view=SimpleNamespace(source_model=lambda: model,
                                                       is_priority_order=lambda: True))
    for name in ("_ctx_move_to_separator", "_move_sub_to_separator", "_move_mods_to_separator"):
        setattr(w, name, getattr(_ModActionsMixin, name).__get__(w))
    w._ctx_move_to_separator([ORDER.index("Schuhe_subseparator")], "Licht_separator")
    assert _names(model)[-3:] == ["Schuhe_subseparator", "Stiefel", "Sandalen"]
    assert model._rows[0].child_count == 3


def test_sammlung_exportieren_mit_trennern(tmp_path: Path):
    from anvil.core.collection_io import build_manifest
    mods, profiles = tmp_path / "mods", tmp_path / "profiles"
    profil = profiles / "Default"
    profil.mkdir(parents=True)
    for n in ("Kleidung_separator", "Schuhe_subseparator", "Stiefel"):
        (mods / n).mkdir(parents=True)
    write_profile_modlist(profil, ["Kleidung_separator", "Schuhe_subseparator", "Stiefel"], profiles)
    m = build_manifest(tmp_path, profil, "Spiel", "spiel", "spiel", "Test",
                       mods_path=mods, profiles_path=profiles)
    art = {x.name: (x.is_separator, x.display_name) for x in m.mods}
    assert art["Kleidung_separator"] == (True, "Kleidung")
    assert art["Schuhe_subseparator"] == (True, "Schuhe")
    assert art["Stiefel"][0] is False
