"""CET-Codes aus den Textdateien einer Mod (Marc 30.11.2026)."""

from __future__ import annotations

import time

import pytest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from anvil.core.cet_codes import MAX_CODES, find_codes, read_text
from anvil.widgets.mod_details_cet import collect


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_befehle_und_item_namen():
    text = """Spawn codes:
Game.AddToInventory("Items.jacket_red", 1);
  Game.AddToInventory('Items.jacket_blue',1)
Game.AddToInventory("Items.jacket_red", 1)
Items.boots_black
- Items.boots_white (fuer Vanilla)
Game.GetPlayer():SetWarningMessage("hi")
Siehe Game.AddToInventory("Items.hat_(new)", 1) im Spiel
Kein Code: ItemsX.foo und Items. allein
Game.AddToInventory(Items.ohne_anf, 2)
Game.AddToInventory(“Items.krumm”, 1)
r6/tweaks/Items.yaml und Items.xl gehoeren nicht dazu
MyGame.foo(1) und Game.AddToInventory("Items.<name>", 1) auch nicht
"""
    assert find_codes(text) == [
        'Game.AddToInventory("Items.jacket_red", 1)',
        'Game.AddToInventory("Items.jacket_blue", 1)',
        'Game.AddToInventory("Items.boots_black", 1)',
        'Game.AddToInventory("Items.boots_white", 1)',
        'Game.AddToInventory("Items.hat_(new)", 1)',
        'Game.AddToInventory("Items.ohne_anf", 2)',
        'Game.AddToInventory("Items.krumm", 1)',
    ]


def test_mod_mit_mehreren_dateien_und_utf16(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "readme.txt").write_text('Game.AddToInventory("Items.a", 1)\n', encoding="utf-8")
    (tmp_path / "codes.TXT").write_bytes('Items.b\nItems.a\n'.encode("utf-16"))
    (tmp_path / "bild.png").write_bytes(b"x")
    codes, texte = collect(str(tmp_path))
    assert codes == ['Game.AddToInventory("Items.a", 1)',
                     'Game.AddToInventory("Items.b", 1)']
    # Mit Pfad, damit zwei readme.txt unterscheidbar bleiben
    assert [name for name, _t in texte] == ["a/readme.txt", "codes.TXT"]
    assert read_text(tmp_path / "codes.TXT").startswith("Items.b")
    assert collect(str(tmp_path / "fehlt")) == ([], [])


def test_hoechstens_300_codes(tmp_path):
    (tmp_path / "viele.txt").write_text(
        "".join(f"Items.teil_{i}\n" for i in range(700)), encoding="utf-8")
    codes, _texte = collect(str(tmp_path))
    assert len(codes) == MAX_CODES == 300


def _args(mod, spiel="cyberpunk2077"):
    class _Plugin:
        GameShortName = spiel
        GameNexusName = spiel
    from anvil.core.mod_entry import ModEntry
    return dict(mod_name=mod.name, mod_path=str(mod), all_mods=[], game_plugin=_Plugin(),
                category_manager=None, mod_entry=ModEntry(name=mod.name),
                installed_nexus_ids={}, requirements_cache=None, mod_index=None,
                archive_hashes={})


def test_cet_reiter_zeigt_codes_zum_kopieren(app, tmp_path):
    from anvil.widgets.mod_details_panel import _build_cet
    mod = tmp_path / "Jacke"
    mod.mkdir()
    (mod / "readme.txt").write_text('Spawn:\nGame.AddToInventory("Items.jacke", 1)\n', encoding="utf-8")
    seite = _build_cet(_args(mod))
    from PySide6.QtWidgets import QTreeWidget
    liste = seite.findChild(QTreeWidget, "modDetailsCetList")
    assert liste.topLevelItem(0).text(0) == 'Game.AddToInventory("Items.jacke", 1)'
    QApplication.clipboard().setText("")
    # Klick auf „Kopieren“ in der Zeile
    liste.itemClicked.emit(liste.topLevelItem(0), 1)
    assert QApplication.clipboard().text() == 'Game.AddToInventory("Items.jacke", 1)'
    assert liste.topLevelItem(0).text(1) != liste.topLevelItem(0).text(0)
    # Ganze Textdatei aufklappen
    from PySide6.QtWidgets import QPlainTextEdit
    voll = seite.findChildren(QPlainTextEdit)[0]
    seite.show()
    assert not voll.isVisible()
    next(k for k in seite.findChildren(QPushButton)
         if k.objectName() == "modDetailsCetText").click()
    assert voll.isVisible() and "Items.jacke" in voll.toPlainText()
    seite.deleteLater()


def test_ohne_codes_oder_anderes_spiel_kein_block(app, tmp_path):
    from anvil.widgets.mod_details_panel import _build_cet
    mod = tmp_path / "Lizenz"
    mod.mkdir()
    (mod / "LICENSE.txt").write_text("MIT License\n", encoding="utf-8")
    from PySide6.QtWidgets import QTreeWidget
    def liste(spiel="cyberpunk2077"):
        return _build_cet(_args(mod, spiel)).findChild(QTreeWidget, "modDetailsCetList")
    assert liste() is None
    (mod / "codes.txt").write_text("Items.x\n", encoding="utf-8")
    assert liste("skyrimse") is None
    assert liste() is not None


def test_voraussetzungen_ueberleben_das_wegraeumen(app, tmp_path, monkeypatch):
    """Die Seite verschwindet beim Mod-Wechsel, waehrend noch geladen wird."""
    import shiboken6
    from anvil.core import nexus_requirements as nr
    from anvil.dialogs._mod_detail_dialog import presets as pr
    monkeypatch.setattr(nr, "fetch", lambda d, i, timeout=20.0: (time.sleep(0.3), [])[1])
    mod = tmp_path / "M"
    mod.mkdir()
    (mod / "meta.ini").write_text("[General]\nmodid=42\n", encoding="utf-8")
    class _Plugin:
        GameNexusName = "cyberpunk2077"
    halter = QWidget()
    seite = pr._build_presets_tab(str(mod), _Plugin(), {}, None)
    seite.setParent(halter)
    for _ in range(5):
        app.processEvents()
    assert pr._LAUFEND, "Abruf sollte laufen"
    shiboken6.delete(seite)
    ende = time.time() + 3
    while pr._LAUFEND and time.time() < ende:
        app.processEvents()
        time.sleep(0.02)
    assert not pr._LAUFEND


def test_schnelles_durchklicken_fragt_nexus_nur_einmal(app, tmp_path, monkeypatch):
    from anvil.core import nexus_requirements as nr
    from anvil.dialogs._mod_detail_dialog import presets as pr
    aufrufe = []
    monkeypatch.setattr(nr, "fetch", lambda d, i, timeout=20.0: (aufrufe.append(i), time.sleep(0.2), [])[2])
    mod = tmp_path / "M"
    mod.mkdir()
    (mod / "meta.ini").write_text("[General]\nmodid=7\n", encoding="utf-8")
    class _Plugin:
        GameNexusName = "cyberpunk2077"
    halter = QWidget()
    seiten = []
    for _ in range(3):
        seite = pr._build_presets_tab(str(mod), _Plugin(), {}, None)
        seite.setParent(halter)
        seiten.append(seite)
        app.processEvents()
    # Eine abgehaengte Seite fragt gar nicht erst
    los = pr._build_presets_tab(str(mod), _Plugin(), {}, None)
    app.processEvents()
    ende = time.time() + 3
    while pr._LAUFEND and time.time() < ende:
        app.processEvents()
        time.sleep(0.02)
    assert aufrufe == [7]
    from PySide6.QtWidgets import QLabel
    for seite in seiten:
        texte = [l.text() for l in seite.findChildren(QLabel)]
        assert any(t == tr_none() for t in texte), texte
    los.deleteLater()


def tr_none():
    from anvil.core.translator import tr
    return tr("preset_reqs.none")


def test_cet_reiter_nur_bei_mods_mit_codes(app, tmp_path):
    from anvil.widgets.mod_details_panel import ModDetailsPanel, _build_overview
    from PySide6.QtWidgets import QTreeWidget
    mit = tmp_path / "Jacke"; mit.mkdir()
    (mit / "readme.txt").write_text("Items.jacke\n", encoding="utf-8")
    ohne = tmp_path / "Leer"; ohne.mkdir()
    mods = {"Jacke": _args(mit), "Leer": _args(ohne)}
    panel = ModDetailsPanel()
    panel.set_provider(mods.get)
    cet = panel.tab_index("cet")
    panel.show_mod("Jacke")
    assert panel._tabs.isTabVisible(cet)
    panel._tabs.setCurrentIndex(cet)
    panel.show_mod("Leer")
    assert not panel._tabs.isTabVisible(cet)
    assert panel._tabs.currentIndex() == panel.tab_index("overview")
    # Übersicht ohne Codes
    assert _build_overview(_args(mit)).findChild(QTreeWidget, "modDetailsCetList") is None
