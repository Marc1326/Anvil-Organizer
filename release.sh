#!/bin/bash
# Release-Script für Anvil Organizer
# Usage: ./release.sh 1.4.5
#        ./release.sh 2.0.0b1 --beta   (Vorab-Version, nicht von main)
#
# Macht automatisch:
# 1. Version-Bump in allen Dateien
# 2. Commit + Push
# 3. Draft-Release erstellen + Git Tag pushen → triggert GitHub Actions
# 4. Wartet bis alle 4 Builds fertig sind (AppImage, RPM, Snap, Flatpak)
# 5. Publiziert das Draft-Release
# 6. Desktop-Entry aktualisieren
# 7. Lädt AppImage runter + packt ZIP in release/

set -euo pipefail

BETA=false
if [ $# -eq 2 ] && [ "$2" = "--beta" ]; then
    BETA=true
elif [ $# -ne 1 ]; then
    echo "Usage: ./release.sh <VERSION> [--beta]"
    echo "Beispiel: ./release.sh 1.4.5"
    echo "Beta:     ./release.sh 2.0.0b1 --beta"
    exit 1
fi

VERSION="$1"
TAG="v${VERSION}"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"

# Kein Bindestrich: pkgver (AUR) und Version: (RPM) vertragen keinen.
if [ "$BETA" = true ]; then
    if ! [[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+(a|b|rc)[0-9]+$ ]]; then
        echo "Fehler: Beta-Version muss so aussehen: 2.0.0b1 (oder 2.0.0rc1)"
        exit 1
    fi
    # Git-Nutzer holen sich jeden Commit auf main ueber die Update-Pruefung.
    if [ "$BRANCH" = "main" ]; then
        echo "Fehler: Eine Beta nicht von main veroeffentlichen (z. B. vom Zweig beta)."
        exit 1
    fi
else
    if ! [[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        echo "Fehler: Version muss so aussehen: 1.9.1 (Beta: --beta anhaengen)"
        exit 1
    fi
    if [ "$BRANCH" != "main" ]; then
        echo "Fehler: Normale Versionen nur von main (jetzt: $BRANCH)."
        exit 1
    fi
fi

# Prüfen ob wir im richtigen Verzeichnis sind
if [ ! -f "anvil/version.py" ]; then
    echo "Fehler: anvil/version.py nicht gefunden. Bitte aus dem Projekt-Root ausführen."
    exit 1
fi

# Prüfen ob Tag schon existiert
if git rev-parse "$TAG" >/dev/null 2>&1; then
    echo "Fehler: Tag $TAG existiert bereits!"
    exit 1
fi

# Prüfen ob es uncommitted changes gibt -- auch nicht vorgemerkte: der Tag
# enthielte sonst den alten Stand, gebaut würde nicht, was hier liegt
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "Fehler: Es gibt nicht committete Änderungen. Bitte zuerst committen."
    exit 1
fi

# Release-Text = Abschnitt "## [VERSION]" aus dem CHANGELOG (ohne die Kopfzeile)
NOTES_FILE="$(mktemp)"
trap 'rm -f "$NOTES_FILE"' EXIT
awk -v kopf="## [${VERSION}]" '
    index($0, kopf) == 1 { drin = 1; next }
    drin && /^## \[/ { exit }
    drin { print }
' CHANGELOG.md > "$NOTES_FILE"
if ! grep -q '[^[:space:]]' "$NOTES_FILE"; then
    if [ "$BETA" = true ]; then
        echo "Release $TAG" > "$NOTES_FILE"
    else
        echo "Fehler: Im CHANGELOG fehlt der Abschnitt \"## [${VERSION}]\" (wird der Release-Text)."
        exit 1
    fi
fi

echo "========================================="
echo "  Anvil Organizer Release $TAG"
[ "$BETA" = true ] && echo "  BETA (Pre-release) vom Zweig $BRANCH"
echo "========================================="
echo ""

# --- 1. Version-Bump ---
echo "[1/7] Version-Bump auf $VERSION ..."

sed -i "s/^APP_VERSION = .*/APP_VERSION = \"${VERSION}\"/" anvil/version.py
sed -i "s/^version = .*/version = \"${VERSION}\"/" pyproject.toml
sed -i "s/^VERSION=.*/VERSION=\"${VERSION}\"/" build-appimage.sh
sed -i "s/^Version:.*/Version:        ${VERSION}/" packaging/rpm/anvil-organizer.spec
sed -i "s/^version:.*/version: '${VERSION}'/" packaging/snap/snapcraft.yaml
# Das AUR-Paket bekommt nur normale Versionen, sonst landet die Beta bei allen.
[ "$BETA" = false ] && sed -i "s/^pkgver=.*/pkgver=${VERSION}/" packaging/aur/PKGBUILD
# uv.lock: die Zeile nach name = "anvil-organizer"
sed -i "/^name = \"anvil-organizer\"$/{n;s/^version = .*/version = \"${VERSION}\"/}" uv.lock

echo "  ✓ anvil/version.py"
echo "  ✓ pyproject.toml"
echo "  ✓ build-appimage.sh"
echo "  ✓ packaging/rpm/anvil-organizer.spec"
echo "  ✓ packaging/snap/snapcraft.yaml"
echo "  ✓ uv.lock"
if [ "$BETA" = false ]; then
    echo "  ✓ packaging/aur/PKGBUILD (Prüfsumme folgt nach dem Tag)"
else
    echo "  – packaging/aur/PKGBUILD bleibt (Beta)"
fi

# --- 2. Commit + Push ---
echo ""
echo "[2/7] Commit + Push ..."
git add anvil/version.py pyproject.toml build-appimage.sh \
    packaging/rpm/anvil-organizer.spec packaging/snap/snapcraft.yaml \
    packaging/aur/PKGBUILD uv.lock
git commit -m "$TAG"
git push origin "$BRANCH"
echo "  ✓ Commit gepusht"

# --- 3. Tag + Push + Draft ---
echo ""
echo "[3/7] Tag $TAG erstellen + pushen ..."
git tag "$TAG"
git push origin "$TAG"
echo "  ✓ Tag gepusht — GitHub Actions gestartet"

# Draft-Release SOFORT nach Tag-Push erstellen — verhindert Race-Condition
# (Workflows finden das existierende Draft und laden ihre Assets hoch,
#  statt dass jeder Workflow versucht sein eigenes Draft zu erstellen)
# Pre-release: releases/latest (Installer) uebergeht es.
PRE_FLAG=()
[ "$BETA" = true ] && PRE_FLAG=(--prerelease)
gh release create "$TAG" --draft "${PRE_FLAG[@]}" --title "$TAG" --notes-file "$NOTES_FILE" \
    install-flatpak.sh \
    Anvil-Organizer-installer.sh
echo "  ✓ Draft-Release erstellt (+ Installer-Scripts)"

# AUR-Pruefsumme: geht erst jetzt, den Tarball gibt es erst mit dem Tag.
if [ "$BETA" = false ]; then
echo ""
echo "      AUR-Prüfsumme holen ..."
TARBALL_URL="https://github.com/Marc1326/Anvil-Organizer/archive/refs/tags/${TAG}.tar.gz"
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
    git push -q origin main
    echo "  ✓ PKGBUILD-Prüfsumme aktualisiert und gepusht"
fi
fi

# --- 4. Warten auf Builds ---
echo ""
echo "[4/7] Warte auf GitHub Actions ..."
echo "  Workflows: Build AppImage, Build .rpm Package, Build & Publish Snap, Build Flatpak"
echo ""

# Warte bis alle Workflows für diesen Tag gestartet sind
sleep 10

WORKFLOWS=("Build AppImage" "Build .rpm Package" "Build & Publish Snap" "Build Flatpak")
ALL_DONE=false
FAILED_BUILDS=()

while [ "$ALL_DONE" = false ]; do
    ALL_DONE=true
    # jede Runde neu zählen, sonst steht ein Fehlschlag pro Abfrage einmal drin
    FAILED_BUILDS=()
    for WF in "${WORKFLOWS[@]}"; do
        STATUS=$(gh run list --workflow="$WF" --limit 1 --json status,headBranch \
            --jq ".[0] | select(.headBranch==\"$TAG\") | .status" 2>/dev/null || echo "unknown")

        if [ "$STATUS" = "completed" ]; then
            # Prüfe ob erfolgreich
            CONCLUSION=$(gh run list --workflow="$WF" --limit 1 --json conclusion,headBranch \
                --jq ".[0] | select(.headBranch==\"$TAG\") | .conclusion" 2>/dev/null || echo "unknown")
            if [ "$CONCLUSION" = "success" ]; then
                echo "  ✓ $WF"
            else
                echo "  ✗ $WF (fehlgeschlagen)"
                FAILED_BUILDS+=("$WF")
            fi
        elif [ "$STATUS" = "in_progress" ] || [ "$STATUS" = "queued" ] || [ "$STATUS" = "waiting" ]; then
            echo "  ⏳ $WF ($STATUS)"
            ALL_DONE=false
        else
            echo "  ? $WF (Status: $STATUS)"
            ALL_DONE=false
        fi
    done

    if [ "$ALL_DONE" = false ]; then
        sleep 30
        echo ""
    fi
done

echo ""

# --- 5. Release publizieren ---
echo ""
if [ ${#FAILED_BUILDS[@]} -gt 0 ]; then
    echo "ABBRUCH: ${#FAILED_BUILDS[@]} Build(s) fehlgeschlagen:"
    for WF in "${FAILED_BUILDS[@]}"; do
        echo "  ✗ $WF"
    done
    echo ""
    echo "Das Release $TAG bleibt als Draft stehen. Sobald ein Release"
    echo "veroeffentlicht ist, laesst GitHub keine Assets mehr nachladen —"
    echo "ein fehlendes Paket waere dann nur mit einer neuen Version zu"
    echo "beheben. install-flatpak.sh zieht die Datei aus dem NEUESTEN"
    echo "Release und bricht ohne sie ab."
    echo ""
    echo "Build wiederholen, dann erneut publizieren:"
    echo "  gh run rerun <ID> --failed"
    echo "  gh release edit $TAG --draft=false${PRE_FLAG[*]:+ --prerelease}"
    echo "  git push gitlab $BRANCH $TAG   (Sicherungskopie)"
    exit 1
fi

echo "[5/7] Draft-Release publizieren ..."
# --prerelease noch einmal: die Build-Workflows bearbeiten das Draft mit.
gh release edit "$TAG" --draft=false "${PRE_FLAG[@]}"
echo "  ✓ Release $TAG ist live!"

# GitLab ist nur Sicherungskopie (keine Releases). Wer sein origin nach dem
# Hinweis in v1.9.1 auf GitLab gestellt hat, holt sich Updates von dort.
if git remote get-url gitlab >/dev/null 2>&1; then
    if git push -q gitlab "$BRANCH" "$TAG"; then
        echo "  ✓ Sicherungskopie auf GitLab ($BRANCH + $TAG)"
    else
        echo "  ⚠ GitLab-Sicherung fehlgeschlagen — nachholen: git push gitlab $BRANCH $TAG"
    fi
fi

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

# --- 7. Assets runterladen + in release/ packen ---
echo ""
echo "[7/7] Assets runterladen + in release/ packen ..."

RELEASE_DIR="$(pwd)/release"
APPIMAGE_NAME="Anvil_Organizer-${VERSION}-x86_64.AppImage"
ZIP_NAME="Anvil_Organizer-${VERSION}-x86_64.zip"
FLATPAK_NAME="anvil-organizer.flatpak"

mkdir -p "$RELEASE_DIR"

# AppImage runterladen
gh release download "$TAG" --pattern "$APPIMAGE_NAME" --dir "$RELEASE_DIR" --clobber
chmod +x "${RELEASE_DIR}/${APPIMAGE_NAME}"

# Flatpak-Bundle runterladen (falls vorhanden)
gh release download "$TAG" --pattern "$FLATPAK_NAME" --dir "$RELEASE_DIR" --clobber 2>/dev/null \
    && echo "  ✓ ${FLATPAK_NAME} heruntergeladen" \
    || echo "  ⚠ ${FLATPAK_NAME} nicht im Release (Flatpak-Build fehlgeschlagen?)"

# Installer-Scripts in release/ kopieren
cp install-flatpak.sh "${RELEASE_DIR}/"
cp Anvil-Organizer-installer.sh "${RELEASE_DIR}/"

# Symlink aktualisieren (nicht fuer eine Beta)
[ "$BETA" = false ] && ln -sf "$APPIMAGE_NAME" "${RELEASE_DIR}/Anvil_Organizer-latest.AppImage"

# ZIP erstellen (AppImage + Flatpak + Installer-Scripts)
cd "$RELEASE_DIR"
ZIP_FILES="$APPIMAGE_NAME install-flatpak.sh Anvil-Organizer-installer.sh"
[ -f "$FLATPAK_NAME" ] && ZIP_FILES="$ZIP_FILES $FLATPAK_NAME"
zip "$ZIP_NAME" $ZIP_FILES
cd - >/dev/null

echo "  ✓ ${APPIMAGE_NAME} heruntergeladen"
echo "  ✓ ${ZIP_NAME} erstellt"
echo "  ✓ Symlink aktualisiert"

echo ""
echo "========================================="
echo "  Release $TAG abgeschlossen!"
echo ""
echo "  GitHub Assets:"
gh release view "$TAG" --json assets --jq '.assets[].name' 2>/dev/null | sed 's/^/    • /'
echo ""
echo "  Lokal: release/${ZIP_NAME}"
echo "  https://github.com/Marc1326/Anvil-Organizer/releases/tag/$TAG"
echo "========================================="
