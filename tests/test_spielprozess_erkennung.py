"""Spiel läuft? Nur ein Prozess, der selbst das Spiel ist, zählt (Marc 11.12.2026).

Vorher reichte es, wenn der Name des Spiels irgendwo in einer Befehlszeile
stand: eine Shell mit „pgrep Cyberpunk2077.exe“, ein Test, ein Editor mit dem
Pfad. Anvil hielt das Spiel dann für weiterlaufend und räumte nicht auf.
"""

from __future__ import annotations

import subprocess
import sys
import time

from anvil.core import game_process
from anvil.core.game_process import _HOST_SCAN, scan_proc_for_game

# Zusammengesetzt, damit der Name nicht in der Befehlszeile dieses Tests steht
_SPIEL = "".join(["anvil", "probe", "spiel", "42", ".exe"])


def _starten(argv0: str, *weitere: str) -> subprocess.Popen:
    """Wartender Prozess mit frei gewähltem argv[0] (wie Wine es setzt)."""
    return subprocess.Popen([argv0, "-c", "import time; time.sleep(30)", *weitere],
                            executable=sys.executable)


def _host(binary: str) -> str:
    r = subprocess.run([sys.executable, "-c", _HOST_SCAN], input=f"\n{binary}\n",
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def _warte_auf(binary: str, pid: int) -> int | None:
    ende = time.monotonic() + 10
    gefunden = None
    while gefunden != pid and time.monotonic() < ende:
        gefunden = scan_proc_for_game(None, binary)
        time.sleep(0.1)
    return gefunden


def test_name_nur_in_der_befehlszeile_ist_nicht_das_spiel():
    # Wie „zsh -c 'pgrep -fa Cyberpunk2077.exe'“ oder ein Testskript
    nur_erwaehnt = _starten(sys.executable, "pgrep -fa " + _SPIEL, "/spiel/bin/" + _SPIEL)
    try:
        time.sleep(0.5)
        assert scan_proc_for_game(None, _SPIEL) is None
        assert _host(_SPIEL) == ""
    finally:
        nur_erwaehnt.terminate()
        nur_erwaehnt.wait()


def test_windows_pfad_als_argv0_ist_das_spiel():
    # So zeigt Proton das Spiel: „S:\\steamapps\\...\\Cyberpunk2077.exe -modded“
    spiel = _starten("S:\\steamapps\\common\\Spiel\\bin\\x64\\" + _SPIEL.upper(), "-modded")
    try:
        assert _warte_auf(_SPIEL, spiel.pid) == spiel.pid
        assert _host(_SPIEL) == str(spiel.pid)
    finally:
        spiel.terminate()
        spiel.wait()


def test_ps_ersatzweg_prueft_den_programmnamen(monkeypatch):
    # Ohne python3 auf dem Host: ps liefert comm (Programmname, 15 Zeichen) und args
    ausgabe = (f"  11 zsh             zsh -c pgrep -fa {_SPIEL}\n"
               f"  12 {_SPIEL[:15]} S:\\x\\{_SPIEL} -modded\n")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 0, stdout=ausgabe, stderr=""))
    assert game_process._host_scan_via_ps(_SPIEL) == 12
    ausgabe = f"  11 zsh             zsh -c pgrep -fa {_SPIEL}\n"
    assert game_process._host_scan_via_ps(_SPIEL) is None
