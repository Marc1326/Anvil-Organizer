"""Menüleiste weg → ☰ und ? (Entwurf A, nur im Design Anvil Cyberpunk).

Jede Aktion der früheren Menüleiste muss über ☰ oder ? erreichbar sein,
und alle Tastenkürzel wirken weiter — sie hängen am Fenster, nicht an
einem Menü. Doppelte Knöpfe sind aus der Werkzeugleiste raus, keine
Funktion fällt weg.
"""

from __future__ import annotations

import pytest

# Alle Einträge der alten Menüleiste (Datei · Ansicht · Werkzeuge · Hilfe).
# Entfallen: Menü-/Hauptleiste an/aus (☰ sitzt in der Hauptleiste) und die
# Symbolgröße (wirkte nie, siehe _build_view_menu)
FRUEHERE_MENUE_AKTIONEN = [
    "menu.manage_instances", "menu.install_mod", "menu.visit_nexus",
    "export_import.menu_entry", "menu.create_plugin", "menu.edit_plugin",
    "menu.quit", "menu.reload", "menu.statusbar", "menu.icons_only", "menu.text_only",
    "menu.icons_and_text", "menu.filter_panel", "menu.log", "menu.executables",
    "menu.reshade_wizard", "menu.settings", "menu.help_item", "menu.documentation",
    "menu.report_issue", "menu.check_updates", "menu.about_anvil", "menu.about_qt",
]

KUERZEL = {
    "Ctrl+M": "menu.install_mod", "Ctrl+N": "menu.visit_nexus",
    "F5": "menu.reload", "Ctrl+F": "menu.filter_panel",
    "Ctrl+E": "menu.executables", "Ctrl+S": "menu.settings",
    "Ctrl+H": "menu.help_item",
}


@pytest.fixture
def hauptfenster_prozess(hauptfenster_prozess):
    """Der Aufbau mit Kästen gehört zum Design Anvil Cyberpunk."""
    def ausfuehren(code: str) -> dict:
        return hauptfenster_prozess(code, design="Anvil Cyberpunk")
    return ausfuehren


def test_keine_menueleiste_aber_alles_in_hauptmenue_und_hilfe(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(f"""
        from PySide6.QtWidgets import QMenuBar

        def texte(menu):
            for a in menu.actions():
                if a.menu() is not None:
                    yield from texte(a.menu())
                elif not a.isSeparator():
                    yield a.text()

        haupt = list(texte(fenster._main_menu_btn.menu()))
        hilfe = list(texte(fenster._help_menu_btn.menu()))
        erwartet = {{k: tr(k) for k in {FRUEHERE_MENUE_AKTIONEN!r}}}
        ergebnis["fehlt"] = sorted(k for k, t in erwartet.items()
                                   if t not in haupt and t not in hilfe)
        ergebnis["hilfe_nur_hilfe"] = all(
            t in [tr(k) for k in ("menu.help_item", "menu.documentation",
                                  "menu.report_issue", "menu.check_updates",
                                  "menu.about_anvil", "menu.about_qt")]
            for t in hilfe)
        ergebnis["menueleisten"] = len(fenster.findChildren(QMenuBar))
        ergebnis["leiste_sichtbar"] = (fenster.menuWidget() is None
                                       or not fenster.menuWidget().isVisible())
        ergebnis["knoepfe_in_leiste"] = [
            fenster._toolbar.isAncestorOf(fenster._main_menu_btn),
            fenster._toolbar.isAncestorOf(fenster._help_menu_btn),
            fenster._toolbar.isAncestorOf(fenster._instance_dropdown),
        ]
    """)
    assert ergebnis["fehlt"] == []
    assert ergebnis["hilfe_nur_hilfe"]
    assert ergebnis["menueleisten"] == 0
    assert ergebnis["leiste_sichtbar"]
    assert ergebnis["knoepfe_in_leiste"] == [True, True, True]


def test_tastenkuerzel_haengen_am_fenster(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(f"""
        from PySide6.QtGui import QKeySequence
        gefunden = {{}}
        for a in fenster.actions():
            if not a.shortcut().isEmpty():
                gefunden[a.shortcut().toString(QKeySequence.SequenceFormat.PortableText)] = a.text()
        ergebnis["kuerzel"] = {{seq: gefunden.get(seq) for seq in {list(KUERZEL)!r}}}
        ergebnis["erwartet"] = {{seq: tr(k) for seq, k in {KUERZEL!r}.items()}}
    """)
    assert ergebnis["kuerzel"] == ergebnis["erwartet"]


def test_strg_f_wirkt_ohne_menue(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from PySide6.QtTest import QTest
        fenster.show()
        fenster.activateWindow()
        app.processEvents()
        vorher = fenster._filter_panel.is_open()
        QTest.keyClick(fenster, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        app.processEvents()
        ergebnis["vorher"] = vorher
        ergebnis["nachher"] = fenster._filter_panel.is_open()
        ergebnis["knopf"] = fenster._filter_btn.isChecked()
        ergebnis["leiste"] = fenster._filter_strip._toggle.isChecked()
    """)
    assert ergebnis == {"vorher": False, "nachher": True, "knopf": True, "leiste": True}


def test_werkzeugleiste_ohne_doppelte_knoepfe(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        from PySide6.QtWidgets import QToolButton
        texte = [b.text() for b in fenster._toolbar.findChildren(QToolButton)]
        ergebnis["profile"] = tr("profile.cards_title") in texte
        ergebnis["einstellungen"] = any(
            t.startswith(tr("menu.settings").rstrip(".…")) for t in texte)
        ergebnis["installieren"] = any(
            tr("menu.install_mod").rstrip(".…") in t for t in texte)
        ergebnis["bleiben"] = [any(t.startswith(tr(k)) for t in texte) for k in (
            "toolbar.instances", "toolbar.folders", "toolbar.plugins",
            "toolbar.refresh", "toolbar.backup_menu")]
        # Die Funktionen sind weiterhin da
        ergebnis["einstellungen_links"] = fenster._profile_box.isAncestorOf(
            fenster._side_settings_btn)
        ergebnis["installieren_im_kopf"] = any(
            tr("menu.install_mod").rstrip(".…") in b.text()
            for b in fenster._mods_head_buttons)
    """)
    assert ergebnis == {
        "profile": False, "einstellungen": False, "installieren": False,
        "bleiben": [True] * 5,
        "einstellungen_links": True, "installieren_im_kopf": True,
    }


def test_frueheres_profil_menue_steckt_im_mod_kopf(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        mehr = fenster._mods_head_buttons[-1].menu()
        ergebnis["texte"] = [a.text() for a in mehr.actions() if not a.isSeparator()]
    """)
    from anvil.core.translator import tr
    assert ergebnis["texte"] == [tr(k) for k in (
        "context.install_mod", "context.create_separator", "context.create_subseparator",
        "context.collapse_all",
        "context.expand_all", "context.enable_all", "context.disable_all",
        "context.reload", "export_import.menu_entry")]


def test_sperre_legt_auch_die_kuerzel_still(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        fenster._lock_ui("Spiel")
        ergebnis["gesperrt"] = any(a.isEnabled() for a in fenster.actions())
        fenster._release_ui_lock()
        ergebnis["frei"] = all(a.isEnabled() for a in fenster.actions()
                               if a is not fenster._act_reshade)
    """)
    assert ergebnis == {"gesperrt": False, "frei": True}
