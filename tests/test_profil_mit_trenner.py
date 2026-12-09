"""In Profil verschieben: im Zielprofil gleich einen Trenner wählen."""

import pytest
from PySide6.QtWidgets import QApplication

from anvil.core.profile_move import place_in_group, visible_separators

from tests.test_profile_trennen import _AUFBAU


# ── Ohne Fenster ─────────────────────────────────────────────────────

LISTE = ["Oben", "A_separator", "a1", "fremd", "B_separator", "b1",
         "Fremd_separator", "f1", "C_separator"]


def test_ans_ende_der_gruppe():
    neu = place_in_group(LISTE, ["x", "y"], "A_separator")
    # Hinter alles in der Gruppe -- auch hinter Unsichtbares, vor den nächsten Trenner
    assert neu == ["Oben", "A_separator", "a1", "fremd", "x", "y", "B_separator",
                   "b1", "Fremd_separator", "f1", "C_separator"]


def test_steht_schon_in_der_liste_und_zieht_um():
    neu = place_in_group(LISTE, ["b1"], "A_separator")
    assert neu.index("b1") == neu.index("B_separator") - 1
    assert neu.count("b1") == 1


def test_leerer_trenner_ganz_unten():
    assert place_in_group(LISTE, ["x"], "C_separator")[-2:] == ["C_separator", "x"]


def test_unbekannter_trenner_aendert_nichts():
    assert place_in_group(LISTE, ["x"], "Weg_separator") == LISTE


def test_sichtbare_trenner():
    owners = {"B_separator": "Solo", "b1": "Solo", "Fremd_separator": "Andere",
              "f1": "Andere", "a1": "Solo"}
    order = ["A_separator", "a1", "B_separator", "b1", "Fremd_separator", "f1",
             "C_separator", "Geteilt_separator", "g1", "Rahmen_separator", "fw"]
    # Eigener Trenner, Trenner über eigener Mod, aus Default geteilter Trenner
    # und ein Trenner über einem Framework -- der fremde und der leere nicht
    assert visible_separators(
        owners, "Solo", order, open_names={"fw"},
        shared={"Geteilt_separator", "g1"}) == [
        "A_separator", "B_separator", "Geteilt_separator", "Rahmen_separator"]


def test_geteilte_mod_unter_fremdem_trenner_zeigt_ihn_nicht():
    owners = {"Fremd_separator": "Andere"}
    order = ["Fremd_separator", "g1"]
    assert visible_separators(owners, "Solo", order, shared={"g1"}) == []


# ── Echtes Hauptfenster ──────────────────────────────────────────────

def test_trenner_im_ziel(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
ergebnis["solo"] = fenster._move_separator_targets("Solo")
ergebnis["default"] = fenster._move_separator_targets("Default")
""")
    assert ergebnis["solo"] == [["Allgemein_separator", "Allgemein"],
                                ["Solo_separator", "Solo"]]
    assert ergebnis["default"] == [["Allgemein_separator", "Allgemein"]]


def test_trenner_ueber_gesperrtem_framework_fehlt(hauptfenster_prozess):
    """Gesperrte Frameworks stehen nicht in der Liste -- ihr Trenner auch nicht."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
fenster._owner_keep = lambda: {"V3"}
fenster._unlocked_framework_mods = lambda: set()
ergebnis["gesperrt"] = fenster._move_separator_targets("Solo")
fenster._unlocked_framework_mods = lambda: {"V3"}
ergebnis["offen"] = fenster._move_separator_targets("Solo")
""")
    assert ["Vanilla2_separator", "Vanilla2"] not in ergebnis["gesperrt"]
    assert ["Vanilla2_separator", "Vanilla2"] in ergebnis["offen"]


def test_verschieben_in_trenner(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
zeile = zeilen().index("V1")
fenster._ctx_move_to_profile([zeile], "Solo", "Allgemein_separator")
ergebnis["vanilla"] = zeilen()
ergebnis["solo_aktiv"] = sorted(read_active_mods(profiles / "Solo"))
ergebnis["solo_liste"] = read_profile_modlist(profiles / "Solo")
fenster._on_profile_changed("Solo")
ergebnis["solo"] = zeilen()
""")
    assert "V1" not in ergebnis["vanilla"]
    assert "V1" in ergebnis["solo_aktiv"]
    liste = ergebnis["solo_liste"]
    # Ende der Gruppe: hinter dem unsichtbaren „Nirgends“, vor dem nächsten Trenner
    assert liste.index("V1") == liste.index("Vanilla_separator") - 1
    assert ergebnis["solo"] == ["Allgemein_separator", "Gemeinsam", "V1",
                                "Solo_separator", "S1"]


def test_mehrere_mods_behalten_ihre_folge(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
fenster._ctx_move_to_profile([zeilen().index("V2"), zeilen().index("V1")],
                             "Solo", "Solo_separator")
fenster._on_profile_changed("Solo")
ergebnis["solo"] = zeilen()
""")
    assert ergebnis["solo"][-4:] == ["Solo_separator", "S1", "V1", "V2"]


def test_trenner_wandert_ohne_trennerwahl(hauptfenster_prozess):
    """Ist ein Trenner dabei, gilt die Wahl nicht: er nimmt seinen Platz mit."""
    ergebnis = hauptfenster_prozess(_AUFBAU + """
fenster._ctx_move_to_profile([zeilen().index("Vanilla2_separator")],
                             "Solo", "Allgemein_separator")
ergebnis["solo_liste"] = read_profile_modlist(profiles / "Solo")
""")
    liste = ergebnis["solo_liste"]
    assert liste.index("V3") == liste.index("Vanilla2_separator") + 1
    assert liste.index("Vanilla2_separator") > liste.index("Solo_separator")


_RECHTSKLICK = """
from PySide6.QtCore import QPoint, QItemSelectionModel
from PySide6.QtWidgets import QMenu
import anvil._mainwindow.owners as om
import anvil._mainwindow.mod_context_menu as mcm
om.Toast = lambda *a, **k: None
view = fenster._mod_list_view

def waehlen(name):
    idx = view._proxy_model.mapFromSource(model.index(zeilen().index(name), 0))
    view._tree.selectionModel().select(
        idx, QItemSelectionModel.SelectionFlag.ClearAndSelect
        | QItemSelectionModel.SelectionFlag.Rows)

def suchen(menue, pfad):
    for act in menue.actions():
        if act.text() != pfad[0]:
            continue
        if len(pfad) == 1:
            return act
        return suchen(act.menu(), pfad[1:]) if act.menu() else None
    return None

def aufbau(menue, ebene=0):
    return [(a.text(), aufbau(a.menu()) if a.menu() else None)
            for a in menue.actions() if a.text()]

class _Menu(QMenu):
    pfad = []
    gesehen = {}
    def exec(self, *a):
        _Menu.gesehen = dict(aufbau(self))
        act = suchen(self, _Menu.pfad)
        if act is not None and act.menu() is not None:
            # Ein echtes exec() liefert fuer Untermenue-Titel nie die Aktion --
            # den Klick merkt sich der Ereignisfilter
            klick = next(k for k in self.children() if isinstance(k, ClickableSubmenus))
            klick.chosen = act
            return None
        return act
mcm.QMenu = _Menu
from anvil._mainwindow.move_menu import ClickableSubmenus
"""


def test_rechtsklick_mit_trenner(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _RECHTSKLICK + """
waehlen("V1")
_Menu.pfad = [tr("context.move_to_profile"), "Solo", "Solo"]
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["menue_profil"] = _Menu.gesehen[tr("context.move_to_profile")]
ergebnis["menue_default"] = _Menu.gesehen[tr("context.move_to_default")]
fenster._on_profile_changed("Solo")
ergebnis["solo"] = zeilen()
""")
    # Kein „Direkt“-Eintrag mehr: das Profil selbst ist die Aktion
    assert ergebnis["menue_profil"] == [["Solo", [["Allgemein", None], ["Solo", None]]]]
    assert ergebnis["menue_default"] == [["Allgemein", None]]
    assert ergebnis["solo"][-3:] == ["Solo_separator", "S1", "V1"]


def test_rechtsklick_profil_selbst_verschiebt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _RECHTSKLICK + """
waehlen("V1")
_Menu.pfad = [tr("context.move_to_profile"), "Solo"]
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["solo_liste"] = read_profile_modlist(profiles / "Solo")
ergebnis["solo_aktiv"] = sorted(read_active_mods(profiles / "Solo"))
""")
    assert "V1" in ergebnis["solo_aktiv"]
    liste = ergebnis["solo_liste"]
    # Gleiche Stelle wie in Vanilla: unter ihrem Trenner, nicht unter einem gewählten
    assert liste.index("V1") == liste.index("Vanilla_separator") + 1


_ECHTES_MENUE = """
from PySide6.QtWidgets import QMenu, QApplication
from PySide6.QtCore import QPoint, QPointF, QEvent, Qt
from PySide6.QtGui import QMouseEvent, QKeyEvent
from anvil._mainwindow.move_menu import add_move_entries
menu = QMenu(fenster)
wandert = fenster._move_entries([zeilen().index("V1")])
act, klick = add_move_entries(fenster, menu, wandert, fenster._move_targets())
profile = next(a.menu() for a in menu.actions()
               if a.menu() and a.text() == tr("context.move_to_profile"))
solo = next(a for a in profile.actions() if a.text() == "Solo")
default = next(a for a in menu.actions() if a.text() == tr("context.move_to_default"))
ergebnis["solo_ziel"] = list(act[solo])
ergebnis["default_ziel"] = list(act[default])
ergebnis["trennlinien"] = sum(a.isSeparator() for a in solo.menu().actions())
ergebnis["trenner"] = sum(not a.isSeparator() for a in solo.menu().actions())
"""


def test_klick_auf_profilnamen(hauptfenster_prozess):
    """Echter Mausklick auf den Titel des Untermenüs wählt das Profil."""
    ergebnis = hauptfenster_prozess(_AUFBAU + _ECHTES_MENUE + """
profile.popup(QPoint(100, 100))
for _ in range(5):
    app.processEvents()
mitte = QPointF(profile.actionGeometry(solo).center())
for art in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
    QApplication.sendEvent(profile, QMouseEvent(
        art, mitte, profile.mapToGlobal(mitte), Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
for _ in range(5):
    app.processEvents()
ergebnis["gewaehlt"] = klick.chosen is solo
ergebnis["offen"] = profile.isVisible()
""")
    assert ergebnis["solo_ziel"] == ["Solo", None]
    assert ergebnis["default_ziel"] == ["Default", None]
    assert ergebnis["gewaehlt"]
    assert not ergebnis["offen"]
    # Linie zwischen den Trennern, keine davor oder danach
    assert ergebnis["trenner"] == 2
    assert ergebnis["trennlinien"] == 1


def test_enter_auf_profilnamen(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _ECHTES_MENUE + """
profile.popup(QPoint(100, 100))
for _ in range(5):
    app.processEvents()
profile.setActiveAction(solo)
QApplication.sendEvent(profile, QKeyEvent(
    QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))
ergebnis["gewaehlt"] = klick.chosen is solo
""")
    assert ergebnis["gewaehlt"]


def test_klick_schliesst_ganze_kette(hauptfenster_prozess):
    """Hauptmenue, „In Profil verschieben“ und die Trennerliste offen: alles zu."""
    ergebnis = hauptfenster_prozess(_AUFBAU + _ECHTES_MENUE + """
fremd = QMenu("Fremd", menu)
menu.addMenu(fremd)
fremd.addAction("x")
menu.popup(QPoint(50, 50))
for _ in range(5):
    app.processEvents()

def klicken(m, a, knopf=Qt.MouseButton.LeftButton):
    mitte = QPointF(m.actionGeometry(a).center())
    for art in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        QApplication.sendEvent(m, QMouseEvent(
            art, mitte, m.mapToGlobal(mitte), knopf, knopf,
            Qt.KeyboardModifier.NoModifier))
    for _ in range(5):
        app.processEvents()

# Fremder Untermenue-Titel ohne Eigenschaft: kein Treffer
klicken(menu, fremd.menuAction())
ergebnis["fremd"] = klick.chosen
menu.setActiveAction(profile.menuAction())
profile.popup(QPoint(250, 50))
solo.menu().popup(QPoint(450, 50))
for _ in range(5):
    app.processEvents()
ergebnis["vorher"] = [menu.isVisible(), profile.isVisible(), solo.menu().isVisible()]
klicken(profile, solo, Qt.MouseButton.RightButton)
ergebnis["gewaehlt"] = klick.chosen is solo
ergebnis["nachher"] = [menu.isVisible(), profile.isVisible(), solo.menu().isVisible()]
""")
    assert ergebnis["fremd"] is None
    assert ergebnis["vorher"] == [True, True, True]
    assert ergebnis["gewaehlt"]
    assert ergebnis["nachher"] == [False, False, False]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_profil_ohne_pfeil(app):
    """Der Stil zeichnet bei anklickbaren Profil-Titeln keinen Pfeil."""
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QMenu, QStyle, QStyleOption
    from anvil.styles.icon_proxy_style import NO_SUBMENU_ARROW, IconProxyStyle
    # Eigener Grundstil -- der Proxy uebernimmt ihn und raeumt ihn mit auf
    stil = IconProxyStyle("fusion")
    menu = QMenu()
    unter = QMenu("Solo", menu)
    menu.addMenu(unter)
    menu.resize(menu.sizeHint())
    feld = menu.actionGeometry(unter.menuAction())

    def gezeichnet():
        bild = QImage(feld.width() + 10, feld.height() + 10, QImage.Format.Format_ARGB32)
        bild.fill(0)
        maler = QPainter(bild)
        opt = QStyleOption()
        opt.rect = QRect(feld.right() - 20, feld.top(), 16, feld.height())
        maler.translate(-feld.left(), -feld.top())
        stil.drawPrimitive(QStyle.PrimitiveElement.PE_IndicatorArrowRight, opt, maler, menu)
        maler.end()
        return any(bild.pixel(x, y) for x in range(bild.width()) for y in range(bild.height()))

    assert gezeichnet()
    unter.menuAction().setProperty(NO_SUBMENU_ARROW, True)
    assert not gezeichnet()


def test_rechtsklick_trenner_nur_profile(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _RECHTSKLICK + """
waehlen("Vanilla2_separator")
_Menu.pfad = [tr("context.move_to_profile"), "Solo"]
fenster._on_mod_context_menu(QPoint(0, 0))
ergebnis["menue_profil"] = _Menu.gesehen[tr("context.move_to_profile")]
ergebnis["menue_default"] = _Menu.gesehen[tr("context.move_to_default")]
ergebnis["solo_aktiv"] = sorted(read_active_mods(profiles / "Solo"))
""")
    # Kein zweites Fenster: die Profile sind direkt anklickbar
    assert ergebnis["menue_profil"] == [["Solo", None]]
    assert ergebnis["menue_default"] is None
    assert "V3" in ergebnis["solo_aktiv"]


def test_loslassen_ueber_profil_bei_offener_trennerliste(hauptfenster_prozess):
    """Rechte Taste gedrückt halten, auf das Profil ziehen, warten, loslassen."""
    ergebnis = hauptfenster_prozess(_AUFBAU + _ECHTES_MENUE + """
menu.popup(QPoint(50, 50))
for _ in range(5):
    app.processEvents()
menu.setActiveAction(profile.menuAction())
profile.popup(QPoint(250, 50))
solo.menu().popup(QPoint(450, 50))
for _ in range(5):
    app.processEvents()
# Nur Loslassen -- das Druecken war im Hauptfenster. Die offene Trennerliste
# bekommt es, die Maus steht aber ueber „Solo“
mitte = profile.mapToGlobal(profile.actionGeometry(solo).center())
lokal = QPointF(solo.menu().mapFromGlobal(mitte))
knopf = Qt.MouseButton.RightButton
QApplication.sendEvent(solo.menu(), QMouseEvent(
    QEvent.Type.MouseButtonRelease, lokal, QPointF(mitte), knopf,
    Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
for _ in range(5):
    app.processEvents()
ergebnis["gewaehlt"] = klick.chosen is solo
ergebnis["offen"] = [menu.isVisible(), profile.isVisible(), solo.menu().isVisible()]
""")
    assert ergebnis["gewaehlt"]
    assert ergebnis["offen"] == [False, False, False]


def test_leertaste_nur_wenn_der_stil_es_will(app):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QMenu, QProxyStyle, QStyle
    from anvil._mainwindow.move_menu import ClickableSubmenus, NO_ARROW

    class _Stil(QProxyStyle):
        leertaste = False

        def styleHint(self, hint, opt=None, widget=None, ret=None):
            if hint == QStyle.StyleHint.SH_Menu_SpaceActivatesItem:
                return int(self.leertaste)
            return super().styleHint(hint, opt, widget, ret)

    stil = _Stil("fusion")
    menu = QMenu()
    menu.setStyle(stil)
    unter = QMenu("Solo", menu)
    menu.addMenu(unter)
    unter.addAction("Trenner")
    titel = unter.menuAction()
    titel.setProperty(NO_ARROW, True)
    klick = ClickableSubmenus(menu)
    klick.watch(menu)
    menu.setActiveAction(titel)

    def leertaste():
        return klick.eventFilter(menu, QKeyEvent(
            QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier))

    assert not leertaste()
    assert klick.chosen is None
    _Stil.leertaste = True
    assert leertaste()
    assert klick.chosen is titel


def test_trennerliste_waehlt_weiter_trenner(hauptfenster_prozess):
    """Der Filter hängt auch an der Trennerliste: Hover und Trenner-Klick bleiben normal."""
    ergebnis = hauptfenster_prozess(_AUFBAU + _ECHTES_MENUE + """
menu.popup(QPoint(50, 50))
for _ in range(5):
    app.processEvents()
menu.setActiveAction(profile.menuAction())
profile.popup(QPoint(250, 50))
liste = solo.menu()
liste.popup(QPoint(450, 50))
for _ in range(5):
    app.processEvents()
# Maus ueber „Solo“ bewegen, waehrend die Liste offen ist
mitte = profile.mapToGlobal(profile.actionGeometry(solo).center())
QApplication.sendEvent(liste, QMouseEvent(
    QEvent.Type.MouseMove, QPointF(liste.mapFromGlobal(mitte)), QPointF(mitte),
    Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
for _ in range(5):
    app.processEvents()
ergebnis["hover"] = klick.chosen
ergebnis["liste_offen"] = liste.isVisible()
# Klick auf den zweiten Trenner
trenner = [a for a in liste.actions() if not a.isSeparator()][1]
gewaehlt = []
trenner.triggered.connect(lambda checked=False: gewaehlt.append(trenner.text()))
punkt = QPointF(liste.actionGeometry(trenner).center())
for art in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
    QApplication.sendEvent(liste, QMouseEvent(
        art, punkt, QPointF(liste.mapToGlobal(punkt.toPoint())), Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
for _ in range(5):
    app.processEvents()
ergebnis["klick"] = klick.chosen
ergebnis["gewaehlt"] = gewaehlt
ergebnis["ziel"] = list(act[trenner])
""")
    assert ergebnis["hover"] is None
    assert ergebnis["liste_offen"]
    assert ergebnis["klick"] is None
    assert ergebnis["gewaehlt"] == ["Solo"]
    assert ergebnis["ziel"] == ["Solo", "Solo_separator"]
