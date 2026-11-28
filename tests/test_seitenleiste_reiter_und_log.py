"""Altfehler aus der Prüfung des Cyberpunk-Designs (in allen Designs).

1. Die rechte Seitenleiste blieb auf dem versteckten Plugins-Reiter stehen:
   kein Reiter markiert, darunter die leere Plugins-Seite statt der Daten.
2. Log-Einträge: der Rahmen des Eintrags vererbte sich auf die QLabels
   darin (QLabel ist ein QFrame) -- jedes Label bekam einen Strich links.
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from anvil.widgets.game_panel import GamePanel
from anvil.widgets.log_panel import LogEntry, LogPanel


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def _sichtbar_und_aktiv(panel: GamePanel) -> bool:
    tabs = panel._tabs
    return tabs.isTabVisible(tabs.currentIndex())


def test_seitenleiste_startet_auf_einem_sichtbaren_reiter(app, home):
    panel = GamePanel()
    assert not panel._tabs.isTabVisible(0)
    assert _sichtbar_und_aktiv(panel)
    assert panel._tabs.currentWidget() is panel._tabs.widget(1)


def test_spiel_ohne_plugins_bleibt_auf_sichtbarem_reiter(app, home):
    panel = GamePanel()
    panel.update_game("X", None, None)
    assert _sichtbar_und_aktiv(panel)
    # Vorher Plugins aktiv, dann ein Spiel ohne Plugins
    panel._tabs.setTabVisible(0, True)
    panel._tabs.setCurrentIndex(0)
    panel.update_game("X", None, None)
    assert _sichtbar_und_aktiv(panel)


def test_gewaehlter_reiter_bleibt_beim_spielwechsel(app, home):
    panel = GamePanel()
    panel._tabs.setCurrentIndex(3)
    panel.update_game("X", None, None)
    assert panel._tabs.currentIndex() == 3


def test_log_eintrag_rahmen_nur_am_eintrag(app):
    from PySide6.QtWidgets import QLabel
    eintrag = LogEntry("info", "Hallo", "12:00:00")
    assert eintrag.objectName() == "logEntry"
    qss = eintrag.styleSheet()
    assert "QFrame#logEntry {" in qss and "QFrame#logEntry:hover" in qss
    assert "QFrame {" not in qss
    eintrag.show()
    app.processEvents()
    for label in eintrag.findChildren(QLabel):
        # Ein QLabel ohne geerbten Rahmen hat keinen Rand
        assert label.contentsRect() == label.rect(), label.text()


def test_log_panel_eintraege_haben_den_namen(app):
    panel = LogPanel()
    panel.add_log("warning", "Achtung")
    eintraege = panel.findChildren(LogEntry)
    assert eintraege and all(e.objectName() == "logEntry" for e in eintraege)


# ── Kasten oben links (Aufbau mit Kästen, Design Anvil Cyberpunk) ────


def test_kasten_hat_downloads_zuerst_und_startet_dort(app, home):
    from anvil.widgets.game_panel import TAB_DOWNLOADS, TAB_PLUGINS
    panel = GamePanel(classic=False)
    assert (panel.tab_downloads, panel.tab_plugins) == (TAB_DOWNLOADS, TAB_PLUGINS)
    assert not panel._tabs.isTabVisible(TAB_PLUGINS)
    assert panel._tabs.currentWidget() is panel._tabs.widget(TAB_DOWNLOADS)


def test_kasten_ohne_plugins_bleibt_auf_sichtbarem_reiter(app, home):
    from anvil.widgets.game_panel import TAB_PLUGINS
    panel = GamePanel(classic=False)
    panel._tabs.setTabVisible(TAB_PLUGINS, True)
    panel._tabs.setCurrentIndex(TAB_PLUGINS)
    panel.update_game("X", None, None)
    assert _sichtbar_und_aktiv(panel)


def test_seitenleiste_hat_die_alte_reihenfolge(app, home):
    from anvil.core.translator import tr
    panel = GamePanel()
    titel = [panel._tabs.tabText(i) for i in range(panel._tabs.count())]
    assert titel == [tr("game_panel.plugins_tab"), tr("game_panel.data_tab"),
                     tr("game_panel.saves_tab"), tr("game_panel.downloads_tab")]
    assert (panel.tab_plugins, panel.tab_data, panel.tab_saves,
            panel.tab_downloads) == (0, 1, 2, 3)


def test_kasten_gewaehlter_reiter_bleibt_beim_spielwechsel(app, home):
    from anvil.widgets.game_panel import TAB_DATA
    panel = GamePanel(classic=False)
    panel._tabs.setCurrentIndex(TAB_DATA)
    panel.update_game("X", None, None)
    assert panel._tabs.currentIndex() == TAB_DATA
