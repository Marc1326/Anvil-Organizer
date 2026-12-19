"""Kleiderschrank: Filter „Nur gewisse Mods zeigen“ und an/aus je Profil in Default."""

from anvil.widgets._mod_list import wardrobe_filter as WF
from tests.test_kleiderschrank_fenster import _INSTANZ


def _z(name, core=False, bodies=(), author="", children=()):
    return {"folder": name, "name": name, "core": core, "body_tags": list(bodies),
            "author": author, "children": list(children)}


def _baum():
    zusatz_ebb = _z("Zusatz EBB", bodies=["ebb"], author="Hyst")
    zusatz_eve = _z("Zusatz EVE", bodies=["eve"], author="Hyst")
    return [
        ("Oberteile", [_z("Jacke", core=True, bodies=["vanilla"], author="Lxr",
                          children=[zusatz_ebb, zusatz_eve]),
                       _z("Top", bodies=["eve"], author="")], []),
        ("Schuhe", [_z("Stiefel", bodies=["ebb", "eve"], author="Hyst")], []),
        ("Kopf & Gesicht", [], [("Schmuck", [_z("Kette", bodies=["solo"], author="Lxr")], []),
                                ("Brillen & Masken", [_z("Brille", author="Ana")], [])]),
    ]


def _namen(groups):
    aus = {}
    for haupt, zeilen, kinder in groups:
        aus[haupt] = [z["folder"] + ("[" + ",".join(k["folder"] for k in z["children"]) + "]"
                                     if z.get("children") else "") for z in zeilen]
        for name, kz, _r in kinder:
            aus[haupt + "/" + name] = [z["folder"] for z in kz]
    return aus


def _f(**werte):
    f = WF.empty()
    for k, v in werte.items():
        f[k] = set(v) if isinstance(v, (list, tuple, set)) else v
    return f


def test_auswahl_kommt_aus_den_daten():
    o = WF.options(_baum())
    assert o[WF.GROUP] == ["Oberteile", "Schuhe", "Kopf & Gesicht", "Schmuck", "Brillen & Masken"]
    # Körper in der Reihenfolge von W.BODIES, Modder nach Name, „Unbekannt“ zuletzt
    assert o[WF.BODY] == ["vanilla", "ebb", "eve", "solo"]
    assert o[WF.AUTHOR] == ["Ana", "Hyst", "Lxr", ""]


def test_fach_hauptfach_mit_unterfaechern_und_einzeln():
    assert _namen(WF.apply(_baum(), _f(group=["Schuhe"]))) == {"Schuhe": ["Stiefel"]}
    assert _namen(WF.apply(_baum(), _f(group=["Kopf & Gesicht"]))) == {
        "Kopf & Gesicht": [], "Kopf & Gesicht/Schmuck": ["Kette"],
        "Kopf & Gesicht/Brillen & Masken": ["Brille"]}
    assert _namen(WF.apply(_baum(), _f(group=["Schmuck", "Schuhe"]))) == {
        "Schuhe": ["Stiefel"], "Kopf & Gesicht": [], "Kopf & Gesicht/Schmuck": ["Kette"]}


def test_core_mods_mit_ihren_zusaetzen():
    assert _namen(WF.apply(_baum(), _f(core=True))) == {
        "Oberteile": ["Jacke[Zusatz EBB,Zusatz EVE]"]}


def test_koerper_oder_innerhalb_und_zusatz_allein():
    # EBB: die Jacke selbst ist Vanilla, ihr EBB-Zusatz passt -- er kommt mit ihr
    assert _namen(WF.apply(_baum(), _f(body=["ebb"]))) == {
        "Oberteile": ["Jacke[Zusatz EBB]"], "Schuhe": ["Stiefel"]}
    assert _namen(WF.apply(_baum(), _f(body=["vanilla", "solo"]))) == {
        "Oberteile": ["Jacke[Zusatz EBB,Zusatz EVE]"], "Kopf & Gesicht": [],
        "Kopf & Gesicht/Schmuck": ["Kette"]}


def test_core_mods_mit_koerper_oder_modder():
    """Zusätze tragen „core“ nicht selbst -- sie zählen über ihre Haupt-Mod."""
    assert _namen(WF.apply(_baum(), _f(core=True, body=["ebb"]))) == {
        "Oberteile": ["Jacke[Zusatz EBB]"]}
    assert _namen(WF.apply(_baum(), _f(core=True, author=["Hyst"]))) == {
        "Oberteile": ["Jacke[Zusatz EBB,Zusatz EVE]"]}
    assert _namen(WF.apply(_baum(), _f(core=True, body=["solo"]))) == {}


def test_modder_und_unbekannt():
    assert _namen(WF.apply(_baum(), _f(author=[""]))) == {"Oberteile": ["Top"]}
    assert _namen(WF.apply(_baum(), _f(author=["Lxr"]))) == {
        "Oberteile": ["Jacke[Zusatz EBB,Zusatz EVE]"], "Kopf & Gesicht": [],
        "Kopf & Gesicht/Schmuck": ["Kette"]}


def test_zwei_gruppen_sind_und():
    assert _namen(WF.apply(_baum(), _f(body=["eve"], author=["Hyst"]))) == {
        "Oberteile": ["Jacke[Zusatz EVE]"], "Schuhe": ["Stiefel"]}
    assert _namen(WF.apply(_baum(), _f(group=["Schuhe"], author=["Lxr"]))) == {}


def test_gewaehltes_das_es_hier_nicht_gibt_filtert_weiter():
    """Filter „Schuhe“ in einem Profil ohne Schuhe: nichts zeigen, nicht alles --
    und im Menü steht „Schuhe“ weiter zum Abwählen."""
    ohne_schuhe = [g for g in _baum() if g[0] != "Schuhe"]
    f = _f(group=["Schuhe"])
    assert WF.apply(ohne_schuhe, f) == []
    o = WF.with_chosen(WF.options(ohne_schuhe), _f(group=["Schuhe"], author=["Weg"]))
    assert o[WF.GROUP][-1] == "Schuhe" and o[WF.AUTHOR][-1] == "Weg"


def test_fach_umbenannt_filter_zieht_mit():
    f = _f(group=["Schuhe", "Hosen"])
    assert WF.rename_group(f, "Schuhe", "Stiefel & Schuhe") is True
    assert f[WF.GROUP] == {"Stiefel & Schuhe", "Hosen"}
    assert WF.rename_group(f, "Gibt es nicht", "X") is False


def test_steht_in_den_daten():
    assert WF.contains(_baum(), folder="Zusatz EVE") is True
    assert WF.contains(_baum(), folder="Kette") is True
    assert WF.contains(_baum(), folder="Fehlt") is False
    assert WF.contains(_baum(), group="Schmuck") is True
    assert WF.contains(_baum(), group="Fehlt") is False


def test_filter_uebersteht_den_neustart(monkeypatch):
    speicher = {}

    class _Einst:
        def value(self, k, default=None, type=None):
            return speicher.get(k, default)

        def setValue(self, k, v):
            speicher[k] = v

    monkeypatch.setattr(WF, "QSettings", _Einst)
    WF.save(_f(group=["Schuhe"], core=True, body=["ebb"], author=["", "Hyst"]))
    f = WF.load()
    assert f == _f(group=["Schuhe"], core=True, body=["ebb"], author=["", "Hyst"])
    speicher[WF.FILTER_KEY] = "kaputt{"
    assert WF.load() == WF.empty()
    speicher[WF.FILTER_KEY] = '{"group": "Schuhe", "core": "ja", "body": [1, "eve"]}'
    assert WF.load() == _f(body=["eve"])


def test_an_aus_farben_aus_dem_theme():
    assert WF.where_parts([("eve", True), ("ebb", False)]) == [
        ("● eve", "ok"), (" · ", "txt3"), ("○ ebb", "txt3")]
    assert WF.where_parts([]) == []


_FENSTER = _INSTANZ + """
from anvil.widgets._mod_list import wardrobe_filter as WF
hineinlegen()
# Kleid A in ebb aus
liste = json.loads((prof / "ebb" / "active_mods.json").read_text())
(prof / "ebb" / "active_mods.json").write_text(json.dumps([n for n in liste if n != "Kleid A"]))
(mods / "Kleid A" / "meta.ini").open("a", encoding="utf-8").write("nexusAuthor = Hyst\\n")
fenster._on_profile_changed("eve")
app.processEvents()
fenster._on_profile_changed("Default")
app.processEvents()
warten()
"""


def test_default_zeigt_an_und_aus_je_profil(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
a, b, c = item("Kleid A"), item("Jacke B"), item("Rock C")
ergebnis["wo"] = [x.data(4, WF.WHERE_ROLE) for x in (a, b, c)]
ergebnis["text"] = a.text(4)
ergebnis["tip"] = a.toolTip(4)
fenster._on_profile_changed("eve")
app.processEvents()
ergebnis["eve"] = item("Kleid A").data(4, WF.WHERE_ROLE)
ergebnis["eve_text"] = item("Kleid A").text(4)
""")
    assert ergebnis["wo"] == [[["ebb", False], ["eve", True]], [["eve", True]], [["ebb", True]]]
    # Text der Spalte bleibt (Suche/Sortieren), nur das Malen ist neu
    assert ergebnis["text"] == "ebb, eve"
    assert ergebnis["tip"] == "ebb: aus\neve: an"
    # Im Profil wie bisher
    assert ergebnis["eve"] is None
    assert ergebnis["eve_text"] == "✓ passt"


def test_filter_im_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
ergebnis["knopf_vorher"] = (pane.filter_btn.text(), pane.filter_btn.isChecked())
f = WF.empty(); f[WF.AUTHOR] = {"Hyst"}
pane._set_filter(f)
ergebnis["nur_hyst"] = baum()
ergebnis["knopf"] = (pane.filter_btn.text(), pane.filter_btn.isChecked())
ergebnis["gemerkt"] = sorted(WF.load()[WF.AUTHOR])
f = WF.empty(); f[WF.AUTHOR] = {"Hyst"}; f[WF.CORE] = True
pane._set_filter(f)
ergebnis["nichts"] = (baum(), not pane.hint.isHidden(), pane.hint.text())
# Neu füllen (z. B. Profilwechsel) behält den Filter
fenster._wardrobe_fill()
ergebnis["bleibt"] = baum()
# Die Suche will eine versteckte Mod sehen: Filter geht weg
ergebnis["nicht_da"] = (pane.select("Gibt es nicht"), WF.count(pane._filter))
ergebnis["gefunden"] = pane.select("Jacke B")
ergebnis["nach_suche"] = (WF.count(pane._filter), sorted(baum()))
# Menü baut sich und „Filter löschen“ ist nur mit Filter an
f = WF.empty(); f[WF.CORE] = True
pane._set_filter(f)
menu = WF.build_menu(pane, pane._filter, WF.options(pane._last[0]), lambda: pane._set_filter(pane._filter))
texte = [a.text() for a in menu.actions()]
ergebnis["menu"] = texte
loeschen = [a for a in menu.actions() if a.text() == "Filter löschen"][0]
ergebnis["loeschen_an"] = loeschen.isEnabled()
loeschen.trigger()
ergebnis["geloescht"] = (WF.count(pane._filter), pane.filter_btn.isChecked())
""")
    assert ergebnis["knopf_vorher"] == ["Filter ▾", False]
    assert ergebnis["nur_hyst"] == {"Sonstiges (1)": [["Kleid A", "EBB · EVE", "ebb, eve"]]}
    assert ergebnis["knopf"] == ["Filter (1) ▾", True]
    assert ergebnis["gemerkt"] == ["Hyst"]
    assert ergebnis["nichts"] == [{}, True, "Keine Kleidung passt zum Filter."]
    assert ergebnis["bleibt"] == {}
    # Was es gar nicht gibt, löscht den Filter nicht
    assert ergebnis["nicht_da"] == [False, 2]
    assert ergebnis["gefunden"] is True
    assert ergebnis["nach_suche"] == [0, ["Sonstiges (3)"]]
    assert ergebnis["menu"][:4] == ["Fach", "Core-Mods", "Körper", "Modder"]
    assert ergebnis["menu"][-1] == "Filter löschen"
    assert ergebnis["loeschen_an"] is True
    assert ergebnis["geloescht"] == [0, False]


def test_mod_in_keinem_profil_zeigt_strich(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from anvil.core import wardrobe as W
(mods / "Lose Hose").mkdir()
s = fenster._wardrobe_settings()
W.add_mods(s, ["Lose Hose"], next(iter(s["groups"])))
W.save_settings(prof, s)
fenster._wardrobe_fill()
x = item("Lose Hose")
ergebnis["lose"] = None if x is None else [x.text(4), x.data(4, WF.WHERE_ROLE), x.toolTip(4)]
""")
    assert ergebnis["lose"] == ["–", None, ""]


def test_knopf_zeigt_beim_offenen_menue_den_filter(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
gesehen = []
WF._StayOpenMenu.exec = lambda self, *a: gesehen.append(pane.filter_btn.isChecked())
pane.filter_btn.click()
ergebnis["ohne"] = (gesehen[-1], pane.filter_btn.isChecked())
f = WF.empty(); f[WF.CORE] = True
pane._set_filter(f)
pane.filter_btn.click()
ergebnis["mit"] = (gesehen[-1], pane.filter_btn.isChecked())
""")
    assert ergebnis["ohne"] == [False, False]
    assert ergebnis["mit"] == [True, True]


# ── Menü und Malen (ohne Hauptfenster) ───────────────────────────────

def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _menue(f, opts):
    _app()
    from PySide6.QtWidgets import QWidget
    eltern = QWidget()
    gerufen = []
    menu = WF.build_menu(eltern, f, opts, lambda: gerufen.append(1))
    unter = {a.text(): a.menu() for a in menu.actions() if a.menu() is not None}
    aktionen = {a.text(): a for a in menu.actions()}
    return eltern, menu, unter, aktionen, gerufen


def test_menue_haken_wirken_und_loeschen_wird_sofort_schaltbar():
    f = WF.empty()
    opts = {WF.GROUP: ["Hosen & Röcke", "Schuhe"], WF.BODY: ["ebb", "eve"],
            WF.AUTHOR: ["A & B", ""]}
    eltern, menu, unter, akt, gerufen = _menue(f, opts)
    loeschen = akt["Filter löschen"]
    assert loeschen.isEnabled() is False
    # „&“ steht doppelt, sonst zeigt Qt „Hosen _Röcke“
    fach = [a for a in unter["Fach"].actions()]
    assert [a.text() for a in fach] == ["Hosen && Röcke", "Schuhe"]
    fach[0].trigger()
    assert f[WF.GROUP] == {"Hosen & Röcke"} and gerufen == [1]
    assert loeschen.isEnabled() is True
    [a for a in unter["Körper"].actions() if a.text() == "EVE"][0].trigger()
    assert f[WF.BODY] == {"eve"}
    modder = [a for a in unter["Modder"].actions() if a.isCheckable()]
    assert [a.text() for a in modder] == ["A && B", "Unbekannt"]
    modder[1].trigger()
    assert f[WF.AUTHOR] == {""}
    akt["Core-Mods"].trigger()
    assert f[WF.CORE] is True
    akt["Core-Mods"].trigger()
    assert f[WF.CORE] is False
    fach[0].trigger()
    assert f[WF.GROUP] == set()
    loeschen.trigger()
    assert WF.count(f) == 0 and loeschen.isEnabled() is False


def test_menue_bleibt_beim_haken_offen():
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    f = WF.empty()
    eltern, menu, unter, akt, gerufen = _menue(f, {WF.GROUP: ["Schuhe"], WF.BODY: [], WF.AUTHOR: []})
    menu.popup(QPoint(10, 10))
    QTest.qWaitForWindowExposed(menu)
    kern = akt["Core-Mods"]
    QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(kern).center())
    assert f[WF.CORE] is True
    assert menu.isVisible() is True
    menu.close()


def test_viele_modder_stehen_in_einem_kasten_mit_suche():
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLineEdit, QListWidget
    namen = [f"Modder {i}" for i in range(40)] + ["Hyst & Co", ""]
    f = WF.empty()
    f[WF.AUTHOR].add("Modder 3")
    eltern, menu, unter, akt, gerufen = _menue(f, {WF.GROUP: [], WF.BODY: [], WF.AUTHOR: namen})
    feld = unter["Modder"].findChild(QLineEdit)
    liste = unter["Modder"].findChild(QListWidget)
    assert feld is not None and liste is not None
    # keine Menü-Einträge je Modder mehr -- sonst wird das Menü bildschirmhoch
    assert not [a for a in unter["Modder"].actions() if a.isCheckable()]
    texte = [liste.item(i).text() for i in range(liste.count())]
    assert texte[-2:] == ["Hyst & Co", "Unbekannt"]          # „&“ ohne Verdopplung
    assert liste.item(3).checkState() == Qt.CheckState.Checked
    # höchstens zwölf Zeilen hoch, der Rest per Rollbalken
    zeile = liste.sizeHintForRow(0)
    assert liste.height() == zeile * 12 + 2 * liste.frameWidth()
    assert 260 <= liste.width() <= 460
    feld.setText("& co")
    sichtbar = [liste.item(i).text() for i in range(liste.count()) if not liste.item(i).isHidden()]
    assert sichtbar == ["Hyst & Co"]
    # Klick auf die Zeile setzt den Haken -- und nimmt ihn beim zweiten Klick wieder
    liste.itemClicked.emit(liste.item(40))
    assert f[WF.AUTHOR] == {"Modder 3", "Hyst & Co"} and gerufen == [1]
    assert akt["Filter löschen"].isEnabled() is True
    liste.itemClicked.emit(liste.item(41))
    assert "" in f[WF.AUTHOR]
    liste.itemClicked.emit(liste.item(40))
    assert f[WF.AUTHOR] == {"Modder 3", ""}
    assert liste.item(40).checkState() == Qt.CheckState.Unchecked
    # echter Mausklick auf Text und auf das Haken-Feld: je genau ein Wechsel, nie doppelt
    feld.clear()
    box = liste.parentWidget()
    box.show()
    QTest.qWaitForWindowExposed(box)
    vorher = set(f[WF.AUTHOR])
    rect = liste.visualItemRect(liste.item(0))
    QTest.mouseClick(liste.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert f[WF.AUTHOR] == vorher | {"Modder 0"}
    from PySide6.QtCore import QPoint
    haken = QPoint(rect.left() + liste.style().pixelMetric(liste.style().PixelMetric.PM_IndicatorWidth) // 2 + 4,
                   rect.center().y())
    QTest.mouseClick(liste.viewport(), Qt.MouseButton.LeftButton, pos=haken)
    assert f[WF.AUTHOR] == vorher
    assert liste.item(0).checkState() == Qt.CheckState.Unchecked
    box.close()


def test_modder_kasten_mit_tastatur():
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLineEdit, QListWidget
    namen = [f"Modder {i}" for i in range(20)] + ["Hyst"]
    f = WF.empty()
    eltern, menu, unter, akt, gerufen = _menue(f, {WF.GROUP: [], WF.BODY: [], WF.AUTHOR: namen})
    feld = unter["Modder"].findChild(QLineEdit)
    liste = unter["Modder"].findChild(QListWidget)
    box = liste.parentWidget()
    assert box.focusProxy() is feld
    box.show()
    QTest.qWaitForWindowExposed(box)
    # Suchen und Enter: der erste Treffer bekommt den Haken, das Menü bleibt (Taste geschluckt)
    feld.setFocus()
    QTest.keyClicks(feld, "hys")
    QTest.keyClick(feld, Qt.Key.Key_Return)
    assert f[WF.AUTHOR] == {"Hyst"}
    # ↓ in die Liste, Leertaste schaltet, ↑ zurück ins Suchfeld
    feld.clear()
    QTest.keyClick(feld, Qt.Key.Key_Down)
    assert liste.currentItem() is liste.item(0)
    QTest.keyClick(liste, Qt.Key.Key_Space)
    assert "Modder 0" in f[WF.AUTHOR]
    QTest.keyClick(liste, Qt.Key.Key_Enter)
    assert "Modder 0" not in f[WF.AUTHOR]
    # ↑ in der ersten Zeile geht zurück ins Suchfeld (offscreen hat kein Fenster den Fokus -- gezählt)
    zurueck = []
    feld.setFocus = lambda: zurueck.append(1)
    QTest.keyClick(liste, Qt.Key.Key_Up)
    assert zurueck == [1]
    box.close()


def test_klick_auf_den_rand_des_kastens_laesst_das_menue_offen():
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QListWidget
    namen = [f"Modder {i}" for i in range(20)]
    eltern, menu, unter, akt, gerufen = _menue(WF.empty(), {WF.GROUP: [], WF.BODY: [], WF.AUTHOR: namen})
    modder = unter["Modder"]
    modder.popup(QPoint(10, 10))
    QTest.qWaitForWindowExposed(modder)
    from PySide6.QtWidgets import QWidgetAction
    platz = next(a for a in modder.actions() if isinstance(a, QWidgetAction))
    modder.setActiveAction(platz)
    rand = modder.actionGeometry(platz).topLeft() + QPoint(2, 2)
    QTest.mouseClick(modder, Qt.MouseButton.LeftButton, pos=rand)
    assert modder.isVisible() is True
    assert modder.findChild(QListWidget) is not None
    modder.close()


def test_wenige_modder_bleiben_normale_haken():
    from PySide6.QtWidgets import QListWidget
    namen = [f"Modder {i}" for i in range(11)]
    eltern, menu, unter, *_ = _menue(WF.empty(), {WF.GROUP: [], WF.BODY: [], WF.AUTHOR: namen})
    assert unter["Modder"].findChild(QListWidget) is None
    assert len([a for a in unter["Modder"].actions() if a.isCheckable()]) == 11


def test_an_und_aus_werden_in_ihren_farben_gemalt():
    _app()
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem
    baum = QTreeWidget()
    baum.setColumnCount(1)
    baum.resize(400, 60)
    maler = WF.WhereDelegate(baum)
    maler.colors = {"ok": QColor("#00ff00"), "txt3": QColor("#ff0000"), "txt": QColor("#0000ff")}
    baum.setItemDelegateForColumn(0, maler)
    item = QTreeWidgetItem(["ebb, eve"])
    item.setData(0, WF.WHERE_ROLE, [("eve", True), ("ebb", False)])
    baum.addTopLevelItem(item)
    baum.show()
    _app().processEvents()
    bild = baum.viewport().grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
    farben = set()
    for y in range(bild.height()):
        for x in range(bild.width()):
            c = bild.pixelColor(x, y)
            if c.green() > 200 and c.red() < 60:
                farben.add("an")
            if c.red() > 200 and c.green() < 60:
                farben.add("aus")
    assert farben == {"an", "aus"}
    # Links das Grüne (eve an), rechts das Rote (ebb aus)
    xs = {"an": [], "aus": []}
    for y in range(bild.height()):
        for x in range(bild.width()):
            c = bild.pixelColor(x, y)
            if c.green() > 200 and c.red() < 60:
                xs["an"].append(x)
            elif c.red() > 200 and c.green() < 60:
                xs["aus"].append(x)
    assert max(xs["an"]) < max(xs["aus"])
    # Ausgewählt: alles in der Auswahl-Textfarbe, kein Grün/Rot mehr
    baum.setCurrentItem(item)
    item.setSelected(True)
    _app().processEvents()
    bild = baum.viewport().grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
    bunt = [(x, y) for y in range(bild.height()) for x in range(bild.width())
            if (bild.pixelColor(x, y).green() > 200 and bild.pixelColor(x, y).red() < 60
                and bild.pixelColor(x, y).blue() < 60)
            or (bild.pixelColor(x, y).red() > 200 and bild.pixelColor(x, y).green() < 60
                and bild.pixelColor(x, y).blue() < 60)]
    assert bunt == []
    # … sondern in der Textfarbe des Themes (txt), wie die anderen Spalten
    blau = [1 for y in range(bild.height()) for x in range(bild.width())
            if bild.pixelColor(x, y).blue() > 200 and bild.pixelColor(x, y).red() < 60
            and bild.pixelColor(x, y).green() < 60]
    assert blau
    # Breite wie gemalt, nicht wie „ebb, eve“
    from PySide6.QtWidgets import QStyleOptionViewItem
    opt = QStyleOptionViewItem()
    opt.initFrom(baum)
    idx = baum.indexFromItem(item, 0)
    fm = baum.fontMetrics()
    assert maler.sizeHint(opt, idx).width() >= fm.horizontalAdvance("● eve · ○ ebb")


def test_zeilen_im_fenster_bringen_modder_core_und_koerper(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
from anvil.core import wardrobe as W
ergebnis["maler"] = isinstance(pane.tree.itemDelegateForColumn(4), WF.WhereDelegate)
(mods / "Rock C" / "meta.ini").open("a", encoding="utf-8").write("author = Rex\\n")
s = fenster._wardrobe_settings()
s["addons"]["Jacke B"] = "Kleid A"
W.save_settings(prof, s)
fenster._on_profile_changed("eve")
app.processEvents()
pane.show_all.setChecked(True)
app.processEvents()
def zeile(n):
    for haupt, zs, kinder in pane._last[0]:
        for z in zs:
            for x in [z] + (z.get("children") or []):
                if x["folder"] == n:
                    return [x["author"], x["core"], x["body_tags"]]
ergebnis["zeilen"] = {n: zeile(n) for n in ("Kleid A", "Jacke B", "Rock C")}
# Ohne Eintrag in der Liste liest der Kleiderschrank die meta.ini selbst
(mods / "Kleid A" / "meta.ini").open("a", encoding="utf-8").write("author = Alt\\n")
fenster._current_mod_entries = [e for e in fenster._current_mod_entries
                                if e.name not in ("Rock C", "Kleid A")]
fenster._wardrobe_fill()
ergebnis["ohne_eintrag"] = {n: zeile(n)[0] for n in ("Kleid A", "Rock C")}
""")
    assert ergebnis["maler"] is True
    assert ergebnis["zeilen"] == {
        "Kleid A": ["Hyst", True, ["ebb", "eve"]],
        "Jacke B": ["", False, ["eve"]],
        # Rock C liegt nicht in eve: Modder aus der meta.ini (author)
        "Rock C": ["Rex", False, []]}
    # nexusAuthor vor author
    assert ergebnis["ohne_eintrag"] == {"Kleid A": "Hyst", "Rock C": "Rex"}


def test_fach_umbenannt_im_bereich(monkeypatch):
    _app()
    speicher = {}

    class _Einst:
        def value(self, k, default=None, type=None):
            return speicher.get(k, default)

        def setValue(self, k, v):
            speicher[k] = v

    from anvil.widgets._mod_list import wardrobe as WP
    monkeypatch.setattr(WF, "QSettings", _Einst)
    monkeypatch.setattr(WP, "QSettings", _Einst)
    pane = WP.WardrobePane()
    pane._filter = _f(group=["Schuhe", "Hosen"])
    pane.rename_state("Schuhe", "Treter")
    assert pane._filter[WF.GROUP] == {"Treter", "Hosen"}
    assert WF.load()[WF.GROUP] == {"Treter", "Hosen"}


def test_filter_wechsel_behaelt_schalter_status_und_hinweis(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FENSTER + """
fenster._on_profile_changed("eve")
app.processEvents()
item("Jacke B").setCheckState(0, Qt.CheckState.Unchecked)
app.processEvents()
ergebnis["eve"] = an("eve")
f = WF.empty(); f[WF.AUTHOR] = {"Hyst"}
pane._set_filter(f)
pane._set_filter(WF.empty())
ergebnis["schalter"] = item("Jacke B").checkState(0) == Qt.CheckState.Checked
# „Prüfe …“ steht direkt an der Leiste -- der Filter lässt es stehen
pane.bar.set_status("Prüfe …")
f = WF.empty(); f[WF.CORE] = True
pane._set_filter(f)
ergebnis["status"] = pane.bar.status()
# Ganz leer: der Hinweis sagt, wie man etwas hineinlegt, nicht „passt nicht zum Filter“
pane.show_data([], "", "Leer-Hinweis")
ergebnis["hinweis"] = pane.hint.text()
""")
    assert ergebnis["eve"] == ["Kleid A", "Pistole"]
    assert ergebnis["schalter"] is False
    assert ergebnis["status"] == "Prüfe …"
    assert ergebnis["hinweis"] == "Leer-Hinweis"


def test_modder_kasten_misst_mit_der_schrift_aus_dem_design():
    """Mit der Schrift aus dem Design (14 px) passen genau zwölf ganze Zeilen."""
    from PySide6.QtWidgets import QListWidget
    from anvil.styles.dark_theme import apply_theme
    app = _app()
    alt = app.styleSheet()
    try:
        apply_theme(app, "Anvil Cyberpunk")
        namen = [f"Modder {i}" for i in range(30)]
        eltern, menu, unter, *_ = _menue(WF.empty(), {WF.GROUP: [], WF.BODY: [], WF.AUTHOR: namen})
        liste = unter["Modder"].findChild(QListWidget)
        liste.parentWidget().show()
        _app().processEvents()
        assert liste.font().pixelSize() == 14
        assert liste.height() == liste.sizeHintForRow(0) * 12 + 2 * liste.frameWidth()
        liste.parentWidget().close()
    finally:
        app.setStyleSheet(alt)


def test_mit_der_tastatur_ins_suchfeld_und_haken_setzen():
    """Menü per Tastatur öffnen: der Fokus steht im Suchfeld, Tippen und Enter setzen den Haken."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLineEdit
    namen = [f"Modder {i}" for i in range(20)] + ["Hyst"]
    f = WF.empty()
    eltern, menu, unter, akt, gerufen = _menue(f, {WF.GROUP: [], WF.BODY: [], WF.AUTHOR: namen})
    modder = unter["Modder"]
    feld = modder.findChild(QLineEdit)
    modder.popup(QPoint(10, 10))
    QTest.qWaitForWindowExposed(modder)
    modder.activateWindow()
    for _ in range(5):
        QApplication.processEvents()
        QTest.qWait(10)
    assert QApplication.focusWidget() is feld
    QTest.keyClicks(feld, "hyst")
    QTest.keyClick(feld, Qt.Key.Key_Return)
    assert f[WF.AUTHOR] == {"Hyst"} and modder.isVisible()
    modder.close()
