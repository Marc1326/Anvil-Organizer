"""Ausgerollte Links wieder entfernen und zaehlen."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from anvil.core._mod_deployer import originals
from anvil.core._mod_deployer.result import DeployResult


class _PurgeMixin:
    def purge(self) -> DeployResult:
        """Remove all deployed symlinks and clean up empty directories.

        Reads the manifest to know exactly which symlinks to remove.
        Only removes symlinks whose targets point into ``.mods/``.

        Returns:
            DeployResult with statistics and any errors.
        """
        result = DeployResult()
        journal = self._manifest_path.with_name(originals.JOURNAL_NAME)

        if not self._manifest_path.is_file():
            # Abgebrochener Lauf ohne Manifest: beiseitegelegte Originale zurück
            if originals.pending(journal):
                result.success = originals.restore_all(journal, set(), result.errors)
                return result
            result.errors.append("No deploy manifest found.")
            return result

        try:
            text = self._manifest_path.read_text(encoding="utf-8")
            manifest = json.loads(text)
        except (OSError, json.JSONDecodeError) as exc:
            result.success = False
            result.errors.append(f"read manifest: {exc}")
            return result

        game_path = Path(manifest.get("game_path", str(self._game_path)))

        # Ziele, deren Datei im Spiel neuer ist als die Framework-Kopie (ein
        # Spiel-Update über die Kopie): sie bleiben, das alte Original fällt weg
        behalten: set[str] = set()
        kopien = originals.copies(journal)
        # Remove symlinks (but NOT copied files from direct-install mods)
        for entry in manifest.get("symlinks", []):
            link_rel = entry.get("link", "")
            # Use per-entry deploy_base if present (custom separator path)
            entry_deploy_base = entry.get("deploy_base", "")
            base_path = Path(entry_deploy_base) if entry_deploy_base else game_path
            link_path = base_path / link_rel
            deploy_type = entry.get("type", "symlink")

            # Die Archiv-Ladeliste stammt von Anvil und verschwindet
            # wieder. Lag vorher eine fremde Liste da, kommt sie aus der
            # Sicherung zurueck.
            if deploy_type == "archive_order":
                backup_rel = entry.get("backup", "")
                backup_path = base_path / backup_rel if backup_rel else None
                try:
                    if backup_path is not None and backup_path.is_file():
                        os.replace(backup_path, link_path)
                    else:
                        link_path.unlink(missing_ok=True)
                    result.links_removed += 1
                except OSError as exc:
                    result.errors.append(f"remove {link_rel}: {exc}")
                continue

            # Die Sicherung wird vom Eintrag der Ladeliste behandelt.
            if deploy_type == "archive_order_backup":
                continue

            # Copied files (frameworks, shims) go away too — otherwise the
            # game directory never gets clean again.
            if deploy_type in {"copy", "shim_copy"}:
                src = entry.get("target", "")
                # Noch unverändert Anvils Kopie (Zeit beim Kopieren, nicht die
                # heutige der Quelle -- die Ablage kann inzwischen eine ältere
                # Fassung haben): einfach weg, kein Behalten, kein Abgleich
                kopie = kopien.get(str(link_path))
                if kopie is not None and kopie.get("s") != src:
                    kopie = None    # der Eintrag gehört zu einer anderen Kopie (Framework darunter)
                geaendert = False
                try:
                    if (kopie is not None and not link_path.is_symlink()
                            and link_path.is_file()):
                        if originals.is_own_copy(link_path, kopie):
                            link_path.unlink()
                            result.links_removed += 1
                            continue
                        # Nicht mehr Anvils Kopie: im Spiel geändert. Über
                        # einem Original ist das ein Spiel-Update -- es bleibt
                        if entry.get("original"):
                            behalten.add(str(link_path))
                            result.links_removed += 1
                            continue
                        geaendert = True
                except OSError as exc:
                    result.errors.append(f"unlink copy {link_rel}: {exc}")
                    continue
                try:
                    if (entry.get("original") and src and link_path.is_file()
                            and not link_path.is_symlink() and Path(src).is_file()
                            and link_path.stat().st_mtime > Path(src).stat().st_mtime + 1):
                        behalten.add(str(link_path))
                        result.links_removed += 1
                        continue
                except OSError:
                    pass
                try:
                    # Reverse-Sync vor dem Entfernen: Ein Framework-Update wird
                    # direkt in den Spielordner installiert, nicht nach .mods/.
                    # Lief seither kein Deploy, kennt .mods/ die neue Fassung
                    # nicht -- und das Aufraeumen wuerde das Update loeschen,
                    # der naechste Deploy die alte Version wieder ausrollen.
                    # Der Deploy hat diesen Abgleich, das Aufraeumen bisher nicht.
                    src = entry.get("target", "")
                    if (
                        src
                        and link_path.is_file()
                        and not link_path.is_symlink()
                    ):
                        src_file = Path(src)
                        if src_file.is_file() and (
                            geaendert
                            or link_path.stat().st_mtime
                            > src_file.stat().st_mtime + 1
                        ):
                            print(
                                f"[PURGE] REVERSE-SYNC: {link_rel} — "
                                f"Game-Version ist neuer, sichere sie nach .mods/",
                                flush=True,
                            )
                            shutil.copy2(link_path, src_file)
                    link_path.unlink(missing_ok=True)
                    result.links_removed += 1
                except OSError as exc:
                    result.errors.append(f"unlink copy {link_rel}: {exc}")
                continue

            # Every managed symlink must still target the configured mods root.
            if deploy_type in {"symlink", "dir_symlink"} and link_path.is_symlink():
                try:
                    # The link as written -- a mod folder may itself be a
                    # symlink to a checkout elsewhere, and resolve() would
                    # follow it out of .mods/ and refuse to clean up.
                    raw_target = Path(os.readlink(link_path))
                    if not raw_target.is_absolute():
                        raw_target = link_path.parent / raw_target
                    candidates = {
                        Path(os.path.normpath(raw_target)),
                        link_path.resolve(strict=False),
                    }
                    mods_root = self._mods_path.resolve(strict=False)
                    roots = {mods_root, Path(os.path.normpath(self._mods_path))}
                except OSError as exc:
                    result.errors.append(f"skip {link_rel}: cannot verify target: {exc}")
                    continue
                if not any(
                    c.is_relative_to(r) for c in candidates for r in roots
                ):
                    result.errors.append(
                        f"skip {link_rel}: target {raw_target} "
                        f"not inside {mods_root}"
                    )
                    continue

            # Directory symlinks (LML mods)
            if deploy_type == "dir_symlink":
                if link_path.is_symlink():
                    try:
                        link_path.unlink()
                        result.links_removed += 1
                    except OSError as exc:
                        result.errors.append(f"unlink dir_symlink {link_rel}: {exc}")
                continue

            if not link_path.is_symlink():
                # Already gone or replaced by a real file — skip
                continue

            try:
                link_path.unlink()
                result.links_removed += 1
            except OSError as exc:
                result.errors.append(f"unlink {link_rel}: {exc}")

        # Erst nach allen Einträgen: ein späterer Eintrag auf demselben Pfad
        # räumte ein zurückgelegtes Original sonst wieder weg
        if not originals.restore_all(journal, behalten, result.errors):
            result.success = False

        # NOTE: BA2 archive cleanup and INI restore are handled by
        # game_panel.py (the orchestrator) via BA2Packer.cleanup_ba2s()
        # and BA2Packer.restore_ini().  We skip them here to avoid
        # double-cleanup and race conditions with manifest updates.

        # Clean up created directories (deepest first)
        # Format: "rel/path" for game_path or "/abs/path:rel/path" for custom deploy
        for dir_rel in manifest.get("created_dirs", []):
            if ":" in dir_rel and dir_rel[0] == "/":
                # Custom deploy path format: /abs/base:rel/dir
                colon_idx = dir_rel.index(":", 1)  # Skip first char (/)
                custom_base = Path(dir_rel[:colon_idx])
                rel_part = dir_rel[colon_idx + 1:]
                dir_path = custom_base / rel_part
            else:
                dir_path = game_path / dir_rel

            if not dir_path.is_dir():
                continue

            # Only remove if empty
            try:
                if not any(dir_path.iterdir()):
                    dir_path.rmdir()
                    result.dirs_removed += 1
            except OSError:
                pass  # Not empty or permission issue — leave it

        # Remove manifest
        try:
            self._manifest_path.unlink()
        except OSError:
            pass

        return result

    def _points_into_mods(self, link: Path) -> bool:
        """True if *link* is a symlink aimed at this instance's mods root.

        A mod folder may itself be a symlink to a checkout elsewhere, so
        the link is checked both as written and fully resolved.
        """
        try:
            raw = Path(os.readlink(link))
            if not raw.is_absolute():
                raw = link.parent / raw
            candidates = {
                Path(os.path.normpath(raw)),
                link.resolve(strict=False),
            }
            roots = {
                self._mods_path.resolve(strict=False),
                Path(os.path.normpath(self._mods_path)),
            }
        except OSError:
            return False
        return any(c.is_relative_to(r) for c in candidates for r in roots)

    def remove_orphaned_links(self) -> int:
        """Delete leftover symlinks that point into ``.mods/``.

        Covers links from runs whose manifest is gone — a purge cannot
        know about those, so the game directory would keep them forever.
        Only symlinks are touched; real game files are never at risk.

        Returns:
            Number of links removed.
        """
        if not self._game_path.is_dir():
            return 0
        removed = 0
        for root, dirs, files in os.walk(str(self._game_path)):
            for name in list(dirs) + files:
                path = Path(root) / name
                if not path.is_symlink() or not self._points_into_mods(path):
                    continue
                try:
                    path.unlink()
                    removed += 1
                except OSError:
                    continue
            # Do not descend into symlinked directories we just removed
            dirs[:] = [d for d in dirs if (Path(root) / d).is_dir()]
        return removed

    def deployed_mod_count(self) -> int:
        """Return the number of mods in the current deployment."""
        if not self._manifest_path.is_file():
            return 0
        try:
            text = self._manifest_path.read_text(encoding="utf-8")
            manifest = json.loads(text)
            mod_names = {
                entry.get("mod", "")
                for entry in manifest.get("symlinks", [])
            }
            mod_names.discard("")
            return len(mod_names)
        except (OSError, json.JSONDecodeError):
            return 0

    def deployed_link_count(self) -> int:
        """Return the number of symlinks in the current deployment."""
        if not self._manifest_path.is_file():
            return 0
        try:
            text = self._manifest_path.read_text(encoding="utf-8")
            manifest = json.loads(text)
            # Die Archiv-Ladeliste steht mit im Manifest, ist aber keine
            # ausgerollte Mod-Datei und zaehlt darum nicht mit.
            return sum(
                1 for entry in manifest.get("symlinks", [])
                if entry.get("type", "symlink") in {
                    "symlink", "dir_symlink", "copy", "shim_copy",
                }
            )
        except (OSError, json.JSONDecodeError):
            return 0
