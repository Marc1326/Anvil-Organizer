"""Mods ganz nach oben/unten, schnelles Scrollen beim Ziehen, neue Mods oben (Marc 13.12.)."""

from anvil.core.mod_list_io import catch_all_position
from anvil.widgets._mod_list.tree import auto_scroll_speed
from tests.test_reihenfolge_runde6 import _AUFBAU_RECHTSKLICK


def test_neu_oben_direkt_unter_den_auffang_trenner():
    order = ["A_separator", "a", "Neu_separator", "x", "y", "B_separator"]
    assert catch_all_position(order, "Neu_separator") == 5
    assert catch_all_position(order, "Neu_separator", top=True) == 3
    assert catch_all_position(["a"], "", top=True) == 0
    assert catch_all_position(["a"], "") == 1


def test_scrollen_am_rand_schnell_in_der_mitte_nicht():
    h = 800
    assert auto_scroll_speed(400, h) == 0
    assert auto_scroll_speed(0, h) <= -h // 4          # ganz oben: eine Viertel-Seite
    assert auto_scroll_speed(h, h) >= h // 4
    # langsam anfangen, zum Rand hin schneller
    assert 0 > auto_scroll_speed(70, h) > auto_scroll_speed(30, h) > auto_scroll_speed(0, h)
    assert auto_scroll_speed(-20, h) == auto_scroll_speed(0, h)


def test_ganz_nach_oben_und_unten(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_RECHTSKLICK + """
def echt():
    d, t = {}, None
    for r in model._rows:
        if r.is_separator:
            t = r.folder_name; d[t] = 0
        elif t: d[t] += 1
    return d
z = zeilen()
fenster._ctx_move_to_edge([z.index("B1"), z.index("A2")], top=True)
ergebnis["oben"] = zeilen()
ergebnis["zaehler"] = (zaehler(), echt())
fenster._ctx_move_to_edge([zeilen().index("A1")], top=False)
ergebnis["unten"] = zeilen()
# Ein Trenner nimmt seine Mods mit
fenster._ctx_move_to_edge([zeilen().index("Allgemein_separator")], top=True)
ergebnis["trenner"] = zeilen()
ergebnis["gespeichert"] = read_profile_modlist(profiles / "Vanilla", profiles)
""")
    oben = e["oben"]
    assert oben[:2] == ["A2", "B1"]
    assert e["zaehler"][0] == e["zaehler"][1]
    assert e["unten"][-1] == "A1"
    t = e["trenner"]
    # … und bleibt unter den freien Mods, sonst naehme er sie auf
    assert t[:4] == ["A2", "B1", "Allgemein_separator", "Gemeinsam"]
    assert e["gespeichert"].index("A2") < e["gespeichert"].index("A_separator")


def test_neue_mods_oben_mit_einstellung(hauptfenster_prozess):
    e = hauptfenster_prozess(_AUFBAU_RECHTSKLICK + """
fenster._settings().setValue("ModList/new_mods_top", True)
for n in ("Neu1", "Neu2"):
    (inst / ".mods" / n).mkdir()
    fenster._add_mod_to_order(n)
ergebnis["oben"] = read_profile_modlist(profiles / "Vanilla", profiles)
fenster._settings().setValue("ModList/new_mods_top", False)
(inst / ".mods" / "Neu3").mkdir()
fenster._add_mod_to_order("Neu3")
ergebnis["unten"] = read_profile_modlist(profiles / "Vanilla", profiles)
""")
    # Ohne Auffang-Trenner (hier keiner): ganz oben bzw. ganz unten
    assert set(e["oben"][:2]) == {"Neu1", "Neu2"}
    assert e["unten"][-1] == "Neu3"


def test_einfuegestelle_oben_reihenfolge_und_update():
    from anvil._mainwindow.separators import _SeparatorsMixin

    class F(_SeparatorsMixin):
        oben = True

        def _new_mods_top(self):
            return self.oben
    f = F()
    order = ["X_separator", "x", "Neu_separator", "y"]
    assert f._catch_all_insert(order, "Neu_separator", None) == 3
    assert f._catch_all_insert(order, "Neu_separator", "y") == 4      # zweite hinter die erste
    assert f._catch_all_insert(order, "Neu_separator", None, update=True) == 4
    f.oben = False
    assert f._catch_all_insert(order, "Neu_separator", None) == 4
