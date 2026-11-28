"""Einstellungen: Reiter Style (Design, Akzentfarbe, Zeilendichte)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QApplication,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QGroupBox,
    QPushButton,
    QScrollArea,
    QFrame,
    QLabel,
    QToolButton,
)
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter
from PySide6.QtCore import Qt, QTimer, QSize

from anvil.styles.dark_theme import (
    default_theme,
    apply_theme,
    is_modern_theme,
    style_prefs,
    MODERN_THEME_DARK,
    MODERN_THEME_LIGHT,
    MODERN_ACCENTS,
)
from anvil.core.translator import tr


def _design_preview_pixmap(dark: bool) -> QPixmap:
    """Skeleton-Miniatur für die Design-Karten (Vorlage-Optik)."""
    from PySide6.QtGui import QPainterPath
    w, h = 222, 67
    pix = QPixmap(w, h)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    bg, bar = ("#16181d", "#2a2e35") if dark else ("#f2f3f5", "#d9dce1")
    path = QPainterPath()
    path.addRoundedRect(0.5, 0.5, w - 1, h - 1, 6, 6)
    p.fillPath(path, QColor(bg))
    p.setPen(QColor(bar))
    p.drawPath(path)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(bar))
    p.drawRoundedRect(10, 13, int(w * 0.6), 7, 3, 3)
    p.drawRoundedRect(10, 28, int(w * 0.4), 7, 3, 3)
    p.end()
    return pix


class _StyleTabMixin:
    def _build_style_tab(self, settings):
        # Tab Style — Inhalt in Scroll-Area (wie Allgemein-Tab), sonst wird
        # der Inhalt bei kleiner Dialoghöhe zusammengequetscht
        style_tab = QWidget()
        style_tab_layout = QVBoxLayout(style_tab)
        style_scroll = QScrollArea()
        style_scroll.setWidgetResizable(True)
        style_scroll.setFrameShape(QFrame.Shape.NoFrame)
        style_content = QWidget()
        style_layout = QVBoxLayout(style_content)

        saved_theme = settings.value("style/theme", default_theme())
        saved_accent, saved_density = style_prefs(settings)
        self._previous_theme = saved_theme
        self._previous_accent = saved_accent
        self._previous_density = saved_density
        self._selected_accent = saved_accent
        self._selected_density = saved_density
        # Gewähltes Design als eigene Variable — NIE aus den Button-Zuständen
        # ableiten: checkbare Buttons togglen sich beim Klick selbst, bevor
        # der Handler läuft, und verfälschen jede Vorher/Nachher-Prüfung.
        self._selected_design = (
            saved_theme if is_modern_theme(saved_theme) else MODERN_THEME_DARK)

        # ── Design (Anvil Dunkel/Hell, Akzentfarbe, Zeilendichte) ────
        design_grp = QGroupBox(tr("settings.design"))
        design_layout = QVBoxLayout(design_grp)

        variant_row = QHBoxLayout()
        variant_row.setSpacing(10)
        # Vorlage: Preview-Karten (Skeleton-Miniatur, Label darunter)
        self._btn_design_dark = QToolButton()
        self._btn_design_dark.setText(tr("settings.design_dark"))
        self._btn_design_light = QToolButton()
        self._btn_design_light.setText(tr("settings.design_light"))
        for btn, dark in ((self._btn_design_dark, True),
                          (self._btn_design_light, False)):
            btn.setObjectName("designCard")
            btn.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setIcon(QIcon(_design_preview_pixmap(dark)))
            btn.setIconSize(QSize(222, 67))
            btn.setFixedSize(252, 126)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
        for btn, name in ((self._btn_design_dark, MODERN_THEME_DARK),
                          (self._btn_design_light, MODERN_THEME_LIGHT)):
            btn.setCheckable(True)
            btn.clicked.connect(
                lambda checked=False, n=name: self._on_design_clicked(n))
            variant_row.addWidget(btn)
        variant_row.addStretch()
        design_layout.addLayout(variant_row)

        accent_row = QHBoxLayout()
        accent_row.setSpacing(10)
        hdr = QLabel(tr("settings.accent_color").upper())
        hdr.setObjectName("sectionMiniHeader")
        design_layout.addSpacing(6)
        design_layout.addWidget(hdr)
        self._accent_buttons: dict = {}
        accent_labels = {
            "teal": tr("settings.accent_teal"),
            "violet": tr("settings.accent_violet"),
            "blue": tr("settings.accent_blue"),
        }
        for key in MODERN_ACCENTS:
            label_txt = accent_labels.get(key, key)
            btn = QPushButton(" " + label_txt)
            btn.setCheckable(True)
            # Vorlage: Farbkreis 22px + Name (Icon malt _update_accent_icons)
            btn.setObjectName("accentCard")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIconSize(QSize(27, 27))
            btn.clicked.connect(
                lambda checked=False, k=key: self._on_accent_clicked(k))
            self._accent_buttons[key] = btn
            accent_row.addWidget(btn)
        accent_row.addStretch()
        design_layout.addLayout(accent_row)

        density_row = QHBoxLayout()
        hdr = QLabel(tr("settings.row_density").upper())
        hdr.setObjectName("sectionMiniHeader")
        design_layout.addSpacing(6)
        design_layout.addWidget(hdr)
        self._density_buttons: dict = {}
        density_labels = {
            "compact": tr("settings.density_compact"),
            "comfy": tr("settings.density_comfy"),
        }
        # Vorlage: Segment-Schalter in panel2-Container
        seg = QWidget()
        seg.setObjectName("densSegment")
        seg.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        seg_layout = QHBoxLayout(seg)
        seg_layout.setContentsMargins(3, 3, 3, 3)
        seg_layout.setSpacing(4)
        density_row.addWidget(seg)
        for key, label in density_labels.items():
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setObjectName("densBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda checked=False, k=key: self._on_density_clicked(k))
            self._density_buttons[key] = btn
            seg_layout.addWidget(btn)
        density_row.addStretch()
        design_layout.addLayout(density_row)
        style_layout.addWidget(design_grp)

        self._btn_design_dark.setChecked(
            self._selected_design == MODERN_THEME_DARK)
        self._btn_design_light.setChecked(
            self._selected_design == MODERN_THEME_LIGHT)
        for k, btn in self._accent_buttons.items():
            btn.setChecked(k == saved_accent)
        for k, btn in self._density_buttons.items():
            btn.setChecked(k == saved_density)

        self._preview_dirty = False
        style_layout.addStretch()
        style_scroll.setWidget(style_content)
        style_tab_layout.addWidget(style_scroll)
        self._update_accent_icons()
        self._tabs.addTab(style_tab, tr("settings.tab_style"))

    # ── Design (Anvil Dunkel/Hell) ─────────────────────────────
    def _selected_modern_theme(self) -> str:
        return self._selected_design or MODERN_THEME_DARK

    def _schedule_preview(self) -> None:
        """Preview gebündelt starten: schnelle Klicks fallen zu EINEM
        Restyling zusammen, und der Button-Zustand malt sich zuerst."""
        if not hasattr(self, "_preview_timer"):
            self._preview_timer = QTimer(self)
            self._preview_timer.setSingleShot(True)
            self._preview_timer.setInterval(60)
            self._preview_timer.timeout.connect(self._preview_theme)
        self._preview_timer.start()

    def _on_design_clicked(self, theme_name: str) -> None:
        changed = self._selected_design != theme_name
        self._selected_design = theme_name
        self._btn_design_dark.setChecked(theme_name == MODERN_THEME_DARK)
        self._btn_design_light.setChecked(theme_name == MODERN_THEME_LIGHT)
        self._update_accent_icons()
        if changed:
            self._schedule_preview()

    def _on_accent_clicked(self, accent_key: str) -> None:
        changed = accent_key != self._selected_accent
        self._selected_accent = accent_key
        for key, btn in self._accent_buttons.items():
            btn.setChecked(key == accent_key)
        if changed:
            self._schedule_preview()

    def _on_density_clicked(self, density_key: str) -> None:
        changed = density_key != self._selected_density
        self._selected_density = density_key
        for key, btn in self._density_buttons.items():
            btn.setChecked(key == density_key)
        if changed:
            self._schedule_preview()

    def _update_accent_icons(self) -> None:
        """Farb-Punkte der Akzent-Buttons passend zur gewählten Variante."""
        theme = self._selected_modern_theme()
        for key, btn in self._accent_buttons.items():
            # Vorlage: 22px-Farbkreis
            pix = QPixmap(27, 27)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(MODERN_ACCENTS[key][theme][0]))
            p.drawEllipse(0, 0, 27, 27)
            p.end()
            btn.setIcon(QIcon(pix))

    def _preview_theme(self) -> None:
        app = QApplication.instance()
        if not app:
            return
        apply_theme(app, self._selected_modern_theme(),
                    accent=self._selected_accent,
                    density=self._selected_density)
        # Bäume cachen Zeilenhöhen — NUR bei geänderter Dichte relayouten,
        # sonst wird jeder Farbwechsel unnötig teuer
        last = getattr(self, "_last_preview_density", None)
        if self._selected_density != last:
            from PySide6.QtWidgets import QTreeView
            for w in app.allWidgets():
                if isinstance(w, QTreeView):
                    w.doItemsLayout()
        self._last_preview_density = self._selected_density
        # Theme-abhängige Widget-Details nachziehen (Schalter-Spaltenbreite,
        # Profilleisten-Farben, …) — billig im Vergleich zum App-Restyling
        for w in app.allWidgets():
            if hasattr(w, "apply_theme_metrics"):
                w.apply_theme_metrics()
        self._preview_dirty = True
