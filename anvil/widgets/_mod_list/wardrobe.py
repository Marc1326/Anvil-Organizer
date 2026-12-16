"""Mod-Liste: Bereich „Kleiderschrank“ (Kleidung passend zum Körper der Profile)."""

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHeaderView,
    QLabel,
    QPushButton,
    QStyledItemDelegate,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from anvil.core.translator import tr
from anvil.styles.dark_theme import theme_color
from anvil.widgets.collapsible_bar import CollapsibleSectionBar
from anvil.widgets._mod_list.common import _SECTION_BAR_HEIGHT, _check_col_width
from anvil.widgets._mod_list.delegates import CheckboxDelegate
from anvil.widgets._mod_list import wardrobe_filter as WF

# Eigene Nummern: die Rollen der Mod-Liste (Trenner, Ordner …) liest auch der Schalter
FOLDER_ROLE = Qt.ItemDataRole.UserRole + 101
GROUP_ROLE = Qt.ItemDataRole.UserRole + 102
UPDATE_ROLE = Qt.ItemDataRole.UserRole + 103
COL_CHECK, COL_NAME, COL_VERSION, COL_BODIES, COL_FIT = range(5)
_CLOSED_KEY = "wardrobe/closed_groups"     # zugeklappte Fächer (über den Neustart)
_MOD_KEY = "mod:"                           # davor: zugeklappte Haupt-Mod (Zusätze)


def _rows(zeilen: list[dict]) -> int:
    """Zeilen samt Zusätzen."""
    return sum(1 + len(z.get("children") or []) for z in zeilen)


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

    show_all_toggled = Signal(bool)
    rescan_requested = Signal()
    context_requested = Signal(list, object)     # (Ordnernamen, globale Position)
    update_clicked = Signal(str)                 # Update-Symbol angeklickt (Ordnername)
    mod_toggled = Signal(str, bool)              # Haken: Mod in diesem Profil an/aus
    body_choice_requested = Signal()             # Knopf „Körper wählen …“
    unfitting_requested = Signal()               # Knopf „Unpassende aus“
    group_context_requested = Signal(str, list, object)  # Rechtsklick auf ein Fach (Name, Auswahl, Position)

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
        self.filter_btn = QPushButton(tr("wardrobe.filter"))
        self.filter_btn.setToolTip(tr("wardrobe.filter_tip"))
        self.filter_btn.setCheckable(True)
        self.filter_btn.clicked.connect(lambda _checked=False: self._open_filter())
        for knopf in (self.unfitting, self.choose_body, self.show_all, self.filter_btn,
                      self.rescan):
            if isinstance(knopf, QPushButton):
                knopf.setFlat(True)
            knopf.setObjectName("sectionBarTool")
            self.bar.add_tool(knopf)
        self.bar.set_tool_allowed(self.unfitting, False)  # erst bei Unpassenden
        self.hint = QLabel(self.content)
        self.hint.setWordWrap(True)
        self.hint.setVisible(False)
        inhalt.addWidget(self.hint)
        self._filling = False

        self.tree = QTreeWidget(self.content)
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
        kopf.setStretchLastSection(False)
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        kopf.setSectionResizeMode(COL_CHECK, QHeaderView.ResizeMode.Fixed)
        kopf.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        # In dieser Spalte liegen auch der Pfeil der Gruppe und die Einrückung
        # Tiefste Ebene: Fach › Unterfach › Haupt-Mod › Zusatz
        self.tree.setColumnWidth(COL_CHECK, _check_col_width(with_grip=False)
                                 + 3 * self.tree.indentation())
        self.tree.setColumnWidth(COL_VERSION, 110)
        self.tree.setColumnWidth(COL_BODIES, 220)
        self.tree.setColumnWidth(COL_FIT, 160)
        inhalt.addWidget(self.tree, 1)

        self.setMinimumHeight(_SECTION_BAR_HEIGHT)
        self.setVisible(False)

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
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))
        zu = self._closed
        from anvil.models.mod_list_model import _shared_color
        self._filling = True
        self.tree.clear()
        self._brushes = {
            "gut": QBrush(QColor(theme_color("ok", "#4caf50"))),
            "schlecht": QBrush(QColor(theme_color("bad", "#e05555"))),
            "leise": QBrush(QColor(theme_color("txt3", "#9e9e9e"))),
            "geteilt": QBrush(QColor(_shared_color())),
        }
        self._where.colors = {"ok": self._brushes["gut"].color(),
                              "txt3": self._brushes["leise"].color(),
                              "txt": QColor(theme_color("txt", "#e0e0e0"))}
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
            item.setExpanded(_MOD_KEY + z["folder"] not in self._closed)
        return 1 + len(kinder)

    def _mod_item(self, z: dict) -> QTreeWidgetItem:
        from anvil.models.mod_list_model import _update_icon
        b = self._brushes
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
                item.setForeground(spalte, b["schlecht"])
        elif not z.get("here", True):
            # Liegt nicht in diesem Profil („Alle zeigen“)
            for spalte in range(COL_NAME, COL_FIT + 1):
                item.setForeground(spalte, b["leise"])
        else:
            item.setForeground(COL_FIT, b["gut"] if z["fit"] is True else b["leise"])
            if z.get("shared"):
                # Weitergeleitet in mehrere Profile: Farbe der geteilten Mods
                item.setForeground(COL_NAME, b["geteilt"])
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

    def _refill(self) -> None:
        """Mit den letzten Daten neu zeigen. Der Status kann inzwischen direkt
        an der Leiste stehen („Prüfe …“)."""
        self.show_data(self._last[0], self.bar.status(), self._last[2])

    def set_busy(self, busy: bool) -> None:
        self.rescan.setEnabled(not busy)

    def set_unfitting(self, count: int) -> None:
        """Knopf „Unpassende aus (N)“ -- nur, wenn etwas an ist, das nicht passt."""
        self.unfitting.setText(tr("wardrobe.unfitting_button", count=count))
        # Ohne Stummel (Einstellung aus) wie früher auch zugeklappt sichtbar
        self.bar.set_tool_allowed(self.unfitting, count > 0, when_collapsed=True)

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
