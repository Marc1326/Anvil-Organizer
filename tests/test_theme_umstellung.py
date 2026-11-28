"""Alte Theme-Einstellungen werden beim Start auf „Anvil Dunkel“ umgestellt."""

from PySide6.QtCore import QSettings

from anvil.styles import dark_theme


def _einstellungen(tmp_path) -> QSettings:
    return QSettings(str(tmp_path / "AnvilOrganizer.conf"), QSettings.Format.IniFormat)


def test_altes_theme_wird_anvil_dunkel_und_reste_verschwinden(tmp_path):
    s = _einstellungen(tmp_path)
    s.setValue("style/theme", "Nord")
    s.setValue("style/overrides/Nord/accent", "#ff0000")
    s.setValue("view/toolbar_button_style", 0)
    s.setValue("view/toolbar_button_style_v2", 3)
    s.setValue("style/accent", "violet")

    dark_theme.migrate_theme_settings(s)

    assert s.value("style/theme") == "Anvil Dunkel"
    assert not s.contains("style/overrides/Nord/accent")
    assert not s.contains("view/toolbar_button_style")
    assert s.value("view/toolbar_button_style_v2", type=int) == 3
    assert s.value("style/accent") == "violet"


def test_modernes_design_bleibt_stehen(tmp_path):
    s = _einstellungen(tmp_path)
    s.setValue("style/theme", "Anvil Hell")
    dark_theme.migrate_theme_settings(s)
    assert s.value("style/theme") == "Anvil Hell"


def test_ohne_gespeichertes_theme_wird_nichts_geschrieben(tmp_path):
    s = _einstellungen(tmp_path)
    dark_theme.migrate_theme_settings(s)
    assert not s.contains("style/theme")


def test_unbekannter_name_laedt_anvil_dunkel():
    qss = dark_theme.load_theme("Paper Dark")
    assert qss
    assert dark_theme.current_palette() == {
        **dark_theme.modern_palette("Anvil Dunkel"),
        "row_height": dark_theme.MODERN_ROW_HEIGHTS[dark_theme.MODERN_DEFAULT_DENSITY],
    }


def test_ohne_vorlage_gilt_trotzdem_die_palette(tmp_path, monkeypatch):
    monkeypatch.setattr(dark_theme, "_STYLES_DIR", tmp_path)
    monkeypatch.setattr(dark_theme, "_current_palette", {})
    assert dark_theme.load_theme("Anvil Hell") == ""
    assert dark_theme.theme_color("panel2", "") == dark_theme.MODERN_BASE["Anvil Hell"]["panel2"]


def test_hilfe_menue_sucht_nach_updates(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess("""
        aufrufe = []
        fenster._update_checker.check = lambda: aufrufe.append(1)
        from PySide6.QtWidgets import QMenu
        hilfe = next(m for m in fenster.menuBar().findChildren(QMenu)
                     if m.title() == tr("menu.help"))
        eintrag = next(a for a in hilfe.actions() if a.text() == tr("menu.check_updates"))
        eintrag.trigger()
        ergebnis["aufrufe"] = len(aufrufe)
        ergebnis["theme"] = fenster._settings().value("style/theme", "")
    """)
    assert ergebnis == {"aufrufe": 1, "theme": ""}


def test_hilfe_knopf_sucht_nach_updates_im_cyberpunk(hauptfenster_prozess):
    """Aufbau mit Kästen: das Hilfe-Menü sitzt am „?“-Knopf."""
    ergebnis = hauptfenster_prozess("""
        aufrufe = []
        fenster._update_checker.check = lambda: aufrufe.append(1)
        hilfe = fenster._help_menu_btn.menu()
        eintrag = next(a for a in hilfe.actions() if a.text() == tr("menu.check_updates"))
        eintrag.trigger()
        ergebnis["aufrufe"] = len(aufrufe)
    """, design="Anvil Cyberpunk")
    assert ergebnis == {"aufrufe": 1}
