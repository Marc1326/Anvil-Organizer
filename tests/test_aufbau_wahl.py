"""Beide Aufbauten, gebunden an das Design.

Anvil Dunkel / Anvil Hell → gewohnter Aufbau (Menüleiste, Profil-Reiter,
Spiel-Seitenleiste rechts). Anvil Cyberpunk → Aufbau mit Kästen. Die Farben
wechseln sofort, der Aufbau beim Neustart — wechselt das Design die
Familie, bietet Anvil „Jetzt neu starten“ an.

Fenster-Tests laufen in einem eigenen Prozess mit Temp-HOME.
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from anvil.core import restart
from anvil.styles import dark_theme
from anvil.styles.layout_mode import (
    LAYOUT_BOXES, LAYOUT_CLASSIC, layout_for_theme, set_active_layout,
)

DUNKEL = dark_theme.MODERN_THEME_DARK
HELL = dark_theme.MODERN_THEME_LIGHT
CYBER = dark_theme.MODERN_THEME_CYBER

# Liest den Aufbau aus dem laufenden Fenster
_AUFBAU = """
from anvil.widgets.profile_bar import ProfileBar
from anvil.widgets.profile_cards import ProfileCards
def aufbau(f):
    menues = [a.text() for a in f.menuBar().actions()]
    gp = f._game_panel
    return {
        "mode": f._layout_mode,
        "menues": menues,
        "reiter": isinstance(f._profile_bar, ProfileBar),
        "karten": isinstance(f._profile_bar, ProfileCards),
        "seitenleiste": f._splitter.indexOf(gp) == 1,
        "kaesten": hasattr(f, "_v_splitter"),
        "tabs": [gp._tabs.tabText(i) for i in range(gp._tabs.count())],
        "installieren_oben": hasattr(f._toolbar, "install_btn"),
        "frameworks_unter_liste": f._mod_list_view.isAncestorOf(
            f._mod_list_view._fw_tree),
        "kasten_qss": "#panelBox {" in app.styleSheet(),
    }
"""


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_design_bestimmt_den_aufbau():
    assert layout_for_theme(DUNKEL) == LAYOUT_CLASSIC
    assert layout_for_theme(HELL) == LAYOUT_CLASSIC
    assert layout_for_theme(CYBER) == LAYOUT_BOXES
    assert layout_for_theme("Irgendwas") == LAYOUT_CLASSIC


def test_kasten_regeln_nur_im_aufbau_mit_kaesten():
    set_active_layout(LAYOUT_CLASSIC)
    for theme in (DUNKEL, HELL, CYBER):
        assert "#panelBox {" not in dark_theme.load_theme(theme), theme
    set_active_layout(LAYOUT_BOXES)
    for theme in (DUNKEL, HELL, CYBER):
        assert "#panelBox {" in dark_theme.load_theme(theme), theme
    set_active_layout(LAYOUT_CLASSIC)
    dark_theme.load_theme(DUNKEL)


@pytest.mark.parametrize("design", ["", DUNKEL, HELL])
def test_dunkel_und_hell_starten_im_gewohnten_aufbau(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
ergebnis.update(aufbau(fenster))
ergebnis["soll_menues"] = [tr("menu.file"), tr("menu.view"), tr("menu.tools"),
                           tr("menu.help")]
ergebnis["soll_tabs"] = [tr("game_panel.plugins_tab"), tr("game_panel.data_tab"),
                         tr("game_panel.saves_tab"), tr("game_panel.downloads_tab")]
ergebnis["titelzeile"] = fenster._title_span.isAncestorOf(fenster._instance_dropdown)
ergebnis["glocke_text"] = fenster._title_notif_btn.icon().isNull()
""", design=design)
    assert ergebnis["mode"] == LAYOUT_CLASSIC
    assert ergebnis["menues"] == ergebnis["soll_menues"]
    assert ergebnis["tabs"] == ergebnis["soll_tabs"]
    assert ergebnis["reiter"] and not ergebnis["karten"]
    assert ergebnis["seitenleiste"] and not ergebnis["kaesten"]
    assert ergebnis["installieren_oben"] and ergebnis["frameworks_unter_liste"]
    assert ergebnis["titelzeile"] and ergebnis["glocke_text"]
    assert not ergebnis["kasten_qss"]


def test_cyberpunk_startet_im_aufbau_mit_kaesten(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + """
ergebnis.update(aufbau(fenster))
ergebnis["menueleiste_leer"] = not fenster.menuBar().actions()
ergebnis["soll_erster_tab"] = tr("game_panel.downloads_tab")
""", design=CYBER)
    assert ergebnis["mode"] == LAYOUT_BOXES
    assert ergebnis["menueleiste_leer"] and ergebnis["menues"] == []
    assert ergebnis["karten"] and not ergebnis["reiter"]
    assert ergebnis["kaesten"] and not ergebnis["seitenleiste"]
    assert ergebnis["tabs"][0] == ergebnis["soll_erster_tab"]
    assert not ergebnis["installieren_oben"]
    assert not ergebnis["frameworks_unter_liste"]
    assert ergebnis["kasten_qss"]


# Einstellungen mit „OK“ und neuem Design, ohne den Dialog zu zeigen
_EINSTELLUNGEN = """
from anvil.widgets.settings_dialog import SettingsDialog
def einstellungen(theme):
    def ok(dlg):
        s = fenster._settings()
        s.setValue("style/theme", theme)
        s.sync()
        return SettingsDialog.DialogCode.Accepted
    SettingsDialog.exec = ok
    fenster._on_menu_settings()
    app.processEvents()
def hinweis():
    box = getattr(fenster, "_layout_restart_box", None)
    if box is None or not box.isVisible():
        return None
    return sorted(b.text() for b in box.buttons())
"""


def test_familienwechsel_in_den_einstellungen_bietet_neustart(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_AUFBAU + _EINSTELLUNGEN + """
from anvil.styles import dark_theme
fenster.show()
app.processEvents()
einstellungen("Anvil Cyberpunk")
ergebnis["hinweis"] = hinweis()
ergebnis["soll"] = sorted([tr("layout_switch.restart_now"), tr("layout_switch.later")])
ergebnis["text"] = fenster._layout_restart_box.text()
ergebnis["soll_text"] = tr("layout_switch.text_boxes")
# Farben sofort, Aufbau bleibt bis zum Neustart
ergebnis["akzent"] = dark_theme.theme_color("accent")
ergebnis["akzent_soll"] = dark_theme.modern_palette("Anvil Cyberpunk")["accent"]
ergebnis["aufbau"] = aufbau(fenster)["mode"]
ergebnis["reiter"] = aufbau(fenster)["reiter"]
# Zurück zur eigenen Familie: der Hinweis verschwindet
einstellungen("Anvil Hell")
ergebnis["hinweis_danach"] = hinweis()
""")
    assert ergebnis["hinweis"] == ergebnis["soll"]
    assert ergebnis["text"] == ergebnis["soll_text"]
    assert ergebnis["akzent"] == ergebnis["akzent_soll"]
    assert ergebnis["aufbau"] == LAYOUT_CLASSIC and ergebnis["reiter"]
    assert ergebnis["hinweis_danach"] is None


def test_wechsel_innerhalb_der_familie_ohne_hinweis(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_EINSTELLUNGEN + """
fenster.show()
app.processEvents()
fenster._on_title_theme_toggle()        # Dunkel → Hell
ergebnis["theme"] = fenster._settings().value("style/theme", "")
ergebnis["hinweis"] = hinweis()
""")
    assert ergebnis == {"theme": HELL, "hinweis": None}


def test_hell_dunkel_knopf_aus_cyberpunk_bietet_neustart(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_EINSTELLUNGEN + """
fenster.show()
app.processEvents()
fenster._on_title_theme_toggle()        # Cyberpunk → Hell
ergebnis["theme"] = fenster._settings().value("style/theme", "")
ergebnis["hinweis"] = hinweis() is not None
ergebnis["text"] = fenster._layout_restart_box.text() == tr("layout_switch.text_classic")
""", design=CYBER)
    assert ergebnis == {"theme": HELL, "hinweis": True, "text": True}


def test_jetzt_neu_starten_schliesst_sauber_und_merkt_den_neustart(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_EINSTELLUNGEN + """
from anvil.core import restart
fenster.show()
app.processEvents()
einstellungen("Anvil Cyberpunk")
box = fenster._layout_restart_box
knopf = next(b for b in box.buttons() if b.text() == tr("layout_switch.restart_now"))
ergebnis["vorher"] = restart.restart_requested()
knopf.click()
app.processEvents()
ergebnis["nachher"] = restart.restart_requested()
ergebnis["zu"] = not fenster.isVisible()
# closeEvent lief: die Größen des gewohnten Aufbaus sind gespeichert
ergebnis["gespeichert"] = fenster._settings().contains("splitter/state")
""")
    assert ergebnis == {"vorher": False, "nachher": True, "zu": True,
                        "gespeichert": True}


def test_neustart_baut_den_aufbau_des_gespeicherten_designs(hauptfenster_prozess):
    """Simulierter Neustart: ein neues Hauptfenster liest das gespeicherte
    Design — und bringt seine eigenen Größen wieder mit."""
    ergebnis = hauptfenster_prozess(_AUFBAU + _EINSTELLUNGEN + """
from anvil.mainwindow import MainWindow
fenster.resize(1400, 900)
fenster.show()
app.processEvents()
fenster._restore_ui_state()
gesamt = sum(fenster._splitter.sizes())
fenster._splitter.setSizes([gesamt - 500, 500])
app.processEvents()
alt_breite = fenster._splitter.sizes()
einstellungen("Anvil Cyberpunk")
fenster.close()
s = fenster._settings()
ergebnis["schluessel_alt"] = sorted(k for k in s.allKeys()
                                    if k.startswith(("splitter/", "layout/")))

zweites = MainWindow()
ergebnis["zweites"] = aufbau(zweites)["mode"]
ergebnis["kasten_qss"] = aufbau(zweites)["kasten_qss"]
zweites.resize(1400, 900)
zweites.show()
app.processEvents()
zweites._restore_ui_state()
zweites._save_ui_state()
zweites.close()
s = zweites._settings()
ergebnis["schluessel_neu"] = sorted(k for k in s.allKeys()
                                    if k.startswith(("splitter/", "layout/")))
s.setValue("style/theme", "Anvil Dunkel")
s.sync()

drittes = MainWindow()
drittes.resize(1400, 900)
drittes.show()
app.processEvents()
drittes._restore_ui_state()
app.processEvents()
ergebnis["drittes"] = aufbau(drittes)["mode"]
ergebnis["breite_zurueck"] = drittes._splitter.sizes() == alt_breite
""")
    assert ergebnis["schluessel_alt"] == ["splitter/state"]
    assert ergebnis["zweites"] == LAYOUT_BOXES and ergebnis["kasten_qss"]
    assert ergebnis["schluessel_neu"] == ["layout/main_splitter", "layout/top_splitter",
                                          "layout/v_splitter", "splitter/state"]
    assert ergebnis["drittes"] == LAYOUT_CLASSIC
    assert ergebnis["breite_zurueck"]


@pytest.mark.parametrize("design, erwartet", [("", True), (CYBER, False)])
def test_alt_taste_nur_mit_menueleiste(hauptfenster_prozess, design, erwartet):
    ergebnis = hauptfenster_prozess("""
from anvil.widgets.settings_dialog import SettingsDialog
dlg = SettingsDialog(fenster, fenster.plugin_loader, fenster.instance_manager)
ergebnis["alt"] = dlg._cb_alt_menubar is not None
""", design=design)
    assert ergebnis["alt"] is erwartet


# ── Neustart: Befehl und Socket ──────────────────────────────────────


def test_neustart_befehl_ohne_einmal_argumente():
    cmd = restart.restart_command(
        executable="/usr/bin/python3",
        orig_argv=["python3", "-u", "main.py", "nxm://cyberpunk2077/mods/1",
                   "--launch-instance", "Cyberpunk 2077", "--launch-instance=X"],
        frozen=False)
    assert cmd == ["/usr/bin/python3", "-u", "main.py"]


def test_neustart_befehl_gebuendelt():
    cmd = restart.restart_command(
        executable="/app/AnvilOrganizer", argv=["/app/AnvilOrganizer", "nxm://x"],
        frozen=True)
    assert cmd == ["/app/AnvilOrganizer"]


def test_neustart_wunsch_zuruecknehmen():
    restart.request_restart()
    assert restart.restart_requested()
    restart.cancel_restart()
    assert not restart.restart_requested()


def test_release_gibt_den_socket_fuer_den_neuen_start_frei(app, tmp_path, monkeypatch):
    from anvil.core import single_instance
    monkeypatch.setattr(single_instance, "SERVER_NAME", str(tmp_path / "anvil.sock"))
    alt = single_instance.SingleInstance()
    assert alt.try_lock()
    # Ohne Freigabe prallt der neue Start ab
    assert not single_instance.SingleInstance().try_lock()
    alt.release()
    neu = single_instance.SingleInstance()
    assert neu.try_lock()
    neu.release()


def test_neustart_umgebung_gebuendelt_ohne_bootloader_reste():
    env = restart.restart_env({
        "LD_LIBRARY_PATH": "/tmp/_internal:/orig", "LD_LIBRARY_PATH_ORIG": "/orig",
        "_PYI_APPLICATION_HOME_DIR": "/tmp/_internal", "_MEIPASS2": "/x", "HOME": "/h",
    }, frozen=True)
    assert env == {"LD_LIBRARY_PATH": "/orig", "HOME": "/h",
                   "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    # Ohne Original: der gebogene Pfad fällt ganz weg
    env = restart.restart_env({"LD_LIBRARY_PATH": "/tmp/_internal"}, frozen=True)
    assert "LD_LIBRARY_PATH" not in env
    # Start aus dem Quellcode/Flatpak: Umgebung unverändert
    roh = {"LD_LIBRARY_PATH": "/a", "LD_LIBRARY_PATH_ORIG": "/b"}
    assert restart.restart_env(roh, frozen=False) == roh


def test_main_gibt_erst_den_socket_frei_dann_neustart(monkeypatch, tmp_path):
    """Reihenfolge in anvil.main: Socket frei, dann exec — und nur auf Wunsch."""
    import anvil.main as anvil_main
    import anvil.mainwindow as mw
    from anvil.core import single_instance
    aufrufe: list[str] = []

    class _Signal:
        def connect(self, slot):
            pass

    class _Einzel:
        message_received = _Signal()

        def __init__(self, *a):
            pass

        def try_lock(self):
            return True

        def release(self):
            aufrufe.append("release")

    class _Fenster:
        handle_ipc_message = None

        def showMaximized(self):
            pass

    class _App:
        def __init__(self, *a):
            pass

        aboutToQuit = _Signal()

        def __getattr__(self, name):
            return lambda *a, **k: None

        def exec(self):
            return 0

    monkeypatch.setattr(anvil_main, "QApplication", _App)
    monkeypatch.setattr(anvil_main, "_ensure_base_directory", lambda app: True)
    monkeypatch.setattr(anvil_main, "_init_translator", lambda: None)
    monkeypatch.setattr(anvil_main, "QTranslator", lambda *a: type(
        "T", (), {"load": lambda self, *a: False})())
    monkeypatch.setattr(single_instance, "SingleInstance", _Einzel)
    monkeypatch.setattr(mw, "MainWindow", _Fenster)
    monkeypatch.setattr("anvil.core.debug_log.start_debug_log", lambda *a: None)
    monkeypatch.setattr("anvil.core.activity_log.log_action", lambda *a: None)
    monkeypatch.setattr("anvil.styles.icon_proxy_style.IconProxyStyle", lambda *a: None)
    monkeypatch.setattr(restart, "exec_restart", lambda: aufrufe.append("exec"))
    monkeypatch.setattr(anvil_main.os, "_exit", lambda code: aufrufe.append(f"exit {code}"))
    monkeypatch.setattr(anvil_main.sys, "excepthook", anvil_main.sys.excepthook)

    restart.cancel_restart()
    anvil_main.main()
    assert aufrufe == ["exit 0"]

    aufrufe.clear()
    restart.request_restart()
    try:
        anvil_main.main()
    finally:
        restart.cancel_restart()
    assert aufrufe == ["release", "exec", "exit 0"]


def test_gewohnter_aufbau_kuerzel_sperre_und_knopfstil(hauptfenster_prozess):
    """Kürzel hängen an der Menüleiste, die Spielsperre legt sie mit still,
    „＋ Mod installieren“ bleibt bei „Nur Icons“ Text."""
    ergebnis = hauptfenster_prozess("""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QMenu
kuerzel = {}
for menue in fenster.menuBar().findChildren(QMenu):
    for a in menue.actions():
        if not a.shortcut().isEmpty():
            kuerzel[a.shortcut().toString()] = a.text()
ergebnis["kuerzel"] = kuerzel
ergebnis["soll"] = {"Ctrl+M": tr("menu.install_mod"), "Ctrl+N": tr("menu.visit_nexus"),
                    "F5": tr("menu.reload"), "Ctrl+F": tr("menu.filter_panel"),
                    "Ctrl+E": tr("menu.executables"), "Ctrl+S": tr("menu.settings"),
                    "Ctrl+H": tr("menu.help_item")}
fenster.show()
app.processEvents()
fenster._lock_ui("Spiel")
ergebnis["gesperrt"] = [fenster.menuBar().isEnabled(), fenster._splitter.isEnabled(),
                        fenster._toolbar.isEnabled()]
fenster._release_ui_lock()
ergebnis["frei"] = [fenster.menuBar().isEnabled(), fenster._splitter.isEnabled(),
                    fenster._toolbar.isEnabled()]
fenster._set_toolbar_button_style(Qt.ToolButtonStyle.ToolButtonIconOnly)
ergebnis["installieren"] = fenster._toolbar.install_btn.toolButtonStyle() == \\
    Qt.ToolButtonStyle.ToolButtonTextOnly
""")
    assert ergebnis["kuerzel"] == ergebnis["soll"]
    assert ergebnis["gesperrt"] == [False, False, False]
    assert ergebnis["frei"] == [True, True, True]
    assert ergebnis["installieren"]


def test_hinweis_blockiert_das_fenster_nicht(hauptfenster_prozess):
    ergebnis = hauptfenster_prozess(_EINSTELLUNGEN + """
from PySide6.QtCore import Qt
fenster.show()
app.processEvents()
einstellungen("Anvil Cyberpunk")
ergebnis["modal"] = fenster._layout_restart_box.windowModality() != Qt.WindowModality.NonModal
""")
    assert ergebnis == {"modal": False}
