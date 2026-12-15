"""Körper-Knöpfe über der Suche: Klick schaltet den Körper in seinem Profil an
und koppelt Default damit (Experiment)."""

from tests.test_koerperwahl_fenster import _INSTANZ

_KNOEPFE = _INSTANZ + """
from PySide6.QtTest import QTest
from anvil.core.translator import tr
import anvil._mainwindow.body_buttons as BB
BB.Toast = lambda parent, text, *a, **k: toasts.append(text)
fenster._default_intro = lambda ziel: None
fenster._ctx_move_to_profile([zeile(n) for n in ("Hyst EBB", "Hyst EBB RB", "Haut A")], "lx")
warten()
fenster._ctx_move_to_profile([zeile("Solo Body")], "solo")
warten()
(prof / "lx" / "active_mods.json").write_text(json.dumps(["Hyst EBB RB", "Haut A"] + kleidung))
gehe("lx")
gehe("Default")
fenster._wardrobe_put_separator("Kleidung_separator")
warten()
def ruhe():
    warten()
    QTest.qWait(300)
    app.processEvents()
def knoepfe():
    return {t: (k.isEnabled(), k.isChecked(), k.isVisible()) for t, k in fenster._body_buttons.items()}
ruhe()
"""


def test_knopf_schaltet_koerper_und_koppelt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_KNOEPFE + """
fenster.show()
ruhe()
ergebnis["start"] = knoepfe()
ergebnis["lx_start"] = an("lx")
toasts.clear()
fenster._body_buttons["ebb"].click()
ruhe()
ergebnis["lx_ebb"] = an("lx")
ergebnis["gekoppelt"] = fenster._coupled_profile()
ergebnis["offen"] = fenster._current_profile_path.name
ergebnis["toast"] = toasts[-1:] == [tr("body_buttons.done", body="EBB")]
ergebnis["nach_ebb"] = knoepfe()
# Kein Körper installiert: nichts passiert, Meldung
toasts.clear()
fenster._body_button_clicked("eve")
ergebnis["eve_toast"] = toasts == [tr("body_buttons.missing", body="Eve")]
ergebnis["eve_gekoppelt"] = fenster._coupled_profile()
# Spiel läuft: nichts schalten
fenster._game_running = True
toasts.clear()
fenster._body_buttons["solo"].click()
ruhe()
ergebnis["spiel_toast"] = toasts == [tr("body_choice.game_running")]
ergebnis["spiel_gekoppelt"] = fenster._coupled_profile()
ergebnis["spiel_knoepfe"] = knoepfe()["solo"]
fenster._game_running = False
fenster._body_buttons["solo"].click()
ruhe()
ergebnis["solo_an"] = an("solo")
ergebnis["solo_gekoppelt"] = fenster._coupled_profile()
ergebnis["nach_solo"] = knoepfe()
# Klick aufs Profil mit zwei Körpern: kein Fenster mehr
fenster_auf.clear()
fenster._body_choice_on_profile("lx")
ruhe()
ergebnis["fenster"] = len(fenster_auf)
# Körper in der Liste ausgeschaltet: Knopf nicht mehr hervorgehoben
gehe("solo")
ruhe()
fenster._on_mod_toggled(zeile("Solo Body"), False)
ruhe()
ergebnis["solo_body_aus"] = "Solo Body" not in an("solo")
ergebnis["solo_aus_markiert"] = fenster._body_buttons["solo"].isChecked()
""", design="Anvil Cyberpunk")
    # Am Anfang ist nichts gekoppelt; Eve und Angel sind nicht installiert
    assert ergebnis["start"] == {"ebb": [True, False, True], "eve": [False, False, True],
                                 "angel": [False, False, True], "solo": [True, False, True]}
    assert ergebnis["lx_start"] == ["Haut A", "Hyst EBB RB", "Kleid beide", "Rock RB"]
    # EBB an, EBB RB aus, Kleidung schaltet mit; Default gekoppelt, Anvil bleibt in Default
    assert ergebnis["lx_ebb"] == ["Haut A", "Hyst EBB", "Kleid beide", "Rock EBB"]
    assert ergebnis["gekoppelt"] == "lx" and ergebnis["offen"] == "Default"
    assert ergebnis["toast"] is True
    assert ergebnis["nach_ebb"]["ebb"] == [True, True, True]
    assert ergebnis["eve_toast"] is True and ergebnis["eve_gekoppelt"] == "lx"
    assert ergebnis["spiel_toast"] is True and ergebnis["spiel_gekoppelt"] == "lx"
    assert ergebnis["spiel_knoepfe"] == [True, False, True]
    assert ergebnis["solo_an"] == ["Solo Body"]
    assert ergebnis["solo_gekoppelt"] == "solo"
    assert ergebnis["nach_solo"]["solo"] == [True, True, True]
    assert ergebnis["nach_solo"]["ebb"] == [True, False, True]
    assert ergebnis["fenster"] == 0
    assert ergebnis["solo_body_aus"] is True and ergebnis["solo_aus_markiert"] is False


def test_neuer_koerper_macht_knopf_aktiv(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_KNOEPFE + """
ergebnis["vorher"] = knoepfe()["angel"][0]
(mods / "Hyst Angel").mkdir()
archive["Hyst Angel"] = {RUMPF, 1, 3}
with (prof / "modlist.txt").open("a", encoding="utf-8") as f:
    f.write("+Hyst Angel\\n")
fenster._reload_mod_list()
ruhe()
fenster._ctx_move_to_profile([zeile("Hyst Angel")], "lx")
ruhe()
ergebnis["wo"] = wo("Hyst Angel")
ergebnis["nachher"] = knoepfe()["angel"][0]
ergebnis["tip"] = fenster._body_buttons["angel"].toolTip() == tr(
    "body_buttons.tip", body="Angel", profile="lx")
ergebnis["abstand"] = fenster._body_buttons_spacer.sizeHint().width()
fenster._wardrobe_on = lambda: False
fenster._body_buttons_refresh()
ergebnis["abstand_aus"] = fenster._body_buttons_spacer.sizeHint().width()
""", design="Anvil Cyberpunk")
    assert ergebnis == {"vorher": False, "wo": ["lx"], "nachher": True, "tip": True,
                        "abstand": 80, "abstand_aus": 0}


def test_ohne_kaesten_keine_knoepfe(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_KNOEPFE + """
ergebnis["knoepfe"] = hasattr(fenster, "_body_buttons")
fenster._body_buttons_schedule()
fenster._body_buttons_refresh()
# Ohne Knöpfe bleibt das Fenster beim Klick aufs Profil
fenster_auf.clear()
fenster._body_choice_on_profile("lx")
ruhe()
ergebnis["fenster"] = len(fenster_auf)
""")
    assert ergebnis == {"knoepfe": False, "fenster": 1}


def test_koerper_in_zwei_profilen_gekoppeltes_zuerst(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_KNOEPFE + """
(mods / "Hyst EBB Zwei").mkdir()
archive["Hyst EBB Zwei"] = {RUMPF, 1, 4}
with (prof / "modlist.txt").open("a", encoding="utf-8") as f:
    f.write("+Hyst EBB Zwei\\n")
(prof / "lx2").mkdir()
(prof / "lx2" / "active_mods.json").write_text("[]")
fenster._reload_mod_list()
ruhe()
fenster._ctx_move_to_profile([zeile("Hyst EBB Zwei")], "lx2")
ruhe()
ergebnis["wo"] = wo("Hyst EBB Zwei")
fenster._set_coupling("lx2")
ruhe()
lx_vorher = an("lx")
fenster._body_buttons["ebb"].click()
ruhe()
ergebnis["lx2"] = an("lx2")
ergebnis["lx_ebb_aus"] = an("lx") == lx_vorher
ergebnis["gekoppelt"] = fenster._coupled_profile()
""", design="Anvil Cyberpunk")
    assert ergebnis == {"wo": ["lx2"], "lx2": ["Hyst EBB Zwei", "Kleid beide", "Rock EBB"],
                        "lx_ebb_aus": True,
                        "gekoppelt": "lx2"}


_EIGENTUEMER = """
from anvil.core import mod_owners
def gehoert(name, profil):
    o = mod_owners.load_owners(prof)
    if profil == "Default":
        o.pop(name, None)
    else:
        o[name] = profil
    mod_owners.save_owners(prof, o)
def neue_mod(name, nummer):
    (mods / name).mkdir()
    archive[name] = {RUMPF, 1, nummer}
    with (prof / "modlist.txt").open("a", encoding="utf-8") as f:
        f.write(f"+{name}\\n")
"""


def test_knoepfe_sonderfaelle(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_KNOEPFE + _EIGENTUEMER + """
fenster.show()
# EBB nur in Default, in lx nur EBB RB: EBB-Knopf grau mit Hinweis auf Default
gehoert("Hyst EBB", "Default")
fenster._reload_mod_list()
ruhe()
k = fenster._body_buttons["ebb"]
ergebnis["ebb_default"] = (k.isEnabled(), k.toolTip() == tr("body_buttons.in_default", body="EBB"))
gehoert("Hyst EBB", "lx")
# Zwei EBB in lx, die untere ist an: die bleibt
neue_mod("Hyst EBB Alt", 5)
fenster._reload_mod_list()
ruhe()
gehoert("Hyst EBB Alt", "lx")
# An ist die untere der beiden (die obere wäre ohne Vorrang die erste)
reihe = fenster._body_owned("lx")
unten = max(("Hyst EBB", "Hyst EBB Alt"), key=reihe.index)
(prof / "lx" / "active_mods.json").write_text(json.dumps([unten, "Haut A"]))
fenster._reload_mod_list()
ruhe()
fenster._body_buttons["ebb"].click()
ruhe()
ergebnis["zwei_ebb"] = [n for n in an("lx") if n.startswith("Hyst")] == [unten]
ergebnis["zwei_gekoppelt"] = fenster._coupled_profile()
# Alter Solo-Körper im gekoppelten lx (andere Familie): Solo kommt aus „solo“
neue_mod("Solo Body Zwei", 6)
fenster._reload_mod_list()
ruhe()
gehoert("Solo Body Zwei", "lx")
fenster._reload_mod_list()
ruhe()
toasts.clear()
fenster._body_buttons["solo"].click()
ruhe()
ergebnis["solo_aus"] = fenster._coupled_profile(), an("solo"), "Solo Body Zwei" in an("lx")
# Beide Solo-Körper liegen in lx, wo EBB an ist: grau, mit Grund
fenster._set_coupling("lx")
gehoert("Solo Body", "lx")
fenster._reload_mod_list()
ruhe()
k = fenster._body_buttons["solo"]
ergebnis["solo_familie"] = (k.isEnabled(), k.toolTip() == tr("body_buttons.other_family", body="Solo"))
# Koppeln scheitert: Meldung, dass Default nicht verbunden ist
fenster._set_coupling = lambda ziel: False
toasts.clear()
fenster._body_buttons["ebb"].click()
ruhe()
ergebnis["nicht_verbunden"] = toasts[-1:] == [tr("body_buttons.not_linked", body="EBB", profile="lx")]
""", design="Anvil Cyberpunk")
    assert ergebnis["ebb_default"] == [False, True]
    assert ergebnis["zwei_ebb"] is True and ergebnis["zwei_gekoppelt"] == "lx"
    assert ergebnis["solo_aus"] == ["solo", ["Solo Body"], False]
    assert ergebnis["solo_familie"] == [False, True]
    assert ergebnis["nicht_verbunden"] is True


def test_geteilter_koerper_und_sicherung(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_KNOEPFE + _EIGENTUEMER + """
fenster.show()
fenster._set_coupling("lx")
ruhe()
# Ein eigener Angel-Körper in lx
neue_mod("Hyst Angel", 7)
fenster._reload_mod_list()
ruhe()
gehoert("Hyst Angel", "lx")
fenster._reload_mod_list()
ruhe()
ergebnis["angel_vorher"] = fenster._body_buttons["angel"].isEnabled()
# Derselbe Körper liegt noch als eigene Mod in lx2
neue_mod("Hyst EBB Zwei", 8)
(prof / "lx2").mkdir()
(prof / "lx2" / "active_mods.json").write_text("[]")
fenster._reload_mod_list()
ruhe()
fenster._ctx_move_to_profile([zeile("Hyst EBB Zwei")], "lx2")
ruhe()
ergebnis["zwei_wo"] = wo("Hyst EBB Zwei")
# Hyst EBB kommt aus Default und ist in lx an (wie „In Profilen aktivieren“)
gehoert("Hyst EBB", "Default")
from anvil.core import shared_mods
geteilt = shared_mods.load_shared(prof)
geteilt.set_targets("Hyst EBB", ["lx"])
shared_mods.save_shared(prof, geteilt)
dflt = json.loads((prof / "Default" / "active_mods.json").read_text())
(prof / "Default" / "active_mods.json").write_text(json.dumps(dflt + ["Hyst EBB"]))
fenster._sync_shared_mods()
ruhe()
ergebnis["rb_aus"] = "Hyst EBB RB" not in an("lx") and "Hyst EBB" in an("lx")
k = fenster._body_buttons["ebb"]
ergebnis["ebb"] = (k.isEnabled(), k.isChecked(),
                   k.toolTip() == tr("body_buttons.shared_active", body="EBB"))
a = fenster._body_buttons["angel"]
ergebnis["angel"] = (a.isEnabled(), a.toolTip() == tr("body_buttons.shared_blocks", body="Angel"))
# Sicherung scheitert: Meldung, nichts geschaltet
gehoert("Hyst EBB", "lx")
geteilt.set_targets("Hyst EBB", [])
shared_mods.save_shared(prof, geteilt)
fenster._sync_shared_mods()
ruhe()
vorher = an("lx")
fenster._wardrobe_backup = lambda: "kaputt"
fenster._wr_backup_for = None
toasts.clear()
ziel = "Hyst EBB RB" if "Hyst EBB RB" not in vorher else "Hyst EBB"
fenster._body_apply("lx", ziel)
ruhe()
ergebnis["sicherung"] = (toasts[-1:] == [tr("wardrobe.backup_failed", error="kaputt")], an("lx") == vorher)
""", design="Anvil Cyberpunk")
    assert ergebnis == {"angel_vorher": True, "zwei_wo": ["lx2"], "rb_aus": True, "ebb": [False, True, True],
                        "angel": [False, True], "sicherung": [True, True]}
