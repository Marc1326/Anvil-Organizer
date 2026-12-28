"""Einstellungen: Leiste links, je Bereich eine Seite, Suche."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from anvil.core.translator import tr


def hint_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("settingHint")
    lbl.setWordWrap(True)
    return lbl


def setting_chip(cb: QCheckBox) -> QCheckBox:
    """Kleiner An/Aus-Knopf für mehrere Haken in einer Zeile."""
    cb.setObjectName("settingChip")
    cb.setCursor(Qt.CursorShape.PointingHandCursor)
    return cb


class SettingRow(QWidget):
    """Eine Einstellung: links Name und ein Satz dazu, rechts die Bedienung."""

    def __init__(self, title: str, hint: str, *controls: QWidget, wide: bool = False):
        """*wide*: die erste Bedienung (ein Textfeld) bekommt den ganzen Platz."""
        super().__init__()
        self.title = title
        self.hint = hint
        self.setObjectName("settingRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(15, 10, 15, 10)
        lay.setSpacing(8)
        texte = QVBoxLayout()
        texte.setSpacing(2)
        texte.addStretch(1)
        name = QLabel(title)
        name.setObjectName("settingRowLabel")
        name.setWordWrap(True)
        texte.addWidget(name)
        if hint:
            texte.addWidget(hint_label(hint))
        texte.addStretch(1)
        if wide:
            name.setFixedWidth(190)
        lay.addLayout(texte, 0 if wide else 1)
        for number, control in enumerate(controls):
            lay.addWidget(control, 1 if wide and number == 0 else 0)


def switch_row(cb: QCheckBox, hint: str = "") -> SettingRow:
    """Checkbox als Zeile mit Schiebeschalter rechts."""
    title = cb.text()
    cb.setText("")
    cb.setAccessibleName(title)
    return SettingRow(title, hint, cb)


class SettingSection(QWidget):
    """Überschrift und darunter ein Kasten mit Zeilen."""

    def __init__(self, title: str):
        super().__init__()
        self.title = title
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(7)
        head = QLabel(title.upper())
        head.setObjectName("settingHead")
        lay.addWidget(head)
        box = QFrame()
        box.setObjectName("settingBox")
        lay.addWidget(box, 1)
        self._rows = QVBoxLayout(box)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(0)

    def add(self, row: SettingRow) -> SettingRow:
        # Trennlinie nur zwischen den Zeilen
        row.setProperty("first", self._rows.count() == 0)
        self._rows.addWidget(row)
        return row

    def block(self) -> QVBoxLayout:
        """Freier Platz im Kasten für alles, was keine Zeile ist."""
        lay = QVBoxLayout()
        lay.setContentsMargins(15, 13, 15, 13)
        lay.setSpacing(9)
        self._rows.addLayout(lay, 1)
        return lay


class SettingsPage(QScrollArea):
    def __init__(self, key: str, title: str, subtitle: str):
        super().__init__()
        self.key = key
        self.title = title
        self.subtitle = subtitle
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(24, 18, 24, 22)
        self.body.setSpacing(18)
        head = QVBoxLayout()
        head.setSpacing(2)
        name = QLabel(title)
        name.setObjectName("settingPageTitle")
        head.addWidget(name)
        head.addWidget(hint_label(subtitle))
        self.body.addLayout(head)
        self.setWidget(content)

    def section(self, title: str, stretch: int = 0) -> SettingSection:
        sec = SettingSection(title)
        self.body.addWidget(sec, stretch)
        return sec


class SettingsPages(QWidget):
    """Links die Leiste mit den Bereichen, rechts die offene Seite oder die Suchtreffer."""

    page_opened = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pages: dict[str, SettingsPage] = {}
        self._nav_buttons: dict[str, QPushButton] = {}
        self.current_key = ""
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        nav = QFrame()
        nav.setObjectName("settingNav")
        nav.setFixedWidth(230)
        nav_lay = QVBoxLayout(nav)
        nav_lay.setContentsMargins(0, 10, 0, 10)
        nav_lay.setSpacing(0)
        self._nav = QVBoxLayout()
        self._nav.setSpacing(0)
        nav_lay.addLayout(self._nav)
        nav_lay.addStretch(1)
        lay.addWidget(nav)

        self._stack = QStackedWidget()
        lay.addWidget(self._stack, 1)
        found = QWidget()
        self._hits = QVBoxLayout(found)
        self._hits.setContentsMargins(24, 20, 24, 20)
        self._hits.setSpacing(6)
        self._hit_page = QScrollArea()
        self._hit_page.setWidgetResizable(True)
        self._hit_page.setFrameShape(QFrame.Shape.NoFrame)
        self._hit_page.setWidget(found)
        self._stack.addWidget(self._hit_page)

    def add_group(self, title: str) -> None:
        """Überschrift in der Leiste; die nächsten Seiten stehen darunter."""
        head = QLabel(title.upper())
        head.setObjectName("settingNavHead")
        self._nav.addWidget(head)

    def add_page(self, key: str, title: str, subtitle: str) -> SettingsPage:
        page = SettingsPage(key, title, subtitle)
        btn = QPushButton(title)
        btn.setObjectName("settingNavBtn")
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda _checked=False, k=key: self.open_page(k))
        self._nav.addWidget(btn)
        self._pages[key] = page
        self._nav_buttons[key] = btn
        self._stack.addWidget(page)
        return page

    def page(self, key: str) -> SettingsPage | None:
        return self._pages.get(key)

    def titles(self) -> list[str]:
        return [page.title for page in self._pages.values()]

    def _mark(self, key: str) -> None:
        for name, btn in self._nav_buttons.items():
            btn.setChecked(name == key)

    def open_page(self, key: str, target: QWidget | None = None) -> None:
        """Unbekannter Name (z. B. Cyberpunk bei einem anderen Spiel): erste Seite."""
        if key not in self._pages:
            key = next(iter(self._pages))
        page = self._pages[key]
        self.current_key = key
        self._mark(key)
        self._stack.setCurrentWidget(page)
        self.page_opened.emit()
        if target is None:
            page.verticalScrollBar().setValue(0)
        else:
            # Erst nach dem Umschalten stimmen die Positionen auf der Seite
            QTimer.singleShot(0, target, lambda: self._show_target(page, target))

    @staticmethod
    def _show_target(page: SettingsPage, target: QWidget) -> None:
        def mark(on: bool) -> None:
            target.setProperty("found", on)
            target.style().unpolish(target)
            target.style().polish(target)

        page.ensureWidgetVisible(target, 0, 80)
        mark(True)
        QTimer.singleShot(1800, target, lambda: mark(False))

    # ── Suche ────────────────────────────────────────────────────────

    def find_settings(self, text: str) -> list[tuple[SettingsPage, QWidget | None, str]]:
        """Treffer als (Seite, Zeile oder Kasten, Name); alle Wörter müssen vorkommen."""
        words = text.casefold().split()

        def matches(*parts: str) -> bool:
            heap = " ".join(parts).casefold()
            return all(word in heap for word in words)

        hits: list[tuple[SettingsPage, QWidget | None, str]] = []
        if not words:
            return hits
        for page in self._pages.values():
            if matches(page.title, page.subtitle):
                hits.append((page, None, page.title))
            names = {page.title}
            for kind in (SettingRow, SettingSection):
                for item in page.findChildren(kind):
                    if (item.title not in names and item.isVisibleTo(page)
                            and matches(item.title, getattr(item, "hint", ""))):
                        names.add(item.title)
                        hits.append((page, item, item.title))
        return hits

    def search(self, text: str) -> None:
        if not text.strip():
            self.open_page(self.current_key)
            return
        while self._hits.count():
            widget = self._hits.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        hits = self.find_settings(text)
        for page, target, name in hits:
            btn = QPushButton(name if target is None else f"{name}   ·   {page.title}")
            btn.setObjectName("settingHit")
            btn.setAutoDefault(False)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda _checked=False, k=page.key, t=target: self.open_page(k, t))
            self._hits.addWidget(btn)
        if not hits:
            self._hits.addWidget(hint_label(tr("settings.search_none")))
        self._hits.addStretch(1)
        self._mark("")
        self._stack.setCurrentWidget(self._hit_page)

    def open_first_hit(self, text: str) -> None:
        hits = self.find_settings(text)
        if hits:
            self.open_page(hits[0][0].key, hits[0][1])
