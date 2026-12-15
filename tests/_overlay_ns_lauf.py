"""Läuft in einem eigenen Benutzer- und Mount-Namensraum (unshare -rm).

Dort darf ein normaler Nutzer Overlays einhängen, ohne dem echten System
etwas zu tun. pkexec wird durch einen direkten Aufruf des Helfers ersetzt.
Ausgabe: ein JSON-Objekt mit allem, was der aufrufende Test prüft.
"""

import json
import subprocess
import sys
from pathlib import Path

from anvil.core import overlay_mount
from anvil.core.mod_list_io import write_active_mods, write_global_modlist
from anvil.core.overlay_deployer import OverlayDeployer


def _ohne_pkexec(cmd, **kwargs):
    n = len(overlay_mount._ALS_ROOT)
    if cmd[:n] == overlay_mount._ALS_ROOT:
        cmd = cmd[n:]
    kwargs.pop("env", None)
    return subprocess.run(cmd, **kwargs)


def main(basis: Path) -> dict:
    overlay_mount._run_host = _ohne_pkexec
    overlay_mount.system_helper_version = lambda: None
    OverlayDeployer.check_requirements = lambda self: []

    instance = basis / "The Witcher 3: Wild Hunt"
    game = basis / "Witcher 3, GOTY"
    mods = instance / ".mods"
    profiles = instance / ".profiles"
    (profiles / "Default").mkdir(parents=True)
    game.mkdir()
    (game / "spiel.txt").write_text("original", encoding="utf-8")
    (mods / "M" / "mods").mkdir(parents=True)
    (mods / "M" / "mods" / "a.txt").write_text("mod", encoding="utf-8")
    write_global_modlist(profiles, ["M"])
    write_active_mods(profiles / "Default", {"M"})

    out: dict = {}
    deployer = OverlayDeployer(instance, game)
    ergebnis = deployer.deploy()
    out["deploy"] = [ergebnis.success, ergebnis.errors]
    out["vor_finish_gemountet"] = overlay_mount.is_mounted(game)
    out["finish"] = list(deployer.finish_deploy())
    out["gemountet"] = overlay_mount.is_mounted(game)
    out["sicht"] = sorted(p.name for p in game.rglob("*.txt"))
    (game / "neu.txt").write_text("vom Spiel", encoding="utf-8")
    out["overwrite"] = sorted(p.name for p in (instance / ".overwrite").iterdir())

    # Zweites Einhängen stapelt nicht
    deployer.finish_deploy()
    zeilen = subprocess.run(
        ["findmnt", "-n", "-r", "-o", "SOURCE", "--mountpoint", str(game)],
        capture_output=True, text=True).stdout.split()
    out["schichten"] = len(zeilen)

    # Wie nach einem Absturz: ein frischer Deployer räumt ab
    weg = OverlayDeployer(instance, game).purge()
    out["purge"] = [weg.success, weg.errors]
    out["nach_purge_gemountet"] = overlay_mount.is_mounted(game)
    out["spiel_danach"] = sorted(p.name for p in game.iterdir())
    out["reste"] = sorted(p.name for p in instance.iterdir() if p.name.startswith("."))
    return out


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]))))
