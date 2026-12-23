"""Neben-Instanzen im Hauptfenster (anvil/_mainwindow/child_instances.py) und
die Anschlüsse in switch_instance, _delete_mod_folders, Umbenennen, Körper-Schalter."""

from __future__ import annotations

import inspect
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from anvil.core import child_instance as CI
from anvil.core.mod_list_io import read_global_modlist, write_global_modlist
from anvil._mainwindow import child_instances as CIM
from anvil._mainwindow.child_instances import _ChildInstanceMixin

from tests.test_child_instance import _main_instance


@pytest.fixture(autouse=True)
def _app():
    return QApplication.instance() or QApplication([])


class _Fenster(_ChildInstanceMixin):
    def __init__(self, im, name, running=False):
        self.instance_manager = im
        self._current_instance_path = im.instances_path() / name
        self._game_running = running
        self._game_panel = SimpleNamespace(is_game_running=lambda: running)
        self.logs, self.calls = [], []
        self._log_panel = SimpleNamespace(add_log=lambda lvl, t: self.logs.append(t))
        self._group_manager = SimpleNamespace(remove_member=lambda n: None)
        self._status = SimpleNamespace(showMessage=lambda *a: None)
        self.plugin_loader = SimpleNamespace(get_game=lambda s: None)
        self._current_profile_path = None
        self._current_mod_entries = []

    def _separation_on(self):
        return False

    def statusBar(self):
        return self._status

    def _reload_mod_list(self):
        self.calls.append("reload")

    def _refresh_profile_counts(self):
        self.calls.append("counts")

    def _do_redeploy(self):
        self.calls.append("redeploy")


@pytest.fixture()
def familie(tmp_path, monkeypatch):
    im = _main_instance(tmp_path / "instances")
    CI.create_child(im, "Spiel", "Spiel 2", copy=False)
    monkeypatch.setattr(CIM, "_active_instance_paths",
                        lambda f: CI.paths_of(im, f._current_instance_path.name))
    return im


def test_neben_instanz_entfernt_nur_eintraege(familie):
    kind = CI.paths_of(familie, "Spiel 2").profiles
    haupt = CI.paths_of(familie, "Spiel").profiles
    mods = familie.instances_path() / "Spiel" / ".mods"
    (mods / "NurKind").mkdir()
    write_global_modlist(kind, ["ModA", "NurKind"])
    f = _Fenster(familie, "Spiel 2")
    assert f._ci_before_delete(["ModA", "NurKind"]) == []
    assert (mods / "ModA").is_dir() and (mods / "NurKind").is_dir()
    assert read_global_modlist(kind) == []
    # NurKind kannte sonst niemand: die Haupt-Instanz nimmt sie (aus) auf
    assert "NurKind" in read_global_modlist(haupt)
    assert "reload" in f.calls and "redeploy" in f.calls


def test_haupt_instanz_fragt_wenn_neben_instanz_die_mod_nutzt(familie, monkeypatch):
    kind = CI.paths_of(familie, "Spiel 2").profiles
    write_global_modlist(kind, ["ModA"])
    fragen = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: fragen.append(a[2]) or QMessageBox.StandardButton.Cancel)
    f = _Fenster(familie, "Spiel")
    assert f._ci_before_delete(["ModA", "ModB"]) == []
    assert "Spiel 2" in fragen[0]
    assert read_global_modlist(kind) == ["ModA"]
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Yes)
    assert f._ci_before_delete(["ModA", "ModB"]) == ["ModA", "ModB"]
    assert read_global_modlist(kind) == []


def test_haupt_instanz_ohne_nutzer_fragt_nicht(familie, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: pytest.fail("gefragt"))
    assert _Fenster(familie, "Spiel")._ci_before_delete(["ModB"]) == ["ModB"]


def test_ohne_familie_bleibt_alles_wie_immer(tmp_path, monkeypatch):
    im = _main_instance(tmp_path / "solo")
    f = _Fenster(im, "Spiel")
    assert f._ci_before_delete(["ModA"]) == ["ModA"]
    assert f._ci_scan_filter(True) == (True, frozenset())


def test_zugaenge_filter(familie):
    kind = CI.paths_of(familie, "Spiel 2").profiles
    write_global_modlist(kind, ["NurKind", "ModA"])
    assert _Fenster(familie, "Spiel 2")._ci_scan_filter(True) == (False, frozenset())
    zeigen, versteckt = _Fenster(familie, "Spiel")._ci_scan_filter(True)
    assert zeigen and versteckt == frozenset({"NurKind"})


def test_umbenennen_zieht_in_der_familie_mit(familie):
    kind = CI.paths_of(familie, "Spiel 2").profiles
    write_global_modlist(kind, ["ModA"])
    _Fenster(familie, "Spiel")._ci_renamed("ModA", "ModA neu")
    assert read_global_modlist(kind) == ["ModA neu"]


def test_spielstaende_nicht_bei_laufendem_spiel(familie, monkeypatch):
    warn = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warn.append(a[2]))
    f = _Fenster(familie, "Spiel", running=True)
    assert f._ci_switch_saves("Spiel 2") is False
    assert warn and CI.saves_owner(familie, "Spiel") == "Spiel"
    # Gehört schon der Ziel-Instanz: kein Tausch, auch wenn das Spiel läuft
    assert f._ci_switch_saves("Spiel") is True


def test_spielstaende_tauschen_beim_wechsel(familie, tmp_path, monkeypatch):
    live = tmp_path / "live"
    (live / "Stand").mkdir(parents=True)
    f = _Fenster(familie, "Spiel")
    monkeypatch.setattr(f, "_ci_live_saves", lambda target: live)
    assert f._ci_switch_saves("Spiel 2") is True
    assert CI.saves_owner(familie, "Spiel") == "Spiel 2"
    assert (CI.saves_store(familie, "Spiel") / "Stand").is_dir()
    assert f.logs


def test_tauschfehler_bricht_den_wechsel_ab(familie, monkeypatch):
    def kaputt(*_a):
        raise OSError("weg")
    monkeypatch.setattr(CIM.CI, "switch_saves", kaputt)
    monkeypatch.setattr(_Fenster, "_ci_live_saves", lambda self, t: Path("/x"))
    warn = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warn.append(a[2]))
    assert _Fenster(familie, "Spiel")._ci_switch_saves("Spiel 2") is False
    assert "weg" in warn[0]


# ── Anschlüsse ───────────────────────────────────────────────────────

def test_switch_instance_fragt_zuerst_die_spielstaende():
    from anvil._mainwindow.instances import _InstancesMixin
    calls = []

    class W(_InstancesMixin):
        instance_manager = SimpleNamespace(current_instance=lambda: "A")

        def _ci_switch_saves(self, name):
            calls.append(("saves", name))
            return False

        def _teardown_current_instance(self, **_k):
            calls.append("teardown")

    assert W().switch_instance("B") is False
    assert calls == [("saves", "B")]


def test_delete_mod_folders_geht_ueber_die_familie():
    from anvil._mainwindow.mod_actions import _ModActionsMixin
    src = inspect.getsource(_ModActionsMixin._delete_mod_folders)
    vor = src.index("_ci_before_delete")
    assert vor < src.index("shutil.rmtree")


def test_delete_mod_folders_loescht_nichts_wenn_die_familie_nein_sagt(monkeypatch):
    from anvil._mainwindow import mod_actions
    from anvil._mainwindow.mod_actions import _ModActionsMixin
    geloescht = []
    monkeypatch.setattr(mod_actions.shutil, "rmtree", lambda p: geloescht.append(p))

    class W(_ModActionsMixin):
        def _ci_before_delete(self, names):
            return []

    W()._delete_mod_folders(["ModA"])
    assert geloescht == []


def test_umbenennen_ruft_die_familie():
    from anvil._mainwindow.mod_actions import _ModActionsMixin
    src = inspect.getsource(_ModActionsMixin._rename_mod_folder_to)
    assert '_main(self, "_ci_renamed", old_name, new_name)' in src


def test_koerper_verwaltung_abschaltbar():
    from anvil._mainwindow.body_choice import _BodyChoiceMixin

    class W(_BodyChoiceMixin):
        def __init__(self, wardrobe, data):
            self._w, self._data = wardrobe, data
            self._current_instance_path = Path("/x/Spiel")
            self.instance_manager = SimpleNamespace(load_instance=lambda n: self._data)

        def _wardrobe_on(self):
            return self._w

    assert W(True, {})._body_on()
    assert not W(True, {"use_body_management": "false"})._body_on()
    assert not W(False, {})._body_on()


def test_fremder_ordner_wird_nie_ersetzt(familie, monkeypatch):
    kind = CI.paths_of(familie, "Spiel 2").profiles
    (familie.instances_path() / "Spiel" / ".mods" / "NurKind").mkdir()
    write_global_modlist(kind, ["NurKind"])
    hinweise = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: hinweise.append(a[2]))
    haupt = _Fenster(familie, "Spiel")
    assert haupt._ci_foreign_folder("NurKind", True) is True
    assert hinweise and "NurKind" in hinweise[0]
    assert haupt._ci_foreign_folder("ModA") is False       # kennt die Haupt-Instanz selbst
    assert haupt._ci_foreign_folder("Unbekannt") is False  # kennt niemand


def test_installieren_fragt_nach_fremden_ordnern():
    from anvil._mainwindow.install import _InstallMixin
    src = inspect.getsource(_InstallMixin._install_archives_now)
    assert src.count("_ci_foreign_folder") == 2


# ── Befunde der Prüfung ──────────────────────────────────────────────

def test_spiel_laeuft_prueft_das_spiel_der_ziel_instanz(familie, monkeypatch):
    gesucht = []
    monkeypatch.setattr(_Fenster, "_ci_target_plugin", lambda self, t: f"plugin:{t}")
    monkeypatch.setattr(CIM, "plugin_watch_target", lambda p: (p, None))
    monkeypatch.setattr(CIM, "find_game_process",
                        lambda a, b: gesucht.append(a) or (4711, True))
    warn = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warn.append(a[2]))
    assert _Fenster(familie, "Spiel")._ci_switch_saves("Spiel 2") is False
    assert gesucht == ["plugin:Spiel 2"] and warn


def test_unbekannter_spielzustand_fragt_nach(familie, monkeypatch):
    monkeypatch.setattr(CIM, "find_game_process", lambda a, b: (None, False))
    fragen = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: fragen.append(a[2]) or QMessageBox.StandardButton.No)
    assert _Fenster(familie, "Spiel")._ci_switch_saves("Spiel 2") is False
    assert len(fragen) == 1


def test_unbekannter_spielstand_ordner_fragt_und_schreibt_ins_log(familie, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    f = _Fenster(familie, "Spiel")
    assert f._ci_switch_saves("Spiel 2") is True        # kein Plugin = kein Ordner
    assert f.logs and CI.saves_owner(familie, "Spiel") == "Spiel"


def test_abgelehnter_wechsel_beim_start_leert_die_anzeige(familie, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    f = _Fenster(familie, "Spiel")
    f._current_instance_path = None
    geleert = []
    f._status_bar = SimpleNamespace(clear_instance=lambda: geleert.append(1))
    assert f._ci_switch_saves("Spiel 2") is False and geleert


def test_framework_in_neben_instanz_nicht_deinstallieren(familie, monkeypatch):
    info = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: info.append(a[2]))
    assert _Fenster(familie, "Spiel 2")._ci_framework_uninstall_ok("CET") is False
    assert info


def test_framework_in_haupt_instanz_warnt_wenn_neben_instanz_es_nutzt(familie, monkeypatch):
    (familie.instances_path() / "Spiel 2" / ".profiles" / "frameworks.txt").write_text(
        "+CET\n", encoding="utf-8")
    warn = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: warn.append(a[2]) or QMessageBox.StandardButton.Cancel)
    f = _Fenster(familie, "Spiel")
    assert f._ci_framework_uninstall_ok("CET") is False and "Spiel 2" in warn[0]
    assert f._ci_framework_uninstall_ok("RED4ext") is True


def test_trenner_ordner_bleibt_wenn_andere_instanz_ihn_kennt(familie):
    write_global_modlist(CI.paths_of(familie, "Spiel 2").profiles, ["Hosen_separator"])
    assert _Fenster(familie, "Spiel")._ci_known_elsewhere("Hosen_separator") is True
    assert _Fenster(familie, "Spiel")._ci_known_elsewhere("Jacken_separator") is False


def test_collection_in_neben_instanz_nutzt_gleiche_datei(familie):
    from anvil.core.collection_plan import PlanItem
    from anvil.core.mod_metadata import write_meta_ini
    mods = familie.instances_path() / "Spiel" / ".mods"
    write_meta_ini(mods / "ModB", {"modid": "5", "fileid": "50"})
    write_meta_ini(mods / "Kleid", {"modid": "6", "fileid": "60"})
    kind = CI.paths_of(familie, "Spiel 2").profiles
    plan = [PlanItem(mod=SimpleNamespace(mod_id=5, file_id=50), index=0, status="new"),
            PlanItem(mod=SimpleNamespace(mod_id=6, file_id=61), index=1, status="new")]
    f = _Fenster(familie, "Spiel 2")
    f._ci_collection_mark(plan)
    assert (plan[0].status, plan[0].folder) == ("have", "ModB")
    assert plan[1].status == "new"            # andere Fassung: eigener Ordner
    assert "ModB" not in read_global_modlist(kind)    # erst nach dem OK
    f._ci_collection_take(["ModB"])
    assert "ModB" in read_global_modlist(kind)


def test_abbrechen_neue_kleidung_loescht_frisch_installierte(familie):
    mods = familie.instances_path() / "Spiel" / ".mods"
    (mods / "Frisch").mkdir()
    write_global_modlist(CI.paths_of(familie, "Spiel 2").profiles, ["Frisch"])
    f = _Fenster(familie, "Spiel 2")
    f._ci_fresh = {"Frisch"}
    assert f._ci_before_delete(["Frisch"]) == ["Frisch"]
    assert "Frisch" not in read_global_modlist(CI.paths_of(familie, "Spiel").profiles)


def test_umbenennen_loeschen_umzug_verknuepfung_und_merger_sind_abgesichert():
    from anvil.widgets import instance_manager_dialog as IMD
    from anvil._mainwindow import nexus, storage, tools, wardrobe_sync, framework_menu
    quelle = inspect.getsource(IMD)
    assert "rename_main_blocked" in quelle and "delete_owner_blocked" in quelle
    assert "delete_main_saves_note" in quelle
    assert "Wechsel abgelehnt" in inspect.getsource(nexus)
    assert inspect.getsource(storage).count("CI.is_child") >= 2
    assert "script_merger_child" in inspect.getsource(tools)
    assert "_ci_known_elsewhere" in inspect.getsource(wardrobe_sync)
    assert "_ci_framework_uninstall_ok" in inspect.getsource(framework_menu)


# ── Befunde Runde 2 ──────────────────────────────────────────────────

def test_dieselbe_instanz_neu_laden_fragt_nicht(familie, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: pytest.fail("gefragt"))
    f = _Fenster(familie, "Spiel 2")
    assert f._ci_switch_saves("Spiel 2") is True


def test_collection_mods_gehoeren_dem_zielprofil(familie):
    from anvil.core import mod_owners
    kind = CI.paths_of(familie, "Spiel 2").profiles
    (kind / "eve").mkdir(exist_ok=True)
    f = _Fenster(familie, "Spiel 2")
    f._current_profile_path = kind / "eve"
    f._separation_on = lambda: True
    f._ci_collection_take(["ModB"])
    assert mod_owners.owner_of("ModB", mod_owners.load_owners(kind)) == "eve"


def test_umbenennen_zieht_preset_trenner_der_anderen_mit(familie):
    daten = familie.load_instance("Spiel")
    daten["preset_separator"] = "Presets_separator"
    familie.save_instance("Spiel", daten)
    f = _Fenster(familie, "Spiel 2")
    f._current_mod_entries = []
    f._ci_renamed("Presets_separator", "Meine Presets_separator")
    assert familie.load_instance("Spiel")["preset_separator"] == "Meine Presets_separator"


def test_koerper_verwaltung_aus_blendet_keine_kleidung_aus():
    from anvil._mainwindow.wardrobe_ids import _WardrobeIdsMixin

    class W(_WardrobeIdsMixin):
        def _body_on(self):
            return False
    sichtbar = [SimpleNamespace(name="Kleid")]
    assert W()._wi_split(sichtbar) is sichtbar


def test_geteilte_ordner_in_neben_instanz_nicht_aenderbar():
    from anvil.widgets._settings_dialog import paths
    from anvil._mainwindow import menus, storage, storage_missing
    assert "readonly=kind" in inspect.getsource(paths)
    assert "SHARED_COMPONENTS" in inspect.getsource(storage)
    assert "SHARED_COMPONENTS" in inspect.getsource(storage_missing)
    assert "nicht abgelehnt" in inspect.getsource(menus)


# ── Architektur Runde 2 ──────────────────────────────────────────────

def test_ausgeschaltetes_framework_der_neben_instanz_warnt_nicht(familie, monkeypatch):
    (familie.instances_path() / "Spiel 2" / ".profiles" / "frameworks.txt").write_text(
        "-CET\n", encoding="utf-8")
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: pytest.fail("gewarnt"))
    assert _Fenster(familie, "Spiel")._ci_framework_uninstall_ok("CET") is True


def test_begleit_framework_und_download_ordner_beachten_die_familie():
    from anvil._mainwindow import frameworks, storage_missing
    assert "framework_off_elsewhere" in inspect.getsource(frameworks)
    assert "CI.main_name" in inspect.getsource(storage_missing._StorageMissingMixin._downloads_choose)


# ── Code Runde 4 ─────────────────────────────────────────────────────

def test_eigener_trenner_der_neben_instanz_wird_wirklich_geloescht(familie):
    mods = familie.instances_path() / "Spiel" / ".mods"
    (mods / "Nur hier_separator").mkdir()
    write_global_modlist(CI.paths_of(familie, "Spiel 2").profiles, ["Nur hier_separator"])
    f = _Fenster(familie, "Spiel 2")
    assert f._ci_before_delete(["Nur hier_separator"]) == ["Nur hier_separator"]
    assert "Nur hier_separator" not in read_global_modlist(CI.paths_of(familie, "Spiel").profiles)


def test_download_ordner_der_neben_instanz_wird_gegen_die_haupt_instanz_geprueft(familie, monkeypatch, tmp_path):
    from anvil._mainwindow import storage_missing as SM
    kind_ordner = familie.instances_path() / "Spiel 2" / "dl"
    kind_ordner.mkdir()
    monkeypatch.setattr(SM.QFileDialog, "getExistingDirectory", lambda *a, **k: str(kind_ordner))
    warn = []
    monkeypatch.setattr(SM.QMessageBox, "warning", lambda *a, **k: warn.append(a[2]))

    class W(SM._StorageMissingMixin):
        instance_manager = familie

        def _instance_still(self, name):
            return True
    assert W()._downloads_choose("Spiel 2", tmp_path / "weg") is False
    assert warn      # Ordner in der Neben-Instanz: gälte für die ganze Familie


def test_nach_loeschen_einer_neben_instanz_laedt_die_liste_neu():
    from anvil._mainwindow import menus
    from anvil.widgets import toolbar, instance_manager_dialog as IMD
    assert "self.family_changed = True" in inspect.getsource(IMD)
    for modul in (menus, toolbar):
        quelle = inspect.getsource(modul)
        assert "family_changed" in quelle and "_reload_mod_list()" in quelle
