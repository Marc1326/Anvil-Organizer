"""Profil-Modus einer Instanz.

Drei Modi, gespeichert in den bisherigen Schlüsseln der Instanz:
normal   – jedes Profil hat alle Mods            (separate_profiles = false)
separate – jedes Profil hat seine eigenen Mods   (separate_profiles = true, use_main_profile = false)
multi    – mehrere Profile gehen zugleich ins Spiel (separate_profiles = true, use_main_profile = true)
"""

from __future__ import annotations

MODE_NORMAL = "normal"
MODE_SEPARATE = "separate"
MODE_MULTI = "multi"
MODES = (MODE_NORMAL, MODE_SEPARATE, MODE_MULTI)


def _on(value, default: str) -> bool:
    return str(value if value is not None else default).strip().lower() in ("true", "1")


def multi_profiles_supported(plugin) -> bool:
    """Mehrere Profile zugleich gehen nur ohne plugins.txt (die kennt nur eine
    Reihenfolge) und wenn das Spiel-Plugin Mods in mehreren Profilen erlaubt."""
    if plugin is None or not getattr(plugin, "GameModsInSeveralProfiles", False):
        return False
    hat = getattr(plugin, "has_plugins_txt", None)
    return not (callable(hat) and hat())


def profile_mode(idata: dict | None) -> str:
    idata = idata or {}
    if not _on(idata.get("separate_profiles"), "false"):
        return MODE_NORMAL
    if _on(idata.get("use_main_profile"), "true"):
        return MODE_MULTI
    return MODE_SEPARATE


def playable_mode(mode: str, multi_ok: bool) -> str:
    """„Mehrere“ steht oft nur vom Standard da; kann das Spiel es nicht, gilt „Getrennte“."""
    return MODE_SEPARATE if mode == MODE_MULTI and not multi_ok else mode


def apply_mode(idata: dict, mode: str) -> dict:
    """Schreibt *mode* in die Schlüssel von *idata* (ändert und gibt es zurück)."""
    if mode not in MODES:
        raise ValueError(mode)
    idata["separate_profiles"] = mode != MODE_NORMAL
    if mode == MODE_MULTI:
        idata["use_main_profile"] = True
    elif mode == MODE_SEPARATE:
        idata["use_main_profile"] = False
    return idata


def backup_profiles(profiles_dir, backups_dir, stamp: str):
    """Kopiert den ganzen Profil-Ordner nach ``<backups>/profil-modus-<stamp>``.
    Gibt den Zielordner zurück; Fehler (OSError) gehen an den Aufrufer."""
    import shutil
    from pathlib import Path

    ziel = Path(backups_dir) / f"profil-modus-{stamp}"
    shutil.copytree(Path(profiles_dir), ziel / "profiles", symlinks=True)
    return ziel
