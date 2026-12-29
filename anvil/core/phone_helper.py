"""Startet das Handy-Skript neben Cyberpunk, wenn das Mod-Handy eingerichtet ist.

Das Skript kommt mit Anvil (``anvil/data/phone``), läuft aber auf dem Host und wird
dafür nach ``<Anvil-Ordner>/handy`` kopiert.  Ob die Mod wirklich im Spiel ist, prüft
es selbst.  Seinen Zustand schreibt es in ``status.json``.
"""

from __future__ import annotations

import json
import os
import subprocess
import uuid
from pathlib import Path

from anvil.core.base_dir import anvil_base_paths
from anvil.core.subprocess_env import clean_subprocess_env, host_popen, is_flatpak

GAME = "cyberpunk2077"
DONE = ("aus", "ende", "fehler")
# Daran erkennt Anvil die Mod, im Mod-Ordner wie im Spielordner
COMPANION = Path("bin/x64/plugins/cyber_engine_tweaks/mods/VsAPIOverlay/companion/vao_companion.py")
_SOURCE = Path(__file__).resolve().parents[1] / "data" / "phone"
_FILES = ("handy.py", "fenster.py", "schneller.py")


def base_folder() -> Path:
    return anvil_base_paths().base / "handy"


def has_phone(folder_path: Path | None) -> bool:
    return folder_path is not None and (Path(folder_path) / COMPANION).is_file()


def refresh() -> None:
    """Bringt das Skript auf den Stand dieser Anvil-Version."""
    where = base_folder()
    where.mkdir(parents=True, exist_ok=True)
    for name in _FILES:
        new, target = (_SOURCE / name).read_bytes(), where / name
        if not target.is_file() or target.read_bytes() != new:
            tmp = where / f"{name}.neu"
            tmp.write_bytes(new)
            os.replace(tmp, target)


def folder() -> Path | None:
    path = base_folder()
    return path if (path / "handy.py").is_file() else None


def _run(args: list[str], run_id: str = "") -> subprocess.Popen:
    kwargs = {} if is_flatpak() else {"env": clean_subprocess_env()}
    return host_popen(["env", f"HANDY_LAUF={run_id}", "python3", *args],
                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, start_new_session=True, **kwargs)


def start(game_path: Path, compat_path: Path) -> tuple[str, subprocess.Popen | None]:
    """(Lauf-Nummer, Prozess) für einen Spielstart."""
    refresh()
    where = base_folder()
    run_id = uuid.uuid4().hex
    return run_id, _run(
        [str(where / "handy.py"), "start", str(game_path), str(compat_path)], run_id)


def clean_up(wait_s: float = 0) -> None:
    """Räumt nach einem Absturz auf; läuft das Skript noch, tut es nichts."""
    where = folder()
    if where is None:
        return
    try:
        proc = _run([str(where / "handy.py"), "zurueck"])
        if wait_s:
            proc.wait(timeout=wait_s)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[PHONE] clean-up: {exc}", flush=True)


def state(run_id: str) -> tuple[str, str]:
    """(Zustand, Grund) dieses Laufs; leer, solange er sich noch nicht gemeldet hat."""
    where = folder()
    if where is None or not run_id:
        return "", ""
    try:
        data = json.loads((where / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "", ""
    if not isinstance(data, dict) or data.get("lauf") != run_id:
        return "", ""
    return str(data.get("zustand", "")), str(data.get("grund", ""))
