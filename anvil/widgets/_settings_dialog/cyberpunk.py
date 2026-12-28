"""Einstellungen: Bereich Cyberpunk (nur wenn die Instanz Cyberpunk ist)."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox

from anvil.core.profile_mode import MODE_NORMAL, profile_mode
from anvil.core.translator import tr
from anvil.widgets._settings_dialog.pages import switch_row


class _CyberpunkPageMixin:
    def _build_cyberpunk_page(self):
        # Die Schalter gibt es immer (accept liest sie), sichtbar nur bei Cyberpunk
        self._cb_wardrobe = QCheckBox(tr("settings.use_wardrobe"))
        self._cb_wardrobe.setChecked(
            str(self._idata.get("use_wardrobe", "true")).lower() in ("true", "1"))
        self._cb_body = QCheckBox(tr("settings.use_body_management"))
        self._cb_body.setChecked(
            str(self._idata.get("use_body_management", "true")).lower() in ("true", "1"))
        if str(self._idata.get("game_short_name", "")) != "cyberpunk2077":
            return

        page = self._pages.add_page(
            "cyberpunk", tr("settings.cyberpunk_group"), tr("settings.cyberpunk_wardrobe_group"))
        section = page.section(tr("settings.cyberpunk_wardrobe_group"))
        section.add(switch_row(self._cb_wardrobe, tr("settings.use_wardrobe_desc")))
        section.add(switch_row(self._cb_body, tr("settings.use_body_management_desc")))
        page.body.addStretch(1)

        self._cb_wardrobe.toggled.connect(
            lambda _on: self._update_cyberpunk_switches())
        self._update_cyberpunk_switches()

    def _update_cyberpunk_switches(self) -> None:
        """Kleiderschrank braucht eigene Mods je Profil, die Körper-Verwaltung
        den Kleiderschrank (sie schaltet beim Körperwechsel die Kleidung mit)."""
        wardrobe_ok = profile_mode(self._idata) != MODE_NORMAL
        self._cb_wardrobe.setEnabled(wardrobe_ok)
        self._cb_body.setEnabled(wardrobe_ok and self._cb_wardrobe.isChecked())
