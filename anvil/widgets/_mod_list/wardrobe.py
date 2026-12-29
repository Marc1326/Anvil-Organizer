"""Mod-Liste: Bereich „Kleiderschrank“ (Kleidung passend zum Körper der Profile)."""

import time

from PySide6.QtCore import QEvent, QItemSelectionModel, QRect, QSettings, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QHeaderView,
    QLabel,
    QPushButton,
    QStyle,
    QStyleOptionViewItem,
    QStyledItemDelegate,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.styles.live import SHARED, color_item
from anvil.styles.header_arrow_style import apply_header_arrow_style
from anvil.widgets.collapsible_bar import CollapsibleSectionBar
from anvil.widgets._mod_list.common import _SECTION_BAR_HEIGHT, _check_col_width
from anvil.widgets._mod_list.delegates import CheckboxDelegate
from anvil.widgets._mod_list import wardrobe_filter as WF
from anvil.widgets._mod_list import wardrobe_sort as WS

# Eigene Nummern: die Rollen der Mod-Liste (Trenner, Ordner …) liest auch der Schalter
FOLDER_ROLE = Qt.ItemDataRole.UserRole + 101
GROUP_ROLE = Qt.ItemDataRole.UserRole + 102
UPDATE_ROLE = Qt.ItemDataRole.UserRole + 103
COL_CHECK, COL_NAME, COL_VERSION, COL_BODIES, COL_FIT = (
    WS.COL_CHECK, WS.COL_NAME, WS.COL_VERSION, WS.COL_BODIES, WS.COL_FIT)
_CLOSED_KEY = "wardrobe/closed_groups"     # zugeklappte Fächer (über den Neustart)
_MOD_KEY = "mod:"                           # davor: zugeklappte Haupt-Mod (Zusätze)
_WIDTHS_KEY = "wardrobe/column_widths"     # von Hand gezogene Spaltenbreiten
_SORT_KEY = "wardrobe/sort"                 # [Spaltenname, absteigend] oder leer (aus)
_SAVED_COLS = (COL_NAME, COL_VERSION, COL_BODIES)   # „Passt“ füllt den Rest
_FIT_MIN = 160
_NAME_MIN = 150
_COL_MIN = 60


def _row_key(item):
    """Kleidung oder Fach einer Zeile -- überlebt das Neufüllen."""
    if item is None:
        return None
    ordner = item.data(0, FOLDER_ROLE)
    return ("mod", ordner) if ordner else ("fach", item.data(0, GROUP_ROLE))


def _rows(zeilen: list[dict]) -> int:
    """Zeilen samt Zusätzen."""
    return sum(1 + len(z.get("children") or []) for z in zeilen)


class _Tree(QTreeWidget):
    """Gewählte Kleider: kein Auswahl-Kästchen im Einrückrand links."""

    def drawBranches(self, painter, rect, index):
        hoehe = max(1, self.sizeHintForRow(0))
        zeile = (rect.top() + self.verticalOffset()) // hoehe
        pal = self.palette()
        anders = self.alternatingRowColors() and zeile % 2
        painter.fillRect(rect, pal.alternateBase() if anders else pal.base())
        if not index.model().hasChildren(index):
            return
        # Nur der Pfeil -- ohne Auswahl-Zustand
        S = QStyle.StateFlag
        opt = QStyleOptionViewItem()
        opt.initFrom(self)
        breite = self.indentation()
        opt.rect = QRect(rect.right() - breite + 1, rect.top(), breite, rect.height())
        opt.state = S.State_Enabled | S.State_Item | S.State_Children
        if self.isExpanded(index):
            opt.state |= S.State_Open
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_IndicatorBranch, opt, painter, self)


class _SwitchDelegate(CheckboxDelegate):
    """Schiebeschalter wie in der Mod-Liste -- nur in Zeilen, die man schalten
    kann. Gruppen-Köpfe (über alle Spalten) und Kleidung, die nicht im Profil
    liegt, zeichnen sich wie sonst."""

    @staticmethod
    def _switchable(index) -> bool:
        return index.data(Qt.ItemDataRole.CheckStateRole) is not None

    def paint(self, painter, option, index):
        if self._switchable(index):
            super().paint(painter, option, index)
        else:
            QStyledItemDelegate.paint(self, painter, option, index)

    def sizeHint(self, option, index):
        if self._switchable(index):
            return super().sizeHint(option, index)
        return QStyledItemDelegate.sizeHint(self, option, index)

    def editorEvent(self, event, model, option, index):
        if self._switchable(index):
            return super().editorEvent(event, model, option, index)
        return False


class WardrobePane(QWidget):
    """Leiste + Liste. Füllt das Hauptfenster über ``show_data``."""

    # Aufgeklappt bekommt der Schrank immer diesen Anteil unter der Suche
    open_share = 0.7

    show_all_toggled = Signal(bool)
    rescan_requested = Signal()
    context_requested = Signal(list, object)     # (Ordnernamen, globale Position)
    update_clicked = Signal(str)                 # Update-Symbol angeklickt (Ordnername)
    mod_toggled = Signal(str, bool)              # Haken: Mod in diesem Profil an/aus
    body_choice_requested = Signal()             # Knopf „Körper wählen …“
    unfitting_requested = Signal()               # Knopf „Unpassende aus“
    group_context_requested = Signal(str, list, object)  # Rechtsklick auf ein Fach (Name, Auswahl, Position)
    weave_new_requested = Signal(object)         # Knopf „Neu in WEAVE“ (globale Position fürs Menü)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.content = QWidget(self)
        self.bar = CollapsibleSectionBar(
            tr("wardrobe.title"), "wardrobe", self.content,
            container=self, default_collapsed=True,
            bar_height=_SECTION_BAR_HEIGHT, slide_left=True,
        )
        # eigene Farbe (Knopf-Farbe des Themes): nicht mit der Mod-Liste verwechseln
        self.bar.setProperty("wardrobe", True)
        self.bar.set_count(0)
        layout.addWidget(self.bar)
        layout.addWidget(self.content, 1)

        inhalt = QVBoxLayout(self.content)
        inhalt.setContentsMargins(4, 4, 4, 0)
        inhalt.setSpacing(4)
        # Die Knöpfe stehen flach rechts in der Leiste -- spart eine Zeile
        self.choose_body = QPushButton(tr("body_choice.button"))
        self.choose_body.setToolTip(tr("body_choice.button_tip"))
        self.choose_body.clicked.connect(lambda _checked=False: self.body_choice_requested.emit())
        self.show_all = QCheckBox(tr("wardrobe.show_all"))
        self.show_all.toggled.connect(self.show_all_toggled)
        self.rescan = QPushButton(tr("wardrobe.rescan"))
        self.rescan.setToolTip(tr("wardrobe.rescan_tip"))
        self.rescan.clicked.connect(lambda _checked=False: self.rescan_requested.emit())
        self.unfitting = QPushButton()
        self.unfitting.setToolTip(tr("wardrobe.unfitting_tip"))
        self.unfitting.setVisible(False)
        self.unfitting.clicked.connect(lambda _checked=False: self.unfitting_requested.emit())
        # Filter „Nur gewisse Mods zeigen“ -- leuchtet, solange er etwas ausblendet
        self._filter = WF.load()
        self._last: tuple = ([], "", "")
        self._search = None        # Suche filtert den Schrank: mod_search.Query, sonst None
        self._search_text = ""     # leer: nur Kleidung mit Update
        self.filter_btn = QPushButton(tr("wardrobe.filter"))
        self.filter_btn.setToolTip(tr("wardrobe.filter_tip"))
        self.filter_btn.setCheckable(True)
        self.filter_btn.clicked.connect(lambda _checked=False: self._open_filter())
        # Neue Kleidung trägt in WEAVE den Tag „Neu“ -- Menü: entfernen, Dauer
        self.weave_new = QPushButton()
        self.weave_new.clicked.connect(lambda _checked=False: self.weave_new_requested.emit(
            self.weave_new.mapToGlobal(self.weave_new.rect().bottomLeft())))
        for knopf in (self.weave_new, self.unfitting, self.choose_body, self.show_all,
                      self.filter_btn, self.rescan):
            if isinstance(knopf, QPushButton):
                knopf.setFlat(True)
            knopf.setObjectName("sectionBarTool")
            self.bar.add_tool(knopf)
        self.bar.set_tool_allowed(self.unfitting, False)  # erst bei Unpassenden
        self.bar.set_tool_allowed(self.weave_new, False)  # erst mit neuer Kleidung
        self.hint = QLabel(self.content)
        self.hint.setWordWrap(True)
        self.hint.setVisible(False)
        inhalt.addWidget(self.hint)
        self._filling = False

        self.tree = _Tree(self.content)
        self.tree.setHeaderLabels([
            "",  # Schaltspalte wie in der Mod-Liste
            tr("label.name"), tr("label.header_version"),
            tr("wardrobe.column_bodies"), tr("wardrobe.column_fit")])
        self._switch = _SwitchDelegate(self.tree, show_grip=False)
        self.tree.setItemDelegateForColumn(COL_CHECK, self._switch)
        self._where = WF.WhereDelegate(self.tree)
        self.tree.setItemDelegateForColumn(COL_FIT, self._where)
        self.tree.setRootIsDecorated(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_context)
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.itemExpanded.connect(lambda it: self._remember_open(it, True))
        self.tree.itemCollapsed.connect(lambda it: self._remember_open(it, False))
        self._closed = set(QSettings().value(_CLOSED_KEY, [], type=list) or [])
        kopf = self.tree.header()
        # Jede Spalte lässt sich ziehen, auch „Name“; den Rest füllt „Passt“
        kopf.setStretchLastSection(True)
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        kopf.setSectionResizeMode(COL_CHECK, QHeaderView.ResizeMode.Fixed)
        # In dieser Spalte liegen auch der Pfeil der Gruppe und die Einrückung
        # Tiefste Ebene: Fach › Unterfach › Haupt-Mod › Zusatz
        self.tree.setColumnWidth(COL_CHECK, _check_col_width(with_grip=False)
                                 + 3 * self.tree.indentation())
        self.tree.setColumnWidth(COL_VERSION, 110)
        self.tree.setColumnWidth(COL_BODIES, 220)
        self.tree.setColumnWidth(COL_FIT, 160)
        self._setting_widths = False
        self._name_wanted: int | None = None
        self._wanted: dict[int, int] = {COL_VERSION: 110, COL_BODIES: 220}
        self._dragged: set[int] = set()
        self._restore_widths()
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self._save_widths)
        kopf.sectionResized.connect(self._on_column_resized)
        # Klick auf den Spaltenkopf: A–Z, Z–A, aus -- nur innerhalb der Fächer
        self._sort = WS.load(QSettings().value(_SORT_KEY, []))
        kopf.setSectionsClickable(True)
        kopf.sectionClicked.connect(self._on_header_clicked)
        kopf.sectionDoubleClicked.connect(self._on_header_double_clicked)
        self._last_click = (None, 0.0)       # (Spalte, Zeit) des letzten gezählten Klicks
        apply_header_arrow_style((kopf,))
        self._show_sort()
        self.tree.installEventFilter(self)
        self.tree.viewport().installEventFilter(self)
        inhalt.addWidget(self.tree, 1)

        self.setMinimumHeight(_SECTION_BAR_HEIGHT)
        self.setVisible(False)

    # ── Spaltenbreiten ───────────────────────────────────────────────
    # Gemerkt wird, wie breit man die Spalten gezogen hat. Angezeigt werden sie
    # nie breiter als der freie Platz -- sonst rutschen Spalten aus dem Bild
    # (es gibt keinen waagrechten Rollbalken). Zuerst gibt Name nach, dann
    # Markierungen, dann Version. Nie gezogen: Name füllt die freie Breite.

    def _restore_widths(self) -> None:
        werte = QSettings().value(_WIDTHS_KEY, [], type=list) or []
        try:
            breiten = [int(w) for w in werte]
        except (TypeError, ValueError):
            return
        if len(breiten) != len(_SAVED_COLS) or min(breiten) < 0 or min(breiten[1:]) <= 0:
            return
        name, version, koerper = breiten
        self._name_wanted = name or None      # 0: nie gezogen
        self._wanted = {COL_VERSION: version, COL_BODIES: koerper}
        self._set_widths(dict(self._wanted))

    def _set_widths(self, breiten: dict[int, int]) -> None:
        self._setting_widths = True
        try:
            for spalte, breite in breiten.items():
                if self.tree.columnWidth(spalte) != breite:
                    self.tree.setColumnWidth(spalte, breite)
        finally:
            self._setting_widths = False

    def _fitted_widths(self) -> dict[int, int] | None:
        """Breiten von Name, Version, Markierungen für den freien Platz;
        None, solange die Liste nicht zu sehen ist."""
        breite = self.tree.viewport().width()
        if not self.tree.isVisible() or breite < 300:
            return None
        platz = breite - self.tree.columnWidth(COL_CHECK) - _FIT_MIN
        version = self._wanted.get(COL_VERSION, self.tree.columnWidth(COL_VERSION))
        koerper = self._wanted.get(COL_BODIES, self.tree.columnWidth(COL_BODIES))
        frei = max(platz - version - koerper, _NAME_MIN)
        name = frei if self._name_wanted is None else min(self._name_wanted, frei)
        zuviel = name + version + koerper - platz
        if zuviel > 0:
            weg = min(zuviel, max(0, koerper - _COL_MIN))
            koerper -= weg
            version -= min(zuviel - weg, max(0, version - _COL_MIN))
        return {COL_NAME: name, COL_VERSION: version, COL_BODIES: koerper}

    def _apply_widths(self) -> None:
        breiten = self._fitted_widths()
        if breiten is not None:
            self._set_widths(breiten)

    def _on_column_resized(self, spalte: int, _alt: int, neu: int) -> None:
        if self._setting_widths or spalte not in _SAVED_COLS:
            return
        if spalte == COL_NAME:
            self._name_wanted = neu
        else:
            self._wanted[spalte] = neu
        self._dragged.add(spalte)
        self._save_timer.start()   # erst nach dem Ziehen kürzen und merken

    def _save_widths(self) -> None:
        if QApplication.mouseButtons() & Qt.MouseButton.LeftButton:
            self._save_timer.start()   # zieht noch
            return
        gezogen, self._dragged = self._dragged, set()
        breiten = self._fitted_widths()
        if breiten is not None:
            # Die gerade zu breit gezogene Spalte so merken, wie sie ins Bild
            # passt; die anderen behalten ihren Wunsch für ein breiteres Fenster
            for spalte in gezogen:
                if spalte == COL_NAME:
                    self._name_wanted = breiten[COL_NAME]
                else:
                    self._wanted[spalte] = breiten[spalte]
            self._set_widths(self._fitted_widths())
        QSettings().setValue(_WIDTHS_KEY, [
            self._name_wanted or 0,
            self._wanted.get(COL_VERSION, self.tree.columnWidth(COL_VERSION)),
            self._wanted.get(COL_BODIES, self.tree.columnWidth(COL_BODIES))])

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        # Die Breite steht erst im Viewport fest, nicht schon beim Resize der Liste
        if (obj is self.tree.viewport() and event.type() == QEvent.Type.Resize
                or obj is self.tree and event.type() == QEvent.Type.Show):
            self._apply_widths()
        return super().eventFilter(obj, event)

    # ── Füllen ───────────────────────────────────────────────────────

    def min_visible(self, base: int) -> int:
        """Ab dieser Höhe ist unter der Leiste noch eine Mod zu sehen."""
        return base + 4

    def show_data(self, groups: list[tuple], status: str = "", hint: str = "") -> None:
        """*groups*: (Fach, Zeilen) oder (Fach, Zeilen, Unterfächer) -- Unterfächer
        wieder als (Fach, Zeilen, []). Zeilen: {"folder", "name", "version",
        "update": Tooltip oder "", "check": an/aus oder None (kein Haken),
        "here": liegt im Profil, "bodies", "fit": True/False/None, "fit_text",
        "shared": liegt in mehreren Profilen, "children": Zusätze (Zeilen),
        "where": [(Profil, an?)] nur in Default, für den Filter "core",
        "body_tags", "author"}."""
        self._last = (groups, status, hint)
        aktiv = WF.count(self._filter)
        if aktiv:
            groups = WF.apply(groups, self._filter)
        self.filter_btn.setText(tr("wardrobe.filter_count", count=aktiv) if aktiv
                                else tr("wardrobe.filter"))
        self.filter_btn.setChecked(bool(aktiv))
        if aktiv and not groups and self._last[0]:
            # Es gibt Kleidung, nur nicht mit diesem Filter
            hint = tr("wardrobe.filter_none")
        if self._search is not None:
            vorher = bool(groups)
            groups = WF.search(groups, self._search, only_updates=not self._search_text)
            if self._search_text:
                hint = tr("search.list_hint", text=self._search_text) if groups \
                    else tr("search.no_hits")
            elif groups:
                hint = tr("wardrobe.only_updates")
            elif vorher:
                hint = tr("wardrobe.no_updates")
        groups = WS.sort_groups(groups, self._sort)
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))
        # Bei der Suche alles offen -- Treffer in zugeklappten Fächern sähe man sonst nicht
        zu = set() if self._search is not None else self._closed
        self._filling = True
        self.tree.clear()
        self.apply_theme_metrics()
        anzahl = 0
        for eintrag in groups:
            trenner, zeilen = eintrag[0], eintrag[1]
            kinder = eintrag[2] if len(eintrag) > 2 else []
            kopf = self._group_item(trenner, _rows(zeilen) + sum(_rows(k[1]) for k in kinder))
            self.tree.addTopLevelItem(kopf)
            kopf.setFirstColumnSpanned(True)
            for kind_name, kind_zeilen, _x in kinder:
                unter = self._group_item(kind_name, _rows(kind_zeilen))
                kopf.addChild(unter)
                unter.setFirstColumnSpanned(True)
                for z in kind_zeilen:
                    anzahl += self._add_mod(unter, z)
                unter.setExpanded(kind_name not in zu)
            for z in zeilen:
                anzahl += self._add_mod(kopf, z)
            kopf.setExpanded(trenner not in zu)
        self._filling = False
        self.bar.set_count(anzahl)
        self.bar.set_status(status)

    @staticmethod
    def _group_item(name: str, count: int) -> QTreeWidgetItem:
        kopf = QTreeWidgetItem([f"{name} ({count})", "", "", "", ""])
        kopf.setData(0, GROUP_ROLE, name)
        schrift = kopf.font(0)
        schrift.setBold(True)
        kopf.setFont(0, schrift)
        kopf.setFlags(Qt.ItemFlag.ItemIsEnabled)
        return kopf

    def _add_mod(self, parent: QTreeWidgetItem, z: dict) -> int:
        """Zeile unter *parent*, ihre Zusätze darunter. Anzahl der Zeilen."""
        item = self._mod_item(z)
        parent.addChild(item)
        kinder = z.get("children") or []
        for k in kinder:
            item.addChild(self._mod_item(k))
        if kinder:
            item.setExpanded(self._search is not None
                             or _MOD_KEY + z["folder"] not in self._closed)
        return 1 + len(kinder)

    def _mod_item(self, z: dict) -> QTreeWidgetItem:
        from anvil.models.mod_list_model import _update_icon
        item = QTreeWidgetItem(["", z["name"], z.get("version", ""), z["bodies"], z["fit_text"]])
        item.setData(0, FOLDER_ROLE, z["folder"])
        item.setToolTip(COL_NAME, z["folder"])
        item.setToolTip(COL_BODIES, z.get("bodies_tip", ""))
        if z.get("where"):
            # Default: je Profil ● an / ○ aus, in den Farben des Themes
            item.setData(COL_FIT, WF.WHERE_ROLE, list(z["where"]))
            item.setToolTip(COL_FIT, WF.where_tip(z["where"]))
        if z.get("update"):
            # Wie in der Mod-Liste: Symbol in der Versionsspalte, Klick holt das Update
            item.setIcon(COL_VERSION, _update_icon())
            item.setToolTip(COL_VERSION, z["update"])
            item.setData(0, UPDATE_ROLE, True)
        if z.get("check") is None:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        else:
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(COL_CHECK, Qt.CheckState.Checked if z["check"]
                               else Qt.CheckState.Unchecked)
        if z["fit"] is False:
            for spalte in range(COL_NAME, COL_FIT + 1):
                color_item(item, "bad", "#e05555", spalte)
        elif not z.get("here", True):
            # Liegt nicht in diesem Profil („Alle zeigen“)
            for spalte in range(COL_NAME, COL_FIT + 1):
                color_item(item, "txt3", "#9e9e9e", spalte)
        else:
            color_item(item, *(("ok", "#4caf50") if z["fit"] is True else ("txt3", "#9e9e9e")), COL_FIT)
            if z.get("shared"):
                # Weitergeleitet in mehrere Profile: Farbe der geteilten Mods
                color_item(item, SHARED, "#5b8def", COL_NAME)
        return item

    def select(self, folder: str, group: str = "") -> bool:
        """Kleid (oder ohne *folder* das Fach *group*) zeigen und wählen (Suche).

        Sucht in allen Ebenen, also auch in Unterfächern."""
        ziel = None
        it = QTreeWidgetItemIterator(self.tree)
        while it.value() is not None:
            item = it.value()
            if (item.data(0, FOLDER_ROLE) == folder) if folder \
                    else (item.data(0, GROUP_ROLE) == group):
                ziel = item
                break
            it += 1
        if ziel is None:
            if WF.count(self._filter) and WF.contains(self._last[0], folder, group):
                # Nur vom Filter versteckt: die Suche will genau das sehen
                self._set_filter(WF.empty())
                return self.select(folder, group)
            return False
        self.bar.expand()
        eltern = ziel.parent()
        while eltern is not None:
            eltern.setExpanded(True)
            eltern = eltern.parent()
        if not folder:
            ziel.setExpanded(True)
        self.tree.setCurrentItem(ziel)
        self.tree.scrollToItem(ziel)
        self.tree.setFocus()
        return True

    def _remember_open(self, item, offen: bool) -> None:
        name = item.data(0, GROUP_ROLE)
        if name is None and item.data(0, FOLDER_ROLE):
            name = _MOD_KEY + item.data(0, FOLDER_ROLE)
        if self._filling or name is None:
            return
        if offen:
            self._closed.discard(name)
        else:
            self._closed.add(name)
        QSettings().setValue(_CLOSED_KEY, sorted(self._closed))

    def rename_mod_state(self, old: str, new: str) -> None:
        """Eine Mod heißt jetzt anders: ihre zugeklappten Zusätze bleiben zu."""
        self.rename_state(_MOD_KEY + old, _MOD_KEY + new)

    def rename_state(self, old: str, new: str) -> None:
        """Ein Fach heißt jetzt anders: zugeklappt bleibt zugeklappt, der
        Filter zieht mit."""
        if WF.rename_group(self._filter, old, new):
            WF.save(self._filter)
        if old in self._closed:
            self._closed.discard(old)
            self._closed.add(new)
            QSettings().setValue(_CLOSED_KEY, sorted(self._closed))

    def _open_filter(self) -> None:
        # Der Klick hat den Knopf schon umgeschaltet -- er zeigt aber den Filter
        self.filter_btn.setChecked(WF.count(self._filter) > 0)
        menu = WF.build_menu(self, self._filter, WF.options(self._last[0]),
                             lambda: self._set_filter(self._filter))
        menu.exec(self.filter_btn.mapToGlobal(self.filter_btn.rect().bottomLeft()))
        menu.deleteLater()
        self.filter_btn.setChecked(WF.count(self._filter) > 0)

    def _set_filter(self, f: dict) -> None:
        """Filter merken und die Liste neu zeigen."""
        self._filter = f
        WF.save(f)
        self._refill()

    def apply_theme_metrics(self) -> None:
        """Farben der Profil-Punkte („Default“) an das aktive Design anpassen."""
        self._where.colors = {rolle: QColor(theme_color(rolle, ersatz)) for rolle, ersatz in
                              (("ok", "#4caf50"), ("txt3", "#9e9e9e"), ("txt", "#e0e0e0"))}

    def _refill(self) -> None:
        """Mit den letzten Daten neu zeigen. Der Status kann inzwischen direkt
        an der Leiste stehen („Prüfe …“)."""
        self.show_data(self._last[0], self.bar.status(), self._last[2])

    def set_search(self, query, text: str = "") -> None:
        """Suche an (*query*: ``mod_search.Query``) oder aus (None). Mit *text*
        zählt alle Kleidung, ohne nur die mit Update („Mit Update“)."""
        if (query, text) != (self._search, self._search_text):
            self._search, self._search_text = query, text
            gewaehlt = self.tree.currentItem()
            gewaehlt = gewaehlt.data(0, FOLDER_ROLE) if gewaehlt is not None else None
            self._refill()
            item = self._items().get(gewaehlt) if gewaehlt else None
            if item is not None:
                with QSignalBlocker(self.tree):     # die Seitenleiste soll nicht springen
                    self.tree.setCurrentItem(item)

    def _items(self) -> dict:
        items = {}
        it = QTreeWidgetItemIterator(self.tree)
        while it.value() is not None:
            items[it.value().data(0, FOLDER_ROLE)] = it.value()
            it += 1
        return items

    def shown(self) -> set[str]:
        """Kleidung, die gerade im Baum steht (Filter und Suche eingerechnet)."""
        return set(self._items()) - {None}

    def set_busy(self, busy: bool) -> None:
        self.rescan.setEnabled(not busy)

    def set_unfitting(self, count: int) -> None:
        """Knopf „Unpassende aus (N)“ -- nur, wenn etwas an ist, das nicht passt."""
        self.unfitting.setText(tr("wardrobe.unfitting_button", count=count))
        # Ohne Stummel (Einstellung aus) wie früher auch zugeklappt sichtbar
        self.bar.set_tool_allowed(self.unfitting, count > 0, when_collapsed=True)

    def set_weave_new(self, count: int, tip: str) -> None:
        """Knopf „Neu in WEAVE (N)“ -- nur, solange Kleidung markiert ist."""
        self.weave_new.setText(tr("weave_new.button", count=count))
        self.weave_new.setToolTip(tip)
        self.bar.set_tool_allowed(self.weave_new, count > 0, when_collapsed=True)

    # ── Sortieren ────────────────────────────────────────────────────

    def _show_sort(self) -> None:
        kopf = self.tree.header()
        if self._sort is None:
            kopf.setSortIndicatorShown(False)
            kopf.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        else:
            kopf.setSortIndicator(self._sort[0], Qt.SortOrder.DescendingOrder if self._sort[1]
                                  else Qt.SortOrder.AscendingOrder)
            kopf.setSortIndicatorShown(True)

    def _on_header_double_clicked(self, col: int) -> None:
        # Schnell geklickt kommt der zweite Klick als Doppelklick -- er zählt nur,
        # wenn der erste an derselben Spalte gezählt hat (nicht am Spaltenrand)
        spalte, zeit = self._last_click
        if spalte == col and time.monotonic() - zeit <= QApplication.doubleClickInterval() / 1000:
            self._on_header_clicked(col)

    def _on_header_clicked(self, col: int) -> None:
        self._last_click = (col, time.monotonic())
        neu = WS.next_state(self._sort, col)
        if neu == self._sort:
            self._show_sort()          # Schalter-Spalte: Qt hat den Pfeil schon versetzt
            return
        self._sort = neu
        QSettings().setValue(_SORT_KEY, WS.dump(neu))
        self._show_sort()
        # Auswahl und Stelle bleiben -- neu gefüllt wird die ganze Liste
        aktuell = _row_key(self.tree.currentItem())
        gewaehlt = {i.data(0, FOLDER_ROLE) for i in self.tree.selectedItems()} - {None}
        rollen = self.tree.verticalScrollBar().value()
        self._refill()
        ziel = None
        it = QTreeWidgetItemIterator(self.tree)
        while it.value() is not None:
            item = it.value()
            if aktuell is not None and _row_key(item) == aktuell:
                ziel = item
            if item.data(0, FOLDER_ROLE) in gewaehlt:
                item.setSelected(True)
            it += 1
        self.tree.doItemsLayout()
        self.tree.verticalScrollBar().setValue(rollen)
        if ziel is not None:
            auto = self.tree.hasAutoScroll()
            self.tree.setAutoScroll(False)
            self.tree.setCurrentItem(ziel, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
            self.tree.setAutoScroll(auto)
            eltern = ziel.parent()
            while eltern is not None and eltern.isExpanded():
                eltern = eltern.parent()
            if eltern is None:
                # Rollt nur, wenn sie aus dem Bild gerutscht ist; zugeklappt bleibt zu
                self.tree.scrollToItem(ziel)

    # ── Ereignisse ───────────────────────────────────────────────────

    def _on_item_clicked(self, item, column: int) -> None:
        if column == COL_VERSION and item.data(0, UPDATE_ROLE):
            self.update_clicked.emit(item.data(0, FOLDER_ROLE))

    def _on_item_changed(self, item, column: int) -> None:
        if self._filling or column != COL_CHECK or not item.data(0, FOLDER_ROLE):
            return
        if item.data(COL_CHECK, Qt.ItemDataRole.CheckStateRole) is None:
            return
        an = item.checkState(COL_CHECK) == Qt.CheckState.Checked
        # Für den nächsten Neuaufbau ohne neue Daten (Filter, Suche)
        zeile = WF.find_row(self._last[0], item.data(0, FOLDER_ROLE))
        if zeile is not None and zeile.get("check") is not None:
            zeile["check"] = an
        self.mod_toggled.emit(item.data(0, FOLDER_ROLE), an)

    def _on_context(self, pos) -> None:
        ordner = []
        for item in self.tree.selectedItems():
            f = item.data(0, FOLDER_ROLE)
            if f:
                ordner.append(f)
        unter = self.tree.itemAt(pos)
        if unter is not None and unter.data(0, GROUP_ROLE) is not None:
            self.group_context_requested.emit(unter.data(0, GROUP_ROLE), ordner,
                                              self.tree.viewport().mapToGlobal(pos))
            return
        if unter is not None and unter.data(0, FOLDER_ROLE) and unter.data(0, FOLDER_ROLE) not in ordner:
            ordner = [unter.data(0, FOLDER_ROLE)]
        self.context_requested.emit(ordner, self.tree.viewport().mapToGlobal(pos))
