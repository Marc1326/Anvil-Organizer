"""Mod-Handy: Anvil fragt einmal, richtet ein, startet es nur mit Cyberpunk und meldet den Zustand."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QPushButton

from anvil._mainwindow import phone_helper as window_part
from anvil.core import phone_helper as core
from anvil.core import phone_setup

LOCALES = Path(core.__file__).parents[1] / "locales"


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "anvil_base_paths", lambda: SimpleNamespace(base=tmp_path))
    monkeypatch.setattr(core, "_direct", False)
    gerufen = []
    prozess = SimpleNamespace(code=None, gewartet=[])
    prozess.poll = lambda: prozess.code
    prozess.wait = lambda timeout: prozess.gewartet.append(timeout)
    monkeypatch.setattr(core, "host_popen", lambda cmd, **k: gerufen.append(cmd) or prozess)
    (tmp_path / "handy").mkdir()
    (tmp_path / "handy" / "handy.py").write_text("")
    for *_, ziel, beweis in phone_setup.PARTS:
        datei = tmp_path / "handy" / ziel / beweis
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.touch()
    return SimpleNamespace(pfad=tmp_path / "handy", gerufen=gerufen, prozess=prozess)


class _Uhr:
    def __init__(self, *_):
        self.an = False
        self.timeout = SimpleNamespace(connect=lambda f: None)

    def setInterval(self, ms):
        pass

    def start(self):
        self.an = True

    def stop(self):
        self.an = False


@pytest.fixture
def fenster(ordner, tmp_path, monkeypatch):
    monkeypatch.setattr(window_part, "QTimer", _Uhr)
    monkeypatch.setattr(window_part, "tr", lambda key, **w: f"{key}|{w.get('reason', '')}")
    f = window_part._PhoneHelperMixin()
    f.toasts = []
    monkeypatch.setattr(window_part, "Toast", lambda parent, text, duration: parent.toasts.append(text))
    f._current_plugin = SimpleNamespace(GameShortName="cyberpunk2077", GameBinary="Spiel.exe", GameLauncher="Vor.exe",
                                        protonPrefix=lambda: tmp_path / "1091500" / "pfx")
    f._current_game_path = tmp_path / "Cyberpunk 2077"
    f._game_panel = SimpleNamespace(launched_binary="")
    f._game_running = False
    f._current_mod_entries = []
    return f


def _zustand(ordner, lauf, zustand, grund=""):
    (ordner.pfad / "status.json").write_text(json.dumps({"lauf": lauf, "zustand": zustand, "grund": grund}))


def test_start_uebergibt_spiel_und_proton_ordner(fenster, ordner, tmp_path):
    fenster._phone_game_started()
    (cmd,) = ordner.gerufen
    assert cmd[-4:] == [str(ordner.pfad / "handy.py"), "start",
                        str(tmp_path / "Cyberpunk 2077"), str(tmp_path / "1091500")]
    assert f"HANDY_LAUF={fenster._phone_run}" in cmd
    assert fenster._phone_timer.an


def test_anderes_spiel_startet_nichts(fenster, ordner):
    fenster._current_plugin.GameShortName = "skyrimspecialedition"
    fenster._phone_game_started()
    assert ordner.gerufen == []


@pytest.mark.parametrize("programm, startet", [("", 1), ("Spiel.exe", 1), ("Vor.exe", 1), ("tools/redMod.exe", 0)])
def test_werkzeug_ist_nicht_das_spiel(fenster, ordner, programm, startet):
    fenster._game_panel.launched_binary = programm
    fenster._phone_game_started()
    assert len(ordner.gerufen) == startet


@pytest.mark.parametrize("zuletzt, text", [
    ("", "toast.phone_failed"), ("wartet", "toast.phone_failed"), ("laeuft", "toast.phone_lost")])
def test_skript_weg_ohne_abschied(fenster, ordner, zuletzt, text):
    fenster._phone_game_started()
    if zuletzt:
        _zustand(ordner, fenster._phone_run, zuletzt)
        fenster._phone_poll()
    ordner.prozess.code = 1
    fenster._phone_poll()
    assert fenster.toasts[-1].startswith(text) and not fenster._phone_timer.an


def test_aufraeumen_vor_dem_abhaengen_wartet_kurz(fenster, ordner):
    fenster._phone_clean_up()
    assert ordner.gerufen[0][-1] == "zurueck" and ordner.prozess.gewartet == [window_part.CLEAN_UP_S]
    fenster._current_plugin.GameShortName = "witcher3"
    fenster._phone_clean_up()
    assert len(ordner.gerufen) == 1


def test_ohne_proton_ordner_startet_nichts(fenster, ordner):
    fenster._current_plugin.protonPrefix = lambda: None
    fenster._phone_game_started()
    assert ordner.gerufen == []


def _nicht_eingerichtet(ordner):
    (ordner.pfad / "python" / "python312.dll").unlink()


def _mod(wo):
    datei = wo / core.COMPANION
    datei.parent.mkdir(parents=True)
    datei.touch()
    return SimpleNamespace(enabled=True, install_path=wo)


def test_nicht_eingerichtet_startet_nichts(fenster, ordner, tmp_path):
    _nicht_eingerichtet(ordner)
    fenster._phone_game_started()
    assert ordner.gerufen == [] and fenster.toasts == []
    _mod(tmp_path / "Cyberpunk 2077")
    fenster._phone_game_started()
    assert ordner.gerufen == [] and fenster.toasts == ["phone.not_set_up|"]
    phone_setup.decline()
    fenster._phone_game_started()
    assert len(fenster.toasts) == 1


def test_ohne_ordner_raeumt_nichts_auf(ordner):
    (ordner.pfad / "handy.py").unlink()
    core.clean_up()
    assert ordner.gerufen == []


def test_start_bringt_das_skript_auf_stand(fenster, ordner):
    fenster._phone_game_started()
    for name in core._FILES:
        assert (ordner.pfad / name).read_bytes() == (core._SOURCE / name).read_bytes()


@pytest.fixture
def gefragt(fenster, ordner, monkeypatch):
    _nicht_eingerichtet(ordner)
    monkeypatch.setattr(window_part, "QApplication", SimpleNamespace(activeModalWidget=lambda: None))
    fragen = []
    antwort = SimpleNamespace(wert=window_part.QMessageBox.StandardButton.No, fragen=fragen, installiert=[])
    monkeypatch.setattr(window_part.QMessageBox, "question", lambda *a: fragen.append(a) or antwort.wert)
    monkeypatch.setattr(window_part.PhoneAllowDialog, "ask", lambda parent: fragen.append(
        (parent, "", "phone.allow")) or antwort.wert == window_part.QMessageBox.StandardButton.Yes)
    fenster._phone_install = lambda: antwort.installiert.append(1)
    return antwort


def test_fragt_nur_wenn_die_mod_an_ist_und_nur_einmal(fenster, gefragt, tmp_path):
    fenster._phone_offer()
    mod = _mod(tmp_path / "Handy-Mod")
    mod.enabled = False
    fenster._current_mod_entries = [SimpleNamespace(enabled=True, install_path=None), mod]
    fenster._phone_offer()
    assert gefragt.fragen == []
    mod.enabled = True
    fenster._phone_offer()
    fenster._phone_asked = False                 # nächster Anvil-Start
    fenster._phone_offer()
    assert len(gefragt.fragen) == 1 and gefragt.installiert == []
    assert fenster._phone_wants_setup(mod)       # Rechtsklick geht weiter


def test_ja_richtet_ein(fenster, gefragt, tmp_path):
    gefragt.wert = window_part.QMessageBox.StandardButton.Yes
    fenster._current_mod_entries = [_mod(tmp_path / "Handy-Mod")]
    fenster._phone_offer()
    fenster._phone_offer()                       # nach einem Netzfehler nicht gleich wieder
    assert gefragt.installiert == [1] and not phone_setup.declined()


@pytest.mark.parametrize("stoert", ["fenster_offen", "spiel_laeuft", "anderes_spiel"])
def test_fragt_nicht_dazwischen(fenster, gefragt, tmp_path, monkeypatch, stoert):
    fenster._current_mod_entries = [_mod(tmp_path / "Handy-Mod")]
    if stoert == "fenster_offen":
        monkeypatch.setattr(window_part, "QApplication", SimpleNamespace(activeModalWidget=lambda: 1))
    elif stoert == "spiel_laeuft":
        fenster._game_running = True
    else:
        fenster._current_plugin.GameShortName = "witcher3"
    fenster._phone_offer()
    assert gefragt.fragen == []


@pytest.mark.parametrize("ja, geladen", [(True, True), (True, False), (False, True), (False, False)])
def test_direkt_fragt_einmal_und_laedt_nichts(fenster, gefragt, ordner, tmp_path, monkeypatch, ja, geladen):
    monkeypatch.setattr(core, "_direct", True)
    if geladen:
        (ordner.pfad / "python" / "python312.dll").touch()
    knopf = window_part.QMessageBox.StandardButton
    gefragt.wert = knopf.Yes if ja else knopf.No
    mod = _mod(tmp_path / "Handy-Mod")
    fenster._current_mod_entries = [mod]
    fenster._phone_offer()
    fenster._phone_asked = False                 # nächster Anvil-Start
    fenster._phone_offer()
    texte = [f[2].split("|")[0] for f in gefragt.fragen]
    # „Nein“ lässt den Weg über Proton offen, gefragt wird aber nur einmal
    assert texte == ["phone.allow"] + ([] if ja or geladen else ["phone.setup_text"])
    assert gefragt.installiert == []
    assert core.direct_allowed() is ja and phone_setup.ready() is (ja or geladen)
    assert fenster._phone_wants_setup(mod) is not ja and fenster._phone_runs_direct(mod) is ja
    assert not phone_setup.ask_direct()
    if ja:
        fenster._phone_forbid()
        assert not core.direct_allowed() and phone_setup.ready() is geladen
    fenster._phone_ask()                         # Rechtsklick fragt wieder
    assert gefragt.fragen[len(texte)][2].startswith("phone.allow")


def test_fenster_erlaubt_nur_mit_klick_auf_erlauben():
    app = QApplication.instance() or QApplication([])  # noqa: F841
    def druecken(name):
        d = window_part.PhoneAllowDialog()
        d.findChild(QPushButton, name).click()
        return d.result()
    assert druecken("phoneAllowYes") == 1 and druecken("phoneAllowNo") == 0
    d = window_part.PhoneAllowDialog()
    assert d.findChild(QPushButton, "phoneAllowNo").isDefault()      # Enter
    assert not d.findChild(QPushButton, "phoneAllowYes").autoDefault()


def test_fragt_auch_ohne_aenderung_an_der_liste():
    """Wer das Handy schon eingerichtet hat, soll die neue Frage beim Öffnen sehen."""
    from anvil._mainwindow import instances
    quelle = Path(instances.__file__).read_text(encoding="utf-8")
    assert "QTimer.singleShot(1500, self._phone_offer)" in quelle


def test_direkt_schief_gegangen_nimmt_den_alten_weg(ordner, monkeypatch):
    monkeypatch.setattr(core, "_direct", True)
    phone_setup.allow_direct()
    (ordner.pfad / "python" / "python312.dll").unlink()
    assert phone_setup.ready()
    (ordner.pfad / "direkt-schief").touch()
    assert not phone_setup.ready()
    (ordner.pfad / "nativ.py").write_text("alt")
    core.refresh()                               # neue Anvil-Fassung
    assert phone_setup.ready()


def test_neue_anvil_fassung_versucht_es_von_selbst_wieder(fenster, gefragt, ordner, tmp_path, monkeypatch):
    phone_setup.allow_direct()
    (ordner.pfad / "direkt-schief").touch()
    (ordner.pfad / "nativ.py").write_text("alt")
    monkeypatch.setattr(core, "_direct", None)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "niri")
    ordner.prozess.wait = lambda timeout: 0
    fenster._current_mod_entries = [_mod(tmp_path / "Handy-Mod")]
    fenster._phone_offer()
    assert gefragt.fragen == [] and phone_setup.ready()


@pytest.mark.parametrize("erlaubt", [True, False])
def test_langsame_pruefung_nimmt_die_erlaubnis_nicht_weg(ordner, monkeypatch, erlaubt):
    if erlaubt:
        phone_setup.allow_direct()

    def zu_langsam(timeout):
        raise core.subprocess.TimeoutExpired("python3", timeout)
    ordner.prozess.wait = zu_langsam
    monkeypatch.setattr(core, "_direct", None)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "niri")
    assert core.direct_possible() is erlaubt


def test_direkt_wird_nur_einmal_geprueft(ordner, monkeypatch):
    monkeypatch.setattr(core, "_direct", None)
    ordner.prozess.wait = lambda timeout: 0
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "niri")
    assert core.direct_possible() and core.direct_possible()
    assert [c[-1] for c in ordner.gerufen] == ["pruefen"]
    monkeypatch.setattr(core, "_direct", None)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    assert not core.direct_possible() and len(ordner.gerufen) == 1


@pytest.fixture
def quelle(tmp_path, monkeypatch):
    """Kleine Archive auf der Platte statt der echten von python.org und pypi.org."""
    monkeypatch.setattr(core, "anvil_base_paths", lambda: SimpleNamespace(base=tmp_path / "neu"))
    teile = []
    for nummer, (*_, ziel, beweis) in enumerate(phone_setup.PARTS):
        archiv = tmp_path / f"{nummer}.zip"
        with zipfile.ZipFile(archiv, "w") as z:
            z.writestr(beweis, "x")
            if ziel == "python":
                z.writestr("python312._pth", "python312.zip\r\n.")
        daten = archiv.read_bytes()
        teile.append((archiv.as_uri(), len(daten), hashlib.sha256(daten).hexdigest(), ziel, beweis))
    monkeypatch.setattr(phone_setup, "PARTS", tuple(teile))
    return teile


def test_einrichten_bei_einem_frischen_nutzer(quelle):
    assert not phone_setup.ready()
    phone_setup.decline()
    stand = []
    phone_setup.install(lambda *a: stand.append(a), lambda: False)
    wo = core.base_folder()
    assert phone_setup.ready() and not phone_setup.declined() and stand[-1][0] == stand[-1][1]
    assert (wo / "python" / "python312._pth").read_text().split() == ["python312.zip", ".", "..\\pakete"]
    assert (wo / "handy.py").is_file() and not (wo / ".neu").exists()


@pytest.mark.parametrize("fall, fehler", [
    ("pruefsumme", phone_setup.BadDownload), ("zu_gross", phone_setup.BadDownload),
    ("kein_netz", OSError), ("abbruch", phone_setup.Stopped)])
def test_einrichten_schlaegt_sauber_fehl(quelle, monkeypatch, fall, fehler):
    adresse, groesse, summe, *rest = quelle[-1]
    neu = {"pruefsumme": (adresse, groesse, "0" * 64), "zu_gross": (adresse, groesse - 1, summe),
           "kein_netz": (adresse + "-weg", groesse, summe), "abbruch": (adresse, groesse, summe)}[fall]
    monkeypatch.setattr(phone_setup, "PARTS", (*quelle[:-1], (*neu, *rest)))
    with pytest.raises(fehler):
        phone_setup.install(lambda *_: None, lambda: fall == "abbruch")
    assert not phone_setup.ready() and not (core.base_folder() / ".neu").exists()
    assert not (core.base_folder() / "python").exists()


@pytest.fixture
def skript():
    spec = importlib.util.spec_from_file_location("handy_skript", core._SOURCE / "handy.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


@pytest.mark.parametrize("text", [
    "", 'output "DP-1" {\n    scale 1.0\n}\n', 'output "DP-1" { scale 1.0; }\n',
    '    output "acme x 7" {\n}', '// output "DP-1" {\n'])
def test_niri_nach_dem_spiel_wieder_gleich(skript, text):
    neu = skript.mit_handy({"config": text}, ["DP-1", "Acme X 7"])["config"]
    assert neu.count("gaps 0") == 1 and "V's API Overlay" in neu
    assert len([z for z in neu.splitlines() if z.strip().lower().startswith("output ")]) == 1
    assert skript.ohne_handy(neu) == text
    assert skript.mit_handy({"config": neu}, ["DP-1", "Acme X 7"])["config"] == neu


def test_niri_eigenes_layout_bleibt_unberuehrt(skript):
    text = 'output "DP-1" {\n    layout { gaps 3; }\n}\noutput "DP-2" {\n}\n'
    neu = skript.mit_handy({"config": text}, ["DP-1"])["config"]
    assert neu.startswith(text) and "gaps 0" not in neu and "steam_app_1091500" in neu
    assert skript.ohne_handy(neu) == text
    eine_zeile = 'output "DP-1" { scale 1.0; layout { gaps 3; } }\n'
    assert "gaps 0" not in skript.mit_handy({"config": eine_zeile}, ["DP-1"])["config"]
    assert "gaps 0" in skript.mit_handy({"config": text}, ["DP-2"])["config"]
    assert "gaps 0" not in skript.mit_handy({"config": ""}, ["DP-2"], breit=False)["config"]


def test_zeilenenden_bleiben(skript, tmp_path):
    datei = tmp_path / "a.kdl"
    datei.write_bytes(b"a\r\nb\r\n")
    skript.schreibe(str(datei), skript.lies(str(datei)))
    assert datei.read_bytes() == b"a\r\nb\r\n"


def test_proton_auch_unter_einem_ordner_namens_files(skript, tmp_path):
    proton = tmp_path / "files" / "Proton 11"
    proton.mkdir(parents=True)
    (proton / "proton").touch()
    (tmp_path / "config_info").write_text(f"11\n{proton}/files/share/fonts/\n")
    assert skript.proton_von(str(tmp_path)) == f"{proton}/proton"


def test_steam_im_flatpak_startet_kein_zweites_wine(skript, monkeypatch):
    assert skript.gleicher_rechner(os.getpid())
    monkeypatch.setattr(skript, "gleicher_rechner", lambda pid: False)
    with pytest.raises(RuntimeError, match="sandbox"):
        skript.handy_an(1, "", "")


def test_niri_findet_den_monitor_in_eingebundenen_dateien(skript, tmp_path, monkeypatch):
    (tmp_path / "teile").mkdir()
    (tmp_path / "config.kdl").write_text('// include "weg.kdl"\ninclude "teile/schirm.kdl"\ninclude "fehlt.kdl"\n')
    (tmp_path / "teile" / "schirm.kdl").write_text('output "HDMI-A-1" {\n}\n')
    monkeypatch.setattr(skript, "NIRI_CONFIG", str(tmp_path / "config.kdl"))
    dateien = skript.niri_dateien()
    assert [Path(p).name for p in dateien] == ["config.kdl", "schirm.kdl"]
    neu = skript.mit_handy({p: skript.lies(p) for p in dateien}, ["HDMI-A-1"])
    assert "gaps 0" in neu[dateien[1]] and "gaps 0" not in neu[dateien[0]]


def test_kein_fremdes_programm_verliert_den_fokus(skript):
    x11, niri = skript.Lauf("", ""), skript.NiriLauf("", "")
    browser, handy = {"app_id": "firefox"}, {"app_id": skript.HANDY_APP}
    for lauf in (x11, niri):
        assert lauf.darf_holen(handy, "0") and not lauf.darf_holen(browser, "0")
        assert not lauf.darf_holen(browser, "1") and lauf.darf_holen(None, "1")
    assert not x11.darf_holen(None, "0")


def _direkt(skript, tmp_path, monkeypatch, ende):
    """Ein ganzer Spielstart ohne echtes Spiel; liefert die Zustände und was gestartet wurde."""
    comp = tmp_path / "spiel" / skript.MOD / "companion"
    comp.mkdir(parents=True)
    (comp / "vao_companion.py").touch()
    monkeypatch.setattr(skript, "HIER", str(tmp_path))
    for name in ("ERLAUBT", "SCHIEF", "GEMALT"):
        monkeypatch.setattr(skript, name, str(tmp_path / name))
    (tmp_path / "ERLAUBT").touch()
    zeit = [1000.0]
    monkeypatch.setattr(skript.time, "time", lambda: zeit[0])
    monkeypatch.setattr(skript.time, "sleep", lambda s: zeit.__setitem__(0, zeit[0] + s))
    monkeypatch.setattr(skript, "mit_niri", lambda: True)
    monkeypatch.setattr(skript, "direkt_moeglich", lambda: True)
    monkeypatch.setattr(skript, "spiel_pid", lambda: 7 if zeit[0] < 1040 else None)
    monkeypatch.setattr(skript, "frag", lambda was: [{"app_id": skript.SPIEL_APP, "title": "Cyberpunk 2077", "id": 1}]
                        if zeit[0] < 1035 else [])
    monkeypatch.setattr(skript, "handy_aus", lambda: None)
    for name in ("niri_an", "gamemode", "aktion", "proton_von"):
        monkeypatch.setattr(skript, name, lambda *a: pytest.fail("ändert etwas am System"))
    zustaende, gestartet = [], []
    monkeypatch.setattr(skript, "melde", lambda *a: zustaende.append(a))
    herz = comp.parent / "ipc" / "heartbeat.txt"
    herz.parent.mkdir()

    def an(ordner):
        gestartet.append(ordner)
        herz.touch()
        os.utime(herz, (zeit[0] + 1, zeit[0] + 1))
        return SimpleNamespace(poll=lambda: ende(zeit[0]))
    monkeypatch.setattr(skript, "handy_direkt", an)
    skript.start(str(tmp_path / "spiel"), "")
    return zustaende, gestartet


def test_direkt_laeuft_ohne_proton_und_ohne_niri_aenderung(skript, tmp_path, monkeypatch):
    zustaende, gestartet = _direkt(skript, tmp_path, monkeypatch, lambda t: 0 if t > 1036 else None)
    assert zustaende == [("wartet",), ("laeuft",), ("ende",)] and len(gestartet) == 1
    assert not (tmp_path / "SCHIEF").exists()


@pytest.mark.parametrize("gemalt", [True, False])
def test_absturz_beim_ersten_oeffnen(skript, tmp_path, monkeypatch, gemalt):
    def ende(t):
        if gemalt:
            (tmp_path / "GEMALT").touch()
        return 1 if t > 1025 else None
    zustaende, _ = _direkt(skript, tmp_path, monkeypatch, ende)
    assert zustaende == [("wartet",), ("laeuft",), ("fehler", "died")]
    assert (tmp_path / "SCHIEF").exists() is not gemalt


def test_direkt_gleich_abgestuerzt_wird_gemerkt(skript, tmp_path, monkeypatch):
    zustaende, _ = _direkt(skript, tmp_path, monkeypatch, lambda t: 1)
    assert zustaende == [("wartet",), ("fehler", "died")] and (tmp_path / "SCHIEF").exists()


def test_helfer_anderer_mods_werden_mit_beendet(skript, tmp_path, monkeypatch):
    import subprocess
    import sys
    monkeypatch.setattr(skript, "MARKE", f"HANDY_DIREKT={tmp_path}")
    p = subprocess.Popen([sys.executable, "-c", "import time; print(1, flush=True); time.sleep(60)"],
                         env={**os.environ, "HANDY_DIREKT": str(tmp_path)}, stdout=subprocess.PIPE)
    try:
        p.stdout.readline()
        assert skript.handy_pids() == [p.pid]
        os.kill(p.pid, 15)
    finally:
        p.kill()
        p.wait()


def test_gruende_haben_einen_text(skript, fenster, ordner):
    assert set(skript.GRUENDE) == set(window_part.REASONS)
    fenster._phone_game_started()
    _zustand(ordner, fenster._phone_run, "fehler", "no_proton")
    fenster._phone_poll()
    assert fenster.toasts == ["toast.phone_failed|phone.reason_no_proton|"]


def test_startfehler_wird_gemeldet(fenster, monkeypatch):
    def kaputt(*a, **k):
        raise OSError("kein python3")
    monkeypatch.setattr(core, "host_popen", kaputt)
    fenster._phone_game_started()
    assert fenster.toasts == ["toast.phone_failed|kein python3"]


def test_meldungen_einmal_und_am_ende_schluss(fenster, ordner):
    fenster._phone_game_started()
    for zustand in ("wartet", "laeuft", "laeuft", "ende"):
        _zustand(ordner, fenster._phone_run, zustand)
        fenster._phone_poll()
    assert fenster.toasts == ["toast.phone_running|", "toast.phone_ended|"]
    assert not fenster._phone_timer.an


def test_fehler_nennt_den_grund(fenster, ordner):
    fenster._phone_game_started()
    _zustand(ordner, fenster._phone_run, "fehler", "Proton fehlt")
    fenster._phone_poll()
    assert fenster.toasts == ["toast.phone_failed|Proton fehlt"] and not fenster._phone_timer.an


def test_mod_aus_bleibt_still(fenster, ordner):
    fenster._phone_game_started()
    _zustand(ordner, fenster._phone_run, "aus", "Mod ist nicht an")
    fenster._phone_poll()
    assert fenster.toasts == [] and not fenster._phone_timer.an


def test_alter_zustand_und_kaputte_datei_zaehlen_nicht(fenster, ordner):
    _zustand(ordner, "gestern", "laeuft")
    fenster._phone_game_started()
    fenster._phone_poll()
    for text in ("{", "[1]"):
        (ordner.pfad / "status.json").write_text(text)
        fenster._phone_poll()
    assert fenster.toasts == [] and fenster._phone_timer.an


def test_python_fehlt_auf_dem_pc(fenster, ordner):
    fenster._phone_game_started()
    ordner.prozess.code = 127
    fenster._phone_poll()
    assert fenster.toasts == ["toast.phone_failed|phone.reason_no_python|"]


@pytest.mark.parametrize("datei", sorted(LOCALES.glob("*.json")), ids=lambda p: p.stem)
def test_texte_in_allen_sprachen(datei):
    texte = json.loads(datei.read_text(encoding="utf-8"))
    toast, phone = texte["toast"], texte["phone"]
    assert all(phone[f"reason_{g}"] for g in (*window_part.REASONS, "no_python"))
    assert "{reason}" in phone["setup_failed"] and "pypi.org" in phone["setup_text"]
    assert all(phone["allow_" + k] for k in ("title", "sub", "warn", "warn_text", "later", "no", "yes"))
    assert phone["direct_forbid"] and phone["direct_off"]
    assert "F10" in toast["phone_running"] and toast["phone_ended"] and toast["phone_no_answer"]
    assert "{reason}" in toast["phone_failed"] and "{reason}" in toast["phone_lost"]
