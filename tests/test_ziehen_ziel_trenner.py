"""Beim Ziehen leuchtet der Trenner, in den die Mods fallen (Marc 21.12.)."""

from tests.test_suche_mit_update import _e, _echter_proxy, app  # noqa: F401

_LISTE = [_e("optimierung_separator", sep=True), _e("Project E3 - UI"), _e("E3 HUD"),
          _e("deaktiviert_subseparator", sub=True), _e("Versteckt"),
          _e("Project E3_subseparator", sub=True),
          _e("cars_separator", sep=True), _e("Oranje3 e3")]


def test_ziel_trenner_beim_filtern(app):
    from anvil.widgets._mod_list.drop_target import target_rows
    proxy, _q = _echter_proxy(_LISTE, "e3")
    sichtbar = [_LISTE[proxy.mapToSource(proxy.index(r, 0)).row()].name
                for r in range(proxy.rowCount())]
    assert sichtbar == ["optimierung_separator", "Project E3 - UI", "E3 HUD",
                        "Project E3_subseparator", "cars_separator", "Oranje3 e3"]
    gezogen = [1, 2]
    # Linie unter „Project E3“ (Marcs Bild): die Mods kommen IN den Unter-Trenner
    assert target_rows(proxy, 4, gezogen) == (6, 5)
    # Unter „cars“: in „cars“
    assert target_rows(proxy, 5, gezogen) == (7, 6)
    # An der eigenen Stelle: keine Ablage, kein Rahmen
    assert target_rows(proxy, 1, gezogen) == (-1, -1)


def test_ziel_trenner_ohne_filter(app):
    from anvil.widgets._mod_list.drop_target import target_rows
    proxy, _q = _echter_proxy(_LISTE, "")
    assert target_rows(proxy, 5, [7]) == (5, 3)     # vor „Project E3“: noch in „deaktiviert“
    assert target_rows(proxy, 6, [7]) == (6, 5)     # unter „Project E3“: hinein
    assert target_rows(proxy, 0, [7]) == (0, -1)    # ganz oben: kein Trenner
    assert target_rows(proxy, 7, [7]) == (-1, -1)   # an eigener Stelle: keine Marke
    assert target_rows(proxy, 8, [7]) == (-1, -1)


def test_mitgewaehlter_trenner_bleibt_ziel(app):
    from anvil.widgets._mod_list.drop_target import target_rows
    liste = [_e("A_separator", sep=True), _e("m1 x"), _e("B_separator", sep=True), _e("m2 x"),
             _e("m3 x"), _e("C_separator", sep=True), _e("m4 x")]
    # Gewählt: Trenner B + m4; Linie unter B -- das Modell bewegt nur m4, B bleibt stehen
    for text in ("", "x"):
        proxy, _q = _echter_proxy(liste, text)
        assert target_rows(proxy, 3, [2, 6]) == (3, 2)


def test_gruppe_mit_luecke_zeigt_marke(app):
    from anvil.widgets._mod_list.drop_target import target_rows
    liste = [_e("S_separator", sep=True), _e("h1"), _e("b1"), _e("h2")]
    proxy, quelle = _echter_proxy(liste, "", gruppen={"h1": "g", "h2": "g"})
    quelle._rows[1].is_group_head = True
    # „h1“ direkt unter sich loslassen: das Modell holt „h2“ heran -- also Marke zeigen
    assert target_rows(proxy, 2, [1]) == (2, 0)
    # Gruppe am Stück: an eigener Stelle nichts
    proxy, quelle = _echter_proxy(liste, "", gruppen={"h1": "g", "b1": "g"})
    quelle._rows[1].is_group_head = True
    assert target_rows(proxy, 3, [1]) == (-1, -1)


_RAHMEN = """
from PySide6.QtCore import QSettings
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication
import json
fenster.plugin_loader.get_game = lambda kurz: None
ordner = fenster.instance_manager.instances_path() / "Spiel"
reihe = ["HUD_separator", "Mod A", "Ziel_subseparator", "Mod B"]
for mod in reihe:
    (ordner / ".mods" / mod).mkdir(parents=True)
(ordner / ".downloads").mkdir()
(ordner / ".overwrite").mkdir()
(ordner / ".profiles" / "Default").mkdir(parents=True)
for datei in (ordner / ".profiles" / "Default" / "modlist.txt", ordner / ".profiles" / "modlist.txt"):
    datei.write_text("".join("+" + m + chr(10) for m in reihe))
(ordner / ".profiles" / "Default" / "active_mods.json").write_text(json.dumps(reihe))
ini = QSettings(str(ordner / ".anvil.ini"), QSettings.Format.IniFormat)
ini.beginGroup("General"); ini.setValue("game_name", "Spiel"); ini.setValue("game_short_name", "probe")
ini.setValue("selected_profile", "Default"); ini.endGroup(); ini.sync()
fenster.instance_manager.set_current_instance("Spiel")
fenster.switch_instance("Spiel")
fenster.resize(1200, 700); fenster.show()
QApplication.processEvents()
baum = fenster._mod_list_view._tree
proxy = baum.model()
namen = [proxy.sourceModel()._rows[proxy.mapToSource(proxy.index(r, 0)).row()].folder_name
         for r in range(proxy.rowCount())]
ziel = namen.index("Ziel_subseparator")
akzent = baum.palette().color(QPalette.ColorRole.Link)
def zaehle():
    bild = baum.viewport().grab().toImage()
    r = baum.visualRect(proxy.index(ziel, 0))
    return sum(1 for x in range(2, bild.width() - 2, 3)
               if bild.pixelColor(x, r.top() + 1).rgb() == akzent.rgb())
ergebnis["ohne"] = zaehle()
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QDragMoveEvent
from anvil.widgets._mod_list import drop_target
model = proxy.sourceModel()
b = namen.index("Mod A")
mime = model.mimeData([proxy.mapToSource(proxy.index(b, 0))])
r = baum.visualRect(proxy.index(ziel, 0))
ev = QDragMoveEvent(QPoint(300, r.bottom() - 2), Qt.DropAction.MoveAction, mime,
                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
ev.accept()
baum.selectionModel().clearSelection()
drop_target.track(baum, ev)
ergebnis["marke"] = list(baum._drop_mark or ())
ergebnis["ziel"] = ziel
ergebnis["mit"] = zaehle()
import os
if os.environ.get("RAHMEN_BILD"):
    baum.viewport().grab().save(os.environ["RAHMEN_BILD"])
# Nach dem Rollen wird mit der gemerkten Mausposition neu gerechnet (nicht QCursor)
drop_target.retrack(baum)
ergebnis["nach_rollen"] = list(baum._drop_mark or ())
r1 = baum.visualRect(proxy.index(3, 0))
baum._drop_pos = (QPoint(300, r1.bottom() - 1), True)   # als stünde jetzt „Mod B“ unter der Maus
drop_target.retrack(baum)
ergebnis["neu_gerechnet"] = list(baum._drop_mark or ())
baum._drop_pos = (QPoint(300, r1.bottom() - 1), False)  # Qt hatte abgelehnt
drop_target.retrack(baum)
ergebnis["abgelehnt"] = baum._drop_mark
# Trenner „Ziel“ in seinen eigenen Block: das Modell lehnt ab, keine Marke
eigen = model.mimeData([proxy.mapToSource(proxy.index(ziel, 0))])
ev = QDragMoveEvent(QPoint(300, baum.visualRect(proxy.index(ziel + 1, 0)).bottom() - 2),
                    Qt.DropAction.MoveAction, eigen, Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier)
ev.accept()
drop_target.track(baum, ev)
ergebnis["eigener_block"] = baum._drop_mark
# Nur Trenner gewählt (mehrere): das Modell bewegt nichts, keine Marke
beide = model.mimeData([proxy.mapToSource(proxy.index(0, 0)), proxy.mapToSource(proxy.index(ziel, 0))])
ev = QDragMoveEvent(QPoint(300, baum.visualRect(proxy.index(3, 0)).bottom() - 2),
                    Qt.DropAction.MoveAction, beide, Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier)
ev.accept()
drop_target.track(baum, ev)
ergebnis["nur_trenner"] = baum._drop_mark
# Reiner Trenner-Zug: nur die Linie, kein Rahmen
sep = model.mimeData([proxy.mapToSource(proxy.index(ziel, 0))])
r0 = baum.visualRect(proxy.index(0, 0))
ev = QDragMoveEvent(QPoint(300, r0.top() + 1), Qt.DropAction.MoveAction, sep,
                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
ev.accept()
drop_target.track(baum, ev)
ergebnis["trenner_marke"] = list(baum._drop_mark or ())
drop_target.clear(baum)
ergebnis["danach"] = zaehle()
# Qt lehnt Ablegen auf gewählten Zeilen ab (Shift-Auswahl über den Ziel-Trenner):
# während Qt prüft, sieht es keine Auswahl; davor und danach bleibt sie
from PySide6.QtCore import QItemSelectionModel
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QTreeView
gesehen = []
QTreeView.dragMoveEvent = lambda self, ev: gesehen.append(len(self.selectedIndexes()))
QTreeView.dropEvent = lambda self, ev: gesehen.append(len(self.selectedIndexes()))
for z in (1, ziel, 3):
    baum.selectionModel().select(proxy.index(z, 0), QItemSelectionModel.SelectionFlag.Select
                                 | QItemSelectionModel.SelectionFlag.Rows)
vorher = len(baum.selectedIndexes())
pos = QPoint(300, baum.visualRect(proxy.index(ziel, 0)).center().y())
baum.dragMoveEvent(QDragMoveEvent(pos, Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton,
                                  Qt.KeyboardModifier.NoModifier))
baum.dropEvent(QDropEvent(QPointF(pos), Qt.DropAction.MoveAction, mime, Qt.MouseButton.LeftButton,
                          Qt.KeyboardModifier.NoModifier))
ergebnis["beim_ziehen"] = [vorher > 0, gesehen, len(baum.selectedIndexes()) == vorher]
"""


def test_rahmen_wird_gemalt(hauptfenster_prozess):
    e = hauptfenster_prozess(_RAHMEN)
    assert e["beim_ziehen"] == [True, [0, 0], True]
    assert e["ohne"] == 0
    # Maus in der unteren Hälfte von „Ziel“: Linie darunter, Rahmen um „Ziel“
    assert e["marke"] == [e["ziel"] + 1, e["ziel"]]
    assert e["mit"] > 50
    assert e["danach"] == 0
    assert e["nach_rollen"] == e["marke"]              # Maus und Inhalt unverändert
    assert e["neu_gerechnet"] == [4, e["ziel"]]        # unter „Mod B“: ans Ende von „Ziel“
    assert e["abgelehnt"] is None
    assert e["eigener_block"] is None
    assert e["nur_trenner"] is None
    assert e["trenner_marke"] == [0, -1]
