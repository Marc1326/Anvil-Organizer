#!/bin/bash
# Anvil Organizer — Flatpak Installer/Updater
# Downloads the latest .flatpak bundle from GitLab and installs it
#
# Usage:
#   chmod +x install-flatpak.sh
#   ./install-flatpak.sh
#
# Or one-liner:
#   curl -sSL https://gitlab.com/Marc13261/anvil-organizer/-/raw/main/install-flatpak.sh | bash

set -e

RELEASES_API_URL="https://gitlab.com/api/v4/projects/Marc13261%2Fanvil-organizer/releases"
APP_ID="com.github.Marc1326.AnvilOrganizer"
BUNDLE_NAME="anvil-organizer.flatpak"

echo "========================================"
echo "  Anvil Organizer — Flatpak Install"
echo "========================================"
echo ""

# Newest release that is not a beta (v2.0.0b1, v2.0.0rc1) and has a file ending in $1.
# Prints "<version> <url>".
pick_release() {
    tr ',' '\n' | awk -v want="$1" '
        /"tag_name":/ { tag = $0; sub(/.*"tag_name": *"/, "", tag); sub(/".*/, "", tag); beta = (tag ~ /(a|b|rc)[0-9]+$/); next }
        /"direct_asset_url":/ && !beta && tag != "" {
            url = $0; sub(/.*"direct_asset_url": *"/, "", url); sub(/".*/, "", url)
            if (url ~ ("\\" want "$")) { sub(/^v/, "", tag); print tag " " url; exit }
        }'
}

# ── Fetch latest release info ───────────────────────────────
echo "[..] Checking for latest version..."
if command -v curl &>/dev/null; then
    JSON="$(curl -sL "$RELEASES_API_URL")"
elif command -v wget &>/dev/null; then
    JSON="$(wget -qO- "$RELEASES_API_URL")"
else
    echo "ERROR: Neither curl nor wget found. Please install one of them."
    exit 1
fi

PICKED="$(echo "$JSON" | pick_release ".flatpak")"
VERSION="${PICKED%% *}"
BUNDLE_URL="${PICKED#* }"

if [ -z "$BUNDLE_URL" ]; then
    echo "ERROR: No .flatpak bundle found in the latest release."
    echo "The Flatpak build may still be in progress. Try again in a few minutes."
    exit 1
fi
echo "[OK] Latest version: ${VERSION}"

# ── Check if already installed ─────────────────────────────
CURRENT="$(flatpak info "$APP_ID" 2>/dev/null | grep -i version | head -1 | awk '{print $NF}' || true)"
if [ -n "$CURRENT" ]; then
    echo "[OK] Currently installed: ${CURRENT}"
fi

# ── Download .flatpak bundle ──────────────────────────────
TMPDIR="$(mktemp -d)"
trap 'rm -rf "$TMPDIR"' EXIT

echo "[..] Downloading ${BUNDLE_NAME}..."
if command -v curl &>/dev/null; then
    curl -L --progress-bar -o "$TMPDIR/$BUNDLE_NAME" "$BUNDLE_URL"
else
    wget --show-progress -O "$TMPDIR/$BUNDLE_NAME" "$BUNDLE_URL"
fi

# ── Install ────────────────────────────────────────────────
echo "[..] Installing Flatpak..."
flatpak install --user --noninteractive --or-update "$TMPDIR/$BUNDLE_NAME"

echo ""
echo "========================================"
echo "  Installation complete!"
echo "  Version: ${VERSION}"
echo ""
echo "  Launch: flatpak run ${APP_ID}"
echo "========================================"
