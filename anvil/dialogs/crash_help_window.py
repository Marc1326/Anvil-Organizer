"""Crash-Helper: eigenes Fenster mit Seitenleiste und Seiten.

Liest nur, was nach einem Spiel auf der Platte liegt. Veraendert wird nur
etwas beim Halbieren und ueber die Knoepfe der Fruehwarnung -- immer erst nach
Rueckfrage, mit Sicherung.
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPoint, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPolygon
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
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
from anvil.dialogs._crash_help_window.page_order import OrderPage
from anvil.dialogs._crash_help_window.page_sessions import SessionsPage
from anvil.dialogs._crash_help_window.page_settings import ReportPage, SettingsPage
from anvil.dialogs._crash_help_window.widgets import label, t  # noqa: F401 -- t: fuer das Hauptfenster
from anvil.styles.dark_theme import theme_color

PAGES = ("diagnosis", "sessions", "health", "mods", "order", "bisect", "requirements", "settings", "report")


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

    def label_of(self, name: str) -> str:
        return next((r["label"] for r in self._win._rows if r["name"] == name), name)

    def move(self, moves: list[tuple[str, str]]) -> None:
        self._win.move_mods(moves)

    def list_order(self, names: list[str]) -> list[str]:
        """Namen in der Reihenfolge der Mod-Liste (oben zuerst)."""
        pos = {r["name"]: i for i, r in enumerate(self._win._rows)}
        return sorted(names, key=lambda n: pos.get(n, len(pos)))

    def dismiss(self, finding) -> None:
        self._win.dismiss_finding(finding)

    def open_url(self, url: str) -> None:
        from anvil.core.subprocess_env import host_open_url
        host_open_url(url, self._win)

    def can_switch(self, name: str, on: bool) -> bool:
        """Steht in der offenen Liste, ist dort schaltbar (Geteiltes schaltet man in Default)
        und steht noch nicht so."""
        return any(r["name"] == name and not r["shared"] and not r["framework"] and r["enabled"] != on
                   for r in self._win._rows)


def nav_colors() -> tuple[QColor, QColor, QColor]:
    """(Flaeche, Schrift darauf, Schrift sonst) der Seitenleiste.

    Die Schrift ist ein helles Rot -- auf hellem Grund waere das kaum lesbar,
    dort bleibt es das Rot des Designs.
    """
    bad = QColor(theme_color("bad", "#e0605a"))
    bg = QColor(theme_color("bg", "#131519"))
    if bg.lightnessF() > 0.5:
        return bad, QColor("#ffffff"), bad
    light = QColor(*(round(c + (255 - c) * 0.4) for c in (bad.red(), bad.green(), bad.blue())))
    return bad, bg, light


class _NavText(QWidget):
    """Name des Eintrags; die Farbe haengt davon ab, ob er gewaehlt ist."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setObjectName("crashNavText")
        self._text = text
        self.current = False

    def text(self) -> str:
        return self._text

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self._text) + 2, fm.height())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, _event) -> None:
        _fill, on_fill, normal = nav_colors()
        p = QPainter(self)
        p.setPen(on_fill if self.current else normal)
        p.drawText(self.rect(), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   self._text)
        p.end()


class _NavRow(QWidget):
    CUT = 10  # schraege Ecke oben rechts beim gewaehlten Eintrag

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.current = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 10, 6)
        self.text = _NavText(text.upper())
        self.count = label("", "crashNavCount")
        lay.addWidget(self.text, 1)
        lay.addWidget(self.count)
        self.count.hide()

    def set_current(self, on: bool) -> None:
        self.current = self.text.current = on
        self.count.setProperty("current", on)
        self.count.style().unpolish(self.count)
        self.count.style().polish(self.count)
        self.text.update()
        self.update()

    def paintEvent(self, event) -> None:
        if self.current:
            w, h, c = self.width(), self.height(), self.CUT
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(nav_colors()[0])
            p.drawPolygon(QPolygon([QPoint(0, 0), QPoint(w - c, 0), QPoint(w, c),
                                    QPoint(w, h), QPoint(0, h)]))
            p.end()
        super().paintEvent(event)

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
            "mods": ModsPage(ctx), "order": OrderPage(ctx), "bisect": BisectPage(ctx), "requirements": RequirementsPage(ctx),
            "settings": SettingsPage(ctx), "report": ReportPage(ctx),
        }
        for key in PAGES:
            self.stack.addWidget(self.pages[key])
        body.addWidget(self.stack, 1)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.currentRowChanged.connect(self._mark_current)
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
        # Unter Fenstermanagern ohne Titelleiste gaebe es sonst nur Esc
        close_btn = QPushButton(tr("button.close"))
        close_btn.setObjectName("crashCloseBtn")
        close_btn.clicked.connect(lambda _c=False: self.close())
        lay.addWidget(close_btn)
        return bezel

    def _mark_current(self, index: int) -> None:
        for i, key in enumerate(PAGES):
            self._nav_rows[key].set_current(i == index)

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
        self.pages["order"].show_result(result)
        self.pages["bisect"].show_result(result, self._rows)
        self.pages["requirements"].show_result(result)
        self.pages["settings"].show_result(result)
        self.pages["report"].show_result(result, self._rows, self._header())
        self._update_counts(result)

    def reload_mods(self) -> None:
        self._rows = self.provider.mods()
        self.pages["mods"].show_result(self._result, self._rows)
        self.pages["order"].show_result(self._result)
        self.pages["bisect"].show_result(self._result, self._rows)
        self._update_bezel()

    def _update_counts(self, result: Result) -> None:
        crashes = sum(1 for s in result.sessions if s.crashed)
        names = {r["name"] for r in self._rows}
        flagged = sum(1 for n, f in result.mod_flags.items() if n in names and f - {FLAG_RULED_OUT})
        high = sum(1 for f in result.health if f.level in ("high", "medium"))
        state = self.provider.bisect_state()
        self._nav_rows["sessions"].set_count(str(len(result.sessions)))
        self._nav_rows["health"].set_count(str(len(result.health)), "bad" if high else "")
        self._nav_rows["mods"].set_count(str(flagged), "warn" if flagged else "")
        strong = [f for f in result.order if f.group != "hint"]
        self._nav_rows["order"].set_count(str(len(strong)) if strong else "",
                                          "bad" if any(f.level == "high" for f in strong) else "warn")
        self._nav_rows["diagnosis"].set_count(str(crashes) if crashes else "", "bad" if crashes else "")
        self._nav_rows["bisect"].set_count(tr("crash.bisect.on") if state else "", "warn" if state else "")

    def dismiss_finding(self, finding) -> None:
        """Ein Fund ist erledigt („Ist gewollt“): aus dem Ergebnis nehmen, Gesundheit neu zählen."""
        from anvil.core.crash import order_check
        res = self._result
        if res is None:
            return
        res.order = [f for f in res.order if f is not finding]
        res.health = [h for h in res.health if getattr(h, "target", "") != "order"]
        if (hint := order_check.health(res.order)) is not None:
            res.health.append(hint)
        self.pages["health"].show_result(res)
        self._update_counts(res)

    def _switch(self, name: str, on: bool) -> None:
        title = tr("crash.switch.title")
        ask = tr("crash.switch.confirm_on" if on else "crash.switch.confirm_off", mod=name)
        if QMessageBox.question(self, title, ask) != QMessageBox.StandardButton.Yes:
            return
        error = self.provider.switch_mod(name, on)
        if error:
            QMessageBox.warning(self, title, error)
            return
        self.reload_mods()
        self.pages["health"].show_result(self._result)
        self.refresh()

    def move_mods(self, moves: list[tuple[str, str]]) -> None:
        """Richtig sortieren: erst fragen, dann (mit Sicherung) verschieben und neu prüfen."""
        title = tr("crash.order.move_title")
        names = {r["name"]: r["label"] for r in self._rows}
        lines = "\n".join(tr("crash.order.move_line", a=names.get(a, a), b=names.get(b, b)) for a, b in moves)
        if QMessageBox.question(self, title, tr("crash.order.move_confirm", lines=lines)) \
                != QMessageBox.StandardButton.Yes:
            return
        # auch bei einer Meldung kann ein Teil schon verschoben sein
        error = self.provider.move_mods(moves)
        self.reload_mods()
        self.refresh()
        if error:
            QMessageBox.warning(self, title, error)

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
        if target.startswith(("off:", "on:")):
            self._switch(target.split(":", 1)[1], target.startswith("on:"))
            return
        if target not in PAGES:
            return
        self.nav.setCurrentRow(PAGES.index(target))
        if target == "diagnosis" and stamp:
            self.pages["diagnosis"].show_session(stamp)
