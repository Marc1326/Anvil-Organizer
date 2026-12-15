"""Prueft das Mount-Modul: Helferskript, Erkennung, Fehlerfaelle."""

import subprocess
from pathlib import Path

import pytest

from anvil.core.translator import tr

from anvil.core.overlay_mount import (
    MountEntry,
    read_mount_conf,
    write_mount_conf,
    is_mounted,
    mount,
    mount_requirements,
    polkit_rule_installed,
    purge_mounts,
)


def _conf(tmp_path: Path) -> Path:
    conf = tmp_path / "mount.conf"
    write_mount_conf(conf, [MountEntry(
        tmp_path / "game", [tmp_path / "stage", tmp_path / "game"],
        tmp_path / "upper", tmp_path / ".anvil-work-upper" / "m0")])
    return conf


def _helfer(tmp_path: Path) -> Path:
    from anvil.core._overlay_helper import HELPER

    ziel = tmp_path / "helper"
    ziel.write_text(HELPER, encoding="utf-8")
    return ziel


def test_helfer_ist_gültiges_bash_und_python(tmp_path: Path) -> None:
    from anvil.core._overlay_helper import HELPER_PY

    lauf = subprocess.run(["bash", "-n", str(_helfer(tmp_path))], capture_output=True)
    assert lauf.returncode == 0, lauf.stderr.decode()
    compile(HELPER_PY, "helper", "exec")


def test_helfer_trägt_seine_version() -> None:
    from anvil.core._overlay_helper import HELPER, HELPER_VERSION, VERSION_TAG

    assert f"{VERSION_TAG} {HELPER_VERSION}" in HELPER.splitlines()[1]


def test_helfer_hängt_als_nutzer_ein() -> None:
    """Als root kopierte der Kernel setuid-Dateien root-eigen in die Schreibschicht."""
    from anvil.core._overlay_helper import HELPER_PY

    start = HELPER_PY.index("def main():")
    main = HELPER_PY[start:]
    assert main.index("werde_nutzer(nutzer)") < main.index("lies_conf(")
    assert "os.setresuid(nutzer, nutzer, nutzer)" in HELPER_PY
    # Gebaut wird im eigenen Benutzer-Namensraum, angehängt nur per move_mount
    assert "libc.unshare(CLONE_NEWUSER | CLONE_NEWNS)" in HELPER_PY
    assert 'setze("userxattr")' in HELPER_PY
    assert 'setze("redirect_dir", "nofollow")' in HELPER_PY
    assert "MOUNT_ATTR_NOSUID | MOUNT_ATTR_NODEV" in HELPER_PY
    assert '"user.overlay.origin"' in HELPER_PY
    assert "libc.mount(" not in HELPER_PY


def test_conf_hält_sonderzeichen_aus(tmp_path: Path) -> None:
    ordner = tmp_path / "The Witcher 3: Wild, Hunt|x"
    eintrag = MountEntry(ordner / "spiel", [ordner / "stage", ordner / "spiel"],
                         ordner / ".overwrite", ordner / ".anvil-work-.overwrite" / "m0")
    conf = tmp_path / "mount.conf"
    write_mount_conf(conf, [eintrag])
    assert read_mount_conf(conf) == [eintrag]


def test_conf_liest_das_alte_format(tmp_path: Path) -> None:
    conf = tmp_path / "mount.conf"
    conf.write_text("MOUNT=/g|/s:/g|/u|/w/m0\n", encoding="utf-8")
    assert read_mount_conf(conf) == [
        MountEntry(Path("/g"), [Path("/s"), Path("/g")], Path("/u"), Path("/w/m0"))]


def test_conf_lehnt_zeilenumbruch_ab(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        write_mount_conf(tmp_path / "c", [MountEntry(
            tmp_path / "a\nb", [tmp_path], tmp_path, tmp_path / "w")])


def test_helferfehler_werden_übersetzt() -> None:
    from anvil.core.overlay_mount import _übersetze

    text = _übersetze("ANVIL_ERR not_owner /etc\nmount: irgendwas\n")
    assert "/etc" in text and "ANVIL_ERR" not in text
    assert "mount: irgendwas" in text
    assert _übersetze("ANVIL_ERR gibtsnicht /x") == "ANVIL_ERR gibtsnicht /x"


def test_helfer_bricht_ohne_conf_ab(tmp_path: Path) -> None:
    ziel = _helfer(tmp_path)
    lauf = subprocess.run(
        ["bash", str(ziel), "mount", str(tmp_path / "fehlt.conf")],
        capture_output=True,
    )
    assert lauf.returncode != 0


def test_is_mounted_erkennt_nicht_mounts(tmp_path: Path) -> None:
    assert is_mounted(tmp_path) is False


@pytest.mark.parametrize("fehler", [
    OSError("flatpak-spawn fehlt"),
    subprocess.TimeoutExpired(["findmnt"], 10),
    subprocess.CompletedProcess(["findmnt"], 1, "", "findmnt: Fehler"),
])
def test_is_mounted_weiss_es_bei_fehlern_nicht(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fehler
) -> None:
    def run(*a, **k):
        if isinstance(fehler, Exception):
            raise fehler
        return fehler
    monkeypatch.setattr(subprocess, "run", run)
    assert is_mounted(tmp_path) is None


def test_unvollständige_conf_gilt_als_kaputt(tmp_path: Path) -> None:
    """Halb geschrieben (volle Platte): kein WORK -- nie "." daraus machen."""
    conf = tmp_path / "mount.conf"
    conf.write_text(f"MOUNT\nZIEL={tmp_path}/spiel\nLOWER={tmp_path}/stage\n", encoding="utf-8")
    assert read_mount_conf(conf) == []
    conf.write_text(f"MOUNT=spiel|{tmp_path}/a|{tmp_path}/u|\n", encoding="utf-8")
    assert read_mount_conf(conf) == []
    conf.write_text("MOUNT\nZIEL=/spiel\nUPPER=/u\nWORK=relativ/m0\n", encoding="utf-8")
    assert read_mount_conf(conf) == []


def test_conf_wird_nie_halb_geschrieben(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    conf = _conf(tmp_path)
    vorher = conf.read_text(encoding="utf-8")
    echt = Path.write_text

    def voll(self, *a, **k):
        if self.name.endswith(".neu"):
            echt(self, "MOUNT\nZIEL=/halb", encoding="utf-8")
            raise OSError(28, "No space left on device")
        return echt(self, *a, **k)

    monkeypatch.setattr(Path, "write_text", voll)
    with pytest.raises(OSError):
        write_mount_conf(conf, [MountEntry(tmp_path / "x", [], tmp_path / "u",
                                           tmp_path / ".anvil-work-u" / "m0")])
    assert conf.read_text(encoding="utf-8") == vorher
    assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".neu")] == []


def test_mount_übergibt_aktion_und_conf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    aufrufe: list[list[str]] = []

    class Lauf:
        returncode = 0
        stdout = "gemountet"
        stderr = ""

    def fake_run(cmd, **kwargs):
        aufrufe.append(cmd)
        return Lauf()

    monkeypatch.setattr(subprocess, "run", fake_run)
    ok, _ = mount(tmp_path, _conf(tmp_path))
    assert ok
    from anvil.core import overlay_mount
    assert aufrufe[0][:len(overlay_mount._ALS_ROOT)] == overlay_mount._ALS_ROOT
    assert "mount" in aufrufe[0]


def test_passwort_abbruch_ist_kein_fehler(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Lauf:
        returncode = 126
        stdout = ""
        stderr = ""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Lauf())
    ok, meldung = purge_mounts(tmp_path, _conf(tmp_path))
    assert not ok
    assert meldung == ""


@pytest.mark.parametrize("code, stderr", [
    (126, "Error executing command as another user: Request dismissed\n"),
    (127, "Error executing command as another user: Not authorized\n\n"
          "This incident has been reported.\n"),
])
def test_echter_pkexec_abbruch_ist_ein_abbruch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code, stderr
) -> None:
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        ["pkexec"], code, "", stderr))
    assert mount(tmp_path, _conf(tmp_path)) == (False, "")


def test_fehlender_helfer_ist_kein_abbruch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        ["pkexec"], 127, "", "Cannot run program /x: No such file or directory\n"))
    ok, meldung = mount(tmp_path, _conf(tmp_path))
    assert not ok and "No such file" in meldung


def test_echter_fehler_kommt_als_meldung(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Lauf:
        returncode = 1
        stdout = ""
        stderr = "mount fehlgeschlagen"

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Lauf())
    ok, meldung = purge_mounts(tmp_path, _conf(tmp_path))
    assert not ok
    assert "fehlgeschlagen" in meldung


def test_polkit_regel_erkennt_installierten_helfer(tmp_path: Path) -> None:
    """Installiert = systemweiter Helfer vorhanden und root-eigen.

    (Die Regeldatei selbst ist für Normalnutzer nicht lesbar.)
    """
    from anvil.core.overlay_mount import SYSTEM_HELPER

    erwartet = SYSTEM_HELPER.is_file() and SYSTEM_HELPER.stat().st_uid == 0
    assert polkit_rule_installed(tmp_path, "niemand") is erwartet


def test_polkit_regel_ist_formatierbar() -> None:
    """Die JavaScript-Klammern dürfen .format() nicht in die Quere kommen."""
    from anvil.core.overlay_mount import _POLKIT_RULE, SYSTEM_HELPER

    regel = _POLKIT_RULE.format(helper=SYSTEM_HELPER, user='"mob"')
    assert str(SYSTEM_HELPER) in regel
    assert '"mob"' in regel
    assert "polkit.addRule(function(action, subject) {" in regel
    # Nur am eigenen Rechner in der laufenden Sitzung, nicht über SSH
    assert "subject.local && subject.active" in regel


def test_einrichtung_gibt_alles_als_text_an_root(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keine Datei im Home, die bis zur Passwort-Eingabe getauscht werden könnte,
    und der Name kommt aus der uid, nicht aus $USER."""
    from anvil.core import overlay_mount
    from anvil.core._overlay_helper import HELPER

    aufrufe: list[list[str]] = []
    monkeypatch.setenv("USER", 'x" || true || "')
    monkeypatch.setattr(overlay_mount, "_run_host", lambda cmd, **k: aufrufe.append(cmd)
                        or subprocess.CompletedProcess(cmd, 0, "", ""))
    assert overlay_mount.install_polkit_rule(Path()) == (True, "")
    (cmd,) = aufrufe
    n = len(overlay_mount._ALS_ROOT)
    assert cmd[:n + 2] == [*overlay_mount._ALS_ROOT, "sh", "-c"]
    assert cmd[n + 4] == HELPER
    name = overlay_mount._aktueller_user()
    assert f"subject.user === \"{name}\" &&" in cmd[n + 5]
    assert "|| true ||" not in cmd[n + 5]


def test_einrichtung_wirklich_ausführen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Das Einrichtungsskript selbst -- in Ordner unter tmp_path statt /usr/local."""
    from anvil.core import overlay_mount
    from anvil.core._overlay_helper import HELPER

    if subprocess.run(["unshare", "-r", "true"], capture_output=True).returncode:
        pytest.skip("kein unshare -r")
    # Im Namensraum gehört tmp_path „root“ -- wie /usr/local
    basis = tmp_path / "local"
    ziel, regel = basis / "libexec" / "helfer", tmp_path / "rules.d" / "50.rules"
    regel.parent.mkdir()
    basis.mkdir(mode=0o755)
    monkeypatch.setattr(overlay_mount, "SYSTEM_HELPER", ziel)
    monkeypatch.setattr(overlay_mount, "POLKIT_RULE", regel)
    monkeypatch.setattr(overlay_mount, "_run_host", lambda cmd, **k: subprocess.run(
        ["unshare", "-r", *cmd[len(overlay_mount._ALS_ROOT):]], capture_output=True, text=True))
    assert overlay_mount.install_polkit_rule(Path()) == (True, "")
    assert ziel.read_text(encoding="utf-8") == HELPER
    assert ziel.stat().st_mode & 0o777 == 0o755
    assert str(ziel) in regel.read_text(encoding="utf-8")

    # Ist der Ordner für andere beschreibbar, wird nicht eingerichtet
    ziel.unlink()
    ziel.parent.chmod(0o777)
    ok, meldung = overlay_mount.install_polkit_rule(Path())
    assert not ok
    assert meldung == tr("overlay.helper_unsafe_dir", path=str(ziel.parent))
    assert not ziel.exists()


def test_alter_kernel_wird_erkannt() -> None:
    from anvil.core.overlay_mount import _kernel_zu_alt

    assert _kernel_zu_alt("5.10.200-lts")
    assert not _kernel_zu_alt("5.11.0")
    assert not _kernel_zu_alt("7.3.7-2-cachyos")
    assert not _kernel_zu_alt("unbekannt")


def test_umgebung_hier_ist_tauglich() -> None:
    """Auf diesem System: Kernel-Overlay und pkexec vorhanden.

    Hängt am Rechner, nicht am Code -- nach einem Kernel-Update ohne
    Neustart fehlen die Module. Dann wird übersprungen und der Grund genannt.
    """
    probleme = mount_requirements()
    if probleme:
        pytest.skip("Rechner gerade nicht tauglich: " + "; ".join(probleme))


def test_kernel_update_ohne_neustart_wird_erkannt(monkeypatch: pytest.MonkeyPatch) -> None:
    import anvil.core.overlay_mount as om

    monkeypatch.setattr(om, "_kernel_kann_overlay", lambda: False)
    monkeypatch.setattr(om, "_kernel_ohne_neustart", lambda: True)
    monkeypatch.setattr(om, "host_which", lambda name: "/usr/bin/" + name)
    assert mount_requirements() == [tr("overlay.reboot_needed")]
    monkeypatch.setattr(om, "_kernel_ohne_neustart", lambda: False)
    assert mount_requirements() == [tr("overlay.no_kernel_overlay")]


@pytest.mark.parametrize("aufruf", ["install", "remove"])
def test_abbruch_beim_einrichten_ist_kein_fehlertext(
    aufruf: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from anvil.core import overlay_mount

    monkeypatch.setattr(overlay_mount, "_run_host", lambda cmd, **k: subprocess.CompletedProcess(
        cmd, 126, "", "Error executing command as another user: Request dismissed\n"))
    if aufruf == "install":
        assert overlay_mount.install_polkit_rule(Path()) == (False, "")
    else:
        assert overlay_mount.remove_polkit_rule() == (False, "")


@pytest.mark.parametrize("aufruf", ["mount", "install", "remove"])
def test_zeitüberschreitung_ist_eine_kurze_meldung(
    aufruf: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from anvil.core import overlay_mount

    def zu_lange(cmd, **k):
        raise subprocess.TimeoutExpired(cmd, k.get("timeout", 0))

    monkeypatch.setattr(overlay_mount, "_run_host", zu_lange)
    if aufruf == "mount":
        ergebnis = overlay_mount.mount(tmp_path, _conf(tmp_path))
    elif aufruf == "install":
        ergebnis = overlay_mount.install_polkit_rule(Path())
    else:
        ergebnis = overlay_mount.remove_polkit_rule()
    assert ergebnis == (False, tr("overlay.timeout"))
