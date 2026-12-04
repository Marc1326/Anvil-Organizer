"""Der Root-Helfer wirklich ausgeführt -- in einem eigenen Namensraum.

``unshare -rm`` gibt einen Benutzer- und Mount-Namensraum, in dem ein
normaler Nutzer Overlays einhängen darf. Das echte System sieht davon
nichts. Gibt es den Namensraum nicht (Container, alter Kernel), wird
übersprungen.
"""

import json
import os
import pwd
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from anvil.core._overlay_helper import HELPER, HELPER_PY


def _ns_geht() -> bool:
    if shutil.which("unshare") is None:
        return False
    try:
        return subprocess.run(["unshare", "-rm", "true"], capture_output=True,
                               timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


pytestmark = pytest.mark.skipif(not _ns_geht(), reason="kein unshare -rm möglich")


def _helfer(tmp_path: Path) -> Path:
    ziel = tmp_path / "helper"
    ziel.write_text(HELPER, encoding="utf-8")
    return ziel


def _conf(pfad: Path, ziel, lowers, upper, work) -> Path:
    zeilen = ["MOUNT", f"ZIEL={ziel}", *(f"LOWER={p}" for p in lowers),
              f"UPPER={upper}", f"WORK={work}"]
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    return pfad


def _im_ns(skript: str, *argumente) -> subprocess.CompletedProcess:
    return subprocess.run(["unshare", "-rm", "bash", "-c", skript, "ns", *map(str, argumente)],
                          capture_output=True, text=True, timeout=60)


def _aufbau(tmp_path: Path):
    inst = tmp_path / "Inst: a,b"
    spiel = tmp_path / "Spiel: x,y"
    stage, upper, work = inst / ".overlay/stage/main", inst / ".overwrite", inst / ".anvil-work-.overwrite/m0"
    for ordner in (stage, upper, work, spiel):
        ordner.mkdir(parents=True)
    (stage / "mod.txt").write_text("mod", encoding="utf-8")
    (spiel / "spiel.txt").write_text("spiel", encoding="utf-8")
    return spiel, stage, upper, work


def test_einhängen_mit_doppelpunkt_und_komma(tmp_path: Path) -> None:
    spiel, stage, upper, work = _aufbau(tmp_path)
    conf = _conf(tmp_path / "m.conf", spiel, [stage, spiel], upper, work)
    lauf = _im_ns('h="$1"; c="$2"; s="$3"; bash "$h" mount "$c" || exit 9; '
                  'findmnt -n -r -o OPTIONS --mountpoint "$s" | tr , "\\n" | grep -x -e nosuid -e nodev; '
                  'ls "$s"; echo neu > "$s/neu.txt"; bash "$h" mount "$c" || exit 8; '
                  'findmnt -n -r -o SOURCE --mountpoint "$s" | wc -l; '
                  'bash "$h" purge "$c" || exit 7; ls -A "$s"',
                  _helfer(tmp_path), conf, spiel)
    assert lauf.returncode == 0, lauf.stderr
    zeilen = [z for z in lauf.stdout.splitlines()
              if not z.startswith(("gemountet:", "abgehaengt:"))]
    # eingehängt: Mod und Spiel zu sehen; zweites Einhängen stapelt nicht;
    # danach ist alles ab und nur das Spiel übrig
    assert zeilen == ["nosuid", "nodev", "mod.txt", "spiel.txt", "1", "spiel.txt"]
    assert (upper / "neu.txt").read_text(encoding="utf-8") == "neu\n"
    # Den Arbeitsordner des Kernels legt der Nutzer an, nicht root -- Anvil
    # räumt ihn selbst weg
    assert (work / "work").stat().st_uid == os.getuid()
    (work / "work").chmod(0o700)  # sonst kann pytest tmp_path nicht löschen


def test_fremder_ordner_wird_abgelehnt(tmp_path: Path) -> None:
    """Im Namensraum gehören Systemdateien „nobody“ -- wie fremde Ordner."""
    _spiel, stage, upper, work = _aufbau(tmp_path)
    conf = _conf(tmp_path / "m.conf", "/usr/share", [stage, "/usr/share"], upper, work)
    lauf = _im_ns('bash "$1" mount "$2"', _helfer(tmp_path), conf)
    assert lauf.returncode != 0
    assert "ANVIL_ERR not_owner /usr/share" in lauf.stderr


def test_symlink_auf_fremden_ordner_wird_abgelehnt(tmp_path: Path) -> None:
    _spiel, stage, upper, work = _aufbau(tmp_path)
    falle = tmp_path / "falle"
    falle.symlink_to("/usr/share")
    conf = _conf(tmp_path / "m.conf", falle, [stage, falle], upper, work)
    lauf = _im_ns('bash "$1" mount "$2"; findmnt -n --mountpoint /usr/share -t overlay',
                  _helfer(tmp_path), conf)
    assert "ANVIL_ERR not_owner" in lauf.stderr
    assert "overlay" not in lauf.stdout


def test_falscher_arbeitsordner_wird_abgelehnt(tmp_path: Path) -> None:
    spiel, stage, upper, _work = _aufbau(tmp_path)
    wertvoll = tmp_path / "Daten"
    wertvoll.mkdir()
    (wertvoll / "wichtig.txt").write_text("x", encoding="utf-8")
    conf = _conf(tmp_path / "m.conf", spiel, [stage, spiel], upper, wertvoll)
    lauf = _im_ns('bash "$1" mount "$2"', _helfer(tmp_path), conf)
    assert "ANVIL_ERR bad_work" in lauf.stderr
    assert [p.name for p in wertvoll.iterdir()] == ["wichtig.txt"]


def test_ziel_mit_eingehängtem_laufwerk_wird_abgelehnt(tmp_path: Path) -> None:
    """Das Overlay verdeckte den Untermount -- an seiner Stelle läge sonst etwas anderes."""
    spiel, stage, upper, work = _aufbau(tmp_path)
    (spiel / "platte").mkdir()
    conf = _conf(tmp_path / "m.conf", spiel, [stage, spiel], upper, work)
    lauf = _im_ns('mount -t tmpfs platte "$3/platte" || exit 9; bash "$1" mount "$2"; '
                  'findmnt -n -r -o FSTYPE --mountpoint "$3"',
                  _helfer(tmp_path), conf, spiel)
    assert "ANVIL_ERR submounts" in lauf.stderr
    assert "overlay" not in lauf.stdout


def test_fifo_hält_den_helfer_nicht_an(tmp_path: Path) -> None:
    spiel, stage, upper, work = _aufbau(tmp_path)
    os.mkfifo(tmp_path / "rohr.conf")
    os.mkfifo(tmp_path / "rohr")
    conf = _conf(tmp_path / "m.conf", spiel, [tmp_path / "rohr", spiel], upper, work)
    lauf = _im_ns('timeout 10 bash "$1" mount "$2"; echo "a=$?"; '
                  'timeout 10 bash "$1" mount "$3"; echo "b=$?"',
                  _helfer(tmp_path), tmp_path / "rohr.conf", conf)
    assert "a=1" in lauf.stdout and "b=1" in lauf.stdout, lauf.stdout
    assert "ANVIL_ERR no_conf" in lauf.stderr
    assert "ANVIL_ERR not_dir" in lauf.stderr


def test_systemordner_wird_auch_mit_passendem_besitzer_abgelehnt(tmp_path: Path) -> None:
    """Im Namensraum gehört ein frisch eingehängtes /srv dem Aufrufer."""
    _spiel, stage, upper, work = _aufbau(tmp_path)
    conf = _conf(tmp_path / "m.conf", "/srv", [stage, "/srv"], upper, work)
    lauf = _im_ns('mount -t tmpfs srv /srv || exit 9; bash "$1" mount "$2"; '
                  'findmnt -n -r -o FSTYPE --mountpoint /srv', _helfer(tmp_path), conf)
    assert "ANVIL_ERR system_dir /srv" in lauf.stderr
    assert lauf.stdout.split()[-1] == "tmpfs" and "overlay" not in lauf.stdout


def test_fremdes_overlay_bleibt_hängen(tmp_path: Path) -> None:
    spiel, stage, upper, work = _aufbau(tmp_path)
    fremd = tmp_path / "fremd"
    for name in ("l", "u", "w"):
        (fremd / name).mkdir(parents=True)
    conf = _conf(tmp_path / "m.conf", spiel, [stage, spiel], upper, work)
    lauf = _im_ns(
        'f="$3"; mount -t overlay fremd -o "lowerdir=$f/l,upperdir=$f/u,workdir=$f/w" "$4" || exit 9; '
        'bash "$1" umount "$2"; findmnt -n -r -o SOURCE --mountpoint "$4"; '
        'umount "$4"; rm -rf "$f/w/work"',
        _helfer(tmp_path), conf, fremd, spiel)
    assert lauf.stdout.split() == ["fremd"], lauf.stderr


def test_systemordner_werden_erkannt() -> None:
    funktionen: dict = {"__name__": "nur_lesen"}
    exec(HELPER_PY, funktionen)
    pfade = ["/", "/etc", "/etc/x", "/usr/lib", "/home", "/var/lib/x", "/home/mob/Spiel",
             "/var/home/mob/Spiel", "/run/media/mob/Platte/Spiel", "/mnt/gamingS/Steam",
             "/run/user/1000", "/var/home"]
    gesperrt = {p for p in pfade if funktionen["systemordner"](p)}
    assert gesperrt == {"/", "/etc", "/etc/x", "/usr/lib", "/home", "/var/lib/x",
                        "/run/user/1000", "/var/home"}


def test_deploy_einhängen_und_aufräumen_von_ende_zu_ende(tmp_path: Path) -> None:
    lauf = subprocess.run(
        ["unshare", "-rm", sys.executable, str(Path(__file__).with_name("_overlay_ns_lauf.py")),
         str(tmp_path)],
        capture_output=True, text=True, timeout=120,
        cwd=str(Path(__file__).resolve().parent.parent))
    assert lauf.returncode == 0, lauf.stderr
    out = json.loads(lauf.stdout.strip().splitlines()[-1])
    assert out["deploy"] == [True, []]
    # Erst gebaut, dann eingehängt
    assert out["vor_finish_gemountet"] is False
    assert out["finish"] == [True, ""]
    assert out["gemountet"] is True
    assert out["sicht"] == ["a.txt", "spiel.txt"]
    assert out["overwrite"] == ["neu.txt"]
    assert out["schichten"] == 1
    assert out["purge"] == [True, []]
    assert out["nach_purge_gemountet"] is False
    assert out["spiel_danach"] == ["spiel.txt"]
    assert out["reste"] == [".mods", ".overwrite", ".profiles"]


def _mehrere_nutzer_gehen() -> bool:
    try:
        pwd.getpwuid(1000)
        return subprocess.run(["unshare", "--map-root-user", "--map-auto", "-m", "true"],
                              capture_output=True, timeout=10).returncode == 0
    except (KeyError, OSError, subprocess.SubprocessError):
        return False


_ANGRIFF = r"""
h=$1
export LC_ALL=C
mount -t tmpfs t /mnt || exit 9
chmod 755 /mnt
mkdir -p /mnt/i/stage /mnt/i/spiel /mnt/i/.overwrite /mnt/i/.anvil-work-.overwrite/m0
echo spiel > /mnt/i/spiel/spiel.txt
cp /usr/bin/id /mnt/i/stage/boese
printf 'MOUNT\nZIEL=/mnt/i/spiel\nLOWER=/mnt/i/stage\nLOWER=/mnt/i/spiel\nUPPER=/mnt/i/.overwrite\nWORK=/mnt/i/.anvil-work-.overwrite/m0\n' > /mnt/i/m.conf
chown -R 1000:1000 /mnt/i
# Wie von einem präparierten Laufwerk: setuid-root-Datei in einer Schicht
chown 0:0 /mnt/i/stage/boese
chmod 4777 /mnt/i/stage/boese
PKEXEC_UID=1000 bash "$h" mount /mnt/i/m.conf || exit 8
setpriv --reuid=1000 --regid=1000 --clear-groups bash -c '
    cd /mnt/i/spiel || exit 1
    ( true >> boese ) 2>&1 && echo "boese=geschrieben" || echo "boese=abgelehnt"
    echo neu > neu.txt && echo "neu=ok"'
stat -c "%n %u %a" /mnt/i/.overwrite/* 2>/dev/null
PKEXEC_UID=1000 bash "$h" umount /mnt/i/m.conf || exit 7
findmnt -n --mountpoint /mnt/i/spiel || echo "ab=ja"
"""


@pytest.mark.skipif(not _mehrere_nutzer_gehen(), reason="kein unshare --map-auto")
def test_setuid_datei_wird_nicht_root_eigen_kopiert(tmp_path: Path) -> None:
    """Der Angriff aus der Sicherheitsprüfung: Copy-up mit root-Rechten gab root."""
    lauf = subprocess.run(
        ["unshare", "--map-root-user", "--map-auto", "-m", "bash", "-c", _ANGRIFF,
         "ns", str(_helfer(tmp_path))],
        capture_output=True, text=True, timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    zeilen = lauf.stdout.splitlines()
    # Schreiben dürfte jeder (4777) -- nur das Kopieren scheitert: Der
    # Kernel kopiert mit den Rechten des Nutzers, und dem gehört root nicht
    assert "boese=abgelehnt" in zeilen
    assert any(z.startswith("bash:") and "boese" in z for z in zeilen), zeilen
    assert "neu=ok" in zeilen
    assert "/mnt/i/.overwrite/neu.txt 1000 644" in zeilen
    assert not any("boese" in z and "/mnt/i/.overwrite" in z for z in zeilen)
    assert "ab=ja" in zeilen


_FREMDE_DATEIEN = r"""
h=$1
export LC_ALL=C
mount -t tmpfs t /mnt || exit 9
chmod 755 /mnt
mkdir -p /mnt/i/stage/R /mnt/i/spiel /mnt/i/.overwrite /mnt/i/.anvil-work-.overwrite/m0/work/fremd
echo spiel > /mnt/i/spiel/spiel.txt
mkdir -m 700 /mnt/i/spiel/R
echo geheim > /mnt/i/spiel/R/f
chmod 644 /mnt/i/spiel/R/f
echo wichtig > /mnt/i/.anvil-work-.overwrite/m0/work/fremd/datei
printf 'MOUNT\nZIEL=/mnt/i/spiel\nLOWER=/mnt/i/stage\nLOWER=/mnt/i/spiel\nUPPER=/mnt/i/.overwrite\nWORK=/mnt/i/.anvil-work-.overwrite/m0\n' > /mnt/i/m.conf
chown -R 1000:1000 /mnt/i
# Fremdes in eigenen Ordnern: ein 0700-Ordner im Spiel, Reste im Arbeitsordner
chown -R 2000:2000 /mnt/i/spiel/R /mnt/i/.anvil-work-.overwrite/m0/work/fremd
chmod 700 /mnt/i/.anvil-work-.overwrite/m0/work/fremd
case "$2" in
  arbeit)
    PKEXEC_UID=1000 bash "$h" mount /mnt/i/m.conf && echo "eingehaengt"
    cat /mnt/i/.anvil-work-.overwrite/m0/work/fremd/datei ;;
  lesen)
    rm -rf /mnt/i/.anvil-work-.overwrite/m0/work
    PKEXEC_UID=1000 bash "$h" mount /mnt/i/m.conf || exit 8
    setpriv --reuid=1000 --regid=1000 --clear-groups bash -c '
        cd /mnt/i/spiel || exit 1
        ls R >/dev/null 2>&1 && echo "liste=gelesen" || echo "liste=abgelehnt"
        cat R/f >/dev/null 2>&1 && echo "datei=gelesen" || echo "datei=abgelehnt"'
    PKEXEC_UID=1000 bash "$h" umount /mnt/i/m.conf || exit 7 ;;
esac
"""


def _fremde_dateien(tmp_path: Path, fall: str) -> list[str]:
    lauf = subprocess.run(
        ["unshare", "--map-root-user", "--map-auto", "-m", "bash", "-c", _FREMDE_DATEIEN,
         "ns", str(_helfer(tmp_path)), fall],
        capture_output=True, text=True, timeout=60)
    return lauf.stdout.splitlines() + lauf.stderr.splitlines()


@pytest.mark.skipif(not _mehrere_nutzer_gehen(), reason="kein unshare --map-auto")
def test_fremdes_im_arbeitsordner_bleibt_liegen(tmp_path: Path) -> None:
    """Der Kernel räumt den Arbeitsordner auf -- nur mit den Rechten des Nutzers."""
    zeilen = _fremde_dateien(tmp_path, "arbeit")
    assert "wichtig" in zeilen, zeilen
    assert "eingehaengt" not in zeilen
    assert any(z.startswith("ANVIL_ERR bad_work") for z in zeilen), zeilen


@pytest.mark.skipif(not _mehrere_nutzer_gehen(), reason="kein unshare --map-auto")
def test_fremder_ordner_bleibt_durch_die_schicht_verschlossen(tmp_path: Path) -> None:
    zeilen = _fremde_dateien(tmp_path, "lesen")
    assert "liste=abgelehnt" in zeilen, zeilen
    assert "datei=abgelehnt" in zeilen, zeilen


def test_python_teil_ist_reines_ascii() -> None:
    """Er läuft mit LC_ALL=C -- ältere Python lesen -c dann als ASCII."""
    HELPER.encode("ascii")


def test_ineinanderliegende_ziele_lehnt_auch_der_helfer_ab(tmp_path: Path) -> None:
    spiel, stage, upper, work = _aufbau(tmp_path)
    innen = spiel / "innen"
    innen.mkdir()
    conf = tmp_path / "m.conf"
    zeilen = []
    for ziel in (spiel, innen):
        zeilen += ["MOUNT", f"ZIEL={ziel}", f"LOWER={stage}", f"UPPER={upper}", f"WORK={work}"]
    conf.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    lauf = _im_ns('bash "$1" mount "$2"; findmnt -n -r -o FSTYPE --mountpoint "$3"',
                  _helfer(tmp_path), conf, spiel)
    assert "ANVIL_ERR nested" in lauf.stderr
    assert "overlay" not in lauf.stdout


def test_scheitert_die_zweite_schicht_wird_die_erste_wieder_abgenommen(tmp_path: Path) -> None:
    spiel, stage, upper, work = _aufbau(tmp_path)
    zweites = tmp_path / "Zweites"
    zweites.mkdir()
    work2 = work.parent / "m1"
    work2.mkdir()
    conf = tmp_path / "m.conf"
    zeilen = ["MOUNT", f"ZIEL={spiel}", f"LOWER={stage}", f"UPPER={upper}", f"WORK={work}",
              "MOUNT", f"ZIEL={zweites}", f"LOWER={stage}", f"UPPER={upper}", f"WORK={work2}"]
    conf.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    # Das zweite Anhängen scheitert (wie bei einem Wettlauf)
    alt = "            try:\n                sc(SYS_MOVE_MOUNT"
    assert HELPER.count(alt) == 1
    helfer = tmp_path / "helper"
    helfer.write_text(HELPER.replace(alt, "            try:\n                if ANGEHAENGT:\n"
                                     "                    raise OSError(errno.EBUSY, 'x')\n"
                                     "                sc(SYS_MOVE_MOUNT"), encoding="utf-8")
    lauf = _im_ns('bash "$1" mount "$2"; findmnt -n -r -o FSTYPE --mountpoint "$3"; '
                  'findmnt -n -r -o FSTYPE --mountpoint "$4"',
                  helfer, conf, spiel, zweites)
    assert "ANVIL_ERR mount_failed" in lauf.stderr
    assert "overlay" not in lauf.stdout
    for w in (work, work2):
        if (w / "work").exists():
            (w / "work").chmod(0o700)  # sonst kann pytest tmp_path nicht löschen


_PRUEFE = r"""
import os, sys
ns = {"__name__": "helfer"}
exec(sys.argv[1], ns)
fd = os.open(sys.argv[2], os.O_PATH | os.O_DIRECTORY)
if len(sys.argv) > 3:
    # Losgelöste Kopie (wie aus fsmount), aber kein Overlay
    fd = ns["sc"](428, -100, sys.argv[2].encode(), 1 | 0o2000000)  # open_tree CLONE
ns["pruefe_schicht"](fd)
print("angenommen")
"""


@pytest.mark.parametrize("fall", ["kein_overlay", "schon_eingehängt", "fremdes_laufwerk"])
def test_helfer_nimmt_vom_kind_nur_eine_frische_schicht(tmp_path: Path, fall: str) -> None:
    """Das Kind läuft mit Nutzerrechten -- was es schickt, prüft der Helfer selbst."""
    # Einfache Namen -- mount -o verträgt kein Komma im Pfad
    spiel, stage, upper, work = (tmp_path / n for n in ("z", "l", "u", "w"))
    for ordner in (spiel, stage, upper, work):
        ordner.mkdir()
    if fall == "kein_overlay":
        vorher = ""
    elif fall == "fremdes_laufwerk":
        vorher = 'mount -t tmpfs -o nosuid,nodev t "$3" || exit 9; '
    else:
        vorher = ('mount -t overlay x -o nosuid,nodev,lowerdir="$4",upperdir="$5",'
                  'workdir="$6" "$3" || exit 9; ')
    lauf = _im_ns(vorher + 'python3 -I -S -c "$1" "$2" "$3" $7; '
                  'chmod 700 "$6/work" 2>/dev/null; true',
                  _PRUEFE, HELPER_PY, spiel, stage, upper, work,
                  "kopie" if fall == "fremdes_laufwerk" else "")
    assert "angenommen" not in lauf.stdout, lauf.stderr
    assert "ANVIL_ERR mount_failed layer" in lauf.stderr


def _einfach(tmp_path: Path):
    """Ordner ohne Komma -- für mount -o in den Skripten."""
    stage, spiel, upper = tmp_path / "l", tmp_path / "z", tmp_path / "u"
    work = tmp_path / ".anvil-work-u" / "m0"
    for ordner in (stage, spiel, upper, work):
        ordner.mkdir(parents=True)
    (stage / "mod.txt").write_text("mod", encoding="utf-8")
    return spiel, stage, upper, work


def test_abhängen_reicht_das_ziel(tmp_path: Path) -> None:
    """Nach einem Absturz kennt Anvil manchmal nur noch den Spielordner."""
    spiel, stage, upper, work = _einfach(tmp_path)
    voll = _conf(tmp_path / "m.conf", spiel, [stage, spiel], upper, work)
    nur_ziel = tmp_path / "ziel.conf"
    nur_ziel.write_text(f"MOUNT\nZIEL={spiel}\n", encoding="utf-8")
    lauf = _im_ns('bash "$1" mount "$2" || exit 9; bash "$1" purge "$3" || exit 8; '
                  'findmnt -n -r -o FSTYPE --mountpoint "$4"; '
                  'bash "$1" mount "$3"; echo "rc=$?"',
                  _helfer(tmp_path), voll, nur_ziel, spiel)
    (work / "work").chmod(0o700)
    assert lauf.returncode == 0, lauf.stderr
    assert "overlay" not in lauf.stdout
    # Einhängen braucht weiter alle Angaben
    assert "rc=1" in lauf.stdout
    assert "ANVIL_ERR bad_conf" in lauf.stderr


_BELEGT = r"""
h=$1
mount -t tmpfs t /mnt || exit 9
mkdir -p /mnt/i/l /mnt/i/z /mnt/i/u /mnt/i/.anvil-work-u/m0
echo mod > /mnt/i/l/mod.txt
printf 'MOUNT\nZIEL=/mnt/i/z\nLOWER=/mnt/i/l\nUPPER=/mnt/i/u\nWORK=/mnt/i/.anvil-work-u/m0\n' > /mnt/i/m.conf
chown -R 1000:1000 /mnt/i
PKEXEC_UID=1000 bash "$h" mount /mnt/i/m.conf || exit 8
# Ein Programm des Nutzers (ohne Sonderrechte) arbeitet noch in der Schicht
case "$2" in
  ordner) setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'cd /mnt/i/z && exec sleep 30' & ;;
  datei)  setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'exec sleep 30 < /mnt/i/z/mod.txt' & ;;
  zweitsicht) mkdir -p /mnt/p && mount --rbind /mnt /mnt/p || exit 6
              setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'cd /mnt/p/i/z && exec sleep 30' & ;;
  namensraum) unshare -m setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'cd /mnt/i/z && exec sleep 30' & ;;
  karte)  setpriv --reuid=1000 --regid=1000 --clear-groups python3 -c 'import mmap,time; f=open("/mnt/i/z/mod.txt","rb"); m=mmap.mmap(f.fileno(),0,prot=mmap.PROT_READ,trackfd=False); f.close(); time.sleep(30)' & ;;
esac
b=$!
sleep 0.5
PKEXEC_UID=1000 bash "$h" purge /mnt/i/m.conf; echo "rc=$?"
findmnt -n -r -o FSTYPE --mountpoint /mnt/i/z
kill $b; wait $b 2>/dev/null
PKEXEC_UID=1000 bash "$h" purge /mnt/i/m.conf || exit 7
findmnt -n --mountpoint /mnt/i/z || echo frei
"""


@pytest.mark.skipif(not _mehrere_nutzer_gehen(), reason="kein unshare --map-auto")
# namensraum: wie Proton (pressure-vessel) -- eigene Kopie der Schicht
# zweitsicht: derselbe Ordner noch einmal eingebunden (Kopie im eigenen Namensraum)
@pytest.mark.parametrize("art", ["ordner", "datei", "karte", "namensraum", "zweitsicht"])
def test_noch_benutzt_wird_nicht_abgehängt(tmp_path: Path, art: str) -> None:
    lauf = subprocess.run(
        ["unshare", "--map-root-user", "--map-auto", "-m", "bash", "-c", _BELEGT,
         "ns", str(_helfer(tmp_path)), art],
        capture_output=True, text=True, timeout=90)
    assert lauf.returncode == 0, lauf.stderr
    zeilen = [z for z in lauf.stdout.split() if z.startswith(("rc=", "overlay", "frei"))]
    assert zeilen == ["rc=1", "overlay", "frei"], lauf.stdout + lauf.stderr
    assert "ANVIL_ERR busy" in lauf.stderr


def test_mount_in_der_schicht_wird_nicht_mit_abgehängt(tmp_path: Path) -> None:
    spiel, stage, upper, work = _einfach(tmp_path)
    (stage / "innen").mkdir()
    conf = _conf(tmp_path / "m.conf", spiel, [stage, spiel], upper, work)
    lauf = _im_ns('bash "$1" mount "$2" || exit 9; mount -t tmpfs fremd "$3/innen" || exit 8; '
                  'bash "$1" purge "$2"; echo "rc=$?"; '
                  'findmnt -n -r -o FSTYPE --mountpoint "$3/innen"',
                  _helfer(tmp_path), conf, spiel)
    (work / "work").chmod(0o700)
    assert "ANVIL_ERR submounts" in lauf.stderr
    assert [z for z in lauf.stdout.split() if not z.startswith(("gemountet", "/"))] \
        == ["rc=1", "tmpfs"]


def test_schreibgeschützter_zielordner_wird_abgelehnt(tmp_path: Path) -> None:
    spiel, stage, upper, work = _einfach(tmp_path)
    conf = _conf(tmp_path / "m.conf", spiel, [stage], upper, work)
    lauf = _im_ns('mount --bind -o ro "$3" "$3" || exit 9; bash "$1" mount "$2"; '
                  'findmnt -n -r -o FSTYPE --mountpoint "$3" | grep -c overlay',
                  _helfer(tmp_path), conf, spiel)
    assert "ANVIL_ERR not_writable" in lauf.stderr
    assert lauf.stdout.split() == ["0"]


_FUSE = r"""
h=$1; l=$2; f=$3; conf=$4; ziel=$5
# -f: im Vordergrund, sonst lebt der Prozess nach dem Test weiter
rofiles-fuse -f $6 "$l" "$f" & fp=$!
trap 'umount "$ziel" 2>/dev/null; umount "$f" 2>/dev/null; kill $fp 2>/dev/null' EXIT
for i in $(seq 50); do findmnt -n --mountpoint "$f" >/dev/null && break; sleep 0.1; done
findmnt -n -o FSTYPE --mountpoint "$f" || exit 9
bash "$h" mount "$conf"; echo "rc=$?"
# Auch das Kind prueft selbst (dort koennte ein anderer Ordner liegen)
python3 -I -S -c 'import sys
ns = {"__name__": "helfer"}
exec(sys.argv[1], ns)
print("kind=" + ns["baue_eine"]({"ZIEL": sys.argv[2], "LOWER": [sys.argv[3]],
      "UPPER": sys.argv[4], "WORK": sys.argv[5]})[0])' "$7" "$ziel" "$f" "$8" "$9"
findmnt -n -r -o FSTYPE --mountpoint "$ziel" | grep -c overlay
umount "$ziel" 2>/dev/null
umount "$f"; kill $fp 2>/dev/null; wait $fp
"""


@pytest.mark.skipif(shutil.which("rofiles-fuse") is None, reason="keine Test-FUSE")
@pytest.mark.parametrize("optionen, abgelehnt", [("", True), ("-o allow_other", False)])
def test_fuse_ohne_allow_other_wird_als_schicht_abgelehnt(
    tmp_path: Path, optionen: str, abgelehnt: bool
) -> None:
    spiel, stage, upper, work = _einfach(tmp_path)
    fuse = tmp_path / "f"
    fuse.mkdir()
    conf = _conf(tmp_path / "m.conf", spiel, [fuse], upper, work)
    lauf = _im_ns(_FUSE, _helfer(tmp_path), stage, fuse, conf, spiel, optionen,
                  HELPER_PY, upper, work)
    if (work / "work").exists():
        (work / "work").chmod(0o700)
    if "allow_other" in optionen and "fusermount" in lauf.stderr + lauf.stdout:
        pytest.skip("allow_other ist hier nicht erlaubt (fuse.conf)")
    zeilen = lauf.stdout.split()
    assert ("ANVIL_ERR fuse_layer" in lauf.stderr) is abgelehnt, lauf.stdout + lauf.stderr
    assert ("kind=fuse_layer" in zeilen) is abgelehnt, lauf.stdout + lauf.stderr


_SCHREIBBAR = r"""
import os, sys
ns = {"__name__": "helfer"}
exec(sys.argv[1], ns)
# chattr +i lässt sich im Namensraum nicht setzen -- so getan als ob
ns["gesperrt"] = lambda dfd, name: name == sys.argv[3]
fd = os.open(sys.argv[2], os.O_PATH | os.O_DIRECTORY)
ns["schreibbar"](fd, sys.argv[2], os.getuid())
print("angenommen")
"""


@pytest.mark.parametrize("gesperrt, abgelehnt", [("authorized_keys", True), ("keine", False)])
def test_gesperrte_datei_tief_im_ziel_wird_erkannt(
    tmp_path: Path, gesperrt: str, abgelehnt: bool
) -> None:
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "authorized_keys").write_text("x", encoding="utf-8")
    lauf = subprocess.run([sys.executable, "-I", "-S", "-c", _SCHREIBBAR, HELPER_PY,
                           str(tmp_path), gesperrt], capture_output=True, text=True, timeout=30)
    assert ("ANVIL_ERR not_writable" in lauf.stderr) is abgelehnt, lauf.stderr
    assert ("angenommen" in lauf.stdout) is not abgelehnt


def test_gesperrt_liest_normale_dateien_als_frei(tmp_path: Path) -> None:
    (tmp_path / "datei").write_text("x", encoding="utf-8")
    ns: dict = {"__name__": "helfer"}
    exec(HELPER_PY, ns)
    fd = os.open(tmp_path, os.O_PATH | os.O_DIRECTORY)
    try:
        assert ns["gesperrt"](fd, "datei") is False
        assert ns["gesperrt"](fd, "") is False
    finally:
        os.close(fd)


def test_ziele_über_symlink_ineinander_werden_abgelehnt(tmp_path: Path) -> None:
    spiel, stage, upper, work = _einfach(tmp_path)
    (spiel / "innen").mkdir()
    umweg = tmp_path / "umweg"
    umweg.symlink_to(spiel / "innen")
    work2 = work.parent / "m1"
    work2.mkdir()
    conf = tmp_path / "m.conf"
    zeilen = ["MOUNT", f"ZIEL={spiel}", f"LOWER={stage}", f"UPPER={upper}", f"WORK={work}",
              "MOUNT", f"ZIEL={umweg}", f"LOWER={stage}", f"UPPER={upper}", f"WORK={work2}"]
    conf.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    lauf = _im_ns('bash "$1" mount "$2"; findmnt -n -r -o FSTYPE --mountpoint "$3" | grep -c overlay',
                  _helfer(tmp_path), conf, spiel)
    assert "ANVIL_ERR nested" in lauf.stderr
    assert lauf.stdout.split() == ["0"]


def test_gesperrt_zählt_unlesbares_als_gesperrt(tmp_path: Path) -> None:
    """Sonst schaltete ein chmod während des Durchlaufs die Prüfung ab."""
    zu = tmp_path / "zu"
    zu.mkdir()
    (zu / "datei").write_text("x", encoding="utf-8")
    ns: dict = {"__name__": "helfer"}
    exec(HELPER_PY, ns)
    fd = os.open(tmp_path, os.O_PATH | os.O_DIRECTORY)
    try:
        assert ns["gesperrt"](fd, "fehlt") is False
        zu.chmod(0o600)
        if os.access(zu / "datei", os.F_OK):
            pytest.skip("läuft mit Sonderrechten")
        assert ns["gesperrt"](fd, "zu/datei") is True
    finally:
        zu.chmod(0o700)
        os.close(fd)


def test_unlesbarer_ordner_im_ziel_wird_abgelehnt(tmp_path: Path) -> None:
    (tmp_path / "zu").mkdir(mode=0o300)
    code = ("import os, sys\nns = {'__name__': 'helfer'}\nexec(sys.argv[1], ns)\n"
            "ns['schreibbar'](os.open(sys.argv[2], os.O_PATH), sys.argv[2], os.getuid())\nprint('angenommen')\n")
    try:
        lauf = subprocess.run([sys.executable, "-I", "-S", "-c", code, HELPER_PY, str(tmp_path)],
                              capture_output=True, text=True, timeout=30)
    finally:
        (tmp_path / "zu").chmod(0o700)
    if "angenommen" in lauf.stdout and os.geteuid() == 0:
        pytest.skip("läuft als root")
    assert "ANVIL_ERR not_writable" in lauf.stderr


def test_umgebogenes_ziel_zwischen_prüfung_und_anhängen(tmp_path: Path) -> None:
    """Ein Symlink als Ziel, der während des Bauens woanders hin zeigt."""
    spiel, stage, upper, work = _einfach(tmp_path)
    (tmp_path / "b").mkdir()
    umweg = tmp_path / "umweg"
    umweg.symlink_to(spiel)
    conf = _conf(tmp_path / "m.conf", umweg, [stage], upper, work)
    alt = "    griffe = baue(eintraege, nutzer, gruppe)\n"
    assert HELPER.count(alt) == 1
    helfer = tmp_path / "helper"
    helfer.write_text(HELPER.replace(alt, (
        "    z = eintraege[0]['ZIEL']\n"
        "    os.unlink(z)\n"
        "    os.symlink(os.path.join(os.path.dirname(z), 'b'), z)\n") + alt), encoding="utf-8")
    lauf = _im_ns('bash "$1" mount "$2"; findmnt -n -r -o FSTYPE --mountpoint "$3" | grep -c overlay',
                  helfer, conf, tmp_path / "b")
    if (work / "work").exists():
        (work / "work").chmod(0o700)
    assert "ANVIL_ERR moved" in lauf.stderr, lauf.stderr
    assert lauf.stdout.split() == ["0"]


_BREIT = r"""
h=$1
ulimit -n 256
mount -t tmpfs t /mnt || exit 9
mkdir -p /mnt/i/l /mnt/i/z/v /mnt/i/u /mnt/i/.anvil-work-u/m0
for i in $(seq 400); do mkdir /mnt/i/z/v/d$i; done
printf 'MOUNT\nZIEL=/mnt/i/z\nLOWER=/mnt/i/l\nUPPER=/mnt/i/u\nWORK=/mnt/i/.anvil-work-u/m0\n' > /mnt/i/m.conf
bash "$h" mount /mnt/i/m.conf; echo "rc=$?"
"""


def test_viele_unterordner_bei_kleinem_limit(tmp_path: Path) -> None:
    """Ein offener Griff je Ebene, nicht je Ordner -- sonst „schreibgeschützt“."""
    lauf = _im_ns(_BREIT, _helfer(tmp_path))
    assert "rc=0" in lauf.stdout.split(), lauf.stderr


def test_noexec_bleibt_noexec(tmp_path: Path) -> None:
    lauf = _im_ns(
        'mount -t tmpfs -o noexec t /mnt || exit 9; '
        'mkdir -p /mnt/i/l /mnt/i/z /mnt/i/u /mnt/i/.anvil-work-u/m0; '
        'printf "MOUNT\nZIEL=/mnt/i/z\nLOWER=/mnt/i/l\nUPPER=/mnt/i/u\nWORK=/mnt/i/.anvil-work-u/m0\n" '
        '> /mnt/i/m.conf; bash "$1" mount /mnt/i/m.conf || exit 8; '
        'findmnt -n -r -o OPTIONS --mountpoint /mnt/i/z | tr , "\n" | grep -x noexec',
        _helfer(tmp_path))
    assert lauf.returncode == 0, lauf.stderr
    assert "noexec" in lauf.stdout.split()


_NOEXEC_PRUEFE = r"""
import os, sys
ns = {"__name__": "helfer"}
exec(sys.argv[1], ns)
fd = ns["sc"](428, -100, sys.argv[2].encode(), 1 | 0o2000000)  # open_tree CLONE
ns["pruefe_schicht"](fd, sys.argv[3] == "ja")
print("angenommen")
"""


@pytest.mark.parametrize("verlangt, angenommen", [("nein", True), ("ja", False)])
def test_helfer_verlangt_noexec_vom_kind(tmp_path: Path, verlangt: str, angenommen: bool) -> None:
    spiel, stage, upper, work = (tmp_path / n for n in ("z", "l", "u", "w"))
    for ordner in (spiel, stage, upper, work):
        ordner.mkdir()
    lauf = _im_ns('mount -t overlay x -o nosuid,nodev,lowerdir="$4",upperdir="$5",workdir="$6" "$3" '
                  '|| exit 9; python3 -I -S -c "$1" "$2" "$3" "$7"; chmod 700 "$6/work"; true',
                  _NOEXEC_PRUEFE, HELPER_PY, spiel, stage, upper, work, verlangt)
    assert ("angenommen" in lauf.stdout) is angenommen, lauf.stderr


_SPIEL_STARTET = r"""
h=$1
mount -t tmpfs t /mnt || exit 9
mkdir -p /mnt/s /mnt/a
mount -t tmpfs s /mnt/s || exit 9
mount -t tmpfs -o noexec a /mnt/a || exit 9
mkdir -p /mnt/s/z /mnt/a/l /mnt/a/u /mnt/a/.anvil-work-u/m0
printf '#!/bin/sh\necho lief\n' > /mnt/s/z/spiel; chmod +x /mnt/s/z/spiel
printf 'MOUNT\nZIEL=/mnt/s/z\nLOWER=/mnt/a/l\nLOWER=/mnt/s/z\nUPPER=/mnt/a/u\nWORK=/mnt/a/.anvil-work-u/m0\n' > /mnt/a/m.conf
bash "$h" mount /mnt/a/m.conf || exit 8
findmnt -n -r -o FSTYPE --mountpoint /mnt/s/z
/mnt/s/z/spiel
"""


def test_instanz_auf_noexec_spiel_startet_trotzdem(tmp_path: Path) -> None:
    """Nur das Ziel vererbt noexec -- Stage/.overwrite auf noexec dürfen das Spiel nicht lahmlegen."""
    lauf = _im_ns(_SPIEL_STARTET, _helfer(tmp_path))
    assert lauf.stdout.split()[-2:] == ["overlay", "lief"], lauf.stderr


def _helfer_mit(tmp_path: Path, vor_dem_bau: str) -> Path:
    alt = "    griffe = baue(eintraege, nutzer, gruppe)\n"
    assert HELPER.count(alt) == 1
    helfer = tmp_path / "helper"
    helfer.write_text(HELPER.replace(alt, vor_dem_bau + alt), encoding="utf-8")
    return helfer


_NACH_PRUEFUNG = r"""
h=$1
mount -t tmpfs t /mnt || exit 9
mkdir -p /mnt/i/l /mnt/i/z/sub /mnt/i/u /mnt/i/.anvil-work-u/m0
printf 'MOUNT\nZIEL=/mnt/i/z\nLOWER=/mnt/i/l\nUPPER=/mnt/i/u\nWORK=/mnt/i/.anvil-work-u/m0\n' > /mnt/i/m.conf
bash "$h" mount /mnt/i/m.conf; echo "rc=$?"
findmnt -n -r -o FSTYPE --mountpoint /mnt/i/z | grep -c overlay
"""


@pytest.mark.parametrize("eingriff, meldung", [
    ("    os.system('mount -o remount,bind,noexec /mnt')\n", "ANVIL_ERR moved"),
    ("    os.system('mount -t tmpfs x /mnt/i/z/sub')\n", "ANVIL_ERR submounts"),
])
def test_änderung_nach_der_vorprüfung(tmp_path: Path, eingriff: str, meldung: str) -> None:
    """Zwischen Vorprüfung und Anhängen: noexec oder ein Untermount am Ziel."""
    lauf = _im_ns(_NACH_PRUEFUNG, _helfer_mit(tmp_path, eingriff))
    assert meldung in lauf.stderr, lauf.stderr
    assert "rc=1" in lauf.stdout.split()


def test_zu_tiefer_baum_wird_abgelehnt(tmp_path: Path) -> None:
    lauf = _im_ns(
        'mount -t tmpfs t /mnt || exit 9; mkdir -p /mnt/i/l /mnt/i/u /mnt/i/.anvil-work-u/m0; '
        'mkdir -p "/mnt/i/z/$(printf "d/%.0s" $(seq 258))"; '
        'printf "MOUNT\\nZIEL=/mnt/i/z\\nLOWER=/mnt/i/l\\nUPPER=/mnt/i/u\\nWORK=/mnt/i/.anvil-work-u/m0\\n" '
        '> /mnt/i/m.conf; bash "$1" mount /mnt/i/m.conf; echo "rc=$?"',
        _helfer(tmp_path))
    assert "ANVIL_ERR not_writable" in lauf.stderr, lauf.stderr
    assert "rc=1" in lauf.stdout.split()
