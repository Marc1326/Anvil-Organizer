"""Mod-Detail-Dialog: Reiter Konflikte."""

from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from anvil.core.conflict_scanner import ConflictScanner
from anvil.core.translator import tr

from anvil.dialogs._mod_detail_dialog.common import _dim_info_style


def collect_conflicts(mod_name, all_mods, game_plugin, mod_index=None, archive_hashes=None):
    """Konflikte dieser Mod: (gewonnen, verloren, in Archiven, Anzahl übersprungen)."""
    # ConflictScanner ausführen
    scanner = ConflictScanner()
    result = scanner.scan_conflicts(
        all_mods, game_plugin,
        mod_index=mod_index, archive_hashes=archive_hashes,
    )

    # Konflikte in gepackten Archiven: hier gibt es keine Dateinamen,
    # nur die Anzahl gemeinsamer Spieldateien -- aus einer Pruefsumme
    # laesst sich der Pfad nicht zurueckrechnen.
    archiv_treffer = [
        e for e in result.get("archive_conflicts", [])
        if mod_name in (e["mod_a"], e["mod_b"])
    ]

    # Konflikte filtern die DIESE Mod betreffen
    wins = []   # Dateien die diese Mod gewinnt
    losses = []  # Dateien die diese Mod verliert
    for conflict in result["conflicts"]:
        if mod_name not in conflict["mods"]:
            continue
        if conflict["winner"] == mod_name:
            # Diese Mod gewinnt — zeige welche Mods überschrieben werden
            losers = [m for m in conflict["mods"] if m != mod_name]
            wins.append({"file": conflict["file"], "mods": losers})
        else:
            # Diese Mod verliert — zeige wer gewinnt
            losses.append({"file": conflict["file"], "winner": conflict["winner"]})
    return wins, losses, archiv_treffer, len(result["ignored"])


def archive_hint(game_plugin) -> str:
    # „Gruen gewinnt" stimmt nur, wo Anvil die Archive durchnummeriert.
    # Sonst entscheidet das Spiel selbst, und die Liste hat damit
    # nichts zu tun.
    from anvil.core.load_order_scope import scope_for

    nummeriert = scope_for(game_plugin).archive_folgen_der_liste
    return (tr("mod_detail.archive_conflicts_hint") + " "
            + tr("mod_detail.archive_winner_numbered" if nummeriert
                 else "mod_detail.archive_winner_unsure"))


class _Bar(QFrame):
    """Flache Zeile über einer Liste: Titel links, Anzahl rechts."""

    def __init__(self, title: str, count: int, tone: str):
        super().__init__()
        self.setObjectName("conflictBar")
        self.setProperty("tone", tone if count else "empty")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 3, 8, 3)
        self.title, self.count = QLabel(title), QLabel(str(count))
        for lbl in (self.title, self.count):
            lbl.setObjectName("conflictBarText")
            lbl.setProperty("tone", tone if count else "empty")
        self.title.setToolTip(title)
        # Schmaler Kasten: der Titel gibt nach, die Zahl nie
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        lay.addWidget(self.title, 1)
        lay.addWidget(self.count)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)


class _Hint(QLabel):
    """Umbrechender Text, der seine ganze Höhe verlangt -- sonst fehlen im niedrigen Kasten Zeilen."""

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.setMinimumHeight(self.heightForWidth(self.width()))


def _group_tree(groups: dict[str, list[tuple[str, str, str]]], tone: str) -> QTreeWidget:
    """Andere Mod -> ihre Zeilen (Text, Tooltip, Farbe oder leer)."""
    from anvil.styles.live import color_item
    tree = QTreeWidget()
    tree.setObjectName("conflictTree")
    tree.setHeaderHidden(True)
    tree.setRootIsDecorated(False)
    tree.setIndentation(12)
    tree.setItemsExpandable(False)      # ohne Pfeil sähe Zugeklapptes aus wie verschwunden
    # Lange Pfade: Anfang und Dateiname zählen, die Mitte nicht
    tree.setTextElideMode(Qt.TextElideMode.ElideMiddle)
    tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    for mod in sorted(groups, key=str.lower):
        kopf = QTreeWidgetItem([mod])
        kopf.setToolTip(0, mod)
        schrift = kopf.font(0)
        schrift.setBold(True)
        kopf.setFont(0, schrift)
        if tone:
            color_item(kopf, tone, "#9e9e9e", 0)
        for text, tip, farbe in sorted(groups[mod], key=lambda z: z[0].lower()):
            zeile = QTreeWidgetItem([text])
            zeile.setToolTip(0, tip)
            if farbe:
                color_item(zeile, farbe, "#9e9e9e", 0)
            kopf.addChild(zeile)
        tree.addTopLevelItem(kopf)
        kopf.setExpanded(True)
    return tree


def _build_conflicts_tab(
    mod_name: str, all_mods, game_plugin,
    mod_index=None, archive_hashes=None,
):
    """Konflikte-Tab: Gewinnt/Verliert-Bereiche mit ConflictScanner.

    Flache Zeilen mit Anzahl; darunter die Dateien, nach der anderen Mod
    gruppiert. Ohne Treffer nur die Zeile.
    """
    page = QWidget()
    page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(8, 8, 8, 8)
    layout.setSpacing(6)

    # Fallback: keine Mod-Daten verfügbar
    if not all_mods or not mod_name:
        layout.addWidget(QLabel(tr("mod_detail.conflict_detection_unavailable")))
        layout.addStretch()
        return page

    wins, losses, archiv_treffer, ignoriert = collect_conflicts(
        mod_name, all_mods, game_plugin, mod_index, archive_hashes)

    # Keine Konflikte
    if not wins and not losses and not archiv_treffer:
        no_conflict = QLabel(tr("mod_detail.no_conflicts"))
        no_conflict.setStyleSheet("color: #4CAF50; font-size: 14px; padding: 20px;")
        no_conflict.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(no_conflict)
        layout.addStretch()
        ignored_count = ignoriert
        if ignored_count > 0:
            info = QLabel(tr("mod_detail.ignored_matches", count=ignored_count))
            info.setStyleSheet(_dim_info_style())
            info.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(info)
        return page

    gewinnt: dict[str, list] = {}
    for entry in wins:
        for mod in entry["mods"]:
            gewinnt.setdefault(mod, []).append((entry["file"], entry["file"], ""))
    verliert: dict[str, list] = {}
    for entry in losses:
        verliert.setdefault(entry["winner"], []).append((entry["file"], entry["file"], ""))
    archive: dict[str, list] = {}
    for e in archiv_treffer:
        eigen, fremd = ("a", "b") if e["mod_a"] == mod_name else ("b", "a")
        eigenes, fremdes = (e["archive_" + s].rsplit("/", 1)[-1] for s in (eigen, fremd))
        tip = "\n".join((f"{tr('mod_detail.col_archive_own')}: {eigenes}",
                         f"{tr('mod_detail.col_archive_other')}: {fremdes}",
                         f"{tr('mod_detail.col_archive_count')}: {e['count']}"))
        archive.setdefault(e["mod_" + fremd], []).append(
            (eigenes, tip, "ok" if e["winner"] == mod_name else "warn"))

    bereiche = [("↑ " + tr("mod_detail.wins_conflicts"), len(wins), gewinnt, "ok", "ok"),
                ("↓ " + tr("mod_detail.loses_conflicts"), len(losses), verliert, "warn", "warn")]
    if archiv_treffer:
        # Hier gewinnt mal die eine, mal die andere: Farbe je Archiv, nicht je Mod
        bereiche.append((tr("mod_detail.archive_conflicts"), len(archiv_treffer), archive, "accent", ""))
    for titel, anzahl, gruppen, ton, farbe in bereiche:
        layout.addWidget(_Bar(titel, anzahl, ton))
        if gruppen:
            zeilen = len(gruppen) + sum(map(len, gruppen.values()))
            # Wer mehr zu zeigen hat, bekommt mehr Platz
            layout.addWidget(_group_tree(gruppen, farbe), min(max(zeilen, 3), 9))

    # --- Fußzeile: Anzahl, Erklärung auf Klick ---
    total = len(wins) + len(losses) + len(archiv_treffer)
    info = QLabel(tr("mod_detail.conflicts_with_ignored", total=total, ignored=ignoriert) if ignoriert
                  else tr("mod_detail.conflicts_count", count=total))
    info.setObjectName("conflictInfo")
    info.setWordWrap(True)
    fuss = QHBoxLayout()
    fuss.addWidget(info, 1)
    if archiv_treffer:
        hinweis = _Hint(archive_hint(game_plugin))
        hinweis.setObjectName("conflictInfo")
        hinweis.setWordWrap(True)
        hinweis.hide()
        frage = QToolButton()
        frage.setObjectName("conflictHelp")
        frage.setText(tr("mod_detail.archive_help"))
        frage.setCheckable(True)
        frage.setCursor(Qt.CursorShape.PointingHandCursor)
        def erklaeren(an: bool) -> None:
            for baum in page.findChildren(QTreeWidget):
                baum.setMinimumHeight(24 if an else 0)      # solange geben die Listen Platz ab
            hinweis.setVisible(an)

        frage.toggled.connect(erklaeren)
        fuss.addWidget(frage)
        layout.addWidget(hinweis)
    layout.addLayout(fuss)

    return page
