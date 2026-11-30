"""Reihenfolge pro Profil: Entscheidungen von Marc nach Runde 7."""

from anvil.core.mod_list_io import place_like

_AUFBAU_A = """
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
         "A_separator", "a1",
         "S_separator", "s_def", "v1",
         "B_separator", "b1"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"Gem", "s_def"})
write_active_mods(profiles / "Vanilla", {"Gem", "a1", "v1", "b1"})
write_active_mods(profiles / "Solo", {"Gem"})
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

_AUFBAU_B = """
from pathlib import Path
from PySide6.QtCore import Qt, QModelIndex
from anvil.core import mod_owners as mo, shared_mods as sm
from anvil.core.mod_list_io import (
    write_global_modlist, read_active_mods, write_active_mods, read_profile_modlist)
inst = Path.home() / "inst"
profiles = inst / ".profiles"
for p in ("Default", "Vanilla", "Solo"):
    (profiles / p).mkdir(parents=True)
order = ["Allgemein_separator", "Gem", "d1",
         "A_separator", "a1",
         "S_separator", "v1", "v2",
         "B_separator", "b1"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"Gem", "d1"})
write_active_mods(profiles / "Vanilla", {"Gem", "a1", "v1", "v2", "b1"})
write_active_mods(profiles / "Solo", {"Gem"})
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

_AUFBAU_GETEILT = """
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
         "A_separator", "A1", "A2", "B_separator", "B1",
         "Solo_separator", "S1", "S2"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"Gemeinsam", "D1"})
write_active_mods(profiles / "Vanilla", {"Gemeinsam", "A1", "A2", "B1"})
write_active_mods(profiles / "Solo", {"Gemeinsam", "S1", "S2"})
(profiles / "profiles_order.json").write_text('["Default", "Vanilla", "Solo"]')
getrennt = [False]
fenster._separation_on = lambda: getrennt[0] and fenster._bg3_installer is None
fenster._current_instance_path = inst
fenster._current_profile_path = profiles / "Vanilla"
fenster._reload_mod_list()
model = fenster._mod_list_view.source_model()
proxy = fenster._mod_list_view._proxy_model
def zeilen():
    return [r.folder_name for r in model._rows]
getrennt[0] = True
fenster._apply_separation_change(False)
fenster._reload_mod_list()
def wechsel(p):
    fenster._write_current_modlist()
    fenster._current_profile_path = profiles / p
    fenster._reload_mod_list()
def ziehen(namen, hinter):
    z = zeilen()
    mime = model.mimeData([model.index(z.index(n), 0) for n in namen])
    ziel = len(z) if hinter is None else z.index(hinter) + 1
    return model.dropMimeData(mime, Qt.DropAction.MoveAction, ziel, 0, QModelIndex())
fehler = []
def pruefen(tag):
    # 1. Speicher == Platte (Reihenfolge, An/Aus)
    eig = [e.name for e in fenster._current_mod_entries if not e.is_foreign]
    platte = read_profile_modlist(fenster._current_profile_path, profiles)
    if eig != platte:
        fehler.append([tag, "order", eig, platte])
    an = {e.name for e in fenster._current_mod_entries if e.enabled and not e.is_foreign}
    an_platte = read_active_mods(fenster._current_profile_path)
    if an != an_platte:
        fehler.append([tag, "active", sorted(an ^ an_platte)])
    # 2. Anzeige ist Teilfolge der Eintraege
    z = zeilen()
    pos = [eig.index(n) for n in z]
    if pos != sorted(pos):
        fehler.append([tag, "anzeige nicht teilfolge", z])
    # 3. Anzeige == sichtbar laut owner_hidden
    hidden = getattr(fenster, "_owner_hidden", set())
    erwartet = [n for n in eig if n not in hidden]
    erwartet = [n for n in erwartet if n in set(z) or n not in set(z)]
    for n in z:
        if n in hidden:
            fehler.append([tag, "versteckt aber angezeigt", n])
    # 4. Kinderzahlen
    t = None; echt = {}
    for r in model._rows:
        if r.is_separator:
            t = r.folder_name; echt[t] = 0
        elif t: echt[t] += 1
    zahl = {r.folder_name: r.child_count for r in model._rows if r.is_separator}
    if zahl != echt:
        fehler.append([tag, "child_count", zahl, echt])
    # 5. Proxy-Eintraege passen zu Zeilen
    pe = getattr(proxy, "_mod_entries", None)
    if pe is not None and [e.name for e in pe] != z:
        fehler.append([tag, "proxy entries", [e.name for e in pe], z])
    # 6. Besitz: sichtbare Mods gehoeren dem Profil (oder Default geteilt)
    ergebnis.setdefault("log", []).append([tag, fenster._current_profile_path.name, z])
"""


def test_trenner_mit_eingeschalteten_mods_im_ziel_bleibt_stehen():
    ziel = ["S_separator", "s_def", "Allg_separator", "Gem", "A_separator", "a1"]
    quelle = ["Allg_separator", "Gem", "A_separator", "a1", "S_separator", "v1"]
    neu = place_like(ziel, quelle, ["S_separator", "v1"], {"s_def", "Gem", "a1"})
    assert neu == ["S_separator", "v1", "s_def", "Allg_separator", "Gem",
                   "A_separator", "a1"]
    # Was unter ihm steht, ist im Ziel aus: er kommt an seinen Platz aus der Quelle
    neu = place_like(ziel, quelle, ["S_separator", "v1"], {"Gem", "a1"})
    assert neu == ["Allg_separator", "Gem", "A_separator", "a1", "S_separator",
                   "v1", "s_def"]


def _an_reihenfolge(liste, an, ohne):
    return [n for n in liste if n in an and n != ohne]


def test_default_nach_vanilla_aendert_dort_nichts(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_A + """
ergebnis["owners0"] = mo.load_owners(profiles)
ergebnis["vanilla_zeilen0"] = zeilen()
ergebnis["vanilla_0"] = read_profile_modlist(profiles / "Vanilla")
wechsel("Default")
ergebnis["default_zeilen0"] = zeilen()
ergebnis["ok"] = ziehen("S_separator", 0)
fenster._write_current_modlist()
ergebnis["default_1"] = read_profile_modlist(profiles / "Default")
ergebnis["default_zeilen1"] = zeilen()
ergebnis["vanilla_1"] = read_profile_modlist(profiles / "Vanilla")
fenster._ctx_move_to_profile([zeilen().index("S_separator")], "Vanilla")
ergebnis["vanilla_2"] = read_profile_modlist(profiles / "Vanilla")
ergebnis["vanilla_aktiv"] = sorted(read_active_mods(profiles / "Vanilla"))
wechsel("Vanilla")
ergebnis["vanilla_zeilen2"] = zeilen()
""")
    an = set(e["vanilla_aktiv"])
    assert (_an_reihenfolge(e["vanilla_1"], an, "s_def")
            == _an_reihenfolge(e["vanilla_2"], an, "s_def"))


def test_vanilla_nach_default_aendert_dort_nichts(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_B + """
ergebnis["owners0"] = mo.load_owners(profiles)
fenster._ctx_move_to_profile([zeilen().index("v2")], "Default")
wechsel("Default")
ergebnis["default_zeilen1"] = zeilen()
ergebnis["default_1"] = read_profile_modlist(profiles / "Default")
wechsel("Vanilla")
ergebnis["ok"] = ziehen("S_separator", 0)
ergebnis["vanilla_zeilen2"] = zeilen()
z = zeilen()
fenster._ctx_move_to_profile([z.index("S_separator")], "Default")
ergebnis["default_3"] = read_profile_modlist(profiles / "Default")
ergebnis["default_aktiv"] = sorted(read_active_mods(profiles / "Default"))
wechsel("Default")
ergebnis["default_zeilen3"] = zeilen()
""")
    an = set(e["default_aktiv"])
    assert (_an_reihenfolge(e["default_1"], an, "v1")
            == _an_reihenfolge(e["default_3"], an, "v1"))


def test_geteilte_mod_wird_ausserhalb_von_default_nicht_angeboten(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_GETEILT + """
data = sm.load_shared(profiles)
data.separators["Allgemein_separator"] = ["Vanilla"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
z = zeilen()
ergebnis["zeilen"] = z
ergebnis["geteilt"] = sorted(getattr(fenster, "_shared_namen", set()))
zeile = z.index("D1")
ergebnis["menue_eintraege"] = [x.name for x in fenster._move_entries([zeile])]
ergebnis["menue_ziele"] = fenster._move_targets()
vorher = fenster._log_panel.findChildren(object).__len__()
logs = []
orig = fenster._log_panel.add_log
fenster._log_panel.add_log = lambda *a, **k: (logs.append(a), orig(*a, **k))
fenster._ctx_move_to_profile([zeile], "Default")
ergebnis["logs"] = [list(map(str, a)) for a in logs]
""")
    assert "D1" in e["geteilt"]
    assert e["menue_eintraege"] == []
    assert e["logs"] == []


def test_default_trenner_ueber_geteiltem_wird_nicht_angeboten(hauptfenster_prozess):
    """Nur die Mod darunter ist geteilt, der Trenner gehoert Default --
    "Nach Default verschieben" haette still nichts getan."""
    e = hauptfenster_prozess(_AUFBAU_GETEILT + """
ergebnis["owners"] = mo.load_owners(profiles)
data = sm.load_shared(profiles)
ergebnis["shared0"] = [data.separators, data.mods]
data.mods["D1"] = ["Vanilla"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
z = zeilen()
ergebnis["zeilen"] = z
ergebnis["is_shared"] = {r.folder_name: r.is_shared for r in model._rows}
ergebnis["geteilt"] = sorted(fenster._shared_namen)
zeile = z.index("Allgemein_separator")
ergebnis["menue_eintraege"] = [x.name for x in fenster._move_entries([zeile])]
ergebnis["ziele"] = fenster._move_targets()
logs = []
orig = fenster._log_panel.add_log
fenster._log_panel.add_log = lambda *a, **k: (logs.append(a), orig(*a, **k))
vorher = {p: read_profile_modlist(profiles / p, profiles) for p in ("Default","Vanilla")}
fenster._ctx_move_to_profile([zeile], "Default")
ergebnis["logs"] = [list(map(str, a)) for a in logs]
ergebnis["owners2"] = mo.load_owners(profiles)
ergebnis["unveraendert"] = all(vorher[p] == read_profile_modlist(profiles / p, profiles) for p in vorher)
ergebnis["zeilen2"] = zeilen()
""")
    assert "Allgemein_separator" in e["zeilen"]
    assert e["menue_eintraege"] == []
    assert e["unveraendert"]


# ── Runde 8: aus Default Geteiltes behält beim Verschieben seinen Platz ─

_AUFBAU_R8 = """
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
         "G_separator", "d1", "v1",
         "B_separator", "b1"]
for n in order:
    (inst / ".mods" / n).mkdir(parents=True)
write_global_modlist(profiles, order)
write_active_mods(profiles / "Default", {"Gem", "d1"})
write_active_mods(profiles / "Vanilla", {"Gem", "v1", "b1"})
write_active_mods(profiles / "Solo", {"Gem"})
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
"""

def _an_r8(liste, an):
    return [n for n in liste if n in an]

def test_einzeln_geteilt_nach_vanilla(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_R8 + """
ergebnis["owners0"] = mo.load_owners(profiles)
wechsel("Default")
data = sm.load_shared(profiles)
data.mods["d1"] = ["Vanilla"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
ergebnis["vanilla_1"] = read_profile_modlist(profiles / "Vanilla")
ergebnis["vanilla_aktiv1"] = sorted(read_active_mods(profiles / "Vanilla"))
z = zeilen()
ergebnis["default_zeilen"] = z
ergebnis["menue"] = [x.name for x in fenster._move_entries([z.index("d1")])]
fenster._ctx_move_to_profile([z.index("d1")], "Vanilla")
ergebnis["vanilla_2"] = read_profile_modlist(profiles / "Vanilla")
ergebnis["vanilla_aktiv2"] = sorted(read_active_mods(profiles / "Vanilla"))
ergebnis["owners2"] = mo.load_owners(profiles)
wechsel("Vanilla")
ergebnis["vanilla_zeilen3"] = zeilen()
ergebnis["vanilla_3"] = read_profile_modlist(profiles / "Vanilla")
""")
    print(e)
    an = set(e["vanilla_aktiv1"])
    assert "d1" in an
    assert _an_r8(e["vanilla_1"], an) == _an_r8(e["vanilla_3"], an)

def test_geteilter_trenner_nach_vanilla(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_R8 + """
ergebnis["owners0"] = mo.load_owners(profiles)
wechsel("Default")
data = sm.load_shared(profiles)
data.separators["G_separator"] = ["Vanilla"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
ergebnis["vanilla_1"] = read_profile_modlist(profiles / "Vanilla")
ergebnis["vanilla_aktiv1"] = sorted(read_active_mods(profiles / "Vanilla"))
ergebnis["default_1"] = read_profile_modlist(profiles / "Default")
z = zeilen()
ergebnis["default_zeilen"] = z
fenster._ctx_move_to_profile([z.index("G_separator")], "Vanilla")
ergebnis["vanilla_2"] = read_profile_modlist(profiles / "Vanilla")
ergebnis["vanilla_aktiv2"] = sorted(read_active_mods(profiles / "Vanilla"))
ergebnis["owners2"] = mo.load_owners(profiles)
wechsel("Vanilla")
ergebnis["vanilla_zeilen3"] = zeilen()
ergebnis["vanilla_3"] = read_profile_modlist(profiles / "Vanilla")
""")
    print(e)
    an = set(e["vanilla_aktiv1"])
    assert _an_r8(e["vanilla_1"], an) == _an_r8(e["vanilla_3"], an)


def test_eigene_mod_unter_geteiltem_trenner_nach_default(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_R8.replace('"G_separator", "d1", "v1",', '"G_separator", "d1", "v1", "v2",').replace('{"Gem", "v1", "b1"}', '{"Gem", "v1", "v2", "b1"}') + """
wechsel("Default")
data = sm.load_shared(profiles)
data.separators["G_separator"] = ["Vanilla"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
wechsel("Vanilla")
ergebnis["owners0"] = mo.load_owners(profiles)
ergebnis["vanilla_zeilen1"] = zeilen()
ergebnis["vanilla_1"] = read_profile_modlist(profiles / "Vanilla")
ergebnis["vanilla_aktiv1"] = sorted(read_active_mods(profiles / "Vanilla"))
z = zeilen()
ergebnis["menue"] = [x.name for x in fenster._move_entries([z.index("v1")])]
fenster._ctx_move_to_profile([z.index("v1")], "Default")
ergebnis["vanilla_zeilen2"] = zeilen()
ergebnis["vanilla_2"] = read_profile_modlist(profiles / "Vanilla")
ergebnis["vanilla_aktiv2"] = sorted(read_active_mods(profiles / "Vanilla"))
ergebnis["default_2"] = read_profile_modlist(profiles / "Default")
ergebnis["owners2"] = mo.load_owners(profiles)
ergebnis["shared2"] = {k: v for k, v in sm.load_shared(profiles).__dict__.items()
                      if k != "default_on"}
""")
    for k, v in e.items(): print(k, v)
    an = set(e["vanilla_aktiv1"])
    assert _an_r8(e["vanilla_1"], an) == _an_r8(e["vanilla_2"], an)


def test_geteilter_trenner_mit_eigenen_mods_wird_nicht_angeboten(hauptfenster_prozess):
    # Ausserhalb von Default: ein aus Default geteilter Trenner bietet
    # "Nach Default verschieben" nicht an -- auch wenn eigene Mods unter ihm stehen
    e = hauptfenster_prozess(_AUFBAU_R8 + """
wechsel("Default")
data = sm.load_shared(profiles)
data.separators["G_separator"] = ["Vanilla"]
sm.save_shared(profiles, data)
fenster._reload_mod_list()
wechsel("Vanilla")
ergebnis["owners"] = mo.load_owners(profiles)
z = zeilen()
ergebnis["geteilt"] = model._rows[z.index("G_separator")].is_shared
ergebnis["menue"] = [x.name for x in fenster._move_entries([z.index("G_separator")])]
""")
    assert e["owners"].get("v1") == "Vanilla"
    assert e["geteilt"]
    assert e["menue"] == []


def test_geteilte_mod_laesst_sich_im_zielprofil_ziehen(hauptfenster_prozess):
    """Marc 30.11.: eine aus Default geteilte (graue) Mod in Vanilla nach oben
    ziehen -- sie bleibt dort, auch nach dem Neuladen, und bleibt an."""
    e = hauptfenster_prozess(_AUFBAU_A + """
data = sm.load_shared(profiles)
data.mods["s_def"] = ["Vanilla"]
sm.save_shared(profiles, data)
fenster._sync_shared_mods()
fenster._reload_mod_list()
ergebnis["vorher"] = zeilen()
ergebnis["geteilt"] = sorted(getattr(fenster, "_shared_namen", set()))
quelle = model.index(zeilen().index("s_def"), 0)
ansicht = fenster._mod_list_view
proxy = ansicht._tree.model() if hasattr(ansicht, "_tree") else ansicht.model()
ergebnis["ziehbar"] = bool(proxy.flags(proxy.mapFromSource(quelle))
                           & Qt.ItemFlag.ItemIsDragEnabled)
ergebnis["gezogen"] = bool(ziehen("s_def", zeilen().index("a1")))
fenster._on_mods_reordered()
ergebnis["nachher"] = zeilen()
wechsel("Solo")
wechsel("Vanilla")
ergebnis["neu_geladen"] = zeilen()
ergebnis["datei"] = read_profile_modlist(profiles / "Vanilla", profiles)
ergebnis["aktiv"] = sorted(read_active_mods(profiles / "Vanilla"))
ergebnis["default"] = read_profile_modlist(profiles / "Default", profiles)
""")
    assert "s_def" in e["geteilt"]
    # Neu Geteiltes steht zuerst unten
    assert e["vorher"].index("s_def") > e["vorher"].index("b1")
    assert e["ziehbar"]
    assert e["gezogen"]
    for liste in (e["nachher"], e["neu_geladen"], e["datei"]):
        assert liste.index("s_def") == liste.index("a1") - 1, liste
    assert "s_def" in e["aktiv"]
    # Default behaelt seine eigene Reihenfolge
    assert e["default"].index("s_def") > e["default"].index("S_separator")
