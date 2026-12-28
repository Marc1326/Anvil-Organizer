"""Einstellungen: Bereich Nexus (Konto, SSO, Server)."""

from __future__ import annotations

import json

from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)
from PySide6.QtCore import Qt

from anvil.core.nexus_api import NexusAPI
from anvil.core.nexus_sso import NexusSSOLogin
from anvil.core.translator import tr
from anvil.widgets._settings_dialog.pages import SettingRow, hint_label, switch_row


def _info_field(form: QFormLayout, key: str) -> QLineEdit:
    field = QLineEdit()
    field.setReadOnly(True)
    field.setPlaceholderText("—")
    form.addRow(tr(key), field)
    return field


class _NexusPageMixin:
    def _build_nexus_page(self):
        settings = self._settings()
        page = self._pages.add_page(
            "nexus", tr("settings.tab_nexus"), tr("settings.sub_nexus"))

        # ── Konto (nur Anzeige, gefüllt nach der Prüfung) ────────────
        account = QHBoxLayout()
        account.setSpacing(24)
        page.section(tr("settings.nexus_account")).block().addLayout(account)
        left = QFormLayout()
        self._nx_uid = _info_field(left, "settings.nexus_user_id")
        self._nx_name = _info_field(left, "settings.nexus_name")
        self._nx_account = _info_field(left, "settings.nexus_account_type")
        account.addLayout(left)
        right = QFormLayout()
        self._nx_daily = _info_field(right, "settings.nexus_daily_requests")
        self._nx_hourly = _info_field(right, "settings.nexus_hourly_requests")
        account.addLayout(right)

        # ── Verbindung ───────────────────────────────────────────────
        connection = QHBoxLayout()
        connection.setSpacing(24)
        page.section(tr("settings.nexus_connection")).block().addLayout(connection)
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
        connection.addLayout(btn_col)
        log_col = QVBoxLayout()
        self._nx_status_label = QLabel(tr("status.not_connected"))
        log_col.addWidget(self._nx_status_label)
        self._nx_log = QListWidget()
        self._nx_log.setMaximumHeight(80)
        self._nx_log.setObjectName("nexusLog")
        log_col.addWidget(self._nx_log)
        connection.addLayout(log_col, 1)

        # ── Optionen ─────────────────────────────────────────────────
        options = page.section(tr("settings.options"))
        self._btn_nxm_link = QPushButton(tr("settings.link_button"))
        self._btn_nxm_link.clicked.connect(self._nx_register_nxm_handler)
        options.add(SettingRow(tr("settings.nexus_link_nxm"),
                               tr("settings.nexus_link_nxm_desc"), self._btn_nxm_link))
        self._cb_nexus_tracking = QCheckBox(tr("settings.nexus_tracking"))
        self._cb_nexus_tracking.setChecked(
            settings.value("Nexus/tracking_enabled", True, type=bool))
        options.add(switch_row(self._cb_nexus_tracking, tr("settings.nexus_tracking_desc")))
        self._cb_nexus_catmap = QCheckBox(tr("settings.nexus_category_mapping"))
        self._cb_nexus_catmap.setChecked(
            settings.value("Nexus/category_mapping_enabled", True, type=bool))
        options.add(switch_row(self._cb_nexus_catmap, tr("settings.nexus_category_desc")))
        self._cb_nexus_hide_api = QCheckBox(tr("settings.nexus_hide_api_counter"))
        self._cb_nexus_hide_api.setChecked(
            settings.value("Nexus/hide_api_counter", False, type=bool))
        options.add(switch_row(self._cb_nexus_hide_api, tr("settings.nexus_hide_api_desc")))

        # ── Server ───────────────────────────────────────────────────
        servers = QHBoxLayout()
        servers.setSpacing(24)
        page.section(tr("settings.nexus_server")).block().addLayout(servers)
        # Links die bekannten Server (Info), rechts die bevorzugte Region
        self._nexus_known_list = QListWidget()
        self._nexus_known_list.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection)
        self._nexus_pref_list = QListWidget()
        for key, widget in (("label.known_servers", self._nexus_known_list),
                            ("label.preferred_servers", self._nexus_pref_list)):
            widget.setMinimumHeight(170)
            column = QVBoxLayout()
            column.addWidget(hint_label(tr(key)))
            column.addWidget(widget)
            servers.addLayout(column)
        self._nx_populate_servers()
        page.body.addStretch(1)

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
