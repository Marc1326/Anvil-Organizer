"""Haupt-Profil: Kleiderschrank als Bereich unter der Liste, ACU-Presets fragen."""

from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from anvil._mainwindow import wardrobe_pane_main as PM
from anvil._mainwindow.helpers import _has_installable_content
from anvil._mainwindow.presets import _PresetsMixin
from anvil.core import wardrobe_ids as I
from anvil.core.mod_list_io import read_active_mods, write_active_mods
from anvil.plugins.games.game_cyberpunk2077 import Cyberpunk2077Game

ACU = Cyberpunk2077Game().get_preset_kinds()[0]
QApplication.instance() or QApplication([])


def _z(name, kinder=()):
    return {"folder": name, "fit": None, "fit_text": "", "children": [_z(k) for k in kinder]}


def test_bereich_zeigt_nur_kleidung_des_koerpers_und_laesst_leere_faecher_weg():
    baum = [("Oberteile", [_z("A", ["A Zusatz"]), _z("B")], [("Unter", [_z("C")], [])]),
            ("Hosen", [_z("D")], [])]
    drin = {"A", "C"}
    neu = PM._keep(baum, lambda z: z["folder"] in drin)
    assert [g[0] for g in neu] == ["Oberteile"]
    assert [z["folder"] for z in neu[0][1]] == ["A"]
    assert neu[0][1][0]["children"] == []
    assert [z["folder"] for z in PM._walk(neu)] == ["A", "C"]


# ── Schalten im Bereich ─────────────────────────────────────────────

class _Pfade:
    def __init__(self, root: Path):
        self.profiles = root / ".profiles"
        self.mods = root / ".mods"


class _Fenster(PM._WardrobePaneMainMixin):
    def __init__(self, root: Path, kleidung, zusaetze=None):
        self.pfade = _Pfade(root)
        (self.pfade.profiles / "Kleiderschrank").mkdir(parents=True)
        self.kleidung = kleidung
        self.zusaetze = zusaetze or {}
        self.redeploy = 0
        self.ueberlappung = []

    def _wardrobe_game_running(self):
        return False

    def _wardrobe_settings(self):
        return {"mods": {n: "Fach" for n in self.kleidung}, "addons": dict(self.zusaetze)}

    def _wi_tag(self):
        return "eve"

    def _wi_clothing(self, s, paths):
        return self.kleidung, self.zusaetze, {}

    def _crash_new_after_toggle(self, namen):
        self.ueberlappung += namen

    def _refresh_profile_counts(self):
        pass

    def _schedule_redeploy(self):
        self.redeploy += 1

    def _wm_fill(self):
        pass


def _bauen(tmp_path, monkeypatch, kleidung, zusaetze=None):
    f = _Fenster(tmp_path, kleidung, zusaetze)
    monkeypatch.setattr(PM, "_active_instance_paths", lambda self: f.pfade)
    return f


def test_haken_schaltet_im_spint_und_merkt_es_fuer_den_koerper(tmp_path, monkeypatch):
    f = _bauen(tmp_path, monkeypatch, {"Eve Top": {"eve"}, "EBBP Top": {"ebbp"}})
    f._wm_toggle("Eve Top", True)
    spint = f.pfade.profiles / "Kleiderschrank"
    assert read_active_mods(spint) == {"Eve Top"}
    d = I.load(f.pfade.profiles)
    assert d["ids"]["eve"]["on"] == {"Eve Top": True}
    assert f.redeploy == 1
    assert f.ueberlappung == ["Eve Top"]        # der Crash-Helper prüft sie
    # Fremde Kleidung einzeln an: gehört jetzt von Hand zu Eve
    f._wm_toggle("EBBP Top", True)
    assert "EBBP Top" in I.load(f.pfade.profiles)["ids"]["eve"]["in"]


def test_haupt_mod_aus_nimmt_zusaetze_mit(tmp_path, monkeypatch):
    f = _bauen(tmp_path, monkeypatch, {"Kleid": {"eve"}, "Kleid Schuh": set()},
               {"Kleid Schuh": "Kleid"})
    spint = f.pfade.profiles / "Kleiderschrank"
    write_active_mods(spint, {"Kleid", "Kleid Schuh"})
    f._wm_toggle("Kleid", False)
    assert read_active_mods(spint) == set()


# ── ACU-Presets: wann gefragt wird ──────────────────────────────────

class _Status:
    def __init__(self):
        self.texte = []

    def showMessage(self, text, _ms=0):
        self.texte.append(text)


class _Installer(_PresetsMixin):
    def __init__(self, haupt=True):
        self.status = _Status()
        self.haupt = haupt

    def _wp_on(self):
        return self.haupt

    def statusBar(self):
        return self.status


def _paket(tmp_path: Path, mit_gesicht: bool, mit_preset: bool = True) -> Path:
    temp = tmp_path / "temp"
    ziel = temp / ACU.target / "female"
    ziel.mkdir(parents=True)
    if mit_preset:
        (ziel / "V.preset").write_text("x", encoding="utf-8")
    (temp / "readme.txt").write_text("x", encoding="utf-8")
    if mit_gesicht:
        (temp / "archive" / "pc" / "mod").mkdir(parents=True)
        (temp / "archive" / "pc" / "mod" / "face.archive").write_bytes(b"x")
    return temp


def _fragen(monkeypatch, antwort):
    gefragt = []

    def frage(*a, **k):
        gefragt.append(a)
        return antwort
    monkeypatch.setattr(QMessageBox, "question", frage)
    return gefragt


def test_reines_preset_paket_ohne_frage(tmp_path, monkeypatch):
    gefragt = _fragen(monkeypatch, QMessageBox.StandardButton.No)
    temp = _paket(tmp_path, mit_gesicht=False)
    assert _Installer()._preset_wanted(temp, Path("p.zip"), [ACU], True)
    assert gefragt == []


def test_preset_mit_gesicht_fragt(tmp_path, monkeypatch):
    temp = _paket(tmp_path, mit_gesicht=True)
    gefragt = _fragen(monkeypatch, QMessageBox.StandardButton.No)
    assert not _Installer()._preset_wanted(temp, Path("p.zip"), [ACU], True)
    assert len(gefragt) == 1
    _fragen(monkeypatch, QMessageBox.StandardButton.Yes)
    assert _Installer()._preset_wanted(temp, Path("p.zip"), [ACU], True)


def test_als_preset_installieren_fragt_nicht_und_meldet_leere_pakete(tmp_path, monkeypatch):
    gefragt = _fragen(monkeypatch, QMessageBox.StandardButton.No)
    inst = _Installer()
    inst._preset_force = True
    assert inst._preset_wanted(_paket(tmp_path, mit_gesicht=True), Path("p.zip"), [ACU], True)
    assert gefragt == []
    leer = _paket(tmp_path / "b", mit_gesicht=True, mit_preset=False)
    # None: gar nichts installieren
    assert inst._preset_wanted(leer, Path("leer.zip"), [ACU], True) is None
    assert len(inst.status.texte) == 1 and "leer.zip" in inst.status.texte[0]


def test_collection_fragt_nie(tmp_path, monkeypatch):
    gefragt = _fragen(monkeypatch, QMessageBox.StandardButton.No)
    temp = _paket(tmp_path, mit_gesicht=True)
    assert _Installer()._preset_wanted(temp, Path("p.zip"), [ACU], False)
    assert gefragt == []


def test_inhalt_ohne_die_presets(tmp_path):
    temp = _paket(tmp_path, mit_gesicht=False)
    presets = set(temp.rglob("*.preset"))
    assert _has_installable_content(temp)
    assert not _has_installable_content(temp, presets)


def test_neu_fuellen_behaelt_stelle_und_auswahl():
    from anvil.widgets._mod_list.wardrobe import WardrobePane
    pane = WardrobePane()
    pane.resize(600, 200)
    pane.show()
    zeilen = [{"folder": f"K{i}", "name": f"K{i}", "bodies": "", "fit": None,
               "fit_text": "", "check": False} for i in range(60)]
    pane.show_data([("Fach", zeilen, [])])
    pane.bar.expand()
    pane.tree.setCurrentItem(pane.tree.topLevelItem(0).child(30))
    pane.tree.verticalScrollBar().setValue(20)
    stelle = pane.tree.verticalScrollBar().value()
    pane.show_data([("Fach", zeilen, [])])
    PM._WardrobePaneMainMixin._wm_restore(pane, "K30", stelle)
    from anvil.widgets._mod_list.wardrobe import FOLDER_ROLE
    assert pane.tree.currentItem().data(0, FOLDER_ROLE) == "K30"
    assert pane.tree.verticalScrollBar().value() == stelle


def test_beta_ohne_haupt_profil_fragt_nie(tmp_path, monkeypatch):
    gefragt = _fragen(monkeypatch, QMessageBox.StandardButton.No)
    temp = _paket(tmp_path, mit_gesicht=True)
    assert _Installer(haupt=False)._preset_wanted(temp, Path("p.zip"), [ACU], True)
    assert gefragt == []


def test_beta_bereich_bekommt_seine_einstellungen_zurueck():
    from anvil.widgets._mod_list.wardrobe import WardrobePane

    from PySide6.QtWidgets import QSplitter, QTreeView

    class _Ansicht:
        _open_heights = {}
        _tree = QTreeView()
        _splitter = QSplitter()
        wardrobe = None

    class F(PM._WardrobePaneMainMixin):
        _mod_list_view = _Ansicht()

    pane = WardrobePane()
    f = F()
    _Ansicht._open_heights[pane] = 500
    f._wm_apply_mode(pane)
    # Haupt-Profil: immer ganz auf, Liste darf ganz verschwinden
    assert pane.save_height is not None and pane.open_share == 1.0
    assert pane not in _Ansicht._open_heights and _Ansicht._tree.minimumHeight() == 1
    _Ansicht._open_heights[pane] = 500
    f._wm_reset(pane)
    assert pane.open_share == WardrobePane.open_share
    assert pane.save_height is None and pane not in _Ansicht._open_heights
    from anvil.widgets._mod_list.common import _MOD_LIST_MIN
    assert _Ansicht._tree.minimumHeight() == _MOD_LIST_MIN


def test_preset_mit_vorschaubild_fragt_nicht(tmp_path, monkeypatch):
    gefragt = _fragen(monkeypatch, QMessageBox.StandardButton.No)
    temp = _paket(tmp_path, mit_gesicht=False)
    (temp / "preview.jpg").write_bytes(b"x")
    assert _Installer()._preset_wanted(temp, Path("p.zip"), [ACU], True)
    assert gefragt == []
