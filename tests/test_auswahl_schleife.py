"""Absturz nach Suche + Klick: Hervorhebung und Filter schaukeln sich auf.

Die Hervorhebung der Konfliktpartner meldet dataChanged. Steht der Filter
nicht auf dem neuesten Stand, blendet der Proxy dabei Zeilen ein -- das
loest selectionChanged erneut aus, das wieder hervorhebt, und so fort, bis
Python die Rekursion abbricht. Im Flatpak (PySide 6.8) endete das in einem
Speicherzugriffsfehler.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

_SKRIPT = r'''
import os, sys
os.environ["HOME"] = sys.argv[1]
from types import SimpleNamespace
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QItemSelectionModel
app = QApplication([])
from anvil.widgets.mod_list import ModListView
from anvil.models.mod_list_model import ModRow
v = ModListView()
src, proxy, tree = v._source_model, v._proxy_model, v._tree
tree._conflict_highlight_on_select = True
konf = {"type": "win", "win_mods_list": ["m3"], "lose_mods_list": []}
namen = [f"m{i}" for i in range(int(sys.argv[2]))]
src.set_mods([ModRow(True, n, folder_name=n, conflicts=konf) for n in namen])
eintraege = [SimpleNamespace(name=n, display_name=("x" if i % 2 == 0 else "y") + n, author="",
                             primary_category=0, category_ids=[], enabled=True)
             for i, n in enumerate(namen)]
proxy.set_mod_entries(eintraege)
if sys.argv[3] == "suche":
    # So bei Marc: gesucht, Mod angeklickt, Suche mit dem × geleert
    proxy.set_filter_state("m1", set(), set())
    F = QItemSelectionModel.SelectionFlag
    tree.selectionModel().select(proxy.index(0, 0), F.ClearAndSelect | F.Rows)   # m1
    app.processEvents()
    proxy.set_filter_state("", set(), set())
    app.processEvents()
    app.processEvents()
    print("ERGEBNIS", proxy.rowCount(), 1, sorted(src._conflict_win_rows), flush=True)
    sys.exit(0)
proxy.set_filter_state("x", set(), set())       # jede zweite Mod sichtbar
tiefe = [0, 0]
echt = src.set_conflict_highlight
def zaehlen(*a):
    tiefe[0] += 1
    tiefe[1] = max(tiefe[1], tiefe[0])
    try:
        echt(*a)
    finally:
        tiefe[0] -= 1
src.set_conflict_highlight = zaehlen
F = QItemSelectionModel.SelectionFlag
sm = tree.selectionModel()
sm.select(proxy.index(0, 0), F.ClearAndSelect | F.Rows)
for e in eintraege:
    e.display_name = "x" + e.name               # passen jetzt alle -- Filter weiss es nicht
sm.select(proxy.index(1, 0), F.ClearAndSelect | F.Rows)
app.processEvents()
app.processEvents()
print("ERGEBNIS", proxy.rowCount(), tiefe[1], "-", flush=True)
'''


@pytest.mark.parametrize("art", ["suche", "veraltet"])
@pytest.mark.parametrize("anzahl", [10, 600])
def test_klick_auf_mod_schaukelt_sich_nicht_auf(tmp_path, anzahl, art):
    skript = tmp_path / "schleife.py"
    skript.write_text(_SKRIPT, encoding="utf-8")
    (tmp_path / "home").mkdir()
    lauf = subprocess.run(
        [sys.executable, str(skript), str(tmp_path / "home"), str(anzahl), art],
        capture_output=True, text=True, timeout=120,
        cwd=Path(__file__).parent.parent,
        env={**__import__("os").environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    assert lauf.returncode == 0, lauf.stderr[-2000:]
    assert "RecursionError" not in lauf.stderr, lauf.stderr[-2000:]
    zeile = [z for z in lauf.stdout.splitlines() if z.startswith("ERGEBNIS")]
    assert zeile, lauf.stderr[-2000:]
    _, zeilen, tiefe, partner = zeile[0].split(" ", 3)
    assert int(tiefe) <= 1                       # nicht verschachtelt
    assert int(zeilen) == anzahl                 # alle da, keine doppelt
    if art == "suche":
        assert partner == "[3]"                  # m3 ist eingefaerbt -- es wird noch hervorgehoben
