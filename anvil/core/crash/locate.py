"""Von einer Datei, einem Log oder einem Programmteil zur Mod, die ihn mitgebracht hat.

Advanced Crash Reporter und der Absturzbericht nennen nur Dateien wie
``Codeware.dll`` oder Pfade wie ``r6/scripts/X``. Anvil weiss, welche Mod
welche Datei liefert -- daraus wird hier der Mod-Name.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

_CET_MODS = "bin/x64/plugins/cyber_engine_tweaks/mods/"
_LOG_STAMP = re.compile(r"[-_]+\d{4}-\d{2}-\d{2}.*$")

# Programmteile des Spiels, von Windows/Proton oder Treibern -- nie eine Mod
_GAME_PREFIXES = (
    "cyberpunk2077", "physx", "pxfoundation", "bink2", "oo2ext", "redgalaxy", "gameservices",
    "steam", "lsteam", "gameoverlay", "amd_", "amdx", "sl.", "libxess", "libxell", "gfsdk_",
    "icu", "redlexer", "scc_lib", "cchroma", "gfnruntime", "nvngx", "d3d", "dxgi", "vulkan",
    "winevulkan", "wine", "ntdll", "kernel", "user32", "msvc", "vcruntime", "ucrtbase",
)


# Bekannte Frameworks, falls Anvil ihre Dateien nicht kennt (eigene Ablage)
KNOWN_FRAMEWORK_MODULES = {
    "cyber_engine_tweaks.asi": "Cyber Engine Tweaks",
    "red4ext.dll": "RED4ext",
    "archivexl.dll": "ArchiveXL",
    "tweakxl.dll": "TweakXL",
    "codeware.dll": "Codeware",
    "redscript.dll": "redscript",
    "version.dll": "Cyber Engine Tweaks",
    "winmm.dll": "RED4ext",
}


def is_game_or_system(module: str) -> bool:
    low = module.lower()
    return low.startswith(_GAME_PREFIXES) or low.endswith(".drv")


class ModLocator:
    """Sucht zu Dateien, Logs und Modulen die Mod."""

    def __init__(self, mod_files: dict[str, list[str]],
                 frameworks: dict[str, list[str]] | None = None):
        self._by_dir: dict[str, str] = {}        # "r6/scripts/x" -> Mod
        self._by_file: dict[str, str] = {}       # Dateiname (klein) -> Mod
        self._cet: dict[str, str] = {}           # CET-Modordner (klein) -> Mod
        self._r4: dict[str, str] = {}            # RED4ext-Pluginordner (klein) -> Mod
        self._scripts: dict[str, str] = {}       # r6/scripts/<x> (klein) -> Mod
        self.framework_names: set[str] = set()
        for name, files in (frameworks or {}).items():
            self.framework_names.add(name)
            self._add(name, files)
        for name, files in mod_files.items():
            self._add(name, files)
        for fname, name in KNOWN_FRAMEWORK_MODULES.items():
            if fname not in self._by_file and fname not in ("version.dll", "winmm.dll"):
                self._by_file[fname] = name
                self.framework_names.add(name)

    def _add(self, mod: str, files: list[str]) -> None:
        for rel in files:
            path = rel.replace("\\", "/").lstrip("/")
            low = path.lower()
            parts = low.split("/")
            fname = parts[-1]
            if fname.endswith((".dll", ".asi", ".archive", ".xl", ".reds", ".lua", ".yaml", ".yml", ".tweak")):
                self._by_file.setdefault(fname, mod)
            if low.startswith(_CET_MODS) and len(parts) > 6:
                self._cet.setdefault(parts[5], mod)
            if low.startswith("red4ext/plugins/") and len(parts) > 3:
                self._r4.setdefault(parts[2], mod)
            if low.startswith("r6/scripts/") and len(parts) > 3:
                self._scripts.setdefault(parts[2], mod)
            if low.startswith(("r6/scripts/", "r6/tweaks/")) and len(parts) > 3:
                self._by_dir.setdefault("/".join(parts[:3]), mod)

    # ── Abfragen ──────────────────────────────────────────────────────

    def for_module(self, module: str) -> str:
        """Mod zu einer DLL/ASI, z. B. ``Codeware.dll``."""
        if not module:
            return ""
        return self._by_file.get(PurePosixPath(module.replace("\\", "/")).name.lower(), "")

    def for_script(self, name: str) -> str:
        """Mod zu einem Namen aus redscripts Schuldigen-Liste: Ordner unter ``r6/scripts`` oder
        ``red4ext/plugins``, sonst eine Datei."""
        low = name.strip().lower()
        return (self._scripts.get(low, "") or self._r4.get(low, "") or self._by_file.get(low, "")
                or self._by_file.get(low + ".reds", ""))

    def for_log(self, rel: str) -> str:
        """Mod zu einem Log-Pfad."""
        low = rel.lower()
        parts = low.split("/")
        if low.startswith(_CET_MODS) and len(parts) > 6:
            return self._cet.get(parts[5], "")
        if low.startswith("red4ext/plugins/") and len(parts) > 3:
            return self._r4.get(parts[2], "")
        name = _LOG_STAMP.sub("", PurePosixPath(low).stem)
        if low.startswith("red4ext/logs/") and name and name != "red4ext":
            return self._r4.get(name, "") or self._by_file.get(name + ".dll", "")
        if low.startswith("r6/logs/mods/") and name:
            return self._scripts.get(name, "") or self._by_file.get(name + ".reds", "")
        return ""

    def for_tag(self, tag: str) -> str:
        """Mod zu einem Kuerzel wie ``[inventory_hud]`` in scripting.log."""
        low = tag.lower().strip()
        return self._cet.get(low, "") or self._scripts.get(low, "") or self._r4.get(low, "")

    _EXT_IN_TEXT = re.compile(r"\.(archive\.xl|archive|xl|reds|lua|dll|asi)(?![\w.])", re.I)
    _DIR_IN_TEXT = re.compile(r"(r6[\\/](?:scripts|tweaks)[\\/][^\\/:\"']+)", re.I)
    _CET_IN_TEXT = re.compile(r"cyber_engine_tweaks[\\/]mods[\\/]([^\\/:\"']+)", re.I)

    def for_text(self, text: str) -> str:
        """Mod zu Dateinamen oder Pfaden, die in einer Logzeile stehen."""
        m = self._CET_IN_TEXT.search(text)
        if m and (mod := self._cet.get(m.group(1).lower())):
            return mod
        m = self._DIR_IN_TEXT.search(text)
        if m and (mod := self._by_dir.get(m.group(1).replace("\\", "/").lower())):
            return mod
        for m in self._EXT_IN_TEXT.finditer(text):
            # Dateinamen koennen Leerzeichen haben: von rechts Wort fuer Wort verlaengern
            before = re.split(r"[\\/\"'`<>|:\[\]]", text[:m.start()])[-1]
            words = before.split(" ")
            ext = m.group(0).lower()
            for k in range(1, min(len(words), 8) + 1):
                stem = " ".join(words[-k:]).strip()
                if stem and (mod := self._by_file.get(stem.lower() + ext)):
                    return mod
        return ""

    def for_line(self, source: str, text: str) -> str:
        """Bestes Wissen fuer eine Logzeile: Quelle, Kuerzel, dann Text."""
        from anvil.core.crash.logs import tag_of
        low = source.lower()
        generic = (low.endswith(("scripting.log", "cyber_engine_tweaks.log"))
                   or "/archivexl/" in low or "/tweakxl/" in low or "/codeware/" in low
                   or low.startswith("r6/logs/redscript"))
        if not generic:
            mod = self.for_log(source)
            if mod:
                return mod
        mod = self.for_text(text)
        if mod:
            return mod
        tag = tag_of(text)
        if tag:
            return self.for_tag(tag)
        return ""
