"""Beim Start: Ist noch eine alte Fassung des Overlay-Helfers eingerichtet?

Ältere Fassungen prüften nicht, was sie einhängen oder löschen, und laufen
nach der Einrichtung ohne Passwort.  Anvil benutzt sie nicht mehr, aber
jedes andere Programm könnte sie aufrufen -- darum deutlich sagen.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMessageBox, QWidget

from anvil.core.translator import tr


def warn_old_helper(parent: QWidget) -> QMessageBox | None:
    from anvil.core import overlay_mount
    from anvil.core._overlay_helper import HELPER_VERSION

    version = overlay_mount.system_helper_version()
    if version is None or version >= HELPER_VERSION:
        return None
    titel = tr("settings.deploy_overlay")
    box = QMessageBox(QMessageBox.Icon.Warning, titel,
                      tr("overlay.old_helper_warning"), parent=parent)
    neu = box.addButton(tr("settings.overlay_polkit_renew"),
                        QMessageBox.ButtonRole.AcceptRole)
    weg = box.addButton(tr("settings.overlay_polkit_remove"),
                        QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(tr("overlay.later"), QMessageBox.ButtonRole.RejectRole)

    def gewählt(_ergebnis: int) -> None:
        knopf = box.clickedButton()
        if knopf is neu:
            ok, fehler = overlay_mount.install_polkit_rule(Path())
            erfolg = tr("overlay.polkit_done")
        elif knopf is weg:
            ok, fehler = overlay_mount.remove_polkit_rule()
            erfolg = tr("overlay.polkit_removed")
        else:
            return
        if ok:
            QMessageBox.information(parent, titel, erfolg)
        elif fehler:
            QMessageBox.warning(parent, titel, tr("overlay.polkit_failed", detail=fehler))

    box.finished.connect(gewählt)
    # Nicht blockierend -- der Start läuft weiter
    box.open()
    return box
