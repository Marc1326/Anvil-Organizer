"""„&“ in Namen bleibt sichtbar (Qt macht es sonst zum Tastenkürzel).

Filter-Leiste, Profil-Reiter, Koppel-Menü, FOMOD. Der echte Name wird
dabei nicht verfälscht – Anvil liest ihn an manchen Stellen zurück.
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication, QMenu, QPushButton


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _sichtbar(knopf: QPushButton) -> str:
    """Text, wie Qt ihn anzeigt (C++-Seite, ohne Python-Überschreibung)."""
    return QPushButton.text(knopf)


def test_filter_chip(app):
    from anvil.widgets.filter_chip import FilterChip
    chip = FilterChip("Rüstung & Kleidung", chip_id=3)
    assert chip.text() == "Rüstung && Kleidung"
    assert chip.name == "Rüstung & Kleidung"


def test_profil_reiter_zeigt_und_liest_echten_namen(app):
    from anvil.widgets.profile_bar import ProfileBar
    bar = ProfileBar()
    bar.set_profiles(["Default", "Mods & Co"], active="Mods & Co")
    reiter = next(t for t in bar._tabs if t.text() == "Mods & Co")
    assert _sichtbar(reiter) == "Mods && Co"
    reiter.setText("A & B")                     # wie beim Umbenennen
    assert reiter.text() == "A & B" and _sichtbar(reiter) == "A && B"


def test_koppel_menue(app):
    from anvil.widgets.coupling_menu import add_coupling_actions
    menue = QMenu()
    aktionen = add_coupling_actions(menue, "", ["Mods & Co"])
    act, name = next(iter(aktionen.items()))
    assert act.text() == "Mods && Co"
    assert name == "Mods & Co"


def test_fomod_optionen_und_gruppen(app, tmp_path):
    from anvil.core.fomod_parser import FomodPlugin
    from anvil.dialogs.fomod_dialog import FomodDialog
    p = FomodPlugin("Textures & Meshes", "", None, [], [], "Optional")
    assert FomodDialog._plugin_label(p) == "Textures && Meshes"
    from pathlib import Path
    quelle = (Path(__file__).resolve().parent.parent / "anvil" / "dialogs"
              / "fomod_dialog.py").read_text(encoding="utf-8")
    assert 'QGroupBox(group.name.replace("&", "&&"))' in quelle


def test_rechtsklick_menue_alle_namen():
    """Mod-, Gruppen-, Profil-, Trenner- und Kategorienamen im Menü."""
    from pathlib import Path
    ordner = Path(__file__).resolve().parent.parent / "anvil" / "_mainwindow"
    quelle = ((ordner / "mod_context_menu.py").read_text(encoding="utf-8")
              + (ordner / "move_menu.py").read_text(encoding="utf-8"))
    for stelle in ("menu.addAction(_menu_text(_hdr_name))",
                   'props_menu.addAction(_menu_text(prop["name"]))',
                   "ziel_eintrag(move_menu, _menu_text(anzeige), ziel)",
                   "unter.addAction(_menu_text(anzeige))",
                   "add_group_menu.addAction(_menu_text(gn))",
                   "move_to_sep_menu.addAction(_menu_text(sep_name))"):
        assert stelle in quelle, stelle


def test_klick_nach_umbenennen_meldet_neuen_namen(app):
    """Vorher merkte sich der Klick den alten Namen – Anvil legte dann den
    alten Profilordner leer wieder an und wechselte dorthin."""
    from anvil.widgets.profile_bar import ProfileBar
    bar = ProfileBar()
    bar.set_profiles(["Default", "Alt"], active="Default")
    reiter = next(t for t in bar._tabs if t.text() == "Alt")
    reiter.setText("Neu & Besser")               # wie nach dem Umbenennen
    reiter.click()
    assert bar._pending_click_profile == "Neu & Besser"


def test_weitere_namen_in_menues_und_knoepfen():
    from pathlib import Path
    basis = Path(__file__).resolve().parent.parent / "anvil"
    for datei, stelle in [
        ("dialogs/nexus_collection_dialog.py", 'profile=current_profile.replace("&", "&&")'),
        ("widgets/_game_panel/executables.py", 'addAction(icon, name.replace("&", "&&"))'),
        ("widgets/_game_panel/executables.py", 'addAction(tool_icon, name.replace("&", "&&"))'),
        ("_mainwindow/tools.py", 'menu.addAction(name.replace("&", "&&"))'),
    ]:
        assert stelle in (basis / datei).read_text(encoding="utf-8"), (datei, stelle)
