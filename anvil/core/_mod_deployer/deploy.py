"""Mods als Symlinks (oder Kopien) in den Spielordner ausrollen."""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from anvil.core._mod_deployer.paths import (
    has_deploy_anchor,
    load_order_index,
    pak_load_order_name,
    pak_order_allows,
    route_deploy_path,
    strip_deploy_prefixes,
)
from anvil.core._mod_deployer.result import DeployResult
from anvil.core._mod_deployer import originals
from anvil.core.case_paths import CaseIndex
from anvil.core.deploy_rules import (
    SKIP_DIRS as _SKIP_DIRS,
    apply_data_path,
    goes_into_archive,
    is_metadata_rel,
    strip_root,
)
from anvil.core.mod_list_io import read_profile_modlist, read_active_mods


def _luecke(result, name: str, grund: str) -> None:
    """Vermerkt, dass *name* nicht im Spiel gelandet ist.

    In der Liste steht nur der Name -- der Grund geht ins Log. Die Liste
    wird dem Benutzer angezeigt und muss uebersetzbar bleiben.
    """
    result.missing_sources.append(name)
    print(f"[DEPLOY]   missing ({grund}): {name}", flush=True)


def _index_rel_paths(mod_index, mod_name: str) -> list[str]:
    """Relative Pfade einer Mod aus dem Index.

    Beschaedigte Eintraege sortiert der Index beim Laden aus, hier wird
    nur noch abgebildet.
    """
    return [eintrag["rel"] for eintrag in mod_index.get_file_list(mod_name)]


def _drop_duplicate_links(symlinks: list[dict[str, str]]) -> list[dict[str, str]]:
    """Behaelt je Ziel nur den letzten Eintrag.

    Bringt eine Mod dieselbe Datei in zwei Schreibweisen mit, zeigen beide
    nach dem Angleichen auf dasselbe Ziel -- auf der Platte liegt eine
    Datei, im Abdruck staenden zwei Eintraege. Der spaetere hat wirklich
    geschrieben, der frueherer wurde ueberschrieben.
    """
    letzter: dict[tuple[str, str], int] = {}
    for nr, eintrag in enumerate(symlinks):
        letzter[(eintrag.get("deploy_base", ""), eintrag.get("link", ""))] = nr
    behalten = set(letzter.values())
    return [e for nr, e in enumerate(symlinks) if nr in behalten]


class _DeployMixin:
    def deploy(self) -> DeployResult:
        """Deploy all enabled mods as symlinks into the game directory.

        - Reads modlist.txt for enabled mods and priority order.
        - Iterates mods from lowest to highest priority (higher wins).
        - Creates symlinks for each mod file.
        - Skips real game files (never overwrites originals).
        - Saves a manifest for later cleanup.

        Returns:
            DeployResult with statistics and any errors.
        """
        result = DeployResult()

        for component, path, explicit in (
            ("mods", self._mods_path, self._explicit_mods_path),
            ("profiles", self._profiles_dir, self._explicit_profiles_path),
        ):
            if explicit and (
                not path.is_dir()
                or not os.access(path, os.R_OK | os.X_OK)
            ):
                result.success = False
                result.errors.append(
                    f"configured {component} directory is unavailable: {path}"
                )
                return result

        # Purge old deployment first (clean slate)
        journal = self._manifest_path.with_name(originals.JOURNAL_NAME)
        if not self.is_deployed() and originals.pending(journal):
            # Abgebrochener Lauf ohne Manifest: erst die Originale zurück
            if not originals.restore_all(journal, set(), result.errors):
                result.success = False
                return result
        if self.is_deployed():
            purge_result = self.purge()
            if not purge_result.success:
                result.success = False
                result.errors.append(
                    "Failed to purge previous deployment: "
                    + "; ".join(purge_result.errors)
                )
                return result

        # Order and active mods of the profile
        print(f"[DEPLOY] Profile: {self._profile_path}", flush=True)
        profile_order = read_profile_modlist(self._profile_path, self._profiles_dir)
        active_mods = read_active_mods(self._profile_path)
        enabled_mods = [
            (name, idx) for idx, name in enumerate(profile_order)
            if name in active_mods
        ]

        # Direct-install mods (frameworks) are ALWAYS deployed,
        # regardless of active_mods state — they live in the game root.
        print(f"[DEPLOY] direct_patterns: {self._direct_patterns}", flush=True)
        if self._direct_patterns:
            seen = {name for name, _ in enabled_mods}
            for idx, name in enumerate(profile_order):
                if name not in seen and self.is_direct_install(name):
                    mod_dir = self._mods_path / name
                    if mod_dir.is_dir():
                        enabled_mods.append((name, idx))
                        seen.add(name)
                        print(f"[DEPLOY] +framework: {name}", flush=True)

        # Frameworks switched off in framework_state.json stay behind
        if self._skipped_mods:
            before = len(enabled_mods)
            enabled_mods = [
                (name, idx) for name, idx in enabled_mods
                if name.lower() not in self._skipped_mods
            ]
            skipped = before - len(enabled_mods)
            if skipped:
                print(f"[DEPLOY] -inactive: {skipped} mod(s)", flush=True)

        # Build mod → separator mapping using FULL global order
        # (not just enabled mods — inactive separators must be recognized)
        mod_to_separator: dict[str, str] = {}
        if self._separator_deploy_paths:
            current_sep = ""
            for name in profile_order:
                if name.endswith("_separator"):
                    current_sep = name
                else:
                    mod_to_separator[name] = current_sep

        enabled_mods.reverse()
        # Frameworks aus der Ablage zuerst: niedrigste Prioritaet, jede Mod
        # mit derselben Datei gewinnt
        frameworks = getattr(self, "_framework_dirs", {})
        enabled_mods = [(name, -1) for name in frameworks] + enabled_mods
        print(f"[DEPLOY] Enabled mods: {len(enabled_mods)}", flush=True)
        print(f"[DEPLOY] Data path: {self._data_path or '(root)'}", flush=True)

        if not enabled_mods:
            result.errors.append("No enabled mods found.")
            return result

        # Track what we create
        symlinks: list[dict[str, str]] = []
        # Ziel -> beiseitegelegtes Original (überdeckt von einem Framework)
        originale: dict[str, str] = {}
        created_dirs: set[str] = set()
        # Ziele, die dieser Lauf selbst geschrieben hat. Ohne diese Liste
        # gilt die Kopie einer schwaecheren Mod als echte Spieldatei und
        # die staerkere wird uebersprungen -- die Reihenfolge kehrt sich um.
        written_targets: set[str] = set()
        # Ordner, die es schon gibt, behalten ihre Schreibweise. Sonst legt
        # eine Mod mit "Meshes" neben "meshes" einen zweiten Ordner an und
        # das Spiel sieht nur einen davon.
        namen: dict[Path, CaseIndex] = {}

        def index_fuer(basis: Path) -> CaseIndex:
            vorhanden = namen.get(basis)
            if vorhanden is None:
                vorhanden = CaseIndex(basis)
                namen[basis] = vorhanden
            return vorhanden

        # Ordner-Mods (LML, REDmod) haengen als ganzer Ordner im Spiel und
        # laufen an der Dateischleife vorbei -- ihr Zielordner braucht die
        # Angleichung genauso, sonst stehen "mods" und "Mods" nebeneinander.
        lml_rel = (
            index_fuer(self._game_path).resolve(self._lml_path)
            if self._lml_path else None
        )
        redmod_rel = (
            index_fuer(self._game_path).resolve(self._redmod_path)
            if self._redmod_path else None
        )

        # Process mods from lowest to highest priority.
        # Higher priority mods overwrite lower ones (replace symlink).
        # Mods, deren Dateiliste sich als falsch erwiesen hat -- der Abdruck
        # hat es nicht bemerkt, also muss der Eintrag weg.
        nachlesen: set[str] = set()

        # Zu schmal waere fatal: "1000_" sortiert vor "999_".
        zaehler_breite = max(3, len(str(max(len(enabled_mods) - 1, 0))))

        for load_index, (mod_name, _priority) in enumerate(enabled_mods):
            ist_fw = mod_name in frameworks
            mod_dir = frameworks[mod_name] if ist_fw else self._mods_path / mod_name

            # Skip separators (they are organizational, not deployable)
            if mod_name.endswith("_separator"):
                continue

            if not mod_dir.is_dir():
                # Kein Normalfall -- das passiert, wenn ein Laufwerk
                # nicht eingehaengt ist.
                _luecke(result, mod_name, "folder missing")
                continue

            # Wie viele Dateien diese Mod anbietet und wie viele davon
            # tatsaechlich im Spiel landen. Bleibt der Zaehler bei null,
            # obwohl es Kandidaten gab, faellt die Mod stumm aus.
            kandidaten = 0
            vorher_links = result.links_created
            vorher_kopien = result.files_copied

            # LML-Mod? (hat install.xml im Mod-Root) → Ordner-Symlink
            if not ist_fw and self._lml_path and (mod_dir / "install.xml").is_file():
                lml_target = self._game_path / lml_rel / mod_name
                lml_target.parent.mkdir(parents=True, exist_ok=True)

                if lml_target.is_symlink():
                    lml_target.unlink()
                elif lml_target.exists():
                    result.skipped_real_files.append(
                        str(lml_target.relative_to(self._game_path))
                    )
                    continue

                try:
                    lml_target.symlink_to(mod_dir)
                    result.links_created += 1
                    symlinks.append({
                        "link": str(lml_rel / mod_name),
                        "target": str(mod_dir),
                        "mod": mod_name,
                        "type": "dir_symlink",
                    })
                except OSError as exc:
                    result.errors.append(f"lml symlink {mod_name}: {exc}")
                continue  # Keine Einzel-Dateien symlinken

            # REDmod-Erkennung (Pattern A + C):
            # Mods mit info.json werden als Ordner-Symlinks nach
            # game_root/<redmod_path>/<name>/ deployed.
            # Pattern B (mods/<name>/info.json) wird vom normalen
            # Einzel-Symlink-Code behandelt (mods/ Prefix ist im Mod).
            redmod_handled = False
            if self._redmod_path and not ist_fw:
                # Pattern A: info.json direkt im Mod-Root
                # → gesamter Mod ist ein REDmod-Ordner
                if (mod_dir / "info.json").is_file():
                    redmod_target = (
                        self._game_path / redmod_rel / mod_name
                    )
                    redmod_target.parent.mkdir(parents=True, exist_ok=True)

                    if redmod_target.is_symlink():
                        redmod_target.unlink()
                    elif redmod_target.exists():
                        result.skipped_real_files.append(
                            str(redmod_target.relative_to(self._game_path))
                        )
                        redmod_handled = True
                        continue

                    try:
                        redmod_target.symlink_to(mod_dir)
                        result.links_created += 1
                        symlinks.append({
                            "link": str(redmod_rel / mod_name),
                            "target": str(mod_dir),
                            "mod": mod_name,
                            "type": "dir_symlink",
                        })
                        print(
                            f"[DEPLOY] REDmod Pattern A: "
                            f"{mod_name} -> {redmod_target}",
                            flush=True,
                        )
                    except OSError as exc:
                        result.errors.append(
                            f"redmod symlink {mod_name}: {exc}"
                        )
                    redmod_handled = True

                # Pattern C: Subfolder mit info.json, OHNE mods/ Prefix
                # Der Subfolder wird als Ordner-Symlink deployed.
                # Gesamter Mod wird danach übersprungen (continue).
                if not redmod_handled and not (mod_dir / "mods").is_dir():
                    for child in mod_dir.iterdir():
                        if (
                            child.is_dir()
                            and child.name.lower() not in _SKIP_DIRS
                            and (child / "info.json").is_file()
                        ):
                            redmod_target = (
                                self._game_path / redmod_rel / child.name
                            )
                            redmod_target.parent.mkdir(
                                parents=True, exist_ok=True
                            )

                            if redmod_target.is_symlink():
                                redmod_target.unlink()
                            elif redmod_target.exists():
                                result.skipped_real_files.append(
                                    str(
                                        redmod_target.relative_to(
                                            self._game_path
                                        )
                                    )
                                )
                                continue

                            try:
                                redmod_target.symlink_to(child)
                                result.links_created += 1
                                symlinks.append({
                                    "link": str(redmod_rel / child.name),
                                    "target": str(child),
                                    "mod": mod_name,
                                    "type": "dir_symlink",
                                })
                                print(
                                    f"[DEPLOY] REDmod Pattern C: "
                                    f"{mod_name}/{child.name} "
                                    f"-> {redmod_target}",
                                    flush=True,
                                )
                            except OSError as exc:
                                result.errors.append(
                                    f"redmod symlink "
                                    f"{mod_name}/{child.name}: {exc}"
                                )
                            redmod_handled = True

            if redmod_handled:
                continue  # Keine Einzel-Dateien symlinken

            if ist_fw:
                # Leere Ordner gehören dazu (z. B. lml/ für LML-Mods)
                from anvil.core.framework_store import empty_dirs
                for leer in empty_dirs(mod_dir):
                    # Schreibweise wie im Spiel (LML/ statt lml/ gibt es schon)
                    leer = index_fuer(self._game_path).resolve(leer)
                    for i in range(len(leer.parts)):
                        stufe = Path(*leer.parts[: i + 1])
                        if (self._game_path / stufe).is_dir():
                            continue
                        try:
                            (self._game_path / stufe).mkdir()
                        except OSError as exc:
                            result.errors.append(f"mkdir {stufe}: {exc}")
                            break
                        created_dirs.add(str(stufe))

            # Walk all files in this mod (use cache when available)
            aus_cache = self._mod_index is not None and not ist_fw
            if aus_cache:
                alt = _index_rel_paths(self._mod_index, mod_name)
                # Der Index kann aus drei Gruenden nicht mehr stimmen: der
                # Ordner hat sich seit dem Einlesen geaendert, die Mod stand
                # nie drin, oder er liess sich nicht lesen.
                zustand = self._mod_index.refresh(mod_name)
                if zustand is None:
                    _luecke(result, mod_name, "folder unreadable")
                elif zustand:
                    neu = _index_rel_paths(self._mod_index, mod_name)
                    if alt and set(neu) != set(alt):
                        result.stale_index_mods.append(mod_name)
                    # Kam gleichzeitig etwas dazu, war es eine Umbenennung
                    # -- die Datei ist unter neuem Namen im Spiel. Kam
                    # nichts dazu, ist jeder Pfad ein echter Verlust.
                    ziel = (
                        result.changed_sources
                        if set(neu) - set(alt)
                        else result.missing_sources
                    )
                    for weg in sorted(set(alt) - set(neu)):
                        ziel.append(f"{mod_name}/{weg}")
                    alt = neu
                file_iter = iter([mod_dir / rel for rel in alt])
            else:
                file_iter = (f for f in mod_dir.rglob("*") if f.is_file())
            for src_file in file_iter:
                fehlt = aus_cache and not src_file.is_file()

                # Compute relative path from mod root
                try:
                    rel = src_file.relative_to(mod_dir)
                except ValueError:
                    continue

                # Skip metadata files, installer directories and non-game
                # files in the mod root
                if is_metadata_rel(rel.as_posix()):
                    continue

                if fehlt:
                    # Letzte Sicherung: verschwindet eine Datei, ohne dass
                    # sich eine Ordnerzeit aendert (zurueckgesetzte
                    # Zeitstempel, totes Symlink), merkt es der Neuscan
                    # nicht -- hier faellt es garantiert auf.
                    _luecke(result, f"{mod_name}/{rel.as_posix()}", "source gone")
                    nachlesen.add(mod_name)
                    continue

                kandidaten += 1

                # Strip "root/" prefix (RootBuilder pattern)
                rel = strip_root(rel)

                # BA2-Packing: keep tool working data loose, skip only files
                # that the archive packer will actually consume. Der Packer
                # kennt nur .mods/ -- Frameworks bleiben lose.
                if not ist_fw and self._needs_ba2_packing and goes_into_archive(
                    rel,
                    src_file.suffix,
                    loose_paths=self._ba2_loose_paths,
                    data_path=self._data_path,
                ):
                    continue

                # Direct-install mods skip data_path (frameworks go into game root)
                is_direct = ist_fw or self.is_direct_install(mod_name)

                # Zielverteilung: Ordner, die nur die Mod-Art benennen,
                # fallen weg; danach entscheidet die Struktur des Mods.
                # Bringt er selbst einen Ankerordner mit, bleibt sein Pfad
                # unangetastet -- sonst greifen die Regeln des Plugins.
                if not is_direct and (self._deploy_strip or self._deploy_routes):
                    rel = strip_deploy_prefixes(rel, self._deploy_strip)
                    if not has_deploy_anchor(rel, self._deploy_anchors):
                        rel = route_deploy_path(
                            rel, self._deploy_routes, self._mount_point_of(src_file),
                        )

                # Data-Praefix voranstellen (z.B. "Data" bei Bethesda),
                # dazu die Ordner-Umleitungen. Muss NACH der Zielverteilung
                # stehen: die arbeitet auf dem Pfad ohne Praefix.
                rel = apply_data_path(
                    rel,
                    mod_name,
                    data_path=self._data_path,
                    is_direct=is_direct,
                    nest_under_mod_name=self._nest_under_mod_name,
                    multi_folder_routes=self._multi_folder_routes,
                )

                # Determine deploy base: custom separator path or global game path
                mod_separator = mod_to_separator.get(mod_name, "")
                sep_path = self._separator_deploy_paths.get(mod_separator, "")
                deploy_base = Path(sep_path) if sep_path else self._game_path

                # Schreibweise an das angleichen, was im Ziel schon liegt.
                # Muss vor der Nummerierung stehen -- der Overlay-Weg macht
                # es genauso, sonst entstehen "001_x.pak" und "001_X.pak".
                index = namen.get(deploy_base)
                if index is None:
                    index = CaseIndex(deploy_base)
                    namen[deploy_base] = index
                angeglichen = index.resolve(rel)
                if is_direct and angeglichen.name != rel.name:
                    # Frameworks duerfen echte Spieldateien ueberschreiben.
                    # Wuerde das Angleichen eine treffen, die sonst
                    # unberuehrt bliebe, gilt der Dateiname aus dem Archiv:
                    # ein "version.dll", das auf ein vorhandenes
                    # "Version.dll" gezogen wird, kostet beim Zurueck-
                    # schreiben die Originaldatei des Spiels.
                    #
                    # Nur der Name, nicht der Ordner -- sonst zerreisst es
                    # das Framework auf "RED4ext/" und "red4ext/", genau den
                    # Zustand, den das Angleichen beseitigen soll.
                    ziel = deploy_base / angeglichen
                    if (ziel.is_file() and not ziel.is_symlink()
                            and str(ziel) not in written_targets):
                        angeglichen = angeglichen.parent / rel.name
                rel = angeglichen

                rel_ohne_zaehler = ""
                nummerieren = (
                    (self._pak_load_order_prefix or self._pak_load_order_dirs)
                    and not ist_fw
                    and not self.keeps_file_names(mod_name)
                )
                if nummerieren:
                    if pak_order_allows(rel, self._pak_load_order_dirs):
                        vorher = rel
                        rel = pak_load_order_name(
                            rel,
                            load_order_index(
                                load_index, len(enabled_mods),
                                self._pak_load_order_first_wins,
                            ),
                            self._pak_load_order_extensions,
                            zaehler_breite,
                        )
                        # Nur merken, wenn wirklich umbenannt wurde. Am
                        # Namen liesse es sich nicht sicher ablesen: eine
                        # fremde Datei kann selbst "00_" heissen.
                        if rel != vorher:
                            rel_ohne_zaehler = str(vorher)

                target = deploy_base / rel

                # Safety: never overwrite a real (non-symlink) game file.
                # Ausnahmen: Frameworks duerfen das, und was dieser Lauf
                # selbst geschrieben hat, ist keine Spieldatei -- dort
                # kommt gerade eine hoeher stehende Mod ueber eine
                # niedrigere.
                if target.exists() and not target.is_symlink():
                    already_ours = str(target) in written_targets
                    if not is_direct and not already_ours:
                        result.skipped_real_files.append(str(rel))
                        continue

                # Create parent directories if needed
                parent = target.parent
                if not parent.exists():
                    try:
                        parent.mkdir(parents=True, exist_ok=True)
                        # Track created directories (relative to deploy_base)
                        try:
                            rel_parent = parent.relative_to(deploy_base)
                            # Track each level of newly created dirs
                            # Use deploy_base:rel_dir format for custom paths
                            parts = rel_parent.parts
                            for i in range(len(parts)):
                                d = deploy_base / Path(*parts[: i + 1])
                                dir_key = str(d.relative_to(deploy_base))
                                if sep_path:
                                    dir_key = f"{deploy_base}:{dir_key}"
                                if dir_key not in created_dirs:
                                    created_dirs.add(dir_key)
                        except ValueError:
                            pass
                    except OSError as exc:
                        result.errors.append(
                            f"mkdir {parent}: {exc}"
                        )
                        continue

                # Remove existing symlink (lower priority mod) -- oder die
                # Kopie, die dieser Lauf fuer ein schwaecheres Framework
                # geschrieben hat; sonst scheitert der Link der Mod daran
                if target.is_symlink() or (
                        target.is_file() and str(target) in written_targets):
                    try:
                        target.unlink()
                    except OSError as exc:
                        result.errors.append(
                            f"unlink {target}: {exc}"
                        )
                        continue

                # Decide: copy or symlink?
                # 1) Frameworks (direct-install) → always copy
                # 2) Files under GameCopyDeployPaths → copy (shim_copy)
                # 3) Everything else → symlink
                needs_copy = is_direct
                if not needs_copy and self._copy_deploy_paths:
                    # Ohne Ruecksicht auf die Schreibweise: der Pfad ist an
                    # dieser Stelle schon angeglichen, und eine Datei unter
                    # "RED4ext/plugins" muss genauso kopiert werden wie unter
                    # "red4ext/plugins" -- als Symlink kommt die DLL unter
                    # Proton nicht als gueltige DLL an.
                    rel_posix = str(rel).replace("\\", "/").lower()
                    for cp in self._copy_deploy_paths:
                        cp = cp.lower()
                        if rel_posix.startswith(cp + "/") or rel_posix == cp:
                            needs_copy = True
                            break

                if needs_copy:
                    deploy_type = "copy" if is_direct else "shim_copy"

                    # Frameworks aus der Ablage: eine echte Datei darunter
                    # (Spieldatei, alte Kopie) wird beiseitegelegt und kommt
                    # beim Aufräumen zurück (originals.py)
                    beiseite = False
                    if (ist_fw and target.is_file() and not target.is_symlink()
                            and str(target) not in written_targets):
                        try:
                            sicherung = originals.set_aside(target, journal)
                        except OSError as exc:
                            result.errors.append(f"backup {rel}: {exc}")
                            continue
                        originale[str(target)] = sicherung.name
                        beiseite = True

                    # Framework reverse-sync (alte .mods-Frameworks): wenn die
                    # Datei im Game-Verzeichnis neuer ist als in .mods/, wurde
                    # sie extern aktualisiert → .mods/ nachziehen. Stammt sie
                    # aus diesem Lauf, ist sie die Kopie einer schwaecheren
                    # Mod -- dann waere der Abgleich falsch herum.
                    if (
                        is_direct
                        and not ist_fw
                        and target.is_file()
                        and not target.is_symlink()
                        and str(target) not in written_targets
                    ):
                        try:
                            src_mtime = src_file.stat().st_mtime
                            tgt_mtime = target.stat().st_mtime
                            if tgt_mtime > src_mtime + 1:  # +1s Toleranz
                                print(
                                    f"[DEPLOY] REVERSE-SYNC: {rel} — "
                                    f"Game-Version ist neuer, aktualisiere .mods/",
                                    flush=True,
                                )
                                shutil.copy2(target, src_file)
                                # Bereits aktuell im Game-Dir → kein erneutes Kopieren nötig
                                entry_data = {
                                    "link": str(rel),
                                    "target": str(src_file),
                                    "mod": mod_name,
                                    "type": deploy_type,
                                }
                                if rel_ohne_zaehler:
                                    entry_data["unnumbered"] = rel_ohne_zaehler
                                if sep_path:
                                    entry_data["deploy_base"] = sep_path
                                symlinks.append(entry_data)
                                written_targets.add(str(target))
                                result.files_copied += 1
                                continue
                        except OSError:
                            pass

                    print(f"[DEPLOY] COPY ({deploy_type}): {rel} -> {target}", flush=True)
                    try:
                        if ist_fw or str(target) in originale:
                            # Auf den Merkzettel, bevor sie liegt -- nach einem
                            # Abbruch ohne Manifest fände sie sonst niemand
                            # (auch eine Mod-Kopie über einem Original)
                            originals.note_copy(target, src_file, journal)
                        shutil.copy2(src_file, target)
                        result.files_copied += 1
                        entry_data = {
                            "link": str(rel),
                            "target": str(src_file),
                            "mod": mod_name,
                            "type": deploy_type,
                        }
                        if rel_ohne_zaehler:
                            entry_data["unnumbered"] = rel_ohne_zaehler
                        if sep_path:
                            entry_data["deploy_base"] = sep_path
                        symlinks.append(entry_data)
                        written_targets.add(str(target))
                    except OSError as exc:
                        result.errors.append(
                            f"copy {rel}: {exc}"
                        )
                        if beiseite:
                            originals.put_back(target)
                            originale.pop(str(target), None)
                        elif ist_fw or str(target) in written_targets:
                            # Halb geschrieben (Platte voll …) -- darunter lag
                            # keine echte Datei (die ist beiseite) oder nur
                            # eine Kopie aus diesem Lauf; sonst holte das
                            # Aufräumen das Stück per Reverse-Sync in eine Quelle
                            try:
                                target.unlink(missing_ok=True)
                            except OSError:
                                pass
                else:
                    try:
                        target.symlink_to(src_file)
                        result.links_created += 1
                        entry_data = {
                            "link": str(rel),
                            "target": str(src_file),
                            "mod": mod_name,
                            "type": "symlink",
                        }
                        if rel_ohne_zaehler:
                            entry_data["unnumbered"] = rel_ohne_zaehler
                        if sep_path:
                            entry_data["deploy_base"] = sep_path
                        symlinks.append(entry_data)
                        written_targets.add(str(target))
                    except OSError as exc:
                        result.errors.append(
                            f"symlink {rel} -> {src_file}: {exc}"
                        )

            # Die Mod hatte Dateien anzubieten, im Spiel kam nichts an.
            # Genau dieser Fall blieb frueher voellig unbemerkt.
            beigetragen = (
                result.links_created - vorher_links
                + result.files_copied - vorher_kopien
            )
            if kandidaten and not beigetragen:
                _luecke(result, mod_name, "nothing deployed")
        # Der neu eingelesene Stand geht einmal auf die Platte, nicht
        # pro Mod -- die Cache-Datei ist bei vielen Mods gross.
        for name in nachlesen:
            self._mod_index.invalidate(name, save=False)
        if self._mod_index is not None:
            self._mod_index.flush()

        for eintrag in symlinks:
            basis = Path(eintrag["deploy_base"]) if eintrag.get("deploy_base") else self._game_path
            original = originale.get(str(basis / eintrag.get("link", "")))
            if original:
                eintrag["original"] = original
        symlinks = _drop_duplicate_links(symlinks)
        symlinks = self._drop_superseded_numbered(symlinks, result)
        symlinks.extend(self._write_archive_load_order(symlinks, result))

        # Save manifest
        manifest = {
            "deployed_at": datetime.now(timezone.utc).isoformat(),
            "game_path": str(self._game_path),
            "instance_path": str(self._instance_path),
            "symlinks": symlinks,
            "created_dirs": sorted(created_dirs, reverse=True),
            "ba2_archives": [],
            "ini_backup": None,
        }
        try:
            self._manifest_path.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            result.errors.append(f"write manifest: {exc}")

        result.dirs_created = len(created_dirs)

        # Neu eingelesene Dateilisten gehoeren ins Log.
        if self._mod_index is not None:
            self._mod_index.flush()
        if result.stale_index_mods:
            print(
                f"[DEPLOY] stale file list, re-read: "
                f"{', '.join(result.stale_index_mods[:10])}",
                flush=True,
            )

        # Gemeldet, aber kein Abbruch: eine fehlende Textur darf den
        # Spielstart nicht verhindern.
        for eintrag in result.changed_sources[:20]:
            print(f"[DEPLOY]   path gone: {eintrag}", flush=True)

        print(
            f"[DEPLOY] Result: {result.links_created} symlinks, "
            f"{result.files_copied} copies, "
            f"{len(result.missing_sources)} missing, "
            f"{len(result.errors)} errors",
            flush=True,
        )

        if result.errors:
            result.success = False

        return result
