"""Einhängen der Mod-Schicht per Kernel-Overlay.

Der Mount hängt direkt am Spielordner im normalen System-Namespace.
Darum braucht es Root-Rechte: Anvil ruft ein kleines Helferskript über
pkexec auf (siehe _overlay_helper).  Es gibt keinen Startwrapper und
keinen Eingriff in Steam -- solange die Schicht hängt, sieht jeder
Startweg dieselbe Sicht.

Eingehängt wird vor dem Spielstart, abgehängt nach dem Spielende, beim
Umschalten auf Symlinks und beim nächsten Start von Anvil, falls noch
etwas hängen geblieben ist.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from anvil.core._overlay_helper import HELPER, HELPER_VERSION, VERSION_TAG
from anvil.core.subprocess_env import clean_subprocess_env, host_which, is_flatpak

# Systemweite, root-eigene Variante -- erst dann darf polkit das
# Passwort weglassen. Ein Skript im Home liesse sich vom Nutzer selbst
# umschreiben. Was es tun darf, prüft das Skript selbst (Besitz, keine
# Systemordner), denn die Argumente gibt der Aufrufer vor.
SYSTEM_HELPER = Path("/usr/local/libexec/anvil-overlay-mount")
POLKIT_RULE = Path("/etc/polkit-1/rules.d/50-anvil-overlay.rules")


# pkexec sucht Programme im PATH des Aufrufers -- und der beginnt oft mit
# Ordnern, die dem Nutzer gehören (~/.local/bin).  Für alles, was als root
# läuft, gilt deshalb ein fester PATH aus Systemordnern.
_ALS_ROOT = ["/usr/bin/env",
             "PATH=/run/wrappers/bin:/usr/sbin:/usr/bin:/sbin:/bin:/run/current-system/sw/bin",
             # pkexec verweigert, wenn $SHELL nicht in /etc/shells steht
             "SHELL=/bin/sh",
             "pkexec"]


def _run_host(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    """subprocess.run -- im Flatpak auf dem Host (flatpak-spawn).

    Mounts, umount und pkexec müssen im Host-Namespace laufen: Die
    Sandbox hat eine eigene Mount-Tabelle und kein Root auf dem Host.
    """
    if is_flatpak():
        cmd = ["flatpak-spawn", "--host", *cmd]
    kwargs.setdefault("env", clean_subprocess_env())
    return subprocess.run(cmd, **kwargs)


# Nur in der lokalen, aktiven Sitzung (nicht über SSH). Auch Aufrufe aus
# dem Flatpak (flatpak-spawn) zählt polkit zur aktiven Sitzung -- gemessen
# mit pkcheck am 04.12.2026.
_POLKIT_RULE = """// Von Anvil eingerichtet: das Overlay-Helferskript ohne Passwort.
polkit.addRule(function(action, subject) {{
    if (action.id === "org.freedesktop.policykit.exec" &&
        action.lookup("program") === "{helper}" &&
        subject.user === {user} &&
        subject.local && subject.active) {{
        return polkit.Result.YES;
    }}
}});
"""


# ── mount.conf ──────────────────────────────────────────────────────

@dataclass
class MountEntry:
    target: Path
    lowers: list[Path] = field(default_factory=list)
    upper: Path = Path()
    work: Path = Path()


def write_mount_conf(path: Path, entries: list[MountEntry]) -> None:
    """Je Angabe eine Zeile -- Pfade dürfen Doppelpunkt, Komma und | enthalten.

    Über eine Zwischendatei: Eine halb geschriebene mount.conf (volle
    Platte) darf nie liegen bleiben.
    """
    from anvil.core.translator import tr

    lines: list[str] = []
    for entry in entries:
        werte = [entry.target, *entry.lowers, entry.upper, entry.work]
        if any("\n" in str(p) for p in werte):
            raise OSError(tr("overlay.newline_in_path", path=str(entry.target)))
        lines.append("MOUNT")
        lines.append(f"ZIEL={entry.target}")
        lines.extend(f"LOWER={p}" for p in entry.lowers)
        lines.append(f"UPPER={entry.upper}")
        lines.append(f"WORK={entry.work}")
    zwischen = path.with_name(path.name + ".neu")
    try:
        zwischen.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(zwischen, path)
    except OSError:
        zwischen.unlink(missing_ok=True)
        raise


def _vollständig(entry: MountEntry) -> bool:
    return all(p.is_absolute() and str(p) != "/"
               for p in (entry.target, entry.upper, entry.work))


def read_mount_conf(path: Path) -> list[MountEntry]:
    """Liest auch das alte Format (``MOUNT=ziel|lower:lower|upper|work``).

    Ist ein Eintrag unvollständig oder relativ, gilt die ganze Datei als
    kaputt: Ein leerer Arbeitsordner wäre sonst ".", der Startordner.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    entries: list[MountEntry] = []
    for line in text.splitlines():
        if line.startswith("MOUNT="):
            teile = line[len("MOUNT="):].split("|")
            if len(teile) == 4:
                entries.append(MountEntry(
                    Path(teile[0]), [Path(p) for p in teile[1].split(":") if p],
                    Path(teile[2]), Path(teile[3])))
            continue
        if line == "MOUNT":
            entries.append(MountEntry(Path()))
            continue
        if not entries or "=" not in line:
            continue
        key, wert = line.split("=", 1)
        if key == "ZIEL":
            entries[-1].target = Path(wert)
        elif key == "LOWER":
            entries[-1].lowers.append(Path(wert))
        elif key == "UPPER":
            entries[-1].upper = Path(wert)
        elif key == "WORK":
            entries[-1].work = Path(wert)
    if not all(_vollständig(e) for e in entries):
        return []
    return entries


# ── Helfer ──────────────────────────────────────────────────────────

def is_mounted(target: Path) -> bool | None:
    """Hängt genau an diesem Ordner gerade ein Overlay?

    None, wenn sich das nicht feststellen lässt -- dann lieber annehmen,
    dass noch etwas hängt, als darunter zu löschen.
    """
    try:
        ausgabe = _run_host(
            ["findmnt", "-n", "-r", "-o", "FSTYPE", "--mountpoint", str(target)],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    zeilen = ausgabe.stdout.split()
    if zeilen:
        return zeilen[-1] == "overlay"
    # findmnt meldet "nichts gefunden" mit 1 und ohne Ausgabe
    return False if ausgabe.returncode in (0, 1) and not ausgabe.stderr.strip() else None


def system_helper_version() -> int | None:
    """Version des eingerichteten Helfers; None ohne Einrichtung."""
    if not polkit_rule_installed(Path(), ""):
        return None
    try:
        if is_flatpak():
            lauf = _run_host(["head", "-n", "5", str(SYSTEM_HELPER)],
                             capture_output=True, text=True, timeout=10)
            text = lauf.stdout
        else:
            with open(SYSTEM_HELPER, encoding="utf-8") as stream:
                text = "".join(stream.readline() for _ in range(5))
    except (OSError, subprocess.SubprocessError):
        return 0
    for line in text.splitlines():
        if line.startswith(VERSION_TAG):
            try:
                return int(line[len(VERSION_TAG):].strip())
            except ValueError:
                return 0
    return 0


def _helfer_für_aufruf() -> list[str]:
    """Systemweiter Helfer, wenn eingerichtet und aktuell -- sonst als Text.

    Als Text an bash, nicht als Datei im Home: Eine Datei, die dem Nutzer
    gehört, ließe sich zwischen Schreiben und Passwort-Eingabe austauschen.
    Ein veralteter Systemhelfer wird nicht benutzt -- dann fragt pkexec
    wieder nach dem Passwort, bis der Nutzer neu einrichtet.
    """
    if system_helper_version() == HELPER_VERSION:
        return [str(SYSTEM_HELPER)]
    return ["bash", "-c", HELPER, "anvil-overlay-mount"]


def _aktueller_user() -> str:
    """Name zur eigenen uid -- nicht aus $USER, das lässt sich vorgeben."""
    import pwd
    return pwd.getpwuid(os.getuid()).pw_name


def _übersetze(stderr: str) -> str:
    """Fehlerkennungen des Helfers (``ANVIL_ERR key pfad``) in Klartext."""
    from anvil.core.translator import tr

    zeilen = []
    for line in stderr.splitlines():
        if line.startswith("ANVIL_ERR "):
            teile = line.split(" ", 2)
            key = teile[1] if len(teile) > 1 else ""
            pfad = teile[2] if len(teile) > 2 else ""
            text = tr(f"overlay.helper_{key}", path=pfad)
            if text.startswith("overlay.helper_"):
                text = line
            zeilen.append(text)
        elif line.strip():
            zeilen.append(line.strip())
    return "\n".join(zeilen)


def _abgebrochen(lauf: subprocess.CompletedProcess) -> bool:
    """pkexec: 126 = Dialog abgebrochen, 127 = nicht berechtigt.

    Es meldet das auf Englisch ("Request dismissed") -- Anvil sagt es selbst.
    """
    if lauf.returncode not in (126, 127) or "ANVIL_ERR" in (lauf.stderr or ""):
        return False
    fehler = (lauf.stderr or "").lower()
    return lauf.returncode == 126 or "authoriz" in fehler or not fehler.strip()


def _als_root(argumente: list[str], timeout: int) -> tuple[bool, str]:
    """Startet etwas über pkexec und deutet das Ergebnis.

    (False, "") heißt: Passwort-Dialog abgebrochen -- kein Fehler, nur ein Nein.
    """
    from anvil.core.translator import tr

    try:
        lauf = _run_host([*_ALS_ROOT, *argumente],
                         capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        # str() der Ausnahme enthielte den ganzen Helfertext
        return False, tr("overlay.timeout")
    except (OSError, subprocess.SubprocessError) as exc:
        return False, getattr(exc, "strerror", None) or type(exc).__name__
    if _abgebrochen(lauf):
        return False, ""
    if lauf.returncode != 0:
        return False, _übersetze(lauf.stderr or lauf.stdout or "")
    return True, (lauf.stdout or "").strip()


def _rufe_helfer(aktion: str, mount_conf: Path) -> tuple[bool, str]:
    """Fuehrt das Helferskript über pkexec aus.

    Liefert (True, Protokoll) bei Erfolg.  Bricht der Nutzer den
    Passwort-Dialog ab, kommt (False, "") zurück -- das ist kein
    Fehler des Systems, nur ein Nein.
    """
    return _als_root([*_helfer_für_aufruf(), aktion, str(mount_conf)], timeout=300)


def mount(base_path: Path, mount_conf: Path) -> tuple[bool, str]:
    """Hängt alle Schichten aus der mount.conf ein."""
    del base_path
    return _rufe_helfer("mount", mount_conf)


def purge_mounts(base_path: Path, mount_conf: Path) -> tuple[bool, str]:
    """Nimmt alle Schichten aus der mount.conf ab (auch Stapel).

    Die Arbeitsordner gehören seit Helfer 3 dem Nutzer und werden von
    Anvil selbst geleert.
    """
    del base_path
    return _rufe_helfer("umount", mount_conf)


# ── Einrichtung ohne Passwort ───────────────────────────────────────

def polkit_rule_installed(base_path: Path, user: str) -> bool:
    del base_path, user  # Die Einrichtung gilt systemweit, nicht pro Basis.
    if is_flatpak():
        # /usr/local ist in der Sandbox unsichtbar -- auf dem Host prüfen.
        prüfung = '[ -f "$1" ] && [ "$(stat -c %u "$1")" = "0" ]'
        try:
            lauf = _run_host(
                ["sh", "-c", prüfung, "sh", str(SYSTEM_HELPER)],
                capture_output=True, timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return lauf.returncode == 0
    # /etc/polkit-1/rules.d ist für Normalnutzer nicht lesbar -- die
    # Regel selbst können wir nicht prüfen.  Sie wurde aber im selben
    # Installationslauf wie der systemweite Helfer geschrieben:  Ist der
    # Helfer da und gehört root, ist die Einrichtung erfolgt.
    try:
        return SYSTEM_HELPER.is_file() and SYSTEM_HELPER.stat().st_uid == 0
    except OSError:
        return False


def install_polkit_rule(base_path: Path, user: str = "") -> tuple[bool, str]:
    """Richtet ein (oder neu ein), dass der Mount ohne Passwort läuft.

    Installiert das Helferskript root-eigen unter /usr/local/libexec
    und schreibt eine polkit-Regel, die genau dieses Skript für genau
    diesen Nutzer freigibt.  Beides geht als Text an root, nicht als
    Datei, die bis zur Passwort-Eingabe noch jemand tauschen könnte.
    """
    import json

    del base_path, user  # Name kommt aus der eigenen uid
    name = _aktueller_user()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*\$?", name):
        return False, name
    regel = _POLKIT_RULE.format(helper=SYSTEM_HELPER, user=json.dumps(name))
    einrichten = (
        'umask 022 && mkdir -p "$(dirname "$3")" '
        # Wer /usr/local beschreiben kann, könnte den Helfer später tauschen
        '&& d="$(dirname "$3")" && { [ "$(find -H "$(dirname "$d")" "$d" -maxdepth 0 -user 0 ! -perm /022 '
        '| wc -l)" = 2 ] || { echo "ANVIL_ERR unsafe_dir $d" >&2; exit 1; }; } '
        '&& printf "%s" "$1" > "$3.neu" && chmod 755 "$3.neu" && mv -f "$3.neu" "$3" '
        '&& printf "%s" "$2" > "$4.neu" && chmod 644 "$4.neu" && mv -f "$4.neu" "$4"'
    )
    ok, meldung = _als_root(["sh", "-c", einrichten, "anvil-setup",
                             HELPER, regel, str(SYSTEM_HELPER), str(POLKIT_RULE)],
                            timeout=120)
    return ok, "" if ok else meldung


def remove_polkit_rule() -> tuple[bool, str]:
    """Nimmt die Einrichtung zurück: Helfer und Regel weg."""
    ok, meldung = _als_root(["rm", "-f", str(SYSTEM_HELPER), str(POLKIT_RULE)], timeout=120)
    return ok, "" if ok else meldung


# ── Was dem Weg im System fehlt ─────────────────────────────────────

def _kernel_kann_overlay() -> bool:
    """Ist das Modul geladen oder ladbar?"""
    try:
        arten = Path("/proc/filesystems").read_text(encoding="utf-8")
    except OSError:
        arten = ""
    if "overlay" in arten:
        return True
    # /proc/filesystems führt das Modul erst nach dem Laden. modprobe -n
    # prüft nur, ob es ladbar wäre -- auch dort, wo die Module nicht unter
    # /lib/modules liegen (NixOS). Im Flatpak zählt der Host.
    if host_which("modprobe") is not None:
        try:
            lauf = _run_host(["modprobe", "-n", "-q", "overlay"],
                             capture_output=True, timeout=10)
            if lauf.returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    if is_flatpak():
        try:
            lauf = _run_host(
                ["sh", "-c", 'ls /lib/modules/"$(uname -r)"/kernel/fs/overlayfs/overlay.ko* >/dev/null 2>&1'],
                capture_output=True, timeout=10,
            )
            return lauf.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    modul = Path(f"/lib/modules/{os.uname().release}/kernel/fs/overlayfs")
    return any(modul.glob("overlay.ko*"))


def _kernel_ohne_neustart() -> bool:
    """Kernel aktualisiert, aber noch nicht neu gestartet?

    Dann fehlen die Module des laufenden Kernels, andere liegen daneben.
    """
    if is_flatpak():
        prüfung = ('[ ! -d /lib/modules/"$(uname -r)" ] && '
                   '[ -n "$(ls -A /lib/modules 2>/dev/null)" ]')
        try:
            lauf = _run_host(["sh", "-c", prüfung], capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return False
        return lauf.returncode == 0
    module = Path("/lib/modules")
    try:
        return (not (module / os.uname().release).is_dir()
                and any(module.iterdir()))
    except OSError:
        return False


def _kernel_zu_alt(release: str | None = None) -> bool:
    """Die Schicht wird in einem Benutzer-Namensraum gebaut -- das kann
    Overlay erst ab Linux 5.11."""
    teile = re.match(r"(\d+)\.(\d+)", release or os.uname().release)
    return bool(teile) and (int(teile[1]), int(teile[2])) < (5, 11)


def mount_requirements() -> list[str]:
    """Was diesem Weg auf dem System im Weg stehen kann."""
    from anvil.core.translator import tr

    probleme: list[str] = []
    if not _kernel_kann_overlay():
        if _kernel_ohne_neustart():
            probleme.append(tr("overlay.reboot_needed"))
        else:
            probleme.append(tr("overlay.no_kernel_overlay"))
    if _kernel_zu_alt():
        probleme.append(tr("overlay.kernel_too_old"))
    if host_which("pkexec") is None:
        probleme.append(tr("overlay.no_pkexec"))
    if host_which("python3") is None:
        probleme.append(tr("overlay.no_python"))
    return probleme
