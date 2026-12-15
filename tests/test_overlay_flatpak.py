"""Flatpak-Zweig des Mount-Moduls: Host-Aufrufe per flatpak-spawn."""

import subprocess
from pathlib import Path
from unittest.mock import patch

from anvil.core import overlay_mount
from anvil.core.translator import tr


def _lauf(rc: int = 0, out: str = "", err: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=rc, stdout=out, stderr=err)


def _conf(tmp_path: Path) -> Path:
    conf = tmp_path / "mount.conf"
    conf.write_text(
        f"MOUNT={tmp_path}/game|{tmp_path}/stage|{tmp_path}/upper|{tmp_path}/work\n",
        encoding="utf-8",
    )
    return conf


def test_mount_läuft_im_flatpak_auf_dem_host(tmp_path: Path) -> None:
    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount, "SYSTEM_HELPER", tmp_path / "fehlt"),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf()) as run,
    ):
        ok, _ = overlay_mount.mount(tmp_path, _conf(tmp_path))
    assert ok
    cmd = run.call_args[0][0]
    assert cmd[:2 + len(overlay_mount._ALS_ROOT)] == ["flatpak-spawn", "--host", *overlay_mount._ALS_ROOT]


def test_umount_läuft_im_flatpak_auf_dem_host(tmp_path: Path) -> None:
    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount, "SYSTEM_HELPER", tmp_path / "fehlt"),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf()) as run,
    ):
        ok, _ = overlay_mount.purge_mounts(tmp_path, _conf(tmp_path))
    assert ok
    cmd = run.call_args[0][0]
    assert cmd[:2 + len(overlay_mount._ALS_ROOT)] == ["flatpak-spawn", "--host", *overlay_mount._ALS_ROOT]


def test_is_mounted_fragt_den_host(tmp_path: Path) -> None:
    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf(out="overlay\n")) as run,
    ):
        assert overlay_mount.is_mounted(tmp_path) is True
    cmd = run.call_args[0][0]
    assert cmd[:3] == ["flatpak-spawn", "--host", "findmnt"]


def test_polkit_regel_prueft_host_pfade(tmp_path: Path) -> None:
    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf()) as run,
    ):
        assert overlay_mount.polkit_rule_installed(tmp_path, "marc") is True
    cmd = run.call_args[0][0]
    assert cmd[:2] == ["flatpak-spawn", "--host"]
    assert "stat -c %u" in cmd[4]

    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf(rc=1)),
    ):
        assert overlay_mount.polkit_rule_installed(tmp_path, "marc") is False


def test_polkit_einrichtung_läuft_auf_dem_host(tmp_path: Path) -> None:
    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf()) as run,
    ):
        ok, _ = overlay_mount.install_polkit_rule(tmp_path, "marc")
    assert ok
    cmd = run.call_args[0][0]
    assert cmd[:2 + len(overlay_mount._ALS_ROOT)] == ["flatpak-spawn", "--host", *overlay_mount._ALS_ROOT]


def test_helferwahl_nimmt_nur_den_aktuellen_systemhelfer(tmp_path: Path) -> None:
    """Im Flatpak ist /usr/local unsichtbar -- die Host-Prüfung entscheidet.

    Ein veralteter Systemhelfer kennt die Prüfungen der neuen Fassung nicht
    und wird darum nicht mehr benutzt.
    """
    from anvil.core._overlay_helper import HELPER_VERSION

    als_text = ["bash", "-c", overlay_mount.HELPER, "anvil-overlay-mount"]
    for version, erwartet in (
        (HELPER_VERSION, [str(tmp_path / "unsichtbar")]),
        (HELPER_VERSION - 1, als_text),
        (None, als_text),
    ):
        with (
            patch.object(overlay_mount, "is_flatpak", return_value=True),
            patch.object(overlay_mount, "SYSTEM_HELPER", tmp_path / "unsichtbar"),
            patch.object(overlay_mount, "system_helper_version", return_value=version),
        ):
            assert overlay_mount._helfer_für_aufruf() == erwartet


def test_helferversion_wird_auf_dem_host_gelesen(tmp_path: Path) -> None:
    kopf = "#!/bin/bash\n# anvil-helper-version: 7\n"
    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount, "polkit_rule_installed", return_value=True),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf(out=kopf)) as run,
    ):
        assert overlay_mount.system_helper_version() == 7
    assert run.call_args[0][0][:3] == ["flatpak-spawn", "--host", "head"]
    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount, "polkit_rule_installed", return_value=True),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf(out="#!/bin/bash\n")),
    ):
        # Die alte Fassung trug noch keine Versionszeile
        assert overlay_mount.system_helper_version() == 0


def test_anforderungen_pruefen_pkexec_auf_dem_host() -> None:
    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount, "host_which", return_value=None),
        patch.object(Path, "read_text", return_value="nodev\ttmpfs\nnodev\toverlay\n"),
    ):
        # pkexec und python3 fehlen auf dem Host
        assert overlay_mount.mount_requirements() == [
            tr("overlay.no_pkexec"), tr("overlay.no_python")]

    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount, "host_which", return_value="/usr/bin/pkexec"),
        patch.object(Path, "read_text", return_value="nodev\ttmpfs\nnodev\toverlay\n"),
    ):
        assert overlay_mount.mount_requirements() == []


def test_kernelmodul_wird_auf_dem_host_geprueft() -> None:
    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount, "host_which", return_value="/usr/bin/pkexec"),
        patch.object(Path, "read_text", return_value="nodev\ttmpfs\n"),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf(rc=1)),
    ):
        assert len(overlay_mount.mount_requirements()) == 1

    with (
        patch.object(overlay_mount, "is_flatpak", return_value=True),
        patch.object(overlay_mount, "host_which", return_value="/usr/bin/pkexec"),
        patch.object(Path, "read_text", return_value="nodev\ttmpfs\n"),
        patch.object(overlay_mount.subprocess, "run", return_value=_lauf(rc=0)),
    ):
        assert overlay_mount.mount_requirements() == []
