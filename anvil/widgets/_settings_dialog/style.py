"""Einstellungen: Reiter Style (Design, Akzentfarbe/Farbpaar, Zeilendichte)."""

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
    QGridLayout,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPixmap, QPainter
from PySide6.QtCore import Qt, QTimer, QSize

from anvil.styles.dark_theme import (
    default_theme,
    apply_theme,
    is_modern_theme,
    style_prefs,
    pair_pref,
    MODERN_THEME_DARK,
    MODERN_THEME_LIGHT,
    MODERN_THEME_CYBER,
    MODERN_THEME_RED,
    MODERN_ACCENTS,
    MODERN_CYBER_PAIRS,
    MODERN_CYBER_DARK_PAIRS,
    MODERN_CYBER_BRIGHT_PAIRS,
    pair_label_key,
)
from anvil.styles import cyber_red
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


def _cyber_preview_pixmap(pair: str) -> QPixmap:
    """Miniatur der Cyberpunk-Karte: eckig, Rahmen und Balken im Farbpaar."""
    main, second = MODERN_CYBER_PAIRS[pair]
    w, h = 222, 67
    pix = QPixmap(w, h)
    pix.fill(QColor("#07090e"))
    p = QPainter(pix)
    p.setPen(QColor(main))
    p.drawRect(0, 0, w - 1, h - 1)
    p.setPen(Qt.PenStyle.NoPen)
    p.fillRect(0, 0, 3, h, QColor(main))
    p.fillRect(12, 13, int(w * 0.6), 7, QColor(main))
    p.fillRect(12, 28, int(w * 0.4), 7, QColor("#1c2633"))
    p.setPen(QColor(second))
    p.drawRect(12, 44, 46, 12)
    p.end()
    return pix


def _red_preview_pixmap(variant: str) -> QPixmap:
    """Miniatur der Cyber-Red-Karte in den Farben der Variante."""
    c = cyber_red.variant_colors(variant)
    w, h = 222, 67
    pix = QPixmap(w, h)
    pix.fill(QColor(cyber_red.BASE["bg"]))
    p = QPainter(pix)
    p.fillRect(0, 0, w, 2, QColor(c["frame"]))
    p.fillRect(12, 13, int(w * 0.35), 7, QColor(c["title"]))
    p.fillRect(12, 28, int(w * 0.5), 7, QColor(cyber_red.BASE["line"]))
    linie = cyber_red.variant_lines(variant) or cyber_red.BASE["line"]
    p.fillRect(int(w * 0.62), 6, 1, h - 12, QColor(linie))
    p.setPen(QColor(c["button"]))
    p.drawRect(12, 44, 46, 12)
    p.setPen(Qt.PenStyle.NoPen)
    p.fillRect(66, 44, 46, 13, QColor(c["start"]))
    p.end()
    return pix


def _variant_icon(variant: str) -> QIcon:
    """Drei Streifen: Titel, Knöpfe, Start der Variante."""
    c = cyber_red.variant_colors(variant)
    pix = QPixmap(27, 27)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    for i, role in enumerate(("title", "button", "start")):
        p.fillRect(0, i * 9, 27, 8, QColor(c[role]))
    p.end()
    return QIcon(pix)


def _pair_icon(pair: str) -> QIcon:
    """Zwei Quadrate: Hauptfarbe vorn, Zweitfarbe versetzt dahinter."""
    main, second = MODERN_CYBER_PAIRS[pair]
    pix = QPixmap(27, 27)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.fillRect(9, 0, 18, 18, QColor(second))
    p.fillRect(0, 9, 18, 18, QColor(main))
    p.end()
    return QIcon(pix)


class _BoldSafeButton(QPushButton):
    """Gewählt zeigt das QSS die Schrift fett, Qt misst aber mit der normalen.
    Darum den Platz für die fette Schrift gleich mit einplanen."""

    def _bold_extra(self) -> int:
        bold = QFont(self.font())
        bold.setWeight(QFont.Weight.Bold)
        text = self.text()
        return max(0, QFontMetrics(bold).horizontalAdvance(text)
                   - self.fontMetrics().horizontalAdvance(text))

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        return QSize(hint.width() + self._bold_extra(), hint.height())

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        return QSize(hint.width() + self._bold_extra(), hint.height())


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
        saved_pair = pair_pref(settings)
        saved_variant = cyber_red.variant_pref(settings)
        self._previous_variant = saved_variant
        self._selected_variant = saved_variant
        self._previous_theme = saved_theme
        self._previous_accent = saved_accent
        self._previous_density = saved_density
        self._previous_pair = saved_pair
        self._selected_accent = saved_accent
        self._selected_density = saved_density
        self._selected_pair = saved_pair
        # Gewähltes Design als eigene Variable — NIE aus den Button-Zuständen
        # ableiten: checkbare Buttons togglen sich beim Klick selbst, bevor
        # der Handler läuft, und verfälschen jede Vorher/Nachher-Prüfung.
        self._selected_design = (
            saved_theme if is_modern_theme(saved_theme) else MODERN_THEME_DARK)

        # ── Design (Dunkel/Hell/Cyberpunk/Cyber-Red, Akzent/Farbpaar, Dichte) ──
        design_grp = QGroupBox(tr("settings.design"))
        design_layout = QVBoxLayout(design_grp)

        variant_row = QHBoxLayout()
        variant_row.setSpacing(10)
        # Vorlage: Preview-Karten (Skeleton-Miniatur, Label darunter)
        self._btn_design_dark = QToolButton()
        self._btn_design_dark.setText(tr("settings.design_dark"))
        self._btn_design_light = QToolButton()
        self._btn_design_light.setText(tr("settings.design_light"))
        self._btn_design_cyber = QToolButton()
        self._btn_design_cyber.setText(tr("settings.design_cyberpunk"))
        self._btn_design_red = QToolButton()
        self._btn_design_red.setText(tr("settings.design_cyber_red"))
        self._btn_design_dark.setIcon(QIcon(_design_preview_pixmap(True)))
        self._btn_design_light.setIcon(QIcon(_design_preview_pixmap(False)))
        self._design_buttons = {
            MODERN_THEME_DARK: self._btn_design_dark,
            MODERN_THEME_LIGHT: self._btn_design_light,
            MODERN_THEME_CYBER: self._btn_design_cyber,
            MODERN_THEME_RED: self._btn_design_red,
        }
        for name, btn in self._design_buttons.items():
            btn.setObjectName("designCard")
            btn.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            # vier Karten müssen auch bei ~1050 px Dialogbreite nebeneinander passen
            btn.setIconSize(QSize(196, 59))
            btn.setFixedSize(232, 120)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setCheckable(True)
            btn.clicked.connect(
                lambda checked=False, n=name: self._on_design_clicked(n))
            variant_row.addWidget(btn)
        variant_row.addStretch()
        design_layout.addLayout(variant_row)

        # Dunkel/Hell: Akzentfarbe — Cyberpunk: Farbpaar — Cyber-Red: Variante
        # (je nur eine sichtbar)
        design_layout.addSpacing(6)
        self._accent_row, accent_row = self._color_row(
            tr("settings.accent_color"))
        design_layout.addWidget(self._accent_row)
        self._accent_buttons: dict = {}
        accent_labels = {
            "teal": tr("settings.accent_teal"),
            "violet": tr("settings.accent_violet"),
            "blue": tr("settings.accent_blue"),
            "magenta": tr("settings.accent_magenta"),
        }
        for key in MODERN_ACCENTS:
            label_txt = accent_labels.get(key, key)
            btn = _BoldSafeButton(" " + label_txt)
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

        # Cyberpunk: Farbpaare, Cyber-Red: Varianten — je eine Reihe
        # „Leuchtend“ und „Matt“, die matte Schwester unter der leuchtenden
        self._pair_row, self._pair_grid = self._twin_rows(tr("settings.color_pair"))
        design_layout.addWidget(self._pair_row)
        self._pair_buttons: dict = {}
        for reihe, keys in enumerate((MODERN_CYBER_BRIGHT_PAIRS, MODERN_CYBER_DARK_PAIRS)):
            for spalte, key in enumerate(keys, start=1):
                btn = self._color_card(tr(f"settings.pair_{pair_label_key(key)}"),
                                       _pair_icon(key))
                btn.clicked.connect(
                    lambda checked=False, k=key: self._on_pair_clicked(k))
                self._pair_buttons[key] = btn
                self._pair_grid.addWidget(btn, reihe, spalte)

        self._variant_row, self._variant_grid = self._twin_rows(tr("settings.red_variant"))
        design_layout.addWidget(self._variant_row)
        self._variant_buttons: dict = {}
        hell = [k for k in cyber_red.VARIANTS if k not in cyber_red.MATTE_VARIANTS]
        for reihe, keys in enumerate((hell, cyber_red.MATTE_VARIANTS)):
            for spalte, key in enumerate(keys, start=1):
                btn = self._color_card(tr(f"settings.red_{cyber_red.label_key(key)}"),
                                       _variant_icon(key))
                btn.clicked.connect(
                    lambda checked=False, k=key: self._on_variant_clicked(k))
                self._variant_buttons[key] = btn
                self._variant_grid.addWidget(btn, reihe, spalte)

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
            btn = _BoldSafeButton(label)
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

        for name, btn in self._design_buttons.items():
            btn.setChecked(self._selected_design == name)
        for k, btn in self._accent_buttons.items():
            btn.setChecked(k == saved_accent)
        for k, btn in self._pair_buttons.items():
            btn.setChecked(k == saved_pair)
        for k, btn in self._variant_buttons.items():
            btn.setChecked(k == saved_variant)
        for k, btn in self._density_buttons.items():
            btn.setChecked(k == saved_density)

        self._preview_dirty = False
        style_layout.addStretch()
        style_scroll.setWidget(style_content)
        style_tab_layout.addWidget(style_scroll)
        self._update_accent_icons()
        self._tabs.addTab(style_tab, tr("settings.tab_style"))

    @staticmethod
    def _color_row(title: str) -> tuple[QWidget, QHBoxLayout]:
        """Überschrift + Knopfzeile in einem Block, der sich ausblenden lässt."""
        block = QWidget()
        lay = QVBoxLayout(block)
        lay.setContentsMargins(0, 0, 0, 0)
        hdr = QLabel(title.upper())
        hdr.setObjectName("sectionMiniHeader")
        lay.addWidget(hdr)
        row = QHBoxLayout()
        row.setSpacing(10)
        lay.addLayout(row)
        return block, row

    @staticmethod
    def _twin_rows(title: str) -> tuple[QWidget, QGridLayout]:
        """Überschrift + zwei Knopfreihen „Leuchtend“/„Matt“ (Spalte 0 = Name der Reihe)."""
        block = QWidget()
        lay = QVBoxLayout(block)
        lay.setContentsMargins(0, 0, 0, 0)
        hdr = QLabel(title.upper())
        hdr.setObjectName("sectionMiniHeader")
        lay.addWidget(hdr)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(8)
        for reihe, key in enumerate(("settings.row_bright", "settings.row_matte")):
            grid.addWidget(QLabel(tr(key)), reihe, 0)
        grid.setColumnStretch(99, 1)
        lay.addLayout(grid)
        return block, grid

    @staticmethod
    def _color_card(text: str, icon: QIcon) -> QPushButton:
        btn = _BoldSafeButton(" " + text)
        btn.setCheckable(True)
        btn.setObjectName("accentCard")
        # sieben Knöpfe nebeneinander: schmaler als die Akzent-Karten
        btn.setProperty("twin", True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIconSize(QSize(22, 22))
        btn.setIcon(icon)
        return btn

    # ── Design (Anvil Dunkel/Hell/Cyberpunk/Cyber-Red) ─────────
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
        for name, btn in self._design_buttons.items():
            btn.setChecked(theme_name == name)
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

    def _on_pair_clicked(self, pair_key: str) -> None:
        changed = pair_key != self._selected_pair
        self._selected_pair = pair_key
        for key, btn in self._pair_buttons.items():
            btn.setChecked(key == pair_key)
        self._btn_design_cyber.setIcon(
            QIcon(_cyber_preview_pixmap(pair_key)))
        if changed:
            self._schedule_preview()

    def _on_variant_clicked(self, variant_key: str) -> None:
        changed = variant_key != self._selected_variant
        self._selected_variant = variant_key
        for key, btn in self._variant_buttons.items():
            btn.setChecked(key == variant_key)
        self._btn_design_red.setIcon(
            QIcon(_red_preview_pixmap(variant_key)))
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
        """Farb-Punkte der Akzent-Buttons passend zur gewählten Variante;
        bei Cyberpunk die Farbpaare, bei Cyber-Red die Varianten zeigen."""
        theme = self._selected_modern_theme()
        cyber = theme == MODERN_THEME_CYBER
        red = theme == MODERN_THEME_RED
        self._accent_row.setVisible(not cyber and not red)
        self._pair_row.setVisible(cyber)
        self._variant_row.setVisible(red)
        self._btn_design_cyber.setIcon(
            QIcon(_cyber_preview_pixmap(self._selected_pair)))
        self._btn_design_red.setIcon(
            QIcon(_red_preview_pixmap(self._selected_variant)))
        if cyber or red:
            return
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
                    density=self._selected_density,
                    pair=self._selected_pair,
                    variant=self._selected_variant)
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
