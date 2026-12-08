"""Anvil 2.0 erscheint auf GitHub: kein Link darf noch auf GitLab zeigen."""

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/Marc1326/Anvil-Organizer"
LOCALES = ("de", "en", "es", "fr", "it", "pt", "ru")


def _tracked_files() -> list[Path]:
    try:
        lauf = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    except FileNotFoundError:
        pytest.skip("git fehlt")
    if lauf.returncode != 0:
        pytest.skip("kein Git-Repository")
    out = lauf.stdout
    return [ROOT / f for f in out.splitlines()
            if not f.startswith("docs/") and f != "tests/test_github_links.py"]


def test_nirgends_ein_gitlab_link() -> None:
    treffer = []
    for datei in _tracked_files():
        if not datei.is_file():
            continue
        try:
            text = datei.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if "gitlab.com" in text.lower():
            treffer.append(str(datei.relative_to(ROOT)))
    assert treffer == []


def test_keine_gitlab_ablaeufe_mehr() -> None:
    assert not (ROOT / ".gitlab-ci.yml").exists()
    assert (ROOT / ".github/workflows/appimage.yml").exists()


def test_menue_und_changelog_zeigen_auf_github() -> None:
    from anvil.core.whats_new import CHANGELOG_URL

    assert CHANGELOG_URL.startswith(REPO + "/")
    for name in ("menus.py", "menus_classic.py"):
        menus = (ROOT / "anvil/_mainwindow" / name).read_text(encoding="utf-8")
        assert f'"{REPO}/wiki"' in menus, name
        assert f'"{REPO}/issues"' in menus, name


def test_wiki_link_in_allen_sprachen() -> None:
    for lang in LOCALES:
        data = json.loads((ROOT / f"anvil/locales/{lang}.json").read_text(encoding="utf-8"))
        url = data["settings"]["deployment_wiki_url"]
        assert url.startswith(REPO + "/wiki/"), lang


def test_release_skript_baut_auf_github() -> None:
    text = (ROOT / "release.sh").read_text(encoding="utf-8")
    assert "gh release create" in text
    assert "glab" not in text
    assert "git push -q gitlab" in text  # Sicherungskopie
    assert '--notes-file "$NOTES_FILE"' in text
    assert 'git status --porcelain --untracked-files=no' in text  # Index + Arbeitskopie


def _release_text(version: str, changelog: str, tmp_path: Path) -> str:
    """Das awk-Stück aus release.sh auf einen CHANGELOG anwenden."""
    skript = (ROOT / "release.sh").read_text(encoding="utf-8")
    programm = re.search(r"awk -v kopf=\"## \[\$\{VERSION\}\]\" '(.*?)' CHANGELOG\.md",
                         skript, re.S).group(1)
    datei = tmp_path / "CHANGELOG.md"
    datei.write_text(changelog, encoding="utf-8")
    return subprocess.run(["awk", "-v", f"kopf=## [{version}]", programm, str(datei)],
                          capture_output=True, text=True, check=True).stdout


def test_release_text_kommt_aus_dem_changelog(tmp_path: Path) -> None:
    changelog = ("# Changelog\n\n## [Unreleased]\n\n## [2.0.0] — 2026-12-07\n\nNeu.\n"
                 "### Fixes\n- eins\n\n## [1.9.1] — 2026-12-05\n- alt\n")
    text = _release_text("2.0.0", changelog, tmp_path)
    assert text.strip() == "Neu.\n### Fixes\n- eins"
    assert _release_text("2.0.1", changelog, tmp_path).strip() == ""
    assert "alt" not in text  # hört beim nächsten Abschnitt auf


def test_changelog_hat_den_abschnitt_2_0_0(tmp_path: Path) -> None:
    text = _release_text("2.0.0", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), tmp_path)
    assert text.strip().startswith("A big one")
    assert "## [" not in text


def test_fehlgeschlagener_build_zaehlt_einmal(tmp_path: Path) -> None:
    """Snap braucht zwei Runden, Flatpak scheitert: am Ende genau ein Fehler."""
    skript = (ROOT / "release.sh").read_text(encoding="utf-8")
    schleife = re.search(r"^WORKFLOWS=\(.*?^done$", skript, re.S | re.M).group(0)
    gh = tmp_path / "gh"
    gh.write_text("""#!/bin/bash
wf=""; feld=""
for a in "$@"; do
  case "$a" in --workflow=*) wf="${a#--workflow=}";; status,headBranch) feld=status;; conclusion,headBranch) feld=conclusion;; esac
done
if [ "$feld" = status ]; then
  if [ "$wf" = "Build & Publish Snap" ]; then
    n=$(cat "$ZAEHLER" 2>/dev/null || echo 0); echo $((n+1)) > "$ZAEHLER"
    [ "$n" -lt 2 ] && { echo in_progress; exit 0; }
  fi
  echo completed
else
  [ "$wf" = "Build Flatpak" ] && echo failure || echo success
fi
""")
    gh.chmod(0o755)
    lauf = subprocess.run(
        ["bash", "-c", f'sleep() {{ :; }}\nTAG=v9.9.9\n{schleife}\necho "ANZAHL=${{#FAILED_BUILDS[@]}}"'],
        capture_output=True, text=True, check=True,
        env={"PATH": f"{tmp_path}:/usr/bin:/bin", "ZAEHLER": str(tmp_path / "n")})
    assert "ANZAHL=1" in lauf.stdout, lauf.stdout
