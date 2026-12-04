"""Overlay-Fehlerfälle aus der Prüfung vom 04.12.: Abhängen, Reihenfolge, Hardlinks."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from anvil.core import overlay_deployer as od
from anvil.core.mod_deployer import DeployResult
from anvil.core.mod_list_io import write_active_mods, write_global_modlist
from anvil.core.overlay_deployer import OverlayDeployer
from anvil.core.translator import tr
from anvil.widgets._game_panel.deploy import _DeployMixin


def _instance(tmp_path: Path):
    instance, game = tmp_path / "Instance", tmp_path / "Game"
    (instance / ".profiles" / "Default").mkdir(parents=True)
    (instance / ".mods").mkdir()
    game.mkdir()
    return instance, game, instance / ".mods", instance / ".profiles"


def _mod(mods: Path, name: str, files: dict[str, str]) -> None:
    for rel, text in files.items():
        ziel = mods / name / rel
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(text, encoding="utf-8")


@pytest.fixture
def helfer(monkeypatch: pytest.MonkeyPatch):
    """Kein pkexec: Aufrufe werden mitgeschrieben, Antwort einstellbar."""
    stand = SimpleNamespace(aufrufe=[], antwort=(True, ""), gemountet=False)

    def purge(base, conf):
        stand.aufrufe.append(("purge", conf.read_text(encoding="utf-8")))
        if stand.antwort[0]:
            stand.gemountet = False
        return stand.antwort

    def mount(base, conf):
        stand.aufrufe.append(("mount", conf.read_text(encoding="utf-8")))
        if stand.antwort[0]:
            stand.gemountet = True
        return stand.antwort

    monkeypatch.setattr(OverlayDeployer, "check_requirements", lambda self: [])
    monkeypatch.setattr(od, "purge_mounts", purge)
    monkeypatch.setattr(od, "mount", mount)
    monkeypatch.setattr(od, "is_mounted", lambda ziel: stand.gemountet)
    return stand


def _eingehängt(tmp_path: Path, helfer) -> OverlayDeployer:
    instance, game, mods, profiles = _instance(tmp_path)
    _mod(mods, "M", {"archive/a.archive": "x"})
    write_global_modlist(profiles, ["M"])
    write_active_mods(profiles / "Default", {"M"})
    deployer = OverlayDeployer(instance, game)
    assert deployer.deploy().success
    assert deployer.finish_deploy() == (True, "")
    helfer.aufrufe.clear()
    return deployer


# ── Abhängen (A4, B3) ───────────────────────────────────────────────

def test_abgebrochenes_abhängen_lässt_alles_liegen(tmp_path: Path, helfer) -> None:
    deployer = _eingehängt(tmp_path, helfer)
    helfer.antwort = (False, "")

    ergebnis = deployer.purge()

    assert not ergebnis.success
    assert ergebnis.errors == [tr("overlay.unmount_aborted")]
    assert deployer.mount_conf_path.is_file()
    assert deployer.stage_dir.is_dir()
    assert deployer.is_deployed()


def test_hängt_es_danach_noch_bleibt_alles_liegen(tmp_path: Path, helfer, monkeypatch) -> None:
    deployer = _eingehängt(tmp_path, helfer)
    monkeypatch.setattr(od, "is_mounted", lambda ziel: True)

    ergebnis = deployer.purge()

    assert not ergebnis.success
    assert "Game" in ergebnis.errors[0]
    assert deployer.stage_dir.is_dir()


def test_ohne_mount_kein_passwort(tmp_path: Path, helfer) -> None:
    """Nichts eingehängt: abräumen geht ohne pkexec."""
    deployer = _eingehängt(tmp_path, helfer)
    helfer.gemountet = False

    ergebnis = deployer.purge()

    assert ergebnis.success, ergebnis.errors
    assert helfer.aufrufe == []
    assert not deployer.stage_root.exists()
    assert not deployer.mount_conf_path.exists()
    assert not (deployer.upper_dir.parent / ".anvil-work-.overwrite").exists()


def test_ohne_mount_conf_hilft_das_manifest(tmp_path: Path, helfer) -> None:
    """Ältere Fassungen löschten mount.conf auch, wenn das Abhängen scheiterte."""
    deployer = _eingehängt(tmp_path, helfer)
    deployer.mount_conf_path.unlink()

    ergebnis = deployer.purge()

    assert ergebnis.success, ergebnis.errors
    (aktion, conf), = helfer.aufrufe
    assert aktion == "purge"
    assert f"ZIEL={deployer._game_path}" in conf
    # Der Arbeitsordner steht im Manifest -- der alte Ort wäre falsch
    assert f"WORK={deployer.upper_dir.parent}/.anvil-work-.overwrite/m0" in conf


def test_altes_conf_format_wird_umgeschrieben(tmp_path: Path, helfer) -> None:
    deployer = _eingehängt(tmp_path, helfer)
    deployer.mount_conf_path.write_text(
        f"MOUNT={deployer._game_path}|{deployer.stage_dir}:{deployer._game_path}|"
        f"{deployer.upper_dir}|{deployer.work_dir}/m0\n", encoding="utf-8")

    assert deployer.purge().success
    (_aktion, conf), = helfer.aufrufe
    assert conf.splitlines()[0] == "MOUNT"
    assert f"WORK={deployer.work_dir}/m0" in conf


# ── Bauen, dann einhängen (A8, A9, A16) ─────────────────────────────

def test_deploy_hängt_noch_nicht_ein(tmp_path: Path, helfer) -> None:
    instance, game, mods, profiles = _instance(tmp_path)
    _mod(mods, "M", {"archive/a.archive": "x"})
    write_global_modlist(profiles, ["M"])
    write_active_mods(profiles / "Default", {"M"})
    deployer = OverlayDeployer(instance, game)

    assert deployer.deploy().success
    assert helfer.aufrufe == []
    assert deployer.finish_deploy() == (True, "")
    assert [a for a, _ in helfer.aufrufe] == ["mount"]


def test_abgebrochenes_einhängen_ist_ein_fehler(tmp_path: Path, helfer) -> None:
    instance, game, mods, profiles = _instance(tmp_path)
    _mod(mods, "M", {"archive/a.archive": "x"})
    write_global_modlist(profiles, ["M"])
    write_active_mods(profiles / "Default", {"M"})
    deployer = OverlayDeployer(instance, game)
    deployer.deploy()
    helfer.antwort = (False, "")

    assert deployer.finish_deploy() == (False, tr("overlay.mount_aborted"))


def test_fehlender_trennerordner_wird_gemeldet(tmp_path: Path, helfer) -> None:
    instance, game, mods, profiles = _instance(tmp_path)
    fehlt = tmp_path / "Dokumente" / "My Games"
    _mod(mods, "Woanders", {"a.ini": "x"})
    write_global_modlist(profiles, ["extern_separator", "Woanders"])
    write_active_mods(profiles / "Default", {"extern_separator", "Woanders"})
    deployer = OverlayDeployer(instance, game)
    deployer.set_separator_deploy_paths({"extern_separator": str(fehlt)})

    ergebnis = deployer.deploy()

    assert not ergebnis.success
    assert tr("overlay.target_missing", path=str(fehlt)) in ergebnis.errors


class _Panel:
    """Nur was silent_deploy anfasst -- ohne Plugin."""

    def __init__(self, deployer, shim=None):
        self._deployer = deployer
        self._current_plugin = shim
        self._current_game_path = Path("/spiel") if shim else None
        self._instance_path = Path("/inst") if shim else None
        self.reihenfolge: list[str] = []

    def _refresh_skipped_mods(self):
        pass

    def _apply_proton_dll_overrides(self):
        pass

    def _deploy_proton_shims(self, files):
        self.reihenfolge.append("shims")


class _Deployer:
    def __init__(self, reihenfolge, antwort):
        self._reihenfolge, self._antwort = reihenfolge, antwort

    def deploy(self):
        self._reihenfolge.append("bauen")
        return DeployResult()

    def finish_deploy(self):
        self._reihenfolge.append("einhängen")
        return self._antwort


def test_eingehängt_wird_erst_nach_den_shims() -> None:
    plugin = SimpleNamespace(ProtonShimFiles=["x.dll"],
                             get_installed_frameworks=lambda: [("F", True)])
    panel = _Panel(None, plugin)
    panel._deployer = _Deployer(panel.reihenfolge, (True, ""))

    ergebnis = _DeployMixin.silent_deploy(panel)

    assert ergebnis.success
    assert panel.reihenfolge == ["bauen", "shims", "einhängen"]


def test_scheitert_das_einhängen_startet_nichts() -> None:
    panel = _Panel(None)
    panel._deployer = _Deployer(panel.reihenfolge, (False, "abgebrochen"))

    ergebnis = _DeployMixin.silent_deploy(panel)

    assert not ergebnis.success
    assert ergebnis.errors == ["abgebrochen"]


# ── Nie in Original-Mods schreiben (A10) ────────────────────────────

def test_ladeliste_schreibt_nicht_in_die_mod(tmp_path: Path, helfer) -> None:
    instance, game, mods, profiles = _instance(tmp_path)
    _mod(mods, "M", {"archive/pc/mod/a.archive": "x", "archive/pc/mod/modlist.txt": "VON DER MOD"})
    write_global_modlist(profiles, ["M"])
    write_active_mods(profiles / "Default", {"M"})
    deployer = OverlayDeployer(instance, game,
                               archive_load_order_file="archive/pc/mod/modlist.txt")

    assert deployer.deploy().success

    assert (mods / "M" / "archive/pc/mod/modlist.txt").read_text(encoding="utf-8") == "VON DER MOD"
    liste = deployer.stage_dir / "archive/pc/mod/modlist.txt"
    assert liste.read_text(encoding="utf-8").split() == ["a.archive"]


def test_shim_überschreibt_keine_mod(tmp_path: Path, monkeypatch) -> None:
    from anvil.widgets._game_panel import proton_shims

    quelle = tmp_path / "anvil" / "data" / "shims" / "skyrimse"
    quelle.mkdir(parents=True)
    (quelle / "winhttp.dll").write_text("SHIM", encoding="utf-8")
    monkeypatch.setattr(proton_shims, "get_anvil_base", lambda: tmp_path / "anvil")
    mod_datei = tmp_path / "mods" / "Preloader" / "winhttp.dll"
    mod_datei.parent.mkdir(parents=True)
    mod_datei.write_text("VON DER MOD", encoding="utf-8")
    schicht = tmp_path / "stage"
    schicht.mkdir()
    os.link(mod_datei, schicht / "winhttp.dll")
    panel = SimpleNamespace(
        _current_plugin=SimpleNamespace(GameShortName="SkyrimSE"),
        _use_overlay=True, _deployer=SimpleNamespace(stage_dir=schicht),
        _current_game_path=tmp_path / "spiel", _instance_path=None)

    proton_shims._ProtonShimsMixin._deploy_proton_shims(panel, ["winhttp.dll"])

    assert mod_datei.read_text(encoding="utf-8") == "VON DER MOD"
    assert (schicht / "winhttp.dll").read_text(encoding="utf-8") == "SHIM"


# ── Umschalten bei laufendem Spiel (A11) ────────────────────────────

class _Umschalter:
    def __init__(self, läuft: bool, deployer):
        self._use_overlay = True
        self._deployer = deployer
        self._läuft = läuft
        self._instance_path = None
        self._current_game_path = None

    def is_game_running(self):
        return self._läuft


def test_abschalten_bei_laufendem_spiel_hängt_nicht_ab() -> None:
    gerufen = []
    deployer = SimpleNamespace(purge=lambda: gerufen.append(1) or DeployResult())

    _DeployMixin.set_overlay_enabled(_Umschalter(True, deployer), False)
    assert gerufen == []

    _DeployMixin.set_overlay_enabled(_Umschalter(False, deployer), False)
    assert gerufen == [1]


def test_symlink_betrieb_räumt_alte_schicht_ab(tmp_path: Path, helfer) -> None:
    deployer = _eingehängt(tmp_path, helfer)
    panel = SimpleNamespace(_use_overlay=False, _instance_path=deployer._instance_path,
                            _current_game_path=deployer._game_path,
                            _overwrite_path=None, is_game_running=lambda: False)

    ergebnis = _DeployMixin._purge_stale_overlay(panel)

    assert ergebnis.success
    assert not deployer.is_deployed()
    assert helfer.gemountet is False


# ── Umgebung (A6, A7) ───────────────────────────────────────────────

@pytest.mark.parametrize("fs", ["vfat", "exfat", "ntfs3", "fuseblk", "nfs4", "tmpfs"])
def test_ungeeignete_dateisysteme_werden_gemeldet(tmp_path: Path, monkeypatch, fs) -> None:
    monkeypatch.setattr(od, "mount_requirements", lambda: [])
    monkeypatch.setattr(od, "filesystem_of", lambda p: fs)
    assert od.environment_problems(tmp_path, tmp_path) == [
        tr("overlay.bad_filesystem", fs=fs)]


def test_mods_auf_anderem_laufwerk_werden_angesagt(tmp_path: Path, monkeypatch) -> None:
    geräte = {"mods": 1, "inst": 2}
    monkeypatch.setattr(od, "_gerät", lambda p: geräte[p.name])
    assert od.environment_warnings(tmp_path / "mods", tmp_path / "inst") == [
        tr("overlay.mods_other_drive")]
    geräte["inst"] = 1
    assert od.environment_warnings(tmp_path / "mods", tmp_path / "inst") == []


# ── Kaputte oder fremde Angaben (Prüfung Runde 1) ───────────────────

def test_halbe_mount_conf_leert_nicht_den_startordner(tmp_path: Path, helfer, monkeypatch) -> None:
    deployer = _eingehängt(tmp_path, helfer)
    helfer.gemountet = False
    start = tmp_path / "Home"
    (start / "Dokumente").mkdir(parents=True)
    (start / "Dokumente" / "wichtig.txt").write_text("x", encoding="utf-8")
    monkeypatch.chdir(start)
    deployer.mount_conf_path.write_text(
        f"MOUNT\nZIEL={deployer._game_path}\nLOWER={deployer.stage_dir}\n", encoding="utf-8")

    assert deployer.purge().success

    assert (start / "Dokumente" / "wichtig.txt").is_file()


def test_fremder_arbeitsordner_wird_nicht_geleert(tmp_path: Path, helfer) -> None:
    deployer = _eingehängt(tmp_path, helfer)
    helfer.gemountet = False
    fremd = tmp_path / "Dokumente"
    fremd.mkdir()
    (fremd / "wichtig.txt").write_text("x", encoding="utf-8")
    eintrag = od.read_mount_conf(deployer.mount_conf_path)[0]
    eintrag.work = fremd
    od.write_mount_conf(deployer.mount_conf_path, [eintrag])

    deployer.purge()

    assert (fremd / "wichtig.txt").is_file()


def test_kein_passwort_nur_für_reste(tmp_path: Path, helfer, monkeypatch) -> None:
    """Root-eigener Arbeitsordner, aber nichts eingehängt: kein pkexec."""
    deployer = _eingehängt(tmp_path, helfer)
    helfer.gemountet = False
    monkeypatch.setattr(od, "_räume_work", lambda work: False)

    assert deployer.purge().success
    assert helfer.aufrufe == []


def test_unbekannter_mount_zustand_gilt_als_eingehängt(tmp_path: Path, helfer, monkeypatch) -> None:
    deployer = _eingehängt(tmp_path, helfer)
    monkeypatch.setattr(od, "is_mounted", lambda ziel: None)

    ergebnis = deployer.purge()

    assert [a for a, _ in helfer.aufrufe] == ["purge"]
    assert not ergebnis.success and ergebnis.overlay_still_mounted
    assert deployer.stage_dir.is_dir()
    assert deployer.mount_conf_path.is_file()


def test_ohne_conf_und_manifest_wird_der_spielordner_geprüft(tmp_path: Path, helfer) -> None:
    deployer = _eingehängt(tmp_path, helfer)
    deployer.mount_conf_path.unlink()
    deployer.manifest_path.unlink()

    deployer.purge()

    (_aktion, conf), = helfer.aufrufe
    assert f"ZIEL={deployer._game_path}" in conf


def test_ohne_mods_aber_mit_shim_wird_eingehängt(tmp_path: Path, helfer) -> None:
    """F4SE/SKSE von Hand installiert: Der Shim muss ins Spiel wie bei Symlinks."""
    instance, game, _mods, profiles = _instance(tmp_path)
    write_global_modlist(profiles, [])
    write_active_mods(profiles / "Default", set())
    deployer = OverlayDeployer(instance, game)
    assert deployer.deploy().success
    (deployer.stage_dir / "winhttp.dll").write_text("SHIM", encoding="utf-8")

    assert deployer.finish_deploy() == (True, "")
    assert [a for a, _ in helfer.aufrufe] == ["mount"]


def test_instanzwechsel_nimmt_die_schicht_des_alten_spiels_nicht_ab(tmp_path: Path) -> None:
    from PySide6.QtWidgets import QApplication
    from anvil.widgets.game_panel import GamePanel

    _app = QApplication.instance() or QApplication([])
    gerufen: list[int] = []
    panel = GamePanel()
    panel._instance_path = tmp_path / "Cyberpunk"
    panel._use_overlay = True
    panel._deployer = SimpleNamespace(purge=lambda: gerufen.append(1) or DeployResult())
    (tmp_path / "Skyrim").mkdir()

    panel.update_game("Skyrim", tmp_path / "Skyrim", None, None, "",
                      instance_dir=tmp_path / "SkyrimInstanz")
    panel.set_overlay_enabled(False)

    assert gerufen == []
    assert panel._deployer is None


def test_reste_im_arbeitsordner_werden_vor_dem_einhängen_geleert(tmp_path: Path, helfer) -> None:
    """Nach einem Absturz liegt der Ordner des Kernels noch da (Rechte 000)."""
    instance, game, mods, profiles = _instance(tmp_path)
    _mod(mods, "M", {"archive/a.archive": "x"})
    write_global_modlist(profiles, ["M"])
    write_active_mods(profiles / "Default", {"M"})
    rest = instance / ".anvil-work-.overwrite" / "m0" / "work"
    rest.mkdir(parents=True)
    (rest / "#1a").write_text("halb kopiert", encoding="utf-8")
    rest.chmod(0)

    assert OverlayDeployer(instance, game).deploy().success

    assert list(rest.parent.iterdir()) == []


def test_nach_abbruch_nicht_gleich_nochmal_fragen(tmp_path: Path, helfer, monkeypatch) -> None:
    """Umschalten ruft purge() an mehreren Stellen kurz nacheinander."""
    deployer = _eingehängt(tmp_path, helfer)
    helfer.antwort = (False, "")

    assert not deployer.purge().success
    zweiter = OverlayDeployer(deployer._instance_path, deployer._game_path).purge()

    assert [a for a, _ in helfer.aufrufe] == ["purge"]
    assert zweiter.overlay_still_mounted
    assert zweiter.errors == [tr("overlay.unmount_aborted")]

    # Später fragt Anvil wieder
    monkeypatch.setattr(od, "_NICHT_NOCHMAL_SEKUNDEN", 0.0)
    helfer.antwort = (True, "")
    assert deployer.purge().success
    assert [a for a, _ in helfer.aufrufe] == ["purge", "purge"]


def test_ineinanderliegende_ziele_werden_abgelehnt(tmp_path: Path, helfer) -> None:
    instance, game, mods, profiles = _instance(tmp_path)
    innen = game / "Dokumente"
    innen.mkdir()
    _mod(mods, "Haupt", {"a.txt": "x"})
    _mod(mods, "Woanders", {"b.ini": "x"})
    write_global_modlist(profiles, ["Haupt", "extern_separator", "Woanders"])
    write_active_mods(profiles / "Default", {"Haupt", "extern_separator", "Woanders"})
    deployer = OverlayDeployer(instance, game)
    deployer.set_separator_deploy_paths({"extern_separator": str(innen)})

    ergebnis = deployer.deploy()

    assert not ergebnis.success
    assert ergebnis.errors == [tr("overlay.nested_targets", a=str(game), b=str(innen))]
    assert not deployer.mount_conf_path.exists()
