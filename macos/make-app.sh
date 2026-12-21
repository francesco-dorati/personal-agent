#!/bin/zsh
# Builds the Mac app in ~/Applications: its own window, menu and Dock icon,
# showing Personal Agent (the Reflex app in this folder).
#
#   zsh macos/make-app.sh                 # "Personal Agent" (replaces the terminal version's app)
#   zsh macos/make-app.sh "Other name"    # a second copy under another name
#
# Needs uv and Apple's command line tools (swiftc). The first run also builds
# the page, which downloads its packages: give it a few minutes.
# Re-run it after moving this folder or after pulling changes to macos/app/.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
NAME="${1:-Personal Agent}"
ICON="$REPO/macos/PersonalAgent.icns"
UV="$(command -v uv || true)"
[[ -n "$UV" ]] || { echo "uv not found: https://docs.astral.sh/uv/" >&2; exit 1; }
if ! command -v swiftc >/dev/null; then
  echo "Apple's command line tools are missing. Run: xcode-select --install" >&2
  exit 1
fi

echo "• Preparing the Python environment"
(cd "$REPO" && "$UV" sync --quiet)

echo "• Building the page (the first time takes a few minutes)"
(cd "$REPO" && .venv/bin/reflex export --frontend-only --no-zip --env prod --loglevel warning >/dev/null)

APP="$HOME/Applications/$NAME.app"
ID="com.personal-agent.$(echo "$NAME" | tr -cd '[:alnum:]' | tr '[:upper:]' '[:lower:]')"
echo "• Building $APP"
osascript -e "tell application \"$NAME\" to quit" >/dev/null 2>&1 || true
rm -rf "$APP"
# the interim name from the first build
[[ "$NAME" == "Personal Agent" ]] && rm -rf "$HOME/Applications/Personal Agent (new).app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$ICON" "$APP/Contents/Resources/PersonalAgent.icns"
cp "$REPO/macos/app/splash.html" "$APP/Contents/Resources/splash.html"

# What the app runs: the page, on this computer only
cat > "$APP/Contents/Resources/server.sh" <<SH
#!/bin/zsh
cd "$REPO" || exit 1
exec "$REPO/.venv/bin/python" -m personal_agent_app.launch
SH
chmod +x "$APP/Contents/Resources/server.sh"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>$NAME</string>
  <key>CFBundleDisplayName</key><string>$NAME</string>
  <key>CFBundleIdentifier</key><string>$ID</string>
  <key>CFBundleVersion</key><string>3</string>
  <key>CFBundleShortVersionString</key><string>0.3</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>PersonalAgent</string>
  <key>CFBundleIconFile</key><string>PersonalAgent</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSCameraUsageDescription</key><string>To scan the barcode on the back of a book.</string>
  <key>NSAppTransportSecurity</key>
  <dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict>
</plist>
PLIST

echo "• Compiling the window (swiftc)"
swiftc -O "$REPO/macos/app/main.swift" -o "$APP/Contents/MacOS/PersonalAgent"
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true
touch "$APP"
# Make the Dock and Finder show the new icon, not a cached one
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" >/dev/null 2>&1 || true

echo "Done. Drag \"$NAME\" from the Finder window into your Dock to pin it."
open -R "$APP"
