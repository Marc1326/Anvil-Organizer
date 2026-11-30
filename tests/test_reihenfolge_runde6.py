"""Reihenfolge pro Profil: Verschieben in ein anderes Profil (Runde 6)."""

import random
from collections import Counter

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QBrush, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem

from anvil.core import shared_mods as sm
from anvil.core.mod_list_io import place_like


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _gruppen(liste):
    kopf, von = "", {}
    for n in liste:
        if n.endswith("_separator"):
            kopf = n
        else:
            von[n] = kopf
    return von


def test_zwei_trenner_auf_einmal_nehmen_bleibende_mods_nicht_weg():
    q = ["Allg_separator", "Gem", "A_separator", "A1", "B_separator", "B1", "B2",
         "Solo_separator", "S1"]
    assert place_like(q, q, ["A_separator", "A1", "B_separator", "B1"]) == q
    assert place_like(["S0_separator", "S1_separator", "m0"],
                      ["S0_separator", "S1_separator", "m0"],
                      ["S0_separator", "S1_separator"]) == [
        "S0_separator", "S1_separator", "m0"]


def test_trenner_nimmt_seine_gruppe_aus_dem_ziel_mit():
    ziel = ["Allg_separator", "Gem", "Solo_separator", "S1", "V_separator", "D1", "V1"]
    quelle = ["Allg_separator", "Gem", "V_separator", "V1", "V2", "Solo_separator", "S1"]
    neu = place_like(ziel, quelle, ["V_separator", "V2"])
    assert neu == ["Allg_separator", "Gem", "V_separator", "D1", "V1", "V2",
                   "Solo_separator", "S1"]


def test_zufall_nichts_geht_verloren_und_jeder_behaelt_seine_gruppe():
    zufall = random.Random(1326)
    for _ in range(20000):
        quelle = [f"S{k}_separator" if zufall.random() < 0.4 else f"m{k}"
                  for k in range(zufall.randint(1, 9))]
        names = [n for n in quelle if zufall.random() < 0.5]
        assert place_like(quelle, quelle, names) == quelle
        ziel = quelle[:]
        zufall.shuffle(ziel)
        neu = place_like(ziel, quelle, names)
        assert Counter(neu) == Counter(ziel)
        g_neu, g_ziel, g_quelle = _gruppen(neu), _gruppen(ziel), _gruppen(quelle)
        for m, kopf in g_neu.items():
            erwartet = g_quelle[m] if m in names else g_ziel[m]
            assert kopf == erwartet, (ziel, quelle, names, neu, m)


_AUFBAU_ZWEI = """
from pathlib import Path
from anvil.core import mod_owners as mo, shared_mods as sm
from anvil.core.mod_list_io import (
    write_global_modlist, read_active_mods, write_active_mods, read_profile_modlist)
inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["Allgemein_separator", "Gemeinsam",
         "A_separator", "A1", "B_separator", "B1", "B2",
         "Solo_separator", "S1"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"Gemeinsam"})
write_active_mods(profiles / "Vanilla", {"Gemeinsam", "A1", "B1", "B2"})
write_active_mods(profiles / "Solo", {"Gemeinsam", "S1"})
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')
getrennt = [False]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
getrennt[0] = True
fenster._apply_separation_change(False)
data = sm.load_shared(profiles)
data.separators["Allgemein_separator"] = ["Solo"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
"""


def test_zwei_trenner_im_fenster(hauptfenster_prozess):
    """B2 ging allein nach Default -- danach A und B zusammen: B2 bleibt unter B
    und geht in Solo nicht an."""
    e = hauptfenster_prozess(_AUFBAU_ZWEI + """
ergebnis["owners0"] = mo.load_owners(profiles)
fenster._ctx_move_to_profile([zeilen().index("B2")], "Default")
ergebnis["default_1"] = read_profile_modlist(profiles / "Default")
ergebnis["solo_1"] = sorted(read_active_mods(profiles / "Solo"))
z = zeilen()
fenster._ctx_move_to_profile([z.index("A_separator"), z.index("B_separator")], "Default")
ergebnis["owners2"] = mo.load_owners(profiles)
ergebnis["default_2"] = read_profile_modlist(profiles / "Default")
fenster._current_profile_path = profiles / "Default"
fenster._reload_mod_list()
ergebnis["zeilen_default"] = zeilen()
ergebnis["solo_2"] = sorted(read_active_mods(profiles / "Solo"))
""")
    assert sm.separator_of("B2", e["default_1"]) == "B_separator"
    assert sm.separator_of("B2", e["default_2"]) == "B_separator"
    assert "B2" not in e["solo_2"]


_AUFBAU_ANKER = """
from pathlib import Path
from PySide6.QtCore import Qt, QModelIndex
from anvil.core import mod_owners as mo, shared_mods as sm
from anvil.core.mod_list_io import (
    write_global_modlist, read_active_mods, write_active_mods, read_profile_modlist)
inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["Allgemein_separator", "Gemeinsam", "D1",
         "Vanilla_separator", "V1", "V2",
         "Solo_separator", "S1"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"Gemeinsam", "D1"})
write_active_mods(profiles / "Vanilla", {"Gemeinsam", "V1", "V2"})
write_active_mods(profiles / "Solo", {"Gemeinsam", "S1"})
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')
getrennt = [False]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
getrennt[0] = True
fenster._apply_separation_change(False)
data = sm.load_shared(profiles)
data.separators["Allgemein_separator"] = ["Solo"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
def wechsel(p):
    fenster._write_current_modlist()
    fenster._current_profile_path = profiles / p
    fenster._reload_mod_list()
def ziehen(name, hinter):
    z = zeilen()
    mime = model.mimeData([model.index(z.index(name), 0)])
    return model.dropMimeData(mime, Qt.DropAction.MoveAction, z.index(hinter) + 1, 0, QModelIndex())
"""


def test_trenner_kommt_vor_eine_mod_die_im_ziel_schon_unter_ihm_steht(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_ANKER + """
fenster._ctx_move_to_profile([zeilen().index("V1")], "Default")
wechsel("Default")
ergebnis["default_zeilen"] = zeilen()
ergebnis["ok"] = ziehen("D1", "V1")
ergebnis["default_1"] = read_profile_modlist(profiles / "Default")
ergebnis["solo_1"] = sorted(read_active_mods(profiles / "Solo"))
wechsel("Vanilla")
ergebnis["vanilla_zeilen"] = zeilen()
fenster._ctx_move_to_profile([zeilen().index("Vanilla_separator")], "Default")
ergebnis["default_2"] = read_profile_modlist(profiles / "Default")
wechsel("Default")
ergebnis["solo_2"] = sorted(read_active_mods(profiles / "Solo"))
""")
    assert sm.separator_of("V1", e["default_2"]) == "Vanilla_separator"
    assert sm.separator_of("D1", e["default_2"]) == "Vanilla_separator"
    assert "V1" not in e["solo_2"]


_AUFBAU_RECHTSKLICK = """
from pathlib import Path
from PySide6.QtCore import Qt, QModelIndex
from anvil.core import mod_owners as mo, shared_mods as sm
from anvil.core.mod_list_io import (
    write_global_modlist, read_active_mods, write_active_mods, read_profile_modlist)
inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["Allgemein_separator", "Gemeinsam",
         "A_separator", "A1", "A2", "B_separator", "B1",
         "Solo_separator", "S1"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"Gemeinsam"})
write_active_mods(profiles / "Vanilla", {"Gemeinsam", "A1", "A2", "B1"})
write_active_mods(profiles / "Solo", {"Gemeinsam", "S1"})
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')
getrennt = [True]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
def zaehler():
    return {r.folder_name: r.child_count for r in model._rows if r.is_separator}
if getrennt[0]:
    fenster._apply_separation_change(False)
def ziehen(name, ziel):
    z = zeilen()
    mime = model.mimeData([model.index(z.index(name), 0)])
    ziel_row = len(z) if ziel is None else z.index(ziel)
    return model.dropMimeData(mime, Qt.DropAction.MoveAction, ziel_row, 0, QModelIndex())
"""


def test_in_trenner_verschieben_zaehlt_richtig_bei_trennung(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_RECHTSKLICK + """
def echt():
    d, t = {}, None
    for r in model._rows:
        if r.is_separator:
            t = r.folder_name; d[t] = 0
        elif t: d[t] += 1
    return d
ergebnis["zaehler0"] = zaehler()
fenster._ctx_move_to_separator([zeilen().index("A2")], "B_separator")
ergebnis["zeilen1"] = zeilen(); ergebnis["zaehler1"] = zaehler(); ergebnis["echt1"] = echt()
fenster._ctx_move_to_separator([zeilen().index("B1")], "A_separator")
ergebnis["zeilen2"] = zeilen(); ergebnis["zaehler2"] = zaehler(); ergebnis["echt2"] = echt()
""")
    assert e["zaehler1"] == e["echt1"]
    z = e["zeilen2"]
    assert z.index("B1") == z.index("A1") + 1


# ── Nach den Mutationsproben Runde 6 ───────────────────────────────────

def test_fehlender_ordner_bleibt_in_der_liste(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.mod_list_io import (
            write_global_modlist, ensure_profile_modlists, read_profile_modlist)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        for n in ("A", "B"):
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, ["A", "Weg", "B"])
        ensure_profile_modlists(profiles)
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        ergebnis["liste"] = read_profile_modlist(profiles / "Default")
    """)
    assert ergebnis["liste"] == ["A", "Weg", "B"]

def test_folgen_der_datei_behaelt_ungelistetes_und_nummeriert(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from pathlib import Path
        from anvil.core.mod_list_io import (
            write_global_modlist, ensure_profile_modlists, write_profile_modlist)
        inst = Path.home() / "inst"
        profiles = inst / ".profiles"
        (profiles / "Default").mkdir(parents=True)
        for n in ("A", "B", "C"):
            (inst / ".mods" / n).mkdir(parents=True)
        write_global_modlist(profiles, ["A", "B", "C"])
        ensure_profile_modlists(profiles)
        fenster._current_instance_path = inst
        fenster._current_profile_path = profiles / "Default"
        fenster._reload_mod_list()
        write_profile_modlist(profiles / "Default", ["C", "A"])  # B steht nicht drin
        fenster._follow_order_on_disk()
        ergebnis["namen"] = [e.name for e in fenster._current_mod_entries]
        ergebnis["prio"] = [e.priority for e in fenster._current_mod_entries]
    """)
    assert ergebnis["namen"] == ["C", "A", "B"]
    assert ergebnis["prio"] == [0, 1, 2]

def test_ohne_vorgaenger_in_der_gruppe_oben():
    assert place_like(["A_separator", "B_separator", "x"],
                      ["A_separator", "x", "B_separator", "m"], ["m"]) == [
        "A_separator", "B_separator", "m", "x"]

def test_trenner_fehlt_im_ziel():
    assert place_like(["S1_separator", "x"],
                      ["S1_separator", "K_separator", "m"], ["m"]) == [
        "S1_separator", "m", "x"]


def _geteilter_trenner():
    from anvil.models.mod_list_model import COL_NAME, ModListModel, ModRow
    model = ModListModel()
    model.set_mods([ModRow(True, "Grafik", folder_name="Grafik_separator",
                           is_separator=True, is_shared=True)])
    return model, model.index(0, COL_NAME)

def test_geteilter_trenner_gedaempft(app):
    model, index = _geteilter_trenner()
    assert isinstance(model.data(index, Qt.ItemDataRole.ForegroundRole), QBrush)

def test_trenner_malt_mit_vorgabefarbe(app):
    from anvil.widgets._mod_list.delegates import GroupNameDelegate
    model, index = _geteilter_trenner()
    farben = []
    class Maler(QPainter):
        def setPen(self, pen):
            if isinstance(pen, QPen):
                farben.append(pen.color().name())
            super().setPen(pen)
    img = QImage(300, 30, QImage.Format.Format_ARGB32)
    p = Maler(img)
    try:
        opt = QStyleOptionViewItem()
        opt.rect = QRect(0, 0, 300, 30)
        GroupNameDelegate()._paint_separator_modern(p, opt, index)
    finally:
        p.end()
    assert farben[-1] == model.data(index, Qt.ItemDataRole.ForegroundRole).color().name()


# ── Runde 7: zusammen Verschobenes behält seine Reihenfolge ───────────

_AUFBAU_ZWEI_MODS = """
from pathlib import Path
from PySide6.QtCore import Qt, QModelIndex
from anvil.core import mod_owners as mo, shared_mods as sm
from anvil.core.mod_list_io import (
    write_global_modlist, read_active_mods, write_active_mods, read_profile_modlist)
inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["Allgemein_separator", "Gem",
         "Grafik_separator", "d0", "v1", "d2", "v3",
         "Solo_separator", "S1"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"Gem", "d0", "d2"})
write_active_mods(profiles / "Vanilla", {"Gem", "v1", "v3"})
write_active_mods(profiles / "Solo", {"Gem", "S1"})
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')
getrennt = [False]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
getrennt[0] = True
fenster._apply_separation_change(False)
fenster._reload_mod_list()
def wechsel(p):
    fenster._write_current_modlist()
    fenster._current_profile_path = profiles / p
    fenster._reload_mod_list()
def ziehen(name, zeile):
    z = zeilen()
    mime = model.mimeData([model.index(z.index(name), 0)])
    return model.dropMimeData(mime, Qt.DropAction.MoveAction, zeile, 0, QModelIndex())
"""


def test_zwei_mods_drehen_sich(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_ZWEI_MODS + """
ergebnis["owners0"] = mo.load_owners(profiles)
ergebnis["vanilla_zeilen0"] = zeilen()
wechsel("Default")
ergebnis["default_zeilen0"] = zeilen()
ergebnis["ok"] = ziehen("d2", zeilen().index("d0"))
ergebnis["default_zeilen1"] = zeilen()
ergebnis["default_1"] = read_profile_modlist(profiles / "Default")
wechsel("Vanilla")
z = zeilen()
ergebnis["vanilla_1"] = read_profile_modlist(profiles / "Vanilla")
fenster._ctx_move_to_profile([z.index("v1"), z.index("v3")], "Default")
ergebnis["default_2"] = read_profile_modlist(profiles / "Default")
ergebnis["default_aktiv"] = sorted(read_active_mods(profiles / "Default"))
wechsel("Default")
ergebnis["default_zeilen2"] = zeilen()
""")
    for k, v in e.items():
        print(k, v)
    v = e["vanilla_1"]; d = e["default_2"]
    assert v.index("v1") < v.index("v3")
    assert d.index("v1") < d.index("v3")


# ── Runde 7: zusammen Verschobenes behält seine Reihenfolge ───────────

_AUFBAU_ZWEI_TRENNER = """
from pathlib import Path
from PySide6.QtCore import Qt, QModelIndex
from anvil.core import mod_owners as mo, shared_mods as sm
from anvil.core.mod_list_io import (
    write_global_modlist, read_active_mods, write_active_mods, read_profile_modlist)
inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["X_separator", "dx", "vx", "A_separator", "a1",
         "Y_separator", "dy", "vy", "B_separator", "b1"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"dx", "dy"})
write_active_mods(profiles / "Vanilla", {"vx", "a1", "vy", "b1"})
write_active_mods(profiles / "Solo", set())
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')
getrennt = [False]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()
def zeilen():
    return [r.folder_name for r in model._rows]
getrennt[0] = True
fenster._apply_separation_change(False)
fenster._reload_mod_list()
def wechsel(p):
    fenster._write_current_modlist()
    fenster._current_profile_path = profiles / p
    fenster._reload_mod_list()
def ziehen(name, zeile):
    z = zeilen()
    mime = model.mimeData([model.index(z.index(name), 0)])
    return model.dropMimeData(mime, Qt.DropAction.MoveAction, zeile, 0, QModelIndex())
"""


def test_zwei_trenner_drehen_sich(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_ZWEI_TRENNER + """
ergebnis["owners0"] = mo.load_owners(profiles)
ergebnis["vanilla_zeilen0"] = zeilen()
wechsel("Default")
ergebnis["default_zeilen0"] = zeilen()
ergebnis["ok"] = ziehen("Y_separator", 0)
ergebnis["default_1"] = read_profile_modlist(profiles / "Default")
wechsel("Vanilla")
z = zeilen()
ergebnis["vanilla_1"] = read_profile_modlist(profiles / "Vanilla")
fenster._ctx_move_to_profile([z.index("A_separator"), z.index("B_separator")], "Default")
ergebnis["default_2"] = read_profile_modlist(profiles / "Default")
ergebnis["default_aktiv"] = sorted(read_active_mods(profiles / "Default"))
wechsel("Default")
ergebnis["default_zeilen2"] = zeilen()
""")
    for k, v in e.items():
        print(k, v)
    v = e["vanilla_1"]; d = e["default_2"]
    assert v.index("a1") < v.index("b1")
    assert d.index("a1") < d.index("b1")


def test_zusammen_verschobenes_behaelt_seine_reihenfolge():
    """Im Ziel stehen die bleibenden Mods anders als in der Quelle."""
    quelle = ["d0", "v1", "d2", "v3"]
    ziel = ["d2", "d0", "v1", "v3"]
    neu = place_like(ziel, quelle, ["v1", "v3"])
    assert neu.index("v1") < neu.index("v3")
    quelle = ["X_separator", "A_separator", "a1", "Y_separator", "B_separator", "b1"]
    ziel = ["Y_separator", "X_separator", "A_separator", "a1", "B_separator", "b1"]
    neu = place_like(ziel, quelle, ["A_separator", "a1", "B_separator", "b1"])
    assert neu.index("a1") < neu.index("b1")


def test_zufall_verschobene_in_quell_reihenfolge():
    zufall = random.Random(77)
    for _ in range(20000):
        quelle = [f"S{k}_separator" if zufall.random() < 0.4 else f"m{k}"
                  for k in range(zufall.randint(1, 9))]
        names = [n for n in quelle if zufall.random() < 0.5]
        ziel = quelle[:]
        zufall.shuffle(ziel)
        neu = place_like(ziel, quelle, names)
        g_quelle = _gruppen(quelle)
        trenner = [n for n in neu if n in names and n.endswith("_separator")]
        assert trenner == [n for n in quelle if n in trenner]
        for kopf in set(g_quelle.values()):
            mods = [n for n in neu if n in names and g_quelle.get(n) == kopf
                    and not n.endswith("_separator")]
            assert mods == [n for n in quelle if n in mods], (ziel, quelle, names, neu)


# ── Mutationsproben Runde 7 ────────────────────────────────────────────

def test_trenner_wandert_obwohl_sein_vorgaenger_im_ziel_fehlt():
    assert place_like(["A_separator", "a"],
                      ["A_separator", "a", "X_separator", "N_separator", "n"],
                      ["N_separator", "n"]) == ["A_separator", "a", "N_separator", "n"]


def test_trenner_fehlt_im_ziel_naechster_vorgaenger_zaehlt():
    # K fehlt im Ziel: m kommt zu ihrem NAECHSTEN Vorgaenger (S2), nicht zum ersten (S1)
    assert place_like(["S1_separator", "x", "S2_separator", "y"],
                      ["S1_separator", "S2_separator", "K_separator", "m"], ["m"]) == [
        "S1_separator", "x", "S2_separator", "m", "y"]
    # ... und der Vorgaenger darf auch eine Mod sein: m kommt in a's Gruppe, hinter a
    assert place_like(["S1_separator", "S2_separator", "a"],
                      ["S1_separator", "a", "K_separator", "m"], ["m"]) == [
        "S1_separator", "S2_separator", "a", "m"]
