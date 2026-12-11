"""Grafikspeicher mitschreiben, solange das Spiel laeuft.

Das Spiel schreibt den Grafikspeicher nur in seinen Absturzbericht. Eine
Sitzung ohne Bericht hat sonst gar keine Zahl. AMD-Karten melden ihn unter
Linux in ``/sys/class/drm/card*/device/mem_info_vram_*``, NVIDIA ueber
``nvidia-smi``. Andere Karten: kein Mitschreiben.
"""

from __future__ import annotations

import statistics
import subprocess
import threading
import time
from pathlib import Path

_DRM = Path("/sys/class/drm")


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


class VramReader:
    """Liest (belegt, gesamt) in MB, oder None."""

    def __init__(self, drm: Path = _DRM):
        self._card: Path | None = None
        self._nvidia = False
        best = 0
        try:
            cards = sorted(drm.glob("card[0-9]*/device"))
        except OSError:
            cards = []
        for dev in cards:
            total = _read_int(dev / "mem_info_vram_total")
            if total and total > best and (dev / "mem_info_vram_used").exists():
                best, self._card = total, dev
        if self._card is None:
            self._nvidia = self._nvidia_read() is not None   # einmal fragen, dann merken

    @property
    def available(self) -> bool:
        return self._card is not None or self._nvidia

    def read(self) -> tuple[int, int] | None:
        if self._card is not None:
            used = _read_int(self._card / "mem_info_vram_used")
            total = _read_int(self._card / "mem_info_vram_total")
            if used is None or not total:
                return None
            return used // (1024 * 1024), total // (1024 * 1024)
        if self._nvidia:
            return self._nvidia_read()
        return None

    _smi: str | None = None

    def _nvidia_read(self) -> tuple[int, int] | None:
        from anvil.core.subprocess_env import host_popen, host_which
        if self._smi is None:
            self._smi = host_which("nvidia-smi") or ""
        if not self._smi:
            return None
        proc = None
        try:
            proc = host_popen(["nvidia-smi", "--query-gpu=memory.used,memory.total",
                               "--format=csv,noheader,nounits"],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            out, _ = proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=2)
            except subprocess.SubprocessError:
                pass
            return None
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0 or not out.strip():
            return None
        try:
            used, total = (int(x.strip()) for x in out.splitlines()[0].split(","))
        except ValueError:
            return None
        return used, total


def summarize(samples: list[tuple[float, int, int]], interval: float = 5.0) -> dict:
    """(Zeit, belegt, gesamt) -> Hoechstwert, Median, Zeit ueber 90 %."""
    if not samples:
        return {}
    used = [u for _t, u, _g in samples]
    total = max(g for _t, _u, g in samples)
    above = sum(1 for u in used if total and u * 100 >= total * 90)
    return {"peak_mb": max(used), "median_mb": int(statistics.median(used)),
            "total_mb": total, "above90_s": int(above * interval)}


class VramSampler:
    """Liest im Hintergrund alle ``interval`` Sekunden, bis ``stop()``.

    Die Karte wird erst im Hintergrund gesucht (``nvidia-smi`` kann dauern),
    ``stop()`` wartet nicht auf eine laufende Messung.
    """

    def __init__(self, reader_factory=VramReader, interval: float = 5.0):
        self._factory = reader_factory
        self._interval = interval
        self._stop = threading.Event()
        self._samples: list[tuple[float, int, int]] = []
        self._thread: threading.Thread | None = None
        self.started = 0.0

    def start(self) -> None:
        if self._thread is not None:
            return
        self.started = time.time()
        self._thread = threading.Thread(target=self._run, name="anvil-vram", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            reader = self._factory()
        except Exception:  # noqa: BLE001 -- ohne Messung laeuft das Spiel trotzdem
            return
        if not reader.available:
            return
        while not self._stop.is_set():
            try:
                val = reader.read()
            except Exception:  # noqa: BLE001
                val = None
            if val is not None:
                self._samples.append((time.time(), val[0], val[1]))
            self._stop.wait(self._interval)

    def stop(self) -> dict:
        self._stop.set()
        return summarize(list(self._samples), self._interval)
