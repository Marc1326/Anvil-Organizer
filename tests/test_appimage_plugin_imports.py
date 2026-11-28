"""Game-Plugins liegen im AppImage nur als Daten bei -- PyInstaller sieht
ihre Imports nicht. Jedes anvil-Modul, das nur ein Plugin laedt, muss
deshalb in den hiddenimports der spec-Datei stehen."""

from __future__ import annotations

import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
_IMPORT = re.compile(r"^\s*(?:from|import) (anvil\.[\w.]+)", re.M)


def _importe(dateien) -> set[str]:
    gefunden = set()
    for datei in dateien:
        gefunden |= set(_IMPORT.findall(datei.read_text(encoding="utf-8")))
    return gefunden


def test_plugin_module_stehen_in_der_spec() -> None:
    plugins = list((WURZEL / "anvil/plugins/games").rglob("*.py"))
    app = [p for p in (WURZEL / "anvil").rglob("*.py")
           if "plugins/games" not in p.as_posix()] + [WURZEL / "main.py"]
    nur_plugins = {m for m in _importe(plugins) - _importe(app)
                   if not m.startswith("anvil.plugins.games")}
    spec = (WURZEL / "anvil-organizer.spec").read_text(encoding="utf-8")
    fehlt = sorted(m for m in nur_plugins if f"'{m}'" not in spec)
    assert not fehlt, f"fehlen in hiddenimports: {fehlt}"
