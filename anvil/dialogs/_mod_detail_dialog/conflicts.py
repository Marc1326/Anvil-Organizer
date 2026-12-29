"""Mod-Detail-Dialog: Reiter Konflikte."""

from PySide6.QtWidgets import (
    QVBoxLayout,
    QWidget,
    QLabel,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QHeaderView,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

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


def _build_conflicts_tab(
    mod_name: str, all_mods, game_plugin,
    mod_index=None, archive_hashes=None,
):
    """Konflikte-Tab: Gewinnt/Verliert-Bereiche mit ConflictScanner.

    Zwei QTreeWidgets (Überschreibt / Wird überschrieben) mit Dateipfad
    und konkurrierendem Mod-Namen.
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

    # --- Gewinnt Konflikte (oben) ---
    from anvil.styles.dark_theme import theme_color as _tc
    # Vorlage: Gewinner-Karte (ok-Farbe, VERSALIEN)
    win_label = QLabel(
        "↑ " + tr("mod_detail.wins_conflicts", count=len(wins)).upper())
    win_label.setObjectName("conflictWinHeader")
    layout.addWidget(win_label)

    win_tree = QTreeWidget()
    win_tree.setObjectName("conflictTree")
    win_tree.setHeaderLabels([tr("label.file"), tr("mod_detail.overwrites_mod")])
    win_tree.setColumnCount(2)
    win_tree.setAlternatingRowColors(True)
    win_tree.setRootIsDecorated(False)
    win_tree.setSortingEnabled(True)
    win_tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    for entry in wins:
        item = QTreeWidgetItem([entry["file"], ", ".join(entry["mods"])])
        item.setForeground(0, QColor("#4CAF50"))
        win_tree.addTopLevelItem(item)
    header = win_tree.header()
    header.setStretchLastSection(True)
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
    win_tree.setColumnWidth(0, 500)
    layout.addWidget(win_tree, 1)

    # --- Verliert Konflikte (unten) ---
    # Vorlage: Verlierer-Karte (warn-Farbe, VERSALIEN)
    lose_label = QLabel(
        "↓ " + tr("mod_detail.loses_conflicts",
                  count=len(losses)).upper())
    lose_label.setObjectName("conflictLossHeader")
    layout.addWidget(lose_label)

    lose_tree = QTreeWidget()
    lose_tree.setObjectName("conflictTree")
    lose_tree.setHeaderLabels([tr("label.file"), tr("mod_detail.overwritten_by_mod")])
    lose_tree.setColumnCount(2)
    lose_tree.setAlternatingRowColors(True)
    lose_tree.setRootIsDecorated(False)
    lose_tree.setSortingEnabled(True)
    lose_tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    for entry in losses:
        item = QTreeWidgetItem([entry["file"], entry["winner"]])
        item.setForeground(0, QColor("#F44336"))
        lose_tree.addTopLevelItem(item)
    header = lose_tree.header()
    header.setStretchLastSection(True)
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
    lose_tree.setColumnWidth(0, 500)
    layout.addWidget(lose_tree, 1)

    # --- Konflikte in gepackten Archiven ---
    if archiv_treffer:
        arch_label = QLabel(tr("mod_detail.archive_conflicts").upper())
        arch_label.setObjectName("conflictWinHeader")
        layout.addWidget(arch_label)

        arch_tree = QTreeWidget()
        arch_tree.setObjectName("conflictTree")
        arch_tree.setHeaderLabels([
            tr("mod_detail.col_archive_own"),
            tr("mod_detail.col_archive_other"),
            tr("mod_detail.col_archive_count"),
        ])
        arch_tree.setColumnCount(3)
        arch_tree.setAlternatingRowColors(True)
        arch_tree.setRootIsDecorated(False)
        arch_tree.setSortingEnabled(True)
        for e in archiv_treffer:
            eigen_ist_a = e["mod_a"] == mod_name
            eigenes = e["archive_a"] if eigen_ist_a else e["archive_b"]
            fremdes = e["archive_b"] if eigen_ist_a else e["archive_a"]
            fremder_mod = e["mod_b"] if eigen_ist_a else e["mod_a"]
            item = QTreeWidgetItem([
                eigenes.rsplit("/", 1)[-1],
                f"{fremder_mod} — {fremdes.rsplit('/', 1)[-1]}",
            ])
            # Als Zahl und nicht als Text: sonst sortiert Qt 1, 10, 2.
            item.setData(2, Qt.ItemDataRole.DisplayRole, e["count"])
            gewinnt = e["winner"] == mod_name
            item.setForeground(0, QColor(
                _tc("ok", "#4CAF50") if gewinnt else _tc("error", "#F44336")))
            arch_tree.addTopLevelItem(item)
        arch_header = arch_tree.header()
        arch_header.setStretchLastSection(True)
        arch_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        arch_tree.setColumnWidth(0, 320)
        arch_tree.setColumnWidth(1, 420)
        layout.addWidget(arch_tree, 1)

        hinweis = QLabel(archive_hint(game_plugin))
        hinweis.setStyleSheet(_dim_info_style())
        hinweis.setWordWrap(True)
        layout.addWidget(hinweis)

    # --- Info-Zeile ---
    total = len(wins) + len(losses) + len(archiv_treffer)
    ignored = ignoriert
    if ignored > 0:
        info_text = tr("mod_detail.conflicts_with_ignored", total=total, ignored=ignored)
    else:
        info_text = tr("mod_detail.conflicts_count", count=total)
    info = QLabel(info_text)
    info.setStyleSheet(_dim_info_style())
    layout.addWidget(info)

    return page
