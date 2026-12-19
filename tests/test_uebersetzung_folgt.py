"""Übersetzungen gehen mit ihrer Haupt-Mod an und aus (Marc 15.12.)."""

from anvil.core import translation_follow as TF
from tests.test_uebersetzungs_mods import _AUFBAU

PAARE = {"DE - Texte": "Haupt"}


def test_haupt_aus_nimmt_uebersetzung_mit_und_merkt_sie():
    an, ruht = TF.follow({"DE - Texte"}, PAARE, set())
    assert (an, ruht) == (set(), {"DE - Texte"})
    an, ruht = TF.follow({"Haupt"}, PAARE, ruht)
    assert (an, ruht) == ({"Haupt", "DE - Texte"}, set())


def test_selbst_ausgeschaltete_uebersetzung_bleibt_aus():
    # Haupt-Mod an, Übersetzung selbst aus: bleibt aus, solange die Haupt-Mod an bleibt
    assert TF.follow({"Haupt"}, PAARE, set()) == ({"Haupt"}, set())


def test_nie_angewesene_uebersetzung_geht_mit_der_haupt_mod_an():
    # Marc 17.12.: Haupt-Mod und Übersetzung beide aus (nie an gewesen) --
    # schaltet er die Haupt-Mod an, kommt die Übersetzung mit
    an, ruht = TF.follow(set(), PAARE, set())
    assert (an, ruht) == (set(), {"DE - Texte"})
    assert TF.follow({"Haupt"}, PAARE, ruht) == ({"Haupt", "DE - Texte"}, set())


def test_selbst_aus_kommt_nach_haupt_aus_und_wieder_an_zurueck():
    an, ruht = TF.follow({"Haupt"}, PAARE, set())        # Übersetzung selbst aus
    an, ruht = TF.follow(an - {"Haupt"}, PAARE, ruht)     # Haupt-Mod aus
    assert TF.follow(an | {"Haupt"}, PAARE, ruht) == ({"Haupt", "DE - Texte"}, set())


def test_beides_an_bleibt_und_vergessenes_faellt_weg():
    assert TF.follow({"Haupt", "DE - Texte"}, PAARE, {"DE - Texte", "Weg"}) == \
        ({"Haupt", "DE - Texte"}, set())


def test_kette_folgt_bis_zum_ende():
    kette = {"T2": "T1", "T1": "Orig"}     # T2 zuerst: erst die zweite Runde nimmt sie mit
    an, ruht = TF.follow({"T1", "T2"}, kette, set())
    assert (an, ruht) == (set(), {"T1", "T2"})
    assert TF.follow({"Orig"}, kette, ruht) == ({"Orig", "T1", "T2"}, set())


def test_merkliste_lesen_schreiben_kaputt(tmp_path):
    assert TF.read_resting(tmp_path) == set()
    TF.write_resting(tmp_path, {"B", "A"})
    assert TF.read_resting(tmp_path) == {"A", "B"}
    TF.rename_resting(tmp_path, "A", "C")
    assert TF.read_resting(tmp_path) == {"B", "C"}
    TF.write_resting(tmp_path, set())
    assert not (tmp_path / TF.RESTING_FILE).exists()
    (tmp_path / TF.RESTING_FILE).write_text("{kaputt", encoding="utf-8")
    assert TF.read_resting(tmp_path) == set()
    (tmp_path / TF.RESTING_FILE).write_text('{"a": 1}', encoding="utf-8")
    assert TF.read_resting(tmp_path) == set()


_ZWEI = _AUFBAU + """
from anvil.core.mod_list_io import read_active_mods
from anvil.core import translation_follow as TF
(profiles / "Zweit").mkdir()
ensure_profile_modlists(profiles)
verknuepfe("DE - RedWindows Texte")
fenster._reload_mod_list()
def schalte(name, an):
    i = zeilen().index(name)
    model._rows[i].enabled = an
    fenster._on_mod_toggled(i, an)
def aktiv(p="Default"):
    return sorted(read_active_mods(profiles / p))
"""


def test_haken_an_nie_angewesener_haupt_mod_nimmt_uebersetzung_mit(hauptfenster_prozess):
    # Marc 17.12. (Ripperdoc-Mods): beide nie an, nichts gemerkt -- Haken an der Haupt-Mod
    e = hauptfenster_prozess(_ZWEI + """
write_active_mods(profiles / "Default", {"Andere"})
TF.write_resting(profiles / "Default", set())
fenster._reload_mod_list()
schalte("RedWindows", True)
ergebnis["an"] = (aktiv(), sorted(TF.read_resting(profiles / "Default")))
""")
    assert e["an"] == [["Andere", "DE - RedWindows Texte", "RedWindows"], []]


def test_haken_an_der_haupt_mod(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
schalte("RedWindows", False)
ergebnis["aus"] = (aktiv(), sorted(TF.read_resting(profiles / "Default")))
schalte("RedWindows", True)
ergebnis["an"] = (aktiv(), sorted(TF.read_resting(profiles / "Default")))
# Selbst ausgeschaltet: bleibt aus, solange die Haupt-Mod an bleibt ...
fenster._translation_toggle("DE - RedWindows Texte", False)
ergebnis["selbst"] = aktiv()
# ... und kommt mit, wenn die Haupt-Mod aus und wieder an geht (Marc 17.12.)
schalte("RedWindows", False)
schalte("RedWindows", True)
ergebnis["wieder"] = aktiv()
eintrag = next(x for x in fenster._current_mod_entries if x.name == "DE - RedWindows Texte")
ergebnis["eintrag"] = eintrag.enabled
""")
    assert e["aus"] == [[], ["DE - RedWindows Texte"]]
    assert e["an"] == [["DE - RedWindows Texte", "RedWindows"], []]
    assert e["selbst"] == ["RedWindows"]
    assert e["wieder"] == ["DE - RedWindows Texte", "RedWindows"]
    assert e["eintrag"] is True


def test_reiter_sperrt_ohne_haupt_mod(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
import anvil._mainwindow.translation_follow as TFM
gezeigt = []
TFM.Toast = lambda _p, text, *a, **k: gezeigt.append(text)
fenster._translation_toggle("DE - RedWindows Texte", False)
schalte("RedWindows", False)
ergebnis["geht"] = fenster._translation_toggle("DE - RedWindows Texte", True)
ergebnis["aktiv"] = aktiv()
ergebnis["hinweis"] = gezeigt
""")
    assert e["geht"] is False
    assert e["aktiv"] == []
    assert len(e["hinweis"]) == 1 and "RedWindows" in e["hinweis"][0]


def test_laden_raeumt_alle_profile_auf(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
write_active_mods(profiles / "Zweit", {"DE - RedWindows Texte", "Andere"})
write_active_mods(profiles / "Default", {"DE - RedWindows Texte"})
fenster._tr_backup_for = None
gesichert, logs, deploy = [], [], []
fenster._wardrobe_backup = lambda: gesichert.append(1) or ""
alt_log = fenster._log_panel.add_log
fenster._log_panel.add_log = lambda art, text: (logs.append(text), alt_log(art, text))
fenster._schedule_redeploy = lambda *a: deploy.append(1)
fenster._reload_mod_list()
ergebnis["zweit"] = aktiv("Zweit")
ergebnis["default"] = aktiv()
ergebnis["eintrag"] = next(x.enabled for x in fenster._current_mod_entries
                           if x.name == "DE - RedWindows Texte")
ergebnis["ruht"] = sorted(TF.read_resting(profiles / "Zweit"))
ergebnis["gesichert"] = len(gesichert)
ergebnis["logs"] = [t for t in logs if "Zweit" in t or "Default" in t]
ergebnis["deploy"] = bool(deploy)
# Spiel läuft: der Abgleich (mit Teilen) folgt trotzdem -- er schreibt ja auch
write_active_mods(profiles / "Zweit", {"DE - RedWindows Texte"})
fenster._wardrobe_game_running = lambda: True
fenster._reload_mod_list()
ergebnis["spiel"] = aktiv("Zweit")
# ohne Teilen räumt nur das Laden auf -- das wartet, bis das Spiel aus ist
write_active_mods(profiles / "Zweit", {"DE - RedWindows Texte"})
fenster._shared_available = lambda: False
fenster._reload_mod_list()
ergebnis["spiel_ohne_teilen"] = aktiv("Zweit")
fenster._wardrobe_game_running = lambda: False
fenster._reload_mod_list()
ergebnis["ohne_teilen"] = aktiv("Zweit")
""")
    assert e["zweit"] == ["Andere"]
    assert e["default"] == []
    assert e["eintrag"] is False
    assert e["ruht"] == ["DE - RedWindows Texte"]
    assert e["gesichert"] == 1
    assert len(e["logs"]) == 2
    assert e["deploy"] is True
    assert e["spiel"] == []
    assert e["spiel_ohne_teilen"] == ["DE - RedWindows Texte"]
    assert e["ohne_teilen"] == []


def test_sichtbare_uebersetzung_ohne_haupt_mod(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
import anvil._mainwindow.translation_follow as TFM
gezeigt = []
TFM.Toast = lambda _p, text, *a, **k: gezeigt.append(text)
fenster._translation_toggle("DE - RedWindows Texte", False)
schalte("RedWindows", False)
# Wie eine Übersetzung unter einem anderen Trenner: steht in der Liste
fenster._split_translations = lambda v: v
fenster._refresh_shared_view()
schalte("DE - RedWindows Texte", True)
ergebnis["aktiv"] = aktiv()
ergebnis["ruht"] = sorted(TF.read_resting(profiles / "Default"))
ergebnis["hinweis"] = len(gezeigt)
ergebnis["zeile"] = model._rows[zeilen().index("DE - RedWindows Texte")].enabled
""")
    assert e["aktiv"] == []
    assert e["ruht"] == ["DE - RedWindows Texte"]
    assert e["hinweis"] == 1
    assert e["zeile"] is False


def test_geteilte_uebersetzung_mit_haupt_mod_nimmt_aus_heraus(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
from anvil.core import shared_mods
data = shared_mods.load_shared(profiles)
data.set_targets("DE - RedWindows Texte", ["Zweit"])
shared_mods.save_shared(profiles, data)
fenster._shared_available = lambda: True
# Übersetzung hier absichtlich allein geteilt (alte Daten)
fenster._translations_share_like_main = lambda: False
write_active_mods(profiles / "Zweit", {"Andere"})
fenster._current_profile_path = profiles / "Zweit"
fenster._reload_mod_list()
ergebnis["vorher"] = aktiv("Zweit")
schalte("RedWindows", True)
ergebnis["mit"] = aktiv("Zweit")
# Aus im Reiter nimmt sie jetzt aus dem Profil heraus (kommt nicht wieder)
ergebnis["geht"] = fenster._translation_toggle("DE - RedWindows Texte", False)
fenster._sync_all_profiles()
ergebnis["danach"] = aktiv("Zweit")
""")
    assert e["vorher"] == ["Andere"]
    assert e["mit"] == ["Andere", "DE - RedWindows Texte", "RedWindows"]
    assert e["geht"] is True
    assert e["danach"] == ["Andere", "RedWindows"]


def test_fremdes_profil_bleibt_gemerkt(tmp_path):
    from anvil._mainwindow.translation_follow import _TranslationFollowMixin as M
    from anvil.core.mod_list_io import read_active_mods, write_active_mods

    class F:
        _translation_follow_backup = lambda self: True   # noqa: E731
    write_active_mods(tmp_path, {"Haupt"})
    TF.write_resting(tmp_path, {"DE - Texte"})
    assert M._translations_follow_in(F(), tmp_path, PAARE, {"DE - Texte"}) == set()
    assert read_active_mods(tmp_path) == {"Haupt"}
    assert TF.read_resting(tmp_path) == {"DE - Texte"}
    assert M._translations_follow_in(F(), tmp_path, PAARE) == {"DE - Texte"}
    assert read_active_mods(tmp_path) == {"Haupt", "DE - Texte"}


def test_sicherung_bringt_die_merkliste_mit(tmp_path):
    from anvil.core.backup_io import create_backup_zip, restore_backup_zip
    inst = tmp_path / "inst"
    prof, mods = inst / ".profiles", inst / ".mods"
    (prof / "Default").mkdir(parents=True)
    (prof / "Default" / "active_mods.json").write_text("[]")
    mods.mkdir()
    zip_pfad = tmp_path / "backup_2026_12_15_00_00_00.zip"
    create_backup_zip(zip_pfad, inst, prof, mods)       # ohne Merk-Liste gesichert
    TF.write_resting(prof / "Default", {"DE - Texte"})
    restore_backup_zip(zip_pfad, inst, prof, mods)
    assert TF.read_resting(prof / "Default") == set()
    TF.write_resting(prof / "Default", {"DE - Texte"})
    create_backup_zip(zip_pfad, inst, prof, mods)
    TF.write_resting(prof / "Default", set())
    restore_backup_zip(zip_pfad, inst, prof, mods)
    assert TF.read_resting(prof / "Default") == {"DE - Texte"}


def test_abgeschaltet_vergisst_das_gemerkte(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
schalte("RedWindows", False)
ergebnis["vorher"] = sorted(TF.read_resting(profiles / "Default"))
fenster.instance_manager.load_instance = lambda _n: {"use_translations": "false"}
fenster._reload_mod_list()
ergebnis["nachher"] = sorted(TF.read_resting(profiles / "Default"))
""")
    assert e["vorher"] == ["DE - RedWindows Texte"]
    assert e["nachher"] == []


def test_geteilte_uebersetzung_ohne_haupt_mod_streitet_nicht(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
from anvil.core import shared_mods
data = shared_mods.load_shared(profiles)
data.set_targets("DE - RedWindows Texte", ["Zweit"])
shared_mods.save_shared(profiles, data)
fenster._shared_available = lambda: True
# Übersetzung hier absichtlich allein geteilt (alte Daten)
fenster._translations_share_like_main = lambda: False
write_active_mods(profiles / "Zweit", {"Andere"})
erst = sorted(fenster._sync_all_profiles())
ergebnis["erst"] = (erst, aktiv("Zweit"))
ergebnis["zweit"] = sorted(fenster._sync_all_profiles())
# Haupt-Mod kommt in Zweit an: die Übersetzung mit ihr
write_active_mods(profiles / "Zweit", {"Andere", "RedWindows"})
fenster._sync_all_profiles()
ergebnis["mit"] = aktiv("Zweit")
""")
    assert e["erst"][1] == ["Andere"]
    assert e["zweit"] == []
    assert e["mit"] == ["Andere", "DE - RedWindows Texte", "RedWindows"]


def test_ausgewaehlte_aktivieren_wie_der_haken(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
import anvil._mainwindow.translation_follow as TFM
gezeigt = []
TFM.Toast = lambda _p, text, *a, **k: gezeigt.append(text)
fenster._translation_toggle("DE - RedWindows Texte", False)
schalte("RedWindows", False)
fenster._split_translations = lambda v: v
fenster._refresh_shared_view()
fenster._ctx_enable_selected([zeilen().index("DE - RedWindows Texte")], True)
ergebnis["allein"] = (aktiv(), sorted(TF.read_resting(profiles / "Default")), len(gezeigt))
# Zusammen mit der Haupt-Mod: beide an
fenster._ctx_enable_selected([zeilen().index("DE - RedWindows Texte"),
                              zeilen().index("RedWindows")], True)
ergebnis["zusammen"] = aktiv()
""")
    assert e["allein"] == [[], ["DE - RedWindows Texte"], 1]
    assert e["zusammen"] == ["DE - RedWindows Texte", "RedWindows"]


def test_kein_hin_und_her_bei_jedem_abgleich(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
from anvil.core import shared_mods
data = shared_mods.load_shared(profiles)
data.set_targets("DE - RedWindows Texte", ["Zweit"])
shared_mods.save_shared(profiles, data)
fenster._shared_available = lambda: True
# Übersetzung hier absichtlich allein geteilt (alte Daten)
fenster._translations_share_like_main = lambda: False
write_active_mods(profiles / "Zweit", {"Andere"})
fenster._sync_all_profiles()
logs, deploy = [], []
fenster._log_panel.add_log = lambda art, text: logs.append(text)
fenster._schedule_redeploy = lambda *a: deploy.append(1)
for _ in range(3):
    fenster._sync_all_profiles()
ergebnis["logs"] = [t for t in logs if "Zweit" in t]
ergebnis["deploy"] = len(deploy)
ergebnis["aktiv"] = aktiv("Zweit")
""")
    assert e["logs"] == []
    assert e["deploy"] == 0
    assert e["aktiv"] == ["Andere"]


_GETEILT = _ZWEI + """
from anvil.core import shared_mods
def teile(*namen):
    data = shared_mods.load_shared(profiles)
    for n in namen:
        data.set_targets(n, ["Zweit"])
    shared_mods.save_shared(profiles, data)
fenster._shared_available = lambda: True
# Übersetzung hier absichtlich allein geteilt (alte Daten)
fenster._translations_share_like_main = lambda: False
"""


def test_neu_verknuepft_mit_teilen(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
write_active_mods(profiles / "Default", {"DE - RedWindows Snap", "Andere"})
fenster._reload_mod_list()
def auto():
    if getattr(fenster, "_gelinkt", False):
        return False
    fenster._gelinkt = True
    verknuepfe("DE - RedWindows Snap")
    next(x for x in fenster._current_mod_entries
         if x.name == "DE - RedWindows Snap").translation_of = "RedWindows"
    return True
fenster._translations_auto_link = auto
fenster._reload_mod_list()
ergebnis["aktiv"] = aktiv()
ergebnis["ruht"] = sorted(TF.read_resting(profiles / "Default"))
""")
    assert e["aktiv"] == ["Andere"]
    assert e["ruht"] == ["DE - RedWindows Snap", "DE - RedWindows Texte"]


def test_herausgenommene_uebersetzung_bleibt_draussen(hauptfenster_prozess):
    # Ohne Trennung: in Zweit herausgenommen (Ausnahme) -- Default schaltet die
    # Haupt-Mod aus und wieder an, die Übersetzung bleibt in Zweit aus
    e = hauptfenster_prozess(_GETEILT + """
teile("RedWindows", "DE - RedWindows Texte")
write_active_mods(profiles / "Default", {"RedWindows", "DE - RedWindows Texte"})
fenster._sync_all_profiles()
ergebnis["erst"] = aktiv("Zweit")
fenster._on_profile_changed("Zweit")
app.processEvents()
fenster._translation_toggle("DE - RedWindows Texte", False)
ergebnis["draussen"] = (aktiv("Zweit"), shared_mods.load_shared(profiles).exceptions.get("DE - RedWindows Texte"))
write_active_mods(profiles / "Default", {"DE - RedWindows Texte"})
fenster._sync_all_profiles()
write_active_mods(profiles / "Default", {"RedWindows", "DE - RedWindows Texte"})
fenster._sync_all_profiles()
ergebnis["danach"] = (aktiv("Zweit"), sorted(TF.read_resting(profiles / "Zweit")))
""")
    assert e["erst"] == ["DE - RedWindows Texte", "RedWindows"]
    assert e["draussen"] == [["RedWindows"], ["Zweit"]]
    assert e["danach"] == [["RedWindows"], []]


def test_nicht_mehr_geteilt_folgt_der_haupt_mod(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
teile("DE - RedWindows Texte")
write_active_mods(profiles / "Zweit", {"Andere"})
fenster._sync_all_profiles()
ergebnis["ruht"] = sorted(TF.read_resting(profiles / "Zweit"))
write_active_mods(profiles / "Default", {"RedWindows", "DE - RedWindows Texte"})
write_active_mods(profiles / "Zweit", {"Andere"})
fenster._sync_all_profiles()
data = shared_mods.load_shared(profiles)
data.set_targets("DE - RedWindows Texte", [])
shared_mods.save_shared(profiles, data)
fenster._sync_all_profiles()
# Teilen ganz aus, dann geht in Zweit die Haupt-Mod an
write_active_mods(profiles / "Zweit", {"Andere", "RedWindows"})
fenster._sync_all_profiles()
ergebnis["entteilt"] = aktiv("Zweit")
""")
    assert e["ruht"] == ["DE - RedWindows Texte"]
    # Nicht mehr geteilt, aber Haupt-Mod geht an: die Übersetzung kommt mit (Marc 17.12.)
    assert e["entteilt"] == ["Andere", "DE - RedWindows Texte", "RedWindows"]


def test_hin_und_her_ohne_log_und_ohne_sicherung(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
teile("DE - RedWindows Texte", "Andere")
write_active_mods(profiles / "Default", {"DE - RedWindows Texte", "RedWindows", "Andere"})
write_active_mods(profiles / "Zweit", set())
fenster._sync_all_profiles()
logs, gesichert = [], []
fenster._log_panel.add_log = lambda art, text: logs.append(text)
fenster._wardrobe_backup = lambda: gesichert.append(1) or ""
for an in (False, True, False):
    fenster._tr_backup_for = None       # wie ein neuer Start
    write_active_mods(profiles / "Default",
                      {"DE - RedWindows Texte", "RedWindows"} | ({"Andere"} if an else set()))
    fenster._sync_all_profiles()
ergebnis["logs"] = [t for t in logs if "Zweit" in t]
ergebnis["gesichert"] = len(gesichert)
ergebnis["aktiv"] = aktiv("Zweit")
""")
    assert e["logs"] == []
    assert e["gesichert"] == 0
    assert e["aktiv"] == []


def test_kette_sperrt_nur_was_nicht_mit_angeht(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
import anvil._mainwindow.translation_follow as TFM
TFM.Toast = lambda *a, **k: None
fenster._translation_pairs = lambda: {"DE - RedWindows Snap": "DE - RedWindows Texte",
                                      "DE - RedWindows Texte": "RedWindows"}
for x in fenster._current_mod_entries:
    x.enabled = False
beide = ["RedWindows", "DE - RedWindows Snap"]
TF.write_resting(profiles / "Default", {"DE - RedWindows Texte"})
ergebnis["gemerkt"] = fenster._translations_need_main(beide, also_on=beide)
TF.write_resting(profiles / "Default", set())
ergebnis["selbst_aus"] = fenster._translations_need_main(beide, also_on=beide)
""")
    assert e["gemerkt"] == []
    assert e["selbst_aus"] == ["DE - RedWindows Snap"]


def test_ohne_sicherung_trotzdem_aus(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
teile("DE - RedWindows Texte")
write_active_mods(profiles / "Zweit", {"DE - RedWindows Texte", "RedWindows"})
fenster._sync_all_profiles()
fenster._tr_backup_for = None
logs = []
fenster._log_panel.add_log = lambda art, text: logs.append(text)
fenster._wardrobe_backup = lambda: "Platte voll"
schalte("RedWindows", False)
ergebnis["default"] = (aktiv(), sorted(TF.read_resting(profiles / "Default")))
ergebnis["zweit"] = aktiv("Zweit")
# ohne Sicherung geht nichts wieder an -- erst, wenn sie klappt
schalte("RedWindows", True)
ergebnis["wieder_an"] = aktiv()
ergebnis["warnungen"] = sum("Platte voll" in t for t in logs)
for _ in range(3):              # kein neuer Versuch, keine neue Warnung
    schalte("Andere", True)
    schalte("Andere", False)
ergebnis["danach"] = sum("Platte voll" in t for t in logs)
fenster._wardrobe_backup = lambda: ""
fenster._translation_backup()           # eine andere Sicherung gelingt
fenster._sync_all_profiles()
ergebnis["klappt"] = aktiv()
""")
    assert e["default"] == [[], ["DE - RedWindows Texte"]]
    assert e["zweit"] == ["RedWindows"]   # in Default aus: geteilt aus
    assert e["wieder_an"] == ["RedWindows"]
    assert e["klappt"] == ["DE - RedWindows Texte", "RedWindows"]
    assert e["warnungen"] == 1
    assert e["danach"] == 1


def test_koerper_sperre_zaehlt_nicht_als_mit_an(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
import anvil._mainwindow.translation_follow as TFM
gezeigt = []
TFM.Toast = lambda _p, text, *a, **k: gezeigt.append(text)
fenster._translation_toggle("DE - RedWindows Texte", False)
schalte("RedWindows", False)
fenster._split_translations = lambda v: v
fenster._refresh_shared_view()
fenster._body_family_blocked = lambda namen, only_on=False: [n for n in namen if n == "RedWindows"]
fenster._body_family_toast = lambda *a, **k: None
beide = [zeilen().index("DE - RedWindows Texte"), zeilen().index("RedWindows")]
fenster._ctx_enable_selected(beide, True)
ergebnis["e"] = (aktiv(), sorted(TF.read_resting(profiles / "Default")), len(gezeigt))
""")
    assert e["e"] == [[], ["DE - RedWindows Texte"], 1]


def test_geloeschte_uebersetzung_faellt_aus_der_merkliste(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
TF.write_resting(profiles / "Zweit", {"DE - RedWindows Texte"})
fenster._translations_forget(["DE - RedWindows Texte"])
ergebnis["ruht"] = sorted(TF.read_resting(profiles / "Zweit"))
""")
    assert e["ruht"] == []


def test_neu_verknuepft_ist_nicht_mehr_erzwungen(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
teile("DE - RedWindows Snap")
write_active_mods(profiles / "Default", {"DE - RedWindows Snap", "Andere"})
write_active_mods(profiles / "Zweit", {"DE - RedWindows Snap"})
fenster._current_profile_path = profiles / "Zweit"
fenster._reload_mod_list()
ergebnis["vorher"] = "DE - RedWindows Snap" in fenster._shared_forced
def auto():
    if getattr(fenster, "_gelinkt", False):
        return False
    fenster._gelinkt = True
    verknuepfe("DE - RedWindows Snap")
    next(x for x in fenster._current_mod_entries
         if x.name == "DE - RedWindows Snap").translation_of = "RedWindows"
    return True
fenster._translations_auto_link = auto
fenster._reload_mod_list()
ergebnis["nachher"] = "DE - RedWindows Snap" in fenster._shared_forced
""")
    assert e["vorher"] is True
    assert e["nachher"] is False


def test_andere_geteilte_uebersetzung_umschalten_ohne_log(hauptfenster_prozess):
    e = hauptfenster_prozess(_GETEILT + """
write_meta_ini(inst / ".mods" / "DE - RedWindows Snap", {"translationOf": "Andere",
                                                         "translationLang": "de"})
fenster._reload_mod_list()
teile("DE - RedWindows Texte", "DE - RedWindows Snap")
write_active_mods(profiles / "Default",
                  {"DE - RedWindows Texte", "RedWindows", "DE - RedWindows Snap", "Andere"})
write_active_mods(profiles / "Zweit", {"Andere"})
fenster._sync_all_profiles()
logs = []
fenster._log_panel.add_log = lambda art, text: logs.append(text)
for snap in (False, True):
    write_active_mods(profiles / "Default", {"DE - RedWindows Texte", "RedWindows", "Andere"}
                      | ({"DE - RedWindows Snap"} if snap else set()))
    fenster._sync_all_profiles()
    ergebnis[f"snap_{snap}"] = aktiv("Zweit")
ergebnis["logs"] = [t for t in logs if "Zweit" in t]
""")
    assert e["snap_False"] == ["Andere"]
    assert e["snap_True"] == ["Andere", "DE - RedWindows Snap"]
    assert e["logs"] == []


def test_geloest_faellt_aus_der_merkliste(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
verknuepfe("DE - RedWindows Snap")    # eine andere Verknüpfung bleibt
fenster._reload_mod_list()
schalte("RedWindows", False)
ergebnis["vorher"] = sorted(TF.read_resting(profiles / "Default"))
fenster._translation_unlink("DE - RedWindows Texte")
ergebnis["nachher"] = sorted(TF.read_resting(profiles / "Default"))
# Haupt-Mod gelöscht: die gelöste Übersetzung fällt auch heraus
TF.write_resting(profiles / "Zweit", {"DE - RedWindows Snap"})
fenster._translations_forget(["RedWindows"])
ergebnis["haupt_weg"] = sorted(TF.read_resting(profiles / "Zweit"))
""")
    assert e["vorher"] == ["DE - RedWindows Snap", "DE - RedWindows Texte"]
    assert e["nachher"] == ["DE - RedWindows Snap"]
    assert e["haupt_weg"] == []


def test_kette_bleibt_zu_wenn_ein_glied_aus_bleibt(tmp_path):
    from anvil._mainwindow.translation_follow import _TranslationFollowMixin as M
    from anvil.core.mod_list_io import read_active_mods, write_active_mods
    kette = {"Snap": "Texte", "Texte": "Haupt"}

    class F:
        _translation_follow_backup = lambda self: True   # noqa: E731
    # Texte gehört einem anderen Profil: Snap darf nicht an
    write_active_mods(tmp_path, {"Haupt"})
    TF.write_resting(tmp_path, {"Texte", "Snap"})
    M._translations_follow_in(F(), tmp_path, kette, {"Texte"})
    assert read_active_mods(tmp_path) == {"Haupt"}
    assert TF.read_resting(tmp_path) == {"Texte", "Snap"}
    # Sicherung gescheitert: Texte geht nicht an, also auch Snap aus
    F._translation_follow_backup = lambda self: False
    write_active_mods(tmp_path, {"Haupt", "Snap"})
    TF.write_resting(tmp_path, {"Texte"})
    M._translations_follow_in(F(), tmp_path, kette)
    assert read_active_mods(tmp_path) == {"Haupt"}
    assert TF.read_resting(tmp_path) == {"Texte", "Snap"}


def test_gemerkt_im_anderen_profil_zaehlt_nicht_als_mit_an(hauptfenster_prozess):
    e = hauptfenster_prozess(_ZWEI + """
import anvil._mainwindow.translation_follow as TFM
gezeigt = []
TFM.Toast = lambda _p, text, *a, **k: gezeigt.append(text)
fenster._translation_pairs = lambda: {"DE - RedWindows Snap": "DE - RedWindows Texte",
                                      "DE - RedWindows Texte": "RedWindows"}
for x in fenster._current_mod_entries:
    x.enabled = x.name == "RedWindows"
TF.write_resting(profiles / "Default", {"DE - RedWindows Texte"})
ergebnis["frei"] = fenster._translations_need_main(["DE - RedWindows Snap"])
fenster._owner_forbidden = {"DE - RedWindows Texte"}
ergebnis["fremd"] = fenster._translations_need_main(["DE - RedWindows Snap"])
ergebnis["hinweise"] = len(gezeigt)
""")
    assert e["frei"] == []
    assert e["fremd"] == ["DE - RedWindows Snap"]
    assert e["hinweise"] == 1


def test_gescheiterte_sicherung_je_instanz_gemerkt(tmp_path):
    from anvil._mainwindow.translation_follow import _TranslationFollowMixin as M
    versuche = []

    class F(M):
        _tr_backup_for = None

        def _translation_backup(self, failed=None):
            versuche.append(self._current_instance_path)
            return False
    f = F()
    for inst in ("A", "A", "B", "A", "B"):
        f._current_instance_path = inst
        assert f._translation_follow_backup() is False
    assert versuche == ["A", "B"]


def test_gelungene_sicherung_hebt_das_scheitern_auf(tmp_path):
    from anvil._mainwindow.translation_follow import _TranslationFollowMixin as M
    from anvil._mainwindow.translations import _TranslationsMixin as T
    klappt = {"A": False, "B": True}

    class Log:
        add_log = lambda self, *a: None   # noqa: E731

    class F(M, T):
        _log_panel = Log()

        def _wardrobe_backup(self):
            return "" if klappt[self._current_instance_path] else "Platte voll"
    f = F()
    f._current_instance_path = "A"
    ergebnis = [f._translation_follow_backup()]
    klappt["A"] = True
    ergebnis.append(f._translation_backup())          # andere Sicherung in A gelingt
    f._current_instance_path = "B"
    ergebnis.append(f._translation_follow_backup())
    f._current_instance_path = "A"
    ergebnis.append(f._translation_follow_backup())   # zurück in A
    assert ergebnis == [False, True, True, True]
