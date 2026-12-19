"""Default mit einem Profil koppeln: Start in Default startet das gekoppelte Profil.

Nur bei getrennten Profilen -- dann ist Default die Sammlung und kommt selbst
nie ins Spiel. Ohne Kopplung fragt Anvil und lässt ein Profil wählen.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from anvil.mainwindow import MainWindow

QApplication.instance() or QApplication([])

_Ja = QMessageBox.StandardButton.Yes
_Nein = QMessageBox.StandardButton.No


def _fenster(tmp_path, *, profil="Default", getrennt=True, kopplung="",
             profile=("Default", "Vanilla", "Survival")):
    instanz = tmp_path / "inst"
    for name in profile:
        (instanz / ".profiles" / name).mkdir(parents=True, exist_ok=True)
    daten = {"default_coupling": kopplung}
    manager = SimpleNamespace(
        current_instance=lambda: "Spiel",
        load_instance=lambda _n: dict(daten),
        save_instance=lambda _n, d: daten.update(d),
    )
    panel = mock.MagicMock()
    panel.has_deployment.return_value = True
    panel.is_game_running.return_value = False
    panel.game_state.return_value = "stopped"
    panel.take_forced_launch.return_value = False
    panel.silent_purge.return_value = SimpleNamespace(success=True, errors=[])
    panel.silent_deploy.return_value = SimpleNamespace(success=True, errors=[])
    w = SimpleNamespace(
        instance_manager=manager,
        _game_panel=panel,
        _profile_bar=mock.MagicMock(),
        _game_running=False,
        _redeploy_timer=mock.MagicMock(),
        _current_instance_path=instanz,
        _current_profile_path=instanz / ".profiles" / profil,
        _bg3_installer=None,
        _separation_on=lambda: getrennt,
        keeps_mods_deployed=lambda: False,
        _log_game_dir_state=lambda *_a: None,
        _sync_separator_deploy_paths=lambda: None,
        _sync_keep_file_name_mods=lambda: None,
        _get_profile_list=lambda: list(profile),
        _refuse_while_game_runs=lambda _t: False,
        _swap_profile_settings=mock.Mock(),
        _align_coupled=lambda **_k: "",
        # Das Fenster „Default für neues Profil“ hat eigene Tests (test_default_intro)
        _default_intro=lambda _ziel: None,
    )
    for name in ("_default_is_collection", "_default_launch_blocked", "_coupled_profile",
                 "_coupling_data",
                 "_stored_coupling", "_deploy_profile_name", "_deploy_profile_path",
                 "_default_uncoupled", "_write_coupling", "_set_coupling",
                 "_apply_deploy_profile", "_coupling_choices", "_refresh_coupling_ui",
                 "_choose_coupling", "_on_coupling_requested",
                 "_coupling_profile_renamed", "_coupling_profile_deleted",
                 "_coupling_after_separation"):
        setattr(w, name, getattr(MainWindow, name).__get__(w))
    return w, panel, daten


@pytest.fixture(autouse=True)
def _pfade(monkeypatch):
    monkeypatch.setattr(
        "anvil._mainwindow.coupling._active_instance_paths",
        lambda w: SimpleNamespace(profiles=w._current_instance_path / ".profiles"))


# ── Lesen ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("getrennt, kopplung, erwartet", [
    (True, "Vanilla", "Vanilla"),
    (False, "Vanilla", ""),        # nur bei getrennten Profilen
    (True, "", ""),
    (True, "Default", ""),         # mit sich selbst geht nicht
    (True, "Weg", ""),             # Profil gibt es nicht mehr
])
def test_welches_profil_gekoppelt_ist(tmp_path, getrennt, kopplung, erwartet):
    w, _, _ = _fenster(tmp_path, getrennt=getrennt, kopplung=kopplung)
    assert w._coupled_profile() == erwartet
    assert w._deploy_profile_name("Default") == (erwartet or "Default")
    assert w._deploy_profile_name("Survival") == "Survival"


# ── Start ──────────────────────────────────────────────────────────

def test_gekoppelt_startet_ohne_frage_mit_dem_profil(tmp_path):
    w, panel, _ = _fenster(tmp_path, kopplung="Vanilla")
    with mock.patch.object(QMessageBox, "question") as frage, \
         mock.patch.object(QMessageBox, "information") as info:
        assert MainWindow._predeploy_for_launch(w, "game_start") is True
    frage.assert_not_called()
    info.assert_not_called()
    panel.silent_deploy.assert_called_once()
    # Spiel-Einstellungen: die des gekoppelten Profils
    vanilla = tmp_path / "inst" / ".profiles" / "Vanilla"
    w._swap_profile_settings.assert_called_once()
    assert w._swap_profile_settings.call_args.args[:2] == (vanilla, vanilla)


def test_ohne_kopplung_nein_startet_nicht(tmp_path):
    w, panel, daten = _fenster(tmp_path)
    with mock.patch.object(QMessageBox, "question", return_value=_Nein):
        assert MainWindow._predeploy_for_launch(w, "game_start") is None
    panel.silent_purge.assert_not_called()
    panel.silent_deploy.assert_not_called()
    assert daten["default_coupling"] == ""


def test_ohne_kopplung_ja_koppelt_und_startet(tmp_path):
    w, panel, daten = _fenster(tmp_path)
    with mock.patch.object(QMessageBox, "question", return_value=_Ja), \
         mock.patch("anvil._mainwindow.coupling.QInputDialog.getItem",
                    return_value=("Survival", True)) as wahl:
        assert MainWindow._predeploy_for_launch(w, "game_start") is True
    assert wahl.call_args.args[3] == ["Vanilla", "Survival"]   # Default nicht dabei
    assert daten["default_coupling"] == "Survival"
    panel.set_instance_path.assert_called_with(
        tmp_path / "inst", profile_name="Survival")
    panel.silent_deploy.assert_called()


def test_ohne_kopplung_ja_aber_abgebrochen(tmp_path):
    w, panel, daten = _fenster(tmp_path)
    with mock.patch.object(QMessageBox, "question", return_value=_Ja), \
         mock.patch("anvil._mainwindow.coupling.QInputDialog.getItem",
                    return_value=("", False)):
        assert MainWindow._predeploy_for_launch(w, "game_start") is None
    panel.silent_deploy.assert_not_called()
    assert daten["default_coupling"] == ""


def test_ohne_anderes_profil_nur_hinweis(tmp_path):
    w, panel, _ = _fenster(tmp_path, profile=("Default",))
    with mock.patch.object(QMessageBox, "question") as frage, \
         mock.patch.object(QMessageBox, "information") as info:
        assert MainWindow._predeploy_for_launch(w, "game_start") is None
    frage.assert_not_called()
    info.assert_called_once()
    panel.silent_deploy.assert_not_called()


def test_im_spielprofil_keine_frage(tmp_path):
    w, panel, _ = _fenster(tmp_path, profil="Survival")
    with mock.patch.object(QMessageBox, "question") as frage:
        assert MainWindow._predeploy_for_launch(w, "game_start") is True
    frage.assert_not_called()


# ── Koppeln, lösen, umbenennen, löschen ───────────────────────────

def test_koppeln_in_default_zieht_spiel_und_einstellungen_nach(tmp_path):
    w, panel, daten = _fenster(tmp_path)
    w._on_coupling_requested("Vanilla")
    profiles = tmp_path / "inst" / ".profiles"
    assert daten["default_coupling"] == "Vanilla"
    panel.silent_purge.assert_called_once()
    w._swap_profile_settings.assert_called_once()
    assert w._swap_profile_settings.call_args.args[:2] == (
        profiles / "Default", profiles / "Vanilla")
    panel.set_instance_path.assert_called_with(tmp_path / "inst", profile_name="Vanilla")
    w._profile_bar.set_default_coupling.assert_called_with(
        "Vanilla", ["Vanilla", "Survival"])
    panel.set_start_target.assert_called_with("Vanilla")


def test_loesen_gibt_default_zurueck(tmp_path):
    w, panel, daten = _fenster(tmp_path, kopplung="Vanilla")
    w._on_coupling_requested("")
    profiles = tmp_path / "inst" / ".profiles"
    assert daten["default_coupling"] == ""
    assert w._swap_profile_settings.call_args.args[:2] == (
        profiles / "Vanilla", profiles / "Default")
    panel.set_instance_path.assert_called_with(tmp_path / "inst", profile_name="Default")
    panel.set_start_target.assert_called_with("")


def test_koppeln_in_anderem_profil_laesst_das_spiel_in_ruhe(tmp_path):
    w, panel, daten = _fenster(tmp_path, profil="Survival")
    w._on_coupling_requested("Vanilla")
    assert daten["default_coupling"] == "Vanilla"
    panel.silent_purge.assert_not_called()
    panel.set_instance_path.assert_not_called()
    panel.set_start_target.assert_called_with("")      # Knopf: nur in Default


def test_unbekanntes_profil_wird_nicht_gekoppelt(tmp_path):
    w, _, daten = _fenster(tmp_path)
    w._on_coupling_requested("Default")
    w._on_coupling_requested("Gibtsnicht")
    assert daten["default_coupling"] == ""


def test_waehrend_das_spiel_laeuft_wird_nicht_gekoppelt(tmp_path):
    w, panel, daten = _fenster(tmp_path)
    w._refuse_while_game_runs = lambda _t: True
    w._on_coupling_requested("Vanilla")
    assert daten["default_coupling"] == ""
    panel.silent_purge.assert_not_called()


def test_umbenennen_nimmt_die_kopplung_mit(tmp_path):
    w, _, daten = _fenster(tmp_path, kopplung="Vanilla")
    w._coupling_profile_renamed("Survival", "Hart")
    assert daten["default_coupling"] == "Vanilla"
    w._coupling_profile_renamed("Vanilla", "Vanilla 2")
    assert daten["default_coupling"] == "Vanilla 2"


def test_loeschen_loest_die_kopplung(tmp_path):
    w, _, daten = _fenster(tmp_path, kopplung="Vanilla")
    w._coupling_profile_deleted("Survival")
    assert daten["default_coupling"] == "Vanilla"
    w._coupling_profile_deleted("Vanilla")
    assert daten["default_coupling"] == ""


@pytest.mark.parametrize("war_an, vorher, nachher", [
    (False, "Default", "Vanilla"),   # Trennung eingeschaltet
    (True, "Vanilla", "Default"),    # Trennung ausgeschaltet
])
def test_trennung_umschalten(tmp_path, war_an, vorher, nachher):
    w, panel, _ = _fenster(tmp_path, getrennt=not war_an, kopplung="Vanilla")
    w._coupling_after_separation(war_an)
    profiles = tmp_path / "inst" / ".profiles"
    assert w._swap_profile_settings.call_args.args[:2] == (
        profiles / vorher, profiles / nachher)
    panel.set_instance_path.assert_called_with(tmp_path / "inst", profile_name=nachher)


def test_ohne_trennung_kein_koppeln_im_menue(tmp_path):
    w, _, _ = _fenster(tmp_path, getrennt=False, kopplung="Vanilla")
    w._refresh_coupling_ui()
    w._profile_bar.set_default_coupling.assert_called_with("", None)


@pytest.mark.parametrize("keep, gekoppelt, raus", [
    (True, True, True), (True, False, False), (False, True, False)])
def test_dauer_deploy_nach_dem_koppeln(tmp_path, keep, gekoppelt, raus):
    w, panel, _ = _fenster(tmp_path, kopplung="Vanilla" if not gekoppelt else "")
    w.keeps_mods_deployed = lambda: keep
    w._on_coupling_requested("Vanilla" if gekoppelt else "")
    assert panel.silent_deploy.called is raus


# ── Speichern ──────────────────────────────────────────────────────

def test_kopplung_wird_in_der_instanz_gespeichert(tmp_path):
    from anvil.core.instance_manager import InstanceManager
    im = InstanceManager.__new__(InstanceManager)
    im._base = tmp_path
    (tmp_path / "Spiel").mkdir()
    (tmp_path / "Spiel" / ".anvil.ini").write_text("[General]\ngame_name=Spiel\n")
    im.save_instance("Spiel", {"default_coupling": "Vanilla"})
    assert im.load_instance("Spiel")["default_coupling"] == "Vanilla"


# ── Anzeige ────────────────────────────────────────────────────────

def test_langer_name_wird_gekuerzt():
    from PySide6.QtWidgets import QLabel
    from anvil.widgets.coupling_menu import coupling_label
    lbl = QLabel()
    kurz = coupling_label("Vanilla", lbl)
    lang = coupling_label("Mein sehr langes Profil mit ganz viel Text", lbl)
    assert kurz.endswith("Vanilla") and "…" not in kurz
    assert lang.endswith("…")
    assert coupling_label("", lbl) == ""


def test_menue_eintraege():
    from PySide6.QtWidgets import QMenu
    from anvil.widgets.coupling_menu import add_coupling_actions
    menu = QMenu()
    aktionen = add_coupling_actions(menu, "Vanilla", ["Vanilla", "Survival"])
    werte = sorted(aktionen.values())
    assert werte == ["", "Survival", "Vanilla"]          # "" = lösen
    gehakt = [a.text() for a, n in aktionen.items() if a.isChecked()]
    assert gehakt == ["Vanilla"]
    menu2 = QMenu()
    assert "" not in add_coupling_actions(menu2, "", ["Vanilla"]).values()


def test_texte_in_allen_sprachen():
    import json
    for datei in (Path(__file__).parent.parent / "anvil" / "locales").glob("*.json"):
        d = json.loads(datei.read_text(encoding="utf-8"))
        for k in ("couple_with", "uncouple", "coupled_to", "coupled_tooltip",
                  "couple_title", "couple_question"):
            assert d["profile"][k], (datei.name, k)
        assert "{name}" in d["profile"]["coupled_to"]
        assert d["game_panel"]["check_in"]
        assert d["game_panel"]["default_uncoupled_text"]


# ── Im echten Fenster, beide Aufbauten ────────────────────────────

_INSTANZ = """
import json
from pathlib import Path
spiel = Path.home() / "spiel"
(spiel / "bin" / "x64").mkdir(parents=True, exist_ok=True)
(spiel / "bin" / "x64" / "Cyberpunk2077.exe").write_bytes(b"MZ")
plugin = fenster.plugin_loader.get_game("cyberpunk2077")
plugin.setGamePath(spiel)
im = fenster.instance_manager
inst = im.create_instance(plugin, "Test")
(inst / ".mods" / "Alpha").mkdir()
(inst / ".profiles" / "modlist.txt").write_text("+Alpha\\n", encoding="utf-8")
for p in ("Vanilla", "Mein sehr langes Profil mit ganz viel Text"):
    (inst / ".profiles" / p).mkdir()
    (inst / ".profiles" / p / "active_mods.json").write_text("[]")
daten = im.load_instance("Test")
daten["separate_profiles"] = True
daten["use_main_profile"] = False
im.save_instance("Test", daten)
im.set_current_instance("Test")
fenster.switch_instance("Test")
app.processEvents()
"""


def test_hauptfenster_sieht_kein_echtes_spiel(hauptfenster_prozess):
    """Ein echtes Spiel auf dem Rechner darf die Fenster-Tests nicht
    beeinflussen: sonst öffnet sich „Spiel läuft noch“ und der Test hängt.
    Die Attrappe trägt einen eigenen Namen, damit ein echtes Anvil sie nie
    für Cyberpunk hält."""
    import shutil
    import subprocess
    import time
    from anvil.core.game_process import scan_proc_for_game

    sleep = shutil.which("sleep")
    if not sleep:
        pytest.skip("kein sleep")
    falsch = subprocess.Popen(["anviltestspiel.exe", "infinity"], executable=sleep)
    try:
        for _ in range(50):
            if scan_proc_for_game(None, "anviltestspiel.exe") is not None:
                break
            time.sleep(0.1)
        else:
            pytest.skip("Attrappe des Spiels wird nicht erkannt")
        ergebnis = hauptfenster_prozess(_INSTANZ + """
plugin.GameBinary = "bin/x64/anviltestspiel.exe"
plugin.GameSteamId = None
ergebnis["laeuft"] = fenster._game_panel.is_game_running()
""")
    finally:
        falsch.kill()
        falsch.wait()
    assert ergebnis["laeuft"] is False


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_im_hauptfenster(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess(_INSTANZ + """
bar = fenster._profile_bar
panel = fenster._game_panel
ergebnis["vorher"] = [bar.coupling_text(), panel._start_target, panel._current_profile_name]
fenster._on_coupling_requested("Vanilla")
app.processEvents()
ergebnis["gekoppelt"] = [bar.coupling_text(), panel._start_target, panel._current_profile_name,
                         im.load_instance("Test").get("default_coupling")]
fenster._on_profile_changed("Vanilla")
app.processEvents()
ergebnis["in_vanilla"] = [panel._start_target, panel._current_profile_name]
fenster._on_profile_changed("Default")
app.processEvents()
ergebnis["zurueck"] = [panel._start_target, panel._current_profile_name]
fenster._on_coupling_requested("Mein sehr langes Profil mit ganz viel Text")
app.processEvents()
ergebnis["lang"] = [bar.coupling_text().endswith("…"), panel.start_text() == "Check-in"]
fenster._on_profile_renamed("Mein sehr langes Profil mit ganz viel Text", "Kurz")
app.processEvents()
ergebnis["umbenannt"] = [bar.coupling_text(), panel._current_profile_name]
fenster._on_profile_deleted("Kurz")
app.processEvents()
ergebnis["geloescht"] = [bar.coupling_text(), panel._start_target, panel._current_profile_name,
                         im.load_instance("Test").get("default_coupling")]
""", design=design)
    assert ergebnis["vorher"] == ["", "", "Default"]
    assert ergebnis["gekoppelt"] == ["→ Vanilla", "Vanilla", "Vanilla", "Vanilla"]
    assert ergebnis["in_vanilla"] == ["", "Vanilla"]
    assert ergebnis["zurueck"] == ["Vanilla", "Vanilla"]
    assert ergebnis["lang"] == [True, True]
    assert ergebnis["umbenannt"] == ["→ Kurz", "Kurz"]
    assert ergebnis["geloescht"] == ["", "", "Default", ""]


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_gespeicherte_kopplung_beim_laden_und_trennung_aus(hauptfenster_prozess, design):
    instanz = _INSTANZ.replace(
        'daten["separate_profiles"] = True\ndaten["use_main_profile"] = False\n',
        'daten["separate_profiles"] = True\ndaten["use_main_profile"] = False\ndaten["default_coupling"] = "Vanilla"\n')
    ergebnis = hauptfenster_prozess(instanz + """
bar = fenster._profile_bar
panel = fenster._game_panel
ergebnis["geladen"] = [bar.coupling_text(), panel._start_target, panel._current_profile_name]
daten = im.load_instance("Test")
daten["separate_profiles"] = False
im.save_instance("Test", daten)
fenster._apply_separation_change(True)
app.processEvents()
ergebnis["ohne_trennung"] = [bar.coupling_text(), panel._start_target,
                             panel._current_profile_name, bar._coupling_choices]
daten["separate_profiles"] = True
daten["use_main_profile"] = False
im.save_instance("Test", daten)
fenster._apply_separation_change(False)
app.processEvents()
ergebnis["wieder_an"] = [bar.coupling_text(), panel._current_profile_name]
""", design=design)
    assert ergebnis["geladen"] == ["→ Vanilla", "Vanilla", "Vanilla"]
    assert ergebnis["ohne_trennung"] == ["", "", "Default", None]
    assert ergebnis["wieder_an"] == ["→ Vanilla", "Vanilla"]


@pytest.mark.parametrize("war_an, raus", [(False, False), (True, True)])
def test_trennung_umschalten_ohne_kopplung_mit_dauer_deploy(tmp_path, war_an, raus):
    # Trennung an: die eben noch ausgerollte Sammlung muss raus und bleibt draußen.
    # Trennung aus: Default ist wieder ein Spielprofil und geht raus.
    w, panel, _ = _fenster(tmp_path, getrennt=not war_an)
    w.keeps_mods_deployed = lambda: True
    w._coupling_after_separation(war_an)
    panel.silent_purge.assert_called_once()
    assert panel.silent_deploy.called is raus


def test_verwaiste_kopplung_wird_nicht_geerbt(tmp_path):
    # Vanilla wurde außerhalb von Anvil gelöscht, die Kopplung steht noch da
    w, _, daten = _fenster(tmp_path, kopplung="Vanilla", profile=("Default", "Survival"))
    assert w._coupled_profile() == ""
    w._coupling_profile_deleted("Vanilla")      # so ruft es auch das Anlegen auf
    assert daten["default_coupling"] == ""


def test_tooltip_hat_programm_und_profil():
    from anvil.widgets.game_panel import GamePanel
    panel = GamePanel()
    panel._executables = [{"name": "Cyberpunk 2077"}, {"name": "REDprelauncher"}]
    panel._selected_exe_index = 0
    panel.set_start_target("Mein sehr langes Profil mit ganz viel Text")
    tip = panel._start_btn.toolTip()
    assert "Cyberpunk 2077" in tip and "Mein sehr langes Profil mit ganz viel Text" in tip
    panel._on_exe_selected(1)
    tip = panel._start_btn.toolTip()
    assert "REDprelauncher" in tip and "Mein sehr langes Profil mit ganz viel Text" in tip
    panel.set_start_target("")
    tip = panel._start_btn.toolTip()
    assert "REDprelauncher" in tip and "Mein sehr" not in tip


_ZWEI_SPIELE = _INSTANZ.replace('im.set_current_instance("Test")\nfenster.switch_instance("Test")\n', "") + """
daten = im.load_instance("Test")
daten["default_coupling"] = "Vanilla"
im.save_instance("Test", daten)
plugin2 = fenster.plugin_loader.get_game("cyberpunk2077")
erst = im.create_instance(plugin2, "Erst")
im.set_current_instance("Erst")
fenster.switch_instance("Erst")
app.processEvents()
"""


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_spielwechsel_nimmt_die_kopplung_des_neuen_spiels(hauptfenster_prozess, design):
    ergebnis = hauptfenster_prozess(_ZWEI_SPIELE + """
bar = fenster._profile_bar
panel = fenster._game_panel
def stand():
    return [bar.coupling_text(), panel._start_target, panel._current_profile_name,
            fenster._coupled_profile()]
ergebnis["erst"] = stand()
fenster.switch_instance("Test")          # .current zeigt beim Laden noch auf „Erst“
app.processEvents()
ergebnis["test"] = stand()
fenster.switch_instance("Erst")
app.processEvents()
ergebnis["zurueck"] = stand()
if hasattr(bar, "_tab_container"):
    fenster.switch_instance("Test")
    app.processEvents()
    ergebnis["breite"] = bar._tab_container.maximumWidth() >= bar._tabs_widget.sizeHint().width()
""", design=design)
    assert ergebnis["erst"] == ["", "", "Default", ""]
    assert ergebnis["test"] == ["→ Vanilla", "Vanilla", "Vanilla", "Vanilla"]
    assert ergebnis["zurueck"] == ["", "", "Default", ""]
    assert ergebnis.get("breite", True) is True


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_verwaist_breite_und_kein_spiel(hauptfenster_prozess, design):
    instanz = _INSTANZ.replace(
        'daten["separate_profiles"] = True\ndaten["use_main_profile"] = False\n',
        'daten["separate_profiles"] = True\ndaten["use_main_profile"] = False\ndaten["default_coupling"] = "Weg"\n')
    ergebnis = hauptfenster_prozess(instanz + """
bar = fenster._profile_bar
panel = fenster._game_panel
# „Weg“ gibt es nicht: ein Profil, das so umbenannt wird, erbt die Kopplung nicht
fenster._on_profile_renamed("Vanilla", "Weg")
app.processEvents()
ergebnis["geerbt"] = [bar.coupling_text(), im.load_instance("Test").get("default_coupling")]
fenster._on_coupling_requested("Weg")
app.processEvents()
if hasattr(bar, "_tab_container"):
    ergebnis["breite"] = bar._tab_container.maximumWidth() >= bar._tabs_widget.sizeHint().width()
ergebnis["gekoppelt"] = [bar.coupling_text(), panel._start_target]
fenster._teardown_current_instance(next_instance="")
fenster._apply_instance("")
app.processEvents()
ergebnis["kein_spiel"] = [bar.coupling_text(), panel._start_target, bar._coupling_choices]
""", design=design)
    assert ergebnis["geerbt"] == ["", ""]
    assert ergebnis.get("breite", True) is True
    assert ergebnis["gekoppelt"] == ["→ Weg", "Weg"]
    assert ergebnis["kein_spiel"] == ["", "", None]


@pytest.mark.parametrize("design", ["Anvil Dunkel", "Anvil Cyberpunk"])
def test_knopf_aktiv_und_programmname(hauptfenster_prozess, design):
    # Knopf heißt immer „Check-in“; welches Profil startet, steht im Tooltip.
    # „AKTIV“ fehlt an Default, sobald die Profile getrennt sind.
    ergebnis = hauptfenster_prozess(_INSTANZ + """
bar = fenster._profile_bar
panel = fenster._game_panel
def aktiv():
    karte = next((k for k in getattr(bar, "_tabs", []) if k.text() == "Default"), None)
    return karte.badge_visible() if karte is not None and hasattr(karte, "badge_visible") else None
ergebnis["getrennt"] = [panel.start_text(), aktiv()]
fenster._on_coupling_requested("Vanilla")
app.processEvents()
ergebnis["gekoppelt"] = [panel.start_text(), "Vanilla" in panel._start_btn.toolTip(), aktiv()]
fenster._on_profile_changed("Vanilla")
app.processEvents()
fenster._on_profile_changed("Default")
app.processEvents()
ergebnis["zurueck"] = aktiv()
if hasattr(bar, "_select_profile"):      # Klick auf die Karte, vor jedem Neuaufbau
    bar._select_profile("Vanilla")
    bar._select_profile("Default")
ergebnis["klick"] = aktiv()
daten = im.load_instance("Test")
daten["separate_profiles"] = False
im.save_instance("Test", daten)
fenster._refresh_coupling_ui()
app.processEvents()
ergebnis["zusammen"] = [panel.start_text(), aktiv()]
ergebnis["hinweis"] = hasattr(panel, "_exe_hint")
seite = getattr(fenster, "_side_settings_btn", None)
ergebnis["zahnrad"] = seite is not None and "⚙" in seite.text()
""", design=design)
    cyber = design == "Anvil Cyberpunk"
    assert ergebnis["getrennt"] == ["Check-in", False if cyber else None]
    assert ergebnis["gekoppelt"] == ["Check-in", True, False if cyber else None]
    assert ergebnis["zurueck"] == ergebnis["klick"] == (False if cyber else None)
    assert ergebnis["zusammen"] == ["Check-in", True if cyber else None]
    assert ergebnis["hinweis"] is False
    assert ergebnis["zahnrad"] is False


def test_kopplung_ist_gruen():
    qss = (Path(__file__).parent.parent / "anvil" / "styles" / "modern"
           / "anvil-modern.qss").read_text(encoding="utf-8")
    block = qss[qss.index("#profileCoupling {"):]
    assert block[:block.index(";")] == "#profileCoupling {\n  color: {{ok}}"


# ── Koppeln richtet die Reihenfolge aus ───────────────────────────────

def test_koppeln_richtet_vor_dem_ausrollen_aus(tmp_path):
    w, panel, _ = _fenster(tmp_path)
    ablauf = []
    w._align_coupled = lambda **k: ablauf.append(("ausrichten", k)) or "Vanilla"
    panel.silent_purge.side_effect = lambda: ablauf.append("abraeumen")
    w._on_coupling_requested("Vanilla")
    # Beim Koppeln wird immer gesichert, nicht nur beim ersten Mal
    assert ablauf[:2] == [("ausrichten", {"backup": True}), "abraeumen"]


def test_koppeln_mit_offenem_zielprofil_zieht_liste_und_spiel_nach(tmp_path):
    w, _, _ = _fenster(tmp_path, profil="Vanilla")
    w._align_coupled = lambda **_k: "Vanilla"
    w._follow_order_on_disk = mock.Mock()
    w._refresh_shared_view = mock.Mock()
    w._schedule_redeploy = mock.Mock()
    w._on_coupling_requested("Vanilla")
    w._follow_order_on_disk.assert_called_once()
    w._refresh_shared_view.assert_called_once()
    w._schedule_redeploy.assert_called_once()


def test_loesen_richtet_nichts_aus(tmp_path):
    w, _, _ = _fenster(tmp_path, kopplung="Vanilla")
    w._align_coupled = mock.Mock(return_value="")
    w._on_coupling_requested("")
    w._align_coupled.assert_not_called()
