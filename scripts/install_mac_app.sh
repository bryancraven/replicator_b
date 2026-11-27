#!/bin/bash
# Copy Replicator Yard.app into ~/Applications and remember this project.

set -eu

SOURCE_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SOURCE_APP="$SOURCE_DIR/Replicator Yard.app"
DEST_DIR="${HOME}/Applications"
DEST_APP="$DEST_DIR/Replicator Yard.app"

if [[ ! -d "$SOURCE_APP" ]]; then
  echo "Missing app bundle: $SOURCE_APP" >&2
  exit 1
fi

mkdir -p "$DEST_DIR"
rm -rf "$DEST_APP"
cp -R "$SOURCE_APP" "$DEST_APP"
printf '%s\n' "$SOURCE_DIR" > "$DEST_APP/Contents/Resources/project_root"
chmod +x "$DEST_APP/Contents/MacOS/launcher"

xattr -cr "$DEST_APP" 2>/dev/null || true
if command -v codesign >/dev/null 2>&1; then
  codesign --force --deep --sign - "$DEST_APP" >/dev/null 2>&1 || true
fi
if command -v spctl >/dev/null 2>&1; then
  spctl --add "$DEST_APP" >/dev/null 2>&1 || true
fi

echo "Installed: $DEST_APP"
echo "Open it from Launchpad, Spotlight, or the Applications folder in your home directory."
