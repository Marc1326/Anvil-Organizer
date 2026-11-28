"""Nach einem Sprachwechsel startete Anvil einen zweiten Prozess, solange der
alte noch lief und den Einzel-Instanz-Socket hielt -- der neue prallte ab.
Jetzt laeuft derselbe saubere Neustart wie beim Wechsel des Aufbaus."""

from __future__ import annotations

from types import SimpleNamespace
from unittest import mock

from PySide6.QtWidgets import QApplication

from anvil.core import restart
from anvil.widgets import settings_dialog


def test_mit_hauptfenster_laeuft_der_saubere_neustart() -> None:
    QApplication.instance() or QApplication([])
    fenster = SimpleNamespace(_restart_anvil=mock.Mock())
    with mock.patch("PySide6.QtCore.QProcess.startDetached") as zweiter:
        settings_dialog.restart_after_language_change(fenster)
    fenster._restart_anvil.assert_called_once()
    zweiter.assert_not_called()


def test_ohne_hauptfenster_wird_der_neustart_vorgemerkt() -> None:
    QApplication.instance() or QApplication([])
    restart.cancel_restart()
    with mock.patch("PySide6.QtCore.QProcess.startDetached") as zweiter, \
            mock.patch.object(QApplication, "quit") as beenden:
        settings_dialog.restart_after_language_change(None)
    assert restart.restart_requested()
    beenden.assert_called_once()
    zweiter.assert_not_called()
    restart.cancel_restart()
