"""Anvil sauber neu starten.

Das Hauptfenster merkt sich nur den Wunsch und schließt sich (Deploy
aufräumen, Größen speichern). Erst wenn die Ereignisschleife zu Ende ist,
gibt anvil.main den Socket der Einzel-Instanz frei und ersetzt den Prozess
per exec durch einen neuen Start. Gleiche PID: der Neustart bleibt in
derselben Flatpak-Sandbox bzw. im eingehängten AppImage, und der neue
Start findet keinen alten Socket mehr vor.
"""

from __future__ import annotations

import os
import sys

from anvil.core.desktop_shortcut import LAUNCH_ARG

_requested = False


def request_restart() -> None:
    global _requested
    _requested = True


def cancel_restart() -> None:
    global _requested
    _requested = False


def restart_requested() -> bool:
    return _requested


def _without_one_shot_args(args: list[str]) -> list[str]:
    """nxm-Links und Spielstart per Verknüpfung nicht noch einmal ausführen."""
    out: list[str] = []
    skip_next = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        if arg.startswith("nxm://") or arg.startswith(LAUNCH_ARG + "="):
            continue
        if arg == LAUNCH_ARG:
            skip_next = True
            continue
        out.append(arg)
    return out


def restart_command(executable: str | None = None,
                    orig_argv: list[str] | None = None,
                    argv: list[str] | None = None,
                    frozen: bool | None = None) -> list[str]:
    """Programm und Argumente für den neuen Start (erstes Element = Programm)."""
    executable = executable or sys.executable
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if frozen:
        # Gebündelt: das Programm selbst, argv[0] ist schon sein Pfad
        rest = (argv if argv is not None else sys.argv)[1:]
    else:
        # orig_argv behält Interpreter-Optionen wie -m anvil oder -u
        rest = (orig_argv if orig_argv is not None else sys.orig_argv)[1:]
    return [executable] + _without_one_shot_args(list(rest))


def restart_env(environ: dict[str, str] | None = None,
                frozen: bool | None = None) -> dict[str, str]:
    """Umgebung für den neuen Start.

    Gebündelt (AppImage/PyInstaller) hat der Bootloader LD_LIBRARY_PATH auf
    die eigenen Bibliotheken gebogen und das Original in *_ORIG gesichert.
    Unverändert weitergereicht, sicherte der neue Start den gebogenen Wert
    als „Original“ — Host-Programme bekämen dann die gebündelten Bibliotheken.
    """
    env = dict(os.environ if environ is None else environ)
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if not frozen:
        return env
    orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if orig is not None:
        env["LD_LIBRARY_PATH"] = orig
    else:
        env.pop("LD_LIBRARY_PATH", None)
    for key in [k for k in env if k.startswith("_PYI_") or k == "_MEIPASS2"]:
        del env[key]
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def exec_restart() -> None:
    """Ersetzt den laufenden Prozess. Kehrt nur zurück, wenn exec scheitert —
    dann wird Anvil als eigener Prozess gestartet."""
    cmd = restart_command()
    env = restart_env()
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        os.execve(cmd[0], cmd, env)
    except OSError as exc:
        from anvil.core.activity_log import log_action
        log_action("ERROR", f"restart via exec failed: {exc}")
        print(f"[Anvil] restart failed: {exc}", file=sys.stderr, flush=True)
    try:
        import subprocess
        subprocess.Popen(cmd, env=env, start_new_session=True)
    except OSError as exc:
        from anvil.core.activity_log import log_action
        log_action("ERROR", f"restart failed: {exc}")
