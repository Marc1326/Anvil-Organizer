"""Neue Kleidung bekommt in WEAVE den Tag „Neu“ und verliert ihn nach Spielstunden."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

from anvil.core import weave_new as WN
from anvil.core.instance_paths import resolve_instance_paths
from anvil.core.mod_list_io import write_active_mods
from anvil.core.translator import tr
from anvil._mainwindow import weave_new as mixin_mod
from anvil._mainwindow.weave_new import _WeaveNewMixin
from anvil._mainwindow.game_patch import _GamePatchMixin


# ── Teile aus YAML ──────────────────────────────────────────────────

FLOW = """\
Items.suit_${base_color}:
  $base: Items.GenericInnerChestClothing
  $instances:
  - { base_color: black, icon: slot_01 }
  - { base_color: red, icon: slot_02 } # Game.AddToInventory("Items.suit_red")
  entityName: suit
  icon:
    atlasPartName: ${icon}
Items.boots:
  $type: Clothing
  entityName: boots
"""

BLOCK = """\
Items.bra_$(color)_$(size):
  $base: Items.GenericInnerChestClothing
  $instances:
    - color: white   # erste
      size: s
    - color: black
      size: l
"""


def test_teile_mit_varianten_und_kommentaren():
    assert WN.item_ids(FLOW) == ["Items.suit_black", "Items.suit_red", "Items.boots"]


def test_teile_mit_block_varianten():
    assert WN.item_ids(BLOCK) == ["Items.bra_white_s", "Items.bra_black_l"]


def test_aenderungen_an_fremden_teilen_zaehlen_nicht():
    # Nur ein Wert geändert (kein $base/$type): das Teil gibt es schon
    text = "Items.Q005_Johnny_Shirt:\n  quality: Quality.Legendary\n"
    assert WN.item_ids(text) == []


def test_offene_platzhalter_fallen_weg():
    text = "Items.x_${farbe}:\n  $base: Items.GenericHeadClothing\n"
    assert WN.item_ids(text) == []


def test_teile_einer_mod(tmp_path):
    tweaks = tmp_path / "Mod" / "r6" / "tweaks" / "autor"
    tweaks.mkdir(parents=True)
    (tweaks / "a.yaml").write_text(FLOW, encoding="utf-8")
    (tweaks / "b.yml").write_text(BLOCK, encoding="utf-8")
    (tweaks / "c.tweak").write_text("Items.alt = Items.x", encoding="utf-8")
    ids = WN.mod_item_ids(tmp_path / "Mod")
    assert set(ids) == {"Items.suit_black", "Items.suit_red", "Items.boots",
                        "Items.bra_white_s", "Items.bra_black_l"}
    assert WN.mod_item_ids(tmp_path / "fehlt") == []


def test_tag_daten_ohne_doppelte(tmp_path):
    for name in ("A 2K", "A 4K"):
        d = tmp_path / name / "r6" / "tweaks"
        d.mkdir(parents=True)
        (d / "a.yaml").write_text(FLOW, encoding="utf-8")
    daten = WN.tag_data(tmp_path, ["A 2K", "A 4K"], "Neu")
    assert daten["version"] == 1
    assert [i["id"] for i in daten["items"]] == ["Items.suit_black", "Items.suit_red", "Items.boots"]
    assert daten["items"][0] == {"id": "Items.suit_black", "name": "suit_black",
                                 "customTags": ["Neu"]}


# ── Stand ───────────────────────────────────────────────────────────

@pytest.fixture
def profiles(tmp_path):
    p = tmp_path / ".profiles"
    (p / "Default").mkdir(parents=True)
    return p


def test_stand_speichern_und_laden(profiles):
    stand = WN.load(profiles)
    assert stand == {"hours": WN.HOURS_DEFAULT, "played": 0.0, "mods": {}}
    stand["played"] = 100.0
    assert WN.mark(stand, ["A", "B"]) == ["A", "B"]
    stand["played"] = 200.0
    assert WN.mark(stand, ["A", "C"]) == ["C"]       # A behält seine Zeit
    assert WN.save(profiles, stand)
    assert WN.load(profiles) == {"hours": WN.HOURS_DEFAULT, "played": 200.0,
                                 "mods": {"A": 100.0, "B": 100.0, "C": 200.0}}


def test_kaputter_stand(profiles):
    (profiles / "Default" / WN.STATE_FILE).write_text(json.dumps(
        {"hours": "x", "played": -3, "mods": {"A": "x", "B": 1.0, "": 0, "C": True}}))
    # played kaputt -> 0; B (1.0) läge in der Zukunft -> gilt ab dem Zähler
    assert WN.load(profiles) == {"hours": WN.HOURS_DEFAULT, "played": 0.0, "mods": {"B": 0.0}}
    (profiles / "Default" / WN.STATE_FILE).write_text("{kaputt")
    assert WN.load(profiles)["mods"] == {}


def test_ablauf_nach_spielstunden():
    stand = {"hours": 2, "played": 1000.0, "mods": {"A": 1000.0, "B": 0.0}}
    assert WN.left_seconds(stand, "A") == 7200
    stand["played"] = 1000.0 + 6000
    assert WN.expire(stand) == []
    stand["played"] = 1000.0 + 7200
    assert WN.expire(stand) == ["A", "B"]
    assert stand["mods"] == {}


def test_umbenennen_und_fehlende(tmp_path):
    (tmp_path / "Neu").mkdir()
    stand = {"hours": 5, "played": 0.0, "mods": {"Alt": 0.0, "Weg": 0.0}}
    assert WN.rename(stand, "Alt", "Neu")
    assert not WN.rename(stand, "Alt", "X")
    assert WN.forget_missing(stand, tmp_path) == ["Weg"]
    assert stand["mods"] == {"Neu": 0.0}


def test_weave_erkannt(tmp_path):
    (tmp_path / "Andere").mkdir()
    assert not WN.weave_installed(tmp_path)
    (tmp_path / "WEAVE" / "r6" / "scripts" / "WEAVE").mkdir(parents=True)
    assert WN.weave_installed(tmp_path)
    assert not WN.weave_installed(tmp_path / "fehlt")


# ── Wohin die Datei kommt ───────────────────────────────────────────

def test_ziel_verlinken(tmp_path):
    spiel, ow = tmp_path / "game", tmp_path / "ow"
    spiel.mkdir()
    assert WN.targets(spiel, ow, False, None) == (spiel / WN.TAG_DIR, [ow / WN.TAG_DIR])


def test_ziel_verlinken_nie_in_eine_mod(tmp_path):
    spiel, mod = tmp_path / "game", tmp_path / "mod"
    (mod / "storages").mkdir(parents=True)
    spiel.mkdir()
    (spiel / "r6").symlink_to(mod)
    assert WN.targets(spiel, tmp_path / "ow", False, None) == (None, [])


def test_ziel_overlay(tmp_path):
    spiel, ow = tmp_path / "game", tmp_path / "ow"
    assert WN.targets(spiel, ow, True, lambda p: False) == (ow / WN.TAG_DIR, [spiel / WN.TAG_DIR])
    # Hängt die Schicht: durch den Spielordner hindurch
    assert WN.targets(spiel, ow, True, lambda p: True) == (spiel / WN.TAG_DIR, [])
    # Unklar: gar nicht
    assert WN.targets(spiel, ow, True, lambda p: None) == (None, [])


def test_schreiben_und_leeren(tmp_path):
    ziel, alt = tmp_path / "ziel", tmp_path / "alt"
    alt.mkdir()
    (alt / WN.TAG_FILE).write_text("{}")
    daten = {"version": 1, "items": [{"id": "Items.a", "name": "a", "customTags": ["Neu"]}]}
    assert WN.write(ziel, daten, [alt])
    assert json.loads((ziel / WN.TAG_FILE).read_text()) == daten
    assert not (alt / WN.TAG_FILE).exists()
    assert WN.write(ziel, {"version": 1, "items": []})
    assert not (ziel / WN.TAG_FILE).exists()


def test_fremde_verknuepfung_bleibt(tmp_path):
    echt = tmp_path / "echt.json"
    echt.write_text("x")
    (tmp_path / "alt").mkdir()
    (tmp_path / "alt" / WN.TAG_FILE).symlink_to(echt)
    WN.write(tmp_path / "ziel", {"version": 1, "items": []}, [tmp_path / "alt"])
    assert echt.read_text() == "x"


# ── Im Fenster ──────────────────────────────────────────────────────

class _Log:
    def __init__(self):
        self.zeilen = []

    def add_log(self, art, text):
        self.zeilen.append(text)


class _Pane:
    def __init__(self):
        self.stand = None

    def set_weave_new(self, count, tip):
        self.stand = (count, tip)


class _Instanzen:
    def __init__(self, overlay):
        self.overlay = overlay

    def load_instance(self, _name):
        return {"use_overlay": "true" if self.overlay else "false"}


class _Fenster(_WeaveNewMixin, QObject):
    def __init__(self, root: Path, overlay=True, weave=True):
        QObject.__init__(self)
        self._current_instance_path = root
        self._current_instance_paths = resolve_instance_paths(root, {})
        self._current_game_path = root / "game"
        self._current_game_path.mkdir()
        (self._current_instance_paths.profiles / "Default").mkdir(parents=True)
        self._current_instance_paths.mods.mkdir()
        self._current_profile_path = self._current_instance_paths.profiles / "Default"
        if weave:
            (self._current_instance_paths.mods / "WEAVE" / "r6" / "scripts" / "WEAVE").mkdir(
                parents=True)
        self.instance_manager = _Instanzen(overlay)
        self._log_panel = _Log()
        self._mod_list_view = type("V", (), {"wardrobe": _Pane()})()
        self.spiel_laeuft = False

    def _wardrobe_on(self):
        return True

    def _wardrobe_game_running(self):
        return self.spiel_laeuft

    koerper: dict = {}

    def _wardrobe_settings(self):
        return {"mods": {n: "Kleidung" for n in self.koerper}}

    def _wardrobe_tags_both(self, name, _settings):
        return self.koerper[name], set(), "archive", ""

    def koerper_datei(self):
        return self._current_instance_paths.overwrite / WN.TAG_DIR / WN.BODY_FILE

    def kleidung(self, name):
        d = self._current_instance_paths.mods / name / "r6" / "tweaks"
        d.mkdir(parents=True)
        (d / "a.yaml").write_text(FLOW, encoding="utf-8")

    def datei(self):
        return self._current_instance_paths.overwrite / WN.TAG_DIR / WN.TAG_FILE


@pytest.fixture
def uhr(monkeypatch):
    QApplication.instance() or QApplication([])
    jetzt = [1000.0]
    monkeypatch.setattr(mixin_mod.time, "monotonic", lambda: jetzt[0])
    monkeypatch.setattr(mixin_mod.overlay_mount, "is_mounted", lambda _p: False)
    return jetzt


def test_markieren_schreibt_datei_und_knopf(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    daten = json.loads(f.datei().read_text())
    assert {i["id"] for i in daten["items"]} == {"Items.suit_black", "Items.suit_red", "Items.boots"}
    assert daten["items"][0]["customTags"] == [tr("weave_new.tag")]
    assert f._mod_list_view.wardrobe.stand[0] == 1
    assert "Kleid" in f._mod_list_view.wardrobe.stand[1]
    assert any(tr("weave_new.tag") in z for z in f._log_panel.zeilen)


def test_koerper_daten(tmp_path):
    for name in ("A", "B", "Alle", "Ohne"):
        d = tmp_path / name / "r6" / "tweaks"
        d.mkdir(parents=True)
        (d / "a.yaml").write_text(BLOCK if name == "B" else FLOW, encoding="utf-8")
    daten = WN.body_data(tmp_path, {"A": {"evb", "vanilla"}, "B": {"vhd"},
                                    "Alle": set(WN.BODIES), "Ohne": set()})
    tags = {i["id"]: i["customTags"] for i in daten["items"]}
    assert tags["Items.boots"] == ["Body Vanilla", "Body EVB"]
    assert tags["Items.bra_white_s"] == ["Body VTK Vanilla HD"]
    assert len(tags) == 5
    # Zwei Mods mit denselben Teilen: die Körper beider
    daten = WN.body_data(tmp_path, {"A": {"evb"}, "Ohne": {"eve"}})
    assert all(i["customTags"] == ["Body EVB", "Body EVE"] for i in daten["items"])


def test_nur_die_eingeschaltete_fassung_zaehlt(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.koerper = {"Weste Vanilla": {"vanilla"}, "Weste EBB": {"ebb"}}
    for name in f.koerper:
        f.kleidung(name)

    def tags():
        f._wn_before_launch()
        return {t for i in json.loads(f.koerper_datei().read_text())["items"] for t in i["customTags"]}

    assert tags() == {"Body Vanilla", "Body EBB"}      # keine an: alle
    write_active_mods(f._current_profile_path, {"Weste Vanilla"})
    assert tags() == {"Body Vanilla"}
    # Haupt-Profil: es zählt, was ins Spiel geht, nicht das offene Profil
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    write_active_mods(haupt, {"Weste EBB"})
    f._deploy_profile_path = lambda _p: haupt
    assert tags() == {"Body EBB"}


def test_koerper_datei_vor_dem_start_und_wieder_weg(tmp_path, uhr, monkeypatch):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f.koerper = {"Kleid": {"evb"}, "gelöscht": {"eve"}}
    f.spiel_laeuft = True
    f._wn_before_launch()
    assert not f.koerper_datei().exists()
    f.spiel_laeuft = False
    f._wn_before_launch()
    daten = json.loads(f.koerper_datei().read_text())
    assert {t for i in daten["items"] for t in i["customTags"]} == {"Body EVB"}
    assert not f.datei().exists()          # nichts neu
    # Kleiderschrank aus: auch ohne „Neu“-Datei aufräumen
    monkeypatch.setattr(f, "_wardrobe_on", lambda: False)
    f._wn_before_launch()
    assert not f.koerper_datei().exists()


def test_ohne_weave_nichts(tmp_path, uhr):
    f = _Fenster(tmp_path, weave=False)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    assert not f.datei().exists()
    assert WN.load(f._current_instance_paths.profiles)["mods"] == {}


def test_verlinken_schreibt_in_den_spielordner(tmp_path, uhr):
    f = _Fenster(tmp_path, overlay=False)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    assert (f._current_game_path / WN.TAG_DIR / WN.TAG_FILE).is_file()
    assert not f.datei().exists()


def test_spielzeit_laesst_neu_ablaufen(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    f._wn_set_hours(2)
    # Eine Stunde Kalenderzeit ohne Spiel zählt nicht
    uhr[0] += 3600
    f._wn_update()
    assert f.datei().exists()
    # 1,5 Stunden gespielt (mit Zwischenstand), noch da
    f._wn_game_started()
    uhr[0] += 3000
    f._wn_tick()
    uhr[0] += 2400
    f._wn_game_stopped()
    assert WN.load(f._current_instance_paths.profiles)["played"] == pytest.approx(5400)
    assert f.datei().exists()
    # noch eine halbe Stunde: weg
    f._wn_game_started()
    uhr[0] += 1800
    f._wn_game_stopped()
    assert not f.datei().exists()
    assert f._mod_list_view.wardrobe.stand == (0, "")
    assert f._log_panel.zeilen[-1] == tr("weave_new.expired_log_one", count=1,
                                         tag=tr("weave_new.tag"), hours=2)


def test_nie_bei_laufendem_spiel(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f.spiel_laeuft = True
    f._wn_mark(["Kleid"])
    assert not f.datei().exists()
    # gemerkt ist es trotzdem -- geschrieben wird vor dem nächsten Start
    f.spiel_laeuft = False
    f._wn_before_launch()
    assert f.datei().exists()


def test_stopp_ohne_start_zaehlt_nichts(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f._wn_game_stopped()
    assert WN.load(f._current_instance_paths.profiles)["played"] == 0.0


def test_entfernen_von_hand(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    f._wn_clear()
    assert not f.datei().exists()
    assert WN.load(f._current_instance_paths.profiles)["mods"] == {}


def test_umbenannte_mod_bleibt_neu(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    (f._current_instance_paths.mods / "Kleid").rename(f._current_instance_paths.mods / "Kleid 2")
    f._wn_renamed("Kleid", "Kleid 2")
    f._wn_update()
    assert WN.load(f._current_instance_paths.profiles)["mods"].keys() == {"Kleid 2"}
    assert f.datei().exists()


def test_start_schreibt_vorher(monkeypatch):
    aufrufe = []

    class G(_GamePatchMixin):
        def _default_launch_blocked(self):
            return False

        def _game_patch_launch_ok(self):
            return True

        def _wn_before_launch(self):
            aufrufe.append(1)

    assert G()._launch_allowed()
    assert aufrufe == [1]


def test_knopf_in_der_leiste():
    from PySide6.QtWidgets import QApplication
    from anvil.widgets._mod_list.wardrobe import WardrobePane
    _app = QApplication.instance() or QApplication([])
    pane = WardrobePane()
    try:
        pane.set_weave_new(3, "Tipp")
        assert pane.weave_new.text() == tr("weave_new.button", count=3)
        assert pane.weave_new.toolTip() == "Tipp"
        assert id(pane.weave_new) not in pane.bar._tools_off
        pane.set_weave_new(0, "")
        assert id(pane.weave_new) in pane.bar._tools_off
    finally:
        pane.deleteLater()


# ── Anschlüsse im Hauptfenster ──────────────────────────────────────

def test_einsortieren_markiert(monkeypatch):
    from anvil._mainwindow import wardrobe_install as WI
    monkeypatch.setattr(WI, "Toast", lambda *a, **k: None)
    gemerkt = []

    class D(WI._WardrobeInstallMixin):
        _log_panel = _Log()

        def _wardrobe_put_in(self, names, group, switch_on=False):
            return True

        def _wardrobe_settings(self):
            return {"mods": {"A": "Oberteile"}}

        def _refresh_profile_counts(self):
            pass

        def _schedule_redeploy(self):
            pass

        def _wn_mark(self, names):
            gemerkt.append(names)

    assert D()._wardrobe_new_put(["A", "B"], None)
    assert gemerkt == [["A"]]          # B kam nicht hinein


def test_spielstart_und_ende_zaehlen(monkeypatch):
    from anvil._mainwindow.game_start import _GameStartMixin
    aufrufe = []

    class Panel:
        def is_game_running(self):
            return False

        def clear_watch_target(self):
            pass

    class D(_GameStartMixin):
        _game_panel = Panel()

        def statusBar(self):
            return type("S", (), {"showMessage": lambda *a: None})()

        def _lock_ui(self, _name):
            pass

        def _crash_help_game_started(self):
            pass

        def _purge_after_game(self):
            pass

        def _crash_help_game_ended(self, clean=True):
            pass

        def _game_patch_after_game(self):
            pass

        def _release_ui_lock(self):
            pass

        def _wardrobe_new_later(self):
            pass

        def _wn_game_started(self):
            aufrufe.append("start")

        def _wn_game_stopped(self):
            aufrufe.append("ende")

    d = D()
    d._on_game_started("Cyberpunk", 1)
    d._unlock_ui(True)
    assert aufrufe == ["start", "ende"]
    # Zustand unklar: lieber anhalten
    d._unlock_ui(False)
    assert aufrufe == ["start", "ende", "ende"]
    # Läuft laut Prozess noch: es kommt kein Spielende mehr -- auch anhalten
    d._game_panel.is_game_running = lambda: True
    d._unlock_ui(True)
    assert aufrufe == ["start", "ende", "ende", "ende"]


def test_krumme_spielzeit_verliert_nichts(profiles):
    # Nach einer echten Sitzung ist der Zähler krumm
    stand = WN.load(profiles)
    stand["played"] = 100.04
    WN.mark(stand, ["Kleid"])
    WN.save(profiles, stand)
    assert WN.load(profiles)["mods"] == {"Kleid": 100.04}
    # zu groß (von Hand verändert): gilt ab dem Zähler, statt wegzufallen
    (profiles / "Default" / WN.STATE_FILE).write_text(json.dumps(
        {"hours": 5, "played": 10.0, "mods": {"A": 11.0}}))
    assert WN.load(profiles)["mods"] == {"A": 10.0}


def test_teile_je_mod_im_log(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    (f._current_instance_paths.mods / "Leer").mkdir()
    f._wn_mark(["Kleid", "Leer"])
    assert tr("weave_new.mod_log", name="Kleid", count=3) in f._log_panel.zeilen
    assert tr("weave_new.marked_log", count=2, tag=tr("weave_new.tag")) in f._log_panel.zeilen
    assert tr("weave_new.mod_none_log", name="Leer", tag=tr("weave_new.tag")) in f._log_panel.zeilen


def test_geloeschte_mod_zaehlt_im_knopf_nicht(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f.kleidung("Weg")
    f._wn_mark(["Kleid", "Weg"])
    assert f._mod_list_view.wardrobe.stand[0] == 2
    import shutil
    shutil.rmtree(f._current_instance_paths.mods / "Weg")
    f._wn_refresh_button()
    assert f._mod_list_view.wardrobe.stand[0] == 1


def test_uhr_nur_mit_weave(tmp_path, uhr):
    f = _Fenster(tmp_path, weave=False)
    f._wn_game_started()
    uhr[0] += 3600
    f._wn_game_stopped()
    assert not (f._current_instance_paths.profiles / "Default" / WN.STATE_FILE).exists()


def test_alte_datei_geht_weg_wenn_aus(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    assert f.datei().exists()
    f._wardrobe_on = lambda: False
    f.spiel_laeuft = True
    f._wn_before_launch()
    assert f.datei().exists()          # nie bei laufendem Spiel
    f.spiel_laeuft = False
    f._wn_before_launch()
    assert not f.datei().exists()
    assert f._mod_list_view.wardrobe.stand == (0, "")


def test_direktstart_ohne_spielende_haelt_an(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    zustand = ["running"]
    f._game_panel = type("P", (), {"game_state": lambda self: zustand[0]})()
    f._wn_game_started()
    uhr[0] += 300
    f._wn_timer_tick()
    assert f._wn_timer.isActive()
    zustand[0] = mixin_mod.GAME_STOPPED
    uhr[0] += 300
    f._wn_timer_tick()
    assert not f._wn_timer.isActive()
    uhr[0] += 99999
    f._wn_tick()
    assert WN.load(f._current_instance_paths.profiles)["played"] == pytest.approx(600)


def test_uhr_zaehlt_mit_gemerkten_auch_ohne_weave(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    import shutil
    shutil.rmtree(f._current_instance_paths.mods / "WEAVE")
    f._wn_game_started()
    uhr[0] += 600
    f._wn_game_stopped()
    assert WN.load(f._current_instance_paths.profiles)["played"] == pytest.approx(600)


def test_keine_prozessabfrage_ohne_datei(tmp_path, uhr):
    f = _Fenster(tmp_path, weave=False)
    abfragen = []
    f._wardrobe_game_running = lambda: abfragen.append(1) or False
    f._wn_before_launch()
    assert abfragen == []


def test_zweiter_start_verliert_keine_zeit(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    f._wn_game_started()
    uhr[0] += 280
    f._wn_game_started()
    uhr[0] += 600
    f._wn_game_stopped()
    assert WN.load(f._current_instance_paths.profiles)["played"] == pytest.approx(880)


def test_einzahl_im_log(tmp_path, uhr):
    f = _Fenster(tmp_path)
    f.kleidung("Kleid")
    f._wn_mark(["Kleid"])
    assert tr("weave_new.marked_log_one", count=1, tag=tr("weave_new.tag")) in f._log_panel.zeilen
    f._wn_clear()
    assert f._log_panel.zeilen[-1] == tr("weave_new.cleared_log_one", count=1, tag=tr("weave_new.tag"))
