"""Kleiderschrank-Fächer im echten Fenster: einsortieren, Unterfächer, umbenennen,
von Hand verschieben, Hosen-Regel, Farbe für Weitergeleitetes."""

from tests.test_kleiderschrank_fenster import _INSTANZ

_FAECHER = _INSTANZ + """
def tweak(n, text):
    ziel = mods / n / "r6" / "tweaks" / "x.yaml"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(text, encoding="utf-8")
tweak("Kleid A", "Items.kleid:\\n  $base: Items.GenericInnerChestClothing\\n")
tweak("Jacke B", "Items.kette:\\n  placementSlots: OutfitSlots.Neckwear\\n")
tweak("Rock C", "Items.rock:\\n  $base: Items.GenericLegClothing\\n")
# Rock nur für Vanilla gemacht -- für Hosen zählt nur der Po: passt auch auf EBB
from anvil.core import wardrobe as _W
_W.write_cached(mods / "Rock C", {"vanilla"}, _W.SOURCE_ARCHIVE, _W.signature(mods / "Rock C"), "legs")
def faecher():
    aus = {}
    def lauf(item, tiefe):
        if item.data(0, FOLDER_ROLE):
            return
        aus[("  " * tiefe) + item.text(0)] = [
            item.child(j).text(1) for j in range(item.childCount())
            if item.child(j).data(0, FOLDER_ROLE)]
        for j in range(item.childCount()):
            lauf(item.child(j), tiefe + 1)
    for i in range(pane.tree.topLevelItemCount()):
        lauf(pane.tree.topLevelItem(i), 0)
    return aus
def finde(name):
    stapel = [pane.tree.topLevelItem(i) for i in range(pane.tree.topLevelItemCount())]
    while stapel:
        it = stapel.pop()
        if it.data(0, FOLDER_ROLE) == name:
            return it
        stapel += [it.child(j) for j in range(it.childCount())]
def einstellungen():
    return json.loads((prof / "Default" / "wardrobe.json").read_text())
"""


def test_faecher_einsortieren_umbenennen_von_hand(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FAECHER + """
hineinlegen()
ergebnis["default"] = faecher()
ergebnis["log"] = [z for z in log if "einsortiert" in z]
ergebnis["rock"] = wo("Rock C")
ergebnis["markierung"] = (finde("Rock C").text(3), finde("Rock C").toolTip(3))
s = einstellungen()
ergebnis["origin"] = s["origin"]
ergebnis["auto"] = sorted(s["auto"])
# Weitergeleitet in mehrere Profile: Farbe der geteilten Mods
from anvil.models.mod_list_model import _shared_color
fenster._on_profile_changed("eve")
app.processEvents()
ergebnis["farbe"] = finde("Kleid A").foreground(1).color().name() == _shared_color().lower()
fenster._on_profile_changed("Default")
app.processEvents()
# Umbenennen
import anvil._mainwindow.wardrobe_groups as WG
WG.get_text_input = lambda *a, **k: ("Shirts", True)
fenster._wardrobe_rename_group("Oberteile")
ergebnis["umbenannt"] = [k for k in faecher() if k.startswith("Shirts")]
WG.get_text_input = lambda *a, **k: ("Schuhe", True)
fenster._wardrobe_rename_group("Shirts")
ergebnis["vergeben"] = [k for k in faecher() if k.startswith("Shirts")]
# Von Hand in „Schuhe“: Anvil holt es nicht zurück
fenster._wardrobe_put_in(["Kleid A"], "Schuhe")
app.processEvents()
fenster._wardrobe_resort(fenster._wardrobe_settings())
ergebnis["von_hand"] = einstellungen()["mods"]["Kleid A"]
# Genauer erkannt (nach der Prüfung): Rock wandert mit
_W.write_cached(mods / "Rock C", {"vanilla"}, _W.SOURCE_ARCHIVE, _W.signature(mods / "Rock C"), "feet")
fenster._wardrobe_resort(fenster._wardrobe_settings())
ergebnis["gewandert"] = einstellungen()["mods"]["Rock C"]
ergebnis["log2"] = [z for z in log if "→" in z or "heißt jetzt" in z]
""")
    assert ergebnis["default"] == {
        "Oberteile (1)": ["Kleid A"],
        "Hosen & Röcke (1)": ["Rock C"],
        "Kopf & Gesicht (1)": [],
        "  Schmuck (1)": ["Jacke B"],
    }
    assert ergebnis["log"] == ["Kleiderschrank: 3 Mods in ihre Fächer einsortiert"]
    # Vanilla-Rock: EBB hat Vanilla-Beine -> ebb; EVE nicht
    assert ergebnis["rock"] == ["ebb"]
    # Spalte: was die Mod nennt; Tooltip: wohin sie als Hose noch passt
    assert ergebnis["markierung"][0] == "Vanilla"
    assert "Passt zu: Vanilla · VTK Vanilla HD · EVB · VBR · EBB" in ergebnis["markierung"][1]
    assert ergebnis["origin"] == {"Kleid A": "Kleidung", "Jacke B": "Kleidung", "Rock C": "Kleidung"}
    assert ergebnis["auto"] == ["Jacke B", "Kleid A", "Rock C"]
    assert ergebnis["farbe"] is True
    assert ergebnis["umbenannt"] == ["Shirts (1)"]
    assert ergebnis["vergeben"] == ["Shirts (1)"]              # „Schuhe“ gibt es schon
    assert ergebnis["von_hand"] == "Schuhe"
    assert ergebnis["gewandert"] == "Schuhe"
    assert "Kleiderschrank: Fach „Oberteile“ heißt jetzt „Shirts“" in ergebnis["log2"]
    assert "Kleiderschrank: „Rock C“ → Schuhe" in ergebnis["log2"]


def test_menue_fach_aendern(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FAECHER + """
hineinlegen()
from PySide6.QtWidgets import QMenu
menu = QMenu()
fenster._wardrobe_group_menu(menu, ["Kleid A"], "Oberteile")
ergebnis["menue"] = [a.text() for a in menu.actions() if a.text()]
ergebnis["haken"] = [a.text() for a in menu.actions() if a.isChecked()]
# Automatisch einsortieren holt eine von Hand verschobene Mod zurück
fenster._wardrobe_put_in(["Kleid A"], "Schuhe")
fenster._wardrobe_put_in(["Kleid A"], None)
ergebnis["zurueck"] = einstellungen()["mods"]["Kleid A"]
""")
    assert ergebnis["menue"] == [
        "Automatisch einsortieren", "Oberteile", "Hosen & Röcke", "Outfits", "Schuhe",
        "Kopf & Gesicht › Schmuck", "Kopf & Gesicht › Brillen & Masken",
        "Kopf & Gesicht › Kopfbedeckung", "Sonstiges", "Neues Fach …"]
    assert ergebnis["haken"] == ["Oberteile"]
    assert ergebnis["zurueck"] == "Oberteile"


def test_eigenes_fach_von_hand_und_menue_am_fach(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FAECHER + """
# Erst in ein eigenes Fach, dessen Name den Körper sagt
fenster._on_profile_changed("Default")
app.processEvents()
fenster._wardrobe_put_in(["Jacke B"], "kleidung - eve")
warten()
# Dann von Hand in ein festes: der alte Fachname bleibt als Hinweis
fenster._wardrobe_put_in(["Jacke B"], None)
ergebnis["herkunft"] = einstellungen()["origin"].get("Jacke B")
# Von Hand gesetzt: keine Hosen-Regel (Rock nur Vanilla -> nicht nach ebb)
koerper("Rock C", "vanilla")
fenster._wardrobe_put_in(["Rock C"], None)
warten()
ergebnis["rock"] = sorted(fenster._wardrobe_tags("Rock C", fenster._wardrobe_settings())[0])
# Rechtsklick auf ein Fach: umbenennen + das gewohnte Menü der Auswahl
from PySide6.QtWidgets import QMenu
import anvil._mainwindow.wardrobe_groups as WG
gesehen = []
class _Menue(QMenu):
    def exec(self, *a):
        gesehen.extend(x.text() for x in self.actions() if x.text())
WG.QMenu = _Menue
fenster._wardrobe_group_context("Schmuck", ["Jacke B"], None)
ergebnis["menue"] = gesehen[:3]
ergebnis["menue_alle"] = list(gesehen)
# Zugeklappt bleibt zugeklappt, auch nach dem Umbenennen
kopf = next(pane.tree.topLevelItem(i) for i in range(pane.tree.topLevelItemCount())
            if pane.tree.topLevelItem(i).text(0).startswith("Hosen"))
kopf.setExpanded(False)
import anvil._mainwindow.wardrobe_groups as WG
WG.get_text_input = lambda *a, **k: ("Beine", True)
fenster._wardrobe_rename_group("Hosen & Röcke")
app.processEvents()
kopf = next(pane.tree.topLevelItem(i) for i in range(pane.tree.topLevelItemCount())
            if pane.tree.topLevelItem(i).text(0).startswith("Beine"))
ergebnis["zu"] = kopf.isExpanded()
from PySide6.QtCore import QSettings
ergebnis["gemerkt"] = "Beine" in (QSettings().value("wardrobe/closed_groups", [], type=list) or [])
""")
    assert ergebnis["herkunft"] == "kleidung - eve"
    assert ergebnis["rock"] == ["vanilla"]
    assert ergebnis["menue"][0] == "Fach umbenennen …"
    assert len(ergebnis["menue"]) == 3          # dazu das Menü der ausgewählten Mod
    assert "Aus dem Kleiderschrank nehmen (1)" in ergebnis["menue_alle"]
    assert ergebnis["zu"] is False
    assert ergebnis["gemerkt"] is True


def test_menue_nexus_seite(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FAECHER + """
import configparser
_cp = configparser.ConfigParser(interpolation=None)
_cp.optionxform = str
_cp.read(mods / "Kleid A" / "meta.ini", encoding="utf-8")
_cp["General"]["modid"] = "4711"
with open(mods / "Kleid A" / "meta.ini", "w", encoding="utf-8") as f:
    _cp.write(f)
fenster._reload_mod_list()
app.processEvents()
hineinlegen()
import anvil._mainwindow.nexus_query as NQ
geoeffnet = []
NQ.host_open_url = geoeffnet.append
from PySide6.QtWidgets import QMenu
for name in ("Kleid A", "Jacke B"):
    menu = QMenu()
    fenster._wardrobe_context_fill(menu, [name])
    aktionen = {a.text(): a for a in menu.actions() if a.text()}
    ergebnis[name] = "Nexus-Seite öffnen" in aktionen
    if name == "Kleid A":
        aktionen["Nexus-Seite öffnen"].trigger()
ergebnis["url"] = geoeffnet
""")
    assert ergebnis["Kleid A"] is True
    assert ergebnis["Jacke B"] is False           # ohne Nexus-Nummer kein Eintrag
    assert ergebnis["url"] == ["https://www.nexusmods.com/cyberpunk2077/mods/4711"]


def test_knoepfe_in_der_leiste(tmp_path):
    from PySide6.QtCore import QPoint, QSettings, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    # Klapp-Zustand nicht ins echte Home schreiben
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path))
    QSettings().remove("wardrobe/collapsed")
    from anvil.widgets._mod_list.wardrobe import WardrobePane
    from anvil.styles.dark_theme import load_theme
    pane = WardrobePane()
    pane.setStyleSheet(load_theme("Anvil Dunkel"))   # mit Rand (padding) wie im Programm
    pane.show()
    knoepfe = (pane.choose_body, pane.show_all, pane.rescan)
    # Sie stehen in der Leiste, nicht mehr in einer eigenen Zeile darüber der Liste
    assert all(k.parent() is pane.bar for k in knoepfe)
    assert not any(k.isVisible() for k in knoepfe)        # zugeklappt: weg
    pane.bar.expand()
    assert all(k.isVisible() for k in knoepfe)
    # Ein Klick mit der Maus auf einen Knopf klappt nicht zu
    gesehen = []
    pane.rescan_requested.connect(lambda: gesehen.append(1))
    QTest.mouseClick(pane.rescan, Qt.MouseButton.LeftButton)
    assert gesehen == [1] and not pane.bar.collapsed
    QTest.mouseClick(pane.show_all, Qt.MouseButton.LeftButton)
    assert pane.show_all.isChecked() and not pane.bar.collapsed
    # Auch nicht auf den Rand neben dem Haken
    QTest.mouseClick(pane.show_all, Qt.MouseButton.LeftButton, pos=QPoint(1, pane.show_all.height() // 2))
    assert not pane.bar.collapsed
    # Die freie Leiste klappt wie bisher
    QTest.mouseClick(pane.bar._label, Qt.MouseButton.LeftButton)
    assert pane.bar.collapsed
    pane.deleteLater()


def test_warnung_wenn_eigener_name_anders_sagt(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_FAECHER + """
hineinlegen()
# Marc hat „EBB“ angehängt, die Mod selbst ist für EVE
(mods / "Shirt EBB").mkdir()
_W.write_cached(mods / "Shirt EBB", {"eve"}, _W.SOURCE_NAME, _W.signature(mods / "Shirt EBB"), "top")
# Bei Hosen zählt nur der Po: Vanilla-Hose mit „EBB“ im Namen passt, keine Warnung
(mods / "Hose EBB").mkdir()
_W.write_cached(mods / "Hose EBB", {"vanilla"}, _W.SOURCE_NAME, _W.signature(mods / "Hose EBB"), "legs")
(mods / "Kleid EBB").mkdir()
_W.write_cached(mods / "Kleid EBB", {"ebb"}, _W.SOURCE_OWN, _W.signature(mods / "Kleid EBB"), "top")
s = _W.load_settings(prof)
s["mods"]["Hose EBB"] = "Hosen & Röcke"
s["mods"]["Shirt EBB"] = "Oberteile"
s["mods"]["Kleid EBB"] = "Oberteile"
_W.save_settings(prof, s)
fenster._on_profile_changed("Default")
app.processEvents()
fenster._wardrobe_fill()
def zeile(n):
    it = finde(n)
    return (it.text(3), it.toolTip(3)) if it is not None else None
ergebnis["top"] = zeile("Shirt EBB")
ergebnis["hose"] = zeile("Hose EBB")
ergebnis["kleid"] = zeile("Kleid EBB")
""")
    assert ergebnis["top"][0] == "⚠ EVE"
    assert "Mod-Name in Anvil sagt EBB, die Mod selbst ist für EVE" in ergebnis["top"][1]
    assert ergebnis["hose"][0] == "Vanilla"
    # Nur der eigene Name sagt etwas: Hinweis, keine Warnung
    assert ergebnis["kleid"][0] == "EBB"
    assert "Nur der Mod-Name in Anvil" in ergebnis["kleid"][1]
