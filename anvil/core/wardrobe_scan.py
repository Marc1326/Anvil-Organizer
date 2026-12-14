"""Kleiderschrank: Körper aus den Archiven einer Mod lesen.

Die Namen der Meshes stehen nicht im Archiv, nur ihre Prüfsummen. WolvenKit
(``cp77tools``) kennt die Namen. Es läuft für alle Archive EINMAL, gedrosselt
(nice 19), und listet nur Meshes. Welcher Name zu welcher Mod gehört, sagt
die Prüfsumme des Namens -- die steht im Archiv der Mod.
Findet sich so nichts (oder fehlt WolvenKit): die Dateinamen der Mod (Archive,
Download), erst dann ihr frei änderbarer Ordnername. Dazu die Art (Oberteil,
Hose …, ``wardrobe_kind``).
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

from anvil.core import wardrobe as W
from anvil.core import wardrobe_kind as K
from anvil.core.crash.order_rules import path_hash
from anvil.core.redengine_archive import ArchiveError, read_archive
from anvil.core.subprocess_env import clean_subprocess_env, host_which, is_flatpak

# So viele Archive je WolvenKit-Aufruf (Länge der Befehlszeile)
_CHUNK = 150
_TIMEOUT = 900
_PWA = re.compile(r"(?:^|_)pwa(?:_|$)")


def find_wolvenkit() -> str | None:
    """Pfad zu ``cp77tools`` (WolvenKit-CLI als dotnet-Werkzeug) oder None."""
    # Standardort von „dotnet tool install -g“; sonst über PATH (im Flatpak auf dem Host)
    eigen = Path.home() / ".dotnet" / "tools" / "cp77tools"
    if eigen.is_file():
        return str(eigen)
    return host_which("cp77tools")


def _command(tool: str, archives: list[Path]) -> list[str]:
    cmd = ["nice", "-n", "19", tool, "archiveinfo",
           *[str(a) for a in archives], "-l", "-w", "*.mesh"]
    if is_flatpak():
        return ["flatpak-spawn", "--host", "--env=DOTNET_ROLL_FORWARD=LatestMajor", *cmd]
    return cmd


def _run(cmd: list[str], env: dict, cancelled) -> tuple[int, str, str] | None:
    """Startet *cmd*; bricht ab (None), wenn *cancelled* wahr wird oder es zu lange dauert."""
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, errors="replace", env=env)
    except OSError as exc:
        print(f"wardrobe: WolvenKit failed: {exc}", flush=True)
        return None
    start = time.monotonic()
    while True:
        try:
            out, err = proc.communicate(timeout=0.5)
            return proc.returncode, out, err
        except subprocess.TimeoutExpired:
            if cancelled() or time.monotonic() - start > _TIMEOUT:
                # flatpak-spawn gibt SIGTERM an das Programm auf dem Host weiter
                proc.terminate()
                try:
                    proc.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
                return None


def list_meshes(tool: str, archives: list[Path], cancelled=lambda: False) -> list[str] | None:
    """Mesh-Namen aller *archives*. None, wenn WolvenKit nicht lief."""
    namen: list[str] = []
    env = clean_subprocess_env()
    env["DOTNET_ROLL_FORWARD"] = "LatestMajor"
    for start in range(0, len(archives), _CHUNK):
        lauf = _run(_command(tool, archives[start:start + _CHUNK]), env, cancelled)
        if lauf is None:
            return None
        code, out, err = lauf
        zeilen = [z.strip() for z in out.splitlines()]
        treffer = [z for z in zeilen if z.lower().endswith(".mesh") and not z.startswith("[")]
        if code != 0 and not treffer:
            print(f"wardrobe: WolvenKit exit {code}: {err.strip()[:300]}", flush=True)
            return None
        namen += treffer
    return namen


def _archive_hashes(mod_dir: Path) -> list[tuple[Path, frozenset[int]]]:
    ergebnis = []
    for archiv in W.archives_of(mod_dir):
        try:
            ergebnis.append((archiv, read_archive(archiv).hashes))
        except (ArchiveError, OSError):
            continue
    return ergebnis


def scan_mods(mods_dir: Path, names: list[str], tool: str | None,
              cancelled=lambda: False, found: dict | None = None
              ) -> dict[str, tuple[set[str], str, str, str]]:
    """Körper und Art je Mod: {Name: (Kürzel, Quelle, Stand, Art)}. Schreibt nichts.
    *found*: bekommt je Mod (Mesh-Pfade, Prüfsummen aller Archive, WolvenKit gelesen)."""
    archive: dict[str, list[tuple[Path, frozenset[int]]]] = {}
    for name in names:
        if cancelled():
            return {}
        archive[name] = _archive_hashes(mods_dir / name)

    meshes: dict[str, list[str]] = {n: [] for n in names}
    gelesen = False
    alle = [a for liste in archive.values() for a, _h in liste]
    if tool and alle:
        namen = list_meshes(tool, alle, cancelled)
        if cancelled():
            return {}
        if namen is not None:
            gelesen = True
            besitzer: dict[int, list[str]] = {}
            for mod, liste in archive.items():
                for _a, hashes in liste:
                    for h in hashes:
                        besitzer.setdefault(h, []).append(mod)
            for pfad in namen:
                for mod in besitzer.get(path_hash(pfad), ()):
                    meshes[mod].append(pfad)

    ergebnis: dict[str, tuple[set[str], str, str, str]] = {}
    for name in names:
        mod_dir = mods_dir / name
        sig = W.signature(mod_dir)
        # Was die .xl nennt (patch/link), zählt wie gelesene Meshes
        pfade = meshes[name] + W.meshes_from_xl(mod_dir)
        if found is not None:
            found[name] = (pfade, frozenset().union(*(h for _a, h in archive[name])), gelesen)
        art = K.detect(mod_dir, name, pfade)
        tags = W.bodies_from_meshes(pfade)
        # Archiv- und Download-Dateinamen: was die Mod selbst sagt
        dateinamen = [a.stem for a, _h in archive[name]] + [W.download_name(mod_dir)]
        if tags:
            tags |= W.n_variants(tags, W.bodies_from_name(*dateinamen))
            # Nur aus der .xl (ohne WolvenKit): später mit WolvenKit noch einmal
            ergebnis[name] = (tags, W.SOURCE_ARCHIVE if gelesen else W.SOURCE_NAME_ONLY, sig, art)
            continue
        # Erst die Dateinamen -- der Ordnername ist frei änderbar und kann falsch sein
        tags = W.bodies_from_name(*dateinamen)
        if tags:
            ergebnis[name] = (tags, W.SOURCE_NAME if gelesen else W.SOURCE_NAME_ONLY, sig, art)
            continue
        eigen = W.bodies_from_name(name)
        if eigen:
            ergebnis[name] = (eigen, W.SOURCE_OWN if gelesen else W.SOURCE_OWN_ONLY, sig, art)
            continue
        # Nur mit WolvenKit: ohne fehlt sonst die Nachprüfung, wenn es dazukommt
        if gelesen and any(_PWA.search(p.replace("\\", "/").rsplit("/", 1)[-1].lower())
                           for p in pfade):
            # Nur ein Mesh des Spiels (…_pwa_…) ohne Körper im Namen: Vanilla --
            # außer Fach oder Trenner sagen etwas (``effective``)
            ergebnis[name] = ({"vanilla"}, W.SOURCE_PWA, sig, art)
            continue
        ergebnis[name] = (set(), W.SOURCE_NAME if gelesen else W.SOURCE_NAME_ONLY, sig, art)
    return ergebnis


def store(mods_dir: Path, results: dict[str, tuple]) -> None:
    for name, (tags, quelle, sig, *rest) in results.items():
        mod_dir = mods_dir / name
        if mod_dir.is_dir() and not os.path.islink(mod_dir):
            W.write_cached(mod_dir, tags, quelle, sig, rest[0] if rest else None)
