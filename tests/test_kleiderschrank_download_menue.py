"""Download-Menü „In Kleiderschrank installieren“: Fach wählen oder automatisch."""

from anvil.core import wardrobe_new as N
from tests.test_kleiderschrank_beim_installieren import _FENSTER

_WUNSCH = _FENSTER + """
from anvil.core import wardrobe as W
def wuenschen(fach, *namen, ersetzt=()):
    def _installiert(_pfade):
        fenster._installed_now = [*namen, *ersetzt]
        installieren(*namen)
    fenster._on_downloads_install = _installiert
    fenster._install_to_wardrobe(["x.zip"], fach)
    warten()
"""


def test_fach_gewaehlt_nur_der_koerper_bleibt_offen():
    nein = (N.NO, "", "")
    assert N.judge_chosen(nein, ["mod\\x_ebb.mesh"], {"ebb"}) == (N.SURE, "", "")
    assert N.judge_chosen(nein, [], {"ebb"}) == (N.ASK, "", N.WHY_BODY_NAME)
    assert N.judge_chosen((N.ASK, "top", N.WHY_NAME), [], set()) == (N.ASK, "top", N.WHY_BODY)
    assert N.judge_chosen((N.SURE, "top", ""), [], set())[0] == N.SURE


def test_punkt_nur_bei_eingeschaltetem_kleiderschrank(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMenu
from anvil.core.translator import tr
import anvil.widgets._game_panel.download_actions as DA
tafel = fenster._game_panel
tafel._is_separator_row = lambda r: False
tafel._get_dl_archive_path = lambda r: "/x/Anzug.zip"
tafel._get_meta_path = lambda p: None
tafel._read_meta_mod_id = lambda p: None
tafel._is_row_hidden = lambda r: False
class _Idx:
    def row(self): return 0
tafel._dl_table = type("T", (), {"selectedIndexes": lambda s: [_Idx()],
                                 "viewport": lambda s: tafel})()
gesendet, normal = [], []
tafel.install_wardrobe_requested.disconnect()
tafel.install_wardrobe_requested.connect(lambda p, g: gesendet.append([p, g]))
tafel.install_requested.disconnect()
tafel.install_requested.connect(lambda p: normal.append(p))
name = tr("game_panel.install_to_wardrobe")
def klick(text):
    stand = {}
    class _Menue(QMenu):
        def exec(self, _pos):
            unter = next((m for m in self.findChildren(QMenu) if m.title() == name), None)
            stand["da"] = unter is not None
            alle = list(self.actions()) + (list(unter.actions()) if unter else [])
            stand["faecher"] = [a.text() for a in unter.actions() if a.text()] if unter else []
            return next((a for a in alle if a.text() == text), None)
    DA.QMenu = _Menue
    tafel._on_dl_context_menu(QPoint(0, 0))
    return stand
an_ = klick("Oberteile")
klick(tr("game_panel.wardrobe_auto"))
klick(tr("game_panel.install"))
ergebnis["an"] = an_["da"]
ergebnis["faecher"] = an_["faecher"][0] == tr("game_panel.wardrobe_auto") and "Oberteile" in an_["faecher"]
ergebnis["gesendet"] = gesendet
ergebnis["normal"] = normal
daten = im.load_instance("Test")
daten["use_wardrobe"] = False
im.save_instance("Test", daten)
ergebnis["aus"] = klick("")["da"]
""")
    assert ergebnis == {"an": True, "faecher": True, "aus": False, "normal": [["/x/Anzug.zip"]],
                        "gesendet": [[["/x/Anzug.zip"], "Oberteile"], [["/x/Anzug.zip"], ""]]}


def test_gewaehltes_fach_gilt_und_normal_bleibt_wie_es_war(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_WUNSCH + """
neue_mod("Geheimding EBB")
wuenschen("Hosen", "Geheimding EBB")
ergebnis["fach"] = schrank().get("Geheimding EBB")
ergebnis["an"] = "Geheimding EBB" in an("ebb")
neue_mod("Pistole EBB")
installieren("Pistole EBB")
ergebnis["normal"] = "Pistole EBB" in schrank()
ergebnis["gefragt"] = gefragt
""".replace('"Hosen"', 'next(g for _t, g in fenster._wardrobe_download_groups() if g != "Oberteile")')
        + """
ergebnis["fach"] = ergebnis["fach"] not in (None, "Oberteile")
""")
    assert ergebnis == {"fach": True, "an": True, "normal": False, "gefragt": []}


def test_automatisch_erkennt_oder_fragt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_WUNSCH + """
neue_mod("Neues Top EBB", yaml=YAML)
neue_mod("Geheimding EBB")
wuenschen("", "Neues Top EBB", "Geheimding EBB")
ergebnis["schrank"] = schrank()
ergebnis["gefragt"] = gefragt
""")
    assert ergebnis == {"schrank": {"Neues Top EBB": "Oberteile"},
                        "gefragt": [[["Geheimding EBB", ["ask", "", "kind"]]]]}


def test_koerper_unklar_fragt_mit_vorgewaehltem_fach(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_WUNSCH + """
import anvil.dialogs.wardrobe_ask_dialog as AD
zeilen = []
class _Frage(AD.WardrobeAskDialog):
    def __init__(self, p, z, *a, **k):
        super().__init__(p, z, *a, **k)
        zeilen.extend([list(x[:4]) for x in z])
    def exec(self):
        return 0
AD.WardrobeAskDialog = _Frage
del fenster._wardrobe_new_ask
neue_mod("Geheimding")
wuenschen("Oberteile", "Geheimding")
ergebnis["zeilen"] = zeilen
from anvil.core import wardrobe_groups as G
schuhe = G.group_of_kind(fenster._wardrobe_settings(), "feet")
neue_mod("Zweites Ding")
wuenschen(schuhe, "Zweites Ding")
ergebnis["schuhe_fragen_nicht"] = len(zeilen) == 1
ergebnis["schuhe_drin"] = schrank().get("Zweites Ding") == schuhe
ergebnis["schuhe_wo"] = wo("Zweites Ding")
""")
    assert ergebnis == {"zeilen": [["Geheimding", "body", "Oberteile", True]],
                        "schuhe_fragen_nicht": True, "schuhe_drin": True, "schuhe_wo": ["ebb", "eve"]}


def test_ersetzte_mod_kommt_hinein_und_abbrechen_loescht_sie_nicht(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_WUNSCH + """
neue_mod("Alte Mod EBB")
neue_mod("Alte ohne")
installieren("Alte Mod EBB", "Alte ohne")
ergebnis["vorher"] = sorted(schrank())
wuenschen("Oberteile", ersetzt=["Alte Mod EBB", "Alte ohne"])
ergebnis["nachher"] = sorted(schrank())
ergebnis["gefragt"] = [n for f in gefragt for n, _u in f]
fenster._wardrobe_new_cancel(["Alte ohne"])
ergebnis["noch_da"] = (mods / "Alte ohne").is_dir()
""")
    assert ergebnis == {"vorher": [], "nachher": ["Alte Mod EBB"], "gefragt": ["Alte ohne"],
                        "noch_da": True}


def test_im_spiel_wartet_auch_das_gewaehlte_fach(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_WUNSCH + """
fenster._game_running = True
neue_mod("Geheimding EBB")
wuenschen("Oberteile", "Geheimding EBB")
ergebnis["im_spiel"] = schrank()
fenster._game_running = False
fenster._wardrobe_new_apply()
ergebnis["danach"] = schrank()
""")
    assert ergebnis == {"im_spiel": {}, "danach": {"Geheimding EBB": "Oberteile"}}


def test_menue_schreibt_nichts_und_feste_faecher_bleiben_fest(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_WUNSCH + """
datei = prof / "Default" / "wardrobe.json"
gut = json.dumps({"profile_bodies": {"ebb": "ebb", "eve": "eve"}})
datei.write_text("{kaputt")
faecher = fenster._wardrobe_download_groups()
ergebnis["unveraendert"] = datei.read_text()
datei.write_text(gut)
neue_mod("Ding EBB")
wuenschen(faecher[3][1], "Ding EBB")
s = fenster._wardrobe_settings()
ergebnis["art"] = s["kinds"].get(s["mods"]["Ding EBB"])
""")
    assert ergebnis == {"unveraendert": "{kaputt", "art": "feet"}


def test_neu_installiert_nach_dem_loeschen_gilt_wieder_als_neu(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_WUNSCH + """
neue_mod("Jacket X")
wuenschen("Oberteile", ersetzt=["Jacket X"])
fenster._delete_mod_folders(["Jacket X"])
neue_mod("Jacket X")
installieren("Jacket X")
fenster._wardrobe_new_cancel(["Jacket X"])
ergebnis["weg"] = not (mods / "Jacket X").exists()
""")
    assert ergebnis == {"weg": True}


def test_abbrechen_sagt_was_bleibt(monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox

    from anvil.core.translator import tr
    from anvil.dialogs.wardrobe_ask_dialog import WardrobeAskDialog
    app = QApplication.instance() or QApplication([])
    assert app
    texte = []

    def frage(_p, _titel, text, *_a):
        texte.append(text)
        return QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question", frage)
    zeilen = [(n, "body", "", True, set()) for n in ("Alt", "Neu")]
    for z, bleiben in ((zeilen[:1], {"Alt"}), (zeilen, {"Alt"}), (zeilen[1:], set())):
        dlg = WardrobeAskDialog(None, z, [], [], kept=bleiben)
        dlg._cancel()
        dlg.deleteLater()
    weg, bleibt = tr("wardrobe.ask_remove_confirm_one"), tr("wardrobe.ask_replaced")
    assert texte == [f"{tr('wardrobe.ask_skip_confirm')}\n\n{bleibt}", f"{weg}\n\n{bleibt}", weg]


def test_mit_haupt_profil(hauptfenster_prozess):
    skript = _WUNSCH.replace('daten["use_main_profile"] = False', 'daten["use_main_profile"] = True')
    assert skript != _WUNSCH
    ergebnis = hauptfenster_prozess(skript + """
from anvil.core import wardrobe_groups as G
faecher = [g for _t, g in fenster._wardrobe_download_groups()]
s = fenster._wardrobe_settings()
G.ensure_fixed(s, fenster._wardrobe_fixed_labels())
schuhe = G.group_of_kind(s, "feet")
neue_mod("Geheimding EBB")
wuenschen("Oberteile", "Geheimding EBB")
neue_mod("Zweites Ding")
wuenschen(schuhe, "Zweites Ding")
neue_mod("Neues Top EBB", yaml=YAML)
wuenschen("", "Neues Top EBB")
ergebnis["haupt"] = bool(fenster._main_on())
ergebnis["menue"] = "Oberteile" in faecher and schuhe in faecher
ergebnis["schrank"] = schrank() == {"Geheimding EBB": "Oberteile", "Zweites Ding": schuhe,
                                    "Neues Top EBB": "Oberteile"}
ergebnis["gefragt"] = gefragt
""")
    assert ergebnis == {"haupt": True, "menue": True, "schrank": True, "gefragt": []}
