"""Seite Sitzungen: jeder Spielstart und wie er endete, mit Balken-Grafik."""

from __future__ import annotations

import math

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHeaderView, QToolTip, QTreeWidget, QTreeWidgetItem, QWidget

from anvil.core.crash.model import Result, Session
from anvil.core.translator import tr
from anvil.dialogs._crash_help_window.widgets import Card, Page, duration, hbox_widget, label, t, when
from anvil.styles.dark_theme import theme_color, theme_radius

# Farbe je Ende -- aus dem Theme
_ROLE = {"clean": "ok", "gpu": "bad", "vram": "bad", "mod": "warn", "engine": "accent", "unknown": "txt3"}


def kind_of(result: Result, s: Session) -> str:
    if not s.crashed:
        return "clean"
    d = result.diagnoses.get(s.stamp)
    return d.kind if d else "unknown"


class TraceChart(QWidget):
    """Ein Balken je Sitzung: Hoehe = Spielzeit, Farbe = wie sie endete."""

    clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("crashTrace")
        self.setMinimumHeight(150)
        self.setMouseTracking(True)
        self._bars: list[tuple[Session, str]] = []
        self._rects: list[tuple[QRectF, Session, str]] = []

    def sizeHint(self) -> QSize:
        return QSize(600, 170)

    def set_sessions(self, result: Result | None) -> None:
        self._bars = [(s, kind_of(result, s)) for s in (result.sessions if result else [])][-60:]
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        w, h = self.width(), self.height()
        base = h - 22
        p.setPen(QPen(QColor(theme_color("line", "#444444")), 1))
        p.drawLine(0, base, w, base)
        self._rects = []
        if not self._bars:
            return
        n = len(self._bars)
        slot = max(6.0, min(28.0, w / n))
        longest = max((s.duration for s, _k in self._bars), default=60) or 60
        x = 0.0
        radius = theme_radius(2)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, radius > 0)
        p.setPen(Qt.PenStyle.NoPen)
        for s, kind in self._bars:
            frac = math.log1p(max(s.duration, 60) / 60) / math.log1p(max(longest, 60) / 60)
            bh = max(6.0, frac * (base - 8))
            body = QRectF(x + 1, base - bh, slot * 0.62, bh)
            cap = QRectF(x + 1 + slot * 0.62, base - bh, max(2.0, slot * 0.16), bh)
            body_col = QColor(theme_color(_ROLE.get(kind, "txt3"), "#888888"))
            body_col.setAlphaF(0.35)
            p.setBrush(body_col)
            p.drawRoundedRect(body, radius, radius)
            p.setBrush(QColor(theme_color(_ROLE.get(kind, "txt3"), "#888888")))
            p.drawRoundedRect(cap, radius, radius)
            self._rects.append((QRectF(x, 0, slot, h), s, kind))
            x += slot
        p.setPen(QColor(theme_color("txt3", "#888888")))
        first, last = self._bars[0][0], self._bars[-1][0]
        p.drawText(QRectF(0, base + 4, w / 2, 16), Qt.AlignmentFlag.AlignLeft, when(first.start))
        p.drawText(QRectF(w / 2, base + 4, w / 2, 16), Qt.AlignmentFlag.AlignRight, when(last.start))

    def _hit(self, pos) -> tuple[Session, str] | None:
        for rect, s, kind in self._rects:
            if rect.contains(pos):
                return s, kind
        return None

    def mouseMoveEvent(self, event) -> None:
        hit = self._hit(event.position())
        if hit:
            s, kind = hit
            QToolTip.showText(event.globalPosition().toPoint(),
                              f"{when(s.start)} · {duration(s.duration)}\n{tr(f'crash.kind.{kind}')}", self)
        else:
            QToolTip.hideText()

    def mousePressEvent(self, event) -> None:
        hit = self._hit(event.position())
        if hit and hit[0].crashed:
            self.clicked.emit(hit[0].stamp)


class SessionsPage(Page):
    def __init__(self, ctx, parent=None):
        super().__init__(tr("crash.page.sessions"), tr("crash.sessions.title"), parent)
        self._ctx = ctx
        self._result: Result | None = None
        card = Card(tr("crash.sessions.trace"))
        legend = []
        for kind in ("clean", "gpu", "vram", "mod", "engine", "unknown"):
            dot = label("■", "crashLegendDot")
            dot.setProperty("kind", kind)
            legend.extend([dot, label(tr(f"crash.kind.{kind}"), "crashMuted"), 10])
        card.add(hbox_widget(*legend))
        self.chart = TraceChart()
        self.chart.clicked.connect(lambda stamp: self._ctx.go("diagnosis", stamp))
        card.add(self.chart)
        self.outer.insertWidget(2, card)
        self.tree = QTreeWidget()
        self.tree.setObjectName("crashTable")
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(False)
        self.tree.setWordWrap(True)
        self.tree.setUniformRowHeights(False)
        self.tree.setHeaderLabels([tr("crash.sessions.col_when"), tr("crash.sessions.col_length"),
                                   tr("crash.sessions.col_end"), tr("crash.sessions.col_what"),
                                   tr("crash.sessions.col_extra")])
        hdr = self.tree.header()
        for col in (0, 1, 2, 4):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tree.itemDoubleClicked.connect(self._open)
        self.tree.setMinimumHeight(360)
        self.outer.insertWidget(3, self.tree, 1)

    def show_result(self, result: Result | None) -> None:
        self._result = result
        self.chart.set_sessions(result)
        self.tree.clear()
        if result is None:
            return
        for s in reversed(result.sessions):
            kind = kind_of(result, s)
            d = result.diagnoses.get(s.stamp)
            what = tr("crash.sessions.clean", length=duration(s.duration)) if not s.crashed else (
                t(d.verdict) if d else tr("crash.kind.unknown"))
            extra = []
            if s.report and s.report.quest:
                extra.append(s.report.quest.split("/")[-1])
            if s.vram and s.vram.total_mb:
                extra.append(f"VRAM {s.vram.peak_pct}%")
            if s.profile:
                extra.append(s.profile)
            item = QTreeWidgetItem([when(s.start), duration(s.duration), tr(f"crash.kind.{kind}"),
                                    what, " · ".join(extra)])
            item.setData(0, Qt.ItemDataRole.UserRole, s.stamp)
            item.setForeground(2, QColor(theme_color(_ROLE.get(kind, "txt3"), "#888888")))
            item.setToolTip(3, what)
            self.tree.addTopLevelItem(item)

    def _open(self, item: QTreeWidgetItem, _col: int) -> None:
        stamp = item.data(0, Qt.ItemDataRole.UserRole)
        if self._result and stamp in self._result.diagnoses:
            self._ctx.go("diagnosis", stamp)
