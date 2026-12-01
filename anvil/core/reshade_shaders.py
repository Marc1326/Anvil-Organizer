"""ReShade-Shader: dieselbe Paketliste wie der offizielle Installer.

Die Liste (``EffectPackages.ini``) liegt auf GitHub. Jedes Paket ist ein
Repository; Anvil laedt dessen ZIP, legt ``Shaders/`` und ``Textures/`` an
die Stelle, die die Liste nennt, und merkt sich den Stand (Commit aus dem
ZIP-Kommentar) und je Datei einen Pruefwert. Fremdes bleibt unangetastet:
liegt eine Datei schon da, die keinem Paket gehoert, wird sie gesichert und
beim Entfernen zurueckgelegt; geloescht wird nur, was noch genau so ist, wie
Anvil es geschrieben hat.

Reines Python, kein Qt.
"""

from __future__ import annotations

import configparser
import hashlib
import io
import json
import os
import re
import shutil
import threading
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from anvil.core.translator import tr
from anvil.version import APP_VERSION

LIST_URL = ("https://raw.githubusercontent.com/crosire/reshade-shaders/"
            "list/EffectPackages.ini")
STATE_FILE = ".anvil-shader-packages.json"
SHADER_ROOT = "reshade-shaders"
BACKUP_SUFFIX = ".anvil-user"
_MAX_ZIP = 100 * 1024 * 1024          # Download (das groesste Paket hat ~9 MB)
_MAX_ENTPACKT = 1024 * 1024 * 1024    # alles entpackt
_MAX_DATEI = 200 * 1024 * 1024        # eine Datei entpackt
_HEADERS = {"User-Agent": f"Anvil Organizer/{APP_VERSION}"}
_GITHUB_ZIP = re.compile(
    r"^https://github\.com/([^/]+)/([^/]+)/archive/(?:refs/heads/)?(.+)\.zip$")

# Ein Spielordner, eine Arbeit: Zustand lesen/schreiben nie gleichzeitig
_SPERREN: dict[str, threading.RLock] = {}
_SPERREN_LOCK = threading.Lock()


def _sperre(binary_dir: Path) -> threading.RLock:
    with _SPERREN_LOCK:
        return _SPERREN.setdefault(str(Path(binary_dir).resolve()), threading.RLock())


class ShaderError(Exception):
    """Liste oder Paket nicht zu holen."""


@dataclass
class Package:
    name: str
    description: str = ""
    url: str = ""
    required: bool = False
    default: bool = False
    install_path: str = "reshade-shaders/Shaders"
    texture_path: str = "reshade-shaders/Textures"
    deny: set[str] = field(default_factory=set)

    @property
    def repo_branch(self) -> tuple[str, str, str] | None:
        """(Besitzer, Repository, Zweig) bei einem GitHub-Archiv, sonst None."""
        m = _GITHUB_ZIP.match(self.url)
        return (m.group(1), m.group(2), m.group(3)) if m else None


def _rel(windows_path: str) -> str:
    """``.\\reshade-shaders\\Shaders`` → ``reshade-shaders/Shaders``; nur
    unterhalb von ``reshade-shaders`` gueltig, sonst ``""``."""
    teile = [t for t in windows_path.replace("\\", "/").split("/") if t not in ("", ".")]
    if not teile or ".." in teile or teile[0] != SHADER_ROOT:
        return ""
    return "/".join(teile)


def parse_packages(text: str) -> list[Package]:
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    cp.read_string(text)
    pakete: list[Package] = []
    for abschnitt in cp.sections():
        d = cp[abschnitt]
        url = d.get("DownloadUrl", "").strip()
        name = d.get("PackageName", "").strip()
        if not url or not name:
            continue
        pakete.append(Package(
            name=name,
            description=d.get("PackageDescription", "").strip(),
            url=url,
            required=d.get("Required", "0").strip() == "1",
            default=d.get("Enabled", "0").strip() == "1",
            install_path=_rel(d.get("InstallPath", "")) or "reshade-shaders/Shaders",
            texture_path=_rel(d.get("TextureInstallPath", "")) or "reshade-shaders/Textures",
            deny={f.strip().lower() for f in d.get("DenyEffectFiles", "").split(",") if f.strip()},
        ))
    return pakete


def _atomar_schreiben(datei: Path, text: str) -> None:
    datei.parent.mkdir(parents=True, exist_ok=True)
    tmp = datei.with_name(datei.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, datei)


def load_packages(cache_file: Path | None = None, timeout: float = 15.0) -> list[Package]:
    """Die Liste von GitHub; ohne Netz die zuletzt geholte (``cache_file``)."""
    try:
        anfrage = urllib.request.Request(LIST_URL, headers=_HEADERS)
        with urllib.request.urlopen(anfrage, timeout=timeout) as antwort:
            text = antwort.read(2 * 1024 * 1024).decode("utf-8", errors="replace")
        pakete = parse_packages(text)
        if not pakete:
            raise ShaderError("leere Liste")
        # Erst nach erfolgreichem Lesen ablegen -- eine Fehlerseite (Hotel-WLAN)
        # wuerde sonst die gute Liste ueberschreiben
        if cache_file is not None:
            try:
                _atomar_schreiben(cache_file, text)
            except OSError:
                pass
        return pakete
    except Exception as exc:  # noqa: BLE001 -- ohne Netz: Zwischenspeicher
        if cache_file is not None and cache_file.is_file():
            try:
                pakete = parse_packages(cache_file.read_text(encoding="utf-8"))
                if pakete:
                    return pakete
            except Exception:  # noqa: BLE001
                pass
        raise ShaderError(str(exc)) from exc


# ── Zustand im Spiel ─────────────────────────────────────────────────

def load_state(binary_dir: Path) -> dict:
    datei = binary_dir / SHADER_ROOT / STATE_FILE
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(daten, dict):
        return {}
    for eintrag in daten.values():
        # Fruehe Fassung: Dateiliste statt Pruefwerten
        if isinstance(eintrag, dict) and isinstance(eintrag.get("files"), list):
            eintrag["files"] = {f: "" for f in eintrag["files"]}
    return daten


def _save_state(binary_dir: Path, state: dict) -> None:
    _atomar_schreiben(binary_dir / SHADER_ROOT / STATE_FILE,
                      json.dumps(state, indent=2, ensure_ascii=False))


def _hash(daten: bytes) -> str:
    return hashlib.sha1(daten).hexdigest()


def _datei_hash(pfad: Path) -> str:
    h = hashlib.sha1()
    with open(pfad, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _ziel(binary_dir: Path, basis_rel: str, rest: tuple[str, ...]) -> tuple[str, Path] | None:
    """Zielpfad nur innerhalb des Paketordners; ``..``, Laufwerke und die
    Zustandsdatei fallen weg."""
    if not rest or any(t in ("", ".", "..") or ":" in t for t in rest):
        return None
    if rest[-1] == STATE_FILE or rest[-1].endswith(BACKUP_SUFFIX):
        return None
    rel = f"{basis_rel}/{'/'.join(rest)}"
    basis = (binary_dir / basis_rel).resolve()
    ziel = (binary_dir / rel).resolve()
    if basis not in ziel.parents:
        return None
    return rel, ziel


# ── Installieren / Entfernen ─────────────────────────────────────────

def _download(url: str, timeout: float) -> bytes:
    anfrage = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(anfrage, timeout=timeout) as antwort:
        daten = antwort.read(_MAX_ZIP + 1)
    if len(daten) > _MAX_ZIP:
        raise ShaderError(tr("reshade.err_too_big"))
    return daten


def _plan(pkg: Package, zf: zipfile.ZipFile, binary_dir: Path) -> list[tuple[zipfile.ZipInfo, str, Path]]:
    ziele = {"shaders": pkg.install_path, "textures": pkg.texture_path}
    plan = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        teile = PurePosixPath(info.filename.replace("\\", "/")).parts
        # Shaders/ bzw. Textures/ irgendwo im Archiv -- wie der offizielle Installer
        stelle = next((i for i, t in enumerate(teile) if t.lower() in ziele), None)
        if stelle is None or stelle == len(teile) - 1:
            continue
        rest = teile[stelle + 1:]
        if teile[stelle].lower() == "shaders" and rest[-1].lower() in pkg.deny:
            continue
        ziel = _ziel(binary_dir, ziele[teile[stelle].lower()], rest)
        if ziel is not None:
            plan.append((info, *ziel))
    return plan


def install_package(pkg: Package, binary_dir: Path, timeout: float = 120.0,
                    zip_bytes: bytes | None = None) -> dict:
    """Paket holen und einrichten; gibt seinen Eintrag im Zustand zurück."""
    if zip_bytes is None:
        try:
            zip_bytes = _download(pkg.url, timeout)
        except ShaderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ShaderError(f"{pkg.name}: {exc}") from exc
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ShaderError(f"{pkg.name}: {tr('reshade.err_not_zip')}") from exc
    plan = _plan(pkg, zf, binary_dir)
    if not plan:
        raise ShaderError(f"{pkg.name}: {tr('reshade.err_no_shaders')}")
    if (sum(i.file_size for i, _r, _z in plan) > _MAX_ENTPACKT
            or max(i.file_size for i, _r, _z in plan) > _MAX_DATEI):
        raise ShaderError(f"{pkg.name}: {tr('reshade.err_too_big')}")

    with _sperre(binary_dir):
        # Erst alles in einen Zwischenordner -- geht etwas schief, bleibt
        # im Spiel nichts Halbes liegen
        stufe = binary_dir / SHADER_ROOT / f".anvil-tmp-{_hash(pkg.name.encode())[:8]}"
        shutil.rmtree(stufe, ignore_errors=True)
        neu: dict[str, str] = {}
        try:
            gesamt = 0
            for info, rel, _ziel_pfad in plan:
                tmp = stufe / rel
                tmp.parent.mkdir(parents=True, exist_ok=True)
                h = hashlib.sha1()
                with zf.open(info) as quelle, open(tmp, "wb") as ziel:
                    while block := quelle.read(1 << 20):
                        gesamt += len(block)
                        if gesamt > _MAX_ENTPACKT:
                            raise ShaderError(f"{pkg.name}: {tr('reshade.err_too_big')}")
                        h.update(block)
                        ziel.write(block)
                neu[rel] = h.hexdigest()
        except ShaderError:
            shutil.rmtree(stufe, ignore_errors=True)
            raise
        except Exception as exc:  # noqa: BLE001 -- CRC, Platte voll, Rechte ...
            shutil.rmtree(stufe, ignore_errors=True)
            raise ShaderError(f"{pkg.name}: {exc}") from exc

        state = load_state(binary_dir)
        alt = state.get(pkg.name, {})
        eigene_alt = dict(alt.get("files", {}))
        sicherungen = set(alt.get("backups", []))
        andere = {f for n, e in state.items() if n != pkg.name for f in e.get("files", {})}
        try:
            for rel in neu:
                ziel = binary_dir / rel
                if (ziel.is_file() and rel not in eigene_alt and rel not in andere
                        and not ziel.with_name(ziel.name + BACKUP_SUFFIX).exists()):
                    # Gehoert keinem Paket: die Fassung des Nutzers sichern
                    os.replace(ziel, ziel.with_name(ziel.name + BACKUP_SUFFIX))
                    sicherungen.add(rel)
                ziel.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stufe / rel, ziel)
        finally:
            shutil.rmtree(stufe, ignore_errors=True)
        # Was die neue Version nicht mehr mitbringt
        _remove_files(binary_dir, {r: h for r, h in eigene_alt.items() if r not in neu},
                      sicherungen, andere)
        eintrag = {
            "url": pkg.url,
            "sha": zf.comment.decode("ascii", errors="ignore").strip(),
            "installed": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "files": dict(sorted(neu.items())),
            "backups": sorted(s for s in sicherungen if s in neu),
        }
        state[pkg.name] = eintrag
        _save_state(binary_dir, state)
        return eintrag


def _remove_files(binary_dir: Path, dateien: dict[str, str], sicherungen: set[str],
                  andere: set[str]) -> None:
    """Nur loeschen, was kein anderes Paket mitbringt und noch so ist, wie
    Anvil es geschrieben hat; eine gesicherte Nutzerfassung kommt zurueck."""
    for rel, h in sorted(dateien.items()):
        if rel in andere:
            continue
        ziel = binary_dir / rel
        if not ziel.is_file() or ziel.is_symlink():
            continue
        if h and _datei_hash(ziel) != h:
            continue  # vom Nutzer geaendert -- bleibt
        ziel.unlink()
        sicherung = ziel.with_name(ziel.name + BACKUP_SUFFIX)
        if rel in sicherungen and sicherung.is_file():
            os.replace(sicherung, ziel)


def remove_package(name: str, binary_dir: Path) -> None:
    with _sperre(binary_dir):
        state = load_state(binary_dir)
        eintrag = state.pop(name, None)
        if eintrag is None:
            return
        andere = {f for e in state.values() for f in e.get("files", {})}
        _remove_files(binary_dir, eintrag.get("files", {}),
                      set(eintrag.get("backups", [])), andere)
        _save_state(binary_dir, state)


# ── Updates ──────────────────────────────────────────────────────────

def latest_sha(pkg_url: str, timeout: float = 15.0) -> str:
    """Neuester Commit des Zweigs -- ueber Gits eigene Auskunft (info/refs),
    die nicht unter das API-Limit von 60 Abfragen je Stunde faellt."""
    m = _GITHUB_ZIP.match(pkg_url)
    if not m:
        return ""
    owner, repo, branch = m.groups()
    anfrage = urllib.request.Request(
        f"https://github.com/{owner}/{repo}.git/info/refs?service=git-upload-pack",
        headers=_HEADERS)
    with urllib.request.urlopen(anfrage, timeout=timeout) as antwort:
        text = antwort.read(4 * 1024 * 1024).decode("ascii", errors="ignore")
    for zeile in text.split("\n"):
        teile = zeile.split()
        if len(teile) >= 2 and teile[1].split("\0")[0] == f"refs/heads/{branch}":
            return teile[0][-40:]
    raise ShaderError(f"{owner}/{repo}: {branch}?")


def check_updates(binary_dir: Path, timeout: float = 15.0) -> tuple[list[str], int]:
    """(Pakete mit neuerem Stand, Zahl der Pakete ohne Antwort)."""
    neuer: list[str] = []
    fehler = 0
    for name, eintrag in load_state(binary_dir).items():
        try:
            sha = latest_sha(eintrag.get("url", ""), timeout)
        except Exception:  # noqa: BLE001 -- ein Paket ohne Antwort hält die anderen nicht auf
            fehler += 1
            continue
        if sha and eintrag.get("sha") and sha != eintrag["sha"]:
            neuer.append(name)
    return neuer, fehler


def wipe(binary_dir: Path) -> None:
    """Alles, was Anvil an Shadern angelegt hat (beim Deinstallieren);
    Dateien des Nutzers bleiben bzw. kommen zurück."""
    with _sperre(binary_dir):
        for name in list(load_state(binary_dir)):
            remove_package(name, binary_dir)
        datei = binary_dir / SHADER_ROOT / STATE_FILE
        if datei.is_file():
            datei.unlink()
        wurzel = binary_dir / SHADER_ROOT
        if wurzel.is_dir():
            for leer in sorted((d for d in wurzel.rglob("*") if d.is_dir()), reverse=True):
                if not any(leer.iterdir()):
                    leer.rmdir()
            if not any(wurzel.iterdir()):
                wurzel.rmdir()
