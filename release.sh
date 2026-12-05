#!/bin/bash
# Release-Script für Anvil Organizer (GitLab)
# Usage: ./release.sh 2.0.1
#        ./release.sh 2.1.0b1 --beta    (Vorab-Version, nicht von main)
#        ./release.sh 2.0.1 --publish   (nach einem fehlgeschlagenen Build: nur warten + veröffentlichen)
#
# Macht automatisch:
# 1. Version-Bump in allen Dateien
# 2. Commit + Push nach GitLab
# 3. Git Tag pushen → startet die GitLab-Pipeline (.gitlab-ci.yml)
# 4. Wartet bis alle Builds fertig sind (AppImage + .deb, RPM, Snap, Flatpak)
# 5. Erstellt den Release mit Links auf die Dateien (eine Beta bekommt keinen)
# 6. Desktop-Entry aktualisieren
# 7. Lädt AppImage + Flatpak runter + packt ZIP in release/
#
# GitHub bleibt bei Anvil 1.9 stehen – hier wird nichts nach GitHub (origin) gepusht.

set -euo pipefail

REMOTE="gitlab"
PROJECT="Marc13261/anvil-organizer"
PROJECT_ID="Marc13261%2Fanvil-organizer"
WEB_URL="https://gitlab.com/${PROJECT}"

BETA=false
PUBLISH_ONLY=false
if [ $# -eq 2 ] && [ "$2" = "--beta" ]; then
    BETA=true
elif [ $# -eq 2 ] && [ "$2" = "--publish" ]; then
    PUBLISH_ONLY=true
elif [ $# -ne 1 ]; then
    echo "Usage: ./release.sh <VERSION> [--beta | --publish]"
    echo "Beispiel: ./release.sh 2.0.1"
    echo "Beta:     ./release.sh 2.1.0b1 --beta"
    exit 1
fi

VERSION="$1"
TAG="v${VERSION}"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
# --publish erkennt eine Beta an der Nummer
[ "$PUBLISH_ONLY" = true ] && [[ "$VERSION" =~ (a|b|rc)[0-9]+$ ]] && BETA=true

# Kein Bindestrich: pkgver (AUR) und Version: (RPM) vertragen keinen.
if [ "$BETA" = true ]; then
    if ! [[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+(a|b|rc)[0-9]+$ ]]; then
        echo "Fehler: Beta-Version muss so aussehen: 2.1.0b1 (oder 2.1.0rc1)"
        exit 1
    fi
    # Git-Nutzer holen sich jeden Commit auf main ueber die Update-Pruefung.
    if [ "$PUBLISH_ONLY" = false ] && [ "$BRANCH" = "main" ]; then
        echo "Fehler: Eine Beta nicht von main veroeffentlichen (z. B. vom Zweig beta)."
        exit 1
    fi
else
    if ! [[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        echo "Fehler: Version muss so aussehen: 2.0.1 (Beta: --beta anhaengen)"
        exit 1
    fi
    if [ "$PUBLISH_ONLY" = false ] && [ "$BRANCH" != "main" ]; then
        echo "Fehler: Normale Versionen nur von main (jetzt: $BRANCH)."
        exit 1
    fi
fi

# Prüfen ob wir im richtigen Verzeichnis sind
if [ ! -f "anvil/version.py" ]; then
    echo "Fehler: anvil/version.py nicht gefunden. Bitte aus dem Projekt-Root ausführen."
    exit 1
fi

if ! git remote get-url "$REMOTE" >/dev/null 2>&1; then
    echo "Fehler: Git-Remote '$REMOTE' fehlt. Anlegen mit:"
    echo "  git remote add $REMOTE https://gitlab.com/${PROJECT}.git"
    exit 1
fi

if ! command -v glab >/dev/null 2>&1 || ! glab auth status >/dev/null 2>&1; then
    echo "Fehler: glab fehlt oder ist nicht angemeldet (glab auth login)."
    exit 1
fi

if [ "$PUBLISH_ONLY" = false ]; then
    if git rev-parse "$TAG" >/dev/null 2>&1; then
        echo "Fehler: Tag $TAG existiert bereits! (Nur veröffentlichen: ./release.sh $VERSION --publish)"
        exit 1
    fi
    if [ -n "$(git diff --cached --name-only)" ]; then
        echo "Fehler: Es gibt staged changes. Bitte zuerst committen oder resetten."
        exit 1
    fi
elif ! git rev-parse "$TAG" >/dev/null 2>&1; then
    echo "Fehler: Tag $TAG gibt es noch nicht – ohne --publish starten."
    exit 1
fi

# Der Release-Text kommt aus dem CHANGELOG – ohne Abschnitt gibt es keinen.
if [ "$BETA" = false ] && ! grep -q "^## \[${VERSION}\]" CHANGELOG.md; then
    echo "Fehler: Im CHANGELOG fehlt der Abschnitt \"## [${VERSION}] — <Datum>\"."
    echo "  (z. B. [Unreleased] umbenennen und committen)"
    exit 1
fi

echo "========================================="
echo "  Anvil Organizer Release $TAG (GitLab)"
[ "$BETA" = true ] && echo "  BETA (Vorab-Version) vom Zweig $BRANCH"
echo "========================================="
echo ""

if [ "$PUBLISH_ONLY" = false ]; then
# --- 1. Version-Bump ---
echo "[1/7] Version-Bump auf $VERSION ..."

sed -i "s/^APP_VERSION = .*/APP_VERSION = \"${VERSION}\"/" anvil/version.py
sed -i "s/^version = .*/version = \"${VERSION}\"/" pyproject.toml
sed -i "s/^VERSION=.*/VERSION=\"${VERSION}\"/" build-appimage.sh
sed -i "s/^Version:.*/Version:        ${VERSION}/" packaging/rpm/anvil-organizer.spec
sed -i "s/^version:.*/version: '${VERSION}'/" packaging/snap/snapcraft.yaml
# Das AUR-Paket bekommt nur normale Versionen, sonst landet die Beta bei allen.
[ "$BETA" = false ] && sed -i "s/^pkgver=.*/pkgver=${VERSION}/" packaging/aur/PKGBUILD

echo "  ✓ anvil/version.py, pyproject.toml, build-appimage.sh, RPM-Spec, snapcraft.yaml"
if [ "$BETA" = false ]; then
    echo "  ✓ packaging/aur/PKGBUILD (Prüfsumme folgt nach dem Tag)"
else
    echo "  – packaging/aur/PKGBUILD bleibt (Beta)"
fi

# --- 2. Commit + Push ---
echo ""
echo "[2/7] Commit + Push nach GitLab ..."
git add anvil/version.py pyproject.toml build-appimage.sh \
    packaging/rpm/anvil-organizer.spec packaging/snap/snapcraft.yaml \
    packaging/aur/PKGBUILD
git commit -m "$TAG"
git push "$REMOTE" "$BRANCH"
echo "  ✓ Commit gepusht"

# --- 3. Tag + Push ---
echo ""
echo "[3/7] Tag $TAG erstellen + pushen ..."
git tag "$TAG"
git push "$REMOTE" "$TAG"
echo "  ✓ Tag gepusht — GitLab-Pipeline gestartet"

# AUR-Pruefsumme: geht erst jetzt, den Tarball gibt es erst mit dem Tag.
if [ "$BETA" = false ]; then
    echo ""
    echo "      AUR-Prüfsumme holen ..."
    TARBALL_URL="${WEB_URL}/-/archive/${TAG}/anvil-organizer-${TAG}.tar.gz"
    TARBALL_TMP="$(mktemp)"
    AUR_SUM=""
    for _ in $(seq 1 12); do
        if curl -fsSL "$TARBALL_URL" -o "$TARBALL_TMP" 2>/dev/null; then
            AUR_SUM="$(sha256sum "$TARBALL_TMP" | cut -d' ' -f1)"
            break
        fi
        sleep 5
    done
    rm -f "$TARBALL_TMP"

    if [ -z "$AUR_SUM" ]; then
        echo "  ⚠ Tarball nicht erreichbar — PKGBUILD-Prüfsumme bleibt veraltet."
        echo "    Nachholen: sha256sum des Tarballs in packaging/aur/PKGBUILD eintragen."
    else
        sed -i "s/^sha256sums=.*/sha256sums=('${AUR_SUM}')/" packaging/aur/PKGBUILD
        git add packaging/aur/PKGBUILD
        git commit -q -m "AUR checksum for $TAG"
        git push -q "$REMOTE" "$BRANCH"
        echo "  ✓ PKGBUILD-Prüfsumme aktualisiert und gepusht"
    fi
fi
fi

# --- 4. Warten auf die Pipeline ---
echo ""
echo "[4/7] Warte auf die GitLab-Pipeline ..."

PIPELINE_ID=""
for _ in $(seq 1 30); do
    PIPELINE_ID="$(glab api "projects/${PROJECT_ID}/pipelines?ref=${TAG}&per_page=1" 2>/dev/null \
        | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d[0]["id"] if d else "")' || true)"
    [ -n "$PIPELINE_ID" ] && break
    sleep 10
done
if [ -z "$PIPELINE_ID" ]; then
    echo "ABBRUCH: Für $TAG ist keine Pipeline gestartet."
    echo "  Ist .gitlab-ci.yml im getaggten Commit? Sind die Runner an?"
    echo "  Danach: ./release.sh $VERSION --publish"
    exit 1
fi
echo "  Pipeline: ${WEB_URL}/-/pipelines/${PIPELINE_ID}"
echo ""

# Hoechstens 3 Stunden warten; ein kurzer Netzfehler bricht nichts ab.
DEADLINE=$(( $(date +%s) + 3 * 3600 ))
while true; do
    STATUS="$(glab api "projects/${PROJECT_ID}/pipelines/${PIPELINE_ID}" 2>/dev/null \
        | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])' 2>/dev/null || echo "?")"
    glab api "projects/${PROJECT_ID}/pipelines/${PIPELINE_ID}/jobs?per_page=50" 2>/dev/null \
        | python3 -c '
import json, sys
for j in sorted(json.load(sys.stdin), key=lambda j: j["name"]):
    name, status = j["name"], j["status"]
    mark = {"success": "✓", "failed": "✗", "canceled": "✗"}.get(status, "⏳")
    extra = " (darf fehlschlagen)" if status == "failed" and j.get("allow_failure") else ""
    print(f"  {mark} {name} ({status}){extra}")
' 2>/dev/null || echo "  ? (GitLab gerade nicht erreichbar)"
    case "$STATUS" in
        success) break ;;
        failed|canceled|skipped)
            echo ""
            echo "ABBRUCH: Pipeline $STATUS. Es wurde noch kein Release erstellt."
            echo "  Fehlgeschlagenen Job wiederholen: ${WEB_URL}/-/pipelines/${PIPELINE_ID}"
            echo "  Danach: ./release.sh $VERSION --publish"
            exit 1 ;;
    esac
    if [ "$(date +%s)" -gt "$DEADLINE" ]; then
        echo ""
        echo "ABBRUCH: Pipeline nach 3 Stunden nicht fertig (Status: $STATUS)."
        echo "  ${WEB_URL}/-/pipelines/${PIPELINE_ID}"
        echo "  Danach: ./release.sh $VERSION --publish"
        exit 1
    fi
    sleep 30
    echo ""
done

# --- 5. Release erstellen ---
echo ""
# Ab hier ist alles wiederholbar: bei einem Fehler (z. B. Netz) einfach fortsetzen.
trap 'echo ""; echo "ABBRUCH in Schritt 5–7. Fortsetzen mit: ./release.sh $VERSION --publish"' ERR
echo "[5/7] Release erstellen ..."

PACKAGE_URL="https://gitlab.com/api/v4/projects/${PROJECT_ID}/packages/generic/anvil-organizer/${VERSION}"
FILES="$(glab api "projects/${PROJECT_ID}/packages?package_name=anvil-organizer&package_type=generic&package_version=${VERSION}&per_page=100" \
    | python3 -c '
import json, sys, subprocess
version = sys.argv[1]
ids = [p["id"] for p in json.load(sys.stdin) if p["version"] == version]
names = []
for pid in ids:
    out = subprocess.run(["glab", "api", f"projects/{sys.argv[2]}/packages/{pid}/package_files?per_page=100"],
                         capture_output=True, text=True, check=True).stdout
    names += [f["file_name"] for f in json.loads(out)]
print("\n".join(sorted(set(names))))
' "$VERSION" "$PROJECT_ID")"

if [ -z "$FILES" ]; then
    echo "ABBRUCH: Keine Dateien in der Paketablage für $VERSION."
    exit 1
fi

# Notizen: der Abschnitt dieser Version aus dem CHANGELOG
NOTES="$(python3 - "$VERSION" <<'PY'
import re, sys
text = open("CHANGELOG.md", encoding="utf-8").read()
m = re.search(r"^## \[" + re.escape(sys.argv[1]) + r"\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.S | re.M)
print(m.group(1).strip() if m else "Beta v" + sys.argv[1])
PY
)"

RELEASE_JSON="$(python3 - "$TAG" "$PACKAGE_URL" "$NOTES" "$FILES" <<'PY'
import json, sys
tag, package_url, notes, files = sys.argv[1:5]
links = []
for name in files.splitlines():
    links.append({
        "name": name,
        "url": f"{package_url}/{name}",
        "direct_asset_path": f"/{name}",
        "link_type": "package" if not name.endswith(".sh") else "other",
    })
print(json.dumps({
    "tag_name": tag,
    "name": tag,
    "description": notes,
    "assets": {"links": links},
}))
PY
)"

# GitLab kennt keine Vorab-Version: ein Release wuerde dort als „neueste“ gelten.
# Eine Beta bekommt deshalb keinen Release – die Dateien liegen in der Paketablage.
if [ "$BETA" = true ]; then
    echo "  – Beta: kein Release (würde sonst als neueste Version gelten)"
    echo "    Dateien: ${WEB_URL}/-/packages"
elif glab api "projects/${PROJECT_ID}/releases/${TAG}" >/dev/null 2>&1; then
    # Schon da (z. B. --publish nach einem wiederholten Job): fehlende Links nachtragen
    echo "$RELEASE_JSON" | python3 -c '
import json, subprocess, sys
release = json.load(sys.stdin)
project, tag = sys.argv[1], sys.argv[2]
out = subprocess.run(["glab", "api", f"projects/{project}/releases/{tag}/assets/links?per_page=100"],
                     capture_output=True, text=True, check=True).stdout
have = {link["name"] for link in json.loads(out)}
for link in release["assets"]["links"]:
    if link["name"] in have:
        continue
    subprocess.run(["glab", "api", "--method", "POST", f"projects/{project}/releases/{tag}/assets/links",
                    "--input", "-"], input=json.dumps(link), capture_output=True, text=True, check=True)
    print("  ✓ Link nachgetragen: " + link["name"])
' "$PROJECT_ID" "$TAG"
    echo "  – Release $TAG gab es schon"
else
    echo "$RELEASE_JSON" | glab api --method POST "projects/${PROJECT_ID}/releases" \
        --input - >/dev/null
    echo "  ✓ Release $TAG ist live!"
fi
echo "$FILES" | sed 's/^/    • /'

# --- 6. Desktop-Entry aktualisieren ---
echo ""
echo "[6/7] Desktop-Entry aktualisieren ..."
DESKTOP_FILE="$HOME/.local/share/applications/anvil-organizer.desktop"
if [ "$BETA" = true ]; then
    echo "  – bleibt bei der normalen Version (Beta)"
elif [ -f "$DESKTOP_FILE" ]; then
    APPIMAGE_PATH="$(pwd)/release/Anvil_Organizer-${VERSION}-x86_64.AppImage"
    sed -i "s|^Exec=.*|Exec=\"${APPIMAGE_PATH}\" %u|" "$DESKTOP_FILE"
    echo "  ✓ Desktop-Entry auf $VERSION aktualisiert"
else
    echo "  ⚠ Kein Desktop-Entry gefunden"
fi

# --- 7. Dateien runterladen + in release/ packen ---
echo ""
echo "[7/7] Dateien runterladen + in release/ packen ..."

RELEASE_DIR="$(pwd)/release"
APPIMAGE_NAME="Anvil_Organizer-${VERSION}-x86_64.AppImage"
ZIP_NAME="Anvil_Organizer-${VERSION}-x86_64.zip"
FLATPAK_NAME="anvil-organizer.flatpak"

mkdir -p "$RELEASE_DIR"

curl -fL --progress-bar -o "${RELEASE_DIR}/${APPIMAGE_NAME}" "${PACKAGE_URL}/${APPIMAGE_NAME}"
chmod +x "${RELEASE_DIR}/${APPIMAGE_NAME}"
echo "  ✓ ${APPIMAGE_NAME} heruntergeladen"

if curl -fsL -o "${RELEASE_DIR}/${FLATPAK_NAME}" "${PACKAGE_URL}/${FLATPAK_NAME}"; then
    echo "  ✓ ${FLATPAK_NAME} heruntergeladen"
else
    rm -f "${RELEASE_DIR}/${FLATPAK_NAME}"
    echo "  ⚠ ${FLATPAK_NAME} nicht in der Paketablage"
fi

cp install-flatpak.sh "${RELEASE_DIR}/"
cp Anvil-Organizer-installer.sh "${RELEASE_DIR}/"

# Symlink aktualisieren (nicht fuer eine Beta)
[ "$BETA" = false ] && ln -sf "$APPIMAGE_NAME" "${RELEASE_DIR}/Anvil_Organizer-latest.AppImage"

# ZIP erstellen (AppImage + Flatpak + Installer-Scripts)
cd "$RELEASE_DIR"
ZIP_FILES=("$APPIMAGE_NAME" install-flatpak.sh Anvil-Organizer-installer.sh)
[ -f "$FLATPAK_NAME" ] && ZIP_FILES+=("$FLATPAK_NAME")
zip -q "$ZIP_NAME" "${ZIP_FILES[@]}"
cd - >/dev/null
echo "  ✓ ${ZIP_NAME} erstellt"

echo ""
echo "========================================="
echo "  Release $TAG abgeschlossen!"
echo ""
echo "  Lokal: release/${ZIP_NAME}"
if [ "$BETA" = true ]; then
    echo "  ${WEB_URL}/-/packages"
else
    echo "  ${WEB_URL}/-/releases/${TAG}"
fi
echo "========================================="
