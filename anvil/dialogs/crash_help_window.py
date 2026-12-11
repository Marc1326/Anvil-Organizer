"""Absturz-Hilfe: eigenes Fenster mit Seitenleiste und Seiten.

Liest nur, was nach einem Spiel auf der Platte liegt. Veraendert wird nur
etwas beim Halbieren -- und auch dann erst nach Rueckfrage, mit Sicherung.
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from anvil.core.crash.analysis import FLAG_RULED_OUT
from anvil.core.crash.model import Result
from anvil.core.translator import tr
from anvil.dialogs._crash_help_window.page_bisect import BisectPage
from anvil.dialogs._crash_help_window.page_diagnosis import DiagnosisPage
from anvil.dialogs._crash_help_window.page_health import HealthPage, RequirementsPage
from anvil.dialogs._crash_help_window.page_mods import ModsPage
from anvil.dialogs._crash_help_window.page_sessions import SessionsPage
from anvil.dialogs._crash_help_window.page_settings import ReportPage, SettingsPage
from anvil.dialogs._crash_help_window.widgets import label

PAGES = ("diagnosis", "sessions", "health", "mods", "bisect", "requirements", "settings", "report")


class _Context:
    """Was die Seiten vom Fenster brauchen."""

    def __init__(self, window: "CrashHelpWindow", provider):
        self.provider = provider
        self._win = window

    def go(self, target: str, stamp: str = "") -> None:
        self._win.go(target, stamp)

    def mods_changed(self) -> None:
        self._win.reload_mods()

    def has_mod(self, name: str) -> bool:
        return any(r["name"] == name for r in self._win._rows)


class _NavRow(QWidget):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 10, 6)
        self.text = label(text.upper(), "crashNavText")
        self.count = label("", "crashNavCount")
        lay.addWidget(self.text, 1)
        lay.addWidget(self.count)
        self.count.hide()

    def set_count(self, value: str, level: str = "") -> None:
        self.count.setText(value)
        self.count.setVisible(bool(value))
        self.count.setProperty("level", level)
        self.count.style().unpolish(self.count)
        self.count.style().polish(self.count)


class CrashHelpWindow(QDialog):
    def __init__(self, provider, parent=None):
        super().__init__(parent)
        self.setObjectName("crashHelp")
        self.setWindowTitle(tr("crash.window_title", game=provider.game_name()))
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._fit_to_screen(parent)
        self.provider = provider
        self.instance_path = provider.instance_path
        self._result: Result | None = None
        self._rows: list[dict] = []
        self._busy = False
        ctx = _Context(self, provider)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_bezel())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        outer.addLayout(body, 1)

        side = QFrame()
        side.setObjectName("crashSide")
        side.setFixedWidth(210)
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(10, 14, 10, 14)
        self.nav = QListWidget()
        self.nav.setObjectName("crashNav")
        self.nav.setFrameShape(QFrame.Shape.NoFrame)
        self._nav_rows: dict[str, _NavRow] = {}
        for key in PAGES:
            item = QListWidgetItem()
            row = _NavRow(tr(f"crash.page.{key}"))
            item.setSizeHint(row.sizeHint())
            self.nav.addItem(item)
            self.nav.setItemWidget(item, row)
            self._nav_rows[key] = row
        side_lay.addWidget(self.nav, 1)
        side_lay.addWidget(label(tr("crash.side_note"), "crashSideNote", wrap=True))
        body.addWidget(side)

        self.stack = QStackedWidget()
        self.pages = {
            "diagnosis": DiagnosisPage(ctx), "sessions": SessionsPage(ctx), "health": HealthPage(ctx),
            "mods": ModsPage(ctx), "bisect": BisectPage(ctx), "requirements": RequirementsPage(ctx),
            "settings": SettingsPage(ctx), "report": ReportPage(ctx),
        }
        for key in PAGES:
            self.stack.addWidget(self.pages[key])
        body.addWidget(self.stack, 1)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        self.pages["settings"].show_result()

    def _fit_to_screen(self, parent) -> None:
        width, height, min_w, min_h = 1320, 860, 980, 620
        screen = (parent.screen() if parent is not None else None) or self.screen()
        if screen is not None:
            free = screen.availableGeometry()
            width, height = min(width, free.width() - 40), min(height, free.height() - 40)
            min_w, min_h = min(min_w, width), min(min_h, height)
        self.setMinimumSize(min_w, min_h)
        self.resize(width, height)

    def _build_bezel(self) -> QWidget:
        bezel = QFrame()
        bezel.setObjectName("crashBezel")
        lay = QHBoxLayout(bezel)
        lay.setContentsMargins(16, 8, 16, 8)
        lay.setSpacing(22)
        brand = label(tr("crash.brand").upper(), "crashBrand")
        lay.addWidget(brand)
        self._fields: dict[str, QLabel] = {}
        for key in ("game", "gpu", "mods", "profile", "scan"):
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(tr(f"crash.bezel.{key}").upper(), "crashBezelKey"))
            val = label("—", "crashBezelValue")
            self._fields[key] = val
            col.addWidget(val)
            lay.addLayout(col)
        lay.addStretch(1)
        self._scan_btn = QPushButton(tr("crash.scan_now"))
        self._scan_btn.setObjectName("crashScanBtn")
        self._scan_btn.clicked.connect(lambda _c=False: self.refresh())
        lay.addWidget(self._scan_btn)
        return bezel

    # ── Daten ─────────────────────────────────────────────────────────

    def refresh(self) -> None:
        if self._busy:
            return
        self._busy = True
        self._scan_btn.setEnabled(False)
        self._scan_btn.setText(tr("crash.scanning"))
        self._rows = self.provider.mods()
        if not self.provider.scan(self.on_result):
            self._busy = False
            self._scan_btn.setEnabled(True)
            self._scan_btn.setText(tr("crash.scan_now"))

    def rescan_later(self) -> None:
        """Die Auswertung wurde beim Neuladen der Instanz abgebrochen -- neu starten."""
        self._busy = False
        QTimer.singleShot(0, self.refresh)

    def on_result(self, result: Result | None) -> None:
        self._busy = False
        self._scan_btn.setEnabled(True)
        self._scan_btn.setText(tr("crash.scan_now"))
        if result is None:
            self._fields["scan"].setText(tr("crash.scan_failed"))
            return
        self._result = result
        self._rows = self.provider.mods()
        self._update_bezel()
        self.pages["diagnosis"].show_result(result)
        self.pages["sessions"].show_result(result)
        self.pages["health"].show_result(result)
        self.pages["mods"].show_result(result, self._rows)
        self.pages["bisect"].show_result(result, self._rows)
        self.pages["requirements"].show_result(result)
        self.pages["settings"].show_result(result)
        self.pages["report"].show_result(result, self._rows, self._header())
        crashes = sum(1 for s in result.sessions if s.crashed)
        names = {r["name"] for r in self._rows}
        flagged = sum(1 for n, f in result.mod_flags.items() if n in names and f - {FLAG_RULED_OUT})
        high = sum(1 for f in result.health if f.level in ("high", "medium"))
        state = self.provider.bisect_state()
        self._nav_rows["sessions"].set_count(str(len(result.sessions)))
        self._nav_rows["health"].set_count(str(len(result.health)), "bad" if high else "")
        self._nav_rows["mods"].set_count(str(flagged), "warn" if flagged else "")
        self._nav_rows["diagnosis"].set_count(str(crashes) if crashes else "", "bad" if crashes else "")
        self._nav_rows["bisect"].set_count(tr("crash.bisect.on") if state else "", "warn" if state else "")

    def reload_mods(self) -> None:
        self._rows = self.provider.mods()
        self.pages["mods"].show_result(self._result, self._rows)
        self.pages["bisect"].show_result(self._result, self._rows)
        self._update_bezel()

    def _header(self) -> dict:
        return {tr(f"crash.bezel.{k}"): v.text() for k, v in self._fields.items()}

    def _update_bezel(self) -> None:
        res = self._result
        on = sum(1 for r in self._rows if r["enabled"] or r["shared"])
        game = self.provider.game_name()
        self._fields["game"].setText(f"{game} {res.game_version if res else ''}".strip() or "—")
        self._fields["gpu"].setText(res.gpu_name if res and res.gpu_name else "—")
        self._fields["mods"].setText(tr("crash.bezel.mods_value", on=on, total=len(self._rows)))
        self._fields["profile"].setText(self.provider.profile_name() or "—")
        when_ = datetime.fromtimestamp(res.scanned_at).strftime("%d.%m. %H:%M") if res else "—"
        self._fields["scan"].setText(when_)

    # ── Navigation ────────────────────────────────────────────────────

    def go(self, target: str, stamp: str = "") -> None:
        if target.startswith("nexus:"):
            self.provider.open_nexus(target)
            return
        if target not in PAGES:
            return
        self.nav.setCurrentRow(PAGES.index(target))
        if target == "diagnosis" and stamp:
            self.pages["diagnosis"].show_session(stamp)
