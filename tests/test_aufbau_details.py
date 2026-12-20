"""Mod-Details rechts und Frameworks-Kasten oben rechts (Entwurf A, Design
Anvil Cyberpunk)."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from anvil.core.mod_entry import ModEntry
from anvil.widgets.mod_details_panel import ModDetailsPanel

# Legt im Prozess des Hauptfensters eine Cyberpunk-Instanz mit drei Mods an
_INSTANZ = """
import json
from pathlib import Path
from anvil.core.instance_manager import InstanceManager
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / "Cyberpunk2077.exe").write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
inst = im.create_instance(plugin, "Test")
namen = ["Grafik_separator", "Alpha", "Beta", "Gamma"]
for n in namen:
    (inst / ".mods" / n).mkdir()
    (inst / ".mods" / n / "meta.ini").write_text(
        "[General]\\nversion=1.0\\nmodid=0\\n" if n != "Beta" else
        "[General]\\nversion=2.5\\nmodid=4711\\nauthor=Ich\\n", encoding="utf-8")
(inst / ".mods" / "Beta" / "readme.txt").write_text("Hallo", encoding="utf-8")
(inst / ".profiles" / "modlist.txt").write_text(
    "".join(f"+{n}\\n" for n in namen), encoding="utf-8")
(inst / ".profiles" / "Default" / "active_mods.json").write_text(
    json.dumps(["Alpha", "Beta"]))
(inst / ".profiles" / "Zweit").mkdir()
(inst / ".profiles" / "Zweit" / "active_mods.json").write_text(json.dumps(["Gamma"]))
im.set_current_instance("Test")
fenster.switch_instance("Test")
app.processEvents()
"""


@pytest.fixture
def hauptfenster_prozess(hauptfenster_prozess):
    """Der Aufbau mit Kästen gehört zum Design Anvil Cyberpunk."""
    def ausfuehren(code: str) -> dict:
        return hauptfenster_prozess(code, design="Anvil Cyberpunk")
    return ausfuehren


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_details_folgen_der_auswahl(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from PySide6.QtCore import QEventLoop, QTimer
def warten(ms=300):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
panel = fenster._details_panel
ergebnis["leer"] = panel.current_folder()
fenster._mod_list_view.select_mod_by_folder_name("Beta")
warten()
ergebnis["beta"] = panel.current_folder()
ergebnis["name"] = panel._name.text()
ergebnis["meta"] = panel._meta.text()
fenster._mod_list_view.select_mod_by_folder_name("Alpha")
warten()
ergebnis["alpha"] = panel.current_folder()
# Trenner zeigen nichts
tree = fenster._mod_list_view._tree
tree.setCurrentIndex(fenster._mod_list_view._proxy_model.index(0, 1))
warten()
ergebnis["trenner"] = panel.current_folder()
""")
    assert ergebnis["leer"] is None
    assert ergebnis["beta"] == "Beta"
    assert ergebnis["name"] == "Beta"
    assert "v2.5" in ergebnis["meta"] and "4711" in ergebnis["meta"]
    assert ergebnis["alpha"] == "Alpha"
    assert ergebnis["trenner"] is None


def test_details_vergessen_eine_geloeschte_mod(hauptfenster_prozess):
    """Neu laden leert die Auswahl ohne currentChanged — der Kasten darf
    die alte Mod nicht weiter zeigen (Kategorien-Klick legte den Ordner neu an)."""
    ergebnis = hauptfenster_prozess(_INSTANZ + """
import shutil
from PySide6.QtCore import QEventLoop, QTimer
def warten(ms=300):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
panel = fenster._details_panel
fenster._mod_list_view.select_mod_by_folder_name("Beta")
warten()
ergebnis["vorher"] = panel.current_folder()
shutil.rmtree(inst / ".mods" / "Beta")
fenster._reload_mod_list()
warten()
ergebnis["nachher"] = panel.current_folder()
ergebnis["daten"] = fenster._details_args("Beta")
""")
    assert ergebnis == {"vorher": "Beta", "nachher": None, "daten": None}


def test_suchen_baut_die_details_nicht_neu(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from PySide6.QtCore import QEventLoop, QTimer
def warten(ms=300):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
panel = fenster._details_panel
fenster._mod_list_view.select_mod_by_folder_name("Beta")
warten()
vorher = panel._pages[0].layout().itemAt(0).widget()
fenster._mod_search.setText("Bet")
warten()
ergebnis["gleich"] = panel._pages[0].layout().itemAt(0).widget() is vorher
ergebnis["mod"] = panel.current_folder()
fenster._mod_search.setText("")
warten()
# Trenner zuklappen setzt das Modell zurück und leert die Auswahl —
# die Details bleiben bei der Mod
fenster._collapse_all_separators()
warten()
ergebnis["nach_klappen"] = panel.current_folder()
fenster._mod_list_view.set_view_features_enabled(False)
ergebnis["sortieren_aus"] = not fenster._sort_btn.isEnabled()
fenster._mod_list_view.set_view_features_enabled(True)
ergebnis["sortieren_an"] = fenster._sort_btn.isEnabled()
""")
    assert ergebnis == {"gleich": True, "mod": "Beta", "nach_klappen": "Beta",
                        "sortieren_aus": True, "sortieren_an": True}


def test_instanzwechsel_zeigt_keine_gleichnamige_mod(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
from PySide6.QtCore import QEventLoop, QTimer
def warten(ms=300):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
panel = fenster._details_panel
fenster._mod_list_view.select_mod_by_folder_name("Beta")
warten()
ergebnis["vorher"] = panel.current_folder()
zweit = im.create_instance(plugin, "Zweit")
(zweit / ".mods" / "Beta").mkdir()
(zweit / ".profiles" / "modlist.txt").write_text("+Beta\\n", encoding="utf-8")
im.set_current_instance("Zweit")
fenster.switch_instance("Zweit")
warten()
ergebnis["nachher"] = panel.current_folder()
""")
    assert ergebnis == {"vorher": "Beta", "nachher": None}


def test_profil_karten_zeigen_die_anzahl_aus_dem_profil(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
bar = fenster._profile_bar
ergebnis["karten"] = {c.text(): c.sub_text() for c in bar._tabs}
""")
    from anvil.core.translator import tr
    assert ergebnis["karten"] == {
        "Default": tr("profile.mods_on", count=2),
        "Zweit": tr("profile.one_mod_on"),
    }


def test_frameworks_kasten_zeigt_dieselben_eintraege(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
fenster.show()
app.processEvents()
view = fenster._mod_list_view
fws = [{"name": "RED4ext", "version": "1.30.0", "installed": True, "active": True},
       {"name": "Codeware", "version": "", "installed": False, "active": False}]
view.load_frameworks(fws)
app.processEvents()
tree = view._fw_tree
ergebnis["eintraege"] = [(tree.topLevelItem(i).text(1), tree.topLevelItem(i).text(3))
                         for i in range(tree.topLevelItemCount())]
ergebnis["sichtbar"] = fenster._fw_box.isVisible() and tree.isVisible()
ergebnis["titel"] = fenster._fw_box.title()
ergebnis["im_kasten"] = fenster._fw_box.isAncestorOf(tree)
ergebnis["nicht_unter_liste"] = view._splitter.indexOf(view._fw_container) < 0
seen = []
view.fw_context_menu_requested.disconnect()
view.fw_context_menu_requested.connect(lambda pos, fw: seen.append(fw["name"]))
rect = tree.visualItemRect(tree.topLevelItem(0))
view._on_fw_context_menu(rect.center())
ergebnis["kontext"] = seen
view.load_frameworks([])
app.processEvents()
ergebnis["leer_versteckt"] = not fenster._fw_box.isVisible()
""")
    assert ergebnis["eintraege"] == [["RED4ext", "1.30.0"], ["Codeware", ""]]
    assert ergebnis["sichtbar"]
    assert "2" in ergebnis["titel"]
    assert ergebnis["im_kasten"] and ergebnis["nicht_unter_liste"]
    assert ergebnis["kontext"] == ["RED4ext"]
    assert ergebnis["leer_versteckt"]


def test_details_bauen_reiter_erst_beim_zeigen(app, tmp_path):
    mod = tmp_path / "mods" / "Beta"
    mod.mkdir(parents=True)
    (mod / "readme.txt").write_text("Hallo", encoding="utf-8")
    eintrag = ModEntry(name="Beta", display_name="Beta schön", version="2.5")
    daten = dict(mod_name="Beta", mod_path=str(mod), all_mods=[], game_plugin=None,
                 category_manager=None, mod_entry=eintrag, installed_nexus_ids={},
                 requirements_cache=None, mod_index=None, archive_hashes={})
    panel = ModDetailsPanel()
    panel.set_provider(lambda folder: daten if folder == "Beta" else None)
    panel.show_mod("Beta")
    assert panel.current_folder() == "Beta"
    assert panel._name.text() == "Beta schön"
    assert panel.built_tabs() == {"overview"}
    panel._tabs.setCurrentIndex(panel.tab_index("files"))
    assert panel.built_tabs() == {"overview", "files"}
    # Vier Reiter (Marc 30.11.) + CET-Codes, nur sichtbar bei Mods mit Codes (Marc 20.12.)
    from anvil.widgets.mod_details_panel import _TABS
    assert [k for k, _t, _b in _TABS] == ["overview", "cet", "files", "requirements", "conflicts"]
    assert not panel._tabs.isTabVisible(panel.tab_index("cet"))
    panel.show_mod(None)
    assert panel.current_folder() is None and panel.built_tabs() == set()
    assert not panel._tabs.isVisibleTo(panel)
    panel.deleteLater()


def test_pfeile_der_reiterleiste_wechseln_den_reiter(app):
    """Marc 30.11.: die Pfeile reagierten scheinbar nicht -- der erste Klick
    schob die Leiste oft nur um wenige Pixel. Jetzt wechselt ein Klick den
    Reiter (unsichtbare werden uebersprungen)."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QToolButton
    panel = ModDetailsPanel()
    panel.resize(300, 500)
    panel._tabs.show()
    panel.show()
    app.processEvents()
    bar = panel._tabs.tabBar()
    rechts = bar.findChild(QToolButton, "ScrollRightButton")
    links = bar.findChild(QToolButton, "ScrollLeftButton")
    assert rechts.isVisible()
    QTest.mouseClick(rechts, Qt.MouseButton.LeftButton)
    assert panel._tabs.currentIndex() == 1
    QTest.mouseClick(rechts, Qt.MouseButton.LeftButton)
    assert panel._tabs.currentIndex() == 2
    QTest.mouseClick(links, Qt.MouseButton.LeftButton)
    assert panel._tabs.currentIndex() == 1
    # Unsichtbare Reiter werden uebersprungen, am Ende bleibt er stehen
    letzter = bar.count() - 1
    panel._tabs.setTabVisible(letzter, False)
    panel._tabs.setCurrentIndex(letzter - 1)
    panel._step_tab(1)
    assert panel._tabs.currentIndex() == letzter - 1
    panel.deleteLater()
