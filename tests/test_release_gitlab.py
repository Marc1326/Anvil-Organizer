"""Releases kommen ab 2.0 von GitLab: Installer, release.sh, Pipeline, Links."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GITLAB = "https://gitlab.com/Marc13261/anvil-organizer"


def _ci_jobs() -> dict[str, str]:
    """Oberste Einträge der .gitlab-ci.yml mit ihrem Text (ohne YAML-Paket)."""
    text = (ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
    parts = re.split(r"^([A-Za-z.][\w.-]*):\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def _compact(data) -> str:
    """So schickt GitLab die Antwort: ohne Leerzeichen."""
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False)


def _release(tag: str, files: list[str]) -> dict:
    base = f"{GITLAB}/-/releases/{tag}/downloads"
    return {
        "name": tag,
        "tag_name": tag,
        "description": "Fixes, more fixes",
        "assets": {
            "count": len(files),
            "sources": [{"format": "zip", "url": f"{GITLAB}/-/archive/{tag}/x.zip"}],
            "links": [
                {"id": i, "name": f, "url": f"https://example/{f}",
                 "direct_asset_url": f"{base}/{f}", "link_type": "package"}
                for i, f in enumerate(files)
            ],
        },
        "_links": {"self": f"{GITLAB}/-/releases/{tag}"},
    }


def _pick(script: str, payload: str, ext: str, awk_posix: bool, tmp_path: Path) -> str:
    """Die Funktion pick_release aus dem Skript mit echtem awk laufen lassen."""
    text = (ROOT / script).read_text(encoding="utf-8")
    start = text.index("pick_release() {")
    end = text.index("\n}\n", start) + 3
    env = None
    if awk_posix:
        gawk = shutil.which("gawk")
        if not gawk:
            pytest.skip("gawk fehlt")
        bindir = tmp_path / "bin"
        bindir.mkdir()
        wrapper = bindir / "awk"
        wrapper.write_text(f'#!/bin/sh\nexec {gawk} --posix "$@"\n')
        wrapper.chmod(0o755)
        import os
        env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}")
    out = subprocess.run(
        ["bash", "-c", text[start:end] + f'\npick_release "{ext}"'],
        input=payload, capture_output=True, text=True, env=env, check=True,
    )
    return out.stdout.strip()


SCRIPTS = [("install-flatpak.sh", ".flatpak", "anvil-organizer.flatpak"),
           ("Anvil-Organizer-installer.sh", ".AppImage", "Anvil_Organizer-{v}-x86_64.AppImage")]


@pytest.mark.parametrize("awk_posix", [False, True])
@pytest.mark.parametrize("script,ext,name", SCRIPTS)
def test_installer_nimmt_die_neueste_version_ohne_beta(script, ext, name, awk_posix, tmp_path):
    def files(v: str) -> list[str]:
        return ["install-flatpak.sh", name.format(v=v), "anvil-organizer_x_amd64.deb"]

    payload = _compact([
        _release("v2.1.0b1", files("2.1.0b1")),
        _release("v2.1.0rc1", files("2.1.0rc1")),
        _release("v2.0.1", files("2.0.1")),
        _release("v2.0.0", files("2.0.0")),
    ])
    got = _pick(script, payload, ext, awk_posix, tmp_path)
    assert got == f"2.0.1 {GITLAB}/-/releases/v2.0.1/downloads/{name.format(v='2.0.1')}"


@pytest.mark.parametrize("script,ext,name", SCRIPTS)
def test_installer_ueberspringt_release_ohne_passende_datei(script, ext, name, tmp_path):
    payload = _compact([
        _release("v2.0.1", ["install-flatpak.sh"]),
        _release("v2.0.0", [name.format(v="2.0.0")]),
    ])
    got = _pick(script, payload, ext, False, tmp_path)
    assert got.startswith("2.0.0 ")


@pytest.mark.parametrize("script,ext,name", SCRIPTS)
def test_installer_findet_nichts_bei_leerer_liste(script, ext, name, tmp_path):
    assert _pick(script, "[]", ext, False, tmp_path) == ""
    assert _pick(script, '{"message":"404 Not Found"}', ext, False, tmp_path) == ""


@pytest.mark.parametrize("script", ["install-flatpak.sh", "Anvil-Organizer-installer.sh"])
def test_installer_fragt_gitlab(script):
    text = (ROOT / script).read_text(encoding="utf-8")
    assert "github.com" not in text and "githubusercontent" not in text
    assert "gitlab.com/api/v4/projects/Marc13261%2Fanvil-organizer/releases" in text
    subprocess.run(["bash", "-n", str(ROOT / script)], check=True)


def test_release_sh_pusht_nur_nach_gitlab():
    text = (ROOT / "release.sh").read_text(encoding="utf-8")
    subprocess.run(["bash", "-n", str(ROOT / "release.sh")], check=True)
    assert 'REMOTE="gitlab"' in text
    assert "push origin" not in text
    assert "gh release" not in text and "gh run" not in text
    pushes = re.findall(r"git push[^\n]*", text)
    assert pushes and all('"$REMOTE"' in p for p in pushes)


def test_release_sh_lehnt_falsche_aufrufe_ab(tmp_path):
    def run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(ROOT / "release.sh"), *args],
                              cwd=tmp_path, capture_output=True, text=True)

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                    "--allow-empty", "-m", "x"], cwd=tmp_path, check=True)
    r = run()
    assert r.returncode == 1 and "Usage" in r.stdout
    r = run("2.0.0-test")
    assert r.returncode == 1 and "Version muss so aussehen" in r.stdout
    r = run("2.0.0b1", "--beta")
    assert r.returncode == 1 and "nicht von main" in r.stdout
    # Richtige Nummer, aber falscher Ordner: bricht vor jedem Push ab
    r = run("2.0.0")
    assert r.returncode == 1 and "anvil/version.py" in r.stdout


def test_pipeline_startet_nur_bei_versions_tags():
    rule = _ci_jobs()["workflow"]
    pattern = re.search(r"=~ /(.*)/\s*$", rule, re.M).group(1)
    for tag in ("v2.0.0", "v2.0.0b1", "v2.1.0rc2", "v10.0.3"):
        assert re.match(pattern, tag), tag
    for tag in ("v2.0.0-test", "2.0.0", "v2.0", "main"):
        assert not re.match(pattern, tag), tag


def test_jeder_bauschritt_laedt_seine_dateien_hoch():
    ci = _ci_jobs()
    jobs = {k: v for k, v in ci.items() if "  script:" in v}
    assert set(jobs) == {"scripts", "appimage", "flatpak", "rpm", "snap"}
    for name, job in jobs.items():
        assert "    - *upload\n" in job, name
        assert re.search(r"^\s+- upload \S", job, re.M), name
    assert "upload() {" in (ROOT / ".gitlab-ci.yml").read_text(encoding="utf-8")
    # Nur Snap darf scheitern, ohne den Release aufzuhalten
    assert [n for n, j in jobs.items() if "allow_failure: true" in j] == ["snap"]
    appimage = jobs["appimage"]
    assert "packaging/deb/control.in" in appimage
    assert (ROOT / "packaging/deb/control.in").read_text().count("@VERSION@") == 1


def test_aur_paket_laedt_von_gitlab():
    text = (ROOT / "packaging/aur/PKGBUILD").read_text(encoding="utf-8")
    assert f'url="{GITLAB}"' in text
    assert "${url}/-/archive/v${pkgver}/anvil-organizer-v${pkgver}.tar.gz" in text
    # GitLab packt den Inhalt in anvil-organizer-v<version>/
    assert text.count('cd "anvil-organizer-v${pkgver}"') == 3
    release = (ROOT / "release.sh").read_text(encoding="utf-8")
    assert "/-/archive/${TAG}/anvil-organizer-${TAG}.tar.gz" in release


def test_anvil_verlinkt_nicht_mehr_auf_github():
    alt = "github.com/Marc1326/Anvil-Organizer"
    treffer = []
    for path in (ROOT / "anvil").rglob("*"):
        if path.suffix not in {".py", ".json"} or "_wip" in path.parts:
            continue
        if alt in path.read_text(encoding="utf-8", errors="ignore"):
            treffer.append(str(path.relative_to(ROOT)))
    assert treffer == []


def test_release_sh_braucht_changelog_abschnitt(tmp_path):
    (tmp_path / "anvil").mkdir()
    (tmp_path / "anvil/version.py").write_text('APP_VERSION = "1.0.0"\n')
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n- x\n")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                    "--allow-empty", "-m", "x"], cwd=tmp_path, check=True)
    subprocess.run(["git", "remote", "add", "gitlab", "https://example.invalid/x.git"],
                   cwd=tmp_path, check=True)
    r = subprocess.run(["bash", str(ROOT / "release.sh"), "2.0.0"], cwd=tmp_path,
                       capture_output=True, text=True)
    if "glab fehlt" in r.stdout:
        pytest.skip("glab nicht angemeldet")
    assert r.returncode == 1
    assert "## [2.0.0]" in r.stdout
    # Es wurde nichts verändert, nichts getaggt
    assert subprocess.run(["git", "tag"], cwd=tmp_path, capture_output=True,
                          text=True).stdout == ""


def test_beta_bekommt_keinen_gitlab_release():
    text = (ROOT / "release.sh").read_text(encoding="utf-8")
    block = text[text.index("# --- 5. Release erstellen"):text.index("# --- 6.")]
    beta = block.index('if [ "$BETA" = true ]; then')
    post = block.index('--method POST')
    assert beta < post
    assert "elif glab api" in block[beta:post]
