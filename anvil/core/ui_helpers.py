"""Zentrale UI-Hilfsfunktionen für Dialoge."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog, QInputDialog, QLineEdit


def _center_on_parent(dialog):
    """Center a QDialog on its parent if Interface/center_dialogs is enabled."""
    s = QSettings(
        str(Path.home() / ".config" / "AnvilOrganizer" / "AnvilOrganizer.conf"),
        QSettings.Format.IniFormat,
    )
    if not s.value("Interface/center_dialogs", False, type=bool):
        return
    parent = dialog.parent()
    if parent is None:
        return
    dialog.adjustSize()
    pg = parent.frameGeometry()
    x = pg.center().x() - dialog.width() // 2
    y = pg.center().y() - dialog.height() // 2
    dialog.move(x, y)


def fixed_size_on_screen(dialog, breite: int, hoehe: int, parent=None) -> None:
    """Feste Fenstergröße, aber nie größer als der freie Bildschirm.

    Sonst liegen auf kleinen Bildschirmen (1366×768, Steam Deck) die
    Knöpfe unten außerhalb.
    """
    bildschirm = (parent.screen() if parent is not None else None) or dialog.screen()
    if bildschirm is not None:
        frei = bildschirm.availableGeometry()
        # Unter Wayland zieht availableGeometry() keine Leisten ab
        breite = min(breite, frei.width() - 40)
        hoehe = min(hoehe, frei.height() - 40)
    dialog.setFixedSize(breite, hoehe)


def get_text_input(parent, title: str, label: str, text: str = "") -> tuple[str, bool]:
    """QInputDialog.getText() mit Mindestbreite 560 und Zentrierung."""
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setTextValue(text)
    # QInputDialog setzt beim Anzeigen sein Layout neu und vergisst die
    # Mindestbreite des Fensters (auch adjustSize() beim Zentrieren).
    # Am Eingabefeld hält sie: 538 + 22 px Rand = 560.
    dlg.sizeHint()
    feld = dlg.findChild(QLineEdit)
    if feld is not None:
        feld.setMinimumWidth(538)
    dlg.resize(560, dlg.sizeHint().height())
    _center_on_parent(dlg)
    ok = dlg.exec() == QDialog.DialogCode.Accepted
    return dlg.textValue(), ok
