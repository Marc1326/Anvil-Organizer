"""Mod-Fenster: Konflikte, nach der anderen Mod gruppiert."""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup, QHBoxLayout, QHeaderView, QLabel, QPushButton, QSizePolicy, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from anvil.core.translator import tr
from anvil.dialogs._mod_detail_dialog.conflicts import archive_hint, collect_conflicts
from anvil.dialogs._mod_detail_dialog.head import set_tone
from anvil.styles.dark_theme import theme_color


@dataclass
class ModConflicts:
    """Konflikte einer Mod; wanted = Mods, bei denen das so sein soll (ihre Übersetzungen)."""

    mod_name: str
    wins: list = field(default_factory=list)
    losses: list = field(default_factory=list)
    archives: list = field(default_factory=list)
    ignored: int = 0
    wanted: frozenset = frozenset()
    available: bool = False

    @classmethod
    def of(cls, mod_name, all_mods, game_plugin, mod_index, archive_hashes, wanted=()):
        if not all_mods or not mod_name:
            return cls(mod_name)
        return cls(mod_name, *collect_conflicts(mod_name, all_mods, game_plugin, mod_index, archive_hashes),
                   wanted=frozenset(wanted), available=True)

    @property
    def total(self) -> int:
        return len(self.wins) + len(self.losses) + len(self.archives)

    def other_of(self, archive: dict) -> str:
        return archive["mod_b"] if archive["mod_a"] == self.mod_name else archive["mod_a"]

    @property
    def unwanted(self) -> int:
        return (sum(1 for w in self.wins if not self.wanted.issuperset(w["mods"]))
                + sum(1 for v in self.losses if v["winner"] not in self.wanted)
                + sum(1 for a in self.archives if self.other_of(a) not in self.wanted))


class _CountCard(QPushButton):
    def __init__(self, count: int, tone: str, title: str, text: str):
        super().__init__()
        self.setObjectName("modWinCount")
        self.setAccessibleName(f"{title}: {count}")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 12, 18, 12)
        lay.setSpacing(14)
        zahl = QLabel(str(count))
        zahl.setObjectName("modWinNumber")
        set_tone(zahl, tone if count else "empty")
        texte = QVBoxLayout()
        texte.setSpacing(2)
        oben, unten = QLabel(title), QLabel(text)
        oben.setObjectName("modWinStrong")
        unten.setObjectName("modWinDim")
        texte.addWidget(oben)
        texte.addWidget(unten)
        lay.addWidget(zahl)
        lay.addLayout(texte, 1)
        for w in (zahl, oben, unten):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def sizeHint(self):
        return self.layout().sizeHint()

    minimumSizeHint = sizeHint


class ConflictsPage(QWidget):
    def __init__(self, conflicts: ModConflicts, game_plugin, parent=None):
        super().__init__(parent)
        self._c = conflicts
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        if not conflicts.total:
            text = tr("mod_detail.no_conflicts" if conflicts.available else "mod_detail.conflict_detection_unavailable")
            leer = QLabel(text)
            leer.setObjectName("modWinState")
            leer.setAlignment(Qt.AlignmentFlag.AlignCenter)
            set_tone(leer, "ok" if conflicts.available else "")
            lay.addWidget(leer, 1)
            self._ignored(lay)
            return
        reihe = QHBoxLayout()
        reihe.setSpacing(14)
        self._gruppe = QButtonGroup(self)
        self.cards: dict[str, _CountCard] = {}
        for key, anzahl, ton in (("wins", len(conflicts.wins), "ok"), ("losses", len(conflicts.losses), "warn"),
                                 ("archives", len(conflicts.archives), "on")):
            karte = _CountCard(anzahl, ton, tr(f"mod_window.card_{key}"), tr(f"mod_window.card_{key}_text"))
            karte.toggled.connect(lambda an, k=key: self._show(k) if an else None)
            self._gruppe.addButton(karte)
            self.cards[key] = karte
            reihe.addWidget(karte, 1)
        lay.addLayout(reihe)
        self.tree = QTreeWidget()
        self.tree.setObjectName("modWinTree")
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        lay.addWidget(self.tree, 1)
        self.hint = QLabel(archive_hint(game_plugin))
        self.hint.setObjectName("modWinDim")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self._ignored(lay)
        self.cards["losses" if conflicts.losses else "wins" if conflicts.wins else "archives"].setChecked(True)

    def _ignored(self, lay) -> None:
        if self._c.ignored:
            info = QLabel(tr("mod_detail.ignored_matches", count=self._c.ignored))
            info.setObjectName("modWinDim")
            lay.addWidget(info)

    def _show(self, key: str) -> None:
        self.tree.clear()
        self.hint.setVisible(key == "archives")
        c = self._c
        gruppen: dict[str, list[QTreeWidgetItem]] = {}
        if key == "archives":
            self.tree.setHeaderLabels([tr("mod_detail.col_archive_own"), tr("mod_detail.col_archive_other"),
                                       tr("mod_detail.col_archive_count")])
            for e in c.archives:
                eigen, fremd = ("a", "b") if e["mod_a"] == c.mod_name else ("b", "a")
                zeile = QTreeWidgetItem([e["archive_" + eigen].rsplit("/", 1)[-1],
                                         e["archive_" + fremd].rsplit("/", 1)[-1], str(e["count"])])
                zeile.setForeground(0, QColor(theme_color("ok" if e["winner"] == c.mod_name else "warn")))
                gruppen.setdefault(c.other_of(e), []).append(zeile)
        else:
            self.tree.setHeaderLabels([tr("label.file")])
            for e in c.wins if key == "wins" else c.losses:
                for mod in e["mods"] if key == "wins" else [e["winner"]]:
                    gruppen.setdefault(mod, []).append(QTreeWidgetItem([e["file"]]))
        spalten = self.tree.headerItem().columnCount() if key == "archives" else 1
        self.tree.setColumnCount(spalten)
        for mod in sorted(gruppen, key=lambda m: (m in c.wanted, m.lower())):
            zeilen = sorted(gruppen[mod], key=lambda z: z.text(0).lower())
            text = f"{mod}  ({len(zeilen)})"
            if mod in c.wanted:
                text += "   ✔ " + tr("mod_window.wanted_translation")
            kopf = QTreeWidgetItem([text])
            schrift = kopf.font(0)
            schrift.setBold(True)
            kopf.setFont(0, schrift)
            kopf.setForeground(0, QColor(theme_color("ok" if mod in c.wanted or key == "wins" else "warn")))
            for z in zeilen:
                z.setToolTip(0, z.text(0))
            kopf.addChildren(zeilen)
            self.tree.addTopLevelItem(kopf)
            kopf.setFirstColumnSpanned(True)
            kopf.setExpanded(True)
        header = self.tree.header()
        header.setStretchLastSection(spalten == 1)
        if spalten > 1:
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
