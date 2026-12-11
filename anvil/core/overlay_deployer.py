"""Deploy per Overlay statt per Symlink.

Der Spielordner wird nicht beschrieben.  Er liegt als unterste, nur
lesbare Schicht in einem Kernel-Overlay; darueber die Mods, darueber
die Schreibschicht (.overwrite).  ``deploy()`` baut die Schicht,
``finish_deploy()`` haengt sie direkt am Spielordner ein -- erst wenn
alles (Archive, Shims) darin liegt.  Root-Rechte braucht nur der Mount
selbst, vermittelt ueber pkexec (siehe overlay_mount).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from anvil.core.case_paths import CaseIndex
from anvil.core.mod_deployer import DeployResult
from anvil.core.overlay_mount import (
    MountEntry,
    is_mounted,
    mount,
    mount_requirements,
    purge_mounts,
    read_mount_conf,
    write_mount_conf,
)
from anvil.core.overlay_staging import OverlayStage, StageResult
from anvil.core.translator import tr

# Dateisysteme, die overlayfs nicht als Schreibschicht akzeptiert
# (fehlende trusted.*-xattrs oder d_type, oder selbst ein Overlay).
_UNSUPPORTED_UPPER = {
    "tmpfs", "overlay", "ramfs", "vfat", "msdos", "exfat", "ntfs", "ntfs3",
    "fuseblk", "fuse", "nfs", "nfs4", "cifs", "smb3", "9p", "squashfs",
    "iso9660", "ecryptfs", "virtiofs",
}


def filesystem_of(path: Path) -> str:
    """Dateisystemtyp des naechstgelegenen vorhandenen Elternverzeichnisses."""
    target = path
    while not target.exists() and target != target.parent:
        target = target.parent
    try:
        with open("/proc/mounts", encoding="utf-8") as stream:
            mounts = [line.split() for line in stream if line.strip()]
    except OSError:
        return ""
    resolved = str(target.resolve())
    best = ""
    best_len = -1
    for parts in mounts:
        if len(parts) < 3:
            continue
        point, fstype = parts[1], parts[2]
        point = point.replace("\\040", " ")
        if (resolved == point or resolved.startswith(point.rstrip("/") + "/")) \
                and len(point) > best_len:
            best, best_len = fstype, len(point)
    return best


def force_rmtree(path: Path) -> None:
    """Loescht einen Baum auch dann, wenn overlayfs ihn zugenagelt hat.

    Das Arbeitsverzeichnis bekommt vom Kernel ein Unterverzeichnis mit den
    Rechten 000.  Ohne vorheriges Aufsperren scheitert jedes normale Loeschen.
    """
    if not path.exists():
        return

    for root, dirs, _files in os.walk(path, topdown=True):
        for name in dirs:
            try:
                os.chmod(os.path.join(root, name), 0o700)
            except OSError:
                pass

    shutil.rmtree(path)


# Gescheitertes Abhängen je mount.conf: Zeitpunkt und Meldungen.  Beim
# Umschalten oder Instanzwechsel rufen mehrere Stellen kurz nacheinander
# purge() -- nach einem "Abbrechen" soll nicht viermal das Passwort kommen.
_ABHÄNGEN_GESCHEITERT: dict[Path, tuple[float, list[str]]] = {}
_NICHT_NOCHMAL_SEKUNDEN = 30.0


def _ist_arbeitsordner(work: Path) -> bool:
    """Dieselbe Regel wie im Helfer: …/.anvil-work-*/m<N> oder …/.overlay/work/m<N>."""
    if not work.is_absolute() or not re.fullmatch(r"m[0-9]+", work.name):
        return False
    eltern = work.parent
    return eltern.name.startswith(".anvil-work-") or (
        eltern.name == "work" and eltern.parent.name == ".overlay")


def _räume_work(work: Path) -> bool:
    """Leert und entfernt einen Arbeitsordner, soweit das ohne root geht.

    Nach dem Abhängen liegt darin ein Ordner des Kernels mit den Rechten
    000 -- er gehört dem Nutzer (seit Helfer 3), nur ältere Fassungen
    hinterließen ihn root-eigen.  Alles, was nicht wie ein Arbeitsordner
    heißt, bleibt unangetastet.
    """
    if not _ist_arbeitsordner(work):
        return False
    if not work.exists() and not work.is_symlink():
        return True
    if work.is_symlink() or not work.is_dir():
        return False
    try:
        for kind in work.iterdir():
            if kind.is_dir() and not kind.is_symlink():
                try:
                    kind.rmdir()
                except OSError:
                    kind.chmod(0o700)   # der Ordner des Kernels hat 000
                    force_rmtree(kind)
            else:
                kind.unlink()
        work.rmdir()
    except OSError:
        return False
    return True


def _verschachtelt(ziele: list[Path]) -> tuple[Path, Path] | None:
    """Zwei Ziele gleich oder eines im anderen?  Dann verdeckt eine Schicht
    die andere, und abhängen ließe sich nur noch die obere."""
    for i, a in enumerate(ziele):
        for b in ziele[i + 1:]:
            if a == b or a in b.parents or b in a.parents:
                return a, b
    return None


def environment_problems(
    upper_dir: Path | None = None,
    game_path: Path | None = None,
) -> list[str]:
    """Was dem Overlay auf diesem System im Weg steht.

    Leere Liste heisst: es kann losgehen.  Wird auch von den Einstellungen
    benutzt, bevor eine Instanz ueberhaupt umgestellt wird.
    """
    problems: list[str] = mount_requirements()

    if upper_dir is not None:
        fstype = filesystem_of(upper_dir)
        if fstype in _UNSUPPORTED_UPPER:
            problems.append(tr("overlay.bad_filesystem", fs=fstype))

    if game_path is not None and not game_path.is_dir():
        problems.append(tr("overlay.no_game_path", path=str(game_path)))

    return problems


def _gerät(path: Path) -> int | None:
    target = path
    while not target.exists() and target != target.parent:
        target = target.parent
    try:
        return target.stat().st_dev
    except OSError:
        return None


def environment_warnings(mods_path: Path | None, instance_path: Path | None) -> list[str]:
    """Was den Overlay-Weg nicht sperrt, aber teuer macht.

    Die Schicht besteht aus Hardlinks in den Mod-Ordner. Liegen die Mods
    auf einem anderen Laufwerk als die Instanz, geht das nicht -- dann
    wird bei jedem Spielstart jede aktive Mod-Datei kopiert.
    """
    if mods_path is None or instance_path is None:
        return []
    mods, inst = _gerät(mods_path), _gerät(instance_path)
    if mods is None or inst is None or mods == inst:
        return []
    return [tr("overlay.mods_other_drive")]


class OverlayDeployer:
    """Bereitet einen Overlay-Deploy vor.

    Bedient dieselbe Schnittstelle wie der Symlink-Deployer, damit die
    Oberflaeche nicht unterscheiden muss.
    """

    MANIFEST_NAME = ".overlay_manifest.json"
    STAGE_DIR = ".overlay"

    def __init__(
        self,
        instance_path: Path,
        game_path: Path,
        direct_install_patterns: list[str] | None = None,
        profile_name: str = "Default",
        data_path: str = "",
        nest_under_mod_name: bool = False,
        lml_path: str = "",
        multi_folder_routes: dict[str, str] | None = None,
        redmod_path: str = "",
        needs_ba2_packing: bool = False,
        ba2_loose_paths: list[str] | None = None,
        separator_deploy_paths: dict[str, str] | None = None,
        mods_path: Path | None = None,
        profiles_path: Path | None = None,
        overwrite_path: Path | None = None,
        copy_deploy_paths: list[str] | None = None,
        keep_file_name_mods: set[str] | None = None,
        pak_load_order_prefix: bool = False,
        pak_load_order_dirs: list[str] | None = None,
        pak_load_order_extensions: list[str] | None = None,
        pak_load_order_first_wins: bool = False,
        archive_load_order_file: str = "",
        deploy_strip_prefixes: list[str] | None = None,
        deploy_anchors: list[str] | None = None,
        deploy_routes: list[dict] | None = None,
        stage_exclude_paths: list[str] | None = None,
        mod_index=None,
    ) -> None:
        self._instance_path = instance_path
        self._game_path = game_path
        self._profile_name = profile_name
        self._mods_path = mods_path if mods_path is not None else instance_path / ".mods"
        self._profiles_dir = (
            profiles_path if profiles_path is not None else instance_path / ".profiles"
        )
        self._overwrite = (
            overwrite_path if overwrite_path is not None else instance_path / ".overwrite"
        )
        self._base = instance_path / self.STAGE_DIR
        self._manifest_path = instance_path / self.MANIFEST_NAME
        self._separator_deploy_paths = separator_deploy_paths or {}
        self._skipped_mods: set[str] = set()
        self._layers: dict[str, Path] = {"": self._base / "stage" / "main"}

        self._stage = OverlayStage(
            self._mods_path,
            self._profiles_dir,
            profile_name,
            game_path=self._game_path,
            data_path=data_path,
            nest_under_mod_name=nest_under_mod_name,
            multi_folder_routes=multi_folder_routes,
            direct_patterns=direct_install_patterns,
            lml_path=lml_path,
            redmod_path=redmod_path,
            separator_deploy_paths=separator_deploy_paths,
            needs_ba2_packing=needs_ba2_packing,
            ba2_loose_paths=ba2_loose_paths,
            keep_file_name_mods=keep_file_name_mods,
            pak_load_order_prefix=pak_load_order_prefix,
            pak_load_order_dirs=pak_load_order_dirs,
            pak_load_order_extensions=pak_load_order_extensions,
            pak_load_order_first_wins=pak_load_order_first_wins,
            deploy_strip_prefixes=deploy_strip_prefixes,
            deploy_anchors=deploy_anchors,
            deploy_routes=deploy_routes,
            stage_exclude_paths=stage_exclude_paths,
        )
        # Diese Dateien muessen echte Kopien im Spielordner sein --
        # unter Proton kommt ein Verweis nicht als gueltige DLL an.
        self._copy_deploy_paths = [
            p.replace("\\", "/") for p in (copy_deploy_paths or [])
        ]
        self._archive_load_order_file = archive_load_order_file
        self._mod_index = mod_index

    # ── Pfade ──────────────────────────────────────────────────────────

    @property
    def stage_dir(self) -> Path:
        """Die Schicht fuer den Spielordner."""
        return self._base / "stage" / "main"

    @property
    def stage_root(self) -> Path:
        return self._base / "stage"

    def stage_dirs(self) -> dict[str, Path]:
        """Zielbasis -> Schicht. Leerer Schluessel ist der Spielordner."""
        return dict(self._layers)

    @property
    def work_dir(self) -> Path:
        return self._base / "work"

    @property
    def upper_dir(self) -> Path:
        return self._overwrite

    @property
    def manifest_path(self) -> Path:
        return self._manifest_path

    @property
    def mount_conf_path(self) -> Path:
        """Mount-Angaben für den Helfer, bewusst ohne JSON."""
        return self._base / "mount.conf"

    # ── Schnittstelle ──────────────────────────────────────────────────

    def set_separator_deploy_paths(self, paths: dict[str, str]) -> None:
        """Eigene Zielpfade je Trenner -- auch im Staging nachziehen.

        Die Oberflaeche setzt die Pfade erst nach dem Konstruktor. Ohne das
        Nachziehen baut das Staging seine Schichten ohne sie.
        """
        self._separator_deploy_paths = dict(paths or {})
        self._stage.set_separator_deploy_paths(self._separator_deploy_paths)

    def set_keep_file_name_mods(self, names) -> None:
        """Wie die Trennerpfade: kommt erst nach dem Konstruktor."""
        self._stage.set_keep_file_name_mods(names)

    def set_skipped_mods(self, names) -> None:
        self._skipped_mods = {str(n).lower() for n in names}
        self._stage._skipped = self._skipped_mods

    def set_frameworks(self, eintraege) -> None:
        self._stage.set_frameworks(eintraege)

    def set_ba2_packing_enabled(self, enabled: bool) -> None:
        self._stage.set_ba2_packing_enabled(enabled)

    def is_direct_install(self, mod_name: str) -> bool:
        return self._stage.is_direct_install(mod_name)

    def is_deployed(self) -> bool:
        return self._manifest_path.is_file()

    def check_requirements(self) -> list[str]:
        """Was dem Overlay auf diesem System im Weg steht."""
        return environment_problems(self.upper_dir, self._game_path)

    def lowerdirs(self, deploy_base: str = "") -> list[Path]:
        """Untere Schichten fuer eine Zielbasis, hoechste Prioritaet zuerst."""
        schicht = self._layers.get(deploy_base, self.stage_dir)
        ziel = Path(deploy_base) if deploy_base else self._game_path
        return [schicht, ziel]

    def mounts(self) -> list[tuple[Path, list[Path]]]:
        """Was eingehängt werden muss: Ziel und seine unteren Schichten."""
        eintraege = []
        for basis in self._layers:
            ziel = Path(basis) if basis else self._game_path
            eintraege.append((ziel, self.lowerdirs(basis)))
        return eintraege

    def deploy(self) -> DeployResult:
        """Baut die Schicht und schreibt die Mount-Angaben -- ohne Einhängen.

        Eingehängt wird erst in ``finish_deploy()``, wenn auch Archive und
        Shims in der Schicht liegen: Änderungen an einer eingehängten
        unteren Schicht sieht der Kernel nicht zuverlässig.
        """
        result = DeployResult()

        problems = self.check_requirements()
        if problems:
            result.success = False
            result.errors.extend(problems)
            return result

        self._migrate_from_symlinks(result)

        if self.is_deployed() or self.mount_conf_path.is_file():
            purged = self.purge()
            if not purged.success:
                result.success = False
                result.errors.extend(purged.errors)
                return result

        for directory in (self.stage_root, self.upper_dir):
            try:
                directory.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                result.success = False
                result.errors.append(f"{directory}: {exc}")
                return result

        staged = self._stage.build(self.stage_root)
        self._layers = staged.layers or {"": self.stage_dir}
        result.errors.extend(staged.errors)
        if not staged.success:
            result.success = False
            return result

        if staged.mods_staged:
            self._schreibe_archiv_ladeliste(staged, result)
        else:
            # Eingehängt wird nur, falls noch etwas in die Schicht kommt
            # (Proton-Shims) -- sonst startet das Spiel pur, siehe finish_deploy.
            print("[OVERLAY] no active mods", flush=True)
        for hinweis in environment_warnings(self._mods_path, self._instance_path):
            print(f"[OVERLAY] {hinweis}", flush=True)
        result.links_created = staged.files_linked
        result.files_copied = staged.files_copied

        try:
            entries = self._mount_entries()
        except OSError as exc:
            result.success = False
            result.errors.append(str(exc))
            return result
        doppelt = _verschachtelt([e.target for e in entries])
        if doppelt:
            result.success = False
            result.errors.append(tr("overlay.nested_targets",
                                    a=str(doppelt[0]), b=str(doppelt[1])))
            return result
        if any(not e.target.is_dir() for e in entries):
            result.success = False
            result.errors.extend(
                tr("overlay.target_missing", path=str(e.target))
                for e in entries if not e.target.is_dir()
            )
            return result

        manifest = {
            "deployed_at": datetime.now(timezone.utc).isoformat(),
            "game_path": str(self._game_path),
            "instance_path": str(self._instance_path),
            "profile": self._profile_name,
            "mounts": [
                {"target": str(e.target), "lowerdirs": [str(p) for p in e.lowers],
                 "upperdir": str(e.upper), "workdir": str(e.work)}
                for e in entries
            ],
            "upperdir": str(self.upper_dir),
            "mods_staged": staged.mods_staged,
            "files": staged.files_linked + staged.files_copied,
        }
        try:
            for entry in entries:
                entry.upper.mkdir(parents=True, exist_ok=True)
                # Reste eines Absturzes -- der Kernel will ihn leer
                _räume_work(entry.work)
                entry.work.mkdir(parents=True, exist_ok=True)
            self._manifest_path.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            write_mount_conf(self.mount_conf_path, entries)
        except OSError as exc:
            result.success = False
            result.errors.append(tr("overlay.write_failed", detail=str(exc)))
            return result

        return result

    def finish_deploy(self) -> tuple[bool, str]:
        """Hängt die fertige Schicht ein.  (True, "") auch ohne Schicht."""
        if not self.mount_conf_path.is_file():
            return True, ""
        if not self._schicht_hat_inhalt():
            # Wie beim Symlink-Weg: ohne aktive Mods startet das Spiel pur.
            weg = self.purge()
            return weg.success, "\n".join(weg.errors)
        ok, protokoll = mount(self._instance_path, self.mount_conf_path)
        if ok:
            return True, ""
        if protokoll:
            return False, tr("overlay.mount_failed", detail=protokoll)
        # Passwort-Dialog abgebrochen: ohne Mods soll das Spiel nicht starten
        return False, tr("overlay.mount_aborted")

    def _schicht_hat_inhalt(self) -> bool:
        for schicht in self._layers.values():
            if schicht.is_dir() and next(
                    (p for p in schicht.rglob("*") if not p.is_dir()), None):
                return True
        return False

    def _schreibe_archiv_ladeliste(
        self, staged: StageResult, result: DeployResult
    ) -> None:
        """Schreibt die Ladeliste der Archive in die Schicht.

        Entspricht _write_archive_load_order im Symlink-Weg: verwaltete
        Archive in Prioritaetsreihenfolge, fremde aus dem Spielordner vorn.
        Eine fremde Liste im Spielordner bleibt unangetastet -- sie liegt
        im Lower und wird waehrend des Mounts nur ueberdeckt.
        """
        if not self._archive_load_order_file:
            return
        hauptschicht = staged.layers.get("")
        if hauptschicht is None:
            return
        # Die Schreibweise des Archivordners richtet sich nach dem Spiel und
        # danach nach der Schicht -- sonst legt die Liste selbst den
        # gespaltenen Ordner an, den das Angleichen verhindern soll.
        rel_datei = CaseIndex(self._game_path, hauptschicht).resolve(
            self._archive_load_order_file
        )
        ordner_rel = str(rel_datei.parent).replace("\\", "/").strip("/").lower()

        # placed liegt in Bau-Reihenfolge vor: niedrigste Prioritaet zuerst.
        verwaltet: list[str] = []
        for basis, ziel in staged.placed:
            if basis:
                continue
            if ziel.suffix.lower() != ".archive":
                continue
            if str(ziel.parent).replace("\\", "/").strip("/").lower() != ordner_rel:
                continue
            verwaltet.append(ziel.name)

        # Doppelte Namen: der spaetere Eintrag stammt von der hoeheren Mod.
        gesehen: set[str] = set()
        eindeutig: list[str] = []
        for name in reversed(verwaltet):
            if name.lower() in gesehen:
                continue
            gesehen.add(name.lower())
            eindeutig.append(name)
        eindeutig.reverse()

        ordner_spiel = self._game_path / rel_datei.parent
        try:
            fremd = sorted(
                (p.name for p in ordner_spiel.iterdir()
                 if p.is_file() and not p.is_symlink()
                 and p.suffix.lower() == ".archive"
                 and p.name.lower() not in gesehen),
                key=str.lower,
            )
        except OSError:
            fremd = []

        zeilen = fremd + eindeutig
        if not zeilen:
            return
        ziel = hauptschicht / rel_datei
        try:
            ziel.parent.mkdir(parents=True, exist_ok=True)
            # Liefert eine Mod selbst diese Datei, ist sie hier ein Hardlink
            # auf das Original -- erst lösen, sonst schriebe Anvil in die Mod.
            if ziel.exists() or ziel.is_symlink():
                ziel.unlink()
            ziel.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
            staged.files_copied += 1
        except OSError as exc:
            result.errors.append(
                tr("overlay.write_failed", detail=f"{rel_datei}: {exc}"))

    def _mount_entries(self) -> list[MountEntry]:
        """Ziel, untere Schichten, Schreibschicht und Arbeitsordner je Mount.

        Nur der Hauptmount schreibt nach .overwrite. Weitere Schreibschichten
        dürfen nicht darin liegen, sonst taucht der Ordner im Spiel auf.
        Der Arbeitsordner liegt neben seiner Schreibschicht -- der Kernel
        verlangt beide im selben Dateisystem, auch wenn .overwrite
        umgezogen ist.
        """
        entries = []
        for index, (ziel, unten) in enumerate(self.mounts()):
            upper = self.upper_dir if index == 0 else self._base / f"upper-{index}"
            upper = upper.resolve()
            work = upper.parent / f".anvil-work-{upper.name}" / f"m{index}"
            entries.append(MountEntry(
                ziel.resolve(), [p.resolve() for p in unten], upper, work))
        return entries

    def _known_entries(self) -> list[MountEntry]:
        """Was zuletzt eingehängt wurde: aus mount.conf, sonst aus dem Manifest.

        Ohne mount.conf (ältere Fassungen löschten sie auch bei einem
        fehlgeschlagenen Abhängen) reichen Ziel und Arbeitsordner zum Abhängen.
        """
        if self.mount_conf_path.is_file():
            entries = read_mount_conf(self.mount_conf_path)
            if entries:
                return entries
        entries = []
        for index, eintrag in enumerate(self._read_manifest().get("mounts", [])):
            if not isinstance(eintrag, dict) or not eintrag.get("target"):
                continue
            # Ältere Manifeste kennen nur das Ziel
            upper = Path(eintrag.get("upperdir") or self.upper_dir)
            work = Path(eintrag.get("workdir") or self.work_dir / f"m{index}")
            entries.append(MountEntry(Path(eintrag["target"]), [], upper, work))
        entries = [e for e in entries if _ist_arbeitsordner(e.work)]
        if not entries:
            # Weder mount.conf noch Manifest: wenigstens den Spielordner prüfen
            upper = self.upper_dir.resolve()
            entries = [MountEntry(self._game_path.resolve(), [], upper,
                                  upper.parent / f".anvil-work-{upper.name}" / "m0")]
        return entries

    def _migrate_from_symlinks(self, result: DeployResult) -> None:
        """Raeumt einen alten Symlink-Deploy weg, bevor der Overlay uebernimmt.

        Laeuft nur, wenn wirklich noch ein Symlink-Manifest liegt -- sonst
        wuerde bei jedem Start der ganze Spielordner abgelaufen.
        """
        from anvil.core.mod_deployer import ModDeployer

        from anvil.core._mod_deployer import originals
        altes_manifest = self._instance_path / ModDeployer.MANIFEST_NAME
        if not (altes_manifest.is_file()
                or (self._instance_path / originals.JOURNAL_NAME).is_file()):
            return

        alt = ModDeployer(
            self._instance_path,
            self._game_path,
            mods_path=self._mods_path,
            profiles_path=self._profiles_dir,
        )
        alt.purge()
        uebrig = alt.remove_orphaned_links()
        if uebrig:
            print(f"[OVERLAY] {uebrig} Symlink(s) aus dem alten Deploy entfernt", flush=True)

    def purge(self) -> DeployResult:
        """Haengt das Overlay ab und raeumt die Mod-Schicht weg.

        Scheitert das Abhängen (oder wird die Passwort-Abfrage abgebrochen),
        bleibt alles liegen: Die Schicht ist dann noch eingehängt, und ohne
        mount.conf könnte Anvil sie nie wieder abnehmen.
        """
        result = DeployResult()
        entries = self._known_entries()
        # None = unbekannt -- dann wie eingehängt behandeln
        if any(is_mounted(e.target) is not False for e in entries):
            schlüssel = self.mount_conf_path
            zuletzt = _ABHÄNGEN_GESCHEITERT.get(schlüssel)
            if zuletzt and time.monotonic() - zuletzt[0] < _NICHT_NOCHMAL_SEKUNDEN:
                result.success = False
                result.overlay_still_mounted = True
                result.errors.extend(zuletzt[1])
                return result
            ok, protokoll = self._helfer_purge(entries)
            noch = [e for e in entries if is_mounted(e.target) is not False]
            if not ok or noch:
                result.success = False
                result.overlay_still_mounted = True
                if protokoll:
                    result.errors.append(tr("overlay.unmount_failed", detail=protokoll))
                elif not ok:
                    result.errors.append(tr("overlay.unmount_aborted"))
                else:
                    result.errors.append(tr(
                        "overlay.still_mounted", path=str(noch[0].target)))
                _ABHÄNGEN_GESCHEITERT[schlüssel] = (time.monotonic(), list(result.errors))
                return result
            _ABHÄNGEN_GESCHEITERT.pop(schlüssel, None)

        for entry in entries:
            if not _räume_work(entry.work):
                # Nur Reste älterer Fassungen gehören root -- dafür kein
                # Passwort, sie bleiben als leere Ordner liegen.
                print(f"[OVERLAY] work dir left: {entry.work}", flush=True)
            for ordner in (entry.work.parent, entry.work.parent.parent):
                if ordner.name in (".anvil-work-" + entry.upper.name, "work"):
                    try:
                        ordner.rmdir()
                    except OSError:
                        pass

        self.mount_conf_path.unlink(missing_ok=True)
        if self.stage_root.exists():
            try:
                force_rmtree(self.stage_root)
            except OSError as exc:
                result.success = False
                result.errors.append(tr("overlay.remove_failed", detail=str(exc)))

        try:
            force_rmtree(self.work_dir)
        except OSError:
            pass

        try:
            self._manifest_path.unlink(missing_ok=True)
        except OSError as exc:
            result.success = False
            result.errors.append(tr("overlay.remove_failed", detail=str(exc)))

        for ordner in sorted(self._base.glob(".anvil-work-*")) + [self._base]:
            try:
                ordner.rmdir()
            except OSError:
                pass
        return result

    def _helfer_purge(self, entries: list[MountEntry]) -> tuple[bool, str]:
        """Abhängen per Helfer."""
        try:
            # Auch ein altes oder fehlendes mount.conf in das Format bringen,
            # das der Helfer liest.
            write_mount_conf(self.mount_conf_path, entries)
        except OSError as exc:
            return False, str(exc)
        return purge_mounts(self._instance_path, self.mount_conf_path)

    def deployed_mod_count(self) -> int:
        return int(self._read_manifest().get("mods_staged", 0))

    def deployed_link_count(self) -> int:
        return int(self._read_manifest().get("files", 0))

    def _read_manifest(self) -> dict:
        if not self._manifest_path.is_file():
            return {}
        try:
            data = json.loads(self._manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}
