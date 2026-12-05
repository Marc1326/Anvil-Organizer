#!/bin/bash
# Anvil Organizer — Installer
# Downloads the latest AppImage, icon, and creates a .desktop entry
#
# Usage:
#   chmod +x Anvil-Organizer-installer.sh
#   ./Anvil-Organizer-installer.sh
#
# Or one-liner:
#   curl -sSL https://gitlab.com/Marc13261/anvil-organizer/-/raw/main/Anvil-Organizer-installer.sh | bash

set -e

PROJECT="Marc13261/anvil-organizer"
RELEASES_API_URL="https://gitlab.com/api/v4/projects/Marc13261%2Fanvil-organizer/releases"
ICON_URL="https://gitlab.com/${PROJECT}/-/raw/main/anvil/resources/logo.png"

APPLICATIONS_DIR="${HOME}/Applications"
XDG_DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
ICONS_DIR="${XDG_DATA}/icons"
DESKTOP_DIR="${XDG_DATA}/applications"

APPIMAGE_NAME="Anvil_Organizer-x86_64.AppImage"
ICON_NAME="anvil-organizer.png"
DESKTOP_NAME="anvil-organizer.desktop"

echo "========================================"
echo "  Anvil Organizer — Installer"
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

PICKED="$(echo "$JSON" | pick_release ".AppImage")"
VERSION="${PICKED%% *}"
APPIMAGE_URL="${PICKED#* }"

if [ -z "$APPIMAGE_URL" ]; then
    echo "ERROR: Could not find an AppImage in the latest release."
    exit 1
fi
echo "[OK] Latest version: ${VERSION}"

# ── Create directories ──────────────────────────────────────
mkdir -p "$APPLICATIONS_DIR" "$ICONS_DIR" "$DESKTOP_DIR"

# ── Download AppImage ───────────────────────────────────────
echo "[..] Downloading AppImage..."
if command -v curl &>/dev/null; then
    curl -L --progress-bar -o "$APPLICATIONS_DIR/$APPIMAGE_NAME" "$APPIMAGE_URL"
else
    wget --show-progress -O "$APPLICATIONS_DIR/$APPIMAGE_NAME" "$APPIMAGE_URL"
fi
chmod +x "$APPLICATIONS_DIR/$APPIMAGE_NAME"
echo "[OK] AppImage installed: $APPLICATIONS_DIR/$APPIMAGE_NAME"

# ── Download icon ───────────────────────────────────────────
echo "[..] Downloading icon..."
if command -v curl &>/dev/null; then
    curl -sL -o "$ICONS_DIR/$ICON_NAME" "$ICON_URL"
else
    wget -q -O "$ICONS_DIR/$ICON_NAME" "$ICON_URL"
fi
echo "[OK] Icon installed: $ICONS_DIR/$ICON_NAME"

# ── Create .desktop entry ──────────────────────────────────
cat > "$DESKTOP_DIR/$DESKTOP_NAME" << EOF
[Desktop Entry]
Type=Application
Name=Anvil Organizer
GenericName=Mod Manager
Comment=Native Linux Mod Manager
Exec=env APPIMAGE_EXTRACT_AND_RUN=1 ${APPLICATIONS_DIR}/${APPIMAGE_NAME} %u
Icon=${ICONS_DIR}/${ICON_NAME}
Terminal=false
Categories=Game;Utility;
Keywords=mod;modding;gaming;steam;proton;nexus;
StartupWMClass=anvil-organizer
MimeType=x-scheme-handler/nxm;
EOF

echo "[OK] Desktop entry created: $DESKTOP_DIR/$DESKTOP_NAME"

# ── Register NXM handler ───────────────────────────────────
if command -v xdg-mime &>/dev/null; then
    xdg-mime default "$DESKTOP_NAME" x-scheme-handler/nxm 2>/dev/null || true
    echo "[OK] NXM link handler registered"
fi

# ── Update desktop database ────────────────────────────────
if command -v update-desktop-database &>/dev/null; then
    update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
fi

echo ""
echo "========================================"
echo "  Installation complete!"
echo "  Version: ${VERSION}"
echo ""
echo "  Launch from your application menu"
echo "  or run: ${APPLICATIONS_DIR}/${APPIMAGE_NAME}"
echo "========================================"
