"""Gruppenfarbe aendern stuerzte mit NameError ab: QColor war nie importiert."""

from __future__ import annotations

from types import SimpleNamespace
from unittest import mock

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from anvil.mainwindow import MainWindow


def test_gruppenfarbe_aendern_setzt_die_farbe() -> None:
    QApplication.instance() or QApplication([])
    manager = mock.Mock()
    manager.get_group_color.return_value = "#336699"
    fenster = SimpleNamespace(_group_manager=manager, _reload_mod_list=mock.Mock())
    with mock.patch("PySide6.QtWidgets.QColorDialog.getColor",
                    return_value=QColor("#ff0000")):
        MainWindow._ctx_group_color(fenster, "Gruppe")
    manager.set_color.assert_called_once_with("Gruppe", "#ff0000")
    fenster._reload_mod_list.assert_called_once()
