#!/bin/bash
# Runs once after the installer has unpacked the conda environment into $PREFIX.
set -u
PY="$PREFIX/bin/python"

# 1) Install the Augur GUI app itself (offline, from the bundled wheel)
"$PY" -m pip install --no-deps --no-index --no-warn-script-location "$PREFIX"/share/augur-gui/augur_gui-*.whl || exit 1

# 2) Launcher that puts this environment's tools (augur, mafft, iqtree, seqkit) first on PATH
cat > "$PREFIX/bin/augur-gui-launch" <<LAUNCH
#!/bin/bash
export PATH="$PREFIX/bin:\$PATH"
exec "$PREFIX/bin/augur-gui" "\$@"
LAUNCH
chmod +x "$PREFIX/bin/augur-gui-launch"

# 3) Shortcut (never fail the install because of a shortcut)
HOME_DIR="${HOME:-}"
case "$HOME_DIR" in ""|/var/root|/root) HOME_DIR="$(dirname "$PREFIX")";; esac

if [ "$(uname)" = "Darwin" ]; then
  APP="$HOME_DIR/Applications/Augur GUI.app"
  mkdir -p "$APP/Contents/MacOS" 2>/dev/null || true
  cat > "$APP/Contents/MacOS/AugurGUI" <<MACRUN 2>/dev/null || true
#!/bin/bash
exec "$PREFIX/bin/augur-gui-launch" "\$@"
MACRUN
  chmod +x "$APP/Contents/MacOS/AugurGUI" 2>/dev/null || true
  cat > "$APP/Contents/Info.plist" <<'PLIST' 2>/dev/null || true
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Augur GUI</string>
  <key>CFBundleDisplayName</key><string>Augur GUI</string>
  <key>CFBundleIdentifier</key><string>io.github.augur-gui</string>
  <key>CFBundleExecutable</key><string>AugurGUI</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
else
  DESK="$HOME_DIR/.local/share/applications"
  mkdir -p "$DESK" 2>/dev/null || true
  cat > "$DESK/augur-gui.desktop" <<DESKTOP 2>/dev/null || true
[Desktop Entry]
Type=Application
Name=Augur GUI
Comment=Phylogenetic analysis with Nextstrain Augur
Exec="$PREFIX/bin/augur-gui-launch"
Terminal=false
Categories=Science;Biology;
DESKTOP
fi
exit 0
