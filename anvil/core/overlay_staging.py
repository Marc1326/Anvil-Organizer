"""Baut die Mod-Schicht fuer den Overlay-Deploy.

Der Kernel nimmt keine dreihundert lowerdirs in einem Mount-Auftrag entgegen --
die Optionszeile passt nicht in eine Speicherseite.  Deshalb werden alle Mods
vorher per Hardlink zu **einer** Schicht zusammengefuehrt, von der niedrigsten
zur hoechsten Prioritaet.  Wer spaeter kommt, gewinnt; das ist dieselbe
Reihenfolge, die der Symlink-Deployer benutzt.

Hardlinks kosten keinen Platz und keine Zeit fuer Daten.  Liegt ein Mod auf
einem anderen Dateisystem als die Schicht, wird die Datei kopiert.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from anvil.core import framework_store
from anvil.core.case_paths import CaseIndex
from anvil.core.mod_deployer import (
    framework_key,
    has_deploy_anchor,
    matches_direct_install,
    load_order_index,
    pak_load_order_name,
    pak_order_allows,
    route_deploy_path,
    strip_deploy_prefixes,
    unreal_mount_point,
)
from anvil.core.deploy_rules import (
    SKIP_DIRS,
    apply_data_path,
    goes_into_archive,
    is_metadata_rel,
    strip_root,
    target_rel,
)
from anvil.core.mod_list_io import read_active_mods, read_profile_modlist
from anvil.core.translator import tr

__all__ = ["OverlayStage", "StageResult", "is_metadata_rel", "target_rel"]


@dataclass
class StageResult:
    success: bool = True
    mods_staged: int = 0
    files_linked: int = 0
    files_copied: int = 0
    errors: list[str] = field(default_factory=list)
    # Zielbasis -> Schicht.  Leerer Schluessel ist der Spielordner; andere
    # Schluessel sind eigene Zielpfade aus den Trenner-Einstellungen und
    # brauchen je einen eigenen Mount.
    layers: dict[str, Path] = field(default_factory=dict)
    # Abgelegte Dateien in Bau-Reihenfolge (Basis, Zielpfad) -- der
    # Deployer schreibt daraus die Ladeliste der Archive.
    placed: list[tuple[str, Path]] = field(default_factory=list)


def _place(src: Path, dest: Path, result: StageResult) -> str | None:
    """Legt *src* als Hardlink unter *dest* ab, hoehere Prioritaet gewinnt.

    Liefert ein Mod einen Pfad als Datei, den ein anderer als Ordner belegt,
    kann hier nichts abgelegt werden. Der Symlink-Weg meldet das als Fehler
    statt abzustuerzen -- hier genauso.

    Gibt "link" oder "copy" zurueck, None wenn nichts abgelegt wurde.
    """
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
    except (OSError, NotADirectoryError) as exc:
        result.errors.append(f"{dest}: {exc}")
        return None

    if dest.is_dir() and not dest.is_symlink():
        result.errors.append(tr("overlay.dir_in_the_way", path=str(dest)))
        return None

    if dest.exists() or dest.is_symlink():
        try:
            dest.unlink()
        except OSError as exc:
            result.errors.append(f"{dest}: {exc}")
            return None
    try:
        os.link(src, dest)
        result.files_linked += 1
        return "link"
    except OSError:
        # Anderes Dateisystem oder Hardlink-Grenze erreicht
        try:
            shutil.copy2(src, dest)
            result.files_copied += 1
            return "copy"
        except OSError as exc:
            result.errors.append(f"{src}: {exc}")
            return None


class OverlayStage:
    """Fuehrt die aktiven Mods zu einer Schicht zusammen."""

    def __init__(
        self,
        mods_path: Path,
        profiles_dir: Path,
        profile_name: str = "Default",
        *,
        game_path: Path | None = None,
        data_path: str = "",
        nest_under_mod_name: bool = False,
        multi_folder_routes: dict[str, str] | None = None,
        direct_patterns: list[str] | None = None,
        lml_path: str = "",
        redmod_path: str = "",
        separator_deploy_paths: dict[str, str] | None = None,
        needs_ba2_packing: bool = False,
        ba2_loose_paths: list[str] | None = None,
        skipped_mods: set[str] | None = None,
        keep_file_name_mods: set[str] | None = None,
        pak_load_order_prefix: bool = False,
        pak_load_order_dirs: list[str] | None = None,
        pak_load_order_extensions: list[str] | None = None,
        pak_load_order_first_wins: bool = False,
        deploy_strip_prefixes: list[str] | None = None,
        deploy_anchors: list[str] | None = None,
        deploy_routes: list[dict] | None = None,
        stage_exclude_paths: list[str] | None = None,
    ) -> None:
        self._mods_path = mods_path
        self._profiles_dir = profiles_dir
        self._profile_path = profiles_dir / profile_name
        self._game_path = game_path
        self._data_path = data_path
        self._nest = nest_under_mod_name
        self._routes = multi_folder_routes or {}
        self._direct = [p.lower() for p in (direct_patterns or [])]
        self._lml_path = lml_path
        self._redmod_path = redmod_path
        self._separator_deploy_paths = separator_deploy_paths or {}
        self._needs_ba2_packing = needs_ba2_packing
        self._ba2_loose_paths = ba2_loose_paths or []
        self._skipped = {s.lower() for s in (skipped_mods or set())}
        # Frameworks aus der eigenen Ablage: Schluessel -> Ordner, niedrigste zuerst
        self._framework_dirs: dict[str, Path] = {}
        self._keep_names = {s.lower() for s in (keep_file_name_mods or set())}
        self._pak_prefix = pak_load_order_prefix
        self._pak_dirs = pak_load_order_dirs or []
        self._pak_ext = (
            {str(e).lower() for e in pak_load_order_extensions}
            if pak_load_order_extensions else None
        )
        self._pak_first_wins = pak_load_order_first_wins
        self._deploy_strip = deploy_strip_prefixes or []
        self._deploy_anchors = deploy_anchors or []
        self._deploy_routes = deploy_routes or []
        # Pfade, die nie in der Schicht landen duerfen -- etwa spieleigene
        # Live-Dateien, die das Spiel selbst migriert und beschreibt.
        self._exclude = {
            p.replace("\\", "/").lower() for p in (stage_exclude_paths or [])
        }
        self._mount_cache: dict[str, str] = {}

    def set_separator_deploy_paths(self, paths: dict[str, str]) -> None:
        self._separator_deploy_paths = dict(paths or {})

    def set_ba2_packing_enabled(self, enabled: bool) -> None:
        self._needs_ba2_packing = bool(enabled)

    def set_keep_file_name_mods(self, names) -> None:
        self._keep_names = {str(n).lower() for n in names}

    def _mount_point_of(self, src: Path) -> str:
        """Mount-Point des zugehoerigen Containers, leer wenn keiner."""
        if not self._deploy_routes:
            return ""
        utoc = src if src.suffix.lower() == ".utoc" else src.with_suffix(".utoc")
        schluessel = str(utoc)
        if schluessel not in self._mount_cache:
            self._mount_cache[schluessel] = (
                unreal_mount_point(utoc) if utoc.is_file() else ""
            )
        return self._mount_cache[schluessel]

    def _packed_away(self, src: Path, rel: Path) -> bool:
        """True, wenn der Archiv-Packer die Datei uebernimmt.

        Solche Dateien duerfen nicht zusaetzlich lose in der Schicht liegen --
        sie wuerden das Archiv ueberdecken. Geprueft wird auf dem Pfad ohne
        Data-Praefix, genau wie im Symlink-Weg.
        """
        if not self._needs_ba2_packing:
            return False
        return goes_into_archive(
            rel, src.suffix,
            loose_paths=self._ba2_loose_paths,
            data_path=self._data_path,
        )

    def set_frameworks(self, eintraege) -> None:
        """Frameworks aus der Ablage (Name, Ordner), niedrigste Prioritaet zuerst."""
        self._framework_dirs = {
            framework_key(name): Path(ordner) for name, ordner in eintraege
        }

    def is_direct_install(self, mod_name: str) -> bool:
        # Wie im Symlink-Weg: "Hollow Bra ArchiveXL" ist kein ArchiveXL
        return matches_direct_install(mod_name.lower(), self._direct)

    def enabled_mods(self) -> list[str]:
        """Aktive Mods, hoechste Prioritaet zuerst.

        Frameworks kommen immer mit, auch wenn sie im Profil nicht angehakt
        sind -- sie liegen in der Spielwurzel und das Spiel startet sonst nicht.
        """
        order = read_profile_modlist(self._profile_path, self._profiles_dir)
        active = read_active_mods(self._profile_path)
        names: list[str] = []
        for name in order:
            if name.endswith("_separator"):
                continue
            if name in active or self.is_direct_install(name):
                names.append(name)
        if self._skipped:
            names = [n for n in names if n.lower() not in self._skipped]
        # Frameworks ganz unten: jede Mod mit derselben Datei gewinnt
        return names + list(reversed(list(self._framework_dirs)))

    def folder_mods(self, mod_dir: Path, mod_name: str) -> list[tuple[Path, Path]] | None:
        """Mods, die als ganzer Ordner an einen festen Platz gehoeren.

        Liefert Paare (Quellordner, Zielpfad) oder ``None``, wenn der Mod
        Datei fuer Datei einsortiert wird.  Deckt dieselben drei Faelle ab wie
        der Symlink-Deployer: LML, REDmod mit ``info.json`` im Wurzelver-
        zeichnis, und REDmod mit ``info.json`` in Unterordnern.
        """
        if self._lml_path and (mod_dir / "install.xml").is_file():
            return [(mod_dir, Path(self._lml_path) / mod_name)]

        if not self._redmod_path:
            return None

        # Muster A -- der ganze Mod ist ein REDmod
        if (mod_dir / "info.json").is_file():
            return [(mod_dir, Path(self._redmod_path) / mod_name)]

        # Muster B -- liegt schon unter mods/ und wird normal einsortiert
        if (mod_dir / "mods").is_dir():
            return None

        # Muster C -- ein oder mehrere REDmods in Unterordnern
        gefunden: list[tuple[Path, Path]] = []
        try:
            kinder = sorted(mod_dir.iterdir(), key=lambda p: p.name)
        except OSError:
            return None
        for kind in kinder:
            if (
                kind.is_dir()
                and kind.name.lower() not in SKIP_DIRS
                and (kind / "info.json").is_file()
            ):
                gefunden.append((kind, Path(self._redmod_path) / kind.name))
        return gefunden or None

    def _deploy_base_of(self, mod_name: str, mod_to_separator: dict[str, str]) -> str:
        """Eigener Zielpfad des Trenners, oder leer fuer den Spielordner."""
        trenner = mod_to_separator.get(mod_name, "")
        return self._separator_deploy_paths.get(trenner, "")

    def _separator_map(self) -> dict[str, str]:
        """Ordnet jeden Mod dem Trenner zu, der ueber ihm steht."""
        if not self._separator_deploy_paths:
            return {}
        zuordnung: dict[str, str] = {}
        aktueller = ""
        for name in read_profile_modlist(self._profile_path, self._profiles_dir):
            if name.endswith("_separator"):
                aktueller = name
            else:
                zuordnung[name] = aktueller
        return zuordnung

    def _redmod_skript(self, ziel: Path) -> bool:
        """mods/<Name>/scripts/...: redMod.exe uebersetzt das unter Wine falsch
        (kaputte final.redscripts). Der Symlink-Weg benennt den Ordner vor dem
        REDmod-Lauf kurz um; in der Schicht geht das nicht (EXDEV), also
        kommt er gar nicht erst hinein."""
        if not self._redmod_path:
            return False
        basis = [t.lower() for t in Path(self._redmod_path).parts]
        teile = [t.lower() for t in ziel.parts]
        n = len(basis)
        return len(teile) > n + 2 and teile[:n] == basis and teile[n + 1] == "scripts"

    def build(self, base_dir: Path) -> StageResult:
        """Legt die Schichten unter *base_dir* neu an.

        Eine Schicht fuer den Spielordner, je eine weitere fuer jeden eigenen
        Zielpfad aus den Trenner-Einstellungen.
        """
        result = StageResult()

        if base_dir.exists():
            shutil.rmtree(base_dir, ignore_errors=True)
        try:
            base_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            result.success = False
            result.errors.append(tr("overlay.write_failed", detail=str(exc)))
            return result

        mod_to_separator = self._separator_map()
        result.layers[""] = base_dir / "main"

        def schicht(basis: str) -> Path:
            vorhanden = result.layers.get(basis)
            if vorhanden is None:
                vorhanden = base_dir / f"extern-{len(result.layers)}"
                result.layers[basis] = vorhanden
            vorhanden.mkdir(parents=True, exist_ok=True)
            return vorhanden

        schicht("")

        # Der Kernel legt nur buchstabengleiche Ordner zusammen: liegt im
        # Spiel "Data/Meshes" und die Schicht baut "Data/meshes", sieht das
        # Spiel zwei Ordner statt einem. Also richtet sich die Schicht nach
        # dem Spielordner -- der steht zuerst und gewinnt.
        namen: dict[str, CaseIndex] = {}

        def angleichen(
            basis: str, ziel_schicht: Path, rel: Path, is_direct: bool = False,
        ) -> Path:
            index = namen.get(basis)
            if index is None:
                unten = Path(basis) if basis else self._game_path
                index = CaseIndex(*(w for w in (unten, ziel_schicht) if w))
                namen[basis] = index
            angeglichen = index.resolve(rel)
            # Wie im Symlink-Weg: zeigt der angeglichene Pfad eines
            # Frameworks auf eine echte Spieldatei, behaelt der Dateiname
            # die Schreibweise des Archivs -- der Ordner bleibt angeglichen.
            # Beide Wege muessen dasselbe Ergebnis liefern.
            if is_direct and angeglichen.name != rel.name:
                unten = Path(basis) if basis else self._game_path
                if unten is not None:
                    ziel = unten / angeglichen
                    if ziel.is_file() and not ziel.is_symlink():
                        return angeglichen.parent / rel.name
            return angeglichen

        # Niedrigste Prioritaet zuerst -- spaetere ueberschreiben frueheren.
        aktive = self.enabled_mods()
        # Zu schmal waere fatal: "1000_" sortiert vor "999_".
        zaehler_breite = max(3, len(str(max(len(aktive) - 1, 0))))
        # Nummerierte Dateien: (Basis, Zielpfad, Pfad vor dem Zaehler).
        # Dient dem Dedup gleichnamiger Dateien aus verschiedenen Mods.
        nummerierte: list[tuple[str, Path, Path]] = []

        for load_index, mod_name in enumerate(reversed(aktive)):
            ist_fw = mod_name in self._framework_dirs
            mod_dir = self._framework_dirs[mod_name] if ist_fw else self._mods_path / mod_name
            if not mod_dir.is_dir():
                continue

            is_direct = ist_fw or self.is_direct_install(mod_name)
            staged_any = False
            # Was DIESE Mod schon abgelegt hat: zwei ihrer Quellpfade koennen
            # nach dem Angleichen dieselbe Zieldatei meinen. Ueber Mods
            # hinweg darf das nicht gelten -- dort ueberschreibt die hoehere
            # Mod die niedrigere, und der spaetere Eintrag ist der gueltige.
            gelegt: set[tuple[str, Path]] = set()

            # Ordner-Mods landen immer im Spielordner -- eigene Zielpfade
            # gelten dort auch beim Symlink-Weg nicht.
            ordner = None if ist_fw else self.folder_mods(mod_dir, mod_name)
            if ordner is not None:
                ziel_schicht = schicht("")
                for quelle, prefix in ordner:
                    for src in quelle.rglob("*"):
                        if not src.is_file():
                            continue
                        rel = src.relative_to(quelle)
                        if is_metadata_rel(rel.as_posix()):
                            continue
                        ziel = angleichen("", ziel_schicht, prefix / rel)
                        if ziel.as_posix().lower() in self._exclude or self._redmod_skript(ziel):
                            continue
                        _place(src, ziel_schicht / ziel, result)
                        staged_any = True
                if staged_any:
                    result.mods_staged += 1
                continue

            ziel_basis = self._deploy_base_of(mod_name, mod_to_separator)
            ziel_schicht = schicht(ziel_basis)
            if ist_fw:
                # Leere Ordner gehören dazu (z. B. lml/ für LML-Mods)
                for leer in framework_store.empty_dirs(mod_dir):
                    try:
                        (ziel_schicht / angleichen(ziel_basis, ziel_schicht, leer, True)
                         ).mkdir(parents=True, exist_ok=True)
                    except OSError as exc:
                        result.errors.append(f"mkdir {leer}: {exc}")

            for src in mod_dir.rglob("*"):
                if not src.is_file():
                    continue
                try:
                    rel = src.relative_to(mod_dir)
                except ValueError:
                    continue
                if is_metadata_rel(rel.as_posix()):
                    continue

                gestrippt = strip_root(rel)
                # Der Packer kennt nur .mods/ -- Frameworks bleiben lose
                if not ist_fw and self._packed_away(src, gestrippt):
                    continue

                # Zielverteilung: arbeitet auf dem Pfad OHNE Data-Praefix,
                # muss also davor laufen -- wie im Symlink-Weg.
                if not is_direct and (self._deploy_strip or self._deploy_routes):
                    gestrippt = strip_deploy_prefixes(gestrippt, self._deploy_strip)
                    if not has_deploy_anchor(gestrippt, self._deploy_anchors):
                        gestrippt = route_deploy_path(
                            gestrippt, self._deploy_routes,
                            self._mount_point_of(src),
                        )

                dest_rel = apply_data_path(
                    gestrippt,
                    mod_name,
                    data_path=self._data_path,
                    is_direct=is_direct,
                    nest_under_mod_name=self._nest,
                    multi_folder_routes=self._routes,
                )
                dest_rel = angleichen(ziel_basis, ziel_schicht, dest_rel, is_direct)

                # Durchnummerieren: die Engines lesen die Mod-Liste nicht,
                # bei ihnen entscheidet der Dateiname.
                unbenannt: Path | None = None
                if ((self._pak_prefix or self._pak_dirs)
                        and not ist_fw
                        and mod_name.lower() not in self._keep_names
                        and pak_order_allows(dest_rel, self._pak_dirs)):
                    vorher = dest_rel
                    dest_rel = pak_load_order_name(
                        dest_rel,
                        load_order_index(
                            load_index, len(aktive), self._pak_first_wins,
                        ),
                        self._pak_ext,
                        zaehler_breite,
                    )
                    if dest_rel != vorher:
                        unbenannt = vorher

                if dest_rel.as_posix().lower() in self._exclude:
                    continue
                if not ziel_basis and self._redmod_skript(dest_rel):
                    continue

                if _place(src, ziel_schicht / dest_rel, result):
                    # Bringt eine Mod dieselbe Datei in zwei Schreibweisen
                    # mit, zeigen beide auf dasselbe Ziel -- in der Schicht
                    # liegt eine Datei, also darf sie auch nur einmal
                    # verbucht werden. Sonst raeumt die Zaehler-Bereinigung
                    # unten genau die Datei weg, die gerade entstanden ist.
                    schon_da = (ziel_basis, dest_rel) in gelegt
                    if not schon_da:
                        gelegt.add((ziel_basis, dest_rel))
                        result.placed.append((ziel_basis, dest_rel))
                        if unbenannt is not None:
                            nummerierte.append((ziel_basis, dest_rel, unbenannt))
                staged_any = True

            if staged_any:
                result.mods_staged += 1

        # Der Zaehler macht gleichnamige Dateien aus zwei Mods zu zwei
        # verschiedenen Namen -- ohne diese Aufraeumung blieben beide in
        # der Schicht und das Spiel laede beide. Der Symlink-Weg loest das
        # mit _drop_superseded_numbered, hier passiert es direkt im Bau:
        # pro Ausgangsdatei bleibt nur die Kopie der staerksten Mod.
        beste: dict[tuple[str, str], int] = {}
        for nr, (basis, ziel, unbenannt) in enumerate(nummerierte):
            zahl = int(ziel.name.partition("_")[0])
            schluessel = (basis, str(unbenannt).lower())
            vorher = beste.get(schluessel)
            if vorher is None or (
                (zahl < int(nummerierte[vorher][1].name.partition("_")[0]))
                if self._pak_first_wins
                else (zahl > int(nummerierte[vorher][1].name.partition("_")[0]))
            ):
                beste[schluessel] = nr
        behalten = set(beste.values())
        for nr, (basis, ziel, unbenannt) in enumerate(nummerierte):
            if nr in behalten:
                continue
            verlierer = result.layers[basis] / ziel
            try:
                verlierer.unlink(missing_ok=True)
            except OSError as exc:
                result.errors.append(f"{verlierer}: {exc}")
                continue
            result.placed.remove((basis, ziel))
            print(f"[STAGE]   superseded: {ziel}", flush=True)

        if result.errors:
            result.success = False
        return result
