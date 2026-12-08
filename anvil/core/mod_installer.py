"""Extract archives and install them as mods.

Supported formats:

- ZIP  — ``zipfile`` (stdlib, always available)
- RAR  — ``unrar``, ersatzweise ``bsdtar``
- 7-Zip — ``7z`` (p7zip), ersatzweise ``bsdtar``

``bsdtar`` gehoert zu libarchive und liest beide Formate ebenfalls. Es ist
die Rueckfallebene fuer abgeschottete Umgebungen: im Flatpak liegt weder
``unrar`` noch ``7z``, wohl aber ``bsdtar`` -- ohne diesen Weg liesse sich
dort ueberhaupt kein RAR und kein 7z installieren.
"""

from __future__ import annotations

import configparser
import os
import re
import shutil
import subprocess
import sys

from anvil.core.subprocess_env import clean_subprocess_env
import zipfile
from pathlib import Path

from anvil.core.mod_metadata import create_default_meta_ini
from anvil.core.temp_space import cleans_up_on_error, make_temp_dir

# Type hint only - avoid circular import
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from anvil.plugins.framework_mod import FrameworkMod

SUPPORTED_EXTENSIONS = {".zip", ".rar", ".7z"}


def detect_archive_extension(path: Path) -> str:
    """Return an archive extension from suffix or file magic, else ``""``."""
    suffix = path.suffix.lower()
    if suffix in SUPPORTED_EXTENSIONS:
        return suffix
    try:
        with path.open("rb") as stream:
            magic = stream.read(8)
    except OSError:
        return ""
    if magic.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return ".zip"
    if magic.startswith(b"7z\xbc\xaf\x27\x1c"):
        return ".7z"
    if magic.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")):
        return ".rar"
    return ""


def is_installable_archive(path: str | Path, extra: set[str] | None = None) -> bool:
    """Prueft, ob eine Datei als Mod-Archiv taugt.

    Nexus liefert ueber das CDN Dateien aus, die nach ihrer UUID heissen
    und keine Endung tragen. Passt die Endung, wird die Platte nicht
    angefasst -- sonst entscheidet der Dateikopf.
    """
    p = Path(path)
    endungen = SUPPORTED_EXTENSIONS | (extra or set())
    if any(p.name.lower().endswith(e) for e in endungen):
        return True
    return bool(detect_archive_extension(p))


class ModInstaller:
    """Extract archives and install them into an instance's ``.mods/`` folder."""

    def __init__(self, instance_path: Path, flatten: bool = True,
                 script_extender_dir: str = "",
                 mods_path: Path | None = None) -> None:
        self.instance_path = instance_path
        self.mods_path = mods_path if mods_path is not None else instance_path / ".mods"
        self._explicit_mods_path = mods_path is not None
        self._flatten = flatten
        self._se_dir = script_extender_dir

    # ── Public API ─────────────────────────────────────────────────────

    # Regex for Nexus filenames
    # Group 1: mod name, Group 2: optional version, Group 3: Nexus mod ID
    _NEXUS_RE = re.compile(
        r'^([a-zA-Z0-9_\'".\-() ]*?)'       # mod name
        r'(?:[-_ ][VvRr]+[0-9]+(?:[._\-][0-9]+){0,2}[ab]?)?'  # optional version
        r'-([1-9][0-9]+)?-.*'                 # Nexus ID + rest
        r'\.(zip|rar|7z)$',
        re.IGNORECASE,
    )
    _SIMPLE_RE = re.compile(r'^[^a-zA-Z]*([a-zA-Z_ ]+)')

    # Ordner die NICHT hochgezogen werden dürfen — sie sind selbst Game-Root-Ordner
    # (scripts/tweaks/input/config: Cyberpunk-Pakete ohne r6/, auch Papyrus-Scripts)
    _GAME_FOLDERS = {
        "archive", "bin", "r6", "red4ext", "mods", "engine", "data", "pc", "dlc",
        "tools", "lml", "content", "scripts", "tweaks", "input", "config",
        "skse", "f4se", "sfse", "obse", "nvse",
    }

    @staticmethod
    def suggest_name(archive_path: Path) -> str:
        """Derive a clean mod name from a Nexus-style archive filename.

        Parses Nexus-style archive filenames to extract a clean mod name.
        """
        filename = archive_path.name
        from anvil.core.nexus_filename_parser import spaced_nexus_mod_name
        spaced = spaced_nexus_mod_name(filename)
        m = None if spaced else ModInstaller._NEXUS_RE.match(filename)
        if spaced:
            name = spaced
        elif m:
            name = m.group(1)
        else:
            m2 = ModInstaller._SIMPLE_RE.match(archive_path.stem)
            name = m2.group(1) if m2 else archive_path.stem
            # Bleibt nur ein Buchstabenrest uebrig, hat die Regel den Namen
            # zerlegt statt ihn zu treffen -- dann taugt der volle Name mehr.
            if len(name.strip(" -._")) < 3:
                name = archive_path.stem
        name = name.replace("_", " ").strip(" -.")
        return ModInstaller._sanitize_name(name) if name else "Unnamed Mod"

    def suggest_names(self, archive_path: Path) -> tuple[str, list[str]]:
        """Collect name variants for the Quick-Install combo box.

        Collects multiple name guesses at different quality levels,
        returns the best + all variants.

        Returns:
            ``(best_name, [variant, ...])`` — *best_name* is pre-selected,
            *variants* populates the combo box dropdown.
        """
        import configparser

        variants: list[str] = []
        seen: set[str] = set()

        def _add(name: str) -> None:
            if name and name not in seen:
                variants.append(name)
                seen.add(name)

        # GUESS_GOOD: cleaned Nexus name (highest auto-guess quality)
        best = self.suggest_name(archive_path)
        _add(best)

        # GUESS_META: name from .meta file if available
        aus_meta: list[str] = []
        meta_path = Path(str(archive_path) + ".meta")
        if meta_path.is_file():
            cp = configparser.ConfigParser(interpolation=None)
            try:
                cp.read(str(meta_path), encoding="utf-8")
                meta_name = cp.get("General", "modName", fallback="")
                if meta_name.strip():
                    aus_meta.append(meta_name.strip())
                # Also the HTML-stripped "name" field
                raw_name = cp.get("General", "name", fallback="")
                if raw_name.strip():
                    aus_meta.append(raw_name.strip())
            except Exception:
                pass
        for name in aus_meta:
            _add(name)

        # Nexus liefert ueber das CDN Dateien aus, die nach ihrer UUID
        # heissen. Aus so einem Namen ist nichts zu holen -- dann zaehlt,
        # was in der .meta steht.
        if aus_meta and not any(
            archive_path.name.lower().endswith(e) for e in SUPPORTED_EXTENSIONS
        ):
            best = aus_meta[0]
            variants.remove(best)
            variants.insert(0, best)

        # Similar mods already installed (same base prefix)
        if self.mods_path.is_dir():
            # Extract base prefix: e.g. "Zenitex Core Dependency" from
            # "Zenitex Core Dependency - Verdant Set"
            base = best.split(" - ")[0].strip() if " - " in best else best
            for mod_dir in sorted(self.mods_path.iterdir()):
                if mod_dir.is_dir() and mod_dir.name.startswith(base):
                    _add(mod_dir.name)

        # GUESS_FALLBACK: full archive stem (with Nexus IDs)
        _add(archive_path.stem)

        return best, variants

    @cleans_up_on_error
    def install_from_archive(
        self,
        archive_path: Path,
        mod_name: str | None = None,
    ) -> Path | None:
        """Extract *archive_path* and install as a mod.

        Args:
            archive_path: Path to a ``.zip``, ``.rar``, or ``.7z`` file.
            mod_name: Display / folder name.  When given explicitly (from the
                      Quick-Install dialog), no auto-numbering is applied.
                      Derived from filename if *None*.

        Returns:
            Path to the installed mod folder, or *None* on failure.
        """
        if not archive_path.is_file():
            print(
                f"mod_installer: file not found: {archive_path}",
                file=sys.stderr,
            )
            return None
        if self._explicit_mods_path and (
            not self.mods_path.is_dir()
            or not os.access(self.mods_path, os.W_OK | os.X_OK)
        ):
            print(
                f"mod_installer: configured mods directory is unavailable: {self.mods_path}",
                file=sys.stderr,
            )
            return None

        # 1. Determine mod name
        if mod_name:
            folder_name = mod_name  # caller handled duplicates
        else:
            base = self._sanitize_name(archive_path.stem)
            folder_name = self._unique_name(base)

        # 2. Extract into a temporary directory
        tmp = make_temp_dir("anvil_install_")
        try:
            if not self._extract(archive_path, tmp):
                return None

            # 3. Flatten single-subfolder archives (skip for games like Witcher 3)
            if self._flatten:
                self._flatten_single_subfolder(tmp)

            # 3b. Fix Script Extender mods with bare Plugins/ folder
            self._fix_se_plugins_dir(tmp)

            # 4. Check that we actually got files
            if not any(tmp.iterdir()):
                print(
                    f"mod_installer: archive is empty: {archive_path}",
                    file=sys.stderr,
                )
                return None

            # 5. Move to .mods/<folder_name>
            self.mods_path.mkdir(parents=True, exist_ok=True)
            dest = self.mods_path / folder_name
            shutil.move(str(tmp), str(dest))

            # 6. Create meta.ini
            display = mod_name or folder_name
            create_default_meta_ini(dest, display)

            return dest

        except OSError as exc:
            print(
                f"mod_installer: failed to install {archive_path}: {exc}",
                file=sys.stderr,
            )
            return None
        finally:
            # Clean up temp dir if it still exists (move failed)
            if tmp.is_dir():
                shutil.rmtree(tmp, ignore_errors=True)

    @cleans_up_on_error
    def extract_to_temp(self, archive_path: Path) -> Path | None:
        """Extract archive to a temporary directory.

        Returns:
            Path to temp directory, or None on failure.
            Caller must clean up the temp directory!
        """
        if archive_path.is_dir():
            print(f"[extract_to_temp] input is DIRECTORY: {archive_path}", flush=True)
            tmp = make_temp_dir("anvil_install_")
            for item in archive_path.iterdir():
                dest = tmp / item.name
                if item.is_dir():
                    shutil.copytree(item, dest)
                else:
                    shutil.copy2(item, dest)
            if not any(tmp.iterdir()):
                print(f"[extract_to_temp] dir is EMPTY → returning None", flush=True)
                shutil.rmtree(tmp, ignore_errors=True)
                return None
            print(f"[extract_to_temp] dir → temp={tmp}, items={[i.name for i in tmp.iterdir()]}", flush=True)
            return tmp

        if not archive_path.is_file():
            print(f"mod_installer: file not found: {archive_path}", file=sys.stderr)
            return None

        tmp = make_temp_dir("anvil_install_")
        if not self._extract(archive_path, tmp):
            shutil.rmtree(tmp, ignore_errors=True)
            return None

        self._fix_backslash_names(tmp)

        if self._flatten:
            self._flatten_single_subfolder(tmp)

        self._fix_se_plugins_dir(tmp)

        if not any(tmp.iterdir()):
            print(f"mod_installer: archive is empty: {archive_path}", file=sys.stderr)
            shutil.rmtree(tmp, ignore_errors=True)
            return None

        return tmp

    def install_from_extracted(self, temp_dir: Path, mod_name: str) -> Path | None:
        """Move extracted files into the mods folder; returns the folder or None.

        An existing folder is merged: new files win, its meta.ini stays."""
        try:
            self.mods_path.mkdir(parents=True, exist_ok=True)
            dest = self.mods_path / mod_name
            if dest.is_dir():
                (temp_dir / "meta.ini").unlink(missing_ok=True)
                shutil.copytree(temp_dir, dest, symlinks=True, dirs_exist_ok=True)
                shutil.rmtree(temp_dir, ignore_errors=True)
                return dest
            shutil.move(str(temp_dir), str(dest))
            create_default_meta_ini(dest, mod_name)
            return dest
        except OSError as exc:
            print(f"mod_installer: failed to install: {exc}", file=sys.stderr)
            return None

    def install_framework(
        self,
        temp_dir: Path,
        framework: "FrameworkMod",
        game_path: Path,
        archive_path: Path | None = None,
    ) -> dict | None:
        """Install a framework mod into the game directory.

        Args:
            temp_dir: Path to extracted framework files.
            framework: FrameworkMod with pattern and target info.
            game_path: Path to the game installation directory.
            archive_path: Source archive path (optional, used to read
                Nexus ``.meta`` version info for state persistence).

        Returns:
            Dict with installation info, or None on failure.
        """
        # Bringt das Archiv den Zielpfad selbst mit, wird ab dessen
        # Elternebene installiert -- sonst faellt alles weg, was neben dem
        # Zielzweig liegt (z.B. Content/ neben Binaries/).
        archive_root = self._root_holding_target(temp_dir, framework.target)
        if archive_root is not None:
            install_root = archive_root
            target_dir = game_path
        else:
            target_dir = game_path / framework.target if framework.target else game_path
            # Find the actual directory containing the framework files.
            # Archives often wrap files in subdirectories (e.g. bin/ or
            # ModLoader/) that must be stripped when installing.
            install_root = self._find_install_root(
                temp_dir, framework.pattern,
                detect_installed=framework.detect_installed,
                target=framework.target,
            )
        target_dir.mkdir(parents=True, exist_ok=True)
        installed_files: list[str] = []
        for src_item in install_root.rglob("*"):
            rel = src_item.relative_to(install_root)
            dest = target_dir / rel
            if src_item.is_dir():
                # Create all directories — including empty ones like lml/
                dest.mkdir(parents=True, exist_ok=True)
            elif src_item.is_file():
                dest.parent.mkdir(parents=True, exist_ok=True)
                # Drop any leftover disabled twin from a previous deactivation
                disabled_twin = dest.with_name(dest.name + ".anvil-disabled")
                if disabled_twin.exists():
                    try:
                        disabled_twin.unlink()
                    except OSError:
                        pass
                shutil.copy2(src_item, dest)
                installed_files.append(str(dest.relative_to(game_path)))
        # Clean up temp dir
        shutil.rmtree(temp_dir, ignore_errors=True)

        # Persist state: newly installed frameworks are locked + active
        from anvil.core import framework_state
        version = (
            framework_state.read_meta_version(archive_path)
            if archive_path is not None else ""
        )
        if not version and archive_path is not None:
            # Ohne .meta (im Browser geladen): die Version steht im Nexus-Namen
            from anvil.core.nexus_filename_parser import extract_nexus_version
            version = extract_nexus_version(Path(archive_path).name)
        framework_state.set_entry(
            self.instance_path,
            framework.name,
            locked=True,
            active=True,
            version=version,
        )
        if archive_path is not None:
            self._mark_download_installed(archive_path, framework.name)

        return {
            "name": framework.name,
            "type": "framework",
            "target": framework.target,
            "files": installed_files,
            "status": "installed",
            "version": version,
        }

    @staticmethod
    def _mark_download_installed(archive_path: Path, framework_name: str) -> None:
        meta_path = Path(str(archive_path) + ".meta")
        metadata = configparser.ConfigParser()
        setattr(metadata, "optionxform", str)
        if meta_path.is_file():
            try:
                metadata.read(meta_path, encoding="utf-8")
            except (configparser.Error, OSError):
                return
        if not metadata.has_section("General"):
            metadata.add_section("General")
        metadata.set("General", "installed", "true")
        metadata.set("General", "installationFile", framework_name)
        try:
            with meta_path.open("w", encoding="utf-8") as stream:
                metadata.write(stream)
        except OSError:
            pass

    @staticmethod
    def _root_holding_target(temp_dir: Path, target: str) -> Path | None:
        """Wurzel des Archivs, wenn es den Zielpfad selbst enthaelt.

        Frameworks werden oft ab Spielwurzel gepackt und verteilen sich
        dabei ueber mehrere Zweige, etwa ``SB/Binaries/Win64/`` **und**
        ``SB/Content/Paks/``.  Steigt der Installer in den Ordner mit der
        Musterdatei ein, bleibt alles ausserhalb dieses Zweiges liegen.

        Findet sich der Zielpfad als Ordner im Archiv, wird stattdessen ab
        dessen Elternebene installiert -- das Ziel ist dann der Spielordner
        selbst.  Bei mehreren Kandidaten gewinnt der wurzelnaechste.

        Liefert ``None``, wenn kein Zielpfad gesetzt ist oder das Archiv ihn
        nicht mitbringt; dann bleibt es beim bisherigen Weg.
        """
        target_norm = target.replace("\\", "/").strip("/").lower()
        if not target_norm:
            return None
        depth = target_norm.count("/") + 1
        treffer: list[tuple[int, Path]] = []
        for item in temp_dir.rglob("*"):
            if not item.is_dir():
                continue
            rel = str(item.relative_to(temp_dir)).replace("\\", "/").lower()
            if rel != target_norm and not rel.endswith("/" + target_norm):
                continue
            # Ueber die echten Pfadteile hochsteigen -- rel ist kleingeschrieben
            # und taugt nicht zum Zusammenbauen.
            treffer.append((len(rel.split("/")) - depth, item.parents[depth - 1]))
        if not treffer:
            return None
        treffer.sort(key=lambda t: t[0])
        return treffer[0][1]

    @staticmethod
    def _find_install_root(temp_dir: Path, patterns: list[str],
                           detect_installed: list[str] | None = None,
                           target: str = "") -> Path:
        """Find the directory containing the framework files.

        Archives often wrap framework files in a subdirectory:

        - ``ScriptHookRDR2.zip``: ``bin/ScriptHookRDR2.dll``
        - ``LML``: ``ModLoader/vfs.asi``, ``ModLoader/lml/``

        This method locates where the pattern files actually live and
        returns their parent directory as the install root.  Files are
        then copied relative to this root, effectively stripping the
        wrapper directory.

        Falls back to *temp_dir* itself if patterns match at the root.
        """
        import fnmatch as _fnmatch

        # Strategy 1: Use detect_installed + target to compute expected
        # suffix.  E.g. detect_installed="Data/SFSE/Plugins/versionlib-*.bin"
        # with target="Data/SFSE" → expected suffix = "Plugins/versionlib-*.bin"
        if detect_installed and target:
            for dp in detect_installed:
                dp_norm = dp.replace("\\", "/")
                target_norm = target.replace("\\", "/").rstrip("/")
                if dp_norm.lower().startswith(target_norm.lower() + "/"):
                    suffix = dp_norm[len(target_norm) + 1:]
                    suffix_lower = suffix.lower()
                    for item in temp_dir.rglob("*"):
                        if not item.is_file():
                            continue
                        rel = str(item.relative_to(temp_dir)).replace("\\", "/")
                        rel_lower = rel.lower()
                        if _fnmatch.fnmatch(rel_lower, "*/" + suffix_lower) or \
                           _fnmatch.fnmatch(rel_lower, suffix_lower):
                            # Strip suffix from rel to get the prefix
                            # e.g. rel="SFSE/Plugins/versionlib-1.bin"
                            #      suffix="Plugins/versionlib-*.bin"
                            # → prefix = "SFSE"
                            suffix_parts = suffix.count("/")
                            rel_parts = rel.split("/")
                            if len(rel_parts) > suffix_parts + 1:
                                prefix = "/".join(rel_parts[:-(suffix_parts + 1)])
                                result = temp_dir / prefix
                                return result
                            return temp_dir

        # Strategy 2: Literal + wildcard pattern matching (original logic)
        for pat in patterns:
            pat_lower = pat.lower().rstrip("/")
            if not pat_lower:
                continue
            has_wildcard = '*' in pat_lower or '?' in pat_lower
            for item in temp_dir.rglob("*"):
                rel = item.relative_to(temp_dir)
                rel_str = str(rel).replace("\\", "/")
                rel_lower = rel_str.lower()
                if has_wildcard:
                    # Wildcard: match filename or full relative path
                    if not (_fnmatch.fnmatch(rel_lower, pat_lower) or
                            _fnmatch.fnmatch(rel_lower, "*/" + pat_lower) or
                            _fnmatch.fnmatch(rel_str.split("/")[-1].lower(), pat_lower)):
                        continue
                    # Found — compute prefix (everything before the matched part)
                    parts = rel_str.split("/")
                    pat_depth = pat_lower.count("/") + 1
                    if len(parts) > pat_depth:
                        prefix = "/".join(parts[:-pat_depth])
                        result = temp_dir / prefix
                        return result
                    return temp_dir
                else:
                    idx = rel_lower.find(pat_lower)
                    if idx < 0:
                        continue
                    if idx == 0:
                        return temp_dir
                    prefix_str = rel_str[:idx].rstrip("/")
                    if prefix_str:
                        result = temp_dir / prefix_str
                        return result
                    return temp_dir
        return temp_dir

    # ── Extraction ─────────────────────────────────────────────────────

    @staticmethod
    def _fix_backslash_names(root: Path) -> None:
        """Windows-Pfade im Archiv (``red4ext\\plugins\\X.dll``) zu Ordnern machen.

        Unter Linux entpackt Python solche Eintraege woertlich als eine Datei
        mit Backslashes im Namen. Was aus *root* herausfuehren wuerde
        (``..\\``), faellt weg.
        """
        real_root = os.path.realpath(root)
        for pfad in sorted(root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
            if "\\" not in pfad.name:
                continue
            teile = [t for t in pfad.name.replace("\\", "/").split("/") if t]
            ziel = pfad.parent.joinpath(*teile) if teile else pfad.parent
            echt = os.path.realpath(ziel)
            sicher = (teile and ".." not in teile
                      and (echt == real_root or echt.startswith(real_root + os.sep)))
            try:
                if not sicher:
                    print(f"mod_installer: SECURITY — skipping entry {pfad.name!r}",
                          file=sys.stderr)
                    if pfad.is_dir():
                        shutil.rmtree(pfad)
                    else:
                        pfad.unlink()
                    continue
                if pfad.name.endswith("\\"):
                    # Eintrag fuer einen Ordner (oft als leere Datei entpackt)
                    if pfad.is_file():
                        pfad.unlink()
                    ziel.mkdir(parents=True, exist_ok=True)
                    continue
                ziel.parent.mkdir(parents=True, exist_ok=True)
                if pfad.is_dir():
                    ziel.mkdir(parents=True, exist_ok=True)
                    for kind in pfad.iterdir():
                        shutil.move(str(kind), str(ziel / kind.name))
                    pfad.rmdir()
                else:
                    os.replace(pfad, ziel)
            except OSError as exc:
                print(f"mod_installer: could not fix {pfad.name!r}: {exc}",
                      file=sys.stderr)

    def _extract(self, archive: Path, dest: Path) -> bool:
        """Dispatch extraction based on a known suffix or archive magic."""
        ext = detect_archive_extension(archive)
        if ext == ".zip":
            return self._extract_zip(archive, dest)
        if ext == ".rar":
            return self._extract_rar(archive, dest)
        if ext == ".7z":
            return self._extract_7z(archive, dest)
        print(
            f"mod_installer: unsupported format: {ext}",
            file=sys.stderr,
        )
        return False

    @staticmethod
    def _extract_zip(archive: Path, dest: Path) -> bool:
        try:
            real_dest = os.path.realpath(dest)
            with zipfile.ZipFile(archive, "r") as zf:
                for member in zf.infolist():
                    resolved = os.path.realpath(
                        os.path.join(real_dest, member.filename)
                    )
                    if not resolved.startswith(real_dest + os.sep) and resolved != real_dest:
                        print(
                            f"mod_installer: SECURITY — skipping zip entry "
                            f"with path traversal: {member.filename!r}",
                            file=sys.stderr,
                        )
                        continue
                    zf.extract(member, dest)
            return True
        except (zipfile.BadZipFile, OSError) as exc:
            print(
                f"mod_installer: failed to extract ZIP {archive}: {exc}",
                file=sys.stderr,
            )
            return False

    @staticmethod
    def _run_extractor(befehl: list[str], dest: Path, fmt: str) -> bool:
        """Fuehrt einen Entpacker aus und meldet, ob es geklappt hat."""
        try:
            subprocess.run(
                befehl,
                check=True,
                capture_output=True,
                env=clean_subprocess_env(),
            )
        except (subprocess.CalledProcessError, OSError) as exc:
            grund = getattr(exc, "stderr", None)
            text = grund.decode(errors="replace") if grund else str(exc)
            print(
                f"mod_installer: {befehl[0]} failed on {fmt}: {text}",
                file=sys.stderr,
            )
            return False
        ModInstaller._validate_extracted_paths(dest, fmt)
        return True

    @staticmethod
    def _extract_rar(archive: Path, dest: Path) -> bool:
        if shutil.which("unrar"):
            return ModInstaller._run_extractor(
                ["unrar", "x", "-o+", "-y", str(archive), str(dest) + "/"],
                dest, "RAR",
            )
        if shutil.which("bsdtar"):
            return ModInstaller._run_extractor(
                ["bsdtar", "-x", "-f", str(archive), "-C", str(dest)],
                dest, "RAR",
            )
        print(
            "mod_installer: neither 'unrar' nor 'bsdtar' found — "
            "cannot extract RAR files",
            file=sys.stderr,
        )
        return False

    @staticmethod
    def _extract_7z(archive: Path, dest: Path) -> bool:
        if shutil.which("7z"):
            return ModInstaller._run_extractor(
                ["7z", "x", str(archive), f"-o{dest}", "-y"],
                dest, "7z",
            )
        if shutil.which("bsdtar"):
            return ModInstaller._run_extractor(
                ["bsdtar", "-x", "-f", str(archive), "-C", str(dest)],
                dest, "7z",
            )
        print(
            "mod_installer: neither '7z' nor 'bsdtar' found — "
            "cannot extract 7z files",
            file=sys.stderr,
        )
        return False

    # ── Helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _validate_extracted_paths(dest: Path, fmt: str) -> None:
        """Post-extraction validation: remove files outside target dir."""
        real_dest = os.path.realpath(dest)
        for root, dirs, files in os.walk(real_dest):
            for fname in files:
                fpath = os.path.join(root, fname)
                resolved = os.path.realpath(fpath)
                if not resolved.startswith(real_dest + os.sep) and resolved != real_dest:
                    print(
                        f"mod_installer: SECURITY — removing {fmt} entry "
                        f"with path traversal: {resolved!r}",
                        file=sys.stderr,
                    )
                    try:
                        os.remove(resolved)
                    except OSError:
                        pass

    @staticmethod
    def _sanitize_name(name: str) -> str:
        """Remove characters that are problematic in folder names."""
        # Replace problematic chars with underscore
        cleaned = re.sub(r'[<>:"/\\|?*]', "_", name)
        # Collapse multiple underscores / strip
        cleaned = re.sub(r"_+", "_", cleaned).strip(" _.")
        return cleaned or "Unnamed Mod"

    def _unique_name(self, base: str) -> str:
        """Return *base* if available, otherwise ``base (2)``, ``(3)``, etc."""
        if not (self.mods_path / base).exists():
            return base
        n = 2
        while (self.mods_path / f"{base} ({n})").exists():
            n += 1
        return f"{base} ({n})"

    @staticmethod
    def _flatten_single_subfolder(extract_dir: Path) -> None:
        """Wenn *extract_dir* genau einen Unterordner enthält, dessen Inhalt
        eine Ebene hochziehen — AUSSER der Ordner ist ein bekannter
        Game-Root-Ordner (z.B. ``bin``, ``r6``, ``archive``).
        """
        children = list(extract_dir.iterdir())
        if len(children) == 1 and children[0].is_dir():
            single = children[0]
            # Bekannte Game-Ordner NICHT flatten — sie gehoeren zur Mod-Struktur
            if single.name.lower() in ModInstaller._GAME_FOLDERS:
                print(f"mod_installer: skip flatten — '{single.name}' is a known game folder")
                return
            # Move everything from single/ up to extract_dir/
            for item in single.iterdir():
                shutil.move(str(item), str(extract_dir / item.name))
            single.rmdir()

    def _fix_se_plugins_dir(self, extract_dir: Path) -> None:
        """Fix Script Extender mods with bare ``Plugins/`` folder.

        Some F4SE/SFSE mods ship archives with ``Plugins/foo.dll`` instead of
        ``F4SE/Plugins/foo.dll``.  When ``ScriptExtenderDir`` is set on the
        game plugin, this method detects the problem and wraps the folder:
        ``Plugins/`` → ``<SE>/Plugins/``.
        """
        if not self._se_dir:
            return
        plugins_dir = extract_dir / "Plugins"
        if not plugins_dir.is_dir():
            return
        # Already correct structure?
        se_dir = extract_dir / self._se_dir
        if se_dir.is_dir() and (se_dir / "Plugins").is_dir():
            return
        # Check that Plugins/ contains DLLs (not just random data)
        has_dlls = any(f.suffix.lower() == ".dll" for f in plugins_dir.iterdir() if f.is_file())
        if not has_dlls:
            return
        # Fix: Plugins/ → <SE>/Plugins/
        se_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(plugins_dir), str(se_dir / "Plugins"))
        print(f"mod_installer: fixed SE structure — Plugins/ → {self._se_dir}/Plugins/")
