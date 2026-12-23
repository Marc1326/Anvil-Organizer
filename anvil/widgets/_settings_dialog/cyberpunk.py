"""Einstellungen: Reiter Cyberpunk (nur wenn die Instanz Cyberpunk ist)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QVBoxLayout,
    QWidget,
    QGroupBox,
    QCheckBox,
    QScrollArea,
    QFrame,
    QLabel,
)

from anvil.core.profile_mode import MODE_NORMAL
from anvil.core.translator import tr


class _CyberpunkTabMixin:
    def _build_cyberpunk_tab(self):
        # Die Schalter gibt es immer (accept liest sie), sichtbar nur bei Cyberpunk
        self._cb_wardrobe = QCheckBox(tr("settings.use_wardrobe"))
        self._cb_wardrobe.setChecked(
            str(self._idata.get("use_wardrobe", "true")).lower() in ("true", "1"))
        self._cb_body = QCheckBox(tr("settings.use_body_management"))
        self._cb_body.setChecked(
            str(self._idata.get("use_body_management", "true")).lower() in ("true", "1"))
        if str(self._idata.get("game_short_name", "")) != "cyberpunk2077":
            return

        cp_tab = QWidget()
        cp_tab_layout = QVBoxLayout(cp_tab)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content_layout = QVBoxLayout(content)

        grp = QGroupBox(tr("settings.cyberpunk_wardrobe_group"))
        grp_layout = QVBoxLayout(grp)
        grp_layout.addWidget(self._setting_row(self._cb_wardrobe))
        wr_hint = QLabel(tr("settings.use_wardrobe_desc"))
        wr_hint.setWordWrap(True)
        grp_layout.addWidget(wr_hint)
        grp_layout.addWidget(self._setting_row(self._cb_body))
        body_hint = QLabel(tr("settings.use_body_management_desc"))
        body_hint.setWordWrap(True)
        grp_layout.addWidget(body_hint)
        content_layout.addWidget(grp)
        content_layout.addStretch()

        scroll.setWidget(content)
        cp_tab_layout.addWidget(scroll)
        self._tabs.addTab(cp_tab, tr("settings.cyberpunk_group"))

        self._mode_group.buttonToggled.connect(
            lambda _b, _on: self._update_cyberpunk_switches())
        self._cb_wardrobe.toggled.connect(
            lambda _on: self._update_cyberpunk_switches())
        self._update_cyberpunk_switches()

    def _update_cyberpunk_switches(self) -> None:
        """Kleiderschrank braucht eigene Mods je Profil, die Körper-Verwaltung
        den Kleiderschrank (sie schaltet beim Körperwechsel die Kleidung mit)."""
        wardrobe_ok = self._selected_mode() != MODE_NORMAL
        self._cb_wardrobe.setEnabled(wardrobe_ok)
        self._cb_body.setEnabled(wardrobe_ok and self._cb_wardrobe.isChecked())
