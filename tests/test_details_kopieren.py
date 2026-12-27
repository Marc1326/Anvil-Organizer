"""Mod-Details: Angaben lassen sich mit der Maus markieren und mit Strg+C kopieren."""

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from anvil.dialogs._mod_detail_dialog.nexus import _build_nexus_tab


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _kopiert(label) -> str:
    QApplication.clipboard().clear()
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    hoch = label.fontMetrics().height() // 2
    QTest.mousePress(label, Qt.MouseButton.LeftButton, pos=QPoint(0, hoch))
    QTest.mouseMove(label, QPoint(label.width() - 1, hoch))
    QTest.mouseRelease(label, Qt.MouseButton.LeftButton, pos=QPoint(label.width() - 1, hoch))
    QTest.keyClick(label, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    return QApplication.clipboard().text()


def test_werte_der_uebersicht(app, tmp_path):
    (tmp_path / "meta.ini").write_text(
        "[General]\nmodid=39090\nname=TakedownSystem\nversion=1.5.3\n"
        "url=https://www.nexusmods.com/cyberpunk2077/mods/39090\n", encoding="utf-8")
    seite = _build_nexus_tab(str(tmp_path))
    seite.resize(700, 400)
    seite.show()
    werte = seite.findChildren(QLabel, "nexusValueLabel")
    assert [w for w in werte if w.text() == "39090"]
    for w in werte:
        if w.text():
            assert _kopiert(w) == w.text()
    link = seite.findChild(QLabel, "nexusLinkLabel")
    flags = link.textInteractionFlags()
    assert flags & Qt.TextInteractionFlag.LinksAccessibleByMouse
    assert flags & Qt.TextInteractionFlag.TextSelectableByMouse


def test_kopf_mit_name_und_version(app):
    from anvil.widgets.mod_details_panel import ModDetailsPanel

    kasten = ModDetailsPanel()
    kasten.resize(500, 600)
    kasten.show()
    for label, text in ((kasten._name, "TakedownSystem 0.26.3"), (kasten._meta, "v1.5.3 · Nexus 39090")):
        label.setText(text)
        label.show()
        QApplication.processEvents()
        assert _kopiert(label) == text
