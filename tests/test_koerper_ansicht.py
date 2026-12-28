"""Körper-Listen: Klick auf den Knopf zeigt nur die Liste, Default nur den Rest."""

from tests.test_koerper_listen_fenster import _START

_ANSICHT = _START + """
from PySide6.QtCore import QMimeData, QPointF
from PySide6.QtGui import QDropEvent, QDragEnterEvent
import anvil._mainwindow.body_view as BV
import anvil._mainwindow.search as SU
BV.Toast = SU.Toast = BL.Toast
einrichten(False)
zeile = _zeile
def sicht():
    # ohne die Kleidung der Test-Instanz
    return [n for n in zeilen() if not n.endswith("separator")
            and n.lstrip("-") not in ("Rock EBB", "Rock RB", "Kleid beide")]
def markiert():
    return [t.text() for t in fenster._profile_bar._tabs if t.property("active")]
def lege(namen, tag):
    m = fenster._mod_list_view.source_model()
    mime = m.mimeData([m.index(zeile(n), 0) for n in namen])
    knopf = fenster._body_buttons[tag]
    rein = QDragEnterEvent(knopf.rect().center(), Qt.DropAction.MoveAction, mime,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    app.sendEvent(knopf, rein)
    ab = QDropEvent(QPointF(knopf.rect().center()), Qt.DropAction.MoveAction, mime,
                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    app.sendEvent(knopf, ab); ruhe()
    return rein.isAccepted()
"""


def test_klick_zeigt_nur_die_liste_und_kein_profil(hauptfenster_prozess):
    e = hauptfenster_prozess(_ANSICHT + """
spiel = im_spiel()
ergebnis["default"] = (sicht(), markiert())
fenster._body_button_clicked("ebb"); ruhe()
ergebnis["ebb"] = (sicht(), markiert(), im_spiel() == spiel)
fenster._body_button_clicked("solo"); ruhe()
ergebnis["solo"] = (sicht(), markiert(), im_spiel())
meldungen[-1].klick(); ruhe()
ergebnis["rueck"] = (sicht(), im_spiel() == spiel)
fenster._reload_mod_list(); ruhe()
ergebnis["neu_geladen"] = (sicht(), markiert())
fenster._profile_bar._on_tab_clicked("Default"); ruhe()
ergebnis["zurueck"] = (sicht(), markiert(), im_spiel() == spiel)
fenster._body_button_clicked("ebb"); ruhe()
fenster._profile_bar._on_tab_clicked("Zwei") if "Zwei" in fenster._get_profile_list() else gehe([p for p in fenster._get_profile_list() if p != "Default"][0])
ruhe()
ergebnis["anderes"] = (fenster._bl_view, len(markiert()))
fenster._body_button_clicked("ebb"); ruhe()
ergebnis["von_dort"] = (sicht(), markiert(), fenster._current_profile_path.name)
fenster._on_main_view_requested(); ruhe()
ergebnis["haupt"] = fenster._bl_view
fenster._body_button_clicked("ebb"); ruhe()
ergebnis["von_haupt"] = (sicht(), markiert(), fenster._main_view)
ergebnis["reihe"] = reihenfolge() == ergebnis["vorher"][2]
""", design="Anvil Cyberpunk")
    default = ["Tattoo", "Pistole"]
    assert e["default"][0] == default and e["default"][1] == ["Default"]
    assert e["ebb"] == [["Hyst EBB", "Haut A"], [], True]
    assert e["solo"] == [["Solo Body", "Haut B"], [], ["Solo Body", "Haut B", "Tattoo", "Pistole"]]
    assert e["rueck"] == [["Hyst EBB", "Haut A"], True]
    assert e["neu_geladen"] == [["Hyst EBB", "Haut A"], []]
    assert e["zurueck"] == [default, ["Default"], True]
    assert e["anderes"] == [False, 1]
    assert e["von_dort"] == [["Hyst EBB", "Haut A"], [], "Default"]
    assert e["haupt"] is False and e["von_haupt"] == [["Hyst EBB", "Haut A"], [], False]
    assert e["reihe"]


def test_auf_den_knopf_ziehen_und_wieder_heraus(hauptfenster_prozess):
    e = hauptfenster_prozess(_ANSICHT + """
C, U = Qt.CheckState.Checked, Qt.CheckState.Unchecked
toasts.clear()
ergebnis["nimmt"] = lege(["Tattoo"], "solo")
ergebnis["solo"] = (sicht(), L.load(prof)["Solo Body"], "Tattoo" in im_spiel(),
                    toasts == [tr("body_lists.only_here", body="Solo Body", names="Tattoo")])
fenster._body_button_clicked("solo"); ruhe()
ergebnis["drin"] = (sicht(), "Tattoo" in im_spiel())
toasts.clear()
lege(["Tattoo"], "ebb")
ergebnis["auch"] = (sorted(b for b, n in L.load(prof).items() if "Tattoo" in n),
                    toasts == [tr("body_lists.added", body="Hyst EBB", names="Tattoo")])
toasts.clear()
lege(["Solo Body"], "ebb")
ergebnis["koerper"] = (toasts == [tr("body_lists.not_here", names="Solo Body")], "Solo Body" in L.load(prof)["Hyst EBB"])
fenster._bl_apply(["Tattoo"], {b: U for b in L.load(prof)}); ruhe()
ergebnis["heraus"] = ("Tattoo" in sicht(), "Tattoo" in im_spiel())
fenster._bl_leave_view(); ruhe()
ergebnis["default"] = sicht()
ziehe(["Pistole"], 0)
ergebnis["sortiert"] = (sicht(), sorted(reihenfolge()) == sorted(ergebnis["vorher"][2]), L.load(prof)["Hyst EBB"])
fenster._body_button_clicked("ebb"); ruhe()
ziehe(["Haut A"], 0)
ergebnis["liste"] = (sicht(), L.load(prof)["Hyst EBB"], im_spiel()[:2])
ziehe(["Haut A"], 2)
ergebnis["liste2"] = L.load(prof)["Hyst EBB"]
""", design="Anvil Cyberpunk")
    assert e["nimmt"]
    assert e["solo"] == [["Pistole"], ["Solo Body", "Haut B", "Tattoo"], False, True]
    assert e["drin"] == [["Solo Body", "Haut B", "Tattoo"], True]
    assert e["auch"] == [["Hyst EBB", "Solo Body"], True]
    assert e["koerper"] == [True, False]
    assert e["heraus"] == [False, True] and e["default"] == ["Tattoo", "Pistole"]
    assert e["sortiert"] == [["Pistole", "Tattoo"], True, ["Hyst EBB", "Haut A"]]
    assert e["liste"] == [["Haut A", "Hyst EBB"], ["Haut A", "Hyst EBB"], ["Haut A", "Hyst EBB"]]
    assert e["liste2"] == ["Hyst EBB", "Haut A"]


def test_spiel_laeuft_zeigen_ohne_wechseln(hauptfenster_prozess):
    e = hauptfenster_prozess(_ANSICHT + """
fenster._wardrobe_game_running = lambda: True
toasts.clear()
fenster._body_button_clicked("solo"); ruhe()
ergebnis["solo"] = (sicht(), L.stored_active(prof), toasts == [tr("body_choice.game_running")])
fenster._body_button_clicked("ebb"); ruhe()
ergebnis["ebb"] = (sicht(), L.stored_active(prof))
""", design="Anvil Cyberpunk")
    assert e["solo"] == [["Tattoo", "Pistole"], "Hyst EBB", True]
    assert e["ebb"] == [["Hyst EBB", "Haut A"], "Hyst EBB"]


def test_crash_helper_und_suche_sehen_alles(hauptfenster_prozess):
    e = hauptfenster_prozess(_ANSICHT + """
namen = {r["name"] for r in fenster._crash_help_mod_rows()}
ergebnis["zeilen"] = {"Haut A", "Haut B", "Hyst EBB", "Solo Body", "Tattoo", "Pistole"} <= namen
ergebnis["platz"] = [m.name for m in sorted(fenster._crash_help_order_mods(), key=lambda m: m.pos)] == im_spiel()
ergebnis["trenner"] = (fenster._crash_help_separator_of("Haut A", folder=True),
                       fenster._crash_help_separator_of("Pistole", folder=True))
fenster._crash_help_backup = lambda: ""
ergebnis["schalter"] = fenster._crash_help_switch("Haut A", False); ruhe()
ergebnis["aus"] = ("Haut A" in im_spiel(), "Haut A" in L.load_on(prof, "Hyst EBB"), sicht())
fenster._crash_help_select_mod("Haut A"); ruhe()
ergebnis["gezeigt"] = (fenster._bl_view, fenster._mod_list_view.get_current_folder_name())
fenster._crash_help_select_mod("Pistole"); ruhe()
ergebnis["default"] = (fenster._bl_view, fenster._mod_list_view.get_current_folder_name())
toasts.clear()
fenster._crash_help_select_mod("Haut B"); ruhe()
ergebnis["fremd"] = (toasts == [tr("body_lists.in_list", name="Haut B", bodies="Solo Body")], fenster._bl_view)
ergebnis["zahl"] = fenster._profile_mod_count("Default")
""", design="Anvil Cyberpunk")
    assert e["zeilen"] and e["platz"]
    assert e["trenner"] == ["Hyst EBB__koerper_kopf_separator", "Waffen_separator"]
    assert e["schalter"] == "" and e["aus"] == [False, False, ["Tattoo", "Pistole"]]
    assert e["gezeigt"] == [True, "Haut A"] and e["default"] == [False, "Pistole"]
    assert e["fremd"] == [True, False] and e["zahl"] == 2


def test_koerper_ohne_knopf_bleibt_zu_sehen(hauptfenster_prozess):
    """Zwei Körper derselben Art haben einen Knopf: der andere und seine Mods
    dürfen nicht verschwinden."""
    e = hauptfenster_prozess(_ANSICHT + """
echt = fenster._body_buttons_find
fenster._body_buttons_find = lambda: ({t: o for t, o in echt()[0].items() if o[1] != "Solo Body"}, {})
fenster._refresh_shared_view(); ruhe()
ergebnis["sicht"] = sicht()
""", design="Anvil Cyberpunk")
    assert {"-Solo Body", "-Haut B", "Tattoo", "Pistole"} == set(e["sicht"])


def test_halbieren_und_schalten_aus_dem_haupt_profil(hauptfenster_prozess):
    """Dort hat Ausgeschaltetes keine Zeile: es darf trotzdem wieder angehen."""
    e = hauptfenster_prozess(_ANSICHT + """
fenster._crash_help_backup = lambda: ""
fenster._crash_help_game_up = lambda: False
spiel = im_spiel()
fenster._on_main_view_requested(); ruhe()
ergebnis["los"] = fenster._crash_help_bisect_start([]); ruhe()
ergebnis["weniger"] = len(im_spiel()) < len(spiel)
fenster._on_main_view_requested(); ruhe()
ergebnis["passt"] = fenster._crash_help_bisect_mismatches()
ergebnis["stop"] = fenster._crash_help_bisect_stop(False); ruhe()
ergebnis["gleich"] = im_spiel() == spiel
ergebnis["zurueck"] = (sicht(), markiert(), fenster._main_view)
fenster._on_main_view_requested(); ruhe()
ergebnis["schalten"] = (fenster._crash_help_switch("Haut A", False), "Haut A" in im_spiel(),
                        fenster._crash_help_switch("Haut A", True), "Haut A" in im_spiel())
""", design="Anvil Cyberpunk")
    assert e["passt"] == []
    assert e["los"] == e["stop"] == "" and e["weniger"] and e["gleich"]
    assert e["zurueck"] == [["Tattoo", "Pistole"], ["Default"], False]
    assert e["schalten"] == ["", False, "", True]


def test_haupt_profil_trenner_umzug_und_einklappen(hauptfenster_prozess):
    e = hauptfenster_prozess(_ANSICHT + """
t = fenster._mod_list_view._tree
fenster._collapse_all_separators()
fenster._body_button_clicked("ebb"); ruhe()
fenster._collapse_all_separators(); fenster._expand_all_separators()
ergebnis["zu"] = "Waffen_separator" in t._collapsed_separators
fenster._profile_bar._on_tab_clicked("Default"); ruhe()
fenster._expand_all_separators()
# Unsichtbares zieht nicht still mit seinem Trenner um
listen = L.load(prof)
fenster._ctx_move_to_profile([zeile("Koerper_separator")], "lx"); ruhe()
ergebnis["listen"] = L.load(prof) == listen
ergebnis["tattoo"] = "Tattoo" in sicht()
main_profile.set_profile_active(prof, "lx", True)
gehe("lx"); schalte("Tattoo", True); gehe("Default")
fenster._on_main_view_requested(); ruhe()
ergebnis["fremde"] = ("Tattoo" in {r["name"] for r in fenster._crash_help_mod_rows()},
                      "Tattoo" in {m.name for m in fenster._crash_help_order_mods()})
""", design="Anvil Cyberpunk")
    assert e["zu"] and e["listen"] and not e["tattoo"]
    assert e["fremde"] == [True, True]


def test_verschieben_in_gewaehlten_trenner_trotz_unter_trenner(hauptfenster_prozess):
    e = hauptfenster_prozess(_ANSICHT + """
from anvil.core import mod_owners
for n in ("Ziel_separator", "Unter_subseparator"): (mods / n).mkdir()
fenster._reload_mod_list(); ruhe()
mod_owners.move(prof, ["Ziel_separator"], "lx", fenster._owner_order(), set(), from_profile="Default",
                shared_order=fenster._default_order())
gehe("lx"); gehe("Default")
fenster._ctx_move_to_profile([zeile("Pistole")], "lx", trenner="Ziel_separator"); ruhe()
ergebnis["lx"] = read_profile_modlist(prof / "lx", prof)
""", design="Anvil Cyberpunk")
    lx = e["lx"]
    assert lx[lx.index("Ziel_separator") + 1] == "Pistole"


def test_liste_ohne_kopf_menue_unter_dem_knopf_und_suche(hauptfenster_prozess):
    e = hauptfenster_prozess(_ANSICHT + """
from anvil.core import mod_search as ms
from PySide6.QtCore import QPoint
fenster.resize(1500, 800); fenster.show(); ruhe()
C, U = Qt.CheckState.Checked, Qt.CheckState.Unchecked
fenster._body_button_clicked("ebb"); ruhe()
m = fenster._mod_list_view.source_model()
ergebnis["frei"] = (zeilen(), m._find_parent_separator(zeile("Haut A")))
fenster._ctx_move_to_edge([zeile("Haut A")], True); ruhe()
ergebnis["oben"] = L.load(prof)["Hyst EBB"]
fenster._ctx_move_to_edge([zeile("Haut A")], False); ruhe()
ergebnis["unten"] = L.load(prof)["Hyst EBB"]
# Menü mittig unter dem Knopf
orte = []
class _Menue(BL.QMenu):
    def exec(self, pos): orte.append((pos, self.sizeHint().width()))
_echt, BL.QMenu = BL.QMenu, _Menue
knopf = fenster._body_buttons["ebb"]
knopf.customContextMenuRequested.emit(QPoint(1, 1))
BL.QMenu = _echt
pos, breite = orte[0]
unten = knopf.mapToGlobal(QPoint(knopf.width() // 2, knopf.height()))
ergebnis["menue"] = (abs(pos.x() + breite // 2 - unten.x()) <= 1, pos.y() == unten.y())
# Suche nennt den Körper statt Default
fenster._bl_apply(["Tattoo"], {"Hyst EBB": C, "Solo Body": C}); ruhe()
schalte("Tattoo", False)
def ort(name):
    src = fenster._search_source(); fenster._search_bodies = fenster._bl_places()
    hit = next(h for h in ms.search(src, name, ms.SCOPE_ALL) if h.folder == name)
    return fenster._search_place(hit, ms.SCOPE_ALL)
an_, aus_ = tr("search.on"), tr("search.off")
ergebnis["orte"] = [ort("Haut A") == f"EBB · {an_}", ort("Haut B") == f"Solo · {an_}",
                    ort("Hyst EBB") == f"EBB · {an_}", ort("Solo Body") == f"Solo · {aus_}",
                    ort("Tattoo") == "EBB, Solo", ort("Pistole").startswith("Default")]
# „In die Liste“ bei einer Mod eines anderen Körpers: nur der Hinweis, kein leerer Filter
fenster._search_set_scope(ms.SCOPE_ALL); fenster._mod_search.setText("Haut B"); fenster._search_run()
nr = next(i for i, h in enumerate(fenster._search_hits) if h.folder == "Haut B")
fenster._search_popup.list_row = lambda: nr
toasts.clear(); fenster._search_to_list(); ruhe()
ergebnis["liste"] = (fenster._search_in_list, toasts == [tr("body_lists.in_list", name="Haut B", bodies="Solo Body")])
fenster._mod_search.clear(); ruhe()
gehe("lx")
ergebnis["aus_lx"] = ort("Haut A") == f"EBB · {an_}"
""", design="Anvil Cyberpunk")
    assert e["frei"] == [["Hyst EBB", "Haut A"], None]
    assert e["oben"] == ["Haut A", "Hyst EBB"] and e["unten"] == ["Hyst EBB", "Haut A"]
    assert e["menue"] == [True, True]
    assert e["liste"] == [False, True]
    assert e["orte"] == [True] * 6 and e["aus_lx"]


def test_fenster_in_koerper_liste():
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    from anvil.dialogs.body_choose_dialog import BodyChooseDialog
    app = QApplication.instance() or QApplication([])
    an, aus, teil = Qt.CheckState.Checked, Qt.CheckState.Unchecked, Qt.CheckState.PartiallyChecked
    koerper = [("K1", "EBB", "Hyst EBB"), ("K2", "Solo", "Solo Body"), ("K3", "VBR", "VBR 2.0")]

    def neu():
        dlg = BodyChooseDialog(None, ["A", "B", "C"], koerper, {"K1": 3, "K2": 1}, "K3")
        dlg.show()
        app.processEvents()
        return dlg

    dlg = neu()
    assert dlg.auswahl() == {"K1": an, "K2": teil, "K3": aus}
    assert "1" in dlg.table.topLevelItem(1).text(3) and "3" in dlg.table.topLevelItem(1).text(3)
    assert not dlg.table.verticalScrollBar().isVisible()
    assert all(k.height() >= k.sizeHint().height() for k in dlg.quick.values())
    # Klick auf „teilweise“ schaltet an, der nächste aus
    ort = QPointF(dlg.table.visualItemRect(dlg.table.topLevelItem(1)).topLeft()) + QPointF(20, 10)
    for soll in (an, aus):
        for art in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            app.sendEvent(dlg.table.viewport(), QMouseEvent(
                art, ort, dlg.table.viewport().mapToGlobal(ort), Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        assert dlg.auswahl()["K2"] == soll
    dlg.quick["only"].click()
    assert dlg.auswahl() == {"K1": aus, "K2": aus, "K3": an}
    dlg.quick["all"].click()
    assert set(dlg.auswahl().values()) == {an}
    dlg.quick["none"].click()
    assert set(dlg.auswahl().values()) == {aus}
    dlg.close()


def test_fetter_knopf_schneidet_nichts_ab():
    """Gemalt wird so viel Schrift wie in einem viel zu breiten Knopf."""
    import pytest
    from PySide6.QtGui import QFont, QFontDatabase, QFontMetrics
    from PySide6.QtWidgets import QApplication, QPushButton
    from anvil.styles.dark_theme import MODERN_THEMES, load_theme
    from anvil.widgets.body_button import BodyButton
    app = QApplication.instance() or QApplication([])

    def mehr(familie):
        weiten = []
        for dick in (QFont.Weight.Normal, QFont.Weight.DemiBold):
            schrift = QFont(familie, 9, dick)
            weiten.append(QFontMetrics(schrift).horizontalAdvance("EBBP RB VTK Vanilla HD"))
        return weiten[1] - weiten[0]
    familie = next((f for f in ("Noto Sans", "DejaVu Sans", "Liberation Sans", *QFontDatabase.families())
                    if f in QFontDatabase.families() and mehr(f) > 4), None)
    if familie is None:
        pytest.skip("keine Schrift mit breiterem Fett")

    def tinte(knopf, breite):
        knopf.resize(breite, 30)
        bild = knopf.grab().toImage()
        mitte = range(8, 20)        # ohne Rand und Strich darunter
        spalten = [x for x in range(3, bild.width() - 3)
                   if any(bild.pixel(x, y) != bild.pixel(3, y) for y in mitte)]
        return spalten[-1] - spalten[0] if spalten else 0

    def fehlt(klasse, design):
        knopf = klasse("EBBP RB VTK Vanilla HD")
        knopf.setObjectName("bodyBtn")
        knopf.setCheckable(True)
        knopf.setChecked(True)
        knopf.setStyleSheet(load_theme(design) + f'QPushButton {{ font-family: "{familie}"; }}')
        knopf.ensurePolished()
        breite = knopf.sizeHint().width()
        return tinte(knopf, breite + 80) - tinte(knopf, breite)

    assert app
    assert max(fehlt(QPushButton, d) for d in MODERN_THEMES) > 2     # so war es vorher
    assert [fehlt(BodyButton, d) for d in MODERN_THEMES] == [0] * len(MODERN_THEMES)


def test_aufbau_ohne_koerper_knoepfe_zeigt_beides(hauptfenster_prozess):
    """Dunkel und Hell haben keine Körper-Knöpfe: dort steht alles untereinander."""
    e = hauptfenster_prozess(_ANSICHT + """
ergebnis["sicht"] = (oben(), "Tattoo" in sicht(), "-Haut B" in sicht())
ergebnis["zahl"] = fenster._profile_mod_count("Default")
ziehe(["Tattoo"], 2)
ergebnis["hinein"] = L.load(prof)["Hyst EBB"]
ergebnis["profil"] = [t.text() for t in fenster._profile_bar._tabs if t.isChecked()]
""", design="Anvil Dunkel")
    assert e["sicht"] == [["Hyst EBB__koerper_kopf_separator", "Hyst EBB", "Haut A"], True, True]
    assert e["zahl"] == 4 and e["hinein"] == ["Hyst EBB", "Tattoo", "Haut A"]
    assert e["profil"] == ["Default"]


def test_in_die_koerper_ansicht_installieren(hauptfenster_prozess):
    """Aus den Downloads in die offene Liste gezogen: die Mod gehört dorthin, an
    die Stelle, und die Ansicht bleibt. Anderes (Collections) wie bisher."""
    e = hauptfenster_prozess(_ANSICHT + """
import zipfile
import anvil._mainwindow.install as inst_mod
from anvil.core import wardrobe as BL_W
quelle = Path.home() / "dl"; quelle.mkdir()
def archiv(name, datei="x.archive"):
    pfad = quelle / f"{name}.zip"
    with zipfile.ZipFile(pfad, "w") as z: z.writestr("archive/pc/mod/" + datei, name)
    return str(pfad)
class _Schnell:
    def __init__(self, variants, mod_name, parent, **_k): self._name = mod_name
    def exec(self): return QDialog.DialogCode.Accepted
    def mod_name(self): return self._name
    def category_id(self): return 0
inst_mod.QuickInstallDialog = _Schnell
fenster._wardrobe_after_install = lambda namen: None
fenster._crash_new_after_install = lambda namen: None
def stand(): return (fenster._bl_view, sicht(), L.load(prof)["Hyst EBB"])
fenster._body_button_clicked("ebb"); ruhe()
spiel = im_spiel(); toasts.clear()
fenster._on_archives_dropped_at([archiv("Brust Eins"), archiv("Brust Zwei")], zeile("Haut A")); ruhe()
ergebnis["stelle"] = stand()
ergebnis["hinweis"] = toasts == [tr("body_lists.only_here", body="Hyst EBB", names="Brust Eins, Brust Zwei")]
ergebnis["andere"] = "Brust Eins" in L.load(prof)["Solo Body"]
ergebnis["spiel"] = im_spiel() == spiel
schalte("Brust Eins", True)
ergebnis["an"] = im_spiel()[:3]
fenster._on_archives_dropped([archiv("Brust Drei")]); ruhe()
ergebnis["ende"] = stand()
# Aus dem Downloads-Reiter: über die gewählte Zeile
fenster._install_row_for_selection = lambda: zeile("Haut A")
fenster._on_downloads_install([archiv("Brust Vier")]); ruhe()
ergebnis["reiter"] = stand()
# Was nicht hineindarf, sagt Anvil; die Ansicht bleibt
echt = fenster._bl_allowed
fenster._bl_allowed = lambda namen: [n for n in echt(namen) if n != "Rock Neu"]
toasts.clear()
fenster._on_archives_dropped_at([archiv("Rock Neu")], 0); ruhe()
ergebnis["nein"] = (stand() == ergebnis["reiter"], toasts == [tr("body_lists.not_here", names="Rock Neu")])
fenster._bl_allowed = echt
# Schon da und ersetzt: behält ihren Platz, Anvil sagt es
class _Ersetzen:
    def __init__(self, *a, **k): pass
    def exec(self): return QDialog.DialogCode.Accepted
    def action(self): return inst_mod.OverwriteAction.REPLACE
inst_mod.QueryOverwriteDialog = _Ersetzen
toasts.clear()
fenster._on_archives_dropped_at([archiv("Tattoo")], 0); ruhe()
ergebnis["ersetzt"] = (stand() == ergebnis["reiter"], toasts == [tr("body_lists.stays", body="Hyst EBB", names="Tattoo")])
toasts.clear()      # ein Körper gehört auf keinen Körper-Knopf: kein Rat dazu
fenster._on_archives_dropped_at([archiv("Solo Body")], 0); ruhe()
ergebnis["koerper"] = list(toasts)
# Übersetzung einer Mod aus Default: bleibt bei ihr, kein falscher Hinweis
fenster._translation_pairs_echt = fenster._translation_pairs
fenster._translation_pairs = lambda *a, **k: {"DE - Pistole": "Pistole"}
toasts.clear()
fenster._on_archives_dropped_at([archiv("DE - Pistole")], 0); ruhe()
ergebnis["uebersetzung"] = ("DE - Pistole" in L.load(prof)["Hyst EBB"], list(toasts))
fenster._translation_pairs = fenster._translation_pairs_echt
# Kleidung stellt sich erst danach heraus: aus der Liste, ohne Rest in der Datei
fenster._wardrobe_backup = lambda: ""
fenster._on_archives_dropped_at([archiv("Kleid Neu EBB")], 0); ruhe()
datei = L.folder(prof, "Hyst EBB") / "modlist.txt"
davor = "Kleid Neu EBB" in datei.read_text()
(prof / "lx" / "active_mods.json").write_text(json.dumps(["Kleid Neu EBB"]))     # dort passt der Körper
fenster._wardrobe_new_put(["Kleid Neu EBB"], None); ruhe()
ergebnis["kleid"] = (davor, "Kleid Neu EBB" in datei.read_text(),
                     "Kleid Neu EBB" in fenster._wardrobe_settings()["mods"], fenster._bl_view)
# Ein Körper im Kleiderschrank verliert seine Liste nicht
solo = L.folder(prof, "Solo Body") / "modlist.txt"; alt_solo = solo.read_text()
echt_nimm = fenster._wardrobe_take_ownership
fenster._wardrobe_take_ownership = lambda names, *a, **k: (list(names), [])
echt_save = BL_W.save_settings; BL_W.save_settings = lambda *a: False      # nur dieser Schritt
fenster._wardrobe_put_in(["Solo Body"], "Kleider", switch_on=True); ruhe()
fenster._wardrobe_take_ownership = echt_nimm; BL_W.save_settings = echt_save
ergebnis["koerper_liste"] = solo.is_file() and solo.read_text() == alt_solo
# Abbruch mittendrin: was fertig wurde, steht in der Liste
echt_exec = inst_mod.QuickInstallDialog.exec
def bricht(self):
    if self._name == "Zwei": raise OSError("Platte voll")
    return echt_exec(self)
inst_mod.QuickInstallDialog.exec = bricht
try: fenster._on_archives_dropped_at([archiv("Eins"), archiv("Zwei")], 0)
except OSError: ergebnis["fehler"] = True
ruhe(); inst_mod.QuickInstallDialog.exec = echt_exec
ergebnis["abbruch"] = (fenster._bl_view, "-Eins" in sicht())
# Andere Wege (Collection, Update) legen nach Default und zeigen es dort
fenster._install_archives([Path(archiv("Sammlung"))]); ruhe()
ergebnis["sonst"] = (fenster._bl_view, "-Sammlung" in sicht(), "Sammlung" in L.load(prof)["Hyst EBB"])
# In Default abgelegt: bleibt Default
fenster._on_archives_dropped_at([archiv("Normal")], zeile("Pistole")); ruhe()
ergebnis["default"] = (fenster._bl_view, "-Normal" in sicht(), sorted(L.members(L.load(prof))))
""", design="Anvil Cyberpunk")
    assert e["stelle"] == [True, ["Hyst EBB", "-Brust Eins", "-Brust Zwei", "Haut A"],
                           ["Hyst EBB", "Brust Eins", "Brust Zwei", "Haut A"]]
    assert e["hinweis"] and e["spiel"] and e["andere"] is False
    assert e["an"] == ["Hyst EBB", "Brust Eins", "Haut A"]
    assert e["ende"][0] and e["ende"][2][-1] == "Brust Drei"
    assert e["reiter"][0] and e["reiter"][2] == ["Hyst EBB", "Brust Eins", "Brust Zwei", "Brust Vier", "Haut A", "Brust Drei"]
    assert e["nein"] == [True, True]
    assert e["ersetzt"] == [True, True] and e["uebersetzung"] == [False, []]
    assert e["koerper"] == [] and e["koerper_liste"]
    assert e["kleid"] == [True, False, True, True]
    assert e["fehler"] and e["abbruch"] == [True, True]
    assert e["sonst"] == [False, True, False]
    assert e["default"][:2] == [False, True] and "Normal" not in e["default"][2]
