"""Experiment-Schild in der oberen Leiste: nur mit ANVIL_EXPERIMENT."""

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

from anvil.widgets.toolbar import create_toolbar


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _schild(classic):
    fenster = QMainWindow()
    bar = create_toolbar(fenster, classic=classic)
    return fenster, bar.findChild(QLabel, "experimentMark")


@pytest.mark.parametrize("classic", [True, False])
def test_schild_mit_schalter(app, monkeypatch, classic):
    monkeypatch.setenv("ANVIL_EXPERIMENT", "1")
    _fenster, mark = _schild(classic)
    assert mark is not None
    assert mark.font().bold()


@pytest.mark.parametrize("classic", [True, False])
def test_kein_schild_ohne_schalter(app, monkeypatch, classic):
    monkeypatch.delenv("ANVIL_EXPERIMENT", raising=False)
    _fenster, mark = _schild(classic)
    assert mark is None
