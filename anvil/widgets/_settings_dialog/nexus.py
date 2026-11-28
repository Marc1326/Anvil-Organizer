"""Einstellungen: Reiter Nexus (Konto, SSO, Server)."""

from __future__ import annotations

import json

from PySide6.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QGroupBox,
    QCheckBox,
    QPushButton,
    QScrollArea,
    QFrame,
    QAbstractItemView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QFormLayout,
)
from PySide6.QtCore import Qt

from anvil.core.nexus_api import NexusAPI
from anvil.core.nexus_sso import NexusSSOLogin
from anvil.core.translator import tr


class _NexusTabMixin:
    def _build_nexus_tab(self):
        # Tab Nexus
        nexus_tab = QWidget()
        nx_layout = QVBoxLayout(nexus_tab)
        nx_scroll = QScrollArea()
        nx_scroll.setWidgetResizable(True)
        nx_scroll.setFrameShape(QFrame.Shape.NoFrame)
        nx_content = QWidget()
        nx_content_layout = QVBoxLayout(nx_content)

        # ── Nexus-Konto (read-only, populated after validation) ──────
        konto_grp = QGroupBox(tr("settings.nexus_account"))
        konto_layout = QHBoxLayout(konto_grp)
        konto_left = QFormLayout()
        self._nx_uid = QLineEdit()
        self._nx_uid.setReadOnly(True)
        self._nx_uid.setPlaceholderText("—")
        konto_left.addRow(tr("settings.nexus_user_id"), self._nx_uid)
        self._nx_name = QLineEdit()
        self._nx_name.setReadOnly(True)
        self._nx_name.setPlaceholderText("—")
        konto_left.addRow(tr("settings.nexus_name"), self._nx_name)
        self._nx_account = QLineEdit()
        self._nx_account.setReadOnly(True)
        self._nx_account.setPlaceholderText("—")
        konto_left.addRow(tr("settings.nexus_account_type"), self._nx_account)
        konto_layout.addLayout(konto_left)
        konto_layout.addSpacing(24)
        stats = QFormLayout()
        self._nx_daily = QLineEdit()
        self._nx_daily.setReadOnly(True)
        self._nx_daily.setPlaceholderText("—")
        stats.addRow(tr("settings.nexus_daily_requests"), self._nx_daily)
        self._nx_hourly = QLineEdit()
        self._nx_hourly.setReadOnly(True)
        self._nx_hourly.setPlaceholderText("—")
        stats.addRow(tr("settings.nexus_hourly_requests"), self._nx_hourly)
        konto_layout.addLayout(stats)
        nx_content_layout.addWidget(konto_grp)

        # ── Nexus-Verbindung (Log + 3 Buttons) ───────────────────
        verb_grp = QGroupBox(tr("settings.nexus_connection"))
        verb_layout = QHBoxLayout(verb_grp)

        # Left: buttons
        btn_col = QVBoxLayout()
        self._btn_connect = QPushButton(tr("button.connect_nexus"))
        self._btn_connect.clicked.connect(self._nx_connect_sso)
        btn_col.addWidget(self._btn_connect)
        self._btn_api_key = QPushButton(tr("settings.nexus_enter_api_key"))
        self._btn_api_key.clicked.connect(self._nx_enter_api_key)
        btn_col.addWidget(self._btn_api_key)
        self._btn_disconnect = QPushButton(tr("settings.nexus_disconnect"))
        self._btn_disconnect.clicked.connect(self._nx_disconnect)
        btn_col.addWidget(self._btn_disconnect)
        btn_col.addStretch()
        verb_layout.addLayout(btn_col)

        # Right: status label + log list
        log_col = QVBoxLayout()
        self._nx_status_label = QLabel(tr("status.not_connected"))
        log_col.addWidget(self._nx_status_label)
        self._nx_log = QListWidget()
        self._nx_log.setMaximumHeight(80)
        self._nx_log.setStyleSheet("QListWidget { font-size: 11px; }")
        log_col.addWidget(self._nx_log)
        verb_layout.addLayout(log_col, 1)

        nx_content_layout.addWidget(verb_grp)

        # ── Optionen ─────────────────────────────────────────────────
        opt_grp = QGroupBox(tr("settings.options"))
        opt_layout = QHBoxLayout(opt_grp)
        opt_left = QVBoxLayout()
        # Tracking — aktiv
        self._cb_nexus_tracking = QCheckBox(tr("settings.nexus_tracking"))
        self._cb_nexus_tracking.setChecked(
            self._settings().value("Nexus/tracking_enabled", True, type=bool))
        opt_left.addWidget(self._cb_nexus_tracking)

        # Category Mapping — aktiv
        self._cb_nexus_catmap = QCheckBox(tr("settings.nexus_category_mapping"))
        self._cb_nexus_catmap.setChecked(
            self._settings().value("Nexus/category_mapping_enabled", True, type=bool))
        opt_left.addWidget(self._cb_nexus_catmap)

        # API Counter ausblenden — aktiv
        self._cb_nexus_hide_api = QCheckBox(tr("settings.nexus_hide_api_counter"))
        self._cb_nexus_hide_api.setChecked(
            self._settings().value("Nexus/hide_api_counter", False, type=bool))
        opt_left.addWidget(self._cb_nexus_hide_api)
        opt_layout.addLayout(opt_left)
        opt_right = QVBoxLayout()
        self._btn_nxm_link = QPushButton(tr("settings.nexus_link_nxm"))
        self._btn_nxm_link.clicked.connect(self._nx_register_nxm_handler)
        opt_right.addWidget(self._btn_nxm_link)
        opt_right.addStretch()
        opt_layout.addLayout(opt_right)
        nx_content_layout.addWidget(opt_grp)

        # ── Server ───────────────────────────────────────────────────
        server_grp = QGroupBox(tr("settings.nexus_server"))
        server_layout = QHBoxLayout(server_grp)
        # Links: bekannte Server (Info, aus Cache — wird bei Downloads aktualisiert)
        known_lbl = QLabel(tr("label.known_servers"))
        server_left = QVBoxLayout()
        server_left.addWidget(known_lbl)
        self._nexus_known_list = QListWidget()
        self._nexus_known_list.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection)
        server_left.addWidget(self._nexus_known_list)
        server_layout.addLayout(server_left)
        # Rechts: bevorzugte Region (Single-Select) für Free-Downloads
        pref_lbl = QLabel(tr("label.preferred_servers"))
        server_right = QVBoxLayout()
        server_right.addWidget(pref_lbl)
        self._nexus_pref_list = QListWidget()
        server_right.addWidget(self._nexus_pref_list)
        server_layout.addLayout(server_right)
        nx_content_layout.addWidget(server_grp)
        self._nx_populate_servers()

        nx_content_layout.addStretch()
        nx_scroll.setWidget(nx_content)
        nx_layout.addWidget(nx_scroll)
        self._tabs.addTab(nexus_tab, tr("settings.tab_nexus"))

        # ── Init Nexus API, SSO, and load saved key ─────────────────
        self._nexus_api = NexusAPI(self)
        self._nexus_api.user_validated.connect(self._nx_on_validated)
        self._nexus_api.request_error.connect(self._nx_on_error)
        self._nexus_api.rate_limit_updated.connect(self._nx_on_rate_limit)
        self._sso_login: NexusSSOLogin | None = None
        saved_key = self.load_api_key()
        if saved_key:
            self._nexus_api.set_api_key(saved_key)
            self._nx_log_add("API-Schlüssel überprüfen...")
            self._nexus_api.validate_key()
        else:
            self._nx_log_add(tr("status.not_connected"))
        self._nx_update_button_states()

    # ── API key storage (delegates to anvil.core.secure_storage) ─────

    @staticmethod
    def save_api_key(api_key: str) -> None:
        from anvil.core.secure_storage import save_api_key
        save_api_key(api_key)

    @staticmethod
    def load_api_key() -> str:
        from anvil.core.secure_storage import load_api_key
        return load_api_key()

    @staticmethod
    def delete_api_key() -> None:
        from anvil.core.secure_storage import delete_api_key
        delete_api_key()

    # ── Nexus-Tab helpers ─────────────────────────────────────────────

    def _nx_log_add(self, text: str) -> None:
        """Zeile zum Nexus-Verbindungs-Log hinzufuegen."""
        for line in text.split("\n"):
            if line.strip():
                self._nx_log.addItem(line.strip())
        self._nx_log.scrollToBottom()

    def _nx_update_button_states(self) -> None:
        """Update Nexus button enabled states based on connection status."""
        has_key = bool(self._nexus_api.has_api_key())
        sso_active = bool(self._sso_login and self._sso_login.is_active())

        if sso_active:
            # SSO läuft: Connect=Abbrechen, Rest disabled
            self._btn_connect.setEnabled(True)
            self._btn_api_key.setEnabled(False)
            self._btn_disconnect.setEnabled(False)
        elif has_key and self._nx_uid.text():
            # Verbunden (Key + validiert): nur Disconnect
            self._btn_connect.setEnabled(False)
            self._btn_api_key.setEnabled(False)
            self._btn_disconnect.setEnabled(True)
        elif has_key:
            # Key gesetzt aber noch nicht validiert oder Fehler
            self._btn_connect.setEnabled(True)
            self._btn_api_key.setEnabled(True)
            self._btn_disconnect.setEnabled(True)
        else:
            # Nicht verbunden: Connect + API-Key, kein Disconnect
            self._btn_connect.setEnabled(True)
            self._btn_api_key.setEnabled(True)
            self._btn_disconnect.setEnabled(False)

        # Tooltips zurücksetzen (weg von "Noch nicht verfügbar")
        self._btn_connect.setToolTip("")
        self._btn_api_key.setToolTip("")
        self._btn_disconnect.setToolTip("")

    def _nx_connect_sso(self) -> None:
        """SSO-Login via Browser starten."""
        # Cancel existing SSO if active
        if self._sso_login and self._sso_login.is_active():
            self._sso_login.cancel()
            self._btn_connect.setText(tr("button.connect_nexus"))
            self._nx_update_button_states()
            return

        self._nx_log.clear()
        self._sso_login = NexusSSOLogin(self)
        self._sso_login.state_changed.connect(self._nx_on_sso_state)
        self._sso_login.key_changed.connect(self._nx_on_sso_key)
        self._btn_connect.setText(tr("button.cancel"))
        self._sso_login.start()
        self._nx_update_button_states()

    def _nx_on_sso_state(self, state: int, detail: str) -> None:
        """Handle SSO state changes — show progress in log."""
        text = NexusSSOLogin.state_to_string(state, detail)
        self._nx_log_add(text)

        if state in (NexusSSOLogin.State.FINISHED,
                     NexusSSOLogin.State.TIMEOUT,
                     NexusSSOLogin.State.CLOSED_BY_REMOTE,
                     NexusSSOLogin.State.CANCELLED,
                     NexusSSOLogin.State.ERROR):
            self._btn_connect.setText(tr("button.connect_nexus"))
            self._nx_update_button_states()

    def _nx_on_sso_key(self, api_key: str) -> None:
        """Handle API key received from SSO."""
        self._nx_log_add(tr("settings.nexus_key_received"))
        self._nexus_api.set_api_key(api_key)
        self.save_api_key(api_key)
        self._nx_log_add(tr("settings.nexus_key_validating"))
        self._nexus_api.validate_key()
        self._nx_update_button_states()

    def _nx_enter_api_key(self) -> None:
        """Prompt the user to enter their Nexus API key manually."""
        from anvil.core.ui_helpers import get_text_input
        key, ok = get_text_input(
            self, tr("settings.nexus_enter_key_title"),
            tr("settings.nexus_enter_key_prompt"),
        )
        if ok and key.strip():
            self._nx_log.clear()
            self._nx_log_add(tr("settings.nexus_key_manual"))
            self._nexus_api.set_api_key(key.strip())
            self.save_api_key(key.strip())
            self._nx_log_add(tr("settings.nexus_key_validating"))
            self._nx_status_label.setStyleSheet("")
            self._nexus_api.validate_key()
            self._nx_update_button_states()

    def _nx_disconnect(self) -> None:
        """Clear the API key and reset all Nexus fields."""
        # Cancel active SSO
        if self._sso_login and self._sso_login.is_active():
            self._sso_login.cancel()
            self._btn_connect.setText(tr("button.connect_nexus"))

        self.delete_api_key()
        self._nexus_api.set_api_key("")
        self._nx_uid.clear()
        self._nx_name.clear()
        self._nx_account.clear()
        self._nx_daily.clear()
        self._nx_hourly.clear()
        self._nx_log.clear()
        self._nx_log_add(tr("status.disconnected"))
        self._nx_status_label.setText(tr("status.disconnected"))
        self._nx_status_label.setStyleSheet("")
        self._nx_update_button_states()

    def _nx_load_known_servers(self) -> list:
        """Lies die gecachte Server-Liste (JSON) aus QSettings. Wirft nie."""
        raw = self._settings().value("Nexus/known_servers", "", type=str)
        try:
            servers = json.loads(raw) if raw else []
        except (ValueError, TypeError):
            servers = []
        if not isinstance(servers, list):
            return []
        return [str(s) for s in servers if s]

    def _nx_populate_servers(self) -> None:
        """Befüllt die Server-Listen aus dem Cache und wählt die Präferenz vor."""
        servers = self._nx_load_known_servers()
        pref_saved = self._settings().value("Nexus/preferred_server", "", type=str)

        self._nexus_known_list.clear()
        for sid in servers:
            self._nexus_known_list.addItem(QListWidgetItem(sid))

        self._nexus_pref_list.clear()
        auto = QListWidgetItem(tr("settings.nexus_server_auto"))
        auto.setData(Qt.ItemDataRole.UserRole, "")
        self._nexus_pref_list.addItem(auto)
        selected = auto
        for sid in servers:
            item = QListWidgetItem(sid)
            item.setData(Qt.ItemDataRole.UserRole, sid)
            self._nexus_pref_list.addItem(item)
            if sid == pref_saved:
                selected = item
        # Gespeicherte Präferenz auch zeigen, wenn sie (noch) nicht im Cache steht
        if pref_saved and pref_saved not in servers:
            item = QListWidgetItem(pref_saved)
            item.setData(Qt.ItemDataRole.UserRole, pref_saved)
            self._nexus_pref_list.addItem(item)
            selected = item
        self._nexus_pref_list.setCurrentItem(selected)

    def _nx_on_validated(self, user_info: dict) -> None:
        """Handle successful API key validation."""
        self._nx_uid.setText(str(user_info.get("user_id", "")))
        self._nx_name.setText(user_info.get("name", ""))
        is_premium = user_info.get("is_premium", False)
        is_supporter = user_info.get("is_supporter", False)
        if is_premium:
            account_type = "Premium"
        elif is_supporter:
            account_type = "Supporter"
        else:
            account_type = "Standard"
        self._nx_account.setText(account_type)
        self._nx_log_add(tr("settings.nexus_account_received"))
        self._nx_log_add(tr("settings.nexus_connected_success"))
        self._nx_status_label.setText(tr("status.connected"))
        self._nx_status_label.setStyleSheet("color: #4CAF50;")
        self._nx_update_button_states()

    def _nx_on_error(self, tag: str, message: str) -> None:
        """Handle API request error."""
        if tag == "validate":
            self._nx_log_add(tr("settings.nexus_error", message=message))
            self._nx_status_label.setText(tr("settings.nexus_error", message=message))
            self._nx_status_label.setStyleSheet("color: #F44336;")
            self._nx_update_button_states()

    def _nx_on_rate_limit(self, daily: int, hourly: int) -> None:
        """Update rate limit display."""
        if daily >= 0:
            self._nx_daily.setText(f"{daily}")
        if hourly >= 0:
            self._nx_hourly.setText(f"{hourly}")
        # Notify parent (MainWindow) via signal if available
        parent = self.parent()
        if parent and hasattr(parent, "_update_api_status"):
            parent._update_api_status(daily, hourly)

    def _nx_register_nxm_handler(self) -> None:
        """Register Anvil Organizer as nxm:// URL handler on Linux."""
        from anvil.core.nxm_handler import register_nxm_handler
        success = register_nxm_handler()
        if success:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(
                self, tr("settings.nxm_handler_title"),
                tr("settings.nxm_handler_success"),
            )
        else:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, tr("settings.nxm_handler_title"),
                tr("settings.nxm_handler_failed"),
            )
